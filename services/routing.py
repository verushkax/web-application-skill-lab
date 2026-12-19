"""
Multi-modal transit routing engine (bus-only, metro-only, and combined bus + metro).

Uses state-space Dijkstra (stop_id, line_id) with multiple objective profiles to
discover genuinely diverse route alternatives, itemized walking/waiting/transfer
times, transfer points, fares, and carbon emission savings.
"""

from collections import defaultdict
from datetime import datetime, timedelta
import heapq
from config import Config
from data.transit_network import EDGES, LINE_MAP, STOP_MAP, STOPS, haversine_km
from services.fare_calc import calculate_route_fare
from services.traffic import get_traffic_index


def _build_adjacency():
    adj = defaultdict(list)
    for edge in EDGES:
        adj[edge["from_stop"]].append(edge)
    return adj


ADJ = _build_adjacency()


def find_nearby_stops(lat: float, lng: float, limit: int = 5, mode_filter: str | None = None) -> list:
    results = []
    for s in STOPS:
        if mode_filter and mode_filter not in s["modes"]:
            continue
        straight_km = haversine_km(lat, lng, s["lat"], s["lng"])
        walk_km = round(straight_km * 1.22, 2)
        walk_min = round((walk_km / Config.WALKING_SPEED_KMH) * 60.0, 1)
        results.append({
            **s,
            "straight_distance_km": round(straight_km, 2),
            "walk_distance_km": walk_km,
            "walk_time_min": walk_min,
        })
    results.sort(key=lambda x: x["straight_distance_km"])
    return results[:limit]


def _wait_time_for_line(line_id: str, is_peak: bool) -> float:
    line = LINE_MAP.get(line_id)
    if not line:
        return 0.0
    headway = line["headway_peak_min"] if is_peak else line["headway_offpeak_min"]
    # Average expected wait time = half headway, slightly higher for bus irregularity
    factor = 0.50 if line["mode"] == "metro" else 0.56
    return round(headway * factor, 1)


def _edge_travel_time(edge: dict, traffic: dict) -> float:
    base = edge["base_time_min"]
    mode = edge["mode"]
    if mode == "metro":
        return base * traffic["metro_multiplier"]
    if mode == "walk":
        return base * traffic["walk_multiplier"]
    # Bus: corridor traffic + hotspot penalty during peak
    line = LINE_MAP[edge["line_id"]]
    sens = line["traffic_sensitivity"]
    hotspot_extra = edge["hotspot_factor"] * (traffic["effective_index"] ** 1.2)
    mult = 1.0 + (traffic["bus_multiplier"] - 1.0) * sens + hotspot_extra
    return base * mult


def _dijkstra(
    origin_id: str,
    dest_id: str,
    traffic: dict,
    allowed_modes: set,
    transfer_penalty_min: float = 4.5,
    walk_multiplier: float = 1.35,
    bus_cost_weight: float = 1.0,
    metro_cost_weight: float = 1.0,
    avoid_line_ids: set | None = None,
    penalize_single_mode: bool = False,
):
    avoid_line_ids = avoid_line_ids or set()
    # State: (cost, stop_id, current_line_id, transfers, path_edges)
    start_state = (origin_id, None)
    dist = {start_state: 0.0}
    prev = {}
    heap = [(0.0, origin_id, None, 0)]

    best_end_state = None
    best_end_cost = float("inf")

    while heap:
        cost, u, cur_line, transfers = heapq.heappop(heap)
        state = (u, cur_line)
        if cost > dist.get(state, float("inf")) + 1e-6:
            continue
        if u == dest_id:
            if cost < best_end_cost:
                best_end_cost = cost
                best_end_state = state
            break
        if transfers > 4:
            continue

        for edge in ADJ[u]:
            mode = edge["mode"]
            if mode not in allowed_modes:
                continue
            v = edge["to_stop"]
            line_id = edge["line_id"]
            t_min = _edge_travel_time(edge, traffic)

            is_transfer = False
            step_cost = t_min

            if mode == "walk":
                step_cost *= walk_multiplier
                if cur_line is not None and cur_line != "WALK":
                    step_cost += 1.5
            elif mode == "metro":
                step_cost *= metro_cost_weight
            elif mode == "bus":
                step_cost *= bus_cost_weight
                if edge.get("bus_type") == "ac" and bus_cost_weight > 1.0:
                    step_cost *= 1.12

            if line_id in avoid_line_ids and mode != "walk":
                step_cost *= 1.45

            next_transfers = transfers
            if mode != "walk":
                if cur_line is None:
                    step_cost += _wait_time_for_line(line_id, traffic["is_peak"])
                elif cur_line != line_id:
                    is_transfer = True
                    next_transfers += 1
                    wait = _wait_time_for_line(line_id, traffic["is_peak"])
                    step_cost += transfer_penalty_min + wait
                    if penalize_single_mode and cur_line != "WALK":
                        cur_mode = LINE_MAP.get(cur_line, {}).get("mode")
                        if cur_mode and cur_mode != mode:
                            # Reward true bus+metro bridge when looking for combined option
                            step_cost = max(1.0, step_cost - 4.0)

            next_state = (v, line_id)
            new_cost = cost + step_cost
            if new_cost < dist.get(next_state, float("inf")):
                dist[next_state] = new_cost
                prev[next_state] = (state, edge, is_transfer)
                heapq.heappush(heap, (new_cost, v, line_id, next_transfers))

    if best_end_state is None:
        return None

    # Reconstruct edge sequence
    edge_seq = []
    cur = best_end_state
    while cur in prev:
        parent, edge, _ = prev[cur]
        edge_seq.append(edge)
        cur = parent
    edge_seq.reverse()
    return edge_seq


