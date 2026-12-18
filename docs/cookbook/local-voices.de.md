<p align="center"><a href="local-voices.md">English</a> · Deutsch</p>

[← README](../../README.de.md) · Kochbücher: [Gehostete Modelle](hosted.de.md) · **Lokale Stimmen** · [Ganz lokal](fully-local.de.md) · [Kleiner Server](small-server.de.md)

# Kochbuch: lokale Stimmen

**Auf dieser Seite**

- [Eine Datei wählen](#eine-datei-wählen)
- [Schritte](#schritte)
- [Was es braucht](#was-es-braucht)
- [Wenn der Rechner falsch eingeschätzt wird](#wenn-der-rechner-falsch-eingeschätzt-wird)
- [Umschreiben und Erklären](#umschreiben-und-erklären)

## Eine Datei wählen

| Datei | Startet | Gut für |
|---|---|---|
| [`deploy/piper.yaml`](../../deploy/piper.yaml) | Piper | Leicht: viele Stimmen für Deutsch, Englisch und Spanisch, schnell |
| [`deploy/voices.yaml`](../../deploy/voices.yaml) | Pocket TTS und Piper | Die natürlichsten Stimmen; braucht einige GB Speicher |

Umschreiben und Erklären bleiben bei beiden gehostet. Für auch das lokal: [Ganz lokal](fully-local.de.md).

## Schritte

```sh
git clone <dieses Repository> gobsmart && cd gobsmart
cp .env.example .env
cp deploy/voices.yaml compose.yaml      # oder deploy/piper.yaml
docker compose up -d --build            # beim ersten Mal mehrere GB Download
docker compose exec app cat /data/app_token
```

Öffne <http://localhost:8490>, melde dich an, öffne ⚙️, melde dich bei AnkiWeb an, **Von AnkiWeb laden**.
Auf der Einstellungsseite wählst du pro Sprache eine Stimme (mit Hörprobe): bei `voices.yaml` sind lokale
Stimmen voreingestellt; bei `piper.yaml` nur Spanisch (so steht es in `.env.example`), wähle Piper für Deutsch und
Englisch dort selbst. Es gibt mehrere Stimmen je Sprache mit Länder-Varianten.

## Was es braucht

- **Piper:** etwa 2 GB Platz für das Image mit allen Stimmen; im Entwicklungs-Stack brauchte es im Leerlauf
  etwa 30 MB Speicher, jede geladene Stimme kommt dazu (nicht gemessen).
- **Pocket TTS:** etwa 0,45 GB Speicher je Kopie plus 0,5 GB je geladener Sprache, und nach dem Laden etwa
  Echtzeit auf 2 Kernen. Das Image ist etwa 3 GB groß.
- Erzeuge vorab (⚙️ → *Audio vorbereiten*, oder `PREGEN_AT` für einen täglichen Lauf), dann starten
  Wiederholungen sofort.

## Wenn der Rechner falsch eingeschätzt wird

Pocket TTS prüft die Kerne und den Speicher, die es wirklich hat (ein Container-Limit zählt, nicht der
Host), und wählt, wie viele Kopien laufen und wie viele Sprachen jede im Speicher hält. Bei wenig Speicher
bleibt eine Sprache geladen und wird beim Wechsel entladen. ⚙️ → *Dieser Rechner* zeigt, was erkannt wurde,
und lässt dich es ohne Neustart überschreiben; `LOCAL_SPEECH_WORKERS` und `LOCAL_SPEECH_MODELS` in `.env`
tun dasselbe.

## Umschreiben und Erklären

Das Sprachmodell macht aus `z.B.`, `->`, Einheiten und Formeln sprechbaren Text und schreibt Erklärungen.
Bei diesen Dateien ist es gehostet: trage den Schlüssel bei `LLM_*` und `EXPLAIN_*` ein (der Kartentext
wird dorthin gesendet), oder setze `REWRITE=false` und verzichte darauf.

