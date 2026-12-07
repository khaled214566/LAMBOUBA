# EnergyMind Tunisia (LAMBOUBA) — Complete Project File Guide

This document explains every file and directory in the active **v5** project, plus what is isolated in `archive/`.

---

## 1. Root Directory

| File / Folder | Purpose |
|---|---|
| `README.md` | Project overview, quick-start launch guide, v5 results, and full rebuild commands. |
| `PROJECT_STATUS.md` | Live engineering status, 25-class breakdown, v4 vs. v5 metrics, and next objectives. |
| `ms212_parameters.md` | Reference for Sagemcom MS212 smart-meter electrical limits, registers, tamper flags, and target labels. |
| `.env` | Local environment secrets (`GROQ_API_KEY`, `GROQ_MODEL`), gitignored and auto-loaded by `src/rootcause/llm_client.py`. |
| `.gitignore` | Ignores large Parquets, databases, `.env`, and heavy model binaries while keeping small `.joblib` deployment states tracked. |
| `pytest.ini` | Pytest configuration and test discovery settings. |
| `archive/` | Isolated legacy v1–v4 models, historical reports, old design drafts, and the unused `Agentic Rag/` prototype. |

---

## 2. `src/data_gen/` — Synthetic Grid & Telemetry Generation

### `src/data_gen/v5/` (Active v5 Cause-Driven Generator)
| File | Purpose |
|---|---|
| `__init__.py` | Package marker. |
| `causes.py` | Defines the 28 hidden root causes across 6 anomaly families (`F1`–`F6`) and `LABEL_FAMILY` mapping. |
| `topology.py` | Builds the v5 electrical network: 2 substations, 12 feeders, cable segments, DCUs, and 200 meters. |
| `knobs.py` | Tunable physical and probabilistic simulation parameters. |
| `physics.py` | Voltage drop, load flow, power factor, and electrical residual physics calculations. |
| `context.py` | Generates contextual grid tables (`assets`, `customers`, `maintenance_log`, `dcu_log`, `weather`). |
| `scheduler.py` | Schedules cause-driven episodes, ~15% decoy/trap events, latched cover-tamper flags, and writes `answer_key/`. |
| `generate.py` | CLI entry point (`python -m src.data_gen.v5.generate`) writing all v5 Parquet tables to `data/v5/`. |

### `src/data_gen/` (Shared Physics Engine & v2–v4 Legacy Scripts)
| File | Purpose |
|---|---|
| `module1_grid_physics.py` | Core 3-phase/single-phase voltage, frequency, and load physics. |
| `module2_stateful_integrator.py` | Stateful energy register integration (`active_import_kWh`, `active_export_kWh`, `reactive_Q1..Q4_kvarh`). |
| `module3_spatial_sensor_engine.py` | Per-meter sensor noise, tamper flags, and diagnostic status injection. |
| `generate_neighborhood_dataset_v2.py` | v2/v3/v4 dataset generator CLI. |
| `audit_dataset_v2.py` | Sanity/distribution audit script for generated datasets. |
| `prepare_features_and_train_v2.py` | End-to-end v2 feature prep & training script. |
| `neighborhood_dataset_meta.json` | Metadata for the legacy v2/v3 dataset. |

---

## 3. `src/data/` — Data Contracts, Splitting & Feature Engineering

| File | Purpose |
|---|---|
| `__init__.py` | Exports data loaders, partitioners, and validators. |
| `config.py` | Central paths (`PROJECT_ROOT`, `DATA_DIR`, `MODELS_DIR`), 33 raw columns, `TIER1_TARGET_MAP`, and held-out meters. |
| `models.py` | Dataclass/Pydantic domain models for meter records and schemas. |
| `schema_loader.py` | Loads YAML contracts from `schemas/`. |
| `validator.py` | Validates raw/structured tables against YAML contracts. |
| `loader.py` | `NeighborhoodDataLoader`: loads raw, structured, and processed Parquet splits (`train`, `val`, `test_temporal`, `test_spatial`). |
| `feature_engineering.py` | Row-level and rolling electrical feature calculations (power residuals, neutral imbalance, time harmonics). |
| `feature_matrix.py` | Shared 50-column ML feature matrix builder used by all partitioners. |
| `partitioner.py` | Original CSV-based spatio-temporal partitioner (v3). |
| `partition_v4.py` | Parquet-native meter-batched partitioner (v4). |
| `partition_v5.py` | **Active v5 partitioner** (`python -m src.data.partition_v5`): holds out whole cable segments (44 unseen meters) for `test_spatial`. |
| `splitter.py` | Helper utilities for temporal/spatial split indexing. |
| `reconstructor.py` | Reconstructs monolithic tables from modular domain tables. |
| `database.py` | SQLite storage adapter (`energymind.db`). |

---

## 4. `src/models/` — Detection, White-Box Escalation, Explainability & Reports