def _collapse_segments(edge_seq: list, traffic: dict, first_mile_walk: dict | None = None, last_mile_walk: dict | None = None):
    raw_segments = []

    if first_mile_walk and first_mile_walk["walk_distance_km"] >= 0.08:
        raw_segments.append({
            "mode": "walk",
            "line_id": "WALK_START",
            "line_code": "Walk",
            "line_name": f"Walk to {first_mile_walk['to_name']}",
            "color": "#14b8a6",
            "bus_type": None,
            "from_stop": first_mile_walk["from_label"],
            "from_id": "USER_ORIGIN",
            "to_stop": first_mile_walk["to_name"],
            "to_id": first_mile_walk["to_id"],
            "stops": [],
            "coords": [
                [first_mile_walk["from_lat"], first_mile_walk["from_lng"]],
                [first_mile_walk["to_lat"], first_mile_walk["to_lng"]],
            ],
            "distance_km": first_mile_walk["walk_distance_km"],
            "in_vehicle_min": 0.0,
            "scheduled_min": first_mile_walk["walk_time_min"],
            "wait_min": 0.0,
            "walk_min": first_mile_walk["walk_time_min"],
            "is_connector": True,
        })

    # Group consecutive edges with same line_id
    for edge in edge_seq:
        u = STOP_MAP[edge["from_stop"]]
        v = STOP_MAP[edge["to_stop"]]
        t_min = _edge_travel_time(edge, traffic)
        sched_min = edge["base_time_min"]

        if raw_segments and not raw_segments[-1].get("is_connector") and raw_segments[-1]["line_id"] == edge["line_id"]:
            seg = raw_segments[-1]
            seg["to_stop"] = v["name"]
            seg["to_id"] = v["id"]
            seg["stops"].append({"id": v["id"], "name": v["name"], "lat": v["lat"], "lng": v["lng"]})
            seg["coords"].append([v["lat"], v["lng"]])
            seg["distance_km"] = round(seg["distance_km"] + edge["distance_km"], 2)
            if edge["mode"] == "walk":
                seg["walk_min"] = round(seg["walk_min"] + t_min, 1)
                seg["scheduled_min"] = round(seg["scheduled_min"] + sched_min, 1)
            else:
                seg["in_vehicle_min"] = round(seg["in_vehicle_min"] + t_min, 1)
                seg["scheduled_min"] = round(seg["scheduled_min"] + sched_min, 1)
        else:
            line = LINE_MAP.get(edge["line_id"])
            if edge["mode"] == "walk":
                raw_segments.append({
                    "mode": "walk",
                    "line_id": "WALK",
                    "line_code": "Walk",
                    "line_name": f"Transfer walk ({u['name']} → {v['name']})",
                    "color": "#14b8a6",
                    "bus_type": None,
                    "from_stop": u["name"],
                    "from_id": u["id"],
                    "to_stop": v["name"],
                    "to_id": v["id"],
                    "stops": [
                        {"id": u["id"], "name": u["name"], "lat": u["lat"], "lng": u["lng"]},
                        {"id": v["id"], "name": v["name"], "lat": v["lat"], "lng": v["lng"]},
                    ],
                    "coords": [[u["lat"], u["lng"]], [v["lat"], v["lng"]]],
                    "distance_km": edge["distance_km"],
                    "in_vehicle_min": 0.0,
                    "scheduled_min": round(sched_min, 1),
                    "wait_min": 0.0,
                    "walk_min": round(t_min, 1),
                    "is_connector": False,
                })
            else:
                wait_min = _wait_time_for_line(edge["line_id"], traffic["is_peak"])
                raw_segments.append({
                    "mode": edge["mode"],
                    "line_id": edge["line_id"],
                    "line_code": line["code"],
                    "line_name": line["name"],
                    "color": line["color"],
                    "bus_type": edge.get("bus_type"),
                    "from_stop": u["name"],
                    "from_id": u["id"],
                    "to_stop": v["name"],
                    "to_id": v["id"],
                    "stops": [
                        {"id": u["id"], "name": u["name"], "lat": u["lat"], "lng": u["lng"]},
                        {"id": v["id"], "name": v["name"], "lat": v["lat"], "lng": v["lng"]},
                    ],
                    "coords": [[u["lat"], u["lng"]], [v["lat"], v["lng"]]],
                    "distance_km": edge["distance_km"],
                    "in_vehicle_min": round(t_min, 1),
                    "scheduled_min": round(sched_min, 1),
                    "wait_min": wait_min,
                    "walk_min": 0.0,
                    "headway_min": line["headway_peak_min"] if traffic["is_peak"] else line["headway_offpeak_min"],
                    "is_connector": False,
                })

    if last_mile_walk and last_mile_walk["walk_distance_km"] >= 0.08:
        raw_segments.append({
            "mode": "walk",
            "line_id": "WALK_END",
            "line_code": "Walk",
            "line_name": f"Walk to {last_mile_walk['to_label']}",
            "color": "#14b8a6",
            "bus_type": None,
            "from_stop": last_mile_walk["from_name"],
            "from_id": last_mile_walk["from_id"],
            "to_stop": last_mile_walk["to_label"],
            "to_id": "USER_DEST",
            "stops": [],
            "coords": [
                [last_mile_walk["from_lat"], last_mile_walk["from_lng"]],
                [last_mile_walk["to_lat"], last_mile_walk["to_lng"]],
            ],
            "distance_km": last_mile_walk["walk_distance_km"],
            "in_vehicle_min": 0.0,
            "scheduled_min": last_mile_walk["walk_time_min"],
            "wait_min": 0.0,
            "walk_min": last_mile_walk["walk_time_min"],
            "is_connector": True,
        })

    return raw_segments


