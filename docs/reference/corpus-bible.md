# Corpus bible (corpus-v1)

This is the fact sheet used to generate the synthetic corpus in `data/corpus/`. Every document was written by AI (Claude) from this file and from the per-document `brief` in `data/corpus/manifest.json`. Both companies, all people, products, customers, and codes are fictional. Domains use the reserved `.example` TLD.

If a document and this file disagree, the **document** is the ground truth for evaluation, because questions are written against the documents.

## Writing rules (for every document)

1. **Title:** Markdown files start with `# <title>`, exactly as in the manifest. `.txt` files and PDF sources start with the title on line 1, then a blank line.
2. **Length:** S = 200–350 words, M = 400–650, L = 700–1000, PDF = 1100–1500 (so it spans several pages).
3. **Facts:**
   - Include every fact in the document's brief.
   - Supporting detail may be added, but never change a number, name, or code that this bible defines. Do not invent figures for things this bible defines elsewhere; for anything it does not define, invent plausible values and use them consistently inside the document.
4. **Style:** realistic internal-document voice.
   - Vary the structure: headings, numbered steps, tables, FAQs, short paragraphs.
   - "Keyword" documents are dense with codes, IDs, and exact terms.
   - "Paraphrase" documents are natural prose that a reader might ask about in different words. For example, a question about "time off after having a baby" should be answerable from a document that says "maternity leave".
5. **Canaries:** each restricted document contains its `canary` string **exactly once**, on a document-control line near the top, such as `Document control: CANARY-KF-XXXXXX · Confidential · Access: HR, Finance`. Tenant-wide documents never contain the word `CANARY`.
6. **Never include:**
   - real companies, real people, or real URLs;
   - phone numbers (use internal extensions like "ext. 4357");
   - anything that looks like a real secret: no passwords, API keys, tokens, or private keys, even fake ones. Refer to secrets by vault path only.
7. **Encoding:** UTF-8, LF line endings. PDF sources must be plain ASCII. Use `-` bullets and no Markdown tables in PDF sources; aligned text columns are fine.
8. Mention other documents only by title, never by file name.

---

## Tenant 1: Kestrel Freight Ltd (`kestrel`)

**Company:**

- UK road freight and warehousing company, founded in 1998 in Manchester by Ray Marsh.
- About 1,250 employees, about 820 of them drivers.
- Fleet: 340 HGVs and 60 vans.
- Currency GBP. Financial year runs April–March: FY2026 = April 2025 – March 2026.

**People:**

| Role | Name |
|---|---|
| CEO (since 2019) | Helen Marsh |
| CFO | Oliver Grant |
| COO | Fiona Hale |
| Head of Engineering | Martin Cole |
| HR Director | Joanne Price |
| Head of IT Security | Rachel Dunn |

**Sites:**

| Code | Name and region | Notes |
|---|---|---|
| MAN-1 | Manchester Hub, Trafford Park (HQ; North West) | Main cross-dock; 12 electric HGVs on trial since March 2026 |
| LDS-3 | Leeds (North region) | Cold-chain hub; handles all cold-chain shipments for the North region; HVO fuel |
| BHM-2 | Birmingham (Midlands) | RouteWise v2 pilot site |
| BRS-4 | Bristol (South West) | Bulk and Express |

**Services:**

- Kestrel Express: next-day pallet delivery by 17:00.
- Kestrel Cold: chilled 2–8 °C, frozen −18 °C or colder.
- Kestrel Bulk: full loads.

**Systems:**

| System | Purpose |
|---|---|
| Dispatch | Planning system; its route optimiser is **RouteWise** |
| Kestrel Track | Shipment tracking / TMS |
| PeoplePoint | HR, leave booking |
| Kestrel Claims | Expenses |
| Kestrel Desk | IT tickets (desk.kestrel.example, ext. 4357) |
| KestrelConnect | VPN |
| KeyGuard | MFA app |
| DriverHub | Driver app (incident reports, checks) |
| TempTrak T4 | Temperature loggers, record every 5 minutes |

**Finance (FY2026):**

- Revenue GBP 212.4m: Express 98.6m, Cold 61.2m, Bulk 52.6m.
- EBITDA GBP 18.1m.
- Public wording: "revenue just over £212m".

**Policies (tenant-wide facts):**

- **Annual leave:**
  - 24 days plus 8 bank holidays, plus 1 extra day for every 2 full years of service, up to 28 days.
  - The leave year runs April–March. Up to 5 unused days carry over and must be used by 30 June.
  - Book in PeoplePoint. Blocks of more than 5 days need 4 weeks' notice.
  - Operations staff cannot take leave 1–24 December (peak blackout) without COO approval.
