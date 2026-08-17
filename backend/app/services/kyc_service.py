"""
kyc_service.py — Organization-level eKYC verification service.

KYC belongs to the organization, not the individual user.
Documents are NEVER cross-tenant accessible.
Status machine: NOT_STARTED → IN_PROGRESS → SUBMITTED → UNDER_REVIEW → VERIFIED / REJECTED / EXPIRED
"""
import os
import uuid
import logging
import aiosqlite
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from backend.app.db.database import DB_PATH

logger = logging.getLogger("kyc_service")

# KYC statuses
KYC_NOT_STARTED = "NOT_STARTED"
KYC_IN_PROGRESS = "IN_PROGRESS"
KYC_SUBMITTED = "SUBMITTED"
KYC_UNDER_REVIEW = "UNDER_REVIEW"
KYC_VERIFIED = "VERIFIED"
KYC_REJECTED = "REJECTED"
KYC_EXPIRED = "EXPIRED"

# Configurable document types per country
DOCUMENT_TYPES_BY_COUNTRY: Dict[str, List[Dict[str, str]]] = {
    "IN": [
        {"id": "gst_certificate", "label": "GST Registration Certificate", "description": "For GST-registered businesses"},
        {"id": "cin", "label": "Company Incorporation Certificate (CIN)", "description": "For registered companies"},
        {"id": "pan_card", "label": "PAN Card (Business)", "description": "Business PAN card"},
        {"id": "udyam_certificate", "label": "Udyam Registration Certificate", "description": "For MSMEs"},
        {"id": "shop_act_license", "label": "Shop and Establishment License", "description": "For local businesses"},
        {"id": "aadhar_proprietor", "label": "Proprietor Aadhaar (Sole Proprietorship)", "description": "For sole proprietors"},
    ],
    "US": [
        {"id": "ein_letter", "label": "EIN Confirmation Letter", "description": "IRS Employer Identification Number letter"},
        {"id": "articles_of_incorporation", "label": "Articles of Incorporation", "description": "State-filed incorporation documents"},
        {"id": "business_license", "label": "Business License", "description": "Local business license"},
    ],
    "DEFAULT": [
        {"id": "business_license", "label": "Business License / Registration", "description": "Government-issued business registration"},
        {"id": "tax_id", "label": "Tax ID / VAT Number Document", "description": "Tax identification document"},
        {"id": "bank_statement", "label": "Business Bank Statement", "description": "Recent bank statement with business name"},
    ]
}

def get_required_documents(country: str) -> List[Dict[str, str]]:
    """Return configurable document types for the given country."""
    return DOCUMENT_TYPES_BY_COUNTRY.get(country.upper(), DOCUMENT_TYPES_BY_COUNTRY["DEFAULT"])


