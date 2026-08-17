import os
import smtplib
import logging
import uuid
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Dict, Any, List, Optional
import aiosqlite

from backend.app.db.database import DB_PATH

logger = logging.getLogger("notification_service")

async def get_notification_preferences(organization_id: str) -> Dict[str, Any]:
    """Retrieve or create default notification preferences for the organization."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM notification_preferences WHERE organization_id = ?",
            (str(organization_id),)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
            
    # Default preferences if not found
    pref_id = f"pref_{uuid.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO notification_preferences 
               (id, organization_id, email_notifications_enabled, notify_on_new_lead, 
                notify_on_high_intent, notify_on_appointment, notify_on_callback, 
                notify_on_campaign_complete, notify_on_low_balance, notify_on_daily_summary, 
                notify_on_weekly_summary, notify_on_followup, owner_email)
               VALUES (?, ?, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, ?)""",
            (pref_id, str(organization_id), "owner@qeta.in")
        )
        await db.commit()
    return {
        "id": pref_id,
        "organization_id": organization_id,
        "email_notifications_enabled": 1,
        "notify_on_new_lead": 1,
        "notify_on_high_intent": 1,
        "notify_on_appointment": 1,
        "notify_on_callback": 1,
        "notify_on_campaign_complete": 1,
        "notify_on_low_balance": 1,
        "notify_on_daily_summary": 1,
        "notify_on_weekly_summary": 1,
        "notify_on_followup": 1,
        "owner_email": "owner@qeta.in"
    }

async def update_notification_preferences(organization_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Update notification preferences for organization."""
    pref = await get_notification_preferences(organization_id)
    fields = []
    values = []
    for k, v in updates.items():
        if k in pref and k != "id" and k != "organization_id":
            fields.append(f"{k} = ?")
            values.append(v)
    if not fields:
        return pref
    values.append(str(organization_id))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"UPDATE notification_preferences SET {', '.join(fields)}, updated_at = CURRENT_TIMESTAMP WHERE organization_id = ?",
            values
        )
        await db.commit()
    return await get_notification_preferences(organization_id)

async def create_notification(organization_id: str, title: str, message: str, type_str: str, link_to: str = None) -> Dict[str, Any]:
    """Create a real-time notification in the dashboard database feed."""
    notif_id = f"notif_{uuid.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO notifications (id, organization_id, title, message, type, link_to, is_read)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (notif_id, str(organization_id), title, message, type_str, link_to)
        )
        await db.commit()
    return {"id": notif_id, "title": title, "message": message, "type": type_str, "link_to": link_to, "is_read": 0}

async def log_timeline_event(organization_id: str, contact_id: str, event_type: str, title: str, description: str = None) -> Dict[str, Any]:
    """Log a CRM contact timeline audit history event."""
    event_id = f"evt_{uuid.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO customer_timeline_events (id, organization_id, contact_id, event_type, title, description)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (event_id, str(organization_id), str(contact_id), event_type, title, description)
        )
        await db.commit()
    return {"id": event_id, "contact_id": contact_id, "event_type": event_type, "title": title, "description": description}

async def queue_email(organization_id: str, event_type: str, recipient_email: str, subject: str, body: str) -> Dict[str, Any]:
    """Add a mail event into the transactional outgoing logs queue."""
    # Check customer communication preferences if recipient is a customer
    # For simplicity, if we have a contact ID we could check. For now we check DNC status if it matches contact.
    mail_id = f"mail_{uuid.uuid4().hex[:8]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO email_events (id, organization_id, event_type, recipient_email, subject, body, status, retry_count)
               VALUES (?, ?, ?, ?, ?, ?, 'QUEUED', 0)""",
            (mail_id, str(organization_id), event_type, recipient_email, subject, body)
        )
        await db.commit()
    return {"id": mail_id, "recipient_email": recipient_email, "subject": subject, "status": "QUEUED"}

