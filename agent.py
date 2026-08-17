import os
import sys
import certifi
from typing import Annotated, Optional

# Fix for macOS SSL Certificate errors - MUST be before other imports
os.environ['SSL_CERT_FILE'] = certifi.where()

import logging
import json
import time
import asyncio
from datetime import datetime
from dotenv import load_dotenv

from livekit import agents, api
from livekit.agents import AgentSession, Agent, llm
from livekit.plugins import silero

import config
from backend.app.services.stt_service import build_stt
from backend.app.services.llm_service import build_llm
from backend.app.services.tts_service import build_tts

load_dotenv(".env")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("outbound-agent")


def normalize_company_name_for_speech(name: str) -> str:
    """Normalize acronyms, numbers, special characters, and abbreviations for text-to-speech."""
    if not name:
        return ""
    replacements = {
        "Co.": "Company",
        "Corp.": "Corporation",
        "Inc.": "Incorporated",
        "Ltd.": "Limited",
        "Dr.": "Doctor",
        "St.": "Saint",
        "&": "and",
        "+": "plus",
    }
    normalized = name
    for k, v in replacements.items():
        normalized = normalized.replace(k, v)
        
    if normalized.isupper() and len(normalized) > 1 and len(normalized) <= 5:
        normalized = ". ".join(list(normalized)) + "."
        
    return normalized


class CallLogger:
    def __init__(self, room_name, phone_number, voice, model, test_call_session_id=None, organization_id=None, agent_id=None, campaign_id=None, contact_id=None, follow_up_id=None):
        self.room_name = room_name
        self.phone_number = phone_number
        self.voice = voice
        self.model = model
        self.test_call_session_id = test_call_session_id
        self.organization_id = organization_id
        self.agent_id = agent_id
        self.campaign_id = campaign_id
        self.contact_id = contact_id
        self.follow_up_id = follow_up_id
        self.transcript = []
        self.start_time = time.time()
        self.started_at = datetime.now().isoformat()
    
    def add_user_message(self, text, timestamp):
        self.transcript.append({"role": "user", "text": text, "timestamp": timestamp})
        
    def add_agent_message(self, text, timestamp):
        self.transcript.append({"role": "agent", "text": text, "timestamp": timestamp})
        
    def save(self):
        try:
            ended_at = datetime.now().isoformat()
            duration_seconds = time.time() - self.start_time
            log_data = {
                "room_name": self.room_name,
                "phone_number": self.phone_number,
                "started_at": self.started_at,
                "ended_at": ended_at,
                "duration_seconds": duration_seconds,
                "status": "completed",
                "voice": self.voice,
                "model": self.model,
                "transcript": self.transcript
            }
            logs_dir = os.path.join(os.path.dirname(__file__), "call_logs")
            os.makedirs(logs_dir, exist_ok=True)
            with open(os.path.join(logs_dir, f"{self.room_name}.json"), "w") as f:
                json.dump(log_data, f, indent=2)
            logger.info(f"Saved call log for {self.room_name}")
            
            if self.test_call_session_id:
                from backend.app.db.database import save_test_call_transcript
                import asyncio
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(save_test_call_transcript(
                        session_id=self.test_call_session_id,
                        organization_id=self.organization_id,
                        agent_id=self.agent_id,
                        room_name=self.room_name,
                        duration_seconds=duration_seconds,
                        transcript=self.transcript
                    ))
            elif self.organization_id:
                from backend.app.services.outcome_classifier import process_call_completion
                import asyncio
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(process_call_completion(
                        room_name=self.room_name,
                        phone_number=self.phone_number,
                        duration_seconds=duration_seconds,
                        transcript=self.transcript,
                        tenant_id=self.organization_id,
                        agent_id=self.agent_id,
                        campaign_id=self.campaign_id,
                        contact_id=self.contact_id,
                        follow_up_id=self.follow_up_id
                    ))
        except Exception as e:
            logger.error(f"Failed to save call log: {e}")


