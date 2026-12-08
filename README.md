# LAMBOUBA — EnergyMind Tunisia

Anomaly detection, exact explainability, and root-cause investigation for Sagemcom **MS212** smart meters on a simulated STEG low-voltage distribution network, paired with a unified operations dashboard and 3D Sfax map console.

IEEE TSYP 14 · PES Challenge.

---

## Try the Demo (no data generation needed)

The demo dataset, its scores and the console replay database are committed to the repository (the large files through [Git LFS](https://git-lfs.com)), so a fresh clone runs the demo directly.

### 1. Prerequisites (once)
Install Python 3.11+, Git, and [Git LFS](https://git-lfs.com), then enable LFS:
```powershell
git lfs install
```

### 2. Clone
The clone downloads about 500 MB, including about 370 MB of demo data.
```powershell
git clone https://github.com/khaled214566/LAMBOUBA.git
cd LAMBOUBA
```
Check that the LFS files arrived. Every line should show a size in MB; if a file is only a few hundred bytes, run `git lfs pull`.
```powershell
git lfs ls-files -s
```

### 3. Install the Python packages
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Start the demo server
```powershell
python -m src.geo.serve --dataset demo --port 8779
```
Open **<http://127.0.0.1:8779/frontend/>** for the console (the 3D map is at `/web/`). Stop the server with Ctrl+C.

Without an API key, **Investigate root cause** answers with the built-in rule baseline. To use a language model, add a key to `.env` as described in step 2 of the Quick Start below.

`python -m src.data_gen.v5.demo` and `python -m src.monitor.build_demo` rebuild the demo data; you do not need them to run the demo.

---

## Quick Start — Launch the Unified App

Pre-trained **v5** models (`models/hybrid_xgb_ewma_v5/`), the **v5** Sfax geo bundle (`data/geo/`), and the **v5** dataset (`data/v5/`) are already built. To launch the unified console:

### 1. Install Dependencies (Python 3.11+)
```powershell
pip install -r requirements.txt
```

### 2. (Optional) Configure On-Click LLM Root-Cause Investigation
**Investigate root cause** uses GPT-6.2 Sol by default. For [AgentRouter](https://agentrouter.org/), add or replace these lines in `.env` in the repository root (next to `README.md`):
```env
AGENTROUTER_API_KEY=your_agentrouter_api_key
AGENTROUTER_MODEL=gpt-6.2-sol
```
Replace `your_agentrouter_api_key` with your AgentRouter token. If you previously saved that token under `OPENAI_API_KEY`, rename it to `AGENTROUTER_API_KEY`. Restart the server after editing `.env` and look for `LLM: AgentRouter/gpt-6.2-sol` in the terminal. The result shows which provider answered, and repeat clicks reuse successful investigations.

AgentRouter requests go to `https://agentrouter.org/v1/chat/completions`. For direct OpenAI, use `OPENAI_API_KEY` with an OpenAI-issued key and leave `AGENTROUTER_API_KEY` unset. `AGENTROUTER_MODEL` and `OPENAI_MODEL` override the default for their respective providers.

`.env` is ignored by Git and is outside the server's public asset directories. Existing environment variables take precedence over `.env`. To opt into Groq fallback, set `ROOTCAUSE_GROQ_FALLBACK=1` and `GROQ_API_KEY`.

If you see **Rule baseline — AI unavailable**, check the server terminal for the provider error. HTTP 401 means the provider rejected its key; replace it with a valid key. HTTP 429 means you hit a rate or quota limit. `/api/health` reports `llm: true` when a key is configured; it does not validate the key.

### 3. Prepare the Test Replay and Start the Server
```powershell
python -m src.monitor.build_replay
python -m src.geo.serve
```
* Build the replay once, and rebuild after changing the v5 test splits or detector. It scores the two test splits over their shared November 25–26 window and stores the result in `data/v5/monitor_cache/test_replay.sqlite3`.
* Open **<http://127.0.0.1:8777/>** and click **Enter console**. The console starts at November 25, 00:00 UTC and reads one recorded minute per second. All 200 meters are included in each minute, and **Replayed days** shows daily averages for the minutes played so far.
* Open an alert and select **Investigate root cause**. When it finishes, choose **EN**, **FR**, or **AR** under **Field report** to open the report with the completed investigation.
* **3D Grid Map** follows the console's replay position, including in fullscreen. The standalone map at <http://127.0.0.1:8777/web/> has its own timeline.
* Optional flags: `--port 8778`, `--dataset v5` (default follows `data/geo/manifest.json`), `--replay-speed 60` (data seconds per real second, also the default).

---

## Architecture & What Is New in v5

| Layer | Role | Location |
|---|---|---|
| **v5 Cause-Driven Generator** | 28 hidden root causes across 6 families (`F1`–`F6`) on 2 substations × 12 feeders, 200 meters, 14 days, with ~15% decoy traps and latched cover-tamper flags. | `src/data_gen/v5/` |
| **Data Layer & Partitioner** | Whole-segment spatial hold-out (44 unseen meters), 50-column causal feature matrix, leak-free splits. | `src/data/` |
| **Hybrid Detector (`v5`)** | 25-class XGBoost + per-meter Causal EWMA monitor + temperature calibration. | `src/models/` + `models/hybrid_xgb_ewma_v5/` |
| **Exact Explainability & Reports** | Native XGBoost TreeSHAP (`pred_contribs=True`), `option_2_decision_tree` path shifts, `ThresholdProvenance`, counterfactual margins, `SimilarCaseIndex`, and EN/FR/AR technician reports. | `src/models/explainability.py`, `technician_report.py`, `escalation_service.py` |
| **Root-Cause Investigator** | Read-only grid tools (`V5Store`), deterministic `rule_baseline`, grounding validator, and on-click GPT-6.2 Sol requests with disk cache (`data/v5/llm_cache/`). | `src/rootcause/` |
| **Live Replay & Geo Server** | Serves the console, map, and on-demand reports; `/api/replay/frame` reads one indexed minute of held-out test telemetry. | `src/geo/serve.py`, `src/monitor/` |
| **Unified Frontend** | Single-page operations console (Dashboard, Real-Time Monitoring, **3D Grid Map**, Alerts, XAI Explanation, Anomaly Generator, Reports & History). | `frontend/` + `web/` |
| **Isolated Legacy Artifacts** | Superseded v1–v4 models, historical reports, old design drafts, and `Agentic Rag/` prototype. | `archive/` |

### Key v5 Results
* **Detector (`models/hybrid_xgb_ewma_v5/`, whole-segment `test_spatial`):** Tier-2 macro-F1 **0.9784** (up from 0.9756 in v4), Tier-1 macro-F1 **0.9844**, `NORMAL` false-alarm rate **0.38%**. Latched cover-tamper flags raised `tamper_top_cover` and `tamper_terminal_cover` validation F1 from 87.4%–89.5% to **97.9%**.
* **Root-Cause Rule Baseline (200-episode eval set):** **66.5% top-1** / **87.0% top-2** (vs. 17.9% random chance).
* **Test Suite:** `281 passed` (`python -m pytest -q`).

---

## Rebuilding v5 from Scratch (Full Pipeline)

If you want to regenerate the v5 dataset, retrain the detector, rebuild the report bundle, and rebuild the Sfax 3D map:

```powershell
# 1. Generate v5 telemetry + grid context tables (seed 42)
python -m src.data_gen.v5.generate --output-dir data/v5

# 2. Build leak-free train / val / test_temporal / test_spatial splits
python -m src.data.partition_v5

# 3. Train the v5 Hybrid XGBoost + EWMA detector
python -m src.models.train_v5

# 4. Score episode-level recall and detection delay
python -m src.models.evaluate_episodes --processed-dir data/v5/processed --model-dir hybrid_xgb_ewma_v5 --report reports/episode_level_comparison_v5.json

# 5. Fit the white-box escalator + similar-case index + sample EN/FR/AR reports
python -m src.models.build_report_bundle --dataset v5

# 6. Build and score the 200-episode root-cause evaluation set
python -m src.rootcause.evaluate --build-eval-set

# 7. (Optional) Run the capped 6-episode LLM showcase
python -m src.rootcause.showcase

# 8. Build the Sfax 3D GeoJSON bundle for v5 (uses cached Overpass OSM data)
python -m src.geo.build --dataset v5

# 9. Prepare the held-out test replay for the console
python -m src.monitor.build_replay
```

---

## Running Tests & Health Check

```powershell
# Run the full test suite (281 tests)
python -m pytest -q

# Verify server health while src.geo.serve is running
# -> http://127.0.0.1:8777/api/health
```

---

## Project Layout

```text
TSYP 2/
├── frontend/               # Unified PowerSense operations console (includes 3D Grid Map tab)
├── web/                    # Embedded 3D Sfax MapLibre GL JS 5.6.1 console (vendored offline assets)
├── src/
│   ├── data_gen/v5/        # Cause-driven v5 grid + telemetry generator
│   ├── data/               # Partitioners, loader, 50-col feature matrix
│   ├── models/             # Hybrid detector, TreeSHAP explainability, white-box escalators, EN/FR/AR reports
│   ├── rootcause/          # V5Store tools, rule baseline, LLM investigator, validator, showcase
│   ├── monitor/            # Live operational-day replay engine
│   └── geo/                # OSM/Sfax GeoJSON builder + unified HTTP/API server (serve.py)
├── data/
│   ├── v5/                 # v5 Parquet tables, splits, answer_key/, llm_cache/, monitor_cache/
│   └── geo/                # Sfax GeoJSON layers, status.json, manifest.json
├── models/
│   └── hybrid_xgb_ewma_v5/ # Active v5 detector, deployed_escalator.joblib, case_index.joblib
├── reports/                # v5 evaluation reports, LLM showcase, sample EN/FR/AR reports
├── schemas/                # Data contract YAML schemas
├── docs/                   # Architecture docs & v5 root-cause design spec
├── tests/                  # Pytest suite (281 tests)
└── archive/                # Isolated legacy v1–v4 models, historical docs/reports, Agentic Rag prototype
```

---

## Attribution

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL 1.0). Geocoding via Nominatim; building and road geometry via the Overpass API.
