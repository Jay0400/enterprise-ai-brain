# Postmortem: Tide Pipeline Delay 22 September 2026

Document control: CANARY-BW-GQ9IKL · Confidential · Access: Engineering

| Field | Value |
|---|---|
| Incident ID | INC-2026-0922-TIDE |
| Severity | SEV2 |
| Date | 22 September 2026 |
| Service | `tide-connector-workers` on `bw-prod-use1` (Tide module) |
| Impact window | 01:00-11:40 MT |
| Delay | Scheduled pipelines ran **5 h 40 min** late |
| Status | Resolved; action items open |

## Summary

On 22 September 2026, Tide scheduled pipelines completed 5 hours 40 minutes later than normal. Connector jobs queued faster than workers could process them, so many connector calls exceeded the 120-second timeout and failed with **BW-E5002** (upstream connector timeout). The root cause was **misconfigured autoscaling of `tide-connector-workers`**: a Helm values change merged on 21 September switched the HorizontalPodAutoscaler metric from `tide_jobs_queue_depth` to CPU utilization. The workers are I/O bound, CPU stayed near 20%, and the deployment never scaled beyond its minimum of 8 replicas.

## Customer impact

- About 310 customer workspaces had at least one pipeline finish late; the last delayed runs completed at 11:40 MT instead of the usual 06:00 MT.
- BW-E5002 errors peaked at roughly 14,900 per hour against a baseline of about 40.
- Pulse dashboards showed stale data and some Beacon alerts fired late.
- No data was lost; all failed jobs succeeded on retry.
- 46 support tickets, including 9 Enterprise P2s. API availability was not affected, so no uptime credits applied.

## Timeline (MT)

| Time | Event |
|---|---|
| 21 Sep 16:32 | PR merged changing HPA values for `tide-connector-workers`; deployed by CI at 16:50 |
| 22 Sep 01:00 | Nightly scheduling window opens; `tide-scheduler` enqueues about 52,000 connector jobs |
| 01:25 | `tide_jobs_queue_depth` passes 20,000; replicas remain at 8 |
| 01:40 | BW-E5002 rate crosses 10 times baseline; alert fires to the Tide on-call |
| 01:52 | On-call acknowledges, suspects a slow upstream source, and waits |
| 02:30 | Tide pipeline lag alert passes 30 minutes; SEV2 declared |
| 03:15 | Upstream sources confirmed healthy; focus moves to worker capacity |
| 03:48 | Operations Lead finds HPA target set to CPU |
| 04:05 | Manual scale to 120 replicas |
| 04:20 | Queue starts draining; BW-E5002 rate falling |
| 05:10 | HPA config reverted to `tide_jobs_queue_depth` |
| 11:40 | Last delayed pipeline completes; incident resolved |

## Root cause

A refactor intended for `beacon-notifier` changed the default metric in a shared autoscaling template. `tide-connector-workers` inherited it because it did not override the metric explicitly, and review only saw the template diff.

## What went well

- Retries prevented data loss.
- Once found, the fix (manual scale-out) worked within 15 minutes.

## What went badly

- 50 minutes passed between the first BW-E5002 alert and the SEV2 declaration.
- No alert on "queue depth rising while replicas flat".
- Status-page update was posted 70 minutes after declaration.

## Action items

| # | Action | Owner | Due |
|---|---|---|---|
| 1 | Pin the HPA metric to `tide_jobs_queue_depth` in the `tide-connector-workers` chart and add a CI check that rejects CPU-based scaling for it | Tide team lead | 6 Oct 2026 |
| 2 | Add an alert when queue depth exceeds 10,000 and replicas are at minimum for 10 minutes | SRE | 13 Oct 2026 |
| 3 | Update the runbook: a BW-E5002 spike with healthy upstreams means check worker capacity first | SRE | 13 Oct 2026 |
| 4 | Require service-owner approval for changes to shared autoscaling templates | Platform Engineering | 20 Oct 2026 |
| 5 | Status-page update within 15 minutes for customer-visible SEV2s; add to Communications Lead checklist | Support Operations | 6 Oct 2026 |
