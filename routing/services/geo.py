import math

R_MILES = 3958.7613

def haversine_miles(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2-lat1)*p)/2 + math.cos(lat1*p)*math.cos(lat2*p) * (1-math.cos((lng2-lng1)*p))/2
    return 2 * R_MILES * math.asin(math.sqrt(a))

def _project_point(lat, lng, lat1, lng1, lat2, lng2):
    # project p onto segment a-b in local equirectangular space; return (t, dist_miles)
    coslat = math.cos(math.radians((lat1 + lat2) / 2)) or 1e-9
    x, y = (lng - lng1) * coslat, lat - lat1
    dx, dy = (lng2 - lng1) * coslat, lat2 - lat1
    seg2 = dx*dx + dy*dy
    t = 0.0 if seg2 == 0 else max(0.0, min(1.0, (x*dx + y*dy) / seg2))
    plat, plng = lat1 + t*dy, lng1 + t*dx / coslat
    return t, haversine_miles(lat, lng, plat, plng)

def build_route_index(route_pts, cell_deg=1.0):
    # ponytail: grid index over route points so station->route lookup checks nearby segments only.
    idx = {}
    for i, (lat, lng) in enumerate(route_pts):
        k = (int(math.floor(lat / cell_deg)), int(math.floor(lng / cell_deg)))
        idx.setdefault(k, []).append(i)
    return idx

def nearest_on_route_indexed(lat, lng, route_pts, cum_miles, route_index, cell_deg=1.0):
    clat, clng = int(math.floor(lat / cell_deg)), int(math.floor(lng / cell_deg))
    candidates = set()
    for dlat in (-1, 0, 1):
        for dlng in (-1, 0, 1):
            for i in route_index.get((clat + dlat, clng + dlng), ()):
                candidates.add(i)
                if i > 0:
                    candidates.add(i - 1)
                if i < len(route_pts) - 1:
                    candidates.add(i)
    if not candidates:
        return nearest_on_route(lat, lng, route_pts, cum_miles)
    best_d, best_m = float("inf"), 0.0
    for i in candidates:
        if i >= len(route_pts) - 1:
            continue
        lat1, lng1 = route_pts[i]
        lat2, lng2 = route_pts[i + 1]
        t, d = _project_point(lat, lng, lat1, lng1, lat2, lng2)
        if d < best_d:
            best_d, best_m = d, cum_miles[i] + t * (cum_miles[i + 1] - cum_miles[i])
    return best_d, best_m

def nearest_on_route(lat, lng, route_pts, cum_miles):
    # fallback full scan (used only when grid misses)
    best_d, best_m = float("inf"), 0.0
    for i in range(len(route_pts) - 1):
        lat1, lng1 = route_pts[i]
        lat2, lng2 = route_pts[i + 1]
        t, d = _project_point(lat, lng, lat1, lng1, lat2, lng2)
        if d < best_d:
            best_d, best_m = d, cum_miles[i] + t * (cum_miles[i + 1] - cum_miles[i])
    return best_d, best_m

def cumulative_miles(route_pts):
    cum = [0.0]
    for i in range(1, len(route_pts)):
        cum.append(cum[-1] + haversine_miles(route_pts[i-1][0], route_pts[i-1][1], route_pts[i][0], route_pts[i][1]))
    return cum
