# EnergyMind Tunisia — Project Status

**IEEE TSYP 14 · PES Challenge** · Status as of 2026-12-05 · branch `main` (`cae9dc6`)

## Summary

EnergyMind detects and classifies anomalies in Sagemcom **MS212** smart-meter telemetry on a simulated STEG low-voltage network. It has five parts:

1. **Generator** (`src/data_gen/`): a seeded, physics-based generator of synthetic meter data.
2. **Data layer** (`src/data/`): data contracts, validation, SQLite storage and leak-free splits.
3. **Detector** (`src/models/`): a 25-class XGBoost classifier with a causal EWMA residual monitor.
4. **Explainability layer** (`src/models/`): exact TreeSHAP attributions, white-box escalators and a 6-section technician report.
5. **Operations console** (`src/geo/`, `web/`): a 3D map of Sfax that replays one operational day of detector output.

The current detector (`models/hybrid_xgb_ewma_v4/`) is scored on 36 meters it never saw in training. On those meters:

| Metric | Value |
|---|---|
| Tier-1 (5 groups) accuracy | **99.16%** |
| Tier-2 (25 classes) accuracy | **99.02%** |
| Tier-2 macro-F1 | 97.56% |
| False-alarm rate on normal rows | 0.24% |
| Classes with F1 ≥ 99% | **21 of 25** |
| Episode recall (an episode counts as detected when 2 of 5 consecutive rows are correct) | 99.5% macro |

Four classes are below 99% F1. Section 5 explains why, and why the current dataset puts a hard limit on them.

All 250 tests pass (`python -m pytest`, 2 min 33 s).

---

## 1. Latest updates

| Date / commit | Update |
|---|---|
| `feat/v5-root-cause` | **v5 dataset with hidden root causes**: 28 causes in 6 families drive the simulation on 2 substations × 6 feeders, with segments, DCUs, assets, customers, maintenance, DCU logs and weather. About 15 % of events are traps. The answer key is never read by the tools. |
| `feat/v5-root-cause` | **Root-cause investigator**: a rule baseline and a Groq tool-using LLM that runs only on a click. It checks that every number it cites appears in a tool output, falls back to the rule baseline, and adds a "Likely root cause" section to the EN/FR/AR report and a console button. |
| `feat/v5-root-cause` | **Cover-tamper flags latch** for the whole episode in v5: cover-tamper F1 rose from 0.87–0.90 to 0.979. |
| `c6bed46` | **v4 dataset**: 4,032,000 rows (8× v3), 200 meters, 12 feeders, 14 days, about 15,500 anomaly episodes, all 25 classes. |
| `c6bed46` | **Generator determinism fixed.** 30 `np.random.*` calls used the unseeded global state. All now use a seeded `Generator`, so seed 42 reproduces the dataset byte for byte. |
| `c6bed46` | **Detector retrained on v4** (`models/hybrid_xgb_ewma_v4/`). Tier-2 macro-F1 on unseen meters rose from 0.9579 to **0.9756**. |
| `c6bed46` | **Episode-level evaluation** (`src/models/episode_eval.py`): episode recall, detection delay, and false alerts per meter-day. |
| `c6bed46` | **Geographic operations console**: real Sfax OpenStreetMap buildings and streets, meters placed from the network topology, and a timeline replay of one day. |
| `5d4e9ad`, `cae9dc6` | **Fitted models tracked in git** (`detector_state.joblib`, `deployed_escalator.joblib`), so the models load from a fresh clone. |
| `9a05c6a` | **White-box escalation layer**: 4 transparent escalators benchmarked; `option_2_decision_tree` deployed on the v3 detector. |
| `9a05c6a` | **Explainability layer**: native XGBoost TreeSHAP (exact, sums to the model output), decision-tree path explanations, counterfactual margins, and a technician report. |
| `bb1d1c6` | **graphify knowledge graph** of the code and docs (`graphify-out/`), with the `Agentic Rag/` folder excluded. |

---

## 2. The 25 classes (21 anomalies + 4 normal states)

The results columns are for the v4 detector:

- **Unseen meters:** `test_spatial`, 36 meters never seen in training, all 14 days.
- **Last days:** `test_temporal`, the known meters on days 13–14.

R = recall, P = precision.

