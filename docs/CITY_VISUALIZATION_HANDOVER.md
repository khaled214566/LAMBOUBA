# Interactive 3D City & Neighborhood Visualization — Handover

**Project:** EnergyMind Tunisia (LAMBOUBA) · STEG / Sagemcom MS212 neighborhood anomaly detection
**Anchor city:** Sfax, Tunisia (chosen by the user)
**Date:** 2026-12-05 · **Revised:** 2026-12-05, rebuilt on the v4 dataset (see the addendum, section 10)

---

## 1. What I found in the original LAMBOUBA architecture

LAMBOUBA was a **pure Python data-science repository** with no application layer at all.

| Area | State before this work |
|---|---|
| `src/data_gen/` | Four-module physics simulator producing a 50-meter, 7-day, 1-minute telemetry CSV (504,000 rows). Hardcoded output path to another developer's desktop. |
| `src/data/` | `config.py` (paths, `HELD_OUT_METERS`, `ORIGINAL_COLUMNS`, `TIER1_TARGET_MAP`), feature builder, partitioner. |
| `src/models/` | XGBoost 25-class classifier plus causal monitors (`CausalEWMAMonitor`, `KalmanEWMADetector`, `CausalCUSUM`). |
| `models/`, `reports/` | Three trained bundles and row-level evaluation reports. |
| Frontend | **None.** No `web/`, no JS, no HTML, no server, no API. |
| Geographic data | **None.** No coordinates, no city, no addresses — the only spatial concepts were `feeder_id`, `phase` and `distance_from_transformer_m`. |
| Secrets | None in the repo; nothing needed to be hidden. |

Three things shaped the design that followed:

1. **The topology is one-dimensional, not geographic.** Each meter has a feeder, a phase and a distance from the transformer. That is genuinely enough to place it on a map — but only as a *projection*, never as a survey.
2. **Classification is hierarchical.** 25 fine classes collapse to 5 Tier-1 groups through `TIER1_TARGET_MAP`. The map encodes Tier-1; the inspector shows the fine class.
3. **Row-level metrics overstate the problem.** Earlier in this session we established that the meaningful unit is the *episode* (3,833 of them), not the row, and implemented `src/models/episode_eval.py` with a k-of-n confirmation rule. **The map reuses that exact code** (`src/geo/status.py` imports `segment_episodes` and `first_confirmation_index`) so what an operator sees on the map and what the evaluation report says can never drift apart.

Nothing in `src/data_gen/`, `src/data/` or `src/models/` was restructured to make room for the map. The geographic layer is a new, separate package that *reads* the existing domain tables.

---

## 2. What I implemented

### A geographic data pipeline (`src/geo/`, Python)

`python -m src.geo.build` fetches real OpenStreetMap geometry for Sfax, projects the dataset's electrical topology onto it, replays a trained detector over the operational day, and writes a self-describing bundle of GeoJSON to `data/geo/`.

### An operator console (`web/`, vanilla ES modules + MapLibre GL JS)

- **Globe entry point.** The map opens as a lit globe (MapLibre v5 `projection: {type: "globe"}`) with an atmosphere that fades out by zoom 7. "Enter city view" flies to Sfax at zoom 15.2 / pitch 55°; the projection unrolls to Mercator by itself — one map instance, no second engine, no teardown.
- **3D city.** 1,542 real building footprints extruded by per-building height, 554 street centrelines, three named quarters with derived extents and HTML labels (Latin + Arabic names), twelve feeder trunks, the substation.
- **Energy overlay.** 200 meters coloured by the detector's Tier-1 output, anomaly rings on meters with an active episode, and buildings that host a meter inheriting that meter's status so the *city itself* shows grid health.
- **Selection.** Quarters, buildings, feeders and meters are all selectable, by click or from the left panel or search; selection and hover run through `setFeatureState`, never by rewriting source data.
- **Inspector.** Per-entity panels: asset facts, the detector's own classification and confidence, and the episode list with predicted vs. labelled class, duration and confirmation delay.
- **Timeline.** A 48-bucket stacked chart of the operational day. Scrubbing recomputes severity at that instant across every layer, the quarter and feeder lists, and the inspector.
- **Layer and classification controls**, a legend that encodes status by colour *and* glyph *and* label, and persistent provenance chips.

### Tests

`tests/geo/test_geo_placement.py` (37) and `tests/geo/test_geo_osm.py` (17).

