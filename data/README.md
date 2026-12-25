# Data card

## Sources

| Source | Rows (after dedupe) | Scams | Licence | Where |
|---|---|---|---|---|
| EMSCAD, *Real or Fake Job Posting Prediction* (University of the Aegean, 2014; Kaggle release by shivamb) | 17,356 | 852 | CC0 1.0 | `raw/fake_job_postings.csv` (downloaded by `download_emscad.py`) |
| Synthetic India-style offers, template generator | 2,000 | 1,000 | Same as this repo | `synthetic/synthetic_offers.jsonl` (`training/generate_synthetic.py`) |
| LLM-written **training** offers: SmolLM2-1.7B (40) and Qwen2.5-0.5B (120) | 160 | 80 | Same as this repo | `synthetic/llm_train_*.jsonl` (`generate_synthetic_ollama.py --briefs extended`); split by model + brief with the other synthetic rows |
| LLM-written offers (external test only, never trained on) | 120 | 60 | Same as this repo | `synthetic/synthetic_offers_llm.jsonl` (`training/generate_synthetic_ollama.py --backend transformers --model Qwen/Qwen2.5-1.5B-Instruct`) |
| Explanation examples for LoRA | 400 | – | Same as this repo | `explanations/train.jsonl` (`training/make_explanation_dataset.py`) |

**EMSCAD** holds 17,880 job ads published on the Workable ATS in 2012–2014, 866 of them labelled fraudulent by the platform's staff. For text classification, each posting is flattened into one document: title, location, company profile, description, requirements, benefits and salary range, each prefixed with its field name. 524 rows were exact duplicates after normalising text and were removed. No duplicate carried conflicting labels.

**Synthetic offers** come from a seeded, compositional generator. It has 9 scam families with 19 phrasing skeletons and 7 genuine families with 13 skeletons. Slots for companies, roles, cities, amounts, fees, UPI handles, domains and contacts are filled from pools. Optional sentences are sampled and shuffled, and 15% of messages are flattened to one line, as forwarded WhatsApp text often is.

- *Scam families:* registration or training fee, paying for a laptop/ID card/kit, task scams (liking videos, rating products, prepaid tasks), fake offer letters on look-alike domains, Telegram/WhatsApp-only recruiters, data-entry work-from-home, paid "virtual internship" certificates, short first-contact hooks, and subtle scams with few keywords.
- *Genuine families:* offer letters after interviews, interview invitations, internship offers with realistic stipends, job posts, startup founder offers, short recruiter emails (next steps, joining documents, rejections, LinkedIn outreach), and **hard negatives**. Hard negatives are genuine messages that mention fees (to deny them), WhatsApp, urgent hiring or high senior salaries.

All company and person names in templates are either fictional or well-known employers that scammers commonly impersonate. Phone numbers are random. No real person's data is included.

## Labels

`label = 1` means scam/fraudulent and `label = 0` means genuine. EMSCAD labels come from the dataset. Synthetic labels come from the family that generated the text, never from a model's judgement. The Ollama generator works the same way: the label is fixed by the prompt brief.

## Splits

Built by `training/prepare_data.py` (seed 42) into `processed/{train,val,test}.jsonl`:

| Split | EMSCAD genuine | EMSCAD scam | Synthetic genuine | Synthetic scam |
|---|---|---|---|---|
| train | 11,553 | 596 | 612 | 615 |
| val | 2,475 | 128 | 161 | 157 |
| test | 2,476 | 128 | 227 | 228 |

- EMSCAD is split 70 / 15 / 15, stratified by label.
- The synthetic data is split **by phrasing skeleton**, so entire skeletons are held out: 22.8% of synthetic rows (7 skeletons) form the test set, and another set of unseen skeletons forms validation. That way the blend and threshold are calibrated on unseen phrasing, and the test set measures generalisation rather than memorisation.
- No normalised text appears in more than one split. This is asserted in code.

Test skeletons: `genuine_job_post#v0`, `genuine_short_email#v2`, `genuine_short_email#v3`, `scam_fake_offer_letter#v0`, `scam_fake_offer_letter#v1`, `scam_short_hook#v0`, `scam_task#v1`.

## LLM-written training offers

160 offers from two model families that are *not* used for the external test: SmolLM2-1.7B-Instruct (40) and
Qwen2.5-0.5B-Instruct (120). They use 20 scam briefs and 11 genuine briefs: the 13 base ones plus 7 scam patterns
(government-job exam fees, overseas visa charges, paid interview slots, screen-sharing apps and OTPs, "send ₹1 to verify",
USDT tasks, typing work) and 6 genuine ones (rejections, onboarding, LinkedIn outreach, free background checks,
follow-ups, WhatsApp scheduling). Each is written in one of 6 styles: plain, Hinglish, very short, formal, casual with
emoji, or with typos. Template placeholders the models still wrote ("[Company Name]") are filled with neutral invented
values, never with contact details or amounts, and Devanagari output asked for as Hinglish is dropped.
SmolLM2's Hinglish is weak, and both models sometimes drift from their brief.

## External test set (LLM-written)

120 offers (60 scam, 60 genuine) written by Qwen2.5-1.5B-Instruct from 13 short briefs: 8 scam patterns and 5 genuine
ones, sent as email, WhatsApp, Telegram, SMS or a formal letter. Labels are fixed by the brief. They are split 60/60
(`ext_split`, seed 2026) into a *dev* half, studied once to find rule gaps, and a *held-out* half that was never
looked at. Known issues: many messages keep template placeholders ("[Company Name]"), and the model does not
always follow its brief (about 4 of 30 dev scams contain no scam signal), so recall on this set is somewhat
understated.

## Limits and known biases

- **No real Indian scam messages with verified labels.** The India-specific signal is synthetic. It encodes widely reported patterns but will miss new tricks, and it is easier than real messages because one generator made it.
- **EMSCAD is old and mostly American.** It is long-form job ads, not chats or emails, and its scams look different from Indian WhatsApp/Telegram scams.
- **English only.** Hindi, Hinglish and other Indian languages are not represented.
- **Brand list.** The domain-mismatch rule knows about 30 large employers. Look-alike domains of other companies are caught only when they use unusual extensions.
- **Development note.** After the first evaluation, a held-out genuine skeleton exposed too few short genuine emails. The generator was extended and the data was re-split, so the test set was looked at once during development (also noted in `reports/metrics.md`).
- **Best next step:** collect and label a few hundred real offers (consented user reports, cybercrime advisories), and use them as a separate real-world test set.
