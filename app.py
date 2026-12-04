"""Abha Urban Suitability — map-first Streamlit decision instrument."""

from __future__ import annotations

from inspect import signature
from pathlib import Path

import streamlit as st

from src.components import (
    DEFAULT_WEIGHTS,
    build_zone_labels,
    inject_styles,
    render_comparison,
    render_lens_note,
    render_method_notes,
    render_neighborhood_details,
    render_project_header,
    render_ranking,
    render_weights,
    sorted_zone_codes,
)
from src.data import DataValidationError, load_data, records_by_zone
from src.map_view import MAP_KEY, extract_clicked_zone, render_map
from src.scoring import CRITERIA, calculate_final_score


PROJECT_ROOT = Path(__file__).resolve().parent
SCENARIO_PARAMS = {
    "lens": "active_lens",
    "zone": "selected_zone",
    "compare_a": "comparison_left",
    "compare_b": "comparison_right",
}
SUPPORTS_REQUIRED_LENS = "required" in signature(st.segmented_control).parameters


def read_priorities(value: str) -> dict[str, int]:
    parts = value.split(",")
    if len(parts) == len(DEFAULT_WEIGHTS) and all(
        part.isascii() and part.isdecimal() and len(part) <= 3 for part in parts
    ):
        priorities = [int(part) for part in parts]
        if max(priorities) <= 100 and any(priorities):
            return dict(zip(DEFAULT_WEIGHTS, priorities))
    return DEFAULT_WEIGHTS.copy()


def initialize_state(zone_codes: list[str]) -> None:
    if "scenario_initialized" not in st.session_state:
        st.session_state["scenario_initialized"] = True
        for param, key in SCENARIO_PARAMS.items():
            st.session_state[key] = st.query_params.get(param)
        priorities = read_priorities(st.query_params.get("priorities", ""))
        for key, value in priorities.items():
            st.session_state[f"weight_{key}"] = value

    keep_active_lens()
    priorities = [st.session_state.get(f"weight_{key}") for key in DEFAULT_WEIGHTS]
    if not any(priorities) or any(type(value) is not int or not 0 <= value <= 100 for value in priorities):
        for key, value in DEFAULT_WEIGHTS.items():
            st.session_state[f"weight_{key}"] = value

    pending_zone = st.session_state.pop("pending_zone", None)
    if pending_zone in zone_codes:
        st.session_state["selected_zone"] = pending_zone
        st.session_state["zone_selector"] = pending_zone

    if st.session_state.get("selected_zone") not in zone_codes:
        st.session_state["selected_zone"] = None
    if st.session_state.get("zone_selector") not in zone_codes:
        st.session_state["zone_selector"] = st.session_state["selected_zone"]
    for key in ("comparison_left", "comparison_right"):
        if st.session_state.get(key) not in zone_codes:
            st.session_state[key] = None


def selector_changed() -> None:
    st.session_state["selected_zone"] = st.session_state["zone_selector"]


def keep_active_lens() -> None:
    lens = st.session_state.get("active_lens")
    if not isinstance(lens, str) or lens not in CRITERIA:
        lens = st.session_state.get("last_active_lens", "overall")
        if not isinstance(lens, str) or lens not in CRITERIA:
            lens = "overall"
        st.session_state["active_lens"] = lens
    st.session_state["last_active_lens"] = lens


def persist_scenario(weights: dict[str, float]) -> None:
    current = {key: st.query_params.get_all(key) for key in st.query_params}
    expected = {
        key: values for key, values in current.items()
        if key not in SCENARIO_PARAMS and key != "priorities"
    }
    for param, key in SCENARIO_PARAMS.items():
        value = st.session_state.get(key)
        if value is not None and (param != "lens" or value != "overall"):
            expected[param] = [value]
    if weights != DEFAULT_WEIGHTS:
        expected["priorities"] = [",".join(str(int(weights[key])) for key in DEFAULT_WEIGHTS)]
    if expected != current:
        st.query_params.from_dict(expected)


def consume_map_selection(valid_zones: set[str]) -> str | None:
    event = st.session_state.get(MAP_KEY)
    zone = extract_clicked_zone(event, valid_zones)
    if zone is not None:
        click = (event.get("selection_timestamp"), zone)
        if click != st.session_state.get("last_map_click"):
            st.session_state["last_map_click"] = click
            if zone != st.session_state.get("selected_zone"):
                return zone
    return None


