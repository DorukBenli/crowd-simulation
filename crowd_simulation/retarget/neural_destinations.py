"""Train a conditional categorical generator for the next Wi-Fi building prefix."""

import argparse
from array import array
from collections import Counter, deque
from functools import lru_cache
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter, perf_counter_ns

from crowd_simulation import PROJECT_ROOT

from .online_replay import (
    LinkedStateDataset, NextAssociation, PIPELINE, is_adjacent, load_starts,
    parse_ap_name, read_json, scores, week_split,
)


@lru_cache(maxsize=8192)
def building_prefix(ap):
    return parse_ap_name(ap)["building"]


def examples(streams, max_gap):
    """A prefix ends at the forecast origin. Unobserved gaps and ties reset history."""
    for stream in streams.values():
        previous = None
        history = deque(maxlen=3)
        for minute, ap in sorted(stream.items()):
            if ap is None or not is_adjacent(previous, minute, max_gap):
                history.clear()
            if ap is not None:
                destination = building_prefix(ap)
                if history:
                    yield tuple(history), (previous % 1440) // 60, (previous // 1440 - 1) % 7, destination
                history.append(destination)
            previous = minute


def tensor_rows(streams, max_gap, inputs, targets):
    import torch
    # Slots 0..2 are building history (0 = pad, 1 = unseen). Time slots use
    # disjoint embedding indices. Only the first five columns enter the network.
    rows = array("q")
    edge_counts = Counter()
    for history, hour, weekday, destination in examples(streams, max_gap):
        rows.extend([0] * (3 - len(history)))
        rows.extend(inputs.get(place, 1) for place in history)
        rows.extend((len(inputs) + 2 + hour, len(inputs) + 26 + weekday,
                     targets.get(destination, 0), history[-1] != destination))
        edge_counts[history[-1], destination] += 1
    if not rows:
        raise ValueError("No qualifying transitions in this partition")
    return torch.frombuffer(rows, dtype=torch.int64).reshape(-1, 7), edge_counts


def make_network(inputs, targets, markov):
    import torch
    from torch import nn

    vocab = [None, *targets]
    base = [[markov.probability(source, target)[1] for target in vocab]
            for source in [None, None, *inputs]]

    class DestinationModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.register_buffer("log_prior", torch.tensor(base).log())
            self.embedding = nn.Embedding(len(inputs) + 33, 12, padding_idx=0)
            self.correction = nn.Sequential(nn.Flatten(), nn.Linear(60, 48), nn.ReLU(),
                                            nn.Linear(48, len(vocab)))
            # Start at the fitted Markov baseline and learn changes in its log odds.
            nn.init.zeros_(self.correction[-1].weight)
            nn.init.zeros_(self.correction[-1].bias)

        def forward(self, features):
            return self.log_prior[features[:, 2]] + self.correction(self.embedding(features))

    return DestinationModel()


def evaluate(network, rows, origin_labels, seed):
    import torch
    metrics = {scope: Counter() for scope in ("all", "changed")}
    sampling = torch.Generator().manual_seed(seed)
    with torch.inference_mode():
        for chunk in rows.split(4096):
            labels = chunk[:, 5]
            log_p = network(chunk[:, :5]).log_softmax(1)
            # The pooled unknown class has likelihood, but cannot be an exact place hit.
            probabilities = log_p.exp()
            ranked = log_p[:, 1:].argsort(descending=True, stable=True) + 1
            sorted_mass = probabilities.gather(1, ranked).double()
            in_set90 = sorted_mass.cumsum(1) - sorted_mass < 0.90
            in_set90_hits = (in_set90 & (ranked == labels[:, None])).any(1)
            losses = -log_p.gather(1, labels[:, None]).flatten()
            generated = torch.multinomial(probabilities, 1, generator=sampling).flatten()
            known_changes = (generated != 0) & (generated != origin_labels[chunk[:, 2]])
            for scope, selected in (("all", torch.ones_like(labels, dtype=torch.bool)),
                                    ("changed", chunk[:, 6].bool())):
                metrics[scope].update(events=int(selected.sum()),
                                      first=int(((ranked[:, 0] == labels) & selected).sum()),
                                      top=int(((ranked[:, :3] == labels[:, None]).any(1) & selected).sum()),
                                      set_hits=int((in_set90_hits & selected).sum()),
                                      set_sizes=int(in_set90[selected].sum()),
                                      nll=float(losses[selected].double().sum()),
                                      sampled_change=int((known_changes & selected).sum()),
                                      sampled_unknown=int(((generated == 0) & selected).sum()))
    result = {}
    for scope, counts in metrics.items():
        n = counts["events"]
        result[scope] = {"events": n}
        if n:
            result[scope].update(top1=counts["first"] / n, top3=counts["top"] / n,
                                 nll_nats=counts["nll"] / n, set90_coverage=counts["set_hits"] / n,
                                 set90_mean_named_targets=counts["set_sizes"] / n,
                                 sampled_known_change_fraction=counts["sampled_change"] / n,
                                 sampled_unknown_fraction=counts["sampled_unknown"] / n)
    return result


