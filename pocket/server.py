"""POST /v1/audio/speech {"input": ...} -> WAV. Internal network only."""

import io
import json
import multiprocessing
import os
import re
import wave
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import torch
from pocket_tts import TTSModel

LANGUAGES = {"pocket": "german", "pocket-english": "english", "pocket-spanish": "spanish"}
models, voices = {}, {}   # per worker process, loaded when first asked for


def worker_count() -> int:
    """LOCAL_SPEECH_WORKERS, else by cores and memory: each copy takes up to 2 GB.
    The app uses the same rule (gobsmart/config.py)."""
    wanted = int(os.environ.get("LOCAL_SPEECH_WORKERS") or 0)
    memory_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    return wanted or max(1, min((os.cpu_count() or 1) // 3, int(memory_gb // 6), 4))


def synthesize(language: str, name: str, text: str):
    """Runs in a worker process. Returns (sample rate, 16-bit mono samples)."""
    if language not in models:
        models[language] = TTSModel.load_model(language=language)
    model = models[language]
    if (language, name) not in voices:
        voices[language, name] = model.get_state_for_audio_prompt(name)
    samples = model.generate_audio(voices[language, name], text).numpy()
    return model.sample_rate, (samples.clip(-1, 1) * 32767).astype("<i2").tobytes()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/audio/speech":
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers["content-length"]), 100_000)))
            text, name = body["input"], body.get("voice") or "juergen"
            language = LANGUAGES[body.get("model", "pocket")]
            if not re.search(r"\w", text) or not re.fullmatch(r"[a-z_]+", name):
                return self.send_error(400)
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        try:
            rate, samples = pool.submit(synthesize, language, name, text).result()
        except (ValueError, OSError):  # a voice that was not baked into the image
            return self.send_error(400)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(samples)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(buffer.getbuffer().nbytes))
        self.end_headers()
        self.wfile.write(buffer.getvalue())


if __name__ == "__main__":
    # One thread per copy: more threads gain nothing, copies add up.
    pool = ProcessPoolExecutor(worker_count(), mp_context=multiprocessing.get_context("spawn"),
                               initializer=torch.set_num_threads, initargs=(1,))
    print(f"Pocket TTS with {worker_count()} parallel copies", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
