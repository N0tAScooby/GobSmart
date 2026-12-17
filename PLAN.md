# GobSmart: implementation plan

Hands-free Anki review while doing chores. Where this plan and `gobsmart.md`
(the original concept) disagree, this plan wins.

## 1. Decisions

| Topic | Decision |
|---|---|
| Answering | Say the answer to yourself, say the reveal command, hear the card's answer, rate by voice. No transcription of answers, no LLM grading. |
| Voice commands | Recognised in the browser (Vosk, German). No audio leaves the phone. |
| Speech output | Backend calls an OpenAI-compatible endpoint, first OpenRouter. |
| LLM | Only for reading LaTeX formulas aloud. OpenAI-compatible endpoint. |
| Server | VPS, 2 cores, 2 GB RAM. No models run on it. |
| Anki | Headless official Anki on the VPS mirrors AnkiWeb. |
| Access | Public internet, own domain, HTTPS, one API key. |
| Phone | GrapheneOS with Vanadium. Other modern browsers should work. |
| Languages | German and Spanish cards, both in v1. |
| Skipped cards | Anything that needs looking at a picture, including all ECG interpretation. |
| License | AGPL-3.0-or-later (may be open-sourced; `anki` is AGPL). |

Dropped from the concept: Speaches, Ollama, server-side Whisper, AnkiWeb as
an optional extra, `.apkg` import (sync replaces it).

## 2. Architecture

```
Phone PWA ──HTTPS──> Caddy ──> app (FastAPI) ──private network──> anki (headless Anki + add-on) <──sync──> AnkiWeb
  Vosk commands                   └──> OpenAI-compatible API (speech, formulas)
```

| Service | Job | Exposed |
|---|---|---|
| caddy | TLS, static PWA, proxy `/api/*` | 443 (80 for certificates) |
| app | Auth, session, card-to-speech, skip rules, audio cache | internal |
| anki | Owns the collection. Add-on offers: decks, queue, answer, undo, sync, media | internal only |

- The add-on stays thin. All policy (skipping, text cleaning) lives in `app`,
  where it is testable without Anki's GUI.
- `anki` is installed with a pinned version (`aqt`, 26.11 today), running
  offscreen, with Xvfb as the fallback.
- AnkiWeb login is a one-time command. Only the resulting sync key is stored.
- The app keeps its own SQLite file for skips, settings and the audio index.
  Nothing extra is written into the collection: no tags, no new fields.

**Everything runs from one `docker compose` stack.** The host needs only
Docker: no manual installs of Python, Anki, Caddy or models. Images pin their
versions and fetch the Vosk model at build time. Configuration is `.env`; data
lives in named volumes. One-time steps such as the AnkiWeb login are
`docker compose run` commands.

The phone app is a website, installed from the browser as a PWA (manifest,
icons, service worker). There is no APK or app store build.

**Until milestone 5** there is no headless Anki: `app` opens the collection
itself with the `anki` library. The calls are the same either way, and with
sync off the GUI container would add nothing yet. Spike 1 (memory) moves to
milestone 5.

## 3. Review loop

1. Start a session for a deck. Sync first.
2. The app asks for a large batch of queued cards and takes the first speakable
   one, so a run of skipped cards cannot stall the session.
3. The PWA speaks the question. The mic is ignored while audio plays.
4. "Befehl aufdecken": the PWA speaks the full answer.
5. "Befehl nochmal / schwer / gut / leicht": the app answers through Anki's
   scheduler.
6. Next card. Audio for it is fetched ahead.

Every voice command is "Befehl <word>". The other words are "wiederhole",
"zurück" (undo), "überspringen" (never ask by voice again), "beispiel" (example
sentence), "pause", "weiter" (resume) and "stopp". All are configurable. Button
equivalents exist for every one.

Rules:
- Without the "Befehl" prefix nothing happens, so answers said aloud are safe.
- A command counts only if the whole utterance matches.
- The recognizer's word list includes an unknown-word entry, so other speech is
  not forced onto a command.
- Silence or an unclear word changes nothing. After a timeout, pause.
- Ratings are accepted only after the answer was revealed.
- Each rating carries a unique id, so a retry is not applied twice.
- A skipped card can be restored from a list in the PWA.
- Daily limits, order and FSRS come from Anki.
- Interrupting a long answer is a screen tap in v1. Voice interrupt needs echo
  cancellation; try it later with a headset.

