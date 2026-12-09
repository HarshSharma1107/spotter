import json
import math
import heapq
from functools import lru_cache
from pathlib import Path
from .geo import nearest_on_route_indexed, build_route_index, cumulative_miles

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "stations.json"
RANGE_MILES = 500
MPG = 10
TANK_GAL = RANGE_MILES / MPG  # 50

@lru_cache(maxsize=1)
def load_stations():
    with open(DATA_PATH, encoding="utf-8") as f:
        st = json.load(f)
    grid = {}
    for s in st:
        k = (int(math.floor(s["lat"])), int(math.floor(s["lng"])))
        grid.setdefault(k, []).append(s)
    return st, grid

def _corridor_stations(route_points, route_cum, corridor_miles, route_index=None):
    # ponytail: route-bbox + 1-degree station grid prefilter, then point-to-polyline on downsampled route.
    lats = [p[0] for p in route_points]
    lngs = [p[1] for p in route_points]
    pad = corridor_miles / 60.0
    min_lat, max_lat = min(lats) - pad, max(lats) + pad
    min_lng, max_lng = min(lngs) - pad - 0.5, max(lngs) + pad + 0.5
    stations, grid = load_stations()
    candidates = []
    for la in range(int(math.floor(min_lat)), int(math.floor(max_lat)) + 1):
        for lo in range(int(math.floor(min_lng)), int(math.floor(max_lng)) + 1):
            candidates.extend(grid.get((la, lo), ()))
    out = []
    for s in candidates:
        lat, lng = s["lat"], s["lng"]
        if not (min_lat <= lat <= max_lat and min_lng <= lng <= max_lng):
            continue
        dist, mile = nearest_on_route_indexed(lat, lng, route_points, route_cum, route_index)
        if dist <= corridor_miles and 0 < mile < route_cum[-1]:
            out.append({**s, "mile_marker": mile, "off_route_miles": dist})
    out.sort(key=lambda x: (x["mile_marker"], x["price"]))
    # ponytail: keep cheapest few per 25-mile bucket to keep DP small on long routes.
    buckets = {}
    for s in out:
        b = int(s["mile_marker"] // 25)
        buckets.setdefault(b, []).append(s)
    pruned = []
    for b in sorted(buckets):
        bucket = sorted(buckets[b], key=lambda x: (x["price"], x["off_route_miles"]))
        pruned.extend(bucket[:3])
    pruned.sort(key=lambda x: (x["mile_marker"], x["price"]))
    return pruned

def _has_gap(corridor, total_miles, limit=RANGE_MILES):
    marks = [0.0] + [s["mile_marker"] for s in corridor] + [total_miles]
    return any(marks[i + 1] - marks[i] > limit - 1 for i in range(len(marks) - 1))

def _downsample(points, max_points=200):
    # ponytail: OSRM returns very dense geometry; downsample for corridor/projection math, keep full geometry for response.
    if len(points) <= max_points:
        return points
    step = (len(points) - 1) / (max_points - 1)
    return [points[int(round(i * step))] for i in range(max_points)]

def plan_fuel(route_points, total_miles):
    if total_miles <= RANGE_MILES + 1e-6:
        return _result(0.0, 0.0, [])
    pts = _downsample(route_points)
    cum = cumulative_miles(pts)
    # scale markers to OSRM's authoritative distance
    scale = total_miles / cum[-1] if cum[-1] else 1.0
    cum = [c * scale for c in cum]
    ridx = build_route_index(pts)
    corridor = _corridor_stations(pts, cum, 10, ridx)
    if _has_gap(corridor, total_miles):
        corridor = _corridor_stations(pts, cum, 25, ridx)

    # Min-cost plan: Dijkstra on (station_index, tank_level).
    # States at each station: arrive with some tank, optionally buy gas (pay station price), drive to reachable next station.
    # Buy options considered: none, just-enough-to-reach each reachable station, just-enough-to-reach destination, full tank.
    # ponytail: discretize tank to 0.01 gal for state key; graph is small (corridor stations only).
    eps = 1e-6
    nodes = [{"mile_marker": 0.0, "price": None, "is_start": True}] + corridor
    n = len(nodes)

    # forward reach lists (index in nodes)
    reach = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = nodes[j]["mile_marker"] - nodes[i]["mile_marker"]
            if d > RANGE_MILES + eps:
                break
            reach[i].append(j)

    def tank_key(t):
        return int(round(t))  # 1 gal buckets; ponytail: coarse state key keeps DP fast

    INF = 10 ** 15
    dist = {}
    prev = {}
    pq = []
    k0 = (0, tank_key(TANK_GAL))
    dist[k0] = 0.0
    prev[k0] = None
    heapq.heappush(pq, (0.0, 0, TANK_GAL))

    best = (INF, None)  # (cost, state_key_at_dest_reachable_node)
    seen = set()
    while pq:
        c, i, tank = heapq.heappop(pq)
        ki = (i, tank_key(tank))
        if ki in seen:
            continue
        seen.add(ki)
        if c > dist.get(ki, INF) + 1e-9:
            continue
        mile_i = nodes[i]["mile_marker"]
        if mile_i + tank * MPG >= total_miles - eps:
            if c < best[0]:
                best = (c, ki)
            continue
        if nodes[i].get("is_start"):
            options = [(tank, c)]
        else:
            price = nodes[i]["price"]
            options = [(tank, c)]  # buy nothing
            # fill full
            if tank < TANK_GAL - eps:
                options.append((TANK_GAL, c + (TANK_GAL - tank) * price))
            # just enough for each reachable node / destination
            targets = [nodes[j]["mile_marker"] for j in reach[i]] + [total_miles]
            for tm in targets:
                need = (tm - mile_i) / MPG
                if need > tank + eps and need <= TANK_GAL + eps:
                    tg = min(TANK_GAL, need)
                    options.append((tg, c + (tg - tank) * price))

        for tank2, c2 in options:
            for j in reach[i]:
                need = (nodes[j]["mile_marker"] - mile_i) / MPG
                if need > tank2 + eps:
                    continue
                arr = tank2 - need
                kj = (j, tank_key(arr))
                if c2 + 1e-9 < dist.get(kj, INF):
                    dist[kj] = c2
                    prev[kj] = (ki, i, tank, tank2)
                    heapq.heappush(pq, (c2, j, arr))

    if best[1] is None:
        raise ValueError(f"No feasible fuel plan found within {RANGE_MILES}-mile range constraints.")

    # reconstruct purchases
    path = []
    cur = best[1]
    while prev.get(cur) is not None:
        p = prev[cur]
        path.append(p)
        cur = p[0]
    path.reverse()
    stops = []
    for (_, i, tank_before, tank_after) in path:
        if nodes[i].get("is_start"):
            continue
        buy = tank_after - tank_before
        if buy > 1e-6:
            s = nodes[i]
            stops.append({
                "mile_marker": round(s["mile_marker"], 1),
                "gallons": round(buy, 3),
                "cost_usd": round(buy * s["price"], 2),
                "price_per_gallon": s["price"],
                "off_route_miles": round(s.get("off_route_miles", 0.0), 2),
                "station": {k: s[k] for k in ("id", "name", "city", "state", "lat", "lng")},
            })
    total_gal = round(sum(s["gallons"] for s in stops), 3)
    total_cost = round(sum(s["cost_usd"] for s in stops), 2)
    return _result(total_gal, total_cost, stops)

def _result(total_gal, total_cost, stops):
    return {
        "range_miles": RANGE_MILES,
        "mpg": MPG,
        "tank_capacity_gallons": TANK_GAL,
        "start_full_tank": True,
        "total_gallons": total_gal,
        "total_fuel_cost_usd": total_cost,
        "stops": stops,
    }
