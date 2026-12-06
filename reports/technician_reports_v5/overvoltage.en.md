# Technician Field Report: Overvoltage
**Meter:** `MS212-TN-0044` | **Time:** `2026-11-26T05:45:00+00:00` | **Episode:** `EP-MS212-TN-0044-06694`

> MS212-TN-0044: Overvoltage (Grid event), very likely (100 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| High | None | High | **Within 24 hours** |

## What happened
Supply voltage above 253 V: wrong transformer tap, light load at night, or a broken neutral. On this meter, metered power (15-min avg): 0.40 kW (expected 0.25 kW, implied by the neutral current); neutral vs. phase current: 1.6 A vs. 2.8 A (×0.59) (expected about equal (×0.8–1.25)). Damage to appliances; a broken neutral is a fire risk.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Very likely (100 %)

The AI model first answered Normal capacitive load (Q4) (91 %). The verification tree overruled it.

The verification tree checked 1 readings, in this order:
1. Supply voltage now was 250.0 V, above the limit of 248.4 V.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.40 kW (gap +0.15 kW (+58 %)) | 0.25 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 1.6 A vs. 2.8 A (×0.59) | about equal (×0.8–1.25) | **Abnormal** |
| Meter self-diagnostic | 5 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 250.0 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 4.4 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.96 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 1.27 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |

## Evidence for and against
How the AI model's evidence about **Overvoltage** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 24.4 % · Upward voltage-gap trend = 4.00
- `██░░░░░░░░░░░░░░░░░░` 10.8 % · Voltage-gap persistence score = 4.00 σ
- `██░░░░░░░░░░░░░░░░░░`  7.9 % · Supply voltage = 250.0 V
- `█░░░░░░░░░░░░░░░░░░░`  2.0 % · Time of day (cyclic) = 1.00
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Voltage, 15-min average = 249.6 V

**Argues against**
- `██████░░░░░░░░░░░░░░` 29.7 % · Voltage variability, 15 min = 0.43 V
- `█░░░░░░░░░░░░░░░░░░░`  5.0 % · Voltage gap vs. expected = 20.1 V
- `█░░░░░░░░░░░░░░░░░░░`  4.2 % · Power gap, 15-min average = 0.15 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.6 % · Time of day (cyclic) = 0.07
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Neutral/phase ratio, 15-min average = 0.63 ×

## Why not something else
The closest alternative was Normal capacitive load (Q4). The readings that separated the two most:
- Voltage variability, 15 min pointed to Normal capacitive load (Q4).
- Reactive power Q4 (capacitive import) pointed to Normal capacitive load (Q4).
- Upward voltage-gap trend pointed to Overvoltage.

## What would change the verdict
- If Supply voltage now had been at or below 248.4 V (it was 250.0 V), the verdict would change.

## Data checks
- ⚠ The usual signature of Overvoltage is not visible in this window. Treat the verdict as a lead to verify, not a finding.

## Last 15 minutes
- Power gap kW: `█▆▅▇▆▅▅▆▅▇▅█▁▃▂`
- Voltage V: `▃█▇▅▆▆▇▇▇▁▇▆▅▅█`
- Persistence σ: `████████████▃▂▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 05:31 | 249.0 | 0.54 | 0.27 | 0.27 | 2.2 | 3.99 ⚠ | WARNING | — |
| 05:32 | 250.1 | 0.42 | 0.24 | 0.17 | 1.7 | 3.99 ⚠ | WARNING | — |
| 05:33 | 249.9 | 0.30 | 0.15 | 0.14 | 1.3 | 4.00 ⚠ | OK | — |
| 05:34 | 249.4 | 0.48 | 0.25 | 0.23 | 1.7 | 4.00 ⚠ | OK | — |
| 05:35 | 249.5 | 0.36 | 0.17 | 0.19 | 1.6 | 4.00 ⚠ | OK | — |
| 05:36 | 249.6 | 0.30 | 0.17 | 0.13 | 1.3 | 4.00 ⚠ | WARNING | — |
| 05:37 | 249.8 | 0.30 | 0.17 | 0.13 | 1.3 | 4.00 ⚠ | WARNING | — |
| 05:38 | 249.8 | 0.36 | 0.19 | 0.17 | 1.3 | 4.00 ⚠ | OK | — |
| 05:39 | 249.8 | 0.30 | 0.15 | 0.15 | 1.2 | 4.00 ⚠ | OK | — |
| 05:40 | 248.4 | 0.60 | 0.35 | 0.24 | 2.6 | 4.00 ⚠ | OK | — |
| 05:41 | 249.8 | 0.30 | 0.18 | 0.12 | 1.3 | 4.00 ⚠ | WARNING | — |
| 05:42 | 249.7 | 0.54 | 0.27 | 0.27 | 2.1 | 4.00 ⚠ | OK | — |
| 05:43 | 249.4 | 0.42 | 0.47 | -0.05 | 1.9 | 2.20 | OK | — |
| 05:44 | 249.4 | 0.42 | 0.39 | 0.03 | 1.6 | 1.84 | OK | — |
| 05:45 | 250.0 | 0.30 | 0.30 | -0.00 | 1.2 | 1.27 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Overvoltage.
2 × Energy register mismatch, 1 × Normal solar export (Q2), 1 × Normal consumption, 1 × Main cover opened
- Normal solar export (Q2) · MS212-TN-0169 · 2026-11-19 07:59:00+00:00 · d=4.951
- Energy register mismatch · MS212-TN-0113 · 2026-11-19 08:16:00+00:00 · d=4.963
- Normal consumption · MS212-TN-0012 · 2026-11-14 09:48:00+00:00 · d=5.114
- Main cover opened · MS212-TN-0012 · 2026-11-19 22:06:00+00:00 · d=5.263
- Energy register mismatch · MS212-TN-0001 · 2026-11-13 03:40:00+00:00 · d=5.448

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Floating neutral: risk of fire and shock at the customer.

- [ ] Measure voltage at the service drop. (expected: 207–253 V)
- [ ] Check the neutral for continuity (floating neutral).
- [ ] Check transformer tap and regulator.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_32` · triggers: low_confidence
- B_ewma baseline: `normal_capacitive_q4` (0.914)
- Engine note: MS212-TN-0044 @ 2026-11-26T05:45:00+00:00: overvoltage (GENUINE_GRID_EVENT) [override, conf=1.00] — SPLIT: voltage_V_now (250.0000) > 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (250.0000) > 248.4500`
- `LEAF: predict 'overvoltage' with purity=1.00 (n=20 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 250.0 (> 248.4500) → +0.9322

**TreeSHAP (log-odds, class `overvoltage`), additivity error 1.24e-05**
- `voltage_roll_std_15m` = 0.4301 → -2.6914
- `residual_voltage_V_ewma_pos` = 3.9994 → +2.2067
- `residual_voltage_V_monitoring_score` = 3.9994 → +0.9737
- `voltage_V` = 250.0 → +0.7131
- `residual_voltage_V` = 20.1406 → -0.4489

**TreeSHAP by domain**
- EWMA Drift & Persistence: +3.2987
- Voltage & Frequency: -2.3369
- Power & Load Residuals: -0.3473
- Context & Telemetry: -0.1541
- Neutral & Current: +0.0334
- Hardware Tamper & Diagnostics: +0.0067

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: voltage_V_now crossing 248.4500 (current 250.0000, delta 1.5500).