# Technician Field Report: Energy register mismatch
**Meter:** `MS212-TN-0035` | **Time:** `2026-11-18T15:52:00+00:00` | **Episode:** `EP-MS212-TN-0035-05451`

> MS212-TN-0035: Energy register mismatch (Metering / data issue), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | High | Low | **Within 72 hours** |

## What happened
The energy register advances more slowly than the measured power implies. On this meter, metered power (15-min avg): 0.24 kW (expected 0.41 kW, implied by the neutral current); neutral vs. phase current: 2.2 A vs. 1.3 A (×1.71) (expected about equal (×0.8–1.25)). About half of the energy is not billed.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Very likely (100 %)

The AI model first answered Constant metering offset (47 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: Yes.
4. Neutral/phase ratio, 15-min average was 1.73 ×, above the limit of 1.41 ×.
5. Share of minutes with diagnostic warning was 0 %, at or below the limit of 7 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.24 kW (gap -0.17 kW (-41 %)) | 0.41 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 2.2 A vs. 1.3 A (×1.71) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.35 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Supply voltage | 222.0 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 3.0 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Energy register mismatch** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `███░░░░░░░░░░░░░░░░░` 17.2 % · Neutral/phase ratio, 15-min average = 1.73 ×
- `██░░░░░░░░░░░░░░░░░░` 11.2 % · Downward power-gap trend = 3.35
- `█░░░░░░░░░░░░░░░░░░░`  4.8 % · Upward neutral-ratio trend = 4.00
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Power-gap persistence score = 3.35 σ
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Voltage variability, 15 min = 0.52 V

**Argues against**
- `█████░░░░░░░░░░░░░░░` 22.6 % · Metered consumption (import) = 0.36 kW
- `███░░░░░░░░░░░░░░░░░` 16.4 % · Neutral / phase current ratio = 1.13 ×
- `█░░░░░░░░░░░░░░░░░░░`  6.7 % · Consumption, 15-min average = 0.24 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.1 % · Power factor = 0.99
- `█░░░░░░░░░░░░░░░░░░░`  2.3 % · Neutral current = 1.86 A

## Why not something else
The closest alternative was Constant metering offset. The readings that separated the two most:
- Neutral/phase ratio, 15-min average pointed to Energy register mismatch.
- Neutral / phase current ratio pointed to Constant metering offset.
- Metered consumption (import) pointed to Constant metering offset.

## What would change the verdict
- If Share of minutes with diagnostic warning had been above 7 % (it was 0 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▃▅▆▁▅▂▅▄▅▅▃▃▅▄█`
- Voltage V: `▄▆▄▄▅▁▃▇▅▃▄▃█▆█`
- Persistence σ: `██████████████▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 15:38 | 220.9 | 0.24 | 0.43 | -0.20 | 2.5 | 4.00 ⚠ | OK | — |
| 15:39 | 221.5 | 0.18 | 0.32 | -0.14 | 1.7 | 4.00 ⚠ | OK | — |
| 15:40 | 220.9 | 0.24 | 0.34 | -0.10 | 1.7 | 4.00 ⚠ | OK | — |
| 15:41 | 220.9 | 0.30 | 0.57 | -0.27 | 3.0 | 4.00 ⚠ | OK | — |
| 15:42 | 221.1 | 0.18 | 0.33 | -0.15 | 1.8 | 4.00 ⚠ | OK | — |
| 15:43 | 220.2 | 0.30 | 0.55 | -0.25 | 2.9 | 4.00 ⚠ | OK | — |
| 15:44 | 220.8 | 0.24 | 0.38 | -0.14 | 1.9 | 4.00 ⚠ | OK | — |
| 15:45 | 221.8 | 0.18 | 0.37 | -0.19 | 2.0 | 4.00 ⚠ | OK | — |
| 15:46 | 221.3 | 0.24 | 0.40 | -0.16 | 2.0 | 4.00 ⚠ | OK | — |
| 15:47 | 220.8 | 0.12 | 0.25 | -0.13 | 1.6 | 4.00 ⚠ | OK | — |
| 15:48 | 221.0 | 0.30 | 0.50 | -0.20 | 2.4 | 4.00 ⚠ | OK | — |
| 15:49 | 220.6 | 0.24 | 0.45 | -0.21 | 2.5 | 4.00 ⚠ | OK | — |
| 15:50 | 222.0 | 0.18 | 0.34 | -0.16 | 1.8 | 4.00 ⚠ | OK | — |
| 15:51 | 221.4 | 0.30 | 0.47 | -0.17 | 2.5 | 4.00 ⚠ | OK | — |
| 15:52 | 222.0 | 0.36 | 0.41 | -0.05 | 1.9 | 3.35 ⚠ | OK | — |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Energy register mismatch.
5 × Energy register mismatch
- Energy register mismatch · MS212-TN-0161 · 2026-11-18 16:51:00+00:00 · d=0.317
- Energy register mismatch · MS212-TN-0062 · 2026-11-16 16:40:00+00:00 · d=0.497
- Energy register mismatch · MS212-TN-0068 · 2026-11-19 16:25:00+00:00 · d=0.548
- Energy register mismatch · MS212-TN-0182 · 2026-11-20 17:09:00+00:00 · d=0.622
- Energy register mismatch · MS212-TN-0014 · 2026-11-19 16:34:00+00:00 · d=0.63

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Read the import register twice, 15 minutes apart, and compare with clamp power × time.
- [ ] Check meter clock synchronisation and register rollover.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_15` · triggers: low_confidence, targeted_class
- B_ewma baseline: `constant_bias` (0.470)
- Engine note: MS212-TN-0035 @ 2026-11-18T15:52:00+00:00: energy_power_mismatch (DATA_QUALITY_ISSUE) [override, conf=1.00] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (1.0000) > 0.5000`
- `SPLIT: neut_imb_mean_15m (1.7345) > 1.4089`
- `SPLIT: diag_not_ok_frac_15m (0.0000) <= 0.0690`
- `LEAF: predict 'energy_power_mismatch' with purity=1.00 (n=4230 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0070
- Step 3: `b_is_drift_bias` = 1.0 (> 0.5000) → +0.2263
- Step 4: `neut_imb_mean_15m` = 1.7345 (> 1.4089) → +0.6716
- Step 5: `diag_not_ok_frac_15m` = 0.0 (<= 0.0690) → +0.0158

**TreeSHAP (log-odds, class `energy_power_mismatch`), additivity error 1.24e-05**
- `derived_load_kW` = 0.36 → -2.0452
- `neutral_imbalance_roll_mean_15m` = 1.7345 → +1.5565
- `neutral_imbalance_ratio` = 1.1314 → -1.4788
- `residual_power_kW_ewma_neg` = 3.3505 → +1.0141
- `load_roll_mean_15m` = 0.24 → -0.6073

**TreeSHAP by domain**
- Power & Load Residuals: -3.5182
- EWMA Drift & Persistence: +1.5051
- Context & Telemetry: -0.1816
- Neutral & Current: -0.1479
- Voltage & Frequency: -0.0678
- Hardware Tamper & Diagnostics: +0.0572

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: diag_not_ok_frac_15m crossing 0.0690 (current 0.0000, delta 0.0690).