def _build_route_summary(
    route_id: str,
    edge_seq: list,
    traffic: dict,
    departure_dt: datetime,
    use_smart_card: bool,
    first_mile_walk: dict | None,
    last_mile_walk: dict | None,
    predictor=None,
) -> dict:
    segments = _collapse_segments(edge_seq, traffic, first_mile_walk, last_mile_walk)
    transit_segs = [s for s in segments if s["mode"] in ("bus", "metro")]
    modes_used = sorted(set(s["mode"] for s in transit_segs))

    if modes_used == ["metro"]:
        mode_type = "metro_only"
        mode_label = "Metro Only"
    elif modes_used == ["bus"]:
        mode_type = "bus_only"
        mode_label = "Bus Only"
    elif modes_used == ["bus", "metro"]:
        mode_type = "combined"
        mode_label = "Bus + Metro"
    else:
        mode_type = "walk_only"
        mode_label = "Walk"

    transfers = max(0, len(transit_segs) - 1)
    transfer_points = []
    for i in range(len(segments) - 1):
        curr = segments[i]
        nxt = segments[i + 1]
        if curr["mode"] in ("bus", "metro") and nxt["mode"] in ("bus", "metro"):
            sid = curr["to_id"]
            if sid in STOP_MAP:
                st = STOP_MAP[sid]
                transfer_points.append({
                    "stop_id": sid,
                    "name": st["name"],
                    "lat": st["lat"],
                    "lng": st["lng"],
                    "from_line": curr["line_code"],
                    "to_line": nxt["line_code"],
                    "from_mode": curr["mode"],
                    "to_mode": nxt["mode"],
                    "walk_distance_km": 0.05,
                    "transfer_time_min": round(nxt["wait_min"] + 2.5, 1),
                })
        elif curr["mode"] in ("bus", "metro") and nxt["mode"] == "walk" and not nxt.get("is_connector"):
            # Walking transfer between two stops
            after = segments[i + 2] if i + 2 < len(segments) else None
            if after and after["mode"] in ("bus", "metro"):
                st = STOP_MAP.get(nxt["from_id"])
                if st:
                    transfer_points.append({
                        "stop_id": nxt["from_id"],
                        "name": f"{nxt['from_stop']} → {nxt['to_stop']}",
                        "lat": st["lat"],
                        "lng": st["lng"],
                        "from_line": curr["line_code"],
                        "to_line": after["line_code"],
                        "from_mode": curr["mode"],
                        "to_mode": after["mode"],
                        "walk_distance_km": nxt["distance_km"],
                        "transfer_time_min": round(nxt["walk_min"] + after["wait_min"] + 1.5, 1),
                    })

    total_distance_km = round(sum(s["distance_km"] for s in segments), 2)
    walking_distance_km = round(sum(s["distance_km"] for s in segments if s["mode"] == "walk"), 2)
    in_vehicle_min = round(sum(s["in_vehicle_min"] for s in segments), 1)
    wait_min = round(sum(s["wait_min"] for s in segments), 1)
    walk_min = round(sum(s["walk_min"] for s in segments), 1)
    transfer_buffer_min = round(transfers * 2.0, 1)

    scheduled_in_vehicle = round(sum(s["scheduled_min"] for s in segments), 1)
    scheduled_total_min = round(scheduled_in_vehicle + wait_min + transfer_buffer_min, 1)
    estimated_total_min = round(in_vehicle_min + wait_min + walk_min + transfer_buffer_min, 1)

    bus_km = sum(s["distance_km"] for s in transit_segs if s["mode"] == "bus")
    metro_km = sum(s["distance_km"] for s in transit_segs if s["mode"] == "metro")
    transit_km = bus_km + metro_km
    bus_ratio = round(bus_km / transit_km, 3) if transit_km > 0 else 0.0

    # Fare estimation
    fare = calculate_route_fare(transit_segs, use_smart_card=use_smart_card)

    # Carbon emissions calculation
    route_co2_g = round(
        bus_km * Config.CO2_BUS_G_PER_KM
        + metro_km * Config.CO2_METRO_G_PER_KM
        + walking_distance_km * Config.CO2_WALK_G_PER_KM,
        1,
    )
    car_co2_g = round(total_distance_km * Config.CO2_CAR_G_PER_KM, 1)
    auto_co2_g = round(total_distance_km * Config.CO2_AUTO_G_PER_KM, 1)
    co2_saved_vs_car_g = round(max(0.0, car_co2_g - route_co2_g), 1)
    co2_saved_pct = round((co2_saved_vs_car_g / car_co2_g) * 100, 1) if car_co2_g > 0 else 0.0

    # ML prediction
    origin_id = transit_segs[0]["from_id"] if transit_segs else edge_seq[0]["from_stop"]
    dest_id = transit_segs[-1]["to_id"] if transit_segs else edge_seq[-1]["to_stop"]
    ml_pred = None
    if predictor is not None:
        ml_pred = predictor.predict({
            "origin_id": origin_id,
            "dest_id": dest_id,
            "mode_type": mode_type,
            "distance_km": total_distance_km,
            "departure_hour": departure_dt.hour,
            "departure_minute": departure_dt.minute,
            "day_of_week": departure_dt.weekday(),
            "is_weekend": int(departure_dt.weekday() >= 5),
            "traffic_index": traffic["effective_index"],
            "weather": traffic["weather"],
            "transfers": transfers,
            "bus_ratio": bus_ratio,
            "scheduled_min": scheduled_total_min,
        })

    if ml_pred:
        predicted_min = ml_pred["predicted_min"]
        expected_delay_min = ml_pred["expected_delay_min"]
    else:
        predicted_min = estimated_total_min
        expected_delay_min = round(max(0.0, estimated_total_min - scheduled_total_min), 1)

    eta_dt = departure_dt + timedelta(minutes=predicted_min)

    # Human-readable summary like "Metro Purple → BMTC 500-D"
    line_chain = [f"{'Metro ' if s['mode'] == 'metro' else 'Bus '}{s['line_code']}" for s in transit_segs]
    summary = " → ".join(line_chain) if line_chain else "Direct Walk"

    return {
        "id": route_id,
        "summary": summary,
        "mode_type": mode_type,
        "mode_label": mode_label,
        "modes_used": modes_used,
        "total_distance_km": total_distance_km,
        "bus_distance_km": round(bus_km, 2),
        "metro_distance_km": round(metro_km, 2),
        "walking_distance_km": walking_distance_km,
        "bus_ratio": bus_ratio,
        "transfers": transfers,
        "transfer_points": transfer_points,
        "time_breakdown": {
            "in_vehicle_min": in_vehicle_min,
            "wait_min": wait_min,
            "walk_min": walk_min,
            "transfer_buffer_min": transfer_buffer_min,
            "scheduled_total_min": scheduled_total_min,
            "estimated_total_min": estimated_total_min,
            "predicted_total_min": predicted_min,
            "expected_delay_min": expected_delay_min,
        },
        "departure_time": departure_dt.strftime("%H:%M"),
        "eta": eta_dt.strftime("%H:%M"),
        "fare": fare,
        "emissions": {
            "route_co2_g": route_co2_g,
            "car_co2_g": car_co2_g,
            "auto_co2_g": auto_co2_g,
            "co2_saved_vs_car_g": co2_saved_vs_car_g,
            "co2_saved_pct": co2_saved_pct,
        },
        "ml_prediction": ml_pred,
        "segments": segments,
        "badges": [],
        "convenience_score": 0.0,
    }


