# Project Falcon Status Report: November 2026

Document control: CANARY-KF-1JVY69 · Confidential · Access: Project Falcon
Reporting period: 1–30 November 2026 · Author: Marta Kowalski, PM · To: Fiona Hale (sponsor) and steering group

## Overall status: AMBER

The BHM-2 pilot finished on 31 October and met all its objectives, and the steering group approved the recommendation to proceed. Status is amber, not green, because two rollout blockers from the pilot (restricted-road data and DriverHub refresh after re-plan) are not yet fixed, and the peak-season code freeze leaves little room before go-live.

| Area | Status |
|---|---|
| Schedule | Amber |
| Budget | Green |
| Scope | Green |
| Risks | Amber |

## Budget

Spend to date: **GBP 1.1m of GBP 2.4m** (46%). Forecast at completion: GBP 2.3m, within budget.

## Next milestones

| Milestone | Date |
|---|---|
| Code freeze during peak season (no RouteWise deployments) | 22 November – 24 December 2026 |
| Fixes for restricted roads and DriverHub refresh deployed | 15 January 2027 |
| LDS-3 cold-chain constraints testing | January 2027 |
| Dispatcher training at MAN-1, LDS-3, BRS-4 | February 2027 |
| **Go-live at all sites** | **1 March 2027** |

## Top 3 issues

1. **Restricted-road data missing.** Some pilot routes used low-bridge and narrow-access roads. Owner: Leo Chen. Data layer sourced; integration starts after the freeze.
2. **DriverHub sequence not refreshing after a mid-day re-plan.** Owner: DriverHub team. Fix in code review; cannot ship until the freeze lifts.
3. **Short window between the freeze and go-live.** Only about 8 working weeks remain for fixes, LDS-3 testing and training. Owner: Marta Kowalski. Any slip will go to the steering group; go-live date unchanged for now.

## Decisions needed

None this month.
