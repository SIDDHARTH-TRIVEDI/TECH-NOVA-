"""Real, public threat data: the Known Exploited Vulnerabilities catalogue of CISA (USA), licensed CC0 1.0.

It is downloaded a few times a day. Nothing about this platform or its users is sent.
"""

import logging
import threading
from datetime import date

import httpx
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import write_session
from ..models import KnownVulnerability, SystemSetting, now

logger = logging.getLogger(__name__)
URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
SOURCE = {"name": "CISA Known Exploited Vulnerabilities", "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog", "licence": "CC0 1.0"}


class Entry(BaseModel):
    """The download is outside our control, so every field is checked before it is stored."""

    cve: str = Field(alias="cveID", pattern=r"^CVE-\d{4}-\d{4,10}$")
    vendor: str = Field(alias="vendorProject", max_length=200)
    product: str = Field(max_length=200)
    name: str = Field(alias="vulnerabilityName", max_length=400)
    description: str = Field(alias="shortDescription", max_length=5000)
    action: str = Field(alias="requiredAction", max_length=5000)
    notes: str = Field(default="", max_length=5000)
    date_added: date = Field(alias="dateAdded")
    due_date: date | None = Field(default=None, alias="dueDate")
    ransomware: str = Field(default="Unknown", alias="knownRansomwareCampaignUse")


class Catalogue(BaseModel):
    version: str = Field(alias="catalogVersion", max_length=40)
    vulnerabilities: list[dict] = Field(min_length=1, max_length=50_000)


def _remember(session: Session, **changes) -> None:
    row = session.get(SystemSetting, "feed")
    if row is None:
        row = SystemSetting(key="feed", value={})
        session.add(row)
    row.value = row.value | changes


def status(session: Session) -> dict:
    row = session.get(SystemSetting, "feed")
    total = session.scalar(select(func.count()).select_from(KnownVulnerability))
    return {"enabled": settings.threat_feed, "total": total, "updated_at": None, "error": None} | (row.value if row else {}) | {"source": SOURCE}


def store(session: Session, content: dict) -> int:
    """Adds new entries and updates changed ones. Returns how many are new."""
    catalogue = Catalogue.model_validate(content)
    known = {row.cve: row for row in session.scalars(select(KnownVulnerability))}
    added = skipped = 0
    for raw in catalogue.vulnerabilities:
        try:
            entry = Entry.model_validate(raw)
        except ValidationError:
            skipped += 1
            continue
        values = entry.model_dump() | {"ransomware": entry.ransomware.strip().lower() == "known"}
        row = known.get(entry.cve)
        if row is None:
            known[entry.cve] = KnownVulnerability(**values)
            session.add(known[entry.cve])
            added += 1
        else:
            for key, value in values.items():
                if getattr(row, key) != value:
                    setattr(row, key, value)
    if skipped:
        logger.warning("Skipped %s unreadable entries of the vulnerability feed", skipped)
    _remember(session, updated_at=now().isoformat(), version=catalogue.version, error=None)
    session.commit()
    return added


def refresh() -> bool:
    try:
        response = httpx.get(URL, timeout=30, follow_redirects=True, headers={"User-Agent": "sentinel-core"})
        response.raise_for_status()
        content = response.json()
        with write_session() as session:
            added = store(session, content)
        logger.info("Vulnerability feed updated, %s new", added)
        return True
    except (httpx.HTTPError, ValueError) as error:  # ValueError covers bad JSON and an unexpected format
        logger.warning("Vulnerability feed not updated: %s", type(error).__name__)
        with write_session() as session:
            _remember(session, error="The last download failed. It is tried again automatically.")
            session.commit()
        return False


class Updater:
    HOURS, RETRY_MINUTES = 6, 10

    def __init__(self):
        self._stop = threading.Event()

    def start(self) -> None:
        if settings.threat_feed:
            self._stop.clear()
            threading.Thread(target=self._run, name="threat-feed", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                updated = refresh()
            except Exception:
                logger.exception("Vulnerability feed failed, will retry")
                updated = False
            self._stop.wait(self.HOURS * 3600 if updated else self.RETRY_MINUTES * 60)


updater = Updater()
