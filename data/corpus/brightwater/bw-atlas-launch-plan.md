# Project Atlas Launch Plan

Document control: CANARY-BW-163EP1 · Confidential · Access: Project Atlas

**Project manager:** Ines Carvalho · **Last updated:** 2 December 2026 · **Status:** On track

## What we are launching

Project Atlas is the internal name for **Brightwater Forecast**, an AI forecasting add-on for Brightwater Insight. Forecast lets customers project metrics they already track in Pulse (revenue, orders, ticket volumes, pipeline throughput) weeks or months ahead, with confidence ranges, and feed those projections into Beacon alerts.

- **Launch date:** 10 February 2027 (general availability)
- **Price:** $29 per user per month, as an add-on to Growth and Enterprise plans
- **Beta:** 42 customers, running since August 2026

Until launch, external messaging is limited to "a forecasting product is coming next year". The product name, date, and price must not appear in any customer-facing material, town hall, or public channel before the announcement.

## Workstreams

### 1. Product and engineering
- Finalize the forecast model for launch (current candidate `fc-2.3`); results are in the Project Atlas Forecast Model Evaluation.
- Ship the two most requested beta features: seasonality controls and export of forecasts to Pulse dashboards.
- Load test forecast jobs at 3 times beta volume on `bw-prod-use1`.
- Feature flag `forecast_ga` to switch on per plan at launch.

### 2. Marketing
- Launch page, blog post, and webinar on launch day.
- Two beta customer case studies, subject to customer approval.
- Embargoed briefing pack for analysts one week before launch.

### 3. Sales enablement
- Training for all account executives in the week of 18 January 2027.
- Pricing sheet and Enterprise bundle guidance (see the Project Atlas Pricing Decision).
- Talk track against competitor forecasting features.
- CRM product line `FORECAST-ADDON` created before training.

### 4. Support
- Knowledge-base articles: setting up a forecast, reading confidence ranges, common errors.
- Two support engineers per region trained as Forecast specialists.
- New ticket category "Forecast" so launch issues can be tracked separately.
- Forecast is covered by the standard Customer Support SLA from day one.

## Timeline

| Date | Milestone |
|---|---|
| 15 Dec 2026 | Beta feature freeze |
| 11 Jan 2027 | Release candidate deployed to staging |
| 18-22 Jan 2027 | Sales and support training |
| 27 Jan 2027 | Go/no-go meeting |
| 3 Feb 2027 | Analyst briefings (embargoed) |
| 10 Feb 2027 | Launch |
| 10 Mar 2027 | 30-day launch review |

## Go/no-go criteria

The go/no-go meeting on 27 January 2027 is chaired by the PM, with the CTO, VP Sales, CFO, and Head of Support. All criteria must be green, or have an agreed exception:

1. Model accuracy on the beta holdout set is better than the baseline, with MAPE at or below 10%.
2. No open P1 or P2 defects in Forecast.
3. Beta satisfaction score of at least 4.0 out of 5.
4. Load test passes with forecast job p95 under 60 seconds.
5. Billing for the `FORECAST-ADDON` line verified end to end in staging.
6. Sales and support training completion of at least 90%.

If the decision is no-go, the fallback launch date is 10 March 2027.

## Risks

- Forecast quality on short data histories (under 12 months) is weaker; the product will show a warning for these.
- Launch falls soon after the company recharge week, which compresses January preparation time.
- Extra forecast compute may raise cloud costs; Finance is tracking this against the FY2027 budget line for the new product launch.
