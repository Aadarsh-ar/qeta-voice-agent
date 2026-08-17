import logging
from typing import Dict, Any, Optional
from backend.app.db.database import (
    create_or_update_crm_profile,
    add_crm_activity_record,
    get_crm_profiles_for_tenant
)

logger = logging.getLogger("crm_service")

class CRMService:
    async def auto_sync_call_to_crm(
        self,
        tenant_id: str,
        phone_number: str,
        full_name: Optional[str] = None,
        company_name: Optional[str] = None,
        call_summary: Optional[str] = None,
        duration_seconds: int = 0,
        disposition: Optional[str] = None
    ) -> Dict[str, Any]:
        """Automatically create/update CRM profile and log voice call activity."""
        # Calculate lead score
        score = 20
        if duration_seconds > 60:
            score += 30
        if duration_seconds > 180:
            score += 30
        if disposition in ("booked", "interested", "demo_scheduled"):
            score += 20

        # Map initial stage
        stage = "contacted"
        if disposition in ("booked", "demo_scheduled"):
            stage = "demo_scheduled"
        elif disposition == "interested":
            stage = "negotiation"

        profile = await create_or_update_crm_profile(
            tenant_id=tenant_id,
            phone_number=phone_number,
            full_name=full_name,
            company_name=company_name,
            stage=stage,
            lead_score=score,
            memory_summary=call_summary or f"Voice session completed ({duration_seconds}s, disposition: {disposition or 'completed'})."
        )

        await add_crm_activity_record(
            tenant_id=tenant_id,
            crm_profile_id=profile["id"],
            activity_type="voice_call",
            title=f"AI Voice Call ({duration_seconds}s)",
            description=call_summary or f"Disposition: {disposition or 'Completed'}"
        )

        logger.info(f"Auto-synced CRM profile {profile['id']} for phone {phone_number}")
        return profile

crm_service = CRMService()
