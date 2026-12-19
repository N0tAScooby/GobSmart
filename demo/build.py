#!/usr/bin/env python3
"""Builds the demo page: _site/demo, a static copy of the app that runs against pretend data.

    python demo/build.py audio   speak every line with the voices chosen in the running stack
                                 (the stack up first, from deploy/voices.yaml or local.yaml; local voices only, nothing is sent out)
    python demo/build.py site    put _site/demo together from app/web, the shim, the cards and the audio
    python demo/build.py         both

The audio is kept in demo/audio (committed), so `site` needs neither Docker nor the voices (only a network, the first time, for the speech recogniser).
"""

import hashlib
import io
import json
import urllib.request
import zipfile
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import content  # noqa: E402

AUDIO = HERE / "audio"
SITE = ROOT / "_site"           # what GitHub Pages serves (built by .github/workflows/demo.yml, not committed)
OUT = SITE / "demo"
CACHE = HERE / "cache"          # the speech recogniser and its models, downloaded once
UI_LANGS = ["en", "de"]
LABELS = {"pocket:juergen": "Jürgen (Pocket TTS)", "pocket:lola": "Lola (Pocket TTS)",
          "pocket:anna": "Anna, weiblich (Pocket TTS)"}   # as the settings page of the app names them


def leaf(deck):
    return deck.split("::")[-1]


def jobs():
    result = []
    for i, card in enumerate(content.CARDS):
        for side in ("q", "a", "ex"):
            for j, (text, lang, *said) in enumerate(card[side]):
                result.append({"key": f"c{i}:{side}:{j}", "text": said[0] if said else text, "lang": lang})
        for j, text in enumerate(card["explain"]):
            result.append({"key": f"c{i}:explain:{j}", "text": text, "lang": "en"})
    for ui in UI_LANGS:
        result.append({"phrases": ui})
        for title in dict.fromkeys(leaf(d) for d in content.DECKS):
            result.append({"key": f"title:{ui}:{title}", "title": title, "ui": ui})
    result += [{"key": f"sample:{lang}", "sample": lang} for lang in content.SAMPLE_LANGS]
    return result


def make_audio():
    script = (HERE / "worker.py").read_text()
    run = subprocess.run(["docker", "compose", "exec", "-T", "app", "python", "-c", script],
                         input=json.dumps(jobs()).encode(), stdout=subprocess.PIPE, cwd=ROOT)
    if run.returncode:
        sys.exit("The worker failed (see above). Is the stack up, with the local voices?")
    AUDIO.mkdir(exist_ok=True)
    made = set()
    with tarfile.open(fileobj=io.BytesIO(run.stdout)) as archive:
        for member in archive:
            data = archive.extractfile(member).read()
            if member.name == "manifest.json":
                (AUDIO / "manifest.json").write_bytes(data)
            else:
                (AUDIO / member.name).write_bytes(data)
                made.add(member.name)
    for old in AUDIO.glob("*.mp3"):   # lines that no longer exist
        if old.name not in made:
            old.unlink()
    print(f"{len(made)} clips in {AUDIO}")


def build_data(manifest):
    items = manifest["items"]
    part = lambda key, text, lang: {"text": text, "lang": lang, "audio": items[key]}
    cards = []
    for i, card in enumerate(content.CARDS):
        sides = {side: [part(f"c{i}:{side}:{j}", text, lang) for j, (text, lang, *_) in enumerate(card[side])]
                 for side in ("q", "a", "ex")}
        cards.append({"id": i + 1, "deck": card["deck"], **sides,
                      "explain": [part(f"c{i}:explain:{j}", text, "explain") for j, text in enumerate(card["explain"])]})
    names = dict.fromkeys(leaf(d) for d in content.DECKS)
    voices = manifest["voices"]
    return {
        "decks": [{"id": 100 + i, "name": name} for i, name in enumerate(content.DECKS)],
        "cards": cards,
        "titles": {ui: {name: items[f"title:{ui}:{name}"] for name in names} for ui in UI_LANGS},
        "phrases": {ui: {key.split(":", 2)[2]: ids for key, ids in items.items() if key.startswith(f"phrase:{ui}:")}
                    for ui in UI_LANGS},
        "voices": {lang: {"backend": voices[lang], "label": LABELS.get(voices[lang], voices[lang]),
                          "sample": items[f"sample:{lang}"]} for lang in content.SAMPLE_LANGS},
        "links": {"repo": content.REPO, "profile": content.PROFILE, "handle": content.HANDLE},
    }


