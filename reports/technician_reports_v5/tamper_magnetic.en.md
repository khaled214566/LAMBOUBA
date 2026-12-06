# Technician Field Report: Magnet tampering
**Meter:** `MS212-TN-0063` | **Time:** `2026-11-22T00:16:00+00:00` | **Episode:** `EP-MS212-TN-0063-12180`

> MS212-TN-0063: Magnet tampering (Fraud / tampering), very likely (99 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Low | High | Low | **Within 72 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
A strong magnet placed on the meter saturates its current sensor so it under-reads. On this meter, meter tamper / event sensors: Magnetic-field sensor, Terminal cover opened, Line/load reversal sensor, Neutral disturbance sensor (expected none active); meter self-diagnostic: 4 of 15 minutes not OK (expected all OK). Energy theft: most of the consumption is not billed.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Very likely (99 %)

The AI model first answered Normal consumption (100 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 217.7 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): Yes.
4. AI confidence in category was 100 %, above the limit of 89 %.
5. Magnet detected (15 min): Yes.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Magnetic-field sensor, Terminal cover opened, Line/load reversal sensor, Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 4 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 217.7 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 1.00 kW (gap +0.07 kW (+8 %)) | 0.92 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 4.4 A vs. 4.8 A (×0.91) | about equal (×0.8–1.25) | OK |
| Highest current in window | 6.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.45 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Magnet tampering** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `█░░░░░░░░░░░░░░░░░░░`  2.9 % · Consumption variability, 15 min = 0.46 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Terminal cover opened = No
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Neutral/phase ratio, 15-min average = 0.75 ×
- `█░░░░░░░░░░░░░░░░░░░`  0.4 % · Reactive power Q1 (inductive import) = 0.24 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.4 % · Household type = high_usage_home

**Argues against**
- `███████░░░░░░░░░░░░░` 35.5 % · Magnetic-field sensor = No
- `███░░░░░░░░░░░░░░░░░` 13.4 % · Downward neutral-ratio trend = 0.00
- `█░░░░░░░░░░░░░░░░░░░`  7.1 % · Power factor = 0.97
- `█░░░░░░░░░░░░░░░░░░░`  5.9 % · Metered consumption (import) = 1.02 kW
- `█░░░░░░░░░░░░░░░░░░░`  4.3 % · Time of day (cyclic) = 1.00

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Magnetic-field sensor pointed to Normal consumption.
- Downward neutral-ratio trend pointed to Normal consumption.
- Neutral-ratio persistence score pointed to Normal consumption.

## What would change the verdict
- If AI confidence in category had been at or below 89 % (it was 100 %), the verdict would change.

## Data checks
- ℹ The AI model was 100 % sure of Normal consumption before it was overruled.

## Last 15 minutes
- Power gap kW: `▇█▆▆▃▂▁▂▂▂▂▃▂▂▂`
- Voltage V: `▂▄▇▁▅▅▅▅▆▄▃▃▇▆█`
- Persistence σ: `████▇▅▃▂▁▁▁▂▁▁▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 00:02 | 215.5 | 0.30 | 0.01 | 0.29 | 0.0 | 4.00 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 00:03 | 216.2 | 0.36 | 0.03 | 0.34 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened |
| 00:04 | 217.2 | 0.24 | 0.01 | 0.23 | 0.0 | 4.00 ⚠ | WARNING | terminal_cover_opened, neutral_disturbance |
| 00:05 | 215.3 | 0.24 | 0.01 | 0.23 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 00:06 | 216.5 | 1.44 | 1.40 | 0.04 | 6.6 | 3.23 ⚠ | OK | — |
| 00:07 | 216.6 | 1.32 | 1.30 | 0.02 | 6.2 | 2.51 | OK | — |
| 00:08 | 216.7 | 1.20 | 1.26 | -0.06 | 5.9 | 1.08 | OK | — |
| 00:09 | 216.6 | 1.38 | 1.37 | 0.01 | 6.5 | 0.90 | OK | — |
| 00:10 | 217.0 | 1.14 | 1.16 | -0.02 | 5.5 | 0.50 | OK | — |
| 00:11 | 216.4 | 1.38 | 1.36 | 0.02 | 6.4 | 0.45 | OK | — |
| 00:12 | 216.0 | 1.20 | 1.23 | -0.03 | 5.8 | 0.40 | OK | — |
| 00:13 | 216.1 | 1.20 | 1.15 | 0.05 | 5.5 | 0.59 | OK | — |
| 00:14 | 217.3 | 1.32 | 1.34 | -0.02 | 6.3 | 0.26 | OK | — |
| 00:15 | 216.9 | 1.20 | 1.23 | -0.03 | 5.7 | 0.49 | OK | — |
| 00:16 | 217.7 | 1.02 | 1.03 | -0.01 | 4.9 | 0.45 | OK | io_swap |

## Similar past cases
1 of the 5 most similar past episodes were confirmed as Magnet tampering.
3 × Normal consumption, 1 × Normal solar export (Q3), 1 × Magnet tampering
- Normal solar export (Q3) · MS212-TN-0141 · 2026-11-19 14:17:00+00:00 · d=8.548
- Normal consumption · MS212-TN-0153 · 2026-11-15 09:38:00+00:00 · d=8.791
- Normal consumption · MS212-TN-0056 · 2026-11-20 04:12:00+00:00 · d=8.99
- Magnet tampering · MS212-TN-0091 · 2026-11-21 15:42:00+00:00 · d=9.227
- Normal consumption · MS212-TN-0198 · 2026-11-17 02:56:00+00:00 · d=9.607

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Do not remove a magnet with bare hands near live terminals.

- [ ] Inspect the meter case and surroundings for magnets, adhesive residue or shielding.
- [ ] Read the magnetic tamper event log with the optical probe and note the timestamps.
- [ ] Clamp the live conductor and compare with the meter's instantaneous current. (expected: Difference below 2 %)
- [ ] Photograph evidence, reseal, and open a fraud file if confirmed.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_16` · triggers: diagnostic_disagreement
- B_ewma baseline: `normal` (1.000)
- Engine note: MS212-TN-0063 @ 2026-11-22T00:16:00+00:00: tamper_magnetic (FALSIFICATION_ATTACK) [override, conf=0.99] — SPLIT: voltage_V_now (217.7000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (217.7000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (1.0000) > 0.5000`
- `SPLIT: b_tier1_conf (0.9997) > 0.8898`
- `SPLIT: flag_magnetic_any_15m (1.0000) > 0.5000`
- `LEAF: predict 'tamper_magnetic' with purity=0.99 (n=23 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 217.7 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 1.0 (> 0.5000) → -0.0599
- Step 4: `b_tier1_conf` = 0.9997 (> 0.8898) → +0.2213
- Step 5: `flag_magnetic_any_15m` = 1.0 (> 0.5000) → +0.7402

**TreeSHAP (log-odds, class `tamper_magnetic`), additivity error 1.24e-05**
- `magnetic_field_detected` = 0.0 → -2.9951
- `neutral_imbalance_ratio_ewma_neg` = 0.0 → -1.1257
- `derived_power_factor` = 0.9734 → -0.6013
- `derived_load_kW` = 1.02 → -0.4994
- `cos_time` = 0.9976 → -0.3657

**TreeSHAP by domain**
- Hardware Tamper & Diagnostics: -3.0015
- EWMA Drift & Persistence: -1.7129
- Power & Load Residuals: -1.2802
- Context & Telemetry: -0.7015
- Neutral & Current: -0.3858
- Voltage & Frequency: -0.2527

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_tier1_conf crossing 0.8898 (current 0.9997, delta 0.1100).