def _route_signature(edge_seq: list) -> tuple:
    lines = []
    for e in edge_seq:
        if e["mode"] == "walk":
            continue
        if not lines or lines[-1] != e["line_id"]:
            lines.append(e["line_id"])
    return tuple(lines)


def _has_line_loop(sig: tuple) -> bool:
    """Return True if a route leaves a line and later boards the exact same line again."""
    return len(sig) != len(set(sig))


def _score_and_tag_routes(routes: list):
    if not routes:
        return
    min_t = min(r["time_breakdown"]["predicted_total_min"] for r in routes)
    max_t = max(r["time_breakdown"]["predicted_total_min"] for r in routes)
    min_f = min(r["fare"]["total_fare"] for r in routes)
    max_f = max(r["fare"]["total_fare"] for r in routes)
    min_w = min(r["walking_distance_km"] for r in routes)
    max_w = max(r["walking_distance_km"] for r in routes)

    def _norm(val, lo, hi):
        return 0.0 if hi - lo < 1e-6 else (val - lo) / (hi - lo)

    for r in routes:
        t_n = _norm(r["time_breakdown"]["predicted_total_min"], min_t, max_t)
        f_n = _norm(r["fare"]["total_fare"], min_f, max_f)
        w_n = _norm(r["walking_distance_km"], min_w, max_w)
        tr_n = min(1.0, r["transfers"] / 3.0)
        delay_n = min(1.0, r["time_breakdown"]["expected_delay_min"] / 20.0)
        # Convenience score out of 100 (higher is better)
        penalty = 0.35 * t_n + 0.18 * f_n + 0.22 * tr_n + 0.13 * w_n + 0.12 * delay_n
        r["convenience_score"] = round(max(45.0, min(99.0, 99.0 - penalty * 46.0)), 1)

    fastest = min(routes, key=lambda r: r["time_breakdown"]["predicted_total_min"])
    cheapest = min(routes, key=lambda r: (r["fare"]["total_fare"], r["time_breakdown"]["predicted_total_min"]))
    convenient = max(routes, key=lambda r: r["convenience_score"])

    fastest["badges"].append("Fastest")
    if "Cheapest" not in cheapest["badges"]:
        cheapest["badges"].append("Cheapest")
    if "Most Convenient" not in convenient["badges"]:
        convenient["badges"].append("Most Convenient")

    # Sort putting recommended / fastest first
    routes.sort(key=lambda r: (-len(r["badges"]), r["time_breakdown"]["predicted_total_min"]))


