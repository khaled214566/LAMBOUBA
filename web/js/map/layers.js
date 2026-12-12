/* Sources, layers and visual encoding.
 *
 * Style is data-driven throughout: one layer per dataset with `match`/`case`
 * expressions, never one layer per feature. Selection and hover go through
 * `setFeatureState` so highlighting never rewrites source data.
 *
 * Severity is written into building and meter properties and pushed with
 * `setData` when the timeline moves; at 1,542 buildings and 50 meters that is
 * far cheaper than maintaining feature state for every row, and it keeps the
 * colour expression trivial. */

import { SEVERITY_COLOR, setSeverityTheme } from "../data/store.js";
import { t } from "../ui/prefs.js";

// `label` is a key into ui/prefs.js.
export const LAYER_GROUPS = [
  { id: "neighborhoods", label: "layerNeighborhoods", layers: ["hood-fill", "hood-line"], on: true,
    count: (s) => s.neighborhoods.features.length },
  { id: "buildings",     label: "layerBuildings",      layers: ["buildings-3d"],           on: true,
    count: (s) => s.buildings.features.length },
  { id: "roads",         label: "layerRoads",         layers: ["roads-line"],             on: false,
    count: (s) => s.roads.features.length },
  { id: "feeders",       label: "layerFeeders",       layers: ["feeder-casing", "feeder-line"], on: true,
    count: (s) => s.feeders.features.length },
  { id: "meters",        label: "layerMeters",        layers: ["meters-halo", "meters-dot"], on: true,
    count: (s) => s.meters.features.length },
  { id: "anomalies",     label: "layerAnomalies",    layers: ["anomaly-ring"],           on: true },
  { id: "substation",    label: "layerSubstation",        layers: ["substation-dot"],         on: true },
];

/** Non-status map colours, per console theme. */
const MAP_THEMES = {
  dark: {
    building: "#2b3137", hover: "#3d444d", selected: "#52b8a6", hood: "#8b929b",
    road: "#4a525b", casing: "#16191d", feeder: "#3fa08f", halo: "#969ca5",
    unseen: "#e4e2dc", outline: "#e4e2dc", substation: "#e8c547", subStroke: "#16191d",
  },
  light: {
    building: "#d3d8dd", hover: "#bfc6cc", selected: "#186357", hood: "#5b646e",
    road: "#a9b0b7", casing: "#ffffff", feeder: "#1f7a6c", halo: "#5b646e",
    unseen: "#1c2126", outline: "#1c2126", substation: "#c99a00", subStroke: "#1c2126",
  },
};
let C = MAP_THEMES.dark;

/** Colour expression shared by every status-bearing layer. */
const severityColor = (fallback) => [
  "match",
  ["get", "severity"],
  "healthy",  SEVERITY_COLOR.healthy,
  "warning",  SEVERITY_COLOR.warning,
  "critical", SEVERITY_COLOR.critical,
  "unknown",  SEVERITY_COLOR.unknown,
  fallback,
];

/** Writes current severity onto building features (those that host a meter)
 *  and onto meter features. Mutates the in-memory GeoJSON, then callers push
 *  it with setData. */
export function applySeverity(store, atMs) {
  for (const f of store.meters.features) {
    const id = f.properties.meter_id;
    f.properties.severity = store.meterSeverity(id, atMs);
    f.properties.active_episodes = store.episodesAt(id, atMs).length;
    // Copy the holdout flag onto the feature for the style expression.
    f.properties.unseen_in_training =
      store.meterStatus.get(id)?.unseen_in_training === true;
  }
  for (const f of store.buildings.features) {
    const meter = store.meterByBuilding.get(f.properties.osm_id);
    if (meter) {
      f.properties.severity = meter.properties.severity;
      f.properties.meter_id = meter.properties.meter_id;
    } else {
      f.properties.severity = null;
      f.properties.meter_id = null;
    }
  }
  for (const f of store.neighborhoods.features) {
    const s = store.quarterSummary(f.properties.quarter_id, atMs);
    f.properties.severity = s.worst;
    f.properties.meter_count_live = s.meterCount;
  }
}

/**
 * Fill colour for the 3D buildings.
 *
 * A building that hosts a meter takes that meter's status, so grid health
 * reads off the city itself rather than off a scatter of dots. Buildings with
 * no meter, and those whose severity the operator has muted, stay neutral.
 */
