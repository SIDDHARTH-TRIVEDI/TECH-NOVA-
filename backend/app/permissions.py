"""The single source of truth for what each role may do. The API enforces it; the website only reads it."""

from .config import settings

ROLES = {
    "admin": (
        "National Command Centre Administrator",
        "Oversees organizations, users, incidents and audit. Sees evidence records but cannot open evidence files.",
        "incident.create incident.manage intel.submit intel.share copilot.use investigation.view evidence.view "
        "evidence.verify task.manage room.view room.manage alert.view alert.manage org.manage user.manage audit.view "
        "settings.manage demo.run demo.reset datalab.use datalab.reset analytics.view",
    ),
    "police": (
        "Police Investigator",
        "Runs investigations, collects evidence and transfers custody.",
        "incident.create incident.manage intel.submit intel.share copilot.use investigation.view investigation.manage "
        "evidence.view evidence.upload evidence.open evidence.verify custody.transfer task.manage room.view room.manage "
        "alert.view alert.manage demo.run datalab.use analytics.view",
    ),
    "forensic": (
        "Forensic Expert",
        "Examines evidence in assigned investigations and writes signed forensic reports.",
        "copilot.use investigation.view evidence.view evidence.upload evidence.open evidence.verify custody.transfer "
        "report.write room.view alert.view demo.run",
    ),
    "org_officer": (
        "Organization Security Officer",
        "Reports incidents for one organization and works with shared intelligence.",
        "incident.create incident.manage intel.submit intel.share copilot.use task.manage room.view alert.view "
        "demo.run analytics.view",
    ),
    "legal": (
        "Court / Legal Reviewer",
        "Reviews evidence integrity, custody history and reports in assigned investigations. Read-only.",
        "investigation.view evidence.view evidence.open evidence.verify demo.run",
    ),
    "analyst": (
        "General Authorized Analyst",
        "Studies threat intelligence, relationships and trends. No access to evidence.",
        "intel.submit intel.share copilot.use alert.view alert.manage demo.run datalab.use analytics.view",
    ),
}
ROLE_KEYS = tuple(ROLES)
# The demo tests and the Data Lab create synthetic records, so they exist only in demo mode.
_OFF = frozenset() if settings.demo_mode else frozenset({"demo.run", "demo.reset", "datalab.use", "datalab.reset"})
PERMISSIONS = {key: frozenset(value[2].split()) - _OFF for key, value in ROLES.items()}


def can(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, ())
