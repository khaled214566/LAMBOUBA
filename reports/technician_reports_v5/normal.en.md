# Technician Field Report: Normal consumption
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-13T00:00:00+00:00` | **Episode:** `EP-MS212-TN-0006-00001`

> MS212-TN-0006: Normal consumption (Normal), likely (80 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
The meter and supply behave as expected. However, within the last 15 minutes: metered power (15-min avg): 0.00 kW (expected 2.03 kW, implied by the neutral current). None.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Likely (80 %)

The AI model answered Normal consumption (80 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 207.4 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: Yes.
5. AI confidence in exact class was 80 %, at or below the limit of 99 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.00 kW (gap -2.03 kW (-100 %)) | 2.03 kW, implied by the neutral current | **Abnormal** |
| Supply voltage | 207.4 V | 207–253 V (≈230 V for this distance and load) | OK |
| Neutral vs. phase current | 9.8 A vs. 0.0 A (×97.70) (phase current too small to judge) | about equal (×0.8–1.25) | OK |
| Highest current in window | 9.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.02 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.00 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 1 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal consumption** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `██░░░░░░░░░░░░░░░░░░` 11.7 % · Total reactive power = 0.00 kvar
- `██░░░░░░░░░░░░░░░░░░`  8.6 % · Neutral-ratio persistence score = 0.00 σ
- `█░░░░░░░░░░░░░░░░░░░`  5.8 % · Power-gap persistence score = 0.00 σ
- `█░░░░░░░░░░░░░░░░░░░`  4.6 % · Metered export = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.5 % · Neutral current = 9.77 A

**Argues against**
- `███░░░░░░░░░░░░░░░░░` 16.9 % · Metered consumption (import) = 0.00 kW
- `██░░░░░░░░░░░░░░░░░░` 12.0 % · Reactive power Q1 (inductive import) = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  6.7 % · Power gap: metered vs. neutral-implied = -2.03 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Consumption, 15-min average = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Supply voltage = 207.4 V

## What would change the verdict
- If AI confidence in exact class had been above 99 % (it was 80 %), the verdict would change.

## Data checks
- ⚠ The verdict is normal for this minute, but the last 15 minutes show: power gap -2.03 kW. An episode may have just ended or be starting; review the meter's episodes before closing.

## Last 15 minutes
- Power gap kW: `▁`
- Voltage V: `▁`
- Persistence σ: `▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 00:00 | 207.4 | 0.00 | 2.03 | -2.03 | 9.8 | 0.00 | OK | — |

## Similar past cases
1 of the 5 most similar past episodes were confirmed as Normal consumption.
4 × Normal capacitive load (Q4), 1 × Normal consumption
- Normal consumption · MS212-TN-0072 · 2026-11-13 00:00:00+00:00 · d=2.758
- Normal capacitive load (Q4) · MS212-TN-0129 · 2026-11-13 00:00:00+00:00 · d=2.947
- Normal capacitive load (Q4) · MS212-TN-0165 · 2026-11-13 00:00:00+00:00 · d=3.116
- Normal capacitive load (Q4) · MS212-TN-0099 · 2026-11-13 00:00:00+00:00 · d=3.363
- Normal capacitive load (Q4) · MS212-TN-0078 · 2026-11-13 00:00:00+00:00 · d=3.428

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] No field visit needed. The alert was cleared by verification.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_8` · triggers: low_confidence
- B_ewma baseline: `normal` (0.804)
- Engine note: MS212-TN-0006 @ 2026-11-13T00:00:00+00:00: normal (NORMAL) [abstain_keep_baseline, conf=0.80] — SPLIT: voltage_V_now (207.4000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (207.4000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.8044) <= 0.9860`
- `LEAF: predict 'normal_export_q3' with purity=0.30 (n=42067 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 207.4 (<= 248.4500) → +0.0047
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0100
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0064
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1375
- Step 5: `b_label25_conf` = 0.8044 (<= 0.9860) → -0.0422

**TreeSHAP (log-odds, class `normal`), additivity error 1.24e-05**
- `derived_load_kW` = 0.0 → -1.2552
- `derived_q1_kvar` = 0.0 → -0.8933
- `derived_reactive_kvar` = 0.0 → +0.8688
- `neutral_imbalance_ratio_monitoring_score` = 0.0 → +0.6424
- `residual_power_kW` = -2.0263 → -0.4992

**TreeSHAP by domain**
- EWMA Drift & Persistence: +1.7096
- Neutral & Current: +0.5816
- Context & Telemetry: -0.4754
- Power & Load Residuals: -0.4552
- Hardware Tamper & Diagnostics: +0.1720
- Voltage & Frequency: +0.1485

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9860 (current 0.8044, delta 0.1815).