import os
import logging
from livekit.plugins import sarvam, deepgram, openai, cartesia

logger = logging.getLogger("tts-service")

def build_tts(config_provider: str = None, config_voice: str = None, language_code: str = "en-IN"):
    """
    Studio-grade High Clarity TTS Provider Factory.
    Gracefully falls back to available providers if keys are missing.
    """
    provider = (config_provider or "").lower()
    voice = config_voice or ""
    
    # 1. ElevenLabs Multilingual (requires ELEVENLABS_API_KEY)
    if provider == "elevenlabs" or (voice and len(voice) == 20 and not "-" in voice):
        eleven_key = os.getenv("ELEVENLABS_API_KEY") or os.getenv("ELEVEN_API_KEY")
        if eleven_key:
            try:
                from livekit.plugins import elevenlabs
                target_voice = voice if voice else "21m00Tcm4TlvDq8ikWAM"
                logger.info(f"Using ElevenLabs TTS (Voice ID: {target_voice})")
                return elevenlabs.TTS(voice=elevenlabs.Voice(id=target_voice, name="Selected Voice", category="premade"), api_key=eleven_key)
            except Exception as e:
                logger.warning(f"ElevenLabs TTS init error: {e}. Falling back to Deepgram.")
        else:
            logger.warning("ElevenLabs API key missing. Falling back to Deepgram.")

    # 2. Cartesia Sonic (requires CARTESIA_API_KEY)
    if provider == "cartesia" or voice.startswith("cartesia-") or (voice and len(voice) == 36 and "-" in voice):
        cartesia_key = os.getenv("CARTESIA_API_KEY")
        if cartesia_key:
            target_voice = voice if (voice and len(voice) == 36) else os.getenv("CARTESIA_VOICE", "f786b574-daa5-4673-aa0c-cbe3e8534c02")
            logger.info(f"Using Cartesia Sonic-English TTS (Voice: {target_voice}, Volume: 1.3, Speed: 1.05)")
            return cartesia.TTS(
                model="sonic-english",
                voice=target_voice,
                language="en" if language_code.startswith("en") else (language_code[:2] if language_code else "en"),
                api_key=cartesia_key,
                volume=1.3,
                speed=1.05,
                text_pacing=True
            )
        else:
            logger.warning("Cartesia API key missing. Falling back to Deepgram.")

    # 2. OpenAI HD Studio (requires OPENAI_API_KEY)
    if provider == "openai" or voice in ["alloy", "echo", "shimmer", "nova", "fable", "onyx"]:
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            target_voice = voice if voice in ["alloy", "echo", "shimmer", "nova", "fable", "onyx"] else "nova"
            logger.info(f"Using OpenAI HD Studio TTS (Voice: {target_voice}, Speed: 1.05)")
            return openai.TTS(model="tts-1-hd", voice=target_voice, api_key=openai_key, speed=1.05)
        else:
            logger.warning("OpenAI API key missing. Falling back to Deepgram.")

    # 3. Sarvam Multilingual (requires SARVAM_API_KEY)
    v3_speakers = ["shubh", "ritu", "rahul", "pooja", "simran", "kavya", "amit", "ratan", "rohan", "dev", "ishita", "shreya", "manan", "sumit", "priya", "aditya", "kabir", "neha", "varun", "roopa", "aayan", "ashutosh", "advait", "amelia", "sophia", "suhani", "rupali", "tanya", "shruti", "kavitha"]
    legacy_speakers = ["anushka", "aravind", "amartya", "dhruv"]
    if provider == "sarvam" or voice in legacy_speakers or voice in v3_speakers:
        sarvam_key = os.getenv("SARVAM_API_KEY")
        if sarvam_key:
            mapping = {
                "anushka": "priya",
                "aravind": "rahul",
                "amartya": "amit",
                "dhruv": "dev"
            }
            target_speaker = mapping.get(voice, voice)
            if target_speaker not in v3_speakers:
                target_speaker = "priya"
            target_lang = "te-IN" if language_code.startswith("te") else ("hi-IN" if language_code.startswith("hi") else "en-IN")
            logger.info(f"Using Sarvam Bulbul:v3 TTS (Speaker: {target_speaker}, Lang: {target_lang}, Loudness: 1.4, Pace: 1.05)")
            return sarvam.TTS(
                model="bulbul:v3", 
                speaker=target_speaker, 
                target_language_code=target_lang,
                loudness=1.4,
                pace=1.05
            )
        else:
            logger.warning("Sarvam API key missing. Falling back to Deepgram.")

    # 4. Deepgram Aura HD (Default stable fallback, requires DEEPGRAM_API_KEY)
    target_model = voice if voice.startswith("aura-") else "aura-asteria-en"
    logger.info(f"Using Deepgram Aura HD Telephony Audio (Model: {target_model})")
    return deepgram.TTS(model=target_model, api_key=os.getenv("DEEPGRAM_API_KEY"))
