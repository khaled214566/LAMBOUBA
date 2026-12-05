# Technician Field Report — `EP-MS212-TN-0008-00003`
**Meter:** `MS212-TN-0008` | **Time:** `2026-11-13T03:44:00+00:00` | **Engine:** `option_1_physics_rules`

> **Executive Note:** MS212-TN-0008 @ 2026-11-13T03:44:00+00:00: constant_bias (DATA_QUALITY_ISSUE) [override, conf=0.82] — RULE 2b: B_ewma=NORMAL, ewma_pwr_score (2.992) > h (2.521) with flat slope (-0.0079) and |mean(res_pwr)| (15.530 kW) > bias_abs_thr (2.500).

## 1. Verdict & Severity
- **Final Classification:** `constant_bias` (`DATA_QUALITY_ISSUE`)
- **Severity:** MEDIUM (Metering / Drift)
- **Action:** `override` (confidence: `0.82`) | **B_ewma Baseline:** `normal` (`1.00`)
- **Escalation Triggers:** ewma_disagreement

## 2. Why It Was Classified This Way
### White-Box Decision Trace
- RULE 2b: B_ewma=NORMAL, ewma_pwr_score (2.992) > h (2.521) with flat slope (-0.0079) and |mean(res_pwr)| (15.530 kW) > bias_abs_thr (2.500).

### Top XGBoost TreeSHAP Drivers
- `residual_power_roll_mean_15m` = `-15.5303` (SHAP: `+1.2100`)
- `neutral_imbalance_ratio_monitoring_score` = `3.2127` (SHAP: `-0.5112`)
- `neutral_imbalance_ratio` = `1.0455` (SHAP: `+0.4800`)
- `neutral_imbalance_roll_mean_15m` = `36.3765` (SHAP: `+0.3270`)
- `derived_q1_kvar` = `0.12` (SHAP: `+0.2467`)

## 3. Why That Exact Threshold
- **`ewma_control_limit_h` = `2.5205`** (`val_calibrated`, val FAR=0.0036) — Formula: `h = L * sqrt(lam / (2 - lam)) with lam=0.30`. EWMA statistical control limit tuned on val to bound NORMAL false alarms.
- **`drift_slope_thr` = `0.3062`** (`val_calibrated`, val FAR=0.0037) — Formula: `argmax_c F1(meter_drift | val) s.t. NORMAL FAR <= 0.005`. Minimum 15-min upward EWMA slope distinguishing progressive meter_drift from noise.
- **`bias_abs_thr` = `2.5`** (`val_calibrated`, val FAR=0.0272) — Formula: `argmax_c F1(constant_bias | val) s.t. NORMAL FAR <= 0.005`. Minimum 15-min |residual_power_kW| mean for sustained constant_bias.
- **`ms212_voltage_band` = `207.0`** (`ms212_spec`) — Formula: `230 V +/- 10% = [207.0 V, 253.0 V] (Sagemcom MS212 datasheet)`. Physical supply voltage envelope per MS212 specification.

## 4. 15-Minute Causal Timeline
| Timestamp | Voltage (V) | Power Residual (kW) | EWMA Score | Auto Diag | Breaker |
|---|---:|---:|---:|---|---|
| 2026-11-13T03:37:00+00:00 | 226.3 | -17.6228 | 3.975 | WARNING | CLOSED |
| 2026-11-13T03:38:00+00:00 | 225.2 | -15.7528 | 3.982 | WARNING | CLOSED |
| 2026-11-13T03:39:00+00:00 | 226.3 | -16.5240 | 3.988 | WARNING | CLOSED |
| 2026-11-13T03:40:00+00:00 | 225.9 | -15.9510 | 3.991 | WARNING | CLOSED |
| 2026-11-13T03:41:00+00:00 | 226.5 | -18.0042 | 3.994 | WARNING | CLOSED |
| 2026-11-13T03:42:00+00:00 | 226.2 | -14.9469 | 3.996 | WARNING | CLOSED |
| 2026-11-13T03:43:00+00:00 | 226.2 | -16.1579 | 3.997 | WARNING | CLOSED |
| 2026-11-13T03:44:00+00:00 | 226.7 | -0.0164 | 2.992 | OK | CLOSED |

## 5. Counterfactual Margin (What Would Flip This Decision)
- Would stay NORMAL if |res_pwr_mean_15m| <= 2.500 kW.

## 6. MS212 Field Action Checklist
- [ ] Verify zero-load offset with main breaker open (should read 0.00 kW).
- [ ] Check CT ratio / burden resistor integrity and terminal tightness.