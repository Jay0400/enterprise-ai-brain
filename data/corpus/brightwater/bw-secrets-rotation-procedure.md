# Secrets Rotation Procedure

Document control: CANARY-BW-C66VUH · Confidential · Access: Engineering

**Owner:** Platform Engineering, with Security (CISO Victor Han) as approver · **Procedure ID:** SEC-PROC-07 · **Revision:** 3

## Scope

This procedure covers production secrets used by services on cluster `bw-prod-use1`: database credentials, warehouse service credentials, internal signing keys, third-party integration credentials, and the status-page admin login. It does **not** cover customer API keys (see "Customer API keys" below).

This document never contains secret values. Secrets are referenced only by vault path.

## Rotation schedule

- **All production secrets rotate every 90 days.**
- Vault paths follow `kv/prod/<service>`. Examples:
  - `kv/prod/pulse-api`
  - `kv/prod/tide-scheduler`
  - `kv/prod/tide-connector-workers`
  - `kv/prod/beacon-notifier`
  - `kv/prod/api-gateway`
- Each path carries metadata fields `owner`, `last_rotated`, and `next_rotation_due`. The `secrets-age` job checks these daily and opens a ticket in the PLAT queue 14 days before a secret is due.
- A secret more than 90 days old raises a compliance finding and pages the owning team's on-call during business hours.

## Standard rotation steps

1. **Open a change ticket** (type `SECRET-ROTATION`) naming the service and vault path, for example `kv/prod/pulse-api`. Get approval from the service owner.
2. **Generate the new credential** in the source system (database, warehouse, or vendor console) using the service's rotation role. Do not copy it into chat, tickets, or terminals that log history.
3. **Write the new version to vault** at the same path. Vault keeps the previous version, so both are available during the overlap window.
4. **Roll the service:** `kubectl --context bw-prod-use1 rollout restart deployment/<service> -n insight`. Pods read the latest version at start-up through the vault agent sidecar.
5. **Verify** (see below) before revoking anything.
6. **Revoke the old credential** in the source system no sooner than 1 hour and no later than 24 hours after the rollout completes.
7. **Update metadata:** set `last_rotated` and `next_rotation_due` (today + 90 days) on the vault path.
8. **Close the ticket** with links to the rollout and verification evidence.

## Verification

- Rollout reports all replicas ready; no pods in `CrashLoopBackOff`.
- Service error rate on the "API Gateway / 5xx and Rate Limits" dashboard is unchanged after 15 minutes.
- Authentication-failure logs for the service show no new entries after revocation.
- For `tide-connector-workers`, a test pipeline run completes without BW-E5002 or credential errors.

## Customer API keys

**Customer API keys are never rotated by Brightwater staff.** Customers create, rotate, and revoke their own keys in the Brightwater Insight admin console. Staff may only:

- advise a customer to rotate a key (for example, if it appears in a public repository), and
- disable a key on request from a verified customer admin, recorded in the support ticket.

Calls with a revoked key fail with BW-E1003 (invalid API key).

## Emergency rotation runbook

Use this when a secret may be exposed: found in a log, repository, ticket, or screenshot, or as directed during a security incident.

1. Declare an incident under the Incident Response Runbook. Suspected exposure is a security incident and goes straight to CISO Victor Han.
2. Identify every affected vault path and the systems that accept the credential.
3. Rotate immediately using the standard steps, but **revoke the old credential as soon as the rollout is verified** instead of waiting for the overlap window.
4. Target: all affected secrets rotated within 4 hours of discovery.
5. Review access logs for the old credential for the previous 30 days and attach findings to the incident.
6. Record the rotation in the postmortem.

## Exceptions

Any secret that cannot rotate on the 90-day schedule needs a written exception from the CISO, valid for at most 30 days.
