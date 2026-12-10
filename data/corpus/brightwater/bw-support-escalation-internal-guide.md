# Support Escalation Internal Guide

Document control: CANARY-BW-92Y2BS · Internal only · Access: Engineering

**Applies to:** Brightwater Insight (Pulse, Tide, Beacon) on Starter, Growth, and Enterprise plans
**Owner:** Customer Support Operations · **Based on:** Customer Support SLA v4.2, effective 1 January 2027

## 1. Purpose

Internal copy of the Customer Support SLA with escalation steps for support and on-call engineers. Response targets measure the time from ticket creation to the first response from a support engineer, not time to resolution. Do not share this guide with customers.

## 2. Priority definitions

| Priority | Definition | Examples |
|---|---|---|
| P1 - Critical | Production use is down or severely degraded for many users, with no workaround. | Pulse dashboards fail to load for the whole organization; all Tide pipelines failing; `/v2` API returning 5xx errors |
| P2 - High | A major function is impaired, or the workaround is not sustainable. | One Tide connector failing with BW-E5002; repeated BW-E3100 on a business-critical pipeline |
| P3 - Normal | Partial loss of non-critical functionality; most users unaffected. | One widget renders incorrectly; intermittent BW-E2004 after a dataset rename |
| P4 - Low | Questions, how-to requests, documentation issues, feature requests. | Scheduling a Pulse export; a new Beacon channel type |

The customer proposes a priority when opening a ticket. Support may adjust it to match these definitions and will explain why in the ticket.

## 3. First-response targets

| Priority | Enterprise | Growth | Starter |
|---|---|---|---|
| P1 | 1 hour, 24/7 | 4 business hours | 1 business day |
| P2 | 4 hours | 1 business day | 2 business days |
| P3 | 1 business day | 2 business days | 3 business days |
| P4 | 2 business days | 3 business days | 5 business days |

Business hours are 07:00-19:00 Mountain Time, Monday to Friday, excluding company holidays. Enterprise P1 and P2 targets run around the clock. During a P1, Support posts updates at least hourly until the issue is mitigated.

## 4. Uptime commitment and service credits

- **Uptime commitment:** 99.9% monthly availability for Enterprise, measured on the web application and the `/v2` API.
- **Exclusions:** scheduled maintenance announced 72 hours ahead, customer-side network or connector issues, and calls rejected with BW-E4290 (rate limit exceeded).
- **Service credit:** 10% of the monthly fee for each 0.1% below the 99.9% commitment. Example: 99.7% availability earns a credit of 20% of that month's fee.
- **Approval (internal):** any single credit above $10,000 needs CFO approval before it is applied.

## 5. How customers open tickets

1. **Support portal** (preferred): support.brightwater.example. The only channel where customers can set the priority.
2. **In-app:** *Help > Contact Support*; the workspace ID is attached automatically.
3. **Email:** support@brightwater.example. Email tickets start as P3 until reviewed.
4. **Enterprise P1:** customers select *P1 - Critical* in the portal to alert the 24/7 rotation.

## 6. Internal escalation

1. **Every Enterprise P1 pages the on-call engineer** through the paging tool, even if Support believes it is a customer-side issue. Post the ticket link in **#sev-p1**.
2. P2 tickets go to **#support-escalations**; tag the owning team (`@pulse-oncall`, `@tide-oncall`, `@beacon-oncall`).
3. If the on-call engineer suspects a platform-wide outage, they declare an incident under the Incident Response Runbook.

## 7. Tagging SLA breaches

- Add the tag `sla-breach-response` when a first-response target is missed, and `sla-breach-uptime` for availability below 99.9%.
- Record the breach minutes and the customer plan in the ticket's *SLA* field.
- The weekly support review lists all tagged tickets.
