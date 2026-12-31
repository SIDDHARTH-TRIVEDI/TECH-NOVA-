"""Loads the fictional demo scenario. Everything it creates is marked as demo data.

Domains use reserved endings (.example, .test) and addresses use documentation ranges, so nothing here can
point to a real system. No organization, person or event is real.
"""

import io
import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from . import crypto
from .ai import engine
from .ai import indicators as ioc
from .audit import audit
from .config import settings
from .models import (
    AuditLog, Base, Campaign, ChainContract, ChainEntry, ChainTransaction, DevLedgerBlock, Evidence, Incident, Investigation, KnownVulnerability,
    LabCopy, Organization, ResponseTask, Role, SharedIntel, SystemSetting, ThreatAnalysis, User, UserWallet, WalletChallenge, now,
)
from .permissions import PERMISSIONS, ROLES
from .routers import intel, investigations, rooms
from .security import hash_password
from .services import correlation, early_warning, evidence, incidents, pdf

logger = logging.getLogger(__name__)

ORGS = {
    "command": ("National Cyber Coordination Centre", "government", "Delhi", "New Delhi"),
    "police": ("Western Region Cyber Crime Unit", "police", "Gujarat", "Gandhinagar"),
    "lab": ("Sentinel Forensic Laboratory", "forensic_lab", "Gujarat", "Gandhinagar"),
    "bank": ("Gujarat National Cooperative Bank", "bank", "Gujarat", "Ahmedabad"),
    "health": ("Western Health Network", "hospital", "Gujarat", "Vadodara"),
    "campus": ("Gujarat Academic Technology Institute", "education", "Gujarat", "Gandhinagar"),
    "court": ("Demo Court Review Office", "judiciary", "Gujarat", "Ahmedabad"),
    "retail": ("Sahyadri Retail Group", "private", "Maharashtra", "Pune"),
    "power": ("Deccan Grid Services", "private", "Telangana", "Hyderabad"),
}
USERS = [
    ("admin", "Ananya Rao", "Command Centre Administrator", "admin", "command"),
    ("police", "Vikram Desai", "Lead Investigator", "police", "police"),
    ("forensic", "Dr. Meera Iyer", "Senior Forensic Examiner", "forensic", "lab"),
    ("officer", "Rahul Shah", "Chief Information Security Officer", "org_officer", "bank"),
    ("legal", "Farah Khan", "Legal Reviewer", "legal", "court"),
    ("analyst", "Kabir Nair", "Threat Intelligence Analyst", "analyst", "command"),
    ("hospital", "Neha Joshi", "IT Security Officer", "org_officer", "health"),
    ("campus", "Arjun Patel", "Network Security Officer", "org_officer", "campus"),
    ("retail", "Ishita Kulkarni", "Security Manager", "org_officer", "retail"),
    ("power", "Sameer Reddy", "Operations Security Lead", "org_officer", "power"),
    ("police2", "Priya Menon", "Investigator", "police", "police"),
    ("forensic2", "Sanjay Bose", "Digital Evidence Examiner", "forensic", "lab"),
]
DOMAIN, MAIL_DOMAIN = "secure-kyc-update.example", "paper-lantern-mail.example"
IP, HASH = "203.0.113.45", "9f2c4a7e61d80b35fa4c1e9027bd6838e5517fc0a2d94be6733c08d1f6ab25e4"
KYC = "asked them to verify KYC details or lose access within 24 hours. The link led to a copied sign-in page"

