# Technician Field Report: Magnet tampering
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-14T07:01:00+00:00` | **Episode:** `EP-MS212-TN-0003-00062`

> MS212-TN-0003: Magnet tampering (Fraud / tampering), possible, verify on site (66 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Low | High | Low | **Within 72 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
A strong magnet placed on the meter saturates its current sensor so it under-reads. On this meter, meter tamper / event sensors: Magnetic-field sensor (expected none active); meter self-diagnostic: 4 of 15 minutes not OK (expected all OK). Energy theft: most of the consumption is not billed.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Possible, verify on site (66 %)

The AI model answered Magnet tampering (66 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: No.
5. Downward power-gap trend was 0.00, at or below the limit of 0.33.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Meter tamper / event sensors | Magnetic-field sensor | none active | **Abnormal** |
| Meter self-diagnostic | 4 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 222.3 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.41 kW (gap +0.06 kW (+18 %)) | 0.35 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 1.9 A vs. 2.2 A (×0.84) | about equal (×0.8–1.25) | OK |
| Highest current in window | 5.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.01 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 2.08 σ | below 2.52 σ (alarm line) | OK |

## Evidence for and against
How the AI model's evidence about **Magnet tampering** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 23.0 % · Power factor = 0.89
- `███░░░░░░░░░░░░░░░░░` 14.7 % · Downward neutral-ratio trend = 3.97
- `██░░░░░░░░░░░░░░░░░░`  7.7 % · Upward power-gap trend = 2.08
- `█░░░░░░░░░░░░░░░░░░░`  7.2 % · Neutral/phase ratio, 15-min average = 0.82 ×
- `█░░░░░░░░░░░░░░░░░░░`  4.3 % · Power gap, 15-min average = 0.06 kW

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  7.3 % · Magnetic-field sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  6.1 % · Time of day (cyclic) = -0.26
- `█░░░░░░░░░░░░░░░░░░░`  2.4 % · Metered consumption (import) = 0.36 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Meter self-diagnostic = OK
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Consumption variability, 15 min = 0.26 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Neutral-ratio persistence score pointed to Magnet tampering.
- Power factor pointed to Magnet tampering.
- Power-gap persistence score pointed to Magnet tampering.

## What would change the verdict
- If Downward power-gap trend had been above 0.33 (it was 0.00), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▃▇▆▁▆█▄▅▅▆▃▆▄▅▃`
- Voltage V: `██▆▃▃▁▆▆▃▄▆▆▃▁▃`
- Persistence σ: `▁▄▆▅▆█▇█▇█▇█▇█▇`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 06:47 | 222.9 | 1.26 | 1.22 | 0.04 | 5.6 | 0.48 | OK | — |
| 06:48 | 222.9 | 0.36 | 0.27 | 0.09 | 1.6 | 1.32 | OK | magnetic_field_detected |
| 06:49 | 222.6 | 0.36 | 0.29 | 0.07 | 1.7 | 1.75 | OK | magnetic_field_detected |
| 06:50 | 222.2 | 0.24 | 0.22 | 0.02 | 1.2 | 1.46 | WARNING | magnetic_field_detected |
| 06:51 | 222.2 | 0.36 | 0.28 | 0.07 | 1.7 | 1.86 | OK | — |
| 06:52 | 222.0 | 0.60 | 0.51 | 0.09 | 2.7 | 2.34 | OK | magnetic_field_detected |
| 06:53 | 222.6 | 0.18 | 0.13 | 0.05 | 0.9 | 2.25 | OK | — |
| 06:54 | 222.7 | 0.30 | 0.23 | 0.07 | 1.4 | 2.30 | WARNING | — |
| 06:55 | 222.3 | 0.42 | 0.36 | 0.06 | 1.9 | 2.27 | OK | — |
| 06:56 | 222.4 | 0.24 | 0.17 | 0.07 | 1.1 | 2.42 | OK | magnetic_field_detected |
| 06:57 | 222.6 | 0.30 | 0.26 | 0.04 | 1.4 | 2.16 | OK | magnetic_field_detected |
| 06:58 | 222.6 | 0.42 | 0.34 | 0.07 | 2.0 | 2.35 | WARNING | magnetic_field_detected |
| 06:59 | 222.3 | 0.42 | 0.36 | 0.06 | 2.0 | 2.25 | OK | magnetic_field_detected |
| 07:00 | 222.0 | 0.30 | 0.23 | 0.07 | 1.4 | 2.31 | WARNING | — |
| 07:01 | 222.3 | 0.36 | 0.32 | 0.04 | 1.6 | 2.08 | OK | — |

## Similar past cases
3 of the 5 most similar past episodes were confirmed as Magnet tampering.
3 × Magnet tampering, 1 × Progressive metering drift, 1 × Normal consumption
- Progressive metering drift · MS212-TN-0161 · 2026-11-20 16:48:00+00:00 · d=1.293
- Magnet tampering · MS212-TN-0019 · 2026-11-20 08:15:00+00:00 · d=1.333
- Magnet tampering · MS212-TN-0014 · 2026-11-22 15:58:00+00:00 · d=1.473
- Normal consumption · MS212-TN-0019 · 2026-11-20 08:20:00+00:00 · d=1.551
- Magnet tampering · MS212-TN-0063 · 2026-11-15 05:20:00+00:00 · d=1.555

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Do not remove a magnet with bare hands near live terminals.

- [ ] Inspect the meter case and surroundings for magnets, adhesive residue or shielding.
- [ ] Read the magnetic tamper event log with the optical probe and note the timestamps.
- [ ] Clamp the live conductor and compare with the meter's instantaneous current. (expected: Difference below 2 %)
- [ ] Photograph evidence, reseal, and open a fraud file if confirmed.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `tamper_magnetic` (0.661)
- Engine note: MS212-TN-0003 @ 2026-11-14T07:01:00+00:00: tamper_magnetic (FALSIFICATION_ATTACK) [abstain_keep_baseline, conf=0.66] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: ewma_pwr_neg (0.0000) <= 0.3344`
- `LEAF: predict 'tamper_multiple' with purity=0.27 (n=448 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0076
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0223
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0727
- Step 5: `ewma_pwr_neg` = 0.0 (<= 0.3344) → +0.0447

**TreeSHAP (log-odds, class `tamper_magnetic`), additivity error 1.24e-05**
- `derived_power_factor` = 0.8944 → +1.7094
- `neutral_imbalance_ratio_ewma_neg` = 3.9737 → +1.0907
- `residual_power_kW_ewma_pos` = 2.0842 → +0.5721
- `magnetic_field_detected` = 0.0 → -0.5463
- `neutral_imbalance_roll_mean_15m` = 0.8202 → +0.5336

**TreeSHAP by domain**
- Power & Load Residuals: +2.0536
- EWMA Drift & Persistence: +1.6307
- Neutral & Current: +0.7487
- Hardware Tamper & Diagnostics: -0.5949
- Context & Telemetry: -0.2948
- Voltage & Frequency: -0.0167

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: ewma_pwr_neg crossing 0.3344 (current 0.0000, delta 0.3344).