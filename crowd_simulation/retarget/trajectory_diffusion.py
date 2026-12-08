"""Endpoint-conditioned DDPM for pedestrian XY bridges with deterministic DDIM sampling."""

import math

import torch
from torch import nn


def _frame(starts, goals):
    delta = goals - starts
    distance = delta.norm(dim=-1)
    direction = delta / distance[:, None]
    normal = torch.stack((-direction[:, 1], direction[:, 0]), dim=1)
    return distance, direction, normal


def _residuals(paths):
    starts, goals = paths[:, 0], paths[:, -1]
    distance, direction, normal = _frame(starts, goals)
    fractions = torch.linspace(0, 1, paths.shape[1], device=paths.device)[1:-1]
    linear = starts[:, None] + fractions[None, :, None] * (goals - starts)[:, None]
    residual = (paths[:, 1:-1] - linear) / distance[:, None, None]
    local = torch.stack(((residual * direction[:, None]).sum(-1),
                         (residual * normal[:, None]).sum(-1)), dim=-1)
    return local, distance


class BridgeDiffusion(nn.Module):
    conditions_on_guide = False

    def __init__(self, window, hidden=128, diffusion_steps=64):
        super().__init__()
        self.window = window
        self.diffusion_steps = diffusion_steps
        width = 2 * (window - 2)
        inputs = width + 17 + (width if self.conditions_on_guide else 0)
        self.denoiser = nn.Sequential(nn.Linear(inputs, hidden), nn.SiLU(),
                                      nn.Linear(hidden, hidden), nn.SiLU(), nn.Linear(hidden, width))
        # Cumulative cosine noise schedule indexed from clean (0) to almost pure noise.
        times = torch.linspace(0, 1, diffusion_steps + 1)
        curve = torch.cos((times + .008) / 1.008 * math.pi / 2).square()
        self.register_buffer("alpha_bar", (curve / curve[0]).clamp_min(1e-4))
        self.register_buffer("frequencies", 2 ** torch.arange(8, dtype=torch.float) * math.pi)
        self.register_buffer("residual_mean", torch.zeros(1, window - 2, 2))
        self.register_buffer("residual_scale", torch.ones(1, 1, 2))
        self.register_buffer("log_distance_mean", torch.zeros(()))
        self.register_buffer("log_distance_scale", torch.ones(()))

    def forward(self, noisy, ticks, distance, guide=None):
        angles = ticks[:, None] / self.diffusion_steps * self.frequencies
        scale = ((distance.log() - self.log_distance_mean) / self.log_distance_scale).clamp(-4, 4)
        features = torch.cat((noisy.flatten(1), angles.sin(), angles.cos(), scale[:, None]), dim=1)
        if self.conditions_on_guide:
            if guide is None:
                raise ValueError("Campus diffusion needs a walkable reference route")
            features = torch.cat((features, guide.flatten(1)), dim=1)
        return self.denoiser(features).reshape_as(noisy)


class CampusBridgeDiffusion(BridgeDiffusion):
    """Generate offsets from a reference route, conditioning on its shape at each step."""

    conditions_on_guide = True

    @classmethod
    def from_public(cls, pretrained):
        if not isinstance(pretrained, BridgeDiffusion) or pretrained.conditions_on_guide:
            raise ValueError("Expected a pretrained endpoint-only BridgeDiffusion")
        model = cls(pretrained.window, pretrained.denoiser[0].out_features, pretrained.diffusion_steps)
        state = pretrained.state_dict()
        first = state["denoiser.0.weight"]
        extra = model.denoiser[0].in_features - first.shape[1]
        state["denoiser.0.weight"] = nn.functional.pad(first, (0, extra))
        model.load_state_dict(state)
        return model


def fit(paths, *, epochs=30, seed=17, device="cpu", batch_size=256, min_chord=.25, hidden=128):
    """Fit a velocity-parameterized Gaussian DDPM on [N,T,2] metric track windows."""
    return _fit(paths, epochs, seed, device, batch_size, min_chord, hidden=hidden)


def fit_campus(paths, guides, pretrained, *, epochs=30, seed=17, device="cpu", batch_size=256,
               min_chord=.25):
    """Fine-tune a public bridge on paired target walks and independently computed map routes.

    Both arrays use [N,T,2] in the same drawing units. A guide is available at inference
    from its endpoints and campus geometry. Only the target contains the chosen walk.
    """
    if not isinstance(pretrained, BridgeDiffusion) or pretrained.conditions_on_guide:
        raise ValueError("Expected a pretrained endpoint-only BridgeDiffusion")
    if guides is None:
        raise ValueError("Campus diffusion needs a walkable reference route")
    return _fit(paths, epochs, seed, device, batch_size, min_chord, guides, pretrained)


