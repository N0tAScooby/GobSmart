"""Speech from any OpenAI-compatible /v1/audio/speech endpoint, cached on disk."""

import hashlib
import io
import json
import logging
import re
import threading
import time
import wave
from array import array

import httpx
import lameenc

from .languages import LANGUAGES
from .logs import reason
from .routing import POCKET
from .speakable import speakable

MAX_CHARS = 1500
POCKET_STATUS = POCKET.rsplit("/v1", 1)[0] + "/status"
log = logging.getLogger("gobsmart.tts")


class SpeechError(Exception):
    pass


def chunks(text: str, size: int = MAX_CHARS) -> list:
    """Split long text at line or sentence ends so no request exceeds provider limits."""
    result, current = [], ""
    for piece in re.split(r"(?<=[.!?;:\n])\s*", text.replace("\n", ".\n").replace("..", ".")):
        while len(piece) > size:
            cut = piece.rfind(" ", 0, size) if " " in piece[:size] else size
            result.append((current + " " + piece[:cut]).strip()) if current else result.append(piece[:cut])
            current, piece = "", piece[cut:].strip()
        if len(current) + len(piece) + 1 > size:
            result.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    return [c for c in result + [current] if c]


# The rewrite wraps words of another language in tags such as <en></en>, so that voice reads them.
def segments(text: str, lang: str, available=lambda lang: True) -> list:
    """[(chunk, language)] in the order they are said."""
    codes = "|".join(LANGUAGES)
    foreign = re.compile(rf"<({codes})>(.*?)</\1>", re.S)
    pieces = []
    split = foreign.split(text)   # outer, tag, inner, outer, tag, inner, ..., outer
    for index in range(0, len(split), 3):
        for piece, spoken_in in ((split[index], lang), *zip(split[index + 2:index + 3], split[index + 1:index + 2])):
            piece = re.sub(rf"</?({codes})>", "", piece).strip(" \n-,;:.")
            if not re.search(r"\w", piece):
                continue
            if not available(spoken_in):
                spoken_in = lang
            if pieces and pieces[-1][1] == spoken_in:
                pieces[-1][0] += " " + piece
            else:
                pieces.append([piece, spoken_in])
    if len(pieces) == 1 and not foreign.search(text):
        pieces = [[text, lang]]   # nothing to split: keep the punctuation
    return [(chunk, spoken_in) for piece, spoken_in in pieces for chunk in chunks(piece)]


MEDIA_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav"}
BIT_RATE = 48   # kbit/s, plenty for one voice; about a seventh of the WAV


RATE = 24000       # every local voice ends up at this rate, so their clips can be joined
LOUDNESS = 3300    # RMS of the voiced parts, about -20 dBFS: the same for every voice


def level(samples: array, rate: int) -> array:
    """One voice's clip, made to sit next to another's: silence cut off the ends, equal loudness."""
    if rate != RATE and samples:
        step, last = rate / RATE, len(samples) - 1
        positions = (i * step for i in range(int(len(samples) / step)))
        samples = array("h", (int(samples[j] + (samples[min(j + 1, last)] - samples[j]) * (x - j))
                              for x in positions for j in (int(x),)))
    size = RATE // 100   # 10 ms
    energy = [sum(v * v for v in samples[i:i + size]) / size for i in range(0, len(samples), size)]
    voiced = [i for i, e in enumerate(energy) if e > max(energy, default=0) / 400]   # within 26 dB of the loudest
    if not voiced:
        return samples
    clip = samples[max(voiced[0] - 3, 0) * size:(voiced[-1] + 7) * size]
    rms = (sum(energy[i] for i in voiced) / len(voiced)) ** .5
    gain = min(LOUDNESS / rms, 31000 / max(map(abs, clip)), 8)
    return array("h", (int(v * gain) for v in clip))