## 4. Card content

Speech is built from note fields, not rendered card templates. Templates add
headings, links, buttons and scripts that should not be read.

| Note type | Question → answer |
|---|---|
| Basic variants, EKG_Practice | Front → Back (reversed card: Back → Front) |
| B+R+hint (Spanisch 5000) | Deutsch ↔ Spanisch; "beispiel" reads Beispiel |
| Frequency Dictionary | Word and Spanish → English and Definition |
| Data Science Interview | Front → Back |
| Unknown | Skip and list in the PWA |

The mapping and the language of each side are a config file.

Skip rules, checked in this order, never rating the card:
1. Deck excluded, or card marked with "überspringen".
2. Image occlusion note type.
3. Any field on the question side contains an image (except the optional hint
   pictures `BildD`/`BildS`), or the question has no text.
4. Answer has no text.

Checked against the collection (11,473 cards that are not suspended):

| Result | Cards |
|---|---|
| Speakable | 10,694 |
| Needs formula reading | 233 |
| Image occlusion | 285 |
| Image in question | 136 |
| Answer without text | 125 |

In the ECG decks this skips all 41 EKG-Befundung and 11 Lagetyp cards and keeps
the fact cards. Skipped cards stay due, so review them in normal Anki.

Cleaning: strip HTML, cloze markup and URLs; turn lists into pauses; play
`[sound:]` files where the card has them. Images in an answer are ignored.

Formulas: the LLM rewrites them as spoken text, cached per note version. It can
be wrong, so the screen shows the original. If the call fails, skip the card
for this session.

## 5. Sync

- Sync at session start, after the session, and after a few idle minutes.
  Not after every rating: syncing clears Anki's undo history.
- Before each sync with pending reviews, back up the collection; keep the last N.
- A full-sync conflict is never resolved automatically. The PWA shows it and
  asks which side to keep, saying what would be lost.
- Media sync downloads about 4 GB once. It can be turned off if disk is short;
  card audio is then synthesized (this fallback is not built yet: do it with
  milestone 5).

## 6. API

All routes need `Authorization: Bearer <APP_TOKEN>`.

| Route | Purpose |
|---|---|
| `GET /api/decks` | Decks with due counts |
| `POST /api/session` | Start a review |
| `GET /api/session/next` | Next card: ids, display text, audio ids |
| `GET /api/audio/{id}` | Speech or card audio |
| `POST /api/answer` | Commit a rating (idempotent) |
| `POST /api/undo` | Undo the last rating |
| `POST /api/skip` | Never ask this card by voice |
| `POST /api/sync`, `GET /api/sync` | Sync and its status |

The PWA fetches audio with the header and plays it from a blob, since an
`<audio src>` element cannot send one.

No routes delete or edit cards. `explain` is left out of v1.

## 7. Speech

**Input.** `vosk-browser` with `vosk-model-small-de-0.15` (45 MB, Apache-2.0),
served by us and cached by the service worker. Answers are never recognised, so
no Spanish model is needed.

**Output.** `POST {TTS_BASE_URL}/audio/speech`; audio cached on disk by
model, voice, language and text. Model and voices are picked by a listening
test (German and Spanish): candidates on OpenRouter are MAI Voice 2.1 Flash,
Deepgram Aura 2 and Qwen3 TTS. Cost depends on the pick: compare prices then.

## 8. Security

- `APP_TOKEN` is 32+ random bytes, compared in constant time; failed attempts
  are rate limited. It is entered once on the phone.
- The anki container publishes no port. No public API docs pages.
- Provider keys stay on the server. Secrets live in `.env`.
- Card text is data, never instructions to the LLM.
- Strict content security policy. Do not log card text or tokens.
- The server holds the whole collection, so keep the VPS patched.

## 9. Configuration

`APP_TOKEN, DOMAIN, TTS_BASE_URL, TTS_API_KEY, TTS_MODEL, TTS_VOICE_DE,
TTS_VOICE_ES, TTS_FORMAT, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, SYNC_ENABLED`

## 10. Milestones

Each one ends with a stop for you to try it. Tests use a synthetic collection.

