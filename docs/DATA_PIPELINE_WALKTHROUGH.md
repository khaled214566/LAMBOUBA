# EnergyMind Tunisia (LAMBOUBA) — End-to-End Data Pipeline Walkthrough

This guide traces the **exact path of the data** from synthetic grid physics generation through classification, explainability, root-cause investigation, and live visualization in the unified PowerSense + 3D Sfax console.

---

## High-Level Architecture Flow

```mermaid
flowchart LR
    A["1. v5 Cause-Driven Generator<br/>(src/data_gen/v5/)"] --> B["2. Whole-Segment Partitioner<br/>(src/data/partition_v5.py)"]
    B --> C["3. Hybrid Detector (B_ewma v5)<br/>Causal EWMA + 25-Class XGBoost"]
    C -->|"triggered episodes"| D["4. White-Box Escalator<br/>(option_2_decision_tree)"]
    D -->|"final label + tree"| E["5. Explain Final Decision<br/>(TreeSHAP on XGBoost +<br/>Tree Path on escalator)"]
    C -.->|"model read by TreeSHAP"| E
    E --> F["6. Technician Report<br/>(EN / FR / AR, 0 tokens)"]
    F --> G["7. Root-Cause Investigator<br/>(Rule Baseline or Groq LLM)"]
    C --> H["8. Geo & Live Replay<br/>(src/geo/ + src/monitor/)"]
    H --> I["9. Unified Web Console<br/>(frontend/ + embedded web/)"]
    F --> I
    G --> I
```

---

## Step 1: Cause-Driven Physics Simulation (`src/data_gen/v5/`)
1. **Network Topology (`topology.py`):** Constructs 2 substations feeding 12 low-voltage feeders, divided into cable segments with DCUs (Data Concentrator Units) and **200 Sagemcom MS212 smart meters** across residential, commercial, and solar-prosumer profiles.
2. **Root-Cause Scheduling (`causes.py`, `scheduler.py`):** Instead of injecting isolated anomalies, 28 hidden root causes across 6 families (`F1` device fault, `F2` drift/bias, `F3` over/undervoltage, `F4` power cut, `F5` comms dropout/missing, `F6` magnetic tamper) drive the simulation over **14 days (2026-11-13 → 2026-11-26)** at 1-minute resolution.
   * ~15% of events are **decoy traps** (e.g., an unrelated maintenance entry or weather spike).
   * Cover-tamper flags (`top_cover_opened`, `terminal_cover_opened`) **latch for the whole episode**, matching real MS212 hardware behavior.
3. **Physics & Context (`physics.py`, `context.py`, `generate.py`):** Computes voltages, currents, power factor, cumulative energy registers, and writes `telemetry.parquet` alongside 7 context tables (`feeder_head`, `substation`, `assets`, `customers`, `maintenance_log`, `dcu_log`, `weather`) and a held-out `answer_key/` (never read by inference or investigation tools).

---

## Step 2: Leak-Free Splitting & 50-Column Feature Engineering (`src/data/`)
1. **Whole-Segment Hold-Out (`partition_v5.py`):** Holds out entire cable segments (**44 unseen meters**) across all 14 days for `test_spatial`, while splitting the remaining 156 meters chronologically into `train`, `val`, and `test_temporal` (last 2 days).
2. **Causal Feature Matrix (`feature_engineering.py`, `feature_matrix.py`):** Transforms raw telemetry into 50 strictly causal features per meter-minute, including:
   * Electrical derivations (`derived_load_kW`, `derived_apparent_kVA`, `derived_power_factor`, `derived_phase_current_A`).
   * Physics residuals (`residual_power_kW`, `residual_voltage_V`, `neutral_imbalance_ratio`).
   * Rolling 15-minute past-only statistics and cyclical time features (`sin_time`, `cos_time`).

---

## Step 3: How a Meter-Minute Gets Classified (`src/models/`)

Every 1-minute row passes through a **two-stage causal pipeline**:

### Stage 3A: Per-Meter Causal EWMA (`ewma_monitor.py`)
1. On `train` `NORMAL` rows (segmented by `household_type`), `CausalEWMAMonitor` fits robust median/MAD baselines for `residual_voltage_V`, `residual_power_kW`, and `neutral_imbalance_ratio`.
2. At runtime, it standardizes each new reading $z_t$ and updates two-sided EWMA accumulators per meter:
   $$E^+_t = \max(0,\, \lambda z_t + (1 - \lambda) E^+_{t-1}), \qquad E^-_t = \max(0,\, \lambda (-z_t) + (1 - \lambda) E^-_{t-1})$$
3. It outputs 9 continuous EWMA features (`*_ewma_pos`, `*_ewma_neg`, `*_monitoring_score`) plus an independent `ewma_any_alert` flag when `score > h`.

### Stage 3B: Hierarchical 25-Class XGBoost (`xgboost_hybrid.py`)
1. `HybridXGBoostDetector` feeds all 50 features (including the 9 EWMA features) into a 25-class `XGBClassifier` (`multi:softprob`, temperature-calibrated on `val`).
2. **Consistent Hierarchical Selection:**
   * **Tier 1 (5 groups):** Sums the calibrated probabilities of all subclasses belonging to each Tier-1 group (`NORMAL`, `GENUINE_GRID_EVENT`, `EQUIPMENT_FAULT`, `FALSIFICATION_ATTACK`, `DATA_QUALITY_ISSUE`) and picks the highest-probability Tier-1 group.
   * **Tier 2 (25 classes):** Picks the highest-probability specific class **inside** the winning Tier-1 group (`TIER1_TARGET_MAP`), guaranteeing Tier-1 and Tier-2 never contradict each other.
