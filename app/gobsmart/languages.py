"""The languages a card can be written in. To add one, add an entry here (see README).

The splitter, the rewrite prompt, number reading and the settings page all read this."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Language:
    name: str                 # in English, for the language models
    sample: str               # read out by the voice samples on the settings page
    words: dict = field(default_factory=dict)    # what signs are called; empty: digits stay
    letters: dict = field(default_factory=dict)  # how a variable is pronounced; empty: as written
    gap: str = "..."          # said where a cloze card has its blank


GERMAN_LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz",
                          "Ah Beh Zeh Deh Eh Eff Geh Hah Ih Jott Kah Ell Emm Enn Oh Peh Kuh Err Ess Teh Uh Fau "
                          "Weh Ix Ypsilon Zett".split()))

LANGUAGES = {
    "de": Language(
        name="German",
        gap="Lücke",
        sample='Die minimale alveoläre Konzentration ist die Konzentration, bei der die Hälfte der Patienten nicht mehr auf einen Schmerzreiz reagiert.',
        words={
        ",": "Komma", "=": "gleich", "≠": "ungleich", "<": "kleiner als", ">": "größer als",
        "≤": "kleiner gleich", "≥": "größer gleich", "+": "plus", "−": "minus", "*": "mal", "·":
        "mal", "×": "mal", "^": "hoch", "_": "Index", "%": "Prozent", "&": "und", "€": "Euro",
        "$": "Dollar", "°": "Grad", "±": "plus minus", "√": "Wurzel aus", "∑": "Summe", "∞":
        "unendlich", "⇒": "daraus folgt", "§": "Paragraph", "then": "dann", "range": "bis", "divide": "durch", "point": "Punkt",
        "deck": "Stapel"},
        letters=GERMAN_LETTERS,
    ),
    "en": Language(
        name="English",
        gap="blank",
        sample='A firewall filters network traffic between a trusted and an untrusted network.',
        words={
        ",": "point", "=": "equals", "≠": "is not", "<": "less than", ">": "greater than", "≤":
        "at most", "≥": "at least", "+": "plus", "−": "minus", "*": "times", "·": "times", "×":
        "times", "^": "to the power of", "_": "sub", "%": "percent", "&": "and", "€": "euros",
        "$": "dollars", "°": "degrees", "±": "plus or minus", "√": "square root of", "∑": "sum",
        "∞": "infinity", "⇒": "therefore", "§": "section", "then": "then", "range": "to", "divide": "over", "point": "dot",
        "deck": "Deck"},
    ),
    "es": Language(
        name="Spanish",
        gap="hueco",
        sample='la biblioteca, el ayuntamiento, la ambición',
        words={
        ",": "coma", "=": "igual a", "≠": "distinto de", "<": "menor que", ">": "mayor que",
        "≤": "menor o igual que", "≥": "mayor o igual que", "+": "más", "−": "menos", "*":
        "por", "·": "por", "×": "por", "^": "elevado a", "_": "índice", "%": "por ciento", "&":
        "y", "€": "euros", "$": "dólares", "°": "grados", "±": "más menos", "√": "raíz de", "∑":
        "suma", "∞": "infinito", "⇒": "por lo tanto", "§": "artículo", "then": "luego", "range": "a", "divide": "entre", "point":
        "punto", "deck": "Mazo"},
    ),
}
