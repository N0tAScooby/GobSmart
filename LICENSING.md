# Publishing the images

Checked on 2026-12-18 against the model cards and licence pages named below. This is an engineering
check, not legal advice.

| Image | What is in it | Terms | May be published |
|---|---|---|---|
| `gobsmart-app` | GobSmart, Anki library (AGPL), Python packages (LGPL, BSD, MIT, Apache) | AGPL: source is this repository | yes |
| `gobsmart-web` | Caddy, vosk-browser and Vosk small models (Apache-2.0), KaTeX (MIT), fonts (OFL), a few spoken notices made with Pocket TTS (CC BY 4.0) | keep the notices, credit Kyutai and VCTK | yes |
| `gobsmart-piper` | piper-tts and espeak-ng (GPL-3.0), eight voices | offer the source (linked in the notice), credit CC BY voices | yes |
| `gobsmart-pocket` | pocket-tts (MIT), Kyutai weights and voices (CC BY 4.0, CC0) | credit Kyutai, VCTK, Alba MacKenna | yes |

Each image carries its notice in `/licenses/NOTICE`. Ollama is not ours and is not republished.

## Voices left out

- `de_DE-kerstin-low`: fine-tuned from the "Ryan" voice, whose dataset is **CC BY-NC-SA 4.0** (non-commercial).
- `es_AR-daniela-high`: fine-tuned from the "Lessac" voice, whose dataset has a **research-only licence**
  (Blizzard 2013). The voice's own recordings are CC BY-SA 4.0.

Whether a fine-tuned voice inherits its base's terms is not settled; they are left out to be safe.

## Weaker evidence

- `juergen`: no licence of its own is stated; it is published by Kyutai in the Pocket TTS model repository (CC BY 4.0).
  The German notices in `app/web/sounds` are spoken with it.
- `es_MX-claude-high`: "apache-2.0" is what the model card says, pointing at a Hugging Face space; the recordings'
  origin is not documented.

Check again when adding a voice: its dataset **and** the base voice it was fine-tuned from.
