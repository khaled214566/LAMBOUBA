/* Data access and domain joins.
 *
 * The geographic bundle comes from `python -m src.geo.build`. Detector data
 * comes from the same bundle in standalone mode, or from the current console
 * replay minute when embedded in PowerSense. */

const GEO_BASE = "../data/geo/";

export const SEVERITIES = ["healthy", "warning", "critical", "unknown"];

//: Must stay in step with the --green/--orange/--red/--grey-status custom
//: properties in css/app.css (the console's status colours), per theme: the
//: map and the chrome have to agree. Updated in place by setSeverityTheme().
const SEVERITY_THEMES = {
  dark:  { healthy: "#74b27a", warning: "#d9a23a", critical: "#e0645a", unknown: "#8b929b" },
  light: { healthy: "#3d8645", warning: "#a86f00", critical: "#c0392f", unknown: "#6b737c" },
};
export const SEVERITY_COLOR = { ...SEVERITY_THEMES.dark };

export function setSeverityTheme(theme) {
  Object.assign(SEVERITY_COLOR, SEVERITY_THEMES[theme] ?? SEVERITY_THEMES.dark);
}

const SEVERITY_RANK = { healthy: 0, unknown: 1, warning: 2, critical: 3 };

/** Tier-1 group -> severity. Mirrors src/geo/status.py so the map and the
 *  metrics cannot drift apart. */
export const TIER1_SEVERITY = {
  NORMAL: "healthy",
  DATA_QUALITY_ISSUE: "unknown",
  EQUIPMENT_FAULT: "warning",
  GENUINE_GRID_EVENT: "warning",
  FALSIFICATION_ATTACK: "critical",
};

export const TIER1_LABELS = {
  NORMAL: "Normal",
  FALSIFICATION_ATTACK: "Falsification attack",
  GENUINE_GRID_EVENT: "Genuine grid event",
  EQUIPMENT_FAULT: "Equipment fault",
  DATA_QUALITY_ISSUE: "Data-quality issue",
};