def _fit(paths, epochs, seed, device, batch_size, min_chord, guides=None, pretrained=None, hidden=128):
    if epochs < 1 or batch_size < 1 or not math.isfinite(min_chord) or min_chord <= 0:
        raise ValueError("epochs, batch size and minimum chord must be positive")
    paths = torch.as_tensor(paths, device=device, dtype=torch.float32).detach()
    if paths.ndim != 3 or paths.shape[1] < 3 or paths.shape[2] != 2:
        raise ValueError("expected track windows with shape [N,T,2], T >= 3")
    if not paths.isfinite().all():
        raise ValueError("training coordinates must be finite")
    usable = (paths[:, -1] - paths[:, 0]).norm(dim=1) >= min_chord
    local, distances = _residuals(paths[usable])
    if len(local) == 0:
        raise ValueError("no training paths meet the minimum endpoint separation")
    # In the campus model the clean training target is the offset from the guide.
    # Geometry enters twice: as the reference for reconstruction and as an explicit
    # input to the denoiser, so it can learn where offsets vary with route shape.
    guide_shape = None
    if guides is not None:
        guides = torch.as_tensor(guides, device=device, dtype=paths.dtype).detach()
        if guides.shape != paths.shape or paths.shape[1] != pretrained.window:
            raise ValueError("Guide and target shapes must match the pretrained window")
        if not guides.isfinite().all():
            raise ValueError("Guide coordinates must be finite")
        if not torch.allclose(paths[:, (0, -1)], guides[:, (0, -1)], rtol=0, atol=1e-4):
            raise ValueError("Each guide must share the target endpoints")
        guide_shape, _ = _residuals(guides[usable])
        local = local - guide_shape
    # Initialize parameters on CPU without changing the caller's RNG state.
    with torch.random.fork_rng(devices=[]):
        torch.default_generator.manual_seed(seed)
        model = (BridgeDiffusion(paths.shape[1], hidden=hidden) if pretrained is None
                 else CampusBridgeDiffusion.from_public(pretrained)).to(device)
    model.residual_mean.copy_(local.mean(0, keepdim=True))
    model.residual_scale.copy_((local - model.residual_mean).square().mean((0, 1), keepdim=True)
                               .sqrt().clamp_min(.005))
    model.log_distance_mean.copy_(distances.log().mean())
    model.log_distance_scale.copy_(distances.log().std(unbiased=False).clamp_min(.1))
    clean = (local - model.residual_mean) / model.residual_scale
    rng = torch.Generator(device=paths.device).manual_seed(seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.001, weight_decay=.0001)
    losses, noise_losses = [], []
    for _ in range(epochs):
        loss_sum = torch.zeros((), device=paths.device)
        noise_sum = torch.zeros_like(loss_sum)
        for indices in torch.randperm(len(clean), device=paths.device, generator=rng).split(batch_size):
            batch = clean[indices]
            ticks = torch.randint(1, model.diffusion_steps + 1, (len(batch),),
                                  device=paths.device, generator=rng)
            noise = torch.randn(batch.shape, device=paths.device, generator=rng)
            alpha = model.alpha_bar[ticks, None, None]
            noisy = alpha.sqrt() * batch + (1 - alpha).sqrt() * noise
            # An orthogonal rotation of the clean/noise pair keeps the target
            # well-scaled even at the nearly pure-noise end of the schedule.
            target = alpha.sqrt() * noise - (1 - alpha).sqrt() * batch
            velocity = model(noisy, ticks, distances[indices],
                             None if guide_shape is None else guide_shape[indices])
            loss = nn.functional.mse_loss(velocity, target)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            loss_sum += loss.detach() * len(batch)
            noise_sum += (alpha * (velocity.detach() - target).square()).mean() * len(batch)
        losses.append(loss_sum.item() / len(clean))
        noise_losses.append(noise_sum.item() / len(clean))
    model.eval()
    return model, {"seed": seed, "epochs": epochs, "training_windows": len(clean),
                   "excluded_short_chord": len(paths) - len(clean), "min_chord": min_chord,
                   "parameters": sum(p.numel() for p in model.parameters()),
                   "epoch_velocity_mse": losses, "epoch_noise_mse": noise_losses}


@torch.inference_mode()
def sample(model, starts, goals, *, draws=16, steps=16, seed=73, conditioning_distance=None):
    """Draw [N,draws,T,2] futures conditional on BOTH endpoints; XY returns in input units."""
    if model.conditions_on_guide:
        raise ValueError("Use sample_campus with the walkable reference route")
    return _sample(model, starts, goals, draws, steps, seed, conditioning_distance)


@torch.inference_mode()
def sample_campus(model, guides, *, draws=16, steps=16, seed=73, route_options=None):
    """Generate raw XY proposals around [N,T,2] map guides.

    Optional [N,B,T,2] feasible routes must use the same endpoints and sampling
    fractions as the guides. In the final half of the noise schedule, blend each
    clean estimate halfway toward its closest route by mean XY distance. Raw
    outputs still need a legality check, including between adjacent positions.
    """
    if not isinstance(model, CampusBridgeDiffusion):
        raise ValueError("Expected a fine-tuned CampusBridgeDiffusion")
    guides = torch.as_tensor(guides, device=model.alpha_bar.device, dtype=torch.float32)
    if guides.ndim != 3 or guides.shape[1:] != (model.window, 2) or not len(guides):
        raise ValueError("Expected nonempty [N,T,2] guides with the trained window length")
    if not guides.isfinite().all():
        raise ValueError("Guide coordinates must be finite")
    return _sample(model, guides[:, 0], guides[:, -1], draws, steps, seed, None, guides, route_options)


