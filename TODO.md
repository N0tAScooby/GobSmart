# To do, in this order

1. [x] Detect card languages from a sample of each deck (no setting needed).
2. [x] Docker hardening: networks split so only what Caddy needs is reachable by
       it and only Caddy is exposed; the rest internal. Harden Dockerfiles,
       containers and the Compose setup.
3. [x] Voice cloning with a local model: **feasibility only**. Feasible with Pocket
       TTS (German, English, Spanish, French, Italian, Portuguese). Needs the gated
       weights (Hugging Face account, terms accepted, token), CC BY 4.0; the terms
       forbid cloning without the person's consent. Quality not tested.
4. [ ] Later: French (Pocket "estelle"), Italian ("giovanni"), Portuguese
       ("rafael"): registry entry, local voices, detection.

Open from before: REFACTOR.md sections 2 to 4.

## Approved design (design canvas, rows "Dial + Across the Room")

5. [x] Review history from the collection: streak, daily goal, heatmap data.
6. [x] Three swipe screens: start, decks (drill-down), progress.
7. [x] Review screen: large type, rating dial, deck change screen.
8. [x] Developer info switch for what speech recognition understood.
