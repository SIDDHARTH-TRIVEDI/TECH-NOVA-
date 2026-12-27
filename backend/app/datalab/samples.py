"""Small files for trying the importer. All of them are synthetic and say so in every row."""

import csv
import io
import random

from .content import NETWORKS


def _csv(columns: list[str], rows: list[list]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([*columns, "data_label"])
    writer.writerows([*row, "SYNTHETIC"] for row in rows)
    return buffer.getvalue().encode()


def incidents() -> bytes:
    return _csv(["title", "description", "category", "severity", "status", "detected_at", "state"], [
        ["Parcel message with a payment link", "Several employees received a text about a parcel fee. The link led to parcel-fee-harbour.example and nobody paid.", "Phishing", "Medium", "Resolved", "2026-11-03 09:20", "Gujarat"],
        ["Meeting room screen locked by a note", "A computer in a meeting room showed a ransom note after a visitor used it. It held no files and was replaced.", "Ransomware", "High", "Contained", "2026-11-05 14:05", "Kerala"],
        ["Website slow after a burst of requests", "The public site answered slowly for twenty minutes. Most requests came from 198.51.100.77 and were filtered.", "DDoS", "Medium", "Resolved", "2026-11-09 18:40", "Karnataka"],
        ["Library account used at night", "A library account signed in at 03:10 from 203.0.113.140. The owner was asleep and changed the password.", "Suspicious Login", "Low", "Resolved", "2026-11-12 03:10", "Punjab"],
        ["Old test server answers from outside", "A forgotten test server was reachable without a password. It held sample data only and was switched off.", "Unauthorized Access", "Medium", "Resolved", "2026-11-15 11:00", "Odisha"],
        ["Price list sent to a private mailbox", "An employee sent an internal price list to a private mailbox to work from home. The rule was explained again.", "Insider Threat", "Low", "Resolved", "2026-11-18 16:30", "Telangana"],
    ])


def incidents_with_errors() -> bytes:
    good = ["Fake refund call", "A caller promised a refund and asked for a one-time code. No code was given.", "Phishing", "Low", "Open", "2026-11-20", "Gujarat"]
    return _csv(["title", "description", "category", "severity", "status", "detected_at", "state"], [
        good, ["Unknown program on a kiosk", "A kiosk started an unsigned program after an update. It was reinstalled.", "Malware", "High", "Resolved", "2026-11-21", "Goa"], good,
        ["", "This row has no title and cannot be imported.", "Phishing", "Low", "Open", "2026-11-21", "Goa"], ["No description", "", "Phishing", "Low", "Open", "2026-11-21", "Goa"],
        ["Strange date", "The date of this row does not exist in any calendar.", "Phishing", "Low", "Open", "31-31-2026", "Goa"],
        ["Strange severity", "The severity of this row is not one that people use.", "Phishing", "purple", "Open", "2026-11-22", "Goa"],
        ["Unknown type", "The type of attack in this row is not known to the platform.", "Weather", "Low", "Open", "2026-11-22", "Goa"],
    ])


EXPECTED_ERRORS = {"rows": 8, "valid": 2, "missing": 2, "invalid": 3, "duplicates": 1}


def flows() -> bytes:
    rng, rows = random.Random(7), []
    for label, count, port in (("BENIGN", 24, 443), ("PortScan", 14, 22), ("DDoS", 12, 80), ("SSH-Patator", 8, 22), ("Bot", 5, 8080)):
        for _ in range(count):
            minute = rng.randint(0, 59)
            rows.append([f"{NETWORKS[1]}.{rng.randint(1, 60)}", rng.randint(1025, 65000), f"{NETWORKS[0]}.{rng.randint(1, 40)}", rng.randint(1, 1024) if label == "PortScan" else port, 6,
                         f"07/07/2017 {rng.randint(9, 16):02d}:{minute:02d}", rng.randint(20, 900_000), rng.randint(1, 40), label])
    rng.shuffle(rows)
    return _csv(["Source IP", "Source Port", "Destination IP", "Destination Port", "Protocol", "Timestamp", "Flow Duration", "Total Fwd Packets", "Label"], rows)


def links() -> bytes:
    rng = random.Random(11)
    rows = [[9_000_000 + i, f"http://{rng.choice(('verify', 'claim', 'parcel', 'refund'))}-{rng.randint(100, 999)}.{rng.choice(('example', 'test'))}/{rng.choice(('login', 'form', 'pay'))}", f"2026-11-{rng.randint(1, 28):02d}T08:00:00+00:00",
             "yes", rng.choice(("Example Bank", "Example Post", "Other"))] for i in range(20)]
    return _csv(["phish_id", "url", "submission_time", "verified", "target"], [*rows, rows[0], [9_000_100, "not a link", "2026-11-02T08:00:00+00:00", "yes", "Other"]])


FILES = {"incidents-sample.csv": incidents(), "incidents-with-errors.csv": incidents_with_errors(), "flows-cic-format.csv": flows(), "phishing-links-sample.csv": links()}
ABOUT = {
    "incidents-sample.csv": "Six incidents, ready to import.", "incidents-with-errors.csv": "Eight rows with known mistakes, to see the import report.",
    "flows-cic-format.csv": "63 network flows in the CIC-IDS2017 layout.", "phishing-links-sample.csv": "22 links in the PhishTank layout. One is repeated and one is broken.",
}
