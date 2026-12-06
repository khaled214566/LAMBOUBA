# Technician Field Report: Line/load reversal
**Meter:** `MS212-TN-0037` | **Time:** `2026-11-20T04:12:00+00:00` | **Episode:** `EP-MS212-TN-0037-04454`

> MS212-TN-0037: Line/load reversal (Fraud / tampering), very likely (100 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | High | Low | **Within 24 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
Supply and load wires were swapped so consumption is counted as export. On this meter, meter tamper / event sensors: Line/load reversal sensor (expected none active); meter self-diagnostic: 6 of 15 minutes not OK (expected all OK). Full consumption unbilled, possibly credited to the customer.

## Why the system thinks so
**Decided by:** Verification tree · **Confidence:** Very likely (100 %)

The AI model first answered Normal consumption (79 %). The verification tree overruled it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 229.5 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): Yes.
4. AI confidence in category was 79 %, at or below the limit of 89 %.
5. Downward power-gap trend was 0.64, above the limit of 0.22.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Line/load reversal sensor | none active | **Abnormal** |
| Meter self-diagnostic | 6 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 229.5 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.18 kW (gap -0.00 kW (-2 %)) | 0.19 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 0.9 A vs. 0.8 A (×1.02) | about equal (×0.8–1.25) | OK |
| Highest current in window | 1.2 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.98 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.64 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Line/load reversal** breaks down (exact TreeSHAP shares of the total).

_The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw._

**Supports the verdict**
- `█░░░░░░░░░░░░░░░░░░░`  7.2 % · Reactive power Q1 (inductive import) = 0.06 kvar
- `█░░░░░░░░░░░░░░░░░░░`  3.0 % · Time of day (cyclic) = 0.45
- `█░░░░░░░░░░░░░░░░░░░`  2.6 % · Consumption, 15-min average = 0.01 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Reactive power Q2 = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.9 % · Time of day (cyclic) = 0.89

**Argues against**
- `████████░░░░░░░░░░░░` 39.3 % · Metered consumption (import) = 0.12 kW
- `████░░░░░░░░░░░░░░░░` 21.4 % · Line/load reversal sensor = No
- `███░░░░░░░░░░░░░░░░░` 12.7 % · Metered export = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.0 % · Consumption variability, 15 min = 0.03 kW
- `█░░░░░░░░░░░░░░░░░░░`  0.9 % · Power gap: metered vs. neutral-implied = -0.03 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered consumption (import) pointed to Normal consumption.
- Line/load reversal sensor pointed to Normal consumption.
- Metered export pointed to Normal consumption.

## What would change the verdict
- If AI confidence in category had been above 89 % (it was 79 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▃▁▇▄▃▄▂▂█▂█▃▂▂▁`
- Voltage V: `▂▂▆▄▂▁▅▅▅▅▅▅▄▂█`
- Persistence σ: `▁▆▅▃▁▂▃▄▇▄█▃▃▅█`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 03:58 | 228.6 | 0.18 | 0.19 | -0.01 | 0.9 | 0.13 | WARNING | io_swap |
| 03:59 | 228.6 | 0.18 | 0.21 | -0.03 | 1.0 | 0.46 | OK | io_swap |
| 04:00 | 229.2 | 0.24 | 0.20 | 0.04 | 0.9 | 0.42 | WARNING | io_swap |
| 04:01 | 228.9 | 0.24 | 0.24 | -0.00 | 1.1 | 0.26 | OK | io_swap |
| 04:02 | 228.7 | 0.18 | 0.18 | -0.00 | 0.8 | 0.12 | WARNING | io_swap |
| 04:03 | 228.5 | 0.18 | 0.17 | 0.01 | 0.8 | 0.16 | OK | — |
| 04:04 | 229.0 | 0.18 | 0.20 | -0.02 | 0.9 | 0.24 | WARNING | io_swap |
| 04:05 | 229.0 | 0.18 | 0.20 | -0.02 | 0.9 | 0.36 | WARNING | io_swap |
| 04:06 | 229.0 | 0.18 | 0.14 | 0.04 | 0.6 | 0.53 | OK | io_swap |
| 04:07 | 229.0 | 0.12 | 0.15 | -0.03 | 0.6 | 0.32 | WARNING | io_swap |
| 04:08 | 229.1 | 0.24 | 0.19 | 0.05 | 0.9 | 0.62 | OK | io_swap |
| 04:09 | 229.1 | 0.18 | 0.19 | -0.01 | 0.8 | 0.30 | OK | io_swap |
| 04:10 | 228.9 | 0.12 | 0.14 | -0.02 | 0.7 | 0.30 | OK | io_swap |
| 04:11 | 228.7 | 0.24 | 0.26 | -0.02 | 1.2 | 0.43 | OK | io_swap |
| 04:12 | 229.5 | 0.12 | 0.15 | -0.03 | 0.7 | 0.64 | OK | — |

## Similar past cases
1 of the 5 most similar past episodes were confirmed as Line/load reversal.
2 × Normal capacitive load (Q4), 1 × Normal consumption, 1 × Energy register mismatch, 1 × Line/load reversal
- Normal consumption · MS212-TN-0032 · 2026-11-18 17:12:00+00:00 · d=1.654
- Normal capacitive load (Q4) · MS212-TN-0082 · 2026-11-21 15:28:00+00:00 · d=1.852
- Energy register mismatch · MS212-TN-0013 · 2026-11-18 02:56:00+00:00 · d=1.912
- Normal capacitive load (Q4) · MS212-TN-0004 · 2026-11-15 15:59:00+00:00 · d=2.135
- Line/load reversal · MS212-TN-0082 · 2026-11-20 17:14:00+00:00 · d=2.345

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Check wiring polarity on the terminal block (line in / load out).
- [ ] Confirm whether the customer has a PV contract.
- [ ] Read import and export registers and compare with the last billing.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `override` · rule `leaf_13` · triggers: low_confidence
- B_ewma baseline: `normal` (0.792)
- Engine note: MS212-TN-0037 @ 2026-11-20T04:12:00+00:00: tamper_io_swap (FALSIFICATION_ATTACK) [override, conf=1.00] — SPLIT: voltage_V_now (229.5000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (229.5000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (1.0000) > 0.5000`
- `SPLIT: b_tier1_conf (0.7916) <= 0.8898`
- `SPLIT: ewma_pwr_neg (0.6385) > 0.2187`
- `LEAF: predict 'tamper_io_swap' with purity=1.00 (n=57 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 229.5 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 1.0 (> 0.5000) → +0.7995
- Step 4: `b_tier1_conf` = 0.7916 (<= 0.8898) → +0.0953
- Step 5: `ewma_pwr_neg` = 0.6385 (> 0.2187) → +0.0176

**TreeSHAP (log-odds, class `tamper_io_swap`), additivity error 1.24e-05**
- `derived_load_kW` = 0.12 → -4.6384
- `io_swap` = 0.0 → -2.5277
- `derived_export_kW` = 0.0 → -1.4972
- `derived_q1_kvar` = 0.06 → +0.8535
- `cos_time` = 0.454 → +0.3546

**TreeSHAP by domain**
- Power & Load Residuals: -6.2212
- Hardware Tamper & Diagnostics: -2.6078
- Context & Telemetry: +1.4724
- EWMA Drift & Persistence: -0.0940
- Voltage & Frequency: +0.0531
- Neutral & Current: +0.0432

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_tier1_conf crossing 0.8898 (current 0.7916, delta 0.0982).