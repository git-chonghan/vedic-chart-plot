#!/usr/bin/env python3
"""Build the *third-party* wasm payload into `docs/vendor/`.

This is the expensive, rarely-run half of the site build. Its sibling
`build_site.py` (Phase 5, not written by this script) is the cheap half that
runs on every engine edit: it wheels up `vedic/` itself and appends that one
wheel to the manifest this script writes. Keeping the two apart matters
because their cost profiles are wildly different -- a cold run of *this*
script downloads ~310 MB of Emscripten SDK and compiles a C extension for
wasm32; `build_site.py` should never have to pay that price just because a
rule in `vedic/rasi.py` changed.

Why this script exists at all: running an engine under Pyodide normally
requires every dependency to be a pure-Python (`py3-none-any`) wheel, since
those are the only ones `micropip` can install. `pyswisseph` is not one. It
is a CPython C extension wrapping the Swiss
Ephemeris C library, and neither PyPI nor Pyodide's own package index ships
an emscripten/wasm32 wheel for it. So we cross-compile it ourselves, once,
and vendor the result -- the same way a native project vendors a prebuilt
binary dependency rather than asking every user's machine to build it.

Three things get vendored here, and each has a reason it can't just be
`pip install`ed at page-load time by micropip:

  1. `pyswisseph`, cross-compiled for wasm32 (see below -- this is the hard
     part and the reason this file is long).
  2. `tzdata`, because `vedic/timeutil.py` needs `zoneinfo` to resolve
     historical UTC offsets correctly, and Pyodide's minimal runtime does
     not bundle the IANA database. It's a plain `py2.py3-none-any` wheel,
     so this part is easy -- fetched straight from PyPI.
  3. The `.se1` Swiss Ephemeris data files. Per CLAUDE.md rule 1: with no
     `.se1` files present, `swe.calc_ut(..., FLG_SWIEPH)` *silently* falls
     back to the lower-precision Moshier ephemeris -- no exception, no
     `serr` -- and the only tell is a cleared SWIEPH bit in `rflags`. That
     failure mode is worse than a crash: it produces a plausible-looking
     chart that is wrong by up to 41" on the true node. Shipping 1.71 MiB
     of data is a trivial price to never hit that path.

## The pyswisseph cross-build, and why every pin here is load-bearing

The wheel's platform ABI tag is fixed by the exact Pyodide/Emscripten pair
it was compiled against, and the site's Pyodide runtime is pinned too (in
Phase 5's `docs/index.html`, not this file). If those two pins drift apart,
the wheel that this script produces is rejected by micropip at *page load*
time with a `ValueError` -- a much later and more confusing place to
discover a version mismatch than a build-time assertion. Hence: assert
every pin here, loudly, before doing anything expensive.

  - `pyodide-build==0.39.0` (PyPI): the cross-compiler driver.
  - xbuildenv `0.27.7`: Pyodide's own build-time environment (headers,
    stdlib stubs, the sysconfig for the *target* CPython-in-wasm). This
    must match the Pyodide runtime version the site actually loads.
  - emsdk `3.1.58`: the Emscripten toolchain xbuildenv 0.27.7 was itself
    built against. `pyodide xbuildenv install-emscripten` pins this
    automatically from the xbuildenv's own manifest; we still assert it,
    because a stale global emsdk install can otherwise shadow it.

  - **`USE_LEGACY_PLATFORM=1`, exported before `pyodide build` runs.**
    This is the one someone will "clean up" someday because it looks like
    dead legacy cruft, so: without it, pyodide-build 0.39.0 tags the wheel
    `pyemscripten_<abi>_wasm32`. That tag is not a typo or a downgrade --
    it is simply not one Pyodide 0.27.7's bundled micropip (0.9.0)
    recognises. The build *succeeds*, the wheel *looks* fine, and it fails
    only at install time in the browser with:
    `ValueError: Wheel was built with Emscripten vpyemscripten.2024.0 but
    Pyodide was built with Emscripten v3.1.58`
    -- an error that does not mention this flag anywhere. With the flag
    set, the tag comes out `pyodide_2024_0_wasm32`, matching what real
    packages in this xbuildenv's own lock file use. Step 5 below re-checks
    this at build time specifically so this mistake is caught here, not
    after a deploy.

  - `pyswisseph` git tag `v2.10.03.2` (== PyPI version `2.10.3.2`; the tag
    spells the third component with a leading zero, the version does not).
    **PyPI ships no sdist for this version**, only prebuilt CPython
    wheels -- there is no source archive `pip` or `pyodide build` could
    compile from. It must come from git.
  - Submodules, initialised recursively. `libswe` (the actual Swiss
    Ephemeris C core) and `swephelp` (plus a vendored sqlite3 amalgamation)
    are submodules of the pyswisseph repo, not part of it. Skip the
    submodule checkout and there is nothing for the compiler to compile --
    `pyswisseph.c` alone does not build.

No patches to the C sources are needed -- they depend on nothing beyond
libc/libm, both of which Emscripten provides.

## Caching strategy

A cold run pays for two independent expensive things: the ~310 MB xbuildenv
+ emsdk download/install, and the wasm compile itself (~29 s warm, more
cold). Both are cached on disk and both are skipped on a re-run unless
`--force` is passed or the on-disk state doesn't match the pins above:

  - `.build-venv/`       -- this script's own tool venv (pyodide-build).
  - `.pyodide-xbuildenv/` -- the xbuildenv + emsdk install (per .gitignore,
    intentionally project-local rather than the global platformdirs cache,
    so `--force` / deleting this directory is a complete, predictable
    reset with no hidden global state left behind).
  - `docs/vendor/*.whl`, `docs/vendor/ephe/*.se1` -- the final artifacts.
    If they exist, match the pinned name and the expected byte count,
    the corresponding fetch/build step is skipped entirely.

    python build_wheels.py            # build, reusing whatever is cached
    python build_wheels.py --force    # rebuild/re-fetch everything
"""

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).parent
DOCS = ROOT / "docs"
VENDOR = DOCS / "vendor"
EPHE_DIR = VENDOR / "ephe"

