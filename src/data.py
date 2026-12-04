"""Repository-relative GeoJSON loading and validation."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "Abha_suitability_final.geojson"

REQUIRED_FIELDS = (
    "Zone_CODE",
    "DISTRICTNAME_AR",
    "DISTRICTNAME_EN",
    "Green_PCT",
    "Green_Score",
    "Edu_Density",
    "Edu_Score",
    "Health_Distance",
    "Health_Score",
)
SCORE_FIELDS = ("Edu_Score", "Health_Score", "Green_Score")
RAW_FIELDS = ("Edu_Density", "Health_Distance", "Green_PCT")


class DataValidationError(ValueError):
    """Raised when the source GeoJSON cannot safely drive the interface."""


def _positions(value: Any) -> Iterable[list[float]]:
    """Yield coordinate positions from arbitrarily nested GeoJSON coordinates."""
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


def _validate_geometry(geometry: Any, feature_number: int) -> None:
    if not isinstance(geometry, dict):
        raise DataValidationError(f"Feature {feature_number} has no geometry.")

    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type not in {"Polygon", "MultiPolygon"}:
        raise DataValidationError(
            f"Feature {feature_number} has unsupported geometry type: {geometry_type}."
        )
    if not isinstance(coordinates, list) or not coordinates:
        raise DataValidationError(f"Feature {feature_number} has empty geometry.")

    polygons = [coordinates] if geometry_type == "Polygon" else coordinates
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise DataValidationError(f"Feature {feature_number} has an empty polygon.")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise DataValidationError(
                    f"Feature {feature_number} contains an invalid polygon ring."
                )

    found_position = False
    for position in _positions(coordinates):
        found_position = True
        longitude, latitude = position[:2]
        if not math.isfinite(longitude) or not math.isfinite(latitude):
            raise DataValidationError(
                f"Feature {feature_number} contains a non-finite coordinate."
            )
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise DataValidationError(
                f"Feature {feature_number} is not expressed in WGS84 coordinates."
            )
    if not found_position:
        raise DataValidationError(f"Feature {feature_number} has no coordinates.")


def validate_data(geojson: dict[str, Any]) -> None:
    """Validate the final analytical dataset without altering it."""
    if geojson.get("type") != "FeatureCollection":
        raise DataValidationError("The source must be a GeoJSON FeatureCollection.")

    features = geojson.get("features")
    if not isinstance(features, list) or len(features) != 97:
        count = len(features) if isinstance(features, list) else 0
        raise DataValidationError(f"Expected exactly 97 features; found {count}.")

    zone_codes: list[str] = []
    for feature_number, feature in enumerate(features, start=1):
        properties = feature.get("properties")
        if not isinstance(properties, dict):
            raise DataValidationError(f"Feature {feature_number} has no properties.")

        missing = [field for field in REQUIRED_FIELDS if field not in properties]
        if missing:
            raise DataValidationError(
                f"Feature {feature_number} is missing required fields: {', '.join(missing)}."
            )

        zone = properties.get("Zone_CODE")
        if zone is None or not str(zone).strip():
            raise DataValidationError(f"Feature {feature_number} has a null Zone_CODE.")
        zone_codes.append(str(zone))

        for field in ("DISTRICTNAME_AR", "DISTRICTNAME_EN"):
            if not str(properties.get(field) or "").strip():
                raise DataValidationError(
                    f"Feature {feature_number} has a missing {field} value."
                )

        for field in SCORE_FIELDS + RAW_FIELDS:
            value = properties.get(field)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise DataValidationError(
                    f"Feature {feature_number} has an invalid numeric value in {field}."
                )

        for field in SCORE_FIELDS:
            if not 0 <= properties[field] <= 100:
                raise DataValidationError(
                    f"Feature {feature_number} has {field} outside 0–100."
                )
        if not 0 <= properties["Green_PCT"] <= 100:
            raise DataValidationError(
                f"Feature {feature_number} has Green_PCT outside 0–100."
            )
        if properties["Edu_Density"] < 0 or properties["Health_Distance"] < 0:
            raise DataValidationError(
                f"Feature {feature_number} contains a negative raw indicator."
            )

        _validate_geometry(feature.get("geometry"), feature_number)

    if len(set(zone_codes)) != len(zone_codes):
        raise DataValidationError("Zone_CODE must be unique across all 97 features.")


@st.cache_data(show_spinner=False)
def _read_geojson(path_string: str, modified_ns: int) -> dict[str, Any]:
    """Read and validate a source version identified by its modification time."""
    del modified_ns
    with Path(path_string).open(encoding="utf-8") as source:
        geojson = json.load(source)
    validate_data(geojson)
    return geojson


def load_data(path: Path = DATA_PATH) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load the GeoJSON once and return lightweight analytical records."""
    if not path.exists():
        raise DataValidationError(f"GeoJSON not found at repository path: {path}")
    geojson = _read_geojson(str(path), path.stat().st_mtime_ns)
    records = []
    for feature in geojson["features"]:
        properties = feature["properties"]
        record = {field: properties[field] for field in REQUIRED_FIELDS}
        record["Zone_CODE"] = str(record["Zone_CODE"])
        records.append(record)
    return geojson, records


def records_by_zone(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(record["Zone_CODE"]): record for record in records}
