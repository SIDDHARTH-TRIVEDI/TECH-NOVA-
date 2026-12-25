"""The built-in analysis engine: transparent rules, no AI model.

Every finding names the rule, the exact text that triggered it, and its weight in the score.
"""

import ipaddress
import re
from urllib.parse import unquote, urlsplit

from ..text import plural
from . import indicators as ioc

ENGINE = "Built-in rule engine"

SUSPICIOUS_TLDS = set("xyz top club click link icu buzz rest tk ml ga cf gq zip mov vip win bid loan work fit live".split())
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "ow.ly", "shorturl.at"}
LURES = "login|signin|verify|secure|account|update|kyc|wallet|refund|reward|unlock|netbank|password|otp|billing|confirm"
BRANDS = (
    "sbi|hdfc|icici|axisbank|paytm|phonepe|aadhaar|uidai|incometax|epfo|irctc|npci|upi|bank|paypal|amazon|"
    "microsoft|office365|google|apple|netflix"
)
RISKY_FILES = r"[\w()-][\w .()-]{0,80}\.(?:exe|scr|js|vbs|bat|cmd|ps1|hta|iso|img|lnk|jar|apk|docm|xlsm|msi|html?)\b"

# (rule, pattern, weight, label, why it matters)
TEXT_RULES = [
    ("urgency", r"\b(?:urgent(?:ly)?|immediately|within \d+ (?:hours?|minutes?)|final (?:notice|warning)|act now|expires? today|last chance)\b",
     0.22, "Pressure to act quickly", "Attackers create urgency so people skip checking."),
    ("threat", r"\b(?:(?:will be|has been|is) (?:suspended|blocked|locked|deactivated|terminated|frozen)|legal action|penalt(?:y|ies)|arrest)\b",
     0.25, "Threat of losing access or being punished", "Fear of a blocked account is a common phishing lever."),
    ("credentials", r"\b(?:(?:enter|confirm|verify|update|share|provide|submit) (?:your |the )?(?:\w+ ){0,3}(?:password|pin|otp|cvv|card|credentials|kyc|account|identity|details)|one[- ]time password)\b",
     0.38, "Asks for credentials or account details", "Genuine organizations do not ask for secrets by message."),
    ("payment", r"\b(?:upi|refund|cashback|lottery|prize|gift card|processing fee|crypto(?:currency)?|bitcoin|wire transfer|advance payment|invoice attached)\b",
     0.18, "Money or reward lure", "Payment and refund themes are typical of fraud."),
    ("generic_greeting", r"\bdear (?:customer|user|sir|madam|account holder|valued|member|student|colleague)\b",
     0.1, "Generic greeting", "Mass messages rarely know the recipient's name."),
    ("link_push", r"\b(?:click (?:here|below|the link|on)|open the (?:link|attachment)|download the (?:file|attachment)|log ?in (?:here|now|below))\b",
     0.18, "Pushes the reader to a link or attachment", "The link or attachment usually carries the attack."),
    ("remote_access", r"\b(?:anydesk|teamviewer|quick ?support|screen shar\w+|remote access)\b",
     0.25, "Remote-access tool mentioned", "Fraudsters use these tools to take over devices."),
    ("ransom", r"\b(?:ransom\w*|(?:files?|servers?|computers?|workstations?|systems?) (?:have been|has been|were|was|are) encrypted|(?:found|discovered) (?:\w+ )?encrypted files|decrypt(?:ion|or)? key|\.locked|shadow copies)\b",
     0.55, "Signs of ransomware", "Encrypted files or ransom demands need immediate isolation."),
    ("extortion", r"\b(?:demand\w* (?:a |for )?(?:payment|money)|threat\w* to (?:publish|leak|release|sell|delete)|pay\w* (?:\w+ ){0,3}in (?:crypto\w*|bitcoin))\b",
     0.4, "Demand or threat to publish data", "Attackers combine a demand with a threat to increase pressure."),
    ("malware", r"\b(?:malware|trojan|backdoor|keylogger|infostealer|botnet|beacon\w*|command[- ]and[- ]control|c2 server|macro|powershell|payload)\b",
     0.38, "Signs of malicious code", "These terms describe software running for an attacker."),
    ("breach", r"\b(?:data (?:breach|leak)|exfiltrat\w+|records? (?:exposed|stolen|leaked)|database dump|for sale|dark web)\b",
     0.42, "Possible exposure of data", "Personal data exposure can carry legal reporting duties."),
    ("ddos", r"\b(?:ddos|denial[- ]of[- ]service|traffic (?:flood|spike)|syn flood|service (?:is )?unavailable)\b",
     0.35, "Service being overwhelmed", "Availability attacks need traffic filtering upstream."),
    ("account_takeover", r"\b(?:unauthori[sz]ed (?:access|login)|brute[- ]force|failed logins?|impossible travel|mfa fatigue|compromised (?:account|mailbox|credentials))\b",
     0.38, "Possible account takeover", "A compromised account can be used to reach others."),
    ("fraud", r"\b(?:fraudulent (?:transfer|transaction)s?|money (?:was )?transferred|mule account|sim swap|unauthori[sz]ed transactions?)\b",
     0.42, "Possible financial fraud", "Fast reporting raises the chance of stopping a transfer."),
]
CATEGORY_RULES = {
    "ransomware": {"ransom": 3, "extortion": 1.5},
    "malware": {"malware": 2, "risky_attachment": 1.2},
    "data_breach": {"breach": 2.2},
    "ddos": {"ddos": 2.2},
    "financial_fraud": {"fraud": 2.2, "payment": 0.7},
    "account_compromise": {"account_takeover": 2},
    "phishing": {
        "credentials": 1.3, "link_push": 0.7, "threat": 0.6, "urgency": 0.4, "generic_greeting": 0.3, "brand_lure": 1.2,
        "lure_words": 0.8, "suspicious_tld": 0.4, "phishing_word": 2.2, "reply_mismatch": 0.8,
    },
}
ACTIONS = {
    "phishing": [
        "Do not open the link or attachment, and do not reply.",
        "Block the listed domains and senders at the mail gateway and DNS.",
        "Search mailboxes for the same sender or link, and remove copies.",
        "Reset passwords and end sessions for anyone who entered details.",
    ],
    "ransomware": [
        "Disconnect affected machines from the network, but leave them powered on for memory capture.",
        "Protect backups: take them offline and check they are clean.",
        "Block the listed indicators across endpoints and firewalls.",
        "Do not pay or contact the attacker before consulting investigators.",
    ],
    "malware": [
        "Isolate machines that ran the file.",
        "Search endpoints for the listed hashes.",
        "Block related network indicators.",
        "Preserve a copy of the sample as evidence. Do not run it.",
    ],
    "data_breach": [
        "Close the path the data left through.",
        "Work out whose data and which fields were exposed.",
        "Preserve access logs before they rotate.",
        "Ask legal or privacy staff about notification duties.",
    ],
    "ddos": [
        "Turn on rate limiting or upstream filtering.",
        "Ask the network provider to filter traffic.",
        "Keep flow logs as evidence.",
        "Watch for a second attack hidden behind the noise.",
    ],
    "financial_fraud": [
        "Ask the bank to hold or recall the transfer immediately.",
        "Report to the national cybercrime helpline (1930) or portal.",
        "Keep transaction IDs, messages and call records.",
        "Block the listed payment IDs.",
    ],
    "account_compromise": [
        "End all sessions and reset the password.",
        "Turn on phishing-resistant multi-factor authentication.",
        "Check mail-forwarding rules and recent account changes.",
        "Review what the account accessed.",
    ],
    "other": [
        "Keep the original message or log unchanged as evidence.",
        "Block indicators you confirm are malicious.",
        "Ask an analyst to review before acting further.",
    ],
}


