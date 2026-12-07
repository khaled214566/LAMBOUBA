# Technician Field Report: Normal consumption
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-13T00:27:00+00:00` | **Episode:** `EP-MS212-TN-0003-00001`

> MS212-TN-0003: Normal consumption (Normal), very likely (100 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
The meter and supply behave as expected. On this meter, the key readings are within their normal ranges. None.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Normal consumption (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: Yes.
5. AI confidence in exact class was 100 %, above the limit of 77 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 219.1 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.10 kW (gap +0.00 kW (+3 %)) | 0.10 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 0.5 A vs. 0.5 A (×0.97) (phase current too small to judge) | about equal (×0.8–1.25) | OK |
| Highest current in window | 7.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.98 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.51 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal consumption** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████████░░░░░░░░░░░░` 37.8 % · Neutral/phase ratio, 15-min average = 0.06 ×
- `██░░░░░░░░░░░░░░░░░░` 10.6 % · Neutral / phase current ratio = 0.97 ×
- `██░░░░░░░░░░░░░░░░░░`  8.2 % · Reactive power Q1 (inductive import) = 0.42 kvar
- `█░░░░░░░░░░░░░░░░░░░`  4.0 % · Power gap: metered vs. neutral-implied = 0.05 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.9 % · Metered consumption (import) = 1.50 kW

**Argues against**
- `██░░░░░░░░░░░░░░░░░░` 10.8 % · Neutral-ratio persistence score = 3.18 σ
- `█░░░░░░░░░░░░░░░░░░░`  3.4 % · Downward voltage-gap trend = 2.84
- `█░░░░░░░░░░░░░░░░░░░`  1.7 % · Voltage variability, 15 min = 56.57 V
- `█░░░░░░░░░░░░░░░░░░░`  0.8 % · Supply interruptions counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Time of day (cyclic) = 0.99

## What would change the verdict
- If AI confidence in exact class had been at or below 77 % (it was 100 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▁▁▁▁▁▁▁▁▁▁▁▁▁█`
- Voltage V: `▁▁▁▁▁▁▁▁▁▁▁▁▁▁█`
- Persistence σ: `▁▁▁▁▁▁▁▁▁▁▁▁▁▁█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 00:13 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:14 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:15 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:16 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:17 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:18 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:19 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:20 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:21 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:22 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:23 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:24 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:25 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:26 | 0.0 ⚠ | 0.00 | 0.00 | 0.00 | 0.0 | 0.01 | OK | — |
| 00:27 | 219.1 | 1.50 | 1.45 | 0.05 | 6.9 | 0.51 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Normal consumption.
3 × Normal capacitive load (Q4), 1 × Normal solar export (Q2), 1 × Normal solar export (Q3)
- Normal capacitive load (Q4) · MS212-TN-0200 · 2026-11-15 06:30:00+00:00 · d=0.308
- Normal solar export (Q2) · MS212-TN-0197 · 2026-11-19 15:47:00+00:00 · d=0.597
- Normal capacitive load (Q4) · MS212-TN-0178 · 2026-11-19 00:22:00+00:00 · d=0.748
- Normal capacitive load (Q4) · MS212-TN-0111 · 2026-11-15 10:26:00+00:00 · d=0.807
- Normal solar export (Q3) · MS212-TN-0148 · 2026-11-20 13:53:00+00:00 · d=0.944

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] No field visit needed. The alert was cleared by verification.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_9` · triggers: ewma_disagreement
- B_ewma baseline: `normal` (1.000)
- Engine note: MS212-TN-0003 @ 2026-11-13T00:27:00+00:00: normal (NORMAL) [confirm, conf=1.00] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.9999) > 0.7682`
- `LEAF: predict 'normal' with purity=0.28 (n=33778 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0069
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0048
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0214
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1161
- Step 5: `b_label25_conf` = 0.9999 (> 0.7682) → +0.0672

**TreeSHAP (log-odds, class `normal`), additivity error 1.24e-05**
- `neutral_imbalance_roll_mean_15m` = 0.0646 → +1.8294
- `neutral_imbalance_ratio_monitoring_score` = 3.1782 → -0.5226
- `neutral_imbalance_ratio` = 0.9691 → +0.5127
- `derived_q1_kvar` = 0.42 → +0.3952
- `residual_power_kW` = 0.0463 → +0.1936

**TreeSHAP by domain**
- Neutral & Current: +2.4423
- EWMA Drift & Persistence: -0.6113
- Context & Telemetry: +0.5418
- Power & Load Residuals: +0.4281
- Hardware Tamper & Diagnostics: +0.1515
- Voltage & Frequency: -0.0293

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.7682 (current 0.9999, delta 0.2318).