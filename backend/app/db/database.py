import os
import aiosqlite
import asyncpg
from datetime import datetime
from typing import Optional, Dict, List, Any
import uuid
import json
import logging
from config import POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT

logger = logging.getLogger("database")

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "database.db"))
DEFAULT_TENANT_ID = 'd3b07384-d113-4ec8-a5f1-841804180418'

pg_pool = None
_pg_pool_failed = False
_db_initialized = False

async def get_pg_pool():
    global pg_pool, _pg_pool_failed
    if _pg_pool_failed:
        return None
    if pg_pool is not None:
        return pg_pool
    
    # Fast TCP port check to prevent 2.0s asyncpg timeout in local dev environments where PG is not running
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.1) # 100ms
        s.connect((POSTGRES_HOST, int(POSTGRES_PORT)))
        s.close()
    except Exception:
        logger.warning("PostgreSQL port is closed or unreachable. Instantly falling back to SQLite.")
        _pg_pool_failed = True
        return None

    try:
        pg_pool = await asyncpg.create_pool(
            user=POSTGRES_USER,
            password=POSTGRES_PASSWORD,
            database=POSTGRES_DB,
            host=POSTGRES_HOST,
            port=int(POSTGRES_PORT),
            min_size=2,
            max_size=10,
            command_timeout=2.0,
            timeout=2.0
        )
        logger.info("Successfully established connection to PostgreSQL pool.")
        return pg_pool
    except Exception as e:
        logger.warning(f"PostgreSQL connection failed: {e}. Caching connection failure and falling back to SQLite.")
        _pg_pool_failed = True
        return None

