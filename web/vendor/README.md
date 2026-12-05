# Vendored third-party assets

Self-hosted so the interface loads without a CDN and keeps working offline
(apart from basemap raster tiles, which are fetched at runtime).

| File | Version | Source | Licence |
|---|---|---|---|
| `maplibre-gl.js` | 5.6.1 | https://unpkg.com/maplibre-gl@5.6.1/dist/maplibre-gl.js | 3-Clause BSD |
| `maplibre-gl.css` | 5.6.1 | https://unpkg.com/maplibre-gl@5.6.1/dist/maplibre-gl.css | 3-Clause BSD |

MapLibre **v5 or later** is required: globe is a `projection` setting on the
style from v5 onward, and was experimental and spelled differently in v4.

## Content-Security-Policy

MapLibre starts its tile workers from `blob:` URLs and fetches raster tiles
with `fetch()` rather than `<img>`. A strict policy therefore needs:

```
worker-src 'self' blob:;
child-src  'self' blob:;
img-src    'self' data: blob:;
connect-src 'self' https://tile.openstreetmap.org;
```

Putting the tile host under `img-src` instead of `connect-src` looks correct
and fails silently.

## Basemap tiles

Raster tiles come from `tile.openstreetmap.org` at runtime. That host is
operated for modest use; for anything beyond prototype traffic, point
`BASEMAP` in `js/map/style.js` at your own tile service or a vector style.
Attribution is mandatory and is rendered by the map control and the footer.