def train_one(train, validation, inputs, targets, markov, epochs, seed):
    import torch
    from torch.nn import functional as F
    torch.manual_seed(seed)
    net = make_network(inputs, targets, markov)
    optimizer = torch.optim.Adam(net.parameters(), lr=0.003)
    clock = perf_counter()
    for _ in range(epochs):
        for batch in torch.randperm(len(train)).split(2048):
            row = train[batch]
            optimizer.zero_grad(set_to_none=True)
            F.cross_entropy(net(row[:, :5]), row[:, 5]).backward()
            optimizer.step()
    training_seconds = perf_counter() - clock
    net.eval()
    origin_labels = torch.tensor([0, 0, *(targets.get(b, 0) for b in inputs)])
    accuracy = evaluate(net, validation, origin_labels, seed + 1)
    # p50/p95 for one pre-encoded event on one CPU thread (no batching or I/O).
    times = []
    with torch.inference_mode():
        for i in range(276):
            features = validation[i % len(validation), :5].reshape(1, 5)
            start = perf_counter_ns()
            net(features).softmax(1)
            elapsed_us = (perf_counter_ns() - start) / 1000
            if i >= 20:
                times.append(elapsed_us)
    return {"seed": seed, "epochs": epochs, "parameters": sum(p.numel() for p in net.parameters()),
            "training_seconds": training_seconds, "validation": accuracy,
            "cpu_single_forecast_us": {"p50": median(times), "p95": quantiles(times, n=100)[94]}}


def run(path, config, mapping, max_gap, epochs, seeds):
    import torch
    if min(max_gap, epochs) < 1:
        raise ValueError("Gap and epochs must be positive")
    torch.set_num_threads(1)
    fit, validation_week = week_split(config)
    streams, _ = load_starts(path, fit, validation_week, mapping)
    fit_edges = Counter((history[-1], target) for history, _, _, target
                        in examples(streams["A"], max_gap))
    baseline = NextAssociation(fit_edges)
    inputs = {key: i + 2 for i, key in enumerate(sorted(set(baseline.counts) | set(baseline.global_p)))}
    targets = {key: i + 1 for i, key in enumerate(sorted(baseline.global_p))}
    train, _ = tensor_rows(streams.pop("A"), max_gap, inputs, targets)
    validation, test_edges = tensor_rows(streams.pop("B"), max_gap, inputs, targets)
    return {"fit_weeks_A": fit, "validation_week_B": validation_week,
            "fit_transitions": len(train), "fit_target_building_prefixes": len(targets),
            "max_gap_minutes": max_gap, "torch_version": str(torch.__version__), "cpu_threads": 1,
            "baseline": scores(baseline, test_edges),
            "neural": [train_one(train, validation, inputs, targets, baseline, epochs, seed)
                       for seed in seeds]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--config", type=Path, default=PIPELINE / "config.json")
    parser.add_argument("--extraction", type=Path, default=PIPELINE / "output" / "extraction")
    parser.add_argument("--identity-map", type=Path)
    parser.add_argument("--max-gap", type=int, default=30)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--seeds", nargs="+", type=int, default=[17, 43])
    args = parser.parse_args()
    files = [args.input] if args.input else list((PROJECT_ROOT / "data").glob("*.csv"))
    if len(files) != 1:
        parser.error("Specify one input CSV")
    config = read_json(args.config)
    dataset = (LinkedStateDataset(args.extraction, args.identity_map, week_split(config)[0])
               if args.identity_map else None)
    result = run(files[0], config, dataset.mapping if dataset else {}, args.max_gap, args.epochs, args.seeds)
    result["partition"] = "frozen_group" if dataset else "device"
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
