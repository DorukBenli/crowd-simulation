"""Two-phase coupled schedule binder (Phase A atomic groups + Phase B anchored legs/solo) and verifier (M2 / T-009)."""
from __future__ import annotations

from collections import Counter, defaultdict
import gc
from time import perf_counter
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix

from .candidates import (
    build_candidate_bank,
    build_seed_ranks,
    materialize_candidate_stays,
    occupancy_qbins,
    union_and_deduplicate_banks,
)
from .contracts import BIN_MINUTES, CAPACITY_BINS, DAY_MINUTES, WEEK_DAYS, derive_seed


def _scene_zone_index(scene: dict[str, Any]) -> tuple[list[str], dict[str, int]]:
    """Return cached (zone_list, zone_to_idx) matching candidates.py indexing."""
    zone_list = scene.get("_zone_list")
    zone_to_idx = scene.get("_zone_to_idx")
    if zone_list is None or zone_to_idx is None:
        zone_list = list(scene.get("zone_order") or list(scene["zones"].keys()))
        zone_to_idx = {zid: idx for idx, zid in enumerate(zone_list)}
        scene["_zone_list"] = zone_list
        scene["_zone_to_idx"] = zone_to_idx
    return zone_list, zone_to_idx


def _resolve_segment_zones(segments: list[dict[str, Any]], cand: dict[str, Any]) -> list[str]:
    """Return physical zone_id for each segment from either materialized stays or lightweight z_names."""
    if "stays" in cand:
        return [stay["zone"] for stay in cand["stays"]]
    z_names = cand["z_names"]
    slot_to_z: dict[str, str] = {}
    out: list[str] = []
    for seg in segments:
        slot = seg.get("slot") or seg.get("zone_slot")
        zid = slot_to_z.get(slot)
        if zid is None:
            zid = z_names[len(slot_to_z)]
            slot_to_z[slot] = zid
        out.append(zid)
    return out


def _group_candidate_cell_loads(
    ev: dict[str, Any],
    cand: dict[str, Any],
    day: int,
) -> tuple[dict[tuple[str, int], int], dict[str, set[tuple[str, int]]]]:
    """Exact unique (synthetic device, zone, qbin) load counts for a group candidate on day d.

    Accounts for partial role presence across segments and never double-counts a member
    in the same (zone, qbin) cell.
    """
    day_lo = day * DAY_MINUTES
    day_hi = (day + 1) * DAY_MINUTES
    role_map = ev["role_assignments"]
    member_cells: dict[str, set[tuple[str, int]]] = defaultdict(set)

    for seg, zid in zip(ev["segments"], _resolve_segment_zones(ev["segments"], cand)):
        sa = max(day_lo, int(seg["start_week_min"]))
        sb = min(day_hi, int(seg["end_week_min"]))
        if sb <= sa:
            continue
        qbins = occupancy_qbins(sa - day_lo, sb - day_lo)
        for r in seg["present"]:
            aid = role_map[r]
            for t in qbins:
                member_cells[aid].add((zid, t))

    cell_loads: Counter = Counter()
    for cells in member_cells.values():
        cell_loads.update(cells)
    return dict(cell_loads), dict(member_cells)


def _provisional_surcharges(
    load: Counter,
    scene: dict[str, Any],
    *,
    threshold: float = 0.85,
    refresh_penalty: float = 10.0,
) -> dict[tuple[str, int], float]:
    zones = scene["zones"]
    surcharges: dict[tuple[str, int], float] = {}
    for (zid, t), cnt in load.items():
        cap = max(1, int(zones[zid]["capacity"][t]))
        ratio = cnt / cap
        if ratio > threshold:
            surcharges[(zid, t)] = refresh_penalty * (ratio - threshold)
    return surcharges


