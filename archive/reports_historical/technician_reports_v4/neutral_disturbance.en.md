# Technician Field Report: Neutral disturbance
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-23T19:03:00+00:00` | **Episode:** `EP-MS212-TN-0003-00536`

> MS212-TN-0003: Neutral disturbance (Fraud / tampering), likely (89 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Medium | **Within 72 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
The neutral path is being interfered with, often a partial neutral diversion. On this meter, metered power (15-min avg): 0.89 kW (expected 0.25 kW, implied by the neutral current); neutral vs. phase current: 1.2 A vs. 4.1 A (×0.29) (expected about equal (×0.8–1.25)). Under-billing and possible floating-neutral overvoltage at the customer.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Likely (89 %)

The AI model answered Neutral disturbance (89 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: No.
5. Downward power-gap trend was 0.00, at or below the limit of 0.33.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.89 kW (gap +0.63 kW (+249 %)) | 0.25 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 1.2 A vs. 4.1 A (×0.29) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.96 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter tamper / event sensors | Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 6 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 222.1 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 5.2 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |

## Evidence for and against
How the AI model's evidence about **Neutral disturbance** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████░░░░░░░░░░░░░░░░` 21.7 % · Neutral current = 0.14 A
- `████░░░░░░░░░░░░░░░░` 20.0 % · Power gap: metered vs. neutral-implied = 1.05 kW
- `██░░░░░░░░░░░░░░░░░░`  7.7 % · Power gap, 15-min average = 0.63 kW
- `█░░░░░░░░░░░░░░░░░░░`  6.5 % · Upward power-gap trend = 3.96
- `█░░░░░░░░░░░░░░░░░░░`  4.8 % · Phase/neutral swap sensor = No

**Argues against**
- `███░░░░░░░░░░░░░░░░░` 15.8 % · Neutral disturbance sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Meter self-diagnostic = OK
- `█░░░░░░░░░░░░░░░░░░░`  1.1 % · Time of day (cyclic) = 0.27
- `█░░░░░░░░░░░░░░░░░░░`  0.8 % · Voltage variability, 15 min = 0.31 V
- `█░░░░░░░░░░░░░░░░░░░`  0.7 % · Consumption variability, 15 min = 0.14 kW

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap: metered vs. neutral-implied pointed to Neutral disturbance.
- Reactive power Q4 (capacitive import) pointed to Neutral disturbance.
- Neutral-ratio persistence score pointed to Neutral disturbance.

## What would change the verdict
- If Downward power-gap trend had been above 0.33 (it was 0.00), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▂▁▅▅▅▆▆▇▇▅▅▆▅▇█`
- Voltage V: `██▅▂▅▇▅▆▃▇▅▅▅▁▂`
- Persistence σ: `▂▁▃▄▆▆▇▇▇██████`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 18:49 | 223.0 | 0.96 | 0.91 | 0.06 | 4.1 | 0.62 | OK | — |
| 18:50 | 223.0 | 0.72 | 0.75 | -0.03 | 3.4 | 0.32 | OK | — |
| 18:51 | 222.6 | 0.84 | 0.20 | 0.64 | 0.9 | 1.28 | WARNING | neutral_disturbance |
| 18:52 | 222.1 | 0.72 | 0.10 | 0.62 | 0.4 | 2.10 | OK | neutral_disturbance |
| 18:53 | 222.5 | 0.72 | 0.19 | 0.53 | 0.9 | 2.67 ⚠ | WARNING | neutral_disturbance |
| 18:54 | 222.8 | 0.78 | 0.05 | 0.73 | 0.2 | 3.07 ⚠ | OK | neutral_disturbance |
| 18:55 | 222.6 | 0.84 | 0.12 | 0.72 | 0.6 | 3.35 ⚠ | WARNING | — |
| 18:56 | 222.7 | 1.14 | 0.25 | 0.89 | 1.1 | 3.54 ⚠ | WARNING | neutral_disturbance |
| 18:57 | 222.3 | 1.08 | 0.14 | 0.94 | 0.7 | 3.68 ⚠ | OK | neutral_disturbance |
| 18:58 | 222.8 | 0.84 | 0.24 | 0.60 | 1.1 | 3.78 ⚠ | OK | neutral_disturbance |
| 18:59 | 222.6 | 0.78 | 0.26 | 0.53 | 1.2 | 3.84 ⚠ | OK | neutral_disturbance |
| 19:00 | 222.5 | 0.96 | 0.19 | 0.77 | 0.9 | 3.89 ⚠ | WARNING | neutral_disturbance |
| 19:01 | 222.5 | 0.84 | 0.21 | 0.63 | 0.9 | 3.92 ⚠ | WARNING | — |
| 19:02 | 222.0 | 1.02 | 0.19 | 0.83 | 0.9 | 3.95 ⚠ | OK | neutral_disturbance |
| 19:03 | 222.1 | 1.08 | 0.03 | 1.05 | 0.1 | 3.96 ⚠ | OK | — |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Neutral disturbance.
5 × Neutral disturbance
- Neutral disturbance · MS212-TN-0141 · 2026-11-16 16:38:00+00:00 · d=1.276
- Neutral disturbance · MS212-TN-0044 · 2026-11-14 17:45:00+00:00 · d=1.323
- Neutral disturbance · MS212-TN-0136 · 2026-11-14 09:10:00+00:00 · d=1.4
- Neutral disturbance · MS212-TN-0200 · 2026-11-18 18:00:00+00:00 · d=1.44
- Neutral disturbance · MS212-TN-0106 · 2026-11-21 21:17:00+00:00 · d=1.543

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Clamp neutral and phase and compare. (expected: Neutral ≈ phase)
- [ ] Check neutral connections at the meter and the service drop for corrosion or looseness.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `neutral_disturbance` (0.890)
- Engine note: MS212-TN-0003 @ 2026-11-23T19:03:00+00:00: neutral_disturbance (FALSIFICATION_ATTACK) [abstain_keep_baseline, conf=0.89] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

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
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0216
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0821
- Step 5: `ewma_pwr_neg` = 0.0 (<= 0.3344) → +0.0421

**TreeSHAP (log-odds, class `neutral_disturbance`), additivity error 1.24e-05**
- `neutral_current_A` = 0.14 → +1.4948
- `residual_power_kW` = 1.05 → +1.3792
- `neutral_disturbance` = 0.0 → -1.0887
- `residual_power_roll_mean_15m` = 0.6337 → +0.5300
- `residual_power_kW_ewma_pos` = 3.9624 → +0.4459

**TreeSHAP by domain**
- Power & Load Residuals: +2.2276
- Neutral & Current: +1.6962
- Hardware Tamper & Diagnostics: -0.8373
- EWMA Drift & Persistence: +0.7619
- Voltage & Frequency: -0.0725
- Context & Telemetry: +0.0398

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: ewma_pwr_neg crossing 0.3344 (current 0.0000, delta 0.3344).