/* Operator shell: KPI strip, left navigation, inspector, timeline.
 *
 * The standalone map uses data/geo/; the embedded map follows the console's
 * current test minute. Missing readings stay missing, and derived geometry
 * says so in words, not only in colour.
 *
 * The standalone map opens on a *moment* in the operational day rather than on the
 * whole-day worst case. Across a day almost every meter touches some fault at
 * some point, so the whole-day view paints the city red and tells an operator
 * nothing; the instantaneous view is the actual operating picture, and
 * "Worst today" stays one click away.
 */

import { SEVERITIES, TIER1_LABELS, prettyClass } from "../data/store.js";
import { LAYER_GROUPS, layerLabel, setGroupVisible, setSeverityFilter } from "../map/layers.js";
import { esc } from "../map/interactions.js";
import { t, icons } from "./prefs.js";

// A confidence (0–1) as a one-decimal percentage that reads 100 only when it is exactly 1.
function pctNum(p) {
  const n = Number(p);
  const v = Math.round(n * 1000) / 10;
  return (v >= 100 && n < 1 ? 99.9 : v).toFixed(1);
}

const $ = (id) => document.getElementById(id);

const SEV_KEY = { healthy: "nominalCap", warning: "warningCap", critical: "criticalCap", unknown: "degradedCap" };
const SEV_LABEL = new Proxy({}, { get: (_, sev) => t(SEV_KEY[sev] ?? sev) });
const tierLabel = (tier) => (tier in TIER1_LABELS ? t(`tier${tier}`) : tier);
const feederName = (id) => String(id).replace("feeder_", `${t("feeder")} `);

const TIER_SEV = {
  NORMAL: "healthy",
  DATA_QUALITY_ISSUE: "unknown",
  EQUIPMENT_FAULT: "warning",
  GENUINE_GRID_EVENT: "warning",
  FALSIFICATION_ATTACK: "critical",
};

const PROVENANCE_KEY = {
  real: "provWordReal",
  synthetic_from_topology: "provWordTopology",
  derived_from_osm_place_points: "provWordPlace",
};

/** True when the page is served by `python -m src.geo.serve` with a deployed
 * escalator, so field reports can be generated on click. With a plain static
 * server the API is absent and no report button is shown. */
let REPORTS_ON = false;
/** True when the server can investigate root causes (v5 dataset). */
let ROOT_CAUSE_ON = false;

export async function probeReports() {
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    if (!res.ok) return false;
    const h = await res.json();
    REPORTS_ON = Boolean(h.reports);
    ROOT_CAUSE_ON = Boolean(h.root_cause);
  } catch {
    REPORTS_ON = false;
    ROOT_CAUSE_ON = false;
  }
  return REPORTS_ON;
}

/** The minute the report explains: when the episode was confirmed, else its end. */
function reportTime(ep) {
  if (ep.report_time) return ep.report_time;
  if (ep.detected && ep.detection_delay_min != null) {
    return new Date(Date.parse(ep.start) + ep.detection_delay_min * 60000).toISOString();
  }
  return ep.end;
}

function reportLinks(ep) {
  if (!REPORTS_ON || !ep.meter_id) return "";
  const eligible = ROOT_CAUSE_ON && ep.rc_eligible !== false;
  const q = (lang) =>
    `/api/report?meter=${encodeURIComponent(ep.meter_id)}&time=${encodeURIComponent(reportTime(ep))}&lang=${lang}${eligible ? "&root_cause=1" : ""}`;
  const rc = eligible
    ? `<div class="rc-box" data-meter="${esc(ep.meter_id)}" data-time="${esc(reportTime(ep))}">` +
      `<button type="button" class="rc-btn">${t("rcGenerate")}</button>` +
      `<select class="rc-lang" aria-label="${t("rcLang")}">` +
      `<option value="en">EN</option><option value="fr">FR</option></select>` +
      `<div class="rc-result"></div></div>`
    : "";
  return (
    `<div class="ep-report">${t("fieldReport")} ` +
    `<a data-lang="en" href="${q("en")}" target="_blank" rel="noopener">EN</a>` +
    `<a data-lang="fr" href="${q("fr")}" target="_blank" rel="noopener">FR</a></div>` +
    rc
  );
}

const RC_SOURCE = {
  llm: ["rcLlm", "rc-llm"],
  rule: ["rcRule", "rc-rule"],
  rule_fallback: ["rcFallback", "rc-fallback"],
};

function rcHTML(v) {
  const [srcKey, srcCls] = RC_SOURCE[v.source] ?? [v.source, "rc-rule"];
  const srcText = t(srcKey);
  const who = [v.provider, v.model].filter(Boolean).join(" · ");
  const source = v.source === "llm" && who ? `${srcText} (${who})` : srcText;
  const conf = v.confidence == null ? "—" : `${pctNum(v.confidence)} %`;
  const trail = (v.evidence ?? [])
    .map((e) => `<li><b>${esc(e.tool)}</b> — ${esc(e.fact)}</li>`).join("");
  return (
    `<div class="rc-cause"><b>${esc(v.cause_description ?? v.cause)}</b></div>` +
    `<div class="ep-meta"><code>${esc(v.cause)}</code> · ${t("confidence")} ${conf} ` +
    `<span class="rc-src ${srcCls}">${esc(source)}</span></div>` +
    (v.suggested_family
      ? `<div class="ep-meta">${t("rcSuggested")} <b>${esc(v.suggested_family)}</b>` +
        (v.suggested_family_name ? ` (${esc(v.suggested_family_name)})` : "") + `</div>`
      : "") +
    (v.runner_up
      ? `<div class="ep-meta">${t("rcRunnerUp")} ${esc(v.runner_up_description ?? v.runner_up)}</div>` : "") +
    (v.explanation ? `<div class="rc-expl">${esc(v.explanation)}</div>` : "") +
    (trail ? `<ol class="rc-trail">${trail}</ol>` : "")
  );
}

