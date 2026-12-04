"""Folium choropleth construction and dependable polygon-click handling."""

from __future__ import annotations

import html
import base64
import re
from collections.abc import Callable
from functools import lru_cache
from inspect import signature
from pathlib import Path
from typing import Any, Iterable

import folium
import streamlit as st
from branca.element import MacroElement, Template
from streamlit.components.v1 import declare_component
from streamlit.runtime import exists, get_instance

from src.components import format_score
from src.data import load_data
from src.map_layers import SCORE_PANE, SELECTION_PANE, add_map_controls, add_map_panes
from src.scoring import CLASS_INTERVALS, CLASS_LABELS, CRITERIA, classify_score, score_color


SELECTION_COLOR = "#3d3429"
SELECTION_HALO = "#fffdf7"
MAP_KEY = "abha_suitability_map"
FRONTEND = Path(__file__).with_name("map_frontend")
DATA_DIR = FRONTEND.parent.parent / "data"
RASTER_FILES = {
    "vegetation": DATA_DIR / "vegetation_mask.png",
    # Display-only export on the original web grid, with nearest-neighbor source
    # cells and separate transparency for the ArcGIS NoData mask.
    "school_density": FRONTEND / "school_density_display.png",
    "health_distance": DATA_DIR / "health_distance_surface.png",
}
_map_component = declare_component("abha_map", path=str(FRONTEND))
_COMPONENT_CALLBACK = "on_change" in signature(_map_component).parameters


def _positions(value: Any) -> Iterable[list[float]]:
    if (
        isinstance(value, list)
        and len(value) >= 2
        and all(isinstance(item, (int, float)) for item in value[:2])
    ):
        yield value
        return
    if isinstance(value, list):
        for item in value:
            yield from _positions(item)


def _bounds(geojson: dict[str, Any]) -> list[list[float]]:
    longitudes: list[float] = []
    latitudes: list[float] = []
    for feature in geojson["features"]:
        for longitude, latitude, *_ in _positions(feature["geometry"]["coordinates"]):
            longitudes.append(longitude)
            latitudes.append(latitude)
    return [
        [min(latitudes), min(longitudes)],
        [max(latitudes), max(longitudes)],
    ]


