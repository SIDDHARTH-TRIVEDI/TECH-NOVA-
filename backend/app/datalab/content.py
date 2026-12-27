"""The building blocks of generated records. Names are invented, addresses come from ranges reserved for documentation.

Domains end in .example, .test or .invalid (RFC 2606) and IP addresses are 192.0.2.x, 198.51.100.x and
203.0.113.x (RFC 5737), so nothing here can reach a real system.
"""

import hashlib
import random

PLACES = [  # invented towns in real states, so the map works without pointing at a real place
    ("Navapura", "Gujarat"), ("Selvakot", "Tamil Nadu"), ("Rudrapet", "Karnataka"), ("Amberwadi", "Maharashtra"), ("Kesarnagar", "Rajasthan"),
    ("Tarapuri", "Odisha"), ("Lakshmandi", "Punjab"), ("Mirzakot", "Uttar Pradesh"), ("Palashgarh", "West Bengal"), ("Devikonda", "Telangana"),
    ("Suryakhali", "Kerala"), ("Bhavanpur", "Madhya Pradesh"),
]
INVENTED = ["Veltara", "Ambrena", "Korvani", "Tarindra", "Solvanta", "Mirexa", "Dhruvanta", "Palvoria", "Nirvexa", "Saharvi", "Ozentra", "Kavirush",
            "Lumindra", "Yashvera", "Jalvanta", "Ekantra", "Rivoshka", "Harivexa", "Chandrova", "Uttarix"]
# kind: how the name ends, department, contact role, risk factors
KINDS = {
    "bank": ("Cooperative Bank", "Digital Banking Security", "Chief Information Security Officer", ["Online payments", "Large customer base"]),
    "hospital": ("Community Hospital", "Clinical IT", "IT Security Officer", ["Patient records", "Systems that cannot be switched off"]),
    "education": ("Institute of Technology", "Campus Network Services", "Network Security Officer", ["Open network", "Many personal devices"]),
    "private": ("Logistics", "Information Security", "Security Manager", ["Many suppliers", "Remote sites"]),
    "government": ("Civic Services Office", "Citizen Services IT", "Information Security Officer", ["Citizen records", "Public websites"]),
}
RISK_LEVELS = ("moderate", "elevated", "high")

LABELS = {
    "phishing": "Phishing", "ransomware": "Ransomware", "data_breach": "Data breach", "suspicious_login": "Suspicious login", "malware": "Malware detection",
    "unauthorized_access": "Unauthorized access", "account_compromise": "Account compromise", "ddos": "DDoS alert", "insider_threat": "Insider threat",
    "suspicious_network": "Suspicious network activity",
}
# Relative chance of each severity when the person does not choose one.
USUAL_SEVERITY = {
    "phishing": (2, 5, 3, 0), "ransomware": (0, 1, 4, 5), "data_breach": (0, 2, 5, 3), "suspicious_login": (4, 5, 1, 0), "malware": (1, 4, 4, 1),
    "unauthorized_access": (1, 3, 5, 1), "account_compromise": (0, 4, 5, 1), "ddos": (1, 4, 4, 1), "insider_threat": (1, 4, 4, 1), "suspicious_network": (4, 5, 1, 0),
}

