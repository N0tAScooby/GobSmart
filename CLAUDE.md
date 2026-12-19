# GobSmart: standing decisions from the owner

Read this before planning or writing anything. When the owner states or corrects
a requirement, add it here in the same turn.

- **Privacy and local first**: wherever setups or options are listed, the most local comes first and
  hosted last (cookbooks, README table, quick start).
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
- **Flag** („Befehl markieren“ / "Command flag") notes a card that sounds or is wrong. GobSmart's own
  mark, not an Anki flag; listed under the decks with the card's id to find it in Anki.
- **Undo** steps back through ratings and skips, newest first, also after a sync and after a new
  session, so a wrongly rated card can be corrected (the list is lost when the stack restarts). The sync 3 minutes after reviewing stays;
  an undo after it is synced again.
- A card with no audio says so in a clip shipped with the app (`app/web/sounds`), never silence.
- A spoken command interrupts the app while it reads a card (prefix required then, and high
  recogniser confidence, so its own voice is not taken for a command). Its short messages and the
  help are not listened to.
- The microphone keeps echo cancellation, noise suppression and gain control: it works in a loud
  kitchen. On Android that means call volume; the owner accepts that (media volume needs all three off).
- A spoken rating is confirmed aloud („Drücke gut!“ / "Pressing good!"), so a misheard one is noticed.
- Two random modes: truly mixed ("Command random" / „Befehl zufällig“) and deck by deck, which
  finishes a deck before the next ("Command by deck" / „Befehl nach Stapel“): fewer context switches.
- Deck names are read in their own language (`deckname.py`: the rewrite model is asked once for all
  names; without it clear signs decide, else the interface language).
- The "no audio" notice and the rating confirmations are pre-generated clips in `app/web/sounds`.
- Shipped clips use the owner's voices: Pocket TTS Jürgen (German) and Anna (English).
- **Skip is for today only**, never for good: the card is back after Anki's rollover hour. It is
  GobSmart's own mark, not Anki's suspend (nothing in Anki changes), and audio is still made for it.
- Every card in the owner's decks and in `test_decks/` should be reviewable, with its media and
  card type. Cards that can be done by ear and cards that need looking stay strictly separate:
  the voice review leaves the latter out (pictures, occlusion); "Cards to look at" reviews only
  those, on screen and unread. It is an extra: the voice review stays the main purpose.
- Cards reviewed by voice show their pictures too.
- Nothing from the web is loaded by itself when a card is shown (embeds and remote pictures are
  links). Card HTML is never put into the page.
- Language decks: read words, not example sentences.
- Say the deck title when it changes between cards.
- Every "erklär mir mehr" writes a new explanation; earlier ones are kept.
- A settings page chooses hosted or local per task and language, with audio
  samples. Several local voices per language, with country variants, in
  dropdowns. Defaults: Spanish local Piper, German fish-audio/drama-3.
- Pre-generation keeps a version per setting and skips what already exists.
- The question before generating lists rewriting and speech as separate rows with an actual cost
  estimate in the accent colour (prices from the provider's `/models`; "Price not listed" if it has
  none). It must appear fast: it is estimated from a sample of the cards.
- Small machines: local speech detects the memory and cores it really has (cgroup limit, not the
  host) and loads only as many language models as fit, one at a time on a tight machine; the owner
  can override it (`LOCAL_SPEECH_WORKERS`/`LOCAL_SPEECH_MODELS`, settings page "This machine").
  Pre-generation: text work first, then speech grouped by language; one copy yields to a live review.
- A server that cannot make audio itself shows a small banner on the start screen when the next
  cards have none, pointing to the upload.
- Two separate voice settings: what to *generate* with (voice per language and rewrite model, part of
  the "Generate audio" panel, only voices that run here) and the *preferred order in reviews* (three
  slots per language, "During review"; uploaded audio of voices that do not run here may be ranked).
  The generation panel states the preferred order. Reviews play the first preferred voice that has
  the clip or can make it; any prepared voice beats silence; the paid voice never generates in a
  review unless preferred.
