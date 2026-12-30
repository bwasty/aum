"""Keep the Rust crates' embedded copies in sync with their sources (crates.io packages only contain files
inside each crate's folder, so the specs, the phone app and the aumsh help live there as copies).

python3 -I ci/sync_rust_assets.py          # check: exit 1 and list drift
python3 -I ci/sync_rust_assets.py --write  # copy sources over the crate copies
"""
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAIRS = [
    *[(ROOT / "aum/aum-data" / n, ROOT / "rs/aul/data" / n) for n in (
        "TASKS.starter.md", "am.md", "dictionary.md", "grammar.md", "resolution.md", "spec.md",
        "vocabularies.md", "words.md")],
    *[(ROOT / "app" / n, ROOT / "rs/aum/app" / n) for n in (
        "index.html", "app.js", "aum-demo.js", "aum-demo-data.js", "sw.js", "manifest.webmanifest",
        "icon-180.png", "icon-192.png", "icon-512.png")],
    (ROOT / "rs/aul/src/aumsh-help.txt", ROOT / "rs/aumsh/src/aumsh-help.txt"),
]


def main():
    write = "--write" in sys.argv[1:]
    drift = []
    for src, dst in PAIRS:
        if dst.is_file() and filecmp.cmp(src, dst, shallow=False):
            continue
        if write:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        else:
            drift.append(f"{dst.relative_to(ROOT)} differs from {src.relative_to(ROOT)}")
    if drift:
        print("FAIL · rust assets · " + str(len(drift)) + " out of sync (run ci/sync_rust_assets.py --write)")
        print("\n".join(drift))
        return 1
    print(f"OK · rust assets · {len(PAIRS)} in sync" + (" (written)" if write else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
