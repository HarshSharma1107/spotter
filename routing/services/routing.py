import requests
from django.conf import settings

class RoutingError(Exception):
    pass

def osrm_route(start_lat, start_lng, finish_lat, finish_lng):
    # single call: returns route geometry + distance/duration
    url = f"{settings.OSRM_URL}/route/v1/driving/{start_lng},{start_lat};{finish_lng},{finish_lat}"
    try:
        r = requests.get(url, params={
            'overview': 'full', 'geometries': 'geojson', 'steps': 'false', 'alternatives': 'false',
        }, timeout=settings.HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        raise RoutingError(f'routing failed: {e}') from e
    if data.get('code') != 'Ok' or not data.get('routes'):
        raise RoutingError(data.get('message') or 'no route found')
    route = data['routes'][0]
    coords = route['geometry']['coordinates']  # [[lng,lat], ...]
    return {
        'geometry': route['geometry'],
        'distance_miles': route['distance'] / 1609.344,
        'duration_minutes': route['duration'] / 60.0,
        'points': [(lat, lng) for lng, lat in coords],
    }
