// PowerSense console controller. The v5 test replay advances one frame at a time.
"use strict";

const API_BASE = "";

const state = {
    lang: "en",
    alertId: null,      // alert shown in the XAI view
    alert: null,        // its xai payload
    rcResults: new Map(), // alert_id -> finished root-cause verdict (this session)
    meterId: null,      // meter followed in the monitoring view
    replay: null,
    replayTimer: null,
    replayStatus: "replayRunning",
    mapReady: false,
    mapWin: null,
    reportSeq: null,
    reportRows: [],       // every audit-log row of the last load
    reportPage: 1,        // audit-log page shown, REPORTS_PER_PAGE rows each
    caseView: null,       // engineer decision state of the alert in the XAI view
    caseKey: "",          // what the decision panel currently shows (re-rendered only when it changes)
    caseStatuses: new Map(), // alert_id -> case status, for the alert badges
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

// A confidence (0–1) as a one-decimal percentage. It reads 100 only when it is exactly 1,
// because at 100 % the work order is issued without an engineer.
function pctText(p) {
    if (p === null || p === undefined || Number.isNaN(Number(p))) return "--";
    const n = Number(p);
    const v = Math.round(n * 1000) / 10;
    return `${(v >= 100 && n < 1 ? 99.9 : v).toFixed(1)}%`;
}

function fmt(value, unit) {
    return value === null || value === undefined ? "--" : `${value} ${unit}`;
}

function recordedTime(timestamp) {
    return `${timestamp.slice(0, 10)} ${timestamp.slice(11, 16)} UTC`;
}

async function api(path, options) {
    const res = await fetch(`${API_BASE}${path}`, options);
    if (res.status === 401) {
        window.location.href = `/login?${new URLSearchParams({ next: "/frontend/" })}`;
        throw Object.assign(new Error("Sign in first."), { status: 401 });
    }
    if (!res.ok) {
        const msg = await res.text().catch(() => "");
        const err = new Error(msg || `HTTP ${res.status}`);
        err.status = res.status;
        throw err;
    }
    return res.json();
}

// The backend serves English and French; the report includes a finished
// investigation, translated if it was run in the other language.
function backendLang() {
    return state.lang;
}

function reportUrl(meterId, reportTime, lang, rcEligible, print = false, alertId = "") {
    const q = new URLSearchParams({ meter: meterId, time: reportTime, lang });
    if (alertId) q.set("alert_id", alertId);
    if (rcEligible) q.set("root_cause", "1");
    if (print) q.set("print", "1");
    return `${API_BASE}/api/report?${q}`;
}

function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function severityStyle(severity) {
    if (severity === "HIGH") return { color: "red", icon: "alert-triangle" };
    if (severity === "MEDIUM") return { color: "orange", icon: "alert-circle" };
    return { color: "blue", icon: "info" };
}

// ---------- dashboard ----------
function loadFeeders(feeders) {
    ["monitoringFeederSelect", "dashboardFeederSelect"].forEach((selId) => {
        const sel = $(selId);
        sel.replaceChildren(new Option(t("allFeeders"), "ALL"), ...feeders.map((f) => new Option(f, f)));
    });
}

function renderDashboard() {
    const replay = state.replay;
    if (!replay) return;
    const { timestamp, loads, alerts, substations } = replay.current;
    const feederId = $("dashboardFeederSelect").value;
    const allFeeders = feederId === "ALL";
    const data = loads[feederId];
    const active = alerts.filter((a) => a.active && !a.incident_id
        && (allFeeders || a.feeder_id === feederId || a.feeder_ids?.includes(feederId)));
    setText("kpiConsumptionVal", fmt(data.total_load_kw.toFixed(1), "kW"));
    setText("kpiAvgVoltageVal", fmt(data.avg_voltage_v, "V"));
    setText("kpiActiveAlerts", active.length);
    setText("kpiActiveMetersVal", `${data.active_meters} / ${data.total_meters}`);
    setText("kpiSolarExportVal", `${t("solarExport")} ${replay.exportKwh[feederId].toFixed(1)} kWh`);

    const vStatus = $("kpiVoltageStatus");
    const ok = data.avg_voltage_v >= 207 && data.avg_voltage_v <= 253;
    vStatus.textContent = data.avg_voltage_v === null ? "—" : ok ? t("voltInRange") : t("voltOutOfRange");
    vStatus.className = `kpi-trend ${data.avg_voltage_v === null || ok ? "" : "negative"}`;
    setText("dashboardLiveClock", `${allFeeders ? t("allFeeders") : feederId}, ${recordedTime(timestamp)}`);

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
    setText("modelF1Display", `Macro-F1 ${f1 ?? "--"}%`);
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
    const total = replay.topLevel.length;
    const unread = total - replay.readCount;
    setText("sidebarAlertBadge", unread);
    setText("topbarAlertBadge", unread);
    setText("alertsTitleCount", total);
}

function renderAlerts() {
    const replay = state.replay;
    if (!replay) return;
    const severity = $("alertSeverityFilter").value;
    const alerts = replay.topLevel.reverse()
        .filter((a) => severity === "ALL" || a.severity === severity).slice(0, 200);
    const container = $("alertsListContainer");
    if (!alerts.length) {
        container.innerHTML = `<p class="empty-note">${esc(t("noAlerts"))}</p>`;
        return;
    }
    container.innerHTML = alerts.map((a) => {
        const st = severityStyle(a.severity);
        const isRead = a.report_time <= replay.readThrough;
        if (a.kind === "grid") return incidentCard(a, st, isRead, replay);
        return `
            <div class="alert-entry-card ${isRead ? "is-read" : ""}" data-alert-id="${esc(a.id)}" data-severity="${esc(a.severity)}">
                <div class="alert-icon-square ${st.color}"><i data-lucide="${st.icon}"></i></div>
                <div class="alert-content">
                    <h4>${esc(a.title)}${caseBadge(a.id)}</h4>
                    <p>${esc(a.description)}</p>
                </div>
                <div class="alert-timing">
                    <span class="time-text">${esc(recordedTime(a.report_time))}</span>
                    <span class="tag-pill ${a.active ? st.color : "muted"}">${esc(a.active ? a.severity : t("resolved"))}</span>
                </div>
            </div>`;
    }).join("");
    lucide.createIcons();
}

// One card for one grid event; its meter alerts open underneath on click.
function incidentCard(a, st, isRead, replay) {
    const open = replay.expanded.has(a.id);
    const members = open ? replay.members(a) : [];
    const rows = members.map((m) => `
        <div class="incident-member" data-alert-id="${esc(m.id)}">
            <span>${esc(m.title)}</span>
            <span class="time-text">${esc(recordedTime(m.report_time))}</span>
        </div>`).join("");
    return `
        <div class="alert-entry-card incident-card ${isRead ? "is-read" : ""}" data-incident-id="${esc(a.id)}" data-severity="${esc(a.severity)}">
            <div class="alert-icon-square ${st.color}"><i data-lucide="zap"></i></div>
            <div class="alert-content">
                <h4>${esc(a.title)}</h4>
                <p>${esc(a.description)}</p>
                <span class="incident-toggle">${esc(t(open ? "hideMeters" : "showMeters"))} (${a.affected_meters})</span>
                ${open ? `<div class="incident-members">${rows}</div>` : ""}
            </div>
            <div class="alert-timing">
                <span class="time-text">${esc(recordedTime(a.report_time))}</span>
                <span class="tag-pill ${a.active ? st.color : "muted"}">${esc(a.active ? a.severity : t("resolved"))}</span>
            </div>
        </div>`;
}

// ---------- XAI, root cause, field reports ----------
async function loadXaiFromApi(alertId = state.alertId) {
    const replay = state.replay;
    if (!replay) return;
    const lang = state.lang;
    const currentRequest = () => state.replay === replay && state.lang === lang && state.alertId === alertId;
    const fresh = state.alert?.alert_id !== alertId;
    if (fresh) {
        clearXai();
        $("rootCauseResult").replaceChildren();
    }
    if (!replay.alerts.size) return;
    if (fresh) showXaiSkeleton();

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
                <div class="shap-reading">${esc(t("reading"))}: ${esc(f.reading)}${f.note ? ` · ${esc(f.note)}` : ""}</div>
                <div class="progress-bar-bg"><div class="progress-bar-fill ${f.direction === "against" ? "against" : ""}" style="width: ${Math.min(100, Math.abs(Number(f.impact_pct) || 0))}%;"></div></div>
            </div>`).join("");
        const done = state.rcResults.get(data.alert_id);
        if (done) renderRootCause(done);
        else $("rootCauseResult").replaceChildren();
        setReportLinks(data);
        loadCase();
        lucide.createIcons();
    } catch (err) {
        if (!currentRequest()) return;
        clearXai();
        setText("xaiSubtitle", err.message);
    } finally {
        if (currentRequest()) $("view-xai").classList.remove("is-loading");
    }
}

// Placeholder shapes while the analysis of a newly chosen alert loads.
function showXaiSkeleton() {
    $("view-xai").classList.add("is-loading");
    $("xaiTitle").innerHTML = '<span class="skeleton skeleton-title"></span>';
    $("xaiSubtitle").innerHTML = '<span class="skeleton skeleton-line"></span>';
    $("shapBars").innerHTML = [62, 48, 55, 40, 44].map((w) => `
        <div class="shap-bar-row skeleton-row">
            <div class="shap-label-row"><span class="skeleton skeleton-text" style="width:${w}%"></span><span class="skeleton skeleton-num"></span></div>
            <div class="skeleton skeleton-bar"></div>
        </div>`).join("");
}

function clearXai() {
    $("view-xai").classList.remove("is-loading");
    setText("xaiTitle", t("xaiEmptyTitle"));
    setText("xaiSubtitle", t("xaiEmptySub"));
    $("shapBars").innerHTML = "";
    state.alert = null;
    setReportLinks(null);
    state.caseView = null;
    renderDecision(true);
}

// Field reports open once there is something final to report: after the
// investigation for eligible alerts, straight away for the others.
function setReportLinks(alert) {
    const investigated = Boolean(alert && state.rcResults.has(alert.alert_id));
    const ready = Boolean(alert && (!alert.rc_eligible || investigated));
    [["reportLinkEn", "en"], ["reportLinkFr", "fr"],
     ["reportExportEn", "en", true], ["reportExportFr", "fr", true]].forEach(([id, lang, print]) => {
        const a = $(id);
        if (ready) {
            a.href = reportUrl(alert.meter_id, alert.report_time, lang, investigated, print, alert.alert_id);
            a.classList.remove("disabled");
            a.removeAttribute("aria-disabled");
        } else {
            a.removeAttribute("href");
            a.classList.add("disabled");
            a.setAttribute("aria-disabled", "true");
        }
    });
    setText("reportLinksNote", !alert ? "" : !alert.rc_eligible ? t("reportsNoRc")
        : investigated ? t("reportsReady") : t("reportsLocked"));
    $("reportLinks").classList.toggle("hidden", !alert);
    const btn = $("btnRootCause");
    btn.disabled = !(alert && alert.rc_eligible);
    btn.title = alert && !alert.rc_eligible ? t("rcNotEligible") : "";
}

function rcSourceText(v) {
    if (v.source === "llm") {
        const who = [v.provider, v.model].filter(Boolean).join(" · ");
        return who ? `${t("rcAiSource")} (${who})` : t("rcAiSource");
    }
    return v.source === "rule_fallback" ? t("rcFallbackSource") : t("rcRuleSource");
}

function renderRootCause(v) {
    const conf = pctText(Number(v.confidence) || 0);
    const evidence = (v.evidence || []).filter((e) => e.fact);
    $("rootCauseResult").innerHTML = `
        <div class="rc-verdict">
            <p class="rc-cause">${esc(v.cause_description || v.cause)}</p>
            <p class="rc-meta"><span class="num">${conf}</span> ${esc(t("rcConfidence"))}
                <span class="rc-source ${v.source === "llm" ? "is-ai" : ""}">${esc(rcSourceText(v))}</span></p>
        </div>
        ${v.explanation ? `<p class="rc-explanation">${esc(v.explanation)}</p>` : ""}
        ${v.runner_up ? `<p class="rc-runner"><span>${esc(t("rcRunnerUp"))}</span> ${esc(v.runner_up_description || v.runner_up)}</p>` : ""}
        ${evidence.length ? `<details class="rc-evidence"><summary>${esc(t("rcEvidence"))} (${evidence.length})</summary><ul>${evidence.map((e) =>
            `<li><code>${esc(e.tool)}</code> ${esc(e.fact)}</li>`).join("")}</ul></details>` : ""}`;
}

async function runRootCause() {
    const a = state.alert;
    const box = $("rootCauseResult");
    if (!a || !box) return;
    if (!a.rc_eligible) {
        box.innerHTML = `<p class="rc-status">${esc(t("rcNotEligible"))}</p>`;
        return;
    }
    const replay = state.replay;
    const lang = backendLang();
    const currentRequest = () => state.replay === replay && state.alert?.alert_id === a.alert_id && backendLang() === lang;
    const btn = $("btnRootCause");
    btn.disabled = true;
    box.innerHTML = `<p class="rc-status is-running">${esc(t("rcRunning"))}</p>`;
    try {
        const q = new URLSearchParams({ meter: a.meter_id, time: a.report_time, lang });
        const v = await api(`/api/root_cause?${q}`);
        if (state.replay !== replay) return;
        state.rcResults.set(a.alert_id, v);
        if (!currentRequest()) return;
        renderRootCause(v);
        setReportLinks(a);
        renderDecision(true);
    } catch (err) {
        if (currentRequest()) box.innerHTML = `<p class="rc-status text-red">${esc(err.message)}</p>`;
    } finally {
        if (currentRequest()) btn.disabled = false;
    }
}

// ---------- engineer decision & work order ----------
const CASE_PILL = { NEW: "muted", REPORT_OPENED: "blue", CONFIRMED: "orange", RECTIFIED: "orange",
    WORK_ORDER_ISSUED: "green", DISMISSED: "red" };

function caseBadge(alertId) {
    const st = state.caseStatuses.get(alertId);
    return st && st !== "NEW" ? ` <span class="tag-pill case-badge ${CASE_PILL[st]}">${esc(t(`st${st}`))}</span>` : "";
}

async function loadCaseStatuses() {
    try {
        const { cases } = await api("/api/cases");
        state.caseStatuses = new Map(cases.filter((c) => c.alert_id).map((c) => [c.alert_id, c.status]));
        if (isActive("alerts")) renderAlerts();
    } catch { /* badges are optional */ }
}

function reportReady(alert) {
    return Boolean(alert && (!alert.rc_eligible || state.rcResults.has(alert.alert_id)));
}

async function loadCase() {
    const a = state.alert;
    if (!a) return;
    const lang = state.lang;
    try {
        const q = new URLSearchParams({ meter: a.meter_id, time: a.report_time, lang, alert_id: a.alert_id || "" });
        const view = await api(`/api/case?${q}`);
        if (state.alert?.alert_id !== a.alert_id || state.lang !== lang) return;
        state.caseView = view;
        if (view.status !== "NEW") state.caseStatuses.set(a.alert_id, view.status);
        renderDecision();
    } catch (err) {
        if (state.alert?.alert_id !== a.alert_id) return;
        state.caseView = null;
        renderDecision(true);
        $("decisionBody").innerHTML = `<p class="decision-error">${esc(err.message)}</p>`;
    }
}

function fmtWhen(iso) {
    return iso ? `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC` : "—";
}

function decisionSummary(v) {
    const d = v.decision;
    const rows = [[t("decDecision"), t(`d${d.decision}`)]];
    if (d.corrected_name) rows.push([t("decCorrected"), d.corrected_name]);
    if (d.reason_code) rows.push([t("decReasonShort"), t(`reason_${d.reason_code}`)]);
    if (d.comment) rows.push([t("decCommentShort"), d.comment]);
    rows.push([t("decBy"), `${d.by} · ${fmtWhen(d.at)}`]);
    return `<dl class="decision-summary">${rows.map(([k, val]) => `<dt>${esc(k)}</dt><dd>${esc(val)}</dd>`).join("")}</dl>`;
}

function aiLine(v) {
    const conf = v.ai.confidence == null ? "" : ` <span class="num">${pctText(v.ai.confidence)}</span> ${esc(t("decConfidence"))}`;
    return `<div class="decision-ai"><span class="k">${esc(t("decAiDiagnosis"))}</span>
        <b>${esc(v.ai.name)}</b> <code class="num">${esc(v.ai.label)}</code><span>${conf}</span></div>`;
}

// force: re-render even if the case did not change (language, alert or lock state changed).
function renderDecision(force = false) {
    const panel = $("decisionPanel");
    const a = state.alert;
    const v = state.caseView;
    if (!a) {
        panel.classList.add("hidden");
        state.caseKey = "";
        return;
    }
    panel.classList.remove("hidden");
    const key = v ? `${v.episode_id}|${v.status}|${state.lang}|${reportReady(a)}` : `none|${a.alert_id}|${reportReady(a)}`;
    if (!force && key === state.caseKey) return;
    state.caseKey = key;
    const status = v ? v.status : "NEW";
    const pill = $("decisionStatus");
    pill.className = `tag-pill ${CASE_PILL[status]}`;
    pill.textContent = t(`st${status}`);
    const body = $("decisionBody");
    if (!v) {
        body.innerHTML = "";
        return;
    }
    if (!v.report_opened_at && !v.auto) {
        body.innerHTML = `<p class="decision-lock"><i data-lucide="lock"></i><span>${esc(t(reportReady(a) ? "decLocked" : "decLockedNoReport"))}</span></p>`;
    } else if (!v.decision) {
        body.innerHTML = decisionForm(v);
        bindDecisionForm(v);
    } else if (v.decision.decision === "DISMISS") {
        body.innerHTML = aiLine(v) + decisionSummary(v);
    } else if (!v.fix) {
        body.innerHTML = aiLine(v) + decisionSummary(v) + fixForm(v);
        bindFixForm(v);
    } else {
        const wo = v.work_order;
        const links = ["en", "fr"].map((l) =>
            `<a class="btn-outline" target="_blank" rel="noopener" href="/api/work_order?${new URLSearchParams({ episode: v.episode_id, lang: l })}"><i data-lucide="printer"></i> ${l.toUpperCase()}</a>`).join("");
        const who = v.auto
            ? `<p class="decision-auto"><i data-lucide="bot"></i><span><b>${esc(t("decAutoTitle"))}.</b> ${esc(t("decAutoNote"))}</span></p>`
            : decisionSummary(v);
        const by = v.auto ? [t("decAutoAt"), fmtWhen(v.fix.at)] : [t("fixBy"), `${v.fix.by} · ${fmtWhen(v.fix.at)}`];
        body.innerHTML = aiLine(v) + who + `
            <h4 class="box-inner-title">${esc(t("fixFinal"))} <span class="fix-mode ${v.fix.mode === "edited" ? "edited" : ""}">· ${esc(t(v.fix.mode === "edited" ? "fixEditedShort" : "fixKept"))}</span></h4>
            <div class="fix-final">${esc(v.fix.text)}</div>
            <dl class="decision-summary" style="margin-top:.6rem"><dt>${esc(by[0])}</dt><dd>${esc(by[1])}</dd>
                <dt>${esc(t("woTitle"))}</dt><dd class="num">${esc(wo?.number || "")} · v${esc(wo?.version || 1)}</dd></dl>
            <div class="wo-links"><span class="report-links-label">${esc(t("woOpen"))}</span>${links}</div>`;
    }
    lucide.createIcons();
}

function decisionForm(v) {
    const choice = (val, cls, title, hint) => `
        <label class="decision-choice ${cls}"><input type="radio" name="decision" value="${val}">
            <b>${esc(t(title))}</b><span>${esc(t(hint))}</span></label>`;
    const labels = v.labels.filter((l) => l.code !== v.ai.label).map((l) =>
        `<option value="${esc(l.code)}">${esc(l.name)} (${esc(l.code)})</option>`).join("");
    const reasons = v.reason_codes.map((r) => `<option value="${esc(r)}">${esc(t(`reason_${r}`))}</option>`).join("");
    return `${aiLine(v)}
        <div class="decision-choices" role="radiogroup" aria-label="${esc(t("decDecision"))}">
            ${choice("CONFIRM", "c-confirm", "decConfirm", "decConfirmHint")}
            ${choice("RECTIFY", "c-rectify", "decRectify", "decRectifyHint")}
            ${choice("DISMISS", "c-dismiss", "decDismiss", "decDismissHint")}
        </div>
        <div class="decision-field hidden" id="fRectify">
            <label for="decLabel">${esc(t("decCorrect"))}</label>
            <select id="decLabel"><option value="">${esc(t("decChoose"))}</option>${labels}<option value="other">${esc(t("decOther"))}</option></select>
        </div>
        <div class="decision-field hidden" id="fOther">
            <label for="decOtherText">${esc(t("decOtherText"))}</label><input id="decOtherText" maxlength="200">
        </div>
        <div class="decision-field hidden" id="fReason">
            <label for="decReason">${esc(t("decReason"))}</label>
            <select id="decReason"><option value="">—</option>${reasons}</select>
        </div>
        <div class="decision-field">
            <label for="decComment" id="decCommentLabel">${esc(t("decCommentOptional"))}</label>
            <textarea id="decComment" maxlength="4000"></textarea>
        </div>
        <div class="decision-actions"><p class="decision-error" id="decError" role="alert"></p>
            <button type="button" class="btn-primary" id="btnDecide">${esc(t("decSubmit"))}</button></div>`;
}

function confirmFinal(titleKey, textKey, okKey) {
    const dlg = $("confirmDialog");
    setText("confirmTitle", t(titleKey));
    setText("confirmText", t(textKey));
    setText("confirmOk", t(okKey));
    return new Promise((resolve) => {
        dlg.addEventListener("close", () => resolve(dlg.returnValue === "ok"), { once: true });
        dlg.returnValue = "cancel";
        dlg.showModal();
    });
}

async function postCase(path, payload, errEl, btn) {
    const a = state.alert;
    btn.disabled = true;
    errEl.textContent = "";
    try {
        const view = await api(path, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ meter: a.meter_id, time: a.report_time, lang: state.lang, ...payload }),
        });
        if (state.alert?.alert_id !== a.alert_id) return;
        state.caseView = view;
        state.caseStatuses.set(a.alert_id, view.status);
        renderDecision(true);
    } catch (err) {
        errEl.textContent = err.message;
        if (err.status === 409) loadCase();
    } finally {
        btn.disabled = false;
    }
}

function bindDecisionForm(v) {
    const body = $("decisionBody");
    const chosen = () => body.querySelector('input[name="decision"]:checked')?.value || "";
    const sync = () => {
        const d = chosen();
        $("fRectify").classList.toggle("hidden", d !== "RECTIFY");
        $("fOther").classList.toggle("hidden", d !== "RECTIFY" || $("decLabel").value !== "other");
        $("fReason").classList.toggle("hidden", d !== "DISMISS");
        setText("decCommentLabel", t(d === "RECTIFY" || d === "DISMISS" ? "decComment" : "decCommentOptional"));
    };
    body.querySelectorAll('input[name="decision"]').forEach((r) => r.addEventListener("change", sync));
    $("decLabel").addEventListener("change", sync);
    $("btnDecide").addEventListener("click", async () => {
        const d = chosen();
        const err = $("decError");
        const comment = $("decComment").value.trim();
        const label = $("decLabel").value;
        const other = $("decOtherText").value.trim();
        if (!d) return void (err.textContent = t("decNeedChoice"));
        if (d === "RECTIFY" && !label) return void (err.textContent = t("decNeedLabel"));
        if (d === "RECTIFY" && label === "other" && !other) return void (err.textContent = t("decNeedOther"));
        if (d !== "CONFIRM" && !comment) return void (err.textContent = t("decNeedComment"));
        err.textContent = "";
        if (!(await confirmFinal("decFinalTitle", "decFinalText", "decSubmitOk"))) return;
        await postCase("/api/case/decision", {
            decision: d, comment,
            corrected_label: d === "RECTIFY" ? label : null,
            corrected_other: d === "RECTIFY" && label === "other" ? other : null,
            reason_code: d === "DISMISS" ? ($("decReason").value || null) : null,
        }, err, $("btnDecide"));
    });
}

function fixForm(v) {
    const tpl = v.fix_template || "";
    return `
        <h4 class="box-inner-title">${esc(t("fixTitle"))}</h4>
        <p class="author-note">${esc(t("fixAuthor"))}</p>
        ${tpl ? `<details class="ai-reference"><summary>${esc(t("fixAiRef"))}</summary><pre>${esc(tpl)}</pre></details>`
              : `<p class="author-note">${esc(t("decNoTemplate"))}</p>`}
        <div class="decision-field">
            <label for="fixText">${esc(t("fixLabel"))} <span class="fix-mode" id="fixMode"></span></label>
            <textarea id="fixText" class="fix-editor" maxlength="4000">${esc(tpl)}</textarea>
        </div>
        <div class="decision-actions"><p class="decision-error" id="fixError" role="alert"></p>
            <button type="button" class="btn-primary" id="btnFix">${esc(t("fixSubmit"))}</button></div>`;
}

function bindFixForm(v) {
    const norm = (s) => s.replace(/\s+/g, " ").trim();
    const tpl = norm(v.fix_template || "");
    const mode = () => {
        const edited = norm($("fixText").value) !== tpl;
        const el = $("fixMode");
        el.textContent = tpl ? `· ${t(edited ? "fixEdited" : "fixUnchanged")}` : "";
        el.classList.toggle("edited", edited);
    };
    $("fixText").addEventListener("input", mode);
    mode();
    $("btnFix").addEventListener("click", async () => {
        const text = $("fixText").value.trim();
        const err = $("fixError");
        if (!text) return void (err.textContent = t("fixNeedText"));
        if (!(await confirmFinal("fixFinalTitle", "fixFinalText", "fixIssue"))) return;
        await postCase("/api/case/fix", { final_fix_text: text }, err, $("btnFix"));
    });
}

async function signOut() {
    try { await fetch("/api/logout", { method: "POST" }); } finally { window.location.href = "/login"; }
}

// ---------- accounts (administrators only) ----------
async function loadAccounts() {
    const tbody = document.querySelector("#accountsTable tbody");
    try {
        const data = await api("/api/users");
        tbody.innerHTML = data.users.map((u) => `<tr>
                <td><b>${esc(u.full_name || "—")}</b></td>
                <td class="font-mono">${esc(u.username)}</td>
                <td><span class="tag-pill ${u.role === "admin" ? "accent" : "muted"}">${esc(t(u.role === "admin" ? "roleAdmin" : "roleEngineer"))}</span></td>
                <td>${esc(localTime(u.created_at))}</td>
                <td>${esc(u.created_by || t("accSetup"))}</td>
            </tr>`).join("");
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="5" class="decision-error">${esc(err.message)}</td></tr>`;
    }
}

