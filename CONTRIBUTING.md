# Contributing to GobSmart

Bug reports and pull requests are welcome. Please do not attach your own collection, card text or
keys to an issue.

## Tests

```sh
docker compose --project-directory . -f deploy/test.yaml run --rm --build test
```

Everything runs from Docker Compose; nothing is installed by hand.

## Keep in step

- `README.md` and `README.de.md`, and both languages of each cookbook in `docs/cookbook/`.
- The shared parts of the files in `deploy/` (`tests/test_deploy.py` checks them).
- German and English in `app/web/i18n.js`.

## Rules

- Test cards and demo cards are written from scratch, never taken from someone's collection or a
  shared deck.
- Sync is tested against a local sync server or a throwaway account.
- Before adding a voice, check its licence and that of the voice it was fine-tuned from
  ([LICENSING.md](LICENSING.md)).

## Licence

Contributions are accepted under the project's licence, [AGPL-3.0-or-later](LICENSE).
