# IT Acceptable Use Policy

| Field | Value |
|---|---|
| Policy ID | SEC-POL-004 |
| Version | 3.2 |
| Owner | Victor Han, CISO |
| Applies to | All employees, contractors, and interns with access to Brightwater systems |
| Related | Security Awareness FAQ, Code of Conduct |

## 1. Scope

This policy covers every Brightwater-issued laptop and mobile device, every SaaS account provisioned through BrightID, the production environment, and any system that stores or processes customer data. "Work device" means any device that connects to BrightID-protected resources.

## 2. Identity and authentication (SEC-AUTH)

- **SEC-AUTH-01:** All sign-in is through **BrightID single sign-on (SSO)**. Local accounts on SaaS tools are not permitted.
- **SEC-AUTH-02:** Authenticate with **passkeys** registered in BrightID. Passwords are disabled for BrightID accounts; do not create workarounds.
- **SEC-AUTH-03:** Register at least two passkeys (for example, laptop platform authenticator plus a hardware security key) so you are not locked out.
- **SEC-AUTH-04:** Never share a passkey, a session, or an account. Shared service accounts are managed by Security and stored by vault path only.

## 3. Device requirements (SEC-DEV)

| Control | Requirement |
|---|---|
| SEC-DEV-01 Device-management agent | **Required on all work devices.** Do not remove, disable, or tamper with it. Devices without a healthy agent lose BrightID access automatically. |
| SEC-DEV-02 Disk encryption | Full-disk encryption must be enabled on every laptop and on mobile devices that hold work data. The device-management agent reports status. |
| SEC-DEV-03 OS updates | Install security updates within 14 days of release. |
| SEC-DEV-04 Screen lock | Auto-lock after 5 minutes idle; lock manually when you step away. |
| SEC-DEV-05 Lost or stolen device | Report to security@brightwater.example immediately so the device can be remotely wiped. |

## 4. Data handling (SEC-DATA)

- **SEC-DATA-01:** **No customer data on personal devices.** This includes exports, screenshots, CSV extracts from Pulse, and Tide pipeline samples.
- **SEC-DATA-02:** Customer data stays in approved systems (Brightwater Insight production, approved support tooling). Do not upload it to personal cloud storage or personal email.
- **SEC-DATA-03:** Production secrets are referenced by vault path (`kv/prod/<service>`) only. Never paste secret values into tickets, chat, documents, or code.
- **SEC-DATA-04:** Delete local working copies of customer data when the task is complete.

## 5. AI tools (SEC-AI)

- **SEC-AI-01:** Use only tools on the **approved AI tools list**, maintained by Security on the internal wiki. Approved tools have been reviewed for data retention and training terms.
- **SEC-AI-02:** Never enter customer data, credentials, or unreleased financial information into an AI tool that is not on the approved list.
- **SEC-AI-03:** To request a new tool, open a Security review ticket (category SEC-REQ-AI). Typical review time is 10 business days.

## 6. Acceptable and unacceptable use

Reasonable personal use of work devices (checking personal email, light browsing) is allowed if it does not interfere with work or breach this policy. Not allowed: installing unlicensed software, running cryptocurrency miners, bypassing network controls, or accessing illegal or offensive content.

## 7. Reporting phishing and security concerns (SEC-RPT)

- **SEC-RPT-01:** Forward suspected phishing to **security@brightwater.example**, or use the "Report phishing" button in your mail client.
- **SEC-RPT-02:** If you clicked a link or entered details, report within 1 hour. Fast reporting is never punished.

## 8. Enforcement

Security monitors compliance through the device-management agent and BrightID logs. Violations may lead to access removal and disciplinary action under the Code of Conduct. Exceptions require written approval from the CISO, Victor Han, and are reviewed every 6 months.