/** One delegated handler for every "Generate root cause" button. */
document.addEventListener("click", async (ev) => {
  const btn = ev.target.closest?.(".rc-btn");
  if (!btn) return;
  const box = btn.closest(".rc-box");
  const out = box.querySelector(".rc-result");
  const lang = box.querySelector(".rc-lang")?.value || "en";
  const url = `/api/root_cause?meter=${encodeURIComponent(box.dataset.meter)}` +
    `&time=${encodeURIComponent(box.dataset.time)}&lang=${lang}`;
  btn.disabled = true;
  out.innerHTML = `<span class="rc-spin" aria-hidden="true"></span> ${t("rcInvestigating")}`;
  try {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) {
      out.innerHTML = `<div class="rc-msg">${esc(await res.text())}</div>`;
      return;
    }
    // The EN and FR report links already ask for the finished investigation (root_cause=1);
    // the server translates it when the report language differs.
    out.innerHTML = rcHTML(await res.json());
  } catch (err) {
    out.innerHTML = `<div class="rc-msg">${t("rcFailed")} ${esc(String(err))}</div>`;
  } finally {
    btn.disabled = false;
  }
});

/** Playback: one timeline bucket every 900 ms. */
const PLAY_INTERVAL_MS = 900;

export class Shell {
  constructor({ map, store, selection, fit, onTimeChange }) {
    this.map = map;
    this.store = store;
    this.selection = selection;
    this.fit = fit;
    this.onTimeChange = onTimeChange;

    /** null = whole-day worst case; otherwise epoch ms of the selected bucket. */
    this.atMs = null;
    this.mutedSeverities = new Set();
    this._timer = null;
  }

  init() {
    this.#buildLayerList();
    this.#buildTierFilter();
    this.#buildHoodList();
    this.#buildFeederList();
    this.#buildTimeline();
    this.#wireSearch();
    this.#wireChrome();
    this.#buildReplayBadge();

    // Open on a real moment, not the whole-day worst case.
    const buckets = this.store.timeBuckets;
    if (buckets.length) {
      const i = Math.min(buckets.length - 1, Math.floor(buckets.length / 3));
      $("tl-range").value = String(i);
      this.atMs = buckets[i].ms;
    }
    this.refreshAll();
  }

  setReplayFrame(frame) {
    this.store.updateReplay(frame);
    this.atMs = Date.parse(frame.timestamp);
    this.refreshAll(true);
  }

  /** Recomputes everything that depends on the selected instant. */
  refreshAll(preserveInspector = false) {
    this.#refreshClock();
    this.#refreshKPIs();
    this.#refreshHoodList();
    this.#refreshFeederList();
    this.#refreshAlarmList();
    if (!this.store.followReplay) this.#drawTimeline();
    this.onTimeChange();
    this.renderInspector(preserveInspector);
  }

