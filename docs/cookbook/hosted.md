<p align="center">English · <a href="hosted.de.md">Deutsch</a></p>

[← README](../../README.md) · Cookbooks: **Hosted models** · [Local voices](local-voices.md) · [Fully local](fully-local.md) · [Small server](small-server.md)

# Cookbook: hosted models only

**On this page**

- [Who it is for](#who-it-is-for)
- [Steps](#steps)
- [A server on the internet](#a-server-on-the-internet)
- [What it costs and what it sends](#what-it-costs-and-what-it-sends)

## Who it is for

Any machine, including a small server (2 cores, 2 GB). Speech and language models come from a
provider with an OpenAI-compatible API, so nothing heavy runs here: just the app, the Anki container
and the web server. Deployment file: [`deploy/hosted.yaml`](../../deploy/hosted.yaml).

## Steps

You need Docker.

```sh
git clone <this repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/hosted.yaml compose.yaml
```

In `.env` put a key in `TTS_API_KEY` (the defaults use OpenRouter). Rewriting card text for speaking
uses `LLM_*`; the same key works if it is the same provider, or set `REWRITE=false`. Then:

```sh
docker compose up -d --build
docker compose exec app cat /data/app_token   # your key for signing in
```

Open <http://localhost:8490>, sign in with that key, open ⚙️, sign in to AnkiWeb and press
**Download from AnkiWeb**. Before that you can load seven demo cards with
`docker compose run --rm app python -m gobsmart.cli demo`.

## A server on the internet

Browsers only allow the microphone on `localhost` or over HTTPS. In `.env` set `DOMAIN=your.host.name`,
`HTTP_BIND=0.0.0.0:80` and `HTTPS_BIND=0.0.0.0:443`: the web server then gets a certificate for the name.
Only the web server is published; everything else stays on internal networks.

## What it costs and what it sends

Card text goes to your provider, and that costs money. ⚙️ → *Prepare audio* shows the cost before
anything starts, and `PREGEN_MAX_CHARS` caps a run. Audio and rewrites are kept per voice and model, so
nothing is paid twice. Local voices show as unavailable on the settings page: this file does not run them.

Want voices on your own machine instead? See [Local voices](local-voices.md). Want a small server that
plays audio made on a strong machine? See [Small server](small-server.md).

