import os
import logging
from livekit.plugins import deepgram

logger = logging.getLogger("stt-service")

# Keywords in LiveKit Deepgram plugin MUST be a list of tuples (keyword, boost_score)
KEYWORDS = [
    ("Qeta", 5),
    ("Ria", 4),
    ("Eswar", 4),
    ("trial", 3),
    ("automation", 3)
]

def build_stt(language: str = "en-US"):
    logger.info(f"Building Ultra-HD STT (Deepgram Nova-2)")
    return deepgram.STT(
        model="nova-2", 
        language=language, 
        interim_results=True,
        keywords=KEYWORDS,
        smart_format=True
    )
