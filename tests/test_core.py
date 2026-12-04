"""Core data, scoring, and map invariants."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from PIL import Image
from streamlit.testing.v1 import AppTest

from src.components import build_zone_labels, format_school_density, format_score
from src.data import load_data, records_by_zone, validate_data
from src.map_view import RASTER_FILES, _offline_map_assets, build_map, extract_clicked_zone, map_presentation
from src.scoring import calculate_final_score, classify_score, normalize_weights, rank_records


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.geojson, cls.records = load_data()

    def test_final_geojson_contract(self) -> None:
        validate_data(self.geojson)
        self.assertEqual(len(self.geojson["features"]), 97)
        self.assertEqual(len(records_by_zone(self.records)), 97)

    def test_duplicate_names_are_disambiguated_by_zone(self) -> None:
        labels = build_zone_labels(self.records)
        al_andalus = [
            record for record in self.records if record["DISTRICTNAME_EN"] == "Al Andalus"
        ]
        self.assertEqual(len(al_andalus), 2)
        for record in al_andalus:
            self.assertIn(f"Zone {record['Zone_CODE']}", labels[record["Zone_CODE"]])


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _, cls.records = load_data()

    def test_all_zero_weights_are_safe(self) -> None:
        scored, effective = calculate_final_score(
            self.records, {"education": 0, "health": 0, "vegetation": 0}
        )
        self.assertIsNone(effective)
        self.assertTrue(all(record["Final_Score"] is None for record in scored))

    def test_balanced_weights(self) -> None:
        effective = normalize_weights(
            {"education": 33, "health": 33, "vegetation": 33}
        )
        self.assertIsNotNone(effective)
        self.assertAlmostEqual(sum(effective.values()), 1.0)
        self.assertEqual(len({round(value, 10) for value in effective.values()}), 1)

    def test_single_criterion_weighting(self) -> None:
        scored, effective = calculate_final_score(
            self.records, {"education": 100, "health": 0, "vegetation": 0}
        )
        self.assertEqual(effective["education"], 1.0)
        for source, result in zip(self.records, scored):
            self.assertAlmostEqual(source["Edu_Score"], result["Final_Score"])

    def test_fixed_class_boundaries(self) -> None:
        expected = {
            0: "Very Low",
            20: "Very Low",
            20.0001: "Low",
            40: "Low",
            40.0001: "Moderate",
            60: "Moderate",
            60.0001: "High",
            80: "High",
            80.0001: "Very High",
            100: "Very High",
        }
        for score, label in expected.items():
            self.assertEqual(classify_score(score)[0], label)

    def test_ranking_updates_with_priorities(self) -> None:
        education, _ = calculate_final_score(
            self.records, {"education": 100, "health": 0, "vegetation": 0}
        )
        vegetation, _ = calculate_final_score(
            self.records, {"education": 0, "health": 0, "vegetation": 100}
        )
        self.assertNotEqual(
            rank_records(education)[0]["Zone_CODE"],
            rank_records(vegetation)[0]["Zone_CODE"],
        )

    def test_score_display_preserves_the_underlying_class(self) -> None:
        self.assertEqual(format_score(80.03249), "80.03")
        self.assertEqual(format_score(80.0), "80.0")
        self.assertEqual(format_score(85.81495), "85.8")
        for boundary in (20, 40, 60, 80):
            for delta in (-.035, 0, .035, .000001):
                score = boundary + delta
                self.assertEqual(classify_score(float(format_score(score))), classify_score(score))

    def test_school_density_formats_units_and_small_values(self) -> None:
        self.assertEqual(format_school_density(0), "0.00 schools/km²")
        self.assertEqual(format_school_density(.0016178), "<0.01 schools/km²")
        self.assertEqual(format_school_density(.009999), "<0.01 schools/km²")
        self.assertEqual(format_school_density(2.322), "2.32 schools/km²")


class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.geojson, records = load_data()
        cls.records, _ = calculate_final_score(
            records, {"education": 33, "health": 33, "vegetation": 33}
        )

    def test_map_renders_current_polygon_selection(self) -> None:
        map_object = build_map(self.geojson)
        self.assertEqual(map_object.options["maxZoom"], 17)  # Clusters also work with Basemap None.
        polygons = next(child for child in map_object._children.values()
                        if getattr(child, "_name", "") == "GeoJson")
        self.assertEqual(len(polygons.data["features"]), 97)
        self.assertEqual(
            [f["geometry"] for f in polygons.data["features"]],
            [f["geometry"] for f in self.geojson["features"]],
        )
        rendered = map_object.get_root().render()
        self.assertIn("selection: {selected_zone: zone", rendered)
        self.assertIn('layer.on("click", () => select(zone))', rendered)
        self.assertIn('path.setAttribute("aria-label", properties.DISTRICTNAME_AR', rendered)
        self.assertIn("L.geoJSON(shape.layer.feature", rendered)
        self.assertIn("pane: selectionPane, interactive: false", rendered)
        self.assertIn("fillOpacity: 0, color", rendered)
        self.assertNotIn("data:image/png;base64,", rendered)
        for url in RASTER_FILES.values():
            self.assertIn(f"/media/{url.name}", rendered)
        marker_payloads = re.findall(r"const points = (\[\[.*?\]\]);", rendered)
        data_dir = RASTER_FILES["vegetation"].parent
        self.assertEqual(len(marker_payloads), 2)
        for payload, filename, count in zip(
            marker_payloads, ("schools.geojson", "health_facilities.geojson"), (356, 66)
        ):
            original = json.loads((data_dir / filename).read_bytes())["features"]
            markers = json.loads(payload)
            self.assertEqual(len(markers), count)
            self.assertEqual(markers, [
                [*feature["geometry"]["coordinates"], feature["properties"]["name"]]
                for feature in original
            ])

        selected = str(self.records[0]["Zone_CODE"])
        presentation = map_presentation(self.records, "overall", selected)
        self.assertEqual(presentation["selected_zone"], selected)
        self.assertEqual(len(presentation["readings"]), 97)
        self.assertEqual(extract_clicked_zone(
            {"selected_zone": selected, "selection_timestamp": 12.5}, {selected}
        ), selected)
        self.assertIsNone(extract_clicked_zone({"selected_zone": "absent"}, {selected}))

    def test_browser_dependencies_are_embedded(self) -> None:
        document = _offline_map_assets(build_map(self.geojson).get_root().render())
        self.assertNotRegex(document, r'<(?:script|link)\b[^>]+(?:src|href)="https?://')
        self.assertIn("Leaflet 1.9.3", document)
        self.assertIn("markerClusterGroup", document)
        self.assertIn("data:font/woff2;base64,", document)

    def test_school_density_display_distinguishes_source_cell_classes(self) -> None:
        with Image.open(RASTER_FILES["school_density"]) as raster:
            self.assertEqual(raster.size, (999, 1071))
            self.assertEqual(raster.mode, "RGBA")
            self.assertEqual(raster.getpixel((508, 328)), (166, 160, 148, 255))  # Native zero
            self.assertEqual(raster.getpixel((641, 495)), (179, 210, 226, 255))  # 0.56588 schools/km²
            self.assertEqual(raster.getpixel((394, 691)), (0, 0, 0, 0))  # NoData

    def test_popup_zone_selection_parser(self) -> None:
        state = {
            "last_object_clicked_popup": "Selection\nZone 42",
            "last_object_clicked_count": 1,
        }
        self.assertEqual(extract_clicked_zone(state, {"41", "42", "43"}), "42")


class AppStateTests(unittest.TestCase):
    def create_app(self, **query_params) -> AppTest:
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
        app.query_params.update({key: [value] for key, value in query_params.items()})
        return app.run()

    def test_invalid_and_empty_lens_recover_without_a_runtime_error(self) -> None:
        app = self.create_app(lens="invalid")
        self.assertEqual(app.session_state["active_lens"], "overall")
        self.assertFalse(app.exception)
        lens = app.button_group(key="active_lens")
        lens.set_value("health").run()
        self.assertEqual(app.session_state["active_lens"], "health")
        app.button_group(key="active_lens").set_value(None).run()
        self.assertEqual(app.session_state["active_lens"], "health")
        self.assertFalse(app.exception)

    def test_zero_attempt_preserves_lenses_and_valid_single_criterion(self) -> None:
        app = self.create_app(lens="vegetation", priorities="0,0,24")
        app.slider(key="weight_vegetation").set_value(0).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.slider(key="weight_vegetation").value, 1)
        self.assertEqual(app.button_group(key="active_lens").value, "vegetation")
        self.assertEqual(app.query_params["priorities"], ["0,0,1"])
        self.assertTrue(any("Keep at least one priority" in notice.value for notice in app.caption))
        invalid = self.create_app(priorities="0,0,0")
        self.assertFalse(invalid.exception)
        self.assertEqual([slider.value for slider in invalid.slider], [33, 33, 33])

    def test_restored_comparison_keeps_duplicate_names_and_reset_scope(self) -> None:
        app = self.create_app(lens="education", zone="3", compare_a="3", compare_b="14", priorities="19,45,0")
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="zone_selector").value, "3")
        self.assertEqual(app.selectbox(key="comparison_left").value, "3")
        self.assertEqual(app.selectbox(key="comparison_right").value, "14")
        self.assertEqual([slider.value for slider in app.slider], [19, 45, 0])
        app.button(key="reset_scenario").click().run()
        self.assertEqual(app.button_group(key="active_lens").value, "overall")
        self.assertEqual([slider.value for slider in app.slider], [33, 33, 33])
        self.assertEqual(app.selectbox(key="comparison_left").value, "3")
        self.assertEqual(app.selectbox(key="comparison_right").value, "14")


if __name__ == "__main__":
    unittest.main()