# key, days ago, organization, category, severity, state, city, status, visibility, title, description
INCIDENTS = [
    ("bank", 6, "bank", "phishing", "high", "Gujarat", "Ahmedabad", "investigating", "investigators", "Customers sent to a fake KYC page",
     f"Customers received an email that {KYC} at https://{DOMAIN}/login/verify hosted on {IP}. Eleven customers entered their details. Sender: notice@{MAIL_DOMAIN}"),
    ("health", 5, "health", "phishing", "critical", "Gujarat", "Vadodara", "investigating", "investigators", "Staff mailbox taken over after KYC email",
     f"Staff received an email that {KYC} at https://{DOMAIN}/staff. One mailbox was compromised and sent the attachment kyc-form.html with SHA-256 {HASH}."),
    ("campus", 4, "campus", "phishing", "medium", "Gujarat", "Gandhinagar", "open", "shared", "Students targeted by scholarship KYC email",
     f"Students received an email from notice@{MAIL_DOMAIN} that {KYC}. The attachment had SHA-256 {HASH}. No confirmed losses."),
    ("retail", 2, "retail", "financial_fraud", "high", "Maharashtra", "Pune", "open", "investigators", "Refund scam using the same server",
     f"Shoppers were told to send a processing fee to refunds@demoupi. The page was hosted on {IP}. Three unauthorized transactions were reported."),
    ("ransom1", 12, "power", "ransomware", "critical", "Telangana", "Hyderabad", "contained", "investigators", "Engineering workstations encrypted",
     "Files were encrypted overnight and a ransom note appeared on six workstations. Backups were offline and are clean. A connection to 198.51.100.23 was seen."),
    ("ransom2", 3, "retail", "ransomware", "high", "Maharashtra", "Mumbai", "investigating", "investigators", "Point-of-sale server locked",
     "A ransom note was found on a store server. The machine had contacted 198.51.100.23 shortly before files were encrypted."),
    ("breach1", 9, "health", "data_breach", "high", "Gujarat", "Surat", "investigating", "investigators", "Appointment records exposed",
     "A misconfigured storage folder exposed records of appointments for about two days. Access logs show downloads from an unknown address."),
    ("malware1", 1, "campus", "malware", "medium", "Gujarat", "Rajkot", "open", "shared", "Infostealer found on a laboratory PC",
     "Malware on a shared PC was beaconing to update-check.test. The file hash is 4d1f8a02c96be7350ab1fd2c88e04971."),
    ("ddos1", 7, "power", "ddos", "medium", "Tamil Nadu", "Chennai", "resolved", "shared", "Customer portal overwhelmed",
     "A traffic flood made the customer portal unavailable for 40 minutes until upstream filtering was turned on."),
    ("account1", 2, "bank", "account_compromise", "medium", "Karnataka", "Bengaluru", "investigating", "investigators", "Unusual administrator sign-ins",
     "Impossible travel was detected on an administrator account after many failed logins. Sessions were ended."),
    ("fraud1", 15, "bank", "financial_fraud", "medium", "Rajasthan", "Jaipur", "resolved", "investigators", "SIM swap used to move money",
     "A SIM swap let a criminal approve fraudulent transfers from one account. Part of the money was held by the receiving bank."),
    ("phish2", 18, "retail", "phishing", "low", "Delhi", "New Delhi", "closed", "shared", "Gift card email to staff",
     "Two employees received an email asking for gift card codes in the name of a director. Nobody replied."),
    ("malware2", 21, "power", "malware", "high", "Odisha", "Bhubaneswar", "resolved", "investigators", "Malicious macro in a tender document",
     "A tender document contained a macro that tried to run PowerShell. Endpoint protection stopped it."),
    ("breach2", 24, "retail", "data_breach", "medium", "West Bengal", "Kolkata", "resolved", "investigators", "Loyalty data offered for sale",
     "A sample of loyalty programme records was offered for sale online. The records were from an old test system."),
    ("ddos2", 1, "bank", "ddos", "high", "Uttar Pradesh", "Lucknow", "contained", "investigators", "Mobile banking slowed by traffic flood",
     "A traffic flood slowed the mobile banking service for an hour. Rate limiting was turned on."),
    ("account2", 27, "campus", "account_compromise", "low", "Kerala", "Kochi", "closed", "shared", "Library account reused elsewhere",
     "A reused password allowed an unauthorized login to one library account. The password was reset."),
    ("phish3", 4, "health", "phishing", "medium", "Madhya Pradesh", "Indore", "open", "investigators", "Fake medicine supplier invoice",
     "An invoice from a look-alike supplier domain medi-supp1y.test asked for payment to a new account."),
    ("other1", 20, "health", "other", "low", "Assam", "Guwahati", "closed", "investigators", "Lost encrypted laptop",
     "A laptop with full disk encryption was lost in transit. It was locked remotely."),
    ("malware3", 5, "retail", "malware", "medium", "Punjab", "", "investigating", "investigators", "Payment terminal running unknown software",
     "An unknown program was found on a payment terminal during maintenance. It was removed and kept for analysis."),
    ("fraud2", 6, "campus", "financial_fraud", "low", "Bihar", "Patna", "open", "shared", "Fake admission fee messages",
     "Applicants were asked to pay an admission processing fee to a personal payment ID. Two people paid."),
    ("breach3", 16, "power", "data_breach", "low", "Jammu & Kashmir", "", "closed", "investigators", "Vendor list sent to the wrong address",
     "A vendor contact list was emailed to the wrong recipient, who confirmed deleting it."),
    ("phish4", 26, "bank", "phishing", "medium", "Himachal Pradesh", "", "resolved", "investigators", "Reward points text messages",
     "Customers received text messages about expiring reward points with a link to points-redeem.test. The domain was blocked."),
]
GATEWAY_LOG = f"""DEMO DATA - fictional mail gateway log
time_utc,action,sender,recipient,link
2026-01-12T04:31:07Z,delivered,notice@{MAIL_DOMAIN},customer-0141@mail.test,https://{DOMAIN}/login/verify
2026-01-12T04:31:09Z,delivered,notice@{MAIL_DOMAIN},customer-0142@mail.test,https://{DOMAIN}/login/verify
2026-01-12T04:58:40Z,reported,customer-0142@mail.test,security@bank.test,
2026-01-12T05:06:12Z,blocked,notice@{MAIL_DOMAIN},customer-0977@mail.test,https://{DOMAIN}/login/verify
"""
EML = f"""From: "KYC Department" <notice@{MAIL_DOMAIN}>
To: customer-0141@mail.test
Subject: Final notice: verify your KYC within 24 hours
Message-ID: <demo-0001@{MAIL_DOMAIN}>
X-Demo: DEMO DATA - fictional message
Received: from mail.{MAIL_DOMAIN} ([{IP}])
Content-Type: text/plain; charset=utf-8

Dear Customer,

Your account will be suspended within 24 hours. Verify your KYC details:
https://{DOMAIN}/login/verify
"""