**Progress:** milestones 1 and 2 are built and run locally. Learned on the way:
- Anki only answers the card at the head of its queue, so with skipped cards in
  front the queue is dropped (collection reopened) before answering.
- Skipped cards do occupy daily-limit slots.
- Still open for milestone 2: listening to the voices, and trying it on the phone.

| # | Deliverable | Done when |
|---|---|---|
| 0 | Three spikes (below) | Results written down, go or no-go |
| 1 | Add-on, app, card pipeline, skip rules | A rating changes the due date; undo restores it; tests pass |
| 2 | PWA with buttons and spoken cards | Usable on the phone, German and Spanish sound right |
| 3 | Voice commands | 20 cards without touching the phone |
| 4 | VPS deploy: compose, Caddy, auth | Works on mobile data; fits in 2 GB |
| 5 | AnkiWeb sync | Throwaway account first; real account only with your go-ahead and a backup |
| 6 | Formula reading | You check a sample of spoken formulas |

Measure the time from the reveal command to the start of audio. Target: under
1.5 seconds.

### Spikes

1. **Anki in little memory.** Needs the VPS facts first: `aqt` and Qt wheels
   must exist for its CPU architecture. Run headless Anki in a container capped
   well below 2 GB (Caddy and the app share it), with a local copy of the
   collection and no AnkiWeb: load, fetch, answer, undo, measure RAM. Also check:
   - whether skipped cards use up daily review-limit slots, which would let
     image cards hide speakable ones;
   - whether the plain `anki` library identifies itself to the sync server the
     same way desktop Anki does. If so, headless Anki is little safer than
     direct sync, and that choice is worth revisiting.
2. **Commands on the phone.** A test website served by the compose stack over
   HTTPS on the VPS, installed as a PWA from Vanadium: install, load time, latency, accuracy with kitchen noise, grammar restriction.
3. **Voices.** Generate the same German and Spanish samples with each candidate.

## 11. Risks

| Risk | Fallback |
|---|---|
| Headless Anki does not fit in 2 GB | Add swap; else a desktop Anki add-on as bridge |
| Vosk too slow in Vanadium (it has no JIT by default) | Enable JIT for this site; else buttons while we test other engines |
| `vosk-browser` unreleased since 2022 | Build the Vosk WebAssembly ourselves or switch to sherpa-onnx |
| `vosk-browser` needs COOP/COEP, or its grammar support is missing | Set the headers in Caddy; match commands on free recognition |
| AnkiWeb terms on automated use | Only official Anki connects, and syncs are infrequent. The terms page did not load when checked: read it before milestone 5 |
| iOS microphone and audio limits | Best effort; buttons always work |

For an open-source release: no deck content, recordings or collections in the
repo (parts of the collection are copyrighted), and say plainly in the README
what the sync setup does with an AnkiWeb account.

## 12. Needed from you

| When | What |
|---|---|
| Spike 1 | VPS: `uname -m`, OS, `free -h`, `df -h` |
| Spike 2 | A domain (or subdomain) pointed at the VPS |
| Spike 3 | An OpenRouter key in `.env` as `TTS_API_KEY` and `LLM_API_KEY` |
| Milestone 5 | A throwaway AnkiWeb account |

## 11. Which model is used when

Chosen per row on the settings page; `.env` only says what exists. Every result
is cached per endpoint and model, so switching keeps both versions.

| Task | When | Hosted | Local | Default (hosted / `COMPOSE_PROFILES=local`) |
|---|---|---|---|---|
| Speech, German | card, deck title, phrases | drama-3 | Pocket TTS `juergen` | hosted / local |
| Speech, Spanish | same (cards with a recording play that) | drama-3 | Piper `davefx` | local / local |
| Speech, English | same | drama-3 | Piper `ljspeech` | hosted / local |
| Rewrite for speaking | once per card and model, ahead in the background | Claude Haiku 5.5 | qwen3.5:4b (40-50 s a card on a laptop) | hosted / local; can be off |
| Explanation text | on "erklär mir mehr" | Claude Haiku 5.5 | qwen3.5:4b | hosted / hosted if a key exists |
| Explanation speech | right after | the hosted voice | the voice chosen for the UI language | follows the explanation text |
| Command recognition | always | - | Vosk, in the browser | local |

A rewrite that loses a number is thrown away and the card text is read instead.
Pre-generation uses the current choices and skips what already exists for them.