---

## 3. Files created or modified

### Created — geographic backend

| File | Purpose |
|---|---|
| `src/geo/__init__.py` | Package marker. |
| `src/geo/config.py` | Sfax anchor (geocoded via Nominatim), bbox, city view, feeder bearings, phase offsets, snap radius, provenance constants, output paths, OSM attribution. **The city is a constant in one file, not scattered through the code.** |
| `src/geo/osm.py` | Overpass client with a disk cache, ring normalisation (RFC 7946 counter-clockwise), footprint area, building-height derivation, GeoJSON assembly. |
| `src/geo/placement.py` | Local equirectangular frame, trunk geometry, convex hull, quarter extraction, meter placement and building snapping, feeder routes, neighborhood polygons. |
| `src/geo/status.py` | Replays a trained detector over the operational day and produces per-meter status, confirmed episodes and the timeline — **by calling `src/models/episode_eval.py`**, not by reimplementing it. |
| `src/geo/build.py` | CLI that runs the whole pipeline and writes `data/geo/` plus a `manifest.json` that states what is real and what is derived. |

### Created — frontend

| File | Purpose |
|---|---|
| `web/index.html` | Operator shell: top bar, left panel, map workspace, right inspector, bottom timeline. |
| `web/css/app.css` | Dark control-room theme; CSS-grid layout with collapsible panels. |
| `web/js/data/store.js` | **All** domain data access and joins. No MapLibre import. |
| `web/js/map/style.js` | Style, globe projection, basemap, camera moves. |
| `web/js/map/layers.js` | Sources, layers, data-driven paint expressions, severity injection, visibility and filters. |
| `web/js/map/interactions.js` | Hover and selection via `setFeatureState`. |
| `web/js/ui/panels.js` | Left navigation, inspector, timeline, legend wiring. No MapLibre style knowledge beyond calling `layers.js`. |
| `web/js/main.js` | Bootstrap and camera modes. |
| `web/vendor/maplibre-gl.js`, `.css`, `README.md` | Vendored MapLibre GL JS 5.6.1 with a provenance table and the CSP it needs. |

### Created — data and tests

- `data/geo/` — `manifest.json`, `buildings.geojson`, `roads.geojson`, `neighborhoods.geojson`, `meters.geojson`, `feeders.geojson`, `substation.geojson`, `status.json`, plus the Overpass response cache.
- `tests/geo/test_geo_placement.py`, `tests/geo/test_geo_osm.py`.
- `.claude/launch.json` — static-server config for local preview.

### Modified (one real bug fixed)

| File | Change |
|---|---|
| `src/geo/osm.py` | `_signed_area_deg2` now wraps the ring instead of assuming it is closed. Shoelace is translation-invariant only over a closed loop, and these coordinates sit far from the origin, so on an unclosed ring it did not lose a sliver — it returned a number four orders of magnitude wrong. The production path always closed its rings first, so no emitted data was ever affected; the guard stops the next caller from being bitten. Covered by `test_ring_area_is_in_square_metres`. |

Files modified **earlier in this session**, for the data work rather than the map: `src/data_gen/module1_grid_physics.py`, `module2_stateful_integrator.py`, `module3_spatial_sensor_engine.py`, `generate_neighborhood_dataset_v2.py`, `src/models/train_hybrid_kalman_ewma.py`, plus the new `src/models/episode_eval.py`, `evaluate_episodes.py` and `tests/models/test_episode_eval.py`.

**No existing module was restructured for the map.** `src/geo/` only imports `src.data.config` and `src.models.episode_eval`, both read-only.

---

## 4. Mapping technologies, and why

| Choice | Why |
|---|---|
| **MapLibre GL JS 5.6.1** | Required by the brief, and the right call: since v5 the globe is a *projection setting on an ordinary style*, so one map instance serves both the wide-area overview and the pitched urban view and unrolls to Mercator by itself. `fill-extrusion` gives true 3D buildings without a second rendering stack. BSD-3-Clause, no account, no key. |
| **No Three.js / Cesium / deck.gl** | Nothing here needs them. 1,542 extruded footprints and 50 points are well inside what MapLibre's own layers handle, and a second engine would mean a second camera to keep in sync. |
| **No build step, no framework** | LAMBOUBA is a Python repo with no Node toolchain. Native ES modules load directly from any static server, so the visualization adds zero build infrastructure and no `node_modules`. |
| **Vendored MapLibre, not a CDN** | The console works offline except for basemap tiles, and the exact bytes being shipped are pinned and attributable. |
| **OpenStreetMap raster basemap** | No API key, so **no secret exists in the frontend to leak**. Attribution is in the map control, the footer and `manifest.json`. For anything beyond prototype traffic, point `BASEMAP.tiles` in `web/js/map/style.js` at your own tile server — OSMF's tiles are not for production load. |
| **No glyph server** | None is bundled, so a `symbol` layer would silently render nothing. Quarter names and the substation use a handful of HTML markers instead. |

