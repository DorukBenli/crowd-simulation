"""Pure stratified beam candidate builder with subplace constraints and 2-pass congestion refresh (M2 / T-008)."""
from __future__ import annotations

from collections import defaultdict
from math import ceil, log
from typing import Any

import numpy as np
from scipy.special import ndtr

from .contracts import BIN_MINUTES, CAPACITY_BIN_MINUTES, CAPACITY_BINS, DAY_MINUTES, derive_seed

_HANDOFF_LIKELIHOOD_CACHE: dict[tuple[float, float, float, float], float] = {}


def occupancy_qbins(start_min: int, end_min: int) -> range:
    """Quarter-hour capacity bins (0..95) intersecting half-open [start_min, end_min)."""
    a = max(0, int(start_min))
    b = min(DAY_MINUTES, int(end_min))
    if b <= a:
        return range(0)
    return range(a // CAPACITY_BIN_MINUTES, min(CAPACITY_BINS, ceil(b / CAPACITY_BIN_MINUTES)))


def build_seed_ranks(scene: dict[str, Any], seed: int) -> dict[str, float]:
    """Deterministic label-independent permutation ranks keyed by zone_id (from opaque index order).

    When physical zone IDs are carried in the same order under display-name swaps,
    seed ranks depend ONLY on the physical zone index + seed, never on display strings.
    """
    zone_order = scene.get("zone_order") or list(scene["zones"].keys())
    rng = np.random.default_rng(derive_seed(seed, "zone_rank_vec"))
    vals = rng.random(len(zone_order))
    return {zid: float(vals[idx]) for idx, zid in enumerate(zone_order)}


def _handoff_cost_and_check(
    tau: float,
    handoff_bounds: tuple[int, int] | list[int] | None,
    avail_gap: float,
    *,
    sigma: float = 2.5,
    upper_slack_sigma: float = 3.0,
    travel_weight: float = 1.0,
) -> tuple[bool, float, bool]:
    """Return (feasible, handoff_cost, point_clock_violation).

    - When handoff_bounds is not None (observed contiguous handoff): uses interval likelihood
      P(lo <= T <= hi | mean=tau, sd=sigma) and hard-rejects tau > hi + upper_slack_sigma * sigma.
    - When handoff_bounds is None (gap or pinned boundary): does NOT invent a handoff likelihood,
      but enforces physical reachability tau <= avail_gap + BIN_MINUTES + upper_slack_sigma * sigma.
    """
    slack = upper_slack_sigma * sigma
    point_viol = tau > avail_gap + 1e-9
    if handoff_bounds is not None:
        lo, hi = float(handoff_bounds[0]), float(handoff_bounds[1])
        if tau > hi + slack + 1e-9:
            return False, 0.0, point_viol
        if travel_weight <= 0.0:
            return True, 0.0, point_viol
        ckey = (tau, lo, hi, sigma)
        neg_log_p = _HANDOFF_LIKELIHOOD_CACHE.get(ckey)
        if neg_log_p is None:
            prob = float(ndtr((hi - tau) / sigma) - ndtr((lo - tau) / sigma))
            neg_log_p = -log(max(1e-12, prob))
            _HANDOFF_LIKELIHOOD_CACHE[ckey] = neg_log_p
        return True, travel_weight * neg_log_p, point_viol
    # Gap or boundary: check reachability including 5-min bin observation envelope
    if tau > avail_gap + BIN_MINUTES + slack + 1e-9:
        return False, 0.0, point_viol
    return True, 0.0, point_viol


def _resolve_subplaces_for_zone(
    zone: dict[str, Any],
    distinct_place_slots: list[str],
    seed_rank: float,
) -> dict[str, str] | None:
    """Assign distinct eligible place_ids under a bound zone to distinct place_slots.

    Returns None if the zone lacks enough distinct eligible place_ids (infeasible subplace constraint).
    """
    if not distinct_place_slots:
        return {}
    place_ids = zone.get("place_ids") or [zone["zone_id"]]
    if len(place_ids) < len(distinct_place_slots):
        return None
    # Deterministic label-independent rotation over place_ids using physical index offset
    n = len(place_ids)
    offset = int(seed_rank * n) % n
    out: dict[str, str] = {}
    for k, pslot in enumerate(distinct_place_slots):
        out[pslot] = place_ids[(offset + k) % n]
    return out


def _stratified_shortlist(
    compatible_zones: list[str],
    scene: dict[str, Any],
    seed_ranks: dict[str, float],
    slot_qbins: set[int],
    congestion_surcharge: dict[tuple[str, int], float] | None,
    cap_per_slot: int,
    member_weight: float = 1.0,
    pre_grouped_by_building: list[tuple[str, list[str]]] | None = None,
) -> list[tuple[float, str, str]]:
    """Building-stratified shortlist of (surcharge, zone_id, building) independent of display labels."""
    if congestion_surcharge is None and pre_grouped_by_building is not None:
        by_bldg_sorted: dict[str, list[tuple[float, float, str]]] = {}
        for bldg, zids in pre_grouped_by_building:
            items = [(0.0, seed_ranks[z], z) for z in zids]
            items.sort(key=lambda x: x[1])
            by_bldg_sorted[bldg] = items
        ordered_buildings = sorted(by_bldg_sorted.keys(), key=lambda b: by_bldg_sorted[b][0][1])
        by_building = by_bldg_sorted
    else:
        zones = scene["zones"]
        by_building = defaultdict(list)
        for zid in compatible_zones:
            bldg = zones[zid]["building"]
            surcharge = 0.0
            if congestion_surcharge and slot_qbins:
                surcharge = member_weight * sum(congestion_surcharge.get((zid, t), 0.0) for t in slot_qbins)
            by_building[bldg].append((surcharge, seed_ranks[zid], zid))
        for bldg in by_building:
            by_building[bldg].sort(key=lambda x: (x[0], x[1]))
        # Order buildings by (best surcharge, min physical seed rank) — NEVER alphabetically by display label!
        ordered_buildings = sorted(
            by_building.keys(),
            key=lambda b: (by_building[b][0][0], by_building[b][0][1]),
        )

    shortlist: list[tuple[float, str, str]] = []
    depth = 0
    while len(shortlist) < cap_per_slot:
        added_any = False
        for bldg in ordered_buildings:
            items = by_building[bldg]
            if depth < len(items):
                sc, _, zid = items[depth]
                shortlist.append((sc, zid, bldg))
                added_any = True
                if len(shortlist) >= cap_per_slot:
                    break
        if not added_any:
            break
        depth += 1
    return shortlist


def build_candidate_bank(
    visits: list[dict[str, Any]],
    scene: dict[str, Any],
    *,
    seed_ranks: dict[str, float],
    pinned_slots: dict[str, str] | None = None,
    prev_anchor: tuple[str, int] | None = None,
    next_anchor: tuple[str, int] | None = None,
    congestion_surcharge: dict[tuple[str, int], float] | None = None,
    width: int = 50,
    per_slot_cap: int = 16,
    travel_weight: float = 1.0,
    observation_sigma: float = 2.5,
    upper_slack_sigma: float = 3.0,
    slot_field: str = "zone_slot",
    place_slot_field: str | None = "place_slot",
    member_weight: float = 1.0,
    materialize_stays: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Pure candidate builder over injective zone slots with subplace resolution and building diversity."""
    if not visits:
        return [], {"status": "empty_template", "bank_size": 0, "unique_buildings": 0, "reasons": {}}

    zones = scene["zones"]
    travel = scene["travel_minutes"]
    pinned = dict(pinned_slots or {})
    reasons: dict[str, int] = defaultdict(int)

    # Extract ordered distinct zone slots, their type, qbins, and distinct place_slots sharing each zone_slot
    slot_order: list[str] = []
    slot_type: dict[str, str] = {}
    slot_qbins: dict[str, set[int]] = defaultdict(set)
    slot_place_slots: dict[str, list[str]] = defaultdict(list)

    for v in visits:
        zs = v.get(slot_field) or v.get("slot")
        if zs is None:
            raise ValueError(f"Visit missing slot field {slot_field!r}")
        kind = v["type"]
        if zs not in slot_type:
            slot_order.append(zs)
            slot_type[zs] = kind
        elif slot_type[zs] != kind:
            return [], {"status": "infeasible", "bank_size": 0, "unique_buildings": 0, "reasons": {"conflicting_slot_type": 1}}
        slot_qbins[zs].update(occupancy_qbins(v["start_min"], v["end_min"]))
        if place_slot_field and place_slot_field in v:
            ps = v[place_slot_field]
            if ps not in slot_place_slots[zs]:
                slot_place_slots[zs].append(ps)

    # Cache static integer-indexed arrays & zone metadata on scene object
    zones_by_type = scene.get("_zones_by_type_cache")
    zone_bldg = scene.get("_zone_building_cache")
    zones_by_type_bldg = scene.get("_zones_by_type_bldg_cache")
    zone_list = scene.get("_zone_list")
    zone_to_idx = scene.get("_zone_to_idx")
    travel_mat = scene.get("_travel_mat")
    zone_bldg_idx = scene.get("_zone_bldg_idx")
    zone_place_ids = scene.get("_zone_place_ids")
    if (
        zones_by_type is None
        or zone_bldg is None
        or zones_by_type_bldg is None
        or travel_mat is None
        or zone_bldg_idx is None
    ):
        zone_list = list(scene.get("zone_order") or list(zones.keys()))
        zone_to_idx = {zid: idx for idx, zid in enumerate(zone_list)}
        n_z = len(zone_list)
        travel_mat = np.empty((n_z, n_z), dtype=np.float64)
        zbt: dict[str, list[str]] = defaultdict(list)
        zbt_b: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        zb_map: dict[str, str] = {}
        bldg_to_idx: dict[str, int] = {}
        zb_idx_list: list[int] = []
        z_pids_list: list[list[str]] = []
        for i, zid in enumerate(zone_list):
            zrec = zones[zid]
            k = zrec["type"]
            b = zrec["building"]
            zb_map[zid] = b
            zbt[k].append(zid)
            zbt_b[k][b].append(zid)
            b_i = bldg_to_idx.setdefault(b, len(bldg_to_idx))
            zb_idx_list.append(b_i)
            z_pids_list.append(zrec.get("place_ids") or [zid])
            t_row = travel[zid]
            for j, z2 in enumerate(zone_list):
                travel_mat[i, j] = float(t_row[z2])
        zones_by_type = dict(zbt)
        zone_bldg = zb_map
        zones_by_type_bldg = {k: list(bmap.items()) for k, bmap in zbt_b.items()}
        zone_bldg_idx = np.asarray(zb_idx_list, dtype=np.int32)
        zone_place_ids = z_pids_list
        scene["_zone_list"] = zone_list
        scene["_zone_to_idx"] = zone_to_idx
        scene["_travel_mat"] = travel_mat
        scene["_zone_bldg_idx"] = zone_bldg_idx
        scene["_zone_place_ids"] = zone_place_ids
        scene["_zones_by_type_cache"] = zones_by_type
        scene["_zone_building_cache"] = zone_bldg
        scene["_zones_by_type_bldg_cache"] = zones_by_type_bldg

    # Build slot shortlists
    slot_options: list[list[tuple[float, str, str]]] = []
    shortlist_buildings: dict[str, int] = {}
    for zs in slot_order:
        kind = slot_type[zs]
        need_sub = len(slot_place_slots[zs])
        if zs in pinned:
            pz = pinned[zs]
            if pz not in zones or zones[pz]["type"] != kind:
                reasons["pinned_zone_type_mismatch"] += 1
                return [], {"status": "infeasible", "bank_size": 0, "unique_buildings": 0, "reasons": dict(reasons)}
            if len(zones[pz].get("place_ids") or [pz]) < need_sub:
                reasons["insufficient_subplaces_in_zone"] += 1
                return [], {"status": "infeasible", "bank_size": 0, "unique_buildings": 0, "reasons": dict(reasons)}
            sc = member_weight * sum((congestion_surcharge or {}).get((pz, t), 0.0) for t in slot_qbins[zs])
            slot_options.append([(sc, pz, zone_bldg[pz])])
            shortlist_buildings[zs] = 1
            continue

        all_of_kind = zones_by_type.get(kind, ())
        if need_sub <= 1:
            compat = all_of_kind
            pre_bldg = zones_by_type_bldg.get(kind)
            n_bldgs = len(pre_bldg) if pre_bldg is not None else 0
        else:
            compat = [zid for zid in all_of_kind if len(zone_place_ids[zone_to_idx[zid]]) >= need_sub]
            pre_bldg = None
            n_bldgs = len({zone_bldg[z] for z in compat}) if compat else 0

        if not compat:
            if all_of_kind:
                reasons["insufficient_subplaces_in_zone"] += 1
            else:
                reasons[f"no_zone_of_type:{kind}"] += 1
            return [], {"status": "infeasible", "bank_size": 0, "unique_buildings": 0, "reasons": dict(reasons)}

        eff_cap = max(per_slot_cap, n_bldgs)
        opts = _stratified_shortlist(
            compat,
            scene,
            seed_ranks,
            slot_qbins[zs],
            congestion_surcharge,
            eff_cap,
            member_weight=member_weight,
            pre_grouped_by_building=pre_bldg,
        )
        slot_options.append(opts)
        shortlist_buildings[zs] = len({b for _, _, b in opts})

    # Pre-compute transition pairs triggered at each step_idx using integer slot indices + per-tau lookup tables!
    visit_slots = [v.get(slot_field) or v.get("slot") for v in visits]
    slot_pos = {zs: idx for idx, zs in enumerate(slot_order)}
    visit_pos = [slot_pos[s] for s in visit_slots]
    first_pos = visit_pos[0]
    last_pos = visit_pos[-1]

    def _eval_tau(
        tau_tbl: dict[float, tuple[bool, float, int]],
        tau: float,
        hb: tuple[int, int] | list[int] | None,
        avail: float,
    ) -> tuple[bool, float, int]:
        cached = tau_tbl.get(tau)
        if cached is not None:
            return cached
        ok, hc, pv = _handoff_cost_and_check(
            tau,
            hb,
            avail,
            sigma=observation_sigma,
            upper_slack_sigma=upper_slack_sigma,
            travel_weight=travel_weight,
        )
        res = (ok, hc, int(pv))
        tau_tbl[tau] = res
        return res

    transitions_at_step: list[list[tuple[int, int, tuple[int, int] | list[int] | None, float, dict[float, tuple[bool, float, int]]]]] = [
        [] for _ in slot_order
    ]
    for i in range(len(visits) - 1):
        p1, p2 = visit_pos[i], visit_pos[i + 1]
        trigger_step = p1 if p1 >= p2 else p2
        avail = float(visits[i + 1]["start_min"] - visits[i]["end_min"])
        hb = visits[i + 1].get("handoff_bounds")
        transitions_at_step[trigger_step].append((p1, p2, hb, avail, {}))

    # Vectorized NumPy beam states: (B, steps) integer zone indices & float rank signatures
    beam_z = np.empty((1, 0), dtype=np.int32)
    beam_h = np.zeros(1, dtype=np.float64)
    beam_c = np.zeros(1, dtype=np.float64)
    beam_pv = np.zeros(1, dtype=np.int32)
    beam_r = np.empty((1, 0), dtype=np.float64)

    prev_idx = zone_to_idx[prev_anchor[0]] if prev_anchor is not None else -1
    next_idx = zone_to_idx[next_anchor[0]] if next_anchor is not None else -1
    prev_tau_tbl: dict[float, tuple[bool, float, int]] = {}
    next_tau_tbl: dict[float, tuple[bool, float, int]] = {}

    for step_idx in range(len(slot_order)):
        opts = slot_options[step_idx]
        step_trans = transitions_at_step[step_idx]
        check_prev = prev_anchor is not None and step_idx == first_pos
        check_next = next_anchor is not None and step_idx == last_pos
        prev_avail = float(visits[0]["start_min"] - prev_anchor[1]) if check_prev else 0.0
        next_avail = float(next_anchor[1] - visits[-1]["end_min"]) if check_next else 0.0

        m_opts = len(opts)
        b_size = beam_z.shape[0]
        opt_sc = np.array([sc for sc, _, _ in opts], dtype=np.float64)
        opt_z = np.array([zone_to_idx[zid] for _, zid, _ in opts], dtype=np.int32)
        opt_r = np.array([seed_ranks[zid] for _, zid, _ in opts], dtype=np.float64)

        ok = np.ones((b_size, m_opts), dtype=bool)
        if step_idx == 1:
            ok &= (beam_z[:, 0:1] != opt_z[None, :])
        elif step_idx > 1:
            ok &= np.all(beam_z[:, :, None] != opt_z[None, None, :], axis=1)

        add_h = np.zeros((b_size, m_opts), dtype=np.float64)
        add_pv = np.zeros((b_size, m_opts), dtype=np.int32)

        if check_prev:
            taus_p = travel_mat[prev_idx, opt_z]
            opt_ok_p = np.ones(m_opts, dtype=bool)
            opt_h_p = np.zeros(m_opts, dtype=np.float64)
            opt_pv_p = np.zeros(m_opts, dtype=np.int32)
            for tv in np.unique(taus_p):
                t_ok, t_hc, t_pv = _eval_tau(prev_tau_tbl, float(tv), None, prev_avail)
                mk = taus_p == tv
                if not t_ok:
                    opt_ok_p[mk] = False
                    reasons["prev_anchor_unreachable"] += int(np.sum(mk)) * b_size
                else:
                    if t_hc != 0.0:
                        opt_h_p[mk] += t_hc
                    if t_pv != 0:
                        opt_pv_p[mk] += t_pv
            ok &= opt_ok_p[None, :]
            add_h += opt_h_p[None, :]
            add_pv += opt_pv_p[None, :]

        if check_next and np.any(ok):
            taus_n = travel_mat[opt_z, next_idx]
            opt_ok_n = np.ones(m_opts, dtype=bool)
            opt_h_n = np.zeros(m_opts, dtype=np.float64)
            opt_pv_n = np.zeros(m_opts, dtype=np.int32)
            for tv in np.unique(taus_n):
                t_ok, t_hc, t_pv = _eval_tau(next_tau_tbl, float(tv), None, next_avail)
                mk = taus_n == tv
                if not t_ok:
                    opt_ok_n[mk] = False
                    reasons["next_anchor_unreachable"] += int(np.sum(mk)) * b_size
                else:
                    if t_hc != 0.0:
                        opt_h_n[mk] += t_hc
                    if t_pv != 0:
                        opt_pv_n[mk] += t_pv
            ok &= opt_ok_n[None, :]
            add_h += opt_h_n[None, :]
            add_pv += opt_pv_n[None, :]

        for p1, p2, hb, avail, tau_tbl in step_trans:
            if not np.any(ok):
                break
            if p1 == step_idx and p2 == step_idx:
                taus = np.broadcast_to(travel_mat[opt_z, opt_z][None, :], (b_size, m_opts))
            elif p2 == step_idx:
                taus = travel_mat[beam_z[:, p1][:, None], opt_z[None, :]]
            else:
                taus = travel_mat[opt_z[None, :], beam_z[:, p2][:, None]]
            for tv in np.unique(taus):
                t_ok, t_hc, t_pv = _eval_tau(tau_tbl, float(tv), hb, avail)
                mk = taus == tv
                if not t_ok:
                    if np.any(ok & mk):
                        reasons["travel_beyond_envelope"] += int(np.sum(ok & mk))
                        ok &= ~mk
                else:
                    if t_hc != 0.0:
                        add_h[mk] += t_hc
                    if t_pv != 0:
                        add_pv[mk] += t_pv

        bi, oi = np.nonzero(ok)
        if bi.size == 0:
            return [], {"status": "infeasible", "bank_size": 0, "unique_buildings": 0, "reasons": dict(reasons)}

        new_h = beam_h[bi] + add_h[bi, oi]
        new_c = beam_c[bi] + opt_sc[oi]
        new_score = new_h + new_c
        new_pv = beam_pv[bi] + add_pv[bi, oi]
        if step_idx == 0:
            new_r = opt_r[oi][:, None]
            new_z = opt_z[oi][:, None]
        else:
            new_r = np.column_stack((beam_r[bi], opt_r[oi]))
            new_z = np.column_stack((beam_z[bi], opt_z[oi]))

        lex_keys = tuple(new_r[:, k] for k in range(step_idx, -1, -1)) + (new_score,)
        order = np.lexsort(lex_keys)

        if order.size > width:
            # Building-stratified selection preserving exact sorted order
            picked_pos: list[int] = []
            picked_set: set[int] = set()
            check_steps = [0, step_idx] if step_idx > 0 else [0]
            sorted_z = new_z[order]
            for s_pos in check_steps:
                b_col = zone_bldg_idx[sorted_z[:, s_pos]].tolist()
                seen_b: set[int] = set()
                for pos_i, bi_val in enumerate(b_col):
                    if bi_val not in seen_b:
                        seen_b.add(bi_val)
                        if pos_i not in picked_set:
                            picked_pos.append(pos_i)
                            picked_set.add(pos_i)
                            if len(picked_pos) >= width:
                                break
                if len(picked_pos) >= width:
                    break
            if len(picked_pos) < width:
                for pos_i in range(order.size):
                    if pos_i not in picked_set:
                        picked_pos.append(pos_i)
                        if len(picked_pos) >= width:
                            break
            # Re-sort picked positions by sorted order index (= exact lexicographic (score, rank_tuple)!)
            picked_pos.sort()
            sel = order[np.asarray(picked_pos, dtype=np.intp)]
        else:
            sel = order

        beam_z = new_z[sel]
        beam_h = new_h[sel]
        beam_c = new_c[sel]
        beam_pv = new_pv[sel]
        beam_r = new_r[sel]

    # Materialize final candidates (optionally skipping stay-dict allocation until a candidate is chosen)
    candidates: list[dict[str, Any]] = []
    buildings_covered: set[str] = set()
    slot_pos_by_visit = visit_pos
    slot_qbins_list = [slot_qbins[zs] for zs in slot_order]
    slot_ps_list = [slot_place_slots.get(zs, []) for zs in slot_order]
    has_place_field = bool(place_slot_field and all(place_slot_field in v for v in visits))

    for idx_c in range(beam_z.shape[0]):
        z_indices = beam_z[idx_c].tolist()
        z_names = [zone_list[zi] for zi in z_indices]
        z_names_tup = tuple(z_names)

        h_cost = float(beam_h[idx_c])
        c_hint = float(beam_c[idx_c])
        if not materialize_stays:
            cell_ids_set: set[int] = set()
            for zi, zid, qb in zip(z_indices, z_names, slot_qbins_list):
                buildings_covered.add(zone_bldg[zid])
                base_cid = zi * CAPACITY_BINS
                for t in qb:
                    cell_ids_set.add(base_cid + t)
            candidates.append(
                {
                    "candidate_id": f"c{idx_c:03d}",
                    "z_names": z_names_tup,
                    "cost": h_cost,
                    "c_hint": c_hint,
                    "point_clock_violations": int(beam_pv[idx_c]),
                    "rank_signature": tuple(float(x) for x in beam_r[idx_c]),
                    "cell_ids": tuple(cell_ids_set),
                }
            )
            continue

        cells: set[tuple[str, int]] = set()
        for zid, qb in zip(z_names, slot_qbins_list):
            buildings_covered.add(zone_bldg[zid])
            for t in qb:
                cells.add((zid, t))

        mapping = dict(zip(slot_order, z_names))
        place_mapping: dict[str, str] = {}
        subplace_ok = True
        for zs, zid, ps_list in zip(slot_order, z_names, slot_ps_list):
            if ps_list:
                resolved = _resolve_subplaces_for_zone(zones[zid], ps_list, seed_ranks[zid])
                if resolved is None:
                    subplace_ok = False
                    break
                place_mapping.update(resolved)
        if not subplace_ok:
            reasons["insufficient_subplaces_in_zone"] += 1
            continue

        stays = []
        for v, s_pos in zip(visits, slot_pos_by_visit):
            zid = z_names[s_pos]
            pid = place_mapping[v[place_slot_field]] if has_place_field else zone_place_ids[z_indices[s_pos]][0]
            stays.append({**v, "zone": zid, "place_id": pid})

        candidates.append(
            {
                "candidate_id": f"c{idx_c:03d}",
                "z_names": z_names_tup,
                "mapping": mapping,
                "place_mapping": place_mapping,
                "cost": h_cost,
                "cost_parts": {
                    "semantic": 0.0,
                    "handoff": h_cost,
                    "congestion_hint": c_hint,
                },
                "point_clock_violations": int(beam_pv[idx_c]),
                "rank_signature": tuple(float(x) for x in beam_r[idx_c]),
                "stays": stays,
                "cells": cells,
            }
        )

    diag = {
        "status": "ok" if candidates else "infeasible",
        "bank_size": len(candidates),
        "unique_buildings": len(buildings_covered),
        "slot_order": tuple(slot_order),
        "shortlist_buildings_per_slot": shortlist_buildings,
        "reasons": dict(reasons),
    }
    return candidates, diag


def materialize_candidate_stays(
    visits: list[dict[str, Any]],
    cand: dict[str, Any],
    scene: dict[str, Any],
    seed_ranks: dict[str, float],
    *,
    slot_field: str = "zone_slot",
    place_slot_field: str | None = "place_slot",
) -> list[dict[str, Any]]:
    """Resolve stays + subplaces lazily for a chosen lightweight candidate (matches materialize_stays=True)."""
    if "stays" in cand:
        return cand["stays"]
    zones = scene["zones"]
    slot_order: list[str] = []
    seen_slots: set[str] = set()
    slot_place_slots: dict[str, list[str]] = defaultdict(list)
    for v in visits:
        zs = v.get(slot_field) or v.get("slot")
        if zs not in seen_slots:
            seen_slots.add(zs)
            slot_order.append(zs)
        if place_slot_field and place_slot_field in v:
            ps = v[place_slot_field]
            if ps not in slot_place_slots[zs]:
                slot_place_slots[zs].append(ps)

    mapping = dict(zip(slot_order, cand["z_names"]))
    place_mapping: dict[str, str] = {}
    for zs, zid in mapping.items():
        ps_list = slot_place_slots.get(zs)
        if ps_list:
            resolved = _resolve_subplaces_for_zone(zones[zid], ps_list, seed_ranks.get(zid, 0.0))
            if resolved is None:
                raise ValueError(f"Zone {zid!r} lacks enough subplaces for slots {ps_list}")
            place_mapping.update(resolved)

    has_place_field = bool(place_slot_field and all(place_slot_field in v for v in visits))
    stays = []
    for v in visits:
        zs = v.get(slot_field) or v.get("slot")
        zid = mapping[zs]
        pid = place_mapping[v[place_slot_field]] if has_place_field else (zones[zid].get("place_ids") or [zid])[0]
        stays.append({**v, "zone": zid, "place_id": pid})
    return stays


def union_and_deduplicate_banks(
    pass1_bank: list[dict[str, Any]],
    pass2_bank: list[dict[str, Any]],
    *,
    max_size: int = 100,
) -> list[dict[str, Any]]:
    """Union Pass 1 and Pass 2 candidate banks by physical zone tuple, keeping diverse legal options."""
    seen: dict[tuple, dict[str, Any]] = {}
    for cand in list(pass1_bank) + list(pass2_bank):
        key = cand.get("z_names") or tuple(sorted(cand["mapping"].items()))
        if key not in seen or cand["cost"] < seen[key]["cost"]:
            seen[key] = cand
    merged = sorted(seen.values(), key=lambda c: (c["cost"], c["rank_signature"]))
    if len(merged) > max_size:
        merged = merged[:max_size]
    out = []
    for idx, cand in enumerate(merged):
        c_copy = dict(cand)
        c_copy["candidate_id"] = f"c{idx:03d}"
        out.append(c_copy)
    return out
