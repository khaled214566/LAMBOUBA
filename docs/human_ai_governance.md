# EnergyMind Tunisia — Human–AI Governance

**Date:** 2026-12-09 · **Status:** Audit of the current code + proposed policy (not yet implemented) · **Audience:** project team

This document checks the project against four human-oversight requirements:

1. Define **thresholds for automatic corrective actions**.
2. Define **situations requiring human approval**.
3. Provide an **operator interface** for rapid review, override or approval.
4. Address both **over-trust and under-trust** of AI.

For each one we state what the code does today, with file references, and what we propose to add. Every proposal is marked **Planned**. Nothing marked Planned exists in the code yet.

---

## 1. Summary

| # | Requirement | Today | Main gap |
|---|---|---|---|
| 1 | Thresholds for automatic actions | **Partial** | Thresholds exist, but they only route detections inside the software. No policy says which actions may run automatically. |
| 2 | Situations requiring human approval | **Missing** | There is no approval step. Reports only give advice ("confirm before dispatch"). |
| 3 | Operator review / override / approval interface | **Partial** | The console can show and explain alerts, but there is no approve, dismiss or override action and no record of operator decisions. |
| 4 | Over-trust and under-trust | **Strong, with gaps** | Calibration, SHAP, counterfactuals, LLM grounding checks and provenance labels exist. The LLM's confidence is not calibrated, and no reliability figures or disclaimers appear in the console. |

**Scope:** PowerSense detects problems, explains them and writes reports. It **never acts on the grid or on a customer**: there is no remote disconnect, ticketing, SMS, email or webhook. Every "corrective action" today is either an action inside the software or a human action the software recommends. The policy below keeps that boundary.

---

## 2. Thresholds for automatic actions

### 2.1 What the system does automatically today

| Automatic action | Rule / threshold | Source |
|---|---|---|
| **Send a detection to the white-box re-check** (decision tree) | Triggers: `low_confidence`, `ewma_disagreement`, `diagnostic_disagreement`, `targeted_class`. `low_confidence` fires when `tier1_confidence < tau_tier1` or `label_25_confidence < tau_25`. | `src/models/whitebox_escalation_core.py:338` (`evaluate_row_triggers`) |
| Confidence thresholds | Code defaults are `tau_tier1 = 0.85` and `tau_25 = 0.80`. Calibration takes a low quantile of NORMAL-row confidence on the validation split and clips it to [0.60, 0.92] / [0.55, 0.90]. **Deployed values: `tau_tier1 = 0.92`, `tau_25 = 0.90`.** | `whitebox_escalation_core.py:92-107, 400-428`; `models/hybrid_xgb_ewma_v5/deployed_manifest.json` |
| **The decision tree overrules the ML label** | `decision_mode = "override"` when the leaf purity is ≥ `min_override_purity` (deployed value 0.75) and the tree's class differs from the base model's. The other modes are `confirm` and `abstain_keep_baseline`. | `src/models/whitebox_escalators.py:469-473` |
| **Raise an alert** | An episode must be confirmed for k consecutive minutes: 2 in the v5 replay, 3 in the demo (which also merges gaps of up to 10 min). | `src/monitor/replay.py:61-98`; `src/monitor/build_replay.py:76-77`; `src/monitor/build_demo.py:30-31` |
| **Alert severity** | Set per class family: FALSIFICATION_ATTACK = HIGH, EQUIPMENT_FAULT and GENUINE_GRID_EVENT = MEDIUM, DATA_QUALITY_ISSUE = INFO. | `src/monitor/replay.py:41-42` |
| **Grid incident grouping** | Supply = HIGH, voltage/frequency = MEDIUM, comms = INFO. An incident needs ≥ 3 meters joined within 10 min. | `src/monitor/incidents.py:26-35` |
| **Report urgency** | Each class has a base level: none → routine → within_week → within_72h → within_24h → immediate. It is raised when current > 60 A, voltage > 253 V, or revenue loss ≥ 10 kWh/day. | `src/models/report_evidence.py:538-595`; `src/models/report_knowledge.py:247-690` |

**Gaps**

- The thresholds decide *what the software shows*. They are not tied to *what anyone may do* about it.
- Severity ignores confidence: a 61%-confidence tamper alert is HIGH, the same as a 99% one.

### 2.2 Proposed action tiers — **Planned**