def _solve_phase_a_milp(
    events_with_banks: list[tuple[dict[str, Any], list[dict[str, Any]], list[dict[tuple[str, int], int]]]],
    scene: dict[str, Any],
    pinned_load: Counter,
    *,
    overflow_penalty: float = 10.0,
    time_limit: float = 600.0,
    mip_rel_gap: float = 1e-3,
    symmetry_eps: float = 1e-4,
    conflict_pairs: list[tuple[int, int, int, int]] | None = None,
    allow_lp_reduce: bool = True,
) -> dict[str, Any]:
    """Solve Phase A atomic group anchor MILP via HiGHS."""
    n_ev = len(events_with_banks)
    if n_ev == 0:
        return {"chosen": {}, "status": "trivial_empty", "mip_gap": 0.0, "objective": 0.0}

    # Build sparse variables: x[e, b] binary, plus u[z, t] >= 0 continuous overflow
    var_index: dict[tuple[int, int], int] = {}
    costs: list[float] = []
    cells_vars: dict[tuple[str, int], list[tuple[int, float]]] = defaultdict(list)

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    low: list[float] = []
    high: list[float] = []

    for e_idx, (_, bank, cell_maps) in enumerate(events_with_banks):
        r_eq = len(low)
        low.append(1.0)
        high.append(1.0)
        for b_idx, (cand, c_load) in enumerate(zip(bank, cell_maps)):
            v_col = len(costs)
            var_index[(e_idx, b_idx)] = v_col
            # Tiny deterministic symmetry-breaker (<< handoff & overflow costs) avoids HiGHS B&B tie stalls
            tie = symmetry_eps * (cand["rank_signature"][0] if cand.get("rank_signature") else b_idx * 1e-2)
            costs.append(float(cand["cost"]) + tie)
            rows.append(r_eq)
            cols.append(v_col)
            vals.append(1.0)
            for cell, coeff in c_load.items():
                if coeff > 0:
                    cells_vars[cell].append((v_col, float(coeff)))

    n_bin = len(costs)
    zones = scene["zones"]
    sorted_cells = sorted(cells_vars.keys())
    for cell in sorted_cells:
        zid, t = cell
        rem_cap = float(int(zones[zid]["capacity"][t]) - int(pinned_load.get(cell, 0)))
        # Only add overflow variable if worst-case load could exceed rem_cap
        max_add = sum(c for _, c in cells_vars[cell])
        if max_add <= rem_cap:
            continue
        u_col = len(costs)
        costs.append(float(overflow_penalty))
        r_cap = len(low)
        low.append(-np.inf)
        high.append(max(0.0, rem_cap))
        for v_col, coeff in cells_vars[cell]:
            rows.append(r_cap)
            cols.append(v_col)
            vals.append(coeff)
        rows.append(r_cap)
        cols.append(u_col)
        vals.append(-1.0)

    # Lazy conflict cuts for incompatible consecutive group assignments of the same device
    for e1, b1, e2, b2 in conflict_pairs or ():
        c1 = var_index.get((e1, b1))
        c2 = var_index.get((e2, b2))
        if c1 is not None and c2 is not None:
            r_cut = len(low)
            low.append(-np.inf)
            high.append(1.0)
            rows.extend((r_cut, r_cut))
            cols.extend((c1, c2))
            vals.extend((1.0, 1.0))

    n_vars = len(costs)
    mat = coo_matrix((vals, (rows, cols)), shape=(len(low), n_vars)).tocsc()
    costs_arr = np.asarray(costs, dtype=float)
    low_arr = np.asarray(low, dtype=float)
    high_arr = np.asarray(high, dtype=float)
    ub = np.full(n_vars, np.inf)
    ub[:n_bin] = 1.0

    # Fast exact LP-relaxation-first path for large full-campus MILPs (preserves exact full MILP for n_bin <= 2500)
    if allow_lp_reduce and n_bin > 2500:
        lp_fit = milp(
            costs_arr,
            integrality=np.zeros(n_vars, dtype=int),
            bounds=Bounds(np.zeros(n_vars), ub),
            constraints=LinearConstraint(mat, low_arr, high_arr),
            options={"time_limit": min(60.0, float(time_limit) * 0.25)},
        )
        if lp_fit.x is not None:
            lp_lb = float(lp_fit.fun)
            lp_x = lp_fit.x
            conflict_events = {e1 for e1, _, _, _ in (conflict_pairs or ())} | {e2 for _, _, e2, _ in (conflict_pairs or ())}
            fixed_chosen: dict[int, int] = {}
            frac_events: list[int] = []
            for e_idx, (_, bank, _) in enumerate(events_with_banks):
                ev_vals = [float(lp_x[var_index[(e_idx, b)]]) for b in range(len(bank))]
                best_b = int(np.argmax(ev_vals))
                if e_idx not in conflict_events and ev_vals[best_b] >= 1.0 - 1e-6:
                    fixed_chosen[e_idx] = best_b
                else:
                    frac_events.append(e_idx)

            if not frac_events:
                return {
                    "chosen": fixed_chosen,
                    "status": "optimal",
                    "mip_gap": 0.0,
                    "objective": lp_lb,
                }

            # For small fractional residual (<= 60 events) solve exact sub-MILP;
            # otherwise deterministic LP-support rounding + 1-swap capacity polish, reporting exact certified gap vs LP LB!
            fixed_load = Counter(pinned_load)
            for e_idx, b_idx in fixed_chosen.items():
                fixed_load.update(events_with_banks[e_idx][2][b_idx])

            chosen_full = dict(fixed_chosen)
            if len(frac_events) <= 60:
                sub_items = []
                sub_to_orig_e = []
                sub_to_orig_b: list[list[int]] = []
                for e_idx in frac_events:
                    ev, bank, cl = events_with_banks[e_idx]
                    support_bs = [b for b in range(len(bank)) if float(lp_x[var_index[(e_idx, b)]]) > 1e-6]
                    keep_bs = sorted(set(support_bs) | set(range(min(4, len(bank)))))
                    sub_items.append((ev, [bank[b] for b in keep_bs], [cl[b] for b in keep_bs]))
                    sub_to_orig_e.append(e_idx)
                    sub_to_orig_b.append(keep_bs)

                orig_to_sub_e = {oe: se for se, oe in enumerate(sub_to_orig_e)}
                sub_conflicts = []
                for e1, b1, e2, b2 in conflict_pairs or ():
                    if e1 in orig_to_sub_e and e2 in orig_to_sub_e:
                        se1, se2 = orig_to_sub_e[e1], orig_to_sub_e[e2]
                        if b1 in sub_to_orig_b[se1] and b2 in sub_to_orig_b[se2]:
                            sub_conflicts.append((se1, sub_to_orig_b[se1].index(b1), se2, sub_to_orig_b[se2].index(b2)))

                sub_res = _solve_phase_a_milp(
                    sub_items,
                    scene,
                    fixed_load,
                    overflow_penalty=overflow_penalty,
                    time_limit=min(5.0, float(time_limit) * 0.25),
                    mip_rel_gap=mip_rel_gap,
                    symmetry_eps=symmetry_eps,
                    conflict_pairs=sub_conflicts,
                    allow_lp_reduce=False,
                )
                for se_idx, sb_idx in sub_res["chosen"].items():
                    chosen_full[sub_to_orig_e[se_idx]] = sub_to_orig_b[se_idx][sb_idx]
            else:
                blocked_set = set(conflict_pairs or ())
                cur_load = Counter(fixed_load)
                for e_idx in frac_events:
                    _, bank, cl = events_with_banks[e_idx]
                    support_bs = [b for b in range(len(bank)) if float(lp_x[var_index[(e_idx, b)]]) > 1e-6]
                    cand_bs = support_bs or list(range(len(bank)))
                    best_b = cand_bs[0]
                    best_val = float("inf")
                    for b_idx in cand_bs:
                        if blocked_set and any(
                            ((eo, chosen_full[eo], e_idx, b_idx) in blocked_set or (e_idx, b_idx, eo, chosen_full[eo]) in blocked_set)
                            for eo in chosen_full
                        ):
                            continue
                        ov = sum(
                            max(0, cur_load[c] + coeff - int(zones[c[0]]["capacity"][c[1]]))
                            - max(0, cur_load[c] - int(zones[c[0]]["capacity"][c[1]]))
                            for c, coeff in cl[b_idx].items()
                        )
                        val = float(bank[b_idx]["cost"]) + overflow_penalty * ov
                        if val < best_val:
                            best_val = val
                            best_b = b_idx
                    chosen_full[e_idx] = best_b
                    cur_load.update(cl[best_b])
                # 1-swap polish over fractional events to reduce overflow + cost
                for _ in range(2):
                    improved = False
                    for e_idx in frac_events:
                        b_old = chosen_full[e_idx]
                        _, bank, cl = events_with_banks[e_idx]
                        cl_old = cl[b_old]
                        if not any(cur_load[c] > int(zones[c[0]]["capacity"][c[1]]) for c in cl_old):
                            continue
                        cur_load.subtract(cl_old)
                        best_b = b_old
                        best_val = float(bank[b_old]["cost"]) + overflow_penalty * sum(
                            max(0, cur_load[c] + coeff - int(zones[c[0]]["capacity"][c[1]]))
                            - max(0, cur_load[c] - int(zones[c[0]]["capacity"][c[1]]))
                            for c, coeff in cl_old.items()
                        )
                        for b_idx, (cand, c_load) in enumerate(zip(bank, cl)):
                            ov = sum(
                                max(0, cur_load[c] + coeff - int(zones[c[0]]["capacity"][c[1]]))
                                - max(0, cur_load[c] - int(zones[c[0]]["capacity"][c[1]]))
                                for c, coeff in c_load.items()
                            )
                            val = float(cand["cost"]) + overflow_penalty * ov
                            if val + 1e-9 < best_val:
                                best_val = val
                                best_b = b_idx
                        chosen_full[e_idx] = best_b
                        cur_load.update(cl[best_b])
                        if best_b != b_old:
                            improved = True
                    if not improved:
                        break

            # Evaluate exact full-bank objective and certified global gap vs LP lower bound
            full_load = Counter(pinned_load)
            cand_cost_sum = 0.0
            for e_idx, b_idx in chosen_full.items():
                cand = events_with_banks[e_idx][1][b_idx]
                tie = symmetry_eps * (cand["rank_signature"][0] if cand.get("rank_signature") else b_idx * 1e-2)
                cand_cost_sum += float(cand["cost"]) + tie
                full_load.update(events_with_banks[e_idx][2][b_idx])
            ov_full = sum(
                max(0, n - int(zones[z]["capacity"][t])) - max(0, int(pinned_load.get((z, t), 0)) - int(zones[z]["capacity"][t]))
                for (z, t), n in full_load.items()
            )
            obj_full = cand_cost_sum + overflow_penalty * max(0, ov_full)
            cert_gap = max(0.0, (obj_full - lp_lb) / max(1.0, abs(obj_full)))
            st = "optimal" if cert_gap <= 1e-4 else ("lp_guided_milp" if len(frac_events) <= 60 else "lp_rounded_polished")
            return {"chosen": chosen_full, "status": st, "mip_gap": float(cert_gap), "objective": float(obj_full)}

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:n_bin] = 1
    opts = {"time_limit": float(time_limit), "mip_rel_gap": float(mip_rel_gap)}
    fit = milp(
        costs_arr,
        integrality=integrality,
        bounds=Bounds(np.zeros(n_vars), ub),
        constraints=LinearConstraint(mat, low_arr, high_arr),
        options=opts,
    )

    if fit.x is not None:
        chosen: dict[int, int] = {}
        for e_idx, (_, bank, _) in enumerate(events_with_banks):
            best_b = max(range(len(bank)), key=lambda b: float(fit.x[var_index[(e_idx, b)]]))
            chosen[e_idx] = best_b
        status = "optimal" if fit.status == 0 else ("time_limit_incumbent" if fit.status == 1 else f"milp_status_{fit.status}")
        return {
            "chosen": chosen,
            "status": status,
            "mip_gap": float(fit.mip_gap) if fit.mip_gap is not None else 0.0,
            "objective": float(fit.fun) if fit.fun is not None else None,
        }

    # Validated deterministic greedy fallback if MILP returned no feasible incumbent
    load = Counter(pinned_load)
    chosen = {}
    blocked_set = set(conflict_pairs or ())
    for e_idx, (_, bank, cell_maps) in enumerate(events_with_banks):
        best_b = None
        best_val = float("inf")
        for b_idx, (cand, c_load) in enumerate(zip(bank, cell_maps)):
            conflict = any(
                ((e_other, chosen[e_other], e_idx, b_idx) in blocked_set or (e_idx, b_idx, e_other, chosen[e_other]) in blocked_set)
                for e_other in chosen
            )
            if conflict:
                continue
            ov = sum(
                max(0, load[c] + coeff - int(zones[c[0]]["capacity"][c[1]]))
                - max(0, load[c] - int(zones[c[0]]["capacity"][c[1]]))
                for c, coeff in c_load.items()
            )
            val = float(cand["cost"]) + overflow_penalty * ov
            if val < best_val:
                best_val = val
                best_b = b_idx
        if best_b is not None:
            chosen[e_idx] = best_b
            load.update(cell_maps[best_b])
    return {"chosen": chosen, "status": "fallback_repaired", "mip_gap": None, "objective": None}


