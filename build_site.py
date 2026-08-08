#!/usr/bin/env python3
"""Build the *engine* payload into `docs/vendor/` and refresh `docs/build.json`.

This is the cheap half of the site build, and its sibling `build_wheels.py`
is the expensive half -- read that script's module docstring first if you
have not. The split matters because the two builds have wildly different
cost profiles: `build_wheels.py` cross-compiles `pyswisseph` for wasm32
(~310 MB of toolchain, a real C compile) and only needs to run again when
that pin set changes; *this* script wheels up `vedic/` itself -- pure
Python, `pip wheel . --no-deps`, a few seconds -- and must run after *every*
edit to `vedic/` or to anything under `docs/`, because the site serves a
built wheel and a `build.json` digest, neither of which updates itself.

    python build_site.py

Concretely, this script:

  1. Builds `vedic/`'s own wheel (pure Python -- asserts `py3-none-any`,
     since a platform wheel here would mean something leaked a C
     dependency into the engine and micropip could not install it anyway).
  2. Merges that wheel into the manifest `build_wheels.py` already wrote for
     the third-party payload (`pyswisseph` + `tzdata`) -- by recomputing the
     manifest from every `*.whl` actually present in `docs/vendor/`, so
     this script never has to know the third-party wheels' names in
     advance and never clobbers them. Preserves the same content-keyed
     `?v=<sha256[:12]>` cache-busting scheme `build_wheels.py` uses, for the
     same reason: `docs/_headers` marks `vendor/*` immutable for a year, and
     a wheel's filename does not change when its contents do.
  3. Writes `docs/build.json`, a digest of every file actually shipped under
     `docs/` (excluding `build.json` itself, which cannot digest itself).
     The engine version in `pyproject.toml` does not move for a CSS or JS
     fix, so on its own it cannot answer "did my deploy land?" -- this id
     can, because any shipped change moves it.

This script does *not* fetch `pyswisseph`, `tzdata`, or the `.se1`
ephemeris files -- run `python build_wheels.py` first (once; its outputs are
cached on disk and rarely need re-running). This script will refuse to run
if `docs/vendor/` does not exist yet, since that is the clearest sign
`build_wheels.py` has not been run.
"""

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).parent
DOCS = ROOT / "docs"
VENDOR = DOCS / "vendor"

# setuptools stamps the wheel's dist-info files (METADATA, RECORD, WHEEL, the
# copied LICENSE...) with the current time at build time, so two otherwise
# identical `pip wheel .` runs produce byte-different wheels a few seconds
# apart -- which would make the sha256-keyed cache-busting query string in
# wheels.json (and therefore build.json) churn on every re-run even when
# nothing actually changed. `SOURCE_DATE_EPOCH` is the standard reproducible-
# builds escape hatch pip/setuptools/wheel honour for exactly this; pinned to
# a fixed value (not "now") so the wheel this script builds is a pure
# function of `vedic/`'s contents, which is what makes `python build_site.py`
# idempotent when run twice back to back with no source changes.
_REPRODUCIBLE_BUILD_ENV = dict(os.environ, SOURCE_DATE_EPOCH="1700000000")


def run(*args, cwd=None, env=None):
    print("$", " ".join(str(a) for a in args))
    subprocess.run(args, check=True, cwd=cwd, env=env)


def die(msg):
    raise SystemExit(f"build_site.py: {msg}")