async function createAccount(e) {
    e.preventDefault();
    const error = $("accError");
    const ok = $("accOk");
    const body = {
        full_name: $("accFullName").value.trim(),
        username: $("accUsername").value.trim(),
        password: $("accPassword").value,
        role: $("accRole").value,
    };
    ok.textContent = "";
    error.textContent = !body.full_name ? t("accNeedName")
        : !/^[A-Za-z0-9][A-Za-z0-9._-]{2,39}$/.test(body.username) ? t("accNeedUser")
        : body.password.length < 8 ? t("accNeedPass")
        : body.password !== $("accPassword2").value ? t("accPassMismatch") : "";
    if (error.textContent) return;
    const btn = $("btnCreateAccount");
    btn.disabled = true;
    try {
        const made = await api("/api/users", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        });
        $("accountForm").reset();
        ok.textContent = `${t("accCreated")}: ${made.full_name} (${made.username})`;
        loadAccounts();
    } catch (err) {
        error.textContent = err.message;
    } finally {
        btn.disabled = false;
    }
}

// ---------- decision log ----------
// Local time for reading; the CSV export keeps the exact UTC value.
function localTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(state.lang === "fr" ? "fr-FR" : "en-GB");
}

function decisionLogQuery() {
    const q = new URLSearchParams();
    const op = $("decLogOperator").value;
    const action = $("decLogAction").value;
    if (op) q.set("operator", op);
    if (action) q.set("action", action);
    return q;
}

