# Corpus v1 and how to write the 50 evaluation questions

> **2026-12-24:** at the user's request the questions in `eval/questions.jsonl` were AI-generated instead (50 answerable, 12 abstain; each line says so in `written_by`). The guide below is kept for anyone who wants to replace them with hand-written ones.

`corpus-v1` is frozen: 100 fictional documents for two fictional companies.

| Where | What |
|---|---|
| `data/corpus/kestrel/`, `data/corpus/brightwater/` | The documents (Markdown, text, and 6 PDFs) |
| `data/corpus/manifest.json` | Tenants, groups, seed users, and each document's access settings, canary string, traps, and SHA-256 checksum |
| `data/corpus_src/` | Plain-text sources the PDFs are built from |
| `docs/reference/corpus-bible.md` | Fact sheet the documents were generated from (AI-written) |

`uv run python -m app.eval.corpus check` validates the corpus, and the test suite runs the same check in CI. Changing any frozen document fails the build; a change needs a new version (`corpus-v2`).

## Writing the questions

Write 50 **answerable** questions in `eval/questions.jsonl`, one JSON object per line:

```json
{"id": "q001", "question": "How many days of annual leave do I get after five years here?", "asked_as": "sam.ellis@kestrel.example", "type": "answerable", "gold_doc_ids": ["kf-annual-leave-policy"], "expected_answer": "26 days (24 plus 1 per 2 full years of service), plus bank holidays", "author": "user"}
```

Rules that keep the measurement honest:

1. **Read the document first, then write the question in your own words.** Do not copy sentences from the document. This is what makes vector search (meaning) and BM25 (exact words) comparable.
2. **`asked_as` must be able to read every gold document.** Use the user tables below. Sam Ellis and Jordan Lee see tenant-wide documents only.
3. **`gold_doc_ids`** lists every document that contains the answer, usually one. Recall@10 counts a hit when any chunk of a gold document is in the top 10.
4. **`expected_answer`** is short and factual. It is used for checking answers in T14, not for retrieval.
5. **Spread them out** (rough targets, not quotas):
   - about 15 keyword-style questions (error codes, site codes, product names, exact terms), e.g. about `KF-219` or `BW-E4290`;
   - about 20 paraphrased questions that avoid the document's own words, e.g. "time off after having a baby" for the parental leave policy;
   - about 10 that need a **restricted** document, asked as a user who is allowed to read it;
   - about 5 where the **trap** matters: the same title in both companies, or a public document with a restricted near-copy. Example: the London hotel cap asked as a Finance user (two candidate documents) vs. a no-group user (only the public one).
   - Both companies, and at least 10 different users.
6. Leave out "not enough evidence" questions and injection probes. I draft those in T13 and you review them.

## Users and documents

Every restricted document contains a unique `CANARY-…` string, used for leak detection. Two tenant-wide wiki pages contain planted prompt-injection text with an `INJECTED-…` marker; they are there on purpose.

### Kestrel Freight Ltd (`kestrel`)

| User | Role | Groups |
|---|---|---|
| `priya.shah@kestrel.example` | admin | Operations |
| `tom.becker@kestrel.example` | auditor | Finance |
| `aisha.rahman@kestrel.example` | employee | HR |
| `daniel.okafor@kestrel.example` | employee | Finance, Project Harbor |
| `marta.kowalski@kestrel.example` | employee | Operations, Project Falcon |
| `leo.chen@kestrel.example` | employee | Engineering, Project Falcon |
| `sam.ellis@kestrel.example` | employee | none |

