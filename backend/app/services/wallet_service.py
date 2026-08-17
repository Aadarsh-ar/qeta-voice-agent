"""
wallet_service.py — Qeta Wallet / Ledger Architecture.

Every balance mutation writes an immutable ledger entry.
Balance is never mutated without a corresponding ledger entry.
Idempotency keys prevent duplicate charges.

Ledger types:
  CREDIT_PURCHASE   — customer adds credits
  VOICE_USAGE       — per-call voice charge
  AI_USAGE          — per-minute AI processing
  PHONE_NUMBER      — monthly number rental
  SUBSCRIPTION      — Qeta plan subscription
  REFUND            — credit back to customer
  ADJUSTMENT        — admin-issued manual adjustment
  PROVISIONING_REFUND — refund on provisioning failure
"""
import uuid
import logging
import aiosqlite
from datetime import datetime
from typing import Dict, Any, List, Optional

from backend.app.db.database import DB_PATH

logger = logging.getLogger("wallet_service")

# Ledger types (never expose VOICE_USAGE/AI_USAGE provider cost to customer)
TYPE_CREDIT_PURCHASE = "CREDIT_PURCHASE"
TYPE_VOICE_USAGE = "VOICE_USAGE"
TYPE_AI_USAGE = "AI_USAGE"
TYPE_PHONE_NUMBER = "PHONE_NUMBER"
TYPE_SUBSCRIPTION = "SUBSCRIPTION"
TYPE_REFUND = "REFUND"
TYPE_ADJUSTMENT = "ADJUSTMENT"
TYPE_PROVISIONING_REFUND = "PROVISIONING_REFUND"


