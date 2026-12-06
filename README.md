# LAMBOUBA — EnergyMind Tunisia

Anomaly detection for Sagemcom **MS212** smart meters on a STEG low-voltage
distribution network, with a geographic operations console on top of it.

IEEE TSYP 14 · PES Challenge.

The project has three parts:

| Part | What it is | Where |
|---|---|---|
| **Data foundation** | A physics-grounded synthetic generator for a neighborhood of MS212 meters: grid physics, stateful integration, spatial sensor behaviour, 25 labelled scenarios. | `src/data_gen/` |
| **Detector** | A hybrid of a gradient-boosted 25-class classifier and a multivariate EWMA residual monitor, scored both row-wise and episode-wise. | `src/models/` |
| **Operations console** | A 3D map of the real city the network is modelled on, with meters, feeders, quarters and live detector output over an operational day. | `src/geo/` + `web/` |

---

## What changed in this release

Three things landed together: a larger and harder dataset (**v4**), a detector
retrained on it, and a **geographic console** (`src/geo/` + `web/`) that did not
exist before. A generator reproducibility bug was also fixed.

### 1. Generator determinism fix

`master_seed: 42` did not actually make a run reproducible. Twenty-nine
`np.random.*` calls in `module2_stateful_integrator.py` and one in
`module1_grid_physics.py` drew from the global NumPy state rather than from the
seeded generator, so two runs with the same seed produced different data and the
reproducibility guarantee in the data specification was false.

All of them now take a seeded `Generator`. Verified by generating the same
dataset twice and comparing byte-for-byte.

### 2. The v4 dataset

| | v3 | v4 |
|---|---|---|
| Rows | 504,000 | **4,032,000** |
| Meters | 50 | **200** |
| Feeders | 3 | **12** |
| Days | 7 | **14** (2026-11-13 → 2026-11-26) |
| Anomaly episodes | 3,833 | **~15,500** |
| Classes present | 25 | 25 |

Generated with `--long-episode-fraction 0.25` and grid-event quotas of 400 each.
Seed 42; the full argument set is recorded in
`data/v4/neighborhood_dataset_v4_meta.json`.

Splits follow the same **spatio-temporal hybrid** strategy as v3 — spatial
hold-out meters win over the chronological cutoffs:

```
train          2,361,600     164 meters, up to 2026-11-23
val              472,320     164 meters, 2026-11-23 → 2026-11-25
test_temporal    472,320     164 meters, from 2026-11-25
test_spatial     725,760      36 meters never seen in training, all 14 days
                ──────────
                4,032,000
```

The 36 held-out meters are chosen deterministically, quantile-spaced by
distance-from-transformer within each feeder: 3 per feeder, 12 per phase.

One gap worth stating: `frequency_deviation` is absent from `test_temporal`,
because no grid-wide event happens to fall in days 13–14. It is present in
`test_spatial`.

### 3. Retrained detector — `models/hybrid_xgb_ewma_v4/`

**Row level, `test_spatial` (36 unseen meters, 725,760 rows):**

| Metric | v3 | v4 |
|---|---|---|
| Tier-1 accuracy | 0.9853 | **0.9916** |
| Tier-1 macro-F1 | 0.9738 | **0.9867** |
| Tier-2 macro-F1 (present classes) | 0.9579 | **0.9756** |
| NORMAL false-alarm rate | 0.0032 | **0.0024** |
| Expected calibration error | 0.0023 | 0.0034 |

**Episode level, `test_spatial`, 2-of-5 confirmation:**

| Metric | v3 | v4 |
|---|---|---|
| Macro episode recall | 0.962 | **0.995** |
| Macro row recall | 0.936 | **0.967** |
| False alerts / meter-day | 0.53 | **0.33** |

The three classes that were weak in v3:

| Class | v3 episode recall | v4 episode recall |
|---|---|---|
| `meter_drift` | 0.686 | 0.928 |
| `tamper_top_cover` | 0.902 | 0.992 |
| `constant_bias` | 0.829 | 1.000 |

### 4. Honest accounting of the gain

**Part of the headline improvement is the dataset, not the model**, and the two
have to be separated.

v4 was generated with `long_episode_fraction=0.25`, which makes episodes longer
on average. A longer episode gives the 2-of-5 confirmation rule more chances to
fire, so episode recall rises even with an unchanged model. `meter_drift` is
most exposed to this, because its signal ramps in over 30 minutes while v3's
median episode lasted 21 minutes — many v3 episodes simply ended before the
drift was observable.

Rescoring the **v4 model on v3's episode-length distribution** splits the gain:

