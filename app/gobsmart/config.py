import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from .languages import LANGUAGES
from .routing import LOCAL_LLM_URL, LOCAL_SPEECH, LOCAL_URLS, PIPER, POCKET, ROLES, SPEECH_ROLES


@dataclass
class Settings:
    data_dir: Path = Path("/data")
    app_token: str = ""
    tts_base_url: str = ""
    tts_api_key: str = ""
    tts_model: str = ""
    tts_voices: dict = field(default_factory=dict)
    tts_format: str = "mp3"
    tts_overrides: dict = field(default_factory=dict)  # language -> its own endpoint
    tts_instructions: str = ""  # delivery style, for models that support it
    tts_speed: float = 1.0
    cards_config: Path = Path("cards.toml")
    anki_url: str = ""  # the headless Anki container; empty: open the collection here
    sync_endpoint: str = ""  # empty: AnkiWeb
    sync_media: bool = True
    ui_lang: str = "en"  # interface, spoken phrases, explanations; set in the UI
    speech_workers: int = 0  # LOCAL_SPEECH_WORKERS; 0: the voice server decides by what the machine has
    local: bool = False  # Pocket TTS runs next to the app (LOCAL_SERVICES has "pocket")
    piper: bool = False  # Piper does (LOCAL_SERVICES has "piper")
    ollama: bool = False  # the local language model does (LOCAL_SERVICES has "ollama")
    local_llm_model: str = "qwen3.5:4b"
    explain_locally: bool = False
    choices: dict = field(default_factory=dict)  # role -> backend, from the settings page
    rewrite: bool = False
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    explain_base_url: str = ""  # explanations are wanted at once, so they may use another model
    explain_api_key: str = ""
    explain_model: str = ""
    pregen_at: str = ""  # "HH:MM" for a daily run; empty means never on its own
    pregen_days: int = 2
    pregen_max_chars: int = 20000
    # How hard hosted models think (none, low, medium, high). Empty: the model's own default.
    rewrite_reasoning: str = ""
    explain_reasoning: str = "medium"

    @property
    def collection_path(self) -> Path:
        return self.data_dir / "collection" / "collection.anki2"

    @property
    def card_lang(self) -> str:
        """For cards nothing else says anything about."""
        return self.choices.get("card_lang") or self.ui_lang

    @property
    def deck_langs(self) -> dict:
        return {key[10:]: value for key, value in self.choices.items() if key.startswith("deck_lang:")}

    def hosted_speech(self, lang: str) -> dict | None:
        override = self.tts_overrides.get(lang)
        if override and override["base_url"] not in LOCAL_URLS:
            return override  # someone else's endpoint for this language
        voice = self.tts_voices.get(lang) or self.tts_voices.get("de")
        if not all((self.tts_base_url, self.tts_api_key, self.tts_model, voice)):
            return None
        return {"base_url": self.tts_base_url, "api_key": self.tts_api_key, "model": self.tts_model,
                "voice": voice, "format": self.tts_format}

    def local_speech(self, lang: str, choice: str = "") -> dict | None:
        voices = LOCAL_SPEECH.get(lang)
        if not voices:
            return None
        _, url, model, voice, _ = next((v for v in voices if v[0] == choice), voices[0])
        return {"base_url": url, "api_key": "local", "model": model, "voice": voice, "format": "wav"}

    def default_choice(self, role: str) -> str:
        if role in SPEECH_ROLES:
            lang = SPEECH_ROLES[role]
            override = self.tts_overrides.get(lang, {})
            # Local by default where Pocket runs, or .env points this language at a local voice; always
            # among the services this deployment has. Piper alone does not change anyone's voice.
            if self.local or override.get("base_url") in LOCAL_URLS:
                running = [v for v in LOCAL_SPEECH.get(lang, []) if self.runs(v[1])]
                if running:
                    return running[0][0]
            return "hosted"
        if role == "live":
            return "on"
        if role == "rewrite":
            return "local" if self.ollama else "hosted" if self.rewrite else "off"
        hosted = bool(self.explain_api_key)  # writing one on the spot is slow locally
        return "local" if self.ollama and (self.explain_locally or not hosted) else "hosted"

    def runs(self, url: str) -> bool:
        return self.local if url == POCKET else self.piper if url == PIPER else False

    def choice(self, role: str) -> str:
        return self.choices.get(role) or self.default_choice(role)

    def endpoint(self, lang: str, backend: str = "") -> dict | None:
        """Where speech comes from. lang "explain": explanations, spoken at once, so
        they use the hosted voice when explanations themselves are hosted."""
        if lang == "explain":
            if not backend and self.choice("explain") == "hosted" and self.hosted_speech(self.ui_lang):
                return self.hosted_speech(self.ui_lang)
            lang = self.ui_lang
        lang = lang if lang in LANGUAGES else self.ui_lang
        backend = backend or self.choice(f"speech_{lang}")
        return self.hosted_speech(lang) if backend == "hosted" else self.local_speech(lang, backend)

    def rewrite_model(self) -> str | None:
        """The model whose rewrites apply here. It names the cached ones, so a server with no key and
        no Ollama still finds what was rewritten elsewhere; only asking the model needs llm()."""
        choice = self.choice("rewrite")
        if choice == "local":
            return self.local_llm_model
        return (self.llm_model or None) if choice == "hosted" else None

    def llm(self, role: str) -> dict | None:
        """The language model for "rewrite" or "explain", or None."""
        choice = self.choice(role)
        if choice == "local":
            return {"base_url": LOCAL_LLM_URL, "api_key": "local", "model": self.local_llm_model, "local": True}
        url, key, model = ((self.llm_base_url, self.llm_api_key, self.llm_model) if role == "rewrite"
                           else (self.explain_base_url, self.explain_api_key, self.explain_model))
        if choice == "hosted" and url and key and model:
            return {"base_url": url, "api_key": key, "model": model, "local": False}
        return None

    def order(self, lang: str) -> list:
        """The voices the owner prefers to hear in reviews, best first. Empty: the one audio is made with."""
        saved = self.choices.get(f"order_{lang}", "").split(",")
        return [voice for voice in saved if voice in ROLES[f"speech_{lang}"]]

    def preferred(self, lang: str) -> list:
        return self.order(lang) or [self.choice(f"speech_{lang}")]

    def voices(self, lang: str) -> list:
        """Every voice a review may play, best first: the preferred ones, then any other (prepared audio
        is better than silence)."""
        return list(dict.fromkeys([*self.preferred(lang), self.choice(f"speech_{lang}"), *ROLES[f"speech_{lang}"]]))

    def can_speak(self, lang: str, backend: str) -> bool:
        """Whether this voice can make new audio here. A server may only play what was made elsewhere."""
        end = self.endpoint(lang, backend)
        return bool(end) and (end["api_key"] != "local" or self.runs(end["base_url"]))

    def making(self, lang: str) -> str:
        """The voice a review makes missing audio with: the first preferred one that can, else any local
        one, or "". The paid voice only if preferred: never just because a key exists. "" also when the
        owner does not allow making audio during reviews: then only what is prepared is played."""
        if not self.live_generation:
            return ""
        ranked = [*self.preferred(lang), *(voice for voice in ROLES[f"speech_{lang}"] if voice != "hosted")]
        return next((voice for voice in ranked if self.can_speak(lang, voice)), "")

    @property
    def live_generation(self) -> bool:
        return self.choice("live") != "off"

    @property
    def tts_configured(self) -> bool:
        return any(self.endpoint(lang) is not None for lang in LANGUAGES)

    @classmethod
    def from_env(cls) -> "Settings":
        env = lambda name, default="": os.environ.get(name, "").strip() or default
        services = [name.strip() for name in env("LOCAL_SERVICES").split(",")]   # set by the deployment file
        llm_base_url = env("LLM_BASE_URL").rstrip("/")
        # One key is enough when both use the same provider.
        llm_api_key = env("LLM_API_KEY") or (
            env("TTS_API_KEY") if llm_base_url == env("TTS_BASE_URL").rstrip("/") else "")
        overrides = {}
        for lang in LANGUAGES:
            prefix = f"TTS_{lang.upper()}_"
            url = env(prefix + "BASE_URL").rstrip("/")
            if url:
                overrides[lang] = {"base_url": url, "api_key": env(prefix + "API_KEY"), "model": env(prefix + "MODEL"),
                                   "voice": env(prefix + "VOICE"), "format": env(prefix + "FORMAT", "wav")}
        explain_base_url = env("EXPLAIN_BASE_URL").rstrip("/") or llm_base_url
        explain_api_key = env("EXPLAIN_API_KEY") or (llm_api_key if explain_base_url == llm_base_url else "")
        return cls(
            explain_base_url=explain_base_url,
            explain_api_key=explain_api_key,
            explain_model=env("EXPLAIN_MODEL") or env("LLM_MODEL"),
            tts_overrides=overrides,
            rewrite=env("REWRITE").lower() in ("1", "true", "yes"),
            llm_base_url=llm_base_url,
            llm_api_key=llm_api_key,
            llm_model=env("LLM_MODEL"),
            rewrite_reasoning=env("REWRITE_REASONING").lower(),
            explain_reasoning=env("EXPLAIN_REASONING", "medium").lower(),
            pregen_at=env("PREGEN_AT"),
            pregen_days=int(env("PREGEN_DAYS", "2")),
            pregen_max_chars=int(env("PREGEN_MAX_CHARS", "20000")),
            data_dir=Path(env("DATA_DIR", "/data")),
            app_token=env("APP_TOKEN"),
            tts_base_url=env("TTS_BASE_URL").rstrip("/"),
            tts_api_key=env("TTS_API_KEY"),
            tts_model=env("TTS_MODEL"),
            tts_voices={lang: env(f"TTS_VOICE_{lang.upper()}") for lang in LANGUAGES},
            tts_format=env("TTS_FORMAT", "mp3"),
            tts_instructions=env("TTS_INSTRUCTIONS"),
            tts_speed=float(env("TTS_SPEED", "1.0")),
            cards_config=Path(env("CARDS_CONFIG", "cards.toml")),
            anki_url=env("ANKI_URL").rstrip("/"),
            sync_endpoint=env("SYNC_ENDPOINT"),
            sync_media=env("SYNC_MEDIA", "true").lower() in ("1", "true", "yes"),
            speech_workers=int(env("LOCAL_SPEECH_WORKERS") or 0),
            local="pocket" in services,
            piper="piper" in services,
            ollama="ollama" in services,
            local_llm_model=env("LOCAL_LLM_MODEL", "qwen3.5:4b"),
            explain_locally=env("EXPLAIN_LOCAL").lower() in ("1", "true", "yes"),
        )


def load_token(settings: Settings) -> str:
    """APP_TOKEN from the environment, else one generated once and kept in the data volume."""
    if settings.app_token:
        if len(settings.app_token) < 24:
            raise SystemExit("APP_TOKEN is too short: use `openssl rand -hex 32` or leave it empty")
        return settings.app_token
    path = settings.data_dir / "app_token"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        draft = path.with_name(f"app_token.{secrets.token_hex(4)}")
        draft.touch(mode=0o600)
        draft.write_text(secrets.token_hex(32))
        try:
            path.hardlink_to(draft)  # atomic, and fails if the other one was first
        except FileExistsError:
            pass
        draft.unlink()
    return path.read_text().strip()
