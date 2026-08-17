import os
import re
import logging

logger = logging.getLogger("language-service")

# Common script ranges & words for detection
TELUGU_RANGE = re.compile(r"[ఀ-౿]")
DEVANAGARI_RANGE = re.compile(r"[ऀ-ॿ]")
TAMIL_RANGE = re.compile(r"[஀-௿]")
KANNADA_RANGE = re.compile(r"[ಀ-೿]")

TELUGU_WORDS = ["namaskaram", "ela", "unnaru", "cheppandi", "kavali", "avunu", "leka", "danyavadamulu"]
HINDI_WORDS = ["namaste", "kaise", "kya", "haan", "nahin", "chahiye", "dhanyavaad", "shukriya"]

def detect_language(text: str) -> str:
    if not text:
        return "en-IN"
    
    # Script check
    if TELUGU_RANGE.search(text):
        return "te-IN"
    if DEVANAGARI_RANGE.search(text):
        return "hi-IN"
    if TAMIL_RANGE.search(text):
        return "ta-IN"
    if KANNADA_RANGE.search(text):
        return "kn-IN"

    # Phonetic Romanized check
    lower_text = text.lower()
    for w in TELUGU_WORDS:
        if w in lower_text:
            return "te-IN"
    for w in HINDI_WORDS:
        if w in lower_text:
            return "hi-IN"

    return "en-IN"
