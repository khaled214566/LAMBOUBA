# EnergyMind Tunisia — Hybrid XGBoost + Causal CUSUM Detection Architecture

## 1. Overview

The **Hybrid XGBoost + Causal CUSUM** detector combines two complementary detection mechanisms in a single pass over the EnergyMind Parquet splits:

1. **`CausalCUSUM` (`src/models/cusum.py`)**: Tracks cumulative two-sided deviations per meter on 3 stationary physics residuals (`residual_voltage_V`, `residual_power_kW`, `neutral_imbalance_ratio`), scaled using `1.4826 * MAD` fitted strictly on `NORMAL` rows in `train.parquet`.
   - **Per-channel `NaN` freeze**: Missing packets freeze only the affected channel.
   - **`mains_power_cut == 1` reset**: Resets accumulators on grid blackouts.
   - **Capped accumulation (`s_max = 50.0`)**: Prevents multi-hour post-fault latching.
2. **`HybridXGBoostDetector` (`src/models/xgboost_hybrid.py`)**: Owns `CausalCUSUM` and trains a 25-class `XGBClassifier` (`multi:softprob`, `tree_method="hist"`, `enable_categorical=True`) on all Parquet features plus `is_missing_telemetry` and the 6 continuous `{c}_cusum_pos`/`{c}_cusum_neg` features.
   - `pred_label_tier1` is selected from summed subclass probabilities (`TIER1_TARGET_MAP`).
   - `pred_label_25` is selected as the highest-probability subclass inside `pred_label_tier1`, guaranteeing hierarchical consistency.

---

## 2. Running Training & Evaluation

```powershell
python -m src.models.train_hybrid
```

This command:
1. Loads `train.parquet`, `val.parquet`, `test_temporal.parquet`, and `test_spatial.parquet` once via `NeighborhoodDataLoader.load_processed_split()`.
2. Fits `CausalCUSUM` baselines on `train` and tunes the standalone alert threshold `h` on `val`.
3. Trains `HybridXGBoostDetector` with tempered balanced sample weights ($w_i^{0.5}$) and early stopping on `val`.
4. Evaluates `val`, `test_temporal`, and `test_spatial` and saves the model bundle and `eval_report.json` to `models/hybrid_xgb_cusum/`.

---

## 3. Running Inference on New Telemetry

```python
from src.data.config import MODELS_DIR
from src.data.loader import NeighborhoodDataLoader
from src.models.xgboost_hybrid import HybridXGBoostDetector

detector = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_cusum")
df_test = NeighborhoodDataLoader().load_processed_split("test_spatial")

preds = detector.predict(df_test)
print(preds.head())
```

---

## 4. Automated Tests

```powershell
pytest tests/models/ -v
```
