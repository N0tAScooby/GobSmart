"""python -m gobsmart.cli demo | import FILE.colpkg | pregen [--days N] [--max-chars N] [--dry-run]
    | export-audio [--since DAYS] > FILE.tar | import-audio [--use-settings] < FILE.tar

pregen talks to the running app: use `docker compose exec app ...`. --days -1 means every card."""

import sys
import time
from pathlib import Path

import httpx

from anki._backend import RustBackend
from anki.collection import Collection

from .config import Settings, load_token


def target(settings: Settings) -> Path:
    path = settings.collection_path
    if path.exists():
        raise SystemExit(f"A collection already exists at {path}. Nothing was changed.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def import_package(package: Path, settings: Settings) -> int:
    if not package.is_file():
        raise SystemExit(f"No such file: {package}")
    path = target(settings)
    RustBackend().import_collection_package(
        col_path=str(path), backup_path=str(package),
        media_folder=str(path.with_suffix(".media")), media_db=str(path.with_suffix(".media.db2")),
    )
    col = Collection(str(path))
    count = col.card_count()
    col.close()
    return count


DEMO = [
    ("Demo::Deutsch", "Wie viele Millisekunden hat ein kleines Kästchen bei 25 mm/s?", "40 Millisekunden"),
    ("Demo::Deutsch", "Was ist die Hauptstadt von Australien?", "Canberra"),
    ("Demo::Deutsch", "Welche Farben mischt man für Grün?", "<ul><li>Blau</li><li>Gelb</li></ul>"),
    ("Demo::Deutsch", "Was zeigt dieses Bild? <img src=\"missing.png\">", "Wird übersprungen"),
    ("Demo::Deutsch", "Wofür steht die Abkürzung PWA?", "Progressive Web App"),
    ("Demo::Spanisch", "der Hund", "el perro"),
    ("Demo::Spanisch", "das Haus", "la casa"),
]


def demo(settings: Settings) -> int:
    col = Collection(str(target(settings)))
    basic = col.models.by_name("Basic")
    for deck, front, back in DEMO:
        note = col.new_note(basic)
        note["Front"], note["Back"] = front, back
        col.add_note(note, col.decks.id(deck))
    count = col.card_count()
    col.close()
    return count


def pregen(settings: Settings, args: list):
    body = {"dry_run": "--dry-run" in args}
    for flag, key in (("--days", "days"), ("--max-chars", "max_chars")):
        if flag in args:
            body[key] = int(args[args.index(flag) + 1])
    client = httpx.Client(base_url="http://127.0.0.1:8000/api", timeout=None,
                          headers={"Authorization": f"Bearer {load_token(settings)}"})
    status = client.post("/pregen", json=body).raise_for_status().json()
    while status.get("running") and not body["dry_run"]:
        time.sleep(3)
        status = client.get("/pregen").json()
        print(status, flush=True)
    print(status)


def audio_transfer(settings: Settings, export: bool, args: list):
    from .state import State
    from .transfer import export_archive, import_archive
    state = State(settings.data_dir / "gobsmart.db")
    if export:
        since = float(args[args.index("--since") + 1]) if "--since" in args else 0
        print(export_archive(settings, state, sys.stdout.buffer, since), file=sys.stderr)
        return
    result = import_archive(settings, state, sys.stdin.buffer, "--use-settings" in args)
    print(result)
    if result["rules"] == "kept":
        print("The card rules here differ and were kept. If audio is missing, import again with --use-settings.")
    if result["choices"] or result["rules"] == "taken":
        print("Settings from the other side were taken over: restart the app (docker compose restart app).")


def main():
    settings = Settings.from_env()
    match sys.argv[1:]:
        case ["demo"]:
            print(f"Demo collection created: {demo(settings)} cards")
        case ["pregen", *args]:
            pregen(settings, args)
        case ["export-audio", *args]:
            audio_transfer(settings, True, args)
        case ["import-audio", *args]:
            audio_transfer(settings, False, args)
        case ["import", file]:
            print(f"Imported {import_package(Path(file), settings)} cards")
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
