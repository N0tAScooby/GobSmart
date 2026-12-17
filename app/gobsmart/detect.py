"""Which language each field of a deck is in, judged from a sample of its cards.

Per field, so a vocabulary deck gets one voice for the word and another for its translation."""

import collections
import logging
import threading

from py3langid.langid import MODEL_FILE, LanguageIdentifier

from .cards import CLOZE, SOUND, clean
from .languages import LANGUAGES

log = logging.getLogger("gobsmart.detect")
SAMPLE = 200       # cards per deck and note type
CHUNK = 200        # characters judged at a time: single words are too little to go on
AGREEMENT = 0.7    # share of chunks that must agree, else the field stays undecided
MINIMUM = 40       # characters of text needed to judge at all


class Detector:
    def __init__(self, store):
        self.store = store
        self._found, self._lock = {}, threading.Lock()
        self._identifier = None

    def language(self, text: str) -> str:
        if self._identifier is None:
            self._identifier = LanguageIdentifier.from_model_file(MODEL_FILE)
            self._identifier.set_languages(sorted(LANGUAGES))  # a language added there is detected too
        return self._identifier.classify(text)[0]

    def judge(self, texts: list) -> str | None:
        chunks, current = [], ""
        for text in texts:
            current = f"{current} {text}".strip()
            if len(current) >= CHUNK:
                chunks.append(current)
                current = ""
        if len(current) >= (MINIMUM if not chunks else CHUNK // 2):
            chunks.append(current)
        if not chunks:
            return None
        lang, votes = collections.Counter(map(self.language, chunks)).most_common(1)[0]
        return lang if votes / len(chunks) >= AGREEMENT else None

    def fields(self, deck: str, notetype: str) -> dict:
        """{field name: language} for the fields that could be judged."""
        with self._lock:
            if (deck, notetype) not in self._found:
                texts = collections.defaultdict(list)
                for note in self.store.sample(deck, notetype, SAMPLE):
                    for name, value in note.items():
                        text = clean(SOUND.sub(" ", CLOZE.sub(lambda m: m.group(2), value)))
                        if any(c.isalpha() for c in text):
                            texts[name].append(text[:400])
                found = {name: self.judge(values) for name, values in texts.items()}
                found = {name: lang for name, lang in found.items() if lang}
                log.info("Languages in %s (%s): %s", deck, notetype, found or "undecided")
                self._found[deck, notetype] = found
            return self._found[deck, notetype]