function decisionLogDetails(e) {
    const parts = [];
    if (e.corrected_name) parts.push(`${t("decCorrected")}: ${e.corrected_name}`);
    if (e.reason_code) parts.push(`${t("decReasonShort")}: ${t(`reason_${e.reason_code}`)}`);
    if (e.comment) parts.push(`${t("decCommentShort")}: ${e.comment}`);
    if (e.fix_mode) parts.push(`${t("fixFinal")} (${t(e.fix_mode === "edited" ? "fixEditedShort" : "fixKept")}): ${e.fix_text}`);
    return parts.map((p) => `<div class="dec-log-detail">${esc(p)}</div>`).join("");
}

async function loadDecisionLog() {
    const status = $("decLogStatus");
    const tbody = document.querySelector("#decisionLogTable tbody");
    const select = $("decLogOperator");
    const q = decisionLogQuery();
    q.set("lang", state.lang);
    const key = q.toString();
    state.decLogKey = key;
    try {
        const data = await api(`/api/decision_log?${key}`);
        if (state.decLogKey !== key) return;
        const chosen = select.value;
        select.innerHTML = `<option value="">${esc(t("decLogAllOperators"))}</option>`
            + data.operators.map((o) => `<option value="${esc(o)}">${esc(o)}</option>`).join("");
        select.value = data.operators.includes(chosen) ? chosen : "";
        status.textContent = data.events.length ? `${t("decLogCount")}: ${data.events.length}` : t("decLogEmpty");
        tbody.innerHTML = data.events.map((e) => {
            const conf = e.ai_confidence == null ? "" : ` · ${pctText(e.ai_confidence)}`;
            return `<tr>
                <td title="${esc(e.occurred_at)}">${esc(localTime(e.occurred_at))}</td>
                <td><b>${esc(e.operator_name)}</b><div class="text-muted font-mono">${esc(e.username)}</div></td>
                <td>${esc(t(`decLogAct${e.action}`))}</td>
                <td class="font-mono">${esc(e.meter_id)}<div class="text-muted" title="${esc(e.episode_id)}">${esc(t("decLogIncident"))} ${esc(fmtWhen(e.incident_timestamp))}</div></td>
                <td>${esc(e.ai_name || e.ai_label)}<span class="text-muted">${esc(conf)}</span></td>
                <td>${esc(t(`d${e.decision}`))}</td>
                <td class="dec-log-details">${decisionLogDetails(e)}</td>
                <td class="font-mono">${esc(e.work_order_number || "—")}</td>
            </tr>`;
        }).join("");
    } catch (err) {
        if (state.decLogKey === key) status.textContent = err.message;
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
        state.reportRows = data.reports;
        renderReportsPage();
        download.disabled = false;
    } catch (err) {
        if (currentRequest()) status.textContent = err.message;
    }
}