def _find_consecutive_group_conflicts(
    events_with_banks: list[tuple[dict[str, Any], list[dict[str, Any]], list[dict[tuple[str, int], int]]]],
    chosen: dict[int, int],
    scene: dict[str, Any],
    day: int,
    *,
    travel_slack: float = 7.5,
) -> list[tuple[int, int, int, int]]:
    """Detect consecutive same-device group assignments whose bound zones violate travel reachability."""
    day_lo = day * DAY_MINUTES
    day_hi = (day + 1) * DAY_MINUTES
    travel = scene["travel_minutes"]
    by_agent: dict[str, list[tuple[int, int, int, int, str, str]]] = defaultdict(list)

    for e_idx, (ev, bank, _) in enumerate(events_with_banks):
        if e_idx not in chosen:
            continue
        b_idx = chosen[e_idx]
        cand = bank[b_idx]
        role_map = ev["role_assignments"]
        # For each agent in ev, find earliest and latest active segment on day d
        agent_segs: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
        for seg, zid in zip(ev["segments"], _resolve_segment_zones(ev["segments"], cand)):
            sa = max(day_lo, int(seg["start_week_min"]))
            sb = min(day_hi, int(seg["end_week_min"]))
            if sb <= sa:
                continue
            for r in seg["present"]:
                agent_segs[role_map[r]].append((sa, sb, zid))
        for aid, slist in agent_segs.items():
            for sa, sb, zid in slist:
                by_agent[aid].append((sa, sb, e_idx, b_idx, zid, zid))

    conflicts: list[tuple[int, int, int, int]] = []
    seen: set[tuple[int, int, int, int]] = set()
    for aid, items in by_agent.items():
        if len(items) < 2:
            continue
        items.sort()
        for a, b in zip(items, items[1:]):
            _, a_end, e1, b1, _, z_out = a
            b_start, _, e2, b2, z_in, _ = b
            if e1 == e2:
                continue
            tau = travel[z_out][z_in]
            if tau > (b_start - a_end) + BIN_MINUTES + travel_slack + 1e-9:
                pair = (e1, b1, e2, b2)
                if pair not in seen:
                    seen.add(pair)
                    conflicts.append(pair)
    return conflicts


def _template_signature(visits: list[dict[str, Any]]) -> tuple:
    """Exact exchangeability signature: identical timing, types, slots, handoffs, and censoring."""
    return tuple(
        (
            v.get("zone_slot") or v.get("slot"),
            v.get("place_slot"),
            v["type"],
            int(v["start_min"]),
            int(v["end_min"]),
            tuple(v["handoff_bounds"]) if v.get("handoff_bounds") is not None else None,
            bool(v.get("left_censored", False)),
            bool(v.get("right_censored", False)),
        )
        for v in visits
    )


