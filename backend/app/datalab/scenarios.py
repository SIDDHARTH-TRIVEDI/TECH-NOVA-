"""Four complete stories with a fixed seed. Each becomes real records in every part of the platform."""

import hashlib
import random
from datetime import timedelta

from . import content, files
from .generator import anchor

SEED = 2027


def org(key: str, name: str, kind: str, city: str, state: str, risk: str) -> dict:
    _, department, contact, factors = content.KINDS[kind]
    return {"key": key, "name": name, "kind": kind, "city": city, "state": state,
            "profile": {"department": department, "contact_role": contact, "risk_level": risk, "risk_factors": factors}}


BANK = org("bank", "Western National Bank", "bank", "Navapura", "Gujarat", "high")
HOSPITAL = org("hospital", "CityCare Hospital", "hospital", "Amberwadi", "Maharashtra", "high")
CAMPUS = org("campus", "Narmada Valley Technical University", "education", "Bhavanpur", "Madhya Pradesh", "elevated")
LOGISTICS = org("logistics", "Tarindra Logistics", "private", "Selvakot", "Tamil Nadu", "elevated")


def story(end, orgs: list[dict], reports: list[tuple], **rest) -> dict:
    """reports: key, organization, hours before the end, title, description, category, severity, status"""
    incidents = [{
        "key": key, "org": owner, "title": title, "description": text, "category": category, "severity": severity, "status": status,
        "occurred_at": end - timedelta(hours=hours), "created_at": end - timedelta(hours=hours - 1), "resolved_after": timedelta(hours=20), "values": {},
    } for key, owner, hours, title, text, category, severity, status in reports]
    return {"orgs": orgs, "incidents": sorted(incidents, key=lambda i: i["occurred_at"]), "campaign": None, "investigations": []} | rest


def evidence(end, rng: random.Random, hours: float, kinds: tuple[str, ...], **case) -> list:
    case["at"] = end - timedelta(hours=hours)
    return [(files.make(kind, case, rng), case["at"]) for kind in kinds]


def phishing(end) -> dict:
    rng = random.Random(SEED)
    domain, sender, ip, token = "benefit-claim-orchid.example", "hr-desk@copper-lantern-post.example", "203.0.113.87", "scenario-a-attachment"
    url = f"https://{domain}/claim/sign-in"
    digest = hashlib.sha256(content.harmless_file(token)).hexdigest()
    body = f"Dear colleague,\n\nYour benefit payment is waiting. Verify your password within 24 hours or the claim is cancelled:\n{url}\n\nForm attached.\nHR Service Desk\n"
    title = "Benefit message asks staff for their password"
    text = f"62 employees received a message about a benefit payment from {sender}. The button opened {url}, a copy of the bank's sign-in page. Four people entered a password. The attached form has the SHA-256 {digest}."
    files_a = evidence(end, rng, 52, ("email", "log", "attachment", "metadata", "report"), sender=sender, url=url, ip=ip, token=token, host="MAIL-GW-01", org=BANK["name"],
                       title=title, description=text, account="payments-12", subject="Your benefit payment is waiting", body=body)
    return story(end, [BANK, HOSPITAL, CAMPUS], [
        ("bank", "bank", 52, title, text, "phishing", "high", "investigating"),
        ("hospital", "hospital", 46, "Nurses report an HR email with a form", f"The ward office forwarded an HR email that nobody in HR had written. It came from {sender}. Two nurses saved the attached form, SHA-256 {digest}, and one opened it on a shared computer.", "phishing", "high", "investigating"),
        ("campus", "campus", 41, "Students sent to a copied campus login", f"Eleven students asked the help desk whether the benefit portal at {url} is genuine. It is not. The page collected user names and passwords and answered from {ip}.", "phishing", "medium", "open"),
        ("mailbox", "hospital", 30, "Hospital mailbox used to send the same message on", f"After the form was opened, the mailbox ward-office-04 sent 140 copies of the benefit message to partner clinics. The session came from {ip}. The account is locked and the copies are being recalled.", "account_compromise", "critical", "investigating"),
        ("customers", "bank", 22, "Customers call about a benefit refund", f"The call centre logged nine calls in one hour. Callers had been told to claim a refund at {domain} and to have a one-time code ready. One customer read out a code, and the card was blocked in time.", "phishing", "high", "open"),
    ], campaign=("Copper Orchid", "A working name for reports that share a domain, a sender, an address and a file. It groups similar reports. It does not identify an attacker."),
        investigations=[{
            "title": "Coordinated benefit phishing campaign", "incidents": ["bank", "hospital", "campus", "mailbox"], "files": files_a, "transfer": True,
            "summary": "Three organizations reported the same benefit message within twelve hours. The reports share a domain, a sender, an address and a file. This case examines whether they belong together. All of it is synthetic.",
            "note": "The bank and the hospital name the same attachment hash. That supports looking at the reports together. It does not show who sent them.",
        }],
        analysis=("email", f"From: HR Service Desk <{sender}>\nReply-To: claims@marble-inbox.example\nSubject: Your benefit payment is waiting\n\n{body}"),
        story=["A false benefit message reaches a bank, a hospital and a university.", "The platform finds the domain, sender, address and file they have in common.",
               "The police unit opens one investigation for all of them.", "Five files are encrypted, hashed and recorded.", "Custody moves from the investigator to the forensic expert.",
               "Every report gets a response plan, and the first tasks are finished."])