async def _ensure_kyc_record(organization_id: str) -> Dict[str, Any]:
    """Get existing or create a default KYC record for the org."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM org_kyc WHERE organization_id = ?",
            (str(organization_id),)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
        
        # Create NOT_STARTED record
        kyc_id = f"kyc_{uuid.uuid4().hex[:10]}"
        await db.execute(
            """INSERT INTO org_kyc (id, organization_id, status)
               VALUES (?, ?, ?)""",
            (kyc_id, str(organization_id), KYC_NOT_STARTED)
        )
        await db.commit()
        return {"id": kyc_id, "organization_id": organization_id, "status": KYC_NOT_STARTED}


async def get_kyc_status(organization_id: str) -> Dict[str, Any]:
    """
    Get the KYC status for an organization.
    Strictly org-isolated — never returns data for another org.
    """
    record = await _ensure_kyc_record(organization_id)
    # Strip any internal fields before returning to customer, but expose widget_url
    return {
        "id": record.get("id"),
        "status": record.get("status", KYC_NOT_STARTED),
        "business_name": record.get("business_name"),
        "business_type": record.get("business_type"),
        "country": record.get("country"),
        "document_type": record.get("document_type"),
        "rejection_reason": record.get("rejection_reason") if record.get("status") == KYC_REJECTED else None,
        "submitted_at": record.get("submitted_at"),
        "verified_at": record.get("verified_at"),
        "expires_at": record.get("expires_at"),
        "widget_url": record.get("widget_url"),
        "kyc_reference_id": record.get("kyc_reference_id"),
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
    }


async def start_kyc(organization_id: str, business_name: str, business_type: str, country: str) -> Dict[str, Any]:
    """
    Begin the KYC process for an organization.
    Moves from NOT_STARTED → IN_PROGRESS.
    """
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        record = await _ensure_kyc_record(organization_id)
        if record.get("status") == KYC_VERIFIED:
            return {"status": KYC_VERIFIED, "message": "Organization is already verified."}
        
        await db.execute(
            """UPDATE org_kyc 
               SET status = ?, business_name = ?, business_type = ?, country = ?, updated_at = ?
               WHERE organization_id = ?""",
            (KYC_IN_PROGRESS, business_name, business_type, country.upper(), now, str(organization_id))
        )
        # Also update organizations table
        await db.execute(
            "UPDATE organizations SET kyc_status = ? WHERE id = ?",
            (KYC_IN_PROGRESS, str(organization_id))
        )
        await db.commit()
    return await get_kyc_status(organization_id)


async def start_hosted_kyc_session(
    organization_id: str,
    business_name: str,
    business_type: str,
    country: str,
    email: str,
    redirect_url: str,
    webhook_url: str
) -> Dict[str, Any]:
    """
    Overhaul to create a real sub-account and initiate Vobiz hosted KYC.
    """
    from backend.app.services.telephony_provider import get_telephony_provider
    provider = await get_telephony_provider(organization_id)

    
    # 1. Ensure KYC record exists
    record = await _ensure_kyc_record(organization_id)
    sub_auth_id = record.get("vobiz_sub_account_id")
    sub_auth_token = record.get("vobiz_sub_account_token")
    
    # 2. If Vobiz sub-account doesn't exist, create it
    if not sub_auth_id or not sub_auth_token:
        logger.info(f"Creating Vobiz sub-account for org {organization_id}")
        sub_res = await provider.create_vobiz_sub_account(
            org_name=business_name,
            email=email,
            business_type=business_type
        )
        sub_auth_id = sub_res["auth_id"]
        sub_auth_token = sub_res["auth_token"]
        
        # Save credentials to DB
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """UPDATE org_kyc 
                   SET vobiz_sub_account_id = ?, vobiz_sub_account_token = ?
                   WHERE organization_id = ?""",
                (sub_auth_id, sub_auth_token, str(organization_id))
            )
            await db.commit()

    # 3. Create Vobiz KYC session (returns redirect widget URL)
    logger.info(f"Initiating Vobiz KYC session for subaccount {sub_auth_id}")
    session_res = await provider.create_kyc_session(
        sub_auth_id=sub_auth_id,
        redirect_url=redirect_url,
        webhook_url=webhook_url
    )
    widget_url = session_res["widget_url"]
    session_id = session_res["session_id"]
    
    # 4. Update org_kyc table with session parameters
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE org_kyc 
               SET status = ?, business_name = ?, business_type = ?, country = ?, 
                   kyc_provider = ?, kyc_reference_id = ?, widget_url = ?, updated_at = ?
               WHERE organization_id = ?""",
            (
                KYC_SUBMITTED, business_name, business_type, country.upper(),
                "vobiz", session_id, widget_url, now, str(organization_id)
            )
        )
        await db.execute(
            "UPDATE organizations SET kyc_status = ? WHERE id = ?",
            (KYC_SUBMITTED, str(organization_id))
        )
        await db.commit()
        
    return {
        "success": True,
        "widget_url": widget_url,
        "kyc_reference_id": session_id,
        "status": KYC_SUBMITTED
    }



