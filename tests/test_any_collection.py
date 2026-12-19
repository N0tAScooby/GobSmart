"""Someone else's collection: whatever their Anki is set to, with no rules written for it."""

import pytest
from anki.collection import Collection
from anki.lang import set_lang

from conftest import DEFAULTS, add, add_notetype
from gobsmart.cards import Rules, Skip
from gobsmart.detect import Detector
from gobsmart.rewrite import LATIN
from gobsmart.store import AnkiStore

GAP = {"de": "Lücke", "en": "blank", "es": "hueco"}


def fill(col, deck="Deck"):
    """One note of every note type a fresh Anki creates, filled by field position."""
    ids = {}
    for model in col.models.all():
        fields = [f["name"] for f in model["flds"]]
        if model["type"] == 1 and len(fields) > 3:
            kind, values = "occlusion", {fields[0]: "{{c1::image-occlusion:rect:left=.1:top=.2}}",
                                         fields[1]: '<img src="a.png">'}
        elif model["type"] == 1:
            kind, values = "cloze", {fields[0]: "Paris ist in {{c1::Frankreich}}"}
        else:
            front = model["tmpls"][0]["qfmt"]
            kind = "typed" if "type:" in front else "optional" if len(fields) == 3 else \
                "reversed" if len(model["tmpls"]) == 2 else "basic"
            values = {fields[0]: "vorne", fields[1]: "hinten", **({fields[2]: "y"} if len(fields) == 3 else {})}
        ids[kind] = add(col, model, deck, **values)
    return ids


def said(rules, store, card_id, **languages):
    spoken = rules.speak(store.card(card_id), **languages)
    if isinstance(spoken, Skip):
        return spoken.reason
    return tuple(" ".join(p.text for p in side) for side in (spoken.question, spoken.answer))


@pytest.mark.parametrize("interface", ["de", "en", "es"])
def test_every_standard_note_type_works_in_any_anki_language(tmp_path, interface):
    set_lang(interface)
    try:
        col = Collection(str(tmp_path / "c.anki2"))
        ids = fill(col)
        col.close()
    finally:
        set_lang("en")
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS)
    got = {kind: [said(rules, store, c, default=interface) for c in cards] for kind, cards in ids.items()}
    store.close()
    forward, backward = ("vorne", "hinten"), ("hinten", "vorne")
    assert got == {
        "basic": [forward], "typed": [forward], "reversed": [forward, backward], "optional": [forward, backward],
        "cloze": [(f"Paris ist in {GAP[interface]}", "Paris ist in Frankreich")],
        "occlusion": ["image occlusion"],
    }


def test_an_unfamiliar_note_type_follows_its_template(tmp_path):
    col = Collection(str(tmp_path / "c.anki2"))
    model = add_notetype(col, "Kanji", ["Word", "Meaning", "Note", "Unused"],
                         [("{{#Note}}<i>hint</i>{{/Note}}{{furigana:Word}}", "{{FrontSide}}<hr>{{Meaning}}<br>{{Note}}"),
                          ("{{Meaning}}", "{{Meaning}}<hr>{{Word}}")])
    cards = add(col, model, "Lang::Japanese", Word="neko", Meaning="cat", Note="animal", Unused="x")
    col.close()
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS)
    assert [said(rules, store, c) for c in cards] == [("neko", "cat animal"), ("cat", "neko")]
    spoken = rules.speak(store.card(cards[0]), default="en", decks={"Lang": "es"})
    assert spoken.question[0].lang == "es"  # a deck's language counts for its subdecks
    assert rules.speak(store.card(cards[0]), default="en").question[0].lang == "en"
    store.close()


