"""Turns note fields into things to say. No Anki or network access here."""

import html
import re
import tomllib
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path

from .languages import LANGUAGES

SOUND = re.compile(r"\[sound:([^\]]+)\]")
IMAGE = re.compile(r"<(img|svg|object)\b", re.I)
FORMULA = re.compile(r"\\\(|\\\[|\[\$|\[latex\]|<math\b|<anki-mathjax\b", re.I)
CLOZE = re.compile(r"\{\{c(\d+)::((?:(?!\{\{c\d+::|\}\}).)*?)(?:::((?:(?!\}\}).)*?))?\}\}", re.S)
# Cloze Overlapping wraps each line as [[r::…]] or [[oc1::…]]; its script removes that, so must we.
WRAPPER = re.compile(r"\[\[(?:r|oc\d*)::(.*?)\]\](?!\])", re.S)
BREAK = re.compile(r"<\s*/?\s*(br|div|p|li|ul|ol|tr|table|h[1-6]|hr)\b[^>]*>", re.I)


def clean(value: str) -> str:
    """Field HTML to plain text, one line per block."""
    value = re.sub(r"<!--.*?-->|<(style|script)\b.*?</\1\s*>", " ", value, flags=re.S | re.I)
    value = SOUND.sub(" ", value)
    value = WRAPPER.sub(r"\1", value)
    # Anki's own formula tags become the usual delimiters, or the tag stripping below would lose them.
    value = re.sub(r"<anki-mathjax\b[^>]*\bblock\b[^>]*>(.*?)</anki-mathjax>", r"\\[\1\\]", value, flags=re.S | re.I)
    value = re.sub(r"<anki-mathjax\b[^>]*>(.*?)</anki-mathjax>", r"\\(\1\\)", value, flags=re.S | re.I)
    value = BREAK.sub("\n", value)
    value = html.unescape(re.sub(r"<[^>]+>", "", value)).replace("\xa0", " ")
    value = re.sub(r"(https?://|www\.)\S+", " ", value)
    lines = (" ".join(line.split()) for line in value.split("\n"))
    return "\n".join(line for line in lines if re.search(r"\w", line))


@dataclass
class Part:
    text: str = ""
    lang: str = "de"
    media: str = ""  # a sound file from the collection, played instead of speech


@dataclass
class Spoken:
    question: list
    answer: list
    example: list = field(default_factory=list)


@dataclass
class Skip:
    reason: str


ID = re.compile(r"\d{7,}")  # add-ons print hidden deck and note numbers on the card


def fields_to_read(card, names: list) -> list:
    """The template's fields without long bare numbers, unless there is nothing else to read."""
    worded = [n for n in names if not ID.fullmatch(clean(card.fields.get(n, "")))]
    return worded if any(clean(card.fields.get(n, "")) for n in worded) else names


def recordings_by_name(card, side: list) -> dict:
    """{field: recording field} where the names say so, as in "Word" and "Word Audio"."""
    pairs = {}
    for name in side:
        if SOUND.search(card.fields.get(name, "")) and not clean(card.fields[name]):
            base = re.sub(r"(?i)[ _-]*(audio|sound)[ _-]*", "", name)
            if base != name and base in side:
                pairs[base] = name
    return pairs


def use_recording(parts: list) -> list:
    """A word in one field and its pronunciation in another: play the recording, do not say it twice.
    Only when that pairing is unambiguous; anything longer is both read and played."""
    texts = [p for p in parts if not p.media]
    recordings = [p for p in parts if p.media and not p.text]
    if len(parts) == 2 and len(texts) == len(recordings) == 1 and len(texts[0].text.split()) <= 4:
        return [Part(texts[0].text, texts[0].lang, recordings[0].media)]
    return parts


