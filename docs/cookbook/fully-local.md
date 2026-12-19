<p align="center">English · <a href="fully-local.de.md">Deutsch</a></p>

[← README](../../README.md) · Cookbooks: **Fully local** · [Local voices](local-voices.md) · [Small server](small-server.md) · [Hosted models](hosted.md)

# Cookbook: fully local

**On this page**

- [Who it is for](#who-it-is-for)
- [Steps](#steps)
- [What it costs](#what-it-costs)
- [Going back](#going-back)

## Who it is for

A strong machine (the measurements below are from an 8-core laptop) where every AI part runs on the
machine: voices (Pocket TTS and Piper) and the language model (Ollama). No key, no subscription. The
only traffic is syncing with your Anki server and downloading the models once.
Deployment file: [`deploy/local.yaml`](../../deploy/local.yaml).

## Steps

```sh
git clone <this repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/local.yaml compose.yaml
```

In `.env` set `EXPLAIN_LOCAL=true` to write explanations locally too (otherwise they use a hosted model
if you set a key). `LOCAL_LLM_MODEL` picks the Ollama model (default `qwen3.5:4b`).

```sh
docker compose up -d --build            # first time: several GB of downloads
docker compose exec app cat /data/app_token
```

Open <http://localhost:8490>, sign in, ⚙️, AnkiWeb, **Download from AnkiWeb**.

## What it costs

Free in money, not in hardware. Measured on an 8-core laptop:

- **Disk and memory:** several GB of images and models; the language model needs more memory while it works.
- **Speech:** Pocket TTS makes about 1–2 seconds of audio per second; Piper is faster. Generate ahead of
  time and reviews start at once.
- **Rewriting:** 40–50 seconds per card with the default `qwen3.5:4b`, and small models make mistakes.
  Rewrites that lose a number are thrown away, but check anything where wording matters, or switch
  rewriting off.
- Plug a laptop in before long generation runs.

The machine is measured (see [Local voices](local-voices.md#if-the-machine-is-judged-wrongly)), so a weaker
one still works, more slowly. A server with 2 GB of memory cannot run the language model: see
[Small server](small-server.md).

## Going back

To change what runs, copy another file over `compose.yaml` and run `docker compose up -d --remove-orphans`.
Your collection, backups and audio are kept. Never run `docker compose down -v`: it deletes them.

