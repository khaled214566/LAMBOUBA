# Technician Field Report: Phase/neutral swap or neutral bypass
**Meter:** `MS212-TN-0003` | **Time:** `2026-11-19T00:35:00+00:00` | **Episode:** `EP-MS212-TN-0003-00218`

> MS212-TN-0003: Phase/neutral swap or neutral bypass (Fraud / tampering), likely (82 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| High | High | Medium | **Within 24 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
Phase and neutral were swapped or the neutral was diverted to earth, so the return current bypasses the meter. On this meter, metered power (15-min avg): 1.58 kW (expected 0.86 kW, implied by the neutral current); neutral vs. phase current: 4.0 A vs. 7.4 A (×0.54) (expected about equal (×0.8–1.25)). Energy theft and an electric-shock hazard: exposed parts may be live.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Likely (82 %)

The AI model answered Phase/neutral swap or neutral bypass (82 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: No.
5. Downward power-gap trend was 0.00, at or below the limit of 0.33.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 1.58 kW (gap +0.72 kW (+84 %)) | 0.86 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 4.0 A vs. 7.4 A (×0.54) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.73 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter tamper / event sensors | Phase/neutral swap sensor | none active | **Abnormal** |
| Meter self-diagnostic | 4 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 219.3 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 8.3 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.02 Hz | 49.5–50.5 Hz | OK |

## Evidence for and against
How the AI model's evidence about **Phase/neutral swap or neutral bypass** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `██████░░░░░░░░░░░░░░` 29.9 % · Neutral current = 0.13 A
- `███░░░░░░░░░░░░░░░░░` 16.0 % · Power gap: metered vs. neutral-implied = 1.47 kW
- `█░░░░░░░░░░░░░░░░░░░`  4.5 % · Neutral / phase current ratio = 0.02 ×
- `█░░░░░░░░░░░░░░░░░░░`  3.7 % · Neutral disturbance sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  3.1 % · Downward neutral-ratio trend = 3.71

**Argues against**
- `██░░░░░░░░░░░░░░░░░░` 10.5 % · Phase/neutral swap sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  6.3 % · Neutral/phase ratio, 15-min average = 0.54 ×
- `█░░░░░░░░░░░░░░░░░░░`  4.3 % · Consumption, 15-min average = 1.58 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Apparent power = 1.52 kVA
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Time of day (cyclic) = 0.99

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap: metered vs. neutral-implied pointed to Phase/neutral swap or neutral bypass.
- Neutral-ratio persistence score pointed to Phase/neutral swap or neutral bypass.
- Neutral current pointed to Phase/neutral swap or neutral bypass.

## What would change the verdict
- If Downward power-gap trend had been above 0.33 (it was 0.00), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▁▁▁▁▁▁▁▇█▇█▇▇▇`
- Voltage V: `▄▄▃▄▁▄▂▂▂▁█▅▅▅▅`
- Persistence σ: `▁▂▂▁▁▂▁▂▄▅▆▇▇██`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 00:21 | 219.1 | 1.62 | 1.61 | 0.01 | 7.6 | 0.13 | OK | — |
| 00:22 | 219.1 | 1.62 | 1.57 | 0.05 | 7.3 | 0.63 | OK | — |
| 00:23 | 218.8 | 1.50 | 1.57 | -0.07 | 7.2 | 0.75 | OK | — |
| 00:24 | 219.0 | 1.50 | 1.48 | 0.02 | 6.8 | 0.27 | OK | — |
| 00:25 | 218.5 | 1.50 | 1.50 | -0.00 | 7.1 | 0.24 | OK | — |
| 00:26 | 219.1 | 1.74 | 1.77 | -0.03 | 8.3 | 0.51 | OK | — |
| 00:27 | 218.6 | 1.68 | 1.66 | 0.02 | 7.7 | 0.20 | OK | — |
| 00:28 | 218.7 | 1.62 | 1.57 | 0.05 | 7.4 | 0.69 | OK | — |
| 00:29 | 218.7 | 1.56 | 0.02 | 1.54 | 0.1 | 1.68 | WARNING | phase_neutral_swap |
| 00:30 | 218.5 | 1.74 | 0.00 | 1.74 | 0.0 | 2.38 | WARNING | phase_neutral_swap |
| 00:31 | 219.8 | 1.44 | 0.03 | 1.41 | 0.1 | 2.86 ⚠ | OK | phase_neutral_swap |
| 00:32 | 219.3 | 1.68 | 0.01 | 1.67 | 0.1 | 3.20 ⚠ | WARNING | phase_neutral_swap |
| 00:33 | 219.2 | 1.56 | 0.02 | 1.54 | 0.1 | 3.44 ⚠ | OK | phase_neutral_swap |
| 00:34 | 219.3 | 1.44 | 0.03 | 1.41 | 0.1 | 3.61 ⚠ | WARNING | phase_neutral_swap |
| 00:35 | 219.3 | 1.50 | 0.03 | 1.47 | 0.1 | 3.73 ⚠ | OK | — |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Phase/neutral swap or neutral bypass.
2 × Phase/neutral swap or neutral bypass, 2 × Normal consumption, 1 × Normal solar export (Q2)
- Normal solar export (Q2) · MS212-TN-0043 · 2026-11-18 15:37:00+00:00 · d=2.158
- Phase/neutral swap or neutral bypass · MS212-TN-0102 · 2026-11-16 00:35:00+00:00 · d=2.215
- Phase/neutral swap or neutral bypass · MS212-TN-0153 · 2026-11-16 12:01:00+00:00 · d=2.458
- Normal consumption · MS212-TN-0026 · 2026-11-14 13:26:00+00:00 · d=2.898
- Normal consumption · MS212-TN-0176 · 2026-11-21 23:15:00+00:00 · d=2.91

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Shock hazard: metal parts may be live. Verify absence of voltage on enclosures first. Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Test phase and neutral polarity against the feeder reference before touching anything.
- [ ] Clamp phase and neutral separately. (expected: Neutral ≈ phase current)
- [ ] Look for a link from neutral to earth or to a water pipe.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `tamper_phase_neutral_swap` (0.821)
- Engine note: MS212-TN-0003 @ 2026-11-19T00:35:00+00:00: tamper_phase_neutral_swap (FALSIFICATION_ATTACK) [abstain_keep_baseline, conf=0.82] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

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
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0290
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0969
- Step 5: `ewma_pwr_neg` = 0.0 (<= 0.3344) → +0.0618

**TreeSHAP (log-odds, class `tamper_phase_neutral_swap`), additivity error 1.24e-05**
- `neutral_current_A` = 0.13 → +3.0429
- `residual_power_kW` = 1.4718 → +1.6262
- `phase_neutral_swap` = 0.0 → -1.0630
- `neutral_imbalance_roll_mean_15m` = 0.5376 → -0.6458
- `neutral_imbalance_ratio` = 0.0188 → +0.4575

**TreeSHAP by domain**
- Neutral & Current: +2.7992
- Power & Load Residuals: +1.3410
- EWMA Drift & Persistence: +1.0518
- Hardware Tamper & Diagnostics: -0.5013
- Voltage & Frequency: +0.3125
- Context & Telemetry: -0.1937

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: ewma_pwr_neg crossing 0.3344 (current 0.0000, delta 0.3344).