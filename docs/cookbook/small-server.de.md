<p align="center"><a href="small-server.md">English</a> · Deutsch</p>

[← README](../../README.de.md) · Kochbücher: [Gehostete Modelle](hosted.de.md) · [Lokale Stimmen](local-voices.de.md) · [Ganz lokal](fully-local.de.md) · **Kleiner Server**

# Kochbuch: kleiner Server

**Auf dieser Seite**

- [Die Idee](#die-idee)
- [Was zusammenpassen muss](#was-zusammenpassen-muss)
- [1. Der starke Rechner](#1-der-starke-rechner)
- [2. Der kleine Server](#2-der-kleine-server)
- [3. Das Audio übertragen](#3-das-audio-übertragen)
- [Jeden Tag](#jeden-tag)
- [Was nicht geht](#was-nicht-geht)

## Die Idee

Ein Server mit 2 Kernen und 2 GB kann die Stimmen kaum betreiben und das Sprachmodell gar nicht. Also das
Audio einmal auf einem starken Rechner erzeugen und den Server es nur abspielen lassen. Der Server startet
[`deploy/hosted.yaml`](../../deploy/hosted.yaml): die App, den Anki-Container und den Webserver, ohne Modelle.

## Was zusammenpassen muss

Der Name einer Audiodatei ist ein Fingerabdruck von Stimme, Modell und genau dem (umgeschriebenen) Text. Auf
dem Server wird sie nur gefunden, wenn all das gleich ist. Darum enthält das Archiv auch die Umschreibungen,
und darum brauchen beide Installationen **dieselbe Sammlung** (von AnkiWeb synchronisiert) und **dieselben
Modellnamen** (`LOCAL_LLM_MODEL`, oder `LLM_MODEL`, wenn das Umschreiben gehostet ist). Schlüssel sind nie im
Archiv.

## 1. Der starke Rechner

Folge [Ganz lokal](fully-local.de.md) oder [Lokale Stimmen](local-voices.de.md), dann:

1. Synchronisiere die Sammlung (beim ersten Mal ⚙️ → *Von AnkiWeb laden*).
2. Wähle die Stimmen (⚙️, pro Sprache).
3. ⚙️ → *Audio vorbereiten*: *Fällig heute und in 2 Tagen*, *Fällig in den nächsten 7 Tagen* oder *Ganze
   Sammlung*. Erst die ganze Textarbeit, dann Sprache für Sprache. Oder setze `PREGEN_AT=03:00` für einen
   täglichen Lauf.

## 2. Der kleine Server

```sh
git clone <dieses Repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/hosted.yaml compose.yaml
```

In `.env`: setze `DOMAIN`, `HTTP_BIND=0.0.0.0:80` und `HTTPS_BIND=0.0.0.0:443` (Handys brauchen HTTPS für das
Mikrofon), dieselben Modellnamen wie auf dem starken Rechner, und lass die Schlüssel leer, wenn nichts von
einem Anbieter erzeugt werden soll. Dann `docker compose up -d --build`, den Schlüssel mit
`docker compose exec app cat /data/app_token` lesen, anmelden, ⚙️ → AnkiWeb → **Von AnkiWeb laden**.

Gebaut werden nur die drei kleinen Images: es wird kein Stimmen- oder Sprachmodell geladen (nur die
Spracherkennungs-Modelle für deinen Browser).

## 3. Das Audio übertragen

Im Browser:

1. Auf dem starken Rechner: ⚙️ → *Audio übertragen* → *Alles Audio* (oder *Von den letzten 7 Tagen*) →
   **Herunterladen**. Der Browser hält die Datei beim Empfang im Speicher, nimm bei großen Sammlungen also
   einen kürzeren Zeitraum.
2. Auf dem Server: ⚙️ → *Audio übertragen* → Datei wählen, *Stimmen- und Modellwahl der Datei übernehmen*
   ankreuzen, **Importieren**. Die Stimmen gelten sofort.

Oder auf der Kommandozeile:

```sh
# starker Rechner
docker compose exec -T app python -m gobsmart.cli export-audio --since 7 > audio.tar
scp audio.tar du@server:
# Server
docker compose exec -T app python -m gobsmart.cli import-audio --use-settings < audio.tar
docker compose restart app
```

Vorhandene Dateien bleiben, ungewöhnliche Einträge im Archiv werden abgelehnt.

## Jeden Tag

1. Auf dem starken Rechner synchronisieren, dann *Audio vorbereiten* (oder `PREGEN_AT` erledigt das).
2. Den letzten Tag oder die letzten zwei exportieren (`--since 2`), auf dem Server importieren. Nichts wird
   doppelt erzeugt.
3. Auf dem Server lernen: er synchronisiert deine Wiederholungen selbst mit AnkiWeb.

## Was nicht geht

- **Karten ohne vorbereitetes Audio bleiben auf dem Server stumm:** er kann keine Sprache erzeugen, weil die
  gewählte Stimme nur auf dem starken Rechner läuft. Bereite weit genug im Voraus vor. (Mit einem
  Anbieter-Schlüssel in `.env` und der Stimme auf *gehostet* erzeugt der Server sie selbst, und bezahlt.)
- **Karten, die du nach dem Vorbereiten änderst,** haben anderen Text, ihr Audio wird also nicht gefunden.
  Bereite neu vor.
- Der ganze Stack auf einer 2-GB-Maschine ist ungetestet; die Teile sind klein, und der Webserver ist auf
  512 MB begrenzt.

