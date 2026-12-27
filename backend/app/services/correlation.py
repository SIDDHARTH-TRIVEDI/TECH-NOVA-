"""Finds possibly related incidents and explains why. A shared indicator never proves a shared attacker."""

import re
from collections import Counter, defaultdict
from math import sqrt

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..ai import indicators as ioc
from ..models import Incident, IncidentIndicator, Indicator, ThreatRelationship
from ..text import plural

WEIGHTS = {"hash": 0.7, "url": 0.7, "upi": 0.65, "domain": 0.6, "email": 0.55, "ip": 0.4}
CAVEATS = {
    "hash": "The same file appeared in both.",
    "url": "Both reports contain exactly the same link.",
    "upi": "Both reports name the same payment ID.",
    "domain": "Both reports contain the same domain.",
    "email": "Both reports name the same sender. Sender addresses can be forged.",
    "ip": "Both reports contain the same address. Unrelated sites can share one address.",
}
STOP = set(
    "the a an and or to of in on for with is was were be been are from by at as it this that your you our we their "
    "they has have had".split()
)
WINDOW_DAYS = 21


def attach(session: Session, incident: Incident, items: list[dict]) -> list[Indicator]:
    """Link valid indicators to an incident. Returns the ones that are new to it."""
    known = {(i.type, i.value) for i in incident.indicators}
    added = []
    for item in items:
        value = ioc.normalize(item["type"], item["value"])
        if value is None or (item["type"], value) in known:
            continue
        known.add((item["type"], value))
        indicator = session.scalar(select(Indicator).where(Indicator.type == item["type"], Indicator.value == value))
        if indicator is None:
            indicator = Indicator(
                type=item["type"], value=value, first_seen=incident.occurred_at, last_seen=incident.occurred_at
            )
            session.add(indicator)
        else:
            indicator.first_seen = min(indicator.first_seen, incident.occurred_at)
            indicator.last_seen = max(indicator.last_seen, incident.occurred_at)
        incident.indicators.append(indicator)
        added.append(indicator)
    session.flush()
    return added


def sightings(session: Session, items: list[dict], exclude=None) -> dict[tuple[str, str], dict]:
    """How often each indicator was reported. Counts only, so no organization is revealed."""
    values = [i["value"] for i in items]
    if not values:
        return {}
    query = (
        select(Indicator.type, Indicator.value, func.count(Incident.id), func.count(Incident.org_id.distinct()))
        .join(IncidentIndicator, IncidentIndicator.indicator_id == Indicator.id)
        .join(Incident, Incident.id == IncidentIndicator.incident_id)
        .where(Indicator.value.in_(values), Incident.origin != "test")
        .group_by(Indicator.type, Indicator.value)
    )
    if exclude:
        query = query.where(Incident.id != exclude)
    return {(t, v): {"incidents": n, "organizations": o} for t, v, n, o in session.execute(query)}


def words(text: str) -> Counter:
    text = ioc.URL.sub(" ", ioc.refang(text.lower()))
    return Counter(w for w in re.findall(r"[a-z]{3,}", text) if w not in STOP)


def similarity(a: Counter, b: Counter) -> float:
    """Cosine similarity of the words used, from 0 to 1. Very short texts are never called similar."""
    if sum(a.values()) < 8 or sum(b.values()) < 8:
        return 0.0
    dot = sum(count * b[word] for word, count in a.items())
    return dot / (sqrt(sum(c * c for c in a.values())) * sqrt(sum(c * c for c in b.values())))


