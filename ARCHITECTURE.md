# GreenQuanta architecture

## Runtime topology

The prototype is deliberately self-contained: locally, a Python standard-library HTTP service hosts the static browser client and `/api/v1` endpoints. On Vercel, `web/` is the static output and `api/index.py` adapts the same handler to a Python Function. SQLite stores road state, the latest 1,000 optimization runs, and sensor reading history. The browser requests the current graph and sends optimization, traffic, and sensor input through JSON. No remote tiles or APIs are required. The network canvas is an SVG schematic rendered from sample node coordinates.

```text
Browser UI (web/)
   ├─ GET graph / analytics / history
   ├─ POST route optimization ──> Dijkstra + discrete QPSO
   ├─ POST traffic update ──────> SQLite road state ──────> recalculation
   └─ POST sensor payload ─────> validation ─────────────> state + reading history
```

## Domain model

- Intersection: stable string ID, display name, schematic coordinates.
- Road: stable ID, name, endpoint IDs, distance, nominal minutes, congestion `[0,1]`, blocked flag, demo vehicle count.
- Route: simple ordered node path and derived road IDs, distance, modeled travel time, congestion exposure, modeled fuel, modeled CO₂, normalized weighted fitness.
- Sensor reading: validated incoming sensor ID, road ID, count, density, timestamp, and receipt timestamp, stored durably. Online/offline status is not yet inferred.

## Optimization

Fuel rate and emission factor assumptions are stated in the UI and README. Route metrics are derived from road state; they are not direct sensor outputs. Objective normalization references are fixed at 90 minutes, 1 congestion exposure, 3 L, and 7 kg CO₂. Configurable weights are validated and normalized to a unit sum.

Dijkstra expands active neighboring roads with the additive weighted edge cost, yielding the deterministic optimum for the current scalar objective. QPSO is independently implemented over discrete valid paths. Particles are arrays of node IDs rather than unconstrained continuous coordinates. A quantum-inspired update uses a stochastic personal/global best guide, mean-best node membership, and a decreasing contraction coefficient to select a waypoint. The graph path search repairs the two route segments; repeated-node splices are discarded. Personal and global bests are retained across bounded iterations, with a reproducible random seed and convergence history.

## API and error behavior

The API is versioned under `/api/v1`. Request body parsing rejects malformed JSON. Input errors return JSON with a clear `error` message and a 4xx code. Optimization rejects unknown/equal locations, invalid weights, and disconnected routes. Road state can be changed or reset through explicit POST operations. The development server binds to `0.0.0.0` by default for preview/container access; set `GREENQUANTA_HOST=127.0.0.1` to restrict it to loopback. CORS is permissive for local development.

## Limits and extension points

The current build is a demonstration prototype: a small undirected illustrative graph, no authentication, no real-time telemetry, no hardware discovery, no map provider, and no background optimizer. Sensor timestamps and receipt times are stored, but online/offline presence needs a configured heartbeat timeout before representing device status. On Vercel, SQLite is placed in `/tmp` and is ephemeral per function instance; configure a hosted database for durable, shared state. For production, add authentication, restrictive CORS, request bounds, and time-varying traffic with validated source provenance.
