/* Bootstrap.
 *
 * Order matters: data first, then the map, then layers on `style.load`.
 * `load` fires once the first frame is painted, which is later than the point
 * at which sources and layers can be added, and on a slow tile fetch it can be
 * much later — `style.load` is the correct hook for style mutation.
 *
 * Labels use a handful of HTML markers rather than a `symbol` layer: no glyph
 * server is bundled, so a symbol layer would silently render nothing. Markers
 * are limited to the quarter names and the substation, which is a count that
 * stays cheap.
 */

import { Store } from "./data/store.js";
import { createMap, flyToCity, flyToGlobe, fitFeature, setBasemapTheme } from "./map/style.js";
import { addLayers, applySeverity, refreshData, setMapTheme } from "./map/layers.js";
import { Selection } from "./map/interactions.js";
import { Shell, probeReports } from "./ui/panels.js";
import { applyStaticText, applyTheme, getTheme, icons, t, watchPrefs } from "./ui/prefs.js";

const $ = (id) => document.getElementById(id);

function fail(message) {
  $("loading-text").innerHTML =
    `<strong>${t("couldNotStart")}</strong><br>${message}`;
  $("map-loading").classList.add("error");
  console.error(message);
}

async function boot() {
  applyTheme();
  applyStaticText();
  icons();
  setMapTheme(null, getTheme());
  $("loading-text").textContent = t("loadingGeometry");

  // The console either embeds the map or opens it in its own tab; either way it sends the replayed minutes.
  const host = window.parent !== window ? window.parent : window.opener;
  const followReplay = Boolean(host) && new URLSearchParams(location.search).get("mode") === "replay";
  const store = new Store({ followReplay });

  try {
    await store.load((msg) => { $("loading-text").textContent = msg; });
  } catch (err) {
    fail(
      String(err.message) +
      "<br><br>Build the geographic layer with <code>python -m src.geo.build</code>, " +
      "then serve the repository root (not <code>web/</code>) over HTTP — " +
      "<code>python -m http.server</code> — and open <code>/web/</code>."
    );
    return;
  }

  const cityView = store.manifest.city_view;
  const anchor = store.manifest.anchor;

  $("gh-city").textContent = `${anchor.city}, ${anchor.country}`;
  const globeSubtitle = () =>
    `${anchor.utility} · ${store.meters.features.length} MS212 ${t("meters")} · ` +
    `${store.feeders.features.length} ${t("lvFeeders")} · ` +
    `${store.neighborhoods.features.length} ${t("neighborhoods").toLowerCase()}`;
  $("gh-sub").textContent = globeSubtitle();

  $("scope-root").textContent = anchor.city;

  const map = createMap("map", getTheme());
  window.__energymind = { map, store };   // debugging handle only

  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

  let shell = null;
  let selection = null;

  // Panels animate their width; keep the canvas (and so the camera centre)
  // matched to the space they leave once the animation settles.
  $("app").addEventListener("transitionend", (e) => {
    if (e.target === $("app")) map.resize();
  });

  watchPrefs({
    onTheme: (theme) => {
      setBasemapTheme(map, theme);
      setMapTheme(map, theme);
      shell?.refreshAll(true);
    },
    onLang: () => {
      $("gh-sub").textContent = globeSubtitle();
      shell?.relocalize();
      if (!selection?.current) shell?.setScope(t(map.getZoom() < 5 ? "globalOverview" : "wholeNetwork"));
    },
  });

  if (followReplay) {
    window.addEventListener("message", (event) => {
      if (event.origin !== window.location.origin || event.source !== host) return;
      if (event.data?.type === "powersense-replay-frame") shell?.setReplayFrame(event.data);
    });
  }

  map.on("style.load", async () => {
    applySeverity(store, null);
    addLayers(map, store);
    setBasemapTheme(map, getTheme());

    selection = new Selection(map, () => {
      shell.renderInspector();
      if (document.getElementById("app").classList.contains("right-collapsed")) {
        document.getElementById("app").classList.remove("right-collapsed");
        map.resize();
      }
    });
    selection.attach();

    shell = new Shell({
      map,
      store,
      selection,
      fit: (feature, opts) => fitFeature(map, feature, opts),
      onTimeChange: () => {
        applySeverity(store, shell.atMs);
        refreshData(map, store);
      },
    });
    await probeReports();
    shell.init();
    if (followReplay) host.postMessage({ type: "powersense-map-ready" }, window.location.origin);

    addMarkers(map, store, (quarterId, feature) => {
      selection.select("quarter", quarterId, "hoods");
      fitFeature(map, feature, { padding: 60 });
    });

    $("map-loading").classList.add("hidden");

    // ── Camera modes ────────────────────────────────────────────────────
    const setView = (mode) => {
      $("btn-city").classList.toggle("is-active", mode === "city");
      $("btn-globe").classList.toggle("is-active", mode === "globe");
    };
    const enterCity = () => {
      map.resize();
      flyToCity(map, cityView);
      $("globe-hint").classList.add("hidden");
      setView("city");
      if (!selection.current) shell.setScope(t("wholeNetwork"));
    };
    const toGlobe = () => {
      selection.clear();
      flyToGlobe(map);
      $("globe-hint").classList.remove("hidden");
      setView("globe");
      shell.setScope(t("globalOverview"));
    };
    setView("globe");

    $("btn-enter").addEventListener("click", enterCity);
    $("btn-city").addEventListener("click", enterCity);
    $("btn-globe").addEventListener("click", toGlobe);

    // The globe hint is only meaningful while the camera is actually out in
    // space; the user can also zoom in by hand.
    map.on("moveend", () => {
      const z = map.getZoom();
      $("globe-hint").classList.toggle("hidden", z > 4);
      setView(z < 5 ? "globe" : "city");
      if (!selection.current) {
        shell.setScope(t(z < 5 ? "globalOverview" : "wholeNetwork"));
      }
    });

    map.on("error", (e) => console.warn("MapLibre:", e.error?.message ?? e));
  });
}

/** Quarter-name labels and the substation label, as HTML markers. */
function addMarkers(map, store, onQuarterClick) {
  for (const f of store.neighborhoods.features) {
    const p = f.properties;
    const el = document.createElement("div");
    el.className = "map-label map-label-hood";
    el.innerHTML =
      `<b>${p.name}</b>` +
      `<small>${p.meter_count} ${t("meters")}</small>`;
    el.title = "Quarter name from OpenStreetMap; extent derived from place points.";
    new maplibregl.Marker({ element: el, anchor: "center" })
      .setLngLat([p.label_lon, p.label_lat])
      .addTo(map);
    el.addEventListener("click", () => onQuarterClick(p.quarter_id, f));
  }

  for (const sub of store.substation.features) {
    const el = document.createElement("div");
    el.className = "map-label map-label-sub";
    el.innerHTML = `<b>${sub.properties.name}</b><small>${t("derivedPosition")}</small>`;
    el.title = sub.properties.note ?? "";
    new maplibregl.Marker({ element: el, anchor: "top" })
      .setLngLat(sub.geometry.coordinates)
      .addTo(map);
  }
}

boot();
