import os
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List
from openai import AsyncOpenAI
import aiosqlite

from backend.app.db.database import DB_PATH

logger = logging.getLogger("outcome_classifier")

async def classify_call_transcript(transcript: List[Dict[str, Any]], current_call_date: str = None) -> Dict[str, Any]:
    """
    Classify a call transcript using LLM (Groq or OpenAI).
    Returns a dict containing outcome classification and extracted callback details.
    """
    if not transcript:
        return {
            "outcome": "NO_ANSWER",
            "lead_score": 0,
            "intent_score": 0,
            "summary": "No conversation recorded.",
            "next_action": "None",
            "follow_up_required": False,
            "requested_date": None,
            "requested_time": None,
            "requested_time_window": None,
            "timezone": None,
            "reason": "Call did not connect or was empty.",
            "needs_scheduling_confirmation": False
        }

    # Format transcript text
    formatted_turns = []
    for turn in transcript:
        role = turn.get("role", "unknown")
        text = turn.get("text", "")
        formatted_turns.append(f"{role.upper()}: {text}")
    transcript_text = "\n".join(formatted_turns)

    if not current_call_date:
        current_call_date = datetime.utcnow().strftime("%Y-%m-%d, %A")

    api_key = os.getenv("GROQ_API_KEY")
    base_url = "https://api.groq.com/openai/v1"
    model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    
    if not api_key:
        api_key = os.getenv("OPENAI_API_KEY")
        base_url = "https://api.openai.com/v1"
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if not api_key:
        logger.error("No LLM api key found in environment for classification fallback.")
        return {
            "outcome": "UNCLEAR",
            "lead_score": 50,
            "intent_score": 50,
            "summary": "Transcript exists but LLM credentials are missing for classification.",
            "next_action": "Manual review",
            "follow_up_required": True,
            "requested_date": None,
            "requested_time": None,
            "requested_time_window": None,
            "timezone": None,
            "reason": "Missing LLM API key",
            "needs_scheduling_confirmation": True
        }

    system_prompt = f"""
You are an expert AI call outcome classifier. Analyze the provided telephone call transcript between an AI employee and a customer, and classify it.
Today's date and day is: {current_call_date}.

You must return a JSON object with the following fields:
- "outcome": Must be exactly one of: "INTERESTED", "HIGHLY_INTERESTED", "APPOINTMENT_BOOKED", "FOLLOW_UP_REQUESTED", "CALLBACK_REQUESTED", "NOT_INTERESTED", "DO_NOT_CONTACT", "NO_ANSWER", "BUSY", "WRONG_NUMBER", "UNREACHABLE", "UNCLEAR".
  * If the user asks to be removed from the list, stops the call, or says "don't call me again" or "do not contact", set "outcome" to "DO_NOT_CONTACT".
  * If the user booked an appointment, set it to "APPOINTMENT_BOOKED".
  * If the user requested a specific callback or follow-up, set it to "CALLBACK_REQUESTED" or "FOLLOW_UP_REQUESTED".
- "lead_score": An integer from 0 to 100 representing how likely they are to purchase or convert.
- "intent_score": An integer from 0 to 100 representing customer interest/intent level.
- "summary": A brief 1-2 sentence summary of the conversation.
- "next_action": A clear next step (e.g. "Call back on Friday at 4 PM", "Remove from list").
- "follow_up_required": Boolean true/false.
- "requested_date": Confidently resolved date string (YYYY-MM-DD) ONLY if the user explicitly requested a date (e.g. "tomorrow" -> resolve relative to {current_call_date}, "Friday" -> resolve to the upcoming Friday). If they said "call me later" or didn't request a date, output null. NEVER guess.
- "requested_time": Confidently resolved time string (24-hour format HH:MM) ONLY if the user explicitly requested a time (e.g. "at 4 PM" -> "16:00"). If not requested, output null. NEVER guess.
- "requested_time_window": String indicating general time range (e.g. "after 6", "morning", "afternoon") if requested, otherwise null.
- "timezone": The customer's timezone name (e.g. "Asia/Kolkata", "America/New_York") if inferred or requested, otherwise null.
- "reason": Explanation of why you chose this classification.
- "needs_scheduling_confirmation": Set to true if the customer requested a callback but it was ambiguous (e.g. "call me later" or "sometime next week") and you cannot resolve a specific date/time. Set to false if they gave a clear date/time or if no follow-up was requested.

Response MUST be a single raw JSON object. Do NOT wrap in markdown block code ```json...```. Do NOT output anything else.
"""

    try:
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Transcript:\n{transcript_text}"}
            ],
            temperature=0.0,
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content.strip()
        parsed = json.loads(content)
        parsed.setdefault("outcome", "UNCLEAR")
        parsed.setdefault("lead_score", 50)
        parsed.setdefault("intent_score", 50)
        parsed.setdefault("summary", "")
        parsed.setdefault("next_action", "")
        parsed.setdefault("follow_up_required", False)
        parsed.setdefault("requested_date", None)
        parsed.setdefault("requested_time", None)
        parsed.setdefault("requested_time_window", None)
        parsed.setdefault("timezone", None)
        parsed.setdefault("reason", "")
        parsed.setdefault("needs_scheduling_confirmation", False)
        return parsed
    except Exception as e:
        logger.error(f"Error classifying transcript: {e}")
        return {
            "outcome": "UNCLEAR",
            "lead_score": 50,
            "intent_score": 50,
            "summary": "Error during LLM classification processing.",
            "next_action": "Manual review",
            "follow_up_required": True,
            "requested_date": None,
            "requested_time": None,
            "requested_time_window": None,
            "timezone": None,
            "reason": str(e),
            "needs_scheduling_confirmation": True
        }