Every action PowerSense performs or recommends falls into exactly one tier.

| Tier | Actions | Mode |
|---|---|---|
| **A — Automatic** | Detect, raise an alert, compute severity and urgency, build the explanation and report, run the white-box re-check and relabel | Runs without a human. Every output is logged. |
| **B — Automatic, flagged** | An alert with confidence < 0.80 · the decision tree overruled the base model (`decision_mode = "override"`) · the root-cause LLM returned `family_looks_wrong` · any report `data_checks` warning fired | Runs without a human, but the console marks it **"Needs review"** and it stays in the review queue until an operator acts on it. |
| **C — Human approval required** | Sending a technician on site · any HIGH (falsification/tamper) verdict that leads to a customer action (fraud claim, billing correction, disconnect request) · closing an alert as a false positive | **Blocked until an operator approves.** The approval is logged with who, when and why (§4.2). |

### 2.3 Proposed thresholds — **Planned**

We reuse numbers the code already has instead of inventing new ones:

| Threshold | Value | Effect | Existing source |
|---|---|---|---|
| Very likely | confidence ≥ 0.95 | Tier A/C as usual | `report_knowledge.py:797-803` |
| Likely | 0.80 ≤ confidence < 0.95 | Tier A | same |
| Possible | 0.60 ≤ confidence < 0.80 | **Tier B** ("Needs review") | same |
| Uncertain | confidence < 0.60 | **Tier B**. If urgency is within_24h or immediate, **Tier C**, and the report must say "Uncertain, verify before acting" | same; `report_evidence.py:587-589` |
| Re-check trigger | `tau_tier1 = 0.92`, `tau_25 = 0.90` | Automatic white-box re-check (unchanged) | `deployed_manifest.json` |
| Overload | current > 60 A | Urgency is at least within_24h, and dispatch is **Tier C** | `report_evidence.py` |
| Overvoltage | voltage > 253 V | Urgency raised, and dispatch is **Tier C** | `report_evidence.py` |
| Revenue loss | ≥ 10 kWh/day | Revenue impact HIGH, and the customer action is **Tier C** | `report_evidence.py` |

We also propose that the **displayed severity be lowered by one step when confidence is below 0.60** (for example HIGH → MEDIUM with a "low confidence" tag). This keeps severity and certainty from contradicting each other.

---

## 3. Situations requiring human approval

### 3.1 Today

There is **no approval step**: no pending/approved/rejected state and no approval endpoint. `PROJECT_STATUS.md:236` already lists "a human approve/dismiss action" as open work.

The system already *advises* a human check in these cases, but enforces none of them:

| Situation | Advice shown | Source |
|---|---|---|
| Confidence < 0.6 and urgency is immediate or within_24h | "low confidence: confirm remotely before dispatch" | `src/models/report_evidence.py:587-589` |
| Class signature missing from the evidence | "Treat the verdict as a lead to verify, not a finding." | `report_evidence.py:601-673` (`data_checks`) |
| Current > 60 A contradicts the label | "Check before acting on this report." | same |
| A NORMAL verdict while the evidence looks abnormal | "review the meter's episodes before closing" | same |
| Base model was ≥ 95% sure but was overruled | Warning in the report | same |
| LLM thinks the detector chose the wrong family | `family_looks_wrong` + `suggested_family`, **not sent to anyone** | `src/rootcause/verdict.py:11`; `src/rootcause/investigator.py:70-71` |
| Per-class safety notes | Safety text in the report | `report_knowledge.py:364, 444, 501, 540, 578` |

There is also a sequencing gate: root-cause investigation runs only when an operator clicks, and only for 9 in-scope labels. Field-report links stay disabled until it has run (`frontend/js/app.js:282-306`). This decides the order of steps; it is not an approval.

### 3.2 Proposed approval rules — **Planned**

An operator decision is **required** before any of the following:

1. **Technician dispatch**, for any alert.
2. **A customer-facing action after a HIGH verdict**: fraud claim, billing correction or disconnect request.
3. **Closing an alert as a false positive.** Dismissing an alert is also a decision about the AI and must be recorded.
4. **Acting on a Tier B item** where the white-box re-check overruled the base model, or the LLM returned `family_looks_wrong`.
5. **Acting on any report that carries a `data_checks` warning.**

Every advisory message in §3.1 becomes a **reason** for one of these gates instead of plain text.

