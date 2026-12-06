# Technician Field Report: Normal capacitive load (Q4)
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-13T19:49:00+00:00` | **Episode:** `EP-MS212-TN-0003-00039`

> MS212-TN-0003: Normal capacitive load (Q4) (Normal), very likely (100 %). Visit: next routine round.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **Next routine round** |
- ⚠ a meter tamper/event sensor fired in the window

## What happened
Electronic loads make the home slightly capacitive. However, within the last 15 minutes: metered power (15-min avg): 0.44 kW (expected 0.17 kW, implied by the neutral current); neutral vs. phase current: 0.8 A vs. 2.4 A (×0.34) (expected about equal (×0.8–1.25)). None.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Very likely (100 %)

The AI model answered Normal capacitive load (Q4) (100 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: Yes.
5. AI confidence in exact class was 100 %, above the limit of 77 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.44 kW (gap +0.27 kW (+158 %)) | 0.17 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 0.8 A vs. 2.4 A (×0.34) | about equal (×0.8–1.25) | **Abnormal** |
| Meter tamper / event sensors | Magnetic-field sensor, Terminal cover opened, Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 14 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 220.4 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 6.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.02 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 2.42 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Normal capacitive load (Q4)** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 25.3 % · Reactive power Q4 (capacitive import) = 0.24 kvar
- `██░░░░░░░░░░░░░░░░░░` 10.0 % · Reactive power Q1 (inductive import) = 0.00 kvar
- `██░░░░░░░░░░░░░░░░░░`  9.1 % · Power gap, 15-min average = 0.27 kW
- `█░░░░░░░░░░░░░░░░░░░`  6.5 % · Neutral/phase ratio, 15-min average = 0.18 ×
- `█░░░░░░░░░░░░░░░░░░░`  6.5 % · Metered consumption (import) = 1.32 kW

**Argues against**
- `██░░░░░░░░░░░░░░░░░░` 12.5 % · Meter self-diagnostic = WARNING
- `██░░░░░░░░░░░░░░░░░░`  8.2 % · Power-gap persistence score = 2.42 σ
- `█░░░░░░░░░░░░░░░░░░░`  3.4 % · Neutral-ratio persistence score = 2.34 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.4 % · Upward power-gap trend = 2.42
- `█░░░░░░░░░░░░░░░░░░░`  1.7 % · Downward neutral-ratio trend = 2.34

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Reactive power Q4 (capacitive import) pointed to Normal capacitive load (Q4).
- Reactive power Q1 (inductive import) pointed to Normal capacitive load (Q4).
- Power-gap persistence score pointed to Normal consumption.

## What would change the verdict
- If AI confidence in exact class had been at or below 77 % (it was 100 %), the verdict would change.

## Data checks
- ⚠ The verdict is normal for this minute, but the last 15 minutes show: Magnetic-field sensor, Neutral disturbance sensor, Terminal cover opened; power gap +0.27 kW; 14 min of diagnostic warnings. An episode may have just ended or be starting; review the meter's episodes before closing.

## Last 15 minutes
- Power gap kW: `▅▅▃▅█▅▆▆▄▄▇▆▅▁▂`
- Voltage V: `▇███▇▆▇▆▁▆▃▂▅▅▃`
- Persistence σ: `█████████████▂▁`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 19:35 | 221.1 | 0.30 | 0.02 | 0.28 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 19:36 | 221.2 | 0.30 | 0.02 | 0.28 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected |
| 19:37 | 221.2 | 0.18 | 0.01 | 0.17 | 0.1 | 4.00 ⚠ | WARNING | terminal_cover_opened |
| 19:38 | 221.2 | 0.30 | 0.03 | 0.27 | 0.1 | 4.00 ⚠ | ALARM | terminal_cover_opened, neutral_disturbance |
| 19:39 | 221.1 | 0.54 | 0.03 | 0.52 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 19:40 | 220.9 | 0.30 | 0.01 | 0.29 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened |
| 19:41 | 221.0 | 0.36 | 0.01 | 0.34 | 0.1 | 4.00 ⚠ | ALARM | terminal_cover_opened, neutral_disturbance |
| 19:42 | 220.8 | 0.42 | 0.02 | 0.40 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 19:43 | 220.0 | 0.24 | 0.01 | 0.23 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 19:44 | 220.8 | 0.24 | 0.01 | 0.23 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 19:45 | 220.4 | 0.42 | 0.02 | 0.40 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 19:46 | 220.2 | 0.36 | 0.01 | 0.35 | 0.0 | 4.00 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 19:47 | 220.6 | 0.30 | 0.03 | 0.27 | 0.1 | 4.00 ⚠ | WARNING | terminal_cover_opened, neutral_disturbance |
| 19:48 | 220.7 | 1.08 | 1.08 | -0.00 | 5.0 | 2.75 ⚠ | OK | — |
| 19:49 | 220.4 | 1.32 | 1.27 | 0.04 | 5.9 | 2.42 | WARNING | — |

## Similar past cases
1 of the 5 most similar past episodes were confirmed as Normal capacitive load (Q4).
2 × Combined tampering, 1 × Normal solar export (Q2), 1 × Normal capacitive load (Q4), 1 × Normal consumption
- Normal solar export (Q2) · MS212-TN-0050 · 2026-11-22 17:21:00+00:00 · d=3.166
- Combined tampering · MS212-TN-0155 · 2026-11-20 08:35:00+00:00 · d=3.407
- Combined tampering · MS212-TN-0057 · 2026-11-18 09:13:00+00:00 · d=3.736
- Normal capacitive load (Q4) · MS212-TN-0120 · 2026-11-13 23:14:00+00:00 · d=3.76
- Normal consumption · MS212-TN-0164 · 2026-11-16 23:13:00+00:00 · d=3.808

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] No field visit needed.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_9` · triggers: diagnostic_disagreement
- B_ewma baseline: `normal_capacitive_q4` (0.998)
- Engine note: MS212-TN-0003 @ 2026-11-13T19:49:00+00:00: normal_capacitive_q4 (NORMAL) [abstain_keep_baseline, conf=1.00] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.9976) > 0.7682`
- `LEAF: predict 'normal' with purity=0.28 (n=33778 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0065
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0034
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0248
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1188
- Step 5: `b_label25_conf` = 0.9976 (> 0.7682) → +0.0623

**TreeSHAP (log-odds, class `normal_capacitive_q4`), additivity error 1.24e-05**
- `derived_q4_kvar` = 0.24 → +2.2023
- `auto_diagnostic` = WARNING → -1.0851
- `derived_q1_kvar` = 0.0 → +0.8682
- `residual_power_roll_mean_15m` = 0.2719 → +0.7875
- `residual_power_kW_monitoring_score` = 2.4247 → -0.7090

**TreeSHAP by domain**
- Context & Telemetry: +3.1014
- Power & Load Residuals: +1.5434
- EWMA Drift & Persistence: -1.4200
- Hardware Tamper & Diagnostics: -1.0646
- Neutral & Current: +1.0613
- Voltage & Frequency: -0.0013

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.7682 (current 0.9976, delta 0.2295).