| Class | v3 | v4 | v4, standardised to v3 lengths | real model gain | gain from longer episodes |
|---|---|---|---|---|---|
| `meter_drift` | 0.686 | 0.928 | 0.784 | +0.098 | +0.144 |
| `tamper_top_cover` | 0.902 | 0.992 | 1.000 | +0.098 | −0.008 |
| `tamper_terminal_cover` | 0.927 | 1.000 | 1.000 | +0.073 | 0.000 |
| `constant_bias` | 0.829 | 1.000 | 1.000 | +0.171 | 0.000 |

So for `meter_drift`, roughly **60% of the gain comes from the easier episode
mix and 40% from the model**. For the other three the improvement is real.

Two pieces of evidence that are immune to the episode-length confound:

- At **every absolute minute since episode start**, v4 beats v3 — at minute 10,
  0.444 → 0.662; at minute 15, 0.783 → 0.891. Episode length cannot explain a
  per-minute comparison.
- False positives on normal rows fell from **0.323% to 0.242%**. A longer-episode
  mix does not make normal rows easier.

A control run with `--long-episode-fraction 0.0` would remove the confound
entirely. It has not been run.

### 5. Geographic console — new

A new `src/geo/` package builds a GeoJSON bundle for the city the network is
modelled on, and `web/` is a dependency-free operator console that renders it.

The anchor city is **Sfax, Tunisia**, geocoded through OpenStreetMap Nominatim.

**What is real and what is derived** — the console says this on screen, and so
does `data/geo/manifest.json`:

| | Source |
|---|---|
| Building footprints (1,542), street centrelines (554), quarter names | **Real** — OpenStreetMap, ODbL |
| Building heights | 34 from OSM `building:levels`; 1,508 estimated from footprint area |
| Substation, feeder trunks, meter positions, quarter boundary rings | **Derived** from the dataset's electrical topology (`feeder_id`, `phase`, `distance_from_transformer_m`). Not surveyed locations. |
| Classifications, confidences, episodes | Trained detector output on held-out telemetry |

140 of the 200 meters snapped to a real building within 90 m; the remaining 60
sit at their derived topological position. Nothing synthetic is presented as a
measurement.

The console shows one **operational day** (2026-11-26) — 1,132 ground-truth
episodes, 1,113 of them detected — with a timeline scrubber, per-meter and
per-quarter inspection, severity filtering, and a globe-to-city camera
transition. Rendering is **MapLibre GL JS 5.6.1** only, vendored under
`web/vendor/`; no Three.js, Cesium or deck.gl, no build step, no API keys.

The UI was then rebuilt around the operator's actual question — *what is wrong
right now, and where* — rather than around the data model: a near-monochrome
basemap so all colour on screen belongs to grid status, status carried by
outline and text as well as colour, instrument-style tabular numerals, and a
default view set to a **moment** in the day rather than the day's worst case
(worst-case colours 176 of 200 meters red and says nothing; "Worst today" is one
click away).

Full detail: [`docs/CITY_VISUALIZATION_HANDOVER.md`](docs/CITY_VISUALIZATION_HANDOVER.md).

### 6. Episode-level evaluation

`src/models/episode_eval.py` scores a detector the way an operator experiences
it. An **episode** is a maximal run of consecutive rows sharing one meter and one
ground-truth label. It counts as detected when *k* correct predictions fall in
any trailing window of *n* rows (default 2-of-5). This reports episode recall,
detection delay, and **false alerts per meter-day** — the number an operator
actually cares about.

This matters because several classes sit at an *information ceiling* row-wise:
the generator's cover-tamper scenarios expose evidence through a per-minute
stochastic flag at ~0.80–0.85 probability, so no model can exceed that per row.
Confirmation recovers them.

### 7. Refactors, backwards-compatible

- `src/data/feature_matrix.py` — the 50-column feature definition, extracted
  from `DatasetPartitioner` so the CSV and Parquet partitioners share one copy.
  Re-running the v3 partitioner produces byte-identical output.
- `src/data/partition_v4.py` — Parquet-native partitioner, batched by meter
  (exact, since every derived column is within-meter).
- `src/data/loader.py`, `src/models/train_hybrid.py`,
  `src/models/evaluate_episodes.py` — now take explicit `processed_dir` /
  `output_dir` / `results_path`, so v3 and v4 can run side by side.

### 8. Tests

119 passing (`python -m pytest`), including 56 new tests for the geographic
layer. Two real bugs were caught by writing them:

- **Shoelace area on an unclosed ring.** `_signed_area_deg2` assumed closed
  rings. Because these coordinates sit far from the origin, an unclosed ring did
  not lose a sliver of area — it returned a value four orders of magnitude wrong
  (176,891,270 m² for a ~10,100 m² square). The production path always closed
  rings first, so no emitted data was affected.
- **Feeder trunk collision.** The fixed bearing table was drawn for three
  feeders. On the 12-feeder v4 network, mixing tabled bearings with evenly
  spaced ones put `feeder_02` (152°, tabled) 2° from `feeder_06` (150°,
  computed) and the two trunks rendered as one. The table now applies only when
  the network is exactly the three feeders it was drawn for.