---

## 5. How geographic data is obtained and processed

```
Overpass API ──► src/geo/osm.py ──┐
(buildings, roads,                │
 place points)                    ├──► src/geo/build.py ──► data/geo/*.geojson
                                  │
meter registry  ──► placement.py ─┤
(feeder, phase, distance)         │
                                  │
trained detector ──► status.py ───┘
```

1. **Anchor.** Sfax was geocoded once through Nominatim and the result **frozen into `src/geo/config.py`** — the build does not geocode at runtime. A 1.6 km × 2.2 km bbox is centred on it.
2. **Fetch.** Three Overpass queries (buildings, roads, `place=suburb|quarter|neighbourhood`), cached to disk so re-runs do not re-query. User-Agent is a generic project string; no personal data is sent.
3. **Normalise.** Rings closed and wound counter-clockwise per RFC 7946; footprint area computed in a local equirectangular frame.
4. **Heights.** A real `height` tag wins; then `building:levels` × storey height; otherwise a per-type storey band scaled by footprint area with a deterministic per-building jitter (FNV hash of the OSM id — repeatable, never `random`). The source is recorded per building and shown in the inspector. **34 of 1,542 buildings have real height data; 1,508 are estimated and say so.**
5. **Project the topology.** Each meter is placed `distance_from_transformer_m` down its feeder's bearing from the substation, offset laterally by phase, then **snapped to the nearest unused real building centroid within 90 m** — one building holds one meter, so premises are never double-booked. 140 of 200 meters snapped to a real footprint; 60 had no unused building in range and sit on the trunk, tagged `trunk_offset`.
6. **Quarters.** Real OSM names and label points; the boundary is the padded convex hull of the real buildings nearest that point, tagged `derived_from_osm_place_points`.
7. **Status.** The trained detector is replayed over the operational day; episodes are segmented and confirmed with the same 2-of-5 rule used in the evaluation report.

Coordinates are kept at 7 decimal places (~1 cm) throughout; nothing is rounded into a tile grid or silently reprojected. Everything is EPSG:4326, `[lon, lat]`.

---

## 6. Real data vs. simulated data

This distinction is enforced in three places: a `geometry_provenance` field on **every** feature, chips pinned to the map, and plain-language notes in the inspector.

| Element | Status |
|---|---|
| Building footprints and shapes | **Real** — OpenStreetMap (ODbL) |
| Street centrelines | **Real** — OpenStreetMap |
| Quarter names (Latin + Arabic) and label points | **Real** — OpenStreetMap |
| City anchor coordinates | **Real** — Nominatim geocode of Sfax |
| Building heights | **34 real** (OSM tags) / **1,508 estimated** from footprint and type, marked `estimated_from_footprint` |
| Quarter boundaries | **Derived** — hull of nearby real buildings, not an administrative border |
| Substation position | **Derived** — a modelling anchor, labelled "not a surveyed STEG asset" |
| Feeder trunk routes | **Derived** — straight radial runs at assigned bearings, not surveyed cable routes |
| Meter positions | **Derived** — projected from real electrical attributes onto real buildings; not service addresses |
| Meter attributes (feeder, phase, distance, household type, comms channel) | **From the project dataset** — simulated telemetry, but the project's own domain data, not invented in the frontend |
| Classifications, Tier-1 groups, confidences | **The detector's own output** on held-out data. Never synthesised, never interpolated. Where a value is absent the UI shows "—". |
| Episode start/end, duration, confirmation delay | **Computed** by `src/models/episode_eval.py` from detector output |

The underlying telemetry is itself simulated — that is what LAMBOUBA is. What this layer adds is a clear line between *real geography*, *derived placement* and *model output*, so nothing on screen can be mistaken for a measurement that was never taken.

