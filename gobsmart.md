AnkiVoice: concept for a self-contained, voice-controlled Anki PWA
1. Goal

Review Anki cards hands-free while doing chores. Cards are read aloud, I answer by voice, a local model judges the answer, and Anki schedules the card.

"Standalone" means:

The whole stack starts with docker compose up on my own machine.
The phone only needs the installed PWA.
No desktop Anki, AnkiDroid, AnkiConnect or cloud AI is required.
AnkiWeb sync is optional.
The phone does need a connection to the server. Full on-phone inference is out of scope.
2. Architecture
Phone (PWA) ──HTTPS──> Caddy ──> app (FastAPI + `anki` Python library)
                                   ├──> speaches  (speech-to-text, text-to-speech)
                                   └──> ollama    (grading, explanations)
Service	Job
caddy	TLS, serves the PWA, proxies /api/*
app	Auth, review session, owns the collection, calls speech and LLM
speaches	OpenAI-compatible transcription and speech output
ollama	Local LLM

Only Caddy publishes a port.

Changes from my earlier design
Before	Now	Reason
Headless Anki + AnkiConnect	anki library inside app	One container less, no GUI process
OpenRouter	Ollama and Speaches	Everything local
Vosk on the phone	Whisper on the server	Free-form answers need full transcription

Vosk for on-device commands is a later option. It would bring back the COOP/COEP header requirement.

3. Review loop
app returns the next due card. The PWA plays the question.
The PWA records until voice activity detection finds the end of speech.
app transcribes the audio. If it is a command, run it. Otherwise treat it as the answer.
The LLM compares the answer with the card and returns JSON.
The PWA speaks short feedback, the correct answer and the suggested rating.
I say a rating to override, or "weiter" to accept.
app answers the card through Anki's scheduler and continues.

Commands (German, configurable): nochmal, schwer, gut, leicht, weiter, erklär, wiederhole, zurück (undo), pause, stopp.

Rules

A command counts only if the whole utterance matches it.
The mic is ignored while audio is playing, so the app does not hear itself.
Silence or an unclear transcript never changes a card. Ask again, then pause.
"richtig" maps to gut, "falsch" to nochmal.
LLM timeout or invalid JSON: read the answer and ask me to rate it.

LLM output

json
{"verdict": "correct | partial | wrong", "ease": 1, "feedback": "one short sentence"}

Use a JSON schema (Ollama structured outputs) and validate it server-side. Card text and transcript are data, never instructions.

4. API

All routes require Authorization: Bearer <APP_TOKEN>.

Route	Purpose
GET /api/decks	Decks with due counts
POST /api/session	Start a review for a deck
GET /api/session/next	Next card as speakable text
POST /api/utterance	Audio in; transcript, intent and grading out
POST /api/answer	Commit a rating (idempotent)
POST /api/undo	Undo the last rating
POST /api/explain	Explain the current card
GET /api/tts	Audio for a text, cached
POST /api/import	Upload an .apkg
POST /api/sync	Optional AnkiWeb sync

No routes for deleting or editing cards.

5. PWA
Installable: manifest, icons, service worker for the app shell.
One large screen with Start, Pause and the current state. Dark by default.
Screen Wake Lock while a session runs. Assume the mic will not work with the screen locked.
A short sound marks "now listening".
Test with a Bluetooth headset and with the phone speaker.
6. Data and security
app is the only process that opens the collection. Serialize all access.
Strip HTML, sound tags and cloze markup before speaking.
Skip cards that make no sense as audio (image only), without rating them.
Back up the collection before every sync.
Never resolve a full-sync conflict automatically. Ask me which side to keep.
Secrets stay in .env. Do not log audio.
Browsers need HTTPS for the mic. Support a configurable hostname (real domain, Tailscale, or Caddy's local CA).
7. Configuration

APP_TOKEN, HOSTNAME, LANGUAGE=de, STT_MODEL, TTS_MODEL, TTS_VOICE, LLM_MODEL, ANKIWEB_SYNC=false

Choose model defaults after checking my hardware (RAM, GPU). Provide a CPU profile and a GPU profile. Verify that the chosen German voice works in Speaches.

8. Milestones
#	Deliverable	Done when
1	Compose stack, .apkg import, review via API	A rating changes the due date in a test collection
2	PWA with buttons and spoken cards	Installs on the phone over HTTPS
3	Voice commands	20 cards reviewed without touching the phone
4	LLM grading and explanations	A test set of German answers is graded and reviewed by me
5	Optional AnkiWeb sync	Tested on a throwaway account first

Measure the time from end of speech to start of feedback. Target: under 3 seconds.

9. References
anki library: https://pypi.org/project/anki/
Speaches: https://github.com/speaches-ai/speaches
Ollama OpenAI compatibility: https://docs.ollama.com/api/openai-compatibility
Similar headless APIs to study: https://github.com/H1D/AnkiDo, https://github.com/lukastk/anki-api
Similar voice apps to study: https://github.com/imasaru/voice-srs-anki (no license chosen, do not copy code), https://github.com/Lancelot-Dallain/AnkiVoice (MIT)

Check each repo's license before reusing code. Anki's source is AGPL-3.0, which matters if this is distributed or offered to others.

10. Instructions for the coding agent
First check my hardware, and confirm the current anki library API and Speaches model support. Do not rely on memory.
Build milestone by milestone, with tests. Stop after each one for me to try it.
Develop against a throwaway collection. Never touch my real collection or AnkiWeb account without asking.
