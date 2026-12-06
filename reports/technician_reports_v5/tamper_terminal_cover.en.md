# Technician Field Report: Terminal cover opened
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-14T12:19:00+00:00` | **Episode:** `EP-MS212-TN-0006-00240`

> MS212-TN-0006: Terminal cover opened (Fraud / tampering), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Low | **Within 72 hours** |

## What happened
The terminal cover was removed, giving access to the wiring for a bypass or tap. On this meter, meter tamper / event sensors: Terminal cover opened (expected none active); meter self-diagnostic: 2 of 15 minutes not OK (expected all OK). Possible bypass of the meter; unbilled energy if a bridge was installed.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Terminal cover opened (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 214.3 V, at or below the limit of 248.4 V.
2. AI said cover tamper: Yes.
3. Main cover opened (15 min): No.
4. AI confidence in exact class was 100 %, above the limit of 95 %.
5. AI confidence in category was 100 %, at or below the limit of 100 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Terminal cover opened | none active | **Abnormal** |
| Meter self-diagnostic | 2 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 214.3 V | 207–253 V (≈229 V for this distance and load) | OK |
| Metered power (15-min avg) | 1.21 kW (gap -0.00 kW (-0 %)) | 1.21 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 5.9 A vs. 5.9 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 8.4 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.43 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Terminal cover opened** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `███████████████░░░░░` 74.3 % · Terminal cover opened = Yes
- `█░░░░░░░░░░░░░░░░░░░`  3.7 % · Neutral current = 5.10 A
- `█░░░░░░░░░░░░░░░░░░░`  2.6 % · Neutral-ratio persistence score = 0.47 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.0 % · Meter self-diagnostic = OK
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Household type = high_usage_home

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  4.9 % · Time of day (cyclic) = -1.00
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Voltage, 15-min average = 213.7 V
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Downward voltage-gap trend = 0.94
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Voltage gap vs. expected = -14.7 V
- `█░░░░░░░░░░░░░░░░░░░`  0.3 % · Upward voltage-gap trend = 0.00

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Terminal cover opened pointed to Terminal cover opened.
- Upward power-gap trend pointed to Normal consumption.
- Reactive power Q1 (inductive import) pointed to Normal consumption.

## What would change the verdict
- If AI confidence in category had been above 100 % (it was 100 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▆▆▅▅▄▄█▇▂█▁█▆▄▄`
- Voltage V: `▆▃▆▇▆▇▆▇▁▇▆▇█▃█`
- Persistence σ: `▃▃▂▁▂▃▅█▆▅█▅▄▁▄`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 12:05 | 213.7 | 1.14 | 1.13 | 0.01 | 5.5 | 0.29 | OK | — |
| 12:06 | 212.9 | 1.26 | 1.25 | 0.01 | 6.2 | 0.28 | OK | — |
| 12:07 | 213.7 | 1.26 | 1.26 | 0.00 | 6.2 | 0.21 | OK | — |
| 12:08 | 214.0 | 1.08 | 1.08 | -0.00 | 5.3 | 0.12 | WARNING | — |
| 12:09 | 213.7 | 1.08 | 1.10 | -0.02 | 5.4 | 0.23 | OK | — |
| 12:10 | 213.9 | 1.20 | 1.22 | -0.02 | 5.9 | 0.36 | OK | — |
| 12:11 | 213.7 | 1.26 | 1.21 | 0.05 | 5.9 | 0.53 | OK | — |
| 12:12 | 214.0 | 1.26 | 1.22 | 0.04 | 6.1 | 0.77 | OK | — |
| 12:13 | 212.4 | 1.62 | 1.67 | -0.05 | 8.4 | 0.58 | OK | — |
| 12:14 | 214.0 | 1.32 | 1.27 | 0.04 | 6.2 | 0.51 | OK | — |
| 12:15 | 213.8 | 1.26 | 1.33 | -0.07 | 6.6 | 0.82 | OK | — |
| 12:16 | 213.9 | 1.20 | 1.16 | 0.04 | 5.6 | 0.49 | OK | — |
| 12:17 | 214.3 | 1.08 | 1.07 | 0.01 | 5.3 | 0.44 | WARNING | — |
| 12:18 | 213.0 | 1.08 | 1.09 | -0.01 | 5.3 | 0.16 | OK | — |
| 12:19 | 214.3 | 1.02 | 1.05 | -0.03 | 5.1 | 0.43 | OK | terminal_cover_opened |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Terminal cover opened.
5 × Terminal cover opened
- Terminal cover opened · MS212-TN-0195 · 2026-11-21 23:47:00+00:00 · d=0.474
- Terminal cover opened · MS212-TN-0195 · 2026-11-21 23:52:00+00:00 · d=0.601
- Terminal cover opened · MS212-TN-0194 · 2026-11-17 23:11:00+00:00 · d=0.66
- Terminal cover opened · MS212-TN-0116 · 2026-11-21 12:53:00+00:00 · d=0.693
- Terminal cover opened · MS212-TN-0116 · 2026-11-21 12:48:00+00:00 · d=0.77

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Check the terminal cover seal screw and ferrule.
- [ ] Look for bridges, extra conductors or loose screws on the terminal block.
- [ ] Clamp the incoming and outgoing phase; both must carry the same current. (expected: Equal within 2 %)

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_23` · triggers: targeted_class
- B_ewma baseline: `tamper_terminal_cover` (0.995)
- Engine note: MS212-TN-0006 @ 2026-11-14T12:19:00+00:00: tamper_terminal_cover (FALSIFICATION_ATTACK) [confirm, conf=1.00] — SPLIT: voltage_V_now (214.3000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (214.3000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (1.0000) > 0.5000`
- `SPLIT: flag_top_cover_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_label25_conf (0.9952) > 0.9524`
- `SPLIT: b_tier1_conf (0.9952) <= 0.9956`
- `LEAF: predict 'tamper_terminal_cover' with purity=0.95 (n=1413 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 214.3 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 1.0 (> 0.5000) → +0.4130
- Step 3: `flag_top_cover_any_15m` = 0.0 (<= 0.5000) → +0.4845
- Step 4: `b_label25_conf` = 0.9952 (> 0.9524) → +0.0154
- Step 5: `b_tier1_conf` = 0.9952 (<= 0.9956) → -0.0330

**TreeSHAP (log-odds, class `tamper_terminal_cover`), additivity error 1.24e-05**
- `terminal_cover_opened` = 1.0 → +5.6438
- `cos_time` = -0.9966 → -0.3730
- `neutral_current_A` = 5.1 → +0.2819
- `neutral_imbalance_ratio_monitoring_score` = 0.4659 → +0.2003
- `auto_diagnostic` = OK → +0.1503

**TreeSHAP by domain**
- Hardware Tamper & Diagnostics: +5.8224
- Neutral & Current: +0.3557
- Context & Telemetry: -0.1782
- Power & Load Residuals: +0.1418
- EWMA Drift & Persistence: +0.1199
- Voltage & Frequency: +0.0909

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_tier1_conf crossing 0.9956 (current 0.9952, delta 0.0004).