def sync_roles(session: Session) -> None:
    for key, (label, description, _) in ROLES.items():
        session.merge(Role(key=key, label=label, description=description, permissions=sorted(PERMISSIONS[key])))
    session.flush()


def accounts(session: Session) -> tuple[dict, dict]:
    orgs, users = {}, {}
    for key, (name, kind, state, city) in ORGS.items():
        org = session.scalar(select(Organization).where(Organization.name == name)) or Organization(name=name)
        org.kind, org.state, org.city, org.active, org.is_demo = kind, state, city, True, True
        org.contact_email = f"security@{key}.test"
        session.add(org)
        orgs[key] = org
    session.flush()
    shared_hash, created = hash_password(settings.demo_password), now()
    for index, (key, name, title, role, org) in enumerate(USERS):
        email = f"{key}@sentinel.demo"
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user_id = uuid.uuid4()
            public_key, signing_key = crypto.new_signing_key(str(user_id))
            user = User(id=user_id, email=email, public_key=public_key, signing_key=signing_key, created_at=created + timedelta(milliseconds=index))
            session.add(user)
        user.full_name, user.title, user.role, user.org = name, title, role, orgs[org]
        user.password_hash, user.active, user.is_demo = shared_hash, True, True
        user.must_change_password = user.onboarded = False
        users[key] = user
    session.flush()
    return orgs, users


