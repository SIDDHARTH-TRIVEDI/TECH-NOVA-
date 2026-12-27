"""Synthetic evidence files. Every one says that it is synthetic, in a place its format allows."""

import csv
import io
import json
import random
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from ..services import pdf
from . import MARKER
from .content import harmless_file

KINDS = {
    "email": "Suspicious email (.eml)", "log": "Security log (.log)", "logins": "Sign-in records (.csv)", "metadata": "Collection metadata (.json)",
    "notes": "Investigation document (.txt)", "report": "Incident report (.pdf)",
}


def stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def email_file(case: dict) -> tuple[str, bytes, str]:
    message = EmailMessage()
    message["From"], message["To"] = f'"Service Desk" <{case["sender"]}>', "staff@recipient.example"
    message["Subject"], message["Date"] = case.get("subject", "Action needed: confirm your account"), format_datetime(case["at"])
    message["Message-ID"] = f"<{case['token']}@{case['sender'].split('@')[1]}>"
    message["Received"] = f"from mailer ({case['ip']}) by gateway.recipient.example; {format_datetime(case['at'])}"
    message["X-Data-Label"] = MARKER
    message.set_content(case.get("body") or (
        "Dear colleague,\n\nYour account will be suspended within 24 hours. Verify your password now:\n"
        f"{case['url']}\n\nIT Service Desk\n") + f"\n[{MARKER}]\n")
    return "suspicious-email.eml", message.as_bytes(), "The reported email with its headers."


def log_file(case: dict, rng: random.Random) -> tuple[str, bytes, str]:
    at = case["at"] - timedelta(minutes=40)
    lines = [f"# {MARKER}", f"# host={case['host']} timezone=UTC"]
    for index in range(rng.randint(18, 26)):
        at += timedelta(seconds=rng.randint(20, 240))
        lines.append(f"{stamp(at)} {case['host']} info  user=service-{rng.randint(1, 9)} action=read result=ok")
        if index in (9, 13):
            lines.append(f"{stamp(at + timedelta(seconds=7))} {case['host']} {'warn ' if index == 9 else 'alert'} dst={case['ip']} rule=unusual-destination result=logged")
    return "security-events.log", ("\n".join(lines) + "\n").encode(), "Security events around the time of the incident."


def login_file(case: dict, rng: random.Random) -> tuple[str, bytes, str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["time_utc", "account", "source_ip", "result", "data_label"])
    at = case["at"] - timedelta(hours=3)
    for index in range(16):
        at += timedelta(minutes=rng.randint(2, 20))
        odd = index in (11, 12, 13)
        writer.writerow([stamp(at), case["account"] if odd else f"staff-{rng.randint(10, 60)}", case["ip"] if odd else f"192.0.2.{rng.randint(1, 60)}",
                         "ok" if index != 11 and index != 12 else "failed", "SYNTHETIC"])
    return "sign-in-records.csv", buffer.getvalue().encode(), "Sign-in records exported from the identity system."


def metadata_file(case: dict) -> tuple[str, bytes, str]:
    content = {
        "data_label": "SYNTHETIC", "notice": MARKER, "collected_from": case["host"], "organization": case["org"], "collected_at": stamp(case["at"] + timedelta(hours=2)),
        "collected_by": "Security desk", "method": "Logical export. The original system was not changed.", "clock_offset_seconds": 0, "related_address": case["ip"],
    }
    return "collection-metadata.json", (json.dumps(content, indent=2) + "\n").encode(), "How, where and when the files were collected."


def notes_file(case: dict) -> tuple[str, bytes, str]:
    text = (f"{MARKER}\n\nINVESTIGATION DOCUMENT\nSubject: {case['title']}\nOrganization: {case['org']}\n\n"
            f"1. First report\n   {stamp(case['at'])}  The security desk opened the case.\n"
            f"2. Collection\n   {stamp(case['at'] + timedelta(hours=2))}  Files were exported from {case['host']} and hashed on arrival.\n"
            f"3. Open questions\n   - Which other systems contacted {case['ip']}?\n   - Did anyone enter details?\n\n"
            "Shared technical details do not show who is behind an incident.\n")
    return "investigation-notes.txt", text.encode(), "Working notes of the first responder."


def report_file(case: dict) -> tuple[str, bytes, str]:
    content = pdf.build(f"Incident report: {case['title']}", f"Synthetic document. {case['org']}", [
        ("Notice", MARKER), ("Summary", case["description"]),
        ("Facts", {"Organization": case["org"], "System": case["host"], "Reported": pdf.when(case["at"]), "Address seen": case["ip"]}),
        ("First steps", ["Collected the original files", "Limited access to the affected system", "Informed the cyber crime unit"])], demo=True, made_at=case["at"])
    return "incident-report.pdf", content, "Report by the affected organization."


def make(kind: str, case: dict, rng: random.Random) -> tuple[str, bytes, str]:
    """Returns the name, the content and a description."""
    return {
        "email": lambda: email_file(case), "log": lambda: log_file(case, rng), "logins": lambda: login_file(case, rng),
        "metadata": lambda: metadata_file(case), "notes": lambda: notes_file(case), "report": lambda: report_file(case),
        "attachment": lambda: ("attachment-copy.txt", harmless_file(case["token"]), "Harmless stand-in for the email attachment. Its hash is one of the indicators."),
    }[kind]()
