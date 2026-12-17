"""Turn digits and signs into words just before speaking: several voices garble them."""

import re
from collections import defaultdict

from num2words import num2words

from .languages import LANGUAGES

LATEX = {"sum": "∑", "infty": "∞", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "cdot": "·",
         "times": "×", "pm": "±", "sqrt": "√", "Rightarrow": "⇒", "to": ",", "rightarrow": ",", "Sigma": "∑"}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}


# A letter on its own, so a variable: not part of a word or "z.B.", not a unit behind a number.
VARIABLE = re.compile(r"(?<![\w./\-])(?<!\d )[a-z](?![\w\-]|\.\w)")


def spell_variables(text: str, letters: dict) -> str:
    text = re.sub(r"(?<![\w\\-])([a-z])(?: Index |_)(?=(?:[a-z]|\d+)(?![\w\-]))", r"\1 ", text)
    return VARIABLE.sub(lambda m: letters[m[0]], text)


def number(text: str, lang: str) -> str:
    """"0,12" or "300" as words. Decimals are read digit by digit, so none changes."""
    mark = "." if lang == "en" else ","
    group = "," if lang == "en" else "."
    words = defaultdict(str, LANGUAGES[lang].words)   # a new language may not name everything
    if re.fullmatch(rf"\d{{1,3}}(\{group}\d{{3}})+(\{mark}\d+)?", text):
        text = text.replace(group, "")
    whole, _, fraction = text.replace(",", ".").partition(".")

    def digits(run):
        return " ".join(num2words(int(d), lang=lang) for d in run)

    if len(whole) > 12 or (len(whole) > 1 and whole[0] == "0"):
        said = digits(whole)
    else:
        year = not fraction and 1100 <= int(whole) <= 1999
        said = num2words(int(whole), lang=lang, to="year" if year else "cardinal")
    return f"{said} {words[',']} {digits(fraction)}" if fraction else said


def speakable(text: str, lang: str) -> str:
    words = defaultdict(str, LANGUAGES[lang].words if lang in LANGUAGES else {})
    if not words:
        return text
    # Formulas that were not rewritten
    # Formulas that were not rewritten
    text = re.sub(r"\\(begin|end|textcolor|color)\s*\{[^{}]*\}", " ", text)
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", rf" \1 {words['divide']} \2 ", text)
    # A chain of arrows is a sequence: "A → B → C" is told as A, then B, then C.
    text = re.sub(r"[➔➜]|\\(?:rightarrow|to)\b", "→", text)
    if len(re.findall(r"(?<=\S)[ \t]*(?:->|→)", text)) > 1:
        text = re.sub(r"\s*(?:->|→)\s*", f", {words.get('then', '')} ", text)
    text = re.sub(r"\\([A-Za-z]+)", lambda m: f" {LATEX.get(m[1], ' ')} ", text)
    text = re.sub(r"∑\s*_\{([^{}]*)\}\s*\^\{([^{}]*)\}", rf"∑ \1 {words['range']} \2 ", text)
    text = re.sub(r"->|→|=>", lambda m: " ⇒ " if m[0] == "=>" else ", ", text)
    if LANGUAGES[lang].letters:
        text = spell_variables(text, LANGUAGES[lang].letters)
    text = text.replace(">=", "≥").replace("<=", "≤")
    text = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", f" {words['range']} ", text)
    text = re.sub(r"(?<![\w)])-(?=\d)", " − ", text)
    text = re.sub(r"(?<=\d)\s*/\s*(?=\d)", f" {words['divide']} ", text)
    text = re.sub(r"\d+(\.\d+){2,}", lambda m: f" {words['point']} ".join(m[0].split(".")), text)
    text = re.sub(r"\d+(?:[.,]\d+)*", lambda m: f" {number(m[0], lang)} " if re.fullmatch(
        r"\d+([.,]\d+)?|\d{1,3}([.,]\d{3})+([.,]\d+)?", m[0]) else m[0], text)
    text = "".join(f" {words[c]} " if c in words and c not in ",." else c for c in text)
    text = re.sub(r"[()\[\]{}]", ", ", text)
    text = "".join(c if c.isalpha() or c.isdigit() or c.isspace() or c in ".,;:!?'’-" else " " for c in text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r" (?=[.,;:!?])", "", text)
    text = re.sub(r"([.,;:!?])[,;:]+", r"\1", text)
    text = re.sub(r"([!?.])\1+", r"\1", text)
    return text.strip(" ,")


def deck_title(name: str, lang: str) -> str:
    """"Mathe I" on its own came out as noise; a short sentence with a number word does not."""
    name = re.sub(r"(?<=\w )(VIII|VII|VI|IV|IX|III|II|I|V|X)\b", lambda m: str(ROMAN[m[1]]), name)
    lang = lang if lang in LANGUAGES and LANGUAGES[lang].words else "en"
    return speakable(f"{LANGUAGES[lang].words.get('deck', 'Deck')}: {name}", lang).rstrip(".!?") + "."
