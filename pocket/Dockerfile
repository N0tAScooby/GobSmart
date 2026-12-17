# Local German speech with Kyutai Pocket TTS, weights baked in; offline at run time.
# Model: CC BY 4.0, https://huggingface.co/kyutai/pocket-tts-without-voice-cloning
FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d
ENV HF_HOME=/models
# The package version also pins the model revisions it downloads. tokenizers 1.x breaks it.
RUN pip install --no-cache-dir pocket-tts==4.0.1 "tokenizers<1" numpy==2.5.5 \
      --extra-index-url https://download.pytorch.org/whl/cpu \
 && python -c "from pocket_tts import TTSModel; \
[[m.get_state_for_audio_prompt(v) for v in voices.split()] for language, voices in \
 [('german', 'juergen'), ('english', 'alba anna charles george'), ('spanish', 'lola')] \
 for m in [TTSModel.load_model(language=language)]]" \
 && useradd --uid 1000 --create-home pocket && chmod -R a+rX /models
ENV HF_HUB_OFFLINE=1
COPY server.py /srv/server.py
USER pocket
CMD ["python", "/srv/server.py"]
