import importlib.util
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional public trajectory loader uses NumPy")
class PedestrianTracksTest(unittest.TestCase):
    def test_resampling_breaks_at_missing_frame_and_new_person(self):
        import numpy as np
        from crowd_simulation.retarget.pedestrian_tracks import trajectory_windows

        rows = np.array([(person, frame, frame * 10, 0)
                         for person, frames in [(2, range(16, 28)), (1, range(14)),
                                                (1, range(15, 27))] for frame in frames])
        paths = trajectory_windows(rows[::-1], 3)
        self.assertEqual(len(paths), 1)
        np.testing.assert_allclose(paths[0][:, 0], [0, 0.64, 1.28])

    def test_nonoverlap_and_stationary_exclusion(self):
        import numpy as np
        from crowd_simulation.retarget.pedestrian_tracks import trajectory_windows

        moving = [(1, n, n * 10, 0) for n in range(28)]
        stationary = [(2, n, 10, 20) for n in range(28)]
        a, b = trajectory_windows(np.array(moving + stationary), 3)
        self.assertLess(a[-1, 0], b[0, 0])

    def test_corrupt_archive_stops_before_parsing(self):
        from crowd_simulation.retarget.pedestrian_tracks import _cached_archive

        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            (directory / "scene_trajectories_txt.zip").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                _cached_archive(directory, "scene", "0" * 64, download=False)
