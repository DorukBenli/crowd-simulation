"""Masked source training bundle construction and caching for E1 (M1 / T-005)."""
from __future__ import annotations

from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from typing import Any

from crowd_simulation.retarget import motif_library

from .contracts import (
    BIN_MINUTES,
    DAY_BINS,
    DAY_MINUTES,
    PLACE_TYPES,
    SCHEMA_VERSION,
    day_class,
    density_tag,
    hour_band_of_minute,
    load_config,
)
from .extraction import extract_multi_week_masked
from .formation import fit_group_formation_model
from .sabanci_scene import build_static_scene, estimate_proxy_capacities, region_aps
from .sources import make_fit_reader
from .tracking import (
    CACHE_DIR,
    E2_OUT,
    code_hash,
    digest_json,
    import_graph_modules,
    log,
    save_json,
    track_run,
)


def _anonymize_day_spans(day_rec: dict[str, Any]) -> dict[str, Any]:
    """Convert one masked real device-day into an anonymous template preserving place/zone slot identities."""
    place_slots: dict[str, str] = {}
    zone_slots: dict[str, str] = {}
    visits: list[dict[str, Any]] = []
    for span in day_rec["spans"]:
        for idx, stay in enumerate(span):
            pslot = place_slots.setdefault(stay["place"], f"P{len(place_slots)}")
            zslot = zone_slots.setdefault(stay["zone"], f"Z{len(zone_slots)}")
            start_min = int(stay["start_bin"]) * BIN_MINUTES
            end_min = int(stay["end_bin"]) * BIN_MINUTES
            if idx > 0:
                prev_end_bin = int(span[idx - 1]["end_bin"])
                handoff = list(motif_library.handoff_interval(prev_end_bin, int(stay["start_bin"])))
            else:
                handoff = None
            visits.append(
                {
                    "span_id": int(stay["span_id"]),
                    "place_slot": pslot,
                    "zone_slot": zslot,
                    "type": stay["type"],
                    "start_min": start_min,
                    "end_min": end_min,
                    "handoff_bounds": handoff,
                    "left_reason": stay["left_reason"],
                    "right_reason": stay["right_reason"],
                    "left_censored": stay["left_reason"] != "observed",
                    "right_censored": stay["right_reason"] != "observed",
                    "continues_prev": bool(stay.get("continues_prev", False)),
                    "continues_next": bool(stay.get("continues_next", False)),
                }
            )
    return {
        "day": int(day_rec["day"]),
        "day_class": day_class(int(day_rec["day"])),
        "visits": visits,
    }


def _extract_non_group_fragments(
    day_rec: dict[str, Any],
    group_intervals_bins: list[tuple[int, int]],
) -> list[dict[str, Any]]:
    """Extract anonymous non-group fragments from a day by removing bins covered by coordinated group tracks."""
    occupied = [False] * DAY_BINS
    for a, b in group_intervals_bins:
        for t in range(max(0, a), min(DAY_BINS, b)):
            occupied[t] = True

    fragments: list[dict[str, Any]] = []
    # Split each span's stays around occupied group bins; never bridge across occupied bins or original breaks
    for span in day_rec["spans"]:
        cur_frag: list[dict[str, Any]] = []
        place_slots: dict[str, str] = {}
        zone_slots: dict[str, str] = {}

        def _flush() -> None:
            nonlocal cur_frag, place_slots, zone_slots
            if not cur_frag:
                return
            fragments.append(
                {
                    "day_class": day_class(int(day_rec["day"])),
                    "start_min": cur_frag[0]["start_min"],
                    "end_min": cur_frag[-1]["end_min"],
                    "first_type": cur_frag[0]["type"],
                    "last_type": cur_frag[-1]["type"],
                    "visits": cur_frag,
                }
            )
            cur_frag = []
            place_slots = {}
            zone_slots = {}

        for stay in span:
            s_a, s_b = int(stay["start_bin"]), int(stay["end_bin"])
            # Emit contiguous free sub-intervals inside [s_a, s_b)
            sub_start: int | None = None
            for t in range(s_a, s_b):
                if not occupied[t]:
                    if sub_start is None:
                        sub_start = t
                else:
                    if sub_start is not None:
                        _append_sub(cur_frag, place_slots, zone_slots, stay, sub_start, t, s_a, s_b)
                        sub_start = None
                    _flush()
            if sub_start is not None:
                _append_sub(cur_frag, place_slots, zone_slots, stay, sub_start, s_b, s_a, s_b)
        _flush()
    return fragments


