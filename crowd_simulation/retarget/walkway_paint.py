"""Recover the two grey circulation fills from the 2022 Sabancı site-plan artwork."""

from hashlib import sha256
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zlib

import numpy as np
from PIL import Image


PAGE_SIZE = (841.89, 595.276)
PLAN_RECT = (30.611, 83.700, 564.869, 563.666)  # left, top, right, bottom in PDF points
SOURCE_SHA256 = "217ce30c33ae6f783a4b4b11ef8dfd3f5c6d903a592d1ee2ce33996dbe07f24c"
PAVING = {(0.843, 0.835, 0.82), (0.933, 0.91, 0.894)}
# Top-left PDF coordinates. The campus is east of this line. It follows the
# inside edge of the exterior road at the northwest fork, crosses the Main Gate
# at its wings and gatehouse, and runs through grass between those openings.
CAMPUS_WEST_EDGE = ((44, PLAN_RECT[1]), (41.4, 225), (47.5, 245), (126, 400),
                    (134, 418), (152.6, 436), (173, 452), (220, PLAN_RECT[3]))
# The five roof colours, dark building relief, lake and sports field can obscure paving.
OBSTACLES = {(0.416, 0.471, 0.675), (0.286, 0.686, 0.792), (0.737, 0.353, 0.525),
             (0.961, 0.631, 0.435), (0.988, 0.878, 0.392), (0.337, 0.333, 0.329),
             (0.529, 0.741, 0.749), (0.502, 0.675, 0.502)}


def _page_paint(source):
    # This is a palette extraction for one fingerprinted illustration. Use its page
    # object and ordered Flate streams; other PDFs may encode paths completely differently.
    if sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("The walkway palette is calibrated to the 2022 Sabancı map PDF")
    objects = dict(re.findall(rb"(?:^|[\r\n])(\d+) 0 obj\s*(.*?)\s*endobj", source, re.S))
    refs = re.search(rb"/Contents\[([^]]+)\]", objects[b"6"])[1]
    commands = []
    for number in re.findall(rb"(\d+) 0 R", refs):
        obj = objects[number]
        data = re.split(rb"stream\r?\n", obj, maxsplit=1)[1]
        length = int(re.search(rb"/Length (\d+)", obj)[1])
        commands.append(zlib.decompress(data[:length]))
    content = b"".join(commands)
    # A white frame with one rectangular opening ends the map artwork. Everything
    # thereafter (including numbered symbols and the legend) is annotation.
    content = content[:content.index(b"0 0 837.918 595.275 re")]
    content = re.sub(rb"/Layer /MC0 BDC|/CS\d+ cs|/GS\d+ gs|/Im\d+ Do", b"", content)

    def repaint(match):
        color = tuple(map(float, match[1].split()))
        if color in PAVING:
            return b"/On gs 0 g"
        if color in OBSTACLES:
            return b"/On gs 1 g"
        return b"/Off gs"

    content = re.sub(rb"((?:[0-9.]+\s+){1,4})scn", repaint, content)
    return b"30.611 31.610 534.258 479.966 re W n\n/Off gs\n" + content


def _mask_pdf(source):
    """Retain original drawing order, clipping, compound polygons and Bézier curves."""
    compressed = zlib.compress(_page_paint(source))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 841.89 595.276] /Contents 4 0 R "
        b"/Resources << /ExtGState << /On << /ca 1 >> /Off << /ca 0 >> >> >> >>",
        b"<< /Filter /FlateDecode /Length %d >>\nstream\n" % len(compressed)
        + compressed + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(b"%d 0 obj\n" % index + obj + b"\nendobj\n")
    xref = len(output)
    output.extend(b"xref\n0 5\n0000000000 65535 f \n")
    for offset in offsets:
        output.extend(b"%010d 00000 n \n" % offset)
    output.extend(b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref)
    return bytes(output)


def walkable_mask(pdf_path, scale=4, *, pdftoppm=None):
    """Return the on-campus paving in full-page coordinates, at pixels per PDF point."""
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Scale must be positive and finite")
    executable = pdftoppm or shutil.which("pdftoppm")
    if not executable:
        raise FileNotFoundError("Supply pdftoppm or add Poppler to PATH")
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        mask_file = scratch / "paint.pdf"
        mask_file.write_bytes(_mask_pdf(Path(pdf_path).read_bytes()))
        subprocess.run([str(executable), "-r", str(scale * 72), "-singlefile", "-gray",
                        str(mask_file), str(scratch / "paint")], check=True, capture_output=True)
        with Image.open(scratch / "paint.pgm") as image:
            pixels = np.array(image)
            image.close()  # Release Pillow's PGM memory map before deleting on Windows.
        mask = pixels < 128
        edge_x, edge_y = zip(*CAMPUS_WEST_EDGE)
        row_centres = (np.arange(mask.shape[0]) + 0.5) / scale
        west_edge = np.interp(row_centres, edge_y, edge_x)
        column_centres = (np.arange(mask.shape[1]) + 0.5) / scale
        mask &= column_centres >= west_edge[:, None]
        return mask
