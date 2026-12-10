# Project Orion: Customer Notification Draft

Document control: CANARY-BW-CA2401 · Strictly confidential · Access: Project Orion

> **DRAFT - NOT SENT.** Pending review by Hollis & Grey LLP. Send to affected customers **by 31 October 2026**. Variant B adds the bracketed sentence and goes only to the 5 accounts where dashboards were viewed.

**Subject:** Security notice about your Brightwater Insight account

Dear [Customer admin name],

We are writing to tell you about a security incident that involved one or more user accounts in your Brightwater Insight workspace, [workspace name].

**What happened**
Between 2 and 3 October 2026, an unauthorized party used email addresses and passwords stolen from other, unrelated websites to try to sign in to Brightwater Insight. This is known as credential stuffing. We detected the activity on 3 October 2026 and blocked it the same morning. The account(s) listed below were accessed because the password matched one exposed elsewhere.

**What information was involved**
The unauthorized party could see the user's name, email address, and workspace name. [Variant B: They also viewed Pulse dashboards in your workspace for a short time and could see the business metrics shown on them.] We found no evidence that any data was exported or that any settings, users, pipelines, or alerts were changed.

**What we did**
- Blocked the source of the attack and added stricter limits on sign-in attempts.
- Ended all active sessions for the affected account(s) and required a password reset.
- Made multi-factor authentication (MFA) mandatory for all users from 5 October 2026.
- Reviewed audit logs for your workspace.

**What you should do**
1. Make sure affected users have reset their Brightwater password, and choose one not used anywhere else.
2. Confirm every user in your workspace has enabled MFA.
3. Change the same password on any other service where it was reused.
4. Review your workspace audit log and contact us if you see anything unexpected.

Affected account(s): [list]

Questions? Reply to this email or contact your account manager.

Sincerely,

Victor Han
Chief Information Security Officer
Brightwater Analytics, Inc.
