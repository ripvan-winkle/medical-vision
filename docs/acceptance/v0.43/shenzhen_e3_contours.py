"""Describe the NLM effusion polygons in the 44 previously scored images."""

import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw


def audit(folder):
    groups = defaultdict(list)
    extras = Counter()
    fingerprint = hashlib.sha256()
    rows = json.loads((folder / "private-results.json").read_bytes())
    for row in sorted((r for r in rows if "score" in r), key=lambda r: r["image"]):
        image = folder / "images" / row["image"]
        raw = (folder / "contours" / image.with_suffix(".json").name).read_bytes()
        fingerprint.update(image.name.encode() + hashlib.sha256(raw).digest())
        entry, = json.loads(raw).values()
        if (entry["filename"] != image.name or entry["size"] != image.stat().st_size
                or row["png_sha256"] != hashlib.sha256(image.read_bytes()).hexdigest()):
            raise ValueError("annotation and frozen image do not match")
        with Image.open(image) as im:
            width, height = im.size
            if im.getexif().get(274, 1) != 1:
                raise ValueError("annotation orientation needs verification")
        mask = Image.new("1", (width, height))
        draw = ImageDraw.Draw(mask)
        count = 0
        for region in entry["regions"]:
            if "Pleural_Effusion" not in region["region_attributes"]:
                continue
            shape = region["shape_attributes"]
            if shape["name"] in ("polyline", "point"):
                extras[shape["name"]] += 1
                continue
            if shape["name"] != "polygon":
                raise ValueError("unknown annotation shape")
            points = list(zip(shape["all_points_x"], shape["all_points_y"], strict=True))
            if len(set(points)) < 3 or any(not (0 <= x < width and 0 <= y < height) for x, y in points):
                raise ValueError("invalid polygon")
            draw.polygon(points, fill=1)
            count += 1
        if count != row["regions"] or not count:
            raise ValueError("polygon count differs from official statistics")
        area = sum(mask.histogram()[1:]) / (width * height)
        band = "low" if row["score"] < 0.2 else "middle" if row["score"] < 0.5 else "high"
        groups[band].append((count, 100 * area))
    result = {}
    for band, expected in (("low", 17), ("middle", 12), ("high", 15)):
        group = groups[band]
        if len(group) != expected:
            raise ValueError("frozen positive cohort changed")
        counts, areas = zip(*group)
        result[band] = {
            "images": len(areas), "polygons": sum(counts),
            "area_pct_min_median_max": [round(x, 4) for x in (min(areas), statistics.median(areas), max(areas))],
        }
    return {"bands": result, "omitted_nonarea_marks": dict(extras),
            "annotation_inventory_sha256": fingerprint.hexdigest()}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    print(json.dumps(audit(root / "storage/v43-shenzhen"), sort_keys=True, indent=2))
