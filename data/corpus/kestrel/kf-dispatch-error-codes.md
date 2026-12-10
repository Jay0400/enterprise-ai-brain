# Dispatch System Error Codes

**Audience:** transport planners and dispatchers at MAN-1, LDS-3, BHM-2 and BRS-4
**System:** Dispatch (planning) and RouteWise (route optimiser)
**Maintained by:** Engineering, with Operations Support

Dispatch shows an error code in the job panel when a plan cannot be built or published. Codes are grouped by range:

- **KF-1xx** - input data (addresses, orders, vehicles)
- **KF-2xx** - planning and optimisation (RouteWise, driver hours, depots)
- **KF-3xx** - integrations (Kestrel Track, DriverHub, telematics)

## Error code reference

| Code | Meaning | Likely cause | Dispatcher action |
|---|---|---|---|
| KF-101 | Address could not be geocoded | Missing or misspelt street, new-build address, wrong town | Correct the address in the order, or drop a manual pin on the map, then re-plan |
| KF-107 | Duplicate order reference | Same customer order imported twice from Kestrel Track | Cancel the duplicate order line; do not delete the original |
| KF-114 | Vehicle capacity exceeded | Pallet count or weight on the route is above the assigned vehicle's limit | Move stops to another vehicle, assign a larger vehicle, or split the route |
| KF-122 | Temperature profile mismatch | Chilled or frozen order assigned to an ambient vehicle | Reassign to a Kestrel Cold vehicle; North region cold loads plan via LDS-3 |
| KF-202 | Plan would breach driver-hours limits | Route exceeds the 9-hour daily driving limit or misses a required break | Shorten the route, add a second driver, or move stops to another shift |
| KF-208 | Delivery window cannot be met | Customer time window too narrow for the planned sequence | Re-sequence stops or agree a new window with the customer |
| KF-219 | Route optimiser timeout | The dispatch job took more than 90 seconds in RouteWise | Retry with fewer stops or split the route |
| KF-231 | Depot closed at planned arrival time | Arrival is outside the depot's opening hours | Change the departure time, re-sequence, or contact the receiving site |
| KF-244 | No vehicle available | All vehicles of the required type are already assigned | Check for unassigned spares or request a subcontractor |
| KF-305 | Kestrel Track sync failed | Plan published in Dispatch but not received in Kestrel Track | Click "Re-sync"; if it fails twice, raise a ticket |
| KF-312 | DriverHub push failed | Route not delivered to the driver's handset | Ask the driver to refresh DriverHub; print a manifest as a fallback |

## Notes on the most common codes

### KF-219 (route optimiser timeout)

RouteWise stops any dispatch job that runs longer than **90 seconds** and returns KF-219. This usually happens on very long multi-drop routes. **Retry with fewer stops or split the route** into two. Retrying the same job unchanged rarely helps. As a rule of thumb, keep routes under about 40 stops.

### KF-202 (driver hours)

KF-202 is a hard stop: Dispatch will not publish a plan that breaks driver-hours rules. Do not work around it by editing break times by hand.

### KF-305 (Kestrel Track sync)

If customers cannot see a shipment in Kestrel Track, check for KF-305 first. Proof of delivery depends on this sync.

## When to raise a Kestrel Desk ticket

Raise a ticket at desk.kestrel.example (or call ext. 4357 if urgent) when:

1. **KF-219** repeats after you have split the route or cut the stop count.
2. **KF-305** or **KF-312** persists after two re-sync attempts.
3. The same code appears across **many routes or more than one site** at once; this may be a system-wide fault, so call rather than log a ticket.
4. You see a code that is **not listed** on this page.

Include the code, the job ID, the site code, and the time of the error in every ticket.
