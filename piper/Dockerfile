# Local speech with Piper (GPL-3.0), behind an OpenAI-compatible endpoint.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN pip install --no-cache-dir piper-tts==1.9.2 && useradd --uid 1000 --create-home piper && mkdir /voices
ARG VOICES="es_ES-davefx-medium es_ES-sharvard-medium es_MX-claude-high es_MX-ald-medium es_AR-daniela-high de_DE-thorsten-medium de_DE-kerstin-low en_GB-cori-high en_US-joe-medium en_US-kristin-medium"
WORKDIR /voices
RUN python -m piper.download_voices $VOICES
COPY server.py /srv/server.py
USER piper
CMD ["python", "/srv/server.py"]
