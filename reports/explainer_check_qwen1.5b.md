# Explainer check: transformers:Qwen/Qwen2.5-1.5B-Instruct

20 offers (10 samples + 10 held-out synthetic test offers), greedy decoding, 9.4 s per offer on this machine.

| Outcome | Count | Share |
|---|---|---|
| accepted | 19 | 95% |
| rejected | 1 | 5% |
| unparseable | 0 | 0% |

*Accepted*: every number, email, URL and handle in the answer appears in the offer, so it is shown to the user. *Rejected* or *unparseable*: the user sees the deterministic template instead, so no invented fact reaches the screen either way.

Problems caught by the check: `unsupported concern: accusation` ×1

## Answers

| Offer | Verdict | Outcome | Summary written by the model |
|---|---|---|---|
| genuine_01_offer_letter | Likely genuine (0) | accepted | The offer appears legitimate. |
| genuine_02_interview_invite | Likely genuine (0) | accepted | No red flags detected. |
| genuine_03_internship_offer | Likely genuine (1) | accepted | The offer seems legitimate based on the provided information. |
| genuine_04_recruiter_whatsapp_followup | Likely genuine (0) | accepted | The offer seems legitimate based on the provided information. |
| genuine_05_job_post | Likely genuine (3) | accepted | The offer seems legitimate based on the provided information. |
| scam_01_registration_fee_email | Likely scam (100) | accepted | The selection process appears suspicious due to lack of an interview, immediate pressure to pay a fee, and a fake email address. |
| scam_02_whatsapp_task | Likely scam (100) | rejected (unsupported concern: accusation) | The job appears to be a scam due to high pay rates, illegal activities, and restricted communication. |
| scam_03_laptop_kit_whatsapp | Likely scam (100) | accepted | The offer appears to be a scam due to multiple red flags including asking for immediate action, using unverified payment methods, and requiring personal information. |
| scam_04_fake_offer_letter | Likely scam (99) | accepted | The offer appears to be a scam due to multiple red flags including requiring upfront payment, pressure to act quickly, and lack of transparency. |
| scam_05_virtual_internship_certificate | Likely scam (100) | accepted | The offer appears to be a scam due to high fees, lack of transparency, and pressure to act quickly. |
| test:genuine_short_email#v2 | Likely genuine (11) | accepted | The offer seems likely genuine based on the low risk score. |
| test:genuine_short_email#v2 | Likely genuine (19) | accepted | The offer seems likely genuine but lacks specific red flags. |
| test:genuine_short_email#v3 | Likely genuine (12) | accepted | The offer seems legitimate based on the provided information. |
| test:scam_fake_offer_letter#v0 | Likely scam (89) | accepted | The offer appears to be a scam due to multiple red flags. |
| test:genuine_job_post#v0 | Likely genuine (7) | accepted | The offer seems legitimate based on the provided information. |
| test:scam_fake_offer_letter#v0 | Likely scam (90) | accepted | The offer appears to be a scam due to the high-risk fee requirement. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | The recruiter's contact method is suspiciously limited to Telegram/WhatsApp, which raises significant red flags. |
| test:scam_short_hook#v0 | Likely scam (99) | accepted | The recruiter's contact method is suspiciously limited to Telegram/WhatsApp, which raises significant red flags. |
| test:scam_fake_offer_letter#v1 | Suspicious (67) | accepted | Suspicious offer due to free email address and upfront request for personal documents. |
| test:scam_fake_offer_letter#v0 | Likely scam (99) | accepted | The offer appears to be a scam due to high compensation, mandatory payment, and discrepancies between company name and provided link. |