---

## 4. Operator interface

### 4.1 Today

The console is in `frontend/index.html` with `frontend/js/app.js`, `replay.js` and `i18n.js`. The server is `src/geo/serve.py`.

| Capability | Status | Notes |
|---|---|---|
| Alert list with severity filter | ✅ | `index.html:258-272` |
| Explanation view (SHAP, field steps, root cause, EN/FR report + PDF) | ✅ | `index.html:274-311` |
| Episode replay, 3D map with confidence % and root-cause button | ✅ | `web/js/ui/panels.js:70-105` |
| "Mark all as read" | ⚠️ Not stored | In-memory set on the server (`src/monitor/replay.py:278, 400-404`) or client-only state (`replay.js:82-85`) |
| Audit log + CSV export | ⚠️ Not an operator log | Every row is `"operator": "Detector (auto)"`, and status comes from the replay clock (`replay.py:172-189`) |
| Approve / dismiss / override | ❌ | The only POST endpoints are `/api/alerts/mark-read` and `/api/replay-episode` (`serve.py:320-323`) |
| Operator identity | ❌ | The top bar shows a hard-coded name (`index.html:111`) and there is no login |
| Persistent decision table | ⚠️ Exists but unused | `incident_audit_log` (`status DEFAULT 'NEW'`, `operator_notes`) in `src/data/database.py:157-171`; only the tests call it |

### 4.2 Proposed operator workflow — **Planned**

**Actions** on the alert analysis view:

| Button | Meaning | Required input |
|---|---|---|
| **Approve** | The verdict is accepted and the recommended action (e.g. dispatch) may go ahead | Optional note |
| **Override** | The verdict is wrong and the operator picks the correct class | Corrected class + reason code |
| **Dismiss** | False positive: no action | Reason code |
| **Escalate** | Unsure: send to a senior engineer or a site visit | Note |

**Reason codes:** `confirmed_on_site`, `confirmed_remote`, `sensor_glitch`, `known_maintenance`, `wrong_class`, `insufficient_evidence`, `other`.

**Storage:** reuse `incident_audit_log` (`src/data/database.py:157-171`, writer `log_incident_verdict` at line 356). Status values go NEW → APPROVED / OVERRIDDEN / DISMISSED / ESCALATED. Each row records the operator, a timestamp, the AI verdict and confidence at decision time, the decision, the corrected class and the notes.

**API:** `POST /api/alerts/{id}/decision` with `{decision, reason_code, corrected_label?, notes}`. The audit-log view and CSV read from this table instead of the hard-coded `"Detector (auto)"` rows.

**Review queue:** Tier B and Tier C items appear in a "Needs review" filter, sorted by severity then urgency, so the operator can clear them quickly.

**Metrics** on the Overview page: approval rate, override rate (overall and per class), dismissal rate, and median time-to-decision.

**Feedback:** overrides with a corrected class are exported as candidate labels for the next retraining round. They are not trained on automatically.

---

## 5. Over-trust and under-trust

### 5.1 What already supports calibrated trust

**Against under-trust** (helping operators see *why* the AI is right):

- **Calibrated confidence.** The detector uses temperature scaling (`src/models/xgboost_hybrid.py:100-121`). Confidence appears on alerts, explanation titles, the audit "Certainty" column and the reports, together with plain-language bands (`report_knowledge.py:797-803`).
- **Explanations:**
  - exact TreeSHAP with an additivity check, contrastive drivers, evidence for and against, and a SHAP breakdown by domain (`src/models/explainability.py`; `src/models/escalation_service.py:174-181`)
  - the decision-tree path with threshold provenance (formula, observed false-alarm rate, justification), plus counterfactuals ("would be escalated if …") (`src/models/escalation_service.py:142-167`)
  - "what would flip" and "why not the alternative" sections
- **Similar past cases:** "N of 5 most similar past episodes were confirmed as X" (`src/models/technician_report.py:77-93`).
- **An engineering appendix** with the raw trace, for experts who want to verify (`technician_report.py:7-20`).

**Against over-trust** (stopping operators from accepting the AI blindly):

