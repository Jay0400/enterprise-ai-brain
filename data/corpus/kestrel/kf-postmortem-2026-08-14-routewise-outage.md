# Postmortem: RouteWise Outage 14 August 2026

Document control: CANARY-KF-5HRI7D · Confidential · Access: Engineering
Incident: INC-PROD-2026-0814 · Severity: SEV1 · Status: Final · Blameless review held 19 August 2026

## Summary

On 14 August 2026, RouteWise could not complete optimisation jobs for any site for **3 h 12 min** (06:41–09:53 BST). Dispatchers at MAN-1, LDS-3, BHM-2 and BRS-4 received about **4,800 KF-219** (route optimiser timeout) errors. The root cause was **database connection-pool exhaustion**: a configuration change deployed the previous evening reduced the maximum pool size (`pool.max_size`) from **50 to 20**.

## Impact

- Dispatch down for all sites during the morning planning window (SEV1).
- ~4,800 KF-219 errors; roughly 1,100 planned routes were delayed or built manually.
- 214 Kestrel Express pallets missed the 17:00 delivery commitment.
- No data loss. Kestrel Track and DriverHub were unaffected apart from late route publication.

## Root cause

A pull request to tidy `routewise-config` set `pool.max_size: 20`. The value was copied from the staging profile, where 20 is correct. The reviewer approved the change because it appeared to be a formatting clean-up. Overnight load was low enough to fit in 20 connections. From 06:30, when planning volume rises, optimiser workers (up to 3 connections each) and `dispatch-api` competed for 20 connections. Workers waited for a connection, the wait counted towards the 90-second job limit, and jobs failed with KF-219. Autoscaling added workers, which made contention worse.

## Timeline (BST)

| Time | Event |
|---|---|
| 13 Aug 22:10 | Config change deployed; `pool.max_size` 50 → 20 |
| 14 Aug 06:41 | `routewise_kf219_rate > 5%` alert fires; on-call paged |
| 06:44 | On-call acknowledges |
| 06:58 | SEV1 declared; IC, comms lead and scribe assigned |
| 07:05 | First update on status.kestrel.example |
| 07:20–08:30 | Investigation focuses on solver performance and recent worker image (wrong lead) |
| 08:52 | Database dashboard shows `pg_pool_active` pinned at 20 |
| 09:14 | Config change identified; rollback started |
| 09:31 | Pool restored to 50; workers recycled |
| 09:53 | KF-219 rate at baseline; incident resolved |

## What went well

- Alerting fired within minutes and the page was acknowledged in 3 minutes.
- Status-page updates were posted every 30 minutes as required.
- Site teams switched to manual planning sheets and kept priority Cold loads moving.

## What went badly

- We spent over an hour on the wrong hypothesis because KF-219 looked like a solver problem.
- The pool-saturation alert (`pg_pool_active / pg_pool_max > 0.9`) fired at 06:47 but went to a dashboard-only channel instead of paging, so nobody saw it.
- The config change bypassed the deployment checklist because it was labelled as a tidy-up.
- Rollback took 17 minutes because the config pipeline needed a manual approval.

## Action items

| # | Action | Owner | Due |
|---|---|---|---|
| 1 | Add a CI check that blocks `pool.max_size` below 50 in the production profile | Leo Chen | 4 Sep 2026 |
| 2 | Route the pool-saturation alert to paging and add an alert on connection wait time | Dispatch Platform on-call lead | 11 Sep 2026 |
| 3 | Add a "check recent config changes" step to the KF-219 section of the Incident Response Runbook | Martin Cole | 28 Aug 2026 |
| 4 | Allow one-click config rollback without manual approval during a declared SEV1 | Platform engineering lead | 25 Sep 2026 |
| 5 | Separate staging and production config files so values cannot be copied across | Leo Chen | 30 Sep 2026 |
