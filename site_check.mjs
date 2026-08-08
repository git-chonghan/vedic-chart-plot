// Exercises the real Pyodide path end to end: installs the vendored wheels
// with micropip, writes the .se1 ephemeris data files into the Pyodide FS
// exactly as docs/app.js does, runs the exact BRIDGE source lifted out of
// app.js, and casts a chart. No browser required (browser_check.mjs covers
// that separately).
//
// This is the only check that proves the *browser* build actually works --
// tests/test_site.py runs the same bridge under native CPython, which
// catches logic drift but is blind to a broken wheel, a micropip install
// failure, or anything about the Pyodide virtual filesystem.
//
// It also (a) asserts the rflags guard in vedic/ephemeris.py is genuinely
// live in the wasm build -- both that a real cast does NOT trip it (positive
// case) and that an empty ephe dir DOES trip it (negative case) -- and
// (b) compares the browser-side SVG/Markdown output against the exact same
// chart cast under native CPython, byte for byte.
//
//     npm install && node site_check.mjs
//
// Needs network on first run (Pyodide fetches its runtime/micropip from the
// CDN via the `pyodide` npm package's own bootstrap).

import { loadPyodide } from "pyodide";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const DOCS = path.join(ROOT, "docs");
const EPHE_DIR = path.join(DOCS, "vendor", "ephe");

const problems = [];
const fail = (msg) => { problems.push(msg); console.error("FAIL: " + msg); };

// ── pin check ────────────────────────────────────────────────────────────────
// The vendored pyswisseph wheel is tagged pyodide_2024_0_wasm32, welded to
// the exact Pyodide/Emscripten pair build_wheels.py cross-compiled it
// against. Read the pin out of app.js at runtime rather than hardcoding it
// here too -- two copies of a load-bearing version number is how they drift.
const appJs = fs.readFileSync(path.join(DOCS, "app.js"), "utf8");

const pinMatch = appJs.match(/PYODIDE_VERSION\s*=\s*"([\d.]+)"/);
if (!pinMatch) {
  console.error("FATAL: no PYODIDE_VERSION pin found in docs/app.js");
  process.exit(1);
}
const PINNED_VERSION = pinMatch[1];

const installedVersion = JSON.parse(
  fs.readFileSync(path.join(ROOT, "node_modules", "pyodide", "package.json"), "utf8")
).version;

if (installedVersion !== PINNED_VERSION) {
  console.error(
    `FATAL: docs/app.js pins Pyodide ${PINNED_VERSION} but the installed ` +
    `node_modules/pyodide is ${installedVersion} -- run ` +
    `\`npm install pyodide@${PINNED_VERSION}\`. The vendored pyswisseph wheel ` +
    `is welded to this exact Pyodide/Emscripten pair (see CLAUDE.md's ` +
    `"Website" section); any other version makes micropip reject it with a ` +
    `version-mismatch ValueError.`
  );
  process.exit(1);
}
console.log(`pyodide pin OK: app.js and node_modules/pyodide both ${PINNED_VERSION}`);

const bridgeMatch = appJs.match(/const BRIDGE = `([\s\S]*?)`;/);
if (!bridgeMatch) {
  console.error("FATAL: BRIDGE template literal not found in docs/app.js");
  process.exit(1);
}
const BRIDGE = bridgeMatch[1];

const wheelsManifest = JSON.parse(
  fs.readFileSync(path.join(DOCS, "vendor", "wheels.json"), "utf8")
);

const SPEC = {
  date: "1990-05-17", time: "06:45",
  latitude: "28.6139", longitude: "77.2090", tz: "Asia/Kolkata",
  ayanamsa: "lahiri", node_mode: "mean", house_system: "W",
  dasa_system: "vimsottari", dasa_year_length: "sidereal_mean",
};

// ── cold boot: Pyodide download + micropip installs + first cast ───────────
const t0 = Date.now();

const py = await loadPyodide();
console.log(`pyodide runtime loaded (${Date.now() - t0} ms)`);

await py.loadPackage("micropip");
const micropip = py.pyimport("micropip");

for (const rel of wheelsManifest) {
  const cleanRel = rel.split("?")[0]; // strip the cache-busting query string
  const url = "file://" + path.join(DOCS, cleanRel);
  process.stdout.write(`installing ${cleanRel} ... `);
  try {
    await micropip.install(url);
    console.log("ok");
  } catch (err) {
    console.log("FAILED");
    fail(`micropip.install(${cleanRel}) raised: ${err.message || err}`);
  }
}

if (problems.length) {
  console.log("\nAborting after micropip failure(s):");
  for (const p of problems) console.log("  - " + p);
  process.exit(1);
}

// Write the .se1 files into Pyodide's virtual FS the same way app.js's
// boot() does: mkdirTree("/ephe") then writeFile the raw bytes.
py.FS.mkdirTree("/ephe");
for (const name of ["sepl_18.se1", "semo_18.se1"]) {
  const data = fs.readFileSync(path.join(EPHE_DIR, name));
  py.FS.writeFile("/ephe/" + name, data);
}
console.log("wrote sepl_18.se1 + semo_18.se1 into the Pyodide FS at /ephe");

py.runPython(BRIDGE);
const build = py.globals.get("build");

