// PowerSense console controller. The v5 test replay advances one frame at a time.
"use strict";

const API_BASE = "";

const state = {
    lang: "en",
    alertId: null,      // alert shown in the XAI view
    alert: null,        // its xai payload
    meterId: null,      // meter followed in the monitoring view
    replay: null,
    replayTimer: null,
    replayStatus: "replayRunning",
    mapReady: false,
    reportSeq: null,
};

let consumptionChartInstance = null;
let gaugeChartInstance = null;
let voltageTrendChartInstance = null;
let anomalySimChartInstance = null;

// ---------- helpers ----------
const $ = (id) => document.getElementById(id);

function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => (
        { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function t(key) {
    const dict = i18nDictionary[state.lang] || i18nDictionary.en;
    return dict[key] ?? i18nDictionary.en[key] ?? key;
}

function setText(id, value) {
    const el = $(id);
    if (el && el.textContent !== String(value ?? "")) el.textContent = value;
}

function fmt(value, unit) {
    return value === null || value === undefined ? "--" : `${value} ${unit}`;
}

function recordedTime(timestamp) {
    return `${timestamp.slice(0, 10)} ${timestamp.slice(11, 16)} UTC`;
}

async function api(path, options) {
    const res = await fetch(`${API_BASE}${path}`, options);
    if (!res.ok) {
        const msg = await res.text().catch(() => "");
        const err = new Error(msg || `HTTP ${res.status}`);
        err.status = res.status;
        throw err;
    }
    return res.json();
}

// Report languages the backend serves; Tunisian reads the French report.
function backendLang() {
    return state.lang === "tn" ? "fr" : state.lang === "ar" ? "en" : state.lang;
}

function reportUrl(meterId, reportTime, lang, rcEligible) {
    const q = new URLSearchParams({ meter: meterId, time: reportTime, lang });
    if (rcEligible) q.set("root_cause", "1");
    return `${API_BASE}/api/report?${q}`;
}

function severityStyle(severity) {
    if (severity === "HIGH") return { color: "red", icon: "alert-triangle" };
    if (severity === "MEDIUM") return { color: "orange", icon: "alert-circle" };
    return { color: "blue", icon: "info" };
}

// ---------- dashboard ----------
function loadFeeders(feeders) {
    [["monitoringFeederSelect", "All Feeders"], ["dashboardFeederSelect", "All Neighborhoods (All Feeders)"]]
        .forEach(([selId, allLabel]) => {
            const sel = $(selId);
            sel.replaceChildren(new Option(allLabel, "ALL"), ...feeders.map((f) => new Option(f, f)));
        });
}

function renderDashboard() {
    const replay = state.replay;
    if (!replay) return;
    const { timestamp, loads, alerts, substations } = replay.current;
    const feederId = $("dashboardFeederSelect").value;
    const allFeeders = feederId === "ALL";
    const data = loads[feederId];
    const active = alerts.filter((a) => a.active && (allFeeders || a.feeder_id === feederId));
    setText("kpiConsumptionVal", fmt(data.total_load_kw.toFixed(1), "kW"));
    setText("kpiAvgVoltageVal", fmt(data.avg_voltage_v, "V"));
    setText("kpiActiveAlerts", active.length);
    setText("kpiActiveMetersVal", `${data.active_meters} / ${data.total_meters}`);
    setText("kpiSolarExportVal", `Export : ${replay.exportKwh[feederId].toFixed(1)} kWh`);

    const vStatus = $("kpiVoltageStatus");
    const ok = data.avg_voltage_v >= 207 && data.avg_voltage_v <= 253;
    vStatus.textContent = data.avg_voltage_v === null ? "—" : ok ? "✓ EN 50160 (207–253 V)" : "⚠ 207–253 V";
    vStatus.className = `kpi-trend ${data.avg_voltage_v === null ? "" : ok ? "positive" : "negative"}`;
    setText("dashboardLiveClock", `${allFeeders ? t("allFeeders") : feederId} • ${recordedTime(timestamp)}`);

    if (consumptionChartInstance) {
        const daily = $("consumptionFilter").value === "daily";
        const trend = replay.loadTrend(feederId, daily);
        consumptionChartInstance.data.labels = trend.labels;
        consumptionChartInstance.data.datasets[0].label = `${daily ? "Mean load" : "Load"} (${feederId}) kW`;
        consumptionChartInstance.data.datasets[0].data = trend.values;
        consumptionChartInstance.update("none");
    }
    renderGridTopology(allFeeders ? substations : substations.map((s) => ({
        ...s, feeders: s.feeders.filter((f) => f.feeder_id === feederId),
    })).filter((s) => s.feeders.length));
}

function renderModelScore(f1) {
    setText("modelF1Display", `Macro-F1 : ${f1 ?? "--"}%`);
    if (gaugeChartInstance) {
        gaugeChartInstance.data.datasets[0].data = [f1 ?? 0, 100 - (f1 ?? 0)];
        gaugeChartInstance.update("none");
    }
}

function renderGridTopology(substations) {
    const box = $("gridTopology");
    if (!box) return;
    box.innerHTML = substations.map((s) => `
        <div class="substation-card">
            <div class="substation-head">
                <strong>${esc(s.substation_id)}</strong>
                <span class="font-mono">${esc(fmt(s.mv_voltage_kV, "kV"))}</span>
                <span class="font-mono">tap ${esc(s.tap_position ?? "--")}</span>
                <span class="font-mono">${esc(fmt(s.total_kW, "kW"))}</span>
            </div>
            <table class="scada-table compact">
                <thead><tr><th>Feeder</th><th>V head</th><th>I total</th><th>kW</th><th>Breaker</th><th>Tap</th></tr></thead>
                <tbody>${s.feeders.map((f) => `
                    <tr>
                        <td class="font-mono">${esc(f.feeder_id)}</td>
                        <td class="font-mono">${esc(fmt(f.head_voltage_V, "V"))}</td>
                        <td class="font-mono">${esc(fmt(f.total_current_A, "A"))}</td>
                        <td class="font-mono">${esc(f.delivered_kW ?? "--")}</td>
                        <td><span class="${f.breaker_state === "CLOSED" ? "scada-badge-resolved" : "scada-badge-warning"}">${esc(f.breaker_state ?? "--")}</span></td>
                        <td class="font-mono">${esc(f.tap_position ?? "--")}</td>
                    </tr>`).join("")}
                </tbody>
            </table>
        </div>`).join("");
}

// ---------- alerts ----------
function renderAlertCounts() {
    const replay = state.replay;
    const unread = replay.alerts.size - replay.readCount;
    setText("sidebarAlertBadge", unread);
    setText("topbarAlertBadge", unread);
    setText("alertsTitleCount", replay.alerts.size);
}

function renderAlerts() {
    const replay = state.replay;
    if (!replay) return;
    const severity = $("alertSeverityFilter").value;
    const alerts = [...replay.alerts.values()].reverse()
        .filter((a) => severity === "ALL" || a.severity === severity).slice(0, 200);
    const container = $("alertsListContainer");
    if (!alerts.length) {
        container.innerHTML = `<p class="empty-note">${esc(t("noAlerts"))}</p>`;
        return;
    }
    container.innerHTML = alerts.map((a) => {
        const st = severityStyle(a.severity);
        const isRead = a.report_time <= replay.readThrough;
        return `
            <div class="alert-entry-card ${isRead ? "is-read" : ""}" data-alert-id="${esc(a.id)}" data-severity="${esc(a.severity)}">
                <div class="alert-icon-square ${st.color}"><i data-lucide="${st.icon}"></i></div>
                <div class="alert-content">
                    <h4>${esc(a.title)}</h4>
                    <p>${esc(a.description)}</p>
                </div>
                <div class="alert-timing">
                    <span class="time-text">${esc(recordedTime(a.report_time))}</span>
                    <span class="tag-pill ${st.color}">${esc(a.active ? a.severity : "RESOLVED")}</span>
                </div>
            </div>`;
    }).join("");
    lucide.createIcons();
}

// ---------- XAI, root cause, field reports ----------
async function loadXaiFromApi(alertId = state.alertId) {
    const replay = state.replay;
    if (!replay) return;
    const lang = state.lang;
    const currentRequest = () => state.replay === replay && state.lang === lang && state.alertId === alertId;
    if (state.alert?.alert_id !== alertId) {
        clearXai();
        $("rootCauseResult").innerHTML = "";
    }
    if (!replay.alerts.size) return;

    const q = new URLSearchParams({ seq: replay.current.seq, lang });
    if (alertId) q.set("alert_id", alertId);
    try {
        const data = await api(`/api/xai?${q}`);
        if (!currentRequest()) return;
        if (!data.alert_id) {
            clearXai();
            return;
        }
        state.alertId = data.alert_id;
        state.alert = data;
        setText("xaiTitle", data.title);
        setText("xaiSubtitle", data.subtitle);
        $("shapBars").innerHTML = data.top_features.map((f) => `
            <div class="shap-bar-row" title="${esc(f.feature)}">
                <div class="shap-label-row">
                    <span>${esc(f.name)}</span>
                    <span class="font-bold">${f.direction === "against" ? "−" : ""}${esc(Math.abs(Number(f.impact_pct) || 0))}%</span>
                </div>
                <div class="progress-bar-bg"><div class="progress-bar-fill ${f.direction === "against" ? "against" : ""}" style="width: ${Math.min(100, Math.abs(Number(f.impact_pct) || 0))}%;"></div></div>
            </div>`).join("");
        $("xaiActions").innerHTML = data.actions.map((a) => `
            <li><i data-lucide="check" class="check-icon"></i> <span>${esc(a)}</span></li>`).join("");
        setReportLinks(data);
        lucide.createIcons();
    } catch (err) {
        if (!currentRequest()) return;
        clearXai();
        setText("xaiSubtitle", err.message);
    }
}

function clearXai() {
    setText("xaiTitle", t("xaiEmptyTitle"));
    setText("xaiSubtitle", t("xaiEmptySub"));
    $("shapBars").innerHTML = "";
    $("xaiActions").innerHTML = "";
    state.alert = null;
    setReportLinks(null);
}

function setReportLinks(alert) {
    [["reportLinkEn", "en"], ["reportLinkFr", "fr"]].forEach(([id, lang]) => {
        const a = $(id);
        if (!a) return;
        if (alert) {
            a.href = reportUrl(alert.meter_id, alert.report_time, lang, alert.rc_eligible);
            a.classList.remove("disabled");
        } else {
            a.removeAttribute("href");
            a.classList.add("disabled");
        }
    });
    const btn = $("btnRootCause");
    if (btn) btn.disabled = !(alert && alert.rc_eligible);
    if (btn) btn.title = alert && !alert.rc_eligible ? t("rcNotEligible") : "";
}

async function runRootCause() {
    const a = state.alert;
    const box = $("rootCauseResult");
    if (!a || !box) return;
    if (!a.rc_eligible) {
        box.innerHTML = `<p class="text-muted">${esc(t("rcNotEligible"))}</p>`;
        return;
    }
    const replay = state.replay;
    const lang = backendLang();
    const currentRequest = () => state.replay === replay && state.alert?.alert_id === a.alert_id && backendLang() === lang;
    const btn = $("btnRootCause");
    btn.disabled = true;
    box.innerHTML = `<p class="text-muted">${esc(t("rcRunning"))}</p>`;
    try {
        const q = new URLSearchParams({ meter: a.meter_id, time: a.report_time, lang });
        const v = await api(`/api/root_cause?${q}`);
        if (!currentRequest()) return;
        const conf = Math.round((Number(v.confidence) || 0) * 100);
        box.innerHTML = `
            <h4>${esc(v.cause_description || v.cause)} <span class="tag-pill blue">${conf}%</span>
                <span class="tag-pill ${v.source === "llm" ? "green" : "orange"}">${esc(v.source)}</span></h4>
            <p>${esc(v.explanation)}</p>
            ${v.runner_up ? `<p class="text-muted">Runner-up: ${esc(v.runner_up_description || v.runner_up)}</p>` : ""}
            ${(v.evidence || []).length ? `<ul class="rc-evidence">${v.evidence.map((e) =>
                `<li>${esc(Object.values(e).join(" — "))}</li>`).join("")}</ul>` : ""}`;
    } catch (err) {
        if (currentRequest()) box.innerHTML = `<p class="text-red">${esc(err.message)}</p>`;
    } finally {
        if (currentRequest()) btn.disabled = false;
    }
}

// ---------- reports ----------
async function loadReportsFromApi() {
    const replay = state.replay;
    if (!replay) return;
    const { seq, timestamp } = replay.current;
    const lang = state.lang;
    const download = $("btnDownloadCsv");
    const status = $("reportsReplayTime");
    const tbody = document.querySelector("#scadaReportsTable tbody");
    const currentRequest = () => state.replay === replay && state.lang === lang && state.reportSeq === seq;
    state.reportSeq = seq;
    download.disabled = true;
    status.textContent = recordedTime(timestamp);
    tbody.replaceChildren();
    try {
        const data = await api(`/api/reports?seq=${seq}`);
        if (!currentRequest()) return;
        tbody.innerHTML = data.reports.map((r) => `
            <tr>
                <td class="font-mono">${esc(r.event_id)}</td>
                <td>${esc(r.timestamp)}</td>
                <td>${esc(r.location)}</td>
                <td>${esc(r.parameter)}</td>
                <td class="font-mono text-muted">${esc(r.norm)}</td>
                <td class="font-mono text-blue">${esc(r.certainty)}</td>
                <td>${esc(r.operator)}</td>
                <td><span class="${r.status === "RESOLVED" ? "scada-badge-resolved" : "scada-badge-warning"}">${esc(r.status)}</span></td>
                <td><a class="btn-link" target="_blank" rel="noopener"
                       href="${esc(reportUrl(r.meter_id, r.report_time, backendLang(), r.rc_eligible))}">${esc(t("thReport"))}</a></td>
            </tr>`).join("");
        download.disabled = false;
    } catch (err) {
        if (currentRequest()) status.textContent = err.message;
    }
}

// ---------- live monitoring ----------
function renderTelemetry(switchMeter = false) {
    const replay = state.replay;
    if (!replay) return;
    const refreshBtn = $("btnRefreshTelemetry");
    if (switchMeter) {
        refreshBtn.classList.add("spinning");
        setTimeout(() => refreshBtn.classList.remove("spinning"), 600);
    }
    const feederId = $("monitoringFeederSelect").value;
    const meters = replay.metadata.meters;
    const pool = feederId === "ALL" ? replay.meterIds : replay.meterIds.filter((id) => meters[id].feeder_id === feederId);
    const index = pool.indexOf(state.meterId);
    const meterId = pool[index < 0 ? 0 : (index + Number(switchMeter)) % pool.length];
    state.meterId = meterId;

    const m = meters[meterId];
    const d = replay.current.meters[meterId];
    setText("liveClockDisplay", `${meterId} • ${m.feeder_id} • ${m.substation_id} | ${recordedTime(replay.current.timestamp)}`);
    setText("liveValVolt", fmt(d.voltage_V, "V"));
    setText("liveValCurr", fmt(d.neutral_current_A, "A"));
    setText("liveValFreq", fmt(d.frequency_Hz, "Hz"));
    setText("liveValPower", fmt(d.active_power_kW, "kW"));
    setText("liveBreakerState", `Breaker : ${d.breaker_state ?? "--"}`);

    const p = d.prediction;
    const color = p.severity === "OK" ? "green" : severityStyle(p.severity).color;
    const conf = p.confidence === null ? "--" : `${Math.round(p.confidence * 100)}%`;
    $("livePrediction").innerHTML = `<span class="tag-pill ${color}">${esc(p.severity)}</span>
        <span>Detector v5: <strong>${esc(p.label)}</strong> (${esc(p.tier1)}, ${esc(conf)})</span>`;

    if (voltageTrendChartInstance) {
        voltageTrendChartInstance.data.labels = replay.recent.map((frame) => frame.timestamp.slice(11, 16));
        voltageTrendChartInstance.data.datasets[0].data = replay.recent.map((frame) => frame.meters[meterId].voltage_V);
        voltageTrendChartInstance.update("none");
    }
}

// ---------- episode replay ----------
function renderReplayClasses() {
    const replay = state.replay;
    if (!replay) return;
    const sel = $("simType");
    const selected = sel.value;
    const classes = [...replay.episodeCounts.keys()].sort();
    sel.replaceChildren(...classes.map((label) => new Option(`${label} (${replay.episodeCounts.get(label)})`, label)));
    if (replay.episodeCounts.has(selected)) sel.value = selected;
    $("btnGenerateAnomaly").disabled = !classes.length || replay.loadingEpisode;
}

async function replayEpisode() {
    const replay = state.replay;
    const label = $("simType").value;
    if (!replay || !label || replay.loadingEpisode) return;
    const banner = $("anomalySuccessBanner");
    const index = replay.episodeIndices.get(label) ?? 0;
    const q = new URLSearchParams({ seq: replay.current.seq, index });
    replay.loadingEpisode = true;
    $("btnGenerateAnomaly").disabled = true;
    try {
        const ep = await api(`/api/replay-episode?${q}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ label }),
        });
        if (state.replay !== replay) return;
        replay.episodeIndices.set(label, ep.episode_index);
        if (anomalySimChartInstance) {
            anomalySimChartInstance.data.labels = ep.labels;
            anomalySimChartInstance.data.datasets[0].data = ep.normal_series;
            anomalySimChartInstance.data.datasets[1].data = ep.anomaly_series;
            anomalySimChartInstance.options.scales.y.title = { display: true, text: ep.signal, color: "#8a99b5" };
            anomalySimChartInstance.update();
        }
        setText("simEpisodeInfo", `${ep.episode_index}/${ep.episode_count} • ${ep.meter_id} • ${ep.feeder_id} • ${ep.start} → ${ep.end}`);
        setText("anomalyFeedbackMsg", `Detector v5: ${ep.verdict} (${ep.confidence}%) — open the explanation`);
        banner.dataset.alertId = ep.alert_id;
        banner.classList.remove("hidden");
    } catch (err) {
        if (state.replay !== replay) return;
        delete banner.dataset.alertId;
        setText("anomalyFeedbackMsg", err.message);
        banner.classList.remove("hidden");
    } finally {
        replay.loadingEpisode = false;
        if (state.replay === replay) renderReplayClasses();
    }
}

// ---------- shell ----------
function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("powersense_theme", theme);
    const gridColor = theme === "light" ? "#e2e8f0" : "#162347";
    const tickColor = theme === "light" ? "#64748b" : "#8a99b5";
    [consumptionChartInstance, voltageTrendChartInstance, anomalySimChartInstance].forEach((chart) => {
        if (!chart) return;
        chart.options.scales.x.grid.color = gridColor;
        chart.options.scales.x.ticks.color = tickColor;
        chart.options.scales.y.grid.color = gridColor;
        chart.options.scales.y.ticks.color = tickColor;
        chart.update();
    });
}

function applyLanguage(lang) {
    state.lang = i18nDictionary[lang] ? lang : "en";
    localStorage.setItem("powersense_lang", state.lang);
    document.documentElement.setAttribute("dir", state.lang === "ar" ? "rtl" : "ltr");
    document.documentElement.setAttribute("lang", state.lang);
    document.querySelectorAll("[data-i18n]").forEach((el) => {
        el.textContent = t(el.getAttribute("data-i18n"));
    });
    $("topSearchInput")?.setAttribute("placeholder", t("searchPlaceholder"));
    document.querySelectorAll(".app-lang-selector").forEach((sel) => { sel.value = state.lang; });
}

function onLanguageChange(lang) {
    applyLanguage(lang);
    if (!state.replay) return;
    renderReplayStatus();
    if (isActive("dashboard")) renderDashboard();
    if (isActive("alerts")) renderAlerts();
    if (isActive("xai")) loadXaiFromApi();
    if (isActive("reports")) loadReportsFromApi();
}

function switchView(viewName) {
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
    document.querySelectorAll(".sidebar-nav .nav-item").forEach((i) => i.classList.remove("active"));
    $(`view-${viewName}`)?.classList.add("active");
    document.querySelector(`.sidebar-nav [data-view="${viewName}"]`)?.classList.add("active");

    if (!state.replay) return;
    if (viewName === "monitoring") renderTelemetry();
    if (viewName === "grid-map") ensureGridMapLoaded();
    if (viewName === "dashboard") renderDashboard();
    if (viewName === "alerts") renderAlerts();
    if (viewName === "xai") loadXaiFromApi();
    if (viewName === "reports") loadReportsFromApi();
    if (viewName === "anomaly-gen") renderReplayClasses();
}

function ensureGridMapLoaded(forceReload = false) {
    const frame = $("gridMapFrame");
    if (forceReload || !frame.getAttribute("src")) {
        state.mapReady = false;
        frame.src = frame.dataset.src;
    } else {
        sendMapFrame();
    }
}

function sendMapFrame() {
    const replay = state.replay;
    if (!replay || !state.mapReady) return;
    const { timestamp, meters, alerts } = replay.current;
    $("gridMapFrame").contentWindow.postMessage({
        type: "powersense-replay-frame", timestamp, meters, alerts, unseenMeters: replay.unseenMeters,
    }, window.location.origin);
}

function isActive(viewName) {
    return $(`view-${viewName}`)?.classList.contains("active");
}

function renderReplayStatus() {
    setText("replayStatus", t(state.replayStatus));
    $("btnRestartReplay").classList.toggle("hidden", !state.replay.current.finished);
}

function renderReplayPosition() {
    const { finished, timestamp } = state.replay.current;
    state.replayStatus = finished ? "replayComplete" : "replayRunning";
    renderReplayStatus();
    $("replayTime").dateTime = timestamp;
    setText("replayTime", recordedTime(timestamp));
    renderAlertCounts();
}

function stopConsole() {
    clearTimeout(state.replayTimer);
    state.replayTimer = null;
    state.replay = null;
}

function fetchFrame(seq) {
    return api(`/api/replay/frame?seq=${seq}`, { signal: AbortSignal.timeout(8000) });
}

function scheduleNext(replay, startedAt = performance.now()) {
    if (replay.current.finished) return;
    const interval = replay.metadata.interval_ms;
    const elapsed = performance.now() - startedAt;
    // Compensate for normal request/render time without rushing after a slow frame.
    const delay = elapsed < interval / 2 ? interval - elapsed : interval;
    state.replayTimer = setTimeout(() => advanceReplay(replay), delay);
}

async function advanceReplay(replay) {
    const startedAt = performance.now();
    const seq = replay.current.seq + 1;
    let alertsChanged;
    try {
        const frame = await fetchFrame(seq);
        if (state.replay !== replay) return;
        alertsChanged = replay.append(frame);
    } catch {
        if (state.replay !== replay) return;
        state.replayStatus = "replayRetrying";
        renderReplayStatus();
        scheduleNext(replay);
        return;
    }
    renderReplayPosition();
    if (isActive("dashboard")) renderDashboard();
    if (isActive("monitoring")) renderTelemetry();
    if (isActive("grid-map")) sendMapFrame();
    if (alertsChanged && isActive("alerts")) renderAlerts();
    if (alertsChanged && isActive("anomaly-gen")) renderReplayClasses();
    scheduleNext(replay, startedAt);
}

async function enterConsole() {
    const status = $("splashStatus");
    const btn = $("btnEnterConsole");
    const restart = $("btnRestartReplay");
    if (btn.disabled) return;
    btn.disabled = true;
    restart.disabled = true;
    status.textContent = t("waiting");
    let replay;
    try {
        const frame = await fetchFrame(0);
        replay = new ReplayState(frame.metadata);
        replay.append(frame);
    } catch (err) {
        status.textContent = err.status ? err.message : t("apiDown");
        $("authModal").classList.remove("hidden");
        return;
    } finally {
        btn.disabled = false;
        restart.disabled = false;
    }

    stopConsole();
    state.replay = replay;
    state.meterId = null;
    state.alertId = null;
    state.reportSeq = null;
    clearXai();
    $("rootCauseResult").replaceChildren();
    $("anomalySuccessBanner").classList.add("hidden");
    delete $("anomalySuccessBanner").dataset.alertId;
    setText("simEpisodeInfo", "—");
    if (anomalySimChartInstance) {
        anomalySimChartInstance.data.labels = [];
        for (const series of anomalySimChartInstance.data.datasets) series.data = [];
        anomalySimChartInstance.update("none");
    }
    status.textContent = "";
    $("authModal").classList.add("hidden");

    initAllCharts();
    loadFeeders(replay.metadata.feeders);
    $("consumptionFilter").value = "0";
    renderModelScore(replay.metadata.model_f1_pct);
    renderReplayPosition();
    switchView("dashboard");
    scheduleNext(replay);
}

document.addEventListener("DOMContentLoaded", () => {
    lucide.createIcons();

    const savedTheme = localStorage.getItem("powersense_theme") || "dark";
    applyTheme(savedTheme);
    applyLanguage(localStorage.getItem("powersense_lang") || "en");

    document.querySelectorAll(".app-lang-selector").forEach((sel) => {
        sel.addEventListener("change", (e) => onLanguageChange(e.target.value));
    });
    const themeSelect = $("themeSelect");
    if (themeSelect) {
        themeSelect.value = savedTheme;
        themeSelect.addEventListener("change", (e) => applyTheme(e.target.value));
    }

    $("btnEnterConsole")?.addEventListener("click", enterConsole);
    $("btnRestartReplay").addEventListener("click", enterConsole);
    $("logoutBtn")?.addEventListener("click", () => {
        stopConsole();
        $("authModal").classList.remove("hidden");
    });

    document.querySelectorAll(".sidebar-nav .nav-item").forEach((item) => {
        item.addEventListener("click", () => switchView(item.getAttribute("data-view")));
    });
    document.querySelector(".alert-bell-box")?.addEventListener("click", () => switchView("alerts"));

    $("consumptionFilter")?.addEventListener("change", renderDashboard);
    $("dashboardFeederSelect")?.addEventListener("change", (e) => {
        const monSel = $("monitoringFeederSelect");
        if (monSel) monSel.value = e.target.value;
        state.meterId = null;
        renderDashboard();
    });
    $("monitoringFeederSelect")?.addEventListener("change", () => {
        state.meterId = null;
        renderTelemetry();
    });
    $("btnRefreshTelemetry")?.addEventListener("click", () => renderTelemetry(true));
    $("btnReloadGridMap")?.addEventListener("click", () => ensureGridMapLoaded(true));
    $("btnFullscreenGridMap").addEventListener("click", () => $("gridMapFrame").requestFullscreen());
    window.addEventListener("message", (event) => {
        if (event.origin !== window.location.origin || event.source !== $("gridMapFrame").contentWindow) return;
        if (event.data?.type !== "powersense-map-ready") return;
        state.mapReady = true;
        sendMapFrame();
    });

    $("alertsListContainer")?.addEventListener("click", (e) => {
        const card = e.target.closest("[data-alert-id]");
        if (!card) return;
        state.alertId = card.dataset.alertId;
        switchView("xai");
    });
    $("btnMarkAllRead")?.addEventListener("click", () => {
        if (!state.replay) return;
        state.replay.markAllRead();
        renderAlertCounts();
        renderAlerts();
    });
    $("alertSeverityFilter")?.addEventListener("change", renderAlerts);

    $("btnRootCause")?.addEventListener("click", runRootCause);
    $("btnGenerateAnomaly")?.addEventListener("click", replayEpisode);
    $("anomalySuccessBanner")?.addEventListener("click", (e) => {
        const id = e.currentTarget.dataset.alertId;
        if (!id) return;
        state.alertId = id;
        switchView("xai");
    });

    $("btnDownloadPdf")?.addEventListener("click", () => window.print());
    $("btnRefreshReports").addEventListener("click", loadReportsFromApi);
    $("btnDownloadCsv")?.addEventListener("click", () => {
        if (state.reportSeq !== null) window.location.href = `${API_BASE}/api/reports/csv?seq=${state.reportSeq}`;
    });

    initAllCharts();
});

function initAllCharts() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const gridColor = isLight ? "#e2e8f0" : "#162347";
    const tickColor = isLight ? "#64748b" : "#8a99b5";
    const axes = (y) => ({
        x: { grid: { color: gridColor }, ticks: { color: tickColor } },
        y: { grid: { color: gridColor }, ticks: { color: tickColor }, ...y },
    });
    const base = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } };

    const ctxConsumption = $("consumptionChart")?.getContext("2d");
    if (ctxConsumption && !consumptionChartInstance) {
        const grad = ctxConsumption.createLinearGradient(0, 0, 0, 200);
        grad.addColorStop(0, "rgba(0, 163, 255, 0.45)");
        grad.addColorStop(1, "rgba(0, 163, 255, 0.0)");
        consumptionChartInstance = new Chart(ctxConsumption, {
            type: "line",
            data: { labels: [], datasets: [{
                label: "Neighborhood Load (kW)", data: [], borderColor: "#00a3ff", backgroundColor: grad,
                borderWidth: 2.5, fill: true, tension: 0.4,
                pointBackgroundColor: "#ffffff", pointBorderColor: "#00a3ff", pointRadius: 4,
            }] },
            options: { ...base, scales: axes({ beginAtZero: true }) },
        });
    }

    const ctxGauge = $("systemGaugeChart")?.getContext("2d");
    if (ctxGauge && !gaugeChartInstance) {
        gaugeChartInstance = new Chart(ctxGauge, {
            type: "doughnut",
            data: { datasets: [{
                data: [0, 100], backgroundColor: ["#10b981", isLight ? "#e2e8f0" : "#142347"],
                borderWidth: 0, circumference: 180, rotation: 270,
            }] },
            options: { responsive: true, maintainAspectRatio: false, cutout: "80%", plugins: { tooltip: { enabled: false } } },
        });
    }

    // Voltage axis follows the data (grace pads it), instead of a fixed 200–260 V window.
    const ctxVolt = $("voltageTrendChart")?.getContext("2d");
    if (ctxVolt && !voltageTrendChartInstance) {
        voltageTrendChartInstance = new Chart(ctxVolt, {
            type: "line",
            data: { labels: [], datasets: [{
                label: "Voltage (V)", data: [], borderColor: "#00a3ff", borderWidth: 2, tension: 0.3, pointRadius: 2,
            }] },
            options: { ...base, scales: axes({ grace: "5%" }) },
        });
    }

    const ctxSim = $("anomalySimChart")?.getContext("2d");
    if (ctxSim && !anomalySimChartInstance) {
        anomalySimChartInstance = new Chart(ctxSim, {
            type: "line",
            data: { labels: [], datasets: [
                { label: "Feeder median", data: [], borderColor: "#1e6bff", pointBackgroundColor: "#1e6bff",
                  pointRadius: 2, borderWidth: 2, tension: 0.3 },
                { label: "Meter under alert", data: [], borderColor: "#ef4444", pointBackgroundColor: "#ef4444",
                  pointRadius: 2, borderWidth: 2, borderDash: [4, 4], tension: 0.3 },
            ] },
            options: { ...base, scales: axes({ grace: "5%" }) },
        });
    }
}
