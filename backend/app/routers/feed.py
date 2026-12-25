"""Live public threat data."""

import re
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from ..db import Db
from ..deps import CurrentUser
from ..models import KnownVulnerability
from ..services import feed

router = APIRouter(prefix="/api/vulnerabilities", tags=["Live threat feed"])
NEWEST = (KnownVulnerability.date_added.desc(), KnownVulnerability.cve.desc())


def vulnerability(v: KnownVulnerability) -> dict:
    return {"cve": v.cve, "vendor": v.vendor, "product": v.product, "name": v.name, "description": v.description, "action": v.action,
            "links": sorted(set(re.findall(r"https://[^\s;,<>\"]+", v.notes)))[:10],
            "date_added": v.date_added, "due_date": v.due_date, "ransomware": v.ransomware}


@router.get("/latest", summary="The newest entries, for the public start page. Public data only")
def latest(session: Db):
    rows = session.scalars(select(KnownVulnerability).order_by(*NEWEST).limit(5))
    return feed.status(session) | {"items": [vulnerability(v) for v in rows]}


@router.get("", summary="Vulnerabilities that attackers are known to use, newest first")
def search(session: Db, user: CurrentUser, q: Annotated[str, Query(max_length=100)] = "", ransomware: bool = False,
           offset: Annotated[int, Query(ge=0, le=100_000)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 25):
    where = []
    for word in q.replace("\0", "").split()[:6]:
        where.append(or_(*(column.icontains(word, autoescape=True) for column in (
            KnownVulnerability.cve, KnownVulnerability.vendor, KnownVulnerability.product, KnownVulnerability.name, KnownVulnerability.description))))
    if ransomware:
        where.append(KnownVulnerability.ransomware)
    found = session.scalar(select(func.count()).select_from(KnownVulnerability).where(*where))
    rows = session.scalars(select(KnownVulnerability).where(*where).order_by(*NEWEST).offset(offset).limit(limit))
    return feed.status(session) | {"found": found, "items": [vulnerability(v) for v in rows]}