def test_own_rules_override_the_template_and_missing_fields_fall_back(tmp_path):
    own = tmp_path / "cards.toml"
    own.write_text('[[notetype]]\nmatch = "Basic*"\ncards = [{ question = ["Back"], answer = ["Front"] }]\n'
                   '[[notetype]]\nmatch = "Other"\ncards = [{ question = ["Nope"], answer = ["Nada"] }]\n')
    col = Collection(str(tmp_path / "c.anki2"))
    one = add(col, col.models.by_name("Basic"), "D", Front="f", Back="b")[0]
    two = add(col, add_notetype(col, "Other", ["A", "B"], [("{{A}}", "{{B}}")]), "D", A="a", B="b")[0]
    col.close()
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS, own)
    assert [said(rules, store, one), said(rules, store, two)] == [("b", "f"), ("a", "b")]
    store.close()


def test_a_words_own_recording_is_played_instead_of_a_synthetic_voice(tmp_path):
    col = Collection(str(tmp_path / "c.anki2"))
    model = add_notetype(col, "Vocab", ["Word", "Audio", "Meaning", "Sentence"],
                         [("{{Word}}{{Audio}}", "{{Meaning}}"), ("{{Meaning}}", "{{Sentence}}{{Audio}}")])
    cards = add(col, model, "V", Word="el perro", Audio="[sound:perro.mp3]", Meaning="der Hund",
                Sentence="El perro corre muy rápido por el parque.")
    col.close()
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS)
    short, long = (rules.speak(store.card(c)) for c in cards)
    store.close()
    assert [(p.text, p.media) for p in short.question] == [("el perro", "perro.mp3")]
    assert [p.media for p in long.answer] == ["", "perro.mp3"]  # a sentence is read, then the recording


# Note types shaped like those found in popular shared decks. All content here is made up.

def read(tmp_path, fields, templates, values):
    col = Collection(str(tmp_path / "c.anki2"))
    card = add(col, add_notetype(col, "Shared", fields, templates), "D", **values)[0]
    col.close()
    store = AnkiStore(tmp_path / "c.anki2")
    spoken = Rules(DEFAULTS).speak(store.card(card), default="en")
    store.close()
    return [[(p.text, p.media) for p in side] for side in (spoken.question, spoken.answer)]


def test_an_add_ons_id_field_is_not_read_out(tmp_path):
    question, answer = read(tmp_path, ["Front", "Answer", "Deck ID"],
                            [("{{#Deck ID}}<span hidden>{{Deck ID}}</span>{{/Deck ID}}{{Front}}", "{{Deck ID}}{{Front}}{{Answer}}")],
                            {"Front": "Name a prime", "Answer": "1000003", "Deck ID": "2000000001"})
    assert question == [("Name a prime", "")] and answer == [("1000003", "")]  # a number as answer stays


def test_a_recording_named_after_a_field_stands_in_for_it(tmp_path):
    question, _ = read(tmp_path, ["Word", "Kind", "Word Audio", "Example", "Meaning"],
                       [("{{Word}} {{Kind}} {{Word Audio}} {{Example}}", "{{FrontSide}}<hr>{{Meaning}}")],
                       {"Word": "tree", "Kind": "noun", "Word Audio": "[sound:tree.mp3]",
                        "Example": "The tree is tall.", "Meaning": "a plant"})
    assert question == [("tree", "tree.mp3"), ("noun", ""), ("The tree is tall.", "")]


def test_the_language_of_each_field_is_detected(tmp_path):
    col = Collection(str(tmp_path / "c.anki2"))
    basic = col.models.by_name("Basic")
    pairs = [("el perro corre por el parque", "der Hund läuft durch den Park"),
             ("la casa es muy grande y bonita", "das Haus ist sehr groß und schön"),
             ("quiero una taza de café con leche", "ich möchte eine Tasse Kaffee mit Milch"),
             ("¿dónde está la estación de tren?", "wo ist der Bahnhof, bitte?"),
             ("mañana vamos a la playa con los niños", "morgen gehen wir mit den Kindern an den Strand")]
    cards = [add(col, basic, "Vocab", Front=es, Back=de)[0] for es, de in pairs]
    col.close()
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS)
    detected = Detector(store).fields("Vocab", "Basic")
    spoken = rules.speak(store.card(cards[0]), default="en", detected=detected)
    chosen = rules.speak(store.card(cards[0]), default="en", detected=detected, decks={"Vocab": "en"})
    store.close()
    assert detected == {"Front": "es", "Back": "de"}
    assert (spoken.question[0].lang, spoken.answer[0].lang) == ("es", "de")
    assert chosen.question[0].lang == "en"  # what you set yourself wins