function buildingColor(muted) {
  const tinted = ["healthy", "warning", "critical", "unknown"].filter((s) => !muted.has(s));
  const match = ["match", ["get", "severity"]];
  for (const s of tinted) match.push(s, SEVERITY_COLOR[s]);
  match.push(C.building);

  return [
    "case",
    ["boolean", ["feature-state", "selected"], false], C.selected,
    ["boolean", ["feature-state", "hover"], false], C.hover,
    match,
  ];
}

const selectedOr = (color) =>
  ["case", ["boolean", ["feature-state", "selected"], false], C.selected, color];

/** Every theme-dependent paint property, as [layer, property, value]. */
function themedPaint(muted) {
  return [
    ["hood-fill", "fill-color", severityColor(C.hood)],
    ["hood-line", "line-color", selectedOr(C.hood)],
    ["roads-line", "line-color", C.road],
    ["buildings-3d", "fill-extrusion-color", buildingColor(muted)],
    ["feeder-casing", "line-color", C.casing],
    ["feeder-line", "line-color", selectedOr(C.feeder)],
    ["anomaly-ring", "circle-color", severityColor(C.halo)],
    ["anomaly-ring", "circle-stroke-color", severityColor(C.halo)],
    ["meters-halo", "circle-stroke-color", ["case", ["get", "unseen_in_training"], C.unseen, C.halo]],
    ["meters-dot", "circle-color", severityColor(C.halo)],
    ["meters-dot", "circle-stroke-color", C.outline],
    ["substation-dot", "circle-color", C.substation],
    ["substation-dot", "circle-stroke-color", C.subStroke],
  ];
}

let mutedNow = new Set();

/** Picks the palette for a theme; recolours the layers if they exist yet. */
export function setMapTheme(map, theme) {
  C = MAP_THEMES[theme] ?? MAP_THEMES.dark;
  setSeverityTheme(theme);
  if (!map) return;
  for (const [layer, prop, value] of themedPaint(mutedNow)) {
    if (map.getLayer(layer)) map.setPaintProperty(layer, prop, value);
  }
}

export function layerLabel(group) {
  return t(group.label);
}

