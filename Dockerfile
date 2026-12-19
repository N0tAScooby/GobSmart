FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && useradd --uid 1000 --create-home gobsmart \
 && mkdir -p /data/audio && chown -R gobsmart /data
COPY app/gobsmart ./gobsmart
COPY app/cards.toml .

FROM base AS test
RUN pip install --no-cache-dir pytest==9.2.0 httpx==0.29.0 pyyaml==6.0.3
COPY tests ./tests
COPY app/web ./web
COPY pocket/limits.py ./pocket_files/limits.py
COPY deploy ./deploy
COPY docs ./docs
COPY README.md README.de.md LICENSE LICENSING.md CONTRIBUTING.md ./
USER gobsmart
CMD ["pytest", "-q", "-p", "no:cacheprovider", "tests"]

FROM base AS app
COPY LICENSE /licenses/LICENSE
COPY NOTICE.app /licenses/NOTICE
USER gobsmart
CMD ["uvicorn", "--factory", "gobsmart.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

# Speech recognition for the browser: library, German and English model, pinned by hash.
FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d AS vosk
WORKDIR /vendor
ADD --checksum=sha256:fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4 \
    https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz /tmp/vosk.tgz
ADD --checksum=sha256:b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43 \
    https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip /tmp/model.zip
ADD --checksum=sha256:30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498 \
    https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip /tmp/model-en.zip
ADD --checksum=sha256:24da5a599eb2fcede2e270b99a6ff48bca816beecc95feeb84e8cccbd1bb34fd \
    https://registry.npmjs.org/katex/-/katex-0.19.1.tgz /tmp/katex.tgz
RUN mkdir /tmp/katex && tar xzf /tmp/katex.tgz -C /tmp/katex && cp /tmp/katex/package/dist/katex.min.js . \
 && cp /tmp/katex/package/LICENSE LICENSE-katex.txt \
 && tar xzf /tmp/vosk.tgz -C /tmp && cp /tmp/package/dist/vosk.js . \
 && python -c "import zipfile; zipfile.ZipFile('/tmp/model.zip').extractall('/tmp/model')" \
 && tar czf model-de.tar.gz -C /tmp/model vosk-model-small-de-0.15 \
 && python -c "import zipfile; zipfile.ZipFile('/tmp/model-en.zip').extractall('/tmp/en')" \
 && tar czf model-en.tar.gz -C /tmp/en vosk-model-small-en-us-0.15

FROM caddy:2.11-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS web
COPY Caddyfile /etc/caddy/Caddyfile
COPY app/web /srv/web
COPY --from=vosk /vendor /srv/web/vendor
COPY NOTICE.web /licenses/NOTICE
ADD --checksum=sha256:cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30 --chmod=644 \
    https://www.apache.org/licenses/LICENSE-2.0.txt /licenses/Apache-2.0.txt
# Runs without root: ports 80 and 443 need no privilege inside a container.
RUN chown -R 1000:1000 /data /config
USER 1000:1000