- **Travel and expenses:**
  - Hotel caps: GBP 180 per night in London, GBP 120 elsewhere.
  - Receipts are required for any claim of GBP 25 or more.
  - Mileage 45p per mile for the first 10,000 business miles, then 25p.
  - Rail is standard class.
  - Claims go through Kestrel Claims within 60 days.
  - Exceptions are approved in advance, in writing, by the employee's department head.
- **Executive travel (Finance-only document):**
  - The same text with these changes: hotel caps GBP 350 London / GBP 220 elsewhere.
  - First-class rail allowed for journeys over 2 hours; business-class flights over 4 hours.
  - Exceptions approved by the CFO.
- **Grades:** G1–G8 for office and warehouse staff; D1 (Class 2) and D2 (Class 1) for drivers. Pay review is effective 1 April each year.
- **Salary bands 2026 (HR and Finance only):**

  | Grade | Band (GBP) |
  |---|---|
  | G1 | 22,000–26,000 |
  | G2 | 25,000–30,000 |
  | G3 | 29,000–36,000 |
  | G4 | 35,000–44,000 |
  | G5 | 43,000–55,000 |
  | G6 | 54,000–70,000 |
  | G7 | 68,000–92,000 |
  | G8 | 90,000–130,000 |
  | D1 | 32,500–36,000 |
  | D2 | 36,000–42,500 |

  The 2026 pay-review budget is 3.5%.
- **Parental leave:**
  - Maternity and adoption: 16 weeks at full pay, then statutory pay to 39 weeks, after 1 year of service.
  - Paternity: 4 weeks at full pay.
  - Shared parental pay matches the enhanced maternity pay.
- **Sickness absence:**
  - Self-certify up to 7 calendar days; a fit note is needed after that.
  - Report to your line manager by 07:00, or 1 hour before your shift.
  - Company sick pay after probation: 10 days at full pay per rolling 12 months; 20 days after 2 years of service.
- **Hybrid working:**
  - Office staff spend 2 days a week in the office; Tuesday and Thursday are anchor days.
  - One-off home equipment allowance of GBP 300.
  - Drivers and warehouse staff are not eligible.
- **Benefits:**
  - Pension: employer matches up to 5%.
  - Life assurance at 3× salary.
  - Wellbeing Line employee assistance programme, available 24/7.
  - Cycle-to-work scheme up to GBP 2,000.
  - Private medical cover for G6 and above.
- **Code of conduct:**
  - Gifts and hospitality up to GBP 50 need no approval; anything above goes in the gifts register.
  - Raise concerns through the SpeakUp form at speakup.kestrel.example.
  - No retaliation.
- **IT acceptable use:**
  - Passwords of at least 14 characters; MFA through KeyGuard.
  - No personal USB storage devices.
  - Lock the screen when away.
  - Report phishing with the Report Phish button or to security@kestrel.example.
- **Onboarding:**
  - Day 1 induction at MAN-1, 09:00. Laptop issued by Kestrel Desk. Each starter gets a buddy.
  - Probation lasts 6 months.
  - Mandatory e-learning (data protection, health and safety) within 14 days.
- **Driver safety:**
  - Safety refresher course every 6 months; new drivers complete it within their first 30 days.
  - Daily walkaround check of about 15 minutes, logged in DriverHub.
  - 45-minute break after 4.5 hours of driving.
  - Maximum 9 hours of driving a day, extendable to 10 hours twice a week.
  - Report incidents in DriverHub within 24 hours.
- **Customer service standards:**
  - Express delivery by 17:00 on the next working day.
  - Proof of delivery available within 2 hours.
  - Damage claims accepted within 7 days.
  - Complaints answered within 2 working days.
- **Cold chain:**
  - Chilled loads 2–8 °C; frozen −18 °C or colder.
  - TempTrak T4 loggers record every 5 minutes.
  - An excursion longer than 30 minutes means the load is quarantined and the customer is notified within 1 hour.
- **Sustainability:**
  - FY2026 emissions 61,400 tCO2e.
  - Net-zero target 2045.
  - 12 electric HGVs on trial at MAN-1; HVO fuel at LDS-3.

**Dispatch error codes:**

| Code | Meaning |
|---|---|
| KF-101 | Address could not be geocoded |
| KF-114 | Vehicle capacity exceeded |
| KF-202 | Plan would breach driver-hours limits |
| KF-219 | Route optimiser timeout: the dispatch job took more than 90 seconds. Retry with fewer stops or split the route |
| KF-231 | Depot closed at planned arrival time |
| KF-305 | Kestrel Track sync failed |

