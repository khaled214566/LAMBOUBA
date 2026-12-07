# EnergyMind Tunisia — Project Status

**IEEE TSYP 14 · PES Challenge** · Status as of 2026-12-07

Setup and run commands are in [README.md](README.md). This file records results, limits and open work.

## Summary

EnergyMind detects, classifies and investigates anomalies in Sagemcom **MS212** smart-meter telemetry on a simulated STEG low-voltage network:

1. **Generator** (`src/data_gen/v5/`): seeded synthetic data driven by 28 hidden root causes in 6 families, with about 15% decoy traps.
2. **Data layer** (`src/data/`): data contracts, validation, SQLite storage and leak-free splits.
3. **Detector** (`models/hybrid_xgb_ewma_v5/`): XGBoost with a causal per-meter EWMA monitor.
4. **Explainability** (`src/models/`): TreeSHAP attributions, a white-box escalator and technician reports in EN/FR.
5. **Root-cause investigator** (`src/rootcause/`): a deterministic rule baseline and an on-click Groq LLM.
6. **Console** (`src/geo/`, `src/monitor/`, `frontend/`, `web/`): replay of held-out test data with a 3D map of Sfax.

All **283 tests pass** (`python -m pytest -q`, about 2 min 40 s, 2026-12-07).

**All telemetry is synthetic.** Only the map geometry (OpenStreetMap) is real.

---

## 1. Dataset (v5)

4,032,000 rows: 200 meters, 14 days at 1-minute cadence, 2 substations, 12 feeders, 44 cable segments, 5 DCUs, seed 42.

| Split | Rows | Content |
|---|---|---|
| `train` | 2,246,400 | 156 meters |
| `val` | 449,280 | 156 meters |
| `test_temporal` | 449,280 | 156 known meters, later days |
| `test_spatial` | 887,040 | 44 meters never seen, held out as whole cable segments |

---

## 2. Detector results

| Metric | `test_temporal` | `test_spatial` (unseen) |
|---|---|---|
| Tier-1 (5 groups) accuracy | 99.48% | 99.07% |
| Tier-1 macro-F1 | 98.66% | 98.44% |
| Tier-2 accuracy | 99.32% | 98.93% |
| Tier-2 macro-F1 | 97.84% | 97.84% |
| False-alarm rate on normal rows | 0.27% | 0.38% |
| Macro episode recall (2 of 5 rows) | 97.9% | 98.3% |
| False alerts per meter per day | 0.34 | 0.54 |
| Tier-1 calibration error (ECE) | 0.0018 | 0.0015 |

The label map defines 26 names; the data contains 25 (`voltage_interruption` is never generated).

### 2.1 Per class, unseen meters

R = row recall, P = row precision. Episode recall counts an episode as detected when 2 of 5 consecutive rows are correct. Normal states have no episode score.

| Class | R / P / F1 (%) | Episodes detected | Median / p95 delay (min) |
|---|---|---|---|
| `normal` | 99.66 / 99.67 / 99.66 | — | — |
| `normal_export_q2` | 98.28 / 90.46 / 94.21 | — | — |
| `normal_export_q3` | 96.72 / 91.01 / 93.78 | — | — |
| `normal_capacitive_q4` | 98.92 / 99.61 / 99.27 | — | — |
| `power_cut` | 100 / 100 / 100 | 158 / 158 | 1 / 1 |
| `undervoltage` | 100 / 100 / 100 | 94 / 94 | 1 / 1 |
| `overvoltage` | 99.94 / 98.76 / 99.35 | 92 / 92 | 1 / 1 |
| `frequency_deviation` | 100 / 100 / 100 | 88 / 88 | 1 / 1 |
| `tamper_magnetic` | 98.37 / 95.72 / 97.03 | 213 / 216 | 1 / 2 |
| `tamper_phase_neutral_swap` | 99.93 / 99.51 / 99.72 | 205 / 205 | 1 / 1 |
| `tamper_io_swap` | 99.90 / 99.97 / 99.93 | 178 / 178 | 1 / 1 |
| `tamper_top_cover` | 99.94 / 95.96 / 97.91 | 195 / 195 | 1 / 1 |
| `tamper_terminal_cover` | 99.92 / 96.09 / 97.97 | 185 / 186 | 1 / 1 |
| `tamper_multiple` | 100 / 99.99 / 99.99 | 219 / 219 | 1 / 1 |
| `neutral_disturbance` | 99.25 / 99.64 / 99.44 | 197 / 197 | 1 / 1.2 |
| `neutral_current_imbalance` | 99.84 / 99.96 / 99.90 | 227 / 230 | 1 / 1 |
| `overcurrent` | 99.95 / 99.87 / 99.91 | 188 / 188 | 1 / 1 |
| `poor_power_factor` | 100 / 100 / 100 | 215 / 216 | 1 / 1 |
| `device_fault` | 100 / 100 / 100 | 201 / 201 | 1 / 1 |
| `missing_data` | 100 / 100 / 100 | 451 / 458 | 1 / 1 |
| `dropout` | 100 / 100 / 100 | 160 / 160 | 1 / 1 |
| `random_corruption` | 100 / 100 / 100 | 208 / 208 | 1 / 1 |
| `meter_drift` | 78.67 / 89.36 / 83.67 | 172 / 193 | 9 / 20 |
| `constant_bias` | 87.74 / 94.80 / 91.13 | 289 / 327 | 1 / 3 |
| `energy_power_mismatch` | 87.56 / 99.59 / 93.19 | 177 / 191 | 1 / 2 |