async def process_call_completion(
    room_name: str,
    phone_number: str,
    duration_seconds: float,
    transcript: List[Dict[str, Any]],
    tenant_id: str,
    agent_id: str,
    campaign_id: str = None,
    contact_id: str = None,
    follow_up_id: str = None
):
    """
    Save call transcript, run LLM classification outcome, compute & debit billing charge, and trigger follow-up & notification automations.
    """
    logger.info(f"Processing call completion for room: {room_name} (phone: {phone_number}, duration: {duration_seconds}s)")
    
    # 1. Update call record with status completed, duration, ended_at
    now_str = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE calls SET status = 'completed', duration_seconds = ?, ended_at = ? WHERE room_name = ? AND organization_id = ?",
            (duration_seconds, now_str, room_name, str(tenant_id))
        )
        await db.commit()

    # 2. Save transcript turns into the transcripts table
    async with aiosqlite.connect(DB_PATH) as db:
        for turn in transcript:
            speaker = turn.get("role", "unknown")
            message = turn.get("text", "")
            tstamp = turn.get("timestamp", 0.0)
            await db.execute(
                "INSERT INTO transcripts (room_name, speaker, message, timestamp, organization_id) VALUES (?, ?, ?, ?, ?)",
                (room_name, speaker, message, tstamp, str(tenant_id))
            )
        await db.commit()

    # 3. Classify transcript using LLM
    classification = await classify_call_transcript(transcript)
    outcome = classification.get("outcome", "UNCLEAR")
    lead_score = classification.get("lead_score", 50)
    intent_score = classification.get("intent_score", 50)
    summary = classification.get("summary", "")
    next_action = classification.get("next_action", "")
    follow_up_required = classification.get("follow_up_required", False)
    req_date = classification.get("requested_date")
    req_time = classification.get("requested_time")
    req_time_window = classification.get("requested_time_window")
    tz = classification.get("timezone") or "UTC"
    reason = classification.get("reason", "")
    needs_confirm = classification.get("needs_scheduling_confirmation", False)

    # 4. Compute and Charge Billing / Credits
    from backend.app.db.database import create_call_usage
    from backend.app.services.wallet_service import charge_voice_usage
    
    phone_number_id = None
    phone_provider = "vobiz"
    dest_country = "IN" if phone_number.startswith("+91") else "US"
    clean_digits = "".join(filter(str.isdigit, phone_number))
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, provider, country FROM phone_numbers WHERE (phone_number LIKE ? OR phone_number LIKE ?) AND organization_id = ?",
                (f"%{clean_digits}", f"%{clean_digits[-10:]}", str(tenant_id))
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    phone_number_id = row["id"]
                    phone_provider = row["provider"]
                    dest_country = row["country"] or dest_country
    except Exception as e:
        logger.warning(f"Error resolving phone details for billing: {e}")

    try:
        usage_rec = await create_call_usage(
            organization_id=tenant_id,
            phone_number_id=phone_number_id,
            agent_id=agent_id,
            call_id=room_name,
            provider=phone_provider,
            duration_seconds=duration_seconds,
            direction="outbound",
            destination_country=dest_country
        )
        customer_charge = usage_rec.get("customer_charge", 0.0)
        await charge_voice_usage(
            organization_id=tenant_id,
            call_id=room_name,
            duration_seconds=duration_seconds,
            customer_charge=customer_charge
        )
        logger.info(f"Successfully billed ₹{customer_charge:.2f} voice usage for org {tenant_id}")
    except Exception as billing_err:
        logger.error(f"Error billing call usage for room {room_name}: {billing_err}")

    # 5. Save classification outcomes to the calls table and update CRM profile
    from backend.app.db.database import update_call_classification_fields
    await update_call_classification_fields(
        call_id=room_name,
        tenant_id=tenant_id,
        outcome=outcome,
        intent_score=intent_score,
        lead_score=lead_score,
        summary=summary,
        next_action=next_action,
        follow_up_required=follow_up_required,
        requested_date=req_date,
        requested_time=req_time,
        requested_time_window=req_time_window,
        timezone=tz,
        reason=reason
    )

    # 6. Update Campaign Lead state if associated
    if campaign_id and contact_id:
        from backend.app.db.database import update_campaign_lead_result
        lead_status = "completed" if outcome in ("INTERESTED", "HIGHLY_INTERESTED", "APPOINTMENT_BOOKED", "CALLBACK_REQUESTED", "FOLLOW_UP_REQUESTED", "CALLBACK") else "failed"
        await update_campaign_lead_result(
            lead_id=contact_id,
            tenant_id=tenant_id,
            status=lead_status,
            disposition=outcome,
            duration_seconds=int(duration_seconds)
        )
        logger.info(f"Updated campaign lead {contact_id} status to {lead_status} (disposition: {outcome})")

    # 7. Log Timeline Event
    from backend.app.services.notification_service import log_timeline_event, trigger_event_automation
    if contact_id:
        await log_timeline_event(
            organization_id=tenant_id,
            contact_id=contact_id,
            event_type="CALL_COMPLETED",
            title="📞 Outbound Call Completed",
            description=f"Duration: {int(duration_seconds)}s. Outcome: {outcome}. Summary: {summary}"
        )

    # 6. Trigger DNC blacklist if outcome == "DO_NOT_CONTACT"
    if outcome == "DO_NOT_CONTACT":
        from backend.app.db.database import update_crm_dnc_status
        await update_crm_dnc_status(tenant_id, phone_number, True)
        await trigger_event_automation(tenant_id, "DO_NOT_CONTACT", {
            "contact_name": contact_id,
            "contact_id": contact_id
        })
        # Cancel all pending follow-ups for this contact
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE follow_ups SET status = 'DO_NOT_CONTACT', updated_at = CURRENT_TIMESTAMP WHERE contact_id = ? AND organization_id = ? AND status IN ('SCHEDULED', 'RESCHEDULED')",
                (str(contact_id), str(tenant_id))
            )
            await db.commit()
        return

    # 7. Auto-schedule Follow-up if requested
    if follow_up_required or outcome in ("CALLBACK_REQUESTED", "FOLLOW_UP_REQUESTED"):
        scheduled_dt = None
        if req_date:
            time_part = req_time or "12:00"
            try:
                scheduled_dt = datetime.strptime(f"{req_date} {time_part}", "%Y-%m-%d %H:%M")
            except Exception:
                scheduled_dt = datetime.utcnow() + timedelta(days=1)
        else:
            scheduled_dt = datetime.utcnow() + timedelta(days=1)
            needs_confirm = True

        scheduled_str = scheduled_dt.isoformat()
        
        # Create follow-up record
        from backend.app.db.database import create_follow_up_record
        fw_rec = await create_follow_up_record(
            contact_id=contact_id,
            organization_id=tenant_id,
            agent_id=agent_id,
            campaign_id=campaign_id,
            source_call_id=room_name,
            scheduled_at=scheduled_str,
            timezone=tz,
            reason=next_action or "Customer requested callback",
            status="SCHEDULED",
            attempt_number=1,
            created_by="AI",
            customer_requested=True
        )

        # Trigger Notification / Automation event
        await trigger_event_automation(tenant_id, "CALLBACK_REQUESTED", {
            "contact_name": contact_id,
            "contact_id": contact_id,
            "scheduled_at": scheduled_str,
            "reason": next_action or "Customer requested callback"
        })

    # 8. Check if appointment was booked
    if outcome == "APPOINTMENT_BOOKED":
        from backend.app.db.database import create_appointment
        appt_date = req_date or (datetime.utcnow() + timedelta(days=1)).strftime("%Y-%m-%d")
        appt_time = req_time or "14:00"
        
        await create_appointment(
            room_name=room_name,
            guest_name=contact_id or "Valued Customer",
            guest_phone=phone_number,
            date=appt_date,
            time=appt_time,
            reason=reason or "AI Employee Outbound Booking",
            tenant_id=tenant_id
        )

        # Get customer email if available
        cust_email = None
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT email FROM crm_profiles WHERE id = ? AND organization_id = ?", (str(contact_id), str(tenant_id))) as cur:
                row = await cur.fetchone()
                if row:
                    cust_email = row["email"]

        # Trigger Notification / Automation event
        await trigger_event_automation(tenant_id, "APPOINTMENT_BOOKED", {
            "contact_name": contact_id,
            "contact_id": contact_id,
            "date": appt_date,
            "time": appt_time,
            "timezone": tz,
            "reason": reason or "AI Employee Outbound Booking",
            "customer_email": cust_email
        })

    # 9. Send general Lead triggers
    if intent_score >= 80:
        await trigger_event_automation(tenant_id, "HIGH_INTENT_LEAD", {
            "contact_name": contact_id,
            "contact_id": contact_id,
            "lead_score": lead_score,
            "summary": summary
        })
    else:
        await trigger_event_automation(tenant_id, "NEW_LEAD", {
            "contact_name": contact_id,
            "contact_id": contact_id,
            "phone_number": phone_number
        })