BUILD_VENV = ROOT / ".build-venv"
XBUILDENV_PATH = ROOT / ".pyodide-xbuildenv"
SRC_DIR = BUILD_VENV / "src" / "pyswisseph"  # inside .build-venv/ so it
WHEEL_STAGE = BUILD_VENV / "wheelout"        # rides the existing .gitignore
                                              # entry without touching it.

# ---------------------------------------------------------------------------
# Pins. Every one of these is explained in the module docstring above; do
# not bump one without reading it, and do not bump one without bumping the
# rest of the set it belongs with.
# ---------------------------------------------------------------------------
PYODIDE_BUILD_VERSION = "0.39.0"     # cross-compiler driver, from PyPI
XBUILDENV_VERSION = "0.27.7"         # must match the site's Pyodide runtime
EMSDK_VERSION = "3.1.58"             # pinned by xbuildenv 0.27.7 itself

PYSWISSEPH_REPO = "https://github.com/astrorigin/pyswisseph.git"
PYSWISSEPH_TAG = "v2.10.03.2"        # no sdist on PyPI for this version
PYSWISSEPH_VERSION = "2.10.3.2"      # == tag, PyPI-normalised spelling

WHEEL_PLATFORM_TAG = "pyodide_2024_0_wasm32"  # the USE_LEGACY_PLATFORM tag
EXPECTED_WHEEL_NAME = (
    f"pyswisseph-{PYSWISSEPH_VERSION}-cp312-cp312-{WHEEL_PLATFORM_TAG}.whl"
)
EXPECTED_WHEEL_SIZE_APPROX = 556 * 1024  # ~556 KiB; reported, not asserted

# Astro.com's own ftp server 404s now; its readme points here instead.
# aloistr/swisseph mirrors the same .se1 files under ephe/. We deliberately
# do NOT fetch seas_18.se1 (asteroids) -- the classical grahas don't use it,
# and it would be dead weight on every page load.
EPHE_BASE_URL = "https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/"
EPHE_FILES = {
    "sepl_18.se1": 484_061,     # Sun + Mercury..Pluto, 1801-2400 CE
    "semo_18.se1": 1_304_771,  # Moon, same range
}

TZDATA_VERSION = "2026.3"
TZDATA_WHEEL = f"tzdata-{TZDATA_VERSION}-py2.py3-none-any.whl"
TZDATA_SIZE = 348_168


def run(*args, cwd=None, env=None):
    print("$", " ".join(str(a) for a in args))
    subprocess.run(args, check=True, cwd=cwd, env=env)


