"""Purpose-built Streamlit interface sections for the Abha atlas."""

from __future__ import annotations

import base64
import html
from collections import Counter
from pathlib import Path
from string import punctuation
from typing import Any

import streamlit as st

from src.scoring import CRITERIA, classify_score, normalize_weights, rank_records


DEFAULT_WEIGHTS = {"education": 33, "health": 33, "vegetation": 33}
MARKDOWN_ESCAPES = str.maketrans({char: "\\" + char for char in punctuation})


@st.cache_data(show_spinner=False)
def _font_data_uri(path_string: str, modified_ns: int) -> str:
    del modified_ns
    encoded = base64.b64encode(Path(path_string).read_bytes()).decode("ascii")
    return f"data:font/woff2;base64,{encoded}"


def load_font_css(font_directory: Path) -> tuple[str, list[str]]:
    """Build reusable embedded @font-face rules from repository-local files."""
    specifications = (
        ("thmanyahsans-Regular.woff2", "Thmanyah Sans", 400),
        ("thmanyahsans-Bold.woff2", "Thmanyah Sans", 700),
        ("thmanyahserifdisplay-Bold.woff2", "Thmanyah Display", 700),
    )
    missing = [name for name, _, _ in specifications if not (font_directory / name).exists()]
    rules = []
    for name, family, weight in specifications:
        path = font_directory / name
        if path.exists():
            uri = _font_data_uri(str(path), path.stat().st_mtime_ns)
            rules.append(
                "@font-face {"
                f"font-family:'{family}';src:url('{uri}') format('woff2');"
                f"font-style:normal;font-weight:{weight};font-display:swap;"
                "}"
            )
    return "\n".join(rules), missing


def inject_styles(styles_path: Path, font_directory: Path) -> str:
    font_css, missing = load_font_css(font_directory)
    stylesheet = styles_path.read_text(encoding="utf-8")
    st.markdown(f"<style>{font_css}\n{stylesheet}</style>", unsafe_allow_html=True)
    if missing:
        expected = ", ".join(f"assets/fonts/{name}" for name in missing)
        st.warning(
            "Thmanyah local font files are unavailable; a system sans-serif fallback "
            f"is active. Expected: {expected}"
        )
    return font_css


def build_zone_labels(records: list[dict[str, Any]]) -> dict[str, str]:
    arabic_counts = Counter(str(record["DISTRICTNAME_AR"]) for record in records)
    english_counts = Counter(str(record["DISTRICTNAME_EN"]) for record in records)
    labels = {}
    for record in records:
        zone = str(record["Zone_CODE"])
        arabic = str(record["DISTRICTNAME_AR"])
        english = str(record["DISTRICTNAME_EN"])
        duplicate = arabic_counts[arabic] > 1 or english_counts[english] > 1
        suffix = f" · Zone {zone}" if duplicate else ""
        labels[zone] = f"{arabic} — {english}{suffix}"
    return labels


def sorted_zone_codes(records: list[dict[str, Any]]) -> list[str]:
    return sorted(
        (str(record["Zone_CODE"]) for record in records),
        key=lambda value: int(value) if value.isdigit() else value,
    )


def render_project_header() -> None:
    st.markdown(
        """
        <header class="project-header">
          <div class="project-kicker">Spatial decision instrument · Abha, Saudi Arabia</div>
          <div class="project-title-row">
            <h1>Abha Urban Suitability</h1>
            <div class="project-title-ar" lang="ar" dir="rtl">مستكشف ملاءمة أحياء أبها</div>
          </div>
          <p>Explore suitability under your current priorities across 97 neighborhood zones.</p>
        </header>
        """,
        unsafe_allow_html=True,
    )


def _set_balanced_weights() -> None:
    for key, value in DEFAULT_WEIGHTS.items():
        st.session_state[f"weight_{key}"] = value


def _reset_scenario() -> None:
    _set_balanced_weights()
    st.session_state["active_lens"] = "overall"
    st.session_state["last_active_lens"] = "overall"


def _keep_positive_priority(key: str) -> None:
    if not any(st.session_state[f"weight_{criterion}"] for criterion in DEFAULT_WEIGHTS):
        st.session_state[f"weight_{key}"] = 1
        st.session_state["priority_notice"] = True