def map_selection_changed(valid_zones: set[str]) -> None:
    zone = consume_map_selection(valid_zones)
    if zone is not None:
        st.session_state["selected_zone"] = zone
        st.session_state["zone_selector"] = zone


st.set_page_config(
    page_title="Abha Urban Suitability",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
    menu_items={
        "About": "Abha Urban Suitability — a three-criterion spatial decision instrument."
    },
)

font_css = inject_styles(
    PROJECT_ROOT / "assets" / "styles.css",
    PROJECT_ROOT / "assets" / "fonts",
)
render_project_header()

try:
    _, source_records = load_data()
except DataValidationError as error:
    st.error(f"Data validation stopped the application: {error}")
    st.stop()
except (OSError, ValueError) as error:
    st.error(f"The final GeoJSON could not be loaded: {error}")
    st.stop()

zone_codes = sorted_zone_codes(source_records)
valid_zones = set(zone_codes)
zone_labels = build_zone_labels(source_records)
initialize_state(zone_codes)

lens_header, lens_control = st.columns((2.5, 3), vertical_alignment="center")
with lens_header:
    st.markdown(
        """
        <div class="section-heading compact lens-selector-heading">
          <span class="section-index">Lens</span>
          <div><h2>Read the city through one layer</h2><p>One score controls polygon color at a time.</p></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with lens_control:
    st.segmented_control(
        "Analytical lens",
        options=list(CRITERIA),
        format_func=lambda key: CRITERIA[key]["label"],
        key="active_lens",
        selection_mode="single",
        label_visibility="collapsed",
        on_change=keep_active_lens,
        **({"required": True} if SUPPORTS_REQUIRED_LENS else {}),
    )

with st.container(border=True):
    raw_weights, _ = render_weights()

persist_scenario(raw_weights)
scored_records, _ = calculate_final_score(source_records, raw_weights)

records_index = records_by_zone(scored_records)
selected_zone = st.session_state["selected_zone"]
active_lens = str(st.session_state["active_lens"])

map_column, detail_column = st.columns((2.15, 0.9), gap="large")
with map_column:
    lens_note_column, selector_column = st.columns((1.45, 1), vertical_alignment="bottom")
    with lens_note_column:
        render_lens_note(active_lens)
    with selector_column:
        st.selectbox(
            "Neighborhood / الحي",
            options=zone_codes,
            index=None,
            placeholder="Choose a neighborhood",
            format_func=lambda zone: zone_labels[zone],
            key="zone_selector",
            on_change=selector_changed,
        )

    render_map(
        font_css,
        scored_records,
        active_lens,
        selected_zone,
        on_selection=lambda: map_selection_changed(valid_zones),
    )
    # Older Streamlit releases deliver the component value without a callback.
    clicked_zone = consume_map_selection(valid_zones)
    if clicked_zone is not None:
        st.session_state["pending_zone"] = clicked_zone
        st.rerun()

with detail_column:
    render_neighborhood_details(records_index.get(selected_zone))

st.markdown('<div class="editorial-rule"></div>', unsafe_allow_html=True)
ranking_column, comparison_column = st.columns((1, 1.08), gap="large")
with ranking_column:
    render_ranking(scored_records, zone_labels, selected_zone)

with comparison_column:
    st.markdown(
        """
        <div class="section-heading">
          <span class="section-index">03</span>
          <div><h2>Compare two neighborhoods</h2><p>Original indicators and scores, side by side.</p></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    left_selector, right_selector = st.columns(2)
    with left_selector:
        left_zone = st.selectbox(
            "Neighborhood A",
            options=zone_codes,
            index=None,
            placeholder="Choose a neighborhood",
            format_func=lambda zone: zone_labels[zone],
            key="comparison_left",
        )
    with right_selector:
        right_zone = st.selectbox(
            "Neighborhood B",
            options=zone_codes,
            index=None,
            placeholder="Choose a neighborhood",
            format_func=lambda zone: zone_labels[zone],
            key="comparison_right",
        )
    if left_zone is not None and right_zone is not None:
        render_comparison(records_index[left_zone], records_index[right_zone])

render_method_notes()
st.markdown(
    """
    <footer class="project-footer">
      <span>ABHA URBAN SUITABILITY</span>
      <span>Three criteria · 97 neighborhood zones · WGS84</span>
      <span lang="ar" dir="rtl">أبها، المملكة العربية السعودية</span>
    </footer>
    """,
    unsafe_allow_html=True,
)
