"""Looks for patterns in reported incidents. The results are statistics, not predictions of confirmed attacks."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Alert, Incident, Notification, User, now
from ..permissions import can
from ..text import plural
from . import correlation

WINDOW, RECENT = 30, 7  # days
ADVICE = {
    "repeated_indicator": [
        "Block the indicator at mail, DNS and web filters.",
        "Search logs for earlier contact with it.",
        "Report any new sighting on the platform.",
    ],
    "similar_phishing": [
        "Warn staff with an example of the message.",
        "Add a mail rule for the shared wording.",
        "Check whether anyone replied or clicked.",
    ],
    "emerging_category": [
        "Review defences against this type of attack.",
        "Make sure the matching response playbook is known.",
        "Check that monitoring covers it.",
    ],
    "rising_trend": [
        "Make sure on-call contacts are current.",
        "Prioritize open critical and high incidents.",
        "Ask member organizations to report quickly.",
    ],
}
KIND_NAMES = {"ip": "IP address", "hash": "file hash", "upi": "payment ID", "email": "sender", "domain": "domain"}


def _confidence(reports: int, organizations: int) -> tuple[str, str]:
    level = "high" if reports >= 4 and organizations >= 3 else "medium" if reports >= 3 or organizations >= 2 else "low"
    basis = f"Based on {plural(reports, 'report')} from {plural(organizations, 'organization')}. It rates the pattern, not the chance of an attack."
    return level, basis


def detect(incidents: list[Incident], at: datetime) -> list[dict]:
    window = [i for i in incidents if i.occurred_at >= at - timedelta(days=WINDOW)]
    found = []

    def add(rule: str, key: str, title: str, observations: list[str], group: list[Incident]) -> None:
        orgs = {i.org_id for i in group}
        level, basis = _confidence(len(group), len(orgs))
        found.append({
            "key": f"{rule}:{key}"[:200], "rule": rule, "title": title[:200], "observations": observations,
            "org_ids": sorted(map(str, orgs)), "incident_ids": sorted(str(i.id) for i in group),
            "confidence": level, "confidence_basis": basis, "recommendations": ADVICE[rule],
        })

    by_indicator = defaultdict(list)
    for incident in window:
        for indicator in incident.indicators:
            by_indicator[(indicator.type, indicator.value)].append(incident)
    for (kind, value), group in by_indicator.items():
        orgs = {i.org_id for i in group}
        # A link always repeats its own domain, so only the domain raises an alert.
        if kind == "url" or not (len(orgs) >= 2 or len(group) >= 3):
            continue
        days = (max(i.occurred_at for i in group) - min(i.occurred_at for i in group)).days
        name = KIND_NAMES[kind]
        shown = f"File {value[:12]}…" if kind == "hash" else value
        categories = ", ".join(sorted({i.category.replace("_", " ") for i in group}))
        add(
            "repeated_indicator", f"{kind}:{value}", f"{shown[:120]} reported by {plural(len(orgs), 'organization')}",
            [
                f"The {name} {value} appears in {len(group)} incidents.",
                f"The reports came within {plural(days + 1, 'day')}.",
                f"Categories: {categories}.",
            ],
            group,
        )

    phishing = [i for i in window if i.category == "phishing"]
    for group in correlation.clusters(phishing, 0.55):
        if len({i.org_id for i in group}) < 2:
            continue
        common = Counter()
        for incident in group:
            common.update(set(correlation.words(incident.description)))
        shared = [w for w, _ in sorted(common.items(), key=lambda item: (-item[1], item[0]))[:6]]
        add(
            "similar_phishing", min(group, key=lambda i: i.number).reference,
            f"{len(group)} phishing reports use similar wording",
            [f"{len(group)} reports describe a similar message.", "Most shared words: " + ", ".join(shared) + "."],
            group,
        )

    recent = [i for i in window if i.occurred_at >= at - timedelta(days=RECENT)]
    earlier = [i for i in window if i.occurred_at < at - timedelta(days=RECENT)]
    weeks = (WINDOW - RECENT) / 7
    for category in sorted({i.category for i in recent}):
        group = [i for i in recent if i.category == category]
        usual = sum(i.category == category for i in earlier) / weeks
        if len(group) >= 3 and len(group) >= 1.8 * max(usual, 0.5):
            label = category.replace("_", " ")
            add(
                "emerging_category", category, f"More {label} reports than usual",
                [f"{len(group)} {label} incidents in the last {RECENT} days.", f"The earlier average was {usual:.1f} per week."],
                group,
            )
    usual = len(earlier) / weeks
    if len(recent) >= 5 and len(recent) >= 1.5 * max(usual, 1):
        add(
            "rising_trend", "all", "Overall incident reports are rising",
            [f"{len(recent)} incidents in the last {RECENT} days.", f"The earlier average was {usual:.1f} per week."],
            recent,
        )
    return found


def run(session: Session, notify=True) -> dict:
    """Refresh the alerts. An acknowledged alert becomes active again only when new incidents join it."""
    query = select(Incident).where(Incident.origin.in_(("demo", "live", "synthetic"))).options(selectinload(Incident.indicators))
    found = {item["key"]: item for item in detect(list(session.scalars(query)), now())}
    existing = {alert.key: alert for alert in session.scalars(select(Alert))}
    created, updated = [], 0
    for key, item in found.items():
        alert = existing.get(key)
        if alert is None:
            alert = Alert(**item)
            session.add(alert)
            created.append(alert)
            continue
        grew = set(item["incident_ids"]) - set(alert.incident_ids)
        if set(item["incident_ids"]) != set(alert.incident_ids):
            for field, value in item.items():
                setattr(alert, field, value)
            alert.updated_at = now()
            updated += 1
        if grew or alert.status == "expired":
            alert.status, alert.acknowledged_by_id = "active", None
    for key, alert in existing.items():
        if key not in found:
            alert.status = "expired"
    session.flush()
    if notify and created:
        users = [u for u in session.scalars(select(User).where(User.active)) if can(u.role, "alert.view")]
        for alert in created:
            for user in users:
                if user.role in ("admin", "police", "analyst") or str(user.org_id) in alert.org_ids:
                    session.add(Notification(
                        user_id=user.id, title=f"Early warning: {alert.title}"[:200],
                        body=alert.observations[0], link="/app/early-warning",
                    ))
    return {"created": len(created), "updated": updated, "active": len(found)}