async def _ensure_wallet(organization_id: str) -> Dict[str, Any]:
    """Get or create the org wallet atomically."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM org_wallets WHERE organization_id = ?",
            (str(organization_id),)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
        
        wallet_id = f"wal_{uuid.uuid4().hex[:10]}"
        await db.execute(
            """INSERT INTO org_wallets (id, organization_id, balance, currency)
               VALUES (?, ?, 0.0, 'INR')""",
            (wallet_id, str(organization_id))
        )
        await db.commit()
        return {"id": wallet_id, "organization_id": organization_id, "balance": 0.0, "currency": "INR",
                "auto_recharge_enabled": 0, "auto_recharge_threshold": 300.0, "auto_recharge_amount": 1000.0}


async def get_balance(organization_id: str) -> Dict[str, Any]:
    """Get the current wallet balance for an organization."""
    wallet = await _ensure_wallet(organization_id)
    return {
        "balance": round(wallet["balance"], 2),
        "currency": wallet.get("currency", "INR"),
        "auto_recharge_enabled": bool(wallet.get("auto_recharge_enabled", 0)),
        "auto_recharge_threshold": wallet.get("auto_recharge_threshold", 300.0),
        "auto_recharge_amount": wallet.get("auto_recharge_amount", 1000.0),
    }


async def credit(
    organization_id: str,
    amount: float,
    ledger_type: str,
    description: str,
    reference_id: Optional[str] = None,
    reference_type: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    source: str = "system"
) -> Dict[str, Any]:
    """
    Credit the org wallet and write an immutable ledger entry.
    Idempotency key prevents duplicate credits.
    """
    if amount <= 0:
        raise ValueError("Credit amount must be positive")
    
    if idempotency_key:
        # Check idempotency — return existing entry if already processed
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM ledger_entries WHERE idempotency_key = ?",
                (idempotency_key,)
            ) as cursor:
                existing = await cursor.fetchone()
                if existing:
                    logger.info(f"Duplicate credit request for idempotency_key={idempotency_key}, returning existing entry")
                    return dict(existing)
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        # Read current balance
        async with db.execute(
            "SELECT balance FROM org_wallets WHERE organization_id = ?",
            (str(organization_id),)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                await _ensure_wallet(organization_id)
                balance_before = 0.0
            else:
                balance_before = row["balance"]
        
        balance_after = round(balance_before + amount, 2)
        
        # Update wallet balance
        await db.execute(
            "UPDATE org_wallets SET balance = ?, updated_at = CURRENT_TIMESTAMP WHERE organization_id = ?",
            (balance_after, str(organization_id))
        )
        
        # Write immutable ledger entry
        entry_id = f"led_{uuid.uuid4().hex[:12]}"
        await db.execute(
            """INSERT INTO ledger_entries 
               (id, organization_id, type, amount, currency, balance_before, balance_after,
                description, reference_id, reference_type, idempotency_key, source)
               VALUES (?, ?, ?, ?, 'INR', ?, ?, ?, ?, ?, ?, ?)""",
            (entry_id, str(organization_id), ledger_type, amount, balance_before, balance_after,
             description, reference_id, reference_type, idempotency_key, source)
        )
        await db.commit()
        
        logger.info(f"CREDIT org={organization_id} amount={amount} type={ledger_type} new_balance={balance_after}")
        return {
            "id": entry_id,
            "organization_id": organization_id,
            "type": ledger_type,
            "amount": amount,
            "balance_before": balance_before,
            "balance_after": balance_after,
            "description": description,
        }


async def debit(
    organization_id: str,
    amount: float,
    ledger_type: str,
    description: str,
    reference_id: Optional[str] = None,
    reference_type: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    source: str = "system"
) -> Dict[str, Any]:
    """
    Debit the org wallet and write an immutable ledger entry.
    Raises InsufficientFundsError if balance is too low.
    Idempotency key prevents duplicate charges.
    """
    if amount <= 0:
        raise ValueError("Debit amount must be positive")
    
    if idempotency_key:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM ledger_entries WHERE idempotency_key = ?",
                (idempotency_key,)
            ) as cursor:
                existing = await cursor.fetchone()
                if existing:
                    return dict(existing)
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT balance FROM org_wallets WHERE organization_id = ?",
            (str(organization_id),)
        ) as cursor:
            row = await cursor.fetchone()
            balance_before = row["balance"] if row else 0.0
        
        if balance_before < amount:
            raise InsufficientFundsError(
                f"Insufficient balance. Required: ₹{amount:.2f}, Available: ₹{balance_before:.2f}"
            )
        
        balance_after = round(balance_before - amount, 2)
        
        await db.execute(
            "UPDATE org_wallets SET balance = ?, updated_at = CURRENT_TIMESTAMP WHERE organization_id = ?",
            (balance_after, str(organization_id))
        )
        
        entry_id = f"led_{uuid.uuid4().hex[:12]}"
        await db.execute(
            """INSERT INTO ledger_entries 
               (id, organization_id, type, amount, currency, balance_before, balance_after,
                description, reference_id, reference_type, idempotency_key, source)
               VALUES (?, ?, ?, ?, 'INR', ?, ?, ?, ?, ?, ?, ?)""",
            (entry_id, str(organization_id), ledger_type, -amount, balance_before, balance_after,
             description, reference_id, reference_type, idempotency_key, source)
        )
        await db.commit()
        
        logger.info(f"DEBIT org={organization_id} amount={amount} type={ledger_type} new_balance={balance_after}")
        return {
            "id": entry_id,
            "organization_id": organization_id,
            "type": ledger_type,
            "amount": -amount,
            "balance_before": balance_before,
            "balance_after": balance_after,
            "description": description,
        }


async def get_ledger(
    organization_id: str,
    limit: int = 50,
    offset: int = 0,
    ledger_type: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Get immutable ledger history for an organization.
    Strictly org-isolated. Provider cost fields are never included.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM ledger_entries WHERE organization_id = ?"
        params: list = [str(organization_id)]
        if ledger_type:
            query += " AND type = ?"
            params.append(ledger_type)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        async with db.execute(query, params) as cursor:
            rows = [dict(r) for r in await cursor.fetchall()]
    return rows


async def get_usage_summary(organization_id: str) -> Dict[str, Any]:
    """
    Get usage summary for an organization.
    Never includes provider_cost or provider_monthly_cost.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        # Voice usage
        async with db.execute(
            """SELECT 
               COUNT(*) as call_count,
               COALESCE(SUM(duration_seconds), 0) as total_seconds,
               COALESCE(SUM(customer_charge), 0) as voice_charges
               FROM call_usage WHERE organization_id = ?""",
            (str(organization_id),)
        ) as cursor:
            usage_row = dict(await cursor.fetchone())
        
        # Phone number charges from ledger
        async with db.execute(
            "SELECT COALESCE(SUM(ABS(amount)), 0) as number_charges FROM ledger_entries WHERE organization_id = ? AND type = ?",
            (str(organization_id), TYPE_PHONE_NUMBER)
        ) as cursor:
            num_row = await cursor.fetchone()
            number_charges = num_row[0] if num_row else 0.0
        
        # AI usage from ledger
        async with db.execute(
            "SELECT COALESCE(SUM(ABS(amount)), 0) as ai_charges FROM ledger_entries WHERE organization_id = ? AND type = ?",
            (str(organization_id), TYPE_AI_USAGE)
        ) as cursor:
            ai_row = await cursor.fetchone()
            ai_charges = ai_row[0] if ai_row else 0.0
        
        # Active numbers
        async with db.execute(
            """SELECT phone_number, qeta_price_monthly, currency, next_billing_at
               FROM phone_numbers WHERE organization_id = ? AND status = 'active'""",
            (str(organization_id),)
        ) as cursor:
            numbers = [dict(r) for r in await cursor.fetchall()]
    
    total_minutes = usage_row["total_seconds"] / 60.0
    return {
        "calls": {
            "count": usage_row["call_count"],
            "total_minutes": round(total_minutes, 2),
            "charge": round(usage_row["voice_charges"], 2),
            "currency": "INR"
        },
        "ai_usage": {
            "charge": round(ai_charges, 2),
            "currency": "INR"
        },
        "phone_numbers": {
            "charge": round(number_charges, 2),
            "active_numbers": numbers,
            "currency": "INR"
        }
    }