# (title, description). Different wording on purpose: the platform links reports that read alike.
STORIES = {
    "phishing": [
        ("Fake {topic} message sent to staff", "{n} employees received a message about {topic}. It came from {sender} and led to {url}, a copy of the staff sign-in page. {few} people opened the link and none reported entering a password."),
        ("Customers asked to confirm details on a copied page", "The help desk took {few} calls about an email that promised a refund. The link in it was {url}. The page asked for a customer number and a one-time code. The sender shown was {sender}."),
        ("Invoice email with a lookalike address", "Accounts payable noticed an invoice from {sender}, which is one letter away from a known supplier. The payment button opened {url}. Nobody paid."),
        ("Shared document invitation leads to a sign-in form", "An invitation to view a shared document reached {n} mailboxes overnight. Opening it showed a sign-in form at {url}. The mail filter let it through because {domain} had no history."),
    ],
    "ransomware": [
        ("Files encrypted on {host}", "At the start of the shift, documents on {host} could not be opened and a note demanded payment. The machine had contacted {ip} during the night. Backups from the previous evening look intact."),
        ("File server locked, note left behind", "Shared folders became unreadable within {few} minutes and the extension .locked was added. The program behind it has the SHA-256 {hash}. {n} people cannot work."),
        ("Encryption stopped on one workstation", "Endpoint protection stopped a program on {host} after it had encrypted {few} folders. It was started by a scheduled task and reported to {domain}. The machine was taken off the network."),
    ],
    "data_breach": [
        ("Export of {n} records from a reporting tool", "A reporting account exported {n} records outside working hours. The session came from {ip}. The records hold names and contact details. Whether a copy left the organization is still being checked."),
        ("Backup folder readable without a password", "A backup folder was reachable from the internet for {few} days. Access logs show {ip} listing its contents twice. The folder was closed within the hour after it was found."),
        ("List of accounts offered on a forum", "A partner pointed out a post offering {n} account records and naming our portal. The seller's page was at {domain}. Sample rows match an old test extract, so the source may be a former supplier."),
    ],
    "suspicious_login": [
        ("Sign-in from an unusual place", "Account {account} signed in from {ip} {few} minutes after a sign-in from the office. The owner says the second one was not theirs. No mail rules were changed."),
        ("Many failed sign-ins, then one success", "The identity system counted {n} failed attempts on {few} accounts from {ip}. One attempt on {account} worked. The session was ended after {few} minutes."),
        ("New device used at night", "A device never seen before opened a session for {account} at 02:40. The address was {ip}. The second factor was approved, and the owner does not remember approving it."),
    ],
    "malware": [
        ("Antivirus alert after opening a tender file", "Protection on {host} blocked a file from a tender document. Its SHA-256 is {hash}. The macro tried to start a script host and then contact {domain}."),
        ("Unknown program found during a routine scan", "The weekly scan found an unsigned program on {host} and {few} other machines. The file hash is {hash}. It had been added to the start-up list {few} days earlier."),
        ("USB stick started a hidden script", "A visitor's USB stick opened a hidden script on {host}. It created a task that calls {url} every hour. The task was removed and the stick kept as evidence."),
    ],
    "unauthorized_access": [
        ("Old supplier account still in use", "An account of a former supplier opened {n} files on the document server. The connection came from {ip}. The contract ended {few} months ago and the account should have been closed."),
        ("Admin page reached from outside", "The administration page of the booking system answered requests from the internet. {ip} opened it {few} times and changed one setting. The page is now limited to the office network."),
        ("Changes made with a shared password", "Someone used the shared maintenance account to change {few} firewall rules. The remote session came from {ip}. Three people know the password, so the log alone does not show who it was."),
    ],
    "account_compromise": [
        ("Mailbox {account} sent messages to outsiders", "The mailbox {account} sent {n} messages to people outside the organization in ten minutes. A forwarding rule copied replies to {sender}. The owner had answered a sign-in request the day before."),
        ("Password reset nobody asked for", "The owner of {account} was locked out after a password reset they did not request. The reset was confirmed from {ip}. The recovery address had been changed to {sender}."),
        ("Cloud account opened new access keys", "Two new access keys were created for {account} during the lunch break. They were first used from {ip}. The keys were withdrawn and the owner's sessions ended."),
    ],
    "ddos": [
        ("Public website slow, then unreachable", "Requests to the public website rose to {n} times the usual level in {few} minutes. Many came from the range around {ip}. The provider now filters the traffic and the site is back."),
        ("Traffic flood against the payment page", "A flood of half-open connections filled the payment gateway for {few} minutes. The largest share came from {ip}. Payments were moved to the second line."),
        ("Name server overloaded by odd queries", "The name server answered {n} queries per second for random names under {domain}. Regular visitors saw time-outs. Rate limits were switched on."),
    ],
    "insider_threat": [
        ("Large download before a last working day", "Account {account} downloaded {n} files in the week before leaving. The files belong to projects outside the person's work. There may be a good reason, so HR and legal are involved before anyone draws conclusions."),
        ("Customer lists opened without a ticket", "A support account looked at {n} customer files without a matching ticket. The work was done from {host} during quiet hours. The supervisor is checking whether it was a data clean-up."),
        ("Sensitive folder copied to a USB drive", "{host} recorded a copy of a restricted folder to a USB drive. {few} files carry the label internal. The person had approval for the folder, but not for removable storage."),
    ],
    "suspicious_network": [
        ("Regular short connections to one address", "{host} opens a connection to {ip} every {few} minutes, day and night. The amount of data is small and always the same size. No approved program explains it."),
        ("Scan of internal ports", "The sensor saw {host} try {n} ports on {few} servers within a minute. No maintenance was planned. The machine is used for training rooms."),
        ("Unusual name lookups at night", "Name lookups for long random names under {domain} came from {few} machines between 01:00 and 04:00. This pattern can hide data in lookups. The volume was {n} queries."),
    ],
}
TOPICS = ["salary slip", "holiday calendar", "mailbox quota", "parcel delivery", "staff benefit", "timesheet"]
WORDS_A = ["portal", "notice", "service", "update", "secure", "staff", "files", "account", "delivery", "billing"]
WORDS_B = ["lantern", "harbour", "orchid", "copper", "meadow", "falcon", "willow", "marble", "comet", "saffron", "cedar", "pebble"]
NETWORKS = ("192.0.2", "198.51.100", "203.0.113")
ENDINGS = ("example", "test", "invalid")

EXPLAIN = {
    "url": "The link named in the report. It uses a reserved ending, so it does not lead anywhere.",
    "domain": "The domain named in the report. Its ending is reserved for examples and can never be registered.",
    "email": "The sender shown in the report. Sender addresses can be forged.",
    "ip": "The address named in the report. It comes from a range reserved for documentation.",
    "hash": "The real SHA-256 of a harmless text file made by the generator.",
}
# How far one indicator of this type can be trusted, before looking at how often it was reported.
CONFIDENCE = {"hash": 90, "url": 85, "domain": 80, "email": 65, "upi": 65, "ip": 55}


def harmless_file(token: str) -> bytes:
    """What stands in for a malicious file. It is only text, and its hash is calculated, never invented."""
    return f"{MARKER_LINE}\nThis harmless text stands in for a suspicious file.\nToken: {token}\n".encode()


MARKER_LINE = "SYNTHETIC DATA - SENTINEL DATA LAB"


def indicator_values(rng: random.Random) -> dict[str, str]:
    domain = f"{rng.choice(WORDS_A)}-{rng.choice(WORDS_B)}-{rng.randint(10, 99)}.{rng.choice(ENDINGS)}"
    sender_domain = f"{rng.choice(WORDS_B)}-mail-{rng.randint(10, 99)}.{rng.choice(ENDINGS)}"
    return {
        "domain": domain, "url": f"https://{domain}/{rng.choice(WORDS_A)}/{rng.choice(WORDS_B)}", "sender": f"{rng.choice(WORDS_A)}@{sender_domain}",
        "ip": f"{rng.choice(NETWORKS)}.{rng.randint(1, 254)}", "hash": hashlib.sha256(harmless_file(f"{rng.getrandbits(64):016x}")).hexdigest(),
    }
