"""Checks a dataset against its own records. Each rule names the first record that breaks it."""

import ipaddress

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import crypto
from ..ai import indicators as ioc
from ..models import (
    CATEGORIES, SEVERITIES, CustodyEvent, Dataset, DatasetIndicator, DatasetRecord, Evidence, Incident, Investigation, Organization, User, now,
)
from ..services import custody
from . import ORIGIN, SYNTHETIC

RESERVED_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def reserved(kind: str, value: str) -> bool:
    """True when an indicator cannot point at a real system."""
    if kind == "ip":
        return any(ipaddress.ip_address(value) in net for net in RESERVED_NETS)
    if kind == "hash":
        return True
    host = ioc.hostname(value) if kind == "url" else value.rsplit("@", 1)[-1]
    return host.endswith((".example", ".test", ".invalid")) or (ioc.is_ip(host) and reserved("ip", host))


def check(session: Session, dataset: Dataset) -> dict:
    made = list(session.scalars(select(Incident).where(Incident.dataset_id == dataset.id).order_by(Incident.number)))
    marks = list(session.scalars(select(DatasetIndicator).where(DatasetIndicator.dataset_id == dataset.id)))
    items = list(session.scalars(select(Evidence).where(Evidence.dataset_id == dataset.id)))
    cases = list(session.scalars(select(Investigation).where(Investigation.dataset_id == dataset.id)))
    orgs = {o.id: o for o in session.scalars(select(Organization).where(Organization.dataset_id == dataset.id))}
    incident_ids, origin, rules = {i.id for i in made}, ORIGIN[dataset.label], []

    def rule(key: str, name: str, problems, checked: int) -> None:
        first = next(iter(problems), None)
        rules.append({"key": key, "name": name, "passed": first is None, "checked": checked, "detail": first or f"{checked} checked"})

    numbers = [i.reference for i in made] + [e.reference for e in items] + [c.reference for c in cases]
    rule("unique_ids", "Every record has its own reference", (n for n in numbers if numbers.count(n) > 1), len(numbers))
    rule("references", "Every incident belongs to an organization of this dataset, and every file to one of its cases", [
        *(f"{i.reference} points to another organization" for i in made if i.org_id not in orgs),
        *(f"{e.reference} is not in a case of this dataset" for e in items if e.investigation_id not in {c.id for c in cases})], len(made) + len(items))
    known = {(i.id, n.id) for i in made for n in i.indicators}
    described = {(m.incident_id, m.indicator_id) for m in marks}
    rule("indicators", "Indicators are valid and match the incident that names them", [
        *("An indicator description has no incident" for m in marks if m.incident_id not in incident_ids),
        *(f"{i.reference}: {n.type} {ioc.defang(n.value)} is not valid" for i in made for n in i.indicators if ioc.normalize(n.type, n.value) != n.value),
        *("An indicator has no description" for _ in known ^ described)], len(marks))
    if dataset.label == SYNTHETIC:
        rule("reserved", "Addresses and domains are reserved ones that lead nowhere",
             (f"{m.indicator.type} {ioc.defang(m.indicator.value)} is not a reserved value" for m in marks if not reserved(m.indicator.type, m.indicator.value)), len(marks))
    at = now()
    rule("time_order", "Times are in order: detected, reported, resolved, collected", [
        *(f"{i.reference} was reported before it was detected" for i in made if i.created_at < i.occurred_at),
        *(f"{i.reference} was resolved before it was reported" for i in made if i.resolved_at and i.resolved_at < i.created_at),
        *(f"{i.reference} lies in the future" for i in made if max(i.occurred_at, i.created_at) > at),
        *(f"{e.reference} was collected after it was registered" for e in items if e.collected_at > e.created_at)], len(made) + len(items))

    def hash_problems():
        for item in items:
            try:
                if crypto.hash_stored(str(item.id)) != item.sha256:
                    yield f"{item.reference} does not match its recorded hash"
            except crypto.VaultError as error:
                yield f"{item.reference}: {error}"

    rule("hashes", "Every stored file matches its recorded SHA-256", hash_problems(), len(items))
    ids = [e.id for e in items]
    events = session.scalar(select(func.count()).select_from(CustodyEvent).where(CustodyEvent.evidence_id.in_(ids))) if ids else 0
    rule("custody", "Every file has a complete and signed custody history",
         (f"{e.reference}: {problem or 'no history'}" for e in items if (history := custody.load(session, e.id)) is not None and ((problem := custody._first_problem(history)) or not history)), events or 0)
    rule("labels", f"Every record carries the label {dataset.label}", [
        *(f"{r.reference} is labelled {r.origin}" for r in [*made, *items, *cases] if r.origin != origin),
        *(f"{o.name} does not say what it is" for o in orgs.values() if ("synthetic" if dataset.label == SYNTHETIC else dataset.label.replace("_", " ").lower()) not in o.name.lower())],
        len(made) + len(items) + len(cases) + len(orgs))
    rule("complete", "No record is empty or malformed", (
        f"{i.reference} is incomplete" for i in made if not i.title.strip() or len(i.description) < 20 or i.category not in CATEGORIES or i.severity not in SEVERITIES), len(made))
    seen: set = set()
    rule("duplicates", "No incident appears twice",
         (f"{i.reference} repeats another record" for i in made if (key := (i.org_id, i.title, i.description, i.occurred_at)) in seen or seen.add(key)), len(made))
    rows = session.scalar(select(func.count()).select_from(DatasetRecord).where(DatasetRecord.dataset_id == dataset.id)) or 0
    if rows:
        repeated = session.scalar(select(DatasetRecord.row).where(DatasetRecord.dataset_id == dataset.id).group_by(DatasetRecord.row).having(func.count() > 1).limit(1))
        rule("rows", "Every imported row is stored once", [f"Row {repeated} is stored twice"] if repeated else [], rows)
    can_sign_in = session.scalar(select(User.email).where(User.org_id.in_(orgs), User.active, User.email.endswith("@synthetic.invalid")).limit(1)) if orgs else None
    rule("accounts", "Generated accounts cannot sign in", [f"{can_sign_in} is active"] if can_sign_in else [], len(orgs))
    return {"passed": sum(r["passed"] for r in rules), "total": len(rules), "checked_at": at.isoformat(), "rules": rules}
