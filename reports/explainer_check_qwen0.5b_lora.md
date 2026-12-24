# Explainer check: transformers:Qwen/Qwen2.5-0.5B-Instruct+explainer-lora

20 offers (10 samples + 10 held-out synthetic test offers), greedy decoding, 10.7 s per offer on this machine.

| Outcome | Count | Share |
|---|---|---|
| accepted | 17 | 85% |
| rejected | 2 | 10% |
| unparseable | 1 | 5% |

*Accepted*: every number, email, URL and handle in the answer appears in the offer, so it is shown to the user. *Rejected* or *unparseable*: the user sees the deterministic template instead, so no invented fact reaches the screen either way.

Problems caught by the check: `invented fact: 91` ×1, `invented fact: 6788888` ×1, `invented fact: 11` ×1, `invented fact: 44444444` ×1

## Answers

| Offer | Verdict | Outcome | Summary written by the model |
|---|---|---|---|
| genuine_01_offer_letter | Likely genuine (0) | accepted | This offer reads like a genuine one. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| genuine_02_interview_invite | Likely genuine (0) | accepted | This looks like a normal recruitment message. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| genuine_03_internship_offer | Likely genuine (1) | accepted | This looks like a normal recruitment message. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| genuine_04_recruiter_whatsapp_followup | Likely genuine (0) | accepted | This looks like a normal recruitment message. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| genuine_05_job_post | Likely genuine (3) | accepted | This looks like a normal recruitment message. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| scam_01_registration_fee_email | Likely scam (100) | accepted | This offer reads like a scam. The main concern: selection without an interview ("Congratulations! Based on your resume you have been directly selected for the post of Customer Support Associate at Infosys BPM, Pune. No interview is required."); also asks for a |
| scam_02_whatsapp_task | Likely scam (100) | rejected (invented fact: 91; invented fact: 6788888) | This offer reads like a scam. The main concern: pay far above market for the role (“Just like YouTube videos and subscribe to channels and earn Rs 150 per task.”); “Paid ‘tasks’ such as liking videos or rating products” (“Just like YouTube videos and subscribe |
| scam_03_laptop_kit_whatsapp | Likely scam (100) | accepted | This offer reads like a scam. The main concern: asks for money ("Company will provide you a laptop, but a refundable laptop security deposit of Rs 4,999 is applicable before dispatch."). Also, the recruiter is only reachable on telegram or whatsapp (“Contact u |
| scam_04_fake_offer_letter | Likely scam (99) | rejected (invented fact: 11; invented fact: 44444444) | This offer reads like a scam. The main concern: asks you to pay a fee ("You are required to complete document verification at https://wipro-careers.online/verify and pay the refundable background verification charges of Rs 3,500."). Also asks for bank, Aadhaar |
| scam_05_virtual_internship_certificate | Likely scam (100) | accepted | This message seems like a typical recruitment scam. The main concern: pay far above market for the role (“This is a 2-month program with a stipend of Rs 90,000 per month, an internship certificate and a letter of recommendation.”); asks you to pay a fee (“To a |
| test:genuine_short_email#v2 | Likely genuine (11) | accepted | Nothing here looks like a typical scam. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| test:genuine_short_email#v2 | Likely genuine (19) | accepted | Nothing here looks like a typical scam. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| test:genuine_short_email#v3 | Likely genuine (12) | accepted | This looks like a normal recruitment message. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| test:scam_fake_offer_letter#v0 | Likely scam (89) | unparseable | {"summary": "This offer reads like a scam. The main concern: asks you to pay a fee ("You are required to complete document verification at https://careers-saffron.online/verify and pay the refundable |
| test:genuine_job_post#v0 | Likely genuine (7) | accepted | This offer reads like a genuine one. We found no requests for money, no chat-only recruiter and no mismatched email addresses. |
| test:scam_fake_offer_letter#v0 | Likely scam (90) | accepted | This offer reads like a scam. The main concern: asks you to pay a fee ("co/verify and pay the refundable background verification charges of Rs 2,999."). Do not pay or share personal details. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | This message looks like a typical recruitment scam. The main concern: recruiter only reachable on telegram or whatsapp ("To proceed, kindly contact our HR manager on WhatsApp at +91 9831868380."). Do not pay or share personal details. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | This message seems like a typical recruitment scam. The main concern: recruiter only reachable on telegram or whatsapp ("To proceed, kindly contact our HR manager on WhatsApp at +91 6483185038."). Do not pay or share personal details. |
| test:scam_fake_offer_letter#v1 | Suspicious (67) | accepted | This offer reads like a scam. The main concern: free email address posing as a company (“Please send scanned copies of your Aadhaar card, PAN card and bank passbook to tech.hr@yahoo.com to process your joining.”); also asks for bank, Aadhaar or PAN details up  |
| test:scam_fake_offer_letter#v0 | Likely scam (99) | accepted | This offer reads like a scam. The main concern: pay far above market for the role (“Your annual CTC will be INR 22 LPA.”); asks you to pay a fee (“You are required to complete document verification at https://ibmhr.site/verify and pay the refundable background |
