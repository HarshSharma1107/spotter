# Fuel Route Optimizer API

Django API that takes a start and finish location within the USA and returns:
- the driving route as map-ready GeoJSON,
- cost-effective fuel stops along the route (based on the provided fuel price CSV),
- total fuel cost for the trip.

## Requirements met

- **Latest stable Django**: Django 5.2 (`requirements.txt`).
- **Inputs**: `start` and `finish` (USA locations) via query params. Optional lat/lng inputs also supported.
- **Routing / map**: OSRM public routing API (free, no key).
- **Fuel data**: uses `fuel-prices-for-be-assessment.csv` (provided).
- **Vehicle assumptions**: max range 500 miles, 10 MPG, starts with a full tank (50 gallons).
- **Multiple fuel stops**: returned when route distance exceeds one tank range.
- **Total fuel spend**: returned as `fuel_plan.total_fuel_cost_usd` (and gallons).
- **Fast / minimal external calls**: 1 routing call per request; geocoding only for text inputs (cached in-memory).

## Project structure

```text
assessment/
  config/                  # Django project settings/urls
  routing/
    views.py               # GET /api/route/ handler
    urls.py
    services/
      routing.py           # OSRM route call (1 call/request)
      geocode.py           # Nominatim geocode + in-memory cache
      optimizer.py         # corridor filter + min-cost fuel planning
      geo.py               # distance/projection helpers
    data/stations.json     # precomputed station price+lat/lng data
    management/commands/load_fuel_prices.py
  fuel-prices-for-be-assessment.csv
  requirements.txt
  README.md
  LOOM_SCRIPT.md
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py runserver
```

Server: `http://127.0.0.1:8000`

## API

### Endpoint

`GET /api/route/`

### Query params

Text locations (USA):
- `start` (required) - e.g. `Dallas,TX`
- `finish` (required) - e.g. `Chicago,IL`

Or coordinates (skips geocoding):
- `start_lat`, `start_lng`
- `finish_lat`, `finish_lng`

### Example requests

Short route (no refuel needed):
```text
http://127.0.0.1:8000/api/route/?start=New%20York,NY&finish=Philadelphia,PA
```

Mid route (refuel needed):
```text
http://127.0.0.1:8000/api/route/?start=Dallas,TX&finish=Chicago,IL
```

Coast-to-coast (multiple stops):
```text
http://127.0.0.1:8000/api/route/?start=Los%20Angeles,CA&finish=New%20York,NY
```

Coordinates-only (fastest, 1 external call):
```text
http://127.0.0.1:8000/api/route/?start_lat=34.0522&start_lng=-118.2437&finish_lat=40.7128&finish_lng=-74.0060
```

### Example response (shape)

```json
{
  "start": {"name": "Dallas,TX", "lat": 32.7767, "lng": -96.797},
  "finish": {"name": "Chicago,IL", "lat": 41.8781, "lng": -87.6298},
  "route": {
    "distance_miles": 966.39,
    "duration_minutes": 872.4,
    "geometry": {
      "type": "LineString",
      "coordinates": [[-96.797, 32.7767], ["..."]]
    }
  },
  "fuel_plan": {
    "range_miles": 500,
    "mpg": 10,
    "tank_capacity_gallons": 50.0,
    "start_full_tank": true,
    "total_gallons": 46.639,
    "total_fuel_cost_usd": 134.63,
    "stops": [
      {
        "mile_marker": 40.8,
        "gallons": 4.082,
        "cost_usd": 11.43,
        "price_per_gallon": 2.800667,
        "off_route_miles": 3.79,
        "station": {
          "id": "68213",
          "name": "CADOO MILLS",
          "city": "Caddo Mills",
          "state": "TX",
          "lat": 33.068267,
          "lng": -96.239093
        }
      }
    ]
  },
  "assumptions": [
    "Vehicle range 500 miles (10 mpg, 50 gal tank), starts full.",
    "Fuel prices from provided CSV; station coordinates precomputed from city/state (one-time).",
    "Stops chosen from provided stations within route corridor to minimize fuel purchase cost (greedy lookahead).",
    "Routing/geocoding via OSRM + Nominatim (public, free); one routing call per request."
  ]
}
```

### Error responses

- `400` - missing/invalid input or location could not be geocoded
- `422` - no feasible fuel plan within range constraints for the route/corridor
- `502` - upstream routing/geocoding service failure

## How it works

1. **Resolve start/finish**
   - Uses coordinates directly if provided.
   - Otherwise geocodes text locations via Nominatim (US-only), with in-memory `lru_cache`.

2. **Get route (single call)**
   - Calls OSRM once: `/route/v1/driving/{lng,lat;lng,lat}?overview=full&geometries=geojson...`
   - Uses returned GeoJSON geometry, distance, and duration.

3. **Load fuel stations (in memory)**
   - Loads precomputed `routing/data/stations.json` once (from the provided CSV).
   - CSV rows are deduped by OPIS Truckstop ID (lowest price kept), US-only.

4. **Pick cost-effective fuel stops**
   - Builds a route corridor and keeps nearby candidate stations.
   - Projects stations onto route mile markers.
   - Plans refuels with a 50-gallon tank / 500-mile range (starts full).
   - Optimizes for minimum fuel purchase cost under range constraints.

5. **Return totals**
   - `gallons = miles_driven / 10`
   - `cost = gallons * station_price`
   - Includes per-stop and total gallons/cost.

## External API usage (important)

- **1 OSRM routing call per request** (always).
- **0 geocode calls** when lat/lng are provided.
- **Up to 2 geocode calls** when `start`/`finish` text is provided (cached in-memory for repeats).
- No per-station routing calls.

## Data prep (already included)

`routing/data/stations.json` is already generated and committed.

To rebuild it from the CSV:
```powershell
python manage.py load_fuel_prices --csv fuel-prices-for-be-assessment.csv --cities-csv routing/data/us_cities.csv
```

Notes:
- The source CSV does not include lat/lng, so station coordinates are precomputed once (offline) from city/state.
- Runtime does not geocode stations.

## Demo (Loom / Postman)

Use the requests in the **Example requests** section and show:
- short route (no stop),
- mid route (1+ stops),
- coast-to-coast (multiple stops),
- JSON fields: route geometry, fuel stops, total gallons, total fuel cost.

See `LOOM_SCRIPT.md` for a 5-minute walkthrough script.

## Notes / limitations

- Uses public OSRM/Nominatim endpoints (free demo services). For production, point to self-hosted services via Django settings.
- Station coordinates are city/state approximations because the CSV has no exact coordinates.
- Fuel optimization is computed over corridor candidates from the provided station dataset.
