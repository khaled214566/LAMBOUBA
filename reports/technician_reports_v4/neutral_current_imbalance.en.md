# Technician Field Report: Neutral current imbalance
**Meter:** `MS212-TN-0013` | **Time:** `2026-11-13T04:50:00+00:00` | **Episode:** `EP-MS212-TN-0013-02713`

> MS212-TN-0013: Neutral current imbalance (Equipment fault), likely (93 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Low | Medium | **Within 72 hours** |

## What happened
Much more current on the neutral than on the phase: shared neutral, wiring fault or diversion. On this meter, meter tamper / event sensors: Neutral disturbance sensor (expected none active); meter self-diagnostic: 1 of 15 minutes not OK (expected all OK). Overheating of the neutral conductor and wrong billing.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Likely (93 %)

The AI model first answered Neutral disturbance (47 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: No.
5. Downward power-gap trend was 0.54, above the limit of 0.33.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 1 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 229.7 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.22 kW (gap -0.00 kW (-1 %)) | 0.22 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 1.0 A vs. 1.0 A (×1.01) | about equal (×0.8–1.25) | OK |
| Highest current in window | 1.7 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.97 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.54 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Neutral current imbalance** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `██░░░░░░░░░░░░░░░░░░`  8.2 % · Upward neutral-ratio trend = 1.26
- `█░░░░░░░░░░░░░░░░░░░`  0.9 % · Supply voltage = 229.7 V
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Meter self-diagnostic = WARNING
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Consumption, 15-min average = 0.22 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Neutral-ratio persistence score = 1.26 σ

**Argues against**
- `█████████░░░░░░░░░░░` 43.4 % · Neutral / phase current ratio = 1.11 ×
- `████░░░░░░░░░░░░░░░░` 17.8 % · Power gap: metered vs. neutral-implied = -0.02 kW
- `██░░░░░░░░░░░░░░░░░░` 10.1 % · Power gap, 15-min average = -0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  6.0 % · Neutral/phase ratio, 15-min average = 1.03 ×
- `█░░░░░░░░░░░░░░░░░░░`  4.8 % · Downward power-gap trend = 0.54

## Why not something else
The closest alternative was Neutral disturbance. The readings that separated the two most:
- Neutral disturbance sensor pointed to Neutral disturbance.
- Neutral / phase current ratio pointed to Neutral disturbance.
- Neutral current pointed to Neutral disturbance.

## What would change the verdict
- If Downward power-gap trend had been at or below 0.33 (it was 0.54), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▃▂▇▄▇▂▂▂▇▄█▁▄▂▂`
- Voltage V: `▃▃▅▅▆▅▂▂▁▃▄█▃▅▁`
- Persistence σ: `▁▃▄▂▆▃▅▆▄▃█▄▃▅▇`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 04:36 | 229.9 | 0.12 | 0.13 | -0.01 | 0.6 | 0.10 | OK | — |
| 04:37 | 229.9 | 0.12 | 0.13 | -0.01 | 0.7 | 0.24 | OK | — |
| 04:38 | 230.1 | 0.18 | 0.15 | 0.03 | 0.7 | 0.29 | OK | — |
| 04:39 | 230.1 | 0.24 | 0.24 | -0.00 | 1.1 | 0.18 | OK | — |
| 04:40 | 230.2 | 0.36 | 0.33 | 0.03 | 1.5 | 0.45 | OK | — |
| 04:41 | 230.1 | 0.18 | 0.20 | -0.02 | 0.9 | 0.23 | OK | — |
| 04:42 | 229.8 | 0.24 | 0.26 | -0.02 | 1.1 | 0.36 | OK | — |
| 04:43 | 229.8 | 0.12 | 0.14 | -0.02 | 0.7 | 0.47 | OK | — |
| 04:44 | 229.7 | 0.36 | 0.33 | 0.03 | 1.5 | 0.33 | OK | — |
| 04:45 | 229.9 | 0.18 | 0.18 | -0.00 | 0.9 | 0.21 | OK | — |
| 04:46 | 230.0 | 0.30 | 0.26 | 0.04 | 1.2 | 0.59 | OK | — |
| 04:47 | 230.4 | 0.12 | 0.15 | -0.03 | 0.6 | 0.34 | OK | — |
| 04:48 | 229.9 | 0.24 | 0.24 | 0.00 | 1.2 | 0.23 | OK | — |
| 04:49 | 230.1 | 0.30 | 0.32 | -0.02 | 1.4 | 0.41 | OK | — |
| 04:50 | 229.7 | 0.18 | 0.20 | -0.02 | 0.9 | 0.54 | WARNING | neutral_disturbance |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Neutral current imbalance.
4 × Neutral disturbance, 1 × Normal consumption
- Neutral disturbance · MS212-TN-0164 · 2026-11-19 05:35:00+00:00 · d=1.965
- Normal consumption · MS212-TN-0019 · 2026-11-16 21:57:00+00:00 · d=2.265
- Neutral disturbance · MS212-TN-0118 · 2026-11-20 06:53:00+00:00 · d=2.512
- Neutral disturbance · MS212-TN-0022 · 2026-11-18 07:32:00+00:00 · d=2.594
- Neutral disturbance · MS212-TN-0124 · 2026-11-14 15:36:00+00:00 · d=2.837

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Clamp phase and neutral. (expected: Neutral ≈ phase)
- [ ] Look for a neutral shared with a neighbour.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_6` · triggers: low_confidence
- B_ewma baseline: `neutral_disturbance` (0.470)
- Engine note: MS212-TN-0013 @ 2026-11-13T04:50:00+00:00: neutral_current_imbalance (EQUIPMENT_FAULT) [override, conf=0.93] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: ewma_pwr_neg (0.5381) > 0.3344`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.93 (n=20 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0076
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0290
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0969
- Step 5: `ewma_pwr_neg` = 0.5381 (> 0.3344) → +0.7171

**TreeSHAP (log-odds, class `neutral_current_imbalance`), additivity error 1.24e-05**
- `neutral_imbalance_ratio` = 1.1138 → -2.5640
- `residual_power_kW` = -0.0205 → -1.0515
- `residual_power_roll_mean_15m` = -0.0016 → -0.5995
- `neutral_imbalance_ratio_ewma_pos` = 1.2632 → +0.4814
- `neutral_imbalance_roll_mean_15m` = 1.0326 → -0.3526

**TreeSHAP by domain**
- Neutral & Current: -3.0970
- Power & Load Residuals: -1.5852
- EWMA Drift & Persistence: +0.2522
- Voltage & Frequency: +0.0452
- Hardware Tamper & Diagnostics: +0.0432
- Context & Telemetry: -0.0353

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: ewma_pwr_neg crossing 0.3344 (current 0.5381, delta 0.2037).