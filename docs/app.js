// Static-site glue: boot Pyodide, install the vendored wheels, wire the
// ephemeris data files into Pyodide's virtual filesystem, and drive the same
// `vedic` package the CLI uses.
//
// There is deliberately no JavaScript port of the engine -- see CLAUDE.md's
// "Website" section and build_site.py's module docstring. Porting the rule
// layer would be a second implementation to keep in step with the wiki, and
// this project's correctness story rests on there being one.
//
// Nothing here transmits birth data anywhere. It is read from the form,
// passed into the in-page Python runtime, and rendered back; no fetch, no
// beacon, no storage. The only network requests this page ever makes are:
// the Pyodide runtime, this site's own vendored assets (wheels, ephemeris
// data, Leaflet), and -- only after the user explicitly opens the map panel
// -- OpenStreetMap tiles and Nominatim search.

const $ = (id) => document.getElementById(id);
const statusEl = $("status");

let pyodide = null;
let cast = null;              // Python callable, set after boot
let makePrompt = null;
let suggestTimezone = null;
let getVargaCatalog = null;
let last = {
  svgNorth: "", svgSouth: "", md: "", prompt: "",
  dignity: [], grahaDrsti: [], rasiDrsti: null, vargas: [],
};
let currentStyle = "north";
let currentVargaStyle = "north";
let currentVargaDivisor = null;

function setStatus(text, isError = false) {
  statusEl.textContent = text;
  statusEl.classList.toggle("error", isError);
  statusEl.classList.remove("ok", "stale");
}

// Everything that only makes sense once a chart has been cast. Kept visible
// but disabled rather than hidden: a control that appears and disappears is
// confusing, and one that looks live but throws reads as a bug.
const GATED = ["dl-svg", "dl-md", "copy-md", "build-prompt",
               "copy-prompt", "dl-prompt", "style-north", "style-south",
               "varga-select", "varga-style-north", "varga-style-south", "dl-varga-svg"];

function setHasChart(ready) {
  for (const id of GATED) $(id).disabled = !ready;
  document.querySelectorAll(".tab").forEach((t) => {
    // The chart tab stays reachable so the empty-state message is visible.
    t.disabled = !ready && t.dataset.view !== "chart";
  });
  $("meta").hidden = !ready;
  if (!ready) {
    $("prompt").hidden = true;
    $("fragility").hidden = true;
    ["dl-prompt", "copy-prompt"].forEach((id) => { $(id).disabled = true; });
  }
}

// A chart cast from *previous* form values must not be downloadable or
// turned into a prompt after the birth data has been edited -- that would
// produce a correct-looking artefact for the wrong person, which is worse
// than an error.
function markStale() {
  if (!cast || $("dl-svg").disabled) return;
  setHasChart(false);
  showView("chart");
  setStatus("Birth data changed -- cast the chart again.", false);
  statusEl.classList.add("stale");
}

