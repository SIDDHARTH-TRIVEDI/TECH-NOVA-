"""Response plans built from playbooks. They are advice for people: nothing here touches a real system."""

from ..text import plural

PHASES = ("containment", "evidence", "notification", "investigation", "recovery", "closure")

COMMON = {
    "notification": [
        ("Inform the organization's management", "Share what is known, what is not, and the next update time."),
        ("Alert the coordinating cybercrime unit", "Give the incident reference and key indicators."),
    ],
    "recovery": [
        ("Restore affected services from a known-good state", "Check integrity before reconnecting anything."),
        ("Watch affected systems closely for 14 days", "Attackers often try to return."),
    ],
    "closure": [
        ("Confirm every task is finished or handed over", ""),
        ("Verify the integrity of all collected evidence", "Run a verification for each evidence item."),
        ("Write down the lessons learned", "What would have detected this sooner?"),
    ],
}
PLAYBOOKS = {
    "phishing": {
        "teams": ["Security operations", "Email administration", "Affected staff", "Cybercrime police"],
        "containment": [
            ("Block the reported domains, links and senders", "At the mail gateway, DNS filter and web proxy."),
            ("Remove copies of the message from all mailboxes", ""),
            ("Reset passwords and end sessions of affected accounts", "Start with anyone who opened the link."),
        ],
        "evidence": [
            ("Save the original email with full headers", "Export as .eml. A forwarded copy loses the headers."),
            ("Export mail gateway and proxy logs", "Cover 24 hours before the first message."),
        ],
        "investigation": [
            ("Find everyone who received or opened the message", ""),
            ("Look for the same indicators in other incidents", "Use the relationship graph."),
        ],
    },
    "ransomware": {
        "teams": ["Incident commander", "IT operations", "Backup administration", "Management and legal", "Cybercrime police"],
        "containment": [
            ("Disconnect affected machines from the network", "Leave them powered on, so memory can be captured."),
            ("Take backups offline and check they are clean", ""),
            ("Disable shared drives and remote access", "Until the entry point is known."),
        ],
        "evidence": [
            ("Capture memory and disk images of one affected machine", ""),
            ("Keep the ransom note and one encrypted sample", "Do not try to repair the originals."),
            ("Export endpoint and domain controller logs", ""),
        ],
        "investigation": [
            ("Identify the first affected machine and how it was entered", ""),
            ("Check whether data was copied out before encryption", ""),
        ],
    },
    "malware": {
        "teams": ["Security operations", "IT operations", "Forensic laboratory"],
        "containment": [
            ("Isolate machines that ran the file", ""),
            ("Block the file hashes and network indicators", ""),
        ],
        "evidence": [
            ("Preserve the sample in a protected archive", "Never run it on a normal machine."),
            ("Capture memory from an infected machine", ""),
        ],
        "investigation": [
            ("Search all endpoints for the same hashes", ""),
            ("Find out how the file arrived", ""),
        ],
    },
    "data_breach": {
        "teams": ["Security operations", "Data protection officer", "Legal", "Communications"],
        "containment": [
            ("Close the path the data left through", ""),
            ("Rotate exposed credentials and keys", ""),
        ],
        "evidence": [
            ("Preserve database and access logs", "Do this before they rotate."),
            ("Save a copy of any published data listing", "Record where and when it was seen."),
        ],
        "investigation": [
            ("Work out whose data and which fields were exposed", ""),
            ("Establish when the access began", ""),
        ],
    },
    "ddos": {
        "teams": ["Network operations", "Internet provider", "Service owners"],
        "containment": [
            ("Turn on rate limiting and upstream filtering", ""),
            ("Move critical services behind protection", ""),
        ],
        "evidence": [
            ("Save network flow records and firewall logs", ""),
            ("Record the times services were unavailable", ""),
        ],
        "investigation": [
            ("Check for a second attack hidden by the traffic", ""),
            ("Identify the traffic pattern", ""),
        ],
    },
    "financial_fraud": {
        "teams": ["Fraud operations", "Partner banks", "Cybercrime police"],
        "containment": [
            ("Ask the receiving bank to hold the funds", "The first hours matter most."),
            ("Block the payment IDs and accounts involved", ""),
        ],
        "evidence": [
            ("Collect transaction IDs and statements", ""),
            ("Save messages and call records from the victim", ""),
        ],
        "investigation": [
            ("Trace where the money moved next", ""),
            ("Look for other victims of the same payment ID", ""),
        ],
    },
    "account_compromise": {
        "teams": ["Identity administration", "Security operations", "Account owner"],
        "containment": [
            ("End all sessions and reset the credentials", ""),
            ("Turn on multi-factor authentication", ""),
            ("Remove unknown forwarding rules and app access", ""),
        ],
        "evidence": [
            ("Export sign-in and audit logs", ""),
            ("Record changes made by the account", ""),
        ],
        "investigation": [
            ("Review what the account opened or sent", ""),
            ("Check other accounts for the same sign-in source", ""),
        ],
    },
    "suspicious_login": {
        "teams": ["Identity administration", "Security operations", "Account owner"],
        "containment": [
            ("Ask the account owner whether the sign-in was theirs", "Use a phone number or room you already know."),
            ("End the unknown sessions and reset the password", ""),
            ("Require a second factor for this account", ""),
        ],
        "evidence": [
            ("Export the sign-in log with source addresses and times", ""),
            ("Record the device and browser of each session", ""),
        ],
        "investigation": [
            ("Look for the same source address on other accounts", ""),
            ("Check what the session opened or changed", ""),
        ],
    },
    "unauthorized_access": {
        "teams": ["Security operations", "System owner", "Legal"],
        "containment": [
            ("Remove the access that was used", "Disable the account, key or rule. Keep a note of what it was."),
            ("Close the exposed service or path", ""),
        ],
        "evidence": [
            ("Preserve access and system logs", "Do this before they rotate."),
            ("Save the configuration as it was found", ""),
        ],
        "investigation": [
            ("Work out what was read, changed or copied", ""),
            ("Find out how the access was granted", ""),
        ],
    },
    "insider_threat": {
        "teams": ["Security operations", "Human resources", "Legal", "Management"],
        "containment": [
            ("Limit the account to what the work needs", "Agree on this with HR and legal first."),
            ("Pause bulk export and removable storage for the account", ""),
        ],
        "evidence": [
            ("Preserve access, export and device logs", "Restrict who can read them."),
            ("Record who approved the original access", ""),
        ],
        "investigation": [
            ("Compare the activity with the person's normal work", "Unusual activity is not proof of intent."),
            ("Check whether someone else used the account", ""),
            ("Give the person a fair chance to explain", "Through HR, following the organization's rules."),
        ],
    },
    "suspicious_network": {
        "teams": ["Network operations", "Security operations"],
        "containment": [
            ("Block the unusual destination or port", "At the firewall, after checking no service depends on it."),
            ("Isolate the machine that sent the traffic", ""),
        ],
        "evidence": [
            ("Save network flow and DNS logs", ""),
            ("Capture memory from the machine that sent the traffic", ""),
        ],
        "investigation": [
            ("Find the program that opened the connections", ""),
            ("Search for the same destination in other logs", ""),
        ],
    },
    "other": {
        "teams": ["Security operations", "IT operations"],
        "containment": [
            ("Limit access to the affected systems", ""),
            ("Block indicators confirmed as malicious", ""),
        ],
        "evidence": [
            ("Preserve logs and original files", ""),
            ("Record who found what, and when", ""),
        ],
        "investigation": [("Work out what happened and what was affected", "")],
    },
}
URGENCY = {
    "critical": "Treat as an emergency: start containment now and consider opening a coordination room.",
    "high": "Start containment within the hour.",
    "medium": "Start containment today.",
    "low": "Handle in normal working order.",
}


def build(incident) -> dict:
    book = PLAYBOOKS[incident.category]
    count = len(incident.indicators)
    known = (
        f"{plural(count, 'indicator')} recorded. Use {'it' if count == 1 else 'them'} to block the source and search your logs."
        if count
        else "No indicators are recorded yet. Collecting them is the first step."
    )
    assessment = (
        f"{incident.org.name} reported a {incident.severity}-severity {incident.category.replace('_', ' ')} incident "
        f"in {incident.city or incident.state}. {known} {URGENCY[incident.severity]}"
    )
    tasks = [
        {"phase": phase, "position": index, "title": title, "detail": detail}
        for phase in PHASES
        for index, (title, detail) in enumerate(book.get(phase) or COMMON[phase])
    ]
    return {"assessment": assessment, "teams": book["teams"], "tasks": tasks}