# ---------------------------------------------------------------------------
# Step 1: the engine's own wheel.
# ---------------------------------------------------------------------------
def build_engine_wheel():
    if not VENDOR.exists():
        die(
            f"{VENDOR} does not exist -- run `python build_wheels.py` first to "
            "vendor the third-party wasm payload (pyswisseph, tzdata, the .se1 "
            "ephemeris files). This script only builds the engine's own wheel."
        )

    with tempfile.TemporaryDirectory() as tmp:
        stage = pathlib.Path(tmp)
        run(sys.executable, "-m", "pip", "wheel", str(ROOT), "-w", str(stage),
            "--no-deps", "-q", env=_REPRODUCIBLE_BUILD_ENV)
        produced = sorted(stage.glob("*.whl"))
        if len(produced) != 1:
            die(f"expected exactly 1 wheel from `pip wheel .`, got "
                f"{[p.name for p in produced]}")
        wheel = produced[0]

        # The engine is pure Python -- a platform-tagged wheel here would mean
        # something leaked a C dependency into `vedic/` itself (the only C
        # extension this project ships, pyswisseph, is a separate wheel built
        # by build_wheels.py), and micropip could not install it under Pyodide
        # regardless.
        if not wheel.name.endswith("py3-none-any.whl"):
            die(
                f"{wheel.name} is not a pure-Python wheel (py3-none-any) -- "
                "the engine must stay pure Python for micropip to install it "
                "under Pyodide. Check pyproject.toml / setup for anything that "
                "would make this a platform wheel."
            )

        # Drop any previously-built engine wheel (a stale version/hash) before
        # copying the fresh one in, so the manifest step below never lists two
        # engine wheels at once.
        for stale in VENDOR.glob("vedic_chart_generator-*.whl"):
            stale.unlink()

        target = VENDOR / wheel.name
        shutil.copy2(wheel, target)

    print(f"built {target.name} ({target.stat().st_size:,} bytes)")
    return target


# ---------------------------------------------------------------------------
# Step 2: manifest -- merge, don't overwrite.
# ---------------------------------------------------------------------------
def write_manifest():
    """Recompute `docs/wheels.json` from every wheel actually present.

    `build_wheels.py` already wrote this file once, for the third-party
    payload (pyswisseph + tzdata) alone. Recomputing it from a directory
    listing -- rather than appending one entry to the existing JSON -- means
    this script never needs to know those wheels' exact names in advance,
    and can never accidentally clobber or duplicate them: whatever is on
    disk in `docs/vendor/` *is* the manifest, whether it got there via
    build_wheels.py or this script.

    The manifest file itself lives at `docs/wheels.json`, not
    `docs/vendor/wheels.json` -- see `docs/_headers` and build_wheels.py's
    `write_manifest` for why it must live outside the `/vendor/*` immutable
    rule's reach. The wheel entries inside it still point at `vendor/...`.
    """
    wheels = sorted(p.name for p in VENDOR.glob("*.whl"))
    if not wheels:
        die(f"no wheels found in {VENDOR} -- run build_wheels.py and this script")

    entries = []
    for name in wheels:
        digest = hashlib.sha256((VENDOR / name).read_bytes()).hexdigest()[:12]
        entries.append(f'  "vendor/{name}?v={digest}"')

    manifest = DOCS / "wheels.json"
    manifest.write_text("[\n" + ",\n".join(entries) + "\n]\n", encoding="utf-8")
    return manifest, wheels


# ---------------------------------------------------------------------------
# Step 3: build id.
# ---------------------------------------------------------------------------
def write_build_id():
    shipped = sorted(
        p for p in DOCS.rglob("*")
        if p.is_file() and p.name != "build.json"
    )
    digest = hashlib.sha256()
    for path in shipped:
        digest.update(path.relative_to(DOCS).as_posix().encode())
        digest.update(path.read_bytes())
    build = digest.hexdigest()[:8]
    (DOCS / "build.json").write_text(
        json.dumps({"build": build}, indent=2) + "\n", encoding="utf-8"
    )
    return build


def main():
    for required in ("index.html", "app.js", "map-picker.js", "_headers"):
        if not (DOCS / required).exists():
            die(
                f"docs/{required} is missing -- this script only builds the "
                "engine payload (the wheel + the manifest + build.json), it "
                "does not write the page itself."
            )

    wheel = build_engine_wheel()
    manifest, wheels = write_manifest()
    build = write_build_id()

    print("\nwrote:")
    print(f"  docs/vendor/{wheel.name}")
    for name in wheels:
        if name != wheel.name:
            print(f"  docs/vendor/{name}  (unchanged, from build_wheels.py)")
    print(f"  {manifest}")
    print(f"  docs/build.json  (build {build})")


if __name__ == "__main__":
    main()
