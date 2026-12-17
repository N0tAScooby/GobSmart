# From proof of concept to something others can use

Review of 2026-12-17. Goal: someone else starts it, loads their own cards, and
it works without editing files. One person per installation; serving several
users from one server is not part of this.

**Baseline** to hold while refactoring, on the owner's collection (12,024 cards):
11,295 speakable, 366 image occlusion, 199 without answer text, 163 with a
picture in the question, 1 empty.

## 1. Other people's cards (done 2026-12-17)

Still open: two-language decks without rewriting need a language per field in the
UI; today that takes a `/data/cards.toml`.

| # | Problem | Evidence | Fix |
|---|---|---|---|
| 1.1 | Note types are matched by **name** against the owner's `cards.toml`. | A fresh German or Spanish Anki calls them "Einfach" / "Básico": **every basic card is skipped**. | Derive question and answer from the card template for any note type. `cards.toml` only overrides. |
| 1.2 | Image occlusion is recognised by the English word "occlusion". | A "Bildverdeckung" card is asked aloud as "Lücke", and the answer reads `image-occlusion:rect:left=…`. | Detect it from the field content. |
| 1.3 | Card language is German unless a deck rule says otherwise. | An English collection is read by the German voice, numbers as German words. | Default card language and per-deck language on the settings page. |
| 1.4 | The owner's personal rules are built into the image. | `Dockerfile` copies `app/cards.toml`. | Ship an empty default; overrides live in the data volume. |
| 1.5 | German text is hardcoded. | Cloze gap "Lücke", the undo message in `app.js`, "aus" and voice labels on the settings page. | Move into the per-language strings. |

Test to add first: fresh collections in German, English and Spanish, each with
basic, reversed, cloze and occlusion notes, all handled the same way.

## 2. Getting started

- `.env.example` defaults to a paid provider and a Spanish Piper voice chosen
  for the owner. Make a fresh copy work with no key, or ask on first start.
- `.env.example` sets `DOMAIN`, but Compose reads `SITE_ADDRESS`: following it
  gives no HTTPS. (bug)
- Without AnkiWeb, loading a `.colpkg` means copying it into a container by
  hand. Add upload in the settings page, and `.apkg` import.
- Settings are spread over `.env`, `cards.toml` and the settings page. Keep
  `.env` for secrets and hosting, everything else in the UI.
- A first run should say what is missing (speech, language model, collection)
  instead of showing an empty or silent screen.

## 3. Engineering

- `main.py` is one 500-line function. Split into routes, session/queue and the
  card-to-speech pipeline.
- `app.js` (670 lines) mixes API, audio, voice control and every screen. Split
  into modules.
- Code reaches into `store._lock`; `settings.choices` is mutated at runtime;
  `endpoint("explain")` is a pseudo-language.
- One global review session: two devices take the deck from each other.
- The audio cache only grows. Audio ids live in memory.
- No CI. No JavaScript tests. The browser tests with spoken commands exist only
  as throwaway scripts outside the repository: bring them in.
- The service worker version is raised by hand.
- Deployment, phones and real microphones are untested.

## 4. Before making the repository public

- `PLAN.md` is out of date; decide whether planning files and `CLAUDE.md` ship.
- Add a short contributing guide.

## Suggested order

1. Section 1, with the tests first. This is what "their cards work" means.
2. Section 2.
3. Section 3, starting with CI and the browser tests so the split is safe.
4. Section 4.
