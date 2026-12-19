import sys
from pathlib import Path

import pytest
from anki.collection import Collection

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app") if (ROOT / "app").is_dir() else str(ROOT))

from gobsmart.config import Settings  # noqa: E402

CONFIG = ROOT / "tests" / "cards.toml"
DEFAULTS = next(p for p in (ROOT / "app" / "cards.toml", ROOT / "cards.toml") if p.exists())
TOKEN = "t" * 32


def add_notetype(col, name, fields, templates):
    model = col.models.new(name)
    for field in fields:
        col.models.add_field(model, col.models.new_field(field))
    for i, (front, back) in enumerate(templates):
        template = col.models.new_template(f"Card {i + 1}")
        template["qfmt"], template["afmt"] = front, back
        col.models.add_template(model, template)
    col.models.add(model)
    return col.models.by_name(name)


def add(col, model, deck, **fields):
    note = col.new_note(model)
    for name, value in fields.items():
        note[name] = value
    col.add_note(note, col.decks.id(deck))
    return [c.id for c in note.cards()]


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, app_token=TOKEN, cards_config=CONFIG,
                    tts_base_url="http://tts.invalid/v1", tts_api_key="k", tts_model="m",
                    tts_voices={"de": "vd", "es": "ve", "en": ""}, ui_lang="de")


@pytest.fixture
def collection(settings):
    """Synthetic notes shaped like the real note types. No real card content."""
    settings.collection_path.parent.mkdir(parents=True)
    col = Collection(str(settings.collection_path))
    basic = add_notetype(col, "Basic_", ["Context", "Front", "Back", "Link"],
                         [("{{Context}} {{Front}}", "{{Back}} {{Link}}")])
    both = add_notetype(col, "Vocabulary with hint", ["Deutsch", "Spanisch", "Beispiel", "AudioS", "BildD"],
                        [("{{Deutsch}} {{BildD}}", "{{Spanisch}}"), ("{{Spanisch}} {{AudioS}}", "{{Deutsch}}")])
    occlusion = add_notetype(col, "Image Occlusion Enhanced", ["Header", "Image"], [("{{Image}}", "{{Header}}")])
    ids = {
        "image": add(col, basic, "T", Front='Auswertung? <img src="ecg.png">', Back="Infarkt")[0],
        "context_image": add(col, basic, "T", Context='<img src="x.png">', Front="Lagetyp?", Back="Steiltyp")[0],
        "occlusion": add(col, occlusion, "T", Header="Herz", Image='<img src="h.png">')[0],
        "formula": add(col, basic, "T", Front="Summe?", Back=r"\(n+1\)")[0],
        "picture_answer": add(col, basic, "T", Front="Skizze?", Back='<img src="s.png">')[0],
        "plain": add(col, basic, "T", Context="Kopf", Front="Frage <b>eins</b>",
                     Back='<ul><li>A</li><li>B</li></ul><a href="http://x.y">http://x.y</a>', Link="http://x.y")[0],
        "plain2": add(col, basic, "T", Front="Frage zwei", Back="Antwort")[0],
    }
    ids["to_es"], ids["to_de"] = add(col, both, "T", Deutsch="der Hund", Spanisch="el perro",
                                     Beispiel="El perro corre.", AudioS="[sound:perro.mp3]",
                                     BildD='<img src="dog.png">')
    config = col.decks.config_dict_for_deck_id(col.decks.id("T"))
    config["new"]["perDay"] = 100
    col.decks.update_config(config)
    col.close()
    settings.collection_path.with_suffix(".media").mkdir(exist_ok=True)
    (settings.collection_path.with_suffix(".media") / "perro.mp3").write_bytes(b"ID3-recording")
    return ids