export function addLayers(map, store) {
  // ── Sources ────────────────────────────────────────────────────────────
  // promoteId lets setFeatureState address features by their domain key
  // instead of an array index.
  map.addSource("hoods", {
    type: "geojson", data: store.neighborhoods, promoteId: "quarter_id",
  });
  map.addSource("roads", { type: "geojson", data: store.roads });
  map.addSource("buildings", {
    type: "geojson", data: store.buildings, promoteId: "osm_id",
  });
  map.addSource("feeders", {
    type: "geojson", data: store.feeders, promoteId: "feeder_id",
  });
  map.addSource("meters", {
    type: "geojson", data: store.meters, promoteId: "meter_id",
  });
  map.addSource("substation", { type: "geojson", data: store.substation });

  // ── Quarter boundaries ─────────────────────────────────────────────────
  map.addLayer({
    id: "hood-fill",
    type: "fill",
    source: "hoods",
    paint: {
      "fill-color": severityColor(C.hood),
      "fill-opacity": [
        "case",
        ["boolean", ["feature-state", "selected"], false], 0.22,
        ["boolean", ["feature-state", "hover"], false], 0.14,
        0.07,
      ],
    },
  });
  map.addLayer({
    id: "hood-line",
    type: "line",
    source: "hoods",
    paint: {
      "line-color": selectedOr(C.hood),
      "line-width": [
        "case",
        ["boolean", ["feature-state", "selected"], false], 2.6,
        1.2,
      ],
      // Dashed: these rings are derived extents, not administrative borders.
      "line-dasharray": [3, 2],
    },
  });

  // ── Streets ────────────────────────────────────────────────────────────
  map.addLayer({
    id: "roads-line",
    type: "line",
    source: "roads",
    layout: { "line-cap": "round", "line-join": "round", visibility: "none" },
    paint: {
      "line-color": C.road,
      "line-width": [
        "interpolate", ["linear"], ["zoom"],
        13, ["match", ["get", "highway"], "primary", 1.6, "secondary", 1.2, 0.5],
        17, ["match", ["get", "highway"], "primary", 5, "secondary", 3.6, 1.8],
      ],
      "line-opacity": 0.75,
    },
  });

  // ── 3D buildings ───────────────────────────────────────────────────────
  map.addLayer({
    id: "buildings-3d",
    type: "fill-extrusion",
    source: "buildings",
    minzoom: 13,
    paint: {
      "fill-extrusion-color": buildingColor(new Set()),
      "fill-extrusion-height": ["get", "height_m"],
      "fill-extrusion-base": 0,
      // Buildings hosting a meter read solid; the rest recede.
      "fill-extrusion-opacity": 0.92,
      "fill-extrusion-vertical-gradient": true,
    },
  });

  // ── Feeder trunks ──────────────────────────────────────────────────────
  map.addLayer({
    id: "feeder-casing",
    type: "line",
    source: "feeders",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": C.casing, "line-width": 6, "line-opacity": 0.7 },
  });
  map.addLayer({
    id: "feeder-line",
    type: "line",
    source: "feeders",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": selectedOr(C.feeder),
      "line-width": [
        "case",
        ["boolean", ["feature-state", "selected"], false], 3.4,
        2,
      ],
      // Dashed: the trunk route is derived, not surveyed.
      "line-dasharray": [2, 1.6],
      "line-opacity": 0.95,
    },
  });

  // ── Anomaly rings (drawn under the meter dots) ─────────────────────────
  map.addLayer({
    id: "anomaly-ring",
    type: "circle",
    source: "meters",
    filter: ["all", [">", ["get", "active_episodes"], 0],
             ["!=", ["get", "severity"], "healthy"]],
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 13, 7, 17, 20],
      "circle-color": severityColor(C.halo),
      "circle-opacity": 0.18,
      "circle-stroke-width": 1.4,
      "circle-stroke-color": severityColor(C.halo),
      "circle-stroke-opacity": 0.85,
    },
  });

  // ── Meters ─────────────────────────────────────────────────────────────
  map.addLayer({
    id: "meters-halo",
    type: "circle",
    source: "meters",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 13, 4.5, 17, 10],
      "circle-color": "rgba(0,0,0,0)",
      // A dashed look is not available on circles, so meters the model never
      // trained on get a brighter, thicker ring instead; the inspector and
      // legend state it in words as well.
      "circle-stroke-width": ["case", ["get", "unseen_in_training"], 2.4, 1.2],
      "circle-stroke-color": ["case", ["get", "unseen_in_training"], C.unseen, C.halo],
    },
  });
  map.addLayer({
    id: "meters-dot",
    type: "circle",
    source: "meters",
    paint: {
      // One zoom interpolation only: MapLibre rejects a style that nests two
      // zoom-based interpolate expressions, so the selected state varies the
      // stop values rather than the expression.
      "circle-radius": [
        "interpolate", ["linear"], ["zoom"],
        13, ["case", ["boolean", ["feature-state", "selected"], false], 5, 3],
        17, ["case", ["boolean", ["feature-state", "selected"], false], 10, 6.5],
      ],
      "circle-color": severityColor(C.halo),
      "circle-stroke-width": ["case", ["boolean", ["feature-state", "selected"], false], 2, 0],
      "circle-stroke-color": C.outline,
    },
  });

  // ── Substation ─────────────────────────────────────────────────────────
  map.addLayer({
    id: "substation-dot",
    type: "circle",
    source: "substation",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 12, 5, 17, 11],
      "circle-color": C.substation,
      "circle-stroke-width": 1.6,
      "circle-stroke-color": C.subStroke,
    },
  });
}

export function refreshData(map, store) {
  map.getSource("meters")?.setData(store.meters);
  map.getSource("buildings")?.setData(store.buildings);
  map.getSource("hoods")?.setData(store.neighborhoods);
}

export function setGroupVisible(map, groupId, visible) {
  const group = LAYER_GROUPS.find((g) => g.id === groupId);
  if (!group) return;
  for (const id of group.layers) {
    if (map.getLayer(id)) {
      map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
    }
  }
}

/**
 * Hides the severities the operator has muted. Muting is expressed as a set of
 * severities rather than Tier-1 names because the KPI chips, the checkbox list
 * and the map all have to agree on one notion of "hidden", and severity is the
 * only one of the two that the map layers actually carry.
 */
export function setSeverityFilter(map, muted) {
  mutedNow = new Set(muted);
  const base = muted.size
    ? ["!", ["in", ["get", "severity"], ["literal", [...muted]]]]
    : null;

  for (const id of ["meters-dot", "meters-halo"]) {
    if (map.getLayer(id)) map.setFilter(id, base);
  }
  if (map.getLayer("anomaly-ring")) {
    map.setFilter("anomaly-ring", [
      "all",
      [">", ["get", "active_episodes"], 0],
      ["!=", ["get", "severity"], "healthy"],
      ...(base ? [base] : []),
    ]);
  }
  // Buildings keep their footprint but lose the status tint when muted.
  if (map.getLayer("buildings-3d")) {
    map.setPaintProperty("buildings-3d", "fill-extrusion-color", buildingColor(muted));
  }
}
