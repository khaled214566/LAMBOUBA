# Technician Field Report: Progressive metering drift
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-15T02:29:00+00:00` | **Episode:** `EP-MS212-TN-0003-00115`

> MS212-TN-0003: Progressive metering drift (Metering / data issue), possible, verify on site (78 %). Visit: within a week.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | Medium | Medium | **Within a week** |

## What happened
The meter's error grows over time (ageing sensor or failing calibration). On this meter, the key readings are within their normal ranges. Billing error that worsens until the meter is replaced.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Possible, verify on site (78 %)

The AI model answered Progressive metering drift (78 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: Yes.
4. Neutral/phase ratio, 15-min average was 0.99 ×, at or below the limit of 1.41 ×.
5. AI confidence in exact class was 78 %, at or below the limit of 100 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 226.0 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.72 kW (gap +0.01 kW (+1 %)) | 0.71 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 3.2 A vs. 3.3 A (×0.99) | about equal (×0.8–1.25) | OK |
| Highest current in window | 4.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.02 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.63 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |
| Growth rate of the power-gap score | 0.000 σ/min | rising = drift, flat = fixed offset | — |

## Evidence for and against
How the AI model's evidence about **Progressive metering drift** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `██████░░░░░░░░░░░░░░` 30.4 % · Power gap, 15-min average = 0.01 kW
- `███░░░░░░░░░░░░░░░░░` 16.8 % · Neutral / phase current ratio = 0.96 ×
- `███░░░░░░░░░░░░░░░░░` 16.4 % · Neutral/phase ratio, 15-min average = 0.99 ×
- `██░░░░░░░░░░░░░░░░░░`  9.9 % · Upward power-gap trend = 0.63
- `█░░░░░░░░░░░░░░░░░░░`  4.6 % · Downward neutral-ratio trend = 0.85

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  0.8 % · Consumption variability, 15 min = 0.12 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Power gap: metered vs. neutral-implied = 0.03 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Phase current = 4.06 A
- `█░░░░░░░░░░░░░░░░░░░`  0.4 % · Voltage-gap persistence score = 0.92 σ
- `█░░░░░░░░░░░░░░░░░░░`  0.4 % · Supply restorations counter = 1

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap, 15-min average pointed to Progressive metering drift.
- Neutral/phase ratio, 15-min average pointed to Progressive metering drift.
- Upward power-gap trend pointed to Progressive metering drift.

## What would change the verdict
- If AI confidence in exact class had been above 100 % (it was 78 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▄█▆▁▆▆▆█▂▅▆▆▃██`
- Voltage V: `▆▃▃▆▅▅▃▁▆▅▅█▆▆▅`
- Persistence σ: `▃▅▆▆▁▁▂▇▄▁▂▃▂▄█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 02:15 | 226.1 | 0.60 | 0.60 | -0.01 | 2.7 | 0.30 | OK | — |
| 02:16 | 225.7 | 0.90 | 0.86 | 0.04 | 3.9 | 0.41 | OK | — |
| 02:17 | 225.8 | 0.90 | 0.88 | 0.02 | 4.0 | 0.49 | OK | — |
| 02:18 | 226.1 | 0.72 | 0.77 | -0.04 | 3.4 | 0.51 | OK | — |
| 02:19 | 226.0 | 0.84 | 0.83 | 0.01 | 3.7 | 0.21 | OK | — |
| 02:20 | 226.0 | 0.54 | 0.53 | 0.01 | 2.5 | 0.19 | OK | — |
| 02:21 | 225.8 | 0.60 | 0.59 | 0.01 | 2.7 | 0.25 | OK | — |
| 02:22 | 225.5 | 0.72 | 0.69 | 0.04 | 3.1 | 0.57 | OK | — |
| 02:23 | 226.1 | 0.66 | 0.69 | -0.03 | 3.1 | 0.36 | OK | — |
| 02:24 | 226.0 | 0.60 | 0.59 | 0.01 | 2.7 | 0.18 | OK | — |
| 02:25 | 226.0 | 0.60 | 0.58 | 0.02 | 2.6 | 0.26 | OK | — |
| 02:26 | 226.4 | 0.78 | 0.77 | 0.01 | 3.5 | 0.29 | OK | — |
| 02:27 | 226.1 | 0.72 | 0.74 | -0.02 | 3.3 | 0.23 | OK | — |
| 02:28 | 226.2 | 0.72 | 0.69 | 0.03 | 3.1 | 0.37 | OK | — |
| 02:29 | 226.0 | 0.90 | 0.87 | 0.03 | 3.9 | 0.63 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Progressive metering drift.
4 × Normal consumption, 1 × Normal capacitive load (Q4)
- Normal consumption · MS212-TN-0162 · 2026-11-22 05:53:00+00:00 · d=0.122
- Normal consumption · MS212-TN-0158 · 2026-11-19 16:06:00+00:00 · d=0.199
- Normal consumption · MS212-TN-0041 · 2026-11-14 14:48:00+00:00 · d=0.254
- Normal consumption · MS212-TN-0108 · 2026-11-19 09:06:00+00:00 · d=0.272
- Normal capacitive load (Q4) · MS212-TN-0119 · 2026-11-18 04:16:00+00:00 · d=0.302

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Compare the meter's instantaneous power with a clamp reference over 5 minutes. (expected: Difference below 1 %)
- [ ] Read the metrology log for calibration events.
- [ ] Replace and bench-test the meter if out of IEC class 1.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_12` · triggers: low_confidence, ewma_disagreement, targeted_class
- B_ewma baseline: `meter_drift` (0.781)
- Engine note: MS212-TN-0003 @ 2026-11-15T02:29:00+00:00: meter_drift (DATA_QUALITY_ISSUE) [confirm, conf=0.78] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `SPLIT: neut_imb_mean_15m (0.9901) <= 1.4089`
- `SPLIT: b_label25_conf (0.7807) <= 0.9998`
- `LEAF: predict 'meter_drift' with purity=0.52 (n=14621 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0067
- Step 3: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.2059
- Step 4: `neut_imb_mean_15m` = 0.9901 (<= 1.4089) → +0.0913
- Step 5: `b_label25_conf` = 0.7807 (<= 0.9998) → +0.1413

**TreeSHAP (log-odds, class `meter_drift`), additivity error 1.24e-05**
- `residual_power_roll_mean_15m` = 0.0081 → +1.3480
- `neutral_imbalance_ratio` = 0.9628 → +0.7419
- `neutral_imbalance_roll_mean_15m` = 0.9901 → +0.7281
- `residual_power_kW_ewma_pos` = 0.6285 → +0.4378
- `neutral_imbalance_ratio_ewma_neg` = 0.8532 → +0.2048

**TreeSHAP by domain**
- Power & Load Residuals: +1.5173
- Neutral & Current: +1.4597
- EWMA Drift & Persistence: +0.8048
- Voltage & Frequency: +0.1929
- Context & Telemetry: +0.0875
- Hardware Tamper & Diagnostics: +0.0391

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9998 (current 0.7807, delta 0.2191).