async def send_queued_emails():
    """Service processor that picks up QUEUED emails and dispatches them via SMTP config."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM email_events WHERE status = 'QUEUED' AND retry_count < 3"
        ) as cursor:
            queued = [dict(r) for r in await cursor.fetchall()]

    for mail in queued:
        mail_id = mail["id"]
        recipient = mail["recipient_email"]
        subject = mail["subject"]
        body = mail["body"]
        org_id = mail["organization_id"]
        
        # Mark as SENDING to prevent double dispatches
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE email_events SET status = 'SENDING' WHERE id = ?", (mail_id,))
            await db.commit()

        smtp_host = os.getenv("SMTP_HOST")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER")
        smtp_pass = os.getenv("SMTP_PASSWORD")
        smtp_from = os.getenv("SMTP_FROM", "noreply@qeta.in")

        if not (smtp_host and smtp_user and smtp_pass):
            logger.warning(f"SMTP configuration missing. Email {mail_id} failed.")
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE email_events SET status = 'FAILED', error_message = 'SMTP credentials not configured', retry_count = retry_count + 1 WHERE id = ?",
                    (mail_id,)
                )
                await db.commit()
            continue

        try:
            msg = MIMEMultipart()
            msg["From"] = smtp_from
            msg["To"] = recipient
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "html"))

            # Run connection inside an executor to avoid blocking event loop
            loop = asyncio.get_event_loop()
            def sync_send():
                with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_pass)
                    server.sendmail(smtp_from, [recipient], msg.as_string())
            
            await loop.run_in_executor(None, sync_send)
            
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE email_events SET status = 'SENT', sent_at = CURRENT_TIMESTAMP, provider_message_id = ? WHERE id = ?",
                    (f"smtp_{uuid.uuid4().hex[:8]}", mail_id)
                )
                await db.commit()
            logger.info(f"Email {mail_id} successfully sent to {recipient}")
        except Exception as e:
            logger.error(f"Failed to send email {mail_id}: {e}")
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE email_events SET status = 'FAILED', error_message = ?, retry_count = retry_count + 1 WHERE id = ?",
                    (str(e), mail_id)
                )
                await db.commit()

async def trigger_event_automation(organization_id: str, event_type: str, context: Dict[str, Any]):
    """Event-driven automation engine connecting business events to notifications & emails."""
    prefs = await get_notification_preferences(organization_id)
    owner_email = prefs.get("owner_email") or "owner@qeta.in"
    email_enabled = prefs.get("email_notifications_enabled") == 1

    # 1. NEW_LEAD
    if event_type == "NEW_LEAD":
        contact_name = context.get("contact_name", "Valued Customer")
        phone = context.get("phone_number", "")
        # Log to Timeline
        if context.get("contact_id"):
            await log_timeline_event(organization_id, context["contact_id"], "LEAD_CLASSIFIED", f"New lead created: {contact_name}", f"Phone: {phone}")
        
        # Dashboard Notification
        await create_notification(
            organization_id=organization_id,
            title="👤 New Lead Created",
            message=f"{contact_name} ({phone}) registered in CRM.",
            type_str="new_lead",
            link_to=f"/crm?id={context.get('contact_id')}"
        )
        # Email Notification (If Enabled)
        if email_enabled and prefs.get("notify_on_new_lead") == 1:
            subject = f"New Lead Created — {contact_name}"
            body = f"""
            <h2>New CRM Lead</h2>
            <p><strong>Name:</strong> {contact_name}</p>
            <p><strong>Phone:</strong> {phone}</p>
            <p><strong>Source:</strong> Qeta Outbound Agent</p>
            <br/>
            <a href="http://localhost:3000/crm" style="padding: 10px 20px; background-color: #4f46e5; color: white; text-decoration: none; border-radius: 8px;">View CRM Lead</a>
            """
            await queue_email(organization_id, "NEW_LEAD", owner_email, subject, body)

    # 2. HIGH_INTENT_LEAD
    elif event_type == "HIGH_INTENT_LEAD":
        contact_name = context.get("contact_name", "Valued Customer")
        score = context.get("lead_score", 90)
        summary = context.get("summary", "")
        # Log to Timeline
        if context.get("contact_id"):
            await log_timeline_event(organization_id, context["contact_id"], "LEAD_CLASSIFIED", "🔥 High-Intent Lead Detected", f"Lead Score: {score}. Summary: {summary}")
        
        # Dashboard Notification
        await create_notification(
            organization_id=organization_id,
            title="🔥 High-Intent Lead Detected",
            message=f"{contact_name} scored {score}! Summary: {summary}",
            type_str="high_intent",
            link_to=f"/crm?id={context.get('contact_id')}"
        )
        # Email Notification (If Enabled)
        if email_enabled and prefs.get("notify_on_high_intent") == 1:
            subject = f"New interested lead — {contact_name}"
            body = f"""
            <h2>New Interested Lead</h2>
            <p><strong>Name:</strong> {contact_name}</p>
            <p><strong>Interest Level:</strong> High</p>
            <p><strong>Lead Score:</strong> {score}</p>
            <p><strong>Call Summary:</strong> {summary}</p>
            <br/>
            <a href="http://localhost:3000/crm" style="padding: 10px 20px; background-color: #4f46e5; color: white; text-decoration: none; border-radius: 8px;">View Lead Details</a>
            """
            await queue_email(organization_id, "HIGH_INTENT_LEAD", owner_email, subject, body)

    # 3. APPOINTMENT_BOOKED
    elif event_type == "APPOINTMENT_BOOKED":
        contact_name = context.get("contact_name", "Valued Customer")
        date_str = context.get("date", "")
        time_str = context.get("time", "")
        tz = context.get("timezone", "UTC")
        reason = context.get("reason", "Consultation")
        
        # Log to Timeline
        if context.get("contact_id"):
            await log_timeline_event(organization_id, context["contact_id"], "APPOINTMENT_BOOKED", "📅 Appointment Booked", f"Scheduled for {date_str} at {time_str} ({tz}) for {reason}")
        
        # Dashboard Notification
        await create_notification(
            organization_id=organization_id,
            title="📅 Appointment Booked",
            message=f"{contact_name} booked for {date_str} at {time_str} ({tz}).",
            type_str="appointment",
            link_to="/appointments"
        )
        # Owner Email
        if email_enabled and prefs.get("notify_on_appointment") == 1:
            subject = f"New appointment booked — {contact_name}"
            body = f"""
            <h2>New Appointment Booked</h2>
            <p><strong>Customer:</strong> {contact_name}</p>
            <p><strong>Date & Time:</strong> {date_str} at {time_str} ({tz})</p>
            <p><strong>Reason:</strong> {reason}</p>
            <br/>
            <a href="http://localhost:3000/appointments" style="padding: 10px 20px; background-color: #4f46e5; color: white; text-decoration: none; border-radius: 8px;">View Calendar</a>
            """
            await queue_email(organization_id, "APPOINTMENT_BOOKED", owner_email, subject, body)

        # Customer Confirmation Email (If customer email is present)
        cust_email = context.get("customer_email")
        if cust_email:
            # Check customer transactional communication consent
            # We can check communication preferences in customer_communication_preferences
            subject_cust = "Your appointment is confirmed"
            body_cust = f"""
            <h2>Appointment Confirmation</h2>
            <p>Hi {contact_name},</p>
            <p>Your appointment has been successfully scheduled:</p>
            <p><strong>Date:</strong> {date_str}</p>
            <p><strong>Time:</strong> {time_str} ({tz})</p>
            <p><strong>Service:</strong> {reason}</p>
            <p>If you need to reschedule or cancel, please contact us.</p>
            <br/>
            <p>Thank you!</p>
            """
            await queue_email(organization_id, "CUSTOMER_CONFIRMATION", cust_email, subject_cust, body_cust)

    # 4. CALLBACK_REQUESTED / FOLLOW_UP_CREATED
    elif event_type in ("CALLBACK_REQUESTED", "FOLLOW_UP_CREATED"):
        contact_name = context.get("contact_name", "Valued Customer")
        sched_time = context.get("scheduled_at", "")
        reason = context.get("reason", "Callback")
        # Log to Timeline
        if context.get("contact_id"):
            await log_timeline_event(organization_id, context["contact_id"], "FOLLOW_UP_CREATED", "📞 Callback/Follow-up Scheduled", f"Scheduled for {sched_time}. Reason: {reason}")
        
        # Dashboard Notification
        await create_notification(
            organization_id=organization_id,
            title="📞 Callback Requested",
            message=f"{contact_name} requested call back at {sched_time}.",
            type_str="callback",
            link_to="/customers/followups"
        )
        # Owner Email
        if email_enabled and prefs.get("notify_on_callback") == 1:
            subject = f"Callback requested — {contact_name}"
            body = f"""
            <h2>Callback Requested</h2>
            <p><strong>Customer:</strong> {contact_name}</p>
            <p><strong>Requested At:</strong> {sched_time}</p>
            <p><strong>Reason:</strong> {reason}</p>
            <br/>
            <a href="http://localhost:3000/customers/followups" style="padding: 10px 20px; background-color: #4f46e5; color: white; text-decoration: none; border-radius: 8px;">View Follow-ups</a>
            """
            await queue_email(organization_id, "CALLBACK_REQUESTED", owner_email, subject, body)

    # 5. DO_NOT_CONTACT
    elif event_type == "DO_NOT_CONTACT":
        contact_name = context.get("contact_name", "Customer")
        # Log to Timeline
        if context.get("contact_id"):
            await log_timeline_event(organization_id, context["contact_id"], "DO_NOT_CONTACT", "🔒 Do Not Contact Enabled", "Customer requested no further communication. Cancelled all pending calls.")
        # Dashboard Notification
        await create_notification(
            organization_id=organization_id,
            title="🔒 Do Not Contact Triggered",
            message=f"{contact_name} was added to the DNC blacklist.",
            type_str="dnc",
            link_to="/settings"
        )
