// Lazy, opt-in Leaflet + OpenStreetMap location picker.
//
// PRIVACY. This page's whole claim is that birth data never leaves the
// device, and a map breaks that if it is not handled carefully: a place
// search sends the searched name to Nominatim, and tiles send approximate
// coordinates to OpenStreetMap. Both are birth-related. So nothing in this
// file makes a network request until the user presses "Pick on map" -- a
// visitor who never presses it causes zero extra requests, and the button
// says what pressing it does.
//
// SCOPE, AND THE ONE DELIBERATE DIVERGENCE FROM THE SIBLING PROJECT. The
// ziwei-chart-plot sibling this file is ported from deliberately discards
// latitude -- its version of `place()` writes only longitude, because true
// solar time there depends on longitude, date and UTC offset alone. That is
// specific to Chinese solar-time conventions and does NOT hold here: a
// Vedic chart needs the ascendant (lagna) and house cusps, both of which are
// a real function of latitude (swe_houses_ex takes latitude and longitude
// both -- see vedic/ephemeris.py). So this port captures and writes BOTH
// #latitude and #longitude fields; dropping latitude here would silently
// produce a wrong lagna for every chart cast from a map pick.
//
// This file only fills the existing #latitude/#longitude fields, exactly as
// if the values had been typed, and (via the optional window.onMapPick hook
// -- see app.js) asks the already-booted engine to *suggest* a time zone for
// the point. It never resolves or applies a UTC offset itself: a coordinate
// is not a civil/historical fact, and vedic.tzlookup.lookup can (correctly)
// return no answer at all for an ocean or data-gap point -- see app.js's
// window.onMapPick and vedic/tzlookup.py's own docstring for why that must
// never be silently papered over.

