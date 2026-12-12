/* MapLibre style and camera.
 *
 * The globe is not a separate rendering stack — since MapLibre GL JS v5 it is
 * a `projection` setting on an otherwise ordinary style, and it unrolls to flat
 * Mercator by itself as the camera descends. So one map instance serves both
 * the wide-area overview and the detailed urban view; there is no second engine
 * and no teardown between modes, which is what keeps the transition smooth.
 *
 * `sky.atmosphere-blend` gives the lit-limb "planet in space" look and is faded
 * out by zoom ~7 so no haze lingers once the map has flattened. */

export const BASEMAP = {
  id: "osm",
  tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
  tileSize: 256,
  maxzoom: 19,
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
};

export const GLOBE_VIEW = { center: [10.76, 20], zoom: 1.35, pitch: 0, bearing: 0 };

/** Raster paint for the basemap, per console theme. */
const BASEMAP_PAINT = {
  dark: {
    "raster-saturation": -0.9,
    "raster-brightness-max": 0.42,
    "raster-brightness-min": 0.03,
    "raster-contrast": 0.12,
    "raster-opacity": 0.85,
  },
  light: {
    "raster-saturation": -0.92,
    "raster-brightness-max": 1,
    "raster-brightness-min": 0.42,
    "raster-contrast": -0.08,
    "raster-opacity": 0.9,
  },
};

export function setBasemapTheme(map, theme) {
  const paint = BASEMAP_PAINT[theme] ?? BASEMAP_PAINT.dark;
  if (!map.getLayer("basemap")) return;
  for (const [prop, value] of Object.entries(paint)) map.setPaintProperty("basemap", prop, value);
}

export function buildStyle(theme = "dark") {
  return {
    version: 8,
    projection: { type: "globe" },
    sky: {
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 5, 1, 7, 0],
    },
    // Low-angle light gives the extrusions readable shading without washing
    // out the status tint on their faces.
    light: { anchor: "map", intensity: 0.38, position: [1.2, 200, 42] },
    sources: {
      [BASEMAP.id]: {
        type: "raster",
        tiles: BASEMAP.tiles,
        tileSize: BASEMAP.tileSize,
        maxzoom: BASEMAP.maxzoom,
        attribution: BASEMAP.attribution,
      },
    },
    layers: [
      {
        id: "basemap",
        type: "raster",
        source: BASEMAP.id,
        // Desaturate the basemap so status colour carries the information
        // rather than competing with cartography: all the chroma on screen
        // should belong to grid status. Dark or light to match the console.
        paint: { ...BASEMAP_PAINT[theme] },
      },
    ],
  };
}

export function createMap(container, theme) {
  return new maplibregl.Map({
    container,
    style: buildStyle(theme),
    center: GLOBE_VIEW.center,
    zoom: GLOBE_VIEW.zoom,
    attributionControl: { compact: true },
    maxPitch: 75,
  });
}

/** Flies from the globe down into the city. */
export function flyToCity(map, cityView) {
  map.flyTo({
    center: [cityView.center_lon, cityView.center_lat],
    zoom: cityView.zoom,
    pitch: cityView.pitch,
    bearing: cityView.bearing,
    duration: 4200,
    essential: true,
  });
}

export function flyToGlobe(map) {
  map.flyTo({ ...GLOBE_VIEW, duration: 2600, essential: true });
}

/** Frames a feature's coordinates. Folding into LngLatBounds keeps this
 *  geometry-type agnostic. */
export function fitFeature(map, feature, opts = {}) {
  const coords = [];
  const walk = (c) => {
    if (typeof c[0] === "number") coords.push(c);
    else c.forEach(walk);
  };
  walk(feature.geometry.coordinates);
  if (!coords.length) return;

  const bounds = coords.reduce(
    (b, c) => b.extend(c),
    new maplibregl.LngLatBounds(coords[0], coords[0])
  );
  map.fitBounds(bounds, {
    padding: opts.padding ?? 90,
    maxZoom: opts.maxZoom ?? 17,
    pitch: opts.pitch ?? 55,
    bearing: opts.bearing ?? map.getBearing(),
    duration: opts.duration ?? 1500,
  });
}