def screenshot() -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (900, 520), "#eef2f6")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 900, 54), fill="#1d3557")
    draw.text((20, 20), f"https://{DOMAIN}/login/verify", fill="white")
    draw.rectangle((270, 120, 630, 430), fill="white", outline="#b9c4cf")
    for y, text in ((150, "Verify your KYC"), (210, "Customer number"), (280, "Password"), (380, "Continue")):
        draw.text((300, y), text, fill="#24323f")
    for y in (230, 300):
        draw.rectangle((300, y, 600, y + 32), outline="#b9c4cf")
    draw.text((250, 470), "DEMO DATA - drawing of a fictional phishing page", fill="#b00020")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def scenario(session: Session, orgs: dict, users: dict) -> None:
    start = now()
    officers = {u.org_id: u for u in users.values() if u.role == "org_officer"}
    campaign = Campaign(name="Paper Lantern (demo)", description="A working name for phishing reports that share a domain, a sender or a file. "
                        "It groups similar reports. It does not identify an attacker.")
    session.add(campaign)
    made: dict[str, Incident] = {}
    for key, days, org, category, severity, state, city, status, visibility, title, text in sorted(INCIDENTS, key=lambda i: -i[1]):
        at = start - timedelta(days=days, hours=(len(made) * 5) % 20)
        incident = incidents.create(session, officers[orgs[org].id], {
            "title": title, "description": text, "category": category, "severity": severity, "state": state, "city": city,
            "visibility": visibility, "occurred_at": at, "created_at": at + timedelta(hours=1), "status": status,
        }, origin="demo", quiet=True)
        if status in ("resolved", "closed"):
            incident.resolved_at = incident.created_at + timedelta(hours=14 + 9 * (len(made) % 7))
        made[key] = incident
    for key in ("bank", "health", "campus"):
        made[key].campaign = campaign
    for incident in made.values():
        tasks = session.scalars(select(ResponseTask).where(ResponseTask.incident_id == incident.id)).all()
        finished = {"open": 0, "investigating": 0.4, "contained": 0.65, "resolved": 1, "closed": 1}[incident.status]
        for index, task in enumerate(tasks):
            if index < round(len(tasks) * finished):
                task.status, task.completed_by, task.completed_at = "done", incident.reporter, incident.created_at + timedelta(hours=index + 1)
    session.commit()

    police, forensic, legal, officer = users["police"], users["forensic"], users["legal"], users["officer"]
    created = investigations.create(investigations.InvestigationIn(
        title="Coordinated KYC phishing campaign", summary="Three organizations reported similar emails within three days. The reports share a domain, a sender and a file. "
        "This investigation examines whether they are connected. All data is fictional.",
        incident_ids=[made[k].id for k in ("bank", "health", "campus")], member_ids=[forensic.id, legal.id, users["police2"].id],
    ), session, police)
    case = session.get(Investigation, created["id"])
    case.origin, case.status = "demo", "active"
    session.commit()

    collected = start - timedelta(days=3)

    def add(name: str, content: bytes, description: str, source: str, target=case) -> Evidence:
        return evidence.create(session, police, target, io.BytesIO(content), len(content), name, description, source, collected, origin="demo")

    mail = add("phishing-email.eml", EML.encode(), "Original email with full headers, exported by the bank.", "Gujarat National Cooperative Bank mail gateway")
    log = add("mail-gateway.log", GATEWAY_LOG.encode(), "Gateway log covering the delivery window.", "Gujarat National Cooperative Bank mail gateway")
    add("fake-login-page.png", screenshot(), "Picture of the copied sign-in page.", "Taken by the investigator")
    statement = pdf.build("Statement of first response (demo)", "Fictional document for demonstration", [
        ("Statement", "The security officer noticed the first customer report at 10:28 IST and asked for the domain to be blocked at 10:36 IST."),
        ("Actions", ["Blocked the domain at the mail gateway", "Exported the original email", "Informed the cyber crime unit"])], demo=True)
    add("first-response-statement.pdf", statement, "Statement by the bank's security officer.", "Rahul Shah")
    for item in (mail, log):
        transfer = evidence.request_transfer(session, item, police, forensic.id, "Header and log examination")
        evidence.decide_transfer(session, transfer, forensic, "accepted")
        evidence.verify(session, item, forensic)
    report = investigations.write_report(case.id, investigations.ReportIn(
        title="Examination of the phishing email", evidence_id=mail.id,
        methodology="Verified the SHA-256 hash before and after examination. Read the message headers on an isolated workstation. Compared indicators with other reports on the platform.",
        findings=f"The message came from {IP}. The sender domain {MAIL_DOMAIN} also appears in the report by the academic institute. The link points to {DOMAIN}, which the health network reported too.",
        conclusion="The three reports share technical indicators. This supports examining them together. It does not establish who sent the messages.",
    ), session, forensic)
    investigations.finalize(report["id"], session, forensic)
    investigations.add_note(case.id, investigations.NoteIn(kind="observation", text="The link in the hospital report uses a different path on the same domain. Ask the lab to compare both page copies."), session, users["police2"])

    old = investigations.create(investigations.InvestigationIn(
        title="Malicious tender document", summary="A document with a macro was sent to a grid operator. Fictional.", incident_ids=[made["malware2"].id], member_ids=[forensic.id, legal.id],
    ), session, police)
    closed = session.get(Investigation, old["id"])
    closed.origin = "demo"
    session.commit()
    note = add("macro-analysis-notes.txt", b"DEMO DATA\nThe macro attempted to start PowerShell. Endpoint protection stopped it.\n", "Notes on the blocked macro.", "Deccan Grid Services", closed)
    evidence.verify(session, note, forensic)
    investigations.update(closed.id, investigations.InvestigationPatch(
        status="closed", conclusion="The macro was blocked before it ran. No system was affected. The sender could not be identified."), session, police)
    made["malware2"].status = "resolved"  # linking the old case must not reopen it

    created = rooms.open_room(rooms.RoomIn(
        name="Paper Lantern joint response", objective="Stop the campaign, protect affected people and keep the evidence safe.", incident_id=made["health"].id,
        members=[rooms.MemberIn(org_id=orgs["bank"].id, responsibility="Block payments and warn customers"),
                 rooms.MemberIn(org_id=orgs["campus"].id, responsibility="Warn students and collect copies of the email"),
                 rooms.MemberIn(org_id=orgs["lab"].id, responsibility="Examine the email and attachment"),
                 rooms.MemberIn(org_id=orgs["health"].id, responsibility="Contain the compromised mailbox")],
    ), session, police)
    for who, text in ((users["hospital"], "The compromised mailbox is locked. We are checking which messages it sent."),
                      (officer, "The domain is blocked at our gateway. Eleven customers were contacted by phone."),
                      (forensic, "The attachment is a web page that copies form entries. It installs nothing.")):
        rooms.post_update(created["id"], rooms.UpdateIn(text=text), session, who)
    open_tasks = [t for t in session.scalars(select(ResponseTask).where(ResponseTask.incident_id == made["health"].id)) if t.status != "done"]
    for task, key in zip(open_tasks, ("hospital", "hospital", "police", "police2", "police"), strict=False):
        task.assignee, task.org = users[key], users[key].org
    open_tasks[0].status = "in_progress"
    bank_tasks = [t for t in session.scalars(select(ResponseTask).where(ResponseTask.incident_id == made["bank"].id)) if t.status != "done"]
    for task in bank_tasks[:3]:
        task.assignee, task.org = officer, officer.org

    intel.share_intel(intel.IntelIn(
        title="KYC phishing: domain and sender to block", category="phishing", severity="high", tlp="green", scope="all",
        text="An active phishing campaign asks people to verify KYC details. Block the domain and sender below and warn staff. Contact: rahul.shah@bank.test, +91 98765 43210",
        indicators=[DOMAIN, f"notice@{MAIL_DOMAIN}", IP], incident_id=made["bank"].id), session, officer)
    intel.share_intel(intel.IntelIn(
        title="Attachment hash from a compromised mailbox", category="phishing", severity="critical", tlp="amber", scope="selected",
        org_ids=[orgs["bank"].id, orgs["campus"].id, orgs["command"].id], text="A compromised mailbox at Western Health Network sent this attachment. Search for the hash.",
        terms=["Western Health Network"], hide_source=True, indicators=[HASH], incident_id=made["health"].id), session, users["hospital"])
    intel.share_intel(intel.IntelIn(
        title="Address contacted before encryption", category="ransomware", severity="critical", tlp="amber", scope="selected", org_ids=[orgs["retail"].id, orgs["bank"].id],
        text="Six workstations contacted this address shortly before files were encrypted. Block it and search your logs.", indicators=["198.51.100.23"], incident_id=made["ransom1"].id), session, users["power"])
    for item in session.scalars(select(SharedIntel)):
        item.origin = "demo"

    for kind, text in (("email", EML), ("url", f"https://{DOMAIN}/login/verify")):
        found = engine.analyze(text, kind, correlation.sightings(session, ioc.extract(text)))
        session.add(ThreatAnalysis(user_id=users["analyst"].id, input_type=kind, input_text=text, engine=f"{engine.ENGINE} (no AI model)", uses_ai=False, result=found, origin="demo"))
    early_warning.run(session)
    session.commit()


