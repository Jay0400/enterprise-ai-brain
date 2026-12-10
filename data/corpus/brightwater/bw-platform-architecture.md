# Platform Architecture

Document control: CANARY-BW-8GZKFY · Confidential · Access: Engineering

**Owner:** Platform Engineering (reporting to CTO Arjun Mehta) · **Status:** Current as of release 7.4 · **Last updated:** November 2026

## 1. Overview

Brightwater Insight runs as a set of containerized services on a single production Kubernetes cluster, **`bw-prod-use1`**, in our primary US-East region. Staging runs on `bw-stg-use1` with the same topology at smaller scale. All customer traffic enters through the public API gateway; the web application is a static bundle served from the CDN that calls the same gateway.

```
Browser / API client
        |
   CDN + WAF
        |
  api-gateway  (/v2, legacy /v1)  -- rate limiter (Redis)
        |
  +-----------+----------------+-----------------+
  |           |                |                 |
pulse-api  tide-scheduler  beacon-notifier   auth-service
  |           |                |
  |     tide-connector-workers |
  |           |                |
  +---- insight-db (Postgres) ---- event bus ----+
              |
       insight-warehouse (columnar) + object storage
```

## 2. Namespaces and services

| Namespace | Service | Purpose | Scaling |
|---|---|---|---|
| `gateway` | `api-gateway` | Public entry point; routing, auth checks, rate limiting | HPA on requests per second, 6-30 replicas |
| `insight` | `pulse-api` | Dashboards, widgets, queries for the Pulse module | HPA on CPU, 8-40 replicas |
| `insight` | `tide-scheduler` | Schedules and tracks Tide pipeline runs; writes run state to `insight-db` | 3 replicas, leader election |
| `insight` | `tide-connector-workers` | Pull data from customer sources through connectors, transform, load to the warehouse | HPA on `tide_jobs_queue_depth`, 8-120 replicas |
| `insight` | `beacon-notifier` | Evaluates Beacon alert rules and delivers email, webhook, and chat notifications | HPA on CPU, 4-20 replicas |
| `identity` | `auth-service` | Sign-in for the web app, BrightID single sign-on for staff, token issuance | 4 replicas |

The `tide-connector-workers` autoscaler must scale on queue depth, not CPU: the workers are I/O bound and stay at low CPU even when the queue backs up. See the postmortem for the Tide pipeline delay of 22 September 2026.

## 3. Public API gateway

- **Base URL:** `https://api.brightwater.example/v2`. All new integrations use `/v2`.
- **Legacy `/v1`:** still routed by the gateway to compatibility handlers until **30 June 2027**, when API v1 is retired (announced in release 7.4). After that date `/v1` routes return HTTP 410.
- **Authentication:** API keys for server-to-server calls; short-lived access tokens for the web app. An expired token returns BW-E1001; an invalid key returns BW-E1003.
- **Request IDs:** the gateway adds an `X-Request-Id` header to every request and passes it to downstream services and logs.

### Rate limiter

| Plan | Limit | Error when exceeded |
|---|---|---|
| Growth | 600 requests per minute per API key | BW-E4290, HTTP 429 with `Retry-After` |
| Enterprise | 1,200 requests per minute per API key | BW-E4290, HTTP 429 with `Retry-After` |

The limiter is a sliding-window counter in Redis (`ratelimit-redis`, 3 nodes). If Redis is unavailable the gateway fails open for up to 5 minutes and raises a SEV2 alert.

## 4. Tide pipeline path

1. `tide-scheduler` creates a run and places one job per connector on the `tide-jobs` topic of the event bus.
2. `tide-connector-workers` consume jobs, open the connector to the customer source, and stream records to object storage for staging.
3. **Connector timeout is 120 seconds.** If the upstream source does not respond within 120 seconds, the worker fails the job with **BW-E5002** (upstream connector timeout) and retries up to 3 times with backoff.
4. Schema validation runs before loading; mismatches fail with BW-E3100.
5. Loaded data lands in `insight-warehouse`, where `pulse-api` queries it and `beacon-notifier` evaluates alert rules.

## 5. Data stores

| Store | Technology | Contents | Backups |
|---|---|---|---|
| `insight-db` | Managed Postgres, primary plus 2 replicas | Accounts, workspaces, dashboards, pipeline definitions, run state | Point-in-time recovery, 14 days |
| `insight-warehouse` | Columnar warehouse | Customer datasets loaded by Tide | Daily snapshots, 30 days |
| Object storage | Bucket `bw-prod-use1-staging` | Tide staging files; lifecycle deletes after 7 days | Not backed up |
| `ratelimit-redis` | Redis cluster | Rate-limit counters, short-lived cache | None (rebuildable) |

Datasets are partitioned by workspace ID; every query from `pulse-api` includes the workspace filter, enforced in the data-access layer. Database credentials live at `kv/prod/<service>` (for example `kv/prod/pulse-api`) and rotate every 90 days under the Secrets Rotation Procedure.

## 6. Observability

- **Logs:** structured JSON from every service, including `request_id`, `workspace_id`, `service`, and `severity`. Retained for 30 days hot, 1 year archived.
- **Metrics:** per-service RED metrics (rate, errors, duration), plus `tide_jobs_queue_depth`, `tide_pipeline_lag_minutes`, and `bw_error_code_total{code="BW-E5002"}`.
- **Dashboards:** "API Gateway / 5xx and Rate Limits", "Tide / Pipeline Lag", "Beacon / Delivery Latency", "Cluster / bw-prod-use1 Capacity".
- **Alerts:** Tide pipeline lag over 30 minutes (SEV2), gateway 5xx rate over 2% for 5 minutes (SEV1), BW-E5002 rate more than 10 times its 7-day baseline (SEV2).
- **Tracing:** sampled at 5%, 100% for requests with errors.

## 7. Known limits

- Single region; a full region loss means restoring from backups (target recovery time 8 hours).
- Pulse dashboards above 12 widgets show slower load times.
- Connector throughput depends on customer source systems; the 120-second timeout is not configurable per customer.
