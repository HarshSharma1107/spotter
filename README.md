# Fuel Route Optimizer API (Django)

## What it does
`GET /api/route/` returns the driving route (GeoJSON), cost-effective fuel stops (from provided CSV), and total fuel cost.

**Assumptions**
- Vehicle range: 500 miles (50 gal tank), **10 mpg**. Starts with a full tank.
- Fuel prices: provided `fuel-prices-for-be-assessment.csv` (deduped by OPIS ID, lowest price kept). Station coordinates precomputed once from `City,State` into `routing/data/stations.json` (CSV has no lat/lng). Runtime never geocodes stations.
- "Cost effective" = minimum fuel purchase cost under the 500-mile range constraint (Dijkstra over reachable corridor stations).
- Route follows OSRM driving geometry; stops chosen from provided stations within a 10-25 mile corridor.

## Setup
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py runserver
```

## API
`GET /api/route/?start=New+York,NY&finish=Los+Angeles,CA`

Optional (skips geocoding, 1 external call total):
`GET /api/route/?start_lat=40.7128&start_lng=-74.0060&finish_lat=34.0522&finish_lng=-118.2437`

Response (trimmed):
```json
{
  "start": {"name":"...","lat":...,"lng":...},
  "finish": {"name":"...","lat":...,"lng":...},
  "route": {"distance_miles":..., "duration_minutes":..., "geometry":{"type":"LineString","coordinates":[...]}},
  "fuel_plan": {
    "range_miles":500, "mpg":10, "start_full_tank":true,
    "total_gallons":..., "total_fuel_cost_usd":...,
    "stops":[{"mile_marker":..., "gallons":..., "cost_usd":..., "price_per_gallon":..., "station":{...}}]
  }
}
```
Errors: 400 invalid input, 422 no feasible station plan, 502 routing/geocode upstream failure.

## External calls (kept minimal)
- **1 call/request** when `start_lat/start_lng/finish_lat/finish_lng` are provided: OSRM route only.
- **2-3 calls/request** when text locations are provided: Nominatim geocode start+finish (cached in-memory via `lru_cache`) + 1 OSRM route.
- OSRM: `GET /route/v1/driving/{lon,lat;lon,lat}?overview=full&geometries=geojson` (single call). No per-station routing calls.

## Data prep (one-time, already done)
`routing/data/stations.json` is precomputed. To rebuild:
```powershell
python manage.py load_fuel_prices --csv data/fuel-prices-for-be-assessment.csv --cities-csv routing/data/us_cities.csv
```
(Requires a US cities lat/lng CSV; see command source. `// ponytail: one-time offline prep, not a request-time dependency`.)

## Notes
- `// ponytail:` station coords precomputed offline (CSV lacks lat/lng) so requests stay fast and make 1 routing call.
- `// ponytail:` Dijkstra over corridor stations (not full US graph) keeps compute small and cost-optimal for the model.