3. **v5 Benchmark (`models/hybrid_xgb_ewma_v5/`):** Achieves **0.9784 Tier-2 macro-F1** on whole-segment `test_spatial`, **0.38% `NORMAL` FAR**, and **97.9% validation F1** on latched cover-tamper classes.

---

## Step 4: White-Box Escalation & Exact Explainability (`src/models/`)

1. **Multi-Signal Triggering (`whitebox_escalation_core.py`):** Rows are grouped per meter into 5-minute cooldown episodes (invalidated on `auto_diagnostic`, `breaker_state`, `ewma_any_alert`, or class changes) and escalated only if:
   * Confidence is below `val`-calibrated `tau_tier1` or `tau_25`, OR
   * `B_ewma` disagrees with `ewma_any_alert` or hardware/diagnostic flags, OR
   * The predicted class is a targeted failure-prone class (`meter_drift`, `constant_bias`, `energy_power_mismatch`, `tamper_top_cover`, `tamper_terminal_cover`).
2. **White-Box Decision (`whitebox_escalators.py`):** The deployed `option_2_decision_tree` (`ShallowDecisionTreeEscalator`, `max_depth=5`) evaluates 15-minute causal summary features (`WINDOW_FEATURE_NAMES`), logs the exact `feature <= threshold` split path, verifies leaf purity, and computes the tightest split counterfactual.
3. **Exact Explainability (`explainability.py`):** Runs *after* the escalator, only on escalated episode anchors, and explains the escalator's **final** label (if the escalator overruled `B_ewma`, the original `B_ewma` label becomes the contrastive runner-up). Results are attached to the escalator's `WhiteBoxDecision`.
   * **`ExactTreeSHAPExplainer`:** Runs batch-vectorized native XGBoost `pred_contribs=True` on episode anchors, verifies Shapley local accuracy (`|sum(phi) + bias - margin| < 1e-3`), groups attributions into 6 MS212 physical domains, and computes contrastive drivers (`Why class A instead of normal?`).
   * **`DecisionTreePathExplainer`:** Decomposes `leaf_prob - root_prior` across every tree split so step contributions sum exactly to the leaf probability.

---

## Step 5: On-Demand Technician Reports (`technician_report.py`, `escalation_service.py`)

To save compute and tokens, the system uses a **two-tier report design**:
1. **Always-On (`0` LLM tokens):** `EpisodeSummary` JSON per episode.
2. **On-Click (`GET /api/report`):** When an operator clicks **Field report (EN / FR / AR)**, `EscalationService` builds a deterministic **6-section Technician Report**:
   1. Verdict, severity, and urgency
   2. Plain-language readings, evidence for/against, TreeSHAP + Decision Tree path shifts, and data-consistency checks
   3. `ThresholdProvenance` (MS212 spec limits or `val`-calibrated formulas)
   4. 15-minute causal timeline & sparklines
   5. Counterfactual margin ("what would change the verdict")
   6. MS212 field inspection checklist + `SimilarCaseIndex` nearest past cases

---

## Step 6: On-Click Root-Cause Investigation (`src/rootcause/`)

When an operator clicks **Generate root cause** (`GET /api/root_cause`) on an episode in one of the 6 supported families (`F1`–`F6`):
1. `RootCauseBackend` creates a `CaseContext` and checks the per-episode disk cache (`data/v5/llm_cache/`).
2. If `GROQ_API_KEY` is configured (auto-loaded from `.env`), `GroqClient` (`openai/gpt-oss-120b`) runs a time-bounded tool-calling loop using read-only `InvestigationTools` over `V5Store` (inspecting neighbors on the same cable/feeder, feeder head, substation, DCU logs, assets, maintenance, and weather).
3. `check_verdict()` validates that the JSON matches candidate IDs and **every cited number appeared in a tool output** (1 retry allowed).
4. On missing key, rate limit, timeout, or validation failure, the pipeline falls back seamlessly to `rule_baseline.py` (**66.5% top-1 / 87.0% top-2**), which is never cached as an LLM result.

---

## Step 7: Geo Bundle, Live Replay & Unified Web Console (`src/geo/`, `src/monitor/`, `frontend/`, `web/`)

1. **Sfax 3D Geo Build (`src/geo/build.py`):** Combines real OpenStreetMap Sfax buildings/roads/quarters with derived topological meter/feeder/substation geometry and scores the operational day (`2026-11-26`, 288,000 rows, 1,071 episodes) into `data/geo/`.
2. **Live Operational-Day Replay (`src/monitor/replay.py`):** `DayReplay` loads the operational day into server memory on first request and advances a `ReplayClock` (starting at `06:00 UTC`, `speed=30.0` → 1 simulated minute every 2 real seconds), serving live KPIs, feeder snapshots, confirmed alerts, XAI summaries, and CSV exports.
3. **Unified Web Server & UI (`src/geo/serve.py`, `frontend/`, `web/`):**
   * `python -m src.geo.serve` starts a `ThreadingHTTPServer` on port `8777`, redirecting `/` → `/frontend/`.
   * `frontend/` polls `/api/dashboard`, `/api/monitoring/live`, `/api/alerts`, `/api/xai`, `/api/reports`, and `/api/root_cause`, and embeds the **3D Grid Map** (`web/`) as a lazy-loaded page inside the sidebar navigation.