def _append_sub(
    cur_frag: list[dict[str, Any]],
    place_slots: dict[str, str],
    zone_slots: dict[str, str],
    stay: dict[str, Any],
    sub_a: int,
    sub_b: int,
    orig_a: int,
    orig_b: int,
) -> None:
    if sub_b <= sub_a:
        return
    pslot = place_slots.setdefault(stay["place"], f"P{len(place_slots)}")
    zslot = zone_slots.setdefault(stay["zone"], f"Z{len(zone_slots)}")
    handoff = [0, BIN_MINUTES] if (cur_frag and cur_frag[-1]["end_min"] == sub_a * BIN_MINUTES) else None
    cur_frag.append(
        {
            "place_slot": pslot,
            "zone_slot": zslot,
            "type": stay["type"],
            "start_min": sub_a * BIN_MINUTES,
            "end_min": sub_b * BIN_MINUTES,
            "handoff_bounds": handoff,
            "left_censored": (sub_a != orig_a) or (stay["left_reason"] != "observed"),
            "right_censored": (sub_b != orig_b) or (stay["right_reason"] != "observed"),
        }
    )


def _accumulate_hourly_grid(grid: dict[str, list[list[float]]], day_rec: dict[str, Any]) -> None:
    """Accumulate device-minutes into grid[day_class][type_idx][hour]."""
    dcls = day_class(int(day_rec["day"]))
    type_idx = {t: i for i, t in enumerate(PLACE_TYPES)}
    mat = grid[dcls]
    for span in day_rec["spans"]:
        for stay in span:
            ti = type_idx[stay["type"]]
            s_min = int(stay["start_bin"]) * BIN_MINUTES
            e_min = int(stay["end_bin"]) * BIN_MINUTES
            for h in range(s_min // 60, min(24, (e_min + 59) // 60)):
                overlap = min(e_min, (h + 1) * 60) - max(s_min, h * 60)
                if overlap > 0:
                    mat[ti][h] += overlap


def _fit_code_files() -> list[Path]:
    base = Path(__file__).resolve().parent
    return [
        base / name
        for name in ("contracts.py", "sources.py", "sabanci_scene.py", "masking.py", "extraction.py", "formation.py", "train.py")
    ]


def bundle_cache_key(
    *,
    train_arm: str,
    region: str,
    density: float,
    sampling_seed: int | None,
    cfg: dict[str, Any],
    source_fingerprint: str,
    scene_sha256: str,
) -> str:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "code_sha256": code_hash(_fit_code_files()),
        "train_arm": train_arm,
        "region": region,
        "density": round(float(density), 6),
        "sampling_seed": sampling_seed if float(density) < 1.0 else None,
        "train_weeks": cfg["calendar"]["train_weeks"],
        "source_fingerprint": source_fingerprint,
        "scene_sha256": scene_sha256,
        "extraction": cfg["extraction"],
        "generation": cfg["generation"],
        "proxy_capacity": cfg["scene"]["proxy_capacity"],
    }
    return digest_json(payload)[:24]


