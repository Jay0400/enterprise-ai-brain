# Credential Rotation Procedure

Document control: CANARY-KF-0EKU6E · Confidential · Access: Engineering
Owner: Rachel Dunn, Head of IT Security · Procedure ID: SEC-PROC-07 · Review: annually

## 1. Scope

This procedure covers credentials used by production systems: database logins for Dispatch/RouteWise, Kestrel Track and DriverHub, and service accounts used by integrations such as `track-sync`. It does not cover personal staff passwords, which are covered by the IT Acceptable Use Policy.

## 2. Rotation schedule

| Credential type | Rotation interval | Example vault path |
|---|---|---|
| Production database credentials | Every 90 days | `kv/prod/routewise-db` |
| Service-account credentials | Every 180 days | `kv/prod/dispatch-api` |
| Suspected leak (any type) | Within 4 hours of the suspicion being raised | Path of the affected service |

All production secrets live in the vault under `kv/prod/<service>`, for example `kv/prod/dispatch-api`, `kv/prod/track-sync`, `kv/prod/driverhub-api`. Secret values are never written in tickets, chat, code, or this document. Refer to a credential only by its vault path or account name.

## 3. Planned rotation steps

1. Raise a change ticket in Kestrel Desk with category `CHG-SEC-ROTATE`, naming the vault path and owning service.
2. Confirm the change does not fall in a deployment freeze (weekdays 06:00–10:00, or the peak-season freeze).
3. Generate the new credential in the target system (database role or service-account console). Use the system's generator; never choose a value by hand.
4. Write the new value to the vault as a new version at `kv/prod/<service>`. Do not delete the previous version yet.
5. Restart or roll the consuming service so it reads the new version at start-up (for `dispatch-api`, a rolling restart of all 4 pods).
6. Verify (section 4).
7. Revoke the old credential in the target system.
8. Record the vault version number, the time, and the operator on the change ticket, then close it.

## 4. Verification

- The service `/health` endpoint returns ready on every pod.
- No authentication failures in the service logs for 15 minutes after the restart.
- For database credentials, the RouteWise – Database dashboard shows `pg_pool_active` back at normal levels and no connection errors.
- An attempt to connect with the old credential after step 7 is rejected.

If verification fails, roll back by pointing the service at the previous vault version and restarting, then reopen the ticket.

## 5. Emergency rotation

If a credential may have been exposed (pasted in chat, committed to a repository, found on a lost device), treat it as leaked:

1. Tell IT Security immediately via security@kestrel.example or ext. 4357 and open an `INC-PROD` incident.
2. Rotate the credential **within 4 hours** using the steps above, skipping the freeze check.
3. Review access logs for the period of possible exposure.
4. Record the cause in the incident postmortem.

## 6. Break-glass account

The break-glass admin account `kf-breakglass-01` is sealed in the vault. Unsealing it needs two approvers from IT Security or Engineering leadership. It is rotated after every use and at least every 90 days.
