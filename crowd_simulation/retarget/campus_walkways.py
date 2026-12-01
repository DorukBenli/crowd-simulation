"""Build a standalone route viewer from the grey paving on the Sabancı site plan."""

import argparse
from base64 import b64decode, b64encode
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .walkway_graph import components, route, snap
from .walkway_paint import PLAN_RECT, walkable_mask


# Outdoor points on the original plan, in PDF points from the top left.
GATE_APPROACH = (161, 431)
DORMITORY_APPROACH = (408, 332)
EXAMPLES_TAG = '<script id="model-examples" type="application/json">'


def data_url(image, file_format, **options):
    buffer = BytesIO()
    image.save(buffer, file_format, **options)
    return "data:image/" + file_format.lower() + ";base64," + b64encode(buffer.getvalue()).decode("ascii")


def load_viewer_mask(path):
    """Read the exact cropped routing mask from a built, standalone viewer."""
    html = Path(path).read_text(encoding="utf-8")
    embedded = re.search(r'maskImage\.src="data:image/png;base64,([^"]+)"', html)
    if not embedded:
        raise ValueError("The viewer has no embedded walkway mask")
    with Image.open(BytesIO(b64decode(embedded[1], validate=True))) as image:
        return np.asarray(image.convert("1"), dtype=bool)


def _embedded_examples(output):
    """Keep published examples when rebuilding the same viewer without a new run."""
    if Path(output).is_file():
        html = Path(output).read_text(encoding="utf-8")
        _, tag, data = html.partition(EXAMPLES_TAG)
        if tag:
            return json.loads(data.split("</script>", 1)[0])
    return []


def _pack_examples(examples, mask):
    if not isinstance(examples, list):
        raise ValueError("Model examples must be a list of labelled trips")
    if not examples:
        return []
    from .campus_trajectories import is_walkable_path, turns
    packed = []
    for trip in examples:
        if not isinstance(trip, dict) or not isinstance(trip.get("label"), str) or not trip["label"].strip():
            raise ValueError("Each model trip needs a nonempty label")
        paths = trip.get("paths")
        if not isinstance(paths, list) or not paths:
            raise ValueError(f"No sampled paths for {trip['label']}")
        samples = []
        for path in paths:
            points = np.asarray(path)
            if (points.ndim != 2 or points.shape[1] != 2 or len(points) < 2
                    or not np.issubdtype(points.dtype, np.integer)
                    or not is_walkable_path(mask, points)):
                raise ValueError(f"Invalid walkable model path for {trip['label']}")
            # Merge collinear steps only. SVG connects consecutive turns with straight lines.
            vertices = turns(points).tolist()
            if vertices[0] == vertices[-1]:
                raise ValueError(f"Model trip {trip['label']} has identical endpoints")
            if samples and (vertices[0], vertices[-1]) != (samples[0][0], samples[0][-1]):
                raise ValueError(f"Samples for {trip['label']} must share endpoints")
            samples.append(vertices)
        packed.append({"label": trip["label"], "paths": samples})
    return packed


def build(source, output, *, renderer="pdftoppm", scale=4, model_examples=None):
    mask = walkable_mask(source, scale=scale, pdftoppm=renderer)
    left, top, right, bottom = PLAN_RECT
    crop = (floor(left*scale), floor(top*scale), ceil(right*scale), ceil(bottom*scale))
    with TemporaryDirectory(prefix="campus-plan-") as directory:
        prefix = Path(directory) / "plan"
        subprocess.run([str(renderer), "-f", "1", "-l", "1", "-singlefile", "-r",
                        str(72*scale), "-png", str(source), str(prefix)], check=True)
        with Image.open(prefix.with_suffix(".png")) as page:
            if page.size != (mask.shape[1], mask.shape[0]):
                raise ValueError("Vector mask and rendered page dimensions differ")
            base = page.convert("RGB").crop(crop)
            key = page.crop((round(578*scale), round(81*scale),
                             round(832*scale), round(556*scale))).convert("RGB")
    mask = mask[crop[1]:crop[3], crop[0]:crop[2]]
    def map_point(xy):
        return xy[0]*scale - crop[0] - .5, xy[1]*scale - crop[1] - .5

    start, end = [snap(mask, map_point(p), radius=3*scale)
                  for p in (GATE_APPROACH, DORMITORY_APPROACH)]
    if start is None or end is None or not route(mask, start, end):
        raise ValueError("Expected a connected route from the Main Gate approach to the dormitories")
    example = {"start": start, "end": end, "label": "Main Gate approach to the student dormitories"}
    trips = (_embedded_examples(output) if model_examples is None else
             json.loads(Path(model_examples).read_text(encoding="utf-8")))
    model_routes = _pack_examples(trips, mask)
    tokens = {"__BASEMAP_DATA_URL__": data_url(base, "JPEG", quality=87, optimize=True),
              "__LEGEND_DATA_URL__": data_url(key, "PNG", optimize=True),
              "__WALKABLE_MASK_DATA_URL__": data_url(Image.fromarray(mask), "PNG", optimize=True),
              "__EXAMPLE_POINTS__": json.dumps(example),
              "__MODEL_EXAMPLES__": json.dumps(model_routes, separators=(",", ":")).replace("<", "\\u003c")}
    html = Path(__file__).with_name("walkway_viewer.html").read_text(encoding="utf-8")
    for token, value in tokens.items():
        if html.count(token) != 1:
            raise ValueError("Missing or repeated viewer placeholder " + token)
        html = html.replace(token, value)
    Path(output).write_text(html, encoding="utf-8")
    _, sizes = components(mask)
    return {"map_pixels": [mask.shape[1], mask.shape[0]], "walkable_pixels": int(mask.sum()),
            "connected_regions": len(sizes) - 1, "largest_region_fraction": float(sizes.max()/mask.sum()),
            "pixels_per_drawing_point": scale, "crop_in_page_pixels": crop, "example": example,
            "model_trips": len(model_routes), "model_samples": sum(len(e["paths"]) for e in model_routes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pdftoppm", default="pdftoppm", help="Poppler pdftoppm executable")
    parser.add_argument("--model-examples", type=Path,
                        help="JSON of sampled model trips in cropped viewer pixels; defaults to existing embedded trips")
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output, renderer=args.pdftoppm, model_examples=args.model_examples), indent=2))