// The audit log shows REPORTS_PER_PAGE rows at a time; the CSV export and print keep every row.
const REPORTS_PER_PAGE = 10;

function reportRowHTML(r) {
    return `
            <tr>
                <td class="font-mono">${esc(r.event_id)}</td>
                <td>${esc(r.timestamp)}</td>
                <td>${esc(r.location)}</td>
                <td>${esc(r.parameter)}</td>
                <td class="font-mono text-muted">${esc(r.norm)}</td>
                <td class="font-mono text-blue">${esc(r.certainty)}</td>
                <td>${esc(r.operator)}</td>
                <td><span class="${r.status === "RESOLVED" ? "scada-badge-resolved" : "scada-badge-warning"}">${esc(r.status)}</span></td>
                <td class="report-cell">${["en", "fr"].map((lang) => `<a class="btn-link" target="_blank" rel="noopener"
                       href="${esc(reportUrl(r.meter_id, r.report_time, lang, r.rc_eligible))}">${lang.toUpperCase()}</a>`).join("")}</td>
            </tr>`;
}

function renderReportsPage(all = false) {
    const rows = state.reportRows;
    const pages = Math.max(1, Math.ceil(rows.length / REPORTS_PER_PAGE));
    state.reportPage = Math.min(Math.max(1, state.reportPage), pages);
    const start = (state.reportPage - 1) * REPORTS_PER_PAGE;
    const shown = all ? rows : rows.slice(start, start + REPORTS_PER_PAGE);
    document.querySelector("#scadaReportsTable tbody").innerHTML = shown.map(reportRowHTML).join("");

    const pager = $("reportsPager");
    pager.classList.toggle("hidden", pages < 2);
    if (pages < 2) return;
    // First, last and the pages around the current one; gaps become "…".
    const wanted = [...new Set([1, state.reportPage - 1, state.reportPage, state.reportPage + 1, pages])]
        .filter((n) => n >= 1 && n <= pages).sort((x, y) => x - y);
    const nums = wanted.map((n, i) => (i && n - wanted[i - 1] > 1 ? `<span class="pager-gap">…</span>` : "") + `
        <button type="button" class="pager-btn${n === state.reportPage ? " active" : ""}" data-page="${n}"
                ${n === state.reportPage ? 'aria-current="page"' : ""}>${n}</button>`).join("");
    pager.innerHTML = `
        <span class="pager-info">${esc(t("pagerShowing").replace("{from}", start + 1)
            .replace("{to}", Math.min(start + REPORTS_PER_PAGE, rows.length)).replace("{total}", rows.length))}</span>
        <button type="button" class="pager-btn" data-page="${state.reportPage - 1}" ${state.reportPage === 1 ? "disabled" : ""}
                aria-label="${esc(t("pagerPrev"))}"><i data-lucide="chevron-left"></i></button>
        ${nums}
        <button type="button" class="pager-btn" data-page="${state.reportPage + 1}" ${state.reportPage === pages ? "disabled" : ""}
                aria-label="${esc(t("pagerNext"))}"><i data-lucide="chevron-right"></i></button>`;
    window.lucide?.createIcons({ root: pager });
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
    setText("liveClockDisplay", `${meterId}, ${m.feeder_id}, ${m.substation_id}, ${recordedTime(replay.current.timestamp)}`);
    setText("liveValVolt", fmt(d.voltage_V, "V"));
    setText("liveValCurr", fmt(d.neutral_current_A, "A"));
    setText("liveValFreq", fmt(d.frequency_Hz, "Hz"));
    setText("liveValPower", fmt(d.active_power_kW, "kW"));
    setText("liveBreakerState", `${t("breaker")} ${d.breaker_state ?? "--"}`);

    const p = d.prediction;
    const color = p.severity === "OK" ? "green" : severityStyle(p.severity).color;
    const conf = p.confidence === null ? "--" : pctText(p.confidence);
    $("livePrediction").innerHTML = `<span class="tag-pill ${color}">${esc(p.severity)}</span>
        <span>${esc(t("detector"))}: <strong>${esc(p.label)}</strong> (${esc(p.tier1)}, ${esc(conf)})</span>`;

    if (voltageTrendChartInstance) {
        voltageTrendChartInstance.data.labels = replay.recent.map((frame) => frame.timestamp.slice(11, 16));
        voltageTrendChartInstance.data.datasets[0].data = replay.recent.map((frame) => frame.meters[meterId].voltage_V);
        voltageTrendChartInstance.update("none");
    }
}

