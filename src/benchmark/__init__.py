"""
EnergyMind Tunisia — Model benchmark against the deployed XGBoost + EWMA detector.

Every challenger is trained on the same v5 training rows, sees the same causal
features (or the same causal raw windows, for the sequence models), and is
scored with the project's own evaluation code on the same held-out splits.

    python -m src.benchmark.run            # train + evaluate every model
    python -m src.benchmark.report         # rebuild the report from results.json
"""