def find_routes(
    origin_stop_id: str | None = None,
    dest_stop_id: str | None = None,
    origin_coords: dict | None = None,
    dest_coords: dict | None = None,
    departure_time: str = "09:00",
    day_of_week: int = 0,
    weather: str = "clear",
    traffic_override: str = "auto",
    use_smart_card: bool = False,
    predictor=None,
) -> dict:
    # Parse departure time
    try:
        hh, mm = [int(x) for x in departure_time.split(":")[:2]]
        hh = max(0, min(23, hh))
        mm = max(0, min(59, mm))
    except Exception:
        hh, mm = 9, 0

    now = datetime.now()
    departure_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    # Adjust weekday explicitly
    days_diff = (int(day_of_week) - departure_dt.weekday()) % 7
    departure_dt = departure_dt + timedelta(days=days_diff)

    traffic = get_traffic_index(hh, mm, int(day_of_week), weather=weather, override=traffic_override)

    first_mile_walk = None
    last_mile_walk = None

    if origin_stop_id and origin_stop_id in STOP_MAP:
        o_stop = STOP_MAP[origin_stop_id]
        origin_info = {"id": o_stop["id"], "name": o_stop["name"], "lat": o_stop["lat"], "lng": o_stop["lng"], "type": "stop"}
    elif origin_coords:
        nearby = find_nearby_stops(origin_coords["lat"], origin_coords["lng"], limit=1)
        nearest = nearby[0]
        origin_stop_id = nearest["id"]
        o_label = origin_coords.get("label") or "Selected Origin"
        origin_info = {"id": nearest["id"], "name": o_label, "lat": origin_coords["lat"], "lng": origin_coords["lng"], "type": "custom", "nearest_stop": nearest}
        first_mile_walk = {
            "from_label": o_label,
            "from_lat": origin_coords["lat"],
            "from_lng": origin_coords["lng"],
            "to_id": nearest["id"],
            "to_name": nearest["name"],
            "to_lat": nearest["lat"],
            "to_lng": nearest["lng"],
            "walk_distance_km": nearest["walk_distance_km"],
            "walk_time_min": nearest["walk_time_min"],
        }
    else:
        raise ValueError("A valid origin stop or coordinate is required.")

    if dest_stop_id and dest_stop_id in STOP_MAP:
        d_stop = STOP_MAP[dest_stop_id]
        dest_info = {"id": d_stop["id"], "name": d_stop["name"], "lat": d_stop["lat"], "lng": d_stop["lng"], "type": "stop"}
    elif dest_coords:
        nearby = find_nearby_stops(dest_coords["lat"], dest_coords["lng"], limit=1)
        nearest = nearby[0]
        dest_stop_id = nearest["id"]
        d_label = dest_coords.get("label") or "Selected Destination"
        dest_info = {"id": nearest["id"], "name": d_label, "lat": dest_coords["lat"], "lng": dest_coords["lng"], "type": "custom", "nearest_stop": nearest}
        last_mile_walk = {
            "from_id": nearest["id"],
            "from_name": nearest["name"],
            "from_lat": nearest["lat"],
            "from_lng": nearest["lng"],
            "to_label": d_label,
            "to_lat": dest_coords["lat"],
            "to_lng": dest_coords["lng"],
            "walk_distance_km": nearest["walk_distance_km"],
            "walk_time_min": nearest["walk_time_min"],
        }
    else:
        raise ValueError("A valid destination stop or coordinate is required.")

    if origin_stop_id == dest_stop_id:
        raise ValueError("Origin and destination resolve to the same transit stop. Please pick locations farther apart.")

    # Multi-objective search profiles for diverse route discovery
    profiles = [
        {"name": "fastest", "allowed": {"metro", "bus", "walk"}, "tr_pen": 4.0, "w_mult": 1.35, "bus_w": 1.0, "metro_w": 1.0, "comb": False},
        {"name": "metro_only", "allowed": {"metro", "walk"}, "tr_pen": 3.5, "w_mult": 1.35, "bus_w": 1.0, "metro_w": 1.0, "comb": False},
        {"name": "bus_only", "allowed": {"bus", "walk"}, "tr_pen": 5.0, "w_mult": 1.35, "bus_w": 1.0, "metro_w": 1.0, "comb": False},
        {"name": "combined", "allowed": {"metro", "bus", "walk"}, "tr_pen": 2.0, "w_mult": 1.25, "bus_w": 1.08, "metro_w": 1.0, "comb": True},
        {"name": "cheapest", "allowed": {"bus", "walk"}, "tr_pen": 4.5, "w_mult": 1.2, "bus_w": 1.25, "metro_w": 1.8, "comb": False},
        {"name": "least_transfer", "allowed": {"metro", "bus", "walk"}, "tr_pen": 18.0, "w_mult": 1.6, "bus_w": 1.0, "metro_w": 1.0, "comb": False},
    ]

    found_sigs = set()
    candidates = []

    for prof in profiles:
        seq = _dijkstra(
            origin_stop_id,
            dest_stop_id,
            traffic,
            allowed_modes=prof["allowed"],
            transfer_penalty_min=prof["tr_pen"],
            walk_multiplier=prof["w_mult"],
            bus_cost_weight=prof["bus_w"],
            metro_cost_weight=prof["metro_w"],
            penalize_single_mode=prof["comb"],
        )
        if not seq:
            continue
        sig = _route_signature(seq)
        if sig in found_sigs or _has_line_loop(sig):
            continue
        found_sigs.add(sig)
        candidates.append(seq)

    # Ensure a genuine Bus + Metro combined option is explored when available
    def _is_combined_sig(sig):
        modes = {LINE_MAP[lid]["mode"] for lid in sig if lid in LINE_MAP}
        return modes == {"bus", "metro"}

    if not any(_is_combined_sig(_route_signature(seq)) for seq in candidates):
        for b_w, m_w in ((0.88, 1.05), (1.05, 0.88)):
            alt_comb = _dijkstra(
                origin_stop_id,
                dest_stop_id,
                traffic,
                allowed_modes={"metro", "bus", "walk"},
                transfer_penalty_min=1.5,
                walk_multiplier=1.15,
                bus_cost_weight=b_w,
                metro_cost_weight=m_w,
                penalize_single_mode=True,
            )
            if alt_comb:
                sig = _route_signature(alt_comb)
                if _is_combined_sig(sig) and sig not in found_sigs and not _has_line_loop(sig):
                    found_sigs.add(sig)
                    candidates.append(alt_comb)
                    break

    # Try one extra alternative penalizing the fastest route's primary line
    if candidates:
        primary_lines = set(e["line_id"] for e in candidates[0] if e["mode"] != "walk")
        for avoid_line in list(primary_lines)[:2]:
            alt = _dijkstra(
                origin_stop_id,
                dest_stop_id,
                traffic,
                allowed_modes={"metro", "bus", "walk"},
                transfer_penalty_min=4.5,
                avoid_line_ids={avoid_line},
            )
            if alt:
                sig = _route_signature(alt)
                if sig not in found_sigs and not _has_line_loop(sig):
                    found_sigs.add(sig)
                    candidates.append(alt)

    routes = []
    for idx, seq in enumerate(candidates[:5]):
        route = _build_route_summary(
            route_id=f"route-{idx + 1}",
            edge_seq=seq,
            traffic=traffic,
            departure_dt=departure_dt,
            use_smart_card=use_smart_card,
            first_mile_walk=first_mile_walk,
            last_mile_walk=last_mile_walk,
            predictor=predictor,
        )
        routes.append(route)

    _score_and_tag_routes(routes)

    # Pick nearby stops around origin & destination for map context
    nearby_origin = find_nearby_stops(origin_info["lat"], origin_info["lng"], limit=4)
    nearby_dest = find_nearby_stops(dest_info["lat"], dest_info["lng"], limit=4)

    return {
        "origin": origin_info,
        "destination": dest_info,
        "departure_time": departure_dt.strftime("%H:%M"),
        "day_of_week": int(day_of_week),
        "traffic": traffic,
        "smart_card": use_smart_card,
        "route_count": len(routes),
        "routes": routes,
        "nearby_origin_stops": nearby_origin,
        "nearby_dest_stops": nearby_dest,
        "data_notice": {
            "network": "Curated Bengaluru GTFS-style network (Namma Metro + BMTC)",
            "traffic": "Live API" if Config.external_api_status()["traffic_api"] else "Calibrated historical peak-hour model",
            "weather": "Live API" if Config.external_api_status()["weather_api"] else "User-selected / historical baseline",
        },
    }
