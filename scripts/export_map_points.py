"""Refresh point names in the web exports using GDAL with OpenFileGDB support."""

from __future__ import annotations

import json
from pathlib import Path

from osgeo import gdal, osr


POINT_EXPORTS = (
    (
        "health_facilities.geojson",
        "Health_Facilites_Clean_32638",
        ("HEALTHSERVICESNAME_AR", "DESCRIPTION"),
    ),
    ("schools.geojson", "Schooles_32638", ("اسم_المدرسة",)),
)


def refresh_names(project: Path) -> list[tuple[Path, bytes, int]]:
    """Prepare name-only updates after checking every feature ID and position."""
    gdal.UseExceptions()
    database = project / "arcgis" / "Abha_Urban_Suitability.gdb"
    dataset = gdal.OpenEx(str(database), gdal.OF_VECTOR | gdal.OF_READONLY)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    updates = []

    for filename, layer_name, name_fields in POINT_EXPORTS:
        layer = dataset.GetLayerByName(layer_name)
        if layer is None:
            raise ValueError(f"Missing source layer {layer_name}.")
        source_reference = layer.GetSpatialRef().Clone()
        source_reference.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        transform = osr.CoordinateTransformation(source_reference, wgs84)
        path = project / "data" / filename
        original = path.read_bytes()
        collection = json.loads(original.decode("utf-8"))
        features = collection["features"]
        exported = {feature["id"]: feature for feature in features}
        if len(exported) != len(features):
            raise ValueError(f"Repeated feature ID in {filename}.")

        changed = 0
        source_ids = set()
        for record in layer:
            fid = record.GetFID()
            feature = exported.get(fid)
            if feature is None:
                raise ValueError(f"Missing feature {fid} in {filename}.")
            source_ids.add(fid)
            geometry = record.GetGeometryRef().Clone()
            if geometry.Transform(transform) != 0:
                raise ValueError(f"Could not verify the position of {layer_name} feature {fid}.")
            expected = [round(geometry.GetX(), 7), round(geometry.GetY(), 7)]
            point = feature["geometry"]
            if point["type"] != "Point" or point["coordinates"] != expected:
                raise ValueError(f"Position mismatch for {filename} feature {fid}.")

            # DESCRIPTION carries the verified name where the dedicated health field is blank.
            candidates = ((record.GetField(field) or "").strip() for field in name_fields)
            name = next((candidate for candidate in candidates if candidate), None)
            if name is None:
                raise ValueError(f"No source name for {layer_name} feature {fid}.")
            if feature["properties"]["name"] != name:
                feature["properties"]["name"] = name
                changed += 1

        if source_ids != exported.keys():
            raise ValueError(f"Source feature IDs do not match {filename}.")
        if changed:
            newline = "\r\n" if original.endswith(b"\r\n") else "\n"
            updated = json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + newline
            updates.append((path, updated.encode("utf-8"), changed))
    return updates


if __name__ == "__main__":
    for path, content, count in refresh_names(Path(__file__).resolve().parents[1]):
        path.write_bytes(content)
        print(f"{path.name}: updated {count} names")
