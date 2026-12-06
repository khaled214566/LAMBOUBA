# Technician Field Report: Normal solar export (Q3)
**Meter:** `MS212-TN-0015` | **Time:** `2026-11-13T09:35:00+00:00` | **Episode:** `EP-MS212-TN-0015-01327`

> MS212-TN-0015: Normal solar export (Q3) (Normal), uncertain, verify before acting (54 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
A registered PV inverter is exporting with capacitive behaviour. However, within the last 15 minutes: meter self-diagnostic: 4 of 15 minutes not OK (expected all OK). None, if the customer has a PV contract.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Uncertain, verify before acting (54 %)

The AI model answered Normal solar export (Q3) (54 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 213.2 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: Yes.
5. AI confidence in exact class was 54 %, at or below the limit of 99 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter self-diagnostic | 4 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 213.2 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 1.15 kW (gap -0.00 kW (-0 %)) | 1.15 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 5.7 A vs. 5.7 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 7.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.96 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.28 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |

## Evidence for and against
How the AI model's evidence about **Normal solar export (Q3)** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███████░░░░░░░░░░░░░` 35.0 % · Reactive power Q3 = 0.42 kvar
- `██░░░░░░░░░░░░░░░░░░`  8.5 % · Metered export = 1.26 kW
- `█░░░░░░░░░░░░░░░░░░░`  4.3 % · Weekend = No
- `█░░░░░░░░░░░░░░░░░░░`  2.4 % · Reactive power Q2 = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Metered consumption (import) = 0.00 kW

**Argues against**
- `█████░░░░░░░░░░░░░░░` 24.5 % · Meter self-diagnostic = WARNING
- `█░░░░░░░░░░░░░░░░░░░`  2.4 % · Voltage gap vs. expected = -16.1 V
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Supply interruptions counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Household type = high_usage_home
- `█░░░░░░░░░░░░░░░░░░░`  1.0 % · Power gap: metered vs. neutral-implied = -0.02 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered export pointed to Normal solar export (Q3).
- Reactive power Q3 pointed to Normal solar export (Q3).
- Meter self-diagnostic pointed to Normal consumption.

## What would change the verdict
- If AI confidence in exact class had been above 99 % (it was 54 %), the verdict would change.

## Data checks
- ⚠ The verdict is normal for this minute, but the last 15 minutes show: 4 min of diagnostic warnings. An episode may have just ended or be starting; review the meter's episodes before closing.

## Last 15 minutes
- Power gap kW: `▂█▂▇▂▇▂█▄▄▅▁▇▇▃`
- Voltage V: `▅▆██▅▄▆▄▄▆▅▄▄▅▁`
- Persistence σ: `▅▆▆▃▄▆▆▇▃▁▁█▄█▃`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 09:21 | 214.6 | 1.26 | 1.29 | -0.04 | 6.5 | 0.40 | OK | — |
| 09:22 | 214.7 | 1.32 | 1.28 | 0.04 | 6.3 | 0.43 | OK | — |
| 09:23 | 215.5 | 1.02 | 1.06 | -0.04 | 5.2 | 0.42 | OK | — |
| 09:24 | 215.4 | 0.72 | 0.69 | 0.03 | 3.4 | 0.28 | OK | — |
| 09:25 | 214.6 | 0.96 | 0.99 | -0.03 | 4.9 | 0.33 | OK | — |
| 09:26 | 214.1 | 1.14 | 1.10 | 0.04 | 5.5 | 0.41 | OK | — |
| 09:27 | 214.8 | 0.90 | 0.94 | -0.04 | 4.7 | 0.42 | OK | — |
| 09:28 | 214.1 | 1.08 | 1.04 | 0.04 | 5.2 | 0.49 | WARNING | — |
| 09:29 | 214.3 | 1.38 | 1.39 | -0.01 | 6.9 | 0.29 | OK | — |
| 09:30 | 215.0 | 1.14 | 1.14 | -0.00 | 5.6 | 0.17 | WARNING | — |
| 09:31 | 214.4 | 0.96 | 0.96 | 0.00 | 4.9 | 0.16 | WARNING | — |
| 09:32 | 214.3 | 1.32 | 1.37 | -0.05 | 6.8 | 0.54 | OK | — |
| 09:33 | 214.2 | 1.56 | 1.53 | 0.03 | 7.7 | 0.32 | OK | — |
| 09:34 | 214.5 | 1.20 | 1.17 | 0.03 | 5.8 | 0.53 | OK | — |
| 09:35 | 213.2 | 1.26 | 1.28 | -0.02 | 6.3 | 0.28 | WARNING | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Normal solar export (Q3).
2 × Normal capacitive load (Q4), 2 × Normal consumption, 1 × Constant metering offset
- Normal capacitive load (Q4) · MS212-TN-0132 · 2026-11-13 09:35:00+00:00 · d=0.556
- Normal consumption · MS212-TN-0011 · 2026-11-21 20:19:00+00:00 · d=0.64
- Constant metering offset · MS212-TN-0183 · 2026-11-15 09:52:00+00:00 · d=0.794
- Normal consumption · MS212-TN-0149 · 2026-11-15 23:44:00+00:00 · d=0.802
- Normal capacitive load (Q4) · MS212-TN-0023 · 2026-11-22 22:55:00+00:00 · d=0.823

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Confirm the declared PV contract; if none, check for line/load reversal.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_8` · triggers: low_confidence, diagnostic_disagreement
- B_ewma baseline: `normal_export_q3` (0.544)
- Engine note: MS212-TN-0015 @ 2026-11-13T09:35:00+00:00: normal_export_q3 (NORMAL) [confirm, conf=0.54] — SPLIT: voltage_V_now (213.2000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (213.2000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.5445) <= 0.9860`
- `LEAF: predict 'normal_export_q3' with purity=0.30 (n=42067 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 213.2 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0078
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1528
- Step 5: `b_label25_conf` = 0.5445 (<= 0.9860) → +0.0604

**TreeSHAP (log-odds, class `normal_export_q3`), additivity error 1.24e-05**
- `derived_q3_kvar` = 0.42 → +2.7985
- `auto_diagnostic` = WARNING → -1.9591
- `derived_export_kW` = 1.26 → +0.6788
- `is_weekend` = 0.0 → +0.3437
- `residual_voltage_V` = -16.073 → -0.1902

**TreeSHAP by domain**
- Context & Telemetry: +3.4375
- Hardware Tamper & Diagnostics: -1.9240
- Power & Load Residuals: +0.7600
- Voltage & Frequency: -0.3412
- Neutral & Current: -0.0677
- EWMA Drift & Persistence: -0.0627

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9860 (current 0.5445, delta 0.4415).