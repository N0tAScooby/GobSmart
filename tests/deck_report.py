"""What GobSmart makes of real decks you downloaded yourself. They are never committed.

    docker compose run --rm -v "$PWD/test_decks:/decks:ro" test python tests/deck_report.py [--samples N]
"""

import collections
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from anki.collection import Collection, ImportAnkiPackageRequest  # noqa: E402

from gobsmart.cards import Rules, Skip  # noqa: E402
from gobsmart.detect import Detector  # noqa: E402
from gobsmart.speakable import speakable  # noqa: E402
from gobsmart.store import AnkiStore  # noqa: E402


def report(package: Path, samples: int):
    path = Path(tempfile.mkdtemp()) / "c.anki2"
    col = Collection(str(path))
    col.import_anki_package(ImportAnkiPackageRequest(package_path=str(package)))
    ids = col.find_cards("")
    col.close()
    store, rules = AnkiStore(path), Rules(Path("cards.toml"))
    detector, languages = Detector(store), {}
    reasons, types, spoken = collections.Counter(), collections.Counter(), []
    lengths, errors = [], collections.Counter()
    for card_id in ids:
        try:
            data = store.card(card_id)
            languages.setdefault(data.notetype, detector.fields(data.deck, data.notetype))
            found = detector.fields(data.deck, data.notetype,
                                    {name: data.fields.get(name, "") for name in data.question_fields + data.answer_fields})
            result = rules.speak(data, formulas=True, default="en", detected=found)
        except Exception as error:
            errors[f"{type(error).__name__}: {error}"[:120]] += 1
            continue
        types[data.notetype] += 1
        if isinstance(result, Skip):
            reasons[result.reason] += 1
        else:
            reasons["speakable"] += 1
            sides = [" | ".join(p.text or "(recording)" for p in side) for side in (result.question, result.answer)]
            lengths.append(len(sides[0]) + len(sides[1]))
            spoken.append((data.notetype, data.ord, *sides))
    print(f"\n=== {package.stem}: {len(ids)} cards, {dict(reasons)}")
    print("    note types:", dict(types.most_common(5)))
    print("    detected:", {kind: {f: l for f, l in found.items()} for kind, found in list(languages.items())[:4]})
    if errors:
        print("    ERRORS:", dict(errors.most_common(3)))
    if lengths:
        lengths.sort()
        print(f"    characters per card: median {lengths[len(lengths) // 2]}, longest {lengths[-1]}")
    for notetype, ord_, question, answer in random.Random(1).sample(spoken, min(samples, len(spoken))):
        print(f"    [{notetype} #{ord_}] Q: {speakable(question, 'en')[:220]!r}\n        A: {speakable(answer, 'en')[:220]!r}")
    store.close()


if __name__ == "__main__":
    wanted = int(sys.argv[sys.argv.index("--samples") + 1]) if "--samples" in sys.argv else 2
    for package in sorted(Path("/decks").glob("*.apkg")):
        try:
            report(package, wanted)
        except Exception as error:
            print(f"\n=== {package.stem}: FAILED {type(error).__name__}: {error}"[:300])
