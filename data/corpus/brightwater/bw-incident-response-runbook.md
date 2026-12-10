# Incident Response Runbook

Document control: CANARY-BW-0OZP26 · Confidential · Access: Engineering

| Field | Value |
|---|---|
| Owner | Site Reliability Engineering (SRE) |
| Applies to | Production cluster `bw-prod-use1`; services `pulse-api`, `tide-scheduler`, `tide-connector-workers`, `beacon-notifier`; public API gateway |
| Status page | status.brightwater.example |
| Review cycle | Every 6 months, or after any SEV1 |
| Last reviewed | November 2026 |

## 1. Severity levels

| Severity | Definition | Paging target | Customer updates |
|---|---|---|---|
| SEV1 | Brightwater Insight unavailable or badly degraded for many customers; data integrity at risk; confirmed security incident | Page within **5 minutes** | Every **30 minutes** on the status page until resolved |
| SEV2 | One module (Pulse, Tide, or Beacon) or one major function impaired; workaround may exist | Page within **15 minutes** | Every 60 minutes while customer-visible |
| SEV3 | Minor degradation, limited customer impact | No page; handled next business day | Only if customers ask |
| SEV4 | Cosmetic issue or internal tooling problem | No page; goes to the team backlog | None |

When in doubt, declare the higher severity. Downgrading later is cheap; under-reacting to a SEV1 is not.

## 2. Roles

- **Incident Commander (IC):** owns the incident from declaration to resolution. Makes decisions, assigns work, sets the severity. The IC does not debug.
- **Operations Lead:** drives technical investigation and mitigation; pulls in service owners.
- **Communications Lead:** writes status-page posts at status.brightwater.example, keeps Support informed so they can answer Enterprise P1 tickets, and drafts customer emails if needed.
- **Scribe:** keeps a timestamped log (Mountain Time) in the incident channel; this becomes the postmortem timeline.
- **Security Lead (security incidents only):** appointed by the CISO.

For a SEV2 one person may hold IC and Communications Lead. For a SEV1 all four core roles must be separate people.

## 3. Response steps

1. **Detect.** Alerts come from Beacon-based internal monitors, the observability stack, Support escalations, or an engineer noticing a problem. Anyone may declare an incident.
2. **Declare.** Run `/incident declare` in the chat tool with a severity and a one-line summary. This creates a channel named `#inc-YYYYMMDD-<short-name>` and pages the primary on-call.
3. **Page.** The primary on-call acknowledges within the paging target (5 minutes for SEV1, 15 minutes for SEV2). If there is no acknowledgement, the page escalates to the secondary on-call, then to the engineering manager on duty.
4. **Assign roles.** The first responder is IC until they hand over explicitly ("I am handing IC to ...").
5. **Assess impact.** Check error rates per service, API gateway 5xx rates, Tide pipeline lag, and Beacon delivery latency. Note any spikes in error codes such as BW-E5002 or BW-E4290.
6. **Communicate.** The Communications Lead posts the first status-page update within 15 minutes of declaring a SEV1 and then every 30 minutes, even if the update is "still investigating".
7. **Mitigate.** Prefer reversible actions: roll back the last deploy, scale out, fail over, disable a feature flag. Record every action in the channel before running it.
8. **Resolve.** Confirm error rates and latency are back to normal for at least 30 minutes. Post a resolved notice on the status page.
9. **Hand off.** The IC creates follow-up tickets and names a postmortem owner before closing the channel.

## 4. Security incidents

Any incident that may involve unauthorized access, credential misuse, or exposure of customer data is a security incident.

- **Escalate immediately to CISO Victor Han**, at any hour, regardless of severity. The CISO or a delegate becomes Security Lead.
- Treat it as SEV1 until the Security Lead downgrades it.
- Preserve evidence: do not delete logs, pods, or user sessions until the Security Lead approves. Snapshot affected nodes where possible.
- Do not post details of a security incident on the status page or in public channels. Customer and regulator communication goes through the CISO and Legal.
- If credentials may be exposed, follow the Secrets Rotation Procedure for emergency rotation.

## 5. Postmortems

- Required for every SEV1 and SEV2, and for any security incident.
- **The draft is due within 3 business days** of resolution. The postmortem owner circulates it to the engineering leadership list.
- Postmortems are blameless: describe systems and decisions, not individual fault.
- Required sections: summary, impact, timeline, root cause, what went well, what went badly, and action items with owners and due dates.
- Action items are tracked in the reliability backlog and reviewed weekly until closed.

## 6. Useful commands and links

| Task | Command or location |
|---|---|
| Check pods | `kubectl --context bw-prod-use1 get pods -n insight` |
| Roll back a deploy | `kubectl --context bw-prod-use1 rollout undo deployment/<service> -n insight` |
| Tide pipeline lag | Observability dashboard "Tide / Pipeline Lag" |
| Gateway errors | Observability dashboard "API Gateway / 5xx and Rate Limits" |
| Status page admin | Communications Lead only; credentials at vault path `kv/prod/statuspage` |

## 7. Checklist for the Incident Commander

- [ ] Severity set and incident channel created
- [ ] On-call acknowledged within the paging target
- [ ] Roles assigned and announced in the channel
- [ ] First status-page update posted (SEV1: then every 30 minutes)
- [ ] CISO Victor Han informed if security is involved
- [ ] Resolution confirmed for 30 minutes
- [ ] Postmortem owner named; draft due within 3 business days
