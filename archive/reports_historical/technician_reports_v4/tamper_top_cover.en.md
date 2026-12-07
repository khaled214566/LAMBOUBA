# Technician Field Report: Main cover opened
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-14T02:22:00+00:00` | **Episode:** `EP-MS212-TN-0003-00051`

> MS212-TN-0003: Main cover opened (Fraud / tampering), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Low | **Within 72 hours** |

## What happened
The sealed main enclosure of the meter was opened, which is needed to modify its electronics. On this meter, metered power (15-min avg): 0.71 kW (expected 1.14 kW, implied by the neutral current); meter tamper / event sensors: Main cover opened (expected none active). Suspected fraud preparation; the meter's accuracy can no longer be trusted.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Main cover opened (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: Yes.
2. Terminal cover opened (15 min): No.
3. AI confidence in exact class was 100 %, above the limit of 99 %.
4. AI confidence in exact class was 100 %, at or below the limit of 100 %.
5. Power-gap variability was 0.86 kW, above the limit of 0.02 kW.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.71 kW (gap -0.42 kW (-37 %)) | 1.14 kW, implied by the neutral current | **Abnormal** |
| Meter tamper / event sensors | Main cover opened | none active | **Abnormal** |
| Meter self-diagnostic | 3 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 225.5 V | 207–253 V (≈230 V for this distance and load) | OK |
| Neutral vs. phase current | 3.2 A vs. 2.7 A (×1.18) | about equal (×0.8–1.25) | OK |
| Highest current in window | 4.9 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.96 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.42 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Main cover opened** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███████████████░░░░░` 72.9 % · Main cover opened = Yes
- `█░░░░░░░░░░░░░░░░░░░`  4.0 % · Neutral-ratio persistence score = 0.77 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.3 % · Metered consumption (import) = 0.60 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.7 % · Supply restorations counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Supply interruptions counter = 1

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  3.7 % · Neutral/phase ratio, 15-min average = 1.58 ×
- `█░░░░░░░░░░░░░░░░░░░`  3.5 % · Power gap, 15-min average = -0.42 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.0 % · Voltage, 15-min average = 356.7 V
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Voltage variability, 15 min = 271.35 V
- `█░░░░░░░░░░░░░░░░░░░`  1.4 % · Weekend = Yes

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Main cover opened pointed to Main cover opened.
- Power gap, 15-min average pointed to Normal consumption.
- Reactive power Q1 (inductive import) pointed to Normal consumption.

## What would change the verdict
- If AI confidence in exact class had been above 100 % (it was 100 %), the verdict would change.

## Data checks
- ⚠ A voltage of 918 V is physically impossible on a 230 V supply: corrupted data in the window.
- ℹ The power gap was -0.42 kW on average but the last reading is back to +0.00 kW: the condition stopped at 02:22. The verdict describes the minutes before.

