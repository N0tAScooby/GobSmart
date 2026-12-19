"""Which language each field of a deck is in, judged from a sample of its cards.

Per field, so a vocabulary deck gets one voice for the word and another for its translation.
A card of any other deck is judged by its own text, as a deck may mix languages."""

import collections
import logging
import re
import threading

from py3langid.langid import MODEL_FILE, LanguageIdentifier

from .cards import CLOZE, SOUND, clean
from .languages import LANGUAGES

log = logging.getLogger("gobsmart.detect")
LINK = re.compile(r"\S+\.[a-z]{2,}/\S*", re.I)
SAMPLE = 200       # cards per deck and note type
CHUNK = 200        # characters judged at a time: single words are too little to go on
AGREEMENT = 0.7    # share of chunks that must agree, else the field stays undecided
UNIFORM = 0.9      # share of chunks that makes a field one language throughout
FIRM = 2           # and how many chunks it takes to say so
MINIMUM = 40       # characters of text needed to judge at all


class Detector:
    def __init__(self, store):
        self.store = store
        self._found, self._lock = {}, threading.Lock()
        self._identifier = None

    def language(self, text: str) -> str:
        if self._identifier is None:   # several threads ask: only ever hand out a finished one
            identifier = LanguageIdentifier.from_model_file(MODEL_FILE)
            identifier.set_languages(sorted(LANGUAGES))  # a language added there is detected too
            self._identifier = identifier
        return self._identifier.classify(text)[0]

    def judge(self, texts: list) -> tuple:
        """(language or None, share of the chunks that are in it, number of chunks)."""
        chunks, current = [], ""
        for text in texts:
            current = f"{current} {text}".strip()
            if len(current) >= CHUNK:
                chunks.append(current)
                current = ""
        if len(current) >= (MINIMUM if not chunks else CHUNK // 2):
            chunks.append(current)
        if not chunks:
            return None, 0, 0
        lang, votes = collections.Counter(map(self.language, chunks)).most_common(1)[0]
        share = votes / len(chunks)
        return (lang if share >= AGREEMENT else None), share, len(chunks)

    @staticmethod
    def _text(value: str) -> str:
        text = clean(SOUND.sub(" ", CLOZE.sub(lambda m: m.group(2), value)))
        text = LINK.sub(" ", text)   # an address says nothing about the language around it
        return text if any(c.isalpha() for c in text) else ""

    def _deck(self, deck: str, notetype: str) -> tuple:
        """({field: language}, whether the note type has a language per field, as in vocabulary).
        No card is judged on its own there: a hint in the other language would tip it over."""
        with self._lock:
            if (deck, notetype) not in self._found:
                texts = collections.defaultdict(list)
                for note in self.store.sample(deck, notetype, SAMPLE):
                    for name, value in note.items():
                        if text := self._text(value):
                            texts[name].append(text[:400])
                judged = {name: self.judge(values) for name, values in texts.items()}
                found = {name: lang for name, (lang, _, _) in judged.items() if lang}
                firm = {lang for lang, share, chunks in judged.values() if share >= UNIFORM and chunks >= FIRM}
                log.info("Languages in %s (%s): %s, %s", deck, notetype, found or "undecided",
                         "per field" if len(firm) > 1 else "judged per card")
                self._found[deck, notetype] = found, len(firm) > 1
            return self._found[deck, notetype]

    def fields(self, deck: str, notetype: str, card: dict | None = None) -> dict:
        """{field name: language} for the fields that could be judged.

        card: what one card shows, {field: value}. Its text together gets one language, so a card is
        not split between two voices, whatever the rest of its deck is in. Words of another language
        inside it are left to the rewrite. Too little to judge: the deck's answer stands."""
        found, bilingual = self._deck(deck, notetype)
        if bilingual:
            return found
        texts = {name: text for name, value in (card or {}).items() if (text := self._text(value))}
        together = " ".join(texts.values())
        if len(together) < MINIMUM:
            return found
        return {**found, **dict.fromkeys(texts, self.language(together[:2000]))}