def run_bash(script, cwd=None):
    print(f"$ bash -c {script!r}" if len(script) < 120 else "$ bash -c <script>")
    subprocess.run(["bash", "-c", script], check=True, cwd=cwd)


def die(msg):
    raise SystemExit(f"build_wheels.py: {msg}")


# ---------------------------------------------------------------------------
# Step: tool venv (pyodide-build itself)
# ---------------------------------------------------------------------------
def ensure_build_venv():
    pip = BUILD_VENV / "bin" / "pip"
    if not pip.exists():
        run(sys.executable, "-m", "venv", str(BUILD_VENV))
        run(str(pip), "install", "-q", "--upgrade", "pip")

    installed = _pip_show_version(pip, "pyodide-build")
    if installed != PYODIDE_BUILD_VERSION:
        run(str(pip), "install", "-q", f"pyodide-build=={PYODIDE_BUILD_VERSION}")
        installed = _pip_show_version(pip, "pyodide-build")

    assert_pin("pyodide-build version", installed, PYODIDE_BUILD_VERSION)
    return BUILD_VENV / "bin" / "pyodide"


def _pip_show_version(pip, package):
    result = subprocess.run(
        [str(pip), "show", package], capture_output=True, text=True
    )
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        if line.startswith("Version:"):
            return line.split(":", 1)[1].strip()
    return None


def assert_pin(label, actual, expected):
    if actual != expected:
        die(
            f"pin mismatch on {label}: expected {expected!r}, found {actual!r}. "
            "This project's whole correctness story for the wasm build rests "
            "on this exact pin -- see the module docstring before changing it."
        )


# ---------------------------------------------------------------------------
# Step: xbuildenv + emsdk
# ---------------------------------------------------------------------------
def xbuildenv_ready():
    version_dir = XBUILDENV_PATH / XBUILDENV_VERSION
    installed_marker = version_dir / ".installed"
    emsdk_env = version_dir / "emsdk" / "emsdk_env.sh"
    emscripten_version_file = version_dir / ".emscripten-version"
    if not (installed_marker.exists() and emsdk_env.exists()):
        return False
    if not emscripten_version_file.exists():
        return False
    return emscripten_version_file.read_text().strip() == EMSDK_VERSION


def install_xbuildenv(pyodide, force):
    if not force and xbuildenv_ready():
        print(f"xbuildenv {XBUILDENV_VERSION} + emsdk {EMSDK_VERSION} already "
              f"installed at {XBUILDENV_PATH}, skipping.")
        return

    args = [str(pyodide), "xbuildenv", "install", XBUILDENV_VERSION,
            "--path", str(XBUILDENV_PATH)]
    if force:
        args.append("--force")
    run(*args)

    run(str(pyodide), "xbuildenv", "install-emscripten",
        "--version", EMSDK_VERSION, "--path", str(XBUILDENV_PATH),
        *(["--force"] if force else []))

    if not xbuildenv_ready():
        die(
            f"xbuildenv install reported success but {XBUILDENV_PATH} does not "
            "look installed (missing .installed marker, emsdk_env.sh, or "
            "emscripten version mismatch). Inspect that directory directly."
        )

    result = subprocess.run(
        [str(pyodide), "xbuildenv", "version", "--path", str(XBUILDENV_PATH)],
        capture_output=True, text=True, check=True,
    )
    assert_pin("xbuildenv version", result.stdout.strip(), XBUILDENV_VERSION)


# ---------------------------------------------------------------------------
# Step: pyswisseph source (git clone + submodules)
# ---------------------------------------------------------------------------
def source_ready():
    if not (SRC_DIR / ".git").exists():
        return False
    if not (SRC_DIR / "libswe" / "swephexp.h").exists():
        return False  # submodule not checked out -> no C sources to compile
    tag = _git_describe(SRC_DIR)
    return tag == PYSWISSEPH_TAG


