# Incident Response Runbook

Document control: CANARY-KF-R5SCA9 · Confidential · Access: Engineering
Owner: Martin Cole, Head of Engineering · Version 3.2 · Last reviewed: October 2026

This runbook covers production incidents affecting Dispatch (including the RouteWise optimiser), Kestrel Track, DriverHub, KestrelConnect and the supporting infrastructure. Security incidents follow the same structure, but Rachel Dunn, Head of IT Security, or her deputy must be added as incident commander or co-commander.

## 1. Severity levels

| Severity | Definition | Page on-call | Stakeholder updates | Example |
|---|---|---|---|---|
| SEV1 | Dispatch down for all sites | Within 5 minutes | Every 30 minutes | RouteWise returns KF-219 for every job at MAN-1, LDS-3, BHM-2 and BRS-4 |
| SEV2 | One site or one major function down | Within 15 minutes | Every 60 minutes | BRS-4 cannot publish routes; Kestrel Track sync failing (KF-305) network-wide |
| SEV3 | Degraded, workaround exists | Next business day | On resolution | Slow reports in Kestrel Track; single dispatcher login fault |
| SEV4 | Cosmetic or minor | Backlog | None | UI label wrong in DriverHub |

If you are unsure, declare the higher severity. Downgrading later costs nothing; a late page costs deliveries.

## 2. Roles

- **Incident commander (IC):** owns the incident end to end. Sets severity, assigns roles, decides on rollback, and declares resolution. The IC does not debug.
- **Comms lead:** posts updates to status.kestrel.example and to the #inc-<yyyymmdd>-<slug> channel, briefs Operations (duty manager for each affected site) and Customer Service. Owns the update cadence: every 30 minutes for SEV1.
- **Scribe:** keeps the timeline in the incident document with UTC timestamps: what was seen, what was done, and who decided. The timeline feeds the postmortem.
- **Subject-matter responders:** engineers pulled in by the IC (dispatch-api, optimiser workers, Postgres, network).

For SEV1, all three named roles must be filled by different people. For SEV2, the IC may also act as scribe.

## 3. Paging and on-call

- Primary on-call rotation: `eng-dispatch-primary` (weekly, handover Monday 09:00).
- Secondary rotation: `eng-platform-secondary`.
- Alerts from the RouteWise monitoring dashboards page the primary automatically when any of these fire:
  - `routewise_kf219_rate > 5%` over 5 minutes
  - `dispatch_api_5xx_rate > 2%` over 5 minutes
  - `pg_pool_active / pg_pool_max > 0.9` for 3 minutes
  - `track_sync_lag_seconds > 600`
- If the primary has not acknowledged within 5 minutes (SEV1) or 15 minutes (SEV2), the page escalates to the secondary and then to the Head of Engineering.
- Out-of-hours callers can also reach on-call through Kestrel Desk on ext. 4357.

## 4. Response steps

1. **Acknowledge** the page and open the incident in Kestrel Desk with category `INC-PROD`. Record the ticket ID.
2. **Assess impact:** which sites, which systems, which error codes (for example KF-219, KF-305), and how many jobs or shipments are affected.
3. **Declare severity** using section 1, and name the IC.
4. **Open the channel** `#inc-<yyyymmdd>-<slug>` and start the incident document from the template.
5. **Assign roles:** comms lead and scribe.
6. **Post the first update** to status.kestrel.example within 15 minutes of declaring a SEV1 or SEV2. State impact, not cause.
7. **Stabilise first, diagnose second.** Preferred order:
   1. Roll back the most recent deployment or configuration change.
   2. Fail over or scale out (add optimiser workers, recycle dispatch-api pods).
   3. Apply an operational workaround (dispatchers split routes, use the manual planning sheet).
8. **Keep updates on cadence**, even if there is nothing new to say.
9. **Confirm recovery:** error rates back to baseline for 30 minutes, queue `dispatch-jobs` drained, sites confirm they can publish routes.
10. **Resolve** the incident, post the final status-page update, and schedule the postmortem.

## 5. Communication templates

**Initial (status page):**
"We are investigating an issue affecting route planning in Dispatch at [sites]. Drivers already on the road are not affected. Next update by [time]."

**Update:**
"The issue affecting [system] is ongoing. We have identified [summary] and are [action]. Next update by [time]."

**Resolved:**
"Route planning is working normally at all sites as of [time]. A review will follow."

Never put customer names, driver names or credentials in status-page posts or incident channels.

## 6. Access during an incident

Responders use their own named accounts. If named access is unavailable, the break-glass account `kf-breakglass-01` may be used with two approvers, as described in the Credential Rotation Procedure. Any credential exposed during an incident is rotated afterwards.

## 7. After the incident

- **Postmortem within 5 working days** for every SEV1 and SEV2. SEV3 postmortems are optional at the IC's discretion.
- Postmortems are blameless and use the standard template: summary, impact, timeline, root cause, what went well, what went badly, action items with owners and due dates.
- Action items are tracked in Kestrel Desk with the label `PM-ACTION` and reviewed at the fortnightly engineering operations review.
- The comms lead sends a short summary to the COO's office for any SEV1.

## 8. Quick reference

| Item | Value |
|---|---|
| Status page | status.kestrel.example |
| Incident ticket category | INC-PROD |
| Channel pattern | #inc-<yyyymmdd>-<slug> |
| SEV1 page / updates | 5 min / 30 min |
| SEV2 page | 15 min |
| Postmortem deadline | 5 working days (SEV1, SEV2) |
| Service Desk | desk.kestrel.example, ext. 4357 |
