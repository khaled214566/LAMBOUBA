# Hybrid XGBoost + Causal CUSUM Fault & Drift Detection System

*   **Author:** khaled214566
*   **Status:** Approved
*   **Date:** 2026-12-01

--------------------------------------------------------------------------------

## Overview

EnergyMind Tunisia monitors 50 Sagemcom MS212 single-phase smart meters across 3 low-voltage feeders on the STEG (Société Tunisienne de l'Électricité et du Gaz) distribution network. The data layer ([`src/data/loader.py`](../src/data/loader.py), [`src/data/config.py`](../src/data/config.py)) provides four leak-free spatio-temporal Parquet splits (`train`, `val`, `test_temporal`, `test_spatial`) in `data/realistic/processed/` covering electrical telemetry, physics residuals, 15-minute rolling statistics, tamper flags, and dual classification targets (`label_tier1` with 5 macro classes and `label_25` with 25 granular classes).

This design defines the **Hybrid XGBoost + Causal CUSUM (Cumulative Sum)** detection pipeline. A single data read loads each partition once, computes causal (past-only) CUSUM statistics per meter over stationary residuals, and feeds those cumulative drift/bias signals—alongside the instantaneous electrical and event features—into an XGBoost classifier while also exposing direct CUSUM drift alerts.

*(Note: Cahier de Charge explainability, auditable decision logging, and human-AI escalation thresholds are intentionally deferred to a follow-on phase after the XGBoost + CUSUM models are trained and evaluated.)*

## The Problem

Smart-grid faults operate on two incompatible timescales that no single stateless model handles well on its own:

1. **Instantaneous and structural faults** (`tamper_magnetic`, `tamper_io_swap`, `undervoltage`, `overcurrent`, `power_cut`) produce sharp, single-minute signatures across voltage, neutral current, and digital tamper registers.
2. **Slow, small-magnitude drifts and biases** (`meter_drift`, `constant_bias`, `energy_power_mismatch`) shift measurements by small amounts (`<5%`) relative to normal household load swings. In `train.parquet`, single-row distributions (mean ± std) for `constant_bias` (`voltage_V`: `220.24 ± 5.84 V`, `residual_power_kW`: `-0.040 ± 0.033 kW`) and `meter_drift` (`voltage_V`: `220.76 ± 5.53 V`, `residual_power_kW`: `-0.032 ± 0.027 kW`) overlap heavily with `normal` (`voltage_V`: `221.19 ± 5.61 V`, `residual_power_kW`: `-0.038 ± 0.029 kW`).

A stateless row-by-row tree classifier cannot separate small drifts from normal load noise on a single 1-minute row. Conversely, a standalone CUSUM detector can flag that a shift has accumulated, but cannot disambiguate *which* fault caused it (`meter_drift` vs. `constant_bias` vs. `tamper_magnetic`) and triggers false alarms if run on non-stationary raw telemetry or left unbounded across outages.

## Goals

*   **Single-Pass Data Loading:** Read each partition (`train`, `val`, `test_temporal`, `test_spatial`) once via [`NeighborhoodDataLoader.load_processed_split()`](../src/data/loader.py) and compute causal CUSUM features in memory with zero duplicate disk reads.
*   **Stationary Residual Monitoring:** Run two-sided, capped CUSUM ($S^+_t, S^-_t \le S_{\max}$) per meter on 3 stationary per-meter residuals (`residual_voltage_V`, `residual_power_kW`, `neutral_imbalance_ratio`), with per-channel `NaN` freeze and `mains_power_cut == 1` reset.
*   **Hybrid Feature Coupling:** Feed continuous causal CUSUM features (`{c}_cusum_pos`, `{c}_cusum_neg`) into XGBoost so the classifier jointly learns instantaneous fault signatures and cumulative drift context, while keeping $(k, h)$ threshold tuning decoupled for the standalone `cusum_any_alert` output.
*   **Consistent Dual-Tier Classification & Imbalance Handling:** Train a single 25-class XGBoost model (`label_25`, reconciled dynamically against active training classes) with tempered sample weights, and derive `pred_label_tier1` from summed subclass probabilities (`TIER1_TARGET_MAP`) with `pred_label_25` selected inside the winning tier.
*   **Leak-Free Spatio-Temporal Evaluation:** Fit all baseline normalization, categorical encodings, and CUSUM parameters strictly on `train` (40 meters, Days 1–5), tune hyperparameters on `val` (Day 6), and evaluate both future-time generalization (`test_temporal`, Day 7) and unseen-meter generalization (`test_spatial`, 10 held-out meters).

## Non-Goals

*   **No Synthetic Data or Dataset Modification:** Do not alter `neighborhood_dataset.csv`, the 7 structured CSVs, or the 4 Parquet split boundaries.
*   **No Explainability / Escalation / Audit Logging in This Phase:** SHAP attributions, plain-language reason strings, and `EnergyMindDatabase.log_incident_verdict()` integration are deferred until after XGBoost + CUSUM training and benchmarking are complete.
*   **No Unsupervised Zero-Day Model in This Phase:** Out-of-distribution anomaly detection (e.g., Isolation Forest or Autoencoders for unseen fault classes) is deferred to a separate design.
*   **No Production Streaming Broker or UI:** Real-time Kafka/FastAPI serving and operator dashboards are out of scope.
*   **No Deep Sequence Networks:** LSTM/Transformer models are excluded in favor of causal CUSUM + XGBoost.

## Critical User Journeys (CUJs)

### CUJ 1: Offline Training & Spatio-Temporal Evaluation

*   **Given**: `train.parquet`, `val.parquet`, `test_temporal.parquet`, and `test_spatial.parquet` exist in `data/realistic/processed/`, and `xgboost` is installed in the Python environment.
*   **When**: An engineer runs `python -m src.models.train_hybrid`.
*   **Then**: The pipeline loads each split once, fits `HybridXGBoostDetector` (which owns `CausalCUSUM`) strictly on `train`, tunes CUSUM $(k, h)$ and sample-weight dampening on `val`, evaluates Macro-F1 / per-class recall / false-alarm rate (FAR) on `val`, `test_temporal`, and `test_spatial`, and saves the trained bundle and JSON evaluation report to `models/hybrid_xgb_cusum/`.

### CUJ 2: Detecting Slow Drift vs. Instantaneous Tamper on an Unseen Meter

*   **Given**: A trained `HybridXGBoostDetector` bundle and telemetry from a held-out meter in `test_spatial` experiencing either a slow `meter_drift` or a sudden `tamper_magnetic` event.
*   **When**: The inference pipeline scores the meter's 1-minute time series sequentially.
*   **Then**: For `tamper_magnetic`, XGBoost flags `FALSIFICATION_ATTACK` / `tamper_magnetic` immediately from instantaneous current/event features; for `meter_drift`, `CausalCUSUM` accumulates the small residual offset over time, crosses threshold $h$, and enables XGBoost (plus `cusum_any_alert == 1`) to classify `DATA_QUALITY_ISSUE` / `meter_drift`.

## Technical Plan (Architecture)

### 1. End-to-End Data Flow (Single-Pass Read)

Each partition (`train`, `val`, `test_temporal`, `test_spatial`) is loaded **once** from `data/realistic/processed/*.parquet` via `NeighborhoodDataLoader.load_processed_split()`. No secondary CSV or database reads are required.

```text
+-----------------------------------------------------------------------------+
| 1. Single-Pass Load (NeighborhoodDataLoader.load_processed_split)           |
|    Reads train / val / test_temporal / test_spatial Parquet ONCE            |
+-----------------------------------------------------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 2. Sort by (meter_id, event_timestamp) & Fit Baseline Stats on TRAIN ONLY   |
|    Compute robust z-scores on 3 stationary per-meter residuals:             |
|      - residual_voltage_V                                                   |
|      - residual_power_kW                                                    |
|      - neutral_imbalance_ratio                                              |
+-----------------------------------------------------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 3. Causal Per-Meter Two-Sided Capped CUSUM (Strict t <= current, S_0 = 0)   |
|    S+_t = min(S_max, max(0, S+_{t-1} + z_t - k))                            |
|    S-_t = min(S_max, max(0, S-_{t-1} - z_t - k))                            |
|    Freeze channel c if z_{t,c} is NaN; Reset to 0 if mains_power_cut == 1   |
|    Features -> XGBoost: {c}_cusum_pos, {c}_cusum_neg (6 continuous cols)    |
|    Standalone Alert:    cusum_any_alert (1 if any channel > h)              |
+-----------------------------------------------------------------------------+
                                      |
            +-------------------------+-------------------------+
            | (6 continuous CUSUM features)                     | (Standalone)
            v                                                   v
+-----------------------------------------+     +-----------------------------+
| 4. XGBoost Multi-Class Classifier       |     | 5. Standalone CUSUM Alert   |
|    - Parquet features (excl. IDs/labels)|     |    - cusum_any_alert (0/1)  |
|    - + is_missing_telemetry             |     +-----------------------------+
|    - + 6 continuous CUSUM features      |                   |
|    - tree_method="hist"                 |                   |
|    - enable_categorical=True            |                   |
|    - Balanced tempered sample weights   |                   |
|    - 25-class softprob -> Tier-1 sum    |                   |
+-----------------------------------------+                   |
            |                                                 |
            +-------------------------+-----------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 6. Unified Prediction & Evaluation Report                                   |
|    pred_label_tier1, pred_label_25, tier1_probs, confidence, cusum_any_alert|
|    Metrics: Tier-1 Macro-F1, Tier-2 Macro-F1, Per-Class Recall, NORMAL FAR  |
+-----------------------------------------------------------------------------+
```

### 2. Causal Multi-Channel CUSUM Component (`CausalCUSUM`)

To avoid false alarms from diurnal load swings and cross-meter grouping collapse on `test_spatial`, CUSUM operates exclusively on **3 stationary per-meter residuals**:

1. **Monitored Channels ($c \in \{\text{residual\_voltage\_V}, \text{residual\_power\_kW}, \text{neutral\_imbalance\_ratio}\}$):**
   - `residual_voltage_V`: Terminal voltage minus expected radial cable drop.
   - `residual_power_kW`: Derived active load minus apparent $V \cdot I$ balance.
   - `neutral_imbalance_ratio`: Neutral-to-phase current ratio (sensitive to slow neutral bypass/drift).
   - *(Note: `peer_voltage_dev` is excluded because 10 held-out meters across 9 feeder-phase groups in `test_spatial` collapse to 1-meter groups.)*
2. **Baseline Fitting (Train-Only):**
   - Compute median $m_c$ and scaled Median Absolute Deviation $\sigma_c = 1.4826 \cdot \text{median}(|x - m_c|)$ for each channel $c$ using **only `label_tier1 == "NORMAL"` rows in `train.parquet`**. (If `val` `NORMAL` false-alarm rate is too high due to household offsets, baselines can be segmented by `household_type`.)
   - Standardize each observation as $z_{i,t,c} = (x_{i,t,c} - m_c) / \max(\sigma_c, 10^{-6})$.
3. **Causal State Update (Per Meter, Sorted by Time, Independent per Split):**
   - Each split starts at $S^+_0 = S^-_0 = 0$ and caps accumulators at $S_{\max}$ (e.g., $50.0\sigma$) to prevent multi-hour post-fault latching.
   - **Per-channel `NaN` freeze:** If $z_{i,t,c}$ is `NaN`, freeze only channel $c$'s state ($S^+_{t,c} = S^+_{t-1,c}, S^-_{t,c} = S^-_{t-1,c}$) so partial dropouts do not poison other channels.
   - **Outage reset:** When telemetry flag `mains_power_cut == 1`, reset all channels ($S^+_{t,c} = S^-_{t,c} = 0$).
   - Otherwise:
     $$S^+_{t,c} = \min\big(S_{\max},\; \max(0,\; S^+_{t-1,c} + z_{i,t,c} - k)\big), \qquad S^-_{t,c} = \min\big(S_{\max},\; \max(0,\; S^-_{t-1,c} - z_{i,t,c} - k)\big)$$
4. **Generated Outputs:**
   - **Model Features (6 continuous columns):** `{c}_cusum_pos` and `{c}_cusum_neg` for each of the 3 channels (using fixed $k = 0.5$ so XGBoost learns optimal split thresholds without coupling to $h$).
   - **Standalone Alert:** `cusum_any_alert` ($1$ if $\max_c(S^+_{t,c}, S^-_{t,c}) > h$), with $(k, h)$ tuned on `val` for drift/bias recall vs. `NORMAL` FAR.

### 3. XGBoost Multi-Class Classifier (`HybridXGBoostDetector`)

`HybridXGBoostDetector` **owns** a `CausalCUSUM` instance internally so `fit()`, `predict()`, `save()`, and `load()` share one clean boundary.

*   **Dependency:** Add `xgboost` (`pip install xgboost`) to the Python environment.
*   **Feature Set:**
    *   All non-key, non-target columns loaded dynamically from `train.parquet` (excluding `record_id`, `meter_id`, `event_timestamp`, `label_25`, `label_tier1`), plus `is_missing_telemetry` (`voltage_V.isna().astype(int)`), plus the 6 continuous `{c}_cusum_pos`/`{c}_cusum_neg` features.
    *   String categoricals (`feeder_id`, `phase`, `household_type`, `breaker_state`, `auto_diagnostic`) are cast to `pandas.Categorical` using categories learned strictly from `train`, enabling `enable_categorical=True` with `tree_method="hist"`.
*   **Class Imbalance Mitigation:**
    *   Compute balanced weights $w_i$ on `train` via `compute_sample_weight("balanced", y_train)` and apply power dampening $w_i^\alpha$ with $\alpha \in (0, 1]$ tuned on `val`.
*   **Single-Model Hierarchical Prediction:**
    *   Train `XGBClassifier(objective="multi:softprob", num_class=n_classes, tree_method="hist", enable_categorical=True)` on `label_25` (dynamically reconciled from `train`, 25 classes), using `val` for early stopping (`early_stopping_rounds=50`).
    *   Derive `tier1_probs` by summing the predicted probabilities of subclasses belonging to each macro tier in `TIER1_TARGET_MAP` (reconciled in [`src/data/config.py`](../src/data/config.py)). Set `pred_label_tier1 = argmax(tier1_probs)` and `pred_label_25` as the highest-probability subclass **within `pred_label_tier1`** so Tier-1 and Tier-2 predictions are guaranteed consistent.

### 4. Evaluation & Leakage Controls

*   **Strict Isolation:** `meter_id` and `record_id` are never passed as features to XGBoost.
*   **Split-Specific Metrics:**
    *   `val` (Day 6, 23/25 classes): Early stopping, weight dampening $\alpha$, and standalone CUSUM $(k, h)$ tuning.
    *   `test_temporal` (Day 7, 23/25 classes): Tier-1 Macro-F1 and present-class Tier-2 Macro-F1 (explicitly reporting `overvoltage` and `power_cut` as absent in Day 7).
    *   `test_spatial` (10 unseen meters, 25/25 classes): Full 25-class Macro-F1, Tier-1 Macro-F1, per-class recall on `meter_drift`, `constant_bias`, `energy_power_mismatch`, `tamper_magnetic`, `overvoltage`, and `power_cut`, plus `NORMAL` false-alarm rate (FAR).

## Non-Functional Requirements

*   **Compute & Memory:** Single-pass training and evaluation on 288k/57.6k/100.8k rows runs on CPU (`tree_method="hist"`) within standard workstation RAM (<4 GB) with no GPU required.
*   **Causality & Reproducibility:** CUSUM state updates at row $t$ depend strictly on rows $\le t$ for the same `meter_id`; random seeds are fixed.

## Alternatives Considered

### Alternative A: Pure Parallel (Independent XGBoost + Independent CUSUM Merged by Rules)

*   **Pros**: Decoupled tuning of XGBoost and CUSUM; either component can be replaced without retraining.
*   **Cons**: XGBoost never sees cumulative drift statistics, so it cannot separate `meter_drift` from `constant_bias` or `energy_power_mismatch` on single-minute rows. Hand-written override rules risk overwriting valid grid events.
*   **Reason for Rejection**: Hybrid coupling feeds causal CUSUM statistics directly into XGBoost so the classifier learns the joint boundary between instantaneous signatures and cumulative drift.

### Alternative B: Multi-Hour Rolling-Window XGBoost Without CUSUM

*   **Pros**: Avoids stateful per-meter reset/freeze logic across `mains_power_cut` and `missing_data` events.
*   **Cons**: Fixed windows trade off step-bias detection speed against slow-drift sensitivity and lack an explicit drift alert threshold.
*   **Reason for Rejection**: Causal CUSUM provides both step-bias accumulation and slow-drift sensitivity with an interpretable drift alert.

### Alternative C: LightGBM as the Primary Classifier

*   **Pros**: Already installed (`lightgbm 4.7.0`) in the environment.
*   **Cons**: Differs from the author's target XGBoost stack.
*   **Reason for Rejection**: XGBoost is selected as the primary classifier for this design, with `xgboost` installed in the environment.

### Alternative D: Separate Tier-1 (5-Class) and Tier-2 (25-Class) Models

*   **Pros**: A dedicated 5-class model can optimize splits directly for Tier-1 macro boundaries.
*   **Cons**: Two independent models double training/maintenance overhead and can emit contradictory predictions.
*   **Reason for Rejection**: A single 25-class `multi:softprob` XGBoost model with summed Tier-1 probabilities and within-tier `argmax` guarantees hierarchical consistency.

## Detailed Implementation Plan

### Target Files to Create/Modify

1.  **`src/data/config.py`** (Modify)
    *   **What & Why**: Add `MODELS_DIR = PROJECT_ROOT / "models"` and ensure `TIER1_TARGET_MAP` matches the 25 active classes (or document `voltage_interruption` as an unused alias) so model outputs and config stay aligned.

2.  **`src/models/__init__.py`** (Create)
    *   **What & Why**: Package initializer exporting `CausalCUSUM`, `HybridXGBoostDetector`, and `evaluate_split`.

3.  **`src/models/cusum.py`** (Create)
    *   **What & Why**: Implements `CausalCUSUM` with `fit(df_train)`, `transform(df)`, and `tune_threshold(df_val)` using the 3 per-meter residual channels, `1.4826 * MAD` scaling on `NORMAL` `train` rows, per-channel `NaN` freeze, `mains_power_cut == 1` reset, and $S_{\max}$ cap.

4.  **`src/models/xgboost_hybrid.py`** (Create)
    *   **What & Why**: Implements `HybridXGBoostDetector` owning `CausalCUSUM`, with `fit(df_train, df_val)`, `predict(df)`, `predict_proba(df)`, `save(dir_path)`, and `load(dir_path)`.

5.  **`src/models/evaluate.py`** (Create)
    *   **What & Why**: Implements `evaluate_split(y_true_25, y_true_tier1, preds_df, split_name)` computing Tier-1 Macro-F1, present-class Tier-2 Macro-F1, per-class recall for drift/bias/tamper/grid events, `NORMAL` FAR, and standalone CUSUM alert recall.

6.  **`src/models/train_hybrid.py`** (Create)
    *   **What & Why**: End-to-end CLI pipeline (`python -m src.models.train_hybrid`) that loads `train`, `val`, `test_temporal`, and `test_spatial` once via `NeighborhoodDataLoader.load_processed_split()`, trains `HybridXGBoostDetector`, evaluates all splits, and saves artifacts to `models/hybrid_xgb_cusum/`.

7.  **`tests/models/test_cusum.py`** (Create)
    *   **What & Why**: Unit tests verifying strict causality, per-channel `NaN` freeze, `mains_power_cut == 1` reset, $S_{\max}$ cap, and step-bias accumulation.

8.  **`tests/models/test_hybrid_pipeline.py`** (Create)
    *   **What & Why**: Integration tests verifying single-pass fit/predict, Tier-1/Tier-2 consistency, exclusion of `meter_id`/`record_id` from features, and save/load roundtrip.

9.  **`docs/hybrid_detection_architecture.md`** (Create)
    *   **What & Why**: Developer guide explaining how to run `train_hybrid.py`, interpret dual XGBoost + CUSUM outputs, and run batch inference.

### Verification Plan

*   **Environment Dependency**: Install `xgboost` (`pip install xgboost`) and verify import.
*   **Unit & Integration Tests**: Run `pytest tests/models/ -v` and `pytest -v`.
*   **End-to-End Training & Evaluation**: Run `python -m src.models.train_hybrid` and verify `models/hybrid_xgb_cusum/eval_report.json` records `val`, `test_temporal`, and `test_spatial` metrics with zero leakage.

--------------------------------------------------------------------------------

*Drafted with EGM*
