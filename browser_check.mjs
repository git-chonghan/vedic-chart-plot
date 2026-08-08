// Drives the real page in a real browser: boots Pyodide, casts a chart
// through the actual form, walks every tab, switches diagram styles, and
// checks layout at a desktop and a phone viewport. Screenshots go to
// `browser-shots/`; any console error, page error, or assertion failure
// fails the run (non-zero exit).
//
// This is the only check that sees layout: tests/test_site.py checks
// structure and site_check.mjs checks the Python bridge under real Pyodide,
// but neither can tell you a sticky bar is covering the tabs or that a grid
// track is blowing the page sideways. Per CLAUDE.md rule 5, a rendering
// fault looks exactly like a wrong horoscope to a user -- that is what this
// script exists to catch before a user does.
//
//     npx playwright install chromium     # once
//     node browser_check.mjs
//
// Needs network: Pyodide itself is loaded from a CDN by the page, and the
// opt-in map picker (once clicked) talks to OpenStreetMap/Nominatim.

import { chromium } from "playwright";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const DOCS = path.join(ROOT, "docs");
const SHOTS = path.join(ROOT, "browser-shots");
const PORT = 8793;

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".whl": "application/octet-stream",
  ".se1": "application/octet-stream",
  ".svg": "image/svg+xml",
  ".png": "image/png",
};

function serve() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const rel = decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html";
      const file = path.join(DOCS, rel);
      if (!file.startsWith(DOCS) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
        res.writeHead(404).end("not found");
        return;
      }
      res.writeHead(200, { "Content-Type": MIME[path.extname(file)] || "application/octet-stream" });
      fs.createReadStream(file).pipe(res);
    });
    server.listen(PORT, () => resolve(server));
  });
}

const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 900, mobile: false },
  { name: "phone", width: 390, height: 844, mobile: true },
];

const GATED = ["dl-svg", "dl-md", "copy-md", "build-prompt",
               "copy-prompt", "dl-prompt", "style-north", "style-south"];

const problems = [];
const netInfo = [];

// A synthetic, non-real birth (per CLAUDE.md rule 7) -- New Delhi, matches
// tests/test_site.py's SPEC so a human cross-checking this run against the
// unit tests sees the same numbers.
const BIRTH = {
  date: "1990-05-17", time: "06:45",
  latitude: "28.6139", longitude: "77.2090", tz: "Asia/Kolkata",
};

async function checkLayout(page, vpName) {
  const issues = await page.evaluate(() => {
    const out = [];
    const doc = document.documentElement;
    const overflowX = doc.scrollWidth - doc.clientWidth;
    if (overflowX > 1) out.push(`page scrolls horizontally by ${overflowX}px`);

    // The widest content (SVG chart, daśā tables in the report) must scroll
    // inside its own container rather than blow out the page.
    const chart = document.getElementById("chart");
    if (chart && chart.scrollWidth > chart.clientWidth + 1) {
      const cs = getComputedStyle(chart);
      if (cs.overflowX !== "auto" && cs.overflowX !== "scroll") {
        out.push(`#chart content (${chart.scrollWidth}px) exceeds its box `
                + `(${chart.clientWidth}px) but overflow-x is "${cs.overflowX}"`);
      }
    }
    document.querySelectorAll(".tablewrap").forEach((el, i) => {
      if (el.scrollWidth > el.clientWidth + 1) {
        const cs = getComputedStyle(el);
        if (cs.overflowX !== "auto" && cs.overflowX !== "scroll") {
          out.push(`.tablewrap[${i}] content (${el.scrollWidth}px) exceeds its box `
                  + `(${el.clientWidth}px) but overflow-x is "${cs.overflowX}"`);
        }
      }
    });

    // No sticky/fixed element may overlap the tab controls or the submit
    // button -- other than the submit bar covering its own "Cast chart"
    // button, which is by design.
    const stickyOrFixed = [...document.querySelectorAll("*")].filter((el) => {
      const pos = getComputedStyle(el).position;
      if (pos !== "sticky" && pos !== "fixed") return false;
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0;
    });
    const targets = [...document.querySelectorAll("#tabs .tab")];
    const go = document.getElementById("go");
    if (go) targets.push(go);

    for (const bar of stickyOrFixed) {
      const b = bar.getBoundingClientRect();
      for (const t of targets) {
        if (bar.contains(t) || t.contains(bar)) continue;
        const r = t.getBoundingClientRect();
        const dx = Math.min(r.right, b.right) - Math.max(r.left, b.left);
        const dy = Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top);
        if (dx > 1 && dy > 1) {
          out.push(`${bar.className || bar.id || bar.tagName} `
                  + `(position: ${getComputedStyle(bar).position}) overlaps `
                  + `${t.id || t.className}`);
        }
      }
    }
    return out;
  });
  for (const issue of issues) problems.push(`[${vpName}] ${issue}`);
}