def _git_describe(repo):
    result = subprocess.run(
        ["git", "-C", str(repo), "describe", "--tags", "--exact-match"],
        capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def prepare_source(force):
    if not force and source_ready():
        print(f"pyswisseph source already at tag {PYSWISSEPH_TAG} with "
              f"submodules, skipping clone.")
        return

    if SRC_DIR.exists():
        shutil.rmtree(SRC_DIR)
    SRC_DIR.parent.mkdir(parents=True, exist_ok=True)

    run("git", "clone", PYSWISSEPH_REPO, str(SRC_DIR))
    run("git", "-C", str(SRC_DIR), "checkout", PYSWISSEPH_TAG)
    run("git", "-C", str(SRC_DIR), "submodule", "update", "--init", "--recursive")

    tag = _git_describe(SRC_DIR)
    assert_pin("pyswisseph git tag", tag, PYSWISSEPH_TAG)
    if not (SRC_DIR / "libswe" / "swephexp.h").exists():
        die(
            "submodule checkout did not produce libswe/swephexp.h -- the "
            "'libswe' submodule (the actual Swiss Ephemeris C core) did not "
            "come down. Without it there are no C sources to compile."
        )


# ---------------------------------------------------------------------------
# Step: the cross-compile itself
# ---------------------------------------------------------------------------
def final_wheel_path():
    return VENDOR / EXPECTED_WHEEL_NAME


def build_wheel(pyodide, force):
    target = final_wheel_path()
    if not force and target.exists():
        print(f"{target.name} already present ({target.stat().st_size:,} "
              f"bytes), skipping build.")
        return target

    if WHEEL_STAGE.exists():
        shutil.rmtree(WHEEL_STAGE)
    WHEEL_STAGE.mkdir(parents=True)

    emsdk_env_sh = XBUILDENV_PATH / XBUILDENV_VERSION / "emsdk" / "emsdk_env.sh"
    if not emsdk_env_sh.exists():
        die(f"expected {emsdk_env_sh} to exist after xbuildenv install")

    # USE_LEGACY_PLATFORM=1 is the single most important line in this
    # script -- see the module docstring for exactly what breaks without
    # it. It has to be a real shell `export`, and emsdk_env.sh has to be
    # `source`d (not just have its bin/ prepended), because it also sets
    # EMSDK/EMSDK_NODE/etc. that the emscripten toolchain looks up by name.
    script = (
        f"set -euo pipefail\n"
        f'source "{emsdk_env_sh}"\n'
        f"export USE_LEGACY_PLATFORM=1\n"
        f'"{pyodide}" build -o "{WHEEL_STAGE}" '
        f'--xbuildenv-path "{XBUILDENV_PATH}"\n'
    )
    run_bash(script, cwd=SRC_DIR)

    produced = sorted(WHEEL_STAGE.glob("*.whl"))
    if len(produced) != 1:
        die(f"expected exactly 1 wheel in {WHEEL_STAGE}, got {[p.name for p in produced]}")
    wheel = produced[0]

    # This is the check that catches a missing/mistyped USE_LEGACY_PLATFORM
    # at build time instead of at page-load time in the browser -- see the
    # module docstring.
    if WHEEL_PLATFORM_TAG not in wheel.name:
        die(
            f"built wheel {wheel.name} does not carry platform tag "
            f"{WHEEL_PLATFORM_TAG!r}. This is almost certainly a missing "
            "USE_LEGACY_PLATFORM=1 -- the wheel would install-fail in the "
            "browser with a Wheel-was-built-with-Emscripten ValueError. "
            "See the module docstring."
        )
    if wheel.name != EXPECTED_WHEEL_NAME:
        die(
            f"built wheel is named {wheel.name!r}, expected "
            f"{EXPECTED_WHEEL_NAME!r}. Check the PYSWISSEPH_VERSION pin "
            "against the git tag actually checked out."
        )

    VENDOR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(wheel, target)
    print(f"built {target.name} ({target.stat().st_size:,} bytes, "
          f"~{EXPECTED_WHEEL_SIZE_APPROX:,} expected)")
    return target


# ---------------------------------------------------------------------------
# Step: .se1 ephemeris data
# ---------------------------------------------------------------------------
def download(url, dest, expected_size, label):
    if dest.exists() and dest.stat().st_size == expected_size:
        print(f"{label} already present at {dest} ({expected_size:,} bytes), skipping.")
        return
    print(f"fetching {label} from {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = resp.read()
    except urllib.error.URLError as exc:
        die(f"failed to download {label} from {url}: {exc}")

    actual_size = len(data)
    if actual_size != expected_size:
        # A truncated ephemeris file is exactly the kind of failure that
        # would silently degrade every chart -- fail loudly, don't write it.
        die(
            f"{label}: downloaded {actual_size:,} bytes from {url}, "
            f"expected exactly {expected_size:,}. Refusing to write a "
            "possibly-truncated/corrupt file. Check the URL and re-run."
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    tmp.replace(dest)
    print(f"  ok: {dest} ({actual_size:,} bytes)")


def fetch_ephe(force):
    EPHE_DIR.mkdir(parents=True, exist_ok=True)
    for name, size in EPHE_FILES.items():
        dest = EPHE_DIR / name
        if force and dest.exists():
            dest.unlink()
        download(EPHE_BASE_URL + name, dest, size, f"ephemeris file {name}")


# ---------------------------------------------------------------------------
# Step: tzdata pure-Python wheel
# ---------------------------------------------------------------------------
def fetch_tzdata(force):
    dest = VENDOR / TZDATA_WHEEL
    if force and dest.exists():
        dest.unlink()
    if dest.exists() and dest.stat().st_size == TZDATA_SIZE:
        print(f"{TZDATA_WHEEL} already present, skipping.")
        return

    # Resolved via PyPI's JSON API rather than a hardcoded files.pythonhosted
    # URL, since those URLs are content-hash-keyed and not stable across
    # tzdata's own release history.
    api_url = f"https://pypi.org/pypi/tzdata/{TZDATA_VERSION}/json"
    try:
        with urllib.request.urlopen(api_url, timeout=30) as resp:
            meta = json.load(resp)
    except (urllib.error.URLError, json.JSONDecodeError) as exc:
        die(f"failed to resolve tzdata {TZDATA_VERSION} download URL via PyPI: {exc}")

    wheel_url = None
    for entry in meta.get("urls", []):
        if entry.get("packagetype") == "bdist_wheel" and entry["filename"] == TZDATA_WHEEL:
            wheel_url = entry["url"]
            break
    if wheel_url is None:
        die(f"PyPI metadata for tzdata=={TZDATA_VERSION} does not list {TZDATA_WHEEL}")

    download(wheel_url, dest, TZDATA_SIZE, "tzdata wheel")

    if not dest.name.endswith("py2.py3-none-any.whl"):
        die(f"{dest.name} is not a pure-Python wheel; micropip cannot install it")


# ---------------------------------------------------------------------------
# Step: manifest
# ---------------------------------------------------------------------------
def write_manifest():
    # Follows the sibling project's build_site.py's pattern exactly: docs/_headers
    # marks vendor/* immutable for a year, and a wheel's filename does not
    # change when its contents do (pyswisseph's tag is fixed by its git tag,
    # tzdata's by its upstream release) -- so without a content-keyed query
    # string, anyone who loaded the site before this file changed would stay
    # pinned to the stale copy indefinitely. The query string busts the
    # cache while leaving the path (and therefore the wheel name micropip
    # parses) intact.
    #
    # The manifest itself lives at docs/wheels.json, *outside* docs/vendor/ --
    # not vendor/wheels.json -- so /vendor/* 's immutable rule in docs/_headers
    # cannot match it (Cloudflare Pages appends the headers of every matching
    # rule rather than letting a more specific one override, so a nested
    # no-cache rule would ship "immutable" and "no-cache" on the same
    # response). Only this file's own path may govern its caching. The wheel
    # entries inside it still point at vendor/... -- only the manifest's own
    # location moved.
    wheels = sorted(p.name for p in VENDOR.glob("*.whl"))
    entries = []
    for name in wheels:
        digest = hashlib.sha256((VENDOR / name).read_bytes()).hexdigest()[:12]
        entries.append(f'  "vendor/{name}?v={digest}"')

    manifest = DOCS / "wheels.json"
    manifest.write_text("[\n" + ",\n".join(entries) + "\n]\n", encoding="utf-8")
    return manifest, wheels


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--force", action="store_true",
        help="rebuild/re-fetch everything, ignoring on-disk caches",
    )
    args = parser.parse_args()

    pyodide = ensure_build_venv()
    install_xbuildenv(pyodide, args.force)
    prepare_source(args.force)
    wheel = build_wheel(pyodide, args.force)
    fetch_ephe(args.force)
    fetch_tzdata(args.force)
    manifest, wheels = write_manifest()

    print("\nwrote:")
    print(f"  {wheel}")
    for name in EPHE_FILES:
        print(f"  {EPHE_DIR / name}")
    for name in wheels:
        if name != wheel.name:
            print(f"  {VENDOR / name}")
    print(f"  {manifest}")


if __name__ == "__main__":
    main()
