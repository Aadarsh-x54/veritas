"""Seeded, compositional generator of India-style scam and genuine job / internship offers.

Each example is built from a *family* (a scam or hiring pattern) and one of its *variants*
(a phrasing skeleton). Slots are filled from pools of companies, roles, cities, amounts and
contact details, and optional sentences are sampled, shuffled and sometimes dropped, so no two
examples share the same text. The ``group`` field (family + variant) lets prepare_data.py hold
out whole phrasing skeletons, so the test set measures generalisation, not memorisation.

An Ollama-based generator with the same output schema lives in generate_synthetic_ollama.py.

Usage: python training/generate_synthetic.py --n 2000 --out data/synthetic/synthetic_offers.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

BIG = [
    ("TCS", "tcs.com"), ("Infosys", "infosys.com"), ("Wipro", "wipro.com"), ("HCLTech", "hcltech.com"),
    ("Tech Mahindra", "techmahindra.com"), ("Cognizant", "cognizant.com"), ("Accenture", "accenture.com"),
    ("Deloitte", "deloitte.com"), ("Amazon", "amazon.com"), ("Flipkart", "flipkart.com"),
    ("Capgemini", "capgemini.com"), ("Zomato", "zomato.com"), ("Swiggy", "swiggy.in"),
    ("Paytm", "paytm.com"), ("Airtel", "airtel.com"), ("Genpact", "genpact.com"), ("Meesho", "meesho.com"),
    ("Myntra", "myntra.com"), ("IBM", "ibm.com"), ("KPMG", "kpmg.com"),
]
SMALL = [
    ("Nirmaan Analytics Pvt Ltd", "nirmaananalytics.in"), ("Kestrel Softlabs", "kestrelsoftlabs.com"),
    ("Saffron Grid Technologies", "saffrongrid.io"), ("Banyan Health Pvt Ltd", "banyanhealth.in"),
    ("Udaan Logistics", "udaanlogistics.co.in"), ("Peepal Learning", "peepallearning.com"),
    ("Tarang Media LLP", "tarangmedia.in"), ("Chakra Robotics", "chakrarobotics.com"),
    ("Monsoon Studio", "monsoonstudio.in"), ("Aravali Fintech", "aravalifintech.com"),
    ("Neelgiri Foods", "neelgirifoods.com"), ("Lotus Edge Consulting", "lotusedge.co.in"),
    ("Indus Cloudworks", "induscloudworks.com"), ("Kaveri Labs", "kaverilabs.ai"),
]
ROLES_ENTRY = ["Data Entry Executive", "Customer Support Associate", "Software Engineer Trainee",
               "Graduate Engineer Trainee", "Marketing Intern", "HR Intern", "Content Writing Intern",
               "Back Office Executive", "Python Developer Intern", "Business Analyst Intern",
               "Telecaller", "Sales Executive", "Web Development Intern", "Data Analyst Trainee",
               "Graphic Design Intern", "Operations Associate", "Finance Intern", "QA Tester Trainee"]
CITIES = ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Noida", "Gurugram", "Mumbai", "Kolkata",
          "Ahmedabad", "Jaipur", "Kochi", "Indore", "Coimbatore", "Chandigarh", "Bhubaneswar", "Lucknow"]
NAMES = ["Priya", "Rahul", "Ananya", "Arjun", "Sneha", "Vikram", "Kavya", "Rohan", "Meera", "Aditya",
         "Pooja", "Karthik", "Neha", "Siddharth", "Divya", "Imran", "Fatima", "Harpreet", "Lakshmi", "Manoj"]
HR_NAMES = ["Ritu Sharma", "Amit Verma", "Sunita Rao", "Deepak Nair", "Shalini Gupta", "Rajesh Iyer",
            "Nisha Kapoor", "Suresh Menon", "Anjali Desai", "Farhan Qureshi", "Geeta Pillai", "Vivek Joshi"]
FREE = ["gmail.com", "yahoo.com", "outlook.com", "rediffmail.com", "hotmail.com", "yahoo.in"]
UPI_HANDLES = ["ybl", "okaxis", "oksbi", "paytm", "okhdfcbank", "ibl", "axl", "upi", "okicici"]
BAD_TLDS = [".online", ".xyz", ".site", ".live", ".top", ".in.net", "-india.com", "-hr.in", ".co"]
FEE_NAMES = ["registration fee", "training fee", "security deposit", "refundable joining fee",
             "document verification charges", "onboarding fee", "LMS access fee", "certification fee",
             "background verification charges", "processing fee", "ID activation charges",
             "slot booking amount", "refundable caution deposit"]
EQUIP = ["laptop", "ID card", "welcome kit", "training material", "uniform", "SIM card and ID card"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def inr(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


class Ctx:
    def __init__(self, rng: random.Random):
        self.r = rng
        big = rng.random() < 0.6
        self.company, self.domain = rng.choice(BIG if big else SMALL)
        self.role = rng.choice(ROLES_ENTRY)
        self.city = rng.choice(CITIES)
        self.cand = rng.choice(NAMES)
        self.hr = rng.choice(HR_NAMES)
        self.date = f"{rng.randint(1, 28)} {rng.choice(MONTHS)} 2026"
        slug = self.company.lower().split()[0].replace("tech", "tech")
        self.slug = "".join(ch for ch in slug if ch.isalnum())
        self.phone = f"+91 {rng.choice('6789')}{rng.randint(100000000, 999999999)}"

    def pick(self, *opts):
        return self.r.choice(opts)

    def maybe(self, p, s):
        return s if self.r.random() < p else ""

    def free_email(self):
        local = self.pick(f"{self.slug}.hr", f"{self.slug}careers{self.r.randint(1, 99)}",
                          f"hr.{self.slug}.recruitment", f"{self.slug}.talent.team", f"{self.slug}india.jobs",
                          f"recruiter.{self.hr.split()[0].lower()}{self.r.randint(10, 99)}")
        return f"{local}@{self.r.choice(FREE)}"

    def lookalike(self):
        tld = self.r.choice(BAD_TLDS)
        base = self.pick(f"{self.slug}-careers", f"{self.slug}jobs", f"careers-{self.slug}",
                         f"{self.slug}hr", f"{self.slug}-recruit", f"join{self.slug}")
        return base + (tld if tld.startswith((".", "-")) else "." + tld)

    def upi(self):
        return f"{self.pick(self.slug + 'hr', 'hrdesk' + str(self.r.randint(1, 999)), self.hr.split()[0].lower() + str(self.r.randint(10, 99)), 'placementcell' + str(self.r.randint(1, 99)))}@{self.r.choice(UPI_HANDLES)}"

    def fee(self):
        return self.r.choice([499, 799, 999, 1499, 1999, 2499, 2999, 3500, 4999, 5500, 7999, 9999])


def join(lines):
    return "\n".join(line for line in lines if line is not None and line != "").strip()


def shuffled(c: Ctx, items):
    items = [i for i in items if i]
    c.r.shuffle(items)
    return items


# --------------------------------------------------------------------------- #
# Scam families
# --------------------------------------------------------------------------- #

def scam_registration_fee(c: Ctx, v: int) -> str:
    fee = c.fee()
    fee_name = c.r.choice(FEE_NAMES)
    stipend = c.r.choice([25000, 35000, 45000, 60000, 85000, 95000])
    if v == 0:
        return join([
            f"Dear {c.cand},",
            f"Congratulations! You have been shortlisted for the post of {c.role} at {c.company}, {c.city}.",
            c.maybe(0.7, f"Salary: Rs {inr(stipend)} per month + incentives."),
            f"To confirm your seat you need to pay a one-time {fee_name} of Rs {inr(fee)}.",
            c.maybe(0.6, "This amount is fully refundable with your first salary."),
            c.maybe(0.6, f"Kindly complete the payment within {c.r.choice([12, 24, 48])} hours, otherwise the offer will be cancelled."),
            f"Regards,\n{c.hr}\nHR Department, {c.company}",
            c.maybe(0.7, f"Email: {c.free_email()}"),
        ])
    if v == 1:
        return join([
            f"Hello {c.cand}, greetings from {c.company} recruitment team.",
            *shuffled(c, [
                f"Your profile is selected for {c.role} (Work From Home).",
                c.maybe(0.6, "There is no interview, selection is based on your resume."),
                f"Candidates must deposit {fee_name} of ₹{inr(fee)} before the joining date {c.date}.",
                c.maybe(0.5, f"Stipend ₹{inr(stipend)}/month."),
                c.maybe(0.5, "Seats are limited, so hurry."),
            ]),
            c.maybe(0.8, f"Send the payment screenshot to {c.phone} on WhatsApp."),
        ])
    return join([
        f"Subject: Selection for {c.role} - {c.company}",
        f"Dear Candidate,",
        f"We are pleased to inform you that based on the online assessment you are selected for {c.role}.",
        f"As per company policy every selected candidate has to pay {fee_name} INR {inr(fee)} towards {c.pick('training', 'onboarding', 'insurance', 'verification')}.",
        c.maybe(0.5, "Payment can be made through Google Pay / PhonePe / Paytm."),
        c.maybe(0.5, f"Last date to pay is today. Reply to {c.free_email()} once done."),
        f"Team HR, {c.company} Pvt Ltd",
    ])


def scam_equipment(c: Ctx, v: int) -> str:
    item = c.r.choice(EQUIP)
    fee = c.fee()
    if v == 0:
        return join([
            f"Dear {c.cand},",
            f"Welcome to {c.company}! Your appointment as {c.role} is confirmed.",
            f"Before joining you must pay Rs {inr(fee)} for your {item}, which will be couriered to your address.",
            c.maybe(0.6, "The cost will be reimbursed after 3 months of service."),
            c.maybe(0.7, f"UPI: {c.upi()}"),
            c.maybe(0.5, f"Joining date: {c.date}. Do this immediately to block your slot."),
            f"{c.hr}, Talent Acquisition",
        ])
    return join([
        f"{c.company} | Work From Home Opportunity",
        f"Hi {c.cand}, you are selected as {c.role}.",
        *shuffled(c, [
            f"Company will provide a {c.pick('laptop', 'tablet', 'work kit')} but a refundable {item} charge of ₹{inr(fee)} is applicable.",
            c.maybe(0.6, "No interview needed."),
            c.maybe(0.6, f"Pay via PhonePe to {c.phone} and share the screenshot."),
            c.maybe(0.4, f"Contact us only on WhatsApp {c.phone}."),
        ]),
    ])


def scam_task(c: Ctx, v: int) -> str:
    per = c.r.choice([50, 100, 150, 200, 250])
    daily = c.r.choice([1500, 2000, 3000, 4500, 5000, 8000])
    handle = f"t.me/{c.pick('hr', 'task', 'earn', 'job')}{c.pick('_desk', 'mentor', 'team', 'india')}{c.r.randint(10, 999)}"
    if v == 0:
        return join([
            f"Hi, I am {c.hr.split()[0]} from {c.company}.",
            f"We are hiring part-time staff. Simple work: like YouTube videos and earn ₹{per} per task.",
            f"You can easily earn ₹{inr(daily)} daily from home.",
            c.maybe(0.7, f"Interested? Message our HR on Telegram: {handle}"),
            c.maybe(0.5, "Students and housewives can also apply."),
        ])
    if v == 1:
        return join([
            f"PART TIME JOB ALERT - {c.company} Partner Program",
            f"Rate hotels and products on Google Maps and get paid instantly.",
            *shuffled(c, [
                f"Earn Rs {inr(daily)} per day, payment same day.",
                c.maybe(0.6, "After 3 free tasks you can unlock VIP tasks with higher commission."),
                c.maybe(0.6, "For prepaid tasks you deposit a small amount and get it back with 30% profit."),
                f"Join: {handle}",
            ]),
        ])
    return join([
        f"Hello dear, are you looking for a job?",
        f"{c.company} digital marketing team needs people to follow Instagram pages and subscribe to channels.",
        f"Salary ₹{inr(daily)}/day, no experience required, work from home.",
        c.maybe(0.7, f"WhatsApp me on {c.phone} for details."),
    ])


def scam_fake_offer_letter(c: Ctx, v: int) -> str:
    ctc = c.r.choice([7.5, 9.6, 12, 14.4, 18, 22, 28])
    fee = c.fee()
    site = c.lookalike()
    lines = [
        f"{c.company.upper()} LIMITED",
        f"OFFER OF APPOINTMENT",
        f"Ref: {c.slug.upper()}/HR/{c.r.randint(1000, 9999)}/2026",
        f"Date: {c.date}",
        f"Dear {c.cand},",
        f"With reference to your application and the interview held online, we are pleased to offer you the position of {c.role} at our {c.city} office.",
        f"Your annual CTC will be INR {ctc} LPA.",
    ]
    if v == 0:
        lines += [
            f"You are required to complete document verification at https://{site}/verify and pay the refundable background verification charges of Rs {inr(fee)}.",
            c.maybe(0.6, f"Failure to complete within 48 hours will lead to cancellation of this offer."),
            f"Yours sincerely,\n{c.hr}\nSr. Manager - HR",
            c.maybe(0.6, f"hr@{site}"),
        ]
    else:
        lines += [
            f"Please send scanned copies of your Aadhaar card, PAN card and bank passbook to {c.free_email()} to process your joining.",
            c.maybe(0.6, f"A refundable security deposit of ₹{inr(fee)} is required for the {c.r.choice(EQUIP)}."),
            c.maybe(0.5, "Kindly treat this as urgent."),
            f"For {c.company} Limited\n{c.hr}",
        ]
    return join(lines)


def scam_telegram_recruiter(c: Ctx, v: int) -> str:
    stipend = c.r.choice([30000, 45000, 65000, 90000, 120000])
    handle = f"@{c.slug}_hr_{c.r.randint(10, 999)}"
    if v == 0:
        return join([
            f"Hey {c.cand}! Saw your profile on Naukri.",
            f"{c.company} is hiring for {c.role}, remote, ₹{inr(stipend)} per month.",
            "Freshers welcome. Direct joining, no interview.",
            f"Please contact me on Telegram {handle} for the next step.",
            c.maybe(0.4, "Reply fast, only 5 seats left."),
        ])
    return join([
        f"Greetings from {c.company} HR.",
        f"We found your resume suitable for {c.role}.",
        f"All further communication will be on WhatsApp only. Save this number: {c.phone}",
        c.maybe(0.6, f"Package: {c.r.choice([12, 15, 18, 24])} LPA for freshers."),
        c.maybe(0.6, "You will need to pay a small amount for the training kit once you join the group."),
    ])


def scam_data_entry(c: Ctx, v: int) -> str:
    daily = c.r.choice([1200, 1800, 2500, 3500])
    fee = c.fee()
    return join([
        f"URGENT REQUIREMENT - Data Entry / Typing Work",
        f"Company: {c.company} (Work From Home)",
        *shuffled(c, [
            f"Earn ₹{inr(daily)} per day, 2 to 3 hours work.",
            "Qualification: 10th pass / 12th pass / any graduate. No experience needed.",
            f"One time registration of Rs {inr(fee)} for ID and software.",
            c.maybe(0.6, f"Pay to UPI {c.upi()} and send screenshot."),
            c.maybe(0.5, "No interview, direct joining."),
        ]),
        c.maybe(0.7, f"Call / WhatsApp: {c.phone}"),
    ])


def scam_internship_cert(c: Ctx, v: int) -> str:
    fee = c.r.choice([499, 999, 1499, 1999, 2499, 2999])
    return join([
        f"Dear {c.cand},",
        f"Congratulations on being selected for the {c.role} virtual internship with {c.company}!",
        f"This is a {c.r.choice([1, 2, 3])}-month program with an internship certificate and letter of recommendation.",
        f"To activate your internship portal please pay the {c.pick('certification fee', 'LMS access fee', 'enrolment fee', 'ID activation charges')} of ₹{inr(fee)}.",
        c.maybe(0.6, f"Pay here: {c.pick('rzp.io/l/', 'razorpay.me/@', 'imjo.in/')}{c.slug}{c.r.randint(10, 99)}"),
        c.maybe(0.5, f"Offer valid till {c.pick('tonight', 'end of day', 'today only')}."),
        c.maybe(0.5, f"Join the WhatsApp group: chat.whatsapp.com/{c.slug.capitalize()}{c.r.randint(1000, 9999)}"),
    ])


def scam_subtle(c: Ctx, v: int) -> str:
    """Scams with few obvious keywords: harder for rules, tests the classifier."""
    if v == 0:
        return join([
            f"Hi {c.cand},",
            f"This is {c.hr} from {c.company}. Your resume has been shortlisted for {c.role}.",
            f"Before we schedule anything we need to confirm your identity. Please share your Aadhaar number and bank account number on this chat.",
            f"Once verified, the offer letter will be issued the same day.",
        ])
    if v == 1:
        return join([
            f"Dear applicant, thank you for applying to {c.company}.",
            f"Your application moved to the final stage. A {c.pick('training', 'joining', 'laptop')} amount of ₹{inr(c.fee())} needs to be cleared to receive your joining letter.",
            f"The amount will be adjusted in your first month salary.",
            f"Reach me at {c.free_email()}.",
        ])
    return join([
        f"Hello, {c.company} is expanding in {c.city}.",
        f"We are offering {c.role} roles with a starting salary of ₹{inr(c.r.choice([90000, 110000, 140000]))} per month for freshers.",
        f"Selection is done directly through this message. Kindly reply with your full name, date of birth and PAN.",
        c.maybe(0.5, f"Visit {c.lookalike()} for more information."),
    ])


SCAM_FAMILIES = {
    "scam_registration_fee": (scam_registration_fee, 3),
    "scam_equipment": (scam_equipment, 2),
    "scam_task": (scam_task, 3),
    "scam_fake_offer_letter": (scam_fake_offer_letter, 2),
    "scam_telegram_recruiter": (scam_telegram_recruiter, 2),
    "scam_data_entry": (scam_data_entry, 1),
    "scam_internship_cert": (scam_internship_cert, 1),
    "scam_subtle": (scam_subtle, 3),
}

# --------------------------------------------------------------------------- #
# Genuine families (including hard negatives that share surface features)
# --------------------------------------------------------------------------- #


def genuine_offer_letter(c: Ctx, v: int) -> str:
    ctc = c.r.choice([3.2, 3.6, 4.0, 4.5, 5.5, 6.5, 7.0, 8.5])
    return join([
        f"{c.company}",
        f"Offer of Employment",
        f"Date: {c.date}",
        f"Dear {c.cand},",
        f"Following your interviews with our {c.pick('engineering', 'operations', 'analytics', 'product')} team, we are pleased to offer you the role of {c.role} based in {c.city}.",
        f"Your annual cost to company will be INR {ctc} lakh, as detailed in Annexure A.",
        c.maybe(0.7, f"Your expected date of joining is {c.date}. Please carry original educational documents for verification on your first day."),
        c.maybe(0.6, f"{c.company} does not charge any fee at any stage of the recruitment process. Report any such request to the HR team."),
        f"Please confirm your acceptance by signing this letter through the candidate portal at careers.{c.domain} within 7 days.",
        f"Warm regards,\n{c.hr}\nTalent Acquisition, {c.company}\n{c.hr.split()[0].lower()}.{c.hr.split()[1].lower()}@{c.domain}",
    ])


def genuine_interview_invite(c: Ctx, v: int) -> str:
    if v == 0:
        return join([
            f"Subject: Interview invitation - {c.role}, {c.company}",
            f"Hi {c.cand},",
            f"Thank you for applying for the {c.role} position. We would like to invite you to a {c.pick('45-minute video', 'technical', 'first-round', 'case study')} interview.",
            f"Please pick a slot that suits you using the scheduling link on careers.{c.domain}.",
            c.maybe(0.6, "The interview will cover your projects, a short problem-solving exercise and your questions for us."),
            c.maybe(0.4, "There is no cost to you at any stage."),
            f"Best,\n{c.hr}\nRecruiting, {c.company}\nrecruiting@{c.domain}",
        ])
    return join([
        f"Hello {c.cand}, this is {c.hr} from the {c.company} campus hiring team.",
        f"Your college placement cell has shared your profile for the {c.role} drive on {c.date}.",
        f"The process has an online aptitude test followed by technical and HR interviews.",
        c.maybe(0.6, f"I'm messaging on WhatsApp only to share the schedule; the official invite has been sent from @{c.domain}."),
        "Please confirm your attendance by replying to the email.",
    ])


def genuine_internship(c: Ctx, v: int) -> str:
    stipend = c.r.choice([8000, 10000, 12000, 15000, 20000, 25000, 30000, 40000])
    return join([
        f"Dear {c.cand},",
        f"We are happy to offer you a {c.r.choice([2, 3, 6])}-month internship as {c.role} with {c.company}, starting {c.date}.",
        f"You will receive a monthly stipend of ₹{inr(stipend)}, paid to your bank account at the end of each month.",
        c.maybe(0.7, f"You will work with our {c.pick('data', 'design', 'marketing', 'platform')} team in {c.city} and be assigned a mentor."),
        c.maybe(0.6, "A laptop will be issued to you by the IT team on day one."),
        f"Please reply to this email to accept the offer. For any questions contact internships@{c.domain}.",
        f"Regards,\n{c.hr}, {c.company}",
    ])


def genuine_job_post(c: Ctx, v: int) -> str:
    lo = c.r.choice([3, 4, 5, 6])
    return join([
        f"{c.role} | {c.company} | {c.city}",
        f"About us: {c.company} builds {c.pick('software for logistics companies', 'payments infrastructure', 'learning tools for schools', 'analytics products for retailers', 'healthcare records systems')}.",
        "Responsibilities:",
        f"- {c.pick('Work with senior engineers on production features', 'Handle customer queries over email and chat', 'Prepare weekly reports for the operations team', 'Write and test code in Python and SQL')}",
        f"- {c.pick('Participate in code reviews', 'Document processes', 'Coordinate with vendors', 'Improve internal dashboards')}",
        "Requirements: Graduate in any discipline, good communication, willingness to learn.",
        f"Compensation: INR {lo}-{lo + c.r.choice([1, 2, 3])} LPA depending on interview performance.",
        c.maybe(0.5, "Urgent hiring: we are looking to close this role this month."),
        f"Apply at careers.{c.domain}. Selection: online test, two interviews.",
    ])


def genuine_hard_negative(c: Ctx, v: int) -> str:
    """Genuine messages that mention fees, WhatsApp, or high pay in a non-scam way."""
    if v == 0:
        return join([
            f"Beware of fraud: {c.company} never asks candidates to pay any registration fee, security deposit or charge for a laptop.",
            f"All official communication comes from an @{c.domain} email address.",
            f"Hi {c.cand}, your interview for {c.role} is confirmed for {c.date} at our {c.city} office.",
            f"Please bring a government ID. Contact {c.hr} at {c.hr.split()[0].lower()}@{c.domain} if you need to reschedule.",
        ])
    if v == 1:
        return join([
            f"Hi {c.cand}, {c.hr} here from {c.company}.",
            f"Following up on yesterday's panel interview for the {c.role} role: the team would like to move forward.",
            f"I'll send the formal offer from my {c.domain} email today. Feel free to WhatsApp me on {c.phone} if you have questions about the offer.",
            f"Please review it and let me know your decision within a week.",
        ])
    return join([
        f"Dear {c.cand},",
        f"After three rounds of interviews, we are delighted to offer you the position of Senior Software Engineer at {c.company}, {c.city}.",
        f"Your total compensation is INR {c.r.choice([28, 32, 38, 45])} LPA including a joining bonus, as per the attached breakdown.",
        f"Background verification will be done by our partner agency at no cost to you.",
        f"Please accept the offer on the portal at careers.{c.domain}.",
        f"Regards,\n{c.hr}, HR Business Partner",
    ])


def genuine_startup(c: Ctx, v: int) -> str:
    stipend = c.r.choice([7000, 10000, 12000, 15000])
    return join([
        f"Hi {c.cand}, thanks for the call today!",
        f"I'm the co-founder of {c.company}, a {c.r.choice([6, 9, 12, 20])}-person team in {c.city}.",
        f"As discussed, we'd like to offer you the {c.role} position for 3 months with a stipend of Rs {inr(stipend)} per month.",
        "You'll work directly with me on real projects, and we review performance after 6 weeks.",
        c.maybe(0.6, f"Our office is in {c.city}; hybrid is fine after the first two weeks."),
        f"I'll email the offer letter and NDA from founders@{c.domain}. Let me know if you have any questions.",
    ])


def genuine_short_email(c: Ctx, v: int) -> str:
    """Short, everyday recruiter emails - the most common genuine messages people receive."""
    first = c.hr.split()[0]
    if v == 0:
        return join([
            f"Subject: Next steps for your {c.role} application",
            f"Hi {c.cand},",
            f"Thanks for your time on the call. You've cleared the first round at {c.company}.",
            f"The next round is a {c.pick('technical discussion', 'case study presentation', 'panel interview', 'coding exercise')} with the hiring manager on {c.date}.",
            c.maybe(0.6, "A calendar invite with the meeting link will follow from our recruiting system."),
            f"Thanks,\n{first}\n{c.company} Talent Team",
        ])
    if v == 1:
        return join([
            f"Subject: Documents for joining - {c.company}",
            f"Dear {c.cand},",
            f"Welcome aboard! Ahead of your joining on {c.date}, please upload your degree certificate, last payslip (if any) and a government ID to the onboarding portal at onboarding.{c.domain}.",
            "Your laptop and ID card will be handed over by the IT and admin teams on your first day.",
            c.maybe(0.5, f"Your first week will be at our {c.city} office for orientation."),
            f"Regards,\n{c.hr}\nPeople Operations",
        ])
    if v == 2:
        return join([
            f"Subject: Update on your application - {c.role}",
            f"Hi {c.cand},",
            f"Thank you for interviewing with {c.company}. After careful consideration, we have decided to move forward with other candidates for this role.",
            "We were impressed by your projects and will keep your profile for future openings.",
            f"Best wishes,\n{c.hr}",
        ])
    return join([
        f"Hi {c.cand}, this is {c.hr} from {c.company}.",
        f"I came across your profile on LinkedIn and think you could be a good fit for our {c.role} opening in {c.city}.",
        f"If you're interested, you can apply at careers.{c.domain} and I'll make sure the hiring team sees it.",
        c.maybe(0.6, "The process is two interviews and a short take-home task."),
        f"You can also reach me at {first.lower()}@{c.domain}.",
    ])


def scam_short_hook(c: Ctx, v: int) -> str:
    """Short first-contact messages that lead into a scam."""
    if v == 0:
        return join([
            f"Subject: Job offer - {c.role}",
            f"Hi {c.cand},",
            f"Your CV has been selected by {c.company} for a {c.role} post. Salary ₹{inr(c.r.choice([45000, 60000, 75000]))} per month, work from home, freshers can apply.",
            f"To proceed, kindly contact our HR manager on WhatsApp at {c.phone}.",
            f"Regards,\n{c.hr}",
        ])
    return join([
        f"Subject: Interview shortlisted - {c.company}",
        f"Dear {c.cand},",
        f"You are shortlisted for an online interview for {c.role}.",
        f"Please download the {c.pick('Teams', 'interview', 'assessment')} app from {c.pick('bit.ly/', 'tinyurl.com/', 'cutt.ly/')}{c.slug}{c.r.randint(10, 99)} and complete your profile with bank details for salary account creation.",
        f"Regards,\n{c.hr}, HR",
    ])


GENUINE_FAMILIES = {
    "genuine_offer_letter": (genuine_offer_letter, 1),
    "genuine_interview_invite": (genuine_interview_invite, 2),
    "genuine_internship": (genuine_internship, 1),
    "genuine_job_post": (genuine_job_post, 1),
    "genuine_hard_negative": (genuine_hard_negative, 3),
    "genuine_startup": (genuine_startup, 1),
    "genuine_short_email": (genuine_short_email, 4),
}
SCAM_FAMILIES["scam_short_hook"] = (scam_short_hook, 2)

CHANNELS = {"scam_task": "whatsapp", "scam_telegram_recruiter": "telegram", "scam_data_entry": "whatsapp",
            "scam_fake_offer_letter": "offer_letter", "genuine_offer_letter": "offer_letter",
            "genuine_job_post": "job_post", "genuine_startup": "email"}


def generate(n: int, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows, seen = [], set()
    groups = [(1, name, fn, v) for name, (fn, k) in SCAM_FAMILIES.items() for v in range(k)]
    groups += [(0, name, fn, v) for name, (fn, k) in GENUINE_FAMILIES.items() for v in range(k)]
    scams = [g for g in groups if g[0] == 1]
    genuine = [g for g in groups if g[0] == 0]
    attempts = 0
    while len(rows) < n and attempts < n * 20:
        attempts += 1
        label = 1 if len(rows) % 2 == 0 else 0
        _, name, fn, v = rng.choice(scams if label else genuine)
        c = Ctx(random.Random(rng.random()))
        text = fn(c, v)
        if rng.random() < 0.15:
            text = text.replace("\n", " ")  # flattened, like a forwarded WhatsApp message
        key = " ".join(text.lower().split())
        if key in seen:
            continue
        seen.add(key)
        rows.append({"text": text, "label": label, "source": "synthetic_template", "family": name,
                     "group": f"{name}#v{v}", "channel": CHANNELS.get(name, "email")})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data/synthetic/synthetic_offers.jsonl")
    a = ap.parse_args()
    rows = generate(a.n, a.seed)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} examples to {out} "
          f"({sum(r['label'] for r in rows)} scam / {sum(1 - r['label'] for r in rows)} genuine)")


if __name__ == "__main__":
    main()
