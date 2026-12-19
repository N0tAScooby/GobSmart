# Local German speech with Kyutai Pocket TTS, weights baked in; offline at run time.
# Model: CC BY 4.0, https://huggingface.co/kyutai/pocket-tts-without-voice-cloning
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV HF_HOME=/models
# The package version also pins the model revisions it downloads. tokenizers 1.x breaks it.
RUN pip install --no-cache-dir pocket-tts==4.0.1 "tokenizers<1" numpy==2.5.5 \
      --extra-index-url https://download.pytorch.org/whl/cpu
# One step per language: each runs in its own process, so building needs about 1 GB of memory, not 2.
ARG FETCH='import sys; from pocket_tts import TTSModel; m = TTSModel.load_model(language=sys.argv[1]); [m.get_state_for_audio_prompt(v) for v in sys.argv[2:]]'
RUN python -c "$FETCH" german juergen
RUN python -c "$FETCH" english alba anna charles george
RUN python -c "$FETCH" spanish lola
RUN useradd --uid 1000 --create-home pocket && chmod -R a+rX /models
ENV HF_HUB_OFFLINE=1
COPY server.py limits.py /srv/
COPY NOTICE /licenses/NOTICE
USER pocket
CMD ["python", "/srv/server.py"]
