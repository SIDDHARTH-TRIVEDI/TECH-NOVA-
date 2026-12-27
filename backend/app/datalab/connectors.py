"""Optional downloads from live threat feeds. The Data Lab works completely without them.

Only text is downloaded. Links in it are stored, shown unclickable, and never opened. A record is labelled LIVE_FEED
only after it really arrived. Keys come from the environment and never appear in answers, logs or errors.
OpenPhish is left out on purpose: its terms do not allow use in a threat intelligence platform.
"""

import csv
import logging
from datetime import datetime, timedelta

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import KnownVulnerability, SystemSetting, now
from ..services import feed

logger = logging.getLogger(__name__)
ROWS, MAX_BYTES = 50, 3_000_000

SOURCES = {
    "urlhaus": {
        "name": "URLhaus by abuse.ch", "about": "Links that spread malware, reported in the last 30 days.", "url": "https://urlhaus.abuse.ch/api/", "key_name": "URLHAUS_AUTH_KEY", "minutes": 5, "threat": "malware",
        "licence": "Free under the abuse.ch fair use principles. Commercial use may need a subscription",
    },
    "phishtank": {
        "name": "PhishTank", "about": "Links that volunteers confirmed as phishing. Updated every hour.", "url": "https://phishtank.org/developer_info.php", "key_name": "PHISHTANK_APP_KEY", "minutes": 60, "threat": "phishing",
        "licence": "See the PhishTank terms of use before passing the data on",
    },
}


def _key(name: str) -> str:
    return {"urlhaus": settings.urlhaus_auth_key, "phishtank": settings.phishtank_app_key}[name]


def _last(session: Session) -> dict:
    row = session.get(SystemSetting, "connectors")
    return row.value if row else {}


def status(session: Session) -> list[dict]:
    last, known = _last(session), feed.status(session)
    result = [{"key": k, "configured": bool(_key(k)), "last_fetch": last.get(k)} | {f: s[f] for f in ("name", "about", "url", "key_name", "minutes", "licence")} for k, s in SOURCES.items()]
    result.append({"key": "cisa", "configured": known["enabled"], "last_fetch": known["updated_at"], "key_name": None, "minutes": 360, "name": feed.SOURCE["name"], "url": feed.SOURCE["url"],
                   "licence": feed.SOURCE["licence"], "about": f"Security holes that attackers use now. {session.scalar(select(func.count()).select_from(KnownVulnerability)):,} entries are stored.",
                   "page": "/app/vulnerabilities"})
    return result


def _lines(url: str, agent: str) -> list[str]:
    """Reads only as much as needed, so a huge file cannot fill the memory."""
    lines, size = [], 0
    with httpx.stream("GET", url, timeout=20, follow_redirects=True, headers={"User-Agent": agent}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            size += len(line)
            lines.append(line[:5_000])
            if len(lines) > ROWS + 60 or size > MAX_BYTES:
                break
    return lines


def fetch(session: Session, name: str) -> dict:
    """Returns the download in the form that the importer reads."""
    source, key = SOURCES[name], _key(name)
    if not key:
        raise HTTPException(409, f"This source needs a free key. Put it in .env as {source['key_name']} and restart")
    last = _last(session).get(name)
    if last and datetime.fromisoformat(last) > now() - timedelta(minutes=source["minutes"]):
        raise HTTPException(429, f"{source['name']} asks for at least {source['minutes']} minutes between downloads")
    address, agent = {
        "urlhaus": (f"https://urlhaus-api.abuse.ch/v2/files/exports/{key}/recent.csv", "sentinel-core"),
        "phishtank": (f"https://data.phishtank.com/data/{key}/online-valid.csv", "phishtank/sentinel-core"),
    }[name]
    session.commit()  # frees the database during the download
    try:
        lines = _lines(address, agent)
    except httpx.HTTPStatusError as error:
        logger.warning("%s answered with status %s", source["name"], error.response.status_code)
        raise HTTPException(502, f"{source['name']} refused the download (status {error.response.status_code}). Check the key and the limits. Nothing was imported") from None
    except httpx.HTTPError as error:  # the message can contain the address, and with it the key
        logger.warning("%s could not be reached: %s", source["name"], type(error).__name__)
        raise HTTPException(502, f"{source['name']} could not be reached. Nothing was imported, and everything else keeps working") from None
    comments = [line for line in lines if line.startswith("#")]
    body = [line for line in lines if line and not line.startswith("#")]
    if name == "urlhaus":  # the column names are the last comment line
        columns = [c.strip().strip('"') for c in (comments[-1].lstrip("# ") if comments else "").split(",")]
    else:
        columns, body = next(csv.reader(body[:1]), []), body[1:]
    rows = [dict(zip(columns, (cell.strip()[:2_000] for cell in row), strict=False)) for row in csv.reader(body[:ROWS])]
    if "url" not in columns or not rows:
        raise HTTPException(502, f"{source['name']} answered in an unknown format. Nothing was imported")
    row = session.get(SystemSetting, "connectors") or SystemSetting(key="connectors", value={})
    row.value = row.value | {name: now().isoformat()}
    session.add(row)
    return {"name": f"{name}.csv", "columns": columns, "rows": rows, "notes": [f"The newest {len(rows)} entries were downloaded."], "synthetic": False}
