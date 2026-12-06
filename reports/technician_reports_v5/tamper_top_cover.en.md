# Technician Field Report: Main cover opened
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-13T05:17:00+00:00` | **Episode:** `EP-MS212-TN-0006-00034`

> MS212-TN-0006: Main cover opened (Fraud / tampering), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Low | **Within 72 hours** |

## What happened
The sealed main enclosure of the meter was opened, which is needed to modify its electronics. On this meter, meter tamper / event sensors: Main cover opened (expected none active); meter self-diagnostic: 2 of 15 minutes not OK (expected all OK). Suspected fraud preparation; the meter's accuracy can no longer be trusted.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Main cover opened (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 224.2 V, at or below the limit of 248.4 V.
2. AI said cover tamper: Yes.
3. Main cover opened (15 min): Yes.
4. AI confidence in category was 100 %, above the limit of 93 %.
5. Terminal cover opened (15 min): No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Main cover opened | none active | **Abnormal** |
| Meter self-diagnostic | 2 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 224.2 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.59 kW (gap +0.00 kW (+1 %)) | 0.59 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 2.7 A vs. 2.8 A (×0.99) | about equal (×0.8–1.25) | OK |
| Highest current in window | 4.2 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.02 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.34 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Main cover opened** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███████████████░░░░░` 76.8 % · Main cover opened = Yes
- `█░░░░░░░░░░░░░░░░░░░`  3.2 % · Voltage variability, 15 min = 0.62 V
- `█░░░░░░░░░░░░░░░░░░░`  2.5 % · Neutral-ratio persistence score = 0.69 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.1 % · Neutral/phase ratio, 15-min average = 0.99 ×
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Consumption variability, 15 min = 0.17 kW

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Supply restorations counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Time of day (cyclic) = 0.98
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Phase current = 2.54 A
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Household type = high_usage_home
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Communication delay = 6 s

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Main cover opened pointed to Main cover opened.
- Upward power-gap trend pointed to Normal consumption.
- Neutral-ratio persistence score pointed to Normal consumption.

## What would change the verdict
- If AI confidence in category had been at or below 93 % (it was 100 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▅▃▆▄▆▁█▂▆▁▄▇▄▅▂`
- Voltage V: `▆▅█▅▂▅▇▄▃▂▅▄▃▁▅`
- Persistence σ: `▁▁▃▁▆▆█▄▂▆▃▆▄▅▃`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 05:03 | 224.6 | 0.42 | 0.40 | 0.02 | 1.9 | 0.20 | OK | — |
| 05:04 | 224.1 | 0.60 | 0.61 | -0.01 | 2.9 | 0.19 | OK | — |
| 05:05 | 225.1 | 0.42 | 0.39 | 0.03 | 1.8 | 0.34 | OK | — |
| 05:06 | 224.3 | 0.78 | 0.78 | -0.00 | 3.6 | 0.20 | OK | — |
| 05:07 | 223.2 | 0.42 | 0.39 | 0.03 | 1.8 | 0.52 | ERROR | — |
| 05:08 | 224.0 | 0.36 | 0.41 | -0.05 | 1.9 | 0.52 | OK | — |
| 05:09 | 224.9 | 0.54 | 0.48 | 0.06 | 2.3 | 0.62 | OK | — |
| 05:10 | 223.8 | 0.72 | 0.75 | -0.03 | 3.5 | 0.38 | OK | — |
| 05:11 | 223.6 | 0.78 | 0.76 | 0.02 | 3.5 | 0.28 | OK | — |
| 05:12 | 223.3 | 0.54 | 0.58 | -0.04 | 2.8 | 0.50 | OK | — |
| 05:13 | 224.1 | 0.42 | 0.42 | 0.00 | 1.9 | 0.31 | OK | — |
| 05:14 | 223.9 | 0.72 | 0.68 | 0.04 | 3.2 | 0.50 | WARNING | — |
| 05:15 | 223.5 | 0.72 | 0.72 | 0.00 | 3.4 | 0.36 | OK | — |
| 05:16 | 222.9 | 0.90 | 0.89 | 0.01 | 4.1 | 0.41 | OK | — |
| 05:17 | 224.2 | 0.54 | 0.57 | -0.03 | 2.7 | 0.34 | OK | top_cover_opened |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Main cover opened.
5 × Main cover opened
- Main cover opened · MS212-TN-0082 · 2026-11-16 20:19:00+00:00 · d=0.603
- Main cover opened · MS212-TN-0104 · 2026-11-17 17:32:00+00:00 · d=0.718
- Main cover opened · MS212-TN-0141 · 2026-11-19 05:03:00+00:00 · d=0.778
- Main cover opened · MS212-TN-0002 · 2026-11-17 05:07:00+00:00 · d=0.784
- Main cover opened · MS212-TN-0090 · 2026-11-22 05:23:00+00:00 · d=0.848

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Inspect the ultrasonic weld seam of the case for pry marks or cracks.
- [ ] Read the cover-open event timestamp from the meter log.
- [ ] Compare metered current with a clamp reading. (expected: Difference below 2 %)
- [ ] If the seal is broken, replace the meter and send it to the lab.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_30` · triggers: targeted_class
- B_ewma baseline: `tamper_top_cover` (0.998)
- Engine note: MS212-TN-0006 @ 2026-11-13T05:17:00+00:00: tamper_top_cover (FALSIFICATION_ATTACK) [confirm, conf=1.00] — SPLIT: voltage_V_now (224.2000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (224.2000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (1.0000) > 0.5000`
- `SPLIT: flag_top_cover_any_15m (1.0000) > 0.5000`
- `SPLIT: b_tier1_conf (0.9985) > 0.9330`
- `SPLIT: flag_term_cover_any_15m (0.0000) <= 0.5000`
- `LEAF: predict 'tamper_top_cover' with purity=0.99 (n=5565 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 224.2 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 1.0 (> 0.5000) → +0.4130
- Step 3: `flag_top_cover_any_15m` = 1.0 (> 0.5000) → +0.4785
- Step 4: `b_tier1_conf` = 0.9985 (> 0.9330) → +0.0165
- Step 5: `flag_term_cover_any_15m` = 0.0 (<= 0.5000) → +0.0060

**TreeSHAP (log-odds, class `tamper_top_cover`), additivity error 1.24e-05**
- `top_cover_opened` = 1.0 → +6.1498
- `voltage_roll_std_15m` = 0.6161 → +0.2589
- `neutral_imbalance_ratio_monitoring_score` = 0.6947 → +0.1966
- `neutral_imbalance_roll_mean_15m` = 0.9947 → +0.1693
- `load_roll_std_15m` = 0.168 → +0.1557

**TreeSHAP by domain**
- Hardware Tamper & Diagnostics: +6.1783
- EWMA Drift & Persistence: +0.3387
- Power & Load Residuals: +0.1915
- Voltage & Frequency: +0.1693
- Neutral & Current: +0.0985
- Context & Telemetry: +0.0218

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_tier1_conf crossing 0.9330 (current 0.9985, delta 0.0655).