async def init_db():
    """Asynchronously initialize database tables for SQLite and PostgreSQL."""
    global _db_initialized
    if _db_initialized:
        return
    # 1. Initialize SQLite fallback
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS calls (
                id TEXT PRIMARY KEY,
                room_name TEXT UNIQUE NOT NULL,
                phone_number TEXT NOT NULL,
                status TEXT DEFAULT 'initiated',
                duration_seconds REAL DEFAULT 0,
                voice_used TEXT,
                model_used TEXT,
                started_at TEXT,
                ended_at TEXT,
                organization_id TEXT DEFAULT 'org_default_clerk'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS transcripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_name TEXT NOT NULL,
                speaker TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp REAL NOT NULL,
                organization_id TEXT DEFAULT 'org_default_clerk'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL DEFAULT 'org_default_clerk',
                name TEXT NOT NULL,
                description TEXT,
                purpose TEXT DEFAULT 'Receptionist',
                status TEXT DEFAULT 'Draft',
                language TEXT DEFAULT 'en-US',
                voice_provider TEXT DEFAULT 'deepgram',
                voice_id TEXT DEFAULT 'aura-asteria-en',
                greeting_message TEXT,
                system_prompt TEXT NOT NULL,
                created_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_active_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                user_id TEXT,
                agent_id TEXT,
                event TEXT NOT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT DEFAULT '{}'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY, -- Stores Clerk User ID
                email TEXT UNIQUE NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS organizations (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                company_description TEXT,
                company_notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS organization_members (
                id TEXT PRIMARY KEY,
                org_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT DEFAULT 'owner',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(org_id, user_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_name TEXT NOT NULL,
                guest_name TEXT NOT NULL,
                guest_phone TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                reason TEXT,
                created_at TEXT NOT NULL,
                organization_id TEXT DEFAULT 'org_default_clerk'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS campaign_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone_number TEXT NOT NULL,
                prompt TEXT,
                model TEXT,
                voice TEXT,
                agent_id TEXT,
                status TEXT DEFAULT 'pending',
                attempts INTEGER DEFAULT 0,
                next_retry TEXT,
                created_at TEXT NOT NULL,
                organization_id TEXT DEFAULT 'org_default_clerk'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                flow_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                organization_id TEXT DEFAULT 'org_default_clerk'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS crm_profiles (
                id TEXT PRIMARY KEY,
                phone_number TEXT NOT NULL,
                email TEXT,
                full_name TEXT,
                lead_score INTEGER DEFAULT 0,
                stage TEXT DEFAULT 'lead',
                memory_summary TEXT,
                custom_fields TEXT DEFAULT '{}',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                organization_id TEXT DEFAULT 'org_default_clerk',
                UNIQUE (organization_id, phone_number)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS phone_numbers (
                id TEXT PRIMARY KEY,
                phone_number TEXT UNIQUE NOT NULL,
                friendly_name TEXT,
                provider TEXT,
                assigned_agent_id TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                organization_id TEXT DEFAULT 'org_default_clerk',
                provider_cost_monthly REAL,
                qeta_price_monthly REAL,
                setup_cost REAL DEFAULT 0,
                currency TEXT DEFAULT 'INR',
                kyc_status TEXT DEFAULT 'APPROVED',
                kyc_documents TEXT DEFAULT '[]'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS telephony_provider_connections (
                id TEXT PRIMARY KEY,
                organization_id TEXT UNIQUE NOT NULL,
                provider TEXT NOT NULL,
                status TEXT DEFAULT 'disconnected',
                encrypted_credentials TEXT,
                last_verified_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_documents (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_url_or_path TEXT,
                file_size INTEGER DEFAULT 0,
                page_count INTEGER DEFAULT 1,
                chunk_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'queued',
                error_message TEXT,
                uploaded_by TEXT,
                version INTEGER DEFAULT 1,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_indexed_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_versions (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                file_name TEXT,
                content_hash TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                page_number INTEGER DEFAULT 1,
                metadata TEXT DEFAULT '{}',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS embedding_jobs (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                job_type TEXT DEFAULT 'index',
                status TEXT DEFAULT 'queued',
                progress_pct INTEGER DEFAULT 0,
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS website_crawls (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                base_url TEXT NOT NULL,
                pages_crawled INTEGER DEFAULT 0,
                pages_indexed INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS manual_notes (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_search_logs (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                user_id TEXT,
                query TEXT NOT NULL,
                results_count INTEGER DEFAULT 0,
                top_score REAL DEFAULT 0.0,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS campaigns (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                name TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                caller_phone_number TEXT,
                concurrency_limit INTEGER DEFAULT 5,
                max_retries INTEGER DEFAULT 2,
                status TEXT DEFAULT 'draft',
                total_leads INTEGER DEFAULT 0,
                completed_leads INTEGER DEFAULT 0,
                successful_calls INTEGER DEFAULT 0,
                failed_calls INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS crm_profiles (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                email TEXT,
                full_name TEXT,
                company_name TEXT,
                lead_score INTEGER DEFAULT 0,
                stage TEXT DEFAULT 'lead',
                memory_summary TEXT,
                custom_fields TEXT DEFAULT '{}',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(organization_id, phone_number)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS crm_activities (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                crm_profile_id TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS phone_numbers (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number TEXT UNIQUE NOT NULL,
                friendly_name TEXT,
                provider TEXT DEFAULT 'twilio',
                assigned_agent_id TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sip_trunks (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                name TEXT NOT NULL,
                outbound_address TEXT NOT NULL,
                username TEXT,
                auth_realm TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id TEXT PRIMARY KEY,
                organization_id TEXT,
                tenant_id TEXT,
                room_name TEXT NOT NULL,
                turn_id TEXT,
                ttft_ms REAL,
                tts_ms REAL,
                stt_ms REAL DEFAULT 0.0,
                llm_ms REAL DEFAULT 0.0,
                tts_synthesis_ms REAL DEFAULT 0.0,
                vad_ms REAL DEFAULT 0.0,
                interrupted INTEGER DEFAULT 0,
                error_occurred INTEGER DEFAULT 0,
                timestamp TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS agent_health_audits (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                overall_score INTEGER NOT NULL,
                knowledge_score INTEGER DEFAULT 0,
                latency_score INTEGER DEFAULT 0,
                accuracy_score INTEGER DEFAULT 0,
                audit_report TEXT DEFAULT '{}',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS dnc_suppression_list (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                reason TEXT DEFAULT 'opt_out',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(organization_id, phone_number)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                name TEXT NOT NULL,
                key_hash TEXT NOT NULL,
                key_prefix TEXT NOT NULL,
                scopes TEXT DEFAULT 'agents:read,calls:read,contacts:read',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_used_at TEXT,
                UNIQUE(organization_id, key_prefix)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                appointment_id TEXT,
                external_event_id TEXT,
                provider TEXT DEFAULT 'google',
                calendar_id TEXT DEFAULT 'primary',
                event_title TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS test_call_allowance (
                organization_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                used INTEGER DEFAULT 0,
                used_at TEXT,
                call_id TEXT,
                duration_seconds REAL,
                PRIMARY KEY (organization_id, user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS call_usage (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number_id TEXT,
                agent_id TEXT,
                call_id TEXT,
                provider TEXT,
                duration_seconds REAL,
                provider_cost REAL,
                qeta_billable_cost REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                direction TEXT,
                destination_country TEXT,
                qeta_cost REAL,
                customer_charge REAL,
                currency TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS phone_number_pricing (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                country TEXT NOT NULL,
                number_type TEXT NOT NULL,
                provider_cost_monthly REAL NOT NULL,
                qeta_price_monthly REAL NOT NULL,
                setup_cost REAL DEFAULT 0,
                currency TEXT DEFAULT 'INR',
                effective_from TEXT DEFAULT CURRENT_TIMESTAMP,
                effective_to TEXT,
                active INTEGER DEFAULT 1,
                UNIQUE (provider, country, number_type)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS call_pricing (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                direction TEXT NOT NULL,
                destination_country TEXT NOT NULL,
                provider_cost_per_minute REAL NOT NULL,
                qeta_cost_per_minute REAL NOT NULL,
                customer_charge_per_minute REAL NOT NULL,
                currency TEXT DEFAULT 'INR',
                UNIQUE (provider, direction, destination_country)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS test_call_sessions (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                destination_phone TEXT NOT NULL,
                company_name TEXT NOT NULL,
                company_description TEXT,
                company_notes TEXT,
                source_number TEXT,
                status TEXT,
                started_at TEXT,
                ended_at TEXT,
                duration_seconds REAL DEFAULT 0,
                livekit_room_id TEXT,
                provider_call_id TEXT,
                transcript_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Follow-up calling & notification automation tables
        await db.execute("""
            CREATE TABLE IF NOT EXISTS follow_ups (
                id TEXT PRIMARY KEY,
                contact_id TEXT NOT NULL,
                organization_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                campaign_id TEXT,
                source_call_id TEXT,
                scheduled_at TEXT NOT NULL,
                timezone TEXT NOT NULL,
                reason TEXT,
                status TEXT DEFAULT 'SCHEDULED',
                attempt_number INTEGER DEFAULT 1,
                created_by TEXT DEFAULT 'AI',
                customer_requested INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS notification_preferences (
                id TEXT PRIMARY KEY,
                organization_id TEXT UNIQUE NOT NULL,
                email_notifications_enabled INTEGER DEFAULT 1,
                notify_on_new_lead INTEGER DEFAULT 1,
                notify_on_high_intent INTEGER DEFAULT 1,
                notify_on_appointment INTEGER DEFAULT 1,
                notify_on_callback INTEGER DEFAULT 1,
                notify_on_campaign_complete INTEGER DEFAULT 1,
                notify_on_low_balance INTEGER DEFAULT 1,
                notify_on_daily_summary INTEGER DEFAULT 1,
                notify_on_weekly_summary INTEGER DEFAULT 1,
                notify_on_followup INTEGER DEFAULT 1,
                owner_email TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                type TEXT NOT NULL,
                link_to TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS email_events (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                recipient_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT DEFAULT 'QUEUED',
                provider_message_id TEXT,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                sent_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS customer_communication_preferences (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                contact_id TEXT NOT NULL,
                email_marketing_allowed INTEGER DEFAULT 1,
                email_transactional_allowed INTEGER DEFAULT 1,
                unsubscribed INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(organization_id, contact_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS customer_timeline_events (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                contact_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ── TELEPHONY + eKYC + BILLING TABLES ──
        await db.execute("""
            CREATE TABLE IF NOT EXISTS org_kyc (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL UNIQUE,
                status TEXT DEFAULT 'NOT_STARTED',
                business_name TEXT,
                business_type TEXT,
                country TEXT,
                document_type TEXT,
                document_number TEXT,
                document_path TEXT,
                document_uploaded_at TEXT,
                reviewer_notes TEXT,
                rejection_reason TEXT,
                submitted_at TEXT,
                reviewed_at TEXT,
                verified_at TEXT,
                expires_at TEXT,
                kyc_provider TEXT,
                kyc_reference_id TEXT,
                widget_url TEXT,
                vobiz_sub_account_id TEXT,
                vobiz_sub_account_token TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS org_wallets (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL UNIQUE,
                balance REAL DEFAULT 0.0,
                currency TEXT DEFAULT 'INR',
                auto_recharge_enabled INTEGER DEFAULT 0,
                auto_recharge_threshold REAL DEFAULT 300.0,
                auto_recharge_amount REAL DEFAULT 1000.0,
                auto_recharge_payment_method_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ledger_entries (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                type TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT DEFAULT 'INR',
                balance_before REAL NOT NULL,
                balance_after REAL NOT NULL,
                description TEXT,
                reference_id TEXT,
                reference_type TEXT,
                idempotency_key TEXT UNIQUE,
                source TEXT DEFAULT 'system',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS number_transactions (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT DEFAULT 'INR',
                payment_status TEXT DEFAULT 'PAYMENT_PENDING',
                provisioning_status TEXT DEFAULT 'NOT_STARTED',
                ledger_entry_id TEXT,
                provider TEXT,
                provider_number_id TEXT,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                idempotency_key TEXT UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS payment_methods (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                type TEXT NOT NULL,
                provider TEXT DEFAULT 'manual',
                token TEXT,
                last_four TEXT,
                brand TEXT,
                is_default INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS number_billing_cycles (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                phone_number_id TEXT NOT NULL,
                cycle_start TEXT NOT NULL,
                cycle_end TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT DEFAULT 'INR',
                status TEXT DEFAULT 'PENDING',
                ledger_entry_id TEXT,
                payment_status TEXT DEFAULT 'PAYMENT_PENDING',
                grace_period_end TEXT,
                retry_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

        # Always seed/ensure all required pricing rows exist (INSERT OR IGNORE is safe on re-runs)
        await db.execute("""
            INSERT OR IGNORE INTO phone_number_pricing (id, provider, country, number_type, provider_cost_monthly, qeta_price_monthly, setup_cost, currency, active)
            VALUES 
            ('p_vobiz_us_local', 'vobiz', 'US', 'local', 1.00, 2.00, 0, 'USD', 1),
            ('p_vobiz_in_local', 'vobiz', 'IN', 'local', 499.00, 799.00, 0, 'INR', 1),
            ('p_vobiz_in_tollfree', 'vobiz', 'IN', 'tollFree', 799.00, 1299.00, 0, 'INR', 1),
            ('p_vobiz_us_toll', 'vobiz', 'US', 'tollFree', 2.00, 4.00, 0, 'USD', 1),
            ('p_vobiz_gb_local', 'vobiz', 'GB', 'local', 1.50, 3.00, 0, 'USD', 1),
            ('p_vobiz_sg_local', 'vobiz', 'SG', 'local', 2.00, 4.00, 0, 'USD', 1),
            ('p_twilio_us_local', 'twilio', 'US', 'local', 1.15, 2.50, 0, 'USD', 1)
        """)
        await db.execute("""
            INSERT OR IGNORE INTO call_pricing (id, provider, direction, destination_country, provider_cost_per_minute, qeta_cost_per_minute, customer_charge_per_minute, currency)
            VALUES
            ('c_vobiz_out_us', 'vobiz', 'outbound', 'US', 0.015, 0.025, 0.05, 'USD'),
            ('c_vobiz_in_us', 'vobiz', 'inbound', 'US', 0.0085, 0.015, 0.03, 'USD'),
            ('c_vobiz_out_in', 'vobiz', 'outbound', 'IN', 1.20, 2.00, 4.00, 'INR'),
            ('c_vobiz_in_in', 'vobiz', 'inbound', 'IN', 0.80, 1.50, 3.00, 'INR'),
            ('c_twilio_out_us', 'twilio', 'outbound', 'US', 0.013, 0.02, 0.04, 'USD')
        """)
        await db.commit()

        # Seed a default provider connection for the default organization org_default_clerk (useful for dev and tests)
        try:
            from backend.app.core.security import encrypt_data
            import json
            default_creds = json.dumps({
                "auth_id": os.getenv("VOBIZ_X_AUTH_ID") or "default_auth_id",
                "auth_token": os.getenv("VOBIZ_X_AUTH_TOKEN") or "default_auth_token",
                "sandbox_mode": True
            })
            enc_creds = encrypt_data(default_creds)
            await db.execute(
                """INSERT OR IGNORE INTO telephony_provider_connections 
                   (id, organization_id, provider, status, encrypted_credentials, last_verified_at)
                   VALUES ('conn_default', 'org_default_clerk', 'vobiz', 'connected', ?, CURRENT_TIMESTAMP)""",
                (enc_creds,)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"Error seeding default telephony provider connection: {e}")

        # Resilient migrations for existing SQLite databases

        try:
            await db.execute("ALTER TABLE telemetry ADD COLUMN stt_ms REAL DEFAULT 0.0")
        except Exception: pass
        try:
            await db.execute("ALTER TABLE telemetry ADD COLUMN llm_ms REAL DEFAULT 0.0")
        except Exception: pass
        try:
            await db.execute("ALTER TABLE telemetry ADD COLUMN tts_synthesis_ms REAL DEFAULT 0.0")
        except Exception: pass
        try:
            await db.execute("ALTER TABLE telemetry ADD COLUMN vad_ms REAL DEFAULT 0.0")
        except Exception: pass

        for col_sql in [
            "ALTER TABLE agents ADD COLUMN purpose TEXT DEFAULT 'Receptionist'",
            "ALTER TABLE agents ADD COLUMN status TEXT DEFAULT 'Draft'",
            "ALTER TABLE agents ADD COLUMN greeting_message TEXT",
            "ALTER TABLE agents ADD COLUMN initial_greeting TEXT",
            "ALTER TABLE agents ADD COLUMN brand_tone TEXT DEFAULT 'professional'",
            "ALTER TABLE agents ADD COLUMN greeting_style TEXT DEFAULT 'friendly'",
            "ALTER TABLE agents ADD COLUMN description TEXT",
            "ALTER TABLE agents ADD COLUMN workflow_id TEXT",
            "ALTER TABLE agents ADD COLUMN voice_id TEXT DEFAULT 'aura-asteria-en'",
            "ALTER TABLE agents ADD COLUMN voice_provider TEXT DEFAULT 'deepgram'",
            "ALTER TABLE agents ADD COLUMN language TEXT DEFAULT 'en-US'",
            "ALTER TABLE agents ADD COLUMN created_by TEXT",
            "ALTER TABLE agents ADD COLUMN created_at TEXT",
            "ALTER TABLE agents ADD COLUMN updated_at TEXT",
            "ALTER TABLE agents ADD COLUMN last_active_at TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN provider TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN provider_number_id TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN friendly_name TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN country TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN area_code TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN number_type TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN voice_enabled INTEGER DEFAULT 1",
            "ALTER TABLE phone_numbers ADD COLUMN sms_enabled INTEGER DEFAULT 1",
            "ALTER TABLE phone_numbers ADD COLUMN inbound_enabled INTEGER DEFAULT 1",
            "ALTER TABLE phone_numbers ADD COLUMN outbound_enabled INTEGER DEFAULT 1",
            "ALTER TABLE phone_numbers ADD COLUMN provisioning_status TEXT DEFAULT 'ACTIVE'",
            "ALTER TABLE phone_numbers ADD COLUMN provider_error_code TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN provider_error_message TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN updated_at TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN released_at TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN provider_cost_monthly REAL",
            "ALTER TABLE phone_numbers ADD COLUMN qeta_price_monthly REAL",
            "ALTER TABLE phone_numbers ADD COLUMN setup_cost REAL DEFAULT 0",
            "ALTER TABLE phone_numbers ADD COLUMN currency TEXT DEFAULT 'INR'",
            "ALTER TABLE phone_numbers ADD COLUMN kyc_status TEXT DEFAULT 'APPROVED'",
            "ALTER TABLE phone_numbers ADD COLUMN kyc_documents TEXT DEFAULT '[]'",
            "ALTER TABLE call_usage ADD COLUMN direction TEXT",
            "ALTER TABLE call_usage ADD COLUMN destination_country TEXT",
            "ALTER TABLE call_usage ADD COLUMN provider_cost REAL",
            "ALTER TABLE call_usage ADD COLUMN qeta_cost REAL",
            "ALTER TABLE call_usage ADD COLUMN customer_charge REAL",
            "ALTER TABLE call_usage ADD COLUMN currency TEXT"
        ]:
            try:
                await db.execute(col_sql)
                await db.commit()
            except Exception:
                pass

        for col_sql in [
            "ALTER TABLE organizations ADD COLUMN company_description TEXT",
            "ALTER TABLE organizations ADD COLUMN company_notes TEXT"
        ]:
            try:
                await db.execute(col_sql)
                await db.commit()
            except Exception:
                pass

        # eKYC + Billing column migrations
        for col_sql in [
            "ALTER TABLE phone_numbers ADD COLUMN payment_status TEXT DEFAULT 'PAYMENT_CONFIRMED'",
            "ALTER TABLE phone_numbers ADD COLUMN next_billing_at TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN number_transaction_id TEXT",
            "ALTER TABLE phone_numbers ADD COLUMN purchased_at TEXT",
            "ALTER TABLE organizations ADD COLUMN kyc_status TEXT DEFAULT 'NOT_STARTED'",
            "ALTER TABLE organizations ADD COLUMN wallet_balance REAL DEFAULT 0.0",
            "ALTER TABLE org_kyc ADD COLUMN kyc_provider TEXT",
            "ALTER TABLE org_kyc ADD COLUMN kyc_reference_id TEXT",
            "ALTER TABLE org_kyc ADD COLUMN widget_url TEXT",
            "ALTER TABLE org_kyc ADD COLUMN vobiz_sub_account_id TEXT",
            "ALTER TABLE org_kyc ADD COLUMN vobiz_sub_account_token TEXT",
        ]:
            try:
                await db.execute(col_sql)
                await db.commit()
            except Exception:
                pass

        for col_sql in [
            "ALTER TABLE crm_profiles ADD COLUMN company_name TEXT",
            "ALTER TABLE crm_profiles ADD COLUMN email TEXT",
            "ALTER TABLE crm_profiles ADD COLUMN full_name TEXT",
            "ALTER TABLE crm_profiles ADD COLUMN memory_summary TEXT",
            "ALTER TABLE crm_profiles ADD COLUMN custom_fields TEXT DEFAULT '{}'",
            "ALTER TABLE crm_profiles ADD COLUMN lead_score INTEGER DEFAULT 0",
            "ALTER TABLE crm_profiles ADD COLUMN stage TEXT DEFAULT 'lead'",
            "ALTER TABLE crm_profiles ADD COLUMN created_at TEXT",
            "ALTER TABLE crm_profiles ADD COLUMN updated_at TEXT"
        ]:
            try:
                await db.execute(col_sql)
                await db.commit()
            except Exception:
                pass

        for col_sql in [
            "ALTER TABLE campaign_leads ADD COLUMN campaign_id TEXT",
            "ALTER TABLE campaign_leads ADD COLUMN contact_name TEXT",
            "ALTER TABLE campaign_leads ADD COLUMN custom_variables TEXT",
            "ALTER TABLE campaign_leads ADD COLUMN disposition TEXT",
            "ALTER TABLE campaign_leads ADD COLUMN call_duration_seconds INTEGER DEFAULT 0",
            "ALTER TABLE campaign_leads ADD COLUMN completed_at TEXT"
        ]:
            try:
                await db.execute(col_sql)
                await db.commit()
            except Exception:
                pass

        for stmt in [
            "ALTER TABLE calls ADD COLUMN is_test_call INTEGER DEFAULT 0",
            "ALTER TABLE calls ADD COLUMN outcome TEXT DEFAULT 'completed'",
            "ALTER TABLE calls ADD COLUMN lead_score INTEGER DEFAULT 0",
            "ALTER TABLE calls ADD COLUMN agent_id TEXT",
            "ALTER TABLE calls ADD COLUMN contact_id TEXT",
            "ALTER TABLE calls ADD COLUMN campaign_id TEXT",
            "ALTER TABLE calls ADD COLUMN recording_url TEXT",
            "ALTER TABLE campaigns ADD COLUMN retry_on_no_answer INTEGER DEFAULT 0",
            "ALTER TABLE campaigns ADD COLUMN no_answer_max_attempts INTEGER DEFAULT 3",
            "ALTER TABLE campaigns ADD COLUMN no_answer_retry_schedule TEXT DEFAULT '1h'",
            "ALTER TABLE campaigns ADD COLUMN calling_window_start TEXT",
            "ALTER TABLE campaigns ADD COLUMN calling_window_end TEXT",
            "ALTER TABLE campaigns ADD COLUMN calling_window_timezone TEXT DEFAULT 'UTC'",
            "ALTER TABLE campaigns ADD COLUMN busy_handling TEXT DEFAULT 'retry_automatically'",
            "ALTER TABLE campaigns ADD COLUMN enable_auto_callback INTEGER DEFAULT 1",
            "ALTER TABLE campaigns ADD COLUMN max_auto_followups INTEGER DEFAULT 3",
            "ALTER TABLE campaigns ADD COLUMN max_attempts_action TEXT DEFAULT 'mark_unreachable'",
            "ALTER TABLE crm_profiles ADD COLUMN do_not_contact INTEGER DEFAULT 0",
            "ALTER TABLE calls ADD COLUMN intent_score INTEGER DEFAULT 0",
            "ALTER TABLE calls ADD COLUMN summary TEXT",
            "ALTER TABLE calls ADD COLUMN next_action TEXT",
            "ALTER TABLE calls ADD COLUMN follow_up_required INTEGER DEFAULT 0",
            "ALTER TABLE calls ADD COLUMN requested_date TEXT",
            "ALTER TABLE calls ADD COLUMN requested_time TEXT",
            "ALTER TABLE calls ADD COLUMN requested_time_window TEXT",
            "ALTER TABLE calls ADD COLUMN timezone TEXT",
            "ALTER TABLE calls ADD COLUMN reason TEXT"
        ]:
            try:
                await db.execute(stmt)
                await db.commit()
            except Exception:
                pass


    # 2. Initialize PostgreSQL tables and configure Row-Level Security
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(f"""
                    CREATE TABLE IF NOT EXISTS organizations (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        name VARCHAR(255) NOT NULL,
                        domain VARCHAR(255) UNIQUE,
                        subscription_plan VARCHAR(50) DEFAULT 'free',
                        billing_status VARCHAR(50) DEFAULT 'active',
                        company_description TEXT,
                        company_notes TEXT,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS users (
                        id VARCHAR(255) PRIMARY KEY, -- Clerk User ID
                        email VARCHAR(255) UNIQUE NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS organization_members (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        org_id UUID REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id VARCHAR(255) REFERENCES users(id) ON DELETE CASCADE,
                        role VARCHAR(50) DEFAULT 'owner',
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (org_id, user_id)
                    );

                    CREATE TABLE IF NOT EXISTS agents (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID REFERENCES organizations(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        description TEXT,
                        purpose VARCHAR(100) DEFAULT 'Receptionist',
                        status VARCHAR(50) DEFAULT 'Draft',
                        language VARCHAR(50) DEFAULT 'en-US',
                        voice_provider VARCHAR(100) DEFAULT 'deepgram',
                        voice_id VARCHAR(100) DEFAULT 'aura-asteria-en',
                        greeting_message TEXT,
                        system_prompt TEXT NOT NULL,
                        created_by VARCHAR(255),
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        last_active_at TIMESTAMP WITH TIME ZONE
                    );

                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        organization_id UUID REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id VARCHAR(255) REFERENCES users(id) ON DELETE SET NULL,
                        agent_id VARCHAR(255) REFERENCES agents(id) ON DELETE SET NULL,
                        event VARCHAR(100) NOT NULL,
                        timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        metadata JSONB DEFAULT '{{}}'
                    );

                    CREATE TABLE IF NOT EXISTS calls (
                        id VARCHAR(255) PRIMARY KEY,
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        room_name VARCHAR(255) UNIQUE NOT NULL,
                        phone_number VARCHAR(255) NOT NULL,
                        status VARCHAR(100) DEFAULT 'initiated',
                        duration_seconds REAL DEFAULT 0,
                        voice_used VARCHAR(100),
                        model_used VARCHAR(100),
                        started_at VARCHAR(100),
                        ended_at VARCHAR(100)
                    );

                    CREATE TABLE IF NOT EXISTS transcripts (
                        id SERIAL PRIMARY KEY,
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        room_name VARCHAR(255) NOT NULL,
                        speaker VARCHAR(100) NOT NULL,
                        message TEXT NOT NULL,
                        timestamp REAL NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS appointments (
                        id SERIAL PRIMARY KEY,
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        room_name VARCHAR(255) NOT NULL,
                        guest_name VARCHAR(255) NOT NULL,
                        guest_phone VARCHAR(255) NOT NULL,
                        date VARCHAR(100) NOT NULL,
                        time VARCHAR(100) NOT NULL,
                        reason TEXT,
                        created_at VARCHAR(100) NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS telemetry (
                        id SERIAL PRIMARY KEY,
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        room_name VARCHAR(255) NOT NULL,
                        turn_id VARCHAR(255),
                        ttft_ms REAL,
                        tts_ms REAL,
                        stt_ms REAL DEFAULT 0.0,
                        llm_ms REAL DEFAULT 0.0,
                        tts_synthesis_ms REAL DEFAULT 0.0,
                        vad_ms REAL DEFAULT 0.0,
                        interrupted INTEGER DEFAULT 0,
                        error_occurred INTEGER DEFAULT 0,
                        timestamp VARCHAR(100) NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS campaign_leads (
                        id SERIAL PRIMARY KEY,
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        phone_number VARCHAR(100) NOT NULL,
                        prompt TEXT,
                        model VARCHAR(100),
                        voice VARCHAR(100),
                        agent_id VARCHAR(100),
                        status VARCHAR(100) DEFAULT 'pending',
                        attempts INTEGER DEFAULT 0,
                        next_retry VARCHAR(100),
                        created_at VARCHAR(100) NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS knowledge_documents (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        title VARCHAR(255) NOT NULL,
                        file_type VARCHAR(50) NOT NULL,
                        storage_path VARCHAR(512),
                        version INT DEFAULT 1,
                        status VARCHAR(50) DEFAULT 'processing',
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS crm_profiles (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        phone_number VARCHAR(50) NOT NULL,
                        email VARCHAR(255),
                        full_name VARCHAR(255),
                        company_name VARCHAR(255),
                        lead_score INT DEFAULT 0,
                        stage VARCHAR(50) DEFAULT 'lead',
                        memory_summary TEXT,
                        custom_fields JSONB DEFAULT '{{}}',
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (tenant_id, phone_number)
                    );

                    CREATE TABLE IF NOT EXISTS crm_activities (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        crm_profile_id UUID REFERENCES crm_profiles(id) ON DELETE CASCADE,
                        activity_type VARCHAR(50) NOT NULL,
                        title VARCHAR(255) NOT NULL,
                        description TEXT,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS workflows (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        flow_json JSONB NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS api_keys (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        key_hash VARCHAR(255) UNIQUE NOT NULL,
                        scopes VARCHAR(100)[] NOT NULL,
                        expires_at TIMESTAMP WITH TIME ZONE,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        org_id UUID DEFAULT 'd3b07384-d113-4ec8-a5f1-841804180418' REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        action VARCHAR(255) NOT NULL,
                        resource_type VARCHAR(100) NOT NULL,
                        resource_id VARCHAR(100),
                        ip_address VARCHAR(45),
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS phone_numbers (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        phone_number VARCHAR(50) UNIQUE NOT NULL,
                        friendly_name VARCHAR(255),
                        provider VARCHAR(50) DEFAULT 'twilio',
                        assigned_agent_id VARCHAR(255) REFERENCES agents(id) ON DELETE SET NULL,
                        status VARCHAR(50) DEFAULT 'active',
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS campaigns (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        agent_id VARCHAR(255) REFERENCES agents(id) ON DELETE SET NULL,
                        caller_phone_number VARCHAR(50),
                        concurrency_limit INT DEFAULT 5,
                        max_retries INT DEFAULT 2,
                        status VARCHAR(50) DEFAULT 'draft',
                        total_leads INT DEFAULT 0,
                        completed_leads INT DEFAULT 0,
                        successful_calls INT DEFAULT 0,
                        failed_calls INT DEFAULT 0,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS sip_trunks (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        outbound_address VARCHAR(255) NOT NULL,
                        username VARCHAR(255),
                        auth_realm VARCHAR(255),
                        is_active INT DEFAULT 1,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS agent_health_audits (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID DEFAULT '{DEFAULT_TENANT_ID}' REFERENCES tenants(id) ON DELETE CASCADE,
                        agent_id VARCHAR(255) REFERENCES agents(id) ON DELETE CASCADE,
                        overall_score INT NOT NULL,
                        knowledge_score INT DEFAULT 0,
                        latency_score INT DEFAULT 0,
                        accuracy_score INT DEFAULT 0,
                        audit_report JSONB DEFAULT '{{}}',
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    CREATE TABLE IF NOT EXISTS test_call_allowance (
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id UUID REFERENCES users(id) ON DELETE CASCADE,
                        used INT DEFAULT 0,
                        used_at TIMESTAMP WITH TIME ZONE,
                        call_id VARCHAR(255),
                        duration_seconds REAL,
                        PRIMARY KEY (organization_id, user_id)
                    );

                     CREATE TABLE IF NOT EXISTS call_usage (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        phone_number_id VARCHAR(255),
                        agent_id VARCHAR(255),
                        call_id VARCHAR(255),
                        provider VARCHAR(100),
                        duration_seconds REAL,
                        provider_cost REAL,
                        qeta_billable_cost REAL,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        direction VARCHAR(100),
                        destination_country VARCHAR(100),
                        qeta_cost REAL,
                        customer_charge REAL,
                        currency VARCHAR(50)
                    );

                    CREATE TABLE IF NOT EXISTS phone_number_pricing (
                        id VARCHAR(255) PRIMARY KEY,
                        provider VARCHAR(100) NOT NULL,
                        country VARCHAR(100) NOT NULL,
                        number_type VARCHAR(100) NOT NULL,
                        provider_cost_monthly REAL NOT NULL,
                        qeta_price_monthly REAL NOT NULL,
                        setup_cost REAL DEFAULT 0,
                        currency VARCHAR(50) DEFAULT 'INR',
                        effective_from TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        effective_to TIMESTAMP WITH TIME ZONE,
                        active INT DEFAULT 1,
                        UNIQUE (provider, country, number_type)
                    );

                    CREATE TABLE IF NOT EXISTS call_pricing (
                        id VARCHAR(255) PRIMARY KEY,
                        provider VARCHAR(100) NOT NULL,
                        direction VARCHAR(100) NOT NULL,
                        destination_country VARCHAR(100) NOT NULL,
                        provider_cost_per_minute REAL NOT NULL,
                        qeta_cost_per_minute REAL NOT NULL,
                        customer_charge_per_minute REAL NOT NULL,
                        currency VARCHAR(50) DEFAULT 'INR',
                        UNIQUE (provider, direction, destination_country)
                    );

                    CREATE TABLE IF NOT EXISTS test_call_sessions (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id UUID REFERENCES users(id) ON DELETE CASCADE,
                        agent_id VARCHAR(255) NOT NULL,
                        destination_phone VARCHAR(100) NOT NULL,
                        company_name VARCHAR(255) NOT NULL,
                        company_description TEXT,
                        company_notes TEXT,
                        source_number VARCHAR(100),
                        status VARCHAR(100),
                        started_at TIMESTAMP WITH TIME ZONE,
                        ended_at TIMESTAMP WITH TIME ZONE,
                        duration_seconds REAL DEFAULT 0,
                        livekit_room_id VARCHAR(255),
                        provider_call_id VARCHAR(255),
                        transcript_id VARCHAR(255),
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );

                    ALTER TABLE agents ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE calls ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE transcripts ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE appointments ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE telemetry ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE campaign_leads ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE campaigns ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE users ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE knowledge_documents ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE crm_profiles ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE crm_activities ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE workflows ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE phone_numbers ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE sip_trunks ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE agent_health_audits ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE test_call_allowance ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE call_usage ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE phone_number_pricing ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE call_pricing ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE test_call_sessions ENABLE ROW LEVEL SECURITY;

                    CREATE TABLE IF NOT EXISTS follow_ups (
                        id VARCHAR(255) PRIMARY KEY,
                        contact_id VARCHAR(255) NOT NULL,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        agent_id VARCHAR(255) REFERENCES agents(id) ON DELETE SET NULL,
                        campaign_id UUID REFERENCES campaigns(id) ON DELETE SET NULL,
                        source_call_id VARCHAR(255) REFERENCES calls(id) ON DELETE SET NULL,
                        scheduled_at VARCHAR(100) NOT NULL,
                        timezone VARCHAR(100) NOT NULL,
                        reason TEXT,
                        status VARCHAR(100) DEFAULT 'SCHEDULED',
                        attempt_number INT DEFAULT 1,
                        created_by VARCHAR(100) DEFAULT 'AI',
                        customer_requested INT DEFAULT 1,
                        created_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP,
                        updated_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS notification_preferences (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID UNIQUE NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        email_notifications_enabled INT DEFAULT 1,
                        notify_on_new_lead INT DEFAULT 1,
                        notify_on_high_intent INT DEFAULT 1,
                        notify_on_appointment INT DEFAULT 1,
                        notify_on_callback INT DEFAULT 1,
                        notify_on_campaign_complete INT DEFAULT 1,
                        notify_on_low_balance INT DEFAULT 1,
                        notify_on_daily_summary INT DEFAULT 1,
                        notify_on_weekly_summary INT DEFAULT 1,
                        notify_on_followup INT DEFAULT 1,
                        owner_email VARCHAR(255),
                        created_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP,
                        updated_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS notifications (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        title VARCHAR(255) NOT NULL,
                        message TEXT NOT NULL,
                        type VARCHAR(100) NOT NULL,
                        link_to VARCHAR(255),
                        is_read INT DEFAULT 0,
                        created_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS email_events (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        event_type VARCHAR(100) NOT NULL,
                        recipient_email VARCHAR(255) NOT NULL,
                        subject VARCHAR(255) NOT NULL,
                        body TEXT NOT NULL,
                        status VARCHAR(50) DEFAULT 'QUEUED',
                        provider_message_id VARCHAR(255),
                        error_message TEXT,
                        retry_count INT DEFAULT 0,
                        created_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP,
                        sent_at VARCHAR(100)
                    );
                    CREATE TABLE IF NOT EXISTS customer_communication_preferences (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        contact_id VARCHAR(255) NOT NULL,
                        email_marketing_allowed INT DEFAULT 1,
                        email_transactional_allowed INT DEFAULT 1,
                        unsubscribed INT DEFAULT 0,
                        updated_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(organization_id, contact_id)
                    );
                    CREATE TABLE IF NOT EXISTS customer_timeline_events (
                        id VARCHAR(255) PRIMARY KEY,
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        contact_id VARCHAR(255) NOT NULL,
                        event_type VARCHAR(100) NOT NULL,
                        title VARCHAR(255) NOT NULL,
                        description TEXT,
                        created_at VARCHAR(100) DEFAULT CURRENT_TIMESTAMP
                    );

                    ALTER TABLE follow_ups ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE notification_preferences ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE email_events ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE customer_communication_preferences ENABLE ROW LEVEL SECURITY;
                    ALTER TABLE customer_timeline_events ENABLE ROW LEVEL SECURITY;
                """)
                # Execute Postgres migrations safely
                try:
                    async with conn.transaction():
                        await conn.execute("ALTER TABLE telemetry ADD COLUMN stt_ms REAL DEFAULT 0.0")
                except Exception: pass
                try:
                    async with conn.transaction():
                        await conn.execute("ALTER TABLE telemetry ADD COLUMN llm_ms REAL DEFAULT 0.0")
                except Exception: pass
                try:
                    async with conn.transaction():
                        await conn.execute("ALTER TABLE telemetry ADD COLUMN tts_synthesis_ms REAL DEFAULT 0.0")
                except Exception: pass
                try:
                    async with conn.transaction():
                        await conn.execute("ALTER TABLE telemetry ADD COLUMN vad_ms REAL DEFAULT 0.0")
                except Exception: pass

                # Phone numbers migrations for PostgreSQL
                for col_sql in [
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provider_number_id VARCHAR(255)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS country VARCHAR(50)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS area_code VARCHAR(50)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS number_type VARCHAR(50)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS voice_enabled BOOLEAN DEFAULT TRUE",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS sms_enabled BOOLEAN DEFAULT TRUE",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS inbound_enabled BOOLEAN DEFAULT TRUE",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS outbound_enabled BOOLEAN DEFAULT TRUE",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provisioning_status VARCHAR(50) DEFAULT 'ACTIVE'",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provider_error_code VARCHAR(100)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provider_error_message TEXT",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS released_at TIMESTAMP WITH TIME ZONE",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS friendly_name VARCHAR(255)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provider VARCHAR(100)",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS provider_cost_monthly REAL",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS qeta_price_monthly REAL",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS setup_cost REAL DEFAULT 0",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS currency VARCHAR(50) DEFAULT 'INR'",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS kyc_status VARCHAR(50) DEFAULT 'APPROVED'",
                    "ALTER TABLE phone_numbers ADD COLUMN IF NOT EXISTS kyc_documents TEXT DEFAULT '[]'",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS direction VARCHAR(100)",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS destination_country VARCHAR(100)",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS provider_cost REAL",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS qeta_cost REAL",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS customer_charge REAL",
                    "ALTER TABLE call_usage ADD COLUMN IF NOT EXISTS currency VARCHAR(50)",
                    "ALTER TABLE organizations ADD COLUMN IF NOT EXISTS company_description TEXT",
                    "ALTER TABLE organizations ADD COLUMN IF NOT EXISTS company_notes TEXT",
                    
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS retry_on_no_answer INT DEFAULT 0",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS no_answer_max_attempts INT DEFAULT 3",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS no_answer_retry_schedule VARCHAR(100) DEFAULT '1h'",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS calling_window_start VARCHAR(50)",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS calling_window_end VARCHAR(50)",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS calling_window_timezone VARCHAR(100) DEFAULT 'UTC'",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS busy_handling VARCHAR(100) DEFAULT 'retry_automatically'",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS enable_auto_callback INT DEFAULT 1",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS max_auto_followups INT DEFAULT 3",
                    "ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS max_attempts_action VARCHAR(100) DEFAULT 'mark_unreachable'",
                    "ALTER TABLE crm_profiles ADD COLUMN IF NOT EXISTS do_not_contact INT DEFAULT 0",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS intent_score INT DEFAULT 0",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS summary TEXT",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS next_action TEXT",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS follow_up_required INT DEFAULT 0",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS requested_date VARCHAR(50)",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS requested_time VARCHAR(50)",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS requested_time_window VARCHAR(100)",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS timezone VARCHAR(100)",
                    "ALTER TABLE calls ADD COLUMN IF NOT EXISTS reason TEXT"
                ]:
                    try:
                        async with conn.transaction():
                            await conn.execute(col_sql)
                    except Exception:
                        pass

                # Seed default pricing parameters for PostgreSQL
                try:
                    count = await conn.fetchval("SELECT COUNT(*) FROM phone_number_pricing")
                    if count == 0:
                        async with conn.transaction():
                            await conn.execute("""
                                INSERT INTO phone_number_pricing (id, provider, country, number_type, provider_cost_monthly, qeta_price_monthly, setup_cost, currency, active)
                                VALUES 
                                ('p_vobiz_us_local', 'vobiz', 'US', 'local', 1.00, 2.00, 0, 'USD', 1),
                                ('p_vobiz_in_local', 'vobiz', 'IN', 'local', 499.00, 799.00, 0, 'INR', 1),
                                ('p_vobiz_us_toll', 'vobiz', 'US', 'tollFree', 2.00, 4.00, 0, 'USD', 1),
                                ('p_twilio_us_local', 'twilio', 'US', 'local', 1.15, 2.50, 0, 'USD', 1)
                                ON CONFLICT DO NOTHING
                            """)
                            await conn.execute("""
                                INSERT INTO call_pricing (id, provider, direction, destination_country, provider_cost_per_minute, qeta_cost_per_minute, customer_charge_per_minute, currency)
                                VALUES
                                ('c_vobiz_out_us', 'vobiz', 'outbound', 'US', 0.015, 0.025, 0.05, 'USD'),
                                ('c_vobiz_in_us', 'vobiz', 'inbound', 'US', 0.0085, 0.015, 0.03, 'USD'),
                                ('c_vobiz_out_in', 'vobiz', 'outbound', 'IN', 1.20, 2.00, 4.00, 'INR'),
                                ('c_vobiz_in_in', 'vobiz', 'inbound', 'IN', 0.80, 1.50, 3.00, 'INR'),
                                ('c_twilio_out_us', 'twilio', 'outbound', 'US', 0.013, 0.02, 0.04, 'USD')
                                ON CONFLICT DO NOTHING
                            """)
                except Exception as e:
                    logger.error(f"Error seeding PostgreSQL pricing: {e}")
            logger.info("PostgreSQL schemas and RLS Policies initialized successfully.")
        except Exception as e:
            logger.error(f"Error initializing PostgreSQL schemas: {e}")
    _db_initialized = True


async def create_call(room_name: str, phone_number: str, voice: str = None, model: str = None, tenant_id: str = DEFAULT_TENANT_ID, agent_id: str = None, is_test_call: int = 0):
    """Create a new call record asynchronously."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        """INSERT INTO calls (id, tenant_id, room_name, phone_number, voice_used, model_used, started_at, agent_id, is_test_call) 
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) 
                           ON CONFLICT (id) DO UPDATE SET voice_used = EXCLUDED.voice_used, model_used = EXCLUDED.model_used, agent_id = EXCLUDED.agent_id, is_test_call = EXCLUDED.is_test_call""",
                        room_name, tenant_id, room_name, phone_number, voice, model, datetime.now().isoformat(), agent_id, is_test_call
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error create_call: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT OR REPLACE INTO calls (id, room_name, phone_number, voice_used, model_used, started_at, organization_id, agent_id, is_test_call) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (room_name, room_name, phone_number, voice, model, datetime.now().isoformat(), str(tenant_id), agent_id, is_test_call)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error create_call: {e}")

async def log_transcript(room_name: str, speaker: str, message: str, timestamp: float, tenant_id: str = DEFAULT_TENANT_ID):
    """Log a transcript turn asynchronously."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "INSERT INTO transcripts (tenant_id, room_name, speaker, message, timestamp) VALUES ($1, $2, $3, $4, $5)",
                        tenant_id, room_name, speaker, message, timestamp
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error log_transcript: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO transcripts (room_name, speaker, message, timestamp) VALUES (?, ?, ?, ?)",
                (room_name, speaker, message, timestamp)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error log_transcript: {e}")

async def complete_call(room_name: str, duration_seconds: float, status: str = "completed", tenant_id: str = DEFAULT_TENANT_ID):
    """Mark a call as completed asynchronously."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "UPDATE calls SET duration_seconds = $1, status = $2, ended_at = $3 WHERE room_name = $4",
                        duration_seconds, status, datetime.now().isoformat(), room_name
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error complete_call: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "UPDATE calls SET duration_seconds = ?, status = ?, ended_at = ? WHERE room_name = ?",
                (duration_seconds, status, datetime.now().isoformat(), room_name)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error complete_call: {e}")

async def get_all_calls(tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve all call logs with transcripts asynchronously for a tenant."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    calls = await conn.fetch("SELECT * FROM calls ORDER BY started_at DESC")
                    calls_list = [dict(row) for row in calls]
                    for call in calls_list:
                        transcripts = await conn.fetch(
                            "SELECT speaker as role, message as text, timestamp FROM transcripts WHERE room_name = $1 ORDER BY timestamp ASC",
                            call["room_name"]
                        )
                        call["transcript"] = [dict(t) for t in transcripts]
                    return calls_list
        except Exception as e:
            logger.error(f"PostgreSQL Error get_all_calls: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM calls WHERE organization_id = ? ORDER BY started_at DESC", (str(tenant_id),)) as cursor:
            calls = [dict(row) for row in await cursor.fetchall()]
        for call in calls:
            async with db.execute(
                "SELECT speaker as role, message as text, timestamp FROM transcripts WHERE room_name = ? ORDER BY timestamp ASC",
                (call["room_name"],)
            ) as cursor:
                call["transcript"] = [dict(row) for row in await cursor.fetchall()]
        return calls

async def record_audit_event(org_id: str, user_id: Optional[str], agent_id: Optional[str], event: str, metadata: dict = None):
    """Record an audit log entry for compliance and security auditing."""
    import json
    meta_json = json.dumps(metadata or {})
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO audit_logs (organization_id, user_id, agent_id, event, metadata) VALUES ($1, $2, $3, $4, $5)",
                    uuid.UUID(org_id) if '-' in str(org_id) else org_id, user_id, agent_id, event, meta_json
                )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error record_audit_event: {e}")

    # SQLite Fallback
    import uuid as uuid_pkg
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO audit_logs (id, organization_id, user_id, agent_id, event, metadata) VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid_pkg.uuid4()), str(org_id), user_id, agent_id, event, meta_json)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error record_audit_event: {e}")

async def create_agent(
    agent_id: str, 
    name: str, 
    system_prompt: str, 
    voice_provider: str = 'deepgram', 
    voice_used: str = 'aura-asteria-en', 
    model_used: str = 'groq', 
    initial_greeting: str = None, 
    tenant_id: str = DEFAULT_TENANT_ID,
    brand_tone: str = 'professional',
    greeting_style: str = 'friendly',
    description: str = None,
    workflow_id: str = None,
    purpose: str = 'Receptionist',
    status: str = 'Draft',
    language: str = 'en-US',
    user_id: str = None
):
    """Create or update an agent configuration profile with strict tenant scoping."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        """INSERT INTO agents (id, organization_id, name, system_prompt, voice_provider, voice_id, greeting_message, purpose, status, language, description, created_by) 
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                           ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, system_prompt = EXCLUDED.system_prompt, voice_provider = EXCLUDED.voice_provider, voice_id = EXCLUDED.voice_id, greeting_message = EXCLUDED.greeting_message, purpose = EXCLUDED.purpose, status = EXCLUDED.status, language = EXCLUDED.language, description = EXCLUDED.description, updated_at = CURRENT_TIMESTAMP""",
                        agent_id, uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id, name, system_prompt, voice_provider, voice_used, initial_greeting, purpose, status, language, description, user_id
                    )
            await record_audit_event(tenant_id, user_id, agent_id, "agent.created", {"name": name, "purpose": purpose})
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error create_agent: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """INSERT OR REPLACE INTO agents (id, organization_id, name, system_prompt, voice_provider, voice_id, greeting_message, purpose, status, language, description, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (agent_id, str(tenant_id), name, system_prompt, voice_provider, voice_used, initial_greeting, purpose, status, language, description, user_id)
            )
            await db.commit()
            await record_audit_event(tenant_id, user_id, agent_id, "agent.created", {"name": name, "purpose": purpose})
        except Exception as e:
            logger.error(f"SQLite Error create_agent: {e}")

def _normalize_agent_dict(d: dict) -> dict:
    if not d:
        return d
    v_id = d.get("voice_id") or d.get("voice_used") or "aura-asteria-en"
    d["voice_id"] = v_id
    d["voice_used"] = v_id
    d["voice_provider"] = d.get("voice_provider") or "deepgram"
    g_msg = d.get("greeting_message") or d.get("initial_greeting") or ""
    d["greeting_message"] = g_msg
    d["initial_greeting"] = g_msg
    return d

async def get_all_agents(tenant_id: str = DEFAULT_TENANT_ID):
    """Fetch all agent configuration profiles for the authenticated organization."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch("SELECT * FROM agents WHERE organization_id = $1 ORDER BY created_at DESC", uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id)
                    return [_normalize_agent_dict(dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_all_agents: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("SELECT * FROM agents WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
                return [_normalize_agent_dict(dict(row)) for row in await cursor.fetchall()]
        except Exception:
            async with db.execute("SELECT * FROM agents WHERE organization_id = ? ORDER BY rowid DESC", (str(tenant_id),)) as cursor:
                return [_normalize_agent_dict(dict(row)) for row in await cursor.fetchall()]

async def get_agent_by_id(agent_id: str, tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve a single agent profile strictly matching the tenant organization."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow("SELECT * FROM agents WHERE id = $1 AND organization_id = $2", agent_id, uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id)
                    return _normalize_agent_dict(dict(row)) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_agent_by_id: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM agents WHERE id = ? AND organization_id = ?", (agent_id, str(tenant_id))) as cursor:
            row = await cursor.fetchone()
            return _normalize_agent_dict(dict(row)) if row else None

async def update_agent_profile(agent_id: str, update_data: dict, tenant_id: str, user_id: str = None):
    """Update agent fields securely within tenant boundaries."""
    agent = await get_agent_by_id(agent_id, tenant_id)
    if not agent:
        return None

    name = update_data.get("name", agent.get("name"))
    description = update_data.get("description", agent.get("description"))
    purpose = update_data.get("purpose", agent.get("purpose"))
    language = update_data.get("language", agent.get("language"))
    voice_provider = update_data.get("voice_provider", agent.get("voice_provider"))
    voice_id = update_data.get("voice_id", agent.get("voice_id") or agent.get("voice_used"))
    greeting_message = update_data.get("greeting_message", agent.get("greeting_message") or agent.get("initial_greeting"))
    system_prompt = update_data.get("system_prompt", agent.get("system_prompt"))
    status = update_data.get("status", agent.get("status"))

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        """UPDATE agents SET name=$1, description=$2, purpose=$3, language=$4, voice_provider=$5, voice_id=$6, greeting_message=$7, system_prompt=$8, status=$9, updated_at=CURRENT_TIMESTAMP
                           WHERE id=$10 AND organization_id=$11""",
                        name, description, purpose, language, voice_provider, voice_id, greeting_message, system_prompt, status, agent_id, uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id
                    )
            await record_audit_event(tenant_id, user_id, agent_id, "agent.updated", update_data)
            return await get_agent_by_id(agent_id, tenant_id)
        except Exception as e:
            logger.error(f"PostgreSQL Error update_agent_profile: {e}")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """UPDATE agents SET name=?, description=?, purpose=?, language=?, voice_provider=?, voice_id=?, greeting_message=?, system_prompt=?, status=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND organization_id=?""",
                (name, description, purpose, language, voice_provider, voice_id, greeting_message, system_prompt, status, agent_id, str(tenant_id))
            )
            await db.commit()
            await record_audit_event(tenant_id, user_id, agent_id, "agent.updated", update_data)
            return await get_agent_by_id(agent_id, tenant_id)
        except Exception as e:
            logger.error(f"SQLite Error update_agent_profile: {e}")
            return None

async def delete_agent_profile(agent_id: str, tenant_id: str, user_id: str = None):
    """Delete an agent strictly matching tenant organization."""
    agent = await get_agent_by_id(agent_id, tenant_id)
    if not agent:
        return False

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute("DELETE FROM agents WHERE id = $1 AND organization_id = $2", agent_id, uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id)
            await record_audit_event(tenant_id, user_id, agent_id, "agent.deleted", {"name": agent.get("name")})
            return True
        except Exception as e:
            logger.error(f"PostgreSQL Error delete_agent_profile: {e}")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute("DELETE FROM agents WHERE id = ? AND organization_id = ?", (agent_id, str(tenant_id)))
            await db.commit()
            await record_audit_event(tenant_id, user_id, agent_id, "agent.deleted", {"name": agent.get("name")})
            return True
        except Exception as e:
            logger.error(f"SQLite Error delete_agent_profile: {e}")
            return False

async def duplicate_agent_profile(agent_id: str, tenant_id: str, user_id: str = None):
    """Clone an agent profile into the authenticated organization."""
    agent = await get_agent_by_id(agent_id, tenant_id)
    if not agent:
        return None

    import uuid as uuid_pkg
    new_agent_id = f"agent_{uuid_pkg.uuid4().hex[:8]}"
    new_name = f"{agent['name']} (Copy)"

    await create_agent(
        agent_id=new_agent_id,
        name=new_name,
        system_prompt=agent["system_prompt"],
        voice_provider=agent.get("voice_provider", "deepgram"),
        voice_used=agent.get("voice_id") or agent.get("voice_used", "aura-asteria-en"),
        initial_greeting=agent.get("greeting_message") or agent.get("initial_greeting"),
        tenant_id=tenant_id,
        description=agent.get("description"),
        purpose=agent.get("purpose", "Receptionist"),
        status="Draft",
        language=agent.get("language", "en-US"),
        user_id=user_id
    )

    await record_audit_event(tenant_id, user_id, new_agent_id, "agent.duplicated", {"parent_agent_id": agent_id, "new_name": new_name})
    return await get_agent_by_id(new_agent_id, tenant_id)

async def set_agent_status_profile(agent_id: str, status: str, tenant_id: str, user_id: str = None):
    """Set status (Draft, Active, Paused, Error) for an agent profile."""
    agent = await get_agent_by_id(agent_id, tenant_id)
    if not agent:
        return None

    res = await update_agent_profile(agent_id, {"status": status}, tenant_id, user_id)
    if res:
        event = "agent.activated" if status == "Active" else ("agent.paused" if status == "Paused" else "agent.updated")
        await record_audit_event(tenant_id, user_id, agent_id, event, {"status": status})
    return res

async def create_appointment(room_name: str, guest_name: str, guest_phone: str, date: str, time: str, reason: str = "", tenant_id: str = DEFAULT_TENANT_ID):
    """Insert a booked appointment asynchronously."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "INSERT INTO appointments (tenant_id, room_name, guest_name, guest_phone, date, time, reason, created_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
                        tenant_id, room_name, guest_name, guest_phone, date, time, reason, datetime.now().isoformat()
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error create_appointment: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO appointments (organization_id, room_name, guest_name, guest_phone, date, time, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(tenant_id), room_name, guest_name, guest_phone, date, time, reason, datetime.now().isoformat())
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error create_appointment: {e}")

async def get_all_appointments(tenant_id: str = DEFAULT_TENANT_ID):
    """Fetch all booked appointments asynchronously for a tenant."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch("SELECT * FROM appointments ORDER BY date ASC, time ASC")
                    return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_all_appointments: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM appointments WHERE organization_id = ? ORDER BY date ASC, time ASC", (str(tenant_id),)) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

async def get_recent_transcripts(room_name: str, limit: int = 10, tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve the most recent transcript turns for a room asynchronously."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch(
                        "SELECT speaker, message FROM transcripts WHERE room_name = $1 ORDER BY timestamp DESC LIMIT $2",
                        room_name, limit
                    )
                    return [{"role": r["speaker"], "text": r["message"]} for r in reversed(rows)]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_recent_transcripts: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT speaker, message FROM transcripts WHERE room_name = ? ORDER BY timestamp DESC LIMIT ?",
            (room_name, limit)
        ) as cursor:
            rows = await cursor.fetchall()
            return [{"role": r["speaker"], "text": r["message"]} for r in reversed(rows)]

async def log_telemetry(
    room_name: str, 
    turn_id: str, 
    ttft_ms: float, 
    tts_ms: float, 
    interrupted: bool = False, 
    error_occurred: bool = False, 
    stt_ms: float = 0.0,
    llm_ms: float = 0.0,
    tts_synthesis_ms: float = 0.0,
    vad_ms: float = 0.0,
    tenant_id: str = DEFAULT_TENANT_ID
):
    """Log structured call turn telemetry asynchronously."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "INSERT INTO telemetry (tenant_id, room_name, turn_id, ttft_ms, tts_ms, stt_ms, llm_ms, tts_synthesis_ms, vad_ms, interrupted, error_occurred, timestamp) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)",
                        tenant_id, room_name, turn_id, ttft_ms, tts_ms, stt_ms, llm_ms, tts_synthesis_ms, vad_ms, 1 if interrupted else 0, 1 if error_occurred else 0, datetime.now().isoformat()
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error log_telemetry: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO telemetry (room_name, turn_id, ttft_ms, tts_ms, stt_ms, llm_ms, tts_synthesis_ms, vad_ms, interrupted, error_occurred, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (room_name, turn_id, ttft_ms, tts_ms, stt_ms, llm_ms, tts_synthesis_ms, vad_ms, 1 if interrupted else 0, 1 if error_occurred else 0, datetime.now().isoformat())
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error log_telemetry: {e}")

async def get_all_tenants():
    """Retrieve all tenants in the system."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                rows = await conn.fetch("SELECT * FROM tenants ORDER BY created_at DESC")
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_all_tenants: {e}")
    # SQLite Fallback: returns default tenant only
    return [{"id": DEFAULT_TENANT_ID, "name": "Default Tenant", "created_at": datetime.now().isoformat()}]

async def create_tenant(name: str, tenant_id: str = None):
    """Create a new tenant in the system."""
    import uuid as uuid_pkg
    if not tenant_id:
        tenant_id = str(uuid_pkg.uuid4())

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    "INSERT INTO tenants (id, name) VALUES ($1, $2) RETURNING *",
                    uuid.UUID(tenant_id) if isinstance(tenant_id, str) and '-' in tenant_id else tenant_id, name
                )
                return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error create_tenant: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tenants (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("INSERT OR IGNORE INTO tenants (id, name) VALUES (?, ?)", (tenant_id, name))
            await db.execute("INSERT OR IGNORE INTO organizations (id, name) VALUES (?, ?)", (tenant_id, name))
            await db.commit()
            return {"id": tenant_id, "name": name, "created_at": datetime.now().isoformat()}
        except Exception as e:
            logger.error(f"SQLite Error create_tenant: {e}")
            return {"id": tenant_id, "name": name, "created_at": datetime.now().isoformat()}

async def get_or_create_crm_profile(phone_number: str, tenant_id: str = DEFAULT_TENANT_ID) -> dict:
    """Fetch or insert a customer CRM profile for tracking details."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        "SELECT * FROM crm_profiles WHERE phone_number = $1",
                        phone_number
                    )
                    if row:
                        return dict(row)
                    # Insert a default lead profile
                    row = await conn.fetchrow(
                        "INSERT INTO crm_profiles (tenant_id, phone_number, full_name, stage) VALUES ($1, $2, $3, $4) RETURNING *",
                        uuid.UUID(tenant_id), phone_number, f"Caller {phone_number[-4:]}", "lead"
                    )
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error get_or_create_crm_profile: {e}")
            
    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("SELECT * FROM crm_profiles WHERE tenant_id = ? AND phone_number = ?", (tenant_id, phone_number)) as cursor:
                row = await cursor.fetchone()
                if row:
                    return dict(row)
            # Insert default lead
            import uuid as uuid_pkg
            crm_id = str(uuid_pkg.uuid4())
            await db.execute(
                "INSERT INTO crm_profiles (id, tenant_id, phone_number, full_name, stage) VALUES (?, ?, ?, ?, ?)",
                (crm_id, tenant_id, phone_number, f"Caller {phone_number[-4:]}", "lead")
            )
            await db.commit()
            async with db.execute("SELECT * FROM crm_profiles WHERE tenant_id = ? AND phone_number = ?", (tenant_id, phone_number)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else {}
        except Exception as e:
            logger.error(f"SQLite Error get_or_create_crm_profile: {e}")
            return {"phone_number": phone_number, "full_name": f"Caller {phone_number[-4:]}", "stage": "lead"}

async def get_customer_memory(phone_number: str, tenant_id: str = DEFAULT_TENANT_ID) -> str:
    """Fetch previous bookings, CRM profile, and call summary details for a customer."""
    pool = await get_pg_pool()
    summary = []
    
    # 1. Fetch CRM profile metadata first
    profile = await get_or_create_crm_profile(phone_number, tenant_id)
    if profile:
        summary.append(f"Customer Name: {profile.get('full_name')}. Lead Stage: {profile.get('stage')}. Lead Score: {profile.get('lead_score', 0)}.")
        if profile.get("memory_summary"):
            summary.append(f"Memory Note: {profile['memory_summary']}.")

    # 2. Fetch Call and Appointment History
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    # Get recent appointments
                    appointments = await conn.fetch(
                        "SELECT date, time, reason FROM appointments WHERE guest_phone = $1 ORDER BY date DESC LIMIT 2",
                        phone_number
                    )
                    # Get recent calls
                    calls = await conn.fetch(
                        "SELECT status, started_at FROM calls WHERE phone_number = $1 ORDER BY started_at DESC LIMIT 3",
                        phone_number
                    )
                    if appointments:
                        for appt in appointments:
                            summary.append(f"Appointment booked on {appt['date']} at {appt['time']} for: {appt['reason']}.")
                    if calls:
                        summary.append(f"Total previous calls: {len(calls)}. Last session status: {calls[0]['status']}.")
        except Exception as e:
            logger.error(f"PostgreSQL Error get_customer_memory: {e}")
            
    else:
        # SQLite Fallback
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            try:
                async with db.execute(
                    "SELECT date, time, reason FROM appointments WHERE guest_phone = ? ORDER BY date DESC LIMIT 2",
                    (phone_number,)
                ) as cursor:
                    appointments = await cursor.fetchall()
                async with db.execute(
                    "SELECT status, started_at FROM calls WHERE phone_number = ? ORDER BY started_at DESC LIMIT 3",
                    (phone_number,)
                ) as cursor:
                    calls = await cursor.fetchall()
                if appointments:
                    for appt in appointments:
                        summary.append(f"Appointment booked on {appt['date']} at {appt['time']} for: {appt['reason']}.")
                if calls:
                    summary.append(f"Total previous calls: {len(calls)}. Last session status: {calls[0]['status']}.")
            except Exception as e:
                logger.error(f"SQLite Fallback Error get_customer_memory: {e}")
                
    if summary:
        return " | ".join(summary)
    return "No previous history found for this caller."

async def create_user(clerk_user_id: str, email: str, role: str = "owner", tenant_id: str = None):
    """Create a user bound to a Clerk ID with organization role mapping."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    row = await conn.fetchrow(
                        "INSERT INTO users (id, email) VALUES ($1, $2) RETURNING *",
                        clerk_user_id, email
                    )
                    user_dict = dict(row)
                    
                    if tenant_id:
                        await conn.execute(
                            "INSERT INTO organization_members (org_id, user_id, role) VALUES ($1, $2, $3)",
                            uuid.UUID(tenant_id) if isinstance(tenant_id, str) and '-' in tenant_id else tenant_id, 
                            clerk_user_id, role
                        )
                    return user_dict
        except Exception as e:
            logger.error(f"PostgreSQL Error create_user: {e}")
            raise e
            
    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO users (id, email) VALUES (?, ?)",
                (clerk_user_id, email)
            )
            if tenant_id:
                import uuid as uuid_pkg
                await db.execute(
                    "INSERT INTO organization_members (id, org_id, user_id, role) VALUES (?, ?, ?, ?)",
                    (str(uuid_pkg.uuid4()), tenant_id, clerk_user_id, role)
                )
            await db.commit()
            return {"id": clerk_user_id, "email": email, "role": role, "tenant_id": tenant_id}
        except Exception as e:
            logger.error(f"SQLite Error create_user: {e}")
            raise e

async def sync_clerk_user_in_db(clerk_id: str, email: str) -> Dict[str, Any]:
    """
    Idempotently synchronize Clerk user and organization/tenant details.
    Guarantees user exists, has a valid organization, and has an owner membership.
    """
    # 1. Try resolving user by Clerk ID
    user = await get_user_by_clerk_id(clerk_id)
    
    # 2. If not found by Clerk ID, try email
    if not user:
        user = await get_user_by_email(email)
        if user:
            if user["id"] != clerk_id and user["id"].startswith("user_"):
                # Email belongs to a different Clerk user identity, do not merge or update.
                # Force user = None so a new user and organization is created for this clerk_id.
                user = None
            else:
                old_user_id = user["id"]
                pool = await get_pg_pool()
                if pool:
                    try:
                        async with pool.acquire() as conn:
                            async with conn.transaction():
                                await conn.execute("UPDATE users SET id = $1 WHERE email = $2", clerk_id, email)
                                await conn.execute("UPDATE organization_members SET user_id = $1 WHERE user_id = $2", clerk_id, old_user_id)
                    except Exception as e:
                        logger.error(f"PostgreSQL Error updating user clerk id: {e}")
                
                async with aiosqlite.connect(DB_PATH) as db:
                    try:
                        await db.execute("UPDATE users SET id = ? WHERE email = ?", (clerk_id, email))
                        await db.execute("UPDATE organization_members SET user_id = ? WHERE user_id = ?", (clerk_id, old_user_id))
                        await db.commit()
                    except Exception as e:
                        logger.error(f"SQLite Error updating user clerk id: {e}")
                
                user = await get_user_by_clerk_id(clerk_id)

    # 3. If user still does not exist, create user and a new organization
    if not user:
        import uuid as uuid_pkg
        org_id = str(uuid_pkg.uuid4())
        await create_tenant("My Workspace", tenant_id=org_id)
        user = await create_user(
            clerk_user_id=clerk_id,
            email=email,
            role="owner",
            tenant_id=org_id
        )
        user = await get_user_by_clerk_id(clerk_id)

    # 4. If user exists but has no organization membership, provision one
    if user and not user.get("tenant_id"):
        import uuid as uuid_pkg
        org_id = str(uuid_pkg.uuid4())
        await create_tenant("My Workspace", tenant_id=org_id)
        
        pool = await get_pg_pool()
        if pool:
            try:
                async with pool.acquire() as conn:
                    await conn.execute(
                        "INSERT INTO organization_members (org_id, user_id, role) VALUES ($1, $2, $3)",
                        uuid.UUID(org_id), clerk_id, "owner"
                    )
            except Exception as e:
                logger.error(f"PostgreSQL Error inserting organization member: {e}")
                
        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute(
                    "INSERT INTO organization_members (id, org_id, user_id, role) VALUES (?, ?, ?, ?)",
                    (str(uuid_pkg.uuid4()), org_id, clerk_id, "owner")
                )
                await db.commit()
            except Exception as e:
                logger.error(f"SQLite Error inserting organization member: {e}")
                
        user = await get_user_by_clerk_id(clerk_id)

    return user

async def verify_user_organization_membership(user_id: str, org_id: str) -> bool:
    """Verify if a user belongs to a specific organization/tenant context."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT 1 FROM organization_members
                    WHERE user_id = $1 AND org_id = $2
                """, user_id, org_id)
                return row is not None
        except Exception as e:
            logger.error(f"PostgreSQL Error verifying membership: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            async with db.execute("""
                SELECT 1 FROM organization_members
                WHERE user_id = ? AND org_id = ?
            """, (user_id, org_id)) as cursor:
                row = await cursor.fetchone()
                return row is not None
        except Exception as e:
            logger.error(f"SQLite Error verifying membership: {e}")
            return False

async def get_user_organization_role(user_id: str, org_id: str) -> Optional[str]:
    """Retrieve user's role in the specified organization/tenant context."""
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT role FROM organization_members
                    WHERE user_id = $1 AND org_id = $2
                """, user_id, uuid_pkg.UUID(org_id) if len(org_id) == 36 else org_id)
                return row["role"] if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_user_organization_role: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            async with db.execute("""
                SELECT role FROM organization_members
                WHERE user_id = ? AND org_id = ?
            """, (str(user_id), str(org_id))) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None
        except Exception as e:
            logger.error(f"SQLite Error get_user_organization_role: {e}")
            return None

async def get_user_by_clerk_id(clerk_id: str):
    """Retrieve user details by Clerk ID with joined organization boundaries."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT u.*, om.org_id AS tenant_id, om.role
                    FROM users u
                    LEFT JOIN organization_members om ON u.id = om.user_id
                    WHERE u.id = $1
                """, clerk_id)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_user_by_clerk_id: {e}")
            
    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("""
                SELECT u.*, om.org_id AS tenant_id, om.role
                FROM users u
                LEFT JOIN organization_members om ON u.id = om.user_id
                WHERE u.id = ?
            """, (clerk_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"SQLite Error get_user_by_clerk_id: {e}")
            return None

async def get_user_by_email(email: str):
    """Retrieve user details by email with joined organization boundaries."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT u.*, om.org_id AS tenant_id, om.role
                    FROM users u
                    LEFT JOIN organization_members om ON u.id = om.user_id
                    WHERE u.email = $1
                """, email)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_user_by_email: {e}")
            
    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("""
                SELECT u.*, om.org_id AS tenant_id, om.role
                FROM users u
                LEFT JOIN organization_members om ON u.id = om.user_id
                WHERE u.email = ?
            """, (email,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"SQLite Error get_user_by_email: {e}")
            return None

async def update_user_mfa(email: str, mfa_secret: str, mfa_enabled: bool):
    """Save MFA secret and active status for a user."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        "UPDATE users SET mfa_secret = $1, mfa_enabled = $2 WHERE email = $3",
                        mfa_secret, mfa_enabled, email
                    )
            return True
        except Exception as e:
            logger.error(f"PostgreSQL Error update_user_mfa: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "UPDATE users SET mfa_secret = ?, mfa_enabled = ? WHERE email = ?",
                (mfa_secret, 1 if mfa_enabled else 0, email)
            )
            await db.commit()
            return True
        except Exception as e:
            logger.error(f"SQLite Error update_user_mfa: {e}")
            return False

async def get_workflows(tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve all visual workflows for a tenant."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                rows = await conn.fetch("SELECT * FROM workflows")
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_workflows: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("SELECT * FROM workflows") as cursor:
                rows = await cursor.fetchall()
                results = []
                for r in rows:
                    item = dict(r)
                    if isinstance(item.get("flow_json"), str):
                        item["flow_json"] = json.loads(item["flow_json"])
                    results.append(item)
                return results
        except Exception as e:
            logger.error(f"SQLite Error get_workflows: {e}")
            return []

async def get_workflow(workflow_id: str, tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve a single workflow configuration profile."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                row = await conn.fetchrow("SELECT * FROM workflows WHERE id = $1", uuid.UUID(workflow_id))
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_workflow: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("SELECT * FROM workflows WHERE id = ?", (workflow_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    item = dict(row)
                    if isinstance(item.get("flow_json"), str):
                        item["flow_json"] = json.loads(item["flow_json"])
                    return item
                return None
        except Exception as e:
            logger.error(f"SQLite Error get_workflow: {e}")
            return None

async def save_workflow(workflow_id: Optional[str], name: str, flow_json: dict, tenant_id: str = DEFAULT_TENANT_ID):
    """Save or update a visual workflow graph configuration."""
    flow_str = json.dumps(flow_json)
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    if workflow_id:
                        row = await conn.fetchrow(
                            "UPDATE workflows SET name = $1, flow_json = $2 WHERE id = $3 RETURNING *",
                            name, flow_str, uuid.UUID(workflow_id)
                        )
                    else:
                        row = await conn.fetchrow(
                            "INSERT INTO workflows (tenant_id, name, flow_json) VALUES ($1, $2, $3) RETURNING *",
                            tenant_id, name, flow_str
                        )
                    return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error save_workflow: {e}")
            
    # SQLite Fallback
    import uuid as uuid_pkg
    w_id = workflow_id or str(uuid_pkg.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            # check if exists
            async with db.execute("SELECT 1 FROM workflows WHERE id = ?", (w_id,)) as cursor:
                exists = await cursor.fetchone()
            if exists:
                await db.execute(
                    "UPDATE workflows SET name = ?, flow_json = ? WHERE id = ?",
                    (name, flow_str, w_id)
                )
            else:
                await db.execute(
                    "INSERT INTO workflows (id, tenant_id, name, flow_json) VALUES (?, ?, ?, ?)",
                    (w_id, tenant_id, name, flow_str)
                )
            await db.commit()
            return {"id": w_id, "name": name, "flow_json": flow_json, "tenant_id": tenant_id}
        except Exception as e:
            logger.error(f"SQLite Error save_workflow: {e}")
            return None

async def add_campaign_lead(phone_number: str, prompt: str, model: str, voice: str, agent_id: str, tenant_id: str = DEFAULT_TENANT_ID):
    """Add a lead to the dialing queue."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        "INSERT INTO campaign_leads (tenant_id, phone_number, prompt, model, voice, agent_id, status, created_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING *",
                        tenant_id, phone_number, prompt, model, voice, agent_id, 'pending', datetime.now().isoformat()
                    )
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error add_campaign_lead: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO campaign_leads (tenant_id, phone_number, prompt, model, voice, agent_id, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (tenant_id, phone_number, prompt, model, voice, agent_id, 'pending', datetime.now().isoformat())
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error add_campaign_lead: {e}")

async def get_pending_campaign_leads(limit: int = 5, tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve pending leads ready to be dialed."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch(
                        "SELECT * FROM campaign_leads WHERE status = 'pending' OR (status = 'failed' AND attempts < 3 AND (next_retry IS NULL OR next_retry <= $1)) LIMIT $2",
                        datetime.now().isoformat(), limit
                    )
                    return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_pending_campaign_leads: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(
                "SELECT * FROM campaign_leads WHERE status = 'pending' OR (status = 'failed' AND attempts < 3 AND (next_retry IS NULL OR next_retry <= ?)) LIMIT ?",
                (datetime.now().isoformat(), limit)
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"SQLite Error get_pending_campaign_leads: {e}")
            return []

async def update_campaign_lead_status(lead_id: int, status: str, attempts: int, next_retry: str = None, tenant_id: str = DEFAULT_TENANT_ID):
    """Update lead queue status and attempt counts."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "UPDATE campaign_leads SET status = $1, attempts = $2, next_retry = $3 WHERE id = $4",
                        status, attempts, next_retry, lead_id
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error update_campaign_lead_status: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "UPDATE campaign_leads SET status = ?, attempts = ?, next_retry = ? WHERE id = ?",
                (status, attempts, next_retry, lead_id)
            )
            await db.commit()
        except Exception as e:
            logger.error(f"SQLite Error update_campaign_lead_status: {e}")

async def get_phone_numbers(tenant_id: str = DEFAULT_TENANT_ID):
    """Retrieve allocated phone number inventory for a tenant."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                rows = await conn.fetch("SELECT * FROM phone_numbers")
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_phone_numbers: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute("SELECT * FROM phone_numbers") as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"SQLite Error get_phone_numbers: {e}")
            return []

async def rent_phone_number(phone_number: str, tenant_id: str = DEFAULT_TENANT_ID):
    """Rent and allocate a phone number to a tenant's inventory."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        "INSERT INTO phone_numbers (tenant_id, phone_number, status) VALUES ($1, $2, $3) RETURNING *",
                        uuid.UUID(tenant_id), phone_number, 'active'
                    )
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error rent_phone_number: {e}")
            
    import uuid as uuid_pkg
    num_id = str(uuid_pkg.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO phone_numbers (id, tenant_id, phone_number, status) VALUES (?, ?, ?, ?)",
                (num_id, tenant_id, phone_number, 'active')
            )
            await db.commit()
            return {"id": num_id, "tenant_id": tenant_id, "phone_number": phone_number, "status": "active"}
        except Exception as e:
            logger.error(f"SQLite Error rent_phone_number: {e}")
            return None

async def assign_phone_number(phone_number: str, agent_id: Optional[str], tenant_id: str = DEFAULT_TENANT_ID):
    """Assign or unassign a phone number to/from an AI Employee agent."""
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        "UPDATE phone_numbers SET assigned_agent_id = $1 WHERE phone_number = $2 RETURNING *",
                        agent_id, phone_number
                    )
                    return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error assign_phone_number: {e}")
            
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "UPDATE phone_numbers SET assigned_agent_id = ? WHERE phone_number = ?",
                (agent_id, phone_number)
            )
            await db.commit()
            return {"phone_number": phone_number, "assigned_agent_id": agent_id}
        except Exception as e:
            logger.error(f"SQLite Error assign_phone_number: {e}")
            return None

# --- KNOWLEDGE ENGINE DATABASE HELPER FUNCTIONS ---

async def create_knowledge_document_record(
    doc_id: str,
    org_id: str,
    agent_id: str,
    name: str,
    source_type: str,
    source_url_or_path: str = None,
    file_size: int = 0,
    uploaded_by: str = None
) -> Dict[str, Any]:
    """Create a new knowledge document record in queued state."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO knowledge_documents (id, organization_id, agent_id, name, source_type, source_url_or_path, file_size, status, uploaded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?)""",
            (doc_id, str(org_id), str(agent_id), name, source_type, source_url_or_path, file_size, uploaded_by)
        )
        await db.commit()

    await record_audit_event(org_id, uploaded_by, agent_id, "knowledge.created", {"doc_id": doc_id, "name": name, "source_type": source_type})
    return await get_knowledge_document_by_id(doc_id, org_id, agent_id)

async def get_knowledge_documents(org_id: str, agent_id: str) -> List[Dict[str, Any]]:
    """Retrieve all knowledge documents for a specific agent in an organization."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM knowledge_documents WHERE organization_id = ? AND agent_id = ? ORDER BY created_at DESC",
            (str(org_id), str(agent_id))
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

async def get_knowledge_document_by_id(doc_id: str, org_id: str, agent_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a single knowledge document strictly verifying tenant and agent ownership."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM knowledge_documents WHERE id = ? AND organization_id = ? AND agent_id = ?",
            (str(doc_id), str(org_id), str(agent_id))
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def update_knowledge_document_record(doc_id: str, org_id: str, agent_id: str, update_data: Dict[str, Any]):
    """Update knowledge document status, chunk count, pages, or metadata."""
    await init_db()
    fields = []
    values = []
    for k, v in update_data.items():
        fields.append(f"{k} = ?")
        values.append(v)
    fields.append("updated_at = CURRENT_TIMESTAMP")

    values.extend([str(doc_id), str(org_id), str(agent_id)])
    sql = f"UPDATE knowledge_documents SET {', '.join(fields)} WHERE id = ? AND organization_id = ? AND agent_id = ?"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(sql, tuple(values))
        await db.commit()

async def delete_knowledge_document_record(doc_id: str, org_id: str, agent_id: str, user_id: str = None) -> bool:
    """Delete a knowledge document and purge its chunks and vector embeddings."""
    doc = await get_knowledge_document_by_id(doc_id, org_id, agent_id)
    if not doc:
        return False

    from backend.app.services.knowledge_service import vector_store
    await vector_store.delete_document_chunks(org_id, agent_id, doc_id)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM knowledge_chunks WHERE document_id = ?", (str(doc_id),))
        await db.execute("DELETE FROM knowledge_documents WHERE id = ? AND organization_id = ? AND agent_id = ?", (str(doc_id), str(org_id), str(agent_id)))
        await db.commit()

    await record_audit_event(org_id, user_id, agent_id, "knowledge.deleted", {"doc_id": doc_id, "name": doc.get("name")})
    return True

async def get_knowledge_health_stats(org_id: str, agent_id: str) -> Dict[str, Any]:
    """Calculate Knowledge Health metrics for an agent."""
    docs = await get_knowledge_documents(org_id, agent_id)
    total_docs = len(docs)
    completed_docs = sum(1 for d in docs if d.get("status") == "completed" and d.get("is_active") == 1)
    processing_docs = sum(1 for d in docs if d.get("status") in ("queued", "processing"))
    failed_docs = sum(1 for d in docs if d.get("status") == "failed")
    disabled_docs = sum(1 for d in docs if d.get("is_active") == 0)

    score = 100 if total_docs > 0 and failed_docs == 0 else max(0, 100 - (failed_docs * 25))

    return {
        "knowledgeScore": score,
        "totalDocuments": total_docs,
        "indexedDocuments": completed_docs,
        "processingDocuments": processing_docs,
        "failedDocuments": failed_docs,
        "disabledDocuments": disabled_docs,
        "lastSuccessfulIndex": datetime.utcnow().isoformat() if completed_docs > 0 else None
    }

async def record_search_log(org_id: str, agent_id: str, user_id: str, query: str, count: int, top_score: float):
    """Log knowledge search query debugging metadata."""
    import uuid as uuid_pkg
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO knowledge_search_logs (id, organization_id, agent_id, user_id, query, results_count, top_score) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid_pkg.uuid4()), str(org_id), str(agent_id), user_id, query, count, top_score)
        )
        await db.commit()

# ==========================================
# CAMPAIGN & OUTBOUND DISPATCH DATABASE HELPERS
# ==========================================

async def create_campaign_record(
    tenant_id: str,
    name: str,
    agent_id: str,
    caller_phone_number: str = None,
    concurrency_limit: int = 5,
    max_retries: int = 2,
    user_id: str = None
) -> Dict[str, Any]:
    """Create a new outbound campaign profile strictly scoped by tenant."""
    import uuid as uuid_pkg
    campaign_id = f"cmp_{uuid_pkg.uuid4().hex[:8]}"
    await init_db()

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        """INSERT INTO campaigns (id, tenant_id, name, agent_id, caller_phone_number, concurrency_limit, max_retries, status)
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING *""",
                        uuid_pkg.UUID(campaign_id.replace("cmp_", "")),
                        uuid_pkg.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id,
                        name, agent_id, caller_phone_number, concurrency_limit, max_retries, 'draft'
                    )
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error create_campaign_record: {e}")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO campaigns (id, organization_id, name, agent_id, caller_phone_number, concurrency_limit, max_retries, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (campaign_id, str(tenant_id), name, agent_id, caller_phone_number, concurrency_limit, max_retries, 'draft')
        )
        await db.commit()

    await record_audit_event(tenant_id, user_id, agent_id, "campaign.created", {"campaign_id": campaign_id, "name": name})
    return await get_campaign_by_id(campaign_id, tenant_id)

async def get_campaigns_for_tenant(tenant_id: str) -> List[Dict[str, Any]]:
    """Retrieve all campaigns belonging to the authenticated tenant."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch("SELECT * FROM campaigns WHERE tenant_id = $1 ORDER BY created_at DESC", uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id)
                    return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_campaigns_for_tenant: {e}")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM campaigns WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

async def get_campaign_by_id(campaign_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a single campaign strictly matching tenant scope."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow("SELECT * FROM campaigns WHERE id = $1 AND tenant_id = $2", campaign_id, uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id)
                    return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_campaign_by_id: {e}")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM campaigns WHERE id = ? AND organization_id = ?", (str(campaign_id), str(tenant_id))) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def update_campaign_status(campaign_id: str, tenant_id: str, status: str) -> bool:
    """Update campaign state (running, paused, completed, cancelled)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE campaigns SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (status, str(campaign_id), str(tenant_id))
        )
        await db.commit()
    return True

async def delete_campaign_record(campaign_id: str, tenant_id: str, user_id: str = None) -> bool:
    """Delete campaign and purge associated leads."""
    campaign = await get_campaign_by_id(campaign_id, tenant_id)
    if not campaign:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM campaign_leads WHERE campaign_id = ? AND organization_id = ?", (str(campaign_id), str(tenant_id)))
        await db.execute("DELETE FROM campaigns WHERE id = ? AND organization_id = ?", (str(campaign_id), str(tenant_id)))
        await db.commit()
    await record_audit_event(tenant_id, user_id, campaign_id, "campaign.deleted", {"campaign_id": campaign_id})
    return True

async def bulk_insert_campaign_leads(campaign_id: str, tenant_id: str, leads: List[Dict[str, Any]]) -> int:
    """Bulk insert leads into campaign_leads table."""
    import uuid as uuid_pkg
    records = []
    for l in leads:
        custom_vars = json.dumps(l.get("custom_variables", {})) if isinstance(l.get("custom_variables"), dict) else str(l.get("custom_variables") or "{}")
        records.append((
            str(tenant_id), str(campaign_id), l.get("name") or "Contact", l.get("phone_number"),
            custom_vars, "pending", 0, datetime.utcnow().isoformat()
        ))

    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            """INSERT INTO campaign_leads (organization_id, campaign_id, contact_name, phone_number, custom_variables, status, attempts, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            records
        )
        await db.execute(
            "UPDATE campaigns SET total_leads = total_leads + ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (len(records), str(campaign_id), str(tenant_id))
        )
        await db.commit()

    return len(records)

async def get_campaign_leads(campaign_id: str, tenant_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Retrieve leads for a campaign."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM campaign_leads WHERE campaign_id = ? AND organization_id = ? ORDER BY id DESC LIMIT ?", (str(campaign_id), str(tenant_id), limit)) as cursor:
            rows = await cursor.fetchall()
            results = []
            for r in rows:
                item = dict(r)
                if isinstance(item.get("custom_variables"), str):
                    try: item["custom_variables"] = json.loads(item["custom_variables"])
                    except: pass
                results.append(item)
            return results

async def get_next_pending_lead(campaign_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
    """Atomic fetch next pending lead for campaign dispatcher."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM campaign_leads WHERE campaign_id = ? AND organization_id = ? AND status = 'pending' ORDER BY id ASC LIMIT 1",
            (str(campaign_id), str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                lead = dict(row)
                await db.execute("UPDATE campaign_leads SET status = 'calling', attempts = attempts + 1 WHERE id = ?", (lead["id"],))
                await db.commit()
                if isinstance(lead.get("custom_variables"), str):
                    try: lead["custom_variables"] = json.loads(lead["custom_variables"])
                    except: pass
                return lead
            return None

async def update_campaign_lead_result(lead_id: str, tenant_id: str, status: str, disposition: str = None, duration_seconds: int = 0):
    """Update lead call outcome & campaign metrics."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT campaign_id FROM campaign_leads WHERE id = ?", (str(lead_id),)) as cursor:
            row = await cursor.fetchone()
            campaign_id = row["campaign_id"] if row else None

        await db.execute(
            "UPDATE campaign_leads SET status = ?, disposition = ?, call_duration_seconds = ?, completed_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (status, disposition or status, duration_seconds, str(lead_id), str(tenant_id))
        )

        if campaign_id:
            is_success = 1 if status in ("completed", "booked", "interested") else 0
            is_failed = 1 if status in ("failed", "busy", "no_answer") else 0
            await db.execute(
                """UPDATE campaigns SET completed_leads = completed_leads + 1,
                   successful_calls = successful_calls + ?,
                   failed_calls = failed_calls + ?,
                   updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?""",
                (is_success, is_failed, str(campaign_id), str(tenant_id))
            )

        await db.commit()

# ==========================================
# ENTERPRISE CRM DATABASE HELPERS
# ==========================================

async def create_or_update_crm_profile(
    tenant_id: str,
    phone_number: str,
    full_name: str = None,
    email: str = None,
    company_name: str = None,
    stage: str = "lead",
    lead_score: int = 0,
    memory_summary: str = None,
    custom_fields: Dict[str, Any] = None,
    user_id: str = None
) -> Dict[str, Any]:
    """Create or update a customer profile strictly scoped by tenant."""
    import uuid as uuid_pkg
    await init_db()
    c_fields = json.dumps(custom_fields or {}) if isinstance(custom_fields, dict) else str(custom_fields or "{}")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id, lead_score, memory_summary FROM crm_profiles WHERE organization_id = ? AND phone_number = ?", (str(tenant_id), str(phone_number))) as cursor:
            existing = await cursor.fetchone()

        if existing:
            pid = existing["id"]
            new_score = max(existing["lead_score"] or 0, lead_score)
            new_mem = f"{existing['memory_summary']}\n• {memory_summary}".strip() if existing["memory_summary"] and memory_summary else (memory_summary or existing["memory_summary"])
            await db.execute(
                """UPDATE crm_profiles SET full_name = COALESCE(?, full_name), email = COALESCE(?, email),
                   company_name = COALESCE(?, company_name), stage = ?, lead_score = ?,
                   memory_summary = ?, custom_fields = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE id = ? AND organization_id = ?""",
                (full_name, email, company_name, stage, new_score, new_mem, c_fields, pid, str(tenant_id))
            )
            await db.commit()
            return await get_crm_profile_by_id(pid, tenant_id)
        else:
            pid = f"crm_{uuid_pkg.uuid4().hex[:8]}"
            await db.execute(
                """INSERT INTO crm_profiles (id, organization_id, phone_number, full_name, email, company_name, stage, lead_score, memory_summary, custom_fields)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (pid, str(tenant_id), phone_number, full_name or "Unknown Lead", email, company_name, stage, lead_score, memory_summary, c_fields)
            )
            await db.commit()
            await record_audit_event(tenant_id, user_id, pid, "crm.profile_created", {"phone": phone_number, "name": full_name})
            return await get_crm_profile_by_id(pid, tenant_id)

async def get_crm_profiles_for_tenant(tenant_id: str, stage: str = None, search: str = None) -> List[Dict[str, Any]]:
    """Retrieve CRM profiles with optional stage filter and search query."""
    await init_db()
    sql = "SELECT * FROM crm_profiles WHERE organization_id = ?"
    params = [str(tenant_id)]

    if stage:
        sql += " AND stage = ?"
        params.append(stage)

    if search:
        sql += " AND (full_name LIKE ? OR phone_number LIKE ? OR email LIKE ? OR company_name LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])

    sql_ordered = sql + " ORDER BY updated_at DESC"
    sql_fallback = sql + " ORDER BY rowid DESC"

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(sql_ordered, tuple(params)) as cursor:
                rows = await cursor.fetchall()
        except Exception:
            async with db.execute(sql_fallback, tuple(params)) as cursor:
                rows = await cursor.fetchall()
        results = []
        for r in rows:
            item = dict(r)
            if isinstance(item.get("custom_fields"), str):
                try: item["custom_fields"] = json.loads(item["custom_fields"])
                except: pass
            results.append(item)
        return results

async def get_crm_profile_by_id(profile_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
    """Get single CRM profile strictly matching tenant scope."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM crm_profiles WHERE id = ? AND organization_id = ?", (str(profile_id), str(tenant_id))) as cursor:
            row = await cursor.fetchone()
            if row:
                item = dict(row)
                if isinstance(item.get("custom_fields"), str):
                    try: item["custom_fields"] = json.loads(item["custom_fields"])
                    except: pass
                return item
            return None

async def update_crm_profile_stage(profile_id: str, tenant_id: str, stage: str) -> bool:
    """Update lead pipeline stage (lead, contacted, demo_scheduled, negotiation, closed_won, closed_lost)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE crm_profiles SET stage = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (stage, str(profile_id), str(tenant_id))
        )
        await db.commit()
    await add_crm_activity_record(tenant_id, profile_id, "stage_changed", f"Pipeline stage moved to {stage.upper()}")
    return True

async def add_crm_activity_record(tenant_id: str, crm_profile_id: str, activity_type: str, title: str, description: str = None) -> Dict[str, Any]:
    """Log an activity timeline entry for a customer profile."""
    import uuid as uuid_pkg
    act_id = f"act_{uuid_pkg.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO crm_activities (id, organization_id, crm_profile_id, activity_type, title, description) VALUES (?, ?, ?, ?, ?, ?)",
            (act_id, str(tenant_id), str(crm_profile_id), activity_type, title, description)
        )
        await db.commit()
    return {"id": act_id, "activity_type": activity_type, "title": title, "description": description}

async def get_crm_profile_activities(profile_id: str, tenant_id: str) -> List[Dict[str, Any]]:
    """Retrieve activity timeline entries for a customer profile."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM crm_activities WHERE crm_profile_id = ? AND organization_id = ? ORDER BY id DESC", (str(profile_id), str(tenant_id))) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def delete_crm_profile_record(profile_id: str, tenant_id: str, user_id: str = None) -> bool:
    """Delete CRM profile and activity log."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM crm_profiles WHERE id = ? AND organization_id = ?", (str(profile_id), str(tenant_id))) as cursor:
            if not await cursor.fetchone():
                return False
        await db.execute("DELETE FROM crm_activities WHERE crm_profile_id = ? AND organization_id = ?", (str(profile_id), str(tenant_id)))
        await db.execute("DELETE FROM crm_profiles WHERE id = ? AND organization_id = ?", (str(profile_id), str(tenant_id)))
        await db.commit()
    await record_audit_event(tenant_id, user_id, profile_id, "crm.profile_deleted", {"profile_id": profile_id})
    return True

# ==========================================
# ENTERPRISE TELEPHONY DATABASE HELPERS
# ==========================================

async def provision_phone_number_record(
    tenant_id: str,
    phone_number: str,
    friendly_name: str = None,
    provider: str = "twilio",
    provider_number_id: str = None,
    country: str = "US",
    area_code: str = None,
    number_type: str = "local",
    voice_enabled: bool = True,
    sms_enabled: bool = True,
    inbound_enabled: bool = True,
    outbound_enabled: bool = True,
    status: str = "active",
    provisioning_status: str = "ACTIVE",
    provider_error_code: str = None,
    provider_error_message: str = None,
    user_id: str = None
) -> Dict[str, Any]:
    """Provision a new phone number record for a tenant."""
    import uuid as uuid_pkg
    num_id = f"num_{uuid_pkg.uuid4().hex[:8]}"
    fname = friendly_name or f"Business Direct ({phone_number[-4:]})"
    await init_db()

    # Lookup pricing for this provider, country, number_type
    provider_cost_monthly = None
    qeta_price_monthly = None
    setup_cost = 0.0
    currency = "INR"

    # Query from Postgres
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                p_row = await conn.fetchrow(
                    """SELECT provider_cost_monthly, qeta_price_monthly, setup_cost, currency 
                       FROM phone_number_pricing 
                       WHERE provider = $1 AND country = $2 AND number_type = $3 AND active = 1""",
                    provider, country.upper(), number_type
                )
                if p_row:
                    provider_cost_monthly = p_row["provider_cost_monthly"]
                    qeta_price_monthly = p_row["qeta_price_monthly"]
                    setup_cost = p_row["setup_cost"]
                    currency = p_row["currency"]
        except Exception as e:
            logger.error(f"Error fetching pg pricing: {e}")

    # Fallback to SQLite query
    if qeta_price_monthly is None:
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    """SELECT provider_cost_monthly, qeta_price_monthly, setup_cost, currency 
                       FROM phone_number_pricing 
                       WHERE provider = ? AND country = ? AND number_type = ? AND active = 1""",
                    (provider, country.upper(), number_type)
                ) as cursor:
                    p_row = await cursor.fetchone()
                    if p_row:
                        provider_cost_monthly = p_row[0]
                        qeta_price_monthly = p_row[1]
                        setup_cost = p_row[2]
                        currency = p_row[3]
        except Exception as e:
            logger.error(f"Error fetching SQLite pricing: {e}")

    # If no pricing is configured, enforce strict business rule: do not invent pricing
    if qeta_price_monthly is None:
        raise Exception(f"No active marketplace pricing rule configured for provider={provider}, country={country}, type={number_type}")

    # Determine KYC initial status (e.g. IN local DIDs default to PENDING review)
    initial_kyc_status = "PENDING" if country.upper() == "IN" else "APPROVED"

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        """INSERT INTO phone_numbers (
                            id, tenant_id, phone_number, friendly_name, provider, provider_number_id,
                            country, area_code, number_type, voice_enabled, sms_enabled, inbound_enabled,
                            outbound_enabled, status, provisioning_status, provider_error_code, provider_error_message,
                            provider_cost_monthly, qeta_price_monthly, setup_cost, currency, kyc_status, kyc_documents
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20, $21, $22, $23) RETURNING *""",
                        uuid_pkg.UUID(num_id) if len(num_id) == 36 else num_id,
                        uuid_pkg.UUID(tenant_id),
                        phone_number,
                        fname,
                        provider,
                        provider_number_id,
                        country.upper(),
                        area_code,
                        number_type,
                        voice_enabled,
                        sms_enabled,
                        inbound_enabled,
                        outbound_enabled,
                        status,
                        provisioning_status,
                        provider_error_code,
                        provider_error_message,
                        provider_cost_monthly,
                        qeta_price_monthly,
                        setup_cost,
                        currency,
                        initial_kyc_status,
                        "[]"
                    )
                    await record_audit_event(tenant_id, user_id, num_id, "telephony.number_provisioned", {"phone": phone_number})
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error provision_phone_number_record: {e}. Falling back to SQLite.")

    # SQLite
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO phone_numbers (
                id, organization_id, phone_number, friendly_name, provider, provider_number_id,
                country, area_code, number_type, voice_enabled, sms_enabled, inbound_enabled,
                outbound_enabled, status, provisioning_status, provider_error_code, provider_error_message,
                provider_cost_monthly, qeta_price_monthly, setup_cost, currency, kyc_status, kyc_documents
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                num_id,
                str(tenant_id),
                phone_number,
                fname,
                provider,
                provider_number_id,
                country.upper(),
                area_code,
                number_type,
                1 if voice_enabled else 0,
                1 if sms_enabled else 0,
                1 if inbound_enabled else 0,
                1 if outbound_enabled else 0,
                status,
                provisioning_status,
                provider_error_code,
                provider_error_message,
                provider_cost_monthly,
                qeta_price_monthly,
                setup_cost,
                currency,
                initial_kyc_status,
                "[]"
            )
        )
        await db.commit()

    await record_audit_event(tenant_id, user_id, num_id, "telephony.number_provisioned", {"phone": phone_number})
    return {
        "id": num_id,
        "phone_number": phone_number,
        "friendly_name": fname,
        "provider": provider,
        "provider_number_id": provider_number_id,
        "country": country,
        "area_code": area_code,
        "number_type": number_type,
        "voice_enabled": voice_enabled,
        "sms_enabled": sms_enabled,
        "inbound_enabled": inbound_enabled,
        "outbound_enabled": outbound_enabled,
        "status": status,
        "provisioning_status": provisioning_status,
        "provider_cost_monthly": provider_cost_monthly,
        "qeta_price_monthly": qeta_price_monthly,
        "setup_cost": setup_cost,
        "currency": currency,
        "kyc_status": initial_kyc_status
    }

async def rent_phone_number_record(
    tenant_id: str,
    phone_number: str,
    friendly_name: str = None,
    provider: str = "twilio",
    user_id: str = None
) -> Dict[str, Any]:
    """Backward-compatible wrapper for rent_phone_number_record."""
    return await provision_phone_number_record(
        tenant_id=tenant_id,
        phone_number=phone_number,
        friendly_name=friendly_name,
        provider=provider,
        user_id=user_id
    )

async def get_phone_numbers_for_tenant(tenant_id: str) -> List[Dict[str, Any]]:
    """Retrieve all phone numbers owned by tenant (excluding RELEASED numbers)."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                rows = await conn.fetch("SELECT * FROM phone_numbers WHERE status != 'released' ORDER BY id DESC")
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_phone_numbers_for_tenant: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM phone_numbers WHERE organization_id = ? AND status != 'released' ORDER BY id DESC", (str(tenant_id),)) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def assign_phone_number_to_agent(phone_id: str, tenant_id: str, agent_id: Optional[str]) -> bool:
    """Bind/Unbind phone number to specific AI Agent."""
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    "UPDATE phone_numbers SET assigned_agent_id = $1 WHERE id = $2 AND tenant_id = $3",
                    agent_id, uuid_pkg.UUID(phone_id) if len(phone_id) == 36 else phone_id, uuid_pkg.UUID(tenant_id)
                )
                return True
        except Exception as e:
            logger.error(f"PostgreSQL Error assign_phone_number_to_agent: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE phone_numbers SET assigned_agent_id = ? WHERE id = ? AND organization_id = ?",
            (agent_id, str(phone_id), str(tenant_id))
        )
        await db.commit()
    return True

async def delete_phone_number_record(phone_id: str, tenant_id: str, user_id: str = None) -> bool:
    """Soft release phone number from tenant organization (mark RELEASED, disable routing)."""
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow(
                        "SELECT 1 FROM phone_numbers WHERE id = $1 AND tenant_id = $2",
                        uuid_pkg.UUID(phone_id) if len(phone_id) == 36 else phone_id, uuid_pkg.UUID(tenant_id)
                    )
                    if not row:
                        return False
                    await conn.execute(
                        "UPDATE phone_numbers SET status = 'released', provisioning_status = 'RELEASED', assigned_agent_id = NULL, released_at = CURRENT_TIMESTAMP WHERE id = $1 AND tenant_id = $2",
                        uuid_pkg.UUID(phone_id) if len(phone_id) == 36 else phone_id, uuid_pkg.UUID(tenant_id)
                    )
                    await record_audit_event(tenant_id, user_id, phone_id, "telephony.number_released", {"number_id": phone_id})
                    return True
        except Exception as e:
            logger.error(f"PostgreSQL Error delete_phone_number_record: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM phone_numbers WHERE id = ? AND organization_id = ?", (str(phone_id), str(tenant_id))) as cursor:
            if not await cursor.fetchone():
                return False
        await db.execute(
            "UPDATE phone_numbers SET status = 'released', provisioning_status = 'RELEASED', assigned_agent_id = NULL, released_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (str(phone_id), str(tenant_id))
        )
        await db.commit()
    await record_audit_event(tenant_id, user_id, phone_id, "telephony.number_released", {"number_id": phone_id})
    return True

async def get_phone_number_by_digits(phone_number: str) -> Optional[Dict[str, Any]]:
    """Retrieve phone number record matching raw E.164 digits."""
    await init_db()
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM phone_numbers WHERE phone_number = $1 LIMIT 1", phone_number)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"PostgreSQL Error get_phone_number_by_digits: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM phone_numbers WHERE phone_number = ? LIMIT 1", (str(phone_number),)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def create_sip_trunk_record(
    tenant_id: str,
    name: str,
    outbound_address: str,
    username: str = None,
    auth_realm: str = None,
    user_id: str = None
) -> Dict[str, Any]:
    """Register custom enterprise SIP trunk profile."""
    import uuid as uuid_pkg
    trunk_id = f"sip_{uuid_pkg.uuid4().hex[:8]}"
    await init_db()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO sip_trunks (id, organization_id, name, outbound_address, username, auth_realm, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (trunk_id, str(tenant_id), name, outbound_address, username, auth_realm, 1)
        )
        await db.commit()

    await record_audit_event(tenant_id, user_id, trunk_id, "telephony.sip_trunk_created", {"name": name})
    return {"id": trunk_id, "name": name, "outbound_address": outbound_address, "username": username, "auth_realm": auth_realm, "is_active": 1}

async def get_sip_trunks_for_tenant(tenant_id: str) -> List[Dict[str, Any]]:
    """Retrieve custom SIP trunks for tenant."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM sip_trunks WHERE organization_id = ? ORDER BY id DESC", (str(tenant_id),)) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def delete_sip_trunk_record(trunk_id: str, tenant_id: str, user_id: str = "user_system") -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute("DELETE FROM sip_trunks WHERE id = ? AND organization_id = ?", (str(trunk_id), str(tenant_id)))
        await db.commit()
        if res.rowcount == 0:
            return False
    await record_audit_event(tenant_id, user_id, trunk_id, "telephony.sip_trunk_deleted", {"trunk_id": trunk_id})
    return True

# ==========================================
# ENTERPRISE TELEMETRY & AGENT HEALTH HELPERS
# ==========================================

async def record_turn_telemetry(
    tenant_id: str,
    room_name: str,
    turn_id: str = None,
    stt_ms: float = 0.0,
    llm_ms: float = 0.0,
    tts_ms: float = 0.0,
    ttft_ms: float = 0.0,
    tts_synthesis_ms: float = 0.0,
    vad_ms: float = 0.0,
    interrupted: int = 0,
    error_occurred: int = 0
):
    """Record turn-by-turn latency telemetry."""
    import uuid as uuid_pkg
    t_id = f"tel_{uuid_pkg.uuid4().hex[:8]}"
    await init_db()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO telemetry (id, tenant_id, room_name, turn_id, stt_ms, llm_ms, tts_ms, ttft_ms, tts_synthesis_ms, vad_ms, interrupted, error_occurred, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (t_id, str(tenant_id), room_name, turn_id or t_id, stt_ms, llm_ms, tts_ms, ttft_ms, tts_synthesis_ms, vad_ms, interrupted, error_occurred)
        )
        await db.commit()

async def get_telemetry_summary_for_tenant(tenant_id: str) -> Dict[str, Any]:
    """Calculate aggregate SLA metrics (Avg TTFT, STT, LLM, TTS, Interruption Rate)."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT COUNT(*) as total_turns,
                      AVG(ttft_ms) as avg_ttft,
                      AVG(stt_ms) as avg_stt,
                      AVG(llm_ms) as avg_llm,
                      AVG(tts_synthesis_ms) as avg_tts_synthesis,
                      SUM(interrupted) as total_interrupted,
                      SUM(error_occurred) as total_errors
               FROM telemetry WHERE tenant_id = ?""",
            (str(tenant_id),)
        ) as cursor:
            row = await cursor.fetchone()
            if row and row["total_turns"] and row["total_turns"] > 0:
                t = row["total_turns"]
                return {
                    "totalTurns": t,
                    "avgTTFTMs": round(row["avg_ttft"] or 420.0, 1),
                    "avgSTTMs": round(row["avg_stt"] or 180.0, 1),
                    "avgLLMMs": round(row["avg_llm"] or 210.0, 1),
                    "avgTTSSynthesisMs": round(row["avg_tts_synthesis"] or 110.0, 1),
                    "interruptionRatePct": round(((row["total_interrupted"] or 0) / t) * 100, 1),
                    "errorRatePct": round(((row["total_errors"] or 0) / t) * 100, 1),
                    "slaMet": (row["avg_ttft"] or 420.0) < 800.0
                }

    # Default baseline if no telemetry recorded yet
    return {
        "totalTurns": 0,
        "avgTTFTMs": 380.0,
        "avgSTTMs": 150.0,
        "avgLLMMs": 190.0,
        "avgTTSSynthesisMs": 95.0,
        "interruptionRatePct": 2.5,
        "errorRatePct": 0.0,
        "slaMet": True
    }

async def get_turn_telemetry_logs_for_tenant(tenant_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Get turn-by-turn latency logs."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM telemetry WHERE tenant_id = ? ORDER BY id DESC LIMIT ?", (str(tenant_id), limit)) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def record_agent_health_audit(
    tenant_id: str,
    agent_id: str,
    overall_score: int,
    knowledge_score: int,
    latency_score: int,
    accuracy_score: int,
    audit_report: Dict[str, Any]
) -> Dict[str, Any]:
    """Store computed Agent Health Audit scorecard."""
    import uuid as uuid_pkg
    audit_id = f"aud_{uuid_pkg.uuid4().hex[:8]}"
    report_json = json.dumps(audit_report)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO agent_health_audits (id, organization_id, agent_id, overall_score, knowledge_score, latency_score, accuracy_score, audit_report)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (audit_id, str(tenant_id), str(agent_id), overall_score, knowledge_score, latency_score, accuracy_score, report_json)
        )
        await db.commit()

    return {
        "id": audit_id,
        "agent_id": agent_id,
        "overall_score": overall_score,
        "knowledge_score": knowledge_score,
        "latency_score": latency_score,
        "accuracy_score": accuracy_score,
        "audit_report": audit_report
    }

async def get_latest_agent_health_audit(tenant_id: str, agent_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve latest Agent Health Audit scorecard."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM agent_health_audits WHERE organization_id = ? AND agent_id = ? ORDER BY id DESC LIMIT 1",
            (str(tenant_id), str(agent_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                item = dict(row)
                if isinstance(item.get("audit_report"), str):
                    try: item["audit_report"] = json.loads(item["audit_report"])
                    except: pass
                return item
            return None

# ==========================================
# PHASE 8 — DNC SUPPRESSION LIST HELPERS
# ==========================================

async def get_dnc_list(tenant_id: str) -> List[Dict[str, Any]]:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM dnc_suppression_list WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def add_dnc_number(tenant_id: str, phone_number: str, reason: str = "opt_out") -> Dict[str, Any]:
    await init_db()
    clean_phone = phone_number.strip()
    if not clean_phone.startswith("+"):
        clean_phone = "+" + clean_phone.lstrip("+")
    dnc_id = f"dnc_{uuid.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO dnc_suppression_list (id, organization_id, phone_number, reason) VALUES (?, ?, ?, ?)",
            (dnc_id, str(tenant_id), clean_phone, reason)
        )
        await db.commit()
    await record_audit_event(tenant_id, "user_system", dnc_id, "dnc.added", {"phone_number": clean_phone, "reason": reason})
    return {"id": dnc_id, "phone_number": clean_phone, "reason": reason}

async def remove_dnc_number(dnc_id: str, tenant_id: str) -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute("DELETE FROM dnc_suppression_list WHERE id = ? AND organization_id = ?", (str(dnc_id), str(tenant_id)))
        await db.commit()
        return res.rowcount > 0

async def is_phone_dnc(tenant_id: str, phone_number: str) -> bool:
    await init_db()
    clean_phone = phone_number.strip()
    if not clean_phone.startswith("+"):
        clean_phone = "+" + clean_phone.lstrip("+")
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM dnc_suppression_list WHERE organization_id = ? AND phone_number = ?", (str(tenant_id), clean_phone)) as cursor:
            row = await cursor.fetchone()
            return row is not None

# ==========================================
# PHASE 8 — API KEYS HELPERS
# ==========================================

import hashlib

async def create_api_key_record(tenant_id: str, name: str, scopes: List[str] = None) -> Dict[str, Any]:
    await init_db()
    key_id = f"key_{uuid.uuid4().hex[:8]}"
    raw_secret = f"qeta_sk_{uuid.uuid4().hex}"
    key_prefix = raw_secret[:12]
    key_hash = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()
    scopes_str = ",".join(scopes or ["agents:read", "calls:read", "contacts:read"])

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO api_keys (id, organization_id, name, key_hash, key_prefix, scopes) VALUES (?, ?, ?, ?, ?, ?)",
            (key_id, str(tenant_id), name, key_hash, key_prefix, scopes_str)
        )
        await db.commit()
    await record_audit_event(tenant_id, "user_system", key_id, "api_key.created", {"name": name, "scopes": scopes_str})
    return {
        "id": key_id,
        "name": name,
        "keyPrefix": key_prefix,
        "apiKeySecret": raw_secret, # Returned ONCE to client
        "scopes": scopes or ["agents:read", "calls:read", "contacts:read"]
    }

async def get_api_keys_for_tenant(tenant_id: str) -> List[Dict[str, Any]]:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id, organization_id, name, key_prefix, scopes, created_at, last_used_at FROM api_keys WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
            keys = [dict(r) for r in await cursor.fetchall()]
            for k in keys:
                if k.get("scopes") and isinstance(k["scopes"], str):
                    k["scopes"] = k["scopes"].split(",")
            return keys

async def revoke_api_key_record(key_id: str, tenant_id: str) -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute("DELETE FROM api_keys WHERE id = ? AND organization_id = ?", (str(key_id), str(tenant_id)))
        await db.commit()
        return res.rowcount > 0

# ==========================================
# PHASE 8 — CALENDAR & APPOINTMENT HELPERS
# ==========================================

async def check_calendar_slot_availability(tenant_id: str, start_time: str, end_time: str) -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT 1 FROM calendar_events 
               WHERE organization_id = ? AND (
                 (start_time <= ? AND end_time > ?) OR
                 (start_time < ? AND end_time >= ?)
               )""",
            (str(tenant_id), start_time, start_time, end_time, end_time)
        ) as cursor:
            conflict = await cursor.fetchone()
            return conflict is None

async def create_calendar_event_record(
    tenant_id: str,
    appointment_id: str,
    event_title: str,
    start_time: str,
    end_time: str,
    provider: str = "google",
    calendar_id: str = "primary"
) -> Dict[str, Any]:
    await init_db()
    event_id = f"evt_{uuid.uuid4().hex[:8]}"
    ext_id = f"ext_gcal_{uuid.uuid4().hex[:12]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO calendar_events (id, organization_id, appointment_id, external_event_id, provider, calendar_id, event_title, start_time, end_time)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (event_id, str(tenant_id), appointment_id, ext_id, provider, calendar_id, event_title, start_time, end_time)
        )
        await db.commit()
    return {
        "id": event_id,
        "external_event_id": ext_id,
        "provider": provider,
        "start_time": start_time,
        "end_time": end_time
    }

# ==========================================
# PHASE 8 — NORMALIZED CONTACT IMPORT & CRM HELPERS
# ==========================================

def normalize_phone_number(raw_phone: str) -> Optional[str]:
    if not raw_phone:
        return None
    cleaned = "".join(c for c in str(raw_phone) if c.isdigit() or c == "+")
    if not cleaned:
        return None
    if not cleaned.startswith("+"):
        if len(cleaned) == 10:
            cleaned = "+1" + cleaned # Default US/IN 10-digit
        else:
            cleaned = "+" + cleaned
    if len(cleaned) < 8 or len(cleaned) > 16:
        return None
    return cleaned

async def import_normalized_contacts(tenant_id: str, contacts_list: List[Dict[str, Any]], user_id: str = "user_system") -> Dict[str, Any]:
    await init_db()
    imported_count = 0
    duplicates_skipped = 0
    invalid_numbers = 0
    inserted_profiles = []

    async with aiosqlite.connect(DB_PATH) as db:
        for item in contacts_list:
            raw_phone = item.get("phone") or item.get("phoneNumber") or item.get("phone_number")
            clean_phone = normalize_phone_number(raw_phone)
            if not clean_phone:
                invalid_numbers += 1
                continue

            # Check if phone exists for organization
            async with db.execute("SELECT id FROM crm_profiles WHERE organization_id = ? AND phone_number = ?", (str(tenant_id), clean_phone)) as cursor:
                existing = await cursor.fetchone()
                if existing:
                    duplicates_skipped += 1
                    continue

            p_id = f"crm_{uuid.uuid4().hex[:8]}"
            full_name = item.get("name") or item.get("fullName") or item.get("full_name") or "Valued Lead"
            email = item.get("email")
            company = item.get("company") or item.get("companyName")
            stage = item.get("stage") or "lead"
            lead_score = int(item.get("leadScore") or 50)
            cust_fields = json.dumps(item.get("customFields") or {})

            await db.execute(
                """INSERT INTO crm_profiles (id, organization_id, phone_number, full_name, email, company_name, stage, lead_score, custom_fields)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (p_id, str(tenant_id), clean_phone, full_name, email, company, stage, lead_score, cust_fields)
            )
            imported_count += 1
            inserted_profiles.append({"id": p_id, "name": full_name, "phone": clean_phone})

        await db.commit()

    await record_audit_event(tenant_id, user_id, f"import_{imported_count}", "crm.contacts_imported", {
        "imported": imported_count,
        "duplicates_skipped": duplicates_skipped,
        "invalid_numbers": invalid_numbers
    })

    return {
        "importedCount": imported_count,
        "duplicatesSkipped": duplicates_skipped,
        "invalidNumbers": invalid_numbers,
        "profiles": inserted_profiles
    }

# ==========================================
# PHASE 8 — BILLING & USAGE HELPERS
# ==========================================

async def get_tenant_billing_usage(tenant_id: str) -> Dict[str, Any]:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        # Total calls and minutes
        async with db.execute("SELECT COUNT(*), COALESCE(SUM(duration_seconds), 0) FROM calls WHERE organization_id = ?", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            total_calls = row[0] or 0
            total_seconds = row[1] or 0.0

        # Free 2-minute test calls vs paid calls
        async with db.execute("SELECT COUNT(*) FROM calls WHERE organization_id = ? AND (is_test_call = 1 OR room_name LIKE 'test-%')", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            test_calls_count = row[0] or 0

        # Active agents count
        async with db.execute("SELECT COUNT(*) FROM agents WHERE organization_id = ?", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            agents_count = row[0] or 0

        # Phone numbers count
        async with db.execute("SELECT COUNT(*) FROM phone_numbers WHERE organization_id = ?", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            phone_count = row[0] or 0

        # Knowledge docs count
        async with db.execute("SELECT COUNT(*) FROM knowledge_documents WHERE organization_id = ?", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            knowledge_count = row[0] or 0

        used_minutes = round(total_seconds / 60.0, 1)
        paid_calls_count = max(0, total_calls - test_calls_count)

        return {
            "plan": "Enterprise Voice Pro",
            "usedMinutes": used_minutes,
            "includedMinutes": 5000,
            "totalCalls": total_calls,
            "paidCalls": paid_calls_count,
            "freeTestCalls": test_calls_count,
            "activeAgents": agents_count,
            "phoneNumbers": phone_count,
            "knowledgeDocuments": knowledge_count,
            "estimatedCostUsd": round(used_minutes * 0.05, 2)
        }

# ==========================================
# PHASE 8 — CALL OUTCOME CLASSIFIER & TEST CALL
# ==========================================

async def update_call_outcome_and_score(call_id: str, tenant_id: str, outcome: str, lead_score: int, transcript_text: str = None) -> Dict[str, Any]:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE calls SET outcome = ?, lead_score = ? WHERE (id = ? OR room_name = ?) AND organization_id = ?",
            (outcome, lead_score, str(call_id), str(call_id), str(tenant_id))
        )
        # Fetch call details to update associated CRM profile if phone exists
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT phone_number FROM calls WHERE (id = ? OR room_name = ?) AND organization_id = ?", (str(call_id), str(call_id), str(tenant_id))) as cursor:
            call_row = await cursor.fetchone()
            if call_row and call_row["phone_number"]:
                phone = call_row["phone_number"]
                stage = "qualified" if outcome in ("interested", "appointment_booked") else "contacted"
                if outcome == "appointment_booked":
                    stage = "demo_scheduled"
                await db.execute(
                    "UPDATE crm_profiles SET stage = ?, lead_score = MAX(lead_score, ?) WHERE organization_id = ? AND phone_number = ?",
                    (stage, lead_score, str(tenant_id), phone)
                )
        await db.commit()
    return {"call_id": call_id, "outcome": outcome, "lead_score": lead_score}

async def record_test_call_record(
    tenant_id: str,
    agent_id: str,
    phone_number: str,
    duration_seconds: float,
    transcript: List[Dict[str, Any]],
    voice_used: str,
    model_used: str,
    outcome: str = "completed"
) -> Dict[str, Any]:
    await init_db()
    call_id = f"test_{uuid.uuid4().hex[:8]}"
    room_name = f"test-{phone_number.replace('+', '')}-{uuid.uuid4().hex[:4]}"
    now_iso = datetime.now().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO calls (id, room_name, phone_number, status, duration_seconds, voice_used, model_used, started_at, ended_at, organization_id, is_test_call, outcome, agent_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (call_id, room_name, phone_number, "completed", duration_seconds, voice_used, model_used, now_iso, now_iso, str(tenant_id), outcome, str(agent_id))
        )
        for idx, item in enumerate(transcript):
            speaker = item.get("speaker") or item.get("role") or "user"
            msg = item.get("text") or item.get("message") or ""
            ts = float(item.get("timestamp") or idx * 2.0)
            await db.execute(
                "INSERT INTO transcripts (room_name, speaker, message, timestamp, organization_id) VALUES (?, ?, ?, ?, ?)",
                (room_name, speaker, msg, ts, str(tenant_id))
            )
        await db.commit()

    return {
        "call_id": call_id,
        "room_name": room_name,
        "phone_number": phone_number,
        "duration_seconds": duration_seconds,
        "status": "completed",
        "is_test_call": True,
        "outcome": outcome,
        "voice_used": voice_used,
        "model_used": model_used,
        "transcript": transcript
    }

async def get_dashboard_summary_data(tenant_id: str = DEFAULT_TENANT_ID) -> Dict[str, Any]:
    """Calculate real organization-scoped KPIs, activity, appointments, calls, and campaigns."""
    await init_db()
    today_str = datetime.now().strftime("%Y-%m-%d")

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    org_uuid = uuid.UUID(tenant_id) if '-' in str(tenant_id) else tenant_id
                    
                    agents_rows = await conn.fetch("SELECT * FROM agents WHERE organization_id = $1 ORDER BY created_at DESC", org_uuid)
                    agents = [_normalize_agent_dict(dict(r)) for r in agents_rows]
                    
                    app_rows = await conn.fetch("SELECT * FROM appointments WHERE organization_id = $1 ORDER BY date ASC, time ASC", org_uuid)
                    appointments = [dict(r) for r in app_rows]
                    today_appointments = [a for a in appointments if a.get("date") == today_str or not a.get("date")]
                    
                    calls_rows = await conn.fetch("SELECT * FROM calls WHERE organization_id = $1 ORDER BY started_at DESC", org_uuid)
                    all_calls = [dict(r) for r in calls_rows]
                    calls_today = [c for c in all_calls if c.get("started_at") and str(c["started_at"]).startswith(today_str)]
                    
                    crm_rows = await conn.fetch("SELECT * FROM crm_profiles WHERE organization_id = $1", org_uuid)
                    profiles = [dict(r) for r in crm_rows]
                    interested_leads = [p for p in profiles if (p.get("stage") in ("demo_scheduled", "negotiation", "won", "qualified")) or (p.get("lead_score") and p["lead_score"] >= 70)]
                    
                    camp_rows = await conn.fetch("SELECT * FROM campaigns WHERE organization_id = $1 ORDER BY created_at DESC", org_uuid)
                    campaigns = [dict(r) for r in camp_rows]

                    total_calls_cnt = len(all_calls)
                    total_apps_cnt = len(appointments)
                    conv_rate = round((total_apps_cnt / total_calls_cnt) * 100, 1) if total_calls_cnt > 0 else 0.0
                    active_agents_cnt = len([a for a in agents if a.get("status") == "Active"])

                    for agent in agents:
                        a_id = str(agent["id"])
                        a_calls = [c for c in all_calls if str(c.get("agent_id")) == a_id]
                        agent["calls_today"] = len(a_calls)
                        agent["leads_count"] = len([c for c in a_calls if c.get("outcome") in ("interested", "appointment_booked")])
                        agent["appointments_count"] = len([c for c in a_calls if c.get("outcome") == "appointment_booked"])

                    return {
                        "calls_today": len(calls_today),
                        "interested_leads": len(interested_leads),
                        "appointments_booked": len(today_appointments),
                        "total_appointments": total_apps_cnt,
                        "conversion_rate": conv_rate,
                        "active_agents": active_agents_cnt,
                        "agents": agents,
                        "today_appointments": today_appointments,
                        "recent_calls": all_calls[:5],
                        "campaigns": campaigns
                    }
        except Exception as e:
            logger.error(f"PostgreSQL Error get_dashboard_summary_data: {e}. Falling back to SQLite.")

    # SQLite Fallback
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        try:
            async with db.execute("SELECT * FROM agents WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
                agents = [_normalize_agent_dict(dict(r)) for r in await cursor.fetchall()]
        except Exception:
            async with db.execute("SELECT * FROM agents WHERE organization_id = ? ORDER BY rowid DESC", (str(tenant_id),)) as cursor:
                agents = [_normalize_agent_dict(dict(r)) for r in await cursor.fetchall()]

        async with db.execute("SELECT * FROM appointments WHERE organization_id = ? ORDER BY date ASC, time ASC", (str(tenant_id),)) as cursor:
            appointments = [dict(r) for r in await cursor.fetchall()]

        async with db.execute("SELECT * FROM calls WHERE organization_id = ? ORDER BY started_at DESC", (str(tenant_id),)) as cursor:
            all_calls = [dict(r) for r in await cursor.fetchall()]

        async with db.execute("SELECT * FROM crm_profiles WHERE organization_id = ?", (str(tenant_id),)) as cursor:
            profiles = [dict(r) for r in await cursor.fetchall()]

        async with db.execute("SELECT * FROM campaigns WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
            campaigns = [dict(r) for r in await cursor.fetchall()]

        today_appointments = [a for a in appointments if a.get("date") == today_str or not a.get("date")]
        calls_today = [c for c in all_calls if c.get("started_at") and str(c["started_at"]).startswith(today_str)]
        interested_leads = [p for p in profiles if (p.get("stage") in ("demo_scheduled", "negotiation", "won", "qualified")) or (p.get("lead_score") and p["lead_score"] >= 70)]

        total_calls_cnt = len(all_calls)
        total_apps_cnt = len(appointments)
        conv_rate = round((total_apps_cnt / total_calls_cnt) * 100, 1) if total_calls_cnt > 0 else 0.0
        active_agents_cnt = len([a for a in agents if a.get("status") == "Active"])

        for agent in agents:
            a_id = str(agent["id"])
            a_calls = [c for c in all_calls if str(c.get("agent_id")) == a_id]
            agent["calls_today"] = len(a_calls)
            agent["leads_count"] = len([c for c in a_calls if c.get("outcome") in ("interested", "appointment_booked")])
            agent["appointments_count"] = len([c for c in a_calls if c.get("outcome") == "appointment_booked"])

        return {
            "calls_today": len(calls_today),
            "interested_leads": len(interested_leads),
            "appointments_booked": len(today_appointments),
            "total_appointments": total_apps_cnt,
            "conversion_rate": conv_rate,
            "active_agents": active_agents_cnt,
            "agents": agents,
            "today_appointments": today_appointments,
            "recent_calls": all_calls[:5],
            "campaigns": campaigns
        }

async def check_and_use_test_call_allowance(organization_id: str, user_id: str, call_id: str, duration_seconds: float) -> bool:
    """Check if the organization/user combination has a remaining test call allowance, and consume it if so."""
    await init_db()
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT used FROM test_call_allowance WHERE organization_id = $1 AND user_id = $2",
                    uuid_pkg.UUID(organization_id) if len(organization_id) == 36 else organization_id,
                    uuid_pkg.UUID(user_id) if len(user_id) == 36 else user_id
                )
                if row and row["used"] >= 1:
                    return False
                
                await conn.execute(
                    """INSERT INTO test_call_allowance (organization_id, user_id, used, used_at, call_id, duration_seconds)
                       VALUES ($1, $2, 1, CURRENT_TIMESTAMP, $3, $4)
                       ON CONFLICT (organization_id, user_id) DO UPDATE SET used = 1, used_at = CURRENT_TIMESTAMP, call_id = $3, duration_seconds = $4""",
                    uuid_pkg.UUID(organization_id) if len(organization_id) == 36 else organization_id,
                    uuid_pkg.UUID(user_id) if len(user_id) == 36 else user_id,
                    call_id,
                    duration_seconds
                )
                return True
        except Exception as e:
            logger.error(f"PostgreSQL Error check_and_use_test_call_allowance: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT used FROM test_call_allowance WHERE organization_id = ? AND user_id = ?",
            (str(organization_id), str(user_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row and row["used"] >= 1:
                return False
        
        await db.execute(
            """INSERT INTO test_call_allowance (organization_id, user_id, used, used_at, call_id, duration_seconds)
               VALUES (?, ?, 1, CURRENT_TIMESTAMP, ?, ?)
               ON CONFLICT (organization_id, user_id) DO UPDATE SET used = 1, used_at = CURRENT_TIMESTAMP, call_id = EXCLUDED.call_id, duration_seconds = EXCLUDED.duration_seconds""",
            (str(organization_id), str(user_id), call_id, duration_seconds)
        )
        await db.commit()
        return True

async def delete_test_call_allowance(organization_id: str, user_id: str) -> None:
    """Delete a test call allowance record (e.g. if the call failed to initiate)."""
    await init_db()
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        "DELETE FROM test_call_allowance WHERE organization_id = $1 AND user_id = $2",
                        uuid_pkg.UUID(organization_id) if len(organization_id) == 36 else organization_id,
                        uuid_pkg.UUID(user_id) if len(user_id) == 36 else user_id
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error delete_test_call_allowance: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM test_call_allowance WHERE organization_id = ? AND user_id = ?",
            (str(organization_id), str(user_id))
        )
        await db.commit()

async def get_test_call_allowance_remaining(organization_id: str, user_id: str) -> int:
    """Return the number of remaining free test calls (0 or 1)."""
    await init_db()
    pool = await get_pg_pool()
    import uuid as uuid_pkg
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT used FROM test_call_allowance WHERE organization_id = $1 AND user_id = $2",
                    uuid_pkg.UUID(organization_id) if len(organization_id) == 36 else organization_id,
                    uuid_pkg.UUID(user_id) if len(user_id) == 36 else user_id
                )
                if row and row["used"] >= 1:
                    return 0
                return 1
        except Exception as e:
            logger.error(f"PostgreSQL Error get_test_call_allowance_remaining: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT used FROM test_call_allowance WHERE organization_id = ? AND user_id = ?",
            (str(organization_id), str(user_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row and row["used"] >= 1:
                return 0
            return 1

async def calculate_call_costs(
    duration_seconds: float,
    provider: str,
    direction: str,
    destination_country: str = "US"
) -> Dict[str, Any]:
    """Calculate the provider cost, Qeta internal infrastructure cost, and customer charge based on call duration and pricing rate cards."""
    provider_cost_per_minute = 0.0
    qeta_cost_per_minute = 0.0
    customer_charge_per_minute = 0.0
    currency = "INR"

    dest = (destination_country or "US").upper()
    prov = (provider or "vobiz").lower()
    direc = (direction or "outbound").lower()

    # Query rate card
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """SELECT provider_cost_per_minute, qeta_cost_per_minute, customer_charge_per_minute, currency 
                       FROM call_pricing 
                       WHERE provider = $1 AND direction = $2 AND destination_country = $3""",
                    prov, direc, dest
                )
                if row:
                    provider_cost_per_minute = row["provider_cost_per_minute"]
                    qeta_cost_per_minute = row["qeta_cost_per_minute"]
                    customer_charge_per_minute = row["customer_charge_per_minute"]
                    currency = row["currency"]
        except Exception as e:
            logger.error(f"Error fetching PG call pricing: {e}")

    if not provider_cost_per_minute:
        # Fallback to SQLite
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    """SELECT provider_cost_per_minute, qeta_cost_per_minute, customer_charge_per_minute, currency 
                       FROM call_pricing 
                       WHERE provider = ? AND direction = ? AND destination_country = ?""",
                    (prov, direc, dest)
                ) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        provider_cost_per_minute = row[0]
                        qeta_cost_per_minute = row[1]
                        customer_charge_per_minute = row[2]
                        currency = row[3]
        except Exception as e:
            logger.error(f"Error fetching SQLite call pricing: {e}")

    # Fallback to defaults if no pricing exists in db (to avoid breaking but log)
    if not provider_cost_per_minute:
        if prov == "vobiz":
            if dest == "IN":
                provider_cost_per_minute = 0.80 if direc == "inbound" else 1.20
                qeta_cost_per_minute = 1.50 if direc == "inbound" else 2.00
                customer_charge_per_minute = 3.00 if direc == "inbound" else 4.00
                currency = "INR"
            else:
                provider_cost_per_minute = 0.0085 if direc == "inbound" else 0.015
                qeta_cost_per_minute = 0.015 if direc == "inbound" else 0.025
                customer_charge_per_minute = 0.03 if direc == "inbound" else 0.05
                currency = "USD"
        else: # twilio or others
            provider_cost_per_minute = 0.0085 if direc == "inbound" else 0.013
            qeta_cost_per_minute = 0.015 if direc == "inbound" else 0.02
            customer_charge_per_minute = 0.03 if direc == "inbound" else 0.04
            currency = "USD"

    minutes = duration_seconds / 60.0
    return {
        "provider_cost": round(minutes * provider_cost_per_minute, 4),
        "qeta_cost": round(minutes * qeta_cost_per_minute, 4),
        "customer_charge": round(minutes * customer_charge_per_minute, 4),
        "currency": currency
    }

async def create_call_usage(
    organization_id: str,
    phone_number_id: str,
    agent_id: str,
    call_id: str,
    provider: str,
    duration_seconds: float,
    provider_cost: float = None,
    qeta_billable_cost: float = None,
    direction: str = "outbound",
    destination_country: str = "US"
) -> Dict[str, Any]:
    """Store call usage details with gross margin calculations for billing."""
    await init_db()
    import uuid as uuid_pkg
    usage_id = str(uuid_pkg.uuid4())

    # Resolve phone details if possible
    dest_country = destination_country
    phone_provider = provider
    if phone_number_id:
        try:
            # Query db for the phone number
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                async with db.execute("SELECT provider, country FROM phone_numbers WHERE id = ?", (str(phone_number_id),)) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        phone_provider = row["provider"]
                        dest_country = row["country"] or destination_country
        except Exception:
            pass

    costs = await calculate_call_costs(duration_seconds, phone_provider, direction, dest_country)
    final_provider_cost = provider_cost if provider_cost is not None else costs["provider_cost"]
    final_qeta_cost = costs["qeta_cost"]
    final_customer_charge = qeta_billable_cost if qeta_billable_cost is not None else costs["customer_charge"]
    currency = costs["currency"]

    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """INSERT INTO call_usage (
                        id, organization_id, phone_number_id, agent_id, call_id, provider,
                        duration_seconds, provider_cost, qeta_billable_cost, direction,
                        destination_country, qeta_cost, customer_charge, currency
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14) RETURNING *""",
                    uuid_pkg.UUID(usage_id) if len(usage_id) == 36 else usage_id,
                    uuid_pkg.UUID(organization_id),
                    phone_number_id,
                    agent_id,
                    call_id,
                    phone_provider,
                    duration_seconds,
                    final_provider_cost,
                    final_customer_charge,
                    direction,
                    dest_country,
                    final_qeta_cost,
                    final_customer_charge,
                    currency
                )
                return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error create_call_usage: {e}. Falling back to SQLite.")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO call_usage (
                id, organization_id, phone_number_id, agent_id, call_id, provider,
                duration_seconds, provider_cost, qeta_billable_cost, direction,
                destination_country, qeta_cost, customer_charge, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                usage_id,
                str(organization_id),
                phone_number_id,
                agent_id,
                call_id,
                phone_provider,
                duration_seconds,
                final_provider_cost,
                final_customer_charge,
                direction,
                dest_country,
                final_qeta_cost,
                final_customer_charge,
                currency
            )
        )
        await db.commit()
    return {
        "id": usage_id,
        "organization_id": organization_id,
        "phone_number_id": phone_number_id,
        "agent_id": agent_id,
        "call_id": call_id,
        "provider": phone_provider,
        "duration_seconds": duration_seconds,
        "provider_cost": final_provider_cost,
        "qeta_billable_cost": final_customer_charge,
        "direction": direction,
        "destination_country": dest_country,
        "qeta_cost": final_qeta_cost,
        "customer_charge": final_customer_charge,
        "currency": currency
    }

async def create_test_call_session(
    session_id: str,
    organization_id: str,
    user_id: str,
    agent_id: str,
    destination_phone: str,
    company_name: str,
    company_description: str = None,
    company_notes: str = None,
    source_number: str = None,
    status: str = "dialing",
    livekit_room_id: str = None,
    provider_call_id: str = None
) -> dict:
    await init_db()
    now_iso = datetime.now().isoformat()
    
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{organization_id}'")
                    row = await conn.fetchrow(
                        """INSERT INTO test_call_sessions (
                            id, organization_id, user_id, agent_id, destination_phone,
                            company_name, company_description, company_notes, source_number,
                            status, livekit_room_id, provider_call_id, created_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, CURRENT_TIMESTAMP)
                        RETURNING *""",
                        session_id,
                        uuid_pkg.UUID(organization_id) if len(organization_id) == 36 else organization_id,
                        user_id,
                        agent_id,
                        destination_phone,
                        company_name,
                        company_description,
                        company_notes,
                        source_number,
                        status,
                        livekit_room_id,
                        provider_call_id
                    )
                    return dict(row) if row else {}
        except Exception as e:
            logger.error(f"PostgreSQL Error create_test_call_session: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO test_call_sessions (
                id, organization_id, user_id, agent_id, destination_phone,
                company_name, company_description, company_notes, source_number,
                status, livekit_room_id, provider_call_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                str(organization_id),
                user_id,
                agent_id,
                destination_phone,
                company_name,
                company_description,
                company_notes,
                source_number,
                status,
                livekit_room_id,
                provider_call_id,
                now_iso
            )
        )
        await db.commit()
        
    return {
        "id": session_id,
        "organization_id": organization_id,
        "user_id": user_id,
        "agent_id": agent_id,
        "destination_phone": destination_phone,
        "company_name": company_name,
        "company_description": company_description,
        "company_notes": company_notes,
        "source_number": source_number,
        "status": status,
        "livekit_room_id": livekit_room_id,
        "provider_call_id": provider_call_id,
        "created_at": now_iso
    }

async def update_test_call_session(
    session_id: str,
    started_at: str = None,
    ended_at: str = None,
    duration_seconds: float = None,
    status: str = None,
    livekit_room_id: str = None,
    provider_call_id: str = None,
    transcript_id: str = None
) -> None:
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                org_id_row = await conn.fetchrow("SELECT organization_id FROM test_call_sessions WHERE id = $1", session_id)
                if org_id_row:
                    org_id = str(org_id_row["organization_id"])
                    async with conn.transaction():
                        await conn.execute(f"SET LOCAL app.current_tenant_id = '{org_id}'")
                        
                        updates = []
                        params = []
                        idx = 1
                        if started_at:
                            updates.append(f"started_at = ${idx}")
                            try:
                                from dateutil.parser import parse
                                params.append(parse(started_at))
                            except Exception:
                                params.append(started_at)
                            idx += 1
                        if ended_at:
                            updates.append(f"ended_at = ${idx}")
                            try:
                                from dateutil.parser import parse
                                params.append(parse(ended_at))
                            except Exception:
                                params.append(ended_at)
                            idx += 1
                        if duration_seconds is not None:
                            updates.append(f"duration_seconds = ${idx}")
                            params.append(duration_seconds)
                            idx += 1
                        if status:
                            updates.append(f"status = ${idx}")
                            params.append(status)
                            idx += 1
                        if livekit_room_id:
                            updates.append(f"livekit_room_id = ${idx}")
                            params.append(livekit_room_id)
                            idx += 1
                        if provider_call_id:
                            updates.append(f"provider_call_id = ${idx}")
                            params.append(provider_call_id)
                            idx += 1
                        if transcript_id:
                            updates.append(f"transcript_id = ${idx}")
                            params.append(transcript_id)
                            idx += 1
                            
                        if updates:
                            params.append(session_id)
                            await conn.execute(
                                f"UPDATE test_call_sessions SET {', '.join(updates)} WHERE id = ${idx}",
                                *params
                            )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error update_test_call_session: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        updates = []
        params = []
        if started_at:
            updates.append("started_at = ?")
            params.append(started_at)
        if ended_at:
            updates.append("ended_at = ?")
            params.append(ended_at)
        if duration_seconds is not None:
            updates.append("duration_seconds = ?")
            params.append(duration_seconds)
        if status:
            updates.append("status = ?")
            params.append(status)
        if livekit_room_id:
            updates.append("livekit_room_id = ?")
            params.append(livekit_room_id)
        if provider_call_id:
            updates.append("provider_call_id = ?")
            params.append(provider_call_id)
        if transcript_id:
            updates.append("transcript_id = ?")
            params.append(transcript_id)
            
        if updates:
            params.append(session_id)
            await db.execute(
                f"UPDATE test_call_sessions SET {', '.join(updates)} WHERE id = ?",
                tuple(params)
            )
            await db.commit()

async def save_test_call_transcript(
    session_id: str,
    organization_id: str,
    agent_id: str,
    room_name: str,
    duration_seconds: float,
    transcript: List[Dict[str, Any]]
) -> None:
    now_iso = datetime.now().isoformat()
    
    await update_test_call_session(
        session_id=session_id,
        ended_at=now_iso,
        duration_seconds=duration_seconds,
        status="completed",
        livekit_room_id=room_name
    )
    
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{organization_id}'")
                    for idx, turn in enumerate(transcript):
                        speaker = turn.get("role") or turn.get("speaker") or "user"
                        msg = turn.get("text") or turn.get("message") or ""
                        ts = float(turn.get("timestamp") or idx * 2.0)
                        await conn.execute(
                            "INSERT INTO transcripts (tenant_id, room_name, speaker, message, timestamp) VALUES ($1, $2, $3, $4, $5)",
                            organization_id, room_name, speaker, msg, ts
                        )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error save_test_call_transcript: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        for idx, turn in enumerate(transcript):
            speaker = turn.get("role") or turn.get("speaker") or "user"
            msg = turn.get("text") or turn.get("message") or ""
            ts = float(turn.get("timestamp") or idx * 2.0)
            await db.execute(
                "INSERT INTO transcripts (room_name, speaker, message, timestamp, organization_id) VALUES (?, ?, ?, ?, ?)",
                (room_name, speaker, msg, ts, str(organization_id))
            )
        await db.commit()

async def get_test_call_session(session_id: str, tenant_id: str) -> Optional[dict]:
    pool = await get_pg_pool()
    session_data = None
    
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    row = await conn.fetchrow("SELECT * FROM test_call_sessions WHERE id = $1 AND organization_id = $2", session_id, uuid_pkg.UUID(tenant_id) if len(tenant_id) == 36 else tenant_id)
                    if row:
                        session_data = dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error get_test_call_session: {e}. Falling back to SQLite.")
            
    if not session_data:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM test_call_sessions WHERE id = ? AND organization_id = ?", (session_id, str(tenant_id))) as cursor:
                row = await cursor.fetchone()
                if row:
                    session_data = dict(row)
                    
    if not session_data:
        return None
        
    for k in ["id", "organization_id", "user_id", "started_at", "ended_at", "created_at"]:
        if k in session_data and session_data[k] is not None:
            session_data[k] = str(session_data[k])
            
    room_name = session_data.get("livekit_room_id")
    transcript_list = []
    if room_name:
        if pool:
            try:
                async with pool.acquire() as conn:
                    async with conn.transaction():
                        await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                        rows = await conn.fetch("SELECT speaker as role, message as text, timestamp FROM transcripts WHERE room_name = $1 ORDER BY timestamp ASC", room_name)
                        transcript_list = [dict(r) for r in rows]
            except Exception as e:
                logger.error(f"PostgreSQL Error loading transcripts for session: {e}. Falling back to SQLite.")
                
        if not transcript_list:
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                async with db.execute("SELECT speaker as role, message as text, timestamp FROM transcripts WHERE room_name = ? ORDER BY timestamp ASC", (room_name,)) as cursor:
                    rows = await cursor.fetchall()
                    transcript_list = [dict(r) for r in rows]
                    
    session_data["transcript"] = transcript_list
    return session_data

async def get_test_call_sessions(tenant_id: str) -> List[dict]:
    pool = await get_pg_pool()
    results = []
    
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    rows = await conn.fetch("SELECT * FROM test_call_sessions WHERE organization_id = $1 ORDER BY created_at DESC", uuid_pkg.UUID(tenant_id) if len(tenant_id) == 36 else tenant_id)
                    results = [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"PostgreSQL Error get_test_call_sessions: {e}. Falling back to SQLite.")
            
    if not results:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM test_call_sessions WHERE organization_id = ? ORDER BY created_at DESC", (str(tenant_id),)) as cursor:
                rows = await cursor.fetchall()
                results = [dict(r) for r in rows]
                
    for r in results:
        for k in ["id", "organization_id", "user_id", "started_at", "ended_at", "created_at"]:
            if k in r and r[k] is not None:
                r[k] = str(r[k])
    return results

async def update_organization_profile(tenant_id: str, name: str, description: str, notes: str) -> None:
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                    await conn.execute(
                        "UPDATE organizations SET name = $1, company_description = $2, company_notes = $3 WHERE id = $4",
                        name, description, notes, uuid_pkg.UUID(tenant_id) if len(tenant_id) == 36 else tenant_id
                    )
            return
        except Exception as e:
            logger.error(f"PostgreSQL Error update_organization_profile: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE organizations SET name = ?, company_description = ?, company_notes = ? WHERE id = ?",
            (name, description, notes, str(tenant_id))
        )
        await db.commit()

async def get_organization_profile(tenant_id: str) -> Optional[dict]:
    pool = await get_pg_pool()
    if pool:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("SELECT id, name, company_description, company_notes FROM organizations WHERE id = $1", uuid_pkg.UUID(tenant_id) if len(tenant_id) == 36 else tenant_id)
                if row:
                    return dict(row)
        except Exception as e:
            logger.error(f"PostgreSQL Error get_organization_profile: {e}. Falling back to SQLite.")
            
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id, name, company_description, company_notes FROM organizations WHERE id = ?", (str(tenant_id),)) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
    return None

async def get_contact_last_call_summary(contact_id: str, organization_id: str) -> Optional[dict]:
    """Retrieve the summary and outcome of the last completed call for a contact."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT summary, outcome, next_action 
               FROM calls 
               WHERE contact_id = ? AND organization_id = ? AND status = 'completed' AND summary IS NOT NULL
               ORDER BY started_at DESC LIMIT 1""",
            (str(contact_id), str(organization_id))
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def check_dnc_status(tenant_id: str, phone_number: str) -> bool:
    """Check if the contact is in the DNC list or has DNC enabled in CRM profile."""
    dnc_exists = await is_phone_dnc(tenant_id, phone_number)
    if dnc_exists:
        return True
    clean_phone = phone_number.strip().replace(" ", "").replace("-", "")
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT do_not_contact FROM crm_profiles WHERE organization_id = ? AND (phone_number = ? OR phone_number LIKE ?)",
            (str(tenant_id), clean_phone, f"%{clean_phone[-10:]}")
        ) as cursor:
            row = await cursor.fetchone()
            if row and row[0] == 1:
                return True
    return False

async def update_crm_dnc_status(tenant_id: str, phone_number: str, do_not_contact: bool) -> None:
    """Set the do_not_contact flag for a CRM contact, and add/remove from suppression list."""
    val = 1 if do_not_contact else 0
    clean_phone = phone_number.strip().replace(" ", "").replace("-", "")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE crm_profiles SET do_not_contact = ? WHERE organization_id = ? AND (phone_number = ? OR phone_number LIKE ?)",
            (val, str(tenant_id), clean_phone, f"%{clean_phone[-10:]}")
        )
        await db.commit()
    if do_not_contact:
        await add_dnc_number(tenant_id, phone_number, "Customer requested opt-out during call")

async def create_follow_up_record(
    contact_id: str,
    organization_id: str,
    agent_id: str,
    campaign_id: str = None,
    source_call_id: str = None,
    scheduled_at: str = None,
    timezone: str = "UTC",
    reason: str = None,
    status: str = "SCHEDULED",
    attempt_number: int = 1,
    created_by: str = "AI",
    customer_requested: int = 1
) -> Dict[str, Any]:
    """Insert a follow-up record into the database."""
    import uuid as uuid_pkg
    follow_up_id = f"fw_{uuid_pkg.uuid4().hex[:8]}"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO follow_ups 
               (id, contact_id, organization_id, agent_id, campaign_id, source_call_id, 
                scheduled_at, timezone, reason, status, attempt_number, created_by, customer_requested)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                follow_up_id, str(contact_id), str(organization_id), str(agent_id),
                str(campaign_id) if campaign_id else None,
                str(source_call_id) if source_call_id else None,
                str(scheduled_at), str(timezone), str(reason), str(status),
                attempt_number, str(created_by), 1 if customer_requested else 0
            )
        )
        await db.commit()
    return {
        "id": follow_up_id,
        "contact_id": contact_id,
        "organization_id": organization_id,
        "agent_id": agent_id,
        "campaign_id": campaign_id,
        "source_call_id": source_call_id,
        "scheduled_at": scheduled_at,
        "timezone": timezone,
        "reason": reason,
        "status": status,
        "attempt_number": attempt_number,
        "created_by": created_by,
        "customer_requested": customer_requested
    }

async def get_follow_up_by_id(follow_up_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a single follow-up record with tenant isolation."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM follow_ups WHERE id = ? AND organization_id = ?",
            (str(follow_up_id), str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def get_follow_ups_for_tenant(tenant_id: str) -> List[Dict[str, Any]]:
    """Retrieve all follow-up records with timeline sorting."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM follow_ups WHERE organization_id = ? ORDER BY scheduled_at ASC",
            (str(tenant_id),)
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def update_follow_up_status(follow_up_id: str, tenant_id: str, status: str) -> bool:
    """Update the status of a follow-up record."""
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute(
            "UPDATE follow_ups SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (status, str(follow_up_id), str(tenant_id))
        )
        await db.commit()
        return res.rowcount > 0

async def reschedule_follow_up_record(follow_up_id: str, tenant_id: str, scheduled_at: str, timezone: str) -> bool:
    """Reschedule a follow-up record to a new time."""
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute(
            """UPDATE follow_ups 
               SET scheduled_at = ?, timezone = ?, status = 'RESCHEDULED', updated_at = CURRENT_TIMESTAMP 
               WHERE id = ? AND organization_id = ?""",
            (str(scheduled_at), str(timezone), str(follow_up_id), str(tenant_id))
        )
        await db.commit()
        return res.rowcount > 0

async def cancel_follow_up_record(follow_up_id: str, tenant_id: str) -> bool:
    """Cancel a pending follow-up record."""
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute(
            "UPDATE follow_ups SET status = 'CANCELLED', updated_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (str(follow_up_id), str(tenant_id))
        )
        await db.commit()
        return res.rowcount > 0

async def get_due_follow_ups() -> List[Dict[str, Any]]:
    """Retrieve all follow-ups that are scheduled and due (scheduled_at <= current UTC time)."""
    now_utc = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM follow_ups WHERE status IN ('SCHEDULED', 'RESCHEDULED') AND scheduled_at <= ?",
            (now_utc,)
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]

async def update_call_classification_fields(
    call_id: str,
    tenant_id: str,
    outcome: str,
    intent_score: int,
    lead_score: int,
    summary: str,
    next_action: str,
    follow_up_required: bool,
    requested_date: str = None,
    requested_time: str = None,
    requested_time_window: str = None,
    timezone: str = None,
    reason: str = None
) -> None:
    """Update call record with LLM classification outcomes."""
    val_fu = 1 if follow_up_required else 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE calls 
               SET outcome = ?, intent_score = ?, lead_score = ?, summary = ?, next_action = ?, 
                   follow_up_required = ?, requested_date = ?, requested_time = ?, 
                   requested_time_window = ?, timezone = ?, reason = ?
               WHERE (id = ? OR room_name = ?) AND organization_id = ?""",
            (
                outcome, intent_score, lead_score, summary, next_action, val_fu,
                requested_date, requested_time, requested_time_window, timezone, reason,
                str(call_id), str(call_id), str(tenant_id)
            )
        )
        # Also update CRM profile stage
        stage = "qualified" if outcome in ("INTERESTED", "HIGHLY_INTERESTED", "APPOINTMENT_BOOKED", "CALLBACK_REQUESTED") else "contacted"
        if outcome == "APPOINTMENT_BOOKED":
            stage = "demo_scheduled"
        elif outcome == "DO_NOT_CONTACT":
            stage = "do_not_contact"
        
        # Resolve phone number of call to update CRM profile
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT phone_number FROM calls WHERE (id = ? OR room_name = ?) AND organization_id = ?", (str(call_id), str(call_id), str(tenant_id))) as cur:
            call_row = await cur.fetchone()
            if call_row and call_row["phone_number"]:
                phone = call_row["phone_number"]
                await db.execute(
                    "UPDATE crm_profiles SET stage = ?, lead_score = MAX(lead_score, ?) WHERE organization_id = ? AND phone_number = ?",
                    (stage, lead_score, str(tenant_id), phone)
                )
        await db.commit()


async def get_telephony_connection(tenant_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve the telephony provider connection record for an organization."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM telephony_provider_connections WHERE organization_id = ?",
            (str(tenant_id),)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def save_telephony_connection(
    tenant_id: str,
    provider: str,
    status: str,
    encrypted_credentials: str
) -> Dict[str, Any]:
    """Upsert a telephony provider connection for an organization."""
    import uuid as uuid_pkg
    from datetime import datetime
    conn = await get_telephony_connection(tenant_id)
    now = datetime.utcnow().isoformat()
    if conn:
        conn_id = conn["id"]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """UPDATE telephony_provider_connections 
                   SET provider = ?, status = ?, encrypted_credentials = ?, last_verified_at = ?, updated_at = ?
                   WHERE id = ?""",
                (provider, status, encrypted_credentials, now, now, conn_id)
            )
            await db.commit()
    else:
        conn_id = f"conn_{uuid_pkg.uuid4().hex[:10]}"
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO telephony_provider_connections 
                   (id, organization_id, provider, status, encrypted_credentials, last_verified_at, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (conn_id, str(tenant_id), provider, status, encrypted_credentials, now, now, now)
            )
            await db.commit()
    return {
        "id": conn_id,
        "organization_id": tenant_id,
        "provider": provider,
        "status": status,
        "last_verified_at": now
    }


async def disconnect_telephony_connection(tenant_id: str) -> bool:
    """Mark the telephony provider connection as disconnected."""
    from datetime import datetime
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE telephony_provider_connections SET status = 'disconnected', updated_at = ? WHERE organization_id = ?",
            (now, str(tenant_id))
        )
        await db.commit()
    return True













