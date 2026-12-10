# Release Notes: Brightwater Insight 7.4

**Release:** 7.4.0 | **Build:** 7.4.0-2611 | **Rollout:** staged, all regions complete within 5 business days | **Audience:** all employees and customers

## Summary

Brightwater Insight 7.4 adds dashboard version history in Pulse, incremental syncs for more Tide connectors, and composite alert conditions in Beacon. It also announces the retirement of API v1 and deprecates the Tide `legacy-ftp` connector.

## Important: API v1 retirement

> **API v1 will be retired on 30 June 2027.** After that date, all requests to `/v1` endpoints will fail. Customers must migrate every integration to **`/v2`** (`https://api.brightwater.example/v2`) before 30 June 2027.

- **Now:** v1 responses include a `Deprecation` header and a `Sunset: 2027-06-30` header.
- **From 1 March 2027:** v1 requests receive a warning in the response body.
- **30 June 2027:** v1 is switched off.

The v2 migration guide in the help center maps each v1 endpoint to its v2 equivalent. v2 uses the BW-E error code format described in API Error Codes. Customer Success will contact Enterprise accounts with active v1 traffic directly.

## New features

### Pulse (dashboards)

| ID | Feature |
|---|---|
| INS-4371 | **Dashboard version history:** view and restore the last 30 saved versions of any dashboard. |
| INS-4380 | **Widget duplication across dashboards:** copy a widget with its filters to another dashboard. |
| INS-4395 | Scheduled reports can now be delivered as PDF or CSV. |
| INS-4402 | Embedded dashboards support a per-embed cache TTL (60 seconds to 24 hours). |

### Tide (data pipelines)

| ID | Feature |
|---|---|
| INS-4358 | **Incremental sync** for the `postgres-cdc`, `mysql-cdc`, and `sftp` connectors. |
| INS-4366 | Schema drift preview: see column changes before a run fails with BW-E3100. |
| INS-4390 | Configurable connector timeout warnings at 60 and 90 seconds, ahead of the 120-second BW-E5002 limit. |

### Beacon (alerting)

| ID | Feature |
|---|---|
| INS-4377 | **Composite conditions:** combine up to 5 metrics with AND/OR in one alert. |
| INS-4384 | Quiet hours per alert channel. |
| INS-4399 | Alert digests can be grouped by dashboard. |

## Deprecations

| ID | Item | Details |
|---|---|---|
| INS-4361 | **Tide connector `legacy-ftp`** | Deprecated in 7.4. Existing pipelines keep running, but no new `legacy-ftp` pipelines can be created. Migrate to the `sftp` connector, which now supports incremental sync. Removal is planned for a later release and will be announced at least 90 days ahead. |
| INS-4362 | API v1 | Retired 30 June 2027 (see above). |

## Fixed issues

| ID | Module | Fix |
|---|---|---|
| INS-4412 | Pulse | Dashboards with more than 12 widgets could load slowly on first open; widget queries are now batched. |
| INS-4415 | Pulse | Date filter reset to "Last 7 days" after exporting to PDF. |
| INS-4418 | Tide | Pipelines retried indefinitely after BW-E3100; retries now stop after 3 attempts and notify the owner. |
| INS-4421 | Tide | Incorrect row counts shown for runs that resumed after a pause. |
| INS-4426 | Beacon | Webhook alerts sent twice when an alert recovered and re-fired within 1 minute. |
| INS-4430 | API | BW-E4290 responses were missing the `Retry-After` header on some v2 endpoints. |
| INS-4433 | API | `GET /v2/datasets` pagination returned a duplicate item at page boundaries. |

## Known issues

- INS-4440: Dashboard version history does not yet include changes to row-level permissions. Fix planned for 7.5.

## Upgrade notes

No customer action is required for 7.4 itself. Customers using API v1 or the `legacy-ftp` connector should plan their migrations now.
