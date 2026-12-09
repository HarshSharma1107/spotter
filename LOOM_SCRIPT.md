# Loom Script (5 min)

## 0:00–0:30 — Intro
Hi, this is a small Django API that plans a driving route in the USA and picks cost-effective fuel stops. You give it a start and finish, it returns the route map geometry plus where to refuel, how many gallons to buy, and total fuel cost. It assumes a 500-mile max range, 10 MPG, and the truck starts with a full tank.

## 0:30–1:00 — Start server
Show terminal:
```powershell
pip install -r requirements.txt
python manage.py runserver
```
Server runs on `http://127.0.0.1:8000`.

## 1:00–2:30 — Postman demo (dummy data to use)

**Method:** `GET`  
**URL:** `http://127.0.0.1:8000/api/route/`  
**Body:** none (this API uses query params)

### Request 1 (short route, no stop)
Postman Params:
| Key | Value |
|---|---|
| start | New York,NY |
| finish | Philadelphia,PA |

Full URL:
`http://127.0.0.1:8000/api/route/?start=New%20York,NY&finish=Philadelphia,PA`

Say: "Short trip, under 500 miles, so no fuel stop needed. Response shows route distance/duration, GeoJSON route geometry for mapping, and `fuel_plan` with zero stops and zero cost."

### Request 2 (mid route, refuel needed)
Postman Params:
| Key | Value |
|---|---|
| start | Dallas,TX |
| finish | Chicago,IL |

Full URL:
`http://127.0.0.1:8000/api/route/?start=Dallas,TX&finish=Chicago,IL`

Say: "This is ~966 miles, so one tank isn’t enough. The API returns needed stops with mile marker, station name/city/state, price per gallon, gallons to buy, cost for that stop, and totals (`total_gallons`, `total_fuel_cost_usd`)."

### Request 3 (coast-to-coast, multiple stops)
Postman Params:
| Key | Value |
|---|---|
| start | Los Angeles,CA |
| finish | New York,NY |

Full URL:
`http://127.0.0.1:8000/api/route/?start=Los%20Angeles,CA&finish=New%20York,NY`

Say: "Long route shows multiple fuel stops spaced within the 500-mile range, and total money spent based on 10 MPG."

### Request 4 (optional, coordinates-only = 1 routing call)
Postman Params:
| Key | Value |
|---|---|
| start_lat | 34.0522 |
| start_lng | -118.2437 |
| finish_lat | 40.7128 |
| finish_lng | -74.0060 |

Full URL:
`http://127.0.0.1:8000/api/route/?start_lat=34.0522&start_lng=-118.2437&finish_lat=40.7128&finish_lng=-74.0060`

Say: "You can also pass coordinates to skip geocoding, so the request makes only 1 OSRM routing call."

## 2:30–4:30 — Code walkthrough

1. `routing/views.py`  
   "API entry point. Validates input, resolves start/finish (coords or geocoded text), calls the routing service, runs the fuel optimizer, and returns JSON."

2. `routing/services/routing.py`  
   "Makes **one** OSRM call per request (`/route/v1/driving/...overview=full&geometries=geojson`). That gives route geometry and distance. No repeated map/routing calls."

3. `routing/services/geocode.py`  
   "Only used when user passes city names. Uses Nominatim and caches results in memory (`lru_cache`) so repeated locations don’t re-call."

4. `routing/data/stations.json` + `routing/management/commands/load_fuel_prices.py`  
   "The provided fuel-price CSV is preprocessed once: dedupe stations, keep lowest price, keep US stations, and attach lat/lng by city/state. Runtime loads this JSON into memory, so requests stay fast and we don’t geocode stations."

5. `routing/services/optimizer.py`  
   "Picks cheap stops along the route. It filters stations near the route corridor, projects them to a mile marker on the route, then plans fuel with a 50-gallon tank (500 miles). It buys fuel at cost-effective reachable stations so we never run out of range, and computes gallons = miles/10 and cost = gallons * price."

6. `config/urls.py` / `routing/urls.py`  
   "Simple Django wiring: `/api/route/`."

## 4:30–5:00 — Close
"Summary: built in latest stable Django, uses the provided fuel-price CSV, returns route + optimal/cost-effective fuel stops + total fuel cost, uses only 1 routing API call per request (plus optional cached geocoding for text inputs), and responds quickly because station data is preloaded in memory."