// The Python side of the bridge. Kept here (not in the package) because it
// is presentation glue, not a rule: it takes plain JS-ish values and returns
// the rendered artefacts. tests/test_site.py extracts this exact source and
// runs it under native CPython, so it cannot silently drift from the
// package it calls.
const BRIDGE = `
import datetime, json, os, zoneinfo

from vedic import __version__
from vedic.chart import cast as _cast
from vedic.config import ChartConfig
from vedic.drsti import RASI_DRSTI_SCHOOL_AFFINITY
from vedic import fragility as _fragility
from vedic.markdown import to_markdown
from vedic.prompt import build_prompt
from vedic.rasi import RASI_NAMES, RASI_QUALITY
from vedic.render import to_svg, to_varga_svg
from vedic.sodasavarga import (
    IMPLEMENTED_VARGAS, UNATTESTED_VARGAS, VARGA_CONFIDENCE, VARGA_NAMES,
)
from vedic.tzlookup import lookup as _tzlookup
from vedic.types import GRAHA_ORDER, BirthInput, Graha

# Where app.js writes the vendored .se1 files into Pyodide's virtual
# filesystem (see boot() below) -- passed to chart.cast() as ephe_path so
# Swiss Ephemeris finds them instead of silently falling back to Moshier
# (vedic/ephemeris.py's rflags guard would raise EphemerisError if it did,
# rather than serve a quietly degraded chart -- see CLAUDE.md rule 1).
# The env var override only ever matters under tests/test_site.py, which
# execs this exact source under native CPython (no Pyodide FS, so "/ephe"
# would not exist there) and points it at the real docs/vendor/ephe/ instead
# -- see that test file's bridge_namespace(). In the browser this env var is
# never set, so production always uses the Pyodide FS path.
_EPHE_PATH = os.environ.get("VEDIC_EPHE_PATH", "/ephe")

_CONFIG_FIELDS = (
    "ayanamsa", "node_mode", "house_system", "dasa_system", "dasa_year_length",
    "mulatrikona_source",
)

_STATE = {}


def engine_version():
    return __version__


def varga_catalog():
    """Every varga this engine will compute (name + confidence), plus the
    three BPHS names it refuses with the specific textual reason for each --
    the single source of truth for the "Divisional charts" config control,
    so the page can never offer D3/D27/D60 (UnattestedVargaError by design)
    or drift out of step with sodasavarga.py's own lists."""
    return json.dumps({
        "implemented": [
            {
                "divisor": d,
                "name": VARGA_NAMES.get(d, f"D{d}"),
                "confidence": VARGA_CONFIDENCE.get(d, ""),
            }
            for d in IMPLEMENTED_VARGAS
        ],
        "unattested": [
            {"divisor": d, "reason": reason} for d, reason in UNATTESTED_VARGAS.items()
        ],
        "default": list(ChartConfig().vargas),
    })


def _dms(degrees_in_sign):
    deg = int(degrees_in_sign)
    minute = int(round((degrees_in_sign - deg) * 60.0))
    if minute == 60:
        minute = 0
        deg += 1
    if deg >= 30:
        deg, minute = 29, 59
    return f"{deg}°{minute:02d}'"


def _dignity_payload(chart):
    placements = {d.graha: d for d in chart.dignity}
    return [
        {
            "graha": name.value,
            "grade": placements[name].grade.value,
            "rasi": RASI_NAMES[placements[name].rasi_index],
            "degrees": _dms(placements[name].degrees_in_sign),
            "is_deepest": placements[name].is_deepest,
            "mulatrikona_basis": placements[name].mulatrikona_basis,
        }
        for name in GRAHA_ORDER
    ]


def _graha_drsti_payload(chart):
    casts = {c.graha: c for c in chart.graha_drsti}
    out = []
    for name in GRAHA_ORDER:
        cast = casts[name]
        out.append({
            "graha": name.value,
            "is_node": name in (Graha.RAHU, Graha.KETU),
            "source_rasi": RASI_NAMES[cast.source_rasi_index],
            "aspects": [
                {
                    "target_rasi": RASI_NAMES[a.target_rasi],
                    "count": a.count_from_source,
                    "strength": a.strength.value,
                }
                for a in cast.aspects
            ],
        })
    return out


def _rasi_drsti_payload(chart):
    casts = {c.rasi_index: c for c in chart.rasi_drsti}
    rows = [
        {
            "rasi": RASI_NAMES[i],
            "quality": RASI_QUALITY[i],
            "targets": [RASI_NAMES[t] for t in sorted(casts[i].targets)],
        }
        for i in range(12)
    ]
    return {"affinity": RASI_DRSTI_SCHOOL_AFFINITY, "rows": rows}


def _vargas_payload(chart):
    out = []
    for vc in chart.vargas:
        entry = {
            "divisor": vc.divisor,
            "name": VARGA_NAMES.get(vc.divisor, f"D{vc.divisor}"),
            "confidence": VARGA_CONFIDENCE.get(vc.divisor, ""),
            "has_sign": vc.lagna.sign_index is not None,
        }
        if entry["has_sign"]:
            entry["svg_north"] = to_varga_svg(chart, vc.divisor, style="north")
            entry["svg_south"] = to_varga_svg(chart, vc.divisor, style="south")
            entry["lagna"] = vc.lagna.sign_name
            entry["grahas"] = [
                {"graha": gvp.graha.value, "sign": gvp.placement.sign_name}
                for gvp in vc.grahas
            ]
        else:
            entry["lagna_lord"] = vc.lagna.lord.value
            entry["grahas"] = [
                {"graha": gvp.graha.value, "lord": gvp.placement.lord.value}
                for gvp in vc.grahas
            ]
        out.append(entry)
    return out


def available_timezones():
    """Every IANA zone name zoneinfo can resolve, backed by the vendored
    tzdata wheel -- the single source of truth for the timezone dropdown, so
    it can never offer a name the engine itself would reject."""
    return json.dumps(sorted(zoneinfo.available_timezones()))


def suggest_timezone(lat, lng):
    """vedic.tzlookup.lookup: offline coordinate -> IANA zone, or None for
    an ocean/gap point. Never guesses -- see tzlookup.py's own docstring.
    Only ever called after the user opts into the map (app.js)."""
    return json.dumps({"zone": _tzlookup(float(lat), float(lng))})


def build(spec_json):
    spec = json.loads(spec_json)
    y, m, d = (int(p) for p in spec["date"].split("-"))
    hh, mm = (int(p) for p in spec["time"].split(":"))
    moment = datetime.datetime(y, m, d, hh, mm)

    # Read tolerantly. A page and a wheel can fall out of step across a
    # deploy (a cached app.js against a fresh engine), and a missing
    # optional key should fall back to the engine's own default rather than
    # throw a KeyError at the user.
    defaults = ChartConfig()
    config_kwargs = {
        field: spec.get(field) or getattr(defaults, field)
        for field in _CONFIG_FIELDS
    }
    # "vargas" is a list of divisors, not a scalar -- handled separately
    # from _CONFIG_FIELDS above. An empty/missing list falls back to the
    # engine default the same tolerant way every other field does; anything
    # else (D3/D27/D60 included, if a stale page ever offered them) is
    # still caught by ChartConfig.validate() below, never silently dropped.
    vargas_spec = spec.get("vargas")
    config_kwargs["vargas"] = (
        tuple(int(v) for v in vargas_spec) if vargas_spec else defaults.vargas
    )
    config = ChartConfig(**config_kwargs).validate()

    tz_name = spec["tz"]
    zone = zoneinfo.ZoneInfo(tz_name)
    aware = moment.replace(tzinfo=zone)
    utc_offset_hours = aware.utcoffset().total_seconds() / 3600.0

    birth = BirthInput(
        moment=moment,
        tz_name=tz_name,
        latitude=float(spec["latitude"]),
        longitude=float(spec["longitude"]),
    )
    chart = _cast(birth, config, ephe_path=_EPHE_PATH)

    # A few extra casts, paid on every chart. The lagna's rasi turns over in
    # about two hours and the navamsa in minutes, so a page that shows a chart
    # without saying how much of it survives a wrong clock is overstating what
    # it knows.
    frag = _fragility.assess(birth, config, ephe_path=_EPHE_PATH)

    _STATE["chart"] = chart
    _STATE["birth"] = birth
    _STATE["fragility"] = frag

    return json.dumps({
        "svg_north": to_svg(chart, style="north"),
        "svg_south": to_svg(chart, style="south"),
        "md": to_markdown(chart, birth=birth, fragility=frag),
        "fragility": {
            "severity": frag.severity,
            "headline": _fragility.headline(frag),
        },
        "ayanamsa_name": chart.ayanamsa_name,
        "ayanamsa_value": chart.ayanamsa_value,
        "utc_offset_hours": utc_offset_hours,
        "resolved_utc": aware.astimezone(datetime.timezone.utc)
            .strftime("%Y-%m-%d %H:%M:%S UTC"),
        "jd_ut": chart.moment.jd_ut,
        "version": __version__,
        "dignity": _dignity_payload(chart),
        "graha_drsti": _graha_drsti_payload(chart),
        "rasi_drsti": _rasi_drsti_payload(chart),
        "vargas": _vargas_payload(chart),
    })


def make_prompt():
    """Built from the chart already cast, so the two can never disagree."""
    if not _STATE.get("chart"):
        raise RuntimeError("no chart has been cast yet")
    return build_prompt(
        _STATE["chart"], _STATE.get("birth"),
        fragility=_STATE.get("fragility"),
    )
`;

