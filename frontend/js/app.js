// PowerSense console controller. Talks to src/geo/serve.py (same origin), which replays the
// v5 operational day: python -m src.geo.serve --dataset v5  ->  http://127.0.0.1:8777/frontend/
"use strict";

const API_BASE = "";
const POLL_DASHBOARD_MS = 3000;
const POLL_MONITORING_MS = 2000;
const POLL_ALERTS_MS = 5000;

const state = {
    lang: "en",
    alertId: null,      // alert shown in the XAI view
    alert: null,        // its xai payload
    meterId: null,      // meter followed in the monitoring view
    timers: [],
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
    if (el) el.textContent = value;
}

function fmt(value, unit) {
    return value === null || value === undefined ? "--" : `${value} ${unit}`;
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
    return state.lang === "tn" ? "fr" : state.lang;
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
async function loadFeedersFromApi() {
    const data = await api("/api/feeders");
    [["monitoringFeederSelect", "All Feeders"], ["dashboardFeederSelect", "All Neighborhoods (All Feeders)"]]
        .forEach(([selId, allLabel]) => {
            const sel = $(selId);
            if (!sel) return;
            const keep = sel.value || "ALL";
            sel.replaceChildren(new Option(allLabel, "ALL"), ...data.feeders.map((f) => new Option(f, f)));
            sel.value = data.feeders.includes(keep) ? keep : "ALL";
        });
}

async function loadDashboardFromApi() {
    const days = parseInt($("consumptionFilter")?.value ?? "0", 10);
    const feederId = $("dashboardFeederSelect")?.value || "ALL";
    try {
        const q = new URLSearchParams({ days, feeder_id: feederId });
        const data = await api(`/api/dashboard?${q}`);

        setText("kpiConsumptionVal", fmt(data.total_load_kw, "kW"));
        setText("kpiAvgVoltageVal", fmt(data.avg_voltage_v, "V"));
        setText("kpiActiveAlerts", data.active_alerts);
        setText("kpiActiveMetersVal", `${data.active_meters} / ${data.total_meters}`);
        setText("kpiSolarExportVal", `Export : ${data.export_kwh} kWh`);
        setText("modelF1Display", `Macro-F1 : ${data.model_f1_pct ?? "--"}%`);

        const vStatus = $("kpiVoltageStatus");
        if (vStatus && data.avg_voltage_v !== null) {
            const ok = data.avg_voltage_v >= 207 && data.avg_voltage_v <= 253;
            vStatus.textContent = ok ? "✓ EN 50160 (207–253 V)" : "⚠ 207–253 V";
            vStatus.className = `kpi-trend ${ok ? "positive" : "negative"}`;
        }
        setText("dashboardLiveClock", `${feederId === "ALL" ? "All feeders" : feederId} • ${data.live_timestamp}`);

        if (consumptionChartInstance) {
            consumptionChartInstance.data.labels = data.trend_labels;
            consumptionChartInstance.data.datasets[0].label = `Load (${feederId}) kW`;
            consumptionChartInstance.data.datasets[0].data = data.trend_values;
            consumptionChartInstance.update("none");
        }
        if (gaugeChartInstance && data.model_f1_pct !== null) {
            gaugeChartInstance.data.datasets[0].data = [data.model_f1_pct, Math.max(0, 100 - data.model_f1_pct)];
            gaugeChartInstance.update("none");
        }
        renderGridTopology(data.substations || []);
    } catch (err) {
        console.error("Dashboard API:", err);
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
async function loadAlertsFromApi() {
    const severity = $("alertSeverityFilter")?.value || "ALL";
    try {
        const data = await api(`/api/alerts?severity=${encodeURIComponent(severity)}`);
        setText("sidebarAlertBadge", data.unread_count);
        setText("topbarAlertBadge", data.unread_count);
        setText("alertsTitleCount", data.total);

        const container = $("alertsListContainer");
        if (!container) return;
        if (!data.alerts.length) {
            container.innerHTML = `<p class="empty-note">${esc(t("noAlerts"))}</p>`;
            return;
        }
        container.innerHTML = data.alerts.map((a) => {
            const st = severityStyle(a.severity);
            return `
                <div class="alert-entry-card ${a.is_read ? "is-read" : ""}" data-alert-id="${esc(a.id)}" data-severity="${esc(a.severity)}">
                    <div class="alert-icon-square ${st.color}"><i data-lucide="${st.icon}"></i></div>
                    <div class="alert-content">
                        <h4>${esc(a.title)}</h4>
                        <p>${esc(a.description)}</p>
                    </div>
                    <div class="alert-timing">
                        <span class="time-text">${esc(a.timestamp)}</span>
                        <span class="tag-pill ${st.color}">${esc(a.active ? a.severity : "RESOLVED")}</span>
                    </div>
                </div>`;
        }).join("");
        lucide.createIcons();
    } catch (err) {
        console.error("Alerts API:", err);
    }
}

// ---------- XAI, root cause, field reports ----------
async function loadXaiFromApi(alertId = state.alertId) {
    const q = new URLSearchParams({ lang: state.lang });
    if (alertId) q.set("alert_id", alertId);
    try {
        const data = await api(`/api/xai?${q}`);
        if (!data.alert_id) {
            setText("xaiTitle", t("xaiEmptyTitle"));
            setText("xaiSubtitle", t("xaiEmptySub"));
            $("shapBars").innerHTML = "";
            $("xaiActions").innerHTML = "";
            state.alert = null;
            setReportLinks(null);
            return;
        }
        if (data.alert_id !== state.alertId) $("rootCauseResult").innerHTML = "";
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
        setText("xaiTitle", t("xaiEmptyTitle"));
        setText("xaiSubtitle", err.message);
        console.error("XAI API:", err);
    }
}

function setReportLinks(alert) {
    [["reportLinkEn", "en"], ["reportLinkFr", "fr"], ["reportLinkAr", "ar"]].forEach(([id, lang]) => {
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
    const btn = $("btnRootCause");
    btn.disabled = true;
    box.innerHTML = `<p class="text-muted">${esc(t("rcRunning"))}</p>`;
    try {
        const q = new URLSearchParams({ meter: a.meter_id, time: a.report_time, lang: backendLang() });
        const v = await api(`/api/root_cause?${q}`);
        const conf = Math.round((Number(v.confidence) || 0) * 100);
        box.innerHTML = `
            <h4>${esc(v.cause_description || v.cause)} <span class="tag-pill blue">${conf}%</span>
                <span class="tag-pill ${v.source === "llm" ? "green" : "orange"}">${esc(v.source)}</span></h4>
            <p>${esc(v.explanation)}</p>
            ${v.runner_up ? `<p class="text-muted">Runner-up: ${esc(v.runner_up_description || v.runner_up)}</p>` : ""}
            ${(v.evidence || []).length ? `<ul class="rc-evidence">${v.evidence.map((e) =>
                `<li>${esc(Object.values(e).join(" — "))}</li>`).join("")}</ul>` : ""}`;
    } catch (err) {
        box.innerHTML = `<p class="text-red">${esc(err.message)}</p>`;
    } finally {
        btn.disabled = !a.rc_eligible;
    }
}

// ---------- reports ----------
async function loadReportsFromApi() {
    try {
        const data = await api("/api/reports");
        const tbody = document.querySelector("#scadaReportsTable tbody");
        if (!tbody) return;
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
    } catch (err) {
        console.error("Reports API:", err);
    }
}

// ---------- live monitoring ----------
async function refreshTelemetryData(switchMeter = false) {
    const refreshBtn = $("btnRefreshTelemetry");
    if (switchMeter && refreshBtn) {
        refreshBtn.classList.add("spinning");
        setTimeout(() => refreshBtn.classList.remove("spinning"), 600);
    }
    const q = new URLSearchParams({
        feeder_id: $("monitoringFeederSelect")?.value || "ALL",
        switch_meter: String(switchMeter),
    });
    if (state.meterId) q.set("meter_id", state.meterId);
    try {
        const d = await api(`/api/monitoring/live?${q}`);
        state.meterId = d.meter_id;
        setText("liveClockDisplay", `${d.meter_id} • ${d.feeder_id} • ${d.substation_id} | ${d.dataset_timestamp}`);
        setText("liveValVolt", fmt(d.voltage_V, "V"));
        setText("liveValCurr", fmt(d.neutral_current_A, "A"));
        setText("liveValFreq", fmt(d.frequency_Hz, "Hz"));
        setText("liveValPower", fmt(d.active_power_kW, "kW"));
        setText("liveBreakerState", `Breaker : ${d.breaker_state ?? "--"}`);

        const strip = $("livePrediction");
        if (strip) {
            const p = d.prediction;
            if (!p) {
                strip.innerHTML = "";
            } else {
                const st = p.severity === "OK" ? { color: "green" } : severityStyle(p.severity);
                const conf = p.confidence === null ? "--" : `${Math.round(p.confidence * 100)}%`;
                strip.innerHTML = `<span class="tag-pill ${st.color}">${esc(p.severity)}</span>
                    <span>Detector v5: <strong>${esc(p.label)}</strong> (${esc(p.tier1)}, ${esc(conf)})</span>`;
            }
        }
        if (voltageTrendChartInstance) {
            voltageTrendChartInstance.data.labels = d.chart_labels;
            voltageTrendChartInstance.data.datasets[0].data = d.chart_voltages;
            voltageTrendChartInstance.update("none");
        }
    } catch (err) {
        console.error("Monitoring API:", err);
    }
}

// ---------- episode replay ----------
async function loadReplayClasses() {
    try {
        const data = await api("/api/replay-classes");
        const sel = $("simType");
        sel.replaceChildren(...data.classes.map((c) => new Option(`${c.label} (${c.count})`, c.label)));
        $("btnGenerateAnomaly").disabled = !data.classes.length;
    } catch (err) {
        console.error("Replay classes API:", err);
    }
}

async function replayEpisode() {
    const label = $("simType").value;
    if (!label) return;
    const banner = $("anomalySuccessBanner");
    try {
        const ep = await api("/api/replay-episode", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ label }),
        });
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
        setText("anomalyFeedbackMsg", err.message);
        banner.classList.remove("hidden");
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
    if (consoleRunning()) {   // re-render what the server writes in the chosen language
        loadXaiFromApi();
        loadAlertsFromApi();
        loadReportsFromApi();
    }
}

function switchView(viewName) {
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
    document.querySelectorAll(".sidebar-nav .nav-item").forEach((i) => i.classList.remove("active"));
    $(`view-${viewName}`)?.classList.add("active");
    document.querySelector(`.sidebar-nav [data-view="${viewName}"]`)?.classList.add("active");

    if (viewName === "monitoring") refreshTelemetryData(false);
    if (viewName === "grid-map") ensureGridMapLoaded();
    if (viewName === "dashboard") loadDashboardFromApi();
    if (viewName === "alerts") loadAlertsFromApi();
    if (viewName === "xai") loadXaiFromApi();
    if (viewName === "reports") loadReportsFromApi();
}

function ensureGridMapLoaded(forceReload = false) {
    const frame = $("gridMapFrame");
    if (!frame) return;
    const targetSrc = frame.dataset.src || "/web/";
    if (forceReload || !frame.getAttribute("src")) {
        frame.setAttribute("src", targetSrc);
    }
}

function isActive(viewName) {
    return $(`view-${viewName}`)?.classList.contains("active");
}

function consoleRunning() {
    return state.timers.length > 0;
}

function stopConsole() {
    state.timers.forEach(clearInterval);
    state.timers = [];
}

async function enterConsole() {
    const status = $("splashStatus");
    const btn = $("btnEnterConsole");
    btn.disabled = true;
    status.textContent = t("waiting");
    try {
        await loadFeedersFromApi();   // first call builds the day replay on the server
    } catch (err) {
        status.textContent = err.status === 503 ? err.message : t("apiDown");
        btn.disabled = false;
        return;
    }
    status.textContent = "";
    btn.disabled = false;
    $("authModal").classList.add("hidden");

    initAllCharts();
    loadDashboardFromApi();
    loadAlertsFromApi();
    loadXaiFromApi();
    loadReportsFromApi();
    loadReplayClasses();
    stopConsole();
    state.timers.push(
        setInterval(() => { if (isActive("dashboard")) loadDashboardFromApi(); }, POLL_DASHBOARD_MS),
        setInterval(() => { if (isActive("monitoring")) refreshTelemetryData(false); }, POLL_MONITORING_MS),
        setInterval(() => {
            loadAlertsFromApi();                       // keeps the badges current on every view
            if (isActive("reports")) loadReportsFromApi();
        }, POLL_ALERTS_MS),
    );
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
    $("logoutBtn")?.addEventListener("click", () => {
        stopConsole();
        $("authModal").classList.remove("hidden");
    });

    document.querySelectorAll(".sidebar-nav .nav-item").forEach((item) => {
        item.addEventListener("click", () => switchView(item.getAttribute("data-view")));
    });
    document.querySelector(".alert-bell-box")?.addEventListener("click", () => switchView("alerts"));

    $("consumptionFilter")?.addEventListener("change", loadDashboardFromApi);
    $("dashboardFeederSelect")?.addEventListener("change", (e) => {
        const monSel = $("monitoringFeederSelect");
        if (monSel) monSel.value = e.target.value;
        state.meterId = null;
        loadDashboardFromApi();
    });
    $("monitoringFeederSelect")?.addEventListener("change", () => {
        state.meterId = null;
        refreshTelemetryData(false);
    });
    $("btnRefreshTelemetry")?.addEventListener("click", () => refreshTelemetryData(true));
    $("btnReloadGridMap")?.addEventListener("click", () => ensureGridMapLoaded(true));

    $("alertsListContainer")?.addEventListener("click", (e) => {
        const card = e.target.closest("[data-alert-id]");
        if (!card) return;
        state.alertId = card.dataset.alertId;
        switchView("xai");
    });
    $("btnMarkAllRead")?.addEventListener("click", async () => {
        try {
            await api("/api/alerts/mark-read", { method: "POST" });
        } catch (err) {
            console.error("Mark-read API:", err);
        }
        loadAlertsFromApi();
    });
    $("alertSeverityFilter")?.addEventListener("change", loadAlertsFromApi);

    $("btnRootCause")?.addEventListener("click", runRootCause);
    $("btnGenerateAnomaly")?.addEventListener("click", replayEpisode);
    $("anomalySuccessBanner")?.addEventListener("click", (e) => {
        const id = e.currentTarget.dataset.alertId;
        if (!id) return;
        state.alertId = id;
        switchView("xai");
    });

    $("btnDownloadPdf")?.addEventListener("click", () => window.print());
    $("btnDownloadCsv")?.addEventListener("click", () => {
        window.location.href = `${API_BASE}/api/reports/csv`;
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
                label: "Voltage (V)", data: [], borderColor: "#00a3ff", borderWidth: 2, tension: 0.3, pointRadius: 0,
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