async function run(browser, vp) {
  const context = await browser.newContext({
    viewport: { width: vp.width, height: vp.height },
    isMobile: vp.mobile,
    hasTouch: vp.mobile,
    deviceScaleFactor: vp.mobile ? 2 : 1,
  });
  const page = await context.newPage();

  page.on("console", (m) => {
    if (m.type() === "error") problems.push(`[${vp.name}] console error: ${m.text()}`);
  });
  page.on("pageerror", (e) => problems.push(`[${vp.name}] pageerror: ${e.message}`));
  page.on("requestfailed", (r) => {
    // Chromium reports a cancelled request when a page navigates away mid
    // fetch; that is noise, not a real failure -- everything else is real.
    const failure = r.failure();
    if (failure && failure.errorText === "net::ERR_ABORTED") return;
    netInfo.push(`[${vp.name}] request failed: ${r.url()} (${failure && failure.errorText})`);
  });

  await page.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: "load" });

  // Boot can take a while: Pyodide's runtime plus three vendored wheels.
  await page.waitForFunction(() => !document.getElementById("go").disabled,
                             null, { timeout: 180000 });
  console.log(`  [${vp.name}] booted`);

  const version = (await page.textContent("#version")).trim();
  if (!/^v\d+\.\d+\.\d+$/.test(version)) {
    problems.push(`[${vp.name}] version badge reads "${version}"`);
  }
  const build = (await page.textContent("#build")).trim();
  if (!/^[0-9a-f]{8}$/.test(build)) {
    problems.push(`[${vp.name}] build id reads "${build}"`);
  }

  // Controls must be inert before a chart exists.
  for (const id of GATED) {
    if (!(await page.isDisabled(`#${id}`))) {
      problems.push(`[${vp.name}] #${id} is enabled before casting`);
    }
  }
  if ((await page.getAttribute("#meta", "hidden")) === null) {
    problems.push(`[${vp.name}] #meta (ayanāṃśa callout) is visible before casting`);
  }

  await page.screenshot({ path: path.join(SHOTS, `${vp.name}-1-idle.png`), fullPage: true });

  // ── actually cast a chart through the UI ──────────────────────────────────
  await page.fill("#date", BIRTH.date);
  await page.fill("#time", BIRTH.time);
  await page.fill("#latitude", BIRTH.latitude);
  await page.fill("#longitude", BIRTH.longitude);
  await page.selectOption("#tz", BIRTH.tz);
  await page.click("#go");
  await page.waitForFunction(() => !document.getElementById("dl-svg").disabled,
                             null, { timeout: 60000 });
  console.log(`  [${vp.name}] chart cast`);

  const status = await page.textContent("#status");
  if (!/cast/i.test(status)) problems.push(`[${vp.name}] unexpected status after cast: "${status}"`);

  // ── ayanāṃśa name + value visible (CLAUDE.md rule 2) ─────────────────────
  if ((await page.getAttribute("#meta", "hidden")) !== null) {
    problems.push(`[${vp.name}] #meta stayed hidden after casting`);
  }
  const metaAyanamsa = (await page.textContent("#meta-ayanamsa")).trim();
  if (!/lahiri/i.test(metaAyanamsa) || !/\d+\.\d+°/.test(metaAyanamsa)) {
    problems.push(`[${vp.name}] ayanāṃśa callout missing name/value: "${metaAyanamsa}"`);
  }
  const metaJd = (await page.textContent("#meta-jd")).trim();
  if (!/^\d+\.\d+$/.test(metaJd)) problems.push(`[${vp.name}] Julian Day callout looks wrong: "${metaJd}"`);

  // ── SVG chart tab ─────────────────────────────────────────────────────────
  const svgBox = await page.locator("#chart svg").boundingBox();
  if (!svgBox || svgBox.width < 100) problems.push(`[${vp.name}] chart svg missing or tiny`);
  const northSvg = await page.locator("#chart svg").innerHTML();
  await page.screenshot({ path: path.join(SHOTS, `${vp.name}-2-chart-north.png`), fullPage: true });

  // ── North/South Indian style switch actually changes the SVG ────────────
  await page.click("#style-south");
  await page.waitForTimeout(100);
  const southSvg = await page.locator("#chart svg").innerHTML();
  if (northSvg === southSvg) {
    problems.push(`[${vp.name}] switching to South Indian style did not change the SVG`);
  }
  if (!(await page.locator("#style-south").getAttribute("class")).includes("is-on")) {
    problems.push(`[${vp.name}] #style-south does not show as active after clicking it`);
  }
  await page.screenshot({ path: path.join(SHOTS, `${vp.name}-3-chart-south.png`), fullPage: true });
  await page.click("#style-north"); // back to default for the layout sweep below

  // ── Markdown report tab ───────────────────────────────────────────────────
  await page.click('.tab[data-view="md"]');
  await page.waitForSelector(".report table");
  const tables = await page.locator(".report table").count();
  if (tables < 1) problems.push(`[${vp.name}] report rendered no tables`);
  const reportText = await page.textContent("#md");
  if (!reportText || reportText.length < 200) {
    problems.push(`[${vp.name}] report tab looks empty (${(reportText || "").length} chars)`);
  }
  await page.screenshot({ path: path.join(SHOTS, `${vp.name}-4-report.png`), fullPage: true });

  // ── LLM prompt tab ────────────────────────────────────────────────────────
  await page.click('.tab[data-view="prompt"]');
  await page.click("#build-prompt");
  await page.waitForSelector("#prompt:not([hidden])");
  const promptText = await page.textContent("#prompt");
  if (!promptText || !promptText.toLowerCase().includes("ayan")) {
    problems.push(`[${vp.name}] prompt tab looks empty or missing ayanāṃśa: "${(promptText || "").slice(0, 80)}"`);
  }
  await page.screenshot({ path: path.join(SHOTS, `${vp.name}-5-prompt.png`), fullPage: true });

  // ── editing birth data invalidates the cast chart ────────────────────────
  await page.click('.tab[data-view="chart"]');
  await page.fill("#date", "1985-01-05");
  await page.waitForTimeout(200);
  if (!(await page.isDisabled("#dl-svg"))) {
    problems.push(`[${vp.name}] outputs stayed live after the birth data changed`);
  }
  const staleStatus = await page.textContent("#status");
  if (!/changed/i.test(staleStatus)) {
    problems.push(`[${vp.name}] no stale warning after edit (status: "${staleStatus}")`);
  }
  // restore, recast so the layout sweep below sees a populated page
  await page.fill("#date", BIRTH.date);
  await page.click("#go");
  await page.waitForFunction(() => !document.getElementById("dl-svg").disabled,
                             null, { timeout: 60000 });

  // ── layout assertions ─────────────────────────────────────────────────────
  await checkLayout(page, vp.name);

  // ── map picker: opt-in privacy claim ──────────────────────────────────────
  const osmBefore = [];
  const osmTracker = (r) => {
    const u = r.url();
    if (u.includes("openstreetmap") || u.includes("nominatim")) osmBefore.push(u);
  };
  page.on("request", osmTracker);
  await page.reload({ waitUntil: "load" });
  await page.waitForFunction(() => !document.getElementById("go").disabled,
                             null, { timeout: 180000 });
  page.off("request", osmTracker);
  if (osmBefore.length) {
    problems.push(`[${vp.name}] ${osmBefore.length} OSM/Nominatim request(s) before opening the map: `
                 + osmBefore.slice(0, 3).join(", "));
  } else {
    console.log(`  [${vp.name}] confirmed zero OSM/Nominatim requests before opening the map`);
  }
  if (await page.getAttribute("#map-panel", "hidden") === null) {
    problems.push(`[${vp.name}] map panel is open on load`);
  }

  const osmAfter = [];
  page.on("request", (r) => {
    const u = r.url();
    if (u.includes("openstreetmap") || u.includes("nominatim")) osmAfter.push(u);
  });
  await page.click("#pick-on-map");
  await page.waitForFunction(() => !!window.L, null, { timeout: 30000 });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await page.waitForTimeout(600);
  console.log(`  [${vp.name}] map opened -- ${osmAfter.length} OSM request(s) after (tiles expected)`);

  const mapBox = await page.locator("#map").boundingBox();
  const beforeLat = await page.inputValue("#latitude");
  await page.mouse.click(mapBox.x + mapBox.width / 2, mapBox.y + mapBox.height / 2);
  await page.waitForTimeout(400);
  const afterLat = await page.inputValue("#latitude");
  if (afterLat === beforeLat) {
    problems.push(`[${vp.name}] clicking the map did not set the latitude`);
  }

  await context.close();
  console.log(`  ${vp.name}: booted, cast, styles, all tabs, stale-check, layout, map picker done`);
}

fs.mkdirSync(SHOTS, { recursive: true });
const server = await serve();
const browser = await chromium.launch();
try {
  for (const vp of VIEWPORTS) await run(browser, vp);
} finally {
  await browser.close();
  server.close();
}

if (netInfo.length) {
  console.log("\nNETWORK NOTES (not necessarily failures):");
  for (const n of netInfo) console.log("  - " + n);
}

if (problems.length) {
  console.log("\nPROBLEMS:");
  for (const p of problems) console.log("  - " + p);
  process.exit(1);
}
console.log("\nBROWSER CHECK OK -- shots in browser-shots/");