class TransferFunctions(llm.ToolContext):
    def __init__(self, ctx: agents.JobContext, phone_number: str = None, tenant_id: str = "org_default_clerk", agent_id: str = None):
        super().__init__(tools=[])
        self.ctx = ctx
        self.phone_number = phone_number
        self.tenant_id = tenant_id
        self.agent_id = agent_id

    @llm.function_tool(description="Look up user details by phone number.")
    async def lookup_user(self, phone: str):
        logger.info(f"Looking up user: {phone}")
        return f"User found. Status: Active. Last order setup completed."

    @llm.function_tool(description="Transfer the call to a human support agent or another phone number.")
    async def transfer_call(self, destination: Optional[str] = None):
        if destination is None:
            destination = config.DEFAULT_TRANSFER_NUMBER
            if not destination:
                 return "Error: No default transfer number configured."
        if "@" not in destination:
            if config.SIP_DOMAIN:
                clean_dest = destination.replace("tel:", "").replace("sip:", "")
                destination = f"sip:{clean_dest}@{config.SIP_DOMAIN}"
            else:
                if not destination.startswith("tel:") and not destination.startswith("sip:"):
                     destination = f"tel:{destination}"
        elif not destination.startswith("sip:"):
             destination = f"sip:{destination}"
        
        logger.info(f"Transferring call to {destination}")
        participant_identity = f"sip_{self.phone_number}" if self.phone_number else None
        
        if not participant_identity and self.ctx.room.remote_participants:
             participant_identity = list(self.ctx.room.remote_participants.keys())[0]
             
        if not participant_identity:
            logger.error("Could not determine participant identity for transfer")
            return "Failed to transfer: could not identify the caller."

        try:
            logger.info(f"Transferring participant {participant_identity} to {destination}")
            await self.ctx.api.sip.transfer_sip_participant(
                api.TransferSIPParticipantRequest(
                    room_name=self.ctx.room.name,
                    participant_identity=participant_identity,
                    transfer_to=destination,
                    play_dialtone=False
                )
            )
            return "Transfer initiated successfully."
        except Exception as e:
            logger.error(f"Transfer failed: {e}")
            return f"Error executing transfer: {e}"

    @llm.function_tool(description="Query the custom company knowledge base / RAG engine for pricing, products, or company policies.")
    async def query_knowledge_base(self, query: str):
        """
        Query company knowledge base.

        Args:
            query: The search keywords or questions (e.g. 'what is the trial price?', 'do you support refund?').
        """
        logger.info(f"[RAG] Querying knowledge base for: {query} (agent_id={self.agent_id}, tenant_id={self.tenant_id})")
        try:
            from backend.app.services.knowledge_service import vector_store
            results = []
            if self.agent_id:
                results = await vector_store.search(org_id=self.tenant_id, agent_id=self.agent_id, query=query, top_k=3)
            if not results:
                from backend.app.services.rag_service import query_knowledge
                results = await query_knowledge(tenant_id=self.tenant_id, query=query)
            if results:
                formatted = "\n".join([f"- {r.get('content') or r.get('text')}" for r in results])
                return f"Knowledge retrieved for query '{query}':\n{formatted}"
            return f"No results found in knowledge base for query: '{query}'."
        except Exception as e:
            logger.error(f"RAG query tool failed: {e}")
            return f"Error: Could not retrieve knowledge. {e}"


class OutboundAssistant(Agent):
    def __init__(self, tools: list, instructions: str) -> None:
        super().__init__(
            instructions=instructions,
            tools=tools,
        )


