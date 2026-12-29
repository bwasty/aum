# aum app (PWA)

The AUM chat app as a web app for iPhone, iPad and any browser: open https://bwasty.github.io/aum/app/ in Safari → Share → "Add to Home Screen". No App Store, no fees, nothing expires.

- **Demo mode (offline):** answers like the aum CLI for its offline words (HELP, def WORD, marks, MORE, q). Data is generated from the CLI by the Android build's `gen_demo.py` (privacy-gated public export); this copy is a snapshot.
- **Live mode** is not available from this public page by design: the live app is served by your own Mac's `aum ui` over Tailscale (same origin, tailnet only). This copy always runs in demo mode.

Source: the same files ship in the skill as `aum/app/`, which the Workbench (`aum ui` in the Python release) or `aum serve` (Rust; started by `aum ui`) serves at `/app/` for live mode (see the root README: Tailscale on its own https port, `AUM_UI_ALLOW_HOST`). `manifest.webmanifest`, `sw.js` and the icons are PWA-only.