// Pyodide 0.27.7, pinned exactly -- do not "upgrade" this without also
// rebuilding vendor/pyswisseph*.whl (build_wheels.py). The vendored
// pyswisseph wheel is tagged `pyodide_2024_0_wasm32`, which encodes the
// exact Pyodide/Emscripten pair (0.27.7 / 3.1.58) it was cross-compiled
// against. A different Pyodide version ships a different bundled micropip,
// which rejects that tag at *install time* in the browser with a confusing
// `ValueError: Wheel was built with Emscripten v... but Pyodide was built
// with Emscripten v...` -- see build_wheels.py's module docstring for the
// full story. tests/test_site.py asserts this string matches what the
// vendored wheel expects.
const PYODIDE_VERSION = "0.27.7";
const PYODIDE_CDN = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

function loadPyodideScript() {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = PYODIDE_CDN + "pyodide.js";
    script.onload = resolve;
    script.onerror = () => reject(new Error("failed to load pyodide.js"));
    document.head.appendChild(script);
  });
}

// The two Swiss Ephemeris data files (1.71 MiB total) fetched as raw bytes,
// independent of and concurrent with the Pyodide runtime + wheel installs
// below, so they never add to the critical path on top of the ~7 MB
// runtime -- only the slower of the two determines when casting becomes
// possible.
function fetchEphemerisFiles() {
  const files = ["sepl_18.se1", "semo_18.se1"];
  return Promise.all(
    files.map((name) =>
      fetch("vendor/ephe/" + name).then((r) => {
        if (!r.ok) throw new Error(`fetching ${name}: HTTP ${r.status}`);
        return r.arrayBuffer();
      })
    )
  ).then(([sepl, semo]) => ({ sepl, semo }));
}

