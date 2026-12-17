# Local speech with Piper (GPL-3.0), behind an OpenAI-compatible endpoint.
FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d
RUN pip install --no-cache-dir piper-tts==1.9.2 && useradd --uid 1000 --create-home piper && mkdir /voices
ARG VOICES="es_ES-davefx-medium es_ES-sharvard-medium es_MX-claude-high es_MX-ald-medium es_AR-daniela-high de_DE-thorsten-medium de_DE-kerstin-low en_GB-cori-high en_US-joe-medium en_US-kristin-medium"
WORKDIR /voices
RUN python -m piper.download_voices $VOICES
COPY server.py /srv/server.py
USER piper
CMD ["python", "/srv/server.py"]