let out;
try {
  out = JSON.parse(build(JSON.stringify(SPEC)));
} catch (err) {
  fail(`positive cast raised (rflags guard fired -- .se1 files did not reach the FS?): ${err.message || err}`);
}

const coldBootMs = Date.now() - t0;

if (out) {
  console.log(
    `svg_north ${out.svg_north.length}B | svg_south ${out.svg_south.length}B | md ${out.md.length}B`
  );
  console.log(`ayanamsa: ${out.ayanamsa_name} = ${out.ayanamsa_value}`);
  if (!out.svg_north.startsWith("<svg")) fail("svg_north does not start with <svg");
  if (!out.svg_south.startsWith("<svg")) fail("svg_south does not start with <svg");
  if (!out.md.includes("Rāśi Cakra")) fail('md is missing "Rāśi Cakra"');
  console.log("positive cast OK: swieph rflags guard did not fire");
}

// ── negative case: empty ephe dir must trip the rflags guard ───────────────
// vedic/ephemeris.py's _assert_rflags raises EphemerisError the moment
// SEFLG_SWIEPH silently falls back to Moshier. Calling vedic.chart.cast
// directly (not through the build() bridge, whose _EPHE_PATH is fixed at
// BRIDGE-exec time) against a directory with no .se1 files in it proves the
// guard is compiled into *this* wasm32 pyswisseph build and live, not just
// live under CPython.
const negativeRaw = await py.runPythonAsync(`
import datetime, json

from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.ephemeris import EphemerisError
from vedic.types import BirthInput

import os
os.makedirs("/empty_ephe", exist_ok=True)

birth = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45),
    tz_name="Asia/Kolkata", latitude=28.6139, longitude=77.2090,
)

result = {"raised_ephemeris_error": False, "message": ""}
try:
    cast(birth, ChartConfig(), ephe_path="/empty_ephe")
    result["message"] = "cast() succeeded -- the guard did not fire"
except EphemerisError as e:
    result["raised_ephemeris_error"] = True
    result["message"] = str(e)
except Exception as e:
    result["message"] = f"wrong exception type: {type(e).__name__}: {e}"

json.dumps(result)
`);
const negative = JSON.parse(negativeRaw);
if (!negative.raised_ephemeris_error) {
  fail(`negative case did not raise EphemerisError: ${negative.message}`);
} else {
  console.log(`negative case OK: EphemerisError raised as expected (${negative.message.slice(0, 80)}...)`);
}

// ── compare against CPython, byte for byte ──────────────────────────────────
// Same synthetic chart, same real .se1 files, run through the identical
// BRIDGE source under native CPython (mirrors tests/test_site.py's
// bridge_namespace()). Diverging output between the two runtimes is exactly
// the drift this script exists to catch.
if (out) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "vedic-site-check-"));
  const bridgeSrcPath = path.join(tmpDir, "bridge_src.py");
  const driverPath = path.join(tmpDir, "driver.py");
  fs.writeFileSync(bridgeSrcPath, BRIDGE, "utf8");
  fs.writeFileSync(driverPath, `
import json, os, sys

os.environ["VEDIC_EPHE_PATH"] = sys.argv[1]
namespace = {}
with open(sys.argv[2], encoding="utf-8") as f:
    exec(compile(f.read(), "<app.js BRIDGE>", "exec"), namespace)
print(namespace["build"](sys.argv[3]))
`, "utf8");

  let cpythonOut;
  try {
    const stdout = execFileSync(
      path.join(ROOT, ".venv", "bin", "python3"),
      [driverPath, EPHE_DIR, bridgeSrcPath, JSON.stringify(SPEC)],
      { cwd: ROOT, env: { ...process.env, PYTHONPATH: "." }, encoding: "utf8" }
    );
    cpythonOut = JSON.parse(stdout);
  } catch (err) {
    fail(`CPython comparison run failed: ${err.stderr || err.message || err}`);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }

  if (cpythonOut) {
    const fields = ["svg_north", "svg_south", "md"];
    let allMatch = true;
    for (const field of fields) {
      const same = out[field] === cpythonOut[field];
      allMatch = allMatch && same;
      console.log(`  ${field}: ${same ? "byte-identical" : "DIFFERS"}`);
      if (!same) {
        // A short unified-ish diff: first differing character plus context.
        const a = out[field], b = cpythonOut[field];
        let i = 0;
        while (i < a.length && i < b.length && a[i] === b[i]) i++;
        fail(
          `${field} differs between Pyodide and CPython at offset ${i}:\n` +
          `    pyodide: ...${JSON.stringify(a.slice(Math.max(0, i - 40), i + 40))}\n` +
          `    cpython: ...${JSON.stringify(b.slice(Math.max(0, i - 40), i + 40))}`
        );
      }
    }
    if (allMatch) console.log("Pyodide vs CPython: SVG/Markdown output is byte-identical");
  }
}

console.log(`\ncold boot (Pyodide load + micropip installs + first cast): ${coldBootMs} ms`);

if (problems.length) {
  console.log("\nPROBLEMS:");
  for (const p of problems) console.log("  - " + p);
  process.exit(1);
}
console.log("\nSITE CHECK OK");
