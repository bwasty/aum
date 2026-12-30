"""Render the Homebrew formula for a release: python3 -I ci/render_formula.py VERSION SHA_ARM SHA_INTEL SHA_SOURCE OUT.
Stdlib only. Used by .github/workflows/release.yml (job `homebrew`); the output goes to bwasty/homebrew-aum."""
import pathlib, re, sys

def render(version, sha_arm, sha_intel, sha_source):
    for s in (sha_arm, sha_intel, sha_source):
        if not re.fullmatch(r"[0-9a-f]{64}", s):
            raise SystemExit(f"render_formula: not a sha256: {s!r}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"render_formula: not a version: {version!r}")
    t = (pathlib.Path(__file__).resolve().parent.parent / "packaging/homebrew/aum.rb.tmpl").read_text()
    out = (t.replace("{{VERSION}}", version).replace("{{SHA_ARM}}", sha_arm)
            .replace("{{SHA_INTEL}}", sha_intel).replace("{{SHA_SOURCE}}", sha_source))
    if "{{" in out:
        raise SystemExit("render_formula: unfilled placeholder")
    return out

if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    pathlib.Path(sys.argv[5]).write_text(render(*sys.argv[1:5]))
