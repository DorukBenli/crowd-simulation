"""Build a local, condition-blinded E5 instrument from matched video clips."""

import argparse
import json
import shutil
from hashlib import sha256
from pathlib import Path
from random import Random

CONDITIONS = ("week_a", "week_b", "retargeted", "timetable", "llm")


def design(clips, participant_index, seed):
    """Match camera/scene blocks. X is an independent take of its reference condition."""
    if type(participant_index) is not int or participant_index < 0:
        raise ValueError("Use a nonnegative counterbalance index")
    rng = Random(f"{seed}/{participant_index}")
    by_block = {}
    for c in clips:
        if c["condition"] not in CONDITIONS:
            raise ValueError("Unknown stimulus condition")
        by_block.setdefault(c["block"], {}).setdefault(c["condition"], []).append(c["id"])
    if not by_block or len({c["id"] for c in clips}) != len(clips):
        raise ValueError("Expected matched blocks and unique clip IDs")
    grouped = {k: [] for k in ("abx", "identification", "preference", "rating")}
    for i, (block, options) in enumerate(sorted(by_block.items())):
        if set(options) != set(CONDITIONS) or any(len(v) < 2 for v in options.values()):
            raise ValueError("Every block requires two distinct takes per condition")
        for c, alternative in enumerate(CONDITIONS[1:]):
            order = ["week_a", alternative]
            if (participant_index + i + c) % 2:
                order.reverse()
            refs = [rng.choice(sorted(options[k])) for k in order]
            match = (participant_index // 2 + i + c) % 2
            x = rng.choice(sorted(set(options[order[match]]) - {refs[match]}))
            grouped["abx"].append((block, [*refs, x], order + [order[match]], "AB"[match], False))
            correct = None if alternative == "week_b" else "AB"[order.index("week_a")]
            grouped["identification"].append((block, refs, order, correct, False))
            grouped["preference"].append((block, refs, order, None, False))
        for condition in CONDITIONS:
            grouped["rating"].append(
                (block, [rng.choice(sorted(options[condition]))], [condition], None, False)
            )
    # Attention trial uses exact repetition. It is scored independently of discrimination.
    block, refs, conditions, _, _ = grouped["abx"][0]
    pos = participant_index % 2
    grouped["abx"].append(
        (block, [*refs[:2], refs[pos]], conditions[:2] + [conditions[pos]], "AB"[pos], True)
    )
    tasks = list(grouped)
    offset = participant_index % len(tasks)
    public, key = [], []
    for task in tasks[offset:] + tasks[:offset]:
        rng.shuffle(grouped[task])
        for block, ids, conditions, answer, attention in grouped[task]:
            trial = f"T{len(public) + 1:03}"
            public.append(dict(trial=trial, task=task, clips=ids))
            key.append(
                dict(
                    trial=trial,
                    task=task,
                    block=block,
                    clips=ids,
                    conditions=conditions,
                    correct=answer,
                    attention=attention,
                )
            )
    return public, key


def build(manifest, output, participant_index, seed):
    clips = json.loads(manifest.read_text(encoding="utf8"))
    public, key = design(clips, participant_index, seed)
    sources = {}
    for c in clips:
        path = (manifest.parent / c["path"]).resolve()
        if not path.is_file() or path.suffix.lower() not in {".mp4", ".webm"}:
            raise ValueError("Supply an existing MP4 or WebM for every take")
        token = sha256(path.read_bytes()).hexdigest()
        if token in sources.values():
            raise ValueError("Each take must have distinct video contents")
        sources[c["id"]] = token
    # A fresh directory prevents mixing one participant's trial order with an old key.
    output.mkdir(parents=True, exist_ok=False)
    assets = output / "viewer" / "media"
    assets.mkdir(parents=True)
    names = {}
    for c in clips:
        source = manifest.parent / c["path"]
        name = sources[c["id"]] + source.suffix.lower()
        shutil.copyfile(source, assets / name)
        names[c["id"]] = "media/" + name
    blind = [dict(row, clips=[names[c] for c in row["clips"]]) for row in public]
    template = Path(__file__).with_name("perception_viewer.html").read_text(encoding="utf8")
    design_id = sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]
    (output / "viewer" / "index.html").write_text(
        template.replace("/*TRIALS*/null", json.dumps(blind)).replace("DESIGN_ID", design_id),
        encoding="utf8",
    )
    (output / "scoring-key.json").write_text(
        json.dumps(
            dict(
                design_id=design_id, seed=seed, participant_index=participant_index, trials=key, media=names
            ),
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--participant-index", type=int, required=True)
    ap.add_argument("--seed", type=int, default=73)
    args = ap.parse_args()
    build(args.manifest, args.output, args.participant_index, args.seed)
