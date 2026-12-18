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

## Small machines (requested 2026-12-18)

9. [x] Memory-aware local speech: detect the real limit (cgroup, MemAvailable), keep one model
       loaded and unload it when another language or voice is asked for, sort pre-generation
       by language so each model loads once, pause it while a session is running. Detected
       automatically; the owner can override it (settings page and `.env`) when the machine
       is judged too weak by mistake. Test it here.
10. [x] Transfer generated audio (and the rewrites it depends on) between installations, so a
       strong machine can make it and a small one only plays it.
11. [x] Move generated audio from the settings page (download, import).
12. [x] Deployment files instead of one compose.yaml; cookbooks; READMEs with contents and links.
13. [ ] Later, if wanted: build the images in GitHub Actions and publish them on ghcr.
