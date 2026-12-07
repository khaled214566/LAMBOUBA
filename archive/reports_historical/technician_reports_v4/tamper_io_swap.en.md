# Technician Field Report: Line/load reversal
**Meter:** `MS212-TN-0097` | **Time:** `2026-11-18T17:05:00+00:00` | **Episode:** `EP-MS212-TN-0097-09362`

> MS212-TN-0097: Line/load reversal (Fraud / tampering), very likely (100 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | High | Low | **Within 24 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
Supply and load wires were swapped so consumption is counted as export. On this meter, meter tamper / event sensors: Line/load reversal sensor (expected none active); meter self-diagnostic: 6 of 15 minutes not OK (expected all OK). Full consumption unbilled, possibly credited to the customer.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Very likely (100 %)

The AI model first answered Normal consumption (60 %). The verification tree overruled it.

The verification tree checked 4 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): Yes.
3. AI confidence in category was 83 %, at or below the limit of 85 %.
4. Share of minutes with diagnostic warning was 40 %, above the limit of 23 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Line/load reversal sensor | none active | **Abnormal** |
| Meter self-diagnostic | 6 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 225.7 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.17 kW (gap +0.00 kW (+3 %)) | 0.16 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 0.8 A vs. 0.8 A (×0.97) | about equal (×0.8–1.25) | OK |
| Highest current in window | 1.3 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.04 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.52 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Line/load reversal** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `█░░░░░░░░░░░░░░░░░░░`  2.1 % · Total reactive power = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Voltage-gap persistence score = 0.07 σ
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Reactive power Q2 = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Phase current = 0.80 A
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Reactive power Q3 = 0.00 kvar

**Argues against**
- `████████░░░░░░░░░░░░` 40.2 % · Metered consumption (import) = 0.18 kW
- `█████░░░░░░░░░░░░░░░` 24.8 % · Line/load reversal sensor = No
- `██░░░░░░░░░░░░░░░░░░` 10.4 % · Metered export = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  5.2 % · Reactive power Q1 (inductive import) = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  5.2 % · Consumption variability, 15 min = 0.07 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered consumption (import) pointed to Normal consumption.
- Line/load reversal sensor pointed to Normal consumption.
- Reactive power Q1 (inductive import) pointed to Line/load reversal.

## What would change the verdict
- If AI confidence in category had been above 85 % (it was 83 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▆▁▄█▂▂▇▁▃▆▃▅▅▆`
- Voltage V: `▇▁▄▂▄▁▅▃▂▅▅▆▅▆█`
- Persistence σ: `▄▅▃▂█▂▄▆▅▃▄▁▂▄█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 16:51 | 225.6 | 0.12 | 0.14 | -0.03 | 0.7 | 0.31 | OK | — |
| 16:52 | 224.6 | 0.18 | 0.15 | 0.03 | 0.7 | 0.34 | OK | — |
| 16:53 | 225.0 | 0.12 | 0.14 | -0.02 | 0.7 | 0.26 | OK | — |
| 16:54 | 224.8 | 0.12 | 0.12 | 0.00 | 0.6 | 0.17 | OK | — |
| 16:55 | 225.1 | 0.24 | 0.20 | 0.04 | 0.9 | 0.52 | OK | — |
| 16:56 | 224.6 | 0.24 | 0.25 | -0.01 | 1.3 | 0.20 | OK | io_swap |
| 16:57 | 225.2 | 0.12 | 0.14 | -0.01 | 0.6 | 0.30 | WARNING | io_swap |
| 16:58 | 224.9 | 0.18 | 0.15 | 0.03 | 0.7 | 0.38 | OK | io_swap |
| 16:59 | 224.8 | 0.24 | 0.27 | -0.03 | 1.2 | 0.32 | WARNING | io_swap |
| 17:00 | 225.2 | 0.12 | 0.12 | -0.00 | 0.6 | 0.24 | WARNING | — |
| 17:01 | 225.3 | 0.18 | 0.15 | 0.03 | 0.7 | 0.28 | WARNING | io_swap |
| 17:02 | 225.4 | 0.18 | 0.19 | -0.01 | 0.9 | 0.12 | WARNING | io_swap |
| 17:03 | 225.2 | 0.12 | 0.11 | 0.01 | 0.6 | 0.18 | OK | io_swap |
| 17:04 | 225.4 | 0.18 | 0.17 | 0.01 | 0.8 | 0.30 | WARNING | io_swap |
| 17:05 | 225.7 | 0.18 | 0.15 | 0.03 | 0.7 | 0.52 | OK | — |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Line/load reversal.
2 × Line/load reversal, 2 × Normal consumption, 1 × Normal solar export (Q3)
- Line/load reversal · MS212-TN-0155 · 2026-11-13 07:40:00+00:00 · d=1.185
- Normal consumption · MS212-TN-0051 · 2026-11-20 17:18:00+00:00 · d=1.327
- Line/load reversal · MS212-TN-0103 · 2026-11-22 15:35:00+00:00 · d=1.615
- Normal solar export (Q3) · MS212-TN-0169 · 2026-11-15 07:34:00+00:00 · d=1.624
- Normal consumption · MS212-TN-0103 · 2026-11-22 16:37:00+00:00 · d=1.767

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Check wiring polarity on the terminal block (line in / load out).
- [ ] Confirm whether the customer has a PV contract.
- [ ] Read import and export registers and compare with the last billing.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_22` · triggers: low_confidence
- B_ewma baseline: `normal` (0.597)
- Engine note: MS212-TN-0097 @ 2026-11-18T17:05:00+00:00: tamper_io_swap (FALSIFICATION_ATTACK) [override, conf=1.00] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (1.0000) > 0.5000`
- `SPLIT: b_tier1_conf (0.8318) <= 0.8528`
- `SPLIT: diag_not_ok_frac_15m (0.4000) > 0.2333`
- `LEAF: predict 'tamper_io_swap' with purity=1.00 (n=31 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 1.0 (> 0.5000) → +0.7762
- Step 3: `b_tier1_conf` = 0.8318 (<= 0.8528) → +0.1382
- Step 4: `diag_not_ok_frac_15m` = 0.4 (> 0.2333) → +0.0081

**TreeSHAP (log-odds, class `tamper_io_swap`), additivity error 1.24e-05**
- `derived_load_kW` = 0.18 → -3.1252
- `io_swap` = 0.0 → -1.9316
- `derived_export_kW` = 0.0 → -0.8112
- `derived_q1_kvar` = 0.0 → -0.4045
- `load_roll_std_15m` = 0.0724 → -0.4013

**TreeSHAP by domain**
- Power & Load Residuals: -4.2383
- Hardware Tamper & Diagnostics: -1.9787
- Context & Telemetry: -0.3736
- EWMA Drift & Persistence: +0.0824
- Neutral & Current: -0.0815
- Voltage & Frequency: +0.0492

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_tier1_conf crossing 0.8528 (current 0.8318, delta 0.0210).