(function () {
  "use strict";

  if (typeof document === "undefined") return;

  var LEAFLET_CSS = "lib/leaflet/leaflet.css";
  var LEAFLET_JS = "lib/leaflet/leaflet.js";
  var LEAFLET_IMAGES = "lib/leaflet/images/";
  var NOMINATIM = "https://nominatim.openstreetmap.org/search";
  var DEBOUNCE_MS = 1000;          // Nominatim policy: at most ~1 request/second
  var TILES = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

  var map = null;
  var marker = null;
  var loading = null;
  var searchTimer = null;
  var searchToken = 0;
  var cache = Object.create(null);

  function $(id) { return document.getElementById(id); }

  function status(text) {
    var el = $("map-status");
    if (el) el.textContent = text || "";
  }

  function loadOnce(tag, attrs) {
    return new Promise(function (resolve, reject) {
      var existing = document.querySelector("[data-map-picker='" + attrs.key + "']");
      if (existing) { resolve(); return; }
      var el = document.createElement(tag);
      Object.keys(attrs).forEach(function (k) {
        if (k !== "key") el[k] = attrs[k];
      });
      el.dataset.mapPicker = attrs.key;
      el.onload = function () { resolve(); };
      el.onerror = function () { reject(new Error(attrs.key + " failed to load")); };
      document.head.appendChild(el);
    });
  }

  function loadLeaflet() {
    if (loading) return loading;
    loading = loadOnce("link", { key: "css", rel: "stylesheet", href: LEAFLET_CSS })
      .then(function () {
        if (window.L) return;
        return loadOnce("script", { key: "js", src: LEAFLET_JS });
      });
    return loading;
  }

  function place(lat, lng) {
    if (marker) marker.setLatLng([lat, lng]);
    else marker = window.L.marker([lat, lng]).addTo(map);

    // Four decimals -- about 10m, far finer than anything that moves a
    // rasi/bhava boundary. Both coordinates are written; see the module
    // docstring for why (unlike the ziwei sibling) latitude is not discarded.
    var roundedLat = Math.round(lat * 10000) / 10000;
    var roundedLng = Math.round(lng * 10000) / 10000;
    var latField = $("latitude");
    var lngField = $("longitude");
    if (latField) {
      latField.value = roundedLat;
      latField.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (lngField) {
      lngField.value = roundedLng;
      lngField.dispatchEvent(new Event("input", { bubbles: true }));
    }

    status("Coordinates set: " + roundedLat + ", " + roundedLng
      + ". Looking up a time zone suggestion…");

    // The suggestion itself has to come from the Python engine
    // (vedic.tzlookup has no JS port -- see CLAUDE.md's "Website" section),
    // so this file only asks for it via the optional hook app.js installs.
    // Guarded: the map can be opened and used before Pyodide has finished
    // booting, and that must not throw.
    if (typeof window.onMapPick === "function") {
      window.onMapPick(roundedLat, roundedLng);
    } else {
      status("Coordinates set: " + roundedLat + ", " + roundedLng
        + ". Choose a time zone manually above.");
    }
  }

  function renderResults(items, list) {
    list.innerHTML = "";
    if (!items.length) {
      status("No matching place found.");
      return;
    }
    items.slice(0, 6).forEach(function (item) {
      var li = document.createElement("li");
      var button = document.createElement("button");
      button.type = "button";
      button.textContent = item.display_name;
      button.addEventListener("click", function () {
        var lat = parseFloat(item.lat), lng = parseFloat(item.lon);
        map.setView([lat, lng], 9);
        place(lat, lng);
        list.innerHTML = "";
      });
      li.appendChild(button);
      list.appendChild(li);
    });
    status("Pick a result below, or click directly on the map.");
  }

  function wireSearch() {
    var input = $("map-search");
    if (!input || input.dataset.wired) return;
    input.dataset.wired = "1";
    var list = $("map-results");

    input.addEventListener("input", function () {
      var query = input.value.trim();
      if (searchTimer) clearTimeout(searchTimer);
      if (query.length < 2) { list.innerHTML = ""; return; }

      searchTimer = setTimeout(function () {
        var key = query.toLowerCase();
        if (cache[key]) { renderResults(cache[key], list); return; }

        var token = ++searchToken;
        status("Searching… (this sends the place name to OpenStreetMap)");
        fetch(NOMINATIM + "?format=json&limit=6&q=" + encodeURIComponent(query),
              { headers: { Accept: "application/json" } })
          .then(function (r) {
            if (!r.ok) throw new Error("Nominatim " + r.status);
            return r.json();
          })
          .then(function (items) {
            if (token !== searchToken) return;   // a newer query has superseded this
            cache[key] = items;
            renderResults(items, list);
          })
          .catch(function (err) {
            if (token !== searchToken) return;
            status("Search failed: " + err.message + ". You can still click the map directly.");
          });
      }, DEBOUNCE_MS);
    });
  }

  function open() {
    var panel = $("map-panel");
    var button = $("pick-on-map");
    if (!panel) return;

    var form = document.getElementById("form");

    if (!panel.hidden) {                 // toggle closed
      panel.hidden = true;
      if (form) form.classList.remove("form-map-open");
      if (button) button.textContent = "Pick on map";
      return;
    }

    panel.hidden = false;
    if (form) form.classList.add("form-map-open");
    if (button) button.textContent = "Hide map";
    if (map) { map.invalidateSize(); return; }

    status("Loading map…");
    loadLeaflet().then(function () {
      window.L.Icon.Default.imagePath = LEAFLET_IMAGES;
      var lat = parseFloat(($("latitude") || {}).value);
      var lng = parseFloat(($("longitude") || {}).value);
      var startLat = isFinite(lat) ? lat : 20;
      var startLng = isFinite(lng) ? lng : 0;
      map = window.L.map("map").setView([startLat, startLng], isFinite(lat) ? 5 : 2);
      window.L.tileLayer(TILES, {
        maxZoom: 18,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);
      map.on("click", function (e) { place(e.latlng.lat, e.latlng.lng); });
      wireSearch();
      status("Click the map to set a location, or search for a place name above.");
    }).catch(function (err) {
      status("Map failed to load: " + err.message + ". You can still enter coordinates manually.");
    });
  }

  var button = document.getElementById("pick-on-map");
  if (button) button.addEventListener("click", open);
  window.MapPicker = { open: open, setStatus: status };
})();