  // ── Top bar ────────────────────────────────────────────────────────────
  #buildReplayBadge() {
    const s = this.store.status;
    const badge = $("replay-badge");
    $("replay-mode").textContent = t("replay");
    if (this.store.followReplay) {
      $("replay-detail").textContent = t("followDetail");
      badge.title = t("followTitle");
      return;
    }
    if (!s) {
      badge.classList.add("is-error");
      $("replay-mode").textContent = t("noModel");
      $("replay-detail").textContent = t("geometryOnly");
      badge.title = t("noModelTitle");
      return;
    }
    const rule = s.confirmation_rule ?? {};
    $("replay-detail").textContent = `${rule.k ?? "?"}-of-${rule.n ?? "?"} · ${s.detector}`;
    badge.title =
      `Replay of ${s.operational_date} — recorded held-out telemetry scored by ` +
      `${s.detector}, not a live feed. An episode is confirmed when ${rule.k} of ` +
      `${rule.n} consecutive predictions agree. Built ${s.generated_at}.`;
  }

  #refreshKPIs() {
    $("kpi-meters").textContent = this.store.meters.features.length;
    const counts = { healthy: 0, warning: 0, critical: 0, unknown: 0 };
    for (const f of this.store.meters.features) {
      const sev = this.store.meterSeverity(f.properties.meter_id, this.atMs);
      counts[sev] = (counts[sev] ?? 0) + 1;
    }
    for (const sev of SEVERITIES) {
      const el = $(`kpi-${sev}`);
      if (el) el.textContent = counts[sev];
    }
  }

  setScope(text) {
    $("scope-value").textContent = text;
  }

  /** Re-renders every generated string after a language change. */
  relocalize() {
    this.#buildLayerList();
    this.#buildTierFilter();
    for (const sev of this.mutedSeverities) {
      const input = document.querySelector(`#tier-filter input[data-sev="${sev}"]`);
      if (input) input.checked = false;
    }
    this.#buildReplayBadge();
    this.refreshAll(false);
  }

  // ── Layers ─────────────────────────────────────────────────────────────
  #buildLayerList() {
    const ul = $("layer-list");
    ul.innerHTML = "";
    for (const g of LAYER_GROUPS) {
      const li = document.createElement("li");
      li.innerHTML =
        `<label><input type="checkbox" ${this.#layerOn(g) ? "checked" : ""}><span class="tgl"></span>` +
        `<span>${esc(layerLabel(g))}</span>` +
        (g.count ? `<span class="lcount">${g.count(this.store)}</span>` : "") +
        `</label>`;
      ul.appendChild(li);
      li.querySelector("input").addEventListener("change", (e) =>
        setGroupVisible(this.map, g.id, e.target.checked));
    }
  }

  #layerOn(g) {
    const id = g.layers[0];
    return this.map.getLayer(id) ? this.map.getLayoutProperty(id, "visibility") !== "none" : g.on;
  }

  #buildTierFilter() {
    const ul = $("tier-filter");
    ul.innerHTML = "";
    for (const tier of Object.keys(TIER1_LABELS)) {
      const label = tierLabel(tier);
      const sev = TIER_SEV[tier];
      const li = document.createElement("li");
      li.innerHTML =
        `<label><input type="checkbox" checked data-sev="${sev}">` +
        `<span class="tgl"></span>` +
        `<span class="tier-swatch sw-${sev}" style="background:var(--${sev})"></span>` +
        `<span>${esc(label)}</span></label>`;
      ul.appendChild(li);
      li.querySelector("input").addEventListener("change", (e) => {
        this.#setSeverityMuted(sev, !e.target.checked);
      });
    }
    const note = document.createElement("li");
    note.className = "muted";
    note.textContent = t("filterNote");
    ul.appendChild(note);
  }

  /** Single source of truth for which severities are visible. */
  #setSeverityMuted(sev, muted) {
    if (muted) this.mutedSeverities.add(sev);
    else this.mutedSeverities.delete(sev);

    setSeverityFilter(this.map, this.mutedSeverities);

    // Keep the KPI chips and the checkbox list in agreement.
    for (const btn of document.querySelectorAll(".kpi-sev")) {
      btn.classList.toggle("is-muted", this.mutedSeverities.has(btn.dataset.sev));
    }
    for (const input of document.querySelectorAll("#tier-filter input[data-sev]")) {
      input.checked = !this.mutedSeverities.has(input.dataset.sev);
    }
    this.#refreshAlarmList();
  }

  // ── Neighborhoods / feeders / episodes ─────────────────────────────────
  #buildHoodList() {
    const ul = $("hood-list");
    ul.innerHTML = "";
    const hoods = [...this.store.neighborhoods.features].sort(
      (a, b) => b.properties.meter_count - a.properties.meter_count);
    $("hood-count").textContent = hoods.length;

    for (const f of hoods) {
      const li = document.createElement("li");
      li.dataset.quarter = f.properties.quarter_id;
      li.addEventListener("click", () => {
        this.selection.select("quarter", f.properties.quarter_id, "hoods");
        this.fit(f, { padding: 70 });
      });
      ul.appendChild(li);
    }
  }

  #refreshHoodList() {
    for (const li of $("hood-list").children) {
      const f = this.store.quarterById(li.dataset.quarter);
      if (!f) continue;
      const p = f.properties;
      const s = this.store.quarterSummary(p.quarter_id, this.atMs);
      li.innerHTML =
        `<span class="e-name">${esc(p.name)}</span>` +
        `<span class="e-sub">${esc(p.place ?? "")}</span>` +
        `<span class="e-right"><span class="e-count">${p.meter_count}</span>` +
        `${sevBar(s.counts, s.meterCount)}</span>`;
    }
  }

  #buildFeederList() {
    const ul = $("feeder-list");
    ul.innerHTML = "";
    const feeders = this.store.feeders.features;
    $("feeder-count").textContent = feeders.length;
    for (const f of feeders) {
      const li = document.createElement("li");
      li.dataset.feeder = f.properties.feeder_id;
      li.addEventListener("click", () => {
        this.selection.select("feeder", f.properties.feeder_id, "feeders");
        this.fit(f, { padding: 80 });
      });
      ul.appendChild(li);
    }
  }

  #refreshFeederList() {
    for (const li of $("feeder-list").children) {
      const f = this.store.feederById(li.dataset.feeder);
      if (!f) continue;
      const p = f.properties;
      const s = this.store.feederSummary(p.feeder_id, this.atMs);
      li.innerHTML =
        `<span class="e-name">${esc(feederName(p.feeder_id))}</span>` +
        `<span class="e-sub">${p.trunk_length_m} m · ${p.bearing_deg}&deg;</span>` +
        `<span class="e-right"><span class="e-count">${p.meter_count}</span>` +
        `${sevBar(s.counts, s.meterCount)}</span>`;
    }
  }

  /** Episodes active at the selected instant, worst first. */
  #refreshAlarmList() {
    const ul = $("alarm-list");
    ul.innerHTML = "";

    const rank = { critical: 0, warning: 1, unknown: 2, healthy: 3 };
    const rows = [];
    for (const f of this.store.meters.features) {
      const id = f.properties.meter_id;
      for (const ep of this.store.episodesAt(id, this.atMs)) {
        if (ep.severity === "healthy") continue;
        if (this.mutedSeverities.has(ep.severity)) continue;
        rows.push({ id, ep });
      }
    }
    rows.sort((a, b) =>
      (rank[a.ep.severity] - rank[b.ep.severity]) || a.id.localeCompare(b.id));

    $("alarm-count").textContent = rows.length;
    if (!rows.length) {
      ul.innerHTML = `<li class="empty-row">${t("noEpisodesNow")}</li>`;
      return;
    }

    for (const { id, ep } of rows.slice(0, 80)) {
      const li = document.createElement("li");
      li.className = `sv-${ep.severity}`;
      li.innerHTML =
        `<span class="e-name">${esc(prettyClass(ep.pred_label_25))}</span>` +
        `<span class="e-sub">${esc(id)}</span>` +
        `<span class="e-right"><span class="sev-pill sev-${ep.severity}">` +
        `${SEV_LABEL[ep.severity]}</span>` +
        `<span class="e-count">${ep.duration_min}m</span></span>`;
      li.addEventListener("click", () => {
        this.selection.select("meter", id, "meters");
        const f = this.store.meterById(id);
        if (f) this.fit(f, { padding: 240, maxZoom: 17.5 });
      });
      ul.appendChild(li);
    }
    if (rows.length > 80) {
      const li = document.createElement("li");
      li.className = "empty-row";
      li.textContent = t("andMore", rows.length - 80);
      ul.appendChild(li);
    }
  }

  #markActive() {
    const sel = this.selection.current;
    for (const li of $("hood-list").children) {
      li.classList.toggle("active",
        sel?.kind === "quarter" && li.dataset.quarter === String(sel.id));
    }
    for (const li of $("feeder-list").children) {
      li.classList.toggle("active",
        sel?.kind === "feeder" && li.dataset.feeder === String(sel.id));
    }
  }

  // ── Search ─────────────────────────────────────────────────────────────
  #wireSearch() {
    const input = $("search");
    const out = $("search-results");

    input.addEventListener("input", () => {
      const hits = this.store.search(input.value);
      out.innerHTML = "";
      for (const h of hits) {
        const li = document.createElement("li");
        li.innerHTML =
          `<span class="r-kind">${esc(t(`kind${h.kind}`))}</span>${esc(h.label)}` +
          (h.sub ? `<small>${esc(h.sub)}</small>` : "");
        li.addEventListener("click", () => {
          const src = { quarter: "hoods", feeder: "feeders", meter: "meters" }[h.kind];
          this.selection.select(h.kind, h.id, src);
          const f =
            h.kind === "meter"   ? this.store.meterById(h.id)
          : h.kind === "quarter" ? this.store.quarterById(h.id)
          :                        this.store.feederById(h.id);
          if (f) this.fit(f, { padding: h.kind === "meter" ? 240 : 80, maxZoom: 17.5 });
          out.innerHTML = "";
          input.value = "";
        });
        out.appendChild(li);
      }
    });

    input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { input.value = ""; out.innerHTML = ""; input.blur(); }
    });
  }

  #wireChrome() {
    $("left-toggle").addEventListener("click", () => {
      document.getElementById("app").classList.toggle("left-collapsed");
      this.map.resize();
    });
    $("right-toggle").addEventListener("click", () => {
      document.getElementById("app").classList.toggle("right-collapsed");
      this.map.resize();
    });

    const legend = $("legend");
    $("legend-toggle").addEventListener("click", (e) => {
      const open = legend.classList.toggle("collapsed") === false;
      e.currentTarget.setAttribute("aria-expanded", String(open));
    });

    const chip = $("prov-chip");
    const pop = $("prov-pop");
    chip.addEventListener("click", () => {
      const open = pop.hidden;
      pop.hidden = !open;
      chip.setAttribute("aria-expanded", String(open));
    });

    // Collapsible left-panel sections.
    for (const head of document.querySelectorAll(".pane-head")) {
      head.addEventListener("click", () => head.closest(".pane").classList.toggle("is-closed"));
    }

    // KPI chips double as severity filters.
    for (const btn of document.querySelectorAll(".kpi-sev")) {
      btn.addEventListener("click", () =>
        this.#setSeverityMuted(btn.dataset.sev, !this.mutedSeverities.has(btn.dataset.sev)));
    }

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && document.activeElement?.id !== "search") {
        this.selection.clear();
        pop.hidden = true;
        chip.setAttribute("aria-expanded", "false");
      }
      if (!this.store.followReplay && e.key === " " && e.target === document.body) {
        e.preventDefault();
        this.#togglePlay();
      }
    });
  }

  // ── Timeline ───────────────────────────────────────────────────────────
  #buildTimeline() {
    if (this.store.followReplay) {
      $("app").classList.add("follow-replay");
      return;
    }
    const buckets = this.store.timeBuckets;
    const range = $("tl-range");

    if (!buckets.length) {
      range.disabled = true;
      $("btn-play").disabled = true;
      $("tl-time").textContent = "--:--";
      $("tl-date").textContent = t("noTimeline");
      return;
    }

    range.min = 0;
    range.max = buckets.length - 1;
    range.disabled = false;

    range.addEventListener("input", () => {
      this.#stopPlay();
      this.atMs = buckets[Number(range.value)].ms;
      this.refreshAll();
    });

    $("btn-whole-day").addEventListener("click", () => {
      this.#stopPlay();
      this.atMs = this.atMs === null ? buckets[Number(range.value)].ms : null;
      $("btn-whole-day").classList.toggle("is-active", this.atMs === null);
      this.refreshAll();
    });

    $("btn-play").addEventListener("click", () => this.#togglePlay());

    this.#buildAxis();
    new ResizeObserver(() => { this.#drawTimeline(); this.#buildAxis(); })
      .observe($("tl-canvas").parentElement);
  }

  #buildAxis() {
    const buckets = this.store.timeBuckets;
    const axis = $("tl-axis");
    axis.innerHTML = "";
    if (!buckets.length) return;
    // A label every three hours keeps the strip readable at any panel width.
    for (let i = 0; i < buckets.length; i++) {
      const d = new Date(buckets[i].ms);
      if (d.getUTCHours() % 3 !== 0 || d.getUTCMinutes() !== 0) continue;
      const span = document.createElement("span");
      span.style.left = `${((i + 0.5) / buckets.length) * 100}%`;
      span.textContent = String(d.getUTCHours()).padStart(2, "0") + ":00";
      axis.appendChild(span);
    }
  }

  #togglePlay() {
    if (this._timer) { this.#stopPlay(); return; }
    const buckets = this.store.timeBuckets;
    if (!buckets.length) return;
    $("btn-play").classList.add("is-playing");
    this._timer = setInterval(() => {
      const range = $("tl-range");
      const next = (Number(range.value) + 1) % buckets.length;
      range.value = String(next);
      this.atMs = buckets[next].ms;
      $("btn-whole-day").classList.remove("is-active");
      this.refreshAll();
    }, PLAY_INTERVAL_MS);
  }

  #stopPlay() {
    if (!this._timer) return;
    clearInterval(this._timer);
    this._timer = null;
    $("btn-play").classList.remove("is-playing");
  }

  #refreshClock() {
    if (this.store.followReplay) {
      const time = this.atMs === null ? null : new Date(this.atMs).toISOString();
      $("tl-time").textContent = time?.slice(11, 16) ?? "--:--";
      $("tl-date").textContent = time ? `${time.slice(0, 10)} · UTC` : t("waiting");
      return;
    }
    const date = this.store.operationalDate ?? "—";
    if (this.atMs === null) {
      $("tl-time").textContent = t("allDay");
      $("tl-date").textContent = `${date} · ${t("worstSeen")}`;
    } else {
      const d = new Date(this.atMs);
      $("tl-time").textContent =
        `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
      $("tl-date").textContent = `${date} · UTC`;
    }
  }

  /** Stacked bars: flagged minutes per bucket, by Tier-1 group. */
  #drawTimeline() {
    const canvas = $("tl-canvas");
    const buckets = this.store.timeBuckets;
    const parent = canvas.parentElement;
    const dpr = window.devicePixelRatio || 1;
    const w = parent.clientWidth || 600;
    const h = 54;

    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.round(h * dpr);
    canvas.style.width = w + "px";
    canvas.style.height = h + "px";

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!buckets.length) return;

    const css = getComputedStyle(document.documentElement);
    const order = ["DATA_QUALITY_ISSUE", "GENUINE_GRID_EVENT", "EQUIPMENT_FAULT", "FALSIFICATION_ATTACK"];
    const colors = {
      DATA_QUALITY_ISSUE: css.getPropertyValue("--unknown").trim(),
      GENUINE_GRID_EVENT: css.getPropertyValue("--warning").trim(),
      EQUIPMENT_FAULT: "#c98030",
      FALSIFICATION_ATTACK: css.getPropertyValue("--critical").trim(),
    };

    const peak = Math.max(1, ...buckets.map((b) => b.anomalous ?? 0));
    const bw = w / buckets.length;
    const selected = this.atMs === null
      ? -1
      : buckets.findIndex((b) => b.ms === this.atMs);

    // Baseline
    ctx.fillStyle = css.getPropertyValue("--line-soft").trim();
    ctx.fillRect(0, h - 1, w, 1);

    buckets.forEach((b, i) => {
      const dim = selected >= 0 && i !== selected;
      let y = h - 1;
      for (const k of order) {
        const v = b.counts?.[k] ?? 0;
        if (!v) continue;
        const bh = (v / peak) * (h - 7);
        y -= bh;
        ctx.globalAlpha = dim ? 0.42 : 1;
        ctx.fillStyle = colors[k];
        ctx.fillRect(i * bw + 0.6, y, Math.max(1, bw - 1.2), bh);
      }
      ctx.globalAlpha = 1;
    });

    if (selected >= 0) {
      const x = selected * bw + bw / 2;
      ctx.strokeStyle = css.getPropertyValue("--ink").trim();
      ctx.globalAlpha = 0.9;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, 0);
      ctx.lineTo(Math.round(x) + 0.5, h);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
  }

  // ── Inspector ──────────────────────────────────────────────────────────
  renderInspector(preserve = false) {
    const el = $("inspector");
    const sel = this.selection.current;
    this.#markActive();

    if (!sel) {
      el.innerHTML =
        `<div class="inspector-empty">` +
        `<i data-lucide="mouse-pointer-click" class="ie-glyph"></i>` +
        `<h2>${t("inspector")}</h2><p>${t("inspectorHint")}</p></div>`;
      icons(el);
      this.setScope(t(this.map.getZoom() < 5 ? "globalOverview" : "wholeNetwork"));
      return;
    }

    const scroll = preserve ? el.scrollTop : 0;
    if (sel.kind === "meter") {
      const html = this.#meterHTML(String(sel.id));
      if (preserve && el.querySelector(".insp-detector")) {
        // Leave report controls alone while the same alerts are still active.
        const next = document.createElement("template");
        next.innerHTML = html;
        for (const selector of [".insp-badges", ".insp-detector"]) {
          el.querySelector(selector).replaceWith(next.content.querySelector(selector));
        }
        const episodes = el.querySelector(".insp-episodes");
        const incoming = next.content.querySelector(".insp-episodes");
        if (episodes.dataset.episodeIds !== incoming.dataset.episodeIds) episodes.replaceWith(incoming);
        el.scrollTop = scroll;
        return;
      }
      el.innerHTML = html;
    } else if (sel.kind === "building") el.innerHTML = this.#buildingHTML(sel.id);
    else if (sel.kind === "quarter") el.innerHTML = this.#quarterHTML(String(sel.id));
    else el.innerHTML = this.#feederHTML(String(sel.id));

    el.scrollTop = scroll;
    for (const node of el.querySelectorAll("[data-goto-meter]")) {
      node.addEventListener("click", () => {
        const id = node.dataset.gotoMeter;
        this.selection.select("meter", id, "meters");
        const f = this.store.meterById(id);
        if (f) this.fit(f, { padding: 240, maxZoom: 17.5 });
      });
    }
    for (const node of el.querySelectorAll("[data-goto-quarter]")) {
      node.addEventListener("click", () => {
        const id = node.dataset.gotoQuarter;
        this.selection.select("quarter", id, "hoods");
        const f = this.store.quarterById(id);
        if (f) this.fit(f, { padding: 70 });
      });
    }
  }

  #provNote(provenance) {
    const words = PROVENANCE_KEY[provenance]
      ? t(PROVENANCE_KEY[provenance]) : `${t("provenanceIs")} ${provenance ?? "—"}`;
    return `<p class="note">${esc(words)}.</p>`;
  }

  #windowLabel() {
    if (this.store.followReplay) return t("activeNow");
    return t(this.atMs === null ? "wholeDay" : "activeNow");
  }

  #meterHTML(meterId) {
    const f = this.store.meterById(meterId);
    if (!f) return `<div class="inspector-empty"><p>${t("unknownMeter")}</p></div>`;
    const p = f.properties;
    const rec = this.store.meterStatus.get(meterId);
    const sev = this.store.meterSeverity(meterId, this.atMs);
    const eps = this.store.episodesAt(meterId, this.atMs).slice()
      .sort((a, b) => a.startMs - b.startMs);
    const live = this.store.followReplay;

    this.setScope(`${p.quarter_name ?? t("unassigned")} › ${p.meter_id}`);

    const head =
      `<div class="insp-head"><span class="insp-kind">${t("kindMeter")}</span>` +
      `<h2 class="insp-title mono">${esc(p.meter_id)}</h2>` +
      `<p class="insp-subtitle">` +
      (p.quarter_id
        ? `<a data-goto-quarter="${esc(p.quarter_id)}">${esc(p.quarter_name)}</a>`
        : t("outsideQuarter")) +
      ` · ${esc(feederName(p.feeder_id))} · ${t("phase")} ${esc(p.phase)}</p>` +
      `<div class="insp-badges"><span class="badge ${sev}">${SEV_LABEL[sev]}</span>` +
      (rec?.unseen_in_training
        ? `<span class="badge unknown">${t("unseenBadge")}</span>` : "") +
      `<span class="badge derived">${t("derivedPosition")}</span></div></div>`;

    const telemetry = rec
      ? `<section class="insp-section insp-detector"><h3>${t("detectorOutput")}</h3>` +
        `<div class="readout">` +
        `<span class="readout-value">${rec.latest_confidence == null ? "—" : pctNum(rec.latest_confidence)}</span>` +
        (rec.latest_confidence == null ? "" : `<span class="readout-unit">%</span>`) +
        `<span class="readout-label">${t("modelConfidence")}<br>${t("latestReading")}</span></div>` +
        `<dl class="kv">` +
        `<dt>${t("latestClass")}</dt><dd class="wrap">${esc(prettyClass(rec.latest_pred_label_25))}</dd>` +
        `<dt>${t("tier1Group")}</dt><dd class="wrap">${esc(tierLabel(rec.latest_pred_label_tier1))}</dd>` +
        (live ? `<dt>${t("activeAlerts")}</dt><dd>${eps.length}</dd>` :
          `<dt>${t("minutesFlagged")}</dt><dd>${rec.anomaly_minutes} / ${rec.rows}</dd>` +
          `<dt>${t("episodesToday")}</dt><dd>${rec.episode_count}</dd>`) +
        `<dt>${t("lastReading")}</dt><dd>${esc(String(rec.latest_timestamp).slice(11, 16))} UTC</dd>` +
        `</dl><p class="note">${t("confidenceNote")}</p></section>`
      : `<section class="insp-section insp-detector"><h3>${t("detectorOutput")}</h3>` +
        `<p class="empty-hint">${t("noDetector")}</p></section>`;

    const episodes =
      `<section class="insp-section insp-episodes" data-episode-ids="${esc(live ? eps.map((ep) => ep.id).join(" ") : "")}">` +
      `<h3>${t("episodes")} <small>${this.#windowLabel()}</small></h3>` +
      (eps.length
        ? `<div class="ep-list">${eps.map(epHTML).join("")}</div>`
        : `<p class="empty-hint">${t("noEpisodesWindow")}</p>`) +
      `</section>`;

    const asset =
      `<section class="insp-section"><h3>${t("assetTopology")}</h3><dl class="kv">` +
      `<dt>${t("householdType")}</dt><dd class="wrap">${esc(prettyClass(p.household_type))}</dd>` +
      `<dt>${t("commsChannel")}</dt><dd>${esc(p.comm_channel ?? "—")}</dd>` +
      `<dt>${t("phaseCap")}</dt><dd>${esc(p.phase)}</dd>` +
      `<dt>${t("distTransformer")}</dt><dd>${p.distance_from_transformer_m} m</dd>` +
      `<dt>${t("placement")}</dt><dd class="wrap">${esc(prettyClass(p.placement))}</dd>` +
      `<dt>${t("hostingBuilding")}</dt><dd>${p.building_osm_id ? esc(p.building_osm_id) : "—"}</dd>` +
      `</dl>${this.#provNote(p.geometry_provenance)}</section>`;

    return head + telemetry + episodes + asset;
  }

  #buildingHTML(osmId) {
    const f = this.store.buildingById(osmId);
    if (!f) return `<div class="inspector-empty"><p>${t("unknownBuilding")}</p></div>`;
    const p = f.properties;
    const meter = this.store.meterByBuilding.get(osmId);
    const realHeight = p.height_source === "osm_levels";
    this.setScope(`${t("building")} ${p.osm_id}`);

    const head =
      `<div class="insp-head"><span class="insp-kind">${t("building")}</span>` +
      `<h2 class="insp-title">${esc(p.name || prettyClass(p.building) || t("unnamedBuilding"))}</h2>` +
      `<p class="insp-subtitle mono">${esc(p.osm_id)}</p>` +
      `<div class="insp-badges"><span class="badge healthy">${t("realGeometry")}</span>` +
      `<span class="badge ${realHeight ? "healthy" : "derived"}">` +
      `${t("heightIs")} ${t(realHeight ? "osmTags" : "estimated")}</span></div></div>`;

    const facts =
      `<section class="insp-section"><h3>${t("footprint")}</h3>` +
      `<div class="readout"><span class="readout-value">${Number(p.height_m).toFixed(1)}</span>` +
      `<span class="readout-unit">m</span>` +
      `<span class="readout-label">${t("height")}<br>${t(realHeight ? "fromOsm" : "estimated")}</span></div>` +
      `<dl class="kv">` +
      `<dt>${t("type")}</dt><dd class="wrap">${esc(prettyClass(p.building))}</dd>` +
      `<dt>${t("footprintArea")}</dt><dd>${p.footprint_m2} m&sup2;</dd>` +
      `<dt>${t("heightSource")}</dt><dd class="wrap">${esc(prettyClass(p.height_source))}</dd>` +
      `</dl>` +
      (realHeight
        ? `<p class="note">${t("heightOsmNote")}</p>`
        : `<p class="note">${t("heightEstNote")}</p>`) +
      `<p class="note">${t("geometryCopyright")}</p></section>`;

    const energy = meter
      ? `<section class="insp-section"><h3>${t("meteredCustomer")}</h3>` +
        `<div class="ep-list"><div class="ep ${this.store.meterSeverity(meter.properties.meter_id, this.atMs)}" ` +
        `data-goto-meter="${esc(meter.properties.meter_id)}">` +
        `<div class="ep-top"><span class="ep-cls">${esc(meter.properties.meter_id)}</span>` +
        `<span class="ep-conf">${t("phase")} ${esc(meter.properties.phase)}</span></div>` +
        `<div class="ep-meta">${esc(meter.properties.feeder_id)} · ` +
        `${meter.properties.distance_from_transformer_m} m ${t("fromTransformer")}</div></div></div>` +
        `<p class="note">${t("meterPlacedNote")}</p></section>`
      : `<section class="insp-section"><h3>${t("meteredCustomer")}</h3>` +
        `<p class="empty-hint">${t("noMeterBuilding")}</p>` +
        `</section>`;

    return head + energy + facts;
  }

  #quarterHTML(quarterId) {
    const f = this.store.quarterById(quarterId);
    if (!f) return `<div class="inspector-empty"><p>${t("unknownQuarter")}</p></div>`;
    const p = f.properties;
    const s = this.store.quarterSummary(quarterId, this.atMs);
    this.setScope(p.name);

    const head =
      `<div class="insp-head"><span class="insp-kind">${t("quarter")}</span>` +
      `<h2 class="insp-title">${esc(p.name)}</h2>` +
      `<p class="insp-subtitle">${esc(p.place)}</p>` +
      `<div class="insp-badges"><span class="badge ${s.worst}">${SEV_LABEL[s.worst]}</span>` +
      `<span class="badge healthy">${t("nameRealOsm")}</span>` +
      `<span class="badge derived">${t("boundaryDerived")}</span></div></div>`;

    const mix =
      `<section class="insp-section"><h3>${t("status")} <small>${this.#windowLabel()}</small></h3>` +
      `<div class="readout"><span class="readout-value">${s.episodes}</span>` +
      `<span class="readout-unit">${t("episodesLower")}</span>` +
      `<span class="readout-label">${t("across")}<br>${s.meterCount} ${t("meters")}</span></div>` +
      sevBarWide(s.counts, s.meterCount) +
      `</section>`;

    const facts =
      `<section class="insp-section"><h3>${t("coverage")}</h3><dl class="kv">` +
      `<dt>${t("metersCap")}</dt><dd>${p.meter_count}</dd>` +
      `<dt>${t("buildingsInExtent")}</dt><dd>${p.building_count}</dd>` +
      `<dt>${t("feeders")}</dt><dd class="wrap">${(p.feeders ?? []).length}</dd>` +
      `<dt>${t("osmPlaceNode")}</dt><dd>${esc(p.osm_id)}</dd>` +
      `</dl>${this.#provNote(p.geometry_provenance)}</section>`;

    const meters = this.#meterRows(s.meters, 40);
    return head + mix + meters + facts;
  }

  #feederHTML(feederId) {
    const f = this.store.feederById(feederId);
    if (!f) return `<div class="inspector-empty"><p>${t("unknownFeeder")}</p></div>`;
    const p = f.properties;
    const s = this.store.feederSummary(feederId, this.atMs);
    this.setScope(feederName(p.feeder_id));

    const head =
      `<div class="insp-head"><span class="insp-kind">${t("lvFeeder")}</span>` +
      `<h2 class="insp-title">${esc(feederName(p.feeder_id))}</h2>` +
      `<p class="insp-subtitle mono">${p.trunk_length_m} m ${t("trunk")} · ${t("bearing")} ${p.bearing_deg}&deg;</p>` +
      `<div class="insp-badges"><span class="badge ${s.worst}">${SEV_LABEL[s.worst]}</span>` +
      `<span class="badge derived">${t("derivedRoute")}</span></div></div>`;

    const mix =
      `<section class="insp-section"><h3>${t("status")} <small>${this.#windowLabel()}</small></h3>` +
      `<div class="readout"><span class="readout-value">${s.counts.critical + s.counts.warning}</span>` +
      `<span class="readout-unit">${t("metersAtRisk")}</span>` +
      `<span class="readout-label">${t("of")}<br>${s.meterCount} ${t("onFeeder")}</span></div>` +
      sevBarWide(s.counts, s.meterCount) +
      `</section>`;

    const sorted = s.meters.slice().sort((a, b) =>
      a.properties.distance_from_transformer_m - b.properties.distance_from_transformer_m);

    const note =
      `<section class="insp-section"><h3>${t("route")}</h3>` +
      `<p class="note">${t("routeNote")}</p></section>`;

    return head + mix + this.#meterRows(sorted, 40, true) + note;
  }

  /** Shared meter list used by the quarter and feeder inspectors. */
  #meterRows(meters, limit, showDistance = false) {
    const rows = meters.slice(0, limit).map((m) => {
      const id = m.properties.meter_id;
      const sev = this.store.meterSeverity(id, this.atMs);
      const right = showDistance
        ? `${m.properties.distance_from_transformer_m} m`
        : `${t("phase")} ${m.properties.phase}`;
      return `<div class="ep ${sev}" data-goto-meter="${esc(id)}">` +
             `<div class="ep-top"><span class="ep-cls mono">${esc(id)}</span>` +
             `<span class="ep-conf">${esc(right)}</span></div>` +
             `<div class="ep-meta">${SEV_LABEL[sev]} · ${esc(m.properties.feeder_id)}</div></div>`;
    }).join("");

    const more = meters.length > limit
      ? `<p class="empty-hint">${t("andMore", meters.length - limit)}</p>` : "";

    return `<section class="insp-section"><h3>${t("metersCap")} <small>${meters.length}</small></h3>` +
           `<div class="ep-list">${rows}</div>${more}</section>`;
  }
}

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function sevBar(counts, total) {
  if (!total) return `<span class="sevbar"></span>`;
  const seg = SEVERITIES
    .map((s) => (counts[s] ? `<i class="s-${s}" style="width:${(counts[s] / total) * 100}%"></i>` : ""))
    .join("");
  return `<span class="sevbar" title="${SEVERITIES.map((s) => `${counts[s] || 0} ${s}`).join(", ")}">${seg}</span>`;
}