def compare(a: Incident, b: Incident, bags: dict | None = None) -> tuple[int, list[dict]]:
    """Strength from 0 to 100, and the reasons. Needs a shared indicator or very similar wording.
    bags: the words of each description by incident id, so that comparing many incidents counts them once."""
    reasons, remaining = [], 1.0
    shared = {(i.type, i.value) for i in a.indicators} & {(i.type, i.value) for i in b.indicators}
    for kind, value in sorted(shared, key=lambda i: (-WEIGHTS[i[0]], i[1])):
        reasons.append({"kind": "indicator", "type": kind, "value": value, "text": CAVEATS[kind]})
        remaining *= 1 - WEIGHTS[kind]
    alike = similarity(bags[a.id], bags[b.id]) if bags else similarity(words(a.description), words(b.description))
    if alike >= 0.6:
        reasons.append({"kind": "wording", "text": f"The descriptions use similar wording ({alike:.0%} match)."})
        remaining *= 1 - 0.35 * alike
    if not reasons:
        return 0, []
    if a.category == b.category:
        reasons.append({"kind": "category", "text": f"Both are reported as {a.category.replace('_', ' ')}."})
        remaining *= 0.92
    days = abs((a.occurred_at - b.occurred_at).days)
    if days <= WINDOW_DAYS:
        text = "They happened within a day of each other." if days == 0 else f"They happened {plural(days, 'day')} apart."
        reasons.append({"kind": "timing", "text": text})
        remaining *= 0.94
    return round(100 * (1 - remaining)), reasons


def refresh(session: Session, incident: Incident) -> list[ThreatRelationship]:
    """Recompute the relationships of one incident. Test records never mix with the rest."""
    session.flush()
    session.execute(
        delete(ThreatRelationship).where(
            or_(ThreatRelationship.a_id == incident.id, ThreatRelationship.b_id == incident.id)
        )
    )
    same_side = Incident.origin == "test" if incident.origin == "test" else Incident.origin != "test"
    links = []
    for other in session.scalars(select(Incident).where(Incident.id != incident.id, same_side)):
        strength, reasons = compare(incident, other)
        if strength >= 30:
            first, second = sorted((incident, other), key=lambda i: i.number)
            links.append(ThreatRelationship(a=first, b=second, strength=strength, reasons=reasons))
    session.add_all(links)
    session.flush()
    return links


def refresh_many(session: Session, incidents: list[Incident]) -> dict:
    """The same comparison for a whole batch of new incidents. Returns how many links each one has."""
    session.flush()
    new = {i.id for i in incidents}
    others = [i for i in session.scalars(select(Incident).where(Incident.origin != "test").options(selectinload(Incident.indicators))) if i.id not in new]
    bags = {i.id: words(i.description) for i in [*incidents, *others]}
    counts = dict.fromkeys(new, 0)
    for index, incident in enumerate(incidents):
        for other in [*incidents[index + 1 :], *others]:
            strength, reasons = compare(incident, other, bags)
            if strength >= 30:
                first, second = sorted((incident, other), key=lambda i: i.number)
                session.add(ThreatRelationship(a=first, b=second, strength=strength, reasons=reasons))
                for key in (incident.id, other.id):
                    counts[key] = counts.get(key, 0) + 1
    session.flush()
    return counts


def related(session: Session, incident_id) -> list[tuple[Incident, ThreatRelationship]]:
    links = session.scalars(
        select(ThreatRelationship)
        .where(or_(ThreatRelationship.a_id == incident_id, ThreatRelationship.b_id == incident_id))
        .order_by(ThreatRelationship.strength.desc())
    ).all()
    return [(link.b if link.a_id == incident_id else link.a, link) for link in links]


def clusters(incidents: list[Incident], minimum: float) -> list[list[Incident]]:
    """Groups incidents whose descriptions are alike, directly or through each other."""
    bags = {i.id: words(i.description) for i in incidents}
    parent = {i.id: i.id for i in incidents}

    def root(key):
        while parent[key] != key:
            key = parent[key]
        return key

    for index, a in enumerate(incidents):
        for b in incidents[index + 1 :]:
            if similarity(bags[a.id], bags[b.id]) >= minimum:
                parent[root(a.id)] = root(b.id)
    groups = defaultdict(list)
    for incident in incidents:
        groups[root(incident.id)].append(incident)
    return [group for group in groups.values() if len(group) > 1]