def breach(end) -> dict:
    rng = random.Random(SEED + 1)
    ip, domain = "198.51.100.61", "record-exchange-cedar.test"
    title = "Patient list exported outside working hours"
    text = f"The reporting account of the appointment system exported 1,840 appointment records at 03:12. The session came from {ip}, which the hospital has never used. The export holds names, dates and departments, but no diagnoses."
    return story(end, [HOSPITAL, LOGISTICS], [
        ("access", "hospital", 80, "Appointment system opened with a supplier account", f"A maintenance account of the software supplier signed in to the appointment system from {ip}. No maintenance was planned. The account opened the user list and the report settings.", "unauthorized_access", "high", "contained"),
        ("export", "hospital", 71, title, text, "data_breach", "critical", "investigating"),
        ("offer", "hospital", 44, "Sample of appointment data shown online", f"A partner sent a screenshot of a page at {domain} that offers hospital appointment data. The five sample rows match the exported report. The page was recorded and not contacted.", "data_breach", "critical", "investigating"),
        ("supplier", "logistics", 38, "Supplier finds the same address in its own log", f"The company that delivers medical supplies checked its log after a warning. The address {ip} had tried its order portal {rng.randint(20, 40)} times without success.", "suspicious_login", "medium", "resolved"),
    ], investigations=[{
        "title": "Export of hospital appointment records", "incidents": ["access", "export", "offer"], "transfer": True,
        "files": evidence(end, rng, 71, ("log", "logins", "metadata", "notes", "report"), ip=ip, host="APPT-DB-02", account="supplier-maintenance", org=HOSPITAL["name"], title=title, description=text, token="scenario-b"),
        "summary": "A supplier account was used to export appointment records, and a sample appeared online. This case records what was taken and when the access began. All of it is synthetic.",
        "note": "The export started 31 seconds after the sign-in. Ask the supplier who can use the maintenance account.",
    }], analysis=("incident", f"{title}. {text} A sample of the data was later offered for sale at {domain}. Possible exposure of personal records after unauthorized access."),
        story=["A supplier account signs in from an unknown address.", "Appointment records are exported at night.", "A sample appears online.", "The supplier finds the same address in its own log.",
               "Logs are preserved as evidence before they rotate."])


