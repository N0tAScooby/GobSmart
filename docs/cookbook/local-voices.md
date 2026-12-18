<p align="center">English · <a href="local-voices.de.md">Deutsch</a></p>

[← README](../../README.md) · Cookbooks: [Hosted models](hosted.md) · **Local voices** · [Fully local](fully-local.md) · [Small server](small-server.md)

# Cookbook: local voices

**On this page**

- [Pick a file](#pick-a-file)
- [Steps](#steps)
- [What it needs](#what-it-needs)
- [If the machine is judged wrongly](#if-the-machine-is-judged-wrongly)
- [Rewriting and explaining](#rewriting-and-explaining)

## Pick a file

| File | Runs | Good for |
|---|---|---|
| [`deploy/piper.yaml`](../../deploy/piper.yaml) | Piper | Light: many voices in German, English and Spanish, fast |
| [`deploy/voices.yaml`](../../deploy/voices.yaml) | Pocket TTS and Piper | The most natural voices; needs a few GB of memory |

Rewriting and explaining stay hosted in both. For those too, see [Fully local](fully-local.md).

## Steps

```sh
git clone <this repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/voices.yaml compose.yaml      # or deploy/piper.yaml
docker compose up -d --build            # first time: several GB of downloads
docker compose exec app cat /data/app_token
```

Open <http://localhost:8490>, sign in, open ⚙️, sign in to AnkiWeb, **Download from AnkiWeb**. On the
settings page pick a voice per language (with a sample button): with `voices.yaml` the defaults are local; with
`piper.yaml` only Spanish is (as `.env.example` sets it), so pick Piper for German and English there. Several voices
per language have country variants.

## What it needs

- **Piper:** about 2 GB of disk for the image with all voices; it used about 30 MB of memory idle in the
  development stack, and each voice it loads adds to that (not measured).
- **Pocket TTS:** about 0.45 GB of memory per copy plus 0.5 GB for each language kept loaded, and about
  real-time speed on 2 cores once loaded. The image is about 3 GB.
- Generate ahead of time (⚙️ → *Prepare audio*, or `PREGEN_AT` for a daily run) and reviews start at once.

## If the machine is judged wrongly

Pocket TTS looks at the cores and memory it really has (a container limit counts, not the host) and picks
how many copies run and how many languages each keeps in memory. With little memory it keeps one language
and unloads it when another is asked for. ⚙️ → *This machine* shows what it found and lets you override it
without a restart; `LOCAL_SPEECH_WORKERS` and `LOCAL_SPEECH_MODELS` in `.env` do the same.

## Rewriting and explaining

The language model turns `z.B.`, `->`, units and formulas into speakable text and writes explanations.
With these files it is hosted: put the key in `LLM_*` and `EXPLAIN_*` (card text is sent there), or set
`REWRITE=false` and skip it.