| # | Class | Tier-1 group | How the generator injects it | Unseen meters R / P / F1 (%) | Last days R (%) |
|---|---|---|---|---|---|
| 1 | `normal` | NORMAL | Normal import load (Q1) | 99.74 / 99.28 / 99.51 | 99.70 |
| 2 | `normal_export_q2` | NORMAL | Solar export, inductive (Q2) | 99.75 / 92.24 / 95.85 | 99.81 |
| 3 | `normal_export_q3` | NORMAL | Solar export, capacitive (Q3) | 97.94 / 92.89 / 95.35 | 97.66 |
| 4 | `normal_capacitive_q4` | NORMAL | Capacitive import (Q4) | 99.04 / 99.34 / 99.19 | 98.53 |
| 5 | `power_cut` | GENUINE_GRID_EVENT | V = 0, f = 0, breaker open, registers frozen | 100 / 100 / 100 | 100 |
| 6 | `undervoltage` | GENUINE_GRID_EVENT | Voltage 175–204 V on a whole feeder | 100 / 100 / 100 | 100 |
| 7 | `overvoltage` | GENUINE_GRID_EVENT | Voltage 254–268 V on a whole feeder | 100 / 100 / 100 | 100 |
| 8 | `frequency_deviation` | GENUINE_GRID_EVENT | Grid-wide f ± 0.6–2.2 Hz | 99.95 / 100 / 99.98 | absent from days 13–14 |
| 9 | `tamper_magnetic` | FALSIFICATION_ATTACK | Measured power and current cut 65–82%; flag in 65% of rows | 99.95 / 99.43 / 99.69 | 99.05 |
| 10 | `tamper_phase_neutral_swap` | FALSIFICATION_ATTACK | Neutral current collapses to 0.01–0.15 A | 99.88 / 99.32 / 99.60 | 99.94 |
| 11 | `tamper_io_swap` | FALSIFICATION_ATTACK | Import energy goes into the export register | 99.92 / 100 / 99.96 | 99.92 |
| 12 | `tamper_top_cover` | FALSIFICATION_ATTACK | **Flag only** (80% of rows); no electrical effect | 76.72 / 94.13 / 84.54 | 71.12 |
| 13 | `tamper_terminal_cover` | FALSIFICATION_ATTACK | **Flag only** (85% of rows); no electrical effect | 85.39 / 96.46 / 90.59 | 83.89 |
| 14 | `tamper_multiple` | FALSIFICATION_ATTACK | Magnetic suppression + neutral shunt + cover flags | 99.96 / 99.97 / 99.96 | 99.93 |
| 15 | `neutral_disturbance` | FALSIFICATION_ATTACK | Neutral current swings 0.01–1.2 A | 99.15 / 99.80 / 99.48 | 98.51 |
| 16 | `neutral_current_imbalance` | EQUIPMENT_FAULT | Neutral current 2.5–4.5× phase current | 99.94 / 99.99 / 99.96 | 99.96 |
| 17 | `overcurrent` | EQUIPMENT_FAULT | Phase current 72–85 A on an 80 A meter | 100 / 99.94 / 99.97 | 100 |
| 18 | `poor_power_factor` | EQUIPMENT_FAULT | Power factor collapses to 0.45–0.60 | 100 / 100 / 100 | 100 |
| 19 | `device_fault` | EQUIPMENT_FAULT | All channels zero, diagnostic = ERROR | 100 / 100 / 100 | 100 |
| 20 | `missing_data` | DATA_QUALITY_ISSUE | Voltage, frequency and neutral current are NaN | 100 / 100 / 100 | 100 |
| 21 | `dropout` | DATA_QUALITY_ISSUE | V = 0 and I = 0 with the breaker still closed | 100 / 100 / 100 | 100 |
| 22 | `random_corruption` | DATA_QUALITY_ISSUE | Voltage bit-flip to 750–999 V | 100 / 100 / 100 | 100 |
| 23 | `meter_drift` | DATA_QUALITY_ISSUE | Measured power ramps up 5–25% over the first 30 minutes | 80.70 / 87.87 / 84.13 | 62.78 |
| 24 | `constant_bias` | DATA_QUALITY_ISSUE | Measured power scaled ×0.70 / 0.80 / 1.25 / 1.35 | 90.06 / 93.82 / 91.90 | 92.01 |
| 25 | `energy_power_mismatch` | DATA_QUALITY_ISSUE | Energy register gains only 50% of the delivered energy | 99.07 / 99.65 / 99.36 | 97.75 |

**Per-group summary (unseen meters):**

