# GREENQUANTA

**Optimize Every Route. Reduce Every Impact.**

GreenQuanta is an offline-friendly, simulation-first mobility optimization prototype. It presents a configurable sample road graph, compares a deterministic Dijkstra baseline with a discrete quantum-inspired particle swarm search, and explains route-time, fuel, and CO₂ estimates. It runs using Python's standard library and a browser; no package install, internet connection, map tiles, quantum hardware, or sensor is required.

## Start

Requires Python 3.10+.

```powershell
python app.py
```

Open <http://127.0.0.1:8000>. The server binds to `0.0.0.0` by default so preview/container browsers can reach it; set `GREENQUANTA_HOST=127.0.0.1` to restrict it to the local machine. Set `GREENQUANTA_PORT` to use another port. No environment file or secret is needed.

## Deploy to Vercel

The project includes `vercel.json` and `api/index.py` for Vercel's Python Function runtime. The static client is deployed from `web/`; Vercel rewrites `/api/v1/*` requests to the serverless API adapter. The app needs no external secrets or Python packages. SQLite uses `/tmp` on Vercel, so saved traffic state and history are ephemeral per function instance; use a hosted database before relying on durable or cross-instance state.

For a Git-connected deployment, import the project with the repository root as the Vercel project root. For a direct deployment, upload the project source, including `api/index.py`, `app.py`, `vercel.json`, `requirements.txt`, and all files in `web/`.

## Five-minute demonstration

1. Open Command Center and point out the **SIMULATION MODE** marker. Explain that the schematic depicts a sample graph, not real city streets, and the metrics are estimated.
2. Select North Gate → University East and click **Optimize route**. Show the highlighted recommendation and the travel, distance, fuel, and CO₂ metrics.
3. Open Route Comparison. Compare the QPSO search against Dijkstra on the same normalized objective. Dijkstra is the exact optimum for the additive weighted cost; QPSO can be better or worse and the interface reports results without forcing a QPSO win.
4. Open Traffic Network and increase Market Street congestion or close a corridor. GreenQuanta recalculates a prior route after a traffic change. Reopen links or use **Reset demo** to restore the reproducible starting graph.
5. Back in Command Center, select **Eco priority** to increase fuel and CO₂ weights and rerun. Then inspect Impact Ledger and Optimization Lab for the transparent assumptions and convergence trace.
6. Open System Notes for API paths and the ESP32 sensor example. A successful sensor API request means a payload was received; it does not mean hardware is connected.

Four presets are available in System Notes: Normal Traffic, Peak-Hour Congestion, Sudden Road Closure, and Eco-Friendly Route Priority.

## API

JSON API root: `/api/v1`.

- `GET /api/v1/health`
- `GET /api/v1/network`
- `GET /api/v1/traffic`
- `GET /api/v1/analytics`
- `GET /api/v1/optimization/history`
- `GET /api/v1/sensors`
- `POST /api/v1/optimize`
- `POST /api/v1/traffic/simulate` — `{ "road_id":"R04", "congestion":0.8 }` or `{ "road_id":"R02", "blocked":true }`
- `POST /api/v1/network/reset`
- `POST /api/v1/roads/{road_id}/status`
- `POST /api/v1/sensors/traffic`

Example optimization request:

```json
{
  "origin": "A", "destination": "H",
  "weights": {"time": 0.2, "congestion": 0.2, "fuel": 0.3, "co2": 0.3},
  "population": 30, "iterations": 60, "seed": 17
}
```

Sensor payload:

```json
{"sensor_id":"ESP32_NODE_01","road_id":"R01","vehicle_count":18,"density":0.72,"timestamp":"2026-12-03T10:30:00Z"}
```

The API validates required fields, known roads, nonnegative count, density in `[0,1]`, and ISO timestamps. Road state, up to 1,000 optimization records, and incoming sensor readings are stored in `greenquanta.db` (created automatically). Reset Demo clears modified road conditions but preserves historical runs and sensor inputs. The prototype records sensor timestamps and receipt times; it does not yet infer online/offline device status.

## Optimization design

The road graph is undirected and consists of named intersections and links with a distance, base travel time, congestion value, and blocked status. A candidate is a sequence of node IDs. Only connected, simple paths are returned; blocked links are omitted from graph traversal. Candidate objective values are normalized against documented reference scales (90 minutes, congestion 0–1, 3 L fuel, 7 kg CO₂), then combined by nonnegative user weights normalized to sum to one.

The discrete QPSO implementation maintains a population of valid route particles, personal-best paths, and a global-best path. Each iteration calculates mean-best node membership and a contraction coefficient that decreases from 1.0 toward 0.5. A stochastic update chooses a personal or global guide, samples a route waypoint, and repairs the candidate as connected shortest-path segments. Repeated-node splices are rejected in favor of a valid graph path. The best candidate is retained and the global-best fitness is recorded as convergence history. A seeded Python PRNG makes a run repeatable for the same graph and settings. This is a classical quantum-inspired metaheuristic; no quantum machine or continuous floating point node ID encoding is used.

Dijkstra uses additive edge costs under the same weighted objectives and is the exact optimum for that cost formulation. It is the deterministic baseline, while the discrete QPSO is stochastic and is not guaranteed to find a better route.

## Impact assumptions and limitations

- Fuel estimate: `distance_km × 0.072 L/km × (1 + 0.38 × congestion_exposure)`.
- CO₂ estimate: `fuel_l × 2.31 kg/L`.
- Green Score is a project-defined display score: `max(0, 100 − 100 × normalized fitness)`. It depends on demo normalization references and objective priorities and is not an industry standard.
- Congestion, travel time, fuel, and emissions are sample model outputs. They are not sensor observations or official traffic/emissions estimates.
- The example graph and schematic are illustrative and do not represent a specific street network.
- Routes are undirected simple paths. This prototype does not model turn restrictions, time-dependent edge profiles, vehicle-specific efficiency, or actual GPS locations.
- ESP32 firmware example sends a sample payload over HTTP and requires the operator to configure Wi-Fi, server address, and any network/security policy for their deployment.

## Project structure

- `app.py` — local HTTP server, versioned API, graph model, Dijkstra, discrete QPSO, traffic and sensor validation.
- `greenquanta.db` — created on first run; stores road state, optimization history, and sensor readings.
- `web/` — responsive single-page interface, local schematic, comparison and analytics views.
- `hardware/esp32_sensor.ino` — optional sensor sender example.
- `tests/` — standard-library tests for graph routing, optimizer, estimation, traffic changes, and API validation.
- `ARCHITECTURE.md` — component and data-flow notes.

## Checks

```powershell
python -m unittest discover -s tests -v
python -m py_compile app.py
```

The frontend is dependency-free; serve it through `python app.py` rather than opening the HTML file directly.