function setProgress(pct) {
  $("progress").style.width = pct + "%";
}

async function boot() {
  try {
    setProgress(5);
    setStatus("Loading Swiss Ephemeris data files…");
    const ephePromise = fetchEphemerisFiles();

    setProgress(12);
    setStatus("Loading the computation core… (~7 MB, first visit only; "
      + "cached by the browser afterwards)");
    await loadPyodideScript();
    pyodide = await loadPyodide({ indexURL: PYODIDE_CDN });

    setProgress(55);
    setStatus("Installing the chart-casting engine…");
    await pyodide.loadPackage("micropip");
    // no-cache, belt and braces: the manifest names the content hashes, so a
    // stale copy pins this page to a stale engine. docs/_headers says the
    // same thing server-side; this covers a cache that ignores it. The
    // manifest lives at wheels.json (not vendor/wheels.json) so the
    // /vendor/* immutable rule can never apply to it.
    const wheels = await (
      await fetch("wheels.json", { cache: "no-cache" })
    ).json();
    const micropip = pyodide.pyimport("micropip");
    // pyswisseph and tzdata before the engine wheel (alphabetical order in
    // the manifest already achieves this): the engine wheel declares both as
    // dependencies, and installing them first means micropip finds them
    // already satisfied rather than reaching out to PyPI for them (which
    // would fail for pyswisseph -- there is no wasm32 wheel there at all).
    for (const url of wheels) {
      await micropip.install(new URL(url, location.href).href);
    }

    setProgress(80);
    setStatus("Writing ephemeris data into the runtime…");
    const ephe = await ephePromise;
    pyodide.FS.mkdirTree("/ephe");
    pyodide.FS.writeFile("/ephe/sepl_18.se1", new Uint8Array(ephe.sepl));
    pyodide.FS.writeFile("/ephe/semo_18.se1", new Uint8Array(ephe.semo));

    setProgress(92);
    pyodide.runPython(BRIDGE);
    cast = pyodide.globals.get("build");
    makePrompt = pyodide.globals.get("make_prompt");
    suggestTimezone = pyodide.globals.get("suggest_timezone");
    getVargaCatalog = pyodide.globals.get("varga_catalog");
    const availableTimezones = pyodide.globals.get("available_timezones");

    const version = "v" + pyodide.globals.get("engine_version")();
    $("version").textContent = version;
    $("version-foot").textContent = version;

    populateTimezones(JSON.parse(availableTimezones()));
    populateVargaConfig(JSON.parse(getVargaCatalog()));

    // Never cached: this is how you confirm a deploy actually landed.
    try {
      const meta = await (await fetch("build.json", { cache: "no-cache" })).json();
      $("build").textContent = meta.build;
    } catch { $("build").textContent = "?"; }

    setProgress(100);
    $("go").disabled = false;
    setStatus("Ready. Fill in the form and cast a chart.");
    statusEl.classList.add("ok");
    setTimeout(() => { $("progress-bar").hidden = true; }, 600);
  } catch (err) {
    $("progress-bar").hidden = true;
    setStatus("Failed to load: " + err.message, true);
    console.error(err);
  }
}

