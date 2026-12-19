<h1 align="center"><img src="docs/logo.svg" alt="GobSmart" height="90"><br><img src="docs/slogan.svg" alt="Use your Loaf Mate" height="34"></h1>

<p align="center"><a href="README.md">English</a> · Deutsch</p>

<p align="center">Kochbücher: <a href="docs/cookbook/fully-local.de.md">Ganz lokal</a> · <a href="docs/cookbook/local-voices.de.md">Lokale Stimmen</a> · <a href="docs/cookbook/small-server.de.md">Kleiner Server</a> · <a href="docs/cookbook/hosted.de.md">Gehostete Modelle</a></p>

**Anki-Karten komplett per Sprache wiederholen, auf Hardware, die dir gehört.**

Die Karten werden vorgelesen, du antwortest im Kopf, sagst „Befehl aufdecken“
und bewertest per Stimme. Die Wiederholungen landen
wieder in deinem Anki-Konto. Wäsche falten, kochen, spazieren gehen.

> [!WARNING]
> **Nutze es verantwortungsvoll.** Karten zuzuhören, Antworten zu überlegen und
> Befehle zu sprechen kostet Aufmerksamkeit. Nutze GobSmart nur in Situationen,
> in denen es in Ordnung ist, davon abgelenkt zu sein: wo ein Moment
> Unaufmerksamkeit weder dir noch anderen schaden kann. Wenn etwas deine
> Aufmerksamkeit braucht, sag „Befehl pause“ oder schalte
> es aus. Du bist selbst dafür verantwortlich, wann und wo du es benutzt. Die
> Software kommt ohne jede Gewährleistung.

**Inhalt**

