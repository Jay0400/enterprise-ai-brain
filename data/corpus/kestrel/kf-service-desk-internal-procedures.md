# IT Service Desk Internal Procedures

Document control: CANARY-KF-2HKY13 · Confidential · Access: Engineering

This is the internal version of the IT Service Desk FAQ, with procedures for Service Desk staff marked **Internal**.

## Contacting the Service Desk

**Q: How do I contact the IT Service Desk?**
Log a ticket in the Kestrel Desk portal at desk.kestrel.example, or call ext. 4357. The desk is staffed 07:00–19:00 Monday to Friday and 08:00–14:00 on Saturdays. Outside those hours, ext. 4357 routes to the on-call engineer for P1 issues only, such as a whole depot unable to log in to Dispatch.

**Q: What should I include in a ticket?**
Your site code (MAN-1, LDS-3, BHM-2 or BRS-4), your asset tag (the KF-LT-xxxx sticker on your laptop), the system affected, and any error code shown on screen.

## Passwords and sign-in

**Q: I have forgotten my password. What do I do?**
Use self-service password reset (SSPR): go to desk.kestrel.example, choose **Forgot password**, and confirm your identity with a KeyGuard prompt. New passwords must be at least 14 characters. Accounts lock after 5 failed attempts and unlock automatically after 15 minutes.

**Internal:** SSPR is disabled for admin accounts. An admin password reset needs two approvers from IT Security, recorded on the ticket before the reset is done.

**Q: Can the Service Desk tell me my password?**
No. Nobody at Kestrel will ever ask for, or tell you, your password. If someone does, use the Report Phish button.

## KeyGuard (MFA)

**Q: I have a new phone. How do I move KeyGuard to it?**
1. Install KeyGuard on the new phone.
2. On a company device, sign in to desk.kestrel.example and open **My security info**.
3. Select **Re-enrol KeyGuard** and scan the QR code with the new phone.
4. Approve the test prompt, then remove the old device.

If you no longer have the old phone, raise a ticket under **KeyGuard re-enrolment**. The Service Desk verifies your identity by video call before issuing a one-time enrolment code.

## VPN (KestrelConnect)

**Q: KestrelConnect shows error VPN-20. What does it mean?**
VPN-20 is an MFA timeout: the KeyGuard prompt was not approved in time. Reconnect and approve the prompt within 60 seconds. If VPN-20 repeats, check your phone has signal and KeyGuard notifications are on.

**Q: KestrelConnect shows error VPN-31. What does it mean?**
VPN-31 means the device certificate on your laptop has expired. You cannot fix this yourself: raise a ticket in Kestrel Desk under **VPN / remote access** and quote VPN-31.

**Internal:** fix VPN-31 by re-issuing the device certificate from the admin console (Devices > Certificates > Re-issue), then ask the user to reboot on a wired site connection.

## Hardware

**Q: My laptop is broken or very slow. Can I get a replacement?**
Raise a ticket under **Hardware fault**. Laptops are replaced on a 4-year cycle, or sooner if a fault cannot be repaired. Swap stock is held at MAN-1; other sites receive replacements by internal courier, usually within 2 working days.

**Q: My laptop was lost or stolen.**
Call ext. 4357 straight away so the device can be locked and wiped, then raise a ticket.

## Software

**Q: How do I request new software?**
Open the **Software catalogue** in Kestrel Desk. Pre-approved titles install automatically within 1 hour. Anything else needs line-manager approval and an IT Security review, normally 5 working days.

**Q: Can I install software myself?**
No. Staff laptops do not have local administrator rights.

## Privileged access (Internal)

- The break-glass account kf-breakglass-01 is sealed. Using it needs two approvers, and every use is logged and reviewed.
- Privileged access is reviewed quarterly by IT Security.
