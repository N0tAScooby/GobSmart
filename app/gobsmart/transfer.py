"""Move generated speech between installations, so a strong machine can make it and a small one only plays it.

An archive (a plain tar, streamed) holds the audio files, the rewrites they were made from and,
if asked, the voice and model choices. A file's name is a hash of the voice, model and exact text,
so it is found again on the other side only if the rewritten text and the settings are the same:
that is why the rewrites travel with it. Never API keys, never card text outside the rewrites."""

import dataclasses
import io
import json
import queue
import re
import tarfile
import threading
import time
from pathlib import Path

from .languages import LANGUAGES
from .routing import ROLES

AUDIO = re.compile(r"audio/[0-9a-f]{64}\.(mp3|wav)")
MAX_FILE = 100_000_000   # bytes; no voice clip comes near this
MAX_REWRITES = 500_000_000


def add_bytes(archive: tarfile.TarFile, name: str, data: bytes, mtime: float = 0):
    info = tarfile.TarInfo(name)
    info.size, info.mtime = len(data), mtime or time.time()
    archive.addfile(info, io.BytesIO(data))


def travels(role: str) -> bool:
    """Only what names an audio file. Explanations are not in the archive: each side keeps its own."""
    return role.startswith("speech_") or role == "rewrite"


def effective_choices(settings, state) -> dict:
    """What this installation really uses, picked on the settings page or by default: the other
    side has other defaults, so what was never picked must travel too."""
    here = dataclasses.replace(settings, choices={**settings.choices, **state.choices()})
    choices = {role: here.choice(role) for role in ROLES if travels(role) and here.choice(role) in ROLES[role]}
    choices["card_lang"] = here.card_lang   # decides which voice reads a card
    choices.update({f"deck_lang:{deck}": lang for deck, lang in here.deck_langs.items()})
    return choices


def wanted(key: str, value) -> bool:
    """A choice an archive may set."""
    if key == "card_lang" or key.startswith("deck_lang:"):
        return value in LANGUAGES
    return travels(key) and key in ROLES and value in ROLES[key]


def export_archive(settings, state, out, since_days: float = 0) -> dict:
    """Write the archive to the binary stream `out`. since_days: only audio made in the last N days."""
    cutoff = time.time() - since_days * 86400 if since_days else 0
    count = size = 0
    with tarfile.open(fileobj=out, mode="w|") as archive:
        choices = effective_choices(settings, state)
        add_bytes(archive, "meta.json", json.dumps({"version": 1, "choices": choices}).encode())
        rewrites = dict(state._run("select key, result from rewrites"))
        add_bytes(archive, "rewrites.json", json.dumps(rewrites, ensure_ascii=False).encode())
        for path in sorted((settings.data_dir / "audio").glob("*")):
            if path.suffix in (".mp3", ".wav") and re.fullmatch(r"[0-9a-f]{64}", path.stem) and path.is_file():
                stat = path.stat()
                if stat.st_mtime >= cutoff:
                    with path.open("rb") as handle:
                        info = archive.gettarinfo(arcname=f"audio/{path.name}", fileobj=handle)
                        info.uid = info.gid = 0
                        info.uname = info.gname = ""
                        archive.addfile(info, handle)
                    count += 1
                    size += stat.st_size
    return {"files": count, "bytes": size, "rewrites": len(rewrites)}


def import_archive(settings, state, source, use_settings: bool = False) -> dict:
    """Read an archive from the binary stream `source`. Only names and sizes we expect are accepted;
    what already exists is kept."""
    target = settings.data_dir / "audio"
    target.mkdir(parents=True, exist_ok=True)
    result = {"files": 0, "skipped": 0, "rejected": 0, "rewrites": 0, "choices": 0}
    is_ours = False
    with tarfile.open(fileobj=source, mode="r|") as archive:
        for member in archive:
            if not member.isfile():
                result["rejected"] += 1
                continue
            if AUDIO.fullmatch(member.name) and member.size <= MAX_FILE:
                path = target / Path(member.name).name
                if path.exists() or path.with_suffix(".mp3").exists():
                    result["skipped"] += 1
                    continue
                data = archive.extractfile(member).read()
                temporary = path.with_suffix(".part")
                temporary.write_bytes(data)
                temporary.replace(path)
                result["files"] += 1
            elif member.name == "rewrites.json" and member.size <= MAX_REWRITES:
                for key, value in json.loads(archive.extractfile(member).read()).items():
                    if re.fullmatch(r"[0-9a-f]{64}", key) and isinstance(value, str):
                        state._run("insert or ignore into rewrites values (?, ?)", key, value)
                        result["rewrites"] += 1
            elif member.name == "meta.json" and member.size <= 100_000:
                is_ours = True
                choices = json.loads(archive.extractfile(member).read()).get("choices", {})
                for role, value in (choices.items() if use_settings else ()):
                    if wanted(role, value):
                        state.set_choice(role, value)
                        result["choices"] += 1
            else:
                result["rejected"] += 1
    if not is_ours:   # an empty or foreign tar: nothing in it was ours
        raise ValueError("not an audio archive from GobSmart")
    return result


class _Sink:
    """What export_archive writes into: chunks for a web response, handed over as they are made."""
    def __init__(self):
        self.chunks, self.pending, self.closed = queue.Queue(4), bytearray(), False

    def write(self, data):
        self.pending += data
        if len(self.pending) >= 256 * 1024:
            self.flush()
        return len(data)

    def flush(self):
        if self.pending:
            self.put(bytes(self.pending))
            self.pending.clear()

    def put(self, item):
        while not self.closed:   # the reader may have gone away: do not wait for it forever
            try:
                return self.chunks.put(item, timeout=1)
            except queue.Full:
                continue
        raise BrokenPipeError


def stream_export(settings, state, since_days: float = 0):
    """The archive as chunks, made while they are sent: nothing is held in memory or on disk."""
    sink = _Sink()

    def run():
        try:
            export_archive(settings, state, sink, since_days)
            sink.flush()
        except BrokenPipeError:
            return
        finally:
            if not sink.closed:
                sink.put(None)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    try:
        while (chunk := sink.chunks.get()) is not None:
            yield chunk
    finally:
        sink.closed = True
        worker.join(timeout=5)