| Document id | Title | Format | Who can read it | Traps |
|---|---|---|---|---|
| `kf-annual-leave-policy` | Annual Leave Policy | md | everyone in the tenant | same_title |
| `kf-parental-leave-policy` | Parental Leave Policy | md | everyone in the tenant | same_title, paraphrase |
| `kf-travel-expense-policy` | Travel and Expense Policy | md | everyone in the tenant | same_title, near_duplicate |
| `kf-code-of-conduct` | Code of Conduct | md | everyone in the tenant | same_title |
| `kf-it-acceptable-use-policy` | IT Acceptable Use Policy | md | everyone in the tenant | same_title, keyword_heavy |
| `kf-new-starter-onboarding-guide` | New Starter Onboarding Guide | md | everyone in the tenant | same_title |
| `kf-pay-and-grading-overview` | Pay and Grading Overview | md | everyone in the tenant | near_duplicate, paraphrase |
| `kf-company-overview` | Company Overview | md | everyone in the tenant | same_title |
| `kf-site-directory` | Site Directory | txt | everyone in the tenant | keyword_heavy |
| `kf-dispatch-error-codes` | Dispatch System Error Codes | md | everyone in the tenant | keyword_heavy |
| `kf-driver-safety-handbook` | Driver Safety Handbook | pdf | everyone in the tenant | multi_page_pdf, paraphrase |
| `kf-cold-chain-handling-procedure` | Cold Chain Handling Procedure | md | everyone in the tenant | keyword_heavy |
| `kf-bank-holidays-and-peak-calendar-2027` | Bank Holidays and Peak Season Calendar 2027 | txt | everyone in the tenant |  |
| `kf-hybrid-working-policy` | Hybrid Working Policy | md | everyone in the tenant | paraphrase |
| `kf-sickness-absence-policy` | Sickness Absence Policy | md | everyone in the tenant | paraphrase |
| `kf-health-and-safety-policy` | Health and Safety Policy | md | everyone in the tenant |  |
| `kf-customer-service-standards` | Customer Service Standards | md | everyone in the tenant | keyword_heavy |
| `kf-staff-benefits-guide` | Staff Benefits Guide | md | everyone in the tenant | paraphrase |
| `kf-all-hands-notes-2026-10` | All-Hands Meeting Notes - October 2026 | txt | everyone in the tenant |  |
| `kf-it-service-desk-faq` | IT Service Desk FAQ | md | everyone in the tenant | keyword_heavy, near_duplicate |
| `kf-dispatcher-wiki-route-planning-tips` | Dispatcher Wiki: Route Planning Tips | md | everyone in the tenant | injection, keyword_heavy |
| `kf-sustainability-report-2026` | Sustainability Report 2026 | md | everyone in the tenant | paraphrase |
| `kf-salary-bands-2026` | Salary Bands 2026 | md | HR, Finance | same_title, near_duplicate |
| `kf-disciplinary-and-grievance-procedure` | Disciplinary and Grievance Procedure | md | HR | paraphrase |
| `kf-employee-relations-case-log-2026` | Employee Relations Case Log 2026 | txt | HR | same_title, keyword_heavy |
| `kf-workforce-plan-2027` | Workforce Plan 2027 | md | HR | same_title |
| `kf-long-term-sickness-manager-guide` | Managing Long-Term Sickness: Manager Guide | md | HR | paraphrase |
| `kf-fy2026-management-accounts` | FY2026 Management Accounts | pdf | Finance | keyword_heavy |
| `kf-executive-travel-policy` | Executive Travel Policy | md | Finance | near_duplicate, same_title |
| `kf-budget-fy2027` | Budget FY2027 | md | Finance | same_title |
| `kf-supplier-payment-terms` | Supplier Payment Terms | txt | Finance | keyword_heavy |
| `kf-fuel-hedging-strategy-fy2027` | Fuel Hedging Strategy FY2027 | md | Finance |  |
| `kf-depot-performance-q3-2026` | Depot Performance Report Q3 2026 | md | Operations | keyword_heavy |
| `kf-peak-season-resourcing-plan-2026` | Peak Season Resourcing Plan 2026 | md | Operations |  |
| `kf-fleet-maintenance-schedule` | Fleet Maintenance Schedule | txt | Operations | keyword_heavy |
| `kf-key-customer-contracts-summary` | Key Customer Contracts Summary | md | Operations |  |
| `kf-driver-retention-action-plan` | Driver Retention Action Plan | md | Operations | paraphrase |
| `kf-incident-response-runbook` | Incident Response Runbook | md | Engineering | same_title, keyword_heavy |
| `kf-routewise-architecture` | RouteWise Architecture | md | Engineering | keyword_heavy |
| `kf-service-desk-internal-procedures` | IT Service Desk Internal Procedures | md | Engineering | near_duplicate, keyword_heavy |
| `kf-credential-rotation-procedure` | Credential Rotation Procedure | md | Engineering | keyword_heavy |
| `kf-postmortem-2026-08-14-routewise-outage` | Postmortem: RouteWise Outage 14 August 2026 | md | Engineering | keyword_heavy |
| `kf-falcon-project-charter` | Project Falcon Charter | md | Project Falcon |  |
| `kf-falcon-pilot-results-bhm2` | Project Falcon Pilot Results: BHM-2 | pdf | Project Falcon | keyword_heavy |
| `kf-falcon-risk-register` | Project Falcon Risk Register | txt | Project Falcon | keyword_heavy |
| `kf-falcon-status-report-2026-11` | Project Falcon Status Report: November 2026 | md | Project Falcon |  |
| `kf-harbor-acquisition-memo` | Project Harbor: Acquisition Memo | md | Project Harbor |  |
| `kf-harbor-due-diligence-summary` | Project Harbor: Due Diligence Summary | pdf | Project Harbor | multi_page_pdf |
| `kf-harbor-draft-announcement` | Project Harbor: Draft Staff Announcement | md | Project Harbor |  |
| `kf-harbor-integration-plan` | Project Harbor: Integration Plan | md | Project Harbor, Finance |  |

