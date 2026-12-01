import os
from pathlib import Path
import shutil
import unittest

try:
    from crowd_simulation.retarget.walkway_paint import _mask_pdf, walkable_mask
except ModuleNotFoundError as exc:
    if exc.name not in {"numpy", "PIL"}:
        raise
    walkable_mask = None


@unittest.skipIf(walkable_mask is None, "map extraction uses NumPy and Pillow")
class WalkwayPaintTest(unittest.TestCase):
    def test_rejects_a_different_map_edition(self):
        with self.assertRaisesRegex(ValueError, "2022"):
            _mask_pdf(b"%PDF-1.4\n")

    def test_paving_and_obstacles_on_official_map(self):
        source = Path(os.environ.get("SABANCI_MAP_PDF",
                                     Path.home() / "Desktop" / "Sabancı Map" / "campus_map.pdf"))
        renderer = os.environ.get("PDFTOPPM") or shutil.which("pdftoppm")
        if not source.is_file() or not renderer:
            self.skipTest("Set SABANCI_MAP_PDF and PDFTOPPM to test the original artwork")
        mask = walkable_mask(source, 4, pdftoppm=renderer)
        self.assertEqual(mask.shape, (2382, 3368))
        # Gate apron, north lake road, dorm roundabout, both FASS forks and an
        # Art Studios approach where the original number badge obscures the paving.
        for x, y in [(164.5, 432.75), (252.75, 150.5), (415.25, 336.25),
                     (282.25, 405), (324.875, 399.25), (298.5, 436.4),
                     (161, 431), (50.5, 230)]:
            with self.subTest(walkable=(x, y)):
                self.assertTrue(mask[int(y * 4), int(x * 4)])
        # SUNUM roof, FASS roof, lawn, lake, football field, tan lakeside strip,
        # motorway divider and legend.
        for x, y in [(352, 428), (295, 394), (298, 345), (228, 217),
                     (310, 210), (274.5, 179.25), (115.25, 453.75), (610, 350)]:
            with self.subTest(obstacle=(x, y)):
                self.assertFalse(mask[int(y * 4), int(x * 4)])

        # Grey surfaces beyond Gate 9: the outer gate apron, the northwest
        # approach and all three strips of the long road at two cross sections.
        for x, y in [(144, 444), (39, 230), (83, 400), (93, 400), (111, 400),
                     (165, 555), (175, 555), (205, 555)]:
            with self.subTest(outside_campus=(x, y)):
                self.assertFalse(mask[int(y * 4), int(x * 4)])
