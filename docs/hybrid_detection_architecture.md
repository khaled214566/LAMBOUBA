# EnergyMind Tunisia — Hybrid XGBoost + Causal EWMA Detector

The deployed detector is `models/hybrid_xgb_ewma_v5/`. Results are in [PROJECT_STATUS.md](../PROJECT_STATUS.md).

## 1. Components

1. **`CausalEWMA`** (`src/models/ewma_monitor.py`): a two-sided, per-meter EWMA over three physics residuals (`residual_voltage_V`, `residual_power_kW`, `neutral_imbalance_ratio`). It is causal: a row only sees that meter's past. The v5 parameters are `λ = 0.3`, `h = 2.5205`, `z_clip = 4.0`, with alerts raised on the power and neutral channels.
2. **`HybridXGBoostDetector`** (`src/models/xgboost_hybrid.py`): an `XGBClassifier` (`multi:softprob`, `hist`, up to 300 rounds, depth 6, learning rate 0.08) over the Parquet features plus the monitor's outputs (50 features in v5), with temperature calibration (`T = 0.92`).
   - `pred_label_tier1` is the group with the highest summed class probability.
   - `pred_label_25` is the most probable class inside that group, so the two tiers always agree.
3. **White-box escalator** (`option_2_decision_tree`): low-confidence rows are re-checked by a depth-5 decision tree. See `deployed_manifest.json` in the model folder.

## 2. Training and evaluation

```powershell
python -m src.models.train_v5
```

This reads `data/v5/processed/`, fits the monitor on `train`, tunes on `val`, and writes the model bundle to `models/hybrid_xgb_ewma_v5/` and the results to `reports/ewma_hybrid_results_v5.json`.

## 3. Inference

The processed splits are not stored in git. Build them first (see "Rebuilding v5 from Scratch" in the [README](../README.md)).

```python
import pandas as pd
from src.data.config import MODELS_DIR
from src.models.xgboost_hybrid import HybridXGBoostDetector

detector = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_ewma_v5")
df = pd.read_parquet("data/v5/processed/test_spatial.parquet")
preds = detector.predict(df)
print(preds.head())
```

## 4. Tests

```powershell
python -m pytest tests/models -q
```

## 5. Earlier variants

CUSUM (`src/models/cusum.py`) and Kalman + EWMA (`src/models/kalman_ewma.py`) were earlier experiments and are not deployed.
