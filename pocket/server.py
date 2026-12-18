"""POST /v1/audio/speech {"input": ...} -> WAV. Internal network only."""

import ctypes
import gc
import io
import json
import multiprocessing
import os
import re
import threading
import wave
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import limits

# torch and the model code are imported in the worker processes only: the server itself stays small.

LANGUAGES = {"pocket": "german", "pocket-english": "english", "pocket-spanish": "spanish"}
models, voices = OrderedDict(), {}   # per worker process, loaded when first asked for, least recently used first
keep = 3                              # language models one worker keeps loaded; set when the worker starts


def start_worker(models_kept: int):
    global keep
    keep = models_kept
    import torch
    torch.set_num_threads(1)


def synthesize(language: str, name: str, text: str):
    """Runs in a worker process. Returns (sample rate, 16-bit mono samples)."""
    from pocket_tts import TTSModel
    if language not in models:
        while len(models) >= keep:   # make room first: a small machine cannot hold both at once
            old, _ = models.popitem(last=False)
            for key in [k for k in voices if k[0] == old]:
                del voices[key]
            gc.collect()
            ctypes.CDLL("libc.so.6").malloc_trim(0)   # hand the freed memory back to the system
        models[language] = TTSModel.load_model(language=language)
    models.move_to_end(language)
    model = models[language]
    if (language, name) not in voices:
        voices[language, name] = model.get_state_for_audio_prompt(name)
    samples = model.generate_audio(voices[language, name], text).numpy()
    return model.sample_rate, (samples.clip(-1, 1) * 32767).astype("<i2").tobytes()


detected = limits.detect()
pool, pool_config = None, None
pool_lock = threading.Lock()


def configure(workers=0, models_kept=0):
    """The pool for these limits: what the owner asked for (header, then environment), else detected."""
    global pool, pool_config
    wanted = limits.choose(detected, workers or os.environ.get("LOCAL_SPEECH_WORKERS"),
                           models_kept or os.environ.get("LOCAL_SPEECH_MODELS"))
    with pool_lock:
        if pool_config != wanted:
            old = pool
            pool = ProcessPoolExecutor(wanted["workers"], mp_context=multiprocessing.get_context("spawn"),
                                       initializer=start_worker, initargs=(wanted["models"],))
            pool_config = wanted
            print(f"Pocket TTS: {wanted['workers']} parallel copies, {wanted['models']} language model(s) "
                  f"kept loaded each (detected {detected})", flush=True)
            if old:
                old.shutdown(wait=False)   # requests already running finish first
        return pool, pool_config


def asked(headers, name):
    try:
        return max(0, min(int(headers.get(name) or 0), 8))
    except ValueError:
        return 0


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/status":
            return self.send_error(404)
        _, config = configure(asked(self.headers, "X-Speech-Workers"), asked(self.headers, "X-Speech-Models"))
        body = json.dumps({"detected": {k: detected[k] for k in ("workers", "models")}, "using": config,
                           "usable_gb": detected["usable_gb"], "cpus": detected["cpus"],
                           "limit_gb": detected["limit_gb"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
            current, _ = configure(asked(self.headers, "X-Speech-Workers"), asked(self.headers, "X-Speech-Models"))
            rate, samples = current.submit(synthesize, language, name, text).result()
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
    configure()
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
