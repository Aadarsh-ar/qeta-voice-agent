VOICE_CATALOG = [
    {
        "id": "aura-asteria-en",
        "name": "Asteria",
        "provider": "deepgram",
        "language": "English",
        "gender": "female",
        "speed": "fast",
        "description": "Natural and clear female voice, great for professional calls"
    },
    {
        "id": "aura-orion-en",
        "name": "Orion",
        "provider": "deepgram",
        "language": "English",
        "gender": "male",
        "speed": "normal",
        "description": "Clear male voice"
    },
    {
        "id": "aura-luna-en",
        "name": "Luna",
        "provider": "deepgram",
        "language": "English",
        "gender": "female",
        "speed": "normal",
        "description": "Clear female voice"
    },
    {
        "id": "aura-arcas-en",
        "name": "Arcas",
        "provider": "deepgram",
        "language": "English",
        "gender": "male",
        "speed": "normal",
        "description": "Clear male voice"
    },
    {
        "id": "aura-helios-en",
        "name": "Helios",
        "provider": "deepgram",
        "language": "English",
        "gender": "male",
        "speed": "normal",
        "description": "Clear male voice"
    },
    {
        "id": "aura-stella-en",
        "name": "Stella",
        "provider": "deepgram",
        "language": "English",
        "gender": "female",
        "speed": "normal",
        "description": "Clear female voice"
    },
    {
        "id": "anushka",
        "name": "Anushka",
        "provider": "sarvam",
        "language": "English/Hindi",
        "gender": "female",
        "speed": "normal",
        "description": "Indian female voice"
    },
    {
        "id": "aravind",
        "name": "Aravind",
        "provider": "sarvam",
        "language": "English/Hindi",
        "gender": "male",
        "speed": "normal",
        "description": "Indian male voice"
    },
    {
        "id": "alloy",
        "name": "Alloy",
        "provider": "openai",
        "language": "English",
        "gender": "neutral",
        "speed": "normal",
        "description": "Neutral voice"
    },
    {
        "id": "echo",
        "name": "Echo",
        "provider": "openai",
        "language": "English",
        "gender": "male",
        "speed": "normal",
        "description": "Male voice"
    },
    {
        "id": "shimmer",
        "name": "Shimmer",
        "provider": "openai",
        "language": "English",
        "gender": "female",
        "speed": "normal",
        "description": "Female voice"
    },
    {
        "id": "nova",
        "name": "Nova",
        "provider": "openai",
        "language": "English",
        "gender": "female",
        "speed": "normal",
        "description": "Female voice"
    }
]

def get_voice(voice_id: str) -> dict | None:
    return next((v for v in VOICE_CATALOG if v['id'] == voice_id), None)

def get_voices_by_provider(provider: str) -> list:
    return [v for v in VOICE_CATALOG if v['provider'] == provider]