def _sample(model, starts, goals, draws, steps, seed, conditioning_distance, guides=None, route_options=None):
    if draws < 1 or not 1 <= steps <= model.diffusion_steps:
        raise ValueError("draws must be positive and DDIM steps within the training schedule")
    device = model.alpha_bar.device
    starts, goals = [torch.as_tensor(v, device=device, dtype=torch.float32) for v in (starts, goals)]
    if starts.ndim != 2 or starts.shape[1] != 2 or starts.shape != goals.shape or not len(starts):
        raise ValueError("starts and goals must have matching nonempty [N,2] shape")
    if not starts.isfinite().all() or not goals.isfinite().all() or ((goals - starts).norm(dim=1) < 1e-6).any():
        raise ValueError("endpoints must be finite and distinct")
    d, direction, normal = _frame(starts, goals)
    condition = d if conditioning_distance is None else torch.as_tensor(
        conditioning_distance, device=device, dtype=d.dtype).expand_as(d)
    if not condition.isfinite().all() or (condition <= 0).any():
        raise ValueError("conditioning distance must be finite and positive")
    condition = condition.repeat_interleave(draws)
    guide_shape = None if guides is None else _residuals(guides)[0].repeat_interleave(draws, dim=0)
    if route_options is not None:
        options = torch.as_tensor(route_options, device=device, dtype=starts.dtype)
        if (options.ndim != 4 or options.shape[0] != len(guides) or not options.shape[1]
                or options.shape[2:] != guides.shape[1:]):
            raise ValueError("Expected route options shaped [N,B,T,2] with at least one route per guide")
        if not options.isfinite().all():
            raise ValueError("Route options must have finite coordinates")
        if not torch.allclose(options[:, :, (0, -1)], guides[:, None, (0, -1)], rtol=0, atol=1e-4):
            raise ValueError("Every route option must share its guide endpoints")
        # Express options in the same guide-relative chord frame as the generated offsets.
        delta = (options[:, :, 1:-1] - guides[:, None, 1:-1]) / d[:, None, None, None]
        local = torch.stack(((delta * direction[:, None, None]).sum(-1),
                             (delta * normal[:, None, None]).sum(-1)), dim=-1)
        normalized_options = (local - model.residual_mean) / model.residual_scale
        batch_ids = torch.arange(len(starts), device=device)[:, None]
    rng = torch.Generator(device=device).manual_seed(seed)
    noisy = torch.randn((len(condition), model.window - 2, 2), device=device, generator=rng)
    times = torch.linspace(model.diffusion_steps, 0, steps + 1).round().long().tolist()
    for t, prev in zip(times, times[1:]):
        ticks = torch.full((len(condition),), t, device=device)
        velocity = model(noisy, ticks, condition, guide_shape)
        alpha, next_alpha = model.alpha_bar[t], model.alpha_bar[prev]
        clean = (alpha.sqrt() * noisy - (1 - alpha).sqrt() * velocity).clamp(-4, 4)
        if route_options is not None and prev < model.diffusion_steps / 2:
            # Undo the unequal axis scales before choosing by mean XY distance.
            # Rotation and per-trip chord length leave the nearest option unchanged.
            difference = clean.reshape(len(starts), draws, 1, model.window-2, 2) - normalized_options[:, None]
            errors = (difference * model.residual_scale).norm(dim=-1).mean(dim=-1)
            nearest = normalized_options[batch_ids, errors.argmin(dim=-1)]
            clean = torch.lerp(clean, nearest.reshape_as(clean), .5)
        # Recompute the DDIM direction after clipping the clean signal estimate.
        noise = (noisy - alpha.sqrt() * clean) / (1 - alpha).sqrt()
        noisy = next_alpha.sqrt() * clean + (1 - next_alpha).sqrt() * noise
    local = (noisy * model.residual_scale + model.residual_mean).reshape(len(starts), draws, -1, 2)
    fractions = torch.linspace(0, 1, model.window, device=device)[1:-1]
    reference = (starts[:, None, None, :] + (goals - starts)[:, None, None, :] * fractions[None, None, :, None]
                 if guides is None else guides[:, None, 1:-1, :])
    offset = local[..., :1] * direction[:, None, None] + local[..., 1:] * normal[:, None, None]
    inside = reference + d[:, None, None, None] * offset
    return torch.cat((starts[:, None, None].expand(-1, draws, 1, -1), inside,
                      goals[:, None, None].expand(-1, draws, 1, -1)), dim=2)
