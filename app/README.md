# aum app (PWA)

The AUM chat app as a web app for iPhone, iPad and any browser: open https://bwasty.github.io/aum/app/ in Safari → Share → "Add to Home Screen". No App Store, no fees, nothing expires.

- **Demo mode (offline):** answers like the aum CLI for its offline words (HELP, def WORD, marks, MORE, q). Data is generated from the CLI by the Android build's `gen_demo.py` (privacy-gated public export); this copy is a snapshot.
- **Live mode** (your Mac's `aum ui` over Tailscale) is the next step and not wired up in the browser yet.

Source: the Android prototype's web assets (private dev repo); `manifest.webmanifest`, `sw.js` and the icons are PWA-only.
