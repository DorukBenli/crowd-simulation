import unittest
from experiments.v2.volume import COUNTS, reconcile


class Volume(unittest.TestCase):
    def test_partitions_and_edges(self):
        cell = dict(cell_id="x", seed=17, method="B2", train_arm="A", eval_arm="B",
                    prediction_sha256="same", vol_real_active_in_r_device_days=1,
                    vol_sim_active_in_r_device_days=1, vol_ratio_device_minutes=.5,
                    vol_ratio_primary_window_count=2)
        metrics = {k: dict(prediction_sha256="same", real_support=r, sim_support=s)
                   for k,r,s in zip(COUNTS.values(), (10,2,1,1), (5,4,3,1))}
        row = reconcile(cell, metrics)
        self.assertEqual((row["device_minutes_flag"], row["windows_flag"]), ("ok","ok"))
        metrics[COUNTS["internal"]]["sim_support"] = 2
        with self.assertRaisesRegex(ValueError, "partition"):
            reconcile(cell, metrics)