Confidence is displayed as what it is: the classifier's softmax output, with a note that it is not a calibrated probability of fraud. The ten meters excluded from training are flagged `unseen in training` on the map and in the inspector, because the model is measurably weaker on them.

---

## 7. How to run it

```powershell
pip install -r requirements.txt
```

```powershell
python -m src.geo.build
```

```powershell
python -m http.server 8777
```

Then open **http://127.0.0.1:8777/web/**.

Serve the **repository root**, not `web/` — the page reads `../data/geo/`. Opening `index.html` from the filesystem will not work: ES modules and `fetch` both require HTTP.

Useful flags:

- `python -m src.geo.build --refresh-osm` — bypass the Overpass cache.
- `python -m src.geo.build --no-status` — geometry only, no detector needed.
- `python -m src.geo.build --detector hybrid_xgb_kalman_ewma --k 3 --n 10` — a different model or confirmation rule.

---

## 8. Build and test results

**Python test suite — 117 passed, 0 failed** (`python -m pytest -q`, 41.9 s), of which 54 are new in `tests/geo/` and `tests/models/`. The pre-existing suite still passes unchanged.

**Browser verification** (MapLibre 5.6.1, 1440×860), each item observed, not assumed:

| Criterion | Result |
|---|---|
| Globe / wide-area overview loads | Yes |
| Navigates to the project city | Yes — "Enter city view" flies to Sfax |
| Transitions to a detailed urban view | Yes — globe unrolls to pitched Mercator |
| Buildings render with meaningful 3D height variation | Yes — 3.2 m to 35.2 m across 155 distinct values |
| Neighborhood boundaries and labels readable | Yes — dashed rings, Latin + Arabic labels |
| Neighborhood selection | Yes — map, left panel and search all select |
| Building selection | Yes |
| Inspector shows the correct entity | Yes — verified on MS212-TN-0007: classification, 99.8 % confidence, 307/1440 minutes flagged, 14 episodes with predicted vs. labelled class |
| Energy assets and anomalies in the right place | Yes — meters on their snapped buildings, rings only where an episode is active |
| Layer controls | All 10 layers present; toggles flip `visibility` correctly |
| Classification filter | Rewrites the layer filter; unticking "Normal" leaves critical/warning/unknown |
| Legend accuracy | Colour + glyph + text for every encoding; no colour-only cue |
| Simulated data clearly identified | Provenance chips, per-feature badges, inspector notes |
| Resizing and camera controls | Collapsing a panel resizes the canvas (824 → 664 px) and the map re-renders |
| Console errors | **None.** One MapLibre style-validation error was found and fixed (`circle-radius` nested two zoom interpolations, so `meters-dot` was silently never added). |
| Performance | Warm camera move to idle **1.03 s**; six timeline scrubs — each one recolouring 1,542 buildings and 200 meters — **63 ms total**, ~10 ms each. |
| Secrets in frontend | **None.** No API key is required by any dependency. |

---

## 9. Known limitations and recommended next steps

Honestly stated, worst first.

1. **The quarters are very unevenly populated.** On the v4 rebuild all three OSM quarters contain meters, but the split is 110 / 88 / 2 — Erbadh holds two. That is the true answer for a 200-meter network inside a 1.6 km extract, not a bug, but the "neighborhood" framing is still thinner than the brief imagines. A wider bbox, or a network spanning more of Sfax, would spread it.
2. ~~**The v4 dataset is generated but nothing is trained on it yet.**~~ **Done** — see the addendum. The detector was retrained on v4 (`models/hybrid_xgb_ewma_v4/`) and `data/geo/` rebuilt from it. The map and the evaluation reports are consistent with each other on v4.
3. **Meter positions are plausible, not true.** They are a deterministic projection of real electrical attributes onto real buildings. Every surface says so, but an operator who ignores the labels could still over-read them. Replacing them with a real service-address export would need only a new loader in `src/geo/build.py`; nothing downstream would change.
4. **Status is a replay, not a feed.** `data/geo/status.json` is a static snapshot of one operational day (2026-11-26 on the v4 rebuild). There is no backend and no streaming. The store already treats status as optional and separate, so adding a polling or WebSocket source is a change in `web/js/data/store.js` alone.
5. **Basemap tiles come from OSMF.** Fine for a prototype; swap `BASEMAP.tiles` for your own tile server before anything resembling production traffic.
6. **No glyph server, so no symbol layers.** Labels are HTML markers, which is fine at this count but would not scale to hundreds. Bundling a glyph set would allow real collision-aware labelling.
7. **The frontend has no automated tests.** The Python geographic layer is covered; the browser layer was verified by hand. A Playwright smoke test (load, enter city, select a meter, assert the inspector) would be cheap and worth having.
8. **Mobile is untested.** The layout is a three-column grid built for an operator's desktop.
9. **No WebGL fallback.** If the context fails, MapLibre throws and the loading overlay stays up. A caught failure with a plain message would be a small improvement.
10. **Experiment A (`hybrid_xgb_cusum`) remains unreproducible** — no code in `src/` constructs `CausalCUSUM`. It is reported as `"status": "unreproducible"` rather than silently skipped.