# The same files, pinned by hash, as the Dockerfile fetches for the real app.
VOSK = "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz"
VOSK_SHA = "fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4"
MODELS = {
    "model-de.tar.gz": ("https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
                        "b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43", "vosk-model-small-de-0.15"),
    "model-en.tar.gz": ("https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
                        "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498", "vosk-model-small-en-us-0.15"),
}


def download(url, sha):
    data = urllib.request.urlopen(url, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f"{url}: not the file that was pinned")
    return data


def speech_recogniser():
    """vosk.js and the German and English models, in demo/cache. Voice commands run in the visitor's browser."""
    CACHE.mkdir(exist_ok=True)
    if not (CACHE / "vosk.js").exists():
        print("downloading the speech recogniser ...")
        with tarfile.open(fileobj=io.BytesIO(download(VOSK, VOSK_SHA))) as archive:
            (CACHE / "vosk.js").write_bytes(archive.extractfile("package/dist/vosk.js").read())
    for name, (url, sha, folder) in MODELS.items():
        if not (CACHE / name).exists():
            print(f"downloading {folder} ...")
            with zipfile.ZipFile(io.BytesIO(download(url, sha))) as source, tempfile.TemporaryDirectory() as tmp:
                source.extractall(tmp)
                with tarfile.open(CACHE / name, "w:gz") as packed:
                    packed.add(Path(tmp) / folder, arcname=folder)
    return [CACHE / "vosk.js", *(CACHE / name for name in MODELS)]


def make_site():
    manifest = json.loads((AUDIO / "manifest.json").read_text())
    web = ROOT / "app" / "web"
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    # The app as it is, without the service worker (a cache of old demos helps nobody).
    for path in web.iterdir():
        if path.name not in ("sw.js", "vendor"):
            (shutil.copytree if path.is_dir() else shutil.copy)(path, OUT / path.name)
    (OUT / "vendor").mkdir()
    katex = subprocess.run(["docker", "compose", "cp", "web:/srv/web/vendor/katex.min.js", str(OUT / "vendor")],
                           cwd=ROOT, capture_output=True)
    cached = HERE / "vendor" / "katex.min.js"
    if katex.returncode == 0:
        cached.parent.mkdir(exist_ok=True)
        shutil.copy(OUT / "vendor" / "katex.min.js", cached)   # kept, so the build also works without Docker
    elif cached.exists():
        shutil.copy(cached, OUT / "vendor" / "katex.min.js")
    else:
        sys.exit("KaTeX is missing: start the stack once (copy a file from deploy/ to compose.yaml, then docker compose up -d) so it can be copied.")
    for path in speech_recogniser():
        shutil.copy(path, OUT / "vendor" / path.name)
    shutil.copy(cached.with_name("LICENSE-katex.txt"), OUT / "vendor" / "LICENSE-katex.txt")
    (OUT / "audio").mkdir()
    for clip in AUDIO.glob("*.mp3"):
        shutil.copy(clip, OUT / "audio" / clip.name)
    (OUT / "demo.json").write_text(json.dumps(build_data(manifest), ensure_ascii=False, separators=(",", ":")))
    shutil.copy(HERE / "shim.js", OUT / "shim.js")
    shutil.copy(HERE / "demo.css", OUT / "demo.css")

    html = (web / "index.html").read_text()
    html = html.replace('<link rel="stylesheet" href="style.css">', '<link rel="stylesheet" href="style.css">\n  <link rel="stylesheet" href="demo.css">')
    bar = (f'<p id="demoBar"><strong>Demo</strong> pretend, nothing saved · <a href="{content.REPO}">GitHub</a> · '
           f'by <a href="{content.PROFILE}">{content.HANDLE}</a> · '
           f'voices: <a href="{content.REPO}/blob/main/pocket/NOTICE">Kyutai Pocket TTS, CC BY 4.0</a></p>\n  ')
    html = html.replace('<p id="message"', bar + '<p id="message"', 1)
    html = html.replace('<script src="vendor/katex.min.js"></script>',
                        '<script src="vendor/katex.min.js"></script>\n  <script src="shim.js"></script>')
    for needed in ("demoBar", "shim.js", "demo.css"):
        assert needed in html, f"index.html changed: {needed} was not added"
    assert "vendor/vosk.js" in html
    (OUT / "index.html").write_text(html)
    (SITE / ".nojekyll").write_text("")   # Pages: serve the files as they are
    (SITE / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=demo/">'
        '<title>GobSmart</title><a href="demo/">GobSmart demo</a>\n')
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"{SITE}: {size:.0f} MB")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["audio", "site"]
    if "audio" in steps:
        make_audio()
    if "site" in steps:
        make_site()