def _map_features(geojson: dict[str, Any]) -> dict[str, Any]:
    features = []
    for source in geojson["features"]:
        features.append(
            {
                "type": "Feature",
                "geometry": source["geometry"],
                "properties": {
                    field: str(source["properties"][field])
                    for field in ("Zone_CODE", "DISTRICTNAME_AR", "DISTRICTNAME_EN")
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _legend_html(lens: str) -> str:
    config = CRITERIA[lens]
    items = "".join(
        (
            '<div class="map-legend-row">'
            f'<span style="background:{color}"></span>'
            f"<b>{label}</b><em>{interval}</em>"
            "</div>"
        )
        for color, label, interval in zip(
            config["palette"], CLASS_LABELS, CLASS_INTERVALS
        )
    )
    return (
        f'<div class="map-legend-title">{config["label"]} score</div>{items}'
        + (
            '<p class="abha-legend-context">Standardized 0–100. Higher scores indicate closer proximity.</p>'
            if lens == "health" else ""
        )
    )


def build_map(
    geojson: dict[str, Any],
    font_css: str = "",
    raster_urls: dict[str, str] | None = None,
) -> folium.Map:
    """Build a single Leaflet map shared by all analytical lenses."""
    map_bounds = _bounds(geojson)
    center = [
        (map_bounds[0][0] + map_bounds[1][0]) / 2,
        (map_bounds[0][1] + map_bounds[1][1]) / 2,
    ]
    map_object = folium.Map(
        location=center,
        tiles=None,
        zoom_start=11,
        control_scale=True,
        zoom_control=True,
        scroll_wheel_zoom=False,
        min_zoom=9,
        max_zoom=17,
    )
    # Folium's max_zoom configures its default tiles. MarkerCluster also needs
    # a Leaflet map limit when the user has turned every basemap off.
    map_object.options["maxZoom"] = 17
    add_map_panes(map_object)

    map_css = f"""
    {font_css}
    .leaflet-container {{ background: #e8e3da; font-family: Inter, Arial, sans-serif; }}
    .abha-street-tiles {{ filter: grayscale(82%) sepia(8%) saturate(68%); }}
    .leaflet-tooltip {{
        background: #fffdf7; border: 1px solid #cfc7ba; border-radius: 2px;
        box-shadow: 0 5px 18px rgba(35, 31, 26, .13); color: #1b1b18;
        font-size: 12px; padding: 9px 11px;
    }}
    .leaflet-tooltip table {{ margin: 0; }}
    .leaflet-tooltip tr:first-child td {{
        font-family: 'Thmanyah Sans', Arial, sans-serif; font-size: 16px;
        direction: rtl; text-align: right;
    }}
    .leaflet-abha-scores-pane path:focus {{ outline: none; }}
    .leaflet-abha-scores-pane path:focus-visible {{
        stroke: {SELECTION_COLOR}; stroke-width: 3px; stroke-opacity: 1;
        filter: drop-shadow(0 0 1px #fffdf7);
    }}
    .leaflet-container.abha-cooperative-touch.leaflet-touch-zoom,
    .leaflet-container.abha-cooperative-touch {{ touch-action: pan-y; }}
    .leaflet-container:focus-visible {{ outline: 2px solid #765b3e; outline-offset: -2px; }}
    .leaflet-control-attribution {{ font-size: 9px; background: rgba(255,253,247,.86)!important; }}
    .map-legend {{
        position: absolute; z-index: 9999; right: 14px; bottom: 28px;
        width: 182px; padding: 12px 13px; background: rgba(255,253,247,.96);
        border: 1px solid #cfc7ba; color: #1b1b18; font-family: Inter, Arial, sans-serif;
    }}
    .map-legend-title {{
        margin-bottom: 8px; padding-bottom: 7px; border-bottom: 1px solid #ddd5c9;
        font-size: 11px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
    }}
    .map-legend-row {{ display: grid; grid-template-columns: 15px 1fr auto; gap: 7px; align-items: center; margin: 5px 0; }}
    .map-legend-row span {{ width: 15px; height: 10px; border: 1px solid rgba(0,0,0,.08); }}
    .map-legend-row b {{ font-size: 10px; font-weight: 600; }}
    .map-legend-row em {{ font-size: 9px; color: #67635c; font-style: normal; }}
    """
    map_object.get_root().header.add_child(folium.Element(f"<style>{map_css}</style>"))
    client_script = (FRONTEND / "map_client.js").read_text(encoding="utf-8")
    map_object.get_root().header.add_child(folium.Element(f"<script>{client_script}</script>"))

    scores = folium.GeoJson(
        _map_features(geojson),
        pane=SCORE_PANE,
    ).add_to(map_object)

    add_map_controls(
        map_object, map_bounds,
        raster_urls or {key: f"/media/{path.name}" for key, path in RASTER_FILES.items()},
    )
    bindings = MacroElement()
    bindings._name = "AbhaMapBindings"
    bindings._template = Template("""
        {% macro script(this, kwargs) %}
        AbhaMap.connect(
          {{ this._parent.get_name() }}, {{ this.scores.get_name() }},
          {{ this.selection_pane | tojson }}, {{ this.selection_colors | tojson }}
        );
        {% endmacro %}
    """)
    bindings.scores = scores
    bindings.selection_pane = SELECTION_PANE
    bindings.selection_colors = [SELECTION_HALO, SELECTION_COLOR]
    bindings.add_to(map_object)
    map_object.get_root().html.add_child(
        folium.Element(f'<div class="map-legend">{_legend_html("overall")}</div>')
    )
    return map_object


def map_presentation(
    records: list[dict[str, Any]], lens: str, selected_zone: str | None
) -> dict[str, Any]:
    score_field = CRITERIA[lens]["score_field"]
    readings = {}
    for record in records:
        score = float(record[score_field])
        category, _ = classify_score(score)
        readings[str(record["Zone_CODE"])] = [score_color(score, lens), f"{format_score(score)} · {category}"]
    return {
        "lens": lens,
        "selected_zone": selected_zone,
        "score_label": f"{CRITERIA[lens]['label']} score",
        "legend": _legend_html(lens),
        "readings": readings,
    }


@lru_cache(maxsize=6)
def _asset_bytes(path: Path, _modified_ns: int) -> bytes:
    return path.read_bytes()


def _offline_map_assets(document: str) -> str:
    """Inline the pinned Leaflet dependencies so a blocked CDN cannot blank the map."""
    vendor = FRONTEND / "vendor"
    scripts = {"leaflet.js", "jquery-3.7.1.min.js", "bootstrap.bundle.min.js",
               "leaflet.markercluster.js"}
    styles = {"leaflet.css", "bootstrap.min.css", "MarkerCluster.css", "MarkerCluster.Default.css"}
    def replace_tag(match: re.Match) -> str:
        name = match.group(1).rsplit("/", 1)[-1]
        if name in scripts:
            path = vendor / ("jquery.min.js" if name.startswith("jquery-") else name)
            return "<script>" + path.read_text(encoding="utf-8").replace("</script", "<\\/script") + "</script>"
        if name in styles:
            css = (vendor / name).read_text(encoding="utf-8")
            if name == "leaflet.css":
                for image in (vendor / "images").glob("*.png"):
                    encoded = base64.b64encode(image.read_bytes()).decode("ascii")
                    css = css.replace("images/" + image.name, "data:image/png;base64," + encoded)
            return "<style>" + css + "</style>"
        if name == "all.min.css":
            font = base64.b64encode((vendor / "fa-solid-900.woff2").read_bytes()).decode("ascii")
            return ("<style>@font-face{font-family:AbhaIcons;src:url(data:font/woff2;base64,"
                    + font + ") format('woff2');font-weight:900}.fa-solid{font-family:AbhaIcons;"
                    "font-style:normal;font-weight:900}.fa-graduation-cap:before{content:'\\f19d'}"
                    ".fa-plus:before{content:'\\2b'}</style>")
        # Glyphicons and AwesomeMarkers are not used: facilities supply custom DivIcons.
        return ""
    return re.sub(r'<(?:script|link)\b[^>]+(?:src|href)="(https?://[^"]+)"[^>]*>(?:</script>)?',
                  replace_tag, document)


@st.cache_resource(show_spinner=False)
def _map_document(font_css: str, raster_urls: dict[str, str]) -> bytes:
    geojson, _ = load_data()
    document = build_map(geojson, font_css, raster_urls).get_root().render()
    return _offline_map_assets(document).encode("utf-8")


def render_map(
    font_css: str,
    records: list[dict[str, Any]],
    lens: str,
    selected_zone: str | None,
    *,
    on_selection: Callable[[], None],
) -> None:
    if not exists():
        return
    assets = get_instance().media_file_mgr
    base = str(st.get_option("server.baseUrlPath")).strip("/")
    prefix = f"/{base}" if base else ""
    raster_urls = {
        # The document and rasters are served from the same media directory.
        # A relative URL retains the Cloud proxy's application mount.
        key: "./" + assets.add(
            _asset_bytes(path, path.stat().st_mtime_ns), "image/png", f"abha-raster-{key}"
        ).rsplit("/", 1)[-1]
        for key, path in RASTER_FILES.items()
    }
    document_url = prefix + assets.add(
        _map_document(font_css, raster_urls), "text/html", "abha-map-document"
    )
    _map_component(
        document_url=document_url,
        view=map_presentation(records, lens, selected_zone),
        key=MAP_KEY,
        **({"on_change": on_selection} if _COMPONENT_CALLBACK else {}),
    )


def extract_clicked_zone(
    map_state: dict[str, Any] | None, valid_zones: set[str]
) -> str | None:
    """Read the zone identity sent by a neighborhood polygon click."""
    if not map_state:
        return None
    zone = map_state.get("selected_zone")
    if zone is None:
        popup = html.unescape(str(map_state.get("last_object_clicked_popup") or ""))
        match = re.search(r"\bZone\s+([A-Za-z0-9_-]+)", popup)
        zone = match.group(1) if match else None
    return zone if isinstance(zone, str) and zone in valid_zones else None
