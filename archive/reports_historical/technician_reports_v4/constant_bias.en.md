# Technician Field Report: Constant metering offset
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-13T20:04:00+00:00` | **Episode:** `EP-MS212-TN-0003-00040`

> MS212-TN-0003: Constant metering offset (Metering / data issue), likely (82 %). Visit: within a week.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | Medium | Medium | **Within a week** |

## What happened
The meter over- or under-reads by a fixed percentage (calibration or current-sensor error). On this meter, the key readings are within their normal ranges. Billing is wrong by a fixed percentage: lost revenue if under-reading, customer over-billed if over-reading.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Likely (82 %)

The AI model first answered Energy register mismatch (100 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: Yes.
4. Neutral/phase ratio, 15-min average was 1.07 ×, at or below the limit of 1.41 ×.
5. AI confidence in exact class was 100 %, above the limit of 100 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 220.3 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 1.20 kW (gap -0.04 kW (-3 %)) | 1.24 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 5.8 A vs. 5.6 A (×1.03) | about equal (×0.8–1.25) | OK |
| Highest current in window | 7.6 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 1.60 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |
| Growth rate of the power-gap score | -0.017 σ/min | rising = drift, flat = fixed offset | — |

## Evidence for and against
How the AI model's evidence about **Constant metering offset** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `██░░░░░░░░░░░░░░░░░░`  8.5 % · Neutral/phase ratio, 15-min average = 1.07 ×
- `█░░░░░░░░░░░░░░░░░░░`  7.1 % · Downward power-gap trend = 1.60
- `█░░░░░░░░░░░░░░░░░░░`  4.3 % · Power-gap persistence score = 1.60 σ
- `█░░░░░░░░░░░░░░░░░░░`  3.7 % · Power gap, 15-min average = -0.04 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.7 % · Upward neutral-ratio trend = 1.58

**Argues against**
- `████████░░░░░░░░░░░░` 37.6 % · Neutral / phase current ratio = 1.99 ×
- `█░░░░░░░░░░░░░░░░░░░`  7.1 % · Neutral-ratio persistence score = 1.58 σ
- `█░░░░░░░░░░░░░░░░░░░`  5.4 % · Consumption, 15-min average = 1.20 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.9 % · Metered consumption (import) = 0.54 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Household type = high_usage_home

## Why not something else
The closest alternative was Energy register mismatch. The readings that separated the two most:
- Neutral / phase current ratio pointed to Energy register mismatch.
- Power gap: metered vs. neutral-implied pointed to Energy register mismatch.
- Metered consumption (import) pointed to Energy register mismatch.

## What would change the verdict
- If AI confidence in exact class had been at or below 100 % (it was 100 %), the verdict would change.

## Data checks
- ℹ The AI model was 100 % sure of Energy register mismatch before it was overruled.

## Last 15 minutes
- Power gap kW: `▇█▇█▇██▇██▇█▇▇▁`
- Voltage V: `▇██▇▇▄▁▆▃▁▃▆▄▁▆`
- Persistence σ: `▇▆▃▃▂▁▃▁▂▁▁▁▂▃█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 19:50 | 220.5 | 1.20 | 1.23 | -0.03 | 5.7 | 1.40 | OK | — |
| 19:51 | 220.6 | 1.14 | 1.12 | 0.02 | 5.2 | 1.17 | OK | — |
| 19:52 | 220.6 | 1.26 | 1.28 | -0.02 | 6.0 | 0.58 | OK | — |
| 19:53 | 220.5 | 1.14 | 1.13 | 0.01 | 5.2 | 0.48 | OK | — |
| 19:54 | 220.5 | 1.44 | 1.44 | -0.00 | 6.8 | 0.29 | OK | — |
| 19:55 | 220.1 | 1.08 | 1.08 | 0.00 | 5.0 | 0.22 | OK | — |
| 19:56 | 219.7 | 1.32 | 1.28 | 0.04 | 6.0 | 0.56 | OK | — |
| 19:57 | 220.4 | 1.20 | 1.22 | -0.02 | 5.7 | 0.20 | OK | — |
| 19:58 | 220.0 | 1.32 | 1.30 | 0.02 | 6.1 | 0.31 | OK | — |
| 19:59 | 219.7 | 1.20 | 1.20 | 0.00 | 5.6 | 0.22 | OK | — |
| 20:00 | 219.9 | 1.62 | 1.64 | -0.01 | 7.6 | 0.17 | OK | — |
| 20:01 | 220.4 | 1.20 | 1.18 | 0.02 | 5.4 | 0.23 | OK | — |
| 20:02 | 220.1 | 1.20 | 1.23 | -0.03 | 5.8 | 0.39 | OK | — |
| 20:03 | 219.7 | 1.14 | 1.17 | -0.03 | 5.5 | 0.57 | OK | — |
| 20:04 | 220.3 | 0.54 | 1.07 | -0.53 | 5.1 | 1.60 | OK | — |

## Similar past cases
1 of the 5 most similar past episodes were confirmed as Constant metering offset.
4 × Energy register mismatch, 1 × Constant metering offset
- Energy register mismatch · MS212-TN-0024 · 2026-11-20 14:46:00+00:00 · d=0.705
- Constant metering offset · MS212-TN-0185 · 2026-11-15 13:06:00+00:00 · d=0.713
- Energy register mismatch · MS212-TN-0135 · 2026-11-15 19:33:00+00:00 · d=0.736
- Energy register mismatch · MS212-TN-0026 · 2026-11-18 19:06:00+00:00 · d=0.789
- Energy register mismatch · MS212-TN-0125 · 2026-11-13 18:11:00+00:00 · d=0.811

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] With all loads off (main breaker open), the meter must read zero power. (expected: 0.00 kW)
- [ ] Clamp the live conductor under load and compare with the meter display. (expected: Difference below 1 % (IEC class 1))
- [ ] If out of class, replace the meter and send it for bench calibration.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_13` · triggers: targeted_class
- B_ewma baseline: `energy_power_mismatch` (1.000)
- Engine note: MS212-TN-0003 @ 2026-11-13T20:04:00+00:00: constant_bias (DATA_QUALITY_ISSUE) [override, conf=0.82] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `SPLIT: neut_imb_mean_15m (1.0683) <= 1.4089`
- `SPLIT: b_label25_conf (0.9999) > 0.9998`
- `LEAF: predict 'constant_bias' with purity=0.82 (n=7204 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0067
- Step 3: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.2386
- Step 4: `neut_imb_mean_15m` = 1.0683 (<= 1.4089) → +0.0994
- Step 5: `b_label25_conf` = 0.9999 (> 0.9998) → +0.3953

**TreeSHAP (log-odds, class `constant_bias`), additivity error 1.24e-05**
- `neutral_imbalance_ratio` = 1.9893 → -1.8248
- `neutral_imbalance_roll_mean_15m` = 1.0683 → +0.4113
- `neutral_imbalance_ratio_monitoring_score` = 1.5782 → -0.3444
- `residual_power_kW_ewma_neg` = 1.5986 → +0.3426
- `load_roll_mean_15m` = 1.2 → -0.2600

**TreeSHAP by domain**
- Neutral & Current: -1.4537
- EWMA Drift & Persistence: +0.4308
- Power & Load Residuals: -0.1036
- Context & Telemetry: -0.1021
- Voltage & Frequency: -0.0869
- Hardware Tamper & Diagnostics: -0.0127

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9998 (current 0.9999, delta 0.0001).