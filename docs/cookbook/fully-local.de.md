<p align="center"><a href="fully-local.md">English</a> · Deutsch</p>

[← README](../../README.de.md) · Kochbücher: [Gehostete Modelle](hosted.de.md) · [Lokale Stimmen](local-voices.de.md) · **Ganz lokal** · [Kleiner Server](small-server.de.md)

# Kochbuch: ganz lokal

**Auf dieser Seite**

- [Für wen](#für-wen)
- [Schritte](#schritte)
- [Was es kostet](#was-es-kostet)
- [Zurückwechseln](#zurückwechseln)

## Für wen

Ein starker Rechner (die Messwerte unten stammen von einem Laptop mit 8 Kernen), auf dem jeder KI-Teil läuft:
Stimmen (Pocket TTS und Piper) und das Sprachmodell (Ollama). Kein Schlüssel, kein Abo. Verbunden wird nur
für den Sync mit deinem Anki-Server und den einmaligen Download der Modelle.
Aufbau-Datei: [`deploy/local.yaml`](../../deploy/local.yaml).

## Schritte

```sh
git clone <dieses Repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/local.yaml compose.yaml
```

Setze in `.env` `EXPLAIN_LOCAL=true`, damit auch Erklärungen lokal entstehen (sonst nutzen sie ein
gehostetes Modell, wenn du einen Schlüssel einträgst). `LOCAL_LLM_MODEL` wählt das Ollama-Modell
(voreingestellt `qwen3.5:4b`).

```sh
docker compose up -d --build            # beim ersten Mal mehrere GB Download
docker compose exec app cat /data/app_token
```

Öffne <http://localhost:8490>, melde dich an, ⚙️, AnkiWeb, **Von AnkiWeb laden**.

## Was es kostet

Kostenlos beim Geld, nicht bei der Hardware. Gemessen auf einem Laptop mit 8 Kernen:

- **Platz und Speicher:** mehrere GB an Images und Modellen; das Sprachmodell braucht mehr Speicher, solange
  es arbeitet.
- **Sprache:** Pocket TTS erzeugt etwa 1–2 Sekunden Audio pro Sekunde; Piper ist schneller. Erzeuge vorab,
  dann starten Wiederholungen sofort.
- **Umschreiben:** 40–50 Sekunden pro Karte mit dem voreingestellten `qwen3.5:4b`, und kleine Modelle machen
  Fehler. Umschreibungen, die eine Zahl verlieren, werden verworfen; prüfe trotzdem alles, wo es auf den
  Wortlaut ankommt, oder schalte das Umschreiben aus.
- Stecke den Laptop vor langen Läufen an.

Der Rechner wird ausgemessen (siehe [Lokale Stimmen](local-voices.de.md#wenn-der-rechner-falsch-eingeschätzt-wird)),
ein schwächerer läuft also auch, nur langsamer. Ein Server mit 2 GB Speicher kann das Sprachmodell nicht
betreiben: siehe [Kleiner Server](small-server.de.md).

## Zurückwechseln

Um zu ändern, was läuft, kopiere eine andere Datei über `compose.yaml` und führe
`docker compose up -d --remove-orphans` aus. Sammlung, Sicherungen und Audio bleiben. Führe nie
`docker compose down -v` aus: es löscht sie.

