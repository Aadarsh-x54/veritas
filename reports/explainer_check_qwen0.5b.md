# Explainer check: transformers:Qwen/Qwen2.5-0.5B-Instruct

20 offers (10 samples + 10 held-out synthetic test offers), greedy decoding, 4.5 s per offer on this machine.

| Outcome | Count | Share |
|---|---|---|
| accepted | 19 | 95% |
| rejected | 0 | 0% |
| unparseable | 1 | 5% |

*Accepted*: every number, email, URL and handle in the answer appears in the offer, so it is shown to the user. *Rejected* or *unparseable*: the user sees the deterministic template instead, so no invented fact reaches the screen either way.

## Answers

| Offer | Verdict | Outcome | Summary written by the model |
|---|---|---|---|
| genuine_01_offer_letter | Likely genuine (0) | accepted | No red flags found |
| genuine_02_interview_invite | Likely genuine (0) | accepted | No red flags found |
| genuine_03_internship_offer | Likely genuine (1) | accepted | No significant red flags found. |
| genuine_04_recruiter_whatsapp_followup | Likely genuine (0) | accepted | No significant red flags found. |
| genuine_05_job_post | Likely genuine (3) | accepted | No significant red flags found. |
| scam_01_registration_fee_email | Likely scam (100) | accepted | The offer includes a refundable registration fee of Rs 2,499 which is not mentioned in the offer text. |
| scam_02_whatsapp_task | Likely scam (100) | accepted | The offer text contains misleading claims about earning money through paid 'tasks', which is not a valid job offer. |
| scam_03_laptop_kit_whatsapp | Likely scam (100) | unparseable | {"summary":"The offer includes a refundable laptop security deposit which could be a significant financial burden for the candidate.","next_steps":["Request additional information about the refundable |
| scam_04_fake_offer_letter | Likely scam (99) | accepted | The offer includes a requirement to pay a fee, ask for bank, Aadhaar or PAN details upfront, and pressure to act immediately. |
| scam_05_virtual_internship_certificate | Likely scam (100) | accepted | The offer contains high fees, unrealistic compensation, and pressure to act immediately. |
| test:genuine_short_email#v2 | Likely genuine (11) | accepted | No significant red flags found. |
| test:genuine_short_email#v2 | Likely genuine (19) | accepted | No significant red flags found. |
| test:genuine_short_email#v3 | Likely genuine (12) | accepted | No red flags found |
| test:scam_fake_offer_letter#v0 | Likely scam (89) | accepted | The offer includes a fee requirement and a refundable background verification charge of Rs 2,499. |
| test:genuine_job_post#v0 | Likely genuine (7) | accepted | No significant red flags found. |
| test:scam_fake_offer_letter#v0 | Likely scam (90) | accepted | The offer requires payment of a large amount of money, which could indicate financial fraud. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | The recruiter's phone number is not verified or secure, which could indicate fraud. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | The recruiter's phone number is not verified or secure, which could indicate fraud. |
| test:scam_fake_offer_letter#v1 | Suspicious (67) | accepted | The offer includes free email addresses posing as a company and asking for bank, Aadhaar or PAN details upfront. |
| test:scam_fake_offer_letter#v0 | Likely scam (99) | accepted | The offer includes an unrealistic salary and high fees, which are clearly fraudulent and unethical. |