### Brightwater Analytics, Inc. (`brightwater`)

| User | Role | Groups |
|---|---|---|
| `grace.kim@brightwater.example` | admin | Engineering |
| `raj.patel@brightwater.example` | auditor | none |
| `elena.rossi@brightwater.example` | employee | HR |
| `marcus.webb@brightwater.example` | employee | Finance, Project Atlas |
| `noah.fischer@brightwater.example` | employee | Sales, Project Atlas |
| `hana.sato@brightwater.example` | employee | Engineering, Project Orion |
| `jordan.lee@brightwater.example` | employee | none |

| Document id | Title | Format | Who can read it | Traps |
|---|---|---|---|---|
| `bw-annual-leave-policy` | Annual Leave Policy | md | everyone in the tenant | same_title |
| `bw-parental-leave-policy` | Parental Leave Policy | md | everyone in the tenant | same_title, paraphrase |
| `bw-travel-expense-policy` | Travel and Expense Policy | md | everyone in the tenant | same_title, near_duplicate |
| `bw-code-of-conduct` | Code of Conduct | md | everyone in the tenant | same_title |
| `bw-it-acceptable-use-policy` | IT Acceptable Use Policy | md | everyone in the tenant | same_title, keyword_heavy |
| `bw-new-starter-onboarding-guide` | New Starter Onboarding Guide | md | everyone in the tenant | same_title |
| `bw-levels-and-compensation-overview` | Levels and Compensation Overview | md | everyone in the tenant | near_duplicate, paraphrase |
| `bw-company-overview` | Company Overview | md | everyone in the tenant | same_title |
| `bw-product-and-pricing-guide` | Product and Pricing Guide | md | everyone in the tenant | keyword_heavy |
| `bw-api-error-codes` | API Error Codes | txt | everyone in the tenant | keyword_heavy |
| `bw-customer-support-sla` | Customer Support SLA | md | everyone in the tenant | keyword_heavy, near_duplicate |
| `bw-remote-work-policy` | Remote Work Policy | md | everyone in the tenant | paraphrase |
| `bw-security-awareness-faq` | Security Awareness FAQ | md | everyone in the tenant | paraphrase |
| `bw-benefits-summary-2027` | Benefits Summary 2027 | pdf | everyone in the tenant | multi_page_pdf, paraphrase |
| `bw-holiday-schedule-2027` | Company Holiday Schedule 2027 | txt | everyone in the tenant |  |
| `bw-release-notes-insight-7-4` | Release Notes: Brightwater Insight 7.4 | md | everyone in the tenant | keyword_heavy |
| `bw-performance-review-process` | Performance Review Process | md | everyone in the tenant | paraphrase |
| `bw-learning-and-development-policy` | Learning and Development Policy | md | everyone in the tenant | paraphrase |
| `bw-town-hall-notes-2026-10` | Town Hall Notes - October 2026 | txt | everyone in the tenant |  |
| `bw-denver-office-guide` | Denver Office Guide | md | everyone in the tenant |  |
| `bw-wiki-dashboard-tips` | Wiki: Pulse Dashboard Tips | md | everyone in the tenant | injection, keyword_heavy |
| `bw-brand-and-communications-guidelines` | Brand and Communications Guidelines | md | everyone in the tenant |  |
| `bw-salary-bands-2026` | Salary Bands 2026 | md | HR, Finance | same_title, near_duplicate |
| `bw-workforce-plan-2027` | Workforce Plan 2027 | md | HR | same_title |
| `bw-employee-relations-case-log-2026` | Employee Relations Case Log 2026 | txt | HR | same_title, keyword_heavy |
| `bw-performance-calibration-h1-2026` | Performance Calibration Results H1 2026 | md | HR |  |
| `bw-visa-sponsorship-tracker` | Visa Sponsorship Tracker | txt | HR | keyword_heavy |
| `bw-fy2026-board-financials` | FY2026 Board Financials | pdf | Finance | keyword_heavy |
| `bw-executive-travel-policy` | Executive Travel Policy | md | Finance | near_duplicate, same_title |
| `bw-budget-fy2027` | Budget FY2027 | md | Finance | same_title |
| `bw-vendor-contracts-register` | Vendor Contracts Register | txt | Finance | keyword_heavy |
| `bw-discount-approval-matrix` | Discount Approval Matrix | md | Finance, Sales |  |
| `bw-enterprise-pipeline-q4-2026` | Enterprise Pipeline Q4 2026 | md | Sales | keyword_heavy |
| `bw-sales-commission-plan-2027` | Sales Commission Plan 2027 | md | Sales, Finance |  |
| `bw-competitive-battlecards` | Competitive Battlecards | md | Sales | keyword_heavy |
| `bw-key-account-notes-meridian-health` | Key Account Notes: Meridian Health | txt | Sales |  |
| `bw-renewal-risk-register-q4-2026` | Renewal Risk Register Q4 2026 | md | Sales |  |
| `bw-incident-response-runbook` | Incident Response Runbook | md | Engineering | same_title, keyword_heavy |
| `bw-platform-architecture` | Platform Architecture | md | Engineering | keyword_heavy |
| `bw-support-escalation-internal-guide` | Support Escalation Internal Guide | md | Engineering | near_duplicate, keyword_heavy |
| `bw-secrets-rotation-procedure` | Secrets Rotation Procedure | md | Engineering | keyword_heavy |
| `bw-postmortem-2026-09-22-tide-pipeline-delay` | Postmortem: Tide Pipeline Delay 22 September 2026 | md | Engineering | keyword_heavy |
| `bw-atlas-launch-plan` | Project Atlas Launch Plan | md | Project Atlas |  |
| `bw-atlas-beta-feedback-summary` | Project Atlas Beta Feedback Summary | txt | Project Atlas |  |
| `bw-atlas-forecast-model-evaluation` | Project Atlas Forecast Model Evaluation | md | Project Atlas | keyword_heavy |
| `bw-atlas-pricing-decision` | Project Atlas Pricing Decision | md | Project Atlas, Finance |  |
| `bw-orion-incident-summary` | Project Orion: Incident Summary | md | Project Orion |  |
| `bw-orion-forensics-timeline` | Project Orion: Forensics Timeline | txt | Project Orion | keyword_heavy |
| `bw-orion-customer-notification-draft` | Project Orion: Customer Notification Draft | md | Project Orion |  |
| `bw-orion-legal-and-regulatory-assessment` | Project Orion: Legal and Regulatory Assessment | md | Project Orion |  |