class Rules:
    def __init__(self, path: Path, own: Path | None = None):
        """path: the shipped defaults. own: this installation's rules, which win."""
        self.path, self.own = path, own
        self.load()

    def load(self):
        """Read the files again: an import may have brought this installation's rules."""
        path, own = self.path, self.own
        configs = [tomllib.loads(Path(path).read_text())]
        if own and Path(own).is_file():
            configs.insert(0, tomllib.loads(Path(own).read_text()))
        self.notetypes = [r for c in configs for r in c.get("notetype", [])]
        self.decks = [r for c in reversed(configs) for r in c.get("deck", [])]  # later entries win
        self.excluded = [d for c in configs for d in c.get("exclude_decks", [])]

    def _deck_rule(self, deck: str) -> dict:
        merged = {}
        for rule in self.decks:
            if fnmatchcase(deck, rule["match"]):
                merged.update(rule)
        return merged

    def _notetype_rule(self, name: str):
        return next((r for r in self.notetypes if fnmatchcase(name, r["match"])), None)

    def speak(self, card, formulas: bool = False, default: str = "de", decks: dict | None = None,
              detected: dict | None = None):
        """Return Spoken, or Skip with the reason. formulas: something can read LaTeX.

        The language of a field is, first that applies: a rule for that field; the deck's language chosen
        in the settings (decks: {deck name: language}, subdecks inherit) or in a deck rule; what was
        detected in the deck (detected: {field: language}); default."""
        if any(fnmatchcase(card.deck, pattern) for pattern in self.excluded):
            return Skip("deck excluded")
        # Recognised by content too: the note type's name is translated in other Ankis.
        if "occlusion" in card.notetype.lower() or any("image-occlusion:" in v for v in card.fields.values()):
            return Skip("image occlusion")
        rule = self._notetype_rule(card.notetype) or {}
        deck = self._deck_rule(card.deck)
        path = card.deck.split("::")
        chosen = next((decks[name] for name in ("::".join(path[:n]) for n in range(len(path), 0, -1))
                       if name in decks), None) if decks else None
        stated = chosen or deck.get("lang")
        detected = detected or {}
        general = stated or default

        if card.is_cloze:
            source = next((name for name, value in card.fields.items() if CLOZE.search(value)), "")
            return self._cloze(card, stated or detected.get(source, default), formulas)

        sides = rule.get("cards", [])
        side = sides[card.ord] if card.ord < len(sides) else None
        derived = side is None or not any(name in card.fields for name in side["question"] + side["answer"])
        if derived:
            # as the template has it
            side = {"question": fields_to_read(card, card.question_fields),
                    "answer": fields_to_read(card, card.answer_fields)}
            audio = recordings_by_name(card, side["question"] + side["answer"])
            side = {key: [n for n in names if n not in audio.values()] for key, names in side.items()}
            rule = {**rule, "audio": {**audio, **rule.get("audio", {})}}

        hints = set(rule.get("optional_images", []))
        visible = set(card.question_fields) | set(side["question"])
        if any(IMAGE.search(card.fields.get(name, "")) for name in visible - hints):
            return Skip("image in question")
        used = [card.fields.get(name, "") for name in side["question"] + side["answer"]]
        if not formulas and any(FORMULA.search(value) for value in used):
            return Skip("formula")

        lang = {name: deck.get("fields", {}).get(name, rule.get("lang", {}).get(name, stated or detected.get(name, general)))
                for name in card.fields}
        question = self._parts(card, side["question"], lang, rule)
        answer = self._parts(card, side["answer"], lang, rule)
        if not question:
            return Skip("empty question")
        if not answer:
            return Skip("answer has no text")
        if derived:
            question, answer = use_recording(question), use_recording(answer)
        example = self._parts(card, rule.get("example", []), lang, rule)
        return Spoken(question, answer, example)

    def look(self, card, lang: str = "en") -> Spoken:
        """A card that cannot be done by ear, as text to read on screen. Its pictures are
        pictures.py's business; recordings stay playable."""
        source = next((v for v in card.fields.values() if CLOZE.search(v) and "image-occlusion:" not in v), "")
        if card.is_cloze and source:
            number = card.ord + 1

            def render(reveal):
                text = source
                while CLOZE.search(text):
                    text = CLOZE.sub(lambda m: m.group(2) if reveal or int(m.group(1)) != number
                                     else (m.group(3) or "[...]"), text)
                return clean(text)

            extra = [n for n in card.answer_fields if card.fields.get(n) != source]
            return Spoken([Part(render(False), lang)], [Part(render(True), lang), *self._shown(card, extra, lang)])
        return Spoken(self._shown(card, card.question_fields, lang), self._shown(card, card.answer_fields, lang))

    def _shown(self, card, names, lang):
        parts = []
        for name in fields_to_read(card, names):
            value = card.fields.get(name, "")
            if "image-occlusion:" in value:
                continue
            text = clean(re.sub(r"</t[dh]>\s*(?=<t[dh]\b)", " · ", value, flags=re.I))
            sounds = [s for s in SOUND.findall(value) if not re.search(r"(?i)\.(mp4|webm|ogv|mov|m4v)$", s)]
            if text and not ID.fullmatch(text):   # hidden note numbers of add-ons
                parts.append(Part(text, lang))
            parts.extend(Part("", lang, s) for s in sounds)
        return parts

    def _parts(self, card, names, lang, rule):
        parts = []
        for name in names:
            if name not in card.fields:
                continue
            value = card.fields[name]
            recording = card.fields.get(rule.get("audio", {}).get(name, ""), "")
            sounds = SOUND.findall(recording) or SOUND.findall(value)
            text = clean(value)
            for marker in rule.get("stop_at", []):
                if name not in rule.get("example", []):
                    text = text.split(marker)[0].strip() or text
            if sounds:
                parts.extend(Part(text=text, lang=lang[name], media=s) for s in sounds[:1])
            elif text:
                parts.append(Part(text=text, lang=lang[name]))
        return parts

    def _cloze(self, card, lang, formulas):
        source = next((v for v in card.fields.values() if CLOZE.search(v)), "")
        number = card.ord + 1
        if not any(int(m.group(1)) == number for m in CLOZE.finditer(source)):
            return Skip("empty question")
        if IMAGE.search(source):
            return Skip("image in question")
        if not formulas and FORMULA.search(source):
            return Skip("formula")

        gap = LANGUAGES[lang].gap if lang in LANGUAGES else "..."

        def render(reveal):
            text = source
            while CLOZE.search(text):  # nested clozes resolve from the inside out
                text = CLOZE.sub(
                    lambda m: m.group(2) if reveal or int(m.group(1)) != number
                    else (m.group(3) or gap), text)
            return clean(text)

        return Spoken([Part(render(False), lang)], [Part(render(True), lang)])
