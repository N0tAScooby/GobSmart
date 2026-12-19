<h1 align="center"><img src="docs/logo.svg" alt="GobSmart" height="90"><br><img src="docs/slogan.svg" alt="Use your Loaf Mate" height="34"></h1>

<p align="center">English · <a href="README.de.md">Deutsch</a></p>

<p align="center">Cookbooks: <a href="docs/cookbook/fully-local.md">Fully local</a> · <a href="docs/cookbook/local-voices.md">Local voices</a> · <a href="docs/cookbook/small-server.md">Small server</a> · <a href="docs/cookbook/hosted.md">Hosted models</a></p>

**Review your Anki cards entirely by voice, on hardware you own.**

Cards are read to you, you answer in your head, say "Command show", and rate by voice. Reviews sync back to your Anki account. Fold
the laundry, cook, go for a walk.

> [!WARNING]
> **Use this responsibly.** Listening to cards, recalling answers and speaking
> commands takes attention. Use GobSmart only in situations where being
> distracted by it is acceptable: where a lapse in attention cannot hurt you or
> anyone else. If something needs your attention, say "Command pause", or
> switch it off. You are responsible for when and where you use it,
> and the software comes without any warranty.

**Contents**

- [The app](#the-app)
- [Choose your setup](#choose-your-setup)
- [Local first](#local-first)
- [Quick start](#quick-start)
- [Voice commands](#voice-commands)
- [Features](#features)
- [Sync](#sync)
- [Configuration](#configuration)
- [When something fails](#when-something-fails)
- [How it is locked down](#how-it-is-locked-down)
- [Adding a language](#adding-a-language)
- [Status](#status)
- [License](#license)

## The app

Made for reading from across the room, and for not having to touch it. Swipe
between three screens, or use the arrows and keys on a desktop.

| Start | Decks | Progress |
|---|---|---|
| <img src="docs/start.png" width="260" alt="Start screen with daily goal, streak and review heatmap"> | <img src="docs/decks.png" width="260" alt="Nested decks with new, learning and due counts"> | <img src="docs/progress.png" width="260" alt="A year of reviews as a heatmap, totals, level and achievements"> |
| Daily goal, streak, half a year of reviews, and what to say to begin. | Decks nest as deep as yours do, with Anki's three counts. | A year at a time, totals, levels and achievements. |

| Question | Answer | Settings |
|---|---|---|
| <img src="docs/question.png" width="260" alt="A question in large type above the show answer button"> | <img src="docs/answer.png" width="260" alt="The answer above four big rating buttons"> | <img src="docs/settings.png" width="260" alt="Settings for language, sync, card language and audio"> |
| Large type, and the deck you are in. | What was understood at the top, four big rating buttons at the bottom. | Sync, languages, prepared audio and a model for each task. |

The screenshots show made-up decks.

**[Try the demo](https://n0tascooby.github.io/GobSmart/demo/)**: a pretend GobSmart with Spanish words and
Cockney rhyming slang. Tap through it, or allow the microphone and say "Command random": voice
commands run in your browser, as in the real app. The voices are recorded in advance, the cards are
made up and nothing is saved. Built by `python demo/build.py` and published by
`.github/workflows/demo.yml` (see `demo/`).

## Choose your setup

Each file in `deploy/` is a complete Compose file: copy the one that fits as `compose.yaml`.

| You have | Copy | Runs besides the app | Cookbook |
|---|---|---|---|
| A strong machine, everything local | [`deploy/local.yaml`](deploy/local.yaml) | Pocket TTS, Piper, Ollama | [Fully local](docs/cookbook/fully-local.md) |
| A few GB of free memory, natural local voices | [`deploy/voices.yaml`](deploy/voices.yaml) | Pocket TTS, Piper | [Local voices](docs/cookbook/local-voices.md) |
| A modest machine; Piper voices on it (Spanish by default, German and English on ⚙️) | [`deploy/piper.yaml`](deploy/piper.yaml) | Piper | [Local voices](docs/cookbook/local-voices.md) |
| A 2 GB server, and a strong machine elsewhere | `hosted.yaml` on the server | nothing on the server | [Small server](docs/cookbook/small-server.md) |
| Any machine or a small server, and a provider API key | [`deploy/hosted.yaml`](deploy/hosted.yaml) | nothing | [Hosted models](docs/cookbook/hosted.md) |

## Local first

Every AI part can run on your own machine. No API key, no subscription, no
token costs.

| What | Runs on your machine with | Optional hosted alternative |
|---|---|---|
| Understanding your commands | Vosk, **inside your browser** (always local) | none: your voice is never uploaded |
| Reading cards aloud | Kyutai Pocket TTS or Piper, many voices | any OpenAI-compatible speech API |
| Turning `z.B.`, `->`, units and formulas into speakable text | Ollama | any OpenAI-compatible chat API |
| "Explain more" | Ollama | the same |
| Your collection | Anki's official library in a headless container | AnkiWeb or your own sync server |

In fully local mode with `EXPLAIN_LOCAL=true`, the only traffic is syncing with
your Anki server, plus downloading the models when you first build and start.
The settings page lets you choose per language and per task, with a sample
button next to each voice.

## Quick start

You need Docker. Nothing else gets installed on your system.

```sh
git clone https://github.com/N0tAScooby/GobSmart.git gobsmart && cd gobsmart
cp .env.example .env
cp deploy/local.yaml compose.yaml             # everything stays with you; smaller machine: voices, piper, hosted (above)
docker compose pull && docker compose up -d --no-build   # prebuilt images from GitHub
# or build them yourself: docker compose up -d --build
docker compose exec app cat /data/app_token   # your key for signing in
```

Open <http://localhost:8490>, sign in with that key, open ⚙️, sign in to AnkiWeb
and press **Download from AnkiWeb**. Pick a deck and start talking. The
[cookbooks](#choose-your-setup) give each setup step by step.

**Just trying it out?** Before signing in to anything, load seven demo cards with
`docker compose run --rm app python -m gobsmart.cli demo`.

## Voice commands

Every voice command starts with "Command", for example "Command show". Feel free
to say your answer out loud: without "Command" in front, nothing happens. A command
also interrupts the app while it reads a card (its own short messages and the help
are not interrupted). A spoken rating is said back: "Pressing good!"

| Does | Say "Command …" |
|---|---|
| Show the answer | show |
| Rate | again · hard · good · easy |
| Hear it again, hear the example | repeat · example |
| A new explanation, every time you ask | explain more |
| Undo (again for the card before), skip this card for today | undo · skip |
| Flag a card that sounds wrong (again: remove) | flag |
| Pause, continue, end | pause · continue · stop |
| Dark screen on, off (or tap) | dark · light |
| Start a random session from the deck list | random |
| The same, finishing one deck before the next | by deck |
| Have the commands read to you | help |

The screen shows what was understood.

Shortcuts, as in desktop Anki:

| Key | Does |
|---|---|
| `←` · `→` | Previous · next page (also the arrows at the sides) |
| `D` · `T` | Deck list · statistics |
| `S` | Study the last deck |
| `Y` · `O` | Sync · settings |
| `Esc` | Back |
| space / Enter | Show the answer, then "good" |
| `1` – `4` | Again, hard, good, easy |
| `R` · `E` | Repeat · explain more |
| `Z` or Ctrl+Z | Undo |
| `@` | Skip the card for today (GobSmart only, nothing changes in Anki) |

## Features

- **Three screens, swiped:** start (streak, daily goal of 50, review heatmap),
  decks (deeply nested decks open level by level; random review from any
  branch), and progress (a year at a time, totals, levels, badges).
- **Made for listening:** says the deck name when it changes, plays your cards'
  own recordings, and reads only the words in language decks.
- **Formulas** are shown typeset (LaTeX via KaTeX) and read aloud as words.
- **Voice reviews skip what you cannot answer by ear:** image occlusion and
  picture questions stay due. **Cards to look at** reviews exactly those on
  screen, with their pictures and masks, separately from the voice review.
- **Pictures** of the other cards are shown along with the reading. Embedded
  videos and pictures from the web are links: nothing is loaded from outside
  until you tap.
- **Prepare audio ahead:** from the settings page, with a progress bar, or daily
  with `PREGEN_AT`. Hosted costs are shown before anything starts.
- **Nothing is paid or computed twice:** audio and rewrites are kept per voice
  and model, so switching back is instant. Local audio is stored as compact MP3.
- **Dark screen** to save power, and random review across all decks.
- **Installable** from the browser as a web app. German and English.
- **Bad internet:** a button on the start screen saves the next 7 days' audio on the device (needs
  HTTPS). Cards and ratings still need a connection.

## Sync

The `anki` container alone opens your collection and syncs it with Anki's own
sync code. Your password is passed on once; only the sync key is stored.

- The first **Download from AnkiWeb** replaces whatever collection is there.
  Nothing is synced before it.
- After that it syncs when you start or leave a session and after a few idle
  minutes, with a backup before each sync.
- It never does a full upload. If Anki requires one, do it from Anki on your
  computer.

`SYNC_ENDPOINT` points at your own sync server; `SYNC_MEDIA=false` leaves images
and recordings out. This is an independent project, not affiliated with Anki or
AnkiWeb: check AnkiWeb's terms before connecting your account.

## Configuration

Everything is in `.env`; `.env.example` explains each line. After editing it,
run `docker compose up -d` again (with `--build` after changing code).

- **Voices and models:** `TTS_*`, `LLM_*`, `EXPLAIN_*`. `TTS_<LANG>_BASE_URL`
  gives one language its own endpoint.
- **Upgrading from the single `compose.yaml` with `COMPOSE_PROFILES`:** the file is gone from the repository;
  copy the one from `deploy/` that matches what you ran (`local,ollama` → `local.yaml`, `local` → `voices.yaml`,
  nothing → `piper.yaml` if a language used the bundled Piper, else `hosted.yaml`) and drop the line from `.env`.
- **Changing what runs:** copy another file from `deploy/` over `compose.yaml`, then
  `docker compose up -d --remove-orphans`. Your data stays.
- **Which fields are read:** any note type works, following its card template. To
  adjust (other language per field, recordings, example sentences), write your own
  rules to `/data/cards.toml`; `app/cards.toml` shows the format.
- **Card language** is detected per deck and field from a sample of the cards; where a deck mixes
  languages, each card goes by its own text. ⚙️ corrects a deck, and sets the language used when detection is unsure.
- **Command line:** `docker compose exec app python -m gobsmart.cli pregen --dry-run`
- **Moving generated audio to another installation:** ⚙️ → "Move audio", or `export-audio` / `import-audio`
  on the command line. See the [small server cookbook](docs/cookbook/small-server.md#3-move-the-audio).

Never run `docker compose down -v`: it deletes your collection, backups and audio.

## When something fails

`docker compose logs -f app anki` shows what happened and why: model errors with
the provider's message, speech, sync and ratings. Card text, speech and keys are
not logged. `LOG_LEVEL=DEBUG` in `.env` adds why cards are left out.

## How it is locked down

Only the web server is published, on `127.0.0.1` unless you change it. Services
talk over separate internal networks: the speech and language model containers
have no internet access, and only the app (hosted models) and Anki (sync) can
reach out. Containers run read-only with all capabilities dropped; all but the
Ollama ones run without root. The Anki container gets no API keys.

Upgrading an installation from before this: hand the web server its files once, with
`docker compose run --rm --no-deps --user root --cap-add CHOWN --cap-add DAC_READ_SEARCH --entrypoint chown web -R 1000:1000 /data /config`.

## Adding a language

**For cards** (read aloud, also inside cards of another language):

1. Add an entry to `app/gobsmart/languages.py`: its name, a sample sentence and,
   so numbers and signs are spoken, what the signs are called.
2. Hosted speech works right away; set `TTS_VOICE_<CODE>` if it needs its own voice.
3. Optional local voices: list them in `app/gobsmart/routing.py` and add them to
   `piper/Dockerfile` or `pocket/`.
4. Point decks or fields at it in `app/cards.toml`.

**For the interface** (screen, spoken messages, voice commands) there is more to
translate: `app/web/i18n.js`, the command words in `app/web/voice.js`, a Vosk
model in the `Dockerfile`, `PHRASES` and `MESSAGES` in `app/gobsmart/main.py`,
and the language menu in `app/web/index.html`.

## Status

A personal project, in real use. Voice commands, a public server and a phone are
tested, sync against Anki's own sync server. A browser only allows the
microphone on `localhost` or over HTTPS.

Pull requests are greatly appreciated, especially fixes for bugs that show up
with other people's decks, and supporting more languages.

```sh
docker compose --project-directory . -f deploy/test.yaml run --rm --build test
```

## License

Copyright © 2026 N0tAScooby. To contribute, see [CONTRIBUTING.md](CONTRIBUTING.md).

[AGPL-3.0-or-later](LICENSE). Built on the `anki` library by Ankitects (AGPL),
[Vosk](https://alphacephei.com/vosk/) (Apache-2.0),
[Kyutai Pocket TTS](https://huggingface.co/kyutai/pocket-tts) (code MIT, model
CC BY 4.0), [Piper](https://github.com/OHF-voice/piper1-gpl) (GPL-3.0, each voice
under its own license), Ollama and [KaTeX](https://katex.org) (MIT). Models are downloaded at build or first start,
not shipped in this repository; the demo ships a few hundred short clips made with Pocket TTS (CC BY 4.0). Icons are from [Lucide](https://lucide.dev) (ISC); the logo
lettering and the streak use [Lilita One](https://fonts.google.com/specimen/Lilita+One)
(SIL Open Font License, `app/web/fonts/OFL.txt`).

What the published container images contain and on which terms: [LICENSING.md](LICENSING.md).