- A clip that exists only in another voice is always used as fallback. "During review" has a switch
  to allow (default) or disallow making missing audio on the fly; only when allowed may a preferred
  voice be made instead of playing an existing one. Disallowed also means no rewriting during reviews
  (only stored rewrites; a formula card without one is skipped). Preparing audio and samples are not
  affected.
- Generated audio can be moved between installations from the settings page ("Move audio") and by
  `export-audio` / `import-audio`, with the rewrites and card rules (`/data/cards.toml`)
  it depends on (other rules already on the target are replaced only when its choices are taken over); never keys. Caddy's request-body
  limits nest: the 8 GB one is set only on `/api/transfer/import`, so the 1 MB default must stay
  per route, not site-wide. The demo hides the panel and refuses XHR to /api/.
- Local language model runs in Ollama (keep it unless something is clearly better).
- **Name and brand: GobSmart**, slogan "Use your loaf, mate." Lettering: G, a mouth as the O, b,
  then "Smart" on a tilted white card (Lilita One, outlined in `app/web/logo.svg`). Icon: the
  blue rating ring around the mouth (`app/web/icon.svg`). Blues only, no rainbow lettering.
- Push to GitHub only when asked.
- Voice commands, running on a public server and use on a phone are tested
- `.github/workflows/images.yml` publishes app, web, piper and pocket images on ghcr.io
  (`deploy/*.yaml` name them). Only voices that may be redistributed and used commercially, the base
  voice they were fine-tuned from included: see `LICENSING.md` before adding one.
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
- A deck may mix languages: each card is then read in its own language, never the deck majority's.
- Explanations may think and have a larger token budget than rewriting.
- Good logging: failures must show their reason (never card text, speech, keys).
- Containers stay hardened and networks segmented: only the web server is exposed.
- Several requests at once: put them in TODO.md and work through them in order.
- Planning notes (TODO.md and the like) stay local: never commit them. Only CLAUDE.md is published.
- Published commits, tags and files name the owner only by the GitHub handle N0tAScooby, never
  by real name. The repository is `N0tAScooby/GobSmart`.
- **Never use the owner's specific deck information** (distinctive deck names, the deck tree, note
  types, card content) in anything in the repository: code, comments, word lists, tests, docs, the
  demo, commit messages or this file. Generic names any student might have ("Mathe 1") are fine.
  Reading the collection to find a bug is fine; nothing distinctive read from it gets published.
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
- While reviewing, the browser fetches the next two cards' audio in the background (only clips that
  already exist: fetching ahead never generates or pays for anything).
- For bad internet the start screen has a small button that saves the next 7 days' audio on the
  device; it comes back a day later. Manual, not automatic: Wi-Fi cannot be detected reliably.
  Full offline review is not built.
- Formulas, symbols, units and deck names must be read correctly; compare
  approaches by ear before changing how hard cards are spoken.
- Picked by ear: variables as "Beh Kah", numbers written out by code, deck names as
  "Stapel: Mathe eins.", abbreviations like AV expanded by the rewrite.
- LaTeX formulas are displayed typeset in the app, not as source.
- Words of another language inside a card are read by that language's voice.
- The rewrite fixes obvious typos in what is spoken (never facts, never the card itself).
- Latin medical terms: the rewrite respells them for the card's language. Picked by ear with Jürgen and
  Anna: "Weena Portä", "Jejuhnum", "Du-odehnum" / "Veena portee", "Jejoonum", "Doo-oh-deenum".
- "Befehl zufällig" on the deck list starts a session.
- On the start screen a dialog (once per visit) loads the Vosk model and asks for the microphone
  from one tap, so the first session already listens; "Not now" skips it.
- The phone's back key or swipe steps back inside the app (review, settings and lists to the deck
  screens, a drilled deck to all decks, the other swipe screens to the start) and leaves the app
  only from the start screen.
- A reload returns to the same screen (swipe page, drilled deck, settings, or the review, paused
  until a tap) and does not ask to set up voice again once that was done.
- Anyone must be able to load their own cards and have them work without editing
  files. One user per installation.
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