def fit_fold_bundle(
    *,
    region: str,
    train_arm: str,
    density: float = 1.0,
    sampling_seed: int | None = None,
    cfg: dict[str, Any] | None = None,
    e2_root: Path = E2_OUT,
    cache_root: Path = CACHE_DIR,
    force: bool = False,
    registry_path: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    """Fit and cache an immutable masked training bundle from training weeks of train_arm ONLY."""
    cfg = cfg if cfg is not None else load_config()
    gm = import_graph_modules()
    static_scene = build_static_scene(places_csv=Path(e2_root) / "places.csv", cfg=cfg, validate_snapshot=True)
    reader, preflight = make_fit_reader(train_arm, cfg=cfg, e2_root=e2_root)

    train_weeks = list(cfg["calendar"]["train_weeks"])
    source_fp = digest_json(
        {
            "place_sha256": preflight["place_sha256"],
            "train_staged": {f"{train_arm}-{w}-sessions.jsonl.gz": preflight["staged"][f"{train_arm}-{w}-sessions.jsonl.gz"] for w in train_weeks},
        }
    )
    bkey = bundle_cache_key(
        train_arm=train_arm,
        region=region,
        density=density,
        sampling_seed=sampling_seed,
        cfg=cfg,
        source_fingerprint=source_fp,
        scene_sha256=static_scene["scene_sha256"],
    )
    bdir = Path(cache_root) / f"{region}_{train_arm}_{density_tag(density)}_{bkey}"
    bundle_path = bdir / "bundle.json.gz"
    manifest_path = bdir / "manifest.json"

    if not force and bundle_path.exists() and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("bundle_key") == bkey and manifest.get("status") == "completed":
            with gzip.open(bundle_path, "rt", encoding="utf-8") as handle:
                return json.load(handle), bdir

    masked_aps = region_aps(static_scene, region)
    table = gm.pm.read(Path(e2_root) / "places.csv")
    levels = gm.pm.read_levels(Path(e2_root) / "places.csv")

    with track_run(
        task_id="T-005",
        purpose=f"Fit masked fold bundle {region} arm={train_arm} density={density}",
        stage="fit",
        fold=f"{region}__{train_arm}__{density_tag(density)}",
        seed=sampling_seed,
        config_digest=digest_json(cfg),
        input_digest=source_fp,
        code_files=_fit_code_files(),
        registry_path=registry_path,
    ) as entry:
        weeks_sessions = []
        for w in train_weeks:
            raw = reader.load_week_sessions(train_arm, w, density=density, sampling_seed=sampling_seed)
            weeks_sessions.append((w, raw))

        extracted = extract_multi_week_masked(
            weeks_sessions,
            scene=static_scene,
            masked_aps=masked_aps,
            cohort_window=int(cfg["extraction"]["training_cohort_window_weeks"]),
            place_table=table,
            levels_table=levels,
        )

        # Estimate masked proxy capacities from training weeks ONLY
        cap_cfg = cfg["scene"]["proxy_capacity"]
        fitted_scene = estimate_proxy_capacities(
            static_scene,
            [(res["states"], res["ap_ids"]) for res in extracted],
            masked_region=region,
            train_arm=train_arm,
            density=density,
            quantile=float(cap_cfg["quantile"]),
            min_per_zone=int(cap_cfg["min_per_zone"]),
        )

        # Aggregate across the 3 masked training weeks
        all_groups: list[dict[str, Any]] = []
        exposure_by_ctx: Counter = Counter()
        weekly_active_masks: list[int] = []
        weekly_active_counts: list[int] = []
        day0_active_devices = 0
        active_device_days_by_dcls: Counter = Counter()
        active_days_by_dow: Counter = Counter()

        # Track device-level participation (represented vs tracked) and group intervals per (week, dev, day)
        rep_groups_per_dev_day: dict[tuple[str, str, int], int] = Counter()
        trk_groups_per_dev_day: dict[tuple[str, str, int], int] = Counter()
        group_bins_by_dev_day: dict[tuple[str, str, int], list[tuple[int, int]]] = defaultdict(list)

        # Source AP conditional weights per place_id (for method-blind observation sensor in M3)
        ap_bin_counts_by_place: dict[str, Counter] = defaultdict(Counter)
        source_sensor_stats = Counter()

        for res in extracted:
            w = res["week"]
            for ck, hrs in res["exposure"]["by_context"].items():
                exposure_by_ctx[ck] += float(hrs)

            # AP counts per place & source sensor diagnostics
            states = res["states"]
            ap_ids = res["ap_ids"]
            places = res["places"]
            for st in states.values():
                prev_ap = -1
                for ap_code in st:
                    if ap_code >= 0:
                        ap_name = ap_ids[ap_code]
                        pid = places[ap_code][0]
                        ap_bin_counts_by_place[pid][ap_name] += 1
                        source_sensor_stats["known_bins"] += 1
                        if prev_ap >= 0 and prev_ap != ap_code:
                            source_sensor_stats["ap_switches"] += 1
                    prev_ap = ap_code
                source_sensor_stats["total_device_bins"] += len(st)

            # Track weekly device activity bitmasks (7-bit mask of active days)
            dev_mask: dict[str, int] = defaultdict(int)
            for drec in res["days"]:
                dev_mask[drec["id"]] |= 1 << int(drec["day"])
                dcls = day_class(int(drec["day"]))
                active_device_days_by_dcls[dcls] += 1
                active_days_by_dow[int(drec["day"])] += 1
            weekly_active_counts.append(len(dev_mask))
            for m in dev_mask.values():
                weekly_active_masks.append(m)
                if m & 1:
                    day0_active_devices += 1

            # Group records & represented vs tracked participation
            for rec in res["groups"]:
                all_groups.append(rec)
                role_to_key = dict(zip(rec["roles"], rec["_keys"]))
                # Tracked members across any bin of track
                start_day = int(rec["start_bin"]) // DAY_BINS
                end_day = (int(rec["end_bin"]) - 1) // DAY_BINS
                for k_id in rec["_keys"]:
                    for d_i in range(start_day, end_day + 1):
                        trk_groups_per_dev_day[(w, k_id, d_i)] += 1
                # Represented members (present in >=1 segment at >=50% share)
                rep_roles = {r for s in rec["segments"] for r in s["present"]}
                for r in rep_roles:
                    k_id = role_to_key[r]
                    for d_i in range(start_day, end_day + 1):
                        rep_groups_per_dev_day[(w, k_id, d_i)] += 1
                # Per-role active intervals for non-group fragment carving
                raw_ivs = rec.get("role_active_intervals") or {}
                for r, k_id in role_to_key.items():
                    ivs = raw_ivs.get(r) or [[rec["start_bin"], rec["end_bin"]]]
                    for a, b in ivs:
                        for d_i in range(a // DAY_BINS, (b - 1) // DAY_BINS + 1):
                            lo = max(a, d_i * DAY_BINS) - d_i * DAY_BINS
                            hi = min(b, (d_i + 1) * DAY_BINS) - d_i * DAY_BINS
                            if hi > lo:
                                group_bins_by_dev_day[(w, k_id, d_i)].append((lo, hi))

        # Build anonymous individual templates, nonparticipating pool, fragment pool, motif vocabulary, and hourly grid
        all_day_templates: dict[str, list[dict[str, Any]]] = {"weekday": [], "weekend": []}
        nonpart_day_templates: dict[str, list[dict[str, Any]]] = {"weekday": [], "weekend": []}
        fragment_pool: dict[str, list[dict[str, Any]]] = {"weekday": [], "weekend": []}
        indiv_motif_counts: Counter = Counter()
        hourly_grid_sum = {
            "weekday": [[0.0] * 24 for _ in PLACE_TYPES],
            "weekend": [[0.0] * 24 for _ in PLACE_TYPES],
        }
        # Source exposure per active device-day by (type, band, dcls) in hours
        source_hours_per_day_by_ctx: Counter = Counter()

        rep_part_days_by_dcls: Counter = Counter()
        trk_part_days_by_dcls: Counter = Counter()
        rep_groups_dist_by_dcls: dict[str, Counter] = {"weekday": Counter(), "weekend": Counter()}
        trk_groups_dist_by_dcls: dict[str, Counter] = {"weekday": Counter(), "weekend": Counter()}

        for res in extracted:
            w = res["week"]
            for drec in res["days"]:
                d_i = int(drec["day"])
                dcls = day_class(d_i)
                key_tuple = (w, drec["id"], d_i)
                _accumulate_hourly_grid(hourly_grid_sum, drec)

                # Individual 2-4 stop motif occurrences (matches E2 individual.py exact place-level logic)
                for span in drec["spans"]:
                    stays = [(s["place"], int(s["start_bin"]), int(s["end_bin"])) for s in span]
                    types = {s["place"]: s["type"] for s in span}
                    for mkey, _, _ in motif_library.occurrences(stays, types):
                        indiv_motif_counts[motif_library.motif_id(mkey)] += 1

                tmpl = _anonymize_day_spans(drec)
                all_day_templates[dcls].append(tmpl)

                n_rep = rep_groups_per_dev_day.get(key_tuple, 0)
                n_trk = trk_groups_per_dev_day.get(key_tuple, 0)
                if n_rep > 0:
                    rep_part_days_by_dcls[dcls] += 1
                    rep_groups_dist_by_dcls[dcls][str(n_rep)] += 1
                else:
                    nonpart_day_templates[dcls].append(tmpl)
                if n_trk > 0:
                    trk_part_days_by_dcls[dcls] += 1
                    trk_groups_dist_by_dcls[dcls][str(n_trk)] += 1

                g_ivs = group_bins_by_dev_day.get(key_tuple, [])
                if g_ivs:
                    fragment_pool[dcls].extend(_extract_non_group_fragments(drec, g_ivs))
                else:
                    # Solo day spans can also contribute fragments if a participant's open window needs a match
                    fragment_pool[dcls].extend(_extract_non_group_fragments(drec, []))

        # Normalize hourly target grid to device-minutes per offered active day
        target_grid_per_active_day: dict[str, list[list[float]]] = {}
        for dcls in ("weekday", "weekend"):
            denom = max(1, int(active_device_days_by_dcls[dcls]))
            target_grid_per_active_day[dcls] = [
                [round(val / denom, 6) for val in row] for row in hourly_grid_sum[dcls]
            ]

        # Exposure hours per active device-day by (ptype, band, dcls)
        for ck, total_hrs in exposure_by_ctx.items():
            _, _, dcls = ck.split("|")
            denom = max(1, int(active_device_days_by_dcls[dcls]))
            source_hours_per_day_by_ctx[ck] = total_hrs / denom

        # Fit group formation model (separate support & distinct-track initiation table)
        gs_cfg = cfg["generation"]["group_support"]
        group_model = fit_group_formation_model(
            all_groups,
            dict(exposure_by_ctx),
            dict(active_device_days_by_dcls),
            day0_active_devices,
            min_roster_days=int(gs_cfg["min_roster_days"]),
            min_devices=int(gs_cfg["min_devices"]),
            min_dates=int(gs_cfg["min_dates"]),
            max_segments_for_key=int(gs_cfg["max_segments_for_key"]),
            gap_bins=int(cfg["extraction"]["gap_bins"]),
            seed=7,
        )

        # Participant statistics (represented vs tracked kept strictly separate!)
        participant_stats: dict[str, Any] = {}
        for dcls in ("weekday", "weekend"):
            tot = max(1, int(active_device_days_by_dcls[dcls]))
            rep_d = int(rep_part_days_by_dcls[dcls])
            trk_d = int(trk_part_days_by_dcls[dcls])
            rep_tot = sum(rep_groups_dist_by_dcls[dcls].values())
            trk_tot = sum(trk_groups_dist_by_dcls[dcls].values())
            participant_stats[dcls] = {
                "active_device_days": int(active_device_days_by_dcls[dcls]),
                "represented_participating_days": rep_d,
                "tracked_participating_days": trk_d,
                "rho_represented": rep_d / tot,
                "rho_tracked": trk_d / tot,
                "represented_groups_per_participant_pmf": {
                    k: v / rep_tot for k, v in sorted(rep_groups_dist_by_dcls[dcls].items(), key=lambda x: int(x[0]))
                }
                if rep_tot
                else {},
                "tracked_groups_per_participant_pmf": {
                    k: v / trk_tot for k, v in sorted(trk_groups_dist_by_dcls[dcls].items(), key=lambda x: int(x[0]))
                }
                if trk_tot
                else {},
            }

        indiv_vocab = sorted(indiv_motif_counts)
        ap_weights = {
            pid: {ap: int(cnt) for ap, cnt in sorted(cnts.items())}
            for pid, cnts in sorted(ap_bin_counts_by_place.items())
        }

        # Cap fragment pool deterministically so cache files stay compact and fast
        import random
        rng_cap = random.Random(19)
        for dcls in ("weekday", "weekend"):
            if len(fragment_pool[dcls]) > 15000:
                idxs = sorted(rng_cap.sample(range(len(fragment_pool[dcls])), 15000))
                fragment_pool[dcls] = [fragment_pool[dcls][i] for i in idxs]

        mean_active_devices_per_week = int(round(sum(weekly_active_counts) / max(1, len(weekly_active_counts))))
        mask_dropped_total = sum(r["mask_stats"].get("devices_dropped_mask_only", 0) for r in extracted)

        bundle: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "bundle_key": bkey,
            "region": region,
            "train_arm": train_arm,
            "train_weeks": train_weeks,
            "density": float(density),
            "sampling_seed": sampling_seed if float(density) < 1.0 else None,
            "source_fingerprint": source_fp,
            "scene": fitted_scene,
            "weekly_activity": {
                "mean_active_devices_per_week": mean_active_devices_per_week,
                "weekly_active_device_counts": weekly_active_counts,
                "activity_masks": weekly_active_masks,
                "active_device_days_by_dcls": dict(active_device_days_by_dcls),
                "active_days_by_dow": {str(k): v for k, v in sorted(active_days_by_dow.items())},
                "devices_dropped_mask_only_sum_across_weeks": mask_dropped_total,
            },
            "individual_support": indiv_vocab,
            "individual_support_sha256": digest_json(indiv_vocab),
            "individual_motif_counts": dict(sorted(indiv_motif_counts.items())),
            "all_day_templates": all_day_templates,
            "nonparticipating_day_templates": nonpart_day_templates,
            "fragment_pool": fragment_pool,
            "target_grid_per_active_day": target_grid_per_active_day,
            "source_hours_per_day_by_ctx": dict(sorted(source_hours_per_day_by_ctx.items())),
            "participant_stats": participant_stats,
            "group_model": group_model,
            "ap_weights_by_place": ap_weights,
            "source_sensor_diagnostics": {
                "known_bins": int(source_sensor_stats["known_bins"]),
                "total_device_bins": int(source_sensor_stats["total_device_bins"]),
                "known_bin_fraction": round(
                    source_sensor_stats["known_bins"] / max(1, source_sensor_stats["total_device_bins"]), 6
                ),
                "ap_switches": int(source_sensor_stats["ap_switches"]),
            },
            "extraction_week_stats": [
                {"week": r["week"], "stats": r["stats"], "mask_stats": r["mask_stats"]} for r in extracted
            ],
        }

        bdir.mkdir(parents=True, exist_ok=True)
        tmp = bundle_path.with_suffix(".part")
        try:
            with tmp.open("wb") as raw, gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, compresslevel=3, mtime=0
            ) as gz:
                gz.write(json.dumps(bundle, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8"))
            tmp.replace(bundle_path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "status": "completed",
            "bundle_key": bkey,
            "region": region,
            "train_arm": train_arm,
            "train_weeks": train_weeks,
            "density": float(density),
            "sampling_seed": sampling_seed if float(density) < 1.0 else None,
            "source_fingerprint": source_fp,
            "scene_sha256": fitted_scene["scene_sha256"],
            "individual_support_count": len(indiv_vocab),
            "individual_support_sha256": bundle["individual_support_sha256"],
            "group_structural_support_count": len(group_model["structural_support"]),
            "group_structural_support_sha256": group_model["structural_support_sha256"],
            "group_complete_support_count": len(group_model["complete_support"]),
            "group_complete_support_sha256": group_model["complete_support_sha256"],
            "mean_active_devices_per_week": mean_active_devices_per_week,
            "reconciliation": group_model["reconciliation"],
            "participant_stats": participant_stats,
        }
        save_json(manifest_path, manifest)

        entry["metrics"] = {
            "individual_support": len(indiv_vocab),
            "group_structural_support": len(group_model["structural_support"]),
            "group_complete_support": len(group_model["complete_support"]),
            "total_tracks": group_model["reconciliation"]["total_tracks"],
            "eligible_observed_starts": group_model["reconciliation"]["eligible_observed_starts"],
            "masked_excluded_starts": group_model["reconciliation"]["masked_excluded_starts"],
            "mean_active_devices_per_week": mean_active_devices_per_week,
        }
        entry["output_digests"] = {
            "scene_sha256": fitted_scene["scene_sha256"],
            "individual_support_sha256": bundle["individual_support_sha256"],
            "group_structural_support_sha256": group_model["structural_support_sha256"],
        }
        log(
            f"Fitted {region} arm={train_arm} d={density}: {len(indiv_vocab)} indiv motifs, "
            f"{len(group_model['structural_support'])} structural group motifs, "
            f"{group_model['reconciliation']['eligible_observed_starts']} observed starts"
        )
        return bundle, bdir


def cli_fit(args: Any) -> int:
    cfg = load_config(args.config)
    bundle, bdir = fit_fold_bundle(
        region=args.region,
        train_arm=args.train_arm,
        density=args.density,
        sampling_seed=args.sampling_seed,
        cfg=cfg,
        force=args.force,
    )
    manifest = json.loads((bdir / "manifest.json").read_text(encoding="utf-8"))
    print(json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False))
    return 0