| Group | Result |
|---|---|
| GENUINE_GRID_EVENT | 100% on all 4 classes |
| EQUIPMENT_FAULT | ≥ 99.94% on all 4 classes |
| FALSIFICATION_ATTACK | ≥ 99.15% on 5 of 7 classes; the two cover tampers are the exception |
| DATA_QUALITY_ISSUE | 100% on 3 classes, 99.07% on `energy_power_mismatch`; drift and bias are the exception |

---

## 3. Results

### 3.1 Detector versions, row level, unseen meters (`test_spatial`)

| Model | Dataset | Tier-1 acc | Tier-1 macro-F1 | Tier-2 macro-F1 | Normal false-alarm rate | `meter_drift` recall |
|---|---|---|---|---|---|---|
| XGBoost + CUSUM | v3 | 0.9843 | 0.9718 | 0.9550 | 0.38% | 44.6% |
| XGBoost + Kalman + EWMA | v3 | 0.9846 | 0.9715 | 0.9541 | 0.21% | 43.6% |
| XGBoost + EWMA (B_ewma) | v3 | 0.9852 | 0.9737 | 0.9575 | 0.32% | 53.4% |
| **XGBoost + EWMA v4** | **v4** | **0.9916** | **0.9867** | **0.9756** | **0.24%** | **80.7%** |

The v4 model's calibration error on unseen meters is 0.0034, so its confidences can be read as probabilities. Inference on 725,760 rows takes 7.1 s.

### 3.2 Episode level, v4, unseen meters

This is how an operator experiences the detector: an alert fires when 2 of 5 consecutive rows agree.

| Class | Episodes detected | Episode recall | Median delay | 95th-percentile delay |
|---|---|---|---|---|
| `energy_power_mismatch` | 164 / 164 | 100% | 2 min | 2 min |
| `constant_bias` | 132 / 139 | 95.0% | 2 min | 3 min |
| `meter_drift` | 86 / 139 | 61.9% | 19 min | 32 min |

The monitor raises **0.129 false alerts per meter per day**.

On the console's operational day (2026-11-26), **1,113 of 1,132** ground-truth episodes were detected (98.3%).

**Where part of the v4 gain comes from:** v4 has more long episodes (`long_episode_fraction = 0.25`), which makes drift easier to catch.

- Rescoring v4 on v3's mix of episode lengths puts about **60%** of the `meter_drift` gain on the easier episodes and **40%** on the model itself.
- v4 still detects drift sooner than v3 at every point after an episode starts.

### 3.4 v5: detector and root-cause baseline

The v5 detector (`models/hybrid_xgb_ewma_v5/`) uses the v4 recipe on v5 data. Its spatial test holds out whole cable segments (44 meters), not single meters.

| Split | Model | Tier-1 macro-F1 | Tier-2 macro-F1 | Normal false-alarm rate |
|---|---|---|---|---|
| `test_temporal` | v4 on v4 | 0.9836 | 0.9670 | 0.24% |
| `test_temporal` | **v5 on v5** | **0.9866** | **0.9784** | 0.27% |
| `test_spatial` | v4 on v4 | 0.9867 | 0.9756 | 0.24% |
| `test_spatial` | **v5 on v5** | 0.9844 | **0.9784** | 0.38% |

| Class (val F1) | v4 | v5 (latched flags) |
|---|---|---|
| `tamper_top_cover` | 87.4% | **97.9%** |
| `tamper_terminal_cover` | 89.5% | **97.9%** |

**Rule-baseline root-cause accuracy** on the fixed eval set: 200 cause events from the test splits, 30 of them traps, each investigated at one representative meter (`data/v5/root_cause_eval_set.json`, `reports/root_cause_eval_v5.html`):

| Metric | Value |
|---|---|
| Top-1, true cause named | **66.5%** |
| Top-2, true cause is the answer or the runner-up | 87.0% |
| Chance (1 of k+1 candidates) | 17.9% |
| Majority cause per family | 29.5% |
| Traps (30) top-1 | 63.3% |
| "Family looks wrong" raised when the family was right | 0.5% |

| Family | n | Top-1 | Chance |
|---|---|---|---|
| F1 device fault | 52 | 61.5% | 16.7% |
| F2 drift / bias | 48 | 60.4% | 16.7% |
| F3 over/undervoltage | 13 | 84.6% | 16.7% |
| F4 power cut | 15 | 100% | 16.7% |
| F5 dropout / missing data | 31 | 80.6% | 20.0% |
| F6 magnetic tamper | 41 | 51.2% | 20.0% |

**The classifier never got the family wrong in the eval set.** The detector labelled all 4 eligible cross-family traps (a power cut whose comms also drop) as `power_cut`, which is correct. So the "classifier family wrong" group is empty, and mismatch detection is not measured by the eval.