def to_mp3(data: bytes):
    """A 16-bit WAV as a trimmed, levelled mono MP3, or None if it is something else."""
    try:
        with wave.open(io.BytesIO(data)) as source:
            if source.getsampwidth() != 2:
                return None
            samples = array("h", source.readframes(source.getnframes()))
            samples = level(samples[::source.getnchannels()], source.getframerate())
            encoder = lameenc.Encoder()
            encoder.set_bit_rate(BIT_RATE)
            encoder.set_in_sample_rate(RATE)
            encoder.set_channels(1)
            encoder.set_quality(2)
            encoder.silence()
            return bytes(encoder.encode(samples.tobytes()) + encoder.flush())
    except (wave.Error, EOFError, ValueError):
        return None


class Speech:
    def __init__(self, settings, client: httpx.Client | None = None):
        self.settings = settings
        self.cache = settings.data_dir / "audio"
        self.client = client or httpx.Client()
        self._locks = {}  # one request per text, also when the look-ahead is at it
        self._live = 0.0   # when a review last asked for audio
        self._status = (0.0, None)

    def mark_live(self):
        self._live = time.monotonic()

    def live(self, within: float = 30.0) -> bool:
        """A review is going on: background work should leave the voice alone."""
        return time.monotonic() - self._live < within

    def limits(self) -> dict:
        """What the owner chose on the settings page (0: automatic), as headers for our own voice server."""
        names = {"X-Speech-Workers": "speech_workers", "X-Speech-Models": "speech_models"}
        return {header: str(self.settings.choices[key]) for header, key in names.items() if self.settings.choices.get(key)}

    def local_status(self, fresh: bool = False):
        """What the local voice server says about this machine and its limits, or None."""
        at, known = self._status
        if not fresh and time.monotonic() - at < 20:
            return known
        try:
            reply = self.client.get(POCKET_STATUS, headers=self.limits(), timeout=3)
            known = reply.json() if reply.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            known = None
        self._status = (time.monotonic(), known)
        return known

    def workers(self) -> int:
        """Copies of the local voice that can run at once."""
        known = self.local_status()
        return int(known["using"]["workers"]) if known else self.settings.speech_workers or 4   # hosted: requests in parallel

    def available(self, lang: str, backend: str = "") -> bool:
        """Whether there may be audio for this language: a voice is set up, or some was brought here."""
        if backend or lang not in LANGUAGES:
            return self.settings.endpoint(lang, backend) is not None
        ranked = [*self.settings.preferred(lang), self.settings.making(lang)]
        return any(v and self.settings.endpoint(lang, v) for v in ranked) or self.has_audio()

    def has_audio(self) -> bool:
        return next(self.cache.glob("*.mp3"), None) is not None

    def generator(self, lang: str) -> str:
        """The voice audio is generated with ahead of time: the owner's deliberate choice, not the order."""
        return self.settings.choice(f"speech_{lang}") if lang in LANGUAGES else ""

    def pick(self, text: str, lang: str) -> str:
        """The voice a review plays for this piece: going down the order, the first that has it or can make it."""
        if lang == "explain":
            if self.settings.can_speak(lang, ""):
                return ""
            lang = self.settings.ui_lang
        if lang not in LANGUAGES:
            return ""
        making = self.settings.making(lang)
        for voice in self.settings.voices(lang):
            if voice == making or self._has(text, lang, voice):
                return voice
        return making

    def _request(self, text: str, lang: str, backend: str = ""):
        """Endpoint, request body and the file its audio is cached in."""
        s, end = self.settings, self.settings.endpoint(lang, backend)
        if end is None:
            raise SpeechError("Speech is not configured")
        body = {"model": end["model"], "input": speakable(text, lang), "response_format": end["format"]}
        if end["voice"] != "default":  # some models have a single voice and take no name
            body["voice"] = end["voice"]
        if end["api_key"] != "local":  # style settings are meant for the hosted voice
            if s.tts_instructions:
                body["instructions"] = s.tts_instructions
            if s.tts_speed != 1.0:
                body["speed"] = s.tts_speed
        # WAV answers are processed here (see level); the mark keeps older, unprocessed files out.
        processed = ["levelled"] if end["format"] == "wav" else []
        key = hashlib.sha256(json.dumps([end["base_url"], body, *processed], sort_keys=True).encode()).hexdigest()
        return end, body, self.cache / f"{key}.{end['format']}"

    def cached(self, text: str, lang: str, backend: str = "") -> bool:
        return self._has(text, lang, backend or self.pick(text, lang))

    def _has(self, text: str, lang: str, backend: str) -> bool:
        if self.settings.endpoint(lang, backend) is None:
            return False
        path = self._request(text, lang, backend)[2]
        return path.exists() or path.with_suffix(".mp3").exists()

    def free(self, lang: str, backend: str = "") -> bool:
        """Our own endpoint: asking it costs nothing."""
        end = self.settings.endpoint(lang, backend or (self.settings.making(lang) if lang in LANGUAGES else ""))
        return bool(end) and end["api_key"] in ("", "local")

    def joinable(self, pieces: list) -> bool:
        """Only our own processed MP3s share a format that can simply be put end to end."""
        ends = [self.settings.endpoint(lang, self.pick(text, lang)) for text, lang in pieces]
        return all(end and end["format"] == "wav" for end in ends)

    def joined(self, pieces: list):
        """A sentence said by several voices as one clip, so there is no gap between them."""
        clips = [self.audio(text, lang) for text, lang in pieces]
        return b"".join(data for data, _ in clips), clips[0][1]

    def audio(self, text: str, lang: str, backend: str = ""):
        """Naming a backend is a deliberate request (preparing audio, a sample). Without one this is a
        review: it may only make a clip if the owner allows that."""
        if not backend:
            backend = self.pick(text, lang)
            if lang in LANGUAGES and not self.settings.live_generation and not self.cached(text, lang, backend):
                raise SpeechError("Not prepared, and making audio during reviews is switched off")
        with self._locks.setdefault((text, lang, backend), threading.Lock()):
            return self._audio(text, lang, backend)

    def _audio(self, text: str, lang: str, backend: str):
        """Return (bytes, media type)."""
        end, body, path = self._request(text, lang, backend)
        compressed = path.with_suffix(".mp3")  # WAV answers are kept as MP3
        if compressed.exists():
            return compressed.read_bytes(), MEDIA_TYPES[".mp3"]
        if path.exists():
            return self._store(path, path.read_bytes())  # made before compression
        started = time.monotonic()
        try:
            response = self.client.post(
                f"{end['base_url']}/audio/speech", timeout=600 if end["api_key"] == "local" else 60,
                headers=({"Authorization": f"Bearer {end['api_key']}"} if end["api_key"] else {})
                | (self.limits() if end["api_key"] == "local" else {}),
                json=body,
            )
        except httpx.HTTPError as error:
            log.warning("Speech failed (%s %s, %s): %s", end["model"], end["voice"], lang, reason(error))
            raise SpeechError(f"Speech service unreachable ({type(error).__name__})") from error
        if response.status_code != 200 or not response.content:
            log.warning("Speech failed (%s %s, %s): HTTP %d %r", end["model"], end["voice"], lang,
                        response.status_code, response.text[:200])
            raise SpeechError(f"Speech service answered {response.status_code}")
        log.info("Speech: %d characters, %s %s (%s), %.1f s", len(text), end["model"], end["voice"], lang,
                 time.monotonic() - started)
        return self._store(path, response.content)

    def _store(self, path, data: bytes):
        """Write audio to the cache, compressing WAV. Returns (bytes, media type)."""
        packed = to_mp3(data) if path.suffix == ".wav" else None
        target = path.with_suffix(".mp3") if packed else path
        data = packed or data
        self.cache.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(f".{threading.get_ident()}.part")
        temporary.write_bytes(data)
        temporary.replace(target)
        if target != path:
            path.unlink(missing_ok=True)
        return data, MEDIA_TYPES.get(target.suffix, "application/octet-stream")
