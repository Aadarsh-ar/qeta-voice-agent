import asyncio
import logging
import json
import os
import random
import aiosqlite
from typing import Dict, Any, Optional
from datetime import datetime
from zoneinfo import ZoneInfo
from livekit import api

from backend.app.db.database import (
    DB_PATH,
    get_campaign_by_id,
    update_campaign_status,
    get_next_pending_lead,
    update_campaign_lead_result,
    create_call
)
from backend.app.services.telephony_provider import get_telephony_provider
from backend.app.services.wallet_service import get_balance

logger = logging.getLogger("campaign_dispatcher")


def is_within_calling_window(start_str: Optional[str], end_str: Optional[str], tz_str: Optional[str]) -> bool:
    """Check if the current local time in the specified timezone falls inside the calling window."""
    if not start_str or not end_str:
        return True
    try:
        tz = ZoneInfo(tz_str or "UTC")
        now_tz = datetime.now(tz)
        current_time = now_tz.strftime("%H:%M")
        return start_str <= current_time <= end_str
    except Exception as e:
        logger.warning(f"Error checking calling window timezone: {e}")

        return True

class CampaignDispatcherService:
    def __init__(self):
        self._running_tasks: Dict[str, asyncio.Task] = {}

    async def start_campaign_dispatch(self, campaign_id: str, tenant_id: str):
        """Launch background async dispatcher for a campaign."""
        task_key = f"{tenant_id}:{campaign_id}"
        if task_key in self._running_tasks and not self._running_tasks[task_key].done():
            logger.info(f"Campaign {campaign_id} dispatcher already running.")
            return

        await update_campaign_status(campaign_id, tenant_id, "running")
        task = asyncio.create_task(self._run_dispatch_loop(campaign_id, tenant_id))
        self._running_tasks[task_key] = task
        logger.info(f"Started campaign dispatcher for {campaign_id} (tenant {tenant_id})")

    async def pause_campaign_dispatch(self, campaign_id: str, tenant_id: str):
        """Pause a running campaign dispatcher."""
        task_key = f"{tenant_id}:{campaign_id}"
        await update_campaign_status(campaign_id, tenant_id, "paused")
        if task_key in self._running_tasks:
            self._running_tasks[task_key].cancel()
            del self._running_tasks[task_key]
        logger.info(f"Paused campaign dispatcher for {campaign_id}")

    async def _run_dispatch_loop(self, campaign_id: str, tenant_id: str):
        """Main asynchronous dispatch loop respecting concurrency limits and credit gates."""
        try:
            campaign = await get_campaign_by_id(campaign_id, tenant_id)
            if not campaign:
                return

            agent_id = campaign.get("agent_id")
            concurrency_limit = campaign.get("concurrency_limit", 5)
            semaphore = asyncio.Semaphore(concurrency_limit)

            async def dispatch_single_lead(lead: Dict[str, Any]):
                async with semaphore:
                    lead_id = lead["id"]
                    phone = lead["phone_number"]
                    name = lead.get("contact_name", "Valued Customer")
                    
                    # 1. Enforce Wallet / Credit Gate
                    wallet_data = await get_balance(tenant_id)
                    balance = wallet_data["balance"]
                    if balance < 30.0:

                        logger.warning(f"Credit gate block: Insufficient credits (balance ₹{balance:.2f} < ₹30.0) for campaign {campaign_id} lead {lead_id}")
                        await update_campaign_lead_result(
                            lead_id=lead_id,
                            tenant_id=tenant_id,
                            status="failed",
                            disposition="FAILED",
                            duration_seconds=0
                        )
                        # Auto pause campaign on insufficient credits
                        await self.pause_campaign_dispatch(campaign_id, tenant_id)
                        return

                    # 2. Check calling window
                    win_start = campaign.get("calling_window_start")
                    win_end = campaign.get("calling_window_end")
                    win_tz = campaign.get("calling_window_timezone")
                    if not is_within_calling_window(win_start, win_end, win_tz):
                        logger.info(f"Calling window block: Campaign {campaign_id} call to {phone} skipped (outside {win_start}-{win_end} {win_tz})")
                        # Revert status to pending to retry later
                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE campaign_leads SET status = 'pending', attempts = attempts - 1 WHERE id = ?",
                                (lead_id,)
                            )
                            await db.commit()
                        await asyncio.sleep(5.0)
                        return

                    logger.info(f"[Outbound Dispatcher] Calling lead {lead_id} ({phone}, Name: {name})...")
                    room_name = f"campaign-{campaign_id}-{lead_id}-{random.randint(1000, 9999)}"

                    # 3. Create persistent call record
                    await create_call(
                        room_name=room_name,
                        phone_number=phone,
                        voice="aura-asteria-en",  # worker will override
                        model="groq",
                        tenant_id=tenant_id,
                        agent_id=agent_id,
                        is_test_call=0
                    )
                    async with aiosqlite.connect(DB_PATH) as db:
                        await db.execute(
                            "UPDATE calls SET contact_id = ?, campaign_id = ? WHERE room_name = ? AND organization_id = ?",
                            (str(lead_id), str(campaign_id), room_name, str(tenant_id))
                        )
                        await db.commit()

                    # 4. Dispatch LiveKit agent with full metadata context
                    url = os.getenv("LIVEKIT_URL")
                    api_key = os.getenv("LIVEKIT_API_KEY")
                    api_secret = os.getenv("LIVEKIT_API_SECRET")
                    
                    if not (url and api_key and api_secret):
                        logger.error("LiveKit credentials missing in campaign dispatcher.")
                        await update_campaign_lead_result(
                            lead_id=lead_id,
                            tenant_id=tenant_id,
                            status="failed",
                            disposition="FAILED",
                            duration_seconds=0
                        )
                        return

                    try:
                        dispatch_metadata = json.dumps({
                            "phone_number": phone,
                            "organization_id": tenant_id,
                            "agent_id": agent_id,
                            "campaign_id": campaign_id,
                            "contact_id": lead_id,
                            "call_id": room_name
                        })
                        
                        lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
                        dispatch_req = api.CreateAgentDispatchRequest(
                            agent_name="outbound-caller",
                            room=room_name,
                            metadata=dispatch_metadata
                        )
                        await lk_api.agent_dispatch.create_dispatch(dispatch_req)
                        await lk_api.aclose()
                        
                        # 5. Dial out using configured telecom provider
                        provider = await get_telephony_provider(str(tenant_id))
                        sip_domain = os.getenv("VOBIZ_SIP_DOMAIN") or "sip.livekit.cloud"
                        outbound_number = campaign.get("caller_phone_number") or os.getenv("VOBIZ_OUTBOUND_NUMBER") or "+911171366938"

                        
                        await provider.make_call(
                            from_number=outbound_number,
                            to_number=phone,
                            sip_uri=f"sip:{room_name}@{sip_domain}"
                        )
                        logger.info(f"[Dispatcher] Outbound carrier call initiated from {outbound_number} to {phone}")
                    except Exception as e:
                        logger.error(f"Outbound dispatch failed for lead {lead_id}: {e}")
                        await update_campaign_lead_result(
                            lead_id=lead_id,
                            tenant_id=tenant_id,
                            status="failed",
                            disposition="FAILED",
                            duration_seconds=0
                        )

            workers = []
            while True:
                # Refresh campaign state
                cmp = await get_campaign_by_id(campaign_id, tenant_id)
                if not cmp or cmp.get("status") != "running":
                    logger.info(f"Campaign {campaign_id} is no longer in running state. Stopping dispatch loop.")
                    break

                lead = await get_next_pending_lead(campaign_id, tenant_id)
                if not lead:
                    # Check if all active dials completed
                    if len(workers) == 0:
                        logger.info(f"All leads processed for campaign {campaign_id}. Marking campaign completed.")
                        await update_campaign_status(campaign_id, tenant_id, "completed")
                        break
                    await asyncio.sleep(1.0)
                    continue

                w = asyncio.create_task(dispatch_single_lead(lead))
                workers.append(w)
                workers = [w for w in workers if not w.done()]

            if workers:
                await asyncio.gather(*workers, return_exceptions=True)

        except asyncio.CancelledError:
            logger.info(f"Campaign {campaign_id} dispatch loop cancelled.")
        except Exception as e:
            logger.error(f"Error in campaign dispatch loop for {campaign_id}: {e}")

campaign_dispatcher = CampaignDispatcherService()