## Last 15 minutes
- Power gap kW: `▂▃▁████████████`
- Voltage V: `█▇█▁▁▁▁▁▁▁▁▁▁▁▁`
- Persistence σ: `███▆▄▄▂▂▂▁▁▂▁▁▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 02:08 | 917.7 ⚠ | 0.66 | 2.73 | -2.07 | 3.1 | 4.00 ⚠ | ERROR | — |
| 02:09 | 847.4 ⚠ | 0.66 | 2.43 | -1.77 | 2.9 | 4.00 ⚠ | ERROR | — |
| 02:10 | 876.0 ⚠ | 0.90 | 3.43 | -2.53 | 4.0 | 4.00 ⚠ | ERROR | — |
| 02:11 | 225.1 | 0.54 | 0.57 | -0.03 | 2.6 | 3.18 ⚠ | OK | — |
| 02:12 | 225.9 | 0.78 | 0.76 | 0.02 | 3.4 | 2.02 | OK | — |
| 02:13 | 225.6 | 0.66 | 0.68 | -0.02 | 3.1 | 1.68 | OK | — |
| 02:14 | 225.9 | 0.84 | 0.80 | 0.04 | 3.6 | 0.75 | OK | — |
| 02:15 | 225.6 | 0.66 | 0.71 | -0.05 | 3.3 | 1.08 | OK | — |
| 02:16 | 225.7 | 1.08 | 1.03 | 0.05 | 4.6 | 0.57 | OK | — |
| 02:17 | 226.5 | 0.60 | 0.61 | -0.01 | 2.7 | 0.30 | OK | — |
| 02:18 | 225.7 | 0.78 | 0.79 | -0.01 | 3.5 | 0.30 | OK | — |
| 02:19 | 225.9 | 0.72 | 0.75 | -0.03 | 3.4 | 0.57 | OK | — |
| 02:20 | 225.9 | 0.54 | 0.51 | 0.03 | 2.4 | 0.33 | OK | — |
| 02:21 | 226.2 | 0.66 | 0.63 | 0.03 | 2.9 | 0.56 | OK | — |
| 02:22 | 225.5 | 0.60 | 0.60 | 0.00 | 2.7 | 0.42 | OK | top_cover_opened |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Main cover opened.
2 × Main cover opened, 1 × Normal consumption, 1 × Progressive metering drift, 1 × Normal capacitive load (Q4)
- Main cover opened · MS212-TN-0136 · 2026-11-17 22:23:00+00:00 · d=3.117
- Main cover opened · MS212-TN-0050 · 2026-11-21 01:25:00+00:00 · d=3.365
- Normal consumption · MS212-TN-0036 · 2026-11-14 05:39:00+00:00 · d=3.97
- Progressive metering drift · MS212-TN-0095 · 2026-11-22 21:11:00+00:00 · d=4.339
- Normal capacitive load (Q4) · MS212-TN-0139 · 2026-11-16 04:17:00+00:00 · d=4.527

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Inspect the ultrasonic weld seam of the case for pry marks or cracks.
- [ ] Read the cover-open event timestamp from the meter log.
- [ ] Compare metered current with a clamp reading. (expected: Difference below 2 %)
- [ ] If the seal is broken, replace the meter and send it to the lab.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_42` · triggers: targeted_class
- B_ewma baseline: `tamper_top_cover` (0.997)
- Engine note: MS212-TN-0003 @ 2026-11-14T02:22:00+00:00: tamper_top_cover (FALSIFICATION_ATTACK) [confirm, conf=1.00] — SPLIT: b_is_cover_tamper (1.0000) > 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (1.0000) > 0.5000`
- `SPLIT: flag_term_cover_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_label25_conf (0.9968) > 0.9904`
- `SPLIT: b_label25_conf (0.9968) <= 0.9980`
- `SPLIT: res_pwr_std_15m (0.8616) > 0.0233`
- `LEAF: predict 'tamper_top_cover' with purity=0.92 (n=367 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 1.0 (> 0.5000) → +0.3981
- Step 2: `flag_term_cover_any_15m` = 0.0 (<= 0.5000) → +0.4688
- Step 3: `b_label25_conf` = 0.9968 (> 0.9904) → +0.0361
- Step 4: `b_label25_conf` = 0.9968 (<= 0.9980) → -0.1193
- Step 5: `res_pwr_std_15m` = 0.8616 (> 0.0233) → +0.0653

**TreeSHAP (log-odds, class `tamper_top_cover`), additivity error 1.24e-05**
- `top_cover_opened` = 1.0 → +4.6758
- `neutral_imbalance_ratio_monitoring_score` = 0.7745 → +0.2547
- `neutral_imbalance_roll_mean_15m` = 1.577 → -0.2397
- `residual_power_roll_mean_15m` = -0.424 → -0.2227
- `derived_load_kW` = 0.6 → +0.1480

**TreeSHAP by domain**
- Hardware Tamper & Diagnostics: +4.7027
- Neutral & Current: -0.2398
- EWMA Drift & Persistence: +0.1568
- Context & Telemetry: -0.0878
- Voltage & Frequency: -0.0694
- Power & Load Residuals: -0.0477

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9980 (current 0.9968, delta 0.0012).