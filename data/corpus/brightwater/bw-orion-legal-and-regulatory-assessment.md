# Project Orion: Legal and Regulatory Assessment

Document control: CANARY-BW-72ENOW · Strictly confidential · Access: Project Orion

**PRIVILEGED AND CONFIDENTIAL. ATTORNEY-CLIENT COMMUNICATION. PREPARED AT THE REQUEST OF COUNSEL.**

Prepared by: Hollis & Grey LLP, outside counsel to Brightwater Analytics, Inc. · For: CISO Victor Han, CFO Lauren Brooks, CEO Dana Whitfield · Date: 12 October 2026

## 1. Summary

On 3 October 2026 at 02:14 MT, Brightwater detected a credential-stuffing attack against the legacy `/v1/login` endpoint. **37 customer accounts** were accessed using reused passwords. In 5 of those accounts, the attacker viewed dashboards. The investigation has found no evidence that data was exported.

Our view is that Brightwater should notify all 37 affected customer accounts, and complete those notifications **by 31 October 2026**. This deadline satisfies the shortest notice period that may apply, gives margin against contractual duties, and is consistent with the draft in the Project Orion: Customer Notification Draft.

## 2. US state breach-notification laws

State laws apply when "personal information" of state residents is acquired without authorization. Most definitions require a name combined with a sensitive data element (such as a Social Security number, financial account number, or, in some states, a username and password).

- **Account credentials.** The attacker used valid usernames and passwords for 37 user logins. Several states treat a username or email combined with a password as personal information. The credentials were obtained elsewhere (reused passwords), but their use against our service is still unauthorized access.
- **Dashboard contents.** For the 5 accounts where dashboards were viewed, the content is customer business data. We are confirming with each customer whether those dashboards contained personal information about individuals.
- **Timing.** Deadlines range from "without unreasonable delay" to fixed periods such as 30 days. Notifying by 31 October meets the strictest fixed period we have identified.
- **Regulators.** Notice to a state attorney general is required only above resident thresholds that, on current facts, are not reached. We will re-check once customers confirm the residence of affected users.

## 3. Canadian requirements

Some affected accounts belong to customers served from Toronto. Canada's federal private-sector privacy law requires reporting breaches of security safeguards that create a "real risk of significant harm." On current facts, credential misuse alone, with no evidence of export, is unlikely to meet that threshold. We recommend that Brightwater keep a record of the breach in any case, as the law requires, and notify the affected Canadian customers as a matter of good practice.

## 4. Contractual notice duties

The Enterprise master subscription agreement requires Brightwater to notify an Enterprise customer of a security incident affecting its account **within 72 hours of confirmation**. Brightwater treats 4 October 2026 as the confirmation date. Account teams sent a short holding notice to affected Enterprise customers on 6 October; the full notification must follow by 31 October. Growth and Starter terms require notice "without undue delay."

## 5. Recommendations

1. Send the customer notification to all 37 accounts by 31 October 2026, with the variant for the 5 accounts where dashboards were viewed.
2. Do not describe the incident publicly, or in town halls, until notifications are complete.
3. Keep all analysis under privilege: route forensics questions through Hollis & Grey LLP and mark documents accordingly.
4. Record the remediation (rate limiting on `/v1/login`, enforced MFA) in the notification, because it reduces regulatory risk.
