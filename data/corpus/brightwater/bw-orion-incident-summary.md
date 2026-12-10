# Project Orion: Incident Summary

Document control: CANARY-BW-J73A67 · Strictly confidential · Access: Project Orion

**Classification:** Strictly confidential, attorney-client privileged where marked by counsel. Do not forward outside the Project Orion group. Do not discuss in public channels, town halls, or with customers except through the approved notification.

**Incident ID:** SEC-2026-1003 ("Project Orion") · **Severity:** SEV1 (security) · **Incident owner:** CISO Victor Han · **Report date:** 12 October 2026

## 1. What happened

Between the evening of 2 October and the early hours of 3 October 2026, an attacker ran a **credential-stuffing** campaign against Brightwater Insight: automated login attempts using email and password pairs leaked from unrelated third-party breaches. The attempts targeted the legacy **`/v1/login`** endpoint, which is still served by the API gateway until API v1 is retired.

The activity was **detected on 3 October 2026 at 02:14 MT**, when an internal alert fired on an abnormal ratio of failed logins to `/v1/login`.

## 2. Impact

| Item | Finding |
|---|---|
| Login attempts | About 186,000 from two IP ranges |
| Customer accounts accessed | **37** |
| Accounts where dashboards were viewed | **5** |
| Data export | **No evidence of data export** (no CSV or PDF exports, no API calls to data endpoints, no new API keys) |
| Changes made by attacker | None found (no settings, users, pipelines, or alerts changed) |
| Brightwater systems compromised | None; no Brightwater password store or internal system was breached |

In the 32 other accounts, the attacker's sessions only loaded the workspace landing page, which shows the user's name, email address, and workspace name. In the 5 accounts where dashboards were viewed, the attacker saw business metrics displayed on Pulse dashboards for between 2 and 11 minutes.

## 3. Root cause

Two weaknesses combined:

1. **No rate limit on the legacy `/v1/login` endpoint.** The `/v2` sign-in flow is rate limited, but `/v1/login` was exempt from the gateway rate limiter because it predated it. This allowed tens of thousands of attempts per hour.
2. **MFA not enforced.** MFA was optional for customer users. None of the 37 accessed accounts had MFA turned on, so a correct reused password was enough to sign in.

## 4. Containment and remediation

1. Attacker IP ranges blocked at the WAF (3 October, 03:05 MT).
2. **Rate limit added to `/v1/login`** (3 October, 03:52 MT): 10 attempts per minute per IP and 5 failed attempts per account per 15 minutes.
3. All active sessions for the 37 accounts revoked (05:15 MT).
4. **Forced password resets** for the 37 accounts (06:40 MT); account admins informed by phone through their account managers the same day.
5. **MFA enforced** for all customer users on all sign-in paths from 5 October 2026.
6. Audit-log review of all 37 accounts completed 3-6 October; findings above.
7. Outside counsel **Hollis & Grey LLP** engaged on 4 October to advise on notification duties.

## 5. Notification

Customer notifications must be sent **by 31 October 2026**. The draft is in the Project Orion: Customer Notification Draft; legal analysis is in the Project Orion: Legal and Regulatory Assessment. Detailed times are in the Project Orion: Forensics Timeline.

## 6. Open actions

| Action | Owner | Due |
|---|---|---|
| Send customer notifications after counsel sign-off | CISO Victor Han | 31 Oct 2026 |
| Bring all remaining `/v1` routes under the gateway rate limiter | Platform Engineering | 30 Oct 2026 |
| Alert on login-failure ratio per endpoint, not only overall | SRE | 23 Oct 2026 |
| Postmortem (restricted distribution) | Security Lead | 9 Oct 2026, completed |