async def submit_kyc_document(
    organization_id: str,
    document_type: str,
    document_number: str,
    document_path: str,
    country: str,
    business_name: str,
    business_type: str
) -> Dict[str, Any]:
    """
    Submit KYC documents for review.
    Moves from IN_PROGRESS → SUBMITTED.
    Document path is stored server-side only; never exposed cross-tenant.
    """
    # Validate document type is acceptable for country
    valid_types = [d["id"] for d in get_required_documents(country)]
    if document_type not in valid_types:
        raise ValueError(f"Document type '{document_type}' is not accepted for country '{country}'. Valid types: {valid_types}")
    
    now = datetime.utcnow().isoformat()
    await _ensure_kyc_record(organization_id)
    
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE org_kyc 
               SET status = ?, document_type = ?, document_number = ?, document_path = ?,
                   document_uploaded_at = ?, submitted_at = ?, country = ?,
                   business_name = ?, business_type = ?, updated_at = ?
               WHERE organization_id = ?""",
            (
                KYC_SUBMITTED, document_type, document_number, document_path,
                now, now, country.upper(),
                business_name, business_type, now, str(organization_id)
            )
        )
        await db.execute(
            "UPDATE organizations SET kyc_status = ? WHERE id = ?",
            (KYC_SUBMITTED, str(organization_id))
        )
        await db.commit()
    
    logger.info(f"KYC submitted for org {organization_id}, doc_type={document_type}")
    return await get_kyc_status(organization_id)


async def admin_approve_kyc(organization_id: str, reviewer_notes: str = None) -> Dict[str, Any]:
    """
    Admin-only: approve KYC for an organization.
    Moves to VERIFIED. Sets expiry to 2 years from now.
    """
    now = datetime.utcnow()
    expires = (now + timedelta(days=730)).isoformat()
    now_str = now.isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE org_kyc 
               SET status = ?, reviewed_at = ?, verified_at = ?, expires_at = ?,
                   reviewer_notes = ?, rejection_reason = NULL, updated_at = ?
               WHERE organization_id = ?""",
            (KYC_VERIFIED, now_str, now_str, expires, reviewer_notes, now_str, str(organization_id))
        )
        await db.execute(
            "UPDATE organizations SET kyc_status = ? WHERE id = ?",
            (KYC_VERIFIED, str(organization_id))
        )
        await db.commit()
    logger.info(f"KYC APPROVED for org {organization_id}")
    return await get_kyc_status(organization_id)


async def admin_reject_kyc(organization_id: str, rejection_reason: str, reviewer_notes: str = None) -> Dict[str, Any]:
    """
    Admin-only: reject KYC for an organization.
    Moves to REJECTED. Customer must re-submit.
    """
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE org_kyc 
               SET status = ?, reviewed_at = ?, rejection_reason = ?,
                   reviewer_notes = ?, verified_at = NULL, updated_at = ?
               WHERE organization_id = ?""",
            (KYC_REJECTED, now, rejection_reason, reviewer_notes, now, str(organization_id))
        )
        await db.execute(
            "UPDATE organizations SET kyc_status = ? WHERE id = ?",
            (KYC_REJECTED, str(organization_id))
        )
        await db.commit()
    logger.info(f"KYC REJECTED for org {organization_id}: {rejection_reason}")
    return await get_kyc_status(organization_id)


async def is_kyc_verified(organization_id: str) -> bool:
    """Check if an organization has verified KYC status."""
    record = await _ensure_kyc_record(organization_id)
    return record.get("status") == KYC_VERIFIED


async def get_all_kyc_records_admin() -> List[Dict[str, Any]]:
    """
    Admin-only: retrieve all KYC records across organizations.
    Never accessible to customer endpoints.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM org_kyc ORDER BY updated_at DESC") as cursor:
            return [dict(r) for r in await cursor.fetchall()]