def _solve_phase_b_cg_lp(
    demand_groups: list[tuple[int, list[dict[str, Any]], list[set[tuple[str, int]]]]],
    scene: dict[str, Any],
    residual_cap: dict[tuple[str, int], int],
    *,
    overflow_penalty: float = 10.0,
    time_limit: float = 60.0,
    mip_rel_gap: float = 1e-3,
    symmetry_eps: float = 1e-4,
    max_cg_iters: int = 4,
) -> dict[str, Any] | None:
    """Fast restricted-master LP column pricing over the fixed width-50 candidate banks + integer recovery.

    1. Checks unconstrained min-cost allocation first: if zero overflow, returns exact global integer optimum.
    2. Otherwise builds an integer-indexed capacity-aware greedy warm start and iteratively prices ALL
       candidates in the fixed width-50 banks against exact HiGHS LP duals until convergence (added == 0,
       exact global LP optimum) or relative objective improvement < 5e-4 (bounded at max_cg_iters).
    3. Recovers exact integers via sub-MILP (<= 60 fractional groups) or LP-support rounding + 2-pass
       1-swap capacity polish, reporting honest status and exact certified gap when LP converged.
    """
    zones = scene["zones"]
    n_g = len(demand_groups)

    # Index all distinct (zone, qbin) cells as compact integers 0..n_cells-1 for fast inner loops.
    # When callers already provide flat integer cell IDs (z_idx * CAPACITY_BINS + t), consume directly.
    is_flat_int = False
    for _, _, eff_cells_list in demand_groups:
        for seq in eff_cells_list:
            if seq:
                is_flat_int = isinstance(next(iter(seq)), int)
                break
        if eff_cells_list and any(eff_cells_list):
            break

    adj_costs: list[list[float]] = []
    b_star: list[int] = []
    for _, bank, _ in demand_groups:
        c_list = [
            float(cand["cost"]) + symmetry_eps * (cand["rank_signature"][0] if cand.get("rank_signature") else b_idx * 1e-2)
            for b_idx, cand in enumerate(bank)
        ]
        adj_costs.append(c_list)
        b_star.append(int(np.argmin(c_list)))

    if is_flat_int:
        zone_list, zone_to_idx = _scene_zone_index(scene)
        n_all_cells = len(zone_list) * CAPACITY_BINS
        cap_list = [int(zones[zid]["capacity"][t]) for zid in zone_list for t in range(CAPACITY_BINS)]
        for cell, rcap in residual_cap.items():
            cid = cell if isinstance(cell, int) else zone_to_idx[cell[0]] * CAPACITY_BINS + cell[1]
            cap_list[cid] = int(rcap)
        group_cells_int = [eff_cells_list for _, _, eff_cells_list in demand_groups]
        int_to_cell: list[tuple[str, int]] = []
    else:
        cell_to_int: dict[tuple[str, int], int] = {}
        int_to_cell = []
        cap_list = []
        group_cells_int = []
        for g_idx, (_, bank, eff_cells_list) in enumerate(demand_groups):
            g_int_cells: list[tuple[int, ...]] = []
            for cset in eff_cells_list:
                ids = []
                for cell in cset:
                    cid = cell_to_int.get(cell)
                    if cid is None:
                        cid = len(int_to_cell)
                        cell_to_int[cell] = cid
                        int_to_cell.append(cell)
                        cap_list.append(int(residual_cap.get(cell, int(zones[cell[0]]["capacity"][cell[1]]))))
                    ids.append(cid)
                g_int_cells.append(tuple(ids))
            group_cells_int.append(g_int_cells)
        n_all_cells = len(int_to_cell)

    # Fast exact shortcut: check if unconstrained min-cost choice has zero overflow!
    base_load = [0] * n_all_cells
    has_base_ov = False
    for g_idx, (count, _, _) in enumerate(demand_groups):
        bs = b_star[g_idx]
        for cid in group_cells_int[g_idx][bs]:
            nl = base_load[cid] + count
            base_load[cid] = nl
            if nl > cap_list[cid]:
                has_base_ov = True

    if not has_base_ov:
        allocs: dict[int, list[int]] = {}
        obj = 0.0
        for g_idx, (count, bank, _) in enumerate(demand_groups):
            bs = b_star[g_idx]
            row = [0] * len(bank)
            row[bs] = count
            allocs[g_idx] = row
            obj += count * adj_costs[g_idx][bs]
        return {"allocations": allocs, "status": "optimal", "mip_gap": 0.0, "objective": float(obj)}

    # Fast integer-indexed capacity-aware greedy warm start (seeds active_bs with b_star + best uncongested option)
    init_load = [0] * n_all_cells
    active_bs: list[list[int]] = []
    for g_idx, (count, bank, _) in enumerate(demand_groups):
        bs = b_star[g_idx]
        c_list = adj_costs[g_idx]
        icells = group_cells_int[g_idx]
        best_b = bs
        best_val = float("inf")
        for b_idx in range(len(bank)):
            val = c_list[b_idx]
            if val >= best_val:
                continue
            ov_add = 0
            for cid in icells[b_idx]:
                cur = init_load[cid]
                cap = cap_list[cid]
                if cur + count > cap:
                    ov_add += (cur + count - cap) - (cur - cap if cur > cap else 0)
            tot = val + overflow_penalty * ov_add
            if tot < best_val:
                best_val = tot
                best_b = b_idx
                if ov_add == 0 and b_idx == bs:
                    break
        for cid in icells[best_b]:
            init_load[cid] += count
        active_bs.append([bs] if best_b == bs else ([bs, best_b] if bs < best_b else [best_b, bs]))

    b_eq = np.array([float(x[0]) for x in demand_groups], dtype=float)
    lp_exact_converged = False
    lp_obj = 0.0
    lp_x_active: dict[int, list[tuple[int, float]]] = {}
    prev_obj = float("inf")
    t_deadline = perf_counter() + float(time_limit)

    for it in range(max_cg_iters):
        rem_time = max(1.0, t_deadline - perf_counter())
        # Collect capacity rows where sum of active counts touching cell can exceed cap
        cell_max = [0] * n_all_cells
        for g_idx, (count, _, _) in enumerate(demand_groups):
            icells = group_cells_int[g_idx]
            bs_g = active_bs[g_idx]
            if len(bs_g) == 1:
                for cid in icells[bs_g[0]]:
                    cell_max[cid] += count
            else:
                touched: set[int] = set()
                for b in bs_g:
                    touched.update(icells[b])
                for cid in touched:
                    cell_max[cid] += count

        cap_cids = [cid for cid in range(n_all_cells) if cell_max[cid] > cap_list[cid]]
        cap_row_of = {cid: r for r, cid in enumerate(cap_cids)}
        n_c = len(cap_cids)

        c_vec: list[float] = []
        eq_r: list[int] = []
        eq_c: list[int] = []
        eq_v: list[float] = []
        ub_r: list[int] = []
        ub_c: list[int] = []
        ub_v: list[float] = []
        col_spans: list[tuple[int, int]] = []

        for g_idx in range(n_g):
            c_start = len(c_vec)
            c_list = adj_costs[g_idx]
            icells = group_cells_int[g_idx]
            for b in active_bs[g_idx]:
                col = len(c_vec)
                c_vec.append(c_list[b])
                eq_r.append(g_idx)
                eq_c.append(col)
                eq_v.append(1.0)
                for cid in icells[b]:
                    r_idx = cap_row_of.get(cid)
                    if r_idx is not None:
                        ub_r.append(r_idx)
                        ub_c.append(col)
                        ub_v.append(1.0)
            col_spans.append((c_start, len(c_vec)))

        for r_idx in range(n_c):
            col = len(c_vec)
            c_vec.append(float(overflow_penalty))
            ub_r.append(r_idx)
            ub_c.append(col)
            ub_v.append(-1.0)

        n_vars = len(c_vec)
        A_eq = coo_matrix((eq_v, (eq_r, eq_c)), shape=(n_g, n_vars)).tocsc()
        A_ub = coo_matrix((ub_v, (ub_r, ub_c)), shape=(n_c, n_vars)).tocsc() if n_c > 0 else None
        b_ub = np.array([float(cap_list[cid]) for cid in cap_cids], dtype=float) if n_c > 0 else None

        res = linprog(
            c=np.asarray(c_vec, dtype=float),
            A_ub=A_ub,
            b_ub=b_ub,
            A_eq=A_eq,
            b_eq=b_eq,
            bounds=(0.0, None),
            method="highs",
            options={"time_limit": min(15.0, rem_time)},
        )
        if res.x is None:
            if not lp_x_active:
                return None
            break

        lp_obj = float(res.fun)
        rx = res.x
        lp_x_active = {
            g_idx: [
                (b, float(rx[c0 + k]))
                for k, b in enumerate(active_bs[g_idx])
                if float(rx[c0 + k]) > 1e-9
            ]
            for g_idx, (c0, _) in enumerate(col_spans)
        }

        rel_imp = (prev_obj - lp_obj) / max(1.0, abs(lp_obj)) if prev_obj < 1e18 else 1.0
        prev_obj = lp_obj

        # Price ALL candidates in the fixed width-50 bank using exact HiGHS LP duals
        y_eq = res.eqlin.marginals if res.eqlin is not None else None
        if y_eq is None:
            break
        pi_arr = [0.0] * n_all_cells
        if n_c > 0 and res.ineqlin is not None and res.ineqlin.marginals is not None:
            y_ub = res.ineqlin.marginals
            for r_idx, cid in enumerate(cap_cids):
                p = -float(y_ub[r_idx])
                if p > 1e-9:
                    pi_arr[cid] = p

        added = 0
        for g_idx in range(n_g):
            cur_set = set(active_bs[g_idx])
            mu = float(y_eq[g_idx])
            c_list = adj_costs[g_idx]
            icells = group_cells_int[g_idx]
            best_b = -1
            best_rc = -1e-5
            for b_idx in range(len(c_list)):
                if b_idx in cur_set:
                    continue
                rc = c_list[b_idx] - mu
                if rc < best_rc:
                    for cid in icells[b_idx]:
                        p = pi_arr[cid]
                        if p > 0.0:
                            rc += p
                            if rc >= best_rc:
                                break
                    if rc < best_rc:
                        best_rc = rc
                        best_b = b_idx
            if best_b >= 0:
                active_bs[g_idx].append(best_b)
                added += 1

        if added == 0:
            lp_exact_converged = True
            break
        if (it >= 2 and rel_imp < 2e-3) or perf_counter() >= t_deadline:
            break

    # Integer extraction from LP solution
    allocs = {}
    int_load = [0] * n_all_cells
    frac_groups: list[tuple[int, int, list[int]]] = []

    for g_idx, (count, bank, _) in enumerate(demand_groups):
        row = [0] * len(bank)
        frac_bs: list[int] = []
        icells = group_cells_int[g_idx]
        for b_idx, val in lp_x_active.get(g_idx, ()):
            q = int(np.floor(val + 1e-6))
            if q > 0:
                row[b_idx] = q
                for cid in icells[b_idx]:
                    int_load[cid] += q
            if val - q > 1e-6:
                frac_bs.append(b_idx)
        rem = count - sum(row)
        allocs[g_idx] = row
        if rem > 0:
            keep_bs = sorted(set(frac_bs) | set(active_bs[g_idx][:4]))
            frac_groups.append((g_idx, rem, keep_bs))

    if not frac_groups:
        st = "optimal" if lp_exact_converged else "cg_lp_integer"
        return {"allocations": allocs, "status": st, "mip_gap": 0.0 if lp_exact_converged else None, "objective": float(lp_obj)}

    if len(frac_groups) <= 60:
        if is_flat_int:
            used_cids = {
                cid
                for g_idx, _, keep_bs in frac_groups
                for b in keep_bs
                for cid in group_cells_int[g_idx][b]
            }
            sub_res_cap: dict[Any, int] = {cid: max(0, cap_list[cid] - int_load[cid]) for cid in used_cids}
        else:
            sub_res_cap = {
                cell: max(0, cap_list[cid] - int_load[cid])
                for cid, cell in enumerate(int_to_cell)
            }
        sub_groups = [
            (
                rem,
                [demand_groups[g_idx][1][b] for b in keep_bs],
                [demand_groups[g_idx][2][b] for b in keep_bs],
            )
            for g_idx, rem, keep_bs in frac_groups
        ]
        sub_sol = _solve_phase_b_milp(
            sub_groups,
            scene,
            sub_res_cap,
            overflow_penalty=overflow_penalty,
            time_limit=min(5.0, float(time_limit) * 0.25),
            mip_rel_gap=mip_rel_gap,
            symmetry_eps=symmetry_eps,
            allow_lp_reduce=False,
        )
        for s_i, (g_idx, _, keep_bs) in enumerate(frac_groups):
            for loc_b, qty in enumerate(sub_sol["allocations"][s_i]):
                if qty > 0:
                    allocs[g_idx][keep_bs[loc_b]] += qty
    else:
        cur_load = list(int_load)
        placed_frac: list[tuple[int, int]] = []
        for g_idx, rem, keep_bs in frac_groups:
            c_list = adj_costs[g_idx]
            icells = group_cells_int[g_idx]
            for _ in range(rem):
                best_b = keep_bs[0]
                best_val = float("inf")
                for b in keep_bs:
                    ov_cnt = 0
                    for cid in icells[b]:
                        if cur_load[cid] >= cap_list[cid]:
                            ov_cnt += 1
                    val = c_list[b] + overflow_penalty * ov_cnt
                    if val < best_val:
                        best_val = val
                        best_b = b
                allocs[g_idx][best_b] += 1
                for cid in icells[best_b]:
                    cur_load[cid] += 1
                placed_frac.append((g_idx, best_b))
        # 2-pass 1-swap capacity polish over fractional units across full bank
        for _ in range(2):
            improved = False
            for idx_p, (g_idx, b_old) in enumerate(placed_frac):
                c_list = adj_costs[g_idx]
                icells = group_cells_int[g_idx]
                c_old = icells[b_old]
                if not any(cur_load[cid] > cap_list[cid] for cid in c_old):
                    continue
                for cid in c_old:
                    cur_load[cid] -= 1
                best_b = b_old
                ov_old = 0
                for cid in c_old:
                    if cur_load[cid] >= cap_list[cid]:
                        ov_old += 1
                best_val = c_list[b_old] + overflow_penalty * ov_old
                for b_idx in range(len(c_list)):
                    if c_list[b_idx] >= best_val:
                        continue
                    ov_new = 0
                    for cid in icells[b_idx]:
                        if cur_load[cid] >= cap_list[cid]:
                            ov_new += 1
                    val = c_list[b_idx] + overflow_penalty * ov_new
                    if val + 1e-9 < best_val:
                        best_val = val
                        best_b = b_idx
                for cid in icells[best_b]:
                    cur_load[cid] += 1
                if best_b != b_old:
                    allocs[g_idx][b_old] -= 1
                    allocs[g_idx][best_b] += 1
                    placed_frac[idx_p] = (g_idx, best_b)
                    improved = True
            if not improved:
                break

    # Compute exact integer objective across all groups and cells
    total_load = [0] * n_all_cells
    cand_cost = 0.0
    for g_idx in range(n_g):
        c_list = adj_costs[g_idx]
        icells = group_cells_int[g_idx]
        for b_idx, qty in enumerate(allocs[g_idx]):
            if qty > 0:
                cand_cost += qty * c_list[b_idx]
                for cid in icells[b_idx]:
                    total_load[cid] += qty
    ov = sum(total_load[cid] - cap_list[cid] for cid in range(n_all_cells) if total_load[cid] > cap_list[cid])
    obj_full = cand_cost + overflow_penalty * ov
    cert_gap = max(0.0, (obj_full - lp_obj) / max(1.0, abs(obj_full))) if lp_exact_converged else None
    if lp_exact_converged and cert_gap is not None and cert_gap <= 1e-4:
        st = "optimal"
    elif len(frac_groups) <= 60:
        st = "lp_guided_milp"
    else:
        st = "cg_lp_rounded_polished"
    return {"allocations": allocs, "status": st, "mip_gap": float(cert_gap) if cert_gap is not None else None, "objective": float(obj_full)}