def test_a_hint_in_the_other_language_does_not_change_a_vocabulary_field(tmp_path):
    col = Collection(str(tmp_path / "c.anki2"))
    basic = col.models.by_name("Basic")
    pairs = [("der Hund läuft jeden Morgen durch den Park", "el perro corre por el parque cada mañana"),
             ("das Haus ist wirklich sehr groß und schön", "la casa es muy grande y muy bonita"),
             ("morgen gehen wir mit den Kindern an den Strand", "mañana vamos a la playa con los niños"),
             ("ich möchte bitte eine Tasse Kaffee mit Milch", "quiero una taza de café con leche")] * 6
    hinted = ("der Stuhl (nicht: la mesa que está en la cocina)", "la silla")
    cards = [add(col, basic, "Vocab", Front=de, Back=es)[0] for de, es in pairs + [hinted]]
    col.close()
    store = AnkiStore(tmp_path / "c.anki2")
    data = store.card(cards[-1])
    detected = Detector(store).fields(data.deck, data.notetype, data.fields)
    store.close()
    assert detected == {"Front": "de", "Back": "es"}


def test_too_little_text_stays_undecided():
    detector = Detector(None)
    assert detector.judge(["CPU", "RAM"]) == (None, 0, 0) and detector.judge([]) == (None, 0, 0)


GERMAN = [("Was passiert beim Kochen von Wasser auf einem hohen Berg?",
           "Das Wasser kocht schon bei niedrigerer Temperatur, weil der Luftdruck kleiner ist."),
          ("Warum ist der Himmel am Tag für uns meistens blau?",
           "Das kurzwellige Licht wird in der Luft viel stärker gestreut als das langwellige."),
          ("Wie entsteht eigentlich der Tau am frühen Morgen?",
           "Die Luft kühlt in der Nacht ab und kann dann nicht mehr so viel Wasser halten."),
          ("Weshalb schwimmt ein Stück Eis auf dem Wasser?",
           "Gefrorenes Wasser ist weniger dicht als flüssiges und wird deshalb nach oben gedrückt.")]
ENGLISH = [("What is a rainbow made of?",
            "Sunlight that is split into its colours by the small drops of water in the air."),
           ("Why does bread rise when you bake it with yeast?",
            "The yeast produces a gas which is trapped in the dough and makes it expand.")]


@pytest.mark.parametrize("german", [2, 40])   # cards of each: a deck that is plainly mixed, and one that hides it
def test_a_card_in_another_language_than_its_deck_is_read_in_its_own(tmp_path, german):
    col = Collection(str(tmp_path / "c.anki2"))
    basic = col.models.by_name("Basic")
    cards = [add(col, basic, "Science", Front=front, Back=back)[0] for front, back in GERMAN * german + ENGLISH]
    col.close()
    store, rules = AnkiStore(tmp_path / "c.anki2"), Rules(DEFAULTS)
    detector = Detector(store)

    def languages(card_id):
        data = store.card(card_id)
        spoken = rules.speak(data, default="en", detected=detector.fields(data.deck, data.notetype, data.fields))
        return spoken.question[0].lang, spoken.answer[0].lang

    assert [languages(card) for card in cards[-2:]] == [("en", "en")] * 2
    assert languages(cards[0]) == ("de", "de")
    store.close()


def test_only_cards_with_latin_anatomy_are_rewritten_again():
    assert all(LATIN.search(text) for text in ("Die Vena cava ist groß.", "the jejunum and the ileum"))
    assert not any(LATIN.search(text) for text in ("os quiero mucho", "la vena del brazo", "der Sinus von x"))
