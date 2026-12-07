# Technician Field Report: Terminal cover opened
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-13T06:01:00+00:00` | **Episode:** `EP-MS212-TN-0003-00004`

> MS212-TN-0003: Terminal cover opened (Fraud / tampering), very likely (100 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Low | **Within 72 hours** |

## What happened
The terminal cover was removed, giving access to the wiring for a bypass or tap. On this meter, meter tamper / event sensors: Terminal cover opened (expected none active). Possible bypass of the meter; unbilled energy if a bridge was installed.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Very likely (100 %)

The AI model answered Terminal cover opened (100 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: Yes.
2. Terminal cover opened (15 min): Yes.
3. AI confidence in exact class was 100 %, above the limit of 99 %.
4. Main cover opened (15 min): No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Terminal cover opened | none active | **Abnormal** |
| Supply voltage | 226.9 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.63 kW (gap -0.00 kW (-0 %)) | 0.63 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 2.9 A vs. 2.8 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 4.2 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.97 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.21 σ | below 2.52 σ (alarm line) | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Terminal cover opened** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `██████████████░░░░░░` 71.1 % · Terminal cover opened = Yes
- `█░░░░░░░░░░░░░░░░░░░`  5.5 % · Neutral-ratio persistence score = 0.26 σ
- `█░░░░░░░░░░░░░░░░░░░`  2.5 % · Meter self-diagnostic = OK
- `█░░░░░░░░░░░░░░░░░░░`  2.2 % · Time of day (cyclic) = 1.00
- `█░░░░░░░░░░░░░░░░░░░`  2.1 % · Neutral current = 4.19 A

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  3.7 % · Supply interruptions counter = 1
- `█░░░░░░░░░░░░░░░░░░░`  1.8 % · Upward voltage-gap trend = 1.01
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Consumption variability, 15 min = 0.13 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.3 % · Household type = high_usage_home
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Power factor = 0.97

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Terminal cover opened pointed to Terminal cover opened.
- Reactive power Q1 (inductive import) pointed to Normal consumption.
- Neutral-ratio persistence score pointed to Normal consumption.

## What would change the verdict
- If AI confidence in exact class had been at or below 99 % (it was 100 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `█▂█▅▄▁▇▇▂▆▇▅▄▇▄`
- Voltage V: `▅▁█▅▅▅▄▅▅▂▃▆▁▄▅`
- Persistence σ: `▄▄▄▃▁█▃▄▄▂▃▂▂▂▂`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 05:47 | 226.9 | 0.60 | 0.57 | 0.03 | 2.5 | 0.44 | OK | — |
| 05:48 | 226.2 | 0.54 | 0.58 | -0.04 | 2.6 | 0.43 | OK | — |
| 05:49 | 227.3 | 0.60 | 0.56 | 0.04 | 2.5 | 0.43 | OK | — |
| 05:50 | 226.9 | 0.72 | 0.72 | 0.00 | 3.2 | 0.34 | OK | — |
| 05:51 | 226.8 | 0.54 | 0.55 | -0.01 | 2.5 | 0.15 | OK | — |
| 05:52 | 226.9 | 0.84 | 0.90 | -0.06 | 4.0 | 0.74 | OK | — |
| 05:53 | 226.7 | 0.54 | 0.52 | 0.02 | 2.4 | 0.30 | OK | — |
| 05:54 | 226.9 | 0.60 | 0.57 | 0.03 | 2.6 | 0.44 | OK | — |
| 05:55 | 226.8 | 0.60 | 0.64 | -0.04 | 2.9 | 0.43 | OK | — |
| 05:56 | 226.4 | 0.54 | 0.53 | 0.01 | 2.4 | 0.22 | OK | — |
| 05:57 | 226.5 | 0.84 | 0.81 | 0.03 | 3.7 | 0.36 | OK | — |
| 05:58 | 227.0 | 0.48 | 0.48 | -0.00 | 2.2 | 0.20 | OK | — |
| 05:59 | 226.2 | 0.66 | 0.68 | -0.02 | 3.0 | 0.23 | OK | — |
| 06:00 | 226.7 | 0.48 | 0.46 | 0.02 | 2.1 | 0.20 | OK | — |
| 06:01 | 226.9 | 0.90 | 0.92 | -0.02 | 4.2 | 0.21 | OK | terminal_cover_opened |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Terminal cover opened.
5 × Terminal cover opened
- Terminal cover opened · MS212-TN-0113 · 2026-11-21 22:49:00+00:00 · d=0.289
- Terminal cover opened · MS212-TN-0023 · 2026-11-20 05:12:00+00:00 · d=0.291
- Terminal cover opened · MS212-TN-0188 · 2026-11-17 04:11:00+00:00 · d=0.329
- Terminal cover opened · MS212-TN-0045 · 2026-11-19 09:23:00+00:00 · d=0.356
- Terminal cover opened · MS212-TN-0084 · 2026-11-18 19:14:00+00:00 · d=0.357

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Check the terminal cover seal screw and ferrule.
- [ ] Look for bridges, extra conductors or loose screws on the terminal block.
- [ ] Clamp the incoming and outgoing phase; both must carry the same current. (expected: Equal within 2 %)

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_55` · triggers: targeted_class
- B_ewma baseline: `tamper_terminal_cover` (0.998)
- Engine note: MS212-TN-0003 @ 2026-11-13T06:01:00+00:00: tamper_terminal_cover (FALSIFICATION_ATTACK) [confirm, conf=1.00] — SPLIT: b_is_cover_tamper (1.0000) > 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (1.0000) > 0.5000`
- `SPLIT: flag_term_cover_any_15m (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.9983) > 0.9862`
- `SPLIT: flag_top_cover_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_label25_conf (0.9983) > 0.9949`
- `LEAF: predict 'tamper_terminal_cover' with purity=0.98 (n=5537 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 1.0 (> 0.5000) → +0.4065
- Step 2: `flag_term_cover_any_15m` = 1.0 (> 0.5000) → +0.4615
- Step 3: `b_label25_conf` = 0.9983 (> 0.9862) → +0.0281
- Step 4: `flag_top_cover_any_15m` = 0.0 (<= 0.5000) → +0.0069
- Step 5: `b_label25_conf` = 0.9983 (> 0.9949) → +0.0061

**TreeSHAP (log-odds, class `tamper_terminal_cover`), additivity error 1.24e-05**
- `terminal_cover_opened` = 1.0 → +4.3672
- `neutral_imbalance_ratio_monitoring_score` = 0.2596 → +0.3406
- `voltage_interruptions` = 1.0 → -0.2281
- `auto_diagnostic` = OK → +0.1563
- `sin_time` = 1.0 → +0.1358

**TreeSHAP by domain**
- Hardware Tamper & Diagnostics: +4.5455
- EWMA Drift & Persistence: +0.3170
- Voltage & Frequency: -0.2269
- Neutral & Current: +0.1912
- Context & Telemetry: +0.0997
- Power & Load Residuals: +0.0108

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.9949 (current 0.9983, delta 0.0035).