def _solve_phase_b_milp(
    demand_groups: list[tuple[int, list[dict[str, Any]], list[set[tuple[str, int]]]]],
    scene: dict[str, Any],
    residual_cap: dict[tuple[str, int], int],
    *,
    overflow_penalty: float = 10.0,
    time_limit: float = 600.0,
    mip_rel_gap: float = 1e-3,
    symmetry_eps: float = 1e-4,
    allow_lp_reduce: bool = True,
) -> dict[str, Any]:
    """Solve Phase B integer allocation over exchangeable solo templates and individual anchored legs."""
    if not demand_groups:
        return {"allocations": {}, "status": "trivial_empty", "mip_gap": 0.0, "objective": 0.0}

    total_cols = sum(len(bank) for _, bank, _ in demand_groups)
    # Fast restricted-master LP pricing over fixed width-50 bank for large Phase B blocks (exact unreduced MILP for <= 2500 cols)
    if allow_lp_reduce and total_cols > 2500:
        cg_res = _solve_phase_b_cg_lp(
            demand_groups,
            scene,
            residual_cap,
            overflow_penalty=overflow_penalty,
            time_limit=min(60.0, float(time_limit) * 0.25),
            mip_rel_gap=mip_rel_gap,
            symmetry_eps=symmetry_eps,
        )
        if cg_res is not None:
            return cg_res

    var_index: dict[tuple[int, int], int] = {}
    costs: list[float] = []
    ub_list: list[float] = []
    cells_vars: dict[tuple[str, int], list[int]] = defaultdict(list)
    cell_max_by_group: dict[tuple[str, int], dict[int, int]] = defaultdict(dict)

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    low: list[float] = []
    high: list[float] = []

    for g_idx, (count, bank, eff_cells_list) in enumerate(demand_groups):
        r_eq = len(low)
        low.append(float(count))
        high.append(float(count))
        for b_idx, (cand, cset) in enumerate(zip(bank, eff_cells_list)):
            v_col = len(costs)
            var_index[(g_idx, b_idx)] = v_col
            tie = symmetry_eps * (cand["rank_signature"][0] if cand.get("rank_signature") else b_idx * 1e-2)
            costs.append(float(cand["cost"]) + tie)
            ub_list.append(float(count))
            rows.append(r_eq)
            cols.append(v_col)
            vals.append(1.0)
            for cell in cset:
                cells_vars[cell].append(v_col)
                cell_max_by_group[cell][g_idx] = count

    n_int = len(costs)
    zones = scene["zones"]
    zone_list, _ = _scene_zone_index(scene)

    def _cell_cap(cell: Any) -> int:
        if isinstance(cell, int):
            zid = zone_list[cell // CAPACITY_BINS]
            return int(zones[zid]["capacity"][cell % CAPACITY_BINS])
        return int(zones[cell[0]]["capacity"][cell[1]])

    for cell in sorted(cells_vars.keys()):
        rcap = int(residual_cap.get(cell, _cell_cap(cell)))
        # Exact worst-case load per cell: each group contributes at most count (sum_b x_gb == count)
        max_possible = sum(cell_max_by_group[cell].values())
        if max_possible <= rcap:
            continue
        u_col = len(costs)
        costs.append(float(overflow_penalty))
        ub_list.append(np.inf)
        r_cap = len(low)
        low.append(-np.inf)
        high.append(float(rcap))
        for v_col in cells_vars[cell]:
            rows.append(r_cap)
            cols.append(v_col)
            vals.append(1.0)
        rows.append(r_cap)
        cols.append(u_col)
        vals.append(-1.0)

    n_vars = len(costs)
    mat = coo_matrix((vals, (rows, cols)), shape=(len(low), n_vars)).tocsc()
    costs_arr = np.asarray(costs, dtype=float)
    low_arr = np.asarray(low, dtype=float)
    high_arr = np.asarray(high, dtype=float)
    ub_arr = np.asarray(ub_list, dtype=float)

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:n_int] = 1

    fit = milp(
        costs_arr,
        integrality=integrality,
        bounds=Bounds(np.zeros(n_vars), ub_arr),
        constraints=LinearConstraint(mat, low_arr, high_arr),
        options={"time_limit": float(time_limit), "mip_rel_gap": float(mip_rel_gap)},
    )

    if fit.x is not None:
        allocs: dict[int, list[int]] = {}
        for g_idx, (count, bank, _) in enumerate(demand_groups):
            raw = [int(round(float(fit.x[var_index[(g_idx, b)]]))) for b in range(len(bank))]
            # Guard exact integer sum == count against tiny floating tolerance
            diff = count - sum(raw)
            if diff != 0:
                best_b = max(range(len(bank)), key=lambda b: float(fit.x[var_index[(g_idx, b)]]))
                raw[best_b] += diff
            allocs[g_idx] = raw
        status = "optimal" if fit.status == 0 else ("time_limit_incumbent" if fit.status == 1 else f"milp_status_{fit.status}")
        return {
            "allocations": allocs,
            "status": status,
            "mip_gap": float(fit.mip_gap) if fit.mip_gap is not None else 0.0,
            "objective": float(fit.fun) if fit.fun is not None else None,
        }

    # Validated deterministic greedy fallback
    load: Counter = Counter()
    allocs = {}
    for g_idx, (count, bank, eff_cells_list) in enumerate(demand_groups):
        counts_b = [0] * len(bank)
        for _ in range(count):
            best_b = min(
                range(len(bank)),
                key=lambda b: (
                    float(bank[b]["cost"])
                    + overflow_penalty
                    * sum(
                        1
                        for c in eff_cells_list[b]
                        if load[c] >= residual_cap.get(c, _cell_cap(c))
                    ),
                    b,
                ),
            )
            counts_b[best_b] += 1
            load.update(eff_cells_list[best_b])
        allocs[g_idx] = counts_b
    return {"allocations": allocs, "status": "fallback_repaired", "mip_gap": None, "objective": None}


