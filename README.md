# Weather-Aware Truck Routing

A React + Django app that helps a truck driver pick the safest route. It compares three routes by the forecast weather the truck will meet at each point along the trip, the load weight, and the drive time.

**Live app:** https://weather-aware-truck-routing-smoky.vercel.app · **API:** https://truck-routing-api-chi.vercel.app/api/health/ · **Walkthrough:** `<your Loom link>`

## What it does

1. The driver enters an origin, a destination, a departure time and a load weight, and picks a checkpoint spacing of 10, 25 or 50 miles.
2. The API fetches **three route options** and places a **checkpoint** every N miles on each one.
3. For each checkpoint it works out the truck's **ETA** and reads the hourly forecast **for that hour at that place**: wind, rain and snow.
4. Each checkpoint gets a **risk level** (Low → No Travel) from the thresholds and load rules in the brief.
5. The routes are **ranked** by the brief's rules, and the app shows in one line which rule decided the pick.
6. The map shows every route, colour-coded checkpoints with ETA and weather on hover, and a **weather risk heatmap along the corridor**. A **0–48 h slider** (with play) moves the heatmap through time.

## Logic

### Risk per checkpoint (`backend/routing/risk.py`)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules applied on top of wind:
- ≥55 mph is No Travel for any load.
- 45–54 mph with more than 30,000 lb is No Travel.
- 35–44 mph with more than 40,000 lb is Severe.

A checkpoint's level is the **worst** of its wind, rain and snow levels. The app also shows which of the three caused it.

**Boundaries.** Each band starts at its lower number; for example, 0.25 in/hr of rain is High. Rain and snow "No Travel" are strictly above the top value (>1.00 and >3.0), as the table says. "+30,000 lb" is read as more than 30,000 lb.

### Miles per level

The stretch between two checkpoints takes the **worse** of its two ends, so a storm at one checkpoint can't be averaged away. The level miles and the **distance-weighted average risk** (Low = 0 … No Travel = 4) are built from these stretches.

### Recommendation

Routes are sorted by this key, in order:

1. Fewest **No Travel** miles. The brief doesn't list it, but No Travel is worse than Severe, so it comes first.
2. Fewest **Severe** miles
3. Fewest **High** miles
4. Lowest **average risk**
5. Shortest **travel time**

### Timing

The ETA at a checkpoint is the departure time plus that point's share of the route's drive time, by distance. The forecast hour used is the ETA rounded to the nearest hour, in UTC. A checkpoint past the end of the forecast is shown as **"No forecast"** and counted as Low; the route card says how many there are.

### Heatmap

Forecast cells are placed every 25 mi along each route and 20 mi to each side, then merged onto a ~0.1° grid; overlapping routes share cells. The API returns the risk level of every cell for each hour from 0 to 48 after departure, so moving the slider makes **no network calls**. On the map each cell is a soft circle in its risk colour, created once per plan; the slider only restyles the circles, which keeps it smooth. Unlike an additive heatmap, nearby low-risk cells don't stack up into a misleading "hot" colour.

## Data sources (all free)

| Need | Service | Key |
|---|---|---|
| Geocoding | Nominatim (OpenStreetMap) | none |
| Routing | OSRM public server. Uses OpenRouteService **driving-hgv** (truck profile) when `ORS_API_KEY` is set | optional |
| Weather | Open-Meteo hourly forecast: wind at 10 m, rain + showers, snowfall | none |
| Map tiles | OpenStreetMap | none |

Routers often return fewer than three alternatives on long trips. When that happens, the API builds more by routing through a point pushed sideways from the midpoint of the trip. It drops detours more than 60% longer than the fastest route and near-duplicates (more than 85% overlap).

Weather calls are batched, up to 50 locations per request. Nearby points share one ~0.1° forecast cell, the API only asks for as many forecast days as the trip needs, results are cached for 30 minutes, and it backs off when rate-limited.

## Project layout

```
backend/                Django + DRF (stateless, no database)
  routing/risk.py       risk rules and route ranking (pure functions)
  routing/geo.py        distance, sampling and offset helpers
  routing/services.py   geocoding, routing and weather clients
  routing/planner.py    routes → checkpoints → risk → ranking → heatmap
  routing/views.py      POST /api/plan/, GET /api/health/
  routing/tests.py      unit tests for rules, ranking and the endpoint
frontend/               React (Vite) + react-leaflet
  src/components/       PlanForm, RouteList, TripMap, HeatLayer, ForecastSlider
render.yaml             Render blueprint for the API
```

## Run locally

```bash
# API
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py test routing
python manage.py runserver 8000

# Frontend (new terminal)
cd frontend
cp .env.example .env        # VITE_API_URL=http://localhost:8000
npm install
npm run dev                 # http://localhost:5173
```

## API

`POST /api/plan/`

```json
{
  "origin": "Denver, CO",
  "destination": "Salt Lake City, UT",
  "departure": "2027-01-04T14:00:00Z",
  "load_lb": 35000,
  "interval_mi": 25
}
```

The response holds `routes[]`, each with its geometry, distance, duration, arrival, `checkpoints[]` (ETA, wind, rain, snow, level, reasons), a summary (miles per level, average risk, worst level), `rank`, `recommended` and, for the pick, `reason`. It also holds `heatmap` with `points`, `hours` and `levels[hour][point]`.

## Deploy (both parts on Vercel's free plan)

- **API:** import the repo into Vercel with **Root Directory = `backend`**. `backend/vercel.json` runs Django through Vercel's Python runtime. Set `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=.vercel.app`, `DJANGO_SECRET_KEY=<random>`, and optionally `ORS_API_KEY`.
- **Frontend:** import the same repo again with **Root Directory = `frontend`** (Vite preset), and set `VITE_API_URL=https://<api-project>.vercel.app`.
- Then set `CORS_ALLOWED_ORIGINS=https://<frontend-project>.vercel.app` on the API project.

`render.yaml` is also included if you prefer Render for the API.

## Limits and next steps

- Hourly forecasts are used as hourly rates. Sustained wind is used, not gusts; adding a gust rule would be a small change in `risk.py`.
- Without an ORS key, routes come from the car profile, so truck restrictions (bridge heights, hazmat) are not modelled.
- Possible next steps: allow a custom stop or rest breaks in the ETA model, and suggest a delayed departure when every route crosses severe weather.
