import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("torch"), "optional PyTorch")
class BridgeDiffusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import fit

        cls.previous_threads = torch.get_num_threads()
        torch.set_num_threads(1)
        f = torch.linspace(0, 1, 9)
        shapes = torch.linspace(-.2, .2, 20)
        curves = torch.stack([torch.stack((2 * f, c * (torch.pi * f).sin()), dim=-1) for c in shapes])
        cls.model, cls.training = fit(torch.cat((curves, curves[:1] * 0)), epochs=3, batch_size=8)

    @classmethod
    def tearDownClass(cls):
        import torch
        torch.set_num_threads(cls.previous_threads)

    def test_seeded_draws_are_distinct_and_anchored(self):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import sample

        starts, goals = [[2., 5.]], [[5., 7.]]
        paths = sample(self.model, starts, goals, seed=5, draws=3, steps=3)
        self.assertEqual(tuple(paths.shape), (1, 3, 9, 2))
        self.assertEqual(self.training["training_windows"], 20)
        self.assertEqual(self.training["excluded_short_chord"], 1)
        self.assertTrue(paths.isfinite().all())
        self.assertTrue(torch.equal(paths, sample(self.model, starts, goals, seed=5, draws=3, steps=3)))
        self.assertFalse(torch.equal(paths[:, 0], paths[:, 1]))
        self.assertTrue((paths[:, :, 0] == torch.tensor(starts)).all())
        self.assertTrue((paths[:, :, -1] == torch.tensor(goals)).all())

    def test_chart_coordinates_transform_with_scene(self):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import sample

        points = sample(self.model, [[0, 0]], [[2, 0]], seed=7, draws=3, steps=3)
        # Rotate by 90 degrees, scale by 5 and translate. Condition stays at two metres.
        rotated = torch.stack((-points[..., 1], points[..., 0]), dim=-1) * 5 + torch.tensor([1, 3])
        second = sample(self.model, [[1, 3]], [[1, 13]], conditioning_distance=[2],
                        seed=7, draws=3, steps=3)
        torch.testing.assert_close(second, rotated)

    def test_unsupported_training_and_sampling_inputs(self):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import fit, sample

        with self.assertRaisesRegex(ValueError, "minimum endpoint"):
            fit(torch.zeros(3, 9, 2))
        with self.assertRaisesRegex(ValueError, "distinct"):
            sample(self.model, [[0, 0]], [[0, 0]])
        with self.assertRaisesRegex(ValueError, "conditioning distance"):
            sample(self.model, [[0, 0]], [[1, 0]], conditioning_distance=-1)

    def test_campus_warm_start_conditions_on_geometry_and_reloads(self):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import CampusBridgeDiffusion, fit_campus, sample_campus

        f = torch.linspace(0, 1, self.model.window)
        arch = (torch.pi * f).sin()
        arch[[0, -1]] = 0
        guides = torch.stack([torch.stack((10*f, sign*2*arch), dim=1) for sign in [-1., 1.]])
        trained_targets = guides.clone()
        trained_targets[:, :, 1] += .4 * arch.square()
        clean = torch.zeros(1, self.model.window-2, 2)
        guide_input = torch.ones_like(clean)
        t, d = torch.tensor([20]), torch.tensor([10.])
        warm = CampusBridgeDiffusion.from_public(self.model)
        # A legacy checkpoint contributes every original weight with zero added guide weights.
        torch.testing.assert_close(warm(clean, t, d, guide_input), self.model(clean, t, d))
        original = self.model.denoiser[0].weight.detach().clone()
        adapted, info = fit_campus(trained_targets, guides, self.model, epochs=4, batch_size=2, seed=11)
        self.assertEqual(info["training_windows"], 2)
        torch.testing.assert_close(self.model.denoiser[0].weight, original)
        # This compares the denoiser directly, isolating learned conditioning from adding the guide back.
        self.assertFalse(torch.equal(adapted(clean, t, d, guide_input), adapted(clean, t, d, -guide_input)))
        restored = CampusBridgeDiffusion(self.model.window)
        restored.load_state_dict(adapted.state_dict())
        paths = sample_campus(adapted, guides, seed=37, draws=3, steps=4)
        torch.testing.assert_close(paths, sample_campus(restored, guides, seed=37, draws=3, steps=4))
        self.assertEqual(tuple(paths.shape), (2, 3, self.model.window, 2))
        self.assertTrue(torch.equal(paths[:, :, (0, -1)], guides[:, None, (0, -1)].expand(-1, 3, -1, -1)))
        self.assertFalse(torch.equal(paths[0, 0], paths[0, 1]))
        with self.assertRaisesRegex(ValueError, "share the target endpoints"):
            fit_campus(trained_targets, guides + 1, self.model, epochs=1)
        with self.assertRaisesRegex(ValueError, "distinct"):
            sample_campus(restored, torch.zeros_like(guides))

    def test_optional_route_bank_softly_guides_each_draw(self):
        import torch
        from crowd_simulation.retarget.trajectory_diffusion import CampusBridgeDiffusion, sample_campus

        model = CampusBridgeDiffusion.from_public(self.model).eval()
        x = torch.linspace(0, 5, self.model.window)
        guides = torch.stack((x, torch.zeros_like(x)), dim=-1)[None]
        route = guides.clone()
        route[0, 1:-1, 1] = 2 * (torch.pi * x[1:-1] / x[-1]).sin()
        bank = route[:, None]
        args = dict(draws=4, steps=1, seed=7)
        free = sample_campus(model, guides, **args)
        guided = sample_campus(model, guides, route_options=bank, **args)
        # With one denoising step, soft guidance must land exactly halfway between the
        # unconstrained draw and the option, also proving this is not a final hard snap.
        torch.testing.assert_close(guided, (free + bank) * .5)
        self.assertFalse(torch.equal(guided[:, 0], guided[:, 1]))
        torch.testing.assert_close(guided, sample_campus(model, guides, route_options=bank, **args))
        torch.testing.assert_close(free, sample_campus(model, guides, route_options=None, **args))
        alternatives = free[:, (0, -1)]
        distances = (free[:, :, None] - alternatives[:, None]).norm(dim=-1).mean(dim=-1)
        nearest = alternatives[0, distances[0].argmin(dim=1)]
        branched = sample_campus(model, guides, route_options=alternatives, **args)
        torch.testing.assert_close(branched, (free + nearest) * .5)
        long_run = dict(draws=4, steps=8, seed=10)
        unguided = sample_campus(model, guides, **long_run)
        guided = sample_campus(model, guides, route_options=bank, **long_run)
        self.assertLess((guided - bank).norm(dim=-1).mean(), (unguided - bank).norm(dim=-1).mean())
        torch.testing.assert_close(guided[:, :, (0, -1)], unguided[:, :, (0, -1)])
        with self.assertRaisesRegex(ValueError, "share its guide endpoints"):
            sample_campus(model, guides, route_options=bank + 1, **args)
        with self.assertRaisesRegex(ValueError, "at least one route"):
            sample_campus(model, guides, route_options=bank[:, :0], **args)
        with self.assertRaisesRegex(ValueError, "finite coordinates"):
            sample_campus(model, guides, route_options=bank * float("nan"), **args)
