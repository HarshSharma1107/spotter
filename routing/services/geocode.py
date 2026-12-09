from functools import lru_cache
import requests
from django.conf import settings

class UpstreamError(Exception):
    pass

@lru_cache(maxsize=512)
def geocode(query):
    # ponytail: Nominatim is free (1 req/s policy). lru_cache avoids repeat lookups; pass coords to skip entirely.
    q = (query or '').strip()
    if not q:
        return None
    try:
        r = requests.get(
            settings.NOMINATIM_URL,
            params={'q': q, 'format': 'json', 'limit': 1, 'countrycodes': 'us'},
            headers={'User-Agent': 'fuel-route-assessment/1.0'},
            timeout=settings.HTTP_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        raise UpstreamError(f'geocode failed: {e}') from e
    if not data:
        return None
    return float(data[0]['lat']), float(data[0]['lon'])
