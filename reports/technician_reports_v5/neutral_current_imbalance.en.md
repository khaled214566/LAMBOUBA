# Technician Field Report: Neutral current imbalance
**Meter:** `MS212-TN-0053` | **Time:** `2026-11-19T03:54:00+00:00` | **Episode:** `EP-MS212-TN-0053-08512`

> MS212-TN-0053: Neutral current imbalance (Equipment fault), likely (89 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Low | Medium | **Within 72 hours** |

## What happened
Much more current on the neutral than on the phase: shared neutral, wiring fault or diversion. On this meter, metered power (15-min avg): 0.42 kW (expected 0.58 kW, implied by the neutral current); neutral vs. phase current: 2.7 A vs. 2.0 A (×1.36) (expected about equal (×0.8–1.25)). Overheating of the neutral conductor and wrong billing.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Likely (89 %)

The AI model answered Neutral current imbalance (89 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 224.6 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.42 kW (gap -0.15 kW (-27 %)) | 0.58 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 2.7 A vs. 2.0 A (×1.36) | about equal (×0.8–1.25) | **Abnormal** |
| Meter self-diagnostic | 1 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 224.6 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 9.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.03 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 2.09 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |

## Evidence for and against
How the AI model's evidence about **Neutral current imbalance** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████████░░░░░░░░░░░` 45.6 % · Neutral / phase current ratio = 2.58 ×
- `███░░░░░░░░░░░░░░░░░` 12.6 % · Power gap: metered vs. neutral-implied = -0.66 kW
- `██░░░░░░░░░░░░░░░░░░`  8.8 % · Downward power-gap trend = 2.09
- `█░░░░░░░░░░░░░░░░░░░`  4.4 % · Upward neutral-ratio trend = 2.16
- `█░░░░░░░░░░░░░░░░░░░`  4.2 % · Voltage gap vs. expected = -5.0 V

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  5.2 % · Consumption variability, 15 min = 0.11 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.4 % · Neutral/phase ratio, 15-min average = 1.34 ×
- `█░░░░░░░░░░░░░░░░░░░`  2.3 % · Meter self-diagnostic = OK
- `█░░░░░░░░░░░░░░░░░░░`  1.3 % · Household type = family_home
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Supply interruptions counter = 3

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Neutral / phase current ratio pointed to Neutral current imbalance.
- Power gap: metered vs. neutral-implied pointed to Neutral current imbalance.
- Neutral-ratio persistence score pointed to Neutral current imbalance.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Neutral current imbalance.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `█████████████▁▅`
- Voltage V: `▅▁▃▅▇▆▃▂▅█▆▄▄▆▆`
- Persistence σ: `▁▂▂▁▁▂▂▂▁▂▁▁▁▅█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 03:40 | 224.1 | 0.42 | 0.42 | -0.00 | 2.0 | 0.10 | OK | — |
| 03:41 | 223.0 | 0.48 | 0.50 | -0.02 | 2.4 | 0.30 | OK | — |
| 03:42 | 223.7 | 0.42 | 0.39 | 0.03 | 1.8 | 0.30 | OK | — |
| 03:43 | 224.2 | 0.30 | 0.32 | -0.02 | 1.5 | 0.24 | OK | — |
| 03:44 | 224.7 | 0.30 | 0.29 | 0.01 | 1.3 | 0.13 | OK | — |
| 03:45 | 224.4 | 0.54 | 0.51 | 0.03 | 2.4 | 0.47 | OK | — |
| 03:46 | 223.7 | 0.36 | 0.36 | 0.00 | 1.7 | 0.34 | OK | — |
| 03:47 | 223.2 | 0.66 | 0.68 | -0.02 | 3.3 | 0.28 | OK | — |
| 03:48 | 224.1 | 0.42 | 0.42 | 0.00 | 1.9 | 0.18 | OK | — |
| 03:49 | 225.1 | 0.30 | 0.32 | -0.02 | 1.4 | 0.36 | OK | — |
| 03:50 | 224.6 | 0.60 | 0.58 | 0.01 | 2.7 | 0.17 | OK | — |
| 03:51 | 223.8 | 0.30 | 0.29 | 0.01 | 1.4 | 0.17 | OK | — |
| 03:52 | 223.9 | 0.36 | 0.37 | -0.01 | 1.7 | 0.10 | OK | — |
| 03:53 | 224.5 | 0.48 | 2.14 | -1.66 | 9.8 | 1.27 | WARNING | — |
| 03:54 | 224.6 | 0.42 | 1.08 | -0.66 | 5.0 | 2.09 | OK | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Neutral current imbalance.
3 × Energy register mismatch, 2 × Constant metering offset
- Constant metering offset · MS212-TN-0018 · 2026-11-19 23:38:00+00:00 · d=1.108
- Energy register mismatch · MS212-TN-0096 · 2026-11-17 05:23:00+00:00 · d=1.665
- Constant metering offset · MS212-TN-0018 · 2026-11-19 00:50:00+00:00 · d=1.769
- Energy register mismatch · MS212-TN-0032 · 2026-11-21 07:23:00+00:00 · d=1.938
- Energy register mismatch · MS212-TN-0153 · 2026-11-16 09:41:00+00:00 · d=1.939

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Clamp phase and neutral. (expected: Neutral ≈ phase)
- [ ] Look for a neutral shared with a neighbour.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `neutral_current_imbalance` (0.887)
- Engine note: MS212-TN-0053 @ 2026-11-19T03:54:00+00:00: neutral_current_imbalance (EQUIPMENT_FAULT) [confirm, conf=0.89] — SPLIT: voltage_V_now (224.6000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (224.6000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.26 (n=669 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 224.6 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0088
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0550
- Step 5: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.1119

**TreeSHAP (log-odds, class `neutral_current_imbalance`), additivity error 1.24e-05**
- `neutral_imbalance_ratio` = 2.5812 → +4.9051
- `residual_power_kW` = -0.6641 → +1.3595
- `residual_power_kW_ewma_neg` = 2.0878 → +0.9526
- `load_roll_std_15m` = 0.1122 → -0.5625
- `neutral_imbalance_ratio_ewma_pos` = 2.1596 → +0.4741

**TreeSHAP by domain**
- Neutral & Current: +4.7686
- EWMA Drift & Persistence: +1.9627
- Power & Load Residuals: +0.7922
- Voltage & Frequency: +0.4282
- Hardware Tamper & Diagnostics: -0.2433
- Context & Telemetry: -0.1983

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).