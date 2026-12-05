# White-Box Escalation Architecture & Benchmark Design (on `B_ewma`)

* **Status:** Active Implementation
* **Date:** 2026-12-05
* **Base Detector:** `B_ewma` (`models/hybrid_xgb_ewma/` — `HybridXGBoostDetector` + `CausalEWMAMonitor`)

---

## 1. Objective

Replace black-box escalation with **4 transparent, testable white-box escalation architectures** layered on top of `B_ewma`, benchmarked side-by-side on `val`, `test_temporal`, and `test_spatial` so the best option can be chosen empirically.

Every architecture must:
1. **Explain how the result is classified** (exact rule trace, tree split path, scorecard points, or nearest prototype deltas + native TreeSHAP drivers).
2. **Explain why it has that exact threshold** (dual-provenance: MS212 physical specification bounds or `val`-calibrated statistical formulas under a `<= 0.5%` `NORMAL` false-alarm budget).
3. **Provide a Counterfactual Margin** ("what would flip this decision").
4. **Minimize token/compute cost** via a **two-tier output**:
   * **Always-on (`0` LLM tokens):** Compact deterministic `EpisodeSummary` JSON for every anomaly episode.
   * **On-demand ("Generate" click in front-end):** Full 6-section `TechnicianReport` (Verdict, Classification Trace, Threshold Provenance, 15-min Causal Timeline, Counterfactual Margin, MS212 Field Checklist) in structured JSON + HTML/Markdown, with optional LLM prose polish.

---

## 2. Target Failure Modes (`B_ewma` Baseline)

From `reports/evaluation_charts/per_class_metrics.csv` (`B_ewma` on `test_spatial`):
* `meter_drift`: 53.36% recall, 80.78% precision (F1: 64.26%)
* `tamper_top_cover`: 71.30% recall, 95.04% precision (F1: 81.48%)
* `tamper_terminal_cover`: 77.64% recall, 96.08% precision (F1: 85.88%)
* `constant_bias`: 81.30% recall, 97.59% precision (F1: 88.70%)
* `energy_power_mismatch`: 87.38% recall, 86.97% precision (F1: 87.17%)

---

## 3. Shared Escalation Router & Causal Evidence Core

### 3.1 Multi-Signal Escalation Triggers
A row at `(meter_id, event_timestamp)` triggers escalation if any of the following hold:
* `low_confidence`: `tier1_confidence < tau_tier1` or `label_25_confidence < tau_25` (calibrated on `val`).
* `ewma_disagreement`: `ewma_any_alert == 1` while `pred_label_tier1 == "NORMAL"`, or `ewma_any_alert == 0` on a predicted drift/bias class.
* `diagnostic_disagreement`: `auto_diagnostic != "OK"` or any hardware tamper flag (`magnetic_field_detected`, `top_cover_opened`, `terminal_cover_opened`, `io_swap`, `phase_neutral_swap`, `neutral_disturbance`) is `1` while `pred_label_tier1 == "NORMAL"`.
* `targeted_class`: `pred_label_25` is in `{"meter_drift", "constant_bias", "energy_power_mismatch", "tamper_top_cover", "tamper_terminal_cover"}`.

### 3.2 Per-Meter Causal Episode Grouping
* Rows are processed in `(meter_id, event_timestamp)` order.
* Consecutive or cooldown (`cooldown_minutes = 5`) triggered rows on the same `meter_id` share an episode verdict unless an **invalidation event** occurs (`auto_diagnostic` change, `breaker_state` change, `ewma_any_alert` `0 -> 1`, or targeted class change).
* For each episode anchor `t`, a strictly causal 15-minute window `[t - 14 .. t]` is extracted along with native XGBoost TreeSHAP (`pred_contribs=True`).

---

## 4. Dual-Provenance Thresholds

Every threshold used by any white-box architecture is stored as a `ThresholdProvenance` record:
* `name`: Threshold identifier.
* `source_type`: `"ms212_spec"` | `"val_calibrated"` | `"hybrid_spec_and_val"`.
* `formula`: Exact mathematical or physical derivation (e.g., `h = L * sqrt(lam / (2 - lam))` or `230V +/- 10% = [207V, 253V]`).
* `value`: Exact numeric threshold.
* `observed_far_on_val`: Empirical `NORMAL` false-alarm rate on `val` (`<= 0.005` budget).
* `justification`: Human-readable rationale for technicians and auditors.

---

## 5. The 4 Testable White-Box Architectures

1. **`PhysicsEwmaRuleEngine` (`option_1_physics_rules`)**
   * Ordered, transparent `IF-THEN` rules grounded in MS212 hardware/electrical limits and EWMA control limits.
   * Rules target: (a) hardware tamper flags + `auto_diagnostic` recovery, (b) `meter_drift` via 15-min positive/negative power-residual EWMA slope + trend consistency, (c) `constant_bias` via sustained step-offset residual without slope, (d) `energy_power_mismatch` via register-vs-power discrepancy.
2. **`ShallowDecisionTreeEscalator` (`option_2_decision_tree`)**
   * Depth-bounded (`max_depth=5`, `min_samples_leaf=25`) `DecisionTreeClassifier` trained on interpretable 15-min causal window summaries + EWMA + `B_ewma` confidences.
   * Exposes the exact root-to-leaf path (`feature <= threshold` / `> threshold`), leaf class distribution, and nearest counterfactual split.
3. **`CalibratedScorecardEscalator` (`option_3_risk_scorecard`)**
   * Standardized L1-regularized logistic scorecard over interpretable 15-min features, with `val`-tuned probability/score cutoffs maximizing targeted F1 under `NORMAL` FAR `<= 0.5%`.
   * Exposes exact per-feature point contributions (`weight * z_value`) and margin to cutoff.
4. **`PrototypeCaseMatcherEscalator` (`option_4_case_matcher`)**
   * Per-class medoid/centroid prototypes in standardized 15-min residual/EWMA space with a `val`-calibrated distance margin threshold.
   * Exposes the closest verified fault prototype and channel-by-channel feature deltas.

---

## 6. Two-Tier Technician Report

### Tier 1: `EpisodeSummary` (Always-On, 0 LLM Tokens)
Compact JSON containing: `episode_id`, `meter_id`, `timestamp`, `final_label_25`, `final_label_tier1`, `baseline_label_25`, `was_overridden`, `architecture_name`, `confidence`, `one_line_summary`, `top_driver`, and `report_ready=True`.

### Tier 2: `TechnicianReport` (On-Demand on "Generate" Click)
Contains 6 structured sections rendered to JSON + clean HTML/Markdown (with optional LLM prose polish):
1. **Verdict & Severity**
2. **Why It Was Classified This Way** (exact rule/tree/scorecard/prototype trace + TreeSHAP)
3. **Why That Exact Threshold** (MS212 spec / `val` formula + observed vs. threshold)
4. **15-Min Causal Timeline & Diagnostic Flags**
5. **Counterfactual Margin** (what would flip the decision)
6. **MS212 Field Action Checklist**