def level(score: int) -> str:
    return "critical" if score >= 80 else "high" if score >= 55 else "medium" if score >= 28 else "low"


def _finding(rule: str, label: str, evidence: str, weight: float, why: str) -> dict:
    return {"rule": rule, "label": label, "evidence": evidence.strip()[:160], "weight": round(weight, 2), "explanation": why}


def _url_findings(url: str) -> list[dict]:
    host, parts, found = ioc.hostname(url), urlsplit(url), []

    def add(*args):
        found.append(_finding(*args))

    if ioc.is_ip(host):
        add("ip_host", "Link points to a raw IP address", host, 0.35, "Legitimate services use a domain name.")
    if parts.scheme.lower() == "http":
        add("no_tls", "Connection is not encrypted", url, 0.12, "Anything typed there could be read in transit.")
    if "@" in parts.netloc:
        add("userinfo", "Hides the real destination with @", parts.netloc, 0.4, "Browsers ignore everything before the @.")
    if host in SHORTENERS:
        add("shortener", "Shortened link", host, 0.2, "The real destination is hidden.")
    if re.search(LURES, unquote(parts.path + "?" + parts.query), re.I):
        add("lure_words", "Login or verification words in the path", parts.path, 0.2, "Fake sign-in pages often use these words.")
    if len(url) > 120:
        add("long_url", "Unusually long link", f"{len(url)} characters", 0.1, "Length can hide the real address.")
    return found


def _domain_findings(domain: str) -> list[dict]:
    found, labels = [], domain.split(".")
    if "xn--" in domain:
        found.append(_finding("punycode", "Internationalized look-alike domain", domain, 0.35, "Foreign letters can imitate a known name."))
    if labels[-1] in SUSPICIOUS_TLDS:
        found.append(_finding("suspicious_tld", f"Ending .{labels[-1]} is often abused", domain, 0.18, "Cheap endings are popular for throwaway sites."))
    if len(labels) >= 5:
        found.append(_finding("subdomains", "Many subdomains", domain, 0.15, "Extra labels can push the real domain out of view."))
    name = ".".join(labels[:-1])
    # A trusted name next to a lure word is the pattern. Either one alone is normal.
    if re.search(BRANDS, name) and (re.search(LURES, name) or name.count("-") >= 2):
        found.append(_finding("brand_lure", "Trusted name combined with a lure word", domain, 0.42, "Real brands rarely use domains like this."))
    elif name.count("-") >= 2 or re.search(r"[a-z][01][a-z]", name):
        found.append(_finding("odd_name", "Unusual spelling or hyphens", domain, 0.18, "Look-alike domains swap letters or add hyphens."))
    return found


