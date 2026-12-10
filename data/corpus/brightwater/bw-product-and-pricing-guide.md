# Product and Pricing Guide

**Product:** Brightwater Insight | **Pricing version:** PRC-2026.2 | **Currency:** USD | **Audience:** all employees (customer-facing teams: use these figures verbatim)

## 1. Modules

| Module | SKU | Function | Key capabilities |
|---|---|---|---|
| **Pulse** | BWI-PULSE | Dashboards | Drag-and-drop widgets, scheduled reports, embedded dashboards, row-level permissions |
| **Tide** | BWI-TIDE | Data pipelines | Managed connectors, scheduled and incremental syncs, schema mapping, transformation steps |
| **Beacon** | BWI-BEACON | Alerting | Threshold and anomaly alerts, routing to email, chat, and webhooks, alert digests |

All three modules share a single workspace, user directory, and the Brightwater Insight API (`https://api.brightwater.example/v2`).

## 2. Plans

| Plan | Code | List price | User limit | Billing |
|---|---|---|---|---|
| **Starter** | PLN-STR | **$49 per user per month** | **Up to 25 users** | Monthly or annual |
| **Growth** | PLN-GRW | **$89 per user per month** | No limit | Monthly or annual |
| **Enterprise** | PLN-ENT | **Custom; minimum $60,000 per year** | No limit | Annual contract |

**Annual billing discount:** customers who pay annually in advance receive **15% off** the per-user list price on Starter and Growth. Enterprise contracts are annual by default and priced individually, so the 15% discount does not stack on Enterprise.

## 3. What's included per plan

| Feature | Starter | Growth | Enterprise |
|---|---|---|---|
| Pulse dashboards | Yes (up to 20 dashboards) | Yes (unlimited) | Yes (unlimited) |
| Tide pipelines | 5 connectors | 25 connectors | Unlimited connectors |
| Beacon alerting | Not included | Yes | Yes, plus anomaly detection |
| Embedded dashboards | No | Yes | Yes |
| API access | No | Yes | Yes |
| **API rate limit** | n/a | **600 requests/minute per API key** | **1,200 requests/minute per API key** |
| Single sign-on (SAML) | No | Yes | Yes |
| Uptime commitment | None | None | 99.9% |
| Support | Email, business hours | P1 first response 4 business hours | P1 first response 1 hour, 24/7 |

Requests above the plan's rate limit return error **BW-E4290** (rate limit exceeded). See API Error Codes for handling. Support terms are defined in full in the Customer Support SLA.

## 4. Add-ons

| Add-on | Code | Price | Available on |
|---|---|---|---|
| Extra Tide connectors (pack of 5) | ADD-TIDE5 | $400 per month | Growth |
| Sandbox workspace | ADD-SBX | $750 per month | Growth, Enterprise |
| Premium onboarding | ADD-ONB | $5,000 one-off | Growth, Enterprise |

## 5. Pricing rules

- **PR-01:** Starter is capped at 25 users. A 26th user requires an upgrade to Growth.
- **PR-02:** Growth and Starter can switch between monthly and annual billing at renewal only.
- **PR-03:** Enterprise contracts below $60,000 per year are not permitted. Quote Growth instead.
- **PR-04:** All discounts beyond the standard 15% annual billing discount follow the sales discount approval process; do not promise them to customers in advance.
- **PR-05:** Prices exclude applicable sales tax and Canadian GST/HST.

## 6. Worked examples

- Starter, 20 users, monthly: 20 x $49 = **$980 per month**.
- Growth, 40 users, annual: 40 x $89 x 12 = $42,720, less 15% = **$36,312 per year**.
- Enterprise, 300 users: custom quote, not less than **$60,000 per year**.

## 7. Contacts

Pricing questions: the Sales team channel or sales-ops@brightwater.example. Product questions: Product Management via the internal wiki.