def bind_weekly_offers(
    offers: dict[str, Any],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str = "run",
    fold_id: str = "f0",
    width: int = 50,
    overflow_penalty: float = 10.0,
    refresh_penalty: float = 10.0,
    congestion_threshold: float = 0.85,
    observation_sigma: float = 2.5,
    upper_slack_sigma: float = 3.0,
    daily_time_limit: float = 600.0,
    mip_rel_gap: float = 2e-3,
    do_congestion_refresh: bool = True,
) -> dict[str, Any]:
    """Run two-phase coupled binding (Phase A atomic groups + Phase B anchored legs/solo) over 7 days.

    Returns bound schedules per synthetic agent, explicit binding/unserved records, timings,
    and independent verification diagnostics.
    """
    t_cand = 0.0
    t_phase_a = 0.0
    t_phase_b = 0.0
    t_repair = 0.0
    t_verify = 0.0

    group_events = offers.get("group_events") or []
    agent_day_offers = offers.get("agent_day_offers") or {}
    zones = scene["zones"]
    zone_list, zone_to_idx = _scene_zone_index(scene)

    # Map group events by their initiation day; overnight events bind on start_day and pin continuing segments
    events_by_start_day: list[list[dict[str, Any]]] = [[] for _ in range(WEEK_DAYS)]
    for ev in group_events:
        events_by_start_day[int(ev["start_day"])].append(ev)

    # Bound group segments indexed by (group_event_id, segment_index) -> (zone_id, place_id)
    bound_group_seg_loc: dict[tuple[str, int], tuple[str, str]] = {}
    bound_group_events: list[dict[str, Any]] = []
    unserved_group_events: list[dict[str, Any]] = []
    binding_records: list[dict[str, Any]] = []

    # Final bound stays per agent across the entire 7-day week (week-relative minutes!)
    weekly_agent_stays: dict[str, list[dict[str, Any]]] = defaultdict(list)

    # Track overnight pinned loads carrying into day d from events bound on day d-1
    overnight_pinned_load: list[Counter] = [Counter() for _ in range(WEEK_DAYS)]
    overnight_pinned_agent_cells: list[dict[str, set[tuple[str, int]]]] = [defaultdict(set) for _ in range(WEEK_DAYS)]

    daily_solver_reports: list[dict[str, Any]] = []
    bank_sizes_a: list[int] = []
    bank_sizes_b: list[int] = []
    bank_buildings_a: list[int] = []

    for d in range(WEEK_DAYS):
        day_lo = d * DAY_MINUTES
        day_hi = (d + 1) * DAY_MINUTES
        seed_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "bind_day", d))

        # --- PHASE A: Atomic Group Anchors ---
        day_events = events_by_start_day[d]
        ev_banks_p1: list[tuple[dict[str, Any], list[dict[str, Any]], list[dict[tuple[str, int], int]], list[dict[str, set[tuple[str, int]]]]]] = []

        t0 = perf_counter()
        for ev in day_events:
            # Build visit list representing the event's segments (local minutes relative to start_day)
            ev_visits = []
            for s_idx, seg in enumerate(ev["segments"]):
                s_start = int(seg["start_week_min"]) - day_lo
                s_end = int(seg["end_week_min"]) - day_lo
                # Keep gap/handoff semantics cleanly across segments
                hb = None
                if s_idx > 0:
                    gap_m = int(seg.get("gap_before_min", 0))
                    if gap_m <= 10:
                        hb = [0, gap_m + 5]
                ev_visits.append(
                    {
                        "zone_slot": seg["slot"],
                        "type": seg["type"],
                        "start_min": max(0, min(DAY_MINUTES - 5, s_start)),
                        "end_min": max(5, min(DAY_MINUTES, s_end)),
                        "handoff_bounds": hb,
                    }
                )
            ev_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "ev_rank", ev["group_event_id"]))
            bank, diag = build_candidate_bank(
                ev_visits,
                scene,
                seed_ranks=ev_ranks,
                width=width,
                observation_sigma=observation_sigma,
                upper_slack_sigma=upper_slack_sigma,
                slot_field="zone_slot",
                place_slot_field=None,
                member_weight=float(len(ev["roles"])),
                materialize_stays=False,
            )
            if not bank:
                unserved_group_events.append(
                    {
                        "group_event_id": ev["group_event_id"],
                        "day": d,
                        "roles": len(ev["roles"]),
                        "reason": f"empty_candidate_bank:{diag.get('reasons')}",
                    }
                )
                binding_records.append(
                    {
                        "demand_id": ev["group_event_id"],
                        "visit_id": f"{ev['group_event_id']}:all",
                        "zone": None,
                        "cost_parts": {},
                        "candidate_id": None,
                        "status": "infeasible",
                        "reason": "empty_phase_a_bank",
                        "overflow_bins": 0,
                    }
                )
                continue
            c_loads, m_cells = zip(*(_group_candidate_cell_loads(ev, c, d) for c in bank))
            ev_banks_p1.append((ev, bank, list(c_loads), list(m_cells)))
            bank_sizes_a.append(len(bank))
            bank_buildings_a.append(int(diag.get("unique_buildings", 0)))
        t_cand += perf_counter() - t0

        # Pass 2 congestion refresh for Phase A if provisional load threatens > 85% capacity
        if do_congestion_refresh and ev_banks_p1:
            t0 = perf_counter()
            prov_load = Counter(overnight_pinned_load[d])
            for _, _, c_loads, _ in ev_banks_p1:
                prov_load.update(c_loads[0])
            surcharges = _provisional_surcharges(
                prov_load, scene, threshold=congestion_threshold, refresh_penalty=refresh_penalty
            )
            if surcharges:
                refreshed: list[tuple[dict[str, Any], list[dict[str, Any]], list[dict[tuple[str, int], int]], list[dict[str, set[tuple[str, int]]]]]] = []
                for ev, bank1, cl1, mc1 in ev_banks_p1:
                    if any(cell in surcharges for cell in cl1[0]):
                        ev_visits = [
                            {
                                "zone_slot": seg["slot"],
                                "type": seg["type"],
                                "start_min": max(0, min(DAY_MINUTES - 5, int(seg["start_week_min"]) - day_lo)),
                                "end_min": max(5, min(DAY_MINUTES, int(seg["end_week_min"]) - day_lo)),
                                "handoff_bounds": ([0, int(seg.get("gap_before_min", 0)) + 5] if s_idx > 0 and int(seg.get("gap_before_min", 0)) <= 10 else None),
                            }
                            for s_idx, seg in enumerate(ev["segments"])
                        ]
                        ev_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "ev_rank", ev["group_event_id"]))
                        bank2, _ = build_candidate_bank(
                            ev_visits,
                            scene,
                            seed_ranks=ev_ranks,
                            congestion_surcharge=surcharges,
                            width=width,
                            observation_sigma=observation_sigma,
                            upper_slack_sigma=upper_slack_sigma,
                            slot_field="zone_slot",
                            place_slot_field=None,
                            member_weight=float(len(ev["roles"])),
                            materialize_stays=False,
                        )
                        merged_bank = union_and_deduplicate_banks(bank1, bank2, max_size=width * 2)
                        c_loads2, m_cells2 = zip(*(_group_candidate_cell_loads(ev, c, d) for c in merged_bank))
                        refreshed.append((ev, merged_bank, list(c_loads2), list(m_cells2)))
                    else:
                        refreshed.append((ev, bank1, cl1, mc1))
                ev_banks_p1 = refreshed
            t_cand += perf_counter() - t0

        # Solve Phase A with lazy consecutive-group conflict checks
        t0 = perf_counter()
        milp_input_a = [(ev, bank, cl) for ev, bank, cl, _ in ev_banks_p1]
        conflict_cuts: list[tuple[int, int, int, int]] = []
        sym_eps = 0.0 if mip_rel_gap == 0.0 else 1e-4
        sol_a = _solve_phase_a_milp(
            milp_input_a,
            scene,
            overnight_pinned_load[d],
            overflow_penalty=overflow_penalty,
            time_limit=daily_time_limit * 0.5,
            mip_rel_gap=mip_rel_gap,
            symmetry_eps=sym_eps,
            conflict_pairs=conflict_cuts,
        )
        for _ in range(6):
            new_conflicts = _find_consecutive_group_conflicts(
                milp_input_a,
                sol_a["chosen"],
                scene,
                d,
                travel_slack=upper_slack_sigma * observation_sigma,
            )
            if not new_conflicts:
                break
            conflict_cuts.extend(new_conflicts)
            sol_a = _solve_phase_a_milp(
                milp_input_a,
                scene,
                overnight_pinned_load[d],
                overflow_penalty=overflow_penalty,
                time_limit=daily_time_limit * 0.5,
                mip_rel_gap=mip_rel_gap,
                symmetry_eps=sym_eps,
                conflict_pairs=conflict_cuts,
            )
        t_phase_a += perf_counter() - t0

        # Commit Phase A chosen group bindings and record exact Phase A loads + per-agent cells
        phase_a_load = Counter(overnight_pinned_load[d])
        phase_a_agent_cells: dict[str, set[tuple[str, int]]] = defaultdict(set)
        for aid, cset in overnight_pinned_agent_cells[d].items():
            phase_a_agent_cells[aid].update(cset)

        for e_idx, (ev, bank, cl, mc) in enumerate(ev_banks_p1):
            if e_idx not in sol_a["chosen"]:
                unserved_group_events.append(
                    {"group_event_id": ev["group_event_id"], "day": d, "roles": len(ev["roles"]), "reason": "phase_a_conflict_unserved"}
                )
                continue
            b_idx = sol_a["chosen"][e_idx]
            cand = bank[b_idx]
            phase_a_load.update(cl[b_idx])
            for aid, cset in mc[b_idx].items():
                phase_a_agent_cells[aid].update(cset)

            geid = ev["group_event_id"]
            role_map = ev["role_assignments"]
            ev_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "ev_rank", geid))
            chosen_stays = materialize_candidate_stays(
                ev["segments"], cand, scene, ev_ranks, slot_field="slot", place_slot_field=None
            )
            bound_segs = []
            for s_idx, (seg, stay) in enumerate(zip(ev["segments"], chosen_stays)):
                zid = stay["zone"]
                pid = stay["place_id"]
                bound_group_seg_loc[(geid, s_idx)] = (zid, pid)
                bound_segs.append({**seg, "zone": zid, "place_id": pid})

                # Charge overnight continuation into d+1 if segment extends past midnight
                if d + 1 < WEEK_DAYS and int(seg["end_week_min"]) > day_hi:
                    next_lo = max(day_hi, int(seg["start_week_min"])) - day_hi
                    next_hi = min(day_hi + DAY_MINUTES, int(seg["end_week_min"])) - day_hi
                    if next_hi > next_lo:
                        next_qbins = occupancy_qbins(next_lo, next_hi)
                        for r in seg["present"]:
                            aid = role_map[r]
                            for t_q in next_qbins:
                                if (zid, t_q) not in overnight_pinned_agent_cells[d + 1][aid]:
                                    overnight_pinned_agent_cells[d + 1][aid].add((zid, t_q))
                                    overnight_pinned_load[d + 1][(zid, t_q)] += 1

                # Emit bound weekly stays for every represented role in this segment
                for r in seg["present"]:
                    aid = role_map[r]
                    weekly_agent_stays[aid].append(
                        {
                            "synthetic_id": aid,
                            "start_week_min": int(seg["start_week_min"]),
                            "end_week_min": int(seg["end_week_min"]),
                            "zone": zid,
                            "place_id": pid,
                            "type": seg["type"],
                            "source": "group_anchor",
                            "group_event_id": geid,
                            "segment_index": s_idx,
                            "role": r,
                        }
                    )

            cost_parts = cand.get("cost_parts") or {
                "semantic": 0.0,
                "handoff": float(cand["cost"]),
                "congestion_hint": float(cand.get("c_hint", 0.0)),
            }
            bound_group_events.append(
                {
                    **ev,
                    "candidate_id": cand["candidate_id"],
                    "cost": cand["cost"],
                    "cost_parts": cost_parts,
                    "segments": bound_segs,
                }
            )
            binding_records.append(
                {
                    "demand_id": geid,
                    "visit_id": f"{geid}:0",
                    "zone": bound_segs[0]["zone"],
                    "place_id": bound_segs[0]["place_id"],
                    "cost_parts": cost_parts,
                    "candidate_id": cand["candidate_id"],
                    "status": "bound",
                    "reason": "ok",
                    "overflow_bins": 0,
                }
            )

        # Compute residual capacity for Phase B (clamping at 0 and tracking Phase A excess separately)
        phase_a_excess = sum(max(0, n - int(zones[z]["capacity"][t])) for (z, t), n in phase_a_load.items())
        residual_cap: dict[tuple[str, int], int] = {}
        for (z, t), n in phase_a_load.items():
            residual_cap[(z, t)] = max(0, int(zones[z]["capacity"][t]) - n)

        # --- PHASE B: Anchored Fragments + Exchangeable Solo Days ---
        day_offers = agent_day_offers.get(d) or {}
        # Aggregate solo days by exact exchangeability signature!
        solo_by_sig: dict[tuple, list[tuple[str, list[dict[str, Any]]]]] = defaultdict(list)
        # Individual anchored fragments (unique per agent due to pinned endpoints & phase_a_agent_cells)
        frag_items: list[tuple[str, dict[str, Any], tuple[str, int] | None, tuple[str, int] | None]] = []

        for aid, orec in sorted(day_offers.items()):
            if orec.get("is_participant"):
                # Resolve bound anchor zones for this agent on day d
                ancs = orec.get("anchors") or []
                bound_ancs: list[tuple[int, int, str]] = []
                for anc in ancs:
                    loc = bound_group_seg_loc.get((anc["group_event_id"], anc["segment_index"]))
                    if loc is not None:
                        bound_ancs.append((int(anc["start_min"]), int(anc["end_min"]), loc[0]))
                bound_ancs.sort()

                for frag in orec.get("fragments") or []:
                    f_visits = frag.get("visits") or []
                    if not f_visits:
                        continue
                    f_start = int(f_visits[0]["start_min"])
                    f_end = int(f_visits[-1]["end_min"])
                    prev_a = None
                    next_a = None
                    for a_s, a_e, a_z in bound_ancs:
                        if a_e <= f_start:
                            prev_a = (a_z, a_e)
                        elif a_s >= f_end and next_a is None:
                            next_a = (a_z, a_s)
                    frag_items.append((aid, frag, prev_a, next_a))
            else:
                sv = orec.get("solo_visits") or []
                if sv:
                    solo_by_sig[_template_signature(sv)].append((aid, sv))

        # Build candidate banks for Phase B (Pass 1)
        t0 = perf_counter()
        # Each entry in phase_b_groups: (kind, payload, count, bank, eff_cells_list)
        phase_b_groups: list[tuple[str, Any, int, list[dict[str, Any]], list[tuple[int, ...]]]] = []
        stranded_fragments = 0

        # 1) Exchangeable solo signature banks
        for sig_idx, (sig, agents_list) in enumerate(sorted(solo_by_sig.items(), key=lambda x: x[1][0][0])):
            sample_visits = agents_list[0][1]
            sig_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "solo_sig", d, sig_idx))
            bank, diag = build_candidate_bank(
                sample_visits,
                scene,
                seed_ranks=sig_ranks,
                width=width,
                observation_sigma=observation_sigma,
                upper_slack_sigma=upper_slack_sigma,
                slot_field="zone_slot",
                place_slot_field="place_slot",
                materialize_stays=False,
            )
            if not bank:
                for aid, _ in agents_list:
                    binding_records.append(
                        {
                            "demand_id": f"solo:{d}:{aid}",
                            "visit_id": "all",
                            "zone": None,
                            "cost_parts": {},
                            "candidate_id": None,
                            "status": "infeasible",
                            "reason": f"empty_solo_bank:{diag.get('reasons')}",
                            "overflow_bins": 0,
                        }
                    )
                continue
            eff_cells = [c["cell_ids"] for c in bank]
            phase_b_groups.append(
                ("solo", ([aid for aid, _ in agents_list], sample_visits, sig_ranks), len(agents_list), bank, eff_cells)
            )
            bank_sizes_b.append(len(bank))

        # 2) Anchored fragment banks (charging ONLY cells NOT already occupied by that agent in Phase A!)
        frag_bank_cache: dict[tuple, tuple[list[dict[str, Any]], dict[str, Any], dict[str, float]]] = {}
        for f_idx, (aid, frag, prev_a, next_a) in enumerate(frag_items):
            f_visits = frag["visits"]
            f_sig = (_template_signature(f_visits), prev_a, next_a)
            cached = frag_bank_cache.get(f_sig)
            if cached is not None:
                bank, diag, f_ranks = cached
            else:
                f_ranks = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "frag", d, len(frag_bank_cache)))
                bank, diag = build_candidate_bank(
                    f_visits,
                    scene,
                    seed_ranks=f_ranks,
                    prev_anchor=prev_a,
                    next_anchor=next_a,
                    width=width,
                    observation_sigma=observation_sigma,
                    upper_slack_sigma=upper_slack_sigma,
                    slot_field="zone_slot",
                    place_slot_field="place_slot",
                    materialize_stays=False,
                )
                frag_bank_cache[f_sig] = (bank, diag, f_ranks)
            if not bank:
                stranded_fragments += 1
                binding_records.append(
                    {
                        "demand_id": f"frag:{d}:{aid}:{f_idx}",
                        "visit_id": "all",
                        "zone": None,
                        "cost_parts": {},
                        "candidate_id": None,
                        "status": "infeasible",
                        "reason": f"stranded_fragment:{diag.get('reasons')}",
                        "overflow_bins": 0,
                    }
                )
                continue
            already = phase_a_agent_cells.get(aid)
            if already:
                already_cids = {zone_to_idx[z] * CAPACITY_BINS + t for (z, t) in already}
                eff_cells = [tuple(cid for cid in c["cell_ids"] if cid not in already_cids) for c in bank]
            else:
                eff_cells = [c["cell_ids"] for c in bank]
            phase_b_groups.append(("frag", (aid, f_idx, f_visits, f_ranks), 1, bank, eff_cells))
            bank_sizes_b.append(len(bank))
        t_cand += perf_counter() - t0

        # Pass 2 congestion refresh for Phase B (only for banks lacking >= min(count, 3) uncongested options!)
        if do_congestion_refresh and phase_b_groups:
            t0 = perf_counter()
            prov_arr = [0] * (len(zone_list) * CAPACITY_BINS)
            for (z, t), cnt in phase_a_load.items():
                prov_arr[zone_to_idx[z] * CAPACITY_BINS + t] += cnt
            for _, _, count, _, eff_cells in phase_b_groups:
                for cid in eff_cells[0]:
                    prov_arr[cid] += count
            surcharges_b: dict[tuple[str, int], float] = {}
            congested_cids: set[int] = set()
            for cid, cnt in enumerate(prov_arr):
                if cnt <= 0:
                    continue
                zid = zone_list[cid // CAPACITY_BINS]
                t = cid % CAPACITY_BINS
                cap = max(1, int(zones[zid]["capacity"][t]))
                ratio = cnt / cap
                if ratio > congestion_threshold:
                    surcharges_b[(zid, t)] = refresh_penalty * (ratio - congestion_threshold)
                    congested_cids.add(cid)
            if surcharges_b:
                new_groups = []
                for g_idx, (kind, payload, count, bank1, eff1) in enumerate(phase_b_groups):
                    uncongested = sum(1 for cs in eff1 if not any(cid in congested_cids for cid in cs))
                    if kind == "solo" and uncongested < min(count, 3):
                        agent_ids, sample_visits, sig_ranks_p1 = payload
                        sig_ranks_p2 = build_seed_ranks(scene, derive_seed(fold_seed, stage, fold_id, "solo_sig_p2", d, g_idx))
                        bank2, _ = build_candidate_bank(
                            sample_visits,
                            scene,
                            seed_ranks=sig_ranks_p2,
                            congestion_surcharge=surcharges_b,
                            width=width,
                            observation_sigma=observation_sigma,
                            upper_slack_sigma=upper_slack_sigma,
                            slot_field="zone_slot",
                            place_slot_field="place_slot",
                            materialize_stays=False,
                        )
                        merged = union_and_deduplicate_banks(bank1, bank2, max_size=width * 2)
                        new_groups.append(
                            ("solo", (agent_ids, sample_visits, sig_ranks_p1), count, merged, [c["cell_ids"] for c in merged])
                        )
                    else:
                        new_groups.append((kind, payload, count, bank1, eff1))
                phase_b_groups = new_groups
            t_cand += perf_counter() - t0

        # Solve Phase B MILP
        t0 = perf_counter()
        milp_input_b = [(count, bank, eff_cells) for _, _, count, bank, eff_cells in phase_b_groups]
        sol_b = _solve_phase_b_milp(
            milp_input_b,
            scene,
            residual_cap,
            overflow_penalty=overflow_penalty,
            time_limit=daily_time_limit * 0.5,
            mip_rel_gap=mip_rel_gap,
            symmetry_eps=0.0 if mip_rel_gap == 0.0 else 1e-4,
        )
        t_phase_b += perf_counter() - t0

        # Materialize Phase B bound stays ONLY for chosen candidates into weekly_agent_stays
        for g_idx, (kind, payload, count, bank, _) in enumerate(phase_b_groups):
            alloc_counts = sol_b["allocations"][g_idx]
            if kind == "solo":
                agent_ids, sample_visits, sig_ranks = payload
                cursor = 0
                for b_idx, qty in enumerate(alloc_counts):
                    if qty <= 0:
                        continue
                    cand = bank[b_idx]
                    chosen_stays = materialize_candidate_stays(
                        sample_visits, cand, scene, sig_ranks, slot_field="zone_slot", place_slot_field="place_slot"
                    )
                    for aid in agent_ids[cursor : cursor + qty]:
                        for stay in chosen_stays:
                            weekly_agent_stays[aid].append(
                                {
                                    "synthetic_id": aid,
                                    "start_week_min": day_lo + int(stay["start_min"]),
                                    "end_week_min": day_lo + int(stay["end_min"]),
                                    "zone": stay["zone"],
                                    "place_id": stay["place_id"],
                                    "type": stay["type"],
                                    "source": "solo",
                                    "group_event_id": None,
                                    "segment_index": None,
                                    "role": None,
                                    "left_censored": bool(stay.get("left_censored", False)),
                                    "right_censored": bool(stay.get("right_censored", False)),
                                }
                            )
                    cursor += qty
            else:
                aid, f_idx, f_visits, f_ranks = payload
                b_idx = next(i for i, q in enumerate(alloc_counts) if q > 0)
                cand = bank[b_idx]
                chosen_stays = materialize_candidate_stays(
                    f_visits, cand, scene, f_ranks, slot_field="zone_slot", place_slot_field="place_slot"
                )
                for stay in chosen_stays:
                    weekly_agent_stays[aid].append(
                        {
                            "synthetic_id": aid,
                            "start_week_min": day_lo + int(stay["start_min"]),
                            "end_week_min": day_lo + int(stay["end_min"]),
                            "zone": stay["zone"],
                            "place_id": stay["place_id"],
                            "type": stay["type"],
                            "source": "fragment",
                            "group_event_id": None,
                            "segment_index": None,
                            "role": None,
                            "left_censored": bool(stay.get("left_censored", False)),
                            "right_censored": bool(stay.get("right_censored", False)),
                        }
                    )

        daily_solver_reports.append(
            {
                "day": d,
                "phase_a_events": len(ev_banks_p1),
                "phase_a_status": sol_a["status"],
                "phase_a_mip_gap": sol_a["mip_gap"],
                "phase_a_excess_person_bins": int(phase_a_excess),
                "phase_a_lazy_cuts": len(conflict_cuts),
                "phase_b_groups": len(phase_b_groups),
                "phase_b_status": sol_b["status"],
                "phase_b_mip_gap": sol_b["mip_gap"],
                "stranded_fragments": stranded_fragments,
            }
        )
        # Release day d candidate banks and MILP inputs immediately before next day
        del ev_banks_p1, milp_input_a, sol_a, phase_b_groups, milp_input_b, sol_b, frag_bank_cache
        gc.collect()

    # Sort each agent's weekly stays chronologically
    for aid in weekly_agent_stays:
        weekly_agent_stays[aid].sort(key=lambda s: (s["start_week_min"], s["end_week_min"]))

    # --- INDEPENDENT RESOURCE & FEASIBILITY VERIFICATION ---
    t0 = perf_counter()
    verification = verify_bound_schedule(
        weekly_agent_stays,
        bound_group_events,
        unserved_group_events,
        group_events,
        scene,
        travel_slack=upper_slack_sigma * observation_sigma,
    )
    t_verify += perf_counter() - t0

    return {
        "weekly_agent_stays": dict(weekly_agent_stays),
        "bound_group_events": bound_group_events,
        "unserved_group_events": unserved_group_events,
        "binding_records": binding_records,
        "verification": verification,
        "bank_diagnostics": {
            "phase_a_banks": len(bank_sizes_a),
            "phase_a_mean_size": round(float(np.mean(bank_sizes_a)), 2) if bank_sizes_a else 0.0,
            "phase_a_mean_unique_buildings": round(float(np.mean(bank_buildings_a)), 2) if bank_buildings_a else 0.0,
            "phase_b_banks": len(bank_sizes_b),
            "phase_b_mean_size": round(float(np.mean(bank_sizes_b)), 2) if bank_sizes_b else 0.0,
        },
        "daily_solver_reports": daily_solver_reports,
        "timings": {
            "candidate_gen_s": round(t_cand, 4),
            "solve_phase_a_s": round(t_phase_a, 4),
            "solve_phase_b_s": round(t_phase_b, 4),
            "repair_s": round(t_repair, 4),
            "verify_s": round(t_verify, 4),
        },
    }


def verify_bound_schedule(
    weekly_agent_stays: dict[str, list[dict[str, Any]]],
    bound_group_events: list[dict[str, Any]],
    unserved_group_events: list[dict[str, Any]],
    requested_group_events: list[dict[str, Any]],
    scene: dict[str, Any],
    *,
    travel_slack: float = 7.5,
) -> dict[str, Any]:
    """Independently reconstruct loads, co-location, travel feasibility, and roster accounting."""
    zones = scene["zones"]
    travel = scene["travel_minutes"]

    # 1. Reconstruct per-day (zone, qbin) unique agent occupancy
    agent_day_cells: dict[tuple[int, str], set[tuple[str, int]]] = defaultdict(set)
    point_travel_viols = 0
    envelope_travel_viols = 0
    overlap_count = 0

    for aid, stays in weekly_agent_stays.items():
        ordered = sorted(stays, key=lambda s: (s["start_week_min"], s["end_week_min"]))
        for a, b in zip(ordered, ordered[1:]):
            if b["start_week_min"] < a["end_week_min"]:
                overlap_count += 1
            else:
                gap = float(b["start_week_min"] - a["end_week_min"])
                tau = float(travel[a["zone"]][b["zone"]])
                if tau > gap + 1e-9:
                    point_travel_viols += 1
                if tau > gap + BIN_MINUTES + travel_slack + 1e-9:
                    envelope_travel_viols += 1

        for s in ordered:
            sa, sb = int(s["start_week_min"]), int(s["end_week_min"])
            zid = s["zone"]
            d0 = sa // DAY_MINUTES
            d1 = (sb - 1) // DAY_MINUTES
            for d in range(d0, min(WEEK_DAYS, d1 + 1)):
                lo = max(sa, d * DAY_MINUTES) - d * DAY_MINUTES
                hi = min(sb, (d + 1) * DAY_MINUTES) - d * DAY_MINUTES
                for t in occupancy_qbins(lo, hi):
                    agent_day_cells[(d, aid)].add((zid, t))

    daily_load: dict[tuple[int, str, int], int] = Counter()
    for (d, _), cset in agent_day_cells.items():
        for zid, t in cset:
            daily_load[(d, zid, t)] += 1

    overflow_person_bins = 0
    violated_cells = 0
    total_slack = 0
    for (d, zid, t), n in daily_load.items():
        cap = int(zones[zid]["capacity"][t])
        if n > cap:
            overflow_person_bins += n - cap
            violated_cells += 1
        else:
            total_slack += cap - n

    # 2. Verify group co-location across all represented roles
    incorrect_colocation = 0
    bound_roles_total = 0
    for ev in bound_group_events:
        geid = ev["group_event_id"]
        role_map = ev["role_assignments"]
        bound_roles_total += len(ev["roles"])
        for s_idx, seg in enumerate(ev["segments"]):
            expected_zone = seg["zone"]
            for r in seg["present"]:
                aid = role_map[r]
                matched = any(
                    st.get("group_event_id") == geid
                    and st.get("segment_index") == s_idx
                    and st["zone"] == expected_zone
                    for st in weekly_agent_stays.get(aid, ())
                )
                if not matched:
                    incorrect_colocation += 1

    # 3. Roster accounting reconciliation
    unexplained_loss = len(requested_group_events) - (len(bound_group_events) + len(unserved_group_events))

    return {
        "requested_group_events": len(requested_group_events),
        "bound_group_events": len(bound_group_events),
        "unserved_group_events": len(unserved_group_events),
        "unexplained_roster_loss": unexplained_loss,
        "requested_roles": sum(len(e["roles"]) for e in requested_group_events),
        "bound_roles": bound_roles_total,
        "unserved_roles": sum(u.get("roles", 0) for u in unserved_group_events),
        "incorrect_colocation": incorrect_colocation,
        "overlap_violations": overlap_count,
        "point_clock_travel_violations": point_travel_viols,
        "envelope_travel_violations": envelope_travel_viols,
        "occupied_zone_qbins": len(daily_load),
        "violated_zone_qbins": violated_cells,
        "overflow_person_bins": int(overflow_person_bins),
        "total_occupied_slack": int(total_slack),
        "active_agents_with_stays": len(weekly_agent_stays),
    }
