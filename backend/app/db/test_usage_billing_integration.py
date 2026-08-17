import asyncio
import sys
import os
import uuid
import jwt
import time
import httpx
import aiosqlite

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from dotenv import load_dotenv
load_dotenv()


from backend.app.main import app
from backend.app.db.database import init_db, DB_PATH, create_call

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def test_usage_billing_integration():
    print("=========================================================")
    print("💰 RUNNING QETA OUTCOME PROCESSING & BILLING INTEGRATION TESTS")
    print("=========================================================\n")
    await init_db()

    # Mock classify_call_transcript to simulate a specific outcome
    # We will simulate: CALLBACK_REQUESTED with follow-up scheduled tomorrow at 4 PM
    async def mock_classify(transcript, current_call_date=None):
        return {
            "outcome": "CALLBACK_REQUESTED",
            "lead_score": 85,
            "intent_score": 90,
            "summary": "Customer requested a callback tomorrow at 4 PM.",
            "next_action": "Call back tomorrow at 4 PM",
            "follow_up_required": True,
            "requested_date": "2026-08-10",
            "requested_time": "16:00",
            "requested_time_window": None,
            "timezone": "Asia/Kolkata",
            "reason": "Customer busy right now.",
            "needs_scheduling_confirmation": False
        }

    from backend.app.services import outcome_classifier
    original_classify = outcome_classifier.classify_call_transcript
    outcome_classifier.classify_call_transcript = mock_classify

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Create unique tenant
        tenant_id = f"org_billing_{uuid.uuid4().hex[:6]}"
        user_id = f"user_billing_{uuid.uuid4().hex[:6]}"
        token = generate_mock_clerk_token(user_id)


        headers = {
            "Authorization": f"Bearer {token}",
            "X-Clerk-User-Id": user_id,
            "X-Clerk-Organization-Id": tenant_id,
            "X-Tenant-ID": tenant_id
        }

        # Sync User
        sync_email = f"billing-{uuid.uuid4().hex[:6]}@camp.com"
        sync_res = await client.post("/api/v1/auth/clerk-sync", headers=headers, json={"clerkUserId": user_id, "email": sync_email})
        tenant_id = sync_res.json()["orgId"]
        headers["X-Clerk-Organization-Id"] = tenant_id
        headers["X-Tenant-ID"] = tenant_id

        # Seed provider connection for the dynamic tenant ID
        from backend.app.core.security import encrypt_data
        import json
        test_creds = json.dumps({"auth_id": "mock_auth_id", "auth_token": "mock_auth_token", "sandbox_mode": True})
        enc_creds = encrypt_data(test_creds)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT OR REPLACE INTO telephony_provider_connections 
                   (id, organization_id, provider, status, encrypted_credentials)
                   VALUES (?, ?, 'vobiz', 'connected', ?)""",
                (f"conn_{str(tenant_id)[:8]}", str(tenant_id), enc_creds)
            )

            await db.commit()



        # 1. Fund Wallet with ₹500
        from backend.app.services.wallet_service import credit, get_balance
        await credit(
            organization_id=str(tenant_id),
            amount=500.0,
            ledger_type="deposit",
            description="Initial deposit"
        )
        print("   ✅ Funded wallet with ₹500.00.")

        # Create mock CRM profile for contact
        contact_id = f"crm_{uuid.uuid4().hex[:6]}"
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM crm_profiles WHERE organization_id = ? OR phone_number = ?", (str(tenant_id), "+919999933333"))
            await db.execute(
                """INSERT INTO crm_profiles (id, organization_id, full_name, phone_number, email, stage)
                   VALUES (?, ?, 'John Billing', '+919999933333', 'john@billing.com', 'lead')""",
                (contact_id, str(tenant_id))
            )
            await db.commit()


        # 2. Setup Call record
        room_name = f"call-billing-test-{uuid.uuid4().hex[:4]}"
        await create_call(
            room_name=room_name,
            phone_number="+919999933333",
            voice="aura-asteria-en",
            model="groq",
            tenant_id=tenant_id,
            agent_id="agent_sarah_123",
            is_test_call=0
        )

        mock_transcript = [
            {"role": "agent", "text": "Hello, I am Sarah from ABC Corp. Is this a good time to talk?", "timestamp": 1.0},
            {"role": "user", "text": "Hi, I am currently in a meeting, please call me tomorrow at 4 PM.", "timestamp": 6.5}
        ]

        # 3. Trigger completion (lasts 90 seconds = 1.5 minutes)
        # Default outbound rate for India is ₹4.00/minute.
        # Cost = 1.5 minutes * ₹4.00 = ₹6.00.
        print("   🔍 Simulating call completion processing...")
        from backend.app.services.outcome_classifier import process_call_completion
        await process_call_completion(
            room_name=room_name,
            phone_number="+919999933333",
            duration_seconds=90.0,
            transcript=mock_transcript,
            tenant_id=tenant_id,
            agent_id="agent_sarah_123",
            contact_id=contact_id
        )

        # 4. Assertions
        # Wallet Balance check
        wallet_info = await get_balance(tenant_id)
        balance = wallet_info["balance"]
        expected_balance = 500.0 - 6.0
        assert balance == expected_balance, f"Expected balance {expected_balance}, got {balance}"
        print(f"   ✅ Wallet successfully debited! Current balance: ₹{balance:.2f} (Expected: ₹{expected_balance:.2f})")

        # Transcript table check
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM transcripts WHERE room_name = ?", (room_name,)) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
                assert len(rows) == 2, f"Expected 2 transcript rows, got {len(rows)}"
        print("   ✅ Transcript turns written to DB transcripts table successfully.")

        # Call classification fields check
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT outcome, intent_score, lead_score, summary FROM calls WHERE room_name = ?", (room_name,)) as cur:
                row = await cur.fetchone()
                assert row["outcome"] == "CALLBACK_REQUESTED"
                assert row["intent_score"] == 90
                assert row["lead_score"] == 85
        print("   ✅ Call classification fields correctly populated in calls database.")

        # Follow-up Scheduled check
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM follow_ups WHERE contact_id = ? AND organization_id = ?", (contact_id, str(tenant_id))) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
                assert len(rows) == 1, f"Expected 1 follow_up record, got {len(rows)}"
                fup = rows[0]
                assert fup["status"] == "SCHEDULED"
                assert "2026-08-10T16:00:00" in fup["scheduled_at"]
        print("   ✅ Future follow-up scheduled dynamically in database follow_ups table.")

    # Restore original classify function
    outcome_classifier.classify_call_transcript = original_classify

    print("\n=========================================================")
    print("🎉 ALL OUTCOME PROCESSING & BILLING TESTS PASSED 100%!")
    print("=========================================================")

if __name__ == "__main__":
    asyncio.run(test_usage_billing_integration())