### Recommended order of work

1. ~~Retrain on the v4 dataset, then rebuild `data/geo/` from it.~~ Done.
2. Add the Playwright smoke test.
3. Replace the replayed `status.json` with a small live endpoint.
4. Add a WebGL-failure message and a narrow-viewport layout.

---

## 10. Addendum — v4 rebuild and UI redesign

Two things happened after the handover above was written: the detector was
retrained on the v4 dataset and the map rebuilt from it, and the operator
interface was redesigned. The body of this report has been corrected where it
stated a figure that the rebuild changed; this section records the rest.

### 10.1 The map now runs on v4

`src/geo/build.py` gained a `DATASETS` table and a `--dataset` flag, so the v3
and v4 bundles can be built side by side without editing code. `data/geo/` is
now the v4 build:

| | v3 build | v4 build |
|---|---|---|
| Meters | 50 (38 snapped) | **200 (140 snapped)** |
| Feeders | 3 | **12** |
| Quarters with meters | 2 | **3** (110 / 88 / 2) |
| Operational day | 2026-11-19 | **2026-11-26** |
| Episodes on the operational day | — | **1,132, of which 1,113 were confirmed by the 2-of-5 rule** |
| Detector | `hybrid_xgb_ewma` | **`hybrid_xgb_ewma_v4`** |

Building and road geometry is unchanged — same bbox, same OSM extract, 1,542
buildings and 554 roads.

One bug surfaced only at 12 feeders. The fixed bearing table in
`src/geo/placement.py` was drawn for three feeders; mixing its values with
evenly spaced ones put `feeder_02` (152°, tabled) 2° from `feeder_06` (150°,
computed), so two trunks rendered as one line. The table now applies only when
the network is exactly the three feeders it was drawn for, and two tests pin
both branches. The v3 bundle still rebuilds byte-identical.

### 10.2 The interface was rebuilt around the operator's question

The first console was organised around the data model — a list per entity type.
The redesign is organised around *what is wrong right now, and where*.

- **The map is the document.** The basemap is pushed to a near-monochrome
  substrate (saturation −0.88, brightness capped at 0.46) so every chromatic
  pixel on screen belongs to grid status rather than to cartography.
- **Numbers are instrument readings.** Counts, confidences and delays are set in
  tabular monospace so columns of figures line up and a changing digit does not
  reflow its neighbours.
- **Status is never colour alone.** Every severity is carried by colour *and*
  outline *and* text, which is both an accessibility requirement and a
  robustness one on a dark map.
- **A severity KPI cluster** in the top bar doubles as the map filter: the
  counts are the control.
- **An "Active episodes" pane** lists what is currently confirmed, so the
  operator does not have to find it by scanning the map.
- **The console opens on a moment, not the day.** Taking the worst status each
  meter reached over the whole day colours 176 of 200 meters critical and says
  nothing useful. At any single instant it is roughly 148–169 nominal with 10–25
  of each fault type — a readable picture. "Worst today" is one click away in
  the timeline bar.
- The legend is collapsed by default, the panels are collapsible, and the
  provenance disclosure moved into a chip-and-popover so it is always reachable
  without occupying the canvas.

No new runtime dependency was added. Still MapLibre GL JS 5.6.1 only, vendored,
no build step, no API key.

### 10.3 Verification after the rebuild

Re-checked in the browser at 1500×900 on the v4 bundle: all six map layers
present, 200 meters rendering, KPIs live (13 critical / 18 warning / 21 degraded
/ 148 nominal at the default moment), quarter and feeder lists populated,
entity-list layout correct, **no console errors**. The Python suite is at **119
passing**.
