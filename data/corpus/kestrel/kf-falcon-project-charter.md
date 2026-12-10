# Project Falcon Charter

Document control: CANARY-KF-3D32AQ · Confidential · Access: Project Falcon
Version 1.1 · Approved by the Executive Committee, June 2026

## 1. What Project Falcon is

Project Falcon is the rollout of **RouteWise v2**, the next generation of the route optimiser inside Dispatch, to every Kestrel Freight site. RouteWise v2 replaces the current solver with one that plans multi-drop routes jointly across vehicles, uses live traffic history, and respects cold-chain and driver-hours constraints natively rather than as post-checks.

Externally and in tenant-wide communication, the only approved wording is: "a RouteWise v2 pilot is running in Birmingham". Pilot figures, budget and dates in this charter must not be shared outside the project group.

## 2. Roles

| Role | Name |
|---|---|
| Executive sponsor | Fiona Hale, COO |
| Project manager | Marta Kowalski |
| Engineering lead | Leo Chen (reporting to Martin Cole, Head of Engineering) |
| Finance partner | Nominated by Oliver Grant, CFO |
| Site champions | One senior dispatcher per site (MAN-1, LDS-3, BHM-2, BRS-4) |

## 3. Budget

The approved budget is **GBP 2.4m**, covering software development, optimiser compute, Kestrel Track integration work, dispatcher training, and a 10% contingency. The budget appears in the FY2027 budget as the line item "RouteWise v2". Any forecast overspend above 5% goes back to the sponsor.

## 4. Objectives

Project Falcon exists to make every planned mile count. Success means, measured against each site's own baseline:

- **Fewer miles:** reduce planned road miles per delivered pallet by at least 8%.
- **Fuel saving:** reduce diesel consumption by at least 5%.
- **Better on-time delivery:** raise on-time delivery to at least 95%, protecting the Kestrel Express 17:00 commitment.
- **Fewer timeouts:** cut KF-219 route optimiser timeouts substantially, so dispatchers stop splitting routes by hand.

## 5. Scope

**In scope**
- RouteWise v2 solver and its deployment on the existing dispatch-api, job queue and optimiser worker architecture.
- Integration with Kestrel Track for published routes.
- Dispatcher training and updated planning procedures at all four sites.
- Cold-chain constraint handling for LDS-3.

**Out of scope**
- Replacing the Dispatch user interface.
- Changes to DriverHub beyond displaying the new stop sequence.
- Telematics hardware in vehicles.

## 6. Milestones

| Milestone | Date |
|---|---|
| Charter approved | June 2026 |
| Pilot at BHM-2 (Birmingham) | August–October 2026 |
| Pilot results and go/no-go decision | November 2026 |
| Peak-season code freeze | 22 November – 24 December 2026 |
| LDS-3 cold-chain testing | January 2027 |
| **Go-live at all sites** | **1 March 2027** |

## 7. Governance

- **Steering group:** monthly, chaired by Fiona Hale; members are the project manager, engineering lead, finance partner and Head of Engineering.
- **Project board:** fortnightly, run by Marta Kowalski, reviewing the risk register, spend and milestones.
- **Status reporting:** a monthly RAG status report to the steering group.
- **Change control:** changes to scope, budget, or the go-live date need steering-group approval and are recorded in the decision log.
- **Go-live criteria:** pilot objectives met at BHM-2, no open SEV1/SEV2 defects, and sign-off from each site champion.