async def entrypoint(ctx: agents.JobContext):
    logger.info(f"Connecting to room: {ctx.room.name}")
    
    phone_number = None
    config_dict = {}
    
    try:
        if ctx.job.metadata:
            config_dict = json.loads(ctx.job.metadata)
    except Exception:
        pass
        
    try:
        if ctx.room.metadata:
            data = json.loads(ctx.room.metadata)
            config_dict.update(data)
    except Exception:
        pass

    test_call_session_id = config_dict.get("test_call_session_id")
    organization_id = config_dict.get("organization_id") or "org_default_clerk"
    agent_id = config_dict.get("agent_id")

    # Defaults
    company_name = "Qeta"
    company_description = "AI employee automation platform"
    company_notes = ""
    agent_name = "Sarah"
    voice_id = "aura-asteria-en"
    voice_provider = "deepgram"
    model_provider = "groq"
    system_prompt = config.SYSTEM_PROMPT
    agent_lang = "en-US"
    knowledge_text = ""
    is_test_call = False

    if test_call_session_id:
        is_test_call = True
        from backend.app.db.database import get_test_call_session, get_agent_by_id, get_knowledge_documents
        
        session_data = await get_test_call_session(test_call_session_id, organization_id)
        if session_data:
            phone_number = session_data.get("destination_phone")
            company_name = session_data.get("company_name") or company_name
            company_description = session_data.get("company_description") or company_description
            company_notes = session_data.get("company_notes") or company_notes
            
        agent_profile = await get_agent_by_id(agent_id, tenant_id=organization_id)
        if agent_profile:
            agent_name = agent_profile.get("name") or agent_name
            voice_id = agent_profile.get("voice_id") or agent_profile.get("voice_used") or voice_id
            voice_provider = agent_profile.get("voice_provider") or voice_provider
            agent_lang = agent_profile.get("language") or agent_lang
            system_prompt = agent_profile.get("system_prompt") or system_prompt
            
        spoken_company_name = normalize_company_name_for_speech(company_name)
        
        docs = await get_knowledge_documents(organization_id, agent_id)
        if docs:
            doc_names = ", ".join([d["name"] for d in docs])
            knowledge_text = f"You have access to the following knowledge documents: {doc_names}. If the user asks details, query the knowledge base tool."
            
        agent_instruction = (
            f"You are {agent_name}, a friendly AI assistant for {spoken_company_name}.\n"
            f"Company Description: {company_description}\n"
            f"Company Notes/Instructions: {company_notes}\n"
            f"Agent Role/Prompt: {system_prompt}\n"
            f"Knowledge Info: {knowledge_text}\n"
            f"Reject Extension rule: If the user asks to extend the call, give them another minute, or asks for more time, "
            f"you must respond: 'This free test is limited to two minutes. You can continue configuring your AI employee in Qeta.' "
            f"Do not agree to extend the call under any circumstances.\n"
            f"Tone Guidelines: Introduce yourself naturally as {agent_name} for {spoken_company_name}. "
            f"Thank them for trying Qeta. Do NOT sound like you are reading a form."
        )
    else:
        phone_number = config_dict.get("phone_number")
        
        # Load organization context
        from backend.app.db.database import get_organization_profile
        org_profile = await get_organization_profile(organization_id)
        if org_profile:
            company_name = org_profile.get("name") or company_name
            company_description = org_profile.get("company_description") or company_description
            company_notes = org_profile.get("company_notes") or company_notes

        # Load previous context memory
        contact_id = config_dict.get("contact_id")
        previous_context = ""
        if contact_id:
            from backend.app.db.database import get_contact_last_call_summary
            last_call = await get_contact_last_call_summary(contact_id, organization_id)
            if last_call and last_call.get("summary"):
                previous_context = (
                    f"\n\n--- PREVIOUS CONVERSATION MEMORY ---\n"
                    f"Previous Call Summary: {last_call['summary']}\n"
                    f"Previous Call Outcome: {last_call.get('outcome')}\n"
                    f"Action Items or requested follow-up: {last_call.get('next_action') or 'None'}\n"
                    f"Use this memory to continue the conversation seamlessly. "
                    f"Address the user by their name if available, and start by referencing what was discussed in the last call."
                )

        spoken_company_name = normalize_company_name_for_speech(company_name)
        agent_profile = None
        if agent_id:
            from backend.app.db.database import get_agent_by_id
            agent_profile = await get_agent_by_id(agent_id, tenant_id=organization_id)
        if agent_profile:
            agent_name = agent_profile.get("name") or agent_name
            voice_id = agent_profile.get("voice_id") or agent_profile.get("voice_used") or voice_id
            voice_provider = agent_profile.get("voice_provider") or voice_provider
            agent_lang = agent_profile.get("language") or agent_lang
            base_prompt = agent_profile.get("system_prompt") or config.SYSTEM_PROMPT
        else:
            voice_id = config_dict.get("voice_id") or voice_id
            voice_provider = config_dict.get("voice_provider") or voice_provider
            agent_lang = config_dict.get("language") or agent_lang
            base_prompt = config_dict.get("user_prompt") or config.SYSTEM_PROMPT

        agent_instruction = (
            f"You are {agent_name}, a friendly AI assistant for {spoken_company_name}.\n"
            f"Company Description: {company_description}\n"
            f"Company Notes/Instructions: {company_notes}\n"
            f"Agent Role/Prompt: {base_prompt}\n"
            f"{previous_context}"
        )

    fnc_ctx = TransferFunctions(ctx, phone_number, tenant_id=organization_id, agent_id=agent_id)

    session = AgentSession(
        vad=silero.VAD.load(
            min_silence_duration=0.25,
            min_speech_duration=0.08,
            activation_threshold=0.45,
        ),
        stt=build_stt(language=agent_lang),
        llm=build_llm(model_provider),
        tts=build_tts(voice_provider, voice_id, agent_lang),
    )

    await session.start(
        room=ctx.room,
        agent=OutboundAssistant(
            tools=list(fnc_ctx.function_tools.values()),
            instructions=agent_instruction
        ),
    )

    campaign_id = config_dict.get("campaign_id")
    contact_id = config_dict.get("contact_id")
    follow_up_id = config_dict.get("follow_up_id")

    call_logger = CallLogger(
        room_name=ctx.room.name,
        phone_number=phone_number,
        voice=voice_id,
        model=model_provider,
        test_call_session_id=test_call_session_id,
        organization_id=organization_id,
        agent_id=agent_id,
        campaign_id=campaign_id,
        contact_id=contact_id,
        follow_up_id=follow_up_id
    )

    @session.on('user_input_transcribed')
    def on_user_input(ev):
        text = getattr(ev, "transcript", "")
        if hasattr(text, "text"):
            text = text.text
        if text:
            call_logger.add_user_message(str(text), time.time())

    @session.on('agent_speech_committed')
    def on_agent_speech(ev):
        text = getattr(ev, "message", "")
        if hasattr(text, "content"):
            text = text.content
        if text:
            call_logger.add_agent_message(str(text), time.time())

    ctx.room.on("disconnected", lambda: call_logger.save())

    # Conversational greeting generator instruction
    async def speak_greeting():
        logger.info("SIP Participant connected. Generating initial greeting...")
        if is_test_call:
            spoken_company_name = normalize_company_name_for_speech(company_name)
            greeting_instruction = (
                f"Generate a friendly, natural opening greeting introducing yourself as {agent_name}, "
                f"thanking them for trying Qeta, and briefly mentioning that {spoken_company_name} "
                f"helps with {company_description}. Ask how you can assist them today. Keep it natural."
            )
        else:
            greeting_instruction = agent_profile.get("initial_greeting") if agent_profile else config.INITIAL_GREETING
            
        try:
            await session.generate_reply(instructions=greeting_instruction)
        except Exception as err:
            logger.error(f"Error generating greeting: {err}")

    # 120-second connection timer
    timer_task = None

    async def test_call_timer_loop():
        try:
            logger.info("Test call connected. Waiting 105 seconds for 15s warning...")
            await asyncio.sleep(105)
            
            logger.info("Test call warning threshold reached. Injecting warning...")
            warning_prompt = (
                "Say naturally: We have about 15 seconds left in this free Qeta test call."
            )
            await session.generate_reply(instructions=warning_prompt)
            
            await asyncio.sleep(15)
            logger.info("Test call 120 seconds reached. Speaking final message and terminating...")
            final_prompt = (
                "Say: That's the end of your two-minute Qeta test. "
                "Thanks for trying me. You can continue setting up your AI employee from the Qeta dashboard."
            )
            await session.generate_reply(instructions=final_prompt)
            await asyncio.sleep(4)
        except asyncio.CancelledError:
            logger.info("Test call timer loop cancelled.")
        finally:
            logger.info("Disconnecting room at exactly 120 seconds.")
            await ctx.room.disconnect()

    @ctx.room.on("participant_connected")
    def on_participant_connected(participant):
        nonlocal timer_task
        logger.info(f"Participant connected: {participant.identity}")
        if is_test_call and not timer_task:
            timer_task = asyncio.create_task(test_call_timer_loop())
        asyncio.create_task(speak_greeting())

    should_dial = False
    if phone_number:
        user_already_here = False
        for p in ctx.room.remote_participants.values():
            if f"sip_{phone_number}" in p.identity or "sip_" in p.identity:
                user_already_here = True
                break
        
        if not user_already_here:
            should_dial = True

    if should_dial:
        dial_number = phone_number.replace("+", "").replace("tel:", "").replace("sip:", "")
        logger.info(f"Initiating outbound SIP call to {dial_number} (original: {phone_number})...")
        try:
            await ctx.api.sip.create_sip_participant(
                api.CreateSIPParticipantRequest(
                    room_name=ctx.room.name,
                    sip_trunk_id=config.SIP_TRUNK_ID,
                    sip_call_to=dial_number,
                    participant_identity=f"sip_{phone_number}",
                    wait_until_answered=True,
                )
            )
            logger.info("Call answered via SIP!")
        except Exception as e:
            logger.error(f"Failed to place outbound call: {e}")
            ctx.shutdown()
    else:
        if ctx.room.remote_participants:
            logger.info("Participant already in room. Generating greeting.")
            if is_test_call and not timer_task:
                timer_task = asyncio.create_task(test_call_timer_loop())
            asyncio.create_task(speak_greeting())


if __name__ == "__main__":
    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name="outbound-caller", 
        )
    )
