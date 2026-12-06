# Technician Field Report: Constant metering offset
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-16T02:18:00+00:00` | **Episode:** `EP-MS212-TN-0006-00532`

> MS212-TN-0006: Constant metering offset (Metering / data issue), very likely (100 %). Visit: within a week.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | Medium | Medium | **Within a week** |
- ≈ **2.2 kWh/day** over-billed to the customer (15-min average power gap × 24 h (assumes the gap persists)).

## What happened
The meter over- or under-reads by a fixed percentage (calibration or current-sensor error). On this meter, meter self-diagnostic: 1 of 15 minutes not OK (expected all OK). Billing is wrong by a fixed percentage: lost revenue if under-reading, customer over-billed if over-reading.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Constant metering offset (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 215.7 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: Yes.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter self-diagnostic | 1 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 215.7 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 1.10 kW (gap +0.09 kW (+9 %)) | 1.01 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 4.9 A vs. 5.3 A (×0.92) | about equal (×0.8–1.25) | OK |
| Highest current in window | 13.2 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.01 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 1.20 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Growth rate of the power-gap score | 0.019 σ/min | rising = drift, flat = fixed offset | — |

## Evidence for and against
How the AI model's evidence about **Constant metering offset** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███░░░░░░░░░░░░░░░░░` 17.4 % · Power-gap persistence score = 1.20 σ
- `███░░░░░░░░░░░░░░░░░` 14.9 % · Neutral / phase current ratio = 0.49 ×
- `███░░░░░░░░░░░░░░░░░` 13.6 % · Power gap: metered vs. neutral-implied = 1.42 kW
- `██░░░░░░░░░░░░░░░░░░` 12.0 % · Neutral/phase ratio, 15-min average = 0.97 ×
- `██░░░░░░░░░░░░░░░░░░`  8.6 % · Consumption variability, 15 min = 0.47 kW

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  1.8 % · Household type = high_usage_home
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Phase current = 13.16 A
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Voltage variability, 15 min = 0.71 V
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Power factor = 0.97
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Upward power-gap trend = 1.20

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap: metered vs. neutral-implied pointed to Constant metering offset.
- Power-gap persistence score pointed to Constant metering offset.
- Neutral / phase current ratio pointed to Constant metering offset.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Constant metering offset.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▁▁▁▁▁▁▁▁▁▁▁▁▁█`
- Voltage V: `▂▄▆▇▆▃▇█▆▄▃▃▅▇▁`
- Persistence σ: `▃▂▃▂▃▂▂▁▁▂▁▁▃▃█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 02:04 | 215.9 | 1.02 | 1.04 | -0.02 | 5.0 | 0.39 | OK | — |
| 02:05 | 216.7 | 0.96 | 0.96 | -0.00 | 4.7 | 0.30 | OK | — |
| 02:06 | 217.4 | 0.90 | 0.92 | -0.02 | 4.4 | 0.46 | OK | — |
| 02:07 | 217.6 | 1.02 | 1.00 | 0.02 | 4.9 | 0.25 | ERROR | — |
| 02:08 | 217.3 | 0.96 | 0.94 | 0.02 | 4.5 | 0.42 | OK | — |
| 02:09 | 216.5 | 0.90 | 0.92 | -0.02 | 4.5 | 0.23 | OK | — |
| 02:10 | 217.8 | 0.96 | 0.93 | 0.03 | 4.5 | 0.36 | OK | — |
| 02:11 | 218.0 | 1.02 | 1.03 | -0.01 | 5.0 | 0.16 | OK | — |
| 02:12 | 217.3 | 1.02 | 1.03 | -0.01 | 4.9 | 0.18 | OK | — |
| 02:13 | 216.7 | 0.90 | 0.92 | -0.02 | 4.5 | 0.36 | OK | — |
| 02:14 | 216.2 | 1.32 | 1.31 | 0.01 | 6.4 | 0.17 | OK | — |
| 02:15 | 216.4 | 0.90 | 0.89 | 0.01 | 4.4 | 0.14 | OK | — |
| 02:16 | 217.0 | 0.84 | 0.88 | -0.04 | 4.3 | 0.46 | OK | — |
| 02:17 | 217.6 | 0.96 | 0.97 | -0.01 | 4.6 | 0.40 | OK | — |
| 02:18 | 215.7 | 2.76 | 1.34 | 1.42 | 6.4 | 1.20 | OK | — |

## Similar past cases
4 of the 5 most similar past episodes were confirmed as Constant metering offset.
4 × Constant metering offset, 1 × Neutral disturbance
- Neutral disturbance · MS212-TN-0170 · 2026-11-18 22:52:00+00:00 · d=0.766
- Constant metering offset · MS212-TN-0036 · 2026-11-13 00:24:00+00:00 · d=1.248
- Constant metering offset · MS212-TN-0116 · 2026-11-19 01:29:00+00:00 · d=1.26
- Constant metering offset · MS212-TN-0047 · 2026-11-14 14:08:00+00:00 · d=1.405
- Constant metering offset · MS212-TN-0090 · 2026-11-16 08:49:00+00:00 · d=1.483

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] With all loads off (main breaker open), the meter must read zero power. (expected: 0.00 kW)
- [ ] Clamp the live conductor under load and compare with the meter display. (expected: Difference below 1 % (IEC class 1))
- [ ] If out of class, replace the meter and send it for bench calibration.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_6` · triggers: ewma_disagreement, targeted_class
- B_ewma baseline: `constant_bias` (0.999)
- Engine note: MS212-TN-0006 @ 2026-11-16T02:18:00+00:00: constant_bias (DATA_QUALITY_ISSUE) [confirm, conf=1.00] — SPLIT: voltage_V_now (215.7000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (215.7000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `LEAF: predict 'constant_bias' with purity=0.33 (n=34496 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 215.7 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0082
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0504
- Step 5: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.1878

**TreeSHAP (log-odds, class `constant_bias`), additivity error 1.24e-05**
- `residual_power_kW_monitoring_score` = 1.2 → +1.4291
- `neutral_imbalance_ratio` = 0.4865 → +1.2233
- `residual_power_kW` = 1.4174 → +1.1179
- `neutral_imbalance_roll_mean_15m` = 0.971 → +0.9845
- `load_roll_std_15m` = 0.4732 → +0.7102

**TreeSHAP by domain**
- Neutral & Current: +2.2952
- Power & Load Residuals: +2.1701
- EWMA Drift & Persistence: +1.3639
- Context & Telemetry: +0.2265
- Hardware Tamper & Diagnostics: +0.1860
- Voltage & Frequency: -0.0984

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).