function populateTimezones(zones) {
  const sel = $("tz");
  const previous = sel.value;
  sel.innerHTML = '<option value="" disabled>Select a time zone…</option>';
  for (const zone of zones) {
    const opt = document.createElement("option");
    opt.value = zone;
    opt.textContent = zone;
    sel.appendChild(opt);
  }
  if (previous && zones.includes(previous)) {
    sel.value = previous;
  } else if (zones.includes("Asia/Kolkata")) {
    sel.value = "Asia/Kolkata";
  } else {
    sel.value = "";
  }
}

// Builds the "Divisional charts" checklist from the engine's own
// varga_catalog() -- the page never hard-codes which divisors exist, so it
// can never offer D3/D27/D60 (UnattestedVargaError by design) or drift out
// of step with sodasavarga.py's implemented/unattested split.
function populateVargaConfig(catalog) {
  const box = $("vargas-config");
  box.innerHTML = "";
  for (const v of catalog.implemented) {
    const label = document.createElement("label");
    const checked = catalog.default.includes(v.divisor) ? "checked" : "";
    label.innerHTML =
      `<input type="checkbox" value="${v.divisor}" data-divisor="${v.divisor}" ${checked}>` +
      `D${v.divisor} — ${escapeHtml(v.name)}`;
    box.appendChild(label);
  }

  const unattestedBox = $("vargas-unattested");
  unattestedBox.innerHTML = "";
  for (const v of catalog.unattested) {
    const label = document.createElement("label");
    label.className = "unattested";
    label.innerHTML =
      `<input type="checkbox" disabled>D${v.divisor} — not offered` +
      `<span class="unattested-reason">${escapeHtml(v.reason)}</span>`;
    unattestedBox.appendChild(label);
  }
}

function readVargasConfig() {
  return [...document.querySelectorAll('#vargas-config input[type="checkbox"]:checked')]
    .map((el) => parseInt(el.dataset.divisor, 10));
}

function readForm() {
  return {
    date: $("date").value,
    time: $("time").value,
    latitude: $("latitude").value,
    longitude: $("longitude").value,
    tz: $("tz").value,
    ayanamsa: $("ayanamsa").value,
    node_mode: $("node_mode").value,
    house_system: $("house_system").value,
    dasa_system: $("dasa_system").value,
    dasa_year_length: $("dasa_year_length").value,
    mulatrikona_source: $("mulatrikona_source").value,
    vargas: readVargasConfig(),
  };
}

// Human-readable labels for the page's ayanamsa callout -- mirrors
// vedic/markdown.py's own `_AYANAMSA_LABEL` (display-only; the identifier
// sent to/received from the engine is always the plain string in
// ChartConfig.ayanamsa, per CLAUDE.md rule 6).
const AYANAMSA_LABEL = {
  lahiri: "Lahiri (Chitrapakṣa)",
  raman: "Raman",
  krishnamurti: "Krishnamurti (KP)",
  true_citra: "True Citrā",
  lahiri_icrc: "Lahiri ICRC",
};

// Minimal renderer for the subset our own generator emits -- headings,
// tables, blockquotes, rules, **bold** and `code`. Not a general Markdown
// parser; it only has to handle output we control, and the raw Markdown is
// still what the download button hands over. Everything is escaped before
// any markup is added.
function escapeHtml(text) {
  return text.replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function inline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/&lt;br&gt;/g, "<br>")
    .replace(/&lt;sub&gt;/g, "<sub>").replace(/&lt;\/sub&gt;/g, "</sub>");
}