# The blockchain cannot be reset, so what the platform knows about it stays too.
KEEP = {
    Role, Organization, User, AuditLog, SystemSetting, DevLedgerBlock, KnownVulnerability, UserWallet, WalletChallenge, ChainContract, ChainTransaction, ChainEntry,
}


def reset(session: Session, user_id=None) -> dict:
    """Deletes case records and loads the scenario again. Accounts, audit log, settings and ledger stay."""
    files = [*session.scalars(select(Evidence.id)), *session.scalars(select(LabCopy.id))]
    keep = {model.__tablename__ for model in KEEP}
    generated = select(Organization.id).where(Organization.dataset_id.is_not(None))
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in keep:
            session.execute(delete(table))
        elif table is User.__table__:  # organizations made by the Data Lab go together with their dataset
            session.execute(delete(User).where(User.org_id.in_(generated)))
        elif table is Organization.__table__:
            session.execute(delete(Organization).where(Organization.dataset_id.is_not(None)))
    session.execute(update(ChainTransaction).values(link=""))  # the records they belong to are gone
    session.commit()
    session.expunge_all()
    for key in files:
        crypto.discard(str(key))
    scenario(session, *accounts(session))
    audit(session, session.get(User, user_id) if user_id else None, "demo.reset", detail=f"Removed {len(files)} stored files and loaded the demo scenario", label="System")
    session.commit()
    return {"ok": True, "removed_files": len(files)}


def prepare(session: Session) -> None:
    """Runs at start: roles always, demo data only in demo mode and only into an empty system."""
    sync_roles(session)
    session.commit()
    if settings.demo_mode and session.scalar(select(User.id).limit(1)) is None:
        logger.info("Loading the demo scenario")
        reset(session)
