# Technician Field Report: Overcurrent
**Meter:** `MS212-TN-0015` | **Time:** `2026-11-14T14:18:00+00:00` | **Episode:** `EP-MS212-TN-0015-01433`

> MS212-TN-0015: Overcurrent (Equipment fault), possible, verify on site (69 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| High | None | Medium | **Within 24 hours** |
- ⚠ current reached 84 A, above the 60 A meter rating

## What happened
Current above the meter's 60 A rating: overload or short circuit downstream. On this meter, metered power (15-min avg): 3.24 kW (expected 9.11 kW, implied by the neutral current); neutral vs. phase current: 45.0 A vs. 16.0 A (×2.81) (expected about equal (×0.8–1.25)). Heating of the meter and cables, fire risk.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Possible, verify on site (69 %)

The AI model answered Overcurrent (69 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 216.9 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 3.24 kW (gap -5.87 kW (-64 %)) | 9.11 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 45.0 A vs. 16.0 A (×2.81) | about equal (×0.8–1.25) | **Abnormal** |
| Highest current in window | 83.7 A | ≤ 60 A (MS212 5(60) A) | **Abnormal** |
| Power-gap persistence score | 3.70 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter self-diagnostic | 7 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 216.9 V | 207–253 V (≈228 V for this distance and load) | OK |
| Grid frequency | 50.01 Hz | 49.5–50.5 Hz | OK |
| Meter tamper / event sensors | None found. | none active | OK |

## Evidence for and against
How the AI model's evidence about **Overcurrent** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████████████░░░░░░░░` 59.5 % · Neutral current = 73.77 A
- `█████░░░░░░░░░░░░░░░` 24.0 % · Power gap: metered vs. neutral-implied = -11.79 kW
- `██░░░░░░░░░░░░░░░░░░`  9.3 % · Neutral / phase current ratio = 4.71 ×
- `█░░░░░░░░░░░░░░░░░░░`  2.3 % · Power gap, 15-min average = -5.87 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.3 % · Meter self-diagnostic = WARNING

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Reactive power Q2 = 1.20 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.9 % · Neutral/phase ratio, 15-min average = 2.84 ×
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Total reactive power = 1.20 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.4 % · Downward power-gap trend = 3.70
- `█░░░░░░░░░░░░░░░░░░░`  0.3 % · Metered export = 3.18 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Neutral current pointed to Overcurrent.
- Power gap: metered vs. neutral-implied pointed to Overcurrent.
- Metered export pointed to Overcurrent.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Overcurrent.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `████████▁▂▁▂▁▂▂`
- Voltage V: `██▁▁▃▃▃▂▅▅▄▄▆▆█`
- Persistence σ: `▂▁▂▂▂▁▁▁▃▅▆▇▇██`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 14:04 | 216.8 | 2.58 | 2.62 | -0.04 | 13.1 | 0.99 | OK | — |
| 14:05 | 216.9 | 3.06 | 3.03 | 0.03 | 15.0 | 0.37 | OK | — |
| 14:06 | 215.3 | 3.48 | 3.45 | 0.03 | 17.2 | 0.61 | OK | — |
| 14:07 | 215.3 | 3.24 | 3.22 | 0.02 | 15.9 | 0.66 | OK | — |
| 14:08 | 215.8 | 3.42 | 3.37 | 0.05 | 16.3 | 1.01 | OK | — |
| 14:09 | 215.8 | 3.36 | 3.37 | -0.01 | 16.5 | 0.55 | OK | — |
| 14:10 | 215.8 | 3.54 | 3.56 | -0.02 | 17.5 | 0.34 | OK | — |
| 14:11 | 215.5 | 3.48 | 3.49 | -0.01 | 17.2 | 0.37 | OK | — |
| 14:12 | 216.3 | 3.18 | 16.93 | -13.75 | 83.7 | 1.46 | WARNING | — |
| 14:13 | 216.3 | 3.12 | 15.10 | -11.98 | 74.3 | 2.22 | WARNING | — |
| 14:14 | 216.1 | 2.82 | 16.34 | -13.52 | 80.4 | 2.75 ⚠ | WARNING | — |
| 14:15 | 216.1 | 3.36 | 15.96 | -12.60 | 77.6 | 3.13 ⚠ | WARNING | — |
| 14:16 | 216.4 | 3.42 | 16.49 | -13.07 | 82.2 | 3.39 ⚠ | WARNING | — |
| 14:17 | 216.4 | 3.36 | 14.79 | -11.43 | 73.9 | 3.57 ⚠ | WARNING | — |
| 14:18 | 216.9 | 3.18 | 14.97 | -11.79 | 73.8 | 3.70 ⚠ | WARNING | — |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Overcurrent.
3 × Normal capacitive load (Q4), 2 × Normal consumption
- Normal consumption · MS212-TN-0104 · 2026-11-21 11:31:00+00:00 · d=5.603
- Normal consumption · MS212-TN-0187 · 2026-11-17 14:56:00+00:00 · d=7.445
- Normal capacitive load (Q4) · MS212-TN-0108 · 2026-11-15 23:05:00+00:00 · d=9.344
- Normal capacitive load (Q4) · MS212-TN-0038 · 2026-11-15 08:34:00+00:00 · d=9.928
- Normal capacitive load (Q4) · MS212-TN-0131 · 2026-11-13 16:33:00+00:00 · d=17.066

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Hot terminals: use thermal camera if available. Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Clamp the phase current. (expected: ≤ 60 A)
- [ ] Check terminal block for heat damage (discoloured plastic).
- [ ] Check the customer breaker rating matches the contract.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `overcurrent` (0.690)
- Engine note: MS212-TN-0015 @ 2026-11-14T14:18:00+00:00: overcurrent (EQUIPMENT_FAULT) [abstain_keep_baseline, conf=0.69] — SPLIT: voltage_V_now (216.9000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (216.9000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.26 (n=669 training episodes).`

**TreeSHAP (log-odds, class `overcurrent`), additivity error 1.24e-05**
- `neutral_current_A` = 73.77 → +6.6169
- `residual_power_kW` = -11.7903 → +2.6744
- `neutral_imbalance_ratio` = 4.7076 → +1.0319
- `residual_power_roll_mean_15m` = -5.8733 → +0.2590
- `derived_q2_kvar` = 1.2 → -0.2144

**TreeSHAP by domain**
- Neutral & Current: +7.5559
- Power & Load Residuals: +2.8487
- Context & Telemetry: -0.2340
- EWMA Drift & Persistence: -0.0410
- Hardware Tamper & Diagnostics: +0.0318
- Voltage & Frequency: +0.0015

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).