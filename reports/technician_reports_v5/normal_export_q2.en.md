# Technician Field Report: Normal solar export (Q2)
**Meter:** `MS212-TN-0015` | **Time:** `2026-11-13T07:50:00+00:00` | **Episode:** `EP-MS212-TN-0015-01317`

> MS212-TN-0015: Normal solar export (Q2) (Normal), possible, verify on site (63 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
A registered PV installation is exporting energy. On this meter, the key readings are within their normal ranges. None, if the customer has a PV contract.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Possible, verify on site (63 %)

The AI model answered Normal solar export (Q2) (63 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 220.9 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: Yes.
5. AI confidence in exact class was 63 %, at or below the limit of 99 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 220.9 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.30 kW (gap +0.00 kW (+0 %)) | 0.30 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 1.4 A vs. 1.4 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 2.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.20 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal solar export (Q2)** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███░░░░░░░░░░░░░░░░░` 13.9 % · Total reactive power = 0.00 kvar
- `██░░░░░░░░░░░░░░░░░░`  9.4 % · Voltage-gap persistence score = 0.02 σ
- `██░░░░░░░░░░░░░░░░░░`  8.7 % · Supply voltage = 220.9 V
- `██░░░░░░░░░░░░░░░░░░`  8.2 % · Metered consumption (import) = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  5.4 % · Apparent power = 0.00 kVA

**Argues against**
- `███░░░░░░░░░░░░░░░░░` 15.8 % · Reactive power Q2 = 0.00 kvar
- `██░░░░░░░░░░░░░░░░░░`  9.1 % · Metered export = 0.00 kW
- `██░░░░░░░░░░░░░░░░░░`  7.5 % · Consumption, 15-min average = 0.30 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Neutral / phase current ratio = 0.00 ×
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Consumption variability, 15 min = 0.19 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered consumption (import) pointed to Normal solar export (Q2).
- Reactive power Q2 pointed to Normal consumption.
- Reactive power Q1 (inductive import) pointed to Normal solar export (Q2).

## What would change the verdict
- If AI confidence in exact class had been above 99 % (it was 63 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▂▆▃▁█▃▃▅▂▅▆▂▆▅▄`
- Voltage V: `▇▇▆▆▄▅▄▂▄▅▁▄█▆▇`
- Persistence σ: `▄▃▂█▇▃▂▂▃▁▄▃▄▅▃`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 07:36 | 220.9 | 0.42 | 0.44 | -0.02 | 2.2 | 0.21 | OK | — |
| 07:37 | 221.0 | 0.60 | 0.58 | 0.02 | 2.8 | 0.17 | OK | — |
| 07:38 | 220.7 | 0.54 | 0.55 | -0.01 | 2.7 | 0.14 | OK | — |
| 07:39 | 220.7 | 0.48 | 0.51 | -0.03 | 2.5 | 0.42 | OK | — |
| 07:40 | 220.3 | 0.12 | 0.09 | 0.04 | 0.4 | 0.39 | OK | — |
| 07:41 | 220.5 | 0.42 | 0.43 | -0.01 | 2.0 | 0.20 | OK | — |
| 07:42 | 220.3 | 0.36 | 0.37 | -0.01 | 1.8 | 0.14 | OK | — |
| 07:43 | 220.0 | 0.42 | 0.41 | 0.01 | 1.9 | 0.11 | OK | — |
| 07:44 | 220.3 | 0.12 | 0.14 | -0.02 | 0.7 | 0.20 | OK | — |
| 07:45 | 220.5 | 0.06 | 0.06 | 0.01 | 0.3 | 0.08 | OK | — |
| 07:46 | 219.8 | 0.30 | 0.28 | 0.02 | 1.4 | 0.22 | OK | — |
| 07:47 | 220.4 | 0.36 | 0.38 | -0.02 | 1.8 | 0.19 | OK | — |
| 07:48 | 221.1 | 0.06 | 0.04 | 0.02 | 0.2 | 0.22 | OK | — |
| 07:49 | 220.8 | 0.18 | 0.17 | 0.01 | 0.8 | 0.29 | OK | — |
| 07:50 | 220.9 | 0.00 | 0.00 | 0.00 | 0.0 | 0.20 | OK | — |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Normal solar export (Q2).
2 × Normal solar export (Q3), 2 × Normal solar export (Q2), 1 × Normal consumption
- Normal consumption · MS212-TN-0141 · 2026-11-18 17:31:00+00:00 · d=0.341
- Normal solar export (Q3) · MS212-TN-0155 · 2026-11-20 08:13:00+00:00 · d=0.414
- Normal solar export (Q2) · MS212-TN-0155 · 2026-11-18 07:59:00+00:00 · d=0.569
- Normal solar export (Q3) · MS212-TN-0057 · 2026-11-21 17:21:00+00:00 · d=0.616
- Normal solar export (Q2) · MS212-TN-0141 · 2026-11-18 17:26:00+00:00 · d=0.64

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Confirm the customer has a declared PV contract; if not, treat as possible line/load reversal.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_8` · triggers: low_confidence, ewma_disagreement
- B_ewma baseline: `normal_export_q2` (0.628)
- Engine note: MS212-TN-0015 @ 2026-11-13T07:50:00+00:00: normal_export_q2 (NORMAL) [abstain_keep_baseline, conf=0.63] — SPLIT: voltage_V_now (220.9000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (220.9000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.6284) <= 0.9860`
- `LEAF: predict 'normal_export_q3' with purity=0.30 (n=42067 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 220.9 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0117
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0076
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1409
- Step 5: `b_label25_conf` = 0.6284 (<= 0.9860) → +0.0546

**TreeSHAP (log-odds, class `normal_export_q2`), additivity error 1.24e-05**
- `derived_q2_kvar` = 0.0 → -1.0606
- `derived_reactive_kvar` = 0.0 → +0.9366
- `residual_voltage_V_monitoring_score` = 0.0151 → +0.6339
- `derived_export_kW` = 0.0 → -0.6138
- `voltage_V` = 220.9 → +0.5854

**TreeSHAP by domain**
- Power & Load Residuals: +0.8405
- Context & Telemetry: -0.7339
- Voltage & Frequency: +0.6288
- EWMA Drift & Persistence: +0.5929
- Neutral & Current: +0.1535
- Hardware Tamper & Diagnostics: +0.0509

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9860 (current 0.6284, delta 0.3576).