### Core Detection & Training
| File | Purpose |
|---|---|
| `__init__.py` | Package exports for detectors, escalators, explainers, and report helpers. |
| `ewma_monitor.py` | `CausalEWMAMonitor`: per-meter causal two-sided EWMA over standardized residuals (`residual_power_kW`, `residual_voltage_V`, `neutral_imbalance_ratio`). |
| `xgboost_hybrid.py` | `HybridXGBoostDetector`: pairs EWMA features with 25-class `XGBClassifier`, temperature scaling, and consistent Tier-1/Tier-2 inference. |
| `train_v5.py` | **Active v5 trainer** (`python -m src.models.train_v5`) producing `models/hybrid_xgb_ewma_v5/`. |
| `evaluate.py` | Row-level Tier-1/Tier-2 accuracy, macro-F1, `NORMAL` FAR, and per-class recall evaluation. |
| `episode_eval.py` | Operator-facing episode evaluator (2-of-5 confirmation rule, episode recall, detection delay, false alerts/meter-day). |
| `evaluate_episodes.py` | CLI runner for episode-level evaluation (`reports/episode_level_comparison_v5.json`). |
| `cusum.py`, `kalman_filter.py`, `kalman_ewma.py`, `train_hybrid.py`, `train_hybrid_kalman_ewma.py`, `train_v4.py`, `generate_charts.py` | Earlier detector experiments (CUSUM, Kalman+EWMA, v3/v4 training) kept for reproducibility and comparison. |

### White-Box Escalation & Explainability
| File | Purpose |
|---|---|
| `whitebox_escalation_core.py` | `WhiteBoxEscalatedDetector`, `EscalationConfig`, `ThresholdProvenance`, 5-min per-meter episode grouping, 15-min causal windowing, and `EpisodeSummary`. |
| `whitebox_escalators.py` | 4 transparent escalation architectures (`PhysicsEwmaRuleEngine`, `ShallowDecisionTreeEscalator`, `CalibratedScorecardEscalator`, `PrototypeCaseMatcherEscalator`). |
| `benchmark_whitebox_escalation.py` | Side-by-side benchmark harness comparing all 4 white-box escalators on `val`, `test_temporal`, and `test_spatial`. |
| `explainability.py` | Batch-vectorized `ExactTreeSHAPExplainer` (feature, domain-grouped, and contrastive SHAP with local-accuracy check) + `DecisionTreePathExplainer` telescopic shifts. |
| `escalation_service.py` | `EscalationService`: two-tier API (`score_batch()` at 0 tokens, `generate_report()` on-demand, `load_deployed()`). |

### Multilingual Technician Reports
| File | Purpose |
|---|---|
| `report_knowledge.py` | Plain-language feature glossary, per-class causes, check steps, and UI strings in **EN / FR / AR**. |
| `report_evidence.py` | Extracts key readings, threshold conditions, severity/urgency, data-consistency checks, timeline, and narrative. |
| `similar_cases.py` | `SimilarCaseIndex`: k-NN lookup of nearest historical episodes in standardized feature space. |
| `technician_report.py` | Builds the 6-section `TechnicianReport` and renders JSON, Markdown, and RTL-aware HTML. |
| `build_report_bundle.py` | CLI (`python -m src.models.build_report_bundle --dataset v5`) fitting `deployed_escalator.joblib`, `case_index.joblib`, and sample EN/FR reports. |

---

## 5. `src/rootcause/` — v5 Root-Cause Investigator

| File | Purpose |
|---|---|
| `__init__.py` | Package marker. |
| `store.py` | `V5Store`: read-only loader for `data/v5/` telemetry and context tables (never reads `answer_key/`). |
| `tools.py` | `InvestigationTools` & `TOOL_SCHEMAS`: time-bounded read-only tools (meter, neighbors, feeder head, substation, DCU, assets, customers, maintenance, weather, compact report). |
| `verdict.py` | `Verdict` dataclass and deterministic candidate list shuffler. |
| `rule_baseline.py` | Deterministic engineering rule baseline (`66.5%` top-1 / `87.0%` top-2 on the 200-episode eval set). |
| `validate.py` | `check_verdict()`: enforces valid candidate IDs, JSON schema, and grounding of cited numbers against tool outputs. |
| `llm_client.py` | `GroqClient` (auto-loads `.env`, calls `openai/gpt-oss-120b` via `requests`), `ScriptedClient` (for tests), and `InvestigationCache` (`data/v5/llm_cache/`). |
| `investigator.py` | Tool-using LLM investigation loop with 1 retry on validation failure and automatic fallback to `rule_baseline`. |
| `eval_set.py` | Builds the fixed 200-episode test evaluation set (`data/v5/root_cause_eval_set.json`). |
| `evaluate.py` | Evaluation harness (`python -m src.rootcause.evaluate`) comparing rule baseline vs. chance and majority class. |
| `showcase.py` | Capped 6-episode Groq showcase runner (`python -m src.rootcause.showcase`) writing `reports/root_cause_showcase/showcase.json`. |

---

## 6. `src/monitor/`, `src/geo/`, `frontend/`, `web/` — Live Replay, 3D Map & Unified UI