function renderReport(md) {
  const out = [];
  const lines = md.split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\|/.test(line)) {
      const rows = [];
      while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = (r) => r.split("|").slice(1, -1).map((c) => c.trim());
      const head = cells(rows[0]);
      const body = rows.slice(2).map(cells);
      out.push('<div class="tablewrap"><table>');
      out.push("<tr>" + head.map((h) => `<th>${inline(h)}</th>`).join("") + "</tr>");
      for (const row of body) {
        out.push("<tr>" + row.map((c) => `<td>${inline(c) || "&nbsp;"}</td>`).join("") + "</tr>");
      }
      out.push("</table></div>");
      continue;
    }
    i += 1;
    if (/^> /.test(line)) out.push(`<blockquote>${inline(line.slice(2))}</blockquote>`);
    else if (/^## /.test(line)) out.push(`<h2>${inline(line.slice(3))}</h2>`);
    else if (/^# /.test(line)) out.push(`<h1>${inline(line.slice(2))}</h1>`);
    else if (/^---+$/.test(line)) out.push("<hr>");
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  return out.join("");
}

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function showStyle(style) {
  currentStyle = style;
  $("chart").innerHTML = style === "south" ? last.svgSouth : last.svgNorth;
  $("style-north").classList.toggle("is-on", style === "north");
  $("style-south").classList.toggle("is-on", style === "south");
}

function updateMeta(result) {
  const label = AYANAMSA_LABEL[result.ayanamsa_name] || result.ayanamsa_name;
  $("meta-ayanamsa").textContent =
    `${label} (${result.ayanamsa_name}) = ${result.ayanamsa_value.toFixed(6)}°`;
  $("meta-utc").textContent = result.resolved_utc;
  $("meta-offset").textContent =
    "UTC" + (result.utc_offset_hours >= 0 ? "+" : "") + result.utc_offset_hours;
  $("meta-jd").textContent = result.jd_ut.toFixed(6);
}

// Display labels only -- mirrors vedic/dignity.py's DignityGrade values
// (stable ASCII identifiers, per CLAUDE.md rule 6) the same way
// AYANAMSA_LABEL mirrors config.py's ayanamsa strings.
const DIGNITY_GRADE_LABEL = {
  ucca: "ucca (exalted)",
  mulatrikona: "mūlatrikoṇa",
  svaksetra: "svakṣetra (own sign)",
  nica: "nīca (debilitated)",
  neutral: "neutral",
};

function renderDignity(rows) {
  const head = "<tr><th>Graha</th><th>Grade</th><th>Rāśi</th><th>Deg in sign</th>"
    + "<th>Deepest point</th><th>Mūlatrikoṇa basis</th></tr>";
  const body = rows.map((d) => "<tr>"
    + `<td>${escapeHtml(d.graha)}</td>`
    + `<td>${DIGNITY_GRADE_LABEL[d.grade] || escapeHtml(d.grade)}</td>`
    + `<td>${escapeHtml(d.rasi)}</td>`
    + `<td>${escapeHtml(d.degrees)}</td>`
    + `<td>${d.is_deepest ? "yes" : "--"}</td>`
    + `<td>${d.mulatrikona_basis ? escapeHtml(d.mulatrikona_basis) : "--"}</td>`
    + "</tr>").join("");
  $("dignity-table").innerHTML = `<div class="tablewrap"><table>${head}${body}</table></div>`;
}

// Graha-drsti: Rahu/Ketu are shown as visibly "not applicable", never as a
// blank cell that could read as "no aspects found" -- see drsti.py's module
// docstring and this project's CLAUDE.md on why the nodes are excluded from
// this dristi system by an explicit check, not a silent fallthrough.
function renderGrahaDrsti(rows) {
  const head = "<tr><th>Graha</th><th>Own rāśi</th>"
    + "<th>Aspects cast (target rāśi @ strength)</th></tr>";
  const body = rows.map((c) => {
    let detail;
    if (c.aspects.length) {
      detail = c.aspects.map((a) => `${escapeHtml(a.target_rasi)} @ ${a.strength.toFixed(2)}`).join(", ");
    } else if (c.is_node) {
      detail = "<em>Not applicable -- Rāhu/Ketu are not named in any dṛṣṭi verse "
        + "(BJ 2.13; BPHS 8.01-09; 26.01-13)</em>";
    } else {
      detail = "--";
    }
    return `<tr><td>${escapeHtml(c.graha)}</td><td>${escapeHtml(c.source_rasi)}</td><td>${detail}</td></tr>`;
  }).join("");
  $("graha-drsti-table").innerHTML = `<div class="tablewrap"><table>${head}${body}</table></div>`;
}

function renderRasiDrsti(data) {
  $("rasi-drsti-affinity").innerHTML =
    `<strong>School affinity: ${escapeHtml(data.affinity)}</strong>`;
  const head = "<tr><th>Rāśi</th><th>Quality</th><th>Sees</th></tr>";
  const body = data.rows.map((r) => "<tr>"
    + `<td>${escapeHtml(r.rasi)}</td>`
    + `<td>${escapeHtml(r.quality)}</td>`
    + `<td>${r.targets.map(escapeHtml).join(", ")}</td>`
    + "</tr>").join("");
  $("rasi-drsti-table").innerHTML = `<div class="tablewrap"><table>${head}${body}</table></div>`;
}

// Vargas tab: a divisor selector plus (for sign-based vargas) the same
// style toggle the Chart tab uses, or (D2/D30) a lord table -- never an
// empty/invented diagram, see render.py's to_varga_svg docstring.
function populateVargaSelect() {
  const sel = $("varga-select");
  sel.innerHTML = "";
  for (const v of last.vargas) {
    const opt = document.createElement("option");
    opt.value = String(v.divisor);
    opt.textContent = `D${v.divisor} — ${v.name}`;
    sel.appendChild(opt);
  }
}

function showVarga(divisor) {
  const v = last.vargas.find((x) => x.divisor === divisor);
  if (!v) return;
  currentVargaDivisor = divisor;
  $("varga-select").value = String(divisor);
  $("varga-confidence").textContent = `Confidence: ${v.confidence}`;
  $("varga-style-north").hidden = !v.has_sign;
  $("varga-style-south").hidden = !v.has_sign;
  $("varga-scroll-hint").hidden = !v.has_sign;
  $("dl-varga-svg").hidden = !v.has_sign;
  if (v.has_sign) {
    $("varga-chart").hidden = false;
    $("varga-table").hidden = true;
    showVargaStyle(currentVargaStyle);
  } else {
    $("varga-chart").hidden = true;
    $("varga-chart").innerHTML = "";
    $("varga-table").hidden = false;
    const headRow = "<tr><th>Graha</th><th>Lord</th></tr>";
    const bodyRows = [`<tr><td><em>Lagna</em></td><td>${escapeHtml(v.lagna_lord)}</td></tr>`]
      .concat(v.grahas.map((g) => `<tr><td>${escapeHtml(g.graha)}</td><td>${escapeHtml(g.lord)}</td></tr>`))
      .join("");
    $("varga-table").innerHTML =
      `<p class="hint">BPHS names a graha lord for each division of D${v.divisor}, not a rāśi -- `
      + "no diagram is drawn (see render.py's to_varga_svg). This engine does not invent a "
      + "lord-to-sign mapping; for D30 in particular, each of the five lords owns two signs, so "
      + "any such mapping would be modern convention, not text.</p>"
      + `<div class="tablewrap"><table>${headRow}${bodyRows}</table></div>`;
  }
}

function showVargaStyle(style) {
  currentVargaStyle = style;
  const v = last.vargas.find((x) => x.divisor === currentVargaDivisor);
  if (!v || !v.has_sign) return;
  $("varga-chart").innerHTML = style === "south" ? v.svg_south : v.svg_north;
  $("varga-style-north").classList.toggle("is-on", style === "north");
  $("varga-style-south").classList.toggle("is-on", style === "south");
}

function run(event) {
  event.preventDefault();
  if (!cast) return;
  setStatus("Casting…");
  try {
    const result = JSON.parse(cast(JSON.stringify(readForm())));
    last = {
      svgNorth: result.svg_north, svgSouth: result.svg_south, md: result.md, prompt: "",
      dignity: result.dignity, grahaDrsti: result.graha_drsti, rasiDrsti: result.rasi_drsti,
      vargas: result.vargas,
    };
    showStyle(currentStyle);
    $("md").innerHTML = renderReport(result.md);
    $("prompt").hidden = true;
    renderDignity(last.dignity);
    renderGrahaDrsti(last.grahaDrsti);
    renderRasiDrsti(last.rasiDrsti);
    populateVargaSelect();
    // Default the Vargas tab to the first non-D1 divisor when one was
    // requested -- D1 is already the Chart tab's own diagram, so opening
    // Vargas straight onto a second copy of it is a needless first
    // impression even though D1 is a legitimate varga selection (BPHS
    // 6.03-04 does name kshetra) and stays reachable from the dropdown.
    if (last.vargas.length) {
      const initial = last.vargas.find((v) => v.divisor !== 1) || last.vargas[0];
      showVarga(initial.divisor);
    }
    updateMeta(result);
    showFragility(result.fragility);
    setHasChart(true);
    statusEl.classList.remove("stale");
    // Single column on a phone: the form fills the viewport, so the chart
    // lands entirely below the fold and pressing "Cast chart" looks like
    // nothing happened.
    if (window.matchMedia("(max-width: 900px)").matches) {
      $("tabs").scrollIntoView({ behavior: "smooth", block: "start" });
    }
    setStatus("Chart cast.");
    statusEl.classList.add("ok");
  } catch (err) {
    setStatus("Casting failed: " + (err.message || err), true);
    console.error(err);
  }
}

// Shown for a steady chart too: "this one does not turn over" is the
// informative half of the result, and a banner that only ever appears as a
// warning teaches the reader to ignore it.
function showFragility(frag) {
  const el = $("fragility");
  if (!frag) { el.hidden = true; return; }
  el.textContent = frag.headline;
  el.classList.toggle("is-fragile", frag.severity !== "stable");
  el.hidden = false;
}

function showView(view) {
  document.querySelectorAll("[data-view]").forEach((el) => {
    if (el.classList.contains("tab")) {
      el.classList.toggle("is-on", el.dataset.view === view);
    } else {
      el.hidden = el.dataset.view !== view;
    }
  });
}

async function copy(text, button) {
  const original = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Copy failed -- select and copy manually";
  }
  setTimeout(() => { button.textContent = original; }, 1800);
}