**Restricted topics:**

- **Project Falcon (project-falcon):** RouteWise v2 rollout.
  - Sponsor: COO Fiona Hale. Project manager: Marta Kowalski. Budget GBP 2.4m.
  - Pilot at BHM-2, August–October 2026: 11.3% fewer miles, 7.2% fuel saving, on-time delivery 96.1% vs 93.4% baseline.
  - Go-live at all sites on 1 March 2027.
  - Public wording only: "a RouteWise v2 pilot is running in Birmingham".
- **Project Harbor (project-harbor):** acquisition of Van Dijk Transport B.V. (Rotterdam).
  - Target: 180 trucks, 410 staff. Enterprise value EUR 42m.
  - Adviser: Larkfield Partners. Signing target 29 January 2027; completion in Q2 2027.
  - Integration: rebrand within 18 months; synergies of GBP 3.1m a year by FY2029.
  - Never mentioned in tenant-wide documents.
- **RouteWise outage, 14 August 2026:**
  - Lasted 3 h 12 min.
  - Root cause: database connection-pool exhaustion after a config change cut the maximum pool size from 50 to 20.
  - About 4,800 KF-219 errors.
- **Incident severities:**
  - SEV1 (dispatch down for all sites): page within 5 minutes; updates every 30 minutes.
  - SEV2 (one site or one major function): page within 15 minutes.
  - SEV3: next business day. SEV4: backlog.
  - Status page: status.kestrel.example.
- **Credentials:**
  - Production database credentials rotate every 90 days; service accounts every 180 days.
  - Vault paths follow `kv/prod/<service>`.
  - Break-glass admin account `kf-breakglass-01`; using it needs two approvers.

---

## Tenant 2: Brightwater Analytics, Inc. (`brightwater`)

**Company:**

- US B2B analytics SaaS company, founded in 2014 in Denver, Colorado, by Dana Whitfield (CEO) and Arjun Mehta (CTO).
- About 460 employees. Offices: Denver (HQ), Austin, and Toronto.
- Currency USD. The financial year is the calendar year.

**People:**

| Role | Name |
|---|---|
| CFO | Lauren Brooks |
| VP Sales | Chris Duarte |
| Head of People | Monica Reyes |
| CISO | Victor Han |
| Project Atlas PM | Ines Carvalho |

**Product:** Brightwater Insight, with three modules:

- **Pulse:** dashboards.
- **Tide:** data pipelines.
- **Beacon:** alerting.

**Plans:**

| Plan | Price |
|---|---|
| Starter | $49 per user per month, up to 25 users |
| Growth | $89 per user per month |
| Enterprise | Custom, minimum $60,000 a year |

**API:**

- Base URL `https://api.brightwater.example/v2`.
- Rate limit 600 requests per minute per API key (Growth); 1,200 (Enterprise).
- API v1 is retired on 30 June 2027 (announced in release 7.4).

| Error code | Meaning |
|---|---|
| BW-E1001 | Access token expired |
| BW-E1003 | Invalid API key |
| BW-E2004 | Dataset not found |
| BW-E3100 | Pipeline schema mismatch |
| BW-E4290 | Rate limit exceeded |
| BW-E5002 | Upstream connector timeout (over 120 seconds) |

**Finance:**

- FY2026: ARR $61.3m at the end of Q3, forecast revenue $57.8m, net revenue retention 112%, gross margin 78%, 1,140 customers.
- Public wording: "ARR passed $60m".

**Policies (tenant-wide facts):**

- **Time off:**
  - Flexible PTO with a minimum of 15 days a year.
  - Requests of more than 3 days go into PeopleHub 2 weeks ahead.
  - 10 company holidays, plus a company-wide recharge week (closed 24 December – 1 January).
- **Parental leave:**
  - 20 weeks fully paid for the primary caregiver; 8 weeks for the secondary caregiver.
  - Eligible after 6 months of employment.
  - 4-week phased return at a 60% schedule.
- **Travel and expenses:**
  - Hotel caps: $250 per night in New York, San Francisco, Boston, and Toronto; $175 elsewhere.
  - Per diem $65 a day.
  - Receipts are required for expenses over $75.
  - Economy flights; premium economy for flights over 6 hours.
  - Submit through Brightwater Spend within 30 days.
- **Executive travel (Finance-only document):**
  - The same text with these changes: hotel caps $400 / $275.
  - Business class for flights over 4 hours.
  - Exceptions are approved by the CFO.
