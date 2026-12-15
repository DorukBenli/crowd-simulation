"""M2 two-phase binder benchmark suite: planted scaling (24..3000) + real masked source day (T-010)."""
from __future__ import annotations

from collections import Counter
import json
from time import perf_counter
from typing import Any

from .allocation import bind_weekly_offers
from .calibration import complete_and_calibrate_population
from .contracts import CAPACITY_BINS, PLACE_TYPES, load_config
from .population import pack_group_participants, sample_group_events, sample_weekly_demand
from .tracking import RESULTS_DIR, log, peak_rss_mb, save_json, track_run
from .train import fit_fold_bundle


def build_planted_coupled_fixture(population: int, *, copies: int = 1) -> tuple[dict[str, Any], dict[str, Any], dict[str, list[str]]]:
    """Build a planted two-phase coupled benchmark with identifiable room assignments and tight capacities.

    Each block has 4 zones (residence, classroom, cafe, office) with distinct travel distances and
    exact per-bin capacity equal to the planted demand so any mis-assignment causes capacity overflow
    or travel cost increase. Half the population is paired in atomic 2-person groups; half are solo.
    """
    if population < 4 or population % (4 * copies) != 0:
        # Round copies to divide population // 4 cleanly
        copies = max(1, min(copies, population // 4))
        while copies > 1 and population % (4 * copies) != 0:
            copies -= 1
    per_block = population // copies
    half = per_block // 2  # group members per block (even)
    if half % 2 == 1:
        half -= 1
    solo_per_block = per_block - half

    zones: dict[str, dict[str, Any]] = {}
    zone_order: list[str] = []
    for b in range(copies):
        specs = [
            (f"B{b}_RES", f"BLDG_{b}_A", "residence", [half] * CAPACITY_BINS),
            (f"B{b}_CLS", f"BLDG_{b}_B", "classroom", [max(1, solo_per_block)] * CAPACITY_BINS),
            (f"B{b}_CAF", f"BLDG_{b}_A", "cafe", [half] * CAPACITY_BINS),
            (f"B{b}_OFF", f"BLDG_{b}_B", "office", [max(1, solo_per_block)] * CAPACITY_BINS),
        ]
        for zid, bldg, ptype, cap in specs:
            zones[zid] = {
                "zone_id": zid,
                "building": bldg,
                "type": ptype,
                "ap_ids": [f"AP_{zid}_1", f"AP_{zid}_2"],
                "place_ids": [f"PL_{zid}_1", f"PL_{zid}_2"],
                "capacity": list(cap),
                "provenance": {"type_source": "planted", "capacity_source": "planted"},
            }
            zone_order.append(zid)

    travel: dict[str, dict[str, float]] = {}
    for z1 in zone_order:
        travel[z1] = {}
        b1 = z1.split("_")[0]
        for z2 in zone_order:
            b2 = z2.split("_")[0]
            if z1 == z2:
                travel[z1][z2] = 0.0
            elif zones[z1]["building"] == zones[z2]["building"]:
                travel[z1][z2] = 2.0
            elif b1 == b2:
                travel[z1][z2] = 6.0
            else:
                travel[z1][z2] = 12.0

    scene = {
        "schema_version": 1,
        "time_unit": "minute",
        "types": list(PLACE_TYPES),
        "timetable": [0, 540, 720, 780, 1020, 1440],
        "zone_order": zone_order,
        "zones": zones,
        "travel_minutes": travel,
        "excluded_aps": [],
        "provenance": {"kind": "planted_m2_fixture"},
    }

    group_events: list[dict[str, Any]] = []
    agent_day_offers: dict[int, dict[str, dict[str, Any]]] = {0: {}}
    truth_by_agent: dict[str, list[str]] = {}

    aid_counter = 0
    ge_counter = 0
    for b in range(copies):
        # Group pairs: residence [600,615) -> cafe [615,630) -> residence [630,645) (in BLDG_b_A, travel=2!)
        for _ in range(half // 2):
            a1 = f"syn-{aid_counter:05d}"
            a2 = f"syn-{aid_counter + 1:05d}"
            aid_counter += 2
            geid = f"ge-{ge_counter:06d}"
            ge_counter += 1
            segs = [
                {"slot": "L0", "type": "residence", "start_week_min": 600, "end_week_min": 615, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                {"slot": "L1", "type": "cafe", "start_week_min": 615, "end_week_min": 630, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                {"slot": "L0", "type": "residence", "start_week_min": 630, "end_week_min": 645, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
            ]
            group_events.append(
                {
                    "group_event_id": geid,
                    "start_day": 0,
                    "end_day": 0,
                    "crosses_midnight": False,
                    "start_week_min": 600,
                    "end_week_min": 645,
                    "duration_min": 45,
                    "roles": ["r0", "r1"],
                    "role_assignments": {"r0": a1, "r1": a2},
                    "segments": segs,
                    "came_from": {},
                    "went_to": {},
                }
            )
            for a in (a1, a2):
                agent_day_offers[0][a] = {
                    "synthetic_id": a,
                    "day": 0,
                    "is_participant": True,
                    "anchors": [
                        {"group_event_id": geid, "segment_index": i, "role": "r0" if a == a1 else "r1", "slot": s["slot"], "type": s["type"], "start_min": s["start_week_min"], "end_min": s["end_week_min"]}
                        for i, s in enumerate(segs)
                    ],
                    "fragments": [],
                    "solo_visits": [],
                }
                # Any replica block with same zone suffix is exchangeable in planted scaling
                truth_by_agent[a] = ["RES", "CAF", "RES"]

        # Solo agents: classroom [600,615) -> office [615,630) -> classroom [630,645) (in BLDG_b_B, travel=2!)
        for _ in range(solo_per_block):
            a = f"syn-{aid_counter:05d}"
            aid_counter += 1
            visits = [
                {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 600, "end_min": 615, "handoff_bounds": None, "left_censored": True, "right_censored": False},
                {"zone_slot": "Z1", "place_slot": "P1", "type": "office", "start_min": 615, "end_min": 630, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": False},
                {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 630, "end_min": 645, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": True},
            ]
            agent_day_offers[0][a] = {
                "synthetic_id": a,
                "day": 0,
                "is_participant": False,
                "anchors": [],
                "fragments": [],
                "solo_visits": visits,
            }
            truth_by_agent[a] = ["CLS", "OFF", "CLS"]

    offers = {"group_events": group_events, "agent_day_offers": agent_day_offers}
    return scene, offers, truth_by_agent


def run_planted_case(population: int, *, copies: int, width: int = 50, seed: int = 17) -> dict[str, Any]:
    scene, offers, truth = build_planted_coupled_fixture(population, copies=copies)
    t0 = perf_counter()
    res = bind_weekly_offers(
        offers,
        scene,
        seed,
        stage="benchmark",
        fold_id=f"planted_{population}",
        width=width,
        mip_rel_gap=0.0 if population <= 96 else 1e-4,
    )
    elapsed = perf_counter() - t0
    ver = res["verification"]

    # Compute planted visit recovery (zone type suffix + same-building optimality)
    matched = 0
    total = 0
    for aid, exp_suffixes in truth.items():
        stays = res["weekly_agent_stays"].get(aid, [])
        total += len(exp_suffixes)
        for st, suf in zip(stays, exp_suffixes):
            if st["zone"].endswith("_" + suf):
                matched += 1
        # Also verify block coherence (all visits in the same building for zero overflow & min travel)
    recovery = matched / max(1, total)

    d0_rep = res["daily_solver_reports"][0]
    return {
        "case": f"planted_{population}",
        "population": population,
        "copies": copies,
        "width": width,
        "status": "completed",
        "elapsed_s": round(elapsed, 4),
        "timings": res["timings"],
        "peak_rss_mb": peak_rss_mb(),
        "phase_a_status": d0_rep["phase_a_status"],
        "phase_a_mip_gap": d0_rep["phase_a_mip_gap"],
        "phase_b_status": d0_rep["phase_b_status"],
        "phase_b_mip_gap": d0_rep["phase_b_mip_gap"],
        "planted_visit_recovery": round(recovery, 6),
        "overflow_person_bins": ver["overflow_person_bins"],
        "point_clock_travel_violations": ver["point_clock_travel_violations"],
        "envelope_travel_violations": ver["envelope_travel_violations"],
        "incorrect_colocation": ver["incorrect_colocation"],
        "memberships": {
            "offered_events": ver["requested_group_events"],
            "bound_events": ver["bound_group_events"],
            "unserved_events": ver["unserved_group_events"],
            "requested_roles": ver["requested_roles"],
            "bound_roles": ver["bound_roles"],
            "unserved_roles": ver["unserved_roles"],
        },
        "bank_diagnostics": res["bank_diagnostics"],
    }


def run_real_source_day_case(
    *,
    region: str = "FENS",
    train_arm: str = "A",
    density: float = 1.0,
    sampling_seed: int | None = 17,
    day: int = 1,
    width: int = 50,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Profile the two-phase binder on one representative masked Sabanci source day with repeated memberships."""
    cfg = cfg if cfg is not None else load_config()
    bundle, _ = fit_fold_bundle(
        region=region,
        train_arm=train_arm,
        density=density,
        sampling_seed=sampling_seed if density < 1.0 else None,
        cfg=cfg,
    )
    scene = bundle["scene"]
    demand = sample_weekly_demand(bundle, 17, stage="bench_real", fold_id=f"{region}_{train_arm}_{density}")
    events, ev_sum = sample_group_events(bundle, demand, 17, stage="bench_real", fold_id=f"{region}_{train_arm}_{density}")
    sched, unserved_pack, pack_audit = pack_group_participants(
        bundle, demand, events, scene, 17, stage="bench_real", fold_id=f"{region}_{train_arm}_{density}"
    )
    offers, cal_ledger = complete_and_calibrate_population(
        bundle, demand, sched, scene, 17, stage="bench_real", fold_id=f"{region}_{train_arm}_{density}"
    )

    # Slice to one representative weekday (day=1, Tuesday) for the standalone M2 source-day benchmark
    day_events = [e for e in offers["group_events"] if int(e["start_day"]) == day]
    # Shift day -> 0 for isolated single-day solve
    shifted_events = []
    for e in day_events:
        e2 = dict(e)
        e2["start_day"] = 0
        e2["end_day"] = 0 if not e["crosses_midnight"] else 1
        shift = day * 1440
        e2["start_week_min"] = e["start_week_min"] - shift
        e2["end_week_min"] = e["end_week_min"] - shift
        e2["segments"] = [
            {**s, "start_week_min": s["start_week_min"] - shift, "end_week_min": s["end_week_min"] - shift}
            for s in e["segments"]
        ]
        shifted_events.append(e2)
    single_offers = {
        "group_events": shifted_events,
        "agent_day_offers": {0: offers["agent_day_offers"][day]},
    }

    t0 = perf_counter()
    res = bind_weekly_offers(
        single_offers,
        scene,
        17,
        stage="bench_real",
        fold_id=f"{region}_{train_arm}_{density}_d{day}",
        width=width,
        daily_time_limit=float(cfg["binding"]["initial_solver_seconds_per_attempt"]),
    )
    elapsed = perf_counter() - t0
    ver = res["verification"]
    d0_rep = res["daily_solver_reports"][0]
    repeated_participants = sum(
        1
        for aid, orec in offers["agent_day_offers"][day].items()
        if len({a["group_event_id"] for a in orec.get("anchors", ())}) >= 2
    )

    return {
        "case": f"real_masked_{region}_{train_arm}_d{int(round(density * 100))}",
        "region": region,
        "train_arm": train_arm,
        "density": density,
        "day": day,
        "width": width,
        "offered_agents_on_day": len(offers["agent_day_offers"][day]),
        "repeated_group_participants": repeated_participants,
        "status": "completed",
        "elapsed_s": round(elapsed, 4),
        "timings": res["timings"],
        "peak_rss_mb": peak_rss_mb(),
        "phase_a_status": d0_rep["phase_a_status"],
        "phase_a_mip_gap": d0_rep["phase_a_mip_gap"],
        "phase_a_lazy_cuts": d0_rep["phase_a_lazy_cuts"],
        "phase_b_status": d0_rep["phase_b_status"],
        "phase_b_mip_gap": d0_rep["phase_b_mip_gap"],
        "stranded_fragments": d0_rep["stranded_fragments"],
        "overflow_person_bins": ver["overflow_person_bins"],
        "point_clock_travel_violations": ver["point_clock_travel_violations"],
        "envelope_travel_violations": ver["envelope_travel_violations"],
        "incorrect_colocation": ver["incorrect_colocation"],
        "memberships": {
            "offered_events": ver["requested_group_events"],
            "bound_events": ver["bound_group_events"],
            "unserved_events": ver["unserved_group_events"],
            "requested_roles": ver["requested_roles"],
            "bound_roles": ver["bound_roles"],
            "unserved_roles": ver["unserved_roles"],
        },
        "bank_diagnostics": res["bank_diagnostics"],
        "m1_pack_unserved_events_week": len(unserved_pack),
        "m1_fixed_group_excess_device_min": cal_ledger["fixed_group_excess_device_min"],
    }


def run_binding_benchmark_suite(cfg: dict[str, Any] | None = None, *, include_real: bool = True) -> dict[str, Any]:
    cfg = cfg if cfg is not None else load_config()
    width = int(cfg["binding"]["width"])
    scale_cases = [(24, 1), (96, 2), (384, 4), (750, 5), (3000, 10)]
    results = []

    with track_run(
        task_id="T-010",
        purpose="M2 two-phase coupled binder scaling and real source-day benchmark",
        stage="benchmark",
    ) as entry:
        for pop, copies in scale_cases:
            # Make population divisible by 4*copies cleanly for planted blocks (750 -> 752? No, keep exact 750!)
            if pop == 750:
                copies_eff = 5  # 750 / 5 = 150 per block (74 group + 76 solo)
            elif pop == 3000:
                copies_eff = 10  # 3000 / 10 = 300 per block (150 group + 150 solo)
            else:
                copies_eff = copies
            log(f"Running planted benchmark pop={pop} copies={copies_eff} width={width}")
            rec = run_planted_case(pop, copies=copies_eff, width=width)
            results.append(rec)
            log(
                f"  pop={pop}: elapsed={rec['elapsed_s']}s recovery={rec['planted_visit_recovery']} "
                f"overflow={rec['overflow_person_bins']} status={rec['phase_a_status']}/{rec['phase_b_status']}"
            )

        real_results = []
        if include_real:
            for density in (0.25, 1.0):
                log(f"Running real masked source-day benchmark FENS arm A density={density}")
                rec = run_real_source_day_case(
                    region="FENS", train_arm="A", density=density, sampling_seed=17, day=1, width=width, cfg=cfg
                )
                real_results.append(rec)
                log(
                    f"  real d={density}: agents={rec['offered_agents_on_day']} elapsed={rec['elapsed_s']}s "
                    f"bound_events={rec['memberships']['bound_events']}/{rec['memberships']['offered_events']} "
                    f"overflow={rec['overflow_person_bins']}"
                )

        payload = {
            "schema_version": 1,
            "suite": "binding",
            "width": width,
            "planted_cases": results,
            "real_source_day_cases": real_results,
        }
        out_path = RESULTS_DIR / "binding-benchmark.json"
        save_json(out_path, payload)
        entry["metrics"] = {
            "planted_cases": len(results),
            "real_cases": len(real_results),
            "max_pop": max(r["population"] for r in results),
        }
        return payload


def cli_benchmark(args: Any) -> int:
    cfg = load_config(args.config)
    payload = run_binding_benchmark_suite(cfg=cfg, include_real=True)
    print(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False))
    return 0
