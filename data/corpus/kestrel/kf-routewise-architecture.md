# RouteWise Architecture

Document control: CANARY-KF-OAJSGY · Confidential · Access: Engineering
Owner: Dispatch Platform team (Head of Engineering: Martin Cole) · Status: current for RouteWise v1.9 · Last updated: September 2026

## Purpose

RouteWise is the route optimiser inside Dispatch, Kestrel's planning system. Dispatchers at MAN-1, LDS-3, BHM-2 and BRS-4 submit a set of stops, vehicles and drivers; RouteWise returns an optimised plan that respects vehicle capacity, depot opening hours and driver-hours rules, and then pushes published routes to Kestrel Track. This page describes the production architecture. RouteWise v2 (Project Falcon) changes the optimiser algorithm but keeps the components below.

## Component overview

```
Dispatch UI --> dispatch-api --> [queue: dispatch-jobs] --> optimiser workers
                     |                                          |
                     +-----------> Postgres (routewise_prod) <--+
                                          |
                                 track-sync service --> Kestrel Track
```

| Component | Runtime | Responsibility |
|---|---|---|
| `dispatch-api` | REST service, 4 pods | Accepts planning requests, validates input, enqueues jobs, serves results |
| `dispatch-jobs` | Job queue | Holds optimisation jobs in FIFO order per site |
| Optimiser workers | `routewise-worker`, 6–16 pods (autoscaled) | Solve the routing problem for one job at a time |
| Postgres | `routewise_prod` database, primary + 1 replica | Stops, vehicles, plans, job state, audit log |
| `track-sync` | Background service, 2 pods | Publishes approved routes to Kestrel Track |

## dispatch-api

Public (internal network only) REST endpoints, all under `/api/v1`:

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/routes` | Submit a planning request (stops, vehicles, drivers, site code). Returns `202 Accepted` with a `job_id`. |
| GET | `/api/v1/routes/{route_id}` | Fetch a published route. |
| GET | `/api/v1/jobs/{id}` | Poll job status: `queued`, `running`, `succeeded`, `failed`. Failed jobs include an error code such as KF-219 or KF-114. |
| POST | `/api/v1/routes/{route_id}/publish` | Publish a plan to drivers and trigger Kestrel Track sync. |
| GET | `/health` | Readiness check: database reachable, queue reachable. |

Input validation happens in `dispatch-api` before anything is enqueued. Validation failures return `422` with the relevant code, for example KF-101 when an address cannot be geocoded or KF-231 when a depot is closed at the planned arrival time.

## Job queue and optimiser workers

- `dispatch-api` writes a job row to Postgres and places a message on `dispatch-jobs`.
- An optimiser worker claims the job, loads stops and constraints from Postgres, runs the solver, and writes the plan back.
- Workers autoscale on queue depth: one extra pod for every 20 queued jobs, from a floor of 6 to a ceiling of 16.
- Each worker holds up to 3 database connections while a job runs.

### The 90-second job timeout (KF-219)

Every optimisation job has a hard wall-clock limit of **90 seconds**, measured from the moment a worker claims it. If the solver has not returned a plan by then, the worker abandons the job, marks it `failed`, and `dispatch-api` reports **KF-219 – route optimiser timeout**. The dispatcher guidance is to retry with fewer stops or split the route. The timeout exists so a single pathological job cannot block a worker during the morning planning window. KF-219 also appears when a worker is waiting for a database connection, because time spent waiting counts towards the 90 seconds.

## Postgres and connection pooling

- Database `routewise_prod` on a managed Postgres instance; one streaming replica used for reporting only.
- All services connect through the shared connection pool. **Maximum pool size: 50.**
- Pool settings live in the `routewise-config` repository (`pool.max_size`, `pool.acquire_timeout_ms`). Changes go through code review and are deployed like application code.
- When the pool is exhausted, new requests wait up to `acquire_timeout_ms` (default 30,000). Because workers count wait time against the job timeout, pool exhaustion shows up first as a spike in KF-219, not as database errors. See the Postmortem: RouteWise Outage 14 August 2026 for an example.
- Credentials are read from vault path `kv/prod/routewise-db` at start-up and rotated according to the Credential Rotation Procedure.

## Kestrel Track sync

The `track-sync` service listens for publish events and sends routes and stop sequences to Kestrel Track. Failures retry with exponential backoff for 10 minutes; after that the route is flagged with **KF-305 – Kestrel Track sync failed** and dispatchers see a banner in Dispatch. The sync lag metric `track_sync_lag_seconds` should stay below 120 seconds in normal operation.

## Deployment

- Container images are built in CI and deployed with a rolling update, one pod at a time.
- Deployments are blocked 06:00–10:00 on weekdays (the planning window) and during the peak-season change freeze.
- Configuration changes, including pool settings, follow the same pipeline and require one reviewer from the Dispatch Platform team.
- Rollback is a single pipeline action that redeploys the previous image and configuration.

## Monitoring dashboards

| Dashboard | Key panels |
|---|---|
| RouteWise – Overview | Jobs per minute by site, success rate, KF-219 rate, p95 job duration |
| RouteWise – Database | `pg_pool_active`, `pg_pool_max`, wait time for a connection, slow queries |
| RouteWise – Queue | `dispatch-jobs` depth, worker count, oldest message age |
| Track Sync | `track_sync_lag_seconds`, KF-305 count |

Alert thresholds and paging rules are in the Incident Response Runbook.

## Known limits

- **About 40 stops per route.** Above this, p95 solve time rises sharply and KF-219 timeouts become likely. Dispatchers should split larger multi-drop routes.
- Maximum 250 stops per planning request across all vehicles.
- Plans covering more than one site in a single request are not supported.
- Cold-chain loads for the North region must be planned from LDS-3.
