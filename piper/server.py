"""POST /v1/audio/speech {"input": ..., "voice": ...} -> WAV. Internal network only."""

import io
import json
import re
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from piper import PiperVoice

VOICES = {p.stem: p for p in Path("/voices").glob("*.onnx")}
loaded = {}
lock = threading.Lock()  # one synthesis at a time: the server is small


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/audio/speech":
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers["content-length"]), 100_000)))
            text, name = body["input"], body.get("voice") or next(iter(VOICES))
            if name not in VOICES or not re.search(r"\w", text):
                return self.send_error(400)
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        buffer = io.BytesIO()
        with lock:
            voice = loaded.setdefault(name, PiperVoice.load(VOICES[name]))
            with wave.open(buffer, "wb") as out:
                voice.synthesize_wav(text, out)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(buffer.getbuffer().nbytes))
        self.end_headers()
        self.wfile.write(buffer.getvalue())


ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