def render_weights() -> tuple[dict[str, float], dict[str, float] | None]:
    """Render the integrated priority mixer and its effective percentages."""
    heading, actions = st.columns((4, 1.45), vertical_alignment="center")
    with heading:
        st.markdown(
            """
            <div class="section-heading compact">
              <span class="section-index">01</span>
              <div><h2>Set current priorities</h2><p>Weights are normalized automatically.</p></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with actions:
        balance, reset = st.columns(2, gap="small")
        balance.button(
            "Balanced",
            key="balanced_weights",
            on_click=_set_balanced_weights,
            use_container_width=True,
        )
        reset.button(
            "Reset",
            key="reset_scenario",
            on_click=_reset_scenario,
            use_container_width=True,
        )

    columns = st.columns(3, gap="large")
    weights: dict[str, float] = {}
    for column, key in zip(columns, ("education", "health", "vegetation")):
        config = CRITERIA[key]
        with column:
            st.markdown(
                f"""
                <div class="weight-label {key}">
                  <span>{config['label']}</span>
                  <span lang="ar" dir="rtl">{config['label_ar']}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            weights[key] = st.slider(
                f"{config['label']} priority",
                min_value=0,
                max_value=100,
                key=f"weight_{key}",
                label_visibility="collapsed",
                on_change=_keep_positive_priority,
                args=(key,),
            )

    if st.session_state.pop("priority_notice", False):
        st.caption("Keep at least one priority above zero. The last active priority is set to 1.")

    effective = normalize_weights(weights)
    percentages = {
        key: (effective[key] * 100 if effective else 0) for key in weights
    }
    if effective is None:
        mode = "Inactive"
    elif len({round(value, 8) for value in effective.values()}) == 1:
        mode = "Balanced"
    else:
        mode = "Custom"
    st.markdown(
        f"""
        <div class="effective-weights">
          <span class="mode-label">{mode} priorities</span>
          <span><i class="dot education"></i>Education <b>{percentages['education']:.1f}%</b></span>
          <span><i class="dot health"></i>Health <b>{percentages['health']:.1f}%</b></span>
          <span><i class="dot vegetation"></i>Vegetation <b>{percentages['vegetation']:.1f}%</b></span>
          <small>Balanced is a neutral starting point, not a scientifically preferred scenario.</small>
        </div>
        """,
        unsafe_allow_html=True,
    )
    return weights, effective


def render_lens_note(lens: str) -> None:
    notes = {
        "overall": "Dynamic composite · suitability under your current priorities",
        "education": "School-density concentration · standardized 0–100",
        "health": "Health Service Proximity · standardized 0–100",
        "vegetation": "Vegetation coverage · standardized 0–100",
    }
    config = CRITERIA[lens]
    st.markdown(
        f"""
        <div class="map-heading {lens}">
          <div><span>Selected analytical lens</span><h2>{config['label']} <b lang="ar" dir="rtl">{config['label_ar']}</b></h2></div>
          <p>{notes[lens]}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_school_density(value: float) -> str:
    reading = "<0.01" if 0 < value < 0.01 else f"{value:.2f}"
    return f"{reading} schools/km²"


def format_score(value: float) -> str:
    category = classify_score(value)[0]
    for decimals in range(1, 17):
        display = f"{value:.{decimals}f}"
        if classify_score(float(display))[0] == category:
            return display
    return repr(value)


def format_distance(value: float) -> str:
    distance = float(value)
    if distance >= 1000:
        return f"{distance / 1000:.2f} km"
    return f"{distance:,.0f} m"


def _score_track(score: float, class_name: str = "") -> str:
    width = min(100.0, max(0.0, float(score)))
    return (
        f'<div class="score-track {class_name}"><span style="width:{width:.2f}%"></span></div>'
    )


def render_neighborhood_details(record: dict[str, Any] | None) -> None:
    if record is None:
        st.markdown(
            """
            <aside class="neighborhood-sheet neighborhood-sheet-empty">
              <div class="sheet-eyebrow">Neighborhood details <span lang="ar" dir="rtl">الحي</span></div>
              <p>Choose a neighborhood on the map or from the list.</p>
            </aside>
            """,
            unsafe_allow_html=True,
        )
        return

    arabic = html.escape(str(record["DISTRICTNAME_AR"]))
    english = html.escape(str(record["DISTRICTNAME_EN"]))
    zone = html.escape(str(record["Zone_CODE"]))
    final_score = float(record["Final_Score"])
    final_class, final_interval = classify_score(final_score)
    education_score = float(record["Edu_Score"])
    health_score = float(record["Health_Score"])
    green_score = float(record["Green_Score"])
    green_pct = float(record["Green_PCT"])

    st.markdown(
        f"""
        <aside class="neighborhood-sheet">
          <div class="sheet-eyebrow">Selected neighborhood <span lang="ar" dir="rtl">الحي</span></div>
          <h2 lang="ar" dir="rtl">{arabic}</h2>
          <div class="district-en">{english}</div>
          <div class="zone-reference">Zone reference · {zone}</div>

          <div class="overall-result">
            <div><span>Suitability under your current priorities</span><b>{format_score(final_score)}</b></div>
            <div class="class-stamp"><strong>{final_class}</strong><small>{final_interval}</small></div>
          </div>

          <section class="criterion-block education-block">
            <div class="criterion-title"><span>Education</span><b lang="ar" dir="rtl">التعليم</b></div>
            <div class="education-layout">
              <div><strong>{format_score(education_score)}</strong><small>Education score · 100</small></div>
              <div class="raw-reading"><span>School-density indicator</span><b>{html.escape(format_school_density(record['Edu_Density']))}</b></div>
            </div>
            {_score_track(education_score, 'education')}
            <p>Average school-density environment within the neighborhood.</p>
          </section>

          <section class="criterion-block health-block">
            <div class="criterion-title"><span>Health Service Proximity</span><b lang="ar" dir="rtl">الصحة</b></div>
            <div class="distance-reading"><span>Average straight-line distance</span><strong>{format_distance(record['Health_Distance'])}</strong></div>
            <div class="health-score-line"><span>Proximity score</span><b>{format_score(health_score)} / 100</b></div>
            {_score_track(health_score, 'health')}
            <p>Average straight-line proximity to the nearest health facility.</p>
          </section>

          <section class="criterion-block vegetation-block">
            <div class="criterion-title"><span>Vegetation</span><b lang="ar" dir="rtl">الغطاء النباتي</b></div>
            <div class="coverage-reading"><strong>{green_pct:.1f}%</strong><span>of neighborhood area classified as vegetation</span></div>
            <div class="coverage-track"><span style="width:{min(100, max(0, green_pct)):.2f}%"></span></div>
            <div class="vegetation-score-line"><span>Relative vegetation score</span><b>{format_score(green_score)} / 100</b></div>
            <p>Share of neighborhood area classified as vegetation using NDVI ≥ 0.25.</p>
          </section>
        </aside>
        """,
        unsafe_allow_html=True,
    )


def _select_zone(zone: str) -> None:
    st.session_state["selected_zone"] = str(zone)
    st.session_state["zone_selector"] = str(zone)


def _ranking_selector_changed() -> None:
    zone = st.session_state.get("ranking_selector")
    if zone is not None:
        _select_zone(str(zone))


def render_ranking(
    records: list[dict[str, Any]], labels: dict[str, str], selected_zone: str | None
) -> None:
    ranked = rank_records(records)
    rank_by_zone = {
        str(record["Zone_CODE"]): rank for rank, record in enumerate(ranked, start=1)
    }
    selected_rank = rank_by_zone.get(selected_zone)
    ranking_summary = (
        f"Live ranking · selected neighborhood is #{selected_rank} of 97"
        if selected_rank is not None
        else "Live ranking · 97 neighborhoods"
    )
    st.markdown(
        f"""
        <div class="section-heading">
          <span class="section-index">02</span>
          <div><h2>Highest suitability under current priorities</h2>
          <p>{ranking_summary}</p></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="ranking_list"):
        for rank, record in enumerate(ranked[:10], start=1):
            zone = str(record["Zone_CODE"])
            arabic = str(record["DISTRICTNAME_AR"])
            english = labels[zone].removeprefix(f"{arabic} — ")
            st.button(
                f"**{rank:02d}** **{arabic.translate(MARKDOWN_ESCAPES)}** "
                f"*{english.translate(MARKDOWN_ESCAPES)}* `{format_score(record['Final_Score'])}`",
                key=f"rank_zone_{zone}",
                on_click=_select_zone,
                args=(zone,),
                use_container_width=True,
            )

    rank_labels = {
        str(record["Zone_CODE"]): (
            f"#{rank} · {labels[str(record['Zone_CODE'])]} · {format_score(record['Final_Score'])}"
        )
        for rank, record in enumerate(ranked, start=1)
    }
    st.selectbox(
        "Browse the complete ranking",
        options=[str(record["Zone_CODE"]) for record in ranked],
        index=None,
        placeholder="Choose any of the 97 ranked zones",
        format_func=lambda zone: rank_labels[zone],
        key="ranking_selector",
        on_change=_ranking_selector_changed,
    )


def _comparison_metric(label: str, left: str, right: str) -> str:
    return (
        '<div class="comparison-row">'
        f"<strong>{html.escape(left)}</strong><span>{label}</span><strong>{html.escape(right)}</strong>"
        "</div>"
    )


def render_comparison(left: dict[str, Any], right: dict[str, Any]) -> None:
    left_ar = html.escape(str(left["DISTRICTNAME_AR"]))
    right_ar = html.escape(str(right["DISTRICTNAME_AR"]))
    left_en = html.escape(str(left["DISTRICTNAME_EN"]))
    right_en = html.escape(str(right["DISTRICTNAME_EN"]))
    comparison_rows = "".join(
        (
            '<div class="comparison-group"><h4>Education</h4>',
            _comparison_metric(
                "Education score", format_score(left["Edu_Score"]), format_score(right["Edu_Score"])
            ),
            _comparison_metric(
                "School-density indicator",
                format_school_density(left["Edu_Density"]),
                format_school_density(right["Edu_Density"]),
            ),
            "</div>",
            '<div class="comparison-group"><h4>Health Service Proximity</h4>',
            _comparison_metric(
                "Health score", format_score(left["Health_Score"]), format_score(right["Health_Score"])
            ),
            _comparison_metric(
                "Straight-line distance",
                format_distance(left["Health_Distance"]),
                format_distance(right["Health_Distance"]),
            ),
            "</div>",
            '<div class="comparison-group"><h4>Vegetation</h4>',
            _comparison_metric(
                "Vegetation score", format_score(left["Green_Score"]), format_score(right["Green_Score"])
            ),
            _comparison_metric(
                "Vegetation coverage", f"{left['Green_PCT']:.1f}%", f"{right['Green_PCT']:.1f}%"
            ),
            "</div>",
            '<div class="comparison-group final"><h4>Current priorities</h4>',
            _comparison_metric(
                "Final score", format_score(left["Final_Score"]), format_score(right["Final_Score"])
            ),
            "</div>",
        )
    )
    st.markdown(
        f"""
        <div class="comparison-sheet">
          <div class="comparison-head">
            <div aria-label="Neighborhood A"><b lang="ar" dir="rtl">{left_ar}</b><span>{left_en} · Zone {left['Zone_CODE']}</span></div>
            <em aria-hidden="true">compared with</em>
            <div aria-label="Neighborhood B"><b lang="ar" dir="rtl">{right_ar}</b><span>{right_en} · Zone {right['Zone_CODE']}</span></div>
          </div>
          {comparison_rows}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_method_notes() -> None:
    with st.expander("Methodology notes and limits"):
        st.markdown(
            """
            **Education** represents the average school-density environment derived from
            ArcGIS Point Density. It is not a school-accessibility measure.

            **Health Service Proximity** uses average straight-line planar distance to the
            nearest health facility. It does not represent travel time, roads, traffic, or
            emergency response.

            **Vegetation** is the share of neighborhood area classified using NDVI ≥ 0.25.
            Vegetation is not automatically public, accessible, or recreational green space.

            All map lenses use the same fixed 0–20, >20–40, >40–60, >60–80, and >80–100
            score classes. Only the palette changes between lenses.
            """
        )
