"""Runs inside the app container: `docker compose exec -T app python -c "$(cat demo/worker.py)" < jobs.json`.

Makes speech with the voices chosen on the settings page of the running stack, through the app's own Speech class
(same cleaning, levelling and MP3 encoding), and writes a tar to stdout: <id>.mp3 files and manifest.json.
Only voices that cost nothing are used: it stops rather than ask a hosted provider.
"""

import hashlib
import io
import json
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

from gobsmart.config import Settings
from gobsmart.languages import LANGUAGES
from gobsmart.main import PHRASES
from gobsmart.speakable import deck_title
from gobsmart.state import State
from gobsmart.tts import Speech, segments

settings = Settings.from_env()
chosen = State(settings.data_dir / "gobsmart.db").choices()
settings.choices.update(chosen)
speech = Speech(settings)
voices = {lang: chosen.get(f"speech_{lang}") or settings.choice(f"speech_{lang}") for lang in LANGUAGES}
for lang, backend in voices.items():
    end = settings.endpoint(lang, backend)
    if end is None or end["api_key"] not in ("", "local"):
        sys.exit(f"The {lang} voice ({backend}) is not a local one: nothing was made.")


def pieces(text, lang):
    return [(chunk, spoken_in, hashlib.sha256(repr(("tts", chunk, spoken_in)).encode()).hexdigest()[:32])
            for chunk, spoken_in in segments(text, lang, speech.available)]


jobs, wanted, manifest = json.load(sys.stdin), {}, {}
for job in jobs:
    if "title" in job:
        items = [(deck_title(job["title"], job["ui"]), job["ui"])]
    elif "phrases" in job:
        for name, text in PHRASES[job["phrases"]].items():
            wanted[f"phrase:{job['phrases']}:{name}"] = pieces(text, job["phrases"])
        continue
    elif "sample" in job:
        items = [(LANGUAGES[job["sample"]].sample, job["sample"])]
    else:
        items = [(job["text"], job["lang"])]
    wanted[job["key"]] = [p for text, lang in items for p in pieces(text, lang)]

unique = {audio_id: (chunk, lang) for parts in wanted.values() for chunk, lang, audio_id in parts}
print(f"{len(unique)} clips for {len(wanted)} items", file=sys.stderr)


def make(item):
    audio_id, (chunk, lang) = item
    data, media_type = speech.audio(chunk, lang, voices[lang])
    if media_type != "audio/mpeg":
        raise RuntimeError(f"{audio_id}: unexpected {media_type}")
    return audio_id, data


archive = tarfile.open(fileobj=sys.stdout.buffer, mode="w|")


def add(name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


with ThreadPoolExecutor(3) as pool:
    for done, (audio_id, data) in enumerate(pool.map(make, unique.items()), 1):
        add(f"{audio_id}.mp3", data)
        if done % 20 == 0:
            print(f"{done}/{len(unique)}", file=sys.stderr, flush=True)

manifest = {"voices": voices, "items": {key: [p[2] for p in parts] for key, parts in wanted.items()},
            "text": {audio_id: chunk for audio_id, (chunk, _) in unique.items()}}
add("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1).encode())
archive.close()