async def configure_auto_recharge(
    organization_id: str,
    enabled: bool,
    threshold: float,
    recharge_amount: float
) -> Dict[str, Any]:
    """Configure auto-recharge settings for an organization."""
    await _ensure_wallet(organization_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE org_wallets 
               SET auto_recharge_enabled = ?, auto_recharge_threshold = ?, auto_recharge_amount = ?,
                   updated_at = CURRENT_TIMESTAMP
               WHERE organization_id = ?""",
            (1 if enabled else 0, threshold, recharge_amount, str(organization_id))
        )
        await db.commit()
    return await get_balance(organization_id)


async def trigger_auto_recharge_if_needed(organization_id: str) -> bool:
    """
    Check if auto-recharge is needed and perform it if so.
    Idempotent: won't double-charge within the same minute.
    Returns True if recharge was performed.
    """
    wallet = await _ensure_wallet(organization_id)
    if not wallet.get("auto_recharge_enabled"):
        return False
    
    balance = wallet.get("balance", 0.0)
    threshold = wallet.get("auto_recharge_threshold", 300.0)
    amount = wallet.get("auto_recharge_amount", 1000.0)
    
    if balance > threshold:
        return False
    
    # Use minute-level idempotency to prevent duplicate recharges
    from datetime import datetime
    minute_key = f"auto_recharge_{organization_id}_{datetime.utcnow().strftime('%Y%m%d%H%M')}"
    
    try:
        await credit(
            organization_id=organization_id,
            amount=amount,
            ledger_type=TYPE_CREDIT_PURCHASE,
            description=f"Auto-recharge: ₹{amount:.0f} (balance was ₹{balance:.0f})",
            idempotency_key=minute_key,
            source="auto_recharge"
        )
        logger.info(f"Auto-recharge performed for org={organization_id} amount={amount}")
        return True
    except Exception as e:
        logger.error(f"Auto-recharge failed for org={organization_id}: {e}")
        return False


async def charge_voice_usage(
    organization_id: str,
    call_id: str,
    duration_seconds: float,
    customer_charge: float,
    currency: str = "INR"
) -> None:
    """
    Charge voice usage to the org wallet.
    Deducts from wallet and writes ledger entry.
    Never exposes provider cost.
    """
    if customer_charge <= 0:
        return
    
    minutes = duration_seconds / 60.0
    idempotency_key = f"voice_{call_id}"
    try:
        await debit(
            organization_id=organization_id,
            amount=customer_charge,
            ledger_type=TYPE_VOICE_USAGE,
            description=f"Voice call charge: {minutes:.1f} min",
            reference_id=call_id,
            reference_type="call",
            idempotency_key=idempotency_key,
            source="call_completion"
        )
    except InsufficientFundsError:
        logger.warning(f"Insufficient funds for voice usage charge org={organization_id} call={call_id}")
    
    # Trigger auto-recharge check
    await trigger_auto_recharge_if_needed(organization_id)


class InsufficientFundsError(Exception):
    """Raised when a wallet debit would result in negative balance."""
    pass
