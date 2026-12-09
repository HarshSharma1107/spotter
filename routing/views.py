from django.http import JsonResponse
from django.views.decorators.http import require_GET
from .services.geocode import geocode, UpstreamError
from .services.routing import osrm_route, RoutingError
from .services.optimizer import plan_fuel, RANGE_MILES, MPG

def _parse_float(v, name):
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ValueError(f'invalid {name}')

def _resolve_point(lat, lng, text, label):
    if lat is not None or lng is not None:
        if lat is None or lng is None:
            raise ValueError(f'{label}_lat and {label}_lng must both be provided')
        return _parse_float(lat, f'{label}_lat'), _parse_float(lng, f'{label}_lng'), text or f'{label} coords'
    if not text or not text.strip():
        raise ValueError(f'{label} is required (provide {label} or {label}_lat/{label}_lng)')
    try:
        point = geocode(text.strip())
    except UpstreamError as e:
        raise UpstreamError(str(e))
    if not point:
        raise ValueError(f'could not geocode {label}: {text!r}')
    return point[0], point[1], text.strip()

@require_GET
def route_view(request):
    try:
        s_lat, s_lng, s_name = _resolve_point(
            request.GET.get('start_lat'), request.GET.get('start_lng'), request.GET.get('start'), 'start')
        f_lat, f_lng, f_name = _resolve_point(
            request.GET.get('finish_lat'), request.GET.get('finish_lng'), request.GET.get('finish'), 'finish')
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)
    except UpstreamError as e:
        return JsonResponse({'error': str(e)}, status=502)

    try:
        route = osrm_route(s_lat, s_lng, f_lat, f_lng)
    except RoutingError as e:
        return JsonResponse({'error': str(e)}, status=502)

    try:
        plan = plan_fuel(route['points'], route['distance_miles'])
    except ValueError as e:
        return JsonResponse({'error': str(e), 'route_distance_miles': round(route['distance_miles'], 1)}, status=422)

    return JsonResponse({
        'start': {'name': s_name, 'lat': s_lat, 'lng': s_lng},
        'finish': {'name': f_name, 'lat': f_lat, 'lng': f_lng},
        'route': {
            'distance_miles': round(route['distance_miles'], 2),
            'duration_minutes': round(route['duration_minutes'], 1),
            'geometry': route['geometry'],  # GeoJSON LineString
        },
        'fuel_plan': plan,
        'assumptions': [
            f'Vehicle range {RANGE_MILES} miles ({MPG} mpg, 50 gal tank), starts full.',
            'Fuel prices from provided CSV; station coordinates precomputed from city/state (one-time).',
            'Stops chosen from provided stations within route corridor to minimize fuel purchase cost (greedy lookahead).',
            'Routing/geocoding via OSRM + Nominatim (public, free); one routing call per request.',
        ],
    })
