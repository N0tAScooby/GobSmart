"""Which model is used when. .env says what exists, the settings page picks among it.

Cached files and rewrites are keyed by endpoint and model, so every choice keeps its own
version and switching back costs nothing."""

from .languages import LANGUAGES

POCKET = "http://pocket:8000/v1"
PIPER = "http://piper:8000/v1"


def _pocket(language: str, voice: str, label: str):
    model = "pocket" if language == "german" else f"pocket-{language}"
    return f"pocket:{voice}", POCKET, model, voice, f"{label} (Pocket TTS)"


def _piper(voice: str, label: str):
    return f"piper:{voice}", PIPER, "piper", voice, f"{label} (Piper)"


# Local voices per language: (choice, url, model, voice, label). The first is the default.
# Only voices whose licences allow commercial use and redistribution, their base voice's too (LICENSING.md). Piper ones must be in piper/Dockerfile.
LOCAL_SPEECH = {
    "de": [_pocket("german", "juergen", "Jürgen"),
           _piper("de_DE-thorsten-medium", "Thorsten")],
    "es": [_piper("es_ES-davefx-medium", "Spanien: Davefx"),
           _piper("es_ES-sharvard-medium", "Spanien: Sharvard"),
           _piper("es_MX-claude-high", "Mexiko: Claude"),
           _piper("es_MX-ald-medium", "Mexiko: Ald"),
           _pocket("spanish", "lola", "Lola")],
    "en": [_pocket("english", "alba", "Großbritannien: Alba"),
           _pocket("english", "anna", "Anna, weiblich"),
           _pocket("english", "charles", "Charles, männlich"),
           _pocket("english", "george", "George, männlich"),
           _piper("en_GB-cori-high", "Großbritannien: Cori"),
           _piper("en_US-joe-medium", "USA: Joe"),
           _piper("en_US-kristin-medium", "USA: Kristin")],
}
LOCAL_URLS = (POCKET, PIPER)
LOCAL_LLM_URL = "http://ollama:11434/v1"
SPEECH_ROLES = {f"speech_{lang}": lang for lang in LANGUAGES}
ROLES = {
    **{role: ("hosted", *(voice[0] for voice in LOCAL_SPEECH.get(lang, []))) for role, lang in SPEECH_ROLES.items()},
    "rewrite": ("hosted", "local", "off"),
    "explain": ("hosted", "local"),
    "live": ("on", "off"),   # may a review make audio that is missing?
}
