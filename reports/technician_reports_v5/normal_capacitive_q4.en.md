# Technician Field Report: Normal capacitive load (Q4)
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-20T06:25:00+00:00` | **Episode:** `EP-MS212-TN-0006-00797`

> MS212-TN-0006: Normal capacitive load (Q4) (Normal), possible, verify on site (79 %). Visit: next routine round.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **Next routine round** |
- ⚠ a meter tamper/event sensor fired in the window

## What happened
Electronic loads make the home slightly capacitive. However, within the last 15 minutes: meter tamper / event sensors: Terminal cover opened (expected none active). None.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Possible, verify on site (79 %)

The AI model first answered Terminal cover opened (74 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 220.9 V, at or below the limit of 248.4 V.
2. AI said cover tamper: Yes.
3. Main cover opened (15 min): No.
4. AI confidence in exact class was 74 %, at or below the limit of 95 %.
5. Power-gap variability was 0.03 kW, at or below the limit of 0.03 kW.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Terminal cover opened | none active | **Abnormal** |
| Supply voltage | 220.9 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.76 kW (gap +0.05 kW (+8 %)) | 0.70 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 3.3 A vs. 3.6 A (×0.93) | about equal (×0.8–1.25) | OK |
| Highest current in window | 4.6 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 1.75 σ | below 2.52 σ (alarm line) | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal capacitive load (Q4)** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `█░░░░░░░░░░░░░░░░░░░`  1.7 % · Voltage variability, 15 min = 0.64 V
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Metered consumption (import) = 0.96 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Power gap, 15-min average = 0.05 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Consumption variability, 15 min = 0.11 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Voltage-gap persistence score = 0.18 σ

**Argues against**
- `███████████░░░░░░░░░` 53.3 % · Reactive power Q1 (inductive import) = 0.36 kvar
- `███░░░░░░░░░░░░░░░░░` 15.9 % · Reactive power Q4 (capacitive import) = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  5.6 % · Terminal cover opened = Yes
- `█░░░░░░░░░░░░░░░░░░░`  4.6 % · Power-gap persistence score = 1.75 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.8 % · Total reactive power = 0.36 kvar

## Why not something else
The closest alternative was Terminal cover opened. The readings that separated the two most:
- Terminal cover opened pointed to Terminal cover opened.
- Reactive power Q1 (inductive import) pointed to Terminal cover opened.
- Reactive power Q4 (capacitive import) pointed to Terminal cover opened.

## What would change the verdict
- If Power-gap variability had been above 0.03 kW (it was 0.03 kW), the verdict would change.

## Data checks
- ⚠ The verdict is normal for this minute, but the last 15 minutes show: Terminal cover opened. An episode may have just ended or be starting; review the meter's episodes before closing.

## Last 15 minutes
- Power gap kW: `▂▆▂▃█▆▁▅▆▅▅▂▇▃▂`
- Voltage V: `█▂▆▁▄▄▄▆▅▃▄▅▄▃▃`
- Persistence σ: `▁▄▃▂▇█▄▆▇▇▇▅█▇▄`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 06:11 | 222.9 | 0.60 | 0.57 | 0.03 | 2.7 | 1.25 | OK | — |
| 06:12 | 220.8 | 0.78 | 0.71 | 0.07 | 3.3 | 1.71 | OK | — |
| 06:13 | 222.2 | 0.72 | 0.69 | 0.03 | 3.3 | 1.49 | OK | — |
| 06:14 | 220.3 | 0.66 | 0.62 | 0.04 | 2.9 | 1.43 | OK | — |
| 06:15 | 221.6 | 0.66 | 0.56 | 0.10 | 2.6 | 2.09 | OK | — |
| 06:16 | 221.4 | 0.90 | 0.83 | 0.07 | 4.0 | 2.25 | OK | — |
| 06:17 | 221.5 | 0.90 | 0.89 | 0.01 | 4.1 | 1.73 | OK | — |
| 06:18 | 222.2 | 0.72 | 0.65 | 0.07 | 3.1 | 1.95 | OK | — |
| 06:19 | 221.9 | 0.78 | 0.70 | 0.07 | 3.3 | 2.20 | OK | — |
| 06:20 | 221.2 | 0.72 | 0.66 | 0.06 | 3.1 | 2.20 | OK | — |
| 06:21 | 221.3 | 0.84 | 0.78 | 0.06 | 3.6 | 2.22 | OK | — |
| 06:22 | 221.7 | 0.66 | 0.63 | 0.03 | 3.0 | 1.85 | OK | terminal_cover_opened |
| 06:23 | 221.6 | 0.78 | 0.69 | 0.09 | 3.2 | 2.31 | OK | — |
| 06:24 | 221.2 | 0.66 | 0.62 | 0.04 | 2.9 | 2.10 | OK | — |
| 06:25 | 220.9 | 0.96 | 0.94 | 0.03 | 4.5 | 1.75 | OK | terminal_cover_opened |

## Similar past cases
0 of the 5 most similar past episodes were confirmed as Normal capacitive load (Q4).
4 × Progressive metering drift, 1 × Normal consumption
- Progressive metering drift · MS212-TN-0179 · 2026-11-22 14:54:00+00:00 · d=0.659
- Normal consumption · MS212-TN-0147 · 2026-11-14 14:26:00+00:00 · d=0.818
- Progressive metering drift · MS212-TN-0052 · 2026-11-22 12:05:00+00:00 · d=1.105
- Progressive metering drift · MS212-TN-0109 · 2026-11-22 12:38:00+00:00 · d=1.277
- Progressive metering drift · MS212-TN-0109 · 2026-11-22 12:33:00+00:00 · d=1.375

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] No field visit needed.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_20` · triggers: low_confidence, targeted_class
- B_ewma baseline: `tamper_terminal_cover` (0.737)
- Engine note: MS212-TN-0006 @ 2026-11-20T06:25:00+00:00: normal_capacitive_q4 (NORMAL) [override, conf=0.79] — SPLIT: voltage_V_now (220.9000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (220.9000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (1.0000) > 0.5000`
- `SPLIT: flag_top_cover_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_label25_conf (0.7373) <= 0.9524`
- `SPLIT: res_pwr_std_15m (0.0255) <= 0.0299`
- `LEAF: predict 'normal_capacitive_q4' with purity=0.79 (n=63 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 220.9 (<= 248.4500) → +0.0047
- Step 2: `b_is_cover_tamper` = 1.0 (> 0.5000) → -0.0582
- Step 3: `flag_top_cover_any_15m` = 0.0 (<= 0.5000) → -0.0004
- Step 4: `b_label25_conf` = 0.7373 (<= 0.9524) → +0.6744
- Step 5: `res_pwr_std_15m` = 0.0255 (<= 0.0299) → +0.1003

**TreeSHAP (log-odds, class `normal_capacitive_q4`), additivity error 1.24e-05**
- `derived_q1_kvar` = 0.36 → -5.0946
- `derived_q4_kvar` = 0.0 → -1.5176
- `terminal_cover_opened` = 1.0 → -0.5325
- `residual_power_kW_monitoring_score` = 1.7463 → -0.4418
- `derived_reactive_kvar` = 0.36 → -0.2664

**TreeSHAP by domain**
- Context & Telemetry: -6.6346
- EWMA Drift & Persistence: -0.9509
- Hardware Tamper & Diagnostics: -0.5081
- Voltage & Frequency: +0.1964
- Power & Load Residuals: +0.1312
- Neutral & Current: +0.0399

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: res_pwr_std_15m crossing 0.0299 (current 0.0255, delta 0.0045).