export function prettyClass(s) {
  if (!s) return "—";
  return String(s).replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export function worseOf(a, b) {
  return (SEVERITY_RANK[b] ?? 0) > (SEVERITY_RANK[a] ?? 0) ? b : a;
}

async function getJSON(name) {
  const res = await fetch(GEO_BASE + name, { cache: "no-cache" });
  if (!res.ok) {
    throw new Error(
      `Could not load ${name} (HTTP ${res.status}). Run \`python -m src.geo.build\` ` +
      `and serve the project root over HTTP.`
    );
  }
  return res.json();
}

export class Store {
  constructor({ followReplay = false } = {}) {
    this.followReplay = followReplay;
    this.manifest = null;
    this.buildings = null;
    this.roads = null;
    this.neighborhoods = null;
    this.meters = null;
    this.feeders = null;
    this.substation = null;
    this.status = null;

    /** meter_id -> status record */
    this.meterStatus = new Map();
    /** meter_id -> episode[] */
    this.episodesByMeter = new Map();
    /** building osm_id -> meter feature */
    this.meterByBuilding = new Map();
    /** quarter_id -> meter features */
    this.metersByQuarter = new Map();
    /** feeder_id -> meter features */
    this.metersByFeeder = new Map();

    this.timeBuckets = [];
  }

  async load(onProgress = () => {}) {
    onProgress("Reading manifest…");
    this.manifest = await getJSON("manifest.json");

    onProgress("Loading buildings and streets…");
    [this.buildings, this.roads] = await Promise.all([
      getJSON("buildings.geojson"),
      getJSON("roads.geojson"),
    ]);

    onProgress("Loading network topology…");
    [this.neighborhoods, this.meters, this.feeders, this.substation] = await Promise.all([
      getJSON("neighborhoods.geojson"),
      getJSON("meters.geojson"),
      getJSON("feeders.geojson"),
      getJSON("substation.geojson"),
    ]);

    if (!this.followReplay) {
      // The geometry build can run without a detector.
      onProgress("Loading detector output…");
      try {
        this.status = await getJSON("status.json");
      } catch (err) {
        console.warn("No status layer available:", err.message);
      }
    }

    this.#index();
    return this;
  }

  updateReplay({ timestamp, meters, alerts, unseenMeters }) {
    const unseen = new Set(unseenMeters);
    this.meterStatus.clear();
    for (const [id, { prediction }] of Object.entries(meters)) {
      this.meterStatus.set(id, {
        latest_timestamp: timestamp,
        latest_pred_label_25: prediction.label,
        latest_pred_label_tier1: prediction.tier1,
        latest_confidence: prediction.confidence,
        unseen_in_training: unseen.has(id),
      });
    }

    this.episodesByMeter.clear();
    for (const alert of alerts) {
      if (!alert.active) continue;
      const startMs = Date.parse(alert.start);
      const ep = {
        ...alert,
        pred_label_25: alert.label,
        pred_label_tier1: alert.tier1,
        severity: TIER1_SEVERITY[alert.tier1] ?? "unknown",
        detected: true,
        detection_delay_min: (Date.parse(alert.report_time) - startMs) / 60000,
        startMs,
        endMs: Date.parse(timestamp),
      };
      if (!this.episodesByMeter.has(alert.meter_id)) this.episodesByMeter.set(alert.meter_id, []);
      this.episodesByMeter.get(alert.meter_id).push(ep);
    }
  }

  #index() {
    for (const f of this.meters.features) {
      const p = f.properties;
      if (p.building_osm_id) this.meterByBuilding.set(p.building_osm_id, f);
      if (p.quarter_id) {
        if (!this.metersByQuarter.has(p.quarter_id)) this.metersByQuarter.set(p.quarter_id, []);
        this.metersByQuarter.get(p.quarter_id).push(f);
      }
      if (!this.metersByFeeder.has(p.feeder_id)) this.metersByFeeder.set(p.feeder_id, []);
      this.metersByFeeder.get(p.feeder_id).push(f);
    }

    if (!this.status) return;

    for (const [meterId, rec] of Object.entries(this.status.meters || {})) {
      this.meterStatus.set(meterId, rec);
    }
    for (const ep of this.status.episodes || []) {
      if (!this.episodesByMeter.has(ep.meter_id)) this.episodesByMeter.set(ep.meter_id, []);
      this.episodesByMeter.get(ep.meter_id).push({
        ...ep,
        startMs: Date.parse(ep.start),
        endMs: Date.parse(ep.end),
      });
    }
    this.timeBuckets = (this.status.timeline || []).map((b) => ({ ...b, ms: Date.parse(b.t) }));
  }

  get operationalDate() {
    return this.status?.operational_date ?? null;
  }

  /** Severity for one meter. With `atMs` null this is the worst severity seen
   *  across the whole operational day; otherwise it reflects only the episodes
   *  active at that instant, so scrubbing the timeline shows the grid as it
   *  actually stood. */
  meterSeverity(meterId, atMs = null) {
    const rec = this.meterStatus.get(meterId);
    if (!rec) return "unknown";
    if (atMs === null) return rec.worst_severity ?? "healthy";

    let sev = "healthy";
    let touched = false;
    for (const ep of this.episodesByMeter.get(meterId) ?? []) {
      if (atMs >= ep.startMs && atMs <= ep.endMs) {
        sev = worseOf(sev, ep.severity);
        touched = true;
      }
    }
    return touched ? sev : "healthy";
  }

  episodesAt(meterId, atMs = null) {
    const all = this.episodesByMeter.get(meterId) ?? [];
    if (atMs === null) return all;
    return all.filter((e) => atMs >= e.startMs && atMs <= e.endMs);
  }

  /** Rollup for a quarter: meter count, severity mix and worst severity. */
  quarterSummary(quarterId, atMs = null) {
    const meters = this.metersByQuarter.get(quarterId) ?? [];
    const counts = { healthy: 0, warning: 0, critical: 0, unknown: 0 };
    let worst = "healthy";
    let episodes = 0;

    for (const m of meters) {
      const id = m.properties.meter_id;
      const sev = this.meterSeverity(id, atMs);
      counts[sev] = (counts[sev] ?? 0) + 1;
      worst = worseOf(worst, sev);
      episodes += this.episodesAt(id, atMs).length;
    }
    return { meterCount: meters.length, counts, worst, episodes, meters };
  }

  feederSummary(feederId, atMs = null) {
    const meters = this.metersByFeeder.get(feederId) ?? [];
    const counts = { healthy: 0, warning: 0, critical: 0, unknown: 0 };
    let worst = "healthy";
    for (const m of meters) {
      const sev = this.meterSeverity(m.properties.meter_id, atMs);
      counts[sev] = (counts[sev] ?? 0) + 1;
      worst = worseOf(worst, sev);
    }
    return { meterCount: meters.length, counts, worst, meters };
  }

  /** Search across meters, quarters and feeders. */
  search(query) {
    const q = query.trim().toLowerCase();
    if (q.length < 2) return [];
    const out = [];

    for (const f of this.neighborhoods.features) {
      const p = f.properties;
      if (p.name.toLowerCase().includes(q)) {
        out.push({ kind: "quarter", id: p.quarter_id, label: p.name, sub: p.place });
      }
    }
    for (const f of this.feeders.features) {
      const id = f.properties.feeder_id;
      const pretty = id.replace("feeder_", "feeder ");
      if (id.toLowerCase().includes(q) || pretty.includes(q)) {
        out.push({ kind: "feeder", id, label: pretty.replace("feeder", "Feeder"),
                   sub: `${f.properties.meter_count} meters` });
      }
    }
    for (const f of this.meters.features) {
      const p = f.properties;
      if (p.meter_id.toLowerCase().includes(q)) {
        out.push({ kind: "meter", id: p.meter_id, label: p.meter_id, sub: p.quarter_name });
      }
    }
    return out.slice(0, 40);
  }

  buildingById(osmId) {
    return this.buildings.features.find((f) => f.properties.osm_id === osmId) ?? null;
  }

  meterById(meterId) {
    return this.meters.features.find((f) => f.properties.meter_id === meterId) ?? null;
  }

  feederById(feederId) {
    return this.feeders.features.find((f) => f.properties.feeder_id === feederId) ?? null;
  }

  quarterById(quarterId) {
    return this.neighborhoods.features.find((f) => f.properties.quarter_id === quarterId) ?? null;
  }
}