---

## Running it

### Install

```powershell
pip install pandas numpy pyarrow scikit-learn scipy xgboost matplotlib pytest
```

Python 3.9+.

### Regenerate the v4 dataset

The 129 MB Parquet file is not in the repository. It rebuilds byte-for-byte from
the seed and flags recorded in `data/v4/neighborhood_dataset_v4_meta.json`:

```powershell
python -m src.data_gen.generate_neighborhood_dataset_v2 --output-dir data/v4 --out-name neighborhood_dataset_v4 --format parquet --meters 200 --days 14 --feeders 12 --seed 42 --long-episode-fraction 0.25 --grid-quota overvoltage=400 undervoltage=400 power_cut=400 frequency_deviation=400
```

### Build the splits, then train

```powershell
python -m src.data.partition_v4
```

```powershell
python -m src.models.train_v4
```

### Score it at the episode level

```powershell
python -m src.models.evaluate_episodes --processed-dir data/v4/processed --model-dir hybrid_xgb_ewma_v4 --report reports/episode_level_comparison_v4.json
```

### Fit the report escalator and render sample field reports

```powershell
python -m src.models.build_report_bundle --dataset v4
```

Fits the white-box verification tree and the similar-case index on the v4
train/val episodes, checks the escalated detector on `test_spatial`, saves
`deployed_escalator.joblib`, `case_index.joblib` and `deployed_manifest.json`
next to the v4 detector, and writes one sample report per verdict (EN / FR /
AR) to `reports/technician_reports_v4/`.

### Build the map

```powershell
python -m src.geo.build --dataset v4
```

The detector pass runs by default; `--no-status` skips it. Add `--refresh-osm`
to re-query Overpass instead of using the local cache. The
client identifies itself as `LAMBOUBA-EnergyMind/1.0`; be considerate of the
public API's usage policy.

### Open the console

Serve the **repository root**, not `web/`, so the page can reach `data/geo/`.
To get a **Field report** button (EN / FR / AR) on every episode, use the
bundled server. It builds each technician report on click from the deployed
escalator, with no language model involved:

```powershell
python -m src.geo.serve
```

A plain static server also works, without the report buttons:

```powershell
python -m http.server 8777
```

Then open <http://127.0.0.1:8777/web/>.

### v5: hidden root causes and the root-cause investigator

v5 builds the data from the cause up. 28 hidden root causes across six anomaly
families drive the simulation, on 2 substations × 6 feeders with cable
segments and DCUs. About 15 % of the events are traps. The answer key
(`data/v5/answer_key/`) is never read by the tools or the investigator.

```powershell
python -m src.data_gen.v5.generate --output-dir data/v5
```

```powershell
python -m src.data.partition_v5
```

```powershell
python -m src.models.train_v5
```

```powershell
python -m src.models.evaluate_episodes --processed-dir data/v5/processed --model-dir hybrid_xgb_ewma_v5 --report reports/episode_level_comparison_v5.json
```

```powershell
python -m src.models.build_report_bundle --dataset v5
```

```powershell
python -m src.rootcause.evaluate --build-eval-set
```

```powershell
python -m src.geo.build --dataset v5
```

```powershell
python -m src.geo.serve
```

`partition_v5` holds out whole cable segments (20 %) for the spatial test. In the
console, every episode in one of the six families gets a **Generate root
cause** button. The server calls Groq only on that click, and only when the
`GROQ_API_KEY` environment variable is set. Without the key, the rule baseline
answers and is labelled as such. Results are cached in `data/v5/llm_cache/`.
To record the six showcase runs (capped; the key must be set):

```powershell
python -m src.rootcause.showcase
```

### Tests

```powershell
python -m pytest
```

---

## Layout

```
src/
  data_gen/       synthetic generator (grid physics, integrator, sensor engine)
  data/           partitioners, loader, shared feature matrix
  models/         training, hybrid detector, episode-level evaluation
  geo/            OSM fetch, meter placement, status export, map build CLI
web/
  index.html      operator console shell
  css/app.css     design system
  js/data/        domain data access (no map imports)
  js/map/         style, layers, interactions
  js/ui/          panels, inspector, timeline
  vendor/         MapLibre GL JS 5.6.1 (vendored, with provenance)
data/
  v4/             dataset + splits (Parquet files gitignored, regenerable)
  geo/            GeoJSON bundle + manifest
models/           trained detectors
reports/          evaluation output
docs/             architecture, data contracts, handover report
tests/            pytest suite
```

---

## Attribution

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright)
contributors, available under the Open Database Licence (ODbL 1.0). Geocoding
via Nominatim; building and road geometry via the Overpass API.
