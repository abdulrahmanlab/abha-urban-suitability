"""Dynamic weighting and fixed score-classification helpers."""

from __future__ import annotations

from typing import Any, Mapping


CRITERIA = {
    "overall": {
        "score_field": "Final_Score",
        "raw_field": None,
        "label": "Overall",
        "label_ar": "الملاءمة",
        "unit": "score",
        "palette": ("#f0ebe3", "#d9cbb8", "#b89c75", "#8b6a45", "#57442f"),
    },
    "education": {
        "score_field": "Edu_Score",
        "raw_field": "Edu_Density",
        "label": "Education",
        "label_ar": "التعليم",
        "unit": "density indicator",
        "palette": ("#edf3f8", "#c8dcea", "#91b7d0", "#4e86ac", "#1d5276"),
    },
    "health": {
        "score_field": "Health_Score",
        "raw_field": "Health_Distance",
        "label": "Health",
        "label_ar": "الصحة",
        "unit": "distance",
        "palette": ("#f7eeea", "#e9cabf", "#d79781", "#b75d47", "#7a3029"),
    },
    "vegetation": {
        "score_field": "Green_Score",
        "raw_field": "Green_PCT",
        "label": "Vegetation",
        "label_ar": "الغطاء النباتي",
        "unit": "% area",
        "palette": ("#eef3e9", "#cbdcbb", "#91b479", "#557e49", "#2b5535"),
    },
}

WEIGHT_KEYS = ("education", "health", "vegetation")
CLASS_LABELS = ("Very Low", "Low", "Moderate", "High", "Very High")
CLASS_INTERVALS = ("0–20", ">20–40", ">40–60", ">60–80", ">80–100")


def normalize_weights(weights: Mapping[str, float]) -> dict[str, float] | None:
    """Normalize three 0–100 priority inputs; return None when all are zero."""
    values: dict[str, float] = {}
    for key in WEIGHT_KEYS:
        value = float(weights.get(key, 0))
        if not 0 <= value <= 100:
            raise ValueError(f"{key} weight must be within 0–100.")
        values[key] = value
    total = sum(values.values())
    if total == 0:
        return None
    return {key: value / total for key, value in values.items()}


def calculate_final_score(
    records: list[dict[str, Any]], weights: Mapping[str, float]
) -> tuple[list[dict[str, Any]], dict[str, float] | None]:
    """Create scored record copies without mutating the source records."""
    effective = normalize_weights(weights)
    scored = [dict(record) for record in records]
    if effective is None:
        for record in scored:
            record["Final_Score"] = None
        return scored, None

    for record in scored:
        record["Final_Score"] = (
            float(record["Edu_Score"]) * effective["education"]
            + float(record["Health_Score"]) * effective["health"]
            + float(record["Green_Score"]) * effective["vegetation"]
        )
    return scored, effective


def class_index(score: float) -> int:
    value = min(100.0, max(0.0, float(score)))
    if value <= 20:
        return 0
    if value <= 40:
        return 1
    if value <= 60:
        return 2
    if value <= 80:
        return 3
    return 4


def classify_score(score: float) -> tuple[str, str]:
    index = class_index(score)
    return CLASS_LABELS[index], CLASS_INTERVALS[index]


def score_color(score: float, lens: str) -> str:
    return CRITERIA[lens]["palette"][class_index(score)]


def rank_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank by the current score with Zone_CODE as a deterministic tie-breaker."""
    return sorted(
        records,
        key=lambda record: (
            -float(record["Final_Score"]),
            int(record["Zone_CODE"])
            if str(record["Zone_CODE"]).isdigit()
            else str(record["Zone_CODE"]),
        ),
    )