function sevBarWide(counts, total) {
  const bar = total
    ? SEVERITIES.map((s) =>
        counts[s] ? `<i class="s-${s}" style="width:${(counts[s] / total) * 100}%"></i>` : "").join("")
    : "";
  const legend = SEVERITIES
    .filter((s) => counts[s])
    .map((s) => `<dt>${SEV_LABEL[s]}</dt><dd>${counts[s]}</dd>`)
    .join("");
  return `<span class="sevbar" style="width:100%;height:6px;margin-bottom:10px">${bar}</span>` +
         `<dl class="kv">${legend || `<dt>${t("noMeters")}</dt><dd>0</dd>`}</dl>`;
}

function epHTML(ep) {
  const conf = ep.confidence == null ? null : Number(ep.confidence);
  const agree = ep.pred_label_25 === ep.true_label_25;
  return (
    `<div class="ep ${ep.severity}">` +
    `<div class="ep-top"><span class="ep-cls">${esc(prettyClass(ep.pred_label_25))}</span>` +
    `<span class="ep-conf">${conf === null ? "—" : pctNum(conf) + "%"}</span></div>` +
    (conf === null ? ""
      : `<div class="conf-bar"><i class="conf-fill" style="width:${(conf * 100).toFixed(1)}%"></i></div>`) +
    `<div class="ep-meta">${esc(ep.start.slice(11, 16))}–${ep.active ? t("now") : esc(ep.end.slice(11, 16))} · ` +
    (ep.active ? "" : `${ep.duration_min} min · `) +
    `${esc(tierLabel(ep.pred_label_tier1))}</div>` +
    (ep.true_label_25 == null ? "" :
      `<div class="ep-meta">${t("labelled")} ${esc(prettyClass(ep.true_label_25))}${agree ? "" : ` <b>(${t("disagrees")})</b>`}</div>`) +
    (ep.detected
      ? `<div class="ep-meta">${t("confirmedAfter", ep.detection_delay_min)}</div>`
      : `<div class="ep-meta ep-missed">${t("notConfirmed")}</div>`) +
    reportLinks(ep) +
    `</div>`
  );
}