As a labelled **counterfactual** (not the eval metric), the rule baseline was told `dropout` on all 12 cross-family events:
- It answered "family looks wrong" on 12 of 12, with F4 suggested each time.
- On 40 genuine F5 events it raised no false alarm.

Of the 731 eligible events, 102 got a detector prediction outside the six families (for example `normal`). Those cannot be investigated and are counted separately.

**LLM showcase:** `python -m src.rootcause.showcase` records 6 real Groq investigations next to the rule baseline. It needs `GROQ_API_KEY` in the environment and has not been run yet. It is a demonstration only; six runs support no accuracy claim.

### 3.3 White-box escalation (v3 detector, unseen meters)

| Option | Tier-2 macro-F1 | Targeted-class F1 | Normal false-alarm rate | Escalated rows | Overridden rows |
|---|---|---|---|---|---|
| Base detector alone | 0.9575 | 0.8150 | 0.32% | — | — |
| option_1 physics rules | 0.9578 | 0.8191 | 0.53% | 6.2% | 0.32% |
| **option_2 decision tree (deployed)** | 0.9553 | 0.8087 | 0.33% | 6.2% | 0.40% |
| option_3 risk scorecard | 0.9521 | 0.7927 | 0.34% | 6.2% | 0.51% |
| option_4 case matcher | 0.9514 | 0.7894 | 0.32% | 6.2% | 0.38% |

The escalators make every decision traceable, but **none of them improves accuracy meaningfully**. The deployed tree is slightly below the base detector. The layer has not yet been rebuilt for the v4 detector.

---

## 4. Explainability: what "no black box" means here

| Layer | How it explains a decision | Exact? |
|---|---|---|
| XGBoost 25-class model | Native TreeSHAP (`pred_contribs=True`): per-feature contributions that sum to the model's output for that row | **Exact.** The sum is tested in `tests/models/test_explainability.py`. |
| Hierarchy | Tier-1 group = the group with the highest summed class probability; Tier-2 class = the best class inside that group | Exact and deterministic |
| EWMA monitor | Closed-form statistic per channel. The threshold `h = L·√(λ/(2−λ))` and its tuning are recorded. | Exact |
| White-box escalators | Rule trace, tree root-to-leaf path, scorecard points, or nearest prototype, plus a counterfactual margin (what would flip the decision) | Exact |
| Thresholds | Each one is stored as a `ThresholdProvenance` record: either an MS212 spec value or a formula calibrated on `val` | Recorded |
| Technician report | 6 sections: verdict, classification trace, threshold provenance, 15-minute timeline, counterfactual margin, field checklist | Built from the above; the checklists are fixed templates |

The XGBoost model is an ensemble of thousands of trees, so no one can read it directly. Every individual decision, however, comes with an **exact** additive attribution, so nothing is hidden.

---

## 5. Why some classes are below 100%

The remaining errors come mostly from **how the dataset is generated**, not from the model:

| Class | Cause | Best possible with the current dataset |
|---|---|---|
| `tamper_top_cover` | The generator only sets `top_cover_opened = 1` in a random 80% of rows. The other 20% are electrically identical to `normal`: same voltage, residuals and diagnostic. Measured on v3: 0.0% recall on rows without the flag, 89% with it. | ≈ 80% per row (model: 76.7%) |
| `tamper_terminal_cover` | Same mechanism, with the flag in 85% of rows | ≈ 85% per row (model: 85.4%) |
| `meter_drift` | The drift starts at +0% and grows over 30 minutes, so the first minutes look exactly like normal. | Below 100% per row; reached by episode confirmation after a delay |
| `constant_bias` | ×0.80 and ×1.25 scaling sits inside normal household load variation for short episodes. | Below 100% per row |
| `normal_export_q2/q3` | The detector confuses the two solar-export normals with each other. Both are NORMAL, so Tier-1 is unaffected. | — |

**How to get closer to 100%:**

1. **Score cover tampering per episode, not per row.** The meter latches cover-open alarms, so confirming over 2 of 5 rows already recovers most of these episodes.
2. **Make the generator realistic for cover tampering.** On a real MS212 the cover flag latches, so `top_cover_opened` should stay at 1 for the whole episode instead of 80% of rows. That change removes the ceiling.
3. **Add a drift onset delay to reporting.** Count `meter_drift` as detected once confirmed within N minutes, and report that delay alongside recall.

