/* Hover and selection.
 *
 * Highlighting runs entirely through `setFeatureState`, so the GeoJSON sources
 * are never rewritten on mouse movement. Each layer's handler calls
 * `e.preventDefault()`; the map-level click handler then checks
 * `e.defaultPrevented` to decide whether the click landed on empty ground and
 * should clear the selection. Without that, a click on a meter would both
 * select the meter and immediately deselect it. */

import { t } from "../ui/prefs.js";

const HOVER_LAYERS = [
  { layer: "meters-dot",   source: "meters",    key: "meter_id",   kind: "meter" },
  { layer: "buildings-3d", source: "buildings", key: "osm_id",     kind: "building" },
  { layer: "feeder-line",  source: "feeders",   key: "feeder_id",  kind: "feeder" },
  { layer: "hood-fill",    source: "hoods",     key: "quarter_id", kind: "quarter" },
];

export class Selection {
  /** @param {maplibregl.Map} map
   *  @param {(sel: {kind: string, id: string|number}|null) => void} onChange */
  constructor(map, onChange) {
    this.map = map;
    this.onChange = onChange;
    this.current = null;      // { kind, id, source }
    this.hovered = null;      // { source, id }
    this.popup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 10,
      className: "hover-tip",
    });
  }

  attach() {
    const map = this.map;

    for (const spec of HOVER_LAYERS) {
      map.on("mousemove", spec.layer, (e) => {
        if (!e.features?.length) return;
        const f = e.features[0];
        const id = f.properties[spec.key];
        if (id === undefined || id === null) return;

        map.getCanvas().style.cursor = "pointer";
        this.#setHover(spec.source, id);
        this.#showTip(e.lngLat, spec.kind, f.properties);
      });

      map.on("mouseleave", spec.layer, () => {
        map.getCanvas().style.cursor = "";
        this.#clearHover();
        this.popup.remove();
      });

      map.on("click", spec.layer, (e) => {
        if (!e.features?.length) return;
        // Claim the click so the map-level handler does not treat it as a
        // click on empty ground.
        e.preventDefault();
        const f = e.features[0];
        const id = f.properties[spec.key];
        if (id === undefined || id === null) return;
        this.select(spec.kind, id, spec.source);
      });
    }

    map.on("click", (e) => {
      if (e.defaultPrevented) return;
      this.clear();
    });
  }

  select(kind, id, source = null) {
    const src = source ?? {
      meter: "meters", building: "buildings", feeder: "feeders", quarter: "hoods",
    }[kind];

    this.#clearSelectedState();
    this.current = { kind, id, source: src };
    if (this.map.getSource(src)) {
      this.map.setFeatureState({ source: src, id }, { selected: true });
    }
    this.onChange(this.current);
  }

  clear() {
    if (!this.current) return;
    this.#clearSelectedState();
    this.current = null;
    this.onChange(null);
  }

  #clearSelectedState() {
    if (!this.current) return;
    const { source, id } = this.current;
    if (this.map.getSource(source)) {
      this.map.setFeatureState({ source, id }, { selected: false });
    }
  }

  #setHover(source, id) {
    if (this.hovered && this.hovered.source === source && this.hovered.id === id) return;
    this.#clearHover();
    this.hovered = { source, id };
    this.map.setFeatureState({ source, id }, { hover: true });
  }

  #clearHover() {
    if (!this.hovered) return;
    const { source, id } = this.hovered;
    if (this.map.getSource(source)) {
      this.map.setFeatureState({ source, id }, { hover: false });
    }
    this.hovered = null;
  }

  #showTip(lngLat, kind, props) {
    let html;
    if (kind === "meter") {
      html = `<strong>${esc(props.meter_id)}</strong><br>` +
             `${esc(props.quarter_name ?? "—")} · ${esc(props.feeder_id)} · ${esc(props.phase)}`;
    } else if (kind === "building") {
      const m = props.meter_id;
      html = `<strong>${esc(props.building ?? t("building").toLowerCase())}</strong><br>` +
             `${Number(props.height_m).toFixed(1)} m` +
             (m ? ` · ${t("meter").toLowerCase()} ${esc(m)}` : ` · ${t("noMeteredCustomer")}`);
    } else if (kind === "feeder") {
      html = `<strong>${esc(props.feeder_id)}</strong><br>${t("feederTip")}`;
    } else {
      html = `<strong>${esc(props.name)}</strong><br>` +
             `${props.meter_count ?? 0} ${t("meters")} · ${props.building_count ?? 0} ${t("buildingsLower")}`;
    }
    this.popup.setLngLat(lngLat).setHTML(html).addTo(this.map);
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export { esc };
