<p align="center"><a href="hosted.md">English</a> · Deutsch</p>

[← README](../../README.de.md) · Kochbücher: **Gehostete Modelle** · [Lokale Stimmen](local-voices.de.md) · [Ganz lokal](fully-local.de.md) · [Kleiner Server](small-server.de.md)

# Kochbuch: nur gehostete Modelle

**Auf dieser Seite**

- [Für wen](#für-wen)
- [Schritte](#schritte)
- [Ein Server im Internet](#ein-server-im-internet)
- [Was es kostet und was gesendet wird](#was-es-kostet-und-was-gesendet-wird)

## Für wen

Jeder Rechner, auch ein kleiner Server (2 Kerne, 2 GB). Sprache und Sprachmodelle kommen von einem Anbieter
mit OpenAI-kompatibler API, hier läuft also nichts Schweres: nur die App, der Anki-Container und der
Webserver. Aufbau-Datei: [`deploy/hosted.yaml`](../../deploy/hosted.yaml).

## Schritte

Du brauchst Docker.

```sh
git clone <dieses Repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/hosted.yaml compose.yaml
```

Trage in `.env` einen Schlüssel bei `TTS_API_KEY` ein (die Voreinstellung nutzt OpenRouter). Das Umschreiben
für die Sprachausgabe nutzt `LLM_*`; derselbe Schlüssel genügt beim selben Anbieter, oder setze
`REWRITE=false`. Dann:

```sh
docker compose up -d --build
docker compose exec app cat /data/app_token   # dein Schlüssel zum Anmelden
```

Öffne <http://localhost:8490>, melde dich mit dem Schlüssel an, öffne ⚙️, melde dich bei AnkiWeb an und
drücke **Von AnkiWeb laden**. Vorher kannst du sieben Demo-Karten laden:
`docker compose run --rm app python -m gobsmart.cli demo`.

## Ein Server im Internet

Browser erlauben das Mikrofon nur auf `localhost` oder über HTTPS. Setze in `.env` `DOMAIN=dein.host.name`,
`HTTP_BIND=0.0.0.0:80` und `HTTPS_BIND=0.0.0.0:443`: der Webserver holt sich dann ein Zertifikat für den
Namen. Veröffentlicht wird nur der Webserver; alles andere bleibt in internen Netzen.

## Was es kostet und was gesendet wird

Der Kartentext geht an deinen Anbieter, und das kostet Geld. ⚙️ → *Audio vorbereiten* zeigt die Kosten, bevor
etwas startet, und `PREGEN_MAX_CHARS` deckelt einen Lauf. Audio und Umschreibungen bleiben je Stimme und
Modell erhalten, nichts wird doppelt bezahlt. Lokale Stimmen erscheinen auf der Einstellungsseite als
nicht verfügbar: diese Datei startet sie nicht.

Lieber Stimmen auf dem eigenen Rechner? Siehe [Lokale Stimmen](local-voices.de.md). Ein kleiner Server, der
auf einem starken Rechner erzeugtes Audio abspielt? Siehe [Kleiner Server](small-server.de.md).

