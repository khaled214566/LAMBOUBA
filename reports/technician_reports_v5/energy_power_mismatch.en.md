# Technician Field Report: Energy register mismatch
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-16T14:51:00+00:00` | **Episode:** `EP-MS212-TN-0006-00609`

> MS212-TN-0006: Energy register mismatch (Metering / data issue), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | High | Low | **Within 72 hours** |

## What happened
The energy register advances more slowly than the measured power implies. On this meter, the key readings are within their normal ranges. About half of the energy is not billed.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Very likely (100 %)

The AI model answered Energy register mismatch (100 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 217.6 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: Yes.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 217.6 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.84 kW (gap -0.03 kW (-3 %)) | 0.87 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 4.2 A vs. 4.1 A (×1.04) | about equal (×0.8–1.25) | OK |
| Highest current in window | 5.3 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 1.44 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Energy register mismatch** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███████░░░░░░░░░░░░░` 36.9 % · Neutral / phase current ratio = 1.71 ×
- `███░░░░░░░░░░░░░░░░░` 16.3 % · Power gap: metered vs. neutral-implied = -0.38 kW
- `██░░░░░░░░░░░░░░░░░░` 11.0 % · Power factor = 0.83
- `█░░░░░░░░░░░░░░░░░░░`  4.9 % · Neutral/phase ratio, 15-min average = 1.05 ×
- `█░░░░░░░░░░░░░░░░░░░`  4.1 % · Downward power-gap trend = 1.44

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  2.7 % · Supply restorations counter = 3
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Downward voltage-gap trend = 0.36
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Time of day (cyclic) = -0.73
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Metered export = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Voltage variability, 15 min = 0.69 V

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Neutral / phase current ratio pointed to Energy register mismatch.
- Reactive power Q4 (capacitive import) pointed to Energy register mismatch.
- Power gap: metered vs. neutral-implied pointed to Energy register mismatch.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Energy register mismatch.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▇█▇█▇█▇█▇▇█▇█▇▁`
- Voltage V: `▃▃▁▃▂▃▃▃▃▆▇▆█▄▄`
- Persistence σ: `▂▂▃▁▂▁▁▁▃▂▂▁▃▂█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 14:37 | 217.2 | 0.72 | 0.75 | -0.03 | 3.6 | 0.38 | OK | — |
| 14:38 | 216.9 | 0.90 | 0.87 | 0.03 | 4.1 | 0.38 | OK | — |
| 14:39 | 216.3 | 0.72 | 0.77 | -0.04 | 3.7 | 0.51 | OK | — |
| 14:40 | 216.9 | 1.02 | 1.01 | 0.01 | 4.8 | 0.22 | OK | — |
| 14:41 | 216.6 | 1.02 | 1.04 | -0.02 | 5.1 | 0.35 | OK | — |
| 14:42 | 217.2 | 0.96 | 0.94 | 0.02 | 4.5 | 0.23 | OK | — |
| 14:43 | 217.2 | 0.78 | 0.79 | -0.01 | 3.8 | 0.16 | OK | — |
| 14:44 | 217.2 | 0.90 | 0.88 | 0.02 | 4.3 | 0.25 | OK | — |
| 14:45 | 217.1 | 0.78 | 0.82 | -0.04 | 4.0 | 0.45 | OK | — |
| 14:46 | 218.1 | 0.96 | 0.97 | -0.01 | 4.6 | 0.38 | OK | — |
| 14:47 | 218.4 | 0.78 | 0.75 | 0.03 | 3.5 | 0.37 | OK | — |
| 14:48 | 218.0 | 0.66 | 0.68 | -0.02 | 3.3 | 0.23 | OK | — |
| 14:49 | 218.9 | 0.84 | 0.80 | 0.04 | 3.9 | 0.46 | OK | — |
| 14:50 | 217.3 | 1.08 | 1.11 | -0.03 | 5.3 | 0.34 | OK | — |
| 14:51 | 217.6 | 0.54 | 0.92 | -0.38 | 5.1 | 1.44 | OK | — |

## Similar past cases
4 of the 5 most similar past episodes were confirmed as Energy register mismatch.
4 × Energy register mismatch, 1 × Constant metering offset
- Energy register mismatch · MS212-TN-0059 · 2026-11-18 01:20:00+00:00 · d=0.118
- Constant metering offset · MS212-TN-0174 · 2026-11-19 00:30:00+00:00 · d=0.312
- Energy register mismatch · MS212-TN-0128 · 2026-11-14 18:52:00+00:00 · d=0.352
- Energy register mismatch · MS212-TN-0029 · 2026-11-15 06:49:00+00:00 · d=0.403
- Energy register mismatch · MS212-TN-0105 · 2026-11-19 07:25:00+00:00 · d=0.524

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Read the import register twice, 15 minutes apart, and compare with clamp power × time.
- [ ] Check meter clock synchronisation and register rollover.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_6` · triggers: targeted_class
- B_ewma baseline: `energy_power_mismatch` (0.999)
- Engine note: MS212-TN-0006 @ 2026-11-16T14:51:00+00:00: energy_power_mismatch (DATA_QUALITY_ISSUE) [abstain_keep_baseline, conf=1.00] — SPLIT: voltage_V_now (217.6000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (217.6000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `LEAF: predict 'constant_bias' with purity=0.33 (n=34496 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 217.6 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0083
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0411
- Step 5: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.1755

**TreeSHAP (log-odds, class `energy_power_mismatch`), additivity error 1.24e-05**
- `neutral_imbalance_ratio` = 1.7066 → +3.7978
- `residual_power_kW` = -0.3816 → +1.6835
- `derived_power_factor` = 0.8321 → +1.1321
- `neutral_imbalance_roll_mean_15m` = 1.0513 → +0.5036
- `residual_power_kW_ewma_neg` = 1.4353 → +0.4234

**TreeSHAP by domain**
- Neutral & Current: +4.3933
- Power & Load Residuals: +3.1904
- Voltage & Frequency: -0.4846
- Context & Telemetry: -0.2734
- EWMA Drift & Persistence: +0.1027
- Hardware Tamper & Diagnostics: +0.0946

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).