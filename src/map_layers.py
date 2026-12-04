"""Map display controls and contextual layers from the project's GIS outputs."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import folium
from branca.element import MacroElement, Template
from folium.plugins import MarkerCluster
from folium.utilities import JsCode

from src.health_distance import NativeHealthDistance

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SATELLITE_TILES = (
    "https://services.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
SATELLITE_ATTRIBUTION = (
    '<a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri</a>, '
    "Vantor, Earthstar Geographics, and the GIS User Community"
)
VEGETATION_PANE = "abha-vegetation"
SCORE_PANE = "abha-scores"
HEALTH_DISTANCE_PANE = "abha-health-distance"
SUPPORT_PANE = "abha-support"
SELECTION_PANE = "abha-selection"
SCHOOL_PANE = "abha-schools"
HEALTH_PANE = "abha-health"
SCHOOL_ZERO_COLOR = "#a6a094"
LENS_LAYERS = {
    "overall": ("schools", "health", "vegetation", "school_density", "health_distance"),
    "education": ("schools", "school_density"),
    "health": ("health", "health_distance"),
    "vegetation": ("vegetation",),
}


def add_map_panes(map_object: folium.Map) -> None:
    for name, order, interactive in (
        (HEALTH_DISTANCE_PANE, 390, False),
        (SCORE_PANE, 400, True),
        (SUPPORT_PANE, 410, False),
        (VEGETATION_PANE, 420, False),
        (SELECTION_PANE, 425, False),
        (SCHOOL_PANE, 430, True),
        (HEALTH_PANE, 440, True),
    ):
        folium.map.CustomPane(name, z_index=order, pointer_events=interactive).add_to(
            map_object
        )


@lru_cache(maxsize=2)
def _point_data(filename: str) -> list[dict]:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))["features"]


class _FacilityMarkers(MacroElement):
    _template = Template("""
        {% macro script(this, kwargs) %}
        (() => {
          const cluster = {{ this._parent.get_name() }};
          const symbol = {{ this.symbol | tojson }};
          const iconClass = {{ this.icon_class | tojson }};
          const pane = {{ this.pane | tojson }};
          const points = {{ this.points | tojson }};
          cluster.addLayers(points.map(([longitude, latitude, name]) => {
            const badge = document.createElement("span");
            badge.className = "abha-marker-badge";
            badge.setAttribute("role", "img");
            badge.setAttribute("aria-label", name);
            badge.innerHTML = symbol + '<b class="abha-point-count" aria-hidden="true">1</b>';
            const label = document.createElement("bdi");
            label.textContent = name;
            return L.marker([latitude, longitude], {
              icon: L.divIcon({html: badge, className: iconClass, iconSize: [24, 16], iconAnchor: [12, 8]}),
              pane, bubblingMouseEvents: false
            }).bindPopup(label, {maxWidth: 280});
          }));
        })();
        {% endmacro %}
    """)

    def __init__(self, filename: str, symbol: str, category: str, pane: str) -> None:
        super().__init__()
        self.points = [
            [*feature["geometry"]["coordinates"], feature["properties"]["name"]]
            for feature in _point_data(filename)
        ]
        self.symbol = symbol
        self.icon_class = f"abha-marker abha-marker-point abha-{category}"
        self.pane = pane


def _point_layer(
    map_object: folium.Map,
    filename: str,
    label: str,
    pane: str,
    category: str,
    icon: str,
) -> MarkerCluster:
    symbol = f'<i class="fa-solid {icon}" aria-hidden="true"></i>'
    cluster = MarkerCluster(
        name=label,
        show=False,
        control=False,
        cluster_pane=pane,
        max_cluster_radius=JsCode(
            "zoom => Math.max(30, 54 - 8 * Math.max(0, zoom - 11))"
        ),
        show_coverage_on_hover=False,
        animate=False,
        icon_create_function=f"""
            function(cluster) {{
                const count = cluster.getChildCount();
                const width = 18 + String(count).length * 6;
                const badge = '<span class="abha-marker-badge">' + {json.dumps(symbol)} +
                    '<b>' + count + '</b></span>';
                return L.divIcon({{
                    html: badge, className: "abha-marker abha-cluster abha-{category}",
                    iconSize: [width, 15], iconAnchor: [width / 2, 7.5]
                }});
            }}
        """,
    ).add_to(map_object)
    _FacilityMarkers(filename, symbol, category, pane).add_to(cluster)
    return cluster


@lru_cache(maxsize=1)
def _raster_bounds_and_scales() -> tuple[list[list[float]], dict]:
    return (
        json.loads((DATA_DIR / "vegetation_mask_bounds.json").read_text(encoding="utf-8")),
        json.loads((DATA_DIR / "support_surface_display.json").read_text(encoding="utf-8")),
    )


class _ImageOverlay(folium.map.Layer):
    _template = Template("""
        {% macro script(this, kwargs) %}
        var {{ this.get_name() }} = L.imageOverlay(
            {{ this.url | tojson }}, {{ this.bounds | tojson }}, {{ this.options | tojson }}
        );
        {% endmacro %}
    """)

    def __init__(self, url, bounds, *, pane, opacity=1, class_name="") -> None:
        super().__init__(show=False, control=False)
        self.url = url
        self.bounds = bounds
        self.options = {"pane": pane, "opacity": opacity, "className": class_name}


def add_map_controls(
    map_object: folium.Map, study_bounds: list[list[float]], raster_urls: dict[str, str]
) -> None:
    street = folium.TileLayer(
        tiles="OpenStreetMap", name="Street", control=False, opacity=0.72,
        class_name="abha-street-tiles",
    ).add_to(map_object)
    satellite = folium.TileLayer(
        tiles=SATELLITE_TILES, attr=SATELLITE_ATTRIBUTION, name="Satellite",
        show=False, control=False,
    ).add_to(map_object)

    overlays = {
        "schools": _point_layer(
            map_object, "schools.geojson", "School", SCHOOL_PANE, "school", "fa-graduation-cap"
        ),
        "health": _point_layer(
            map_object, "health_facilities.geojson", "Health facility", HEALTH_PANE, "health", "fa-plus"
        ),
    }
    vegetation_bounds, support = _raster_bounds_and_scales()
    school, health = support["school_density"], support["health_distance"]
    overlays.update({
        "vegetation": _ImageOverlay(
            raster_urls["vegetation"], vegetation_bounds, pane=VEGETATION_PANE,
            class_name="abha-vegetation-image",
        ).add_to(map_object),
        "school_density": _ImageOverlay(
            raster_urls["school_density"], school["bounds"], opacity=0.39, pane=SUPPORT_PANE,
            class_name="abha-surface-school_density",
        ).add_to(map_object),
        "health_distance": NativeHealthDistance(
            raster_urls["health_distance"], health, HEALTH_DISTANCE_PANE,
        ).add_to(map_object),
    })
    support_scales = {
        "school_density": {
            "stops": school["stops"], "labels": ["Above 0", "15 schools/km²"], "zero": SCHOOL_ZERO_COLOR,
        },
        "health_distance": {
            "stops": health["stops"], "labels": health["labels"],
            "clip_km": [value / 1000 for value in health["stretch"]["clip_limits_meters"]],
        },
    }
    _MapDisplayControl(
        street, satellite, overlays, support_scales, study_bounds,
    ).add_to(map_object)


class _MapDisplayControl(MacroElement):
    _template = Template("""
        {% macro header(this, kwargs) %}
        <style>
          .abha-school { --poi-color: #285f80; --poi-border: #6c92a6; --poi-tint: #e8f0f3; }
          .abha-health { --poi-color: #963f49; --poi-border: #af7880; --poi-tint: #f4e6e6; }
          .abha-marker { display: grid; place-items: center; background: none; border: 0; }
          .leaflet-marker-icon.abha-cluster { pointer-events: none; }
          .abha-cluster .abha-marker-badge { pointer-events: auto; }
          .abha-marker-badge {
            display: flex; align-items: center; justify-content: center; gap: 2px;
            box-sizing: border-box; width: 100%; height: 100%; padding: 0 2px;
            color: var(--poi-color); background: rgba(255, 253, 248, .92);
            border: 1px solid var(--poi-border); border-radius: 6px;
            box-shadow: 0 1px 2px rgba(26, 24, 20, .13);
            font: 600 10px/1 Inter, Arial, sans-serif;
          }
          .abha-marker-badge i { font-size: 8px; }
          .abha-marker-badge b { font-weight: inherit; font-variant-numeric: tabular-nums; }
          .abha-detailed-markers .abha-marker-point .abha-marker-badge {
            width: 16px; height: 16px; padding: 0;
            border-radius: 50%; background: var(--poi-tint);
          }
          .abha-detailed-markers .abha-marker-point i { font-size: 9px; }
          .abha-detailed-markers .abha-point-count { display: none; }

          .abha-map-tools {
            --control-surface: #fffdf7;
            --control-ink: #29251f;
            --control-muted: #716558;
            --control-border: #d9cebf;
            --control-accent: #785e42;
            --control-shadow: 0 1px 2px rgba(53, 38, 24, .10), 0 3px 9px rgba(53, 38, 24, .08);
            align-items: start;
            display: flex;
            gap: 6px;
            color: var(--control-ink);
            font: 12px/1.25 "Thmanyah Sans", Inter, Arial, sans-serif;
          }
          .abha-map-tools svg { width: 14px; height: 14px; flex: none; }
          .abha-map-tools details { position: relative; }
          .abha-map-tools summary, .abha-analysis-opacity, .abha-map-flyout {
            background: var(--control-surface);
            border: 1px solid var(--control-border);
            border-radius: 4px;
            box-shadow: var(--control-shadow);
          }
          .abha-map-tools summary, .abha-analysis-opacity {
            align-items: center; display: grid; gap: 6px; min-height: 39px;
            padding: 4px 7px; margin: 0; white-space: nowrap;
          }
          .abha-map-tools summary {
            grid-template-columns: 14px 1fr 10px;
            cursor: pointer; list-style: none;
            transition: background-color 140ms ease, border-color 140ms ease;
          }
          .abha-map-tools summary::-webkit-details-marker { display: none; }
          .abha-map-tools summary > svg:first-child, .abha-analysis-opacity > svg {
            color: var(--control-accent);
          }
          .abha-map-tools summary:hover, .abha-map-tools details[open] > summary {
            background: #fbf6ec; border-color: #bca98f;
          }
          .abha-map-tools .abha-control-chevron {
            width: 10px; height: 10px; color: var(--control-muted);
            transition: transform 150ms ease;
          }
          .abha-map-tools details[open] .abha-control-chevron { transform: rotate(180deg); }
          .abha-control-copy { display: grid; gap: 1px; min-width: 0; }
          .abha-control-label {
            color: var(--control-muted);
            font-size: 9px; font-weight: 600; letter-spacing: .055em; text-transform: uppercase;
          }
          .abha-control-value { color: var(--control-ink); font-size: 11px; font-weight: 700; }
          .abha-basemap-control { min-width: 109px; }
          .abha-layer-control { min-width: 106px; }
          .abha-map-flyout {
            position: absolute; z-index: 4; top: calc(100% + 4px); right: 0;
            margin: 0; padding: 6px; opacity: 0; transform: translateY(-4px);
            pointer-events: none;
            transition: opacity 145ms ease, transform 145ms ease;
          }
          .abha-map-tools details[open] > .abha-map-flyout {
            opacity: 1; transform: translateY(0); pointer-events: auto;
          }
          .abha-map-tools details::details-content {
            content-visibility: hidden;
            transition: content-visibility 145ms allow-discrete;
          }
          .abha-map-tools details[open]::details-content { content-visibility: visible; }
          .abha-basemap-flyout { width: 236px; }
          .abha-basemap-options { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }
          .abha-basemap-option, .abha-layer-option { margin: 0; position: relative; cursor: pointer; }
          .abha-basemap-option input, .abha-layer-option input {
            position: absolute; opacity: 0; width: 1px; height: 1px;
          }
          .abha-preview-card {
            display: grid; gap: 4px; padding: 3px; border-radius: 3px;
            border: 1px solid transparent; font-size: 11px; font-weight: 600; text-align: center;
          }
          .abha-preview-card:hover, .abha-layer-row:hover { background: #f6f0e6; }
          .abha-basemap-option input:checked + .abha-preview-card {
            border-color: #a88d6d; background: #f8f1e6; font-weight: 700;
          }
          .abha-preview-thumb {
            display: grid; place-items: center; overflow: hidden; position: relative;
            height: 42px; border-radius: 2px; background: #ebe5da; color: var(--control-muted);
          }
          .abha-preview-thumb img { display: block; width: 100%; height: 100%; object-fit: cover; }
          .abha-preview-thumb .abha-basemap-check {
            display: none; position: absolute; right: 3px; top: 3px; padding: 2px;
            width: 13px; height: 13px; color: #fffdf7; background: #765b3e; border-radius: 50%;
          }
          .abha-basemap-option input:checked + .abha-preview-card .abha-basemap-check { display: block; }
          .abha-base-credits { margin: 5px 0 0; color: var(--control-muted); font-size: 9px; }
          .abha-base-credits a { color: inherit; text-decoration: underline; }

          .abha-layer-flyout { width: 169px; padding: 3px; }
          .abha-layer-flyout:has(.abha-support-group) { width: 224px; }
          .abha-layer-option { display: block; color: var(--layer-color); }
          .abha-layer-option[hidden], .abha-support-group[hidden] { display: none; }
          .abha-layer-row {
            display: grid; grid-template-columns: 15px 1fr 24px; align-items: center;
            gap: 6px; min-height: 33px; padding: 3px 5px; border-radius: 3px;
            transition: background-color 140ms ease;
          }
          .abha-layer-option + .abha-layer-option { border-top: 1px solid #eee7dc; }
          .abha-layer-name { color: var(--control-ink); font-size: 11px; }
          .abha-layer-option input:checked + .abha-layer-row .abha-layer-name { font-weight: 700; }
          .abha-layer-toggle {
            display: grid; place-items: center;
            width: 23px; height: 17px; border: 1px solid #e2d9cc; border-radius: 3px;
          }
          .abha-layer-toggle svg { width: 12px; height: 12px; }
          .abha-layer-option input:checked + .abha-layer-row .abha-layer-toggle {
            border-color: color-mix(in srgb, var(--layer-color) 27%, #fffdf7);
            background: color-mix(in srgb, var(--layer-color) 9%, #fffdf7);
          }
          .abha-layer-option input:checked + .abha-layer-row .abha-hidden-eye,
          .abha-layer-option input:not(:checked) + .abha-layer-row .abha-visible-eye { display: none; }
          .abha-hidden-eye { color: #8c8172; }
          .abha-support-group { margin-top: 3px; border-top: 1px solid #ded4c5; }
          .abha-support-heading {
            padding: 6px 5px 2px; color: var(--control-muted);
            font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em;
          }
          .abha-layer-scale { display: grid; gap: 3px; margin: 0 8px 7px 26px; }
          .abha-layer-option input:not(:checked) ~ .abha-layer-scale { display: none; }
          .abha-scale-ramp { height: 4px; border-radius: 1px; }
          .abha-scale-labels {
            display: flex; justify-content: space-between; gap: 6px;
            color: var(--control-muted); font-size: 9px;
          }
          .abha-density-key {
            display: flex; align-items: center; justify-content: space-between;
            gap: 5px; color: var(--control-muted); font-size: 9px;
          }
          .abha-density-key span { display: inline-flex; align-items: center; gap: 4px; }
          .abha-density-key i { width: 10px; height: 8px; border: 1px solid #cfc7ba; }
          .abha-density-key .abha-no-data { border-style: dashed; background: transparent; }
          .abha-distance-mode .leaflet-abha-scores-pane path {
            fill-opacity: 0; pointer-events: all;
          }
          .abha-distance-mode .leaflet-abha-scores-pane path:not(:focus-visible) {
            stroke: #48463d; stroke-width: .65px; stroke-opacity: .48;
          }
          .abha-distance-mode .abha-analysis-opacity input:disabled { opacity: .48; cursor: default; }
          .abha-distance-legend.map-legend { width: min(220px, calc(100% - 28px)); }
          .abha-distance-legend .abha-layer-scale { margin: 0; gap: 5px; }
          .abha-distance-legend .abha-scale-ramp { height: 9px; }
          .abha-distance-legend .abha-scale-labels { font-size: 10px; }
          .abha-distance-directions { margin-bottom: 5px; }
          .abha-legend-context { margin: 8px 0 0; color: #59544b; font-size: 9px; line-height: 1.35; }

          .abha-analysis-opacity { grid-template-columns: 14px minmax(0, 1fr); }
          .abha-opacity-body { display: grid; grid-template-columns: 73px 28px; align-items: center; gap: 0 6px; }
          .abha-opacity-body .abha-control-label { grid-column: 1 / -1; }
          .abha-analysis-opacity input {
            appearance: none; width: 73px; height: 15px; margin: 0;
            background: transparent; cursor: pointer;
          }
          .abha-analysis-opacity input::-webkit-slider-runnable-track {
            height: 2px; background: #c7b9a5; border-radius: 2px;
          }
          .abha-analysis-opacity input::-webkit-slider-thumb {
            appearance: none; width: 9px; height: 9px; margin-top: -3.5px;
            border: 1px solid #fffdf7; border-radius: 50%;
            box-shadow: 0 0 0 1px var(--control-accent); background: var(--control-accent);
          }
          .abha-analysis-opacity input::-moz-range-track {
            height: 2px; background: #c7b9a5; border-radius: 2px;
          }
          .abha-analysis-opacity input::-moz-range-thumb {
            width: 8px; height: 8px; border: 1px solid #fffdf7; border-radius: 50%;
            box-shadow: 0 0 0 1px var(--control-accent); background: var(--control-accent);
          }
          .abha-analysis-opacity output {
            color: var(--control-ink); font-size: 11px; font-weight: 700;
            text-align: right; font-variant-numeric: tabular-nums;
          }
          .abha-map-tools summary:focus-visible,
          .abha-basemap-option input:focus-visible + .abha-preview-card,
          .abha-layer-option input:focus-visible + .abha-layer-row,
          .abha-analysis-opacity input:focus-visible {
            outline: 2px solid var(--control-accent); outline-offset: 1px;
          }
          @media (max-width: 540px) {
            .abha-map-tools { display: grid; grid-template-columns: auto auto; justify-items: end; gap: 5px; }
            .abha-analysis-opacity { grid-column: 1 / -1; }
          }
          @media (max-width: 420px) {
            .abha-map-tools summary, .abha-analysis-opacity { gap: 5px; padding: 3px 6px; }
            .abha-basemap-flyout { left: 0; right: auto; width: 207px; }
          }
          @media (prefers-reduced-motion: reduce) {
            .abha-map-tools * { transition: none; }
            .abha-map-tools details::details-content { transition: none; }
          }
        </style>
        {% endmacro %}
        {% macro script(this, kwargs) %}
        (() => {
          const map = {{ this._parent.get_name() }};
          const updateMarkerDetail = () => {
            map.getContainer().classList.toggle("abha-detailed-markers", map.getZoom() >= 13);
          };
          map.on("zoomend", updateMarkerDetail);
          updateMarkerDetail();
          const placeClusters = AbhaMap.spreadClusters(map);

          const polygonPane = map.getPane({{ this.score_pane | tojson }});
          const baseMaps = {
            street: {{ this.street.get_name() }},
            satellite: {{ this.satellite.get_name() }}
          };
          const overlays = {
            {% for key, layer in this.overlays.items() %}
            {{ key | tojson }}: {{ layer.get_name() }},
            {% endfor %}
          };
          const supportScales = {{ this.support_scales | tojson }};
          const lensLayers = {{ this.lens_layers | tojson }};
          let available = new Set(lensLayers.overall);
          const layerSettings = {
            schools: {name: "Schools", icon: "school", color: "#356f98"},
            health: {name: "Health facilities", icon: "medical", color: "#a85240"},
            vegetation: {name: "NDVI vegetation", icon: "leaf", color: "#4f7648"},
            school_density: {name: "School density", icon: "surface", color: "#376e96"},
            health_distance: {name: "Health distance accumulation", icon: "surface", color: "#a85240"}
          };
          // Display preferences and the camera survive a refresh in the same tab.
          const storageKey = "abha-urban-suitability-map-display";
          let saved = {};
          try {
            saved = JSON.parse(sessionStorage.getItem(storageKey)) || {};
          } catch {
            // The controls remain usable if browser storage is unavailable.
          }
          const previousOpacity = saved.analysisOpacity ?? saved.layers?.scores?.opacity;
          const preferences = {
            basemap: ["street", "satellite", "none"].includes(saved.basemap) ? saved.basemap : "street",
            analysisOpacity: Number.isInteger(previousOpacity) && previousOpacity >= 0 && previousOpacity <= 100
              ? previousOpacity : 100,
            layers: {},
            view: saved.view
          };
          for (const key of Object.keys(layerSettings)) {
            const previous = saved.layers?.[key];
            preferences.layers[key] = typeof previous === "boolean" ? previous : previous?.visible === true;
          }
          const scoreLegend = document.querySelector(".map-legend");
          const distanceLegend = supportScales.health_distance
            ? createDistanceLegend(supportScales.health_distance)
            : null;
          let refreshOpacity, refreshLayerList;

          function updateAnalysisView() {
            const distanceMode = available.has("health_distance") && preferences.layers.health_distance;
            map.getContainer().classList.toggle("abha-distance-mode", distanceMode);
            polygonPane.style.opacity = distanceMode ? 1 : preferences.analysisOpacity / 100;
            if (scoreLegend) scoreLegend.hidden = distanceMode;
            if (distanceLegend) distanceLegend.hidden = !distanceMode;
            refreshOpacity?.(distanceMode);
          }

          function appendScale(legend, scale) {
            const ramp = L.DomUtil.create("span", "abha-scale-ramp", legend);
            const stops = scale.stops.map(([position, shade]) => shade + " " + position + "%");
            ramp.style.background = "linear-gradient(to right, " + stops.join(", ") + ")";
            const labels = L.DomUtil.create("span", "abha-scale-labels", legend);
            for (const value of scale.labels) {
              L.DomUtil.create("span", "", labels).textContent = value;
            }
            if (scale.zero) {
              const key = L.DomUtil.create("span", "abha-density-key", legend);
              const zero = L.DomUtil.create("span", "", key);
              L.DomUtil.create("i", "", zero).style.background = scale.zero;
              zero.append("Zero density");
              const missing = L.DomUtil.create("span", "", key);
              L.DomUtil.create("i", "abha-no-data", missing);
              missing.append("NoData · transparent");
            }
          }

          function createDistanceLegend(scale) {
            const legend = L.DomUtil.create("div", "map-legend abha-distance-legend", scoreLegend?.parentElement ?? document.body);
            legend.hidden = true;
            legend.setAttribute("aria-label", "Health distance accumulation in kilometers");
            legend.setAttribute("role", "group");
            L.DomUtil.create("div", "map-legend-title", legend).textContent = "Health distance accumulation";
            const directions = L.DomUtil.create("div", "abha-scale-labels abha-distance-directions", legend);
            L.DomUtil.create("span", "", directions).textContent = "Closer to facilities";
            L.DomUtil.create("span", "", directions).textContent = "Farther from facilities";
            appendScale(L.DomUtil.create("div", "abha-layer-scale", legend), scale);
            const [lower, upper] = scale.clip_km.map(value => value.toFixed(3));
            L.DomUtil.create("p", "abha-legend-context", legend).textContent =
              "0.5% clipped at each end. ≤" + lower + " km and ≥" + upper + " km use the endpoint colors.";
            return legend;
          }

          function remember() {
            try {
              sessionStorage.setItem(storageKey, JSON.stringify(preferences));
            } catch {
              // Browser storage is optional for the current map.
            }
          }

          function setVisible(layer, visible) {
            if (visible && !map.hasLayer(layer)) layer.addTo(map);
            if (!visible && map.hasLayer(layer)) layer.remove();
          }

          function updateBasemap() {
            for (const [key, layer] of Object.entries(baseMaps)) setVisible(layer, key === preferences.basemap);
          }

          function icon(name, className = "") {
            const outlines = {
              map: '<path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16"/>',
              layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>',
              chevron: '<path d="m6 9 6 6 6-6"/>',
              school: '<path d="m2 9 10-5 10 5-10 5-10-5Zm4 2v6a11 11 0 0 0 12 0v-6m4-2v6"/>',
              medical: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8m-4-4h8"/>',
              leaf: '<path d="M20 4c0 12-4 16-10 16a6 6 0 0 1-6-6c0-6 4-10 16-10ZM4 20l9-9"/>',
              surface: '<path d="M3 7c5 0 5-3 9-3s4 3 9 3M3 12c5 0 5-3 9-3s4 3 9 3M3 17c5 0 5-3 9-3s4 3 9 3"/>',
              opacity: '<path d="M12 3c2.8 3.9 6 7.2 6 11a6 6 0 0 1-12 0c0-3.8 3.2-7.1 6-11Z"/><path d="M9 15a3 3 0 0 0 3 2"/>',
              eye: '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="2.5"/>',
              eyeOff: '<path d="m3 3 18 18M10 6a13 13 0 0 1 2 0c6.5 0 10 6 10 6a16 16 0 0 1-3 3M6.5 7.5A17 17 0 0 0 2 12s3.5 6 10 6a11 11 0 0 0 4.5-1"/>',
              check: '<path d="m5 12 4 4L19 6"/>'
            };
            return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" ' +
              'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" class="' +
              className + '">' + outlines[name] + '</svg>';
          }

          function basemapControl(parent) {
            const details = L.DomUtil.create("details", "abha-basemap-control", parent);
            const summary = L.DomUtil.create("summary", "", details);
            summary.innerHTML = icon("map") +
              '<span class="abha-control-copy"><span class="abha-control-label">Basemap</span>' +
              '<span class="abha-control-value abha-current-basemap"></span></span>' +
              icon("chevron", "abha-control-chevron");
            const current = summary.querySelector(".abha-current-basemap");
            const flyout = L.DomUtil.create("div", "abha-map-flyout abha-basemap-flyout", details);
            const choices = L.DomUtil.create("div", "abha-basemap-options", flyout);
            choices.setAttribute("role", "radiogroup");
            choices.setAttribute("aria-label", "Basemap");
            const previews = [
              {key: "street", name: "Street", url: {{ this.street_preview | tojson }}},
              {key: "satellite", name: "Satellite", url: {{ this.satellite_preview | tojson }}},
              {key: "none", name: "None"}
            ];
            for (const {key, name, url} of previews) {
              const label = L.DomUtil.create("label", "abha-basemap-option", choices);
              const option = L.DomUtil.create("input", "", label);
              option.type = "radio";
              option.name = "abha-basemap";
              option.checked = preferences.basemap === key;
              if (option.checked) current.textContent = name;
              const card = L.DomUtil.create("span", "abha-preview-card", label);
              const preview = L.DomUtil.create("span", "abha-preview-thumb", card);
              if (url) {
                const image = L.DomUtil.create("img", "", preview);
                image.alt = "";
                image.loading = "lazy";
                image.src = url;
              } else preview.innerHTML = icon("map");
              preview.insertAdjacentHTML("beforeend", icon("check", "abha-basemap-check"));
              L.DomUtil.create("span", "", card).textContent = name;
              option.addEventListener("change", () => {
                if (!option.checked) return;
                preferences.basemap = key;
                current.textContent = name;
                updateBasemap();
                remember();
              });
            }
            const credits = L.DomUtil.create("p", "abha-base-credits", flyout);
            credits.innerHTML = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
              {{ this.satellite_attribution | tojson }};
            return details;
          }

          function layerControl(parent) {
            const details = L.DomUtil.create("details", "abha-layer-control", parent);
            const summary = L.DomUtil.create("summary", "", details);
            summary.innerHTML = icon("layers") +
              '<span class="abha-control-copy"><span class="abha-control-label">Map layers</span>' +
              '<span class="abha-control-value abha-active-layer-count"></span></span>' +
              icon("chevron", "abha-control-chevron");
            const count = summary.querySelector(".abha-active-layer-count");
            const flyout = L.DomUtil.create("div", "abha-map-flyout abha-layer-flyout", details);
            flyout.setAttribute("role", "group");
            flyout.setAttribute("aria-label", "Map layers");
            const labels = new Map();
            function updateCount() {
              const active = [...available].filter(key => preferences.layers[key]).length;
              count.textContent = active === 0 ? "None visible" : active + " visible";
            }
            let supportGroup;
            for (const [key, layer] of Object.entries(overlays)) {
              const {name, icon: symbol, color} = layerSettings[key];
              const scale = supportScales[key];
              if (scale && !supportGroup) {
                supportGroup = L.DomUtil.create("div", "abha-support-group", flyout);
                L.DomUtil.create("div", "abha-support-heading", supportGroup).textContent = "Analysis surfaces";
              }
              const label = L.DomUtil.create("label", "abha-layer-option", scale ? supportGroup : flyout);
              labels.set(key, label);
              label.style.setProperty("--layer-color", color);
              const toggle = L.DomUtil.create("input", "", label);
              toggle.type = "checkbox";
              toggle.checked = preferences.layers[key];
              const row = L.DomUtil.create("span", "abha-layer-row", label);
              row.innerHTML = icon(symbol) + '<span class="abha-layer-name">' + name + '</span>' +
                '<span class="abha-layer-toggle">' + icon("eye", "abha-visible-eye") +
                icon("eyeOff", "abha-hidden-eye") + '</span>';
              if (scale && key !== "health_distance") {
                toggle.setAttribute("aria-label", name);
                const legend = L.DomUtil.create("span", "abha-layer-scale", label);
                legend.id = "abha-scale-" + key;
                toggle.setAttribute("aria-describedby", legend.id);
                appendScale(legend, scale);
              }
              toggle.addEventListener("change", () => {
                preferences.layers[key] = toggle.checked;
                setVisible(layer, toggle.checked);
                if (key === "health_distance") updateAnalysisView();
                placeClusters();
                updateCount();
                remember();
              });
            }
            refreshLayerList = () => {
              for (const [key, layer] of Object.entries(overlays)) {
                labels.get(key).hidden = !available.has(key);
                setVisible(layer, available.has(key) && preferences.layers[key]);
              }
              supportGroup.hidden = ![...available].some(key => supportScales[key]);
              updateCount();
              placeClusters();
            };
            return details;
          }

          function opacityControl(parent) {
            const row = L.DomUtil.create("label", "abha-analysis-opacity", parent);
            row.innerHTML = icon("opacity");
            const body = L.DomUtil.create("span", "abha-opacity-body", row);
            L.DomUtil.create("span", "abha-control-label", body).textContent = "Analysis opacity";
            const input = L.DomUtil.create("input", "", body);
            input.type = "range";
            input.min = "0";
            input.max = "100";
            input.value = preferences.analysisOpacity;
            input.setAttribute("aria-label", "Analysis opacity");
            const output = L.DomUtil.create("output", "", body);
            refreshOpacity = (distanceMode) => {
              output.textContent = preferences.analysisOpacity + "%";
              input.disabled = distanceMode;
              row.title = distanceMode ? "This setting is saved for the score map." : "";
            };
            input.addEventListener("input", () => {
              preferences.analysisOpacity = Number(input.value);
              updateAnalysisView();
              remember();
            });
            updateAnalysisView();
          }

          const control = L.control({position: "topright"});
          control.onAdd = () => {
            const panel = L.DomUtil.create("div", "abha-map-tools");
            L.DomEvent.disableClickPropagation(panel);
            L.DomEvent.disableScrollPropagation(panel);
            L.DomEvent.on(panel, "keydown", L.DomEvent.stopPropagation);
            const basemapPanel = basemapControl(panel);
            const layersPanel = layerControl(panel);
            opacityControl(panel);
            basemapPanel.addEventListener("toggle", () => {
              if (basemapPanel.open) layersPanel.open = false;
            });
            layersPanel.addEventListener("toggle", () => {
              if (layersPanel.open) basemapPanel.open = false;
            });
            map.on("click dragstart", () => {
              basemapPanel.open = false;
              layersPanel.open = false;
            });
            return panel;
          };
          control.addTo(map);
          map.on("abha:lens", event => {
            available = new Set(lensLayers[event.lens] ?? lensLayers.overall);
            refreshLayerList();
            updateAnalysisView();
          });
          const {lat, lng, zoom} = preferences.view ?? {};
          if (Number.isFinite(lat) && Math.abs(lat) <= 85 &&
              Number.isFinite(lng) && Math.abs(lng) <= 180 &&
              Number.isInteger(zoom) && zoom >= 0 && zoom <= 22) {
            map.setView([lat, lng], zoom);
          } else {
            map.fitBounds({{ this.study_bounds | tojson }}, {padding: [14, 14]});
          }
          map.on("moveend", () => {
            const center = map.getCenter().wrap();
            preferences.view = {lat: center.lat, lng: center.lng, zoom: map.getZoom()};
            remember();
          });
          updateBasemap();
          // The restored lens activates its own layers after the first Streamlit view arrives.
          updateAnalysisView();
        })();
        {% endmacro %}
    """)

    def __init__(
        self,
        street: folium.TileLayer,
        satellite: folium.TileLayer,
        overlays: dict[str, folium.map.Layer],
        support_scales: dict[str, dict],
        study_bounds: list[list[float]],
    ) -> None:
        super().__init__()
        self._name = "AbhaMapDisplay"
        self.street = street
        self.satellite = satellite
        self.overlays = overlays
        self.support_scales = support_scales
        self.study_bounds = study_bounds
        self.lens_layers = LENS_LAYERS
        self.score_pane = SCORE_PANE
        # Both thumbnails use the same tile centered on Abha.
        self.street_preview = "https://tile.openstreetmap.org/13/5063/3674.png"
        self.satellite_preview = SATELLITE_TILES.format(z=13, x=5063, y=3674)
        self.satellite_attribution = SATELLITE_ATTRIBUTION