$("tabs").addEventListener("click", (e) => {
  if (e.target.classList.contains("tab") && !e.target.disabled) {
    showView(e.target.dataset.view);
  }
});

$("style-north").addEventListener("click", () => { if (!$("style-north").disabled) showStyle("north"); });
$("style-south").addEventListener("click", () => { if (!$("style-south").disabled) showStyle("south"); });

$("varga-select").addEventListener("change", (e) => showVarga(parseInt(e.target.value, 10)));
$("varga-style-north").addEventListener("click", () => { if (!$("varga-style-north").disabled) showVargaStyle("north"); });
$("varga-style-south").addEventListener("click", () => { if (!$("varga-style-south").disabled) showVargaStyle("south"); });
$("dl-varga-svg").addEventListener("click", () => {
  const v = last.vargas.find((x) => x.divisor === currentVargaDivisor);
  if (!v || !v.has_sign) return;
  download(
    `vedic-chart-D${v.divisor}-${currentVargaStyle}.svg`,
    currentVargaStyle === "south" ? v.svg_south : v.svg_north,
    "image/svg+xml"
  );
});

// Any edit to the birth data invalidates the cast chart.
$("form").addEventListener("input", markStale);
$("form").addEventListener("change", markStale);

$("build-prompt").addEventListener("click", () => {
  if (!makePrompt) return;
  try {
    last.prompt = makePrompt();
    $("prompt").textContent = last.prompt;
    $("prompt").hidden = false;
    $("copy-prompt").disabled = false;
    $("dl-prompt").disabled = false;
  } catch (err) {
    setStatus("Could not build prompt: " + (err.message || err), true);
  }
});