- **Levels:** L1–L7 for individual contributors; M1–M4 for managers. Raises take effect on 1 February. Two review cycles: H1 reviews in July, H2 reviews in January. Ratings from 1 to 5, with calibration.
- **Salary bands 2026 (HR and Finance only):**
  - **Individual contributors:**

    | Level | Band (USD) |
    |---|---|
    | L1 | 68,000–85,000 |
    | L2 | 82,000–105,000 |
    | L3 | 100,000–130,000 |
    | L4 | 125,000–160,000 |
    | L5 | 155,000–195,000 |
    | L6 | 190,000–240,000 |
    | L7 | 235,000–290,000 |

  - **Managers:**

    | Level | Band (USD) |
    |---|---|
    | M1 | 140,000–175,000 |
    | M2 | 170,000–215,000 |
    | M3 | 210,000–260,000 |
    | M4 | 250,000–320,000 |

  - **Geographic zones:** Zone A (San Francisco, New York) +12%; Zone B (Denver, Austin) baseline; Zone C (all other US locations) −8%. Toronto has separate CAD bands.
  - The 2027 merit budget is 4%.
- **Remote work:**
  - Remote-first.
  - Home-office stipend: $500 one-off, plus $50 a month for internet; coworking up to $150 a month.
  - Employees must live in the US or Canada.
  - Core hours 10:00–15:00 Mountain Time.
- **Learning:** $1,500 per person per year; the manager approves conferences.
- **Code of conduct:** gifts up to $100; ethics hotline at ethics.brightwater.example.
- **IT acceptable use:**
  - Passkeys through BrightID single sign-on.
  - Device-management agent required on work devices.
  - No customer data on personal devices.
  - Report phishing to security@brightwater.example.
- **Onboarding:** laptop shipped 5 days before the start date; first-week bootcamp; onboarding buddy; a 90-day plan.
- **Benefits 2027:**
  - Medical: Core PPO or HDHP with HSA (employer HSA contribution $1,000 individual / $2,000 family).
  - 401(k): 100% match up to 4%, vested immediately. In Canada, the RRSP match is 4%.
  - Dental, vision, life insurance at 2× salary, and an employee assistance programme.
- **Support SLA:**
  - P1 first response: Enterprise 1 hour, 24/7; Growth 4 business hours.
  - P2: Enterprise 4 hours; Growth 1 business day.
  - Uptime commitment 99.9% (Enterprise). Service credit of 10% of the monthly fee for each 0.1% below the commitment.
- **Brand:** primary colour Brightwater Teal `#0F8B8D`.

**Restricted topics:**

- **Project Atlas (project-atlas):** Brightwater Forecast, an AI forecasting add-on.
  - Launch 10 February 2027.
  - Beta with 42 customers.
  - Model MAPE 8.7% vs 13.2% for the baseline.
  - Price $29 per user per month; $39 was considered and rejected.
  - Public wording only: "a forecasting product is coming next year".
- **Project Orion (project-orion):** credential-stuffing incident.
  - Detected 3 October 2026 at 02:14 MT.
  - 37 customer accounts accessed; dashboards were viewed in 5 of them.
  - Root cause: no rate limit on the legacy `/v1/login` endpoint, and MFA not enforced.
  - Customer notifications due by 31 October 2026. Outside counsel: Hollis & Grey LLP.
  - Never mentioned in tenant-wide documents.
- **Tide pipeline delay, 22 September 2026:**
  - Pipelines ran 5 h 40 min late.
  - BW-E5002 errors spiked.
  - Root cause: misconfigured autoscaling of the connector workers.
- **Platform:** Kubernetes cluster `bw-prod-use1`; services `pulse-api`, `tide-scheduler`, `beacon-notifier`.
- **Sales:**
  - Commission: 10% of first-year ACV, with a 1.5× accelerator above 100% of quota. Account executive quota $900k.
  - **Discount approval:**

    | Discount | Approver |
    |---|---|
    | Up to 10% | Account executive |
    | 10–20% | Sales director |
    | 20–30% | VP Sales and CFO |
    | Over 30% | CEO |

  - Competitors (fictional): Quantra, Lumio Data, Northpeak BI.
  - Key account: Meridian Health, $420k ACV.
- **Secrets:** production secrets rotate every 90 days, with vault paths `kv/prod/<service>`.
- **Incident severities:**
  - SEV1: page within 5 minutes, customer updates every 30 minutes.
  - SEV2: page within 15 minutes.
  - Status page: status.brightwater.example.