def ransomware(end) -> dict:
    rng = random.Random(SEED + 2)
    ip, token = "192.0.2.144", "scenario-c-program"
    digest = hashlib.sha256(content.harmless_file(token)).hexdigest()
    title = "Dispatch computers encrypted overnight"
    text = f"Six dispatch computers showed a ransom note at 06:05 and files were encrypted with the ending .locked. All six had contacted {ip} during the night. The program has the SHA-256 {digest}. Backups were offline and look intact."
    return story(end, [LOGISTICS, BANK], [
        ("entry", "logistics", 36, "Remote support tool installed without a request", f"A remote support tool appeared on the computer DISP-03. Nobody had asked for it. It kept a connection to {ip} open for two hours.", "malware", "high", "contained"),
        ("locked", "logistics", 28, title, text, "ransomware", "critical", "investigating"),
        ("partner", "bank", 20, "Same file stopped at a business partner", f"After a warning from the logistics company, the bank searched its computers. Protection had already stopped the file with SHA-256 {digest} in an email attachment. Nothing was encrypted.", "malware", "medium", "resolved"),
    ], investigations=[{
        "title": "Ransomware at a logistics company", "incidents": ["entry", "locked"], "transfer": True,
        "files": evidence(end, rng, 28, ("log", "attachment", "metadata", "notes", "report"), ip=ip, host="DISP-03", account="dispatch-03", org=LOGISTICS["name"], title=title, description=text, token=token),
        "summary": "Six computers were encrypted after a remote support tool was installed. This case preserves the logs and supports containment and recovery. The events are written text: no file was encrypted and no program was run. All of it is synthetic.",
        "note": "Keep the computers powered on until memory is captured. Restore only from the offline backup, after checking it.",
    }], analysis=("incident", text), story=["A remote support tool is installed without a request.", "Six computers show a ransom note.", "The logs are preserved, and the plan starts with containment.",
                                             "A partner finds the same file and stops it.", "Recovery starts from a checked offline backup."])


def insider(end) -> dict:
    rng = random.Random(SEED + 3)
    ip = "203.0.113.19"
    title = "Research folders copied before a contract ended"
    text = f"In the last week of a contract, the account research-27 copied 412 files from three project folders. The person worked on only one of them. Part of the copy went through a remote session from {ip} at night."
    return story(end, [CAMPUS], [
        ("copy", "campus", 90, title, text, "insider_threat", "high", "investigating"),
        ("login", "campus", 66, "Night sign-in to the same research account", f"The account research-27 signed in at 01:50 from {ip}. The second factor was approved on a new phone. The owner has not yet been asked, so someone else may have used the account.", "suspicious_login", "medium", "open"),
        ("usb", "campus", 60, "Restricted folder copied to removable storage", "The computer LAB-14 recorded a copy of a restricted folder to a USB drive. The folder is approved for the project, but removable storage is not.", "insider_threat", "medium", "open"),
    ], investigations=[{
        "title": "Unusual access to research folders", "incidents": ["copy", "login", "usb"], "transfer": True,
        "files": evidence(end, rng, 90, ("logins", "log", "metadata", "notes"), ip=ip, host="LAB-14", account="research-27", org=CAMPUS["name"], title=title, description=text, token="scenario-d"),
        "summary": "An account copied files outside its project shortly before a contract ended. This case checks what was copied and who used the account. Unusual activity is not proof of intent. All of it is synthetic.",
        "note": "Speak to HR before anyone contacts the person. Check first whether the account was used by someone else.",
    }], analysis=("incident", f"{title}. {text} Possible unauthorized access or data exfiltration, to be confirmed."),
        story=["An account copies files outside its project.", "The same account signs in at night from a new phone.", "A restricted folder is copied to a USB drive.", "The case protects both the data and the person's rights."])


SCENARIOS = {
    "phishing": {"letter": "A", "title": "Coordinated phishing campaign", "about": "Three organizations report the same false benefit message. The platform connects the reports.", "build": phishing, "minutes": 6},
    "breach": {"letter": "B", "title": "Hospital data breach", "about": "A supplier account exports appointment records, and a sample appears online.", "build": breach, "minutes": 5},
    "ransomware": {"letter": "C", "title": "Ransomware incident", "about": "Six computers are encrypted overnight. The case shows evidence, containment and recovery.", "build": ransomware, "minutes": 5},
    "insider": {"letter": "D", "title": "Suspicious insider activity", "about": "Research folders are copied before a contract ends. Unusual activity is not proof of intent.", "build": insider, "minutes": 4},
}


def plan(key: str, until=None) -> dict:
    return SCENARIOS[key]["build"](anchor(until))
