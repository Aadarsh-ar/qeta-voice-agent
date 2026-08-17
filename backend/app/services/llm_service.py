import os
import logging
from livekit.agents import llm
from livekit.agents.llm import FallbackAdapter
from livekit.plugins import openai

logger = logging.getLogger("llm-service")

def build_llm(provider: str = None):
    """
    Factory to build LLM provider with dynamic fallback circuit breaker wrapper.
    """
    target_provider = (provider or os.getenv("LLM_PROVIDER", "groq")).lower()

    # Build primary OpenAI configuration
    openai_key = os.getenv("OPENAI_API_KEY")
    openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    openai_llm = openai.LLM(
        api_key=openai_key,
        model=openai_model,
        temperature=0.4,
    ) if openai_key else None

    # Build primary Groq configuration
    groq_key = os.getenv("GROQ_API_KEY")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    groq_llm = openai.LLM(
        base_url="https://api.groq.com/openai/v1",
        api_key=groq_key,
        model=groq_model,
        temperature=0.4,
    ) if groq_key else None

    # Implement dynamic provider matching and fallback packaging using FallbackAdapter
    if target_provider == "openai":
        if openai_llm:
            if groq_llm:
                logger.info("Building FallbackAdapter (Primary: OpenAI, Backup: Groq)")
                return FallbackAdapter([openai_llm, groq_llm])
            return openai_llm
        elif groq_llm:
            logger.warning("OpenAI key missing. Starting Groq directly.")
            return groq_llm
    
    # Default to Groq with OpenAI fallback
    if groq_llm:
        if openai_llm:
            logger.info("Building FallbackAdapter (Primary: Groq, Backup: OpenAI)")
            return FallbackAdapter([groq_llm, openai_llm])
        return groq_llm
    elif openai_llm:
        logger.warning("Groq key missing. Starting OpenAI directly.")
        return openai_llm

    # Fallback to standard livekit empty stub or ValueError
    raise ValueError("No valid LLM provider keys (GROQ_API_KEY or OPENAI_API_KEY) found in environment.")