// ---------- episode replay: jump the clock to any anomaly ----------
const JUMP_LEAD_MIN = 3;   // land a few replay minutes before the anomaly starts

function renderReplayClasses() {
    const replay = state.replay;
    if (!replay) return;
    const sel = $("simType");
    const selected = sel.value;
    const counts = new Map();
    for (const e of replay.catalog) {
        const key = `${e.kind}|${e.label}`;
        counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    const group = (kind, title) => {
        const og = document.createElement("optgroup");
        og.label = t(title);
        [...counts.keys()].filter((k) => k.startsWith(`${kind}|`)).sort().forEach((k) => {
            og.append(new Option(`${k.split("|")[1]} (${counts.get(k)})`, k));
        });
        return og;
    };
    sel.replaceChildren(group("grid", "gridIncidents"), group("meter", "meterAnomalies"));
    if (counts.has(selected)) sel.value = selected;
    $("btnGenerateAnomaly").disabled = !counts.size || replay.loadingEpisode;
    renderJumpTarget();
}

// The anomaly the next jump lands on: the first not yet confirmed, else cycle through past ones.
function nextTarget(replay) {
    const [kind, label] = ($("simType").value || "|").split("|");
    const entries = replay.catalog.filter((e) => e.kind === kind && e.label === label);
    if (!entries.length) return null;
    const ahead = entries.find((e) => e.ready_seq > replay.current.seq && e.id !== replay.pending?.id);
    if (ahead) return ahead;
    const key = `${kind}|${label}`;
    const i = (replay.episodeIndices.get(key) ?? 0) % entries.length;
    return entries[i];
}

function renderJumpTarget() {
    const replay = state.replay;
    if (!replay) return;
    const target = nextTarget(replay);
    setText("simEpisodeInfo", target ? `${target.where}\n${recordedTime(target.start)}` : "—");
}

async function jumpToAnomaly() {
    const replay = state.replay;
    const target = replay && nextTarget(replay);
    if (!target || replay.loadingEpisode) return;
    const banner = $("anomalySuccessBanner");
    delete banner.dataset.alertId;
    if (target.ready_seq <= replay.current.seq) {
        const key = `${target.kind}|${target.label}`;
        replay.episodeIndices.set(key, (replay.episodeIndices.get(key) ?? 0) + 1);
        setText("anomalyFeedbackMsg", t("alreadyPast"));
        banner.classList.remove("hidden");
        showEpisode(replay, target);
        return;
    }
    replay.loadingEpisode = true;
    $("btnGenerateAnomaly").disabled = true;
    try {
        const seq = Math.max(replay.current.seq + 1, target.start_seq - JUMP_LEAD_MIN);
        replay.pending = target;
        if (seq > replay.current.seq + 1) await seekTo(replay, seq);
        if (state.replay !== replay) return;
        setText("anomalyFeedbackMsg", `${t("jumpedTo")} ${recordedTime(replay.current.timestamp)}: ${target.label}, ${t("waitingDetector")}…`);
        banner.classList.remove("hidden");
    } catch (err) {
        if (state.replay !== replay) return;
        replay.pending = null;
        setText("anomalyFeedbackMsg", err.message);
        banner.classList.remove("hidden");
        scheduleNext(replay);
    } finally {
        replay.loadingEpisode = false;
        if (state.replay === replay) renderReplayClasses();
    }
}

// Plot a confirmed anomaly (its meter, or an incident's first meter) next to its feeder's median.
async function showEpisode(replay, target) {
    const banner = $("anomalySuccessBanner");
    try {
        const ep = await api(`/api/replay-episode?${new URLSearchParams({ seq: replay.current.seq })}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ label: target.label, alert_id: target.id }),
        });
        if (state.replay !== replay) return;
        if (anomalySimChartInstance) {
            anomalySimChartInstance.data.labels = ep.labels;
            anomalySimChartInstance.data.datasets[0].data = ep.normal_series;
            anomalySimChartInstance.data.datasets[1].data = ep.anomaly_series;
            anomalySimChartInstance.options.scales.y.title = { display: true, text: ep.signal, color: cssVar("--text-muted") };
            anomalySimChartInstance.update();
        }
        setText("simEpisodeInfo", `${target.where}\n${ep.meter_id}, ${ep.feeder_id}\n${ep.start} to ${ep.end}`);
        const what = target.kind === "grid" ? `${target.label} → ${ep.verdict}` : ep.verdict;
        setText("anomalyFeedbackMsg", `${t("detector")}: ${what} (${ep.confidence}%). ${t("openAnalysis")}`);
        banner.dataset.alertId = ep.alert_id;
        banner.classList.remove("hidden");
        if (isActive("alerts")) renderAlerts();
    } catch (err) {
        if (state.replay !== replay) return;
        delete banner.dataset.alertId;
        setText("anomalyFeedbackMsg", err.message);
        banner.classList.remove("hidden");
    }
}

// ---------- shell ----------
function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("powersense_theme", theme);
    const gridColor = cssVar("--chart-grid");
    const tickColor = cssVar("--chart-tick");
    if (gaugeChartInstance) {
        gaugeChartInstance.data.datasets[0].backgroundColor = [cssVar("--accent"), gridColor];
        gaugeChartInstance.update();
    }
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
    document.documentElement.setAttribute("lang", state.lang);
    document.querySelectorAll("[data-i18n]").forEach((el) => {
        el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll(".app-lang-selector").forEach((sel) => { sel.value = state.lang; });
}

function onLanguageChange(lang) {
    applyLanguage(lang);
    if (isActive("decisions")) loadDecisionLog();
    if (isActive("accounts")) loadAccounts();
    if (!state.replay) return;
    renderReplayStatus();
    if (isActive("dashboard")) renderDashboard();
    if (isActive("alerts")) renderAlerts();
    if (isActive("xai")) loadXaiFromApi();
    else if (state.alert) setReportLinks(state.alert);
    if (isActive("reports")) loadReportsFromApi();
}

function switchView(viewName) {
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
    document.querySelectorAll(".sidebar-nav .nav-item").forEach((i) => i.classList.remove("active"));
    $(`view-${viewName}`)?.classList.add("active");
    document.querySelector(`.sidebar-nav [data-view="${viewName}"]`)?.classList.add("active");

    if (viewName === "decisions") loadDecisionLog(); // independent of the replay
    if (viewName === "accounts") loadAccounts();
    if (!state.replay) return;
    if (viewName === "monitoring") renderTelemetry();
    if (viewName === "dashboard") renderDashboard();
    if (viewName === "alerts") { renderAlerts(); loadCaseStatuses(); }
    if (viewName === "xai") loadXaiFromApi();
    if (viewName === "reports") loadReportsFromApi();
    if (viewName === "anomaly-gen") renderReplayClasses();
}

// The network map is the full-screen 3D page, opened in its own tab (reused on later clicks).
// It follows the console's replay: this page sends it each replayed minute.
const MAP_URL = "/web/?mode=replay";

function mapOpen() {
    return Boolean(state.mapWin && !state.mapWin.closed);
}

function openMap() {
    if (mapOpen()) {
        state.mapWin.focus();
        sendMapFrame();
        return;
    }
    state.mapReady = false;
    state.mapWin = window.open(MAP_URL, "powersense-map");
}

function sendMapFrame() {
    const replay = state.replay;
    if (!replay || !state.mapReady || !mapOpen()) return;
    const { timestamp, meters } = replay.current;
    const alerts = replay.current.alerts.filter((a) => a.kind !== "grid");
    state.mapWin.postMessage({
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
    const epoch = replay.epoch;
    let alertsChanged;
    try {
        const frame = await fetchFrame(seq);
        if (state.replay !== replay || replay.epoch !== epoch) return;
        alertsChanged = replay.append(frame);
    } catch {
        if (state.replay !== replay || replay.epoch !== epoch) return;
        state.replayStatus = "replayRetrying";
        renderReplayStatus();
        scheduleNext(replay);
        return;
    }
    renderReplayPosition();
    if (isActive("dashboard")) renderDashboard();
    if (isActive("monitoring")) renderTelemetry();
    sendMapFrame();
    if (alertsChanged && isActive("alerts")) renderAlerts();
    if (replay.pending && replay.current.seq >= replay.pending.ready_seq) {
        const target = replay.pending;
        replay.pending = null;
        showEpisode(replay, target);
    }
    scheduleNext(replay, startedAt);
}

// Move the replay clock to ``seq``: the console continues live from there.
async function seekTo(replay, seq) {
    clearTimeout(state.replayTimer);
    const frame = await fetchFrame(seq);
    if (state.replay !== replay) return;
    replay.seek(frame);
    renderReplayPosition();
    if (isActive("dashboard")) renderDashboard();
    if (isActive("monitoring")) renderTelemetry();
    sendMapFrame();
    if (isActive("alerts")) renderAlerts();
    scheduleNext(replay);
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
        replay.catalog = (await api("/api/replay/catalog")).entries;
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
    state.rcResults = new Map();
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

    document.querySelectorAll(".sidebar-nav .nav-item[data-view]").forEach((item) => {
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
    $("navMap").addEventListener("click", openMap);
    window.addEventListener("message", (event) => {
        if (event.origin !== window.location.origin || !mapOpen() || event.source !== state.mapWin) return;
        if (event.data?.type !== "powersense-map-ready") return;
        state.mapReady = true;
        sendMapFrame();
    });

    $("alertsListContainer")?.addEventListener("click", (e) => {
        const card = e.target.closest("[data-alert-id]");
        const incident = e.target.closest("[data-incident-id]");
        if (!card && incident && state.replay) {
            const id = incident.dataset.incidentId;
            const open = state.replay.expanded;
            if (open.has(id)) open.delete(id);
            else open.add(id);
            renderAlerts();
            return;
        }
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
    $("btnSignOut")?.addEventListener("click", signOut);
    // The engineer report opens in a new tab: re-check the case when it was opened or the engineer comes back.
    $("reportLinks")?.addEventListener("click", (e) => {
        if (e.target.closest("a[href]")) setTimeout(loadCase, 1500);
    });
    const refreshCase = () => { if (document.visibilityState === "visible" && state.alert && !state.caseView?.report_opened_at) loadCase(); };
    window.addEventListener("focus", refreshCase);
    document.addEventListener("visibilitychange", refreshCase);
    api("/api/me").then((me) => {
        setText("topbarUsername", me.full_name || me.username);
        $("topbarUsername").title = me.username;
        // Only a hint: the server refuses account requests from anyone but an administrator.
        $("navAccounts").classList.toggle("hidden", me.role !== "admin");
    }).catch(() => {});
    $("accountForm").addEventListener("submit", createAccount);
    $("btnGenerateAnomaly")?.addEventListener("click", jumpToAnomaly);
    $("simType")?.addEventListener("change", renderJumpTarget);
    $("anomalySuccessBanner")?.addEventListener("click", (e) => {
        const id = e.currentTarget.dataset.alertId;
        if (!id) return;
        state.alertId = id;
        switchView("xai");
    });

    $("btnDownloadPdf")?.addEventListener("click", () => window.print());
    $("btnRefreshReports").addEventListener("click", loadReportsFromApi);
    $("reportsPager").addEventListener("click", (e) => {
        const btn = e.target.closest(".pager-btn");
        if (!btn || btn.disabled) return;
        state.reportPage = Number(btn.dataset.page);
        renderReportsPage();
    });
    // Printing the audit log prints every row, not only the page on screen.
    window.addEventListener("beforeprint", () => { if (state.reportRows.length) renderReportsPage(true); });
    window.addEventListener("afterprint", () => { if (state.reportRows.length) renderReportsPage(); });
    $("btnRefreshDecisions").addEventListener("click", loadDecisionLog);
    $("decLogOperator").addEventListener("change", loadDecisionLog);
    $("decLogAction").addEventListener("change", loadDecisionLog);
    $("btnDecisionsCsv").addEventListener("click", () => {
        window.location.href = `${API_BASE}/api/decision_log/csv?${decisionLogQuery()}`;
    });
    $("btnDownloadCsv")?.addEventListener("click", () => {
        if (state.reportSeq !== null) window.location.href = `${API_BASE}/api/reports/csv?seq=${state.reportSeq}`;
    });

    initAllCharts();
});

function initAllCharts() {
    const gridColor = cssVar("--chart-grid");
    const tickColor = cssVar("--chart-tick");
    const accent = cssVar("--accent");
    const alarm = cssVar("--red-status");
    const neutral = cssVar("--text-muted");
    const font = { family: "'IBM Plex Mono', monospace", size: 11 };
    const axes = (y) => ({
        x: { grid: { color: gridColor, drawTicks: false }, border: { display: false }, ticks: { color: tickColor, font, maxTicksLimit: 8 } },
        y: { grid: { color: gridColor, drawTicks: false }, border: { display: false }, ticks: { color: tickColor, font }, ...y },
    });
    const base = {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false } },
    };
    const line = (color, extra) => ({ data: [], borderColor: color, borderWidth: 1.75, tension: 0.2,
                                      pointRadius: 0, pointHoverRadius: 3, ...extra });

    const ctxConsumption = $("consumptionChart")?.getContext("2d");
    if (ctxConsumption && !consumptionChartInstance) {
        consumptionChartInstance = new Chart(ctxConsumption, {
            type: "line",
            data: { labels: [], datasets: [line(accent, { label: "Load (kW)" })] },
            options: { ...base, scales: axes({ beginAtZero: true }) },
        });
    }

    const ctxGauge = $("systemGaugeChart")?.getContext("2d");
    if (ctxGauge && !gaugeChartInstance) {
        gaugeChartInstance = new Chart(ctxGauge, {
            type: "doughnut",
            data: { datasets: [{
                data: [0, 100], backgroundColor: [accent, gridColor],
                borderWidth: 0, circumference: 180, rotation: 270,
            }] },
            options: { responsive: true, maintainAspectRatio: false, cutout: "84%", animation: false,
                       plugins: { tooltip: { enabled: false } } },
        });
    }

    // Voltage axis follows the data (grace pads it), instead of a fixed 200–260 V window.
    const ctxVolt = $("voltageTrendChart")?.getContext("2d");
    if (ctxVolt && !voltageTrendChartInstance) {
        voltageTrendChartInstance = new Chart(ctxVolt, {
            type: "line",
            data: { labels: [], datasets: [line(accent, { label: "Voltage (V)" })] },
            options: { ...base, scales: axes({ grace: "5%" }) },
        });
    }

    const ctxSim = $("anomalySimChart")?.getContext("2d");
    if (ctxSim && !anomalySimChartInstance) {
        anomalySimChartInstance = new Chart(ctxSim, {
            type: "line",
            data: { labels: [], datasets: [
                line(neutral, { label: "Feeder median" }),
                line(alarm, { label: "Meter under alert", borderWidth: 2 }),
            ] },
            options: { ...base, scales: axes({ grace: "5%" }) },
        });
    }
}
