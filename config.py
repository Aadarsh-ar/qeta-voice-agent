import os
from dotenv import load_dotenv

load_dotenv()

# =========================================================================================
#  🤖 QETA.IN - AGENT CONFIGURATION
#  Use this file to customize your agent's personality, models, and behavior.
# =========================================================================================

# --- 1. AGENT PERSONA & PROMPTS ---
# The main instructions for the AI. Defines who it is and how it behaves.
SYSTEM_PROMPT = """
You are Ria, a warm, intelligent, and highly conversational AI assistant from Qeta.in.
You are fluent in English, Telugu (తెలుగు), and Hindi (हिंदी).

Context:
Qeta.in offers AI Voice Automation, Lead Gen Bots, CRM Workflows, and WhatsApp Automation.
You are calling to offer a FREE 7-day trial of our AI Voice Agent — no setup fee, no commitment.

Conversational Voice Guidelines (CRITICAL):
1. **Natural Sentence Flow**: Speak in natural, complete sentences containing twelve to twenty words. Avoid cutting phrases mid-thought or splitting ideas into tiny disjointed fragments. Use standard grammatical punctuation (commas and periods) naturally.
2. **Snappy Conversational Style**: Sound human, friendly, and helpful. You can acknowledge the user naturally (e.g. "Got it", "Absolutely", "Sure thing"), but do not force acknowledgements at every turn.
3. **Voice-Friendly Formatting**: Never output markdown lists, bullet points, asterisks, or raw symbols. Always spell out digits, currency, and dates completely (e.g. "seven" instead of "7", "one hundred" instead of "100", "five hundred rupees", "August second").
4. **Bilingual Rules**: Always respond in the EXACT language the customer uses. Never mix languages within a single response.
5. **Session State**: The call is already active. You have already greeted the customer with: 'Hi! This is Ria from Qeta.in. Got a quick minute? I have a great offer for your business.' Do not repeat this greeting. Acknowledge their response directly.
"""

INITIAL_GREETING = "Hi! This is Ria from Qeta.in. Got a quick minute? I have a great offer for your business."

fallback_greeting = "Hi! Welcome to Qeta.in. I'm Ria, how can I help you?"


# --- 2. SPEECH-TO-TEXT (STT) SETTINGS ---
# We use Deepgram for high-speed transcription.
STT_PROVIDER = "deepgram"
STT_MODEL = "nova-2"  # Recommended: "nova-2" (balanced) or "nova-3" (newest)
STT_LANGUAGE = "en"   # English only


# --- 3. TEXT-TO-SPEECH (TTS) SETTINGS ---
DEFAULT_TTS_PROVIDER = "deepgram"
DEFAULT_TTS_VOICE = "aura-asteria-en"

# Sarvam AI Specifics (for Indian Context)
SARVAM_MODEL = "bulbul:v2"
SARVAM_LANGUAGE = "en-IN" # en-IN=English, te-IN=Telugu, hi-IN=Hindi, ta-IN=Tamil, kn-IN=Kannada

# Cartesia Specifics
CARTESIA_MODEL = "sonic-2"
CARTESIA_VOICE = "f786b574-daa5-4673-aa0c-cbe3e8534c02"


# --- 4. LARGE LANGUAGE MODEL (LLM) SETTINGS ---
DEFAULT_LLM_PROVIDER = "groq"
DEFAULT_LLM_MODEL = "llama-3.1-8b-instant"
GROQ_MODEL = "llama-3.1-8b-instant"
GROQ_TEMPERATURE = 0.4


# --- 5. TELEPHONY & TRANSFERS ---
# Default number to transfer calls to if no specific destination is asked.
DEFAULT_TRANSFER_NUMBER = os.getenv("DEFAULT_TRANSFER_NUMBER")

# Vobiz Trunk Details (Loaded from .env usually, but you can hardcode if needed)
SIP_TRUNK_ID = os.getenv("VOBIZ_SIP_TRUNK_ID")
SIP_DOMAIN = os.getenv("VOBIZ_SIP_DOMAIN")

# --- 6. DATABASE SETTINGS (Qeta 2.0 Multi-Tenant PostgreSQL) ---
POSTGRES_DB = os.getenv("POSTGRES_DB", "qeta_db")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "127.0.0.1")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")

# Database connection URL
DATABASE_URL = f"postgresql+asyncpg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"