### `src/monitor/`
| File | Purpose |
|---|---|
| `__init__.py` | Package marker. |
| `replay.py` | `DayReplay` & `ReplayClock`: replays the v5 operational day (`2026-11-26`), computes confirmed episodes, dashboard KPIs, live meter telemetry, XAI payloads, and CSV exports. |
| `build_replay.py` | Pre-builds `data/v5/monitor_cache/` for fast startup. |
| `archive.py` | Helper for archiving/exporting replay snapshots. |

### `src/geo/`
| File | Purpose |
|---|---|
| `__init__.py` | Package marker. |
| `config.py` | Sfax anchor coordinates, bounding box, Overpass settings, and dataset definitions. |
| `osm.py` | Fetches/caches real Sfax buildings, roads, and quarter names from OpenStreetMap Overpass. |
| `placement.py` | Snaps meters to buildings, derives feeder trunks/substation positions, and builds neighborhood rings. |
| `status.py` | Maps detector Tier-1 predictions into map severities (`healthy`, `warning`, `critical`, `unknown`). |
| `build.py` | CLI (`python -m src.geo.build --dataset v5`) writing `data/geo/*.geojson`, `status.json`, and `manifest.json`. |
| `serve.py` | Unified `ThreadingHTTPServer` (`/` → `/frontend/`, `/web/`, `/api/health`, `/api/report`, `/api/root_cause`, and `DayReplay` `/api/*` endpoints). |

### `frontend/` (Unified PowerSense Operations Console)
| File | Purpose |
|---|---|
| `index.html` | Single-page shell with sidebar navigation (Dashboard, Real-Time Monitoring, **3D Grid Map**, Alerts, XAI Explanation, Anomaly Generator, Reports & History, Settings, Help). |
| `css/app.css` | Dark/light theme design tokens, RTL support, and embedded 3D Grid Map frame styling. |
| `js/app.js` | Console controller polling `/api/*` endpoints, rendering Chart.js charts, triggering `/api/root_cause`, and lazy-loading `/web/` in `#view-grid-map`. |
| `js/i18n.js` | Translations for EN, FR, AR, and TN. |
| `js/replay.js` | Replay controls and episode trigger helpers. |

### `web/` (Embedded 3D Sfax MapLibre Console)
| File | Purpose |
|---|---|
| `index.html` | MapLibre 3D console shell (topbar KPIs, left search/quarter/feeder list, right meter inspector, bottom timeline). |
| `css/app.css` | Near-monochrome map basemap styling and severity accents. |
| `js/main.js` | Bootstraps `Store`, `createMap()`, `Shell`, and `Selection`. |
| `js/data/store.js` | Loads `data/geo/*.json` and `*.geojson` and indexes meters/quarters/feeders. |
| `js/map/style.js`, `layers.js`, `interactions.js` | MapLibre 3D extruded buildings, feeder lines, meter circles, and click/hover interactions. |
| `js/ui/panels.js` | Left/right inspector panels, timeline scrubber, `/api/report` links, and `/api/root_cause` button. |
| `vendor/` | Offline-vendored `maplibre-gl.js` and `maplibre-gl.css` (5.6.1). |

---

## 7. `schemas/`, `data/`, `models/`, `reports/`, `tests/`, `archive/`

* **`schemas/`**: YAML data contracts (`electrical_measurements`, `energy_registers`, `meter_events`, `device_status`, `communications`, `meter_registry`, `labels`, `relationships`, `schema_version`).
* **`data/`**: `v5/` (active v5 Parquets, `splits_manifest.json`, `root_cause_eval_set.json`, `answer_key/`, `llm_cache/`, `monitor_cache/`), `geo/` (Sfax GeoJSON + `status.json` + `manifest.json`), `v4/`, `realistic/`.
* **`models/`**: `hybrid_xgb_ewma_v5/` (active v5 detector, `deployed_escalator.joblib`, `case_index.joblib`, `deployed_manifest.json`), plus `hybrid_xgb_ewma_v4/` and `hybrid_xgb_ewma/`.
* **`reports/`**: `technician_reports_v5/`, `root_cause_showcase/`, `root_cause_eval_v5.*`, `episode_level_comparison_v5.json`, `ewma_hybrid_results_v5.json`, `sample_technician_report.*`.
* **`docs/`**: Architecture specs (`data_architecture.md`, `data_contracts.md`, `hybrid_detection_architecture.md`, `v4_vs_v5.md`, `superpowers/specs/2026-12-06-v5-root-cause-investigator-design.md`, `FILE_GUIDE.md`, `DATA_PIPELINE_WALKTHROUGH.md`).
* **`tests/`**: 281 pytest tests across `tests/data/`, `tests/data_gen/`, `tests/geo/`, `tests/models/`, `tests/monitor/`, `tests/rootcause/`.
* **`archive/`**: Isolated legacy artifacts (`agentic_rag/`, `models_legacy/`, `docs_historical/`, `reports_historical/`).