- **The evidence is deterministic.** The report evidence is never generated by an LLM. The optional LLM polish only rewrites the summary, sets a `llm_polished` flag, and is not used by the server (`technician_report.py:17-20, 203-211`).
- **LLM grounding checks** in `src/rootcause/validate.py:28-85`:
  - every number must appear in a tool output
  - the cause and runner-up must be valid candidate ids
  - confidence must be in [0, 1]
  - required keys must be present
  
  The investigator gets one retry with the problems named. After that it falls back to the deterministic rule baseline (`investigator.py:276-289`).
- **Constrained LLM:**
  - read-only tools, a budget of 8 tool calls, a 90 s deadline
  - a prompt that says "Cite only numbers you saw in tool output. Never invent…"
  - candidate order shuffled for each case to avoid position bias
  
  Sources: `investigator.py:68, 183-185`; `verdict.py:86-90`.
- **Provenance is always visible.** The UI and reports say which engine answered: "AI investigator (provider · model)", "Rule baseline" or "Rule baseline (AI unavailable)" (`frontend/js/app.js:308-314`; `i18n.js:81-83`; `technician_report.py:231-308`). The runner-up cause, the evidence trail and the ruled-out causes are shown too.
- **Fails safe.** Provider failover runs AgentRouter → OpenAI → multiple Groq keys (`src/rootcause/llm_client.py:194-231`). If every provider fails, the answer is `source = "rule_fallback"` with `validator.ok = False`, never a silent guess. Fallback answers are not cached, so the operator can retry (`serve.py:224-229`). Successful LLM runs are cached together with their full message log, which serves as an audit trail (`investigator.py:306-308`).
- **No hindsight.** Live alerts hide the episode's later duration and confidence (`src/monitor/archive.py:57`).
- **Measured limits.** The rule baseline scores 66.5% top-1 and 87.0% top-2 against 17.9% chance (`reports/root_cause_eval_v5.json`). The README states which labels are out of scope.

### 5.2 Gaps and proposed fixes — **Planned**

| Gap | Risk | Proposed fix |
|---|---|---|
| The LLM's confidence is self-reported but displayed as "NN% confidence", exactly like the detector's calibrated score | Over-trust | Label it **"self-reported (not calibrated)"** and use a different visual style from the detector's confidence |
| The rule baseline's confidence is a heuristic, `min(0.95, max(0.2, p1/total))` (`rule_baseline.py:281`) | Over-trust | Label it "heuristic" |
| No reliability figure next to root-cause verdicts | Both | Show the measured accuracy next to each verdict, e.g. "Rule baseline: 66.5% top-1 / 87.0% top-2 on evaluation set" |
| No "AI-generated" disclaimer in the console | Over-trust | Add a **"verify before acting"** banner on every AI-generated root cause, and on any Tier B/C item |
| Grid incidents have no uncertainty (`confidence = None`, `src/monitor/archive.py:85`) | Over-trust | Show "confidence not estimated" explicitly instead of nothing |
| The validator checks numbers, not qualitative claims | Over-trust | Keep the evidence deterministic (as today) and show the LLM's text as an *interpretation*, beneath the evidence |
| No record of operator–AI agreement | Both (no way to tell which is happening) | Track override and dismissal rates per class (§4.2). A high rate means the operators distrust the AI; an approval rate near 100% with very short decision times means they may be rubber-stamping it |
| No prompt against automation bias | Over-trust | For Tier C approvals, require a reason code. For HIGH verdicts, show the "evidence against" section before the Approve button becomes active |

---

## 6. Implementation checklist — **Planned**

| Step | Area | Files |
|---|---|---|
| 1 | Tier classification (A/B/C) for each alert | `src/monitor/replay.py`, `src/models/report_evidence.py` |
| 2 | Lower displayed severity when confidence < 0.60 | `src/monitor/replay.py` |
| 3 | Decision endpoint + persistence in `incident_audit_log` | `src/geo/serve.py`, `src/data/database.py` |
| 4 | Approve / Override / Dismiss / Escalate UI + "Needs review" filter | `frontend/index.html`, `frontend/js/app.js`, `frontend/js/i18n.js` |
| 5 | Audit log reads real operator decisions | `src/monitor/replay.py`, `frontend/js/app.js` |
| 6 | Trust labels: self-reported/heuristic confidence, reliability figures, disclaimer banner | `frontend/js/app.js`, `src/models/technician_report.py`, `src/models/report_knowledge.py` |
| 7 | Governance metrics on Overview + export of corrected labels | `src/geo/serve.py`, `frontend/js/app.js` |