### 2.2 Weakest classes

- `meter_drift` starts at +0% and grows over 30 minutes, so its first minutes look normal.
- `constant_bias` can sit inside normal household load variation.
- `energy_power_mismatch` row recall (87.6%) is lower than it was on v4 (99.1%). The cause has not been investigated.
- The two solar-export normals are mostly lower on precision. Both belong to NORMAL.

### 2.3 Against v4

| Split | Model | Tier-1 macro-F1 | Tier-2 macro-F1 | Normal false-alarm rate |
|---|---|---|---|---|
| `test_temporal` | v4 on v4 | 0.9836 | 0.9670 | 0.24% |
| `test_temporal` | v5 on v5 | 0.9866 | 0.9784 | 0.27% |
| `test_spatial` | v4 on v4 | 0.9867 | 0.9756 | 0.24% |
| `test_spatial` | v5 on v5 | 0.9844 | 0.9784 | 0.38% |

These are different datasets and hold-outs, so the rows are not a like-for-like comparison. In particular, v5 latches cover-tamper flags for the whole episode, which raised validation F1 on both cover tampers from 87–90% to 97.9%. That gain comes from the data, not the model.

### 2.4 White-box escalator

`option_2_decision_tree` is deployed. On `test_spatial` it escalates 9.8% of rows and overrides 0.02%. It makes decisions traceable but does not improve accuracy (Tier-2 macro-F1 0.9778 with it, 0.9784 without).

---

## 3. Root-cause investigator

### 3.1 Rule baseline

200 cause events from the test splits, 30 of them traps (`data/v5/root_cause_eval_set.json`, `reports/root_cause_eval_v5.html`):

| Metric | Value |
|---|---|
| Top-1 | **66.5%** |
| Top-2 | 87.0% |
| Chance | 17.9% |
| Majority cause per family | 29.5% |
| Traps top-1 (n = 30) | 63.3% |
| False "family looks wrong" | 0.5% |

| Family | n | Top-1 | Chance |
|---|---|---|---|
| F1 device fault | 52 | 61.5% | 16.7% |
| F2 drift / bias | 48 | 60.4% | 16.7% |
| F3 over/undervoltage | 13 | 84.6% | 16.7% |
| F4 power cut | 15 | 100% | 16.7% |
| F5 dropout / missing data | 31 | 80.6% | 20.0% |
| F6 magnetic tamper | 41 | 51.2% | 20.0% |

The classifier never got the family wrong in this set, so detection of a wrong family is not measured by the evaluation.

### 3.2 LLM showcase (run 2026-12-07, `openai/gpt-oss-120b`)

6 events, in `reports/root_cause_showcase/`:

- **2 of 6** were answered by the LLM and passed the grounding check (`cable_fault`, `dcu_failure`). Both matched the true cause.
- **4 of 6** fell back to the rule baseline: 3 on Groq rate limits (HTTP 429) and 1 on the 90 s deadline.
- Latency was 49–117 s per event.

Do not present this as six LLM successes. It supports no accuracy claim.

---

## 4. Explainability

| Layer | Explanation |
|---|---|
| XGBoost | Native TreeSHAP per-feature contributions that sum to the model output (tested) |
| Hierarchy | Deterministic: group by summed probability, then best class in the group |
| EWMA monitor | Closed-form statistic with a recorded threshold |
| Escalator | Decision-tree path and counterfactual margin |
| Thresholds | Stored as `ThresholdProvenance` records |
| Technician report | HTML/Markdown: verdict, visit or "keep monitoring", what is visible in the readings, one chart, on-site steps, and root cause on request. The JSON keeps the rule trace, thresholds, TreeSHAP values and timeline. |

---

## 5. Open work

| Priority | Item |
|---|---|
| 1 | Rerun the Groq showcase within the rate limit so that all 6 events get an LLM answer. |
| 2 | Resolve the current rating: reports and escalation use 5(60) A (`src/models/report_knowledge.py`, `whitebox_escalation_core.py`), while the generator's register cap assumes 80 A (`module2_stateful_integrator.py`). Confirm against the datasheet. |
| 3 | Investigate the `energy_power_mismatch` recall drop from v4 to v5. |
| 4 | Reduce false alerts on unseen meters (0.54 per meter per day) and improve `meter_drift`. |
| 5 | Add a human approve/dismiss action in the console (the challenge's human-AI governance goal). |
| 6 | Measure end-to-end latency per meter-minute. |
| 7 | The saved estimators were pickled with scikit-learn 1.6.1; tests warn on 1.7.2. Pin the version or rebuild the bundle. |

---

## 6. Tools

Python 3.11, XGBoost, scikit-learn, pandas, NumPy, PyArrow, Pydantic, PyYAML, SQLite, joblib, Matplotlib, pytest, MapLibre GL JS 5.6.1 (vendored), OpenStreetMap, Groq (optional), graphify, Claude Code.