- [Die App](#die-app)
- [Deinen Aufbau wählen](#deinen-aufbau-wählen)
- [Lokal zuerst](#lokal-zuerst)
- [Schnellstart](#schnellstart)
- [Sprachbefehle](#sprachbefehle)
- [Funktionen](#funktionen)
- [Sync](#sync)
- [Konfiguration](#konfiguration)
- [Wenn etwas schiefgeht](#wenn-etwas-schiefgeht)
- [So ist es abgesichert](#so-ist-es-abgesichert)
- [Eine Sprache hinzufügen](#eine-sprache-hinzufügen)
- [Stand](#stand)
- [Lizenz](#lizenz)

## Die App

Gemacht zum Lesen aus der Ferne und dafür, nichts anfassen zu müssen. Wische
zwischen drei Bildschirmen, oder nutze am Rechner Pfeile und Tasten.

| Start | Stapel | Fortschritt |
|---|---|---|
| <img src="docs/start.png" width="260" alt="Startseite mit Tagesziel, Streak und Heatmap"> | <img src="docs/decks.png" width="260" alt="Verschachtelte Stapel mit Neu-, Lern- und Fällig-Zahlen"> | <img src="docs/progress.png" width="260" alt="Ein Jahr Wiederholungen als Heatmap, Summen, Level und Erfolge"> |
| Tagesziel, Streak, ein halbes Jahr Wiederholungen und was du zum Start sagst. | Stapel verschachteln sich so tief wie deine, mit Ankis drei Zahlen. | Ein Jahr auf einmal, Summen, Level und Erfolge. |

| Frage | Antwort | Einstellungen |
|---|---|---|
| <img src="docs/question.png" width="260" alt="Eine Frage in großer Schrift über der Schaltfläche zum Aufdecken"> | <img src="docs/answer.png" width="260" alt="Die Antwort über vier großen Bewertungsknöpfen"> | <img src="docs/settings.png" width="260" alt="Einstellungen für Sprache, Sync, Kartensprache und Audio"> |
| Große Schrift und der Stapel, in dem du bist. | Oben, was verstanden wurde, unten vier große Bewertungsknöpfe. | Sync, Sprachen, vorbereitetes Audio und ein Modell für jede Aufgabe. |

Die Screenshots zeigen erfundene Stapel und die englische Oberfläche.

**[Zur Demo](https://n0tascooby.github.io/GobSmart/demo/)**: eine Spiel-Version von GobSmart mit
spanischen Wörtern und Cockney Rhyming Slang (englisch). Durchtippen, oder Mikrofon erlauben und
„Command random“ sagen (englische Befehle; auf Deutsch in den Einstellungen umschalten): Die Sprachbefehle laufen wie in der echten App im Browser. Die
Stimmen sind vorab aufgenommen, die Karten erfunden, nichts wird gespeichert. Gebaut mit
`python demo/build.py`, veröffentlicht von `.github/workflows/demo.yml` (siehe `demo/`).

## Deinen Aufbau wählen

Jede Datei in `deploy/` ist eine vollständige Compose-Datei: kopiere die passende als `compose.yaml`.

| Du hast | Kopiere | Läuft neben der App | Kochbuch |
|---|---|---|---|
| Einen starken Rechner, alles lokal | [`deploy/local.yaml`](deploy/local.yaml) | Pocket TTS, Piper, Ollama | [Ganz lokal](docs/cookbook/fully-local.de.md) |
| Einige GB freien Speicher, natürliche lokale Stimmen | [`deploy/voices.yaml`](deploy/voices.yaml) | Pocket TTS, Piper | [Lokale Stimmen](docs/cookbook/local-voices.de.md) |
| Einen bescheidenen Rechner; Piper-Stimmen darauf (Spanisch voreingestellt, Deutsch und Englisch unter ⚙️) | [`deploy/piper.yaml`](deploy/piper.yaml) | Piper | [Lokale Stimmen](docs/cookbook/local-voices.de.md) |
| Einen 2-GB-Server und anderswo einen starken Rechner | `hosted.yaml` auf dem Server | auf dem Server nichts | [Kleiner Server](docs/cookbook/small-server.de.md) |
| Irgendeinen Rechner oder kleinen Server und einen API-Schlüssel | [`deploy/hosted.yaml`](deploy/hosted.yaml) | nichts | [Gehostete Modelle](docs/cookbook/hosted.de.md) |

## Lokal zuerst

Jeder KI-Teil kann auf deinem eigenen Rechner laufen. Kein API-Schlüssel, kein
Abo, keine Token-Kosten.

| Was | Läuft auf deinem Rechner mit | Optionale gehostete Alternative |
|---|---|---|
| Deine Befehle verstehen | Vosk, **im Browser** (immer lokal) | keine: deine Stimme wird nie hochgeladen |
| Karten vorlesen | Kyutai Pocket TTS oder Piper, viele Stimmen | jede OpenAI-kompatible Sprach-API |
| `z.B.`, `->`, Einheiten und Formeln in sprechbaren Text verwandeln | Ollama | jede OpenAI-kompatible Chat-API |
| „Erklär mir mehr“ | Ollama | dieselbe |
| Deine Sammlung | Ankis offizielle Bibliothek in einem Container ohne Oberfläche | AnkiWeb oder dein eigener Sync-Server |

Im rein lokalen Betrieb mit `EXPLAIN_LOCAL=true` gibt es nur zwei Verbindungen:
den Sync mit deinem Anki-Server und den Download der Modelle beim ersten Bauen
und Starten. Auf der Einstellungsseite wählst du pro Sprache und Aufgabe, mit
einem Hörprobe-Knopf neben jeder Stimme.

## Schnellstart

Du brauchst Docker. Sonst wird nichts auf deinem System installiert.

```sh
git clone https://github.com/N0tAScooby/GobSmart.git gobsmart && cd gobsmart
cp .env.example .env
cp deploy/local.yaml compose.yaml             # alles bleibt bei dir; kleinerer Rechner: voices, piper, hosted (oben)
docker compose pull && docker compose up -d --no-build   # fertige Images von GitHub
# oder selbst bauen: docker compose up -d --build
docker compose exec app cat /data/app_token   # dein Schlüssel zum Anmelden
```

Öffne <http://localhost:8490>, melde dich mit dem Schlüssel an, öffne ⚙️, melde
dich bei AnkiWeb an und drücke **Von AnkiWeb laden**. Wähle einen Stapel und
sprich los. Die [Kochbücher](#deinen-aufbau-wählen) führen durch jeden Aufbau.

**Nur ausprobieren?** Vor jeder Anmeldung kannst du sieben Demo-Karten laden:
`docker compose run --rm app python -m gobsmart.cli demo`.

## Sprachbefehle

Jeder Sprachbefehl beginnt mit „Befehl“, zum Beispiel „Befehl aufdecken“. Deine
Antwort kannst du ruhig laut sagen: Ohne „Befehl“ davor passiert nichts. Ein
Befehl unterbricht die App auch, während sie eine Karte vorliest (ihre eigenen kurzen
Meldungen und die Hilfe nicht). Eine gesprochene Bewertung wird bestätigt: „Drücke gut!“

| Macht | Sag „Befehl …“ |
|---|---|
| Antwort aufdecken | aufdecken |
| Bewerten | nochmal · schwer · gut · leicht |
| Nochmal hören, Beispiel hören | wiederholen · beispiel |
| Eine neue Erklärung, bei jeder Anfrage | erklär mir mehr |
| Rückgängig (nochmal für die Karte davor), Karte für heute überspringen | zurück · überspringen |
| Karte markieren, die falsch klingt (noch einmal: entfernen) | markieren |
| Pause, weiter, beenden | pause · weiter · stopp |
| Dunkler Bildschirm an, aus (oder tippen) | dunkel · hell |
| Zufällige Sitzung aus der Stapelliste | zufällig |
| Dasselbe, aber ein Stapel nach dem anderen | nach Stapel |
| Befehle vorlesen lassen | hilfe |

Der Bildschirm zeigt, was verstanden wurde.

Shortcuts, wie in Anki am Rechner:

| Taste | Macht |
|---|---|
| `←` · `→` | Vorherige · nächste Seite (auch die Pfeile an den Seiten) |
| `D` · `T` | Stapelliste · Statistik |
| `S` | Den letzten Stapel lernen |
| `Y` · `O` | Sync · Einstellungen |
| `Esc` | Zurück |
| Leertaste / Enter | Antwort aufdecken, dann „gut“ |
| `1` – `4` | Nochmal, schwer, gut, leicht |
| `R` · `E` | Wiederholen · mehr erklären |
| `Z` oder Strg+Z | Rückgängig |
| `@` | Karte für heute überspringen (nur in GobSmart, in Anki ändert sich nichts) |

## Funktionen

- **Drei Bildschirme, gewischt:** Start (Streak, Tagesziel von 50,
  Wiederholungs-Heatmap), Stapel (tief verschachtelte Stapel öffnen sich Ebene
  für Ebene; zufällige Wiederholung aus jedem Zweig) und Fortschritt (ein Jahr
  auf einmal, Summen, Level, Erfolge).
- **Zum Zuhören gemacht:** nennt den Stapelnamen, wenn er wechselt, spielt die
  Aufnahmen deiner Karten ab und liest in Sprachstapeln nur die Wörter.
- **Formeln** werden gesetzt angezeigt (LaTeX über KaTeX) und als Wörter vorgelesen.
- **Sprachwiederholungen überspringen, was man nicht nach Gehör beantworten
  kann:** Bildverdeckung und Bildfragen bleiben fällig. **Karten zum Anschauen**
  fragt genau diese am Bildschirm ab, mit Bildern und Abdeckungen, getrennt von
  der Sprachwiederholung.
- **Bilder** der anderen Karten werden beim Vorlesen mit angezeigt. Eingebettete
  Videos und Bilder aus dem Netz sind Links: nichts wird von außen geladen, bevor
  du darauf tippst.
- **Audio vorab erzeugen:** auf der Einstellungsseite mit Fortschrittsbalken oder
  täglich mit `PREGEN_AT`. Kosten bei gehosteten Diensten werden vorher angezeigt.
- **Nichts wird doppelt bezahlt oder berechnet:** Audio und Umschreibungen
  werden pro Stimme und Modell gespeichert, Zurückwechseln geht sofort. Lokales
  Audio wird als kompaktes MP3 abgelegt.
- **Dunkler Bildschirm** spart Strom, dazu zufällige Wiederholung über alle Stapel.
- **Schlechtes Netz:** Ein Knopf auf der Startseite speichert das Audio der nächsten 7 Tage auf dem Gerät
  (braucht HTTPS). Karten und Bewertungen brauchen weiterhin eine Verbindung.
- **Installierbar** aus dem Browser als Web-App. Deutsch und Englisch.

## Sync

Nur der `anki`-Container öffnet deine Sammlung und synchronisiert sie mit Ankis
eigenem Sync-Code. Dein Passwort wird einmal weitergereicht; gespeichert wird
nur der Sync-Schlüssel.

- Das erste **Von AnkiWeb laden** ersetzt die vorhandene Sammlung. Davor wird
  nichts synchronisiert.
- Danach wird beim Start und Verlassen einer Sitzung und nach einigen Minuten
  Ruhe synchronisiert, jeweils mit einem Backup davor.
- Es gibt nie einen vollständigen Upload. Verlangt Anki einen, mach ihn in Anki
  auf deinem Rechner.

`SYNC_ENDPOINT` zeigt auf deinen eigenen Sync-Server; `SYNC_MEDIA=false` lässt
Bilder und Aufnahmen weg. Das ist ein unabhängiges Projekt ohne Verbindung zu
Anki oder AnkiWeb: Lies die Bedingungen von AnkiWeb, bevor du dein Konto
verbindest.

## Konfiguration

Alles steht in `.env`; `.env.example` erklärt jede Zeile. Nach Änderungen
`docker compose up -d` erneut ausführen (mit `--build`, wenn sich Code geändert
hat).

- **Stimmen und Modelle:** `TTS_*`, `LLM_*`, `EXPLAIN_*`. `TTS_<SPRACHE>_BASE_URL`
  gibt einer Sprache einen eigenen Endpunkt.
- **Umstieg von der einen `compose.yaml` mit `COMPOSE_PROFILES`:** die Datei ist nicht mehr im Repository;
  kopiere aus `deploy/` die passende (`local,ollama` → `local.yaml`, `local` → `voices.yaml`, nichts →
  `piper.yaml`, falls eine Sprache das mitgelieferte Piper nutzte, sonst `hosted.yaml`) und lösche die Zeile aus `.env`.
- **Ändern, was läuft:** kopiere eine andere Datei aus `deploy/` über `compose.yaml`, dann
  `docker compose up -d --remove-orphans`. Deine Daten bleiben.
- **Welche Felder gelesen werden:** jeder Notiztyp funktioniert, nach seiner
  Kartenvorlage. Zum Anpassen (andere Sprache je Feld, Aufnahmen, Beispielsätze)
  schreib eigene Regeln nach `/data/cards.toml`; `app/cards.toml` zeigt das Format.
- **Kartensprache** wird pro Stapel und Feld aus einer Stichprobe der Karten
  erkannt; wo ein Stapel Sprachen mischt, zählt der Text der einzelnen Karte. ⚙️ korrigiert
  einen Stapel und legt die Sprache fest, die gilt, wenn die Erkennung unsicher ist.
- **Kommandozeile:** `docker compose exec app python -m gobsmart.cli pregen --dry-run`
- **Erzeugtes Audio auf eine andere Installation bringen:** ⚙️ → „Audio übertragen“, oder `export-audio` /
  `import-audio` auf der Kommandozeile. Siehe das [Kochbuch „Kleiner Server“](docs/cookbook/small-server.de.md#3-das-audio-übertragen).

Führe niemals `docker compose down -v` aus: Es löscht deine Sammlung, Backups
und Audio.

## Wenn etwas schiefgeht

`docker compose logs -f app anki` zeigt, was passiert ist und warum:
Modellfehler mit der Meldung des Anbieters, Sprache, Sync und Bewertungen.
Kartentext, Sprache und Schlüssel werden nicht protokolliert. `LOG_LEVEL=DEBUG`
in `.env` zeigt zusätzlich, warum Karten ausgelassen werden.

## So ist es abgesichert

Nur der Webserver ist veröffentlicht, auf `127.0.0.1`, solange du das nicht
änderst. Die Dienste sprechen über getrennte interne Netze: Die Container für
Sprache und Sprachmodell haben keinen Internetzugang, nur die App (gehostete
Modelle) und Anki (Sync) kommen nach draußen. Container laufen schreibgeschützt
und ohne Capabilities; alle außer denen von Ollama laufen ohne Root. Der
Anki-Container bekommt keine API-Schlüssel.

Eine Installation von vor dieser Version aktualisieren: dem Webserver einmal
seine Dateien übergeben, mit
`docker compose run --rm --no-deps --user root --cap-add CHOWN --cap-add DAC_READ_SEARCH --entrypoint chown web -R 1000:1000 /data /config`.

## Eine Sprache hinzufügen

**Für Karten** (werden vorgelesen, auch innerhalb von Karten einer anderen Sprache):

1. Trage in `app/gobsmart/languages.py` einen Eintrag ein: den Namen, einen
   Beispielsatz und, damit Zahlen und Zeichen gesprochen werden, wie die
   Zeichen heißen.
2. Gehostete Sprache funktioniert sofort; setze `TTS_VOICE_<CODE>`, wenn sie eine
   eigene Stimme braucht.
3. Optional lokale Stimmen: in `app/gobsmart/routing.py` auflisten und zu
   `piper/Dockerfile` oder `pocket/` hinzufügen.
4. Verweise Stapel oder Felder in `app/cards.toml` darauf.

**Für die Oberfläche** (Bildschirm, gesprochene Meldungen, Sprachbefehle) ist
mehr zu übersetzen: `app/web/i18n.js`, die Befehlswörter in `app/web/voice.js`,
ein Vosk-Modell im `Dockerfile`, `PHRASES` und `MESSAGES` in
`app/gobsmart/main.py` und das Sprachmenü in `app/web/index.html`.

## Stand

Ein persönliches Projekt. Sprachbefehle, ein öffentlicher
Server und ein Handy sind getestet, der Sync gegen Ankis eigenen Sync-Server.
Ein Browser erlaubt das Mikrofon nur auf `localhost` oder über HTTPS.

Pull Requests sind sehr willkommen, besonders Korrekturen für Fehler, die bei
den Stapeln anderer auftreten, und weitere Sprachen.

```sh
docker compose --project-directory . -f deploy/test.yaml run --rm --build test
```

## Lizenz

Copyright © 2026 N0tAScooby. Mitmachen: [CONTRIBUTING.md](CONTRIBUTING.md) (englisch).

[AGPL-3.0-or-later](LICENSE). Gebaut auf der `anki`-Bibliothek von Ankitects
(AGPL), [Vosk](https://alphacephei.com/vosk/) (Apache-2.0),
[Kyutai Pocket TTS](https://huggingface.co/kyutai/pocket-tts) (Code MIT, Modell
CC BY 4.0), [Piper](https://github.com/OHF-voice/piper1-gpl) (GPL-3.0, jede
Stimme unter ihrer eigenen Lizenz), Ollama und [KaTeX](https://katex.org) (MIT).
Modelle werden beim Bauen oder ersten Start heruntergeladen und nicht in diesem
Repository mitgeliefert; die Demo enthält einige hundert kurze Clips, erzeugt mit
Pocket TTS (CC BY 4.0), und lädt beim Bauen Vosk samt Modellen herunter. Die Symbole stammen von [Lucide](https://lucide.dev)
(ISC); Logoschrift und Streak nutzen
[Lilita One](https://fonts.google.com/specimen/Lilita+One) (SIL Open Font
License, `app/web/fonts/OFL.txt`).

Was die veröffentlichten Container-Images enthalten und zu welchen Bedingungen: [LICENSING.md](LICENSING.md) (englisch).
