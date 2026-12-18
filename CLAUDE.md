# GobSmart: standing decisions from the owner

Read this before planning or writing anything. When the owner states or corrects
a requirement, add it here in the same turn.

- **"Local" means the AI models only** (speech, rewriting, explanations, command
  recognition). It never means a detached copy of the collection.
- **Syncing to and from AnkiWeb is a core feature**: cards are reviewed by voice
  and the reviews land in the real Anki account. A headless Anki container in the
  stack does the syncing.
- The UI, spoken phrases and voice commands support **German and English**,
  switchable in the UI; the Vosk model switches with it.
- **English first**: the interface and spoken phrases default to English (German by a switch
  in the settings). Two READMEs, kept in step: `README.md` (English) and `README.de.md` (German).
- Voice-only use: commands are "Befehl …" (English: "Command …"), no buttons
  needed. The screen shows what was understood.
- The only example use named anywhere is studying during chores at home.
- Skip cards that need looking at a picture. Language decks: read words, not
  example sentences.
- Say the deck title when it changes between cards.
- Every "erklär mir mehr" writes a new explanation; earlier ones are kept.
- A settings page chooses hosted or local per task and language, with audio
  samples. Several local voices per language, with country variants, in
  dropdowns. Defaults: Spanish local Piper, German fish-audio/drama-3.
- Pre-generation keeps a version per setting and skips what already exists.
- Small machines: local speech detects the memory and cores it really has (cgroup limit, not the
  host) and loads only as many language models as fit, one at a time on a tight machine; the owner
  can override it (`LOCAL_SPEECH_WORKERS`/`LOCAL_SPEECH_MODELS`, settings page "This machine").
  Pre-generation: text work first, then speech grouped by language; one copy yields to a live review.
- Generated audio can be moved between installations from the settings page ("Move audio") and by
  `export-audio` / `import-audio`, with the rewrites it depends on; never keys. Caddy's request-body
  limits nest: the 8 GB one is set only on `/api/transfer/import`, so the 1 MB default must stay
  per route, not site-wide. The demo hides the panel and refuses XHR to /api/.
- Local language model runs in Ollama (keep it unless something is clearly better).
- **Name and brand: GobSmart**, slogan "Use your loaf, mate." Lettering: G, a mouth as the O, b,
  then "Smart" on a tilted white card (Lilita One, outlined in `app/web/logo.svg`). Icon: the
  blue rating ring around the mouth (`app/web/icon.svg`). Blues only, no rainbow lettering.
- Push to GitHub only when asked.
- Everything runs from docker compose; nothing is installed by hand. There is no `compose.yaml` in
  the repository: `deploy/*.yaml` are complete files, one per setup, and a user copies one to
  `compose.yaml` (ignored by git). Each sets `LOCAL_SERVICES` on the app. `tests/test_deploy.py`
  keeps their shared parts identical: change them together.
- Documentation: the READMEs start with a table of contents and link the cookbooks in
  `docs/cookbook/` (one per setup, incl. pre-generating for a small server), each in English and
  German, kept in step. `tests/test_docs.py` checks every link and anchor. Any
  OpenAI-compatible /v1 API must work. License AGPL, may be open-sourced.

- The language of cards is detected from a sample of each deck; setting it by
  hand is only a correction.
- Explanations may think and have a larger token budget than rewriting.
- Good logging: failures must show their reason (never card text, speech, keys).
- Containers stay hardened and networks segmented: only the web server is exposed.
- Several requests at once: put them in TODO.md and work through them in order.
- Gamification is wanted, including a review heatmap like Anki's heatmap add-on.
- Design: the owner likes the command dial and the large "across the room" type;
  decks are a second screen reached by swiping, and they nest deeply. The
  black-and-yellow colours were rejected. Keep the current app's blue-on-dark
  palette (`app/web/style.css`) and keep colour restrained.
- The approved design: three swipe screens (start with streak, daily goal and
  heatmap; decks with drill-down; progress), large question text, a rating dial.
- What speech recognition understood shows as one line at the top, commands or
  not, with words appearing live while speaking (partial results). No developer log or switch.
- Streak and heatmap days end at Anki's rollover hour in the user's time zone.

## Safety rules for sync

- Test against a local sync server or a throwaway account. The owner types the
  AnkiWeb password; it is never stored or logged.
- Never resolve a full sync by itself, and never upload over AnkiWeb unasked.
- Back up the collection before every sync.
- Before the first download from an account, nothing local is synced to it.
- Command matching is lenient: anything heard before "Befehl <word>" is ignored.
  A spoken help command reads out the commands.
- A review must survive restarts and dropped connections without the user acting.
- Formulas, symbols, units and deck names must be read correctly; compare
  approaches by ear before changing how hard cards are spoken.
- Picked by ear: variables as "Beh Kah", numbers written out by code, deck names as
  "Stapel: Mathe eins.", abbreviations like AV expanded by the rewrite.
- LaTeX formulas are displayed typeset in the app, not as source.
- Words of another language inside a card are read by that language's voice.
- "Befehl zufällig" on the deck list starts a session.
- On the start screen a dialog (once per visit) loads the Vosk model and asks for the microphone
  from one tap, so the first session already listens; "Not now" skips it.
- Anyone must be able to load their own cards and have them work without editing
  files. One user per installation. Plan: REFACTOR.md.
- Arrow chains are told as a sequence ("A, dann B, danach C").

## Demo page

- The GitHub Pages demo is built into `_site/demo` (not committed) by `.github/workflows/demo.yml`
  (Pages source: GitHub Actions). It is the real web app run against `demo/shim.js` (a stand-in
  server) with pretend cards (`demo/content.py`, written from scratch: never cards from the owner's
  collection or `test_decks/`) and a synthetic review history. Voice commands work in it (Vosk in
  the browser; the build downloads the pinned recogniser and models into `demo/cache`).
- Its speech is made ahead of time with the voices chosen on the settings page of the running stack
  (local ones only), and kept in `demo/audio`. Rebuild: `python demo/build.py` (`audio` needs
  the stack running from `deploy/voices.yaml` or `local.yaml`; `site` alone needs only a network the first time). Re-run `audio` after
  changing `demo/content.py`; the Action rebuilds the page when `app/web` changes.
- The demo must never take a password or send anything anywhere: AnkiWeb sign-in is switched off in it.