DOCUMENTATION = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def _ip_findings(ip: str) -> list[dict]:
    address = ipaddress.ip_address(ip)
    if any(address in network for network in DOCUMENTATION):
        return [_finding("documentation_ip", "Address reserved for documentation", ip, 0, "Used in examples and demo data. It is not a real host.")]
    if address.is_private or address.is_loopback:
        return [_finding("private_ip", "Internal address", ip, 0, "It exists only inside a local network, so blocking it outside has no effect.")]
    return []


def analyze(text: str, input_type: str, sightings: dict[tuple[str, str], dict] | None = None) -> dict:
    """sightings: indicators already reported on this platform -> {"incidents": n, "organizations": n}"""
    clean = ioc.refang(text)
    found = ioc.extract(text)
    findings: list[dict] = []

    if input_type not in ("url", "ip", "hash"):
        for rule, pattern, weight, label, why in TEXT_RULES:
            if match := re.search(pattern, clean, re.I):
                findings.append(_finding(rule, label, match[0], weight, why))
        if match := re.search(RISKY_FILES, ioc.URL.sub(" ", clean), re.I):
            findings.append(_finding("risky_attachment", "Risky file type mentioned", match[0], 0.3, "This type can run code when opened."))
        if match := re.search(r"\bphish\w*|\bspoof\w*", clean, re.I):
            findings.append(_finding("phishing_word", "Described as phishing or spoofing", match[0], 0.3, "The report itself names the technique."))
        sender = re.search(r"^from:.*?@([\w.-]+)", clean, re.I | re.M)
        reply = re.search(r"^reply-to:.*?@([\w.-]+)", clean, re.I | re.M)
        if sender and reply and sender[1].lower() != reply[1].lower():
            findings.append(_finding("reply_mismatch", "Replies go to a different domain", f"{sender[1]} → {reply[1]}", 0.35, "A common sign of a spoofed sender."))

    for item in found:
        if item["type"] == "url":
            findings += _url_findings(item["value"])
        elif item["type"] == "domain":
            findings += _domain_findings(item["value"])
        elif item["type"] == "ip":
            findings += _ip_findings(item["value"])

    enriched = []
    for item in found:
        seen = (sightings or {}).get((item["type"], item["value"]))
        enriched.append(item | {"defanged": ioc.defang(item["value"]), "sightings": seen})
        if seen and seen["incidents"]:
            note = f"{item['value']}: {plural(seen['incidents'], 'incident')}, {plural(seen['organizations'], 'organization')}"
            weight = min(0.3 + 0.1 * seen["incidents"], 0.6)
            findings.append(_finding("known_indicator", "Already reported on this platform", note, weight, "Other reports contain the same indicator."))

    unique: dict[str, dict] = {}
    for finding in findings:  # one finding per rule, so repeating a word cannot inflate the score
        if finding["rule"] not in unique or finding["weight"] > unique[finding["rule"]]["weight"]:
            unique[finding["rule"]] = finding

    signals = sorted(unique.values(), key=lambda f: -f["weight"])
    remaining = 1.0
    for finding in signals:
        remaining *= 1 - finding["weight"]
    score = round(100 * (1 - remaining))

    points = {
        category: sum(weight * unique[rule]["weight"] for rule, weight in rules.items() if rule in unique)
        for category, rules in CATEGORY_RULES.items()
    }
    category = max(points, key=points.get)
    if points[category] < 0.15:
        category = "other"

    scored = [f for f in signals if f["weight"] > 0]
    confidence = "high" if len(scored) >= 5 else "medium" if len(scored) >= 3 else "low"
    basis = f"{plural(len(scored), 'independent signal')} found. This measures how much supports the result. It is not a probability."
    if input_type == "hash" and not scored:
        summary = "This hash has not been reported on this platform. A hash alone cannot show whether a file is harmful."
    elif not scored:
        summary = "No suspicious signals were found. That does not prove the content is safe."
    else:
        names = "; ".join(f["label"].lower() for f in scored[:3])
        kind = category.replace("_", " ") if category != "other" else "suspicious activity"
        summary = f"The content shows signs of {kind}: {names}."
    return {
        "category": category, "risk_score": score, "risk_level": level(score), "confidence": confidence,
        "confidence_basis": basis, "summary": summary, "findings": signals, "indicators": enriched,
        "actions": ACTIONS[category],
    }