$("copy-prompt").addEventListener("click", (e) => copy(last.prompt, e.target));
$("copy-md").addEventListener("click", (e) => copy(last.md, e.target));
$("dl-prompt").addEventListener("click", () =>
  download("vedic-chart-prompt.md", last.prompt, "text/markdown"));

$("form").addEventListener("submit", run);
$("dl-svg").addEventListener("click", () =>
  download(`vedic-chart-${currentStyle}.svg`, currentStyle === "south" ? last.svgSouth : last.svgNorth, "image/svg+xml"));
$("dl-md").addEventListener("click", () =>
  download("vedic-chart.md", last.md, "text/markdown"));

// Called by map-picker.js after the user places a marker -- see that file's
// module docstring for why the timezone *suggestion* (as opposed to just
// filling in the coordinate fields) has to come from here rather than from
// map-picker.js itself: vedic.tzlookup is a Python module with no JS port,
// so producing a suggestion means calling into the already-booted engine.
// Guarded for the case where the map is opened before Pyodide has finished
// booting -- the coordinate fields still get filled in either way.
window.onMapPick = async function (lat, lng) {
  const statusFn = window.MapPicker && window.MapPicker.setStatus;
  if (!suggestTimezone) {
    if (statusFn) statusFn("Coordinates set. Time zone suggestion needs the "
      + "computation core, which is still loading -- pick one manually for now.");
    return;
  }
  try {
    const { zone } = JSON.parse(suggestTimezone(lat, lng));
    if (zone) {
      $("tz").value = zone;
      $("tz").dispatchEvent(new Event("change", { bubbles: true }));
      if (statusFn) statusFn(`Suggested time zone: ${zone} -- confirm this is `
        + "right for the historical date before casting.");
    } else if (statusFn) {
      statusFn("No time zone suggestion for this location (ocean or a gap in "
        + "the offline lookup data) -- please choose one manually above.");
    }
  } catch (err) {
    if (statusFn) statusFn("Time zone suggestion failed: " + (err.message || err));
  }
};

setHasChart(false);
boot();
