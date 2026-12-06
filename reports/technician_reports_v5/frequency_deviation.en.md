# Technician Field Report: Frequency deviation
**Meter:** `MS212-TN-0092` | **Time:** `2026-11-25T11:11:00+00:00` | **Episode:** `EP-MS212-TN-0092-17902`

> MS212-TN-0092: Frequency deviation (Grid event), likely (89 %). Visit: within a week.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Low | None | Low | **Within a week** |

## What happened
Grid frequency away from 50 Hz, a system-wide generation/load imbalance or a local islanded source. On this meter, metered power (15-min avg): 2.88 kW (expected 1.68 kW, implied by the neutral current); grid frequency: 49.24 Hz (expected 49.5–50.5 Hz). Usually a network-level event; if only this meter, suspect a local generator.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Likely (89 %)

The AI model answered Frequency deviation (89 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 213.2 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 2.88 kW (gap +1.20 kW (+71 %)) | 1.68 kW, implied by the neutral current | **Abnormal** |
| Grid frequency | 49.24 Hz | 49.5–50.5 Hz | **Abnormal** |
| Supply voltage | 213.2 V | 207–253 V (≈228 V for this distance and load) | OK |
| Neutral vs. phase current | 13.5 A vs. 13.5 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 15.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Power-gap persistence score | 0.50 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Frequency deviation** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████████████░░░░░░░` 66.2 % · Frequency deviation from 50 Hz = 0.76 Hz
- `███░░░░░░░░░░░░░░░░░` 16.9 % · Supply voltage = 213.2 V
- `█░░░░░░░░░░░░░░░░░░░`  0.3 % · Grid frequency = 49.24 Hz
- `█░░░░░░░░░░░░░░░░░░░`  0.0 % · Weekend = No
- `█░░░░░░░░░░░░░░░░░░░`  0.0 % · Neutral current = 12.63 A

**Argues against**
- `██░░░░░░░░░░░░░░░░░░`  9.0 % · Time of day (cyclic) = -0.98
- `█░░░░░░░░░░░░░░░░░░░`  5.8 % · Time of day (cyclic) = 0.21
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Metered consumption (import) = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.2 % · Consumption, 15-min average = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.1 % · Metered export = 2.58 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Frequency deviation from 50 Hz pointed to Frequency deviation.
- Metered export pointed to Frequency deviation.
- Supply voltage pointed to Frequency deviation.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Frequency deviation.

## Data checks
- ℹ 6 of 15 minutes have no voltage reading.
- ℹ The power gap was +1.20 kW on average but the last reading is back to -0.04 kW: the condition stopped at 11:11. The verdict describes the minutes before.

## Last 15 minutes
- Power gap kW: `████▇▇▁▁▁▁▁▁▁▁▁`
- Voltage V: `      ▇▃▃█▅▁▅▂▆`
- Persistence σ: `██████▇▄▃▂▁▂▁▂▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 10:57 | — | 3.00 | 0.00 | 3.00 | — | 4.00 ⚠ | OK | — |
| 10:58 | — | 3.18 | 0.00 | 3.18 | — | 4.00 ⚠ | OK | — |
| 10:59 | — | 3.12 | 0.00 | 3.12 | — | 4.00 ⚠ | OK | — |
| 11:00 | — | 3.00 | 0.00 | 3.00 | — | 4.00 ⚠ | OK | — |
| 11:01 | — | 2.70 | 0.00 | 2.70 | — | 4.00 ⚠ | OK | — |
| 11:02 | — | 2.94 | 0.00 | 2.94 | — | 4.00 ⚠ | OK | — |
| 11:03 | 213.3 | 2.70 | 2.62 | 0.08 | 12.5 | 3.69 ⚠ | OK | — |
| 11:04 | 212.5 | 3.06 | 3.10 | -0.04 | 15.1 | 2.08 | OK | — |
| 11:05 | 212.5 | 2.64 | 2.63 | 0.01 | 12.7 | 1.54 | OK | — |
| 11:06 | 213.6 | 2.22 | 2.24 | -0.02 | 10.6 | 0.85 | OK | — |
| 11:07 | 212.8 | 2.94 | 2.93 | 0.01 | 14.1 | 0.72 | OK | — |
| 11:08 | 212.0 | 3.06 | 3.02 | 0.04 | 14.6 | 0.94 | OK | — |
| 11:09 | 212.9 | 3.06 | 3.10 | -0.04 | 15.1 | 0.47 | OK | — |
| 11:10 | 212.3 | 3.00 | 2.93 | 0.07 | 14.3 | 0.90 | OK | — |
| 11:11 | 213.2 | 2.58 | 2.62 | -0.04 | 12.6 | 0.50 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Frequency deviation.
2 × Energy register mismatch, 1 × Constant metering offset, 1 × Normal solar export (Q3), 1 × Normal solar export (Q2)
- Constant metering offset · MS212-TN-0017 · 2026-11-17 05:59:00+00:00 · d=34.937
- Normal solar export (Q3) · MS212-TN-0022 · 2026-11-21 14:18:00+00:00 · d=35.322
- Normal solar export (Q2) · MS212-TN-0099 · 2026-11-21 12:22:00+00:00 · d=35.329
- Energy register mismatch · MS212-TN-0141 · 2026-11-14 01:49:00+00:00 · d=35.345
- Energy register mismatch · MS212-TN-0022 · 2026-11-14 08:24:00+00:00 · d=35.402

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Check whether neighbouring meters see the same frequency.
- [ ] If isolated, look for a generator or inverter running in island mode.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `frequency_deviation` (0.887)
- Engine note: MS212-TN-0092 @ 2026-11-25T11:11:00+00:00: frequency_deviation (GENUINE_GRID_EVENT) [abstain_keep_baseline, conf=0.89] — SPLIT: voltage_V_now (213.2000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (213.2000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.26 (n=669 training episodes).`

**TreeSHAP (log-odds, class `frequency_deviation`), additivity error 1.24e-05**
- `abs_freq_dev_Hz` = 0.76 → +8.1821
- `voltage_V` = 213.2 → +2.0866
- `cos_time` = -0.9772 → -1.1072
- `sin_time` = 0.2122 → -0.7221
- `derived_load_kW` = 0.0 → -0.1502

**TreeSHAP by domain**
- Voltage & Frequency: +10.3060
- Context & Telemetry: -1.8331
- Power & Load Residuals: -0.1959
- Neutral & Current: +0.0093
- EWMA Drift & Persistence: +0.0026
- Hardware Tamper & Diagnostics: +0.0000

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).