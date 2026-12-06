# Technician Field Report: Progressive metering drift
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-13T06:49:00+00:00` | **Episode:** `EP-MS212-TN-0006-00048`

> MS212-TN-0006: Progressive metering drift (Metering / data issue), possible, verify on site (77 %). Visit: within a week.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | Medium | Medium | **Within a week** |

## What happened
The meter's error grows over time (ageing sensor or failing calibration). On this meter, meter self-diagnostic: 1 of 15 minutes not OK (expected all OK). Billing error that worsens until the meter is replaced.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Possible, verify on site (77 %)

The AI model answered Progressive metering drift (77 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 220.0 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: Yes.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter self-diagnostic | 1 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 220.0 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.82 kW (gap +0.01 kW (+1 %)) | 0.81 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 3.9 A vs. 3.9 A (×0.99) | about equal (×0.8–1.25) | OK |
| Highest current in window | 5.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.01 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.57 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Growth rate of the power-gap score | 0.026 σ/min | rising = drift, flat = fixed offset | — |

## Evidence for and against
How the AI model's evidence about **Progressive metering drift** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 26.5 % · Power gap, 15-min average = 0.01 kW
- `███░░░░░░░░░░░░░░░░░` 12.6 % · Neutral/phase ratio, 15-min average = 0.99 ×
- `█░░░░░░░░░░░░░░░░░░░`  6.9 % · Neutral / phase current ratio = 1.01 ×
- `█░░░░░░░░░░░░░░░░░░░`  6.7 % · Upward power-gap trend = 0.57
- `█░░░░░░░░░░░░░░░░░░░`  4.7 % · Downward neutral-ratio trend = 0.76

**Argues against**
- `██░░░░░░░░░░░░░░░░░░` 12.1 % · Time of day (cyclic) = 0.98
- `█░░░░░░░░░░░░░░░░░░░`  4.9 % · Time of day (cyclic) = -0.21
- `█░░░░░░░░░░░░░░░░░░░`  3.6 % · Weekend = No
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Supply interruptions counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Voltage, 15-min average = 220.2 V

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap, 15-min average pointed to Progressive metering drift.
- Neutral/phase ratio, 15-min average pointed to Progressive metering drift.
- Upward power-gap trend pointed to Progressive metering drift.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Progressive metering drift.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▅▃▄▅▅▅▁▆▃▆▃▅▆█▄`
- Voltage V: `▅█▅▇▆▃▄▁█▂█▅▁▁▃`
- Persistence σ: `▂▃▂▁▂▃▄▃▂▃▂▁▄█▅`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 06:35 | 220.3 | 0.84 | 0.82 | 0.02 | 4.0 | 0.20 | OK | — |
| 06:36 | 220.9 | 0.90 | 0.91 | -0.01 | 4.4 | 0.28 | OK | — |
| 06:37 | 220.3 | 1.02 | 1.02 | 0.00 | 4.8 | 0.18 | WARNING | — |
| 06:38 | 220.7 | 0.72 | 0.71 | 0.01 | 3.5 | 0.08 | OK | — |
| 06:39 | 220.5 | 0.72 | 0.70 | 0.02 | 3.3 | 0.24 | OK | — |
| 06:40 | 219.9 | 1.08 | 1.07 | 0.01 | 5.0 | 0.27 | OK | — |
| 06:41 | 220.1 | 0.72 | 0.76 | -0.04 | 3.6 | 0.48 | OK | — |
| 06:42 | 219.6 | 0.84 | 0.81 | 0.03 | 3.8 | 0.35 | OK | — |
| 06:43 | 220.9 | 0.72 | 0.73 | -0.01 | 3.5 | 0.15 | OK | — |
| 06:44 | 219.7 | 0.78 | 0.75 | 0.03 | 3.6 | 0.35 | OK | — |
| 06:45 | 220.8 | 0.66 | 0.68 | -0.02 | 3.3 | 0.19 | OK | — |
| 06:46 | 220.3 | 0.78 | 0.77 | 0.01 | 3.7 | 0.12 | OK | — |
| 06:47 | 219.5 | 0.96 | 0.93 | 0.03 | 4.4 | 0.41 | OK | — |
| 06:48 | 219.5 | 0.78 | 0.73 | 0.05 | 3.5 | 0.89 | OK | — |
| 06:49 | 220.0 | 0.78 | 0.78 | -0.00 | 3.8 | 0.57 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Progressive metering drift.
2 × Normal capacitive load (Q4), 2 × Normal solar export (Q2), 1 × Normal consumption
- Normal capacitive load (Q4) · MS212-TN-0179 · 2026-11-19 02:15:00+00:00 · d=0.492
- Normal capacitive load (Q4) · MS212-TN-0047 · 2026-11-15 16:17:00+00:00 · d=0.523
- Normal solar export (Q2) · MS212-TN-0057 · 2026-11-14 16:59:00+00:00 · d=0.56
- Normal consumption · MS212-TN-0135 · 2026-11-13 12:29:00+00:00 · d=0.586
- Normal solar export (Q2) · MS212-TN-0029 · 2026-11-15 16:08:00+00:00 · d=0.594

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Compare the meter's instantaneous power with a clamp reference over 5 minutes. (expected: Difference below 1 %)
- [ ] Read the metrology log for calibration events.
- [ ] Replace and bench-test the meter if out of IEC class 1.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_6` · triggers: low_confidence, ewma_disagreement, targeted_class
- B_ewma baseline: `meter_drift` (0.774)
- Engine note: MS212-TN-0006 @ 2026-11-13T06:49:00+00:00: meter_drift (DATA_QUALITY_ISSUE) [abstain_keep_baseline, conf=0.77] — SPLIT: voltage_V_now (220.0000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (220.0000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `LEAF: predict 'constant_bias' with purity=0.33 (n=34496 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 220.0 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0123
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0081
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0384
- Step 5: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.1719

**TreeSHAP (log-odds, class `meter_drift`), additivity error 1.24e-05**
- `residual_power_roll_mean_15m` = 0.0074 → +1.5151
- `neutral_imbalance_roll_mean_15m` = 0.9919 → +0.7164
- `sin_time` = 0.9772 → -0.6900
- `neutral_imbalance_ratio` = 1.0056 → +0.3959
- `residual_power_kW_ewma_pos` = 0.5707 → +0.3831

**TreeSHAP by domain**
- Power & Load Residuals: +1.6836
- Neutral & Current: +1.1311
- Context & Telemetry: -1.0994
- EWMA Drift & Persistence: +0.9130
- Voltage & Frequency: +0.0791
- Hardware Tamper & Diagnostics: +0.0727

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).