Changing the generator (step 2) changes the test, so report it openly as a new data version rather than as a model improvement.

---

## 6. Next objectives

| Priority | Objective |
|---|---|
| 1 | ~~Make cover-tamper flags latch (v5)~~ done: 97.9% F1. Next: run the 6-episode Groq showcase and compare it with the rule baseline. |
| 2 | Report per-episode results for all 25 classes, not only drift, bias and mismatch. |
| 3 | Rebuild the white-box escalation layer on the v4 detector. Deploy an escalator only if it beats the base detector on `val`, and enforce the ≤ 0.5% false-alarm budget in code. |
| 4 | Improve `meter_drift`: longer-window trend features and a CUSUM drift channel next to EWMA. Measure detection delay. |
| 5 | Connect the operations console to `EscalationService`: a "Generate report" button for the technician report, and a human approve/dismiss action (the challenge's human-AI governance goal). |
| 6 | Measure end-to-end latency per meter-minute (a challenge evaluation metric). |
| 7 | Decide on `Agentic Rag/`: build the knowledge retriever (MS212 manuals, field procedures) or drop it from the pitch. |
| 8 | Bring the docs in line with the data: class counts (25), the MS212 current rating (5(80)A), and the voltage statistics. Mark the CUSUM-era report and HTML as historical. |

---

## 7. Tools, models and libraries

### Models and algorithms

| Name | Role |
|---|---|
| **XGBoost 3.2** (`XGBClassifier`, `multi:softprob`, `hist`) | The main 25-class classifier: up to 300 boosting rounds (early stopping kept 207, so 207 × 25 trees), depth 6, learning rate 0.08, tempered class weights, temperature calibration (T = 0.735) |
| **Causal EWMA monitor** (`src/models/ewma_monitor.py`) | Two-sided per-meter EWMA on physics residuals; catches slow drift and bias. Its values are fed to XGBoost as features. |
| **Causal CUSUM** (`src/models/cusum.py`) | Earlier cumulative-sum monitor (v3 baseline), replaced by EWMA |
| **Kalman filter + EWMA** (`src/models/kalman_filter.py`, `kalman_ewma.py`) | Experimental variant; lower false-alarm rate but weaker on drift |
| **scikit-learn decision tree / logistic regression** | White-box escalators: shallow tree (deployed), L1 scorecard |
| **TreeSHAP** (XGBoost native) | Exact per-feature attributions for every prediction |
| **LightGBM** | Used only by the legacy `prepare_features_and_train_v2.py` |

### Python libraries

| Library | Use |
|---|---|
| **pandas 3.0 / NumPy 2.4** | Data processing, feature engineering, the generator |
| **PyArrow 26** | Parquet storage of the feature matrices |
| **scikit-learn 1.7** | Metrics, label encoding, sample weights, white-box models |
| **Pydantic 2.14** | Data contracts for the 7 data domains (`src/data/models.py`) |
| **PyYAML** | Schema files (`schemas/*.schema.yaml`) |
| **SQLite** (`sqlite3`, WAL mode) | Relational store `energymind.db` with incident audit log |
| **joblib** | Saving and loading fitted detector and escalator state |
| **Matplotlib 3.10** | Evaluation charts (`reports/evaluation_charts/`) |
| **pytest** | 127 tests (data, models, explainability, geo) |

### Applications and services

| Name | Use |
|---|---|
| **MapLibre GL JS 5.6.1** (vendored, no build step) | 3D operations console in `web/` |
| **OpenStreetMap, Nominatim, Overpass API** | Real Sfax buildings, streets and quarter names (ODbL) |
| **Git + Git LFS / GitHub** | Version control; the 107 MB v3 CSV is in LFS |
| **graphify** | Knowledge graph of the code and docs (`graphify-out/graph.html`) |
| **Claude Code** | Development assistant |
| **LangChain, LangGraph, Groq, FAISS, Chroma** | Planned `Agentic Rag/` prototype; not yet integrated |

### Data

| Dataset | Description |
|---|---|
| **v3**, `data/realistic/` | 504,000 rows, 50 meters, 7 days; CSV, 7 structured tables, Parquet splits |
| **v4**, `data/v4/` | 4,032,000 rows, 200 meters, 14 days. The Parquet files are gitignored and regenerate from `data/v4/neighborhood_dataset_v4_meta.json`. |

All telemetry is **synthetic**, generated from MS212 specifications and EN 50160 limits. There is no real STEG meter data in the repository. Only the console's map geometry (buildings, streets) is real, from OpenStreetMap.
