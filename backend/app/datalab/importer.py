"""Imports public research datasets from CSV or JSON.

A dataset row is a research record. It is never presented as an attack on somebody here, a column the adapter does
not know is kept but not used, and nothing in a file is opened, resolved or contacted.
"""

import csv
import io
import ipaddress
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..ai import indicators as ioc
from ..geo import NOT_STATED, STATES
from ..models import Dataset, DatasetRecord, Incident, User, now
from ..services import correlation, files, incidents
from . import PUBLIC, SYNTHETIC, datasets

MAX_MB, MAX_ROWS, MAX_COLUMNS, MAX_CELL = 10, 20_000, 200, 2_000
KEEP_ROWS, KEEP_INCIDENTS, KEEP_LINKS = 2_000, 150, 100


@dataclass(frozen=True)
class Adapter:
    name: str
    about: str
    result: str  # what the valid rows become
    fields: dict[str, tuple[bool, str, tuple[str, ...]]]  # field: (required, label, usual column names)
    signature: frozenset[str] = frozenset()  # columns that only this dataset has
    source: dict = field(default_factory=dict)
    captured: str = ""  # used when rows have no time of their own
    formats: tuple[str, ...] = ()


ADAPTERS = {
    "cic-ids2017": Adapter(
        "CIC-IDS2017", "Network flows with attack labels, recorded in a test network in July 2017.", "One incident for each attack label. Normal traffic is counted, not imported.",
        {"label": (True, "Attack label", ("label",)), "source_ip": (False, "Source address", ("source ip", "src ip")), "destination_ip": (False, "Destination address", ("destination ip", "dst ip")),
         "destination_port": (False, "Destination port", ("destination port", "dst port")), "protocol": (False, "Protocol", ("protocol",)), "time": (False, "Time", ("timestamp",))},
        frozenset({"flow duration", "total fwd packets", "label"}),
        {"name": "CIC-IDS2017, Canadian Institute for Cybersecurity, University of New Brunswick", "url": "https://www.unb.ca/cic/datasets/ids-2017.html",
         "licence": "Publicly available for researchers. Cite Sharafaldin, Lashkari and Ghorbani, ICISSP 2018"}, "2017-07-03", ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M:%S %p")),
    "unsw-nb15": Adapter(
        "UNSW-NB15", "Network flows with nine attack families, made in a test range in 2015.", "One incident for each attack family. Normal traffic is counted, not imported.",
        {"label": (True, "Attack family", ("attack_cat", "attack cat")), "source_ip": (False, "Source address", ("srcip",)), "destination_ip": (False, "Destination address", ("dstip",)),
         "destination_port": (False, "Destination port", ("dsport",)), "protocol": (False, "Protocol", ("proto",)), "time": (False, "Time (Unix seconds)", ("stime",))},
        frozenset({"attack_cat", "proto", "service"}),
        {"name": "UNSW-NB15, UNSW Canberra", "url": "https://research.unsw.edu.au/projects/unsw-nb15-dataset", "licence": "Free for academic research. Commercial use needs the authors' agreement. Cite Moustafa and Slay, MilCIS 2015"},
        "2015-02-17"),
    "phishing-urls": Adapter(
        "Phishing link list", "A list of links reported as phishing, such as an export from PhishTank or the PhiUSIIL dataset.", "One incident that names up to 100 of the links. All of them stay unchecked and unclickable.",
        {"url": (True, "Link", ("url", "link", "phish_url")), "label": (False, "Phishing or not", ("label", "status", "class", "type", "result")), "time": (False, "Reported at", ("submission_time", "date", "dateadded", "date_added", "verification_time")),
         "target": (False, "Imitated brand", ("target", "brand"))},
        frozenset({"phish_id", "url"}), {}, "", ("%Y-%m-%d %H:%M:%S",)),
    "incidents": Adapter(
        "Incident list", "One row for each reported incident. Also reads the JSON export of this Data Lab.", "One incident for each valid row.",
        {"title": (True, "Title", ("title", "name", "summary", "incident")), "description": (True, "Description", ("description", "details", "notes", "narrative")),
         "category": (True, "Type of attack", ("category", "type", "attack_type", "incident_type", "attack type")), "severity": (False, "Severity", ("severity", "priority", "impact")),
         "time": (True, "Date", ("detected_at", "occurred_at", "date", "timestamp", "incident_date")), "status": (False, "Status", ("status", "state_of_case")), "state": (False, "State in India", ("state",))},
        frozenset(), {}, "", ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y", "%d-%m-%Y")),
}
NORMAL = {"benign", "normal", "legitimate", "safe", "good", "0", "", "-", "no", "false"}
PHISHING_WORDS = {"phishing", "phish", "bad", "malicious", "1", "yes", "true", "online", "verified"}
CATEGORY_WORDS = [  # the first match wins
    ("phishing", ("phish", "smish", "spoof")), ("ransomware", ("ransom",)), ("ddos", ("ddos", "dos", "denial", "hulk", "slowloris", "goldeneye", "slowhttp")),
    ("insider_threat", ("insider",)), ("suspicious_login", ("suspicious login", "suspicious_login", "patator", "brute", "password guess", "login")),
    ("data_breach", ("breach", "leak", "exfil")), ("account_compromise", ("account", "takeover", "credential")),
    ("malware", ("malware", "trojan", "virus", "worm", "backdoor", "shellcode", "bot")), ("financial_fraud", ("fraud", "scam")),
    ("unauthorized_access", ("unauthori", "intrusion", "exploit", "infiltration", "web attack", "xss", "sql", "heartbleed")),
    ("suspicious_network", ("network", "scan", "recon", "probe", "fuzz", "analysis", "generic", "traffic")),
]
SEVERITY_WORDS = {"critical": "critical", "severe": "critical", "high": "high", "major": "high", "medium": "medium", "moderate": "medium", "low": "low", "minor": "low", "informational": "low"}
STATUS_WORDS = {"open": "open", "new": "open", "investigating": "investigating", "in progress": "investigating", "contained": "contained", "resolved": "resolved", "closed": "resolved"}


def category(text: str) -> str | None:
    text = text.lower().replace("-", " ")
    return next((key for key, words in CATEGORY_WORDS if any(w in text for w in words)), "other" if text.strip() == "other" else None)


# --- Reading ---

def read(stream: BinaryIO, name: str | None, size: int) -> dict:
    """Returns columns and rows as text. The file is only read as data and is not kept."""
    name = files.safe_name(name)
    extension = name.rpartition(".")[2].lower()
    if extension not in ("csv", "json"):
        raise HTTPException(422, "Choose a .csv or .json file")
    if size > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_MB} MB. Cut out a sample first: the first few thousand rows are enough")
    raw = stream.read(MAX_MB * 1024 * 1024 + 1)
    if len(raw) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_MB} MB")
    if not raw.strip():
        raise HTTPException(422, "The file is empty")
    if b"\0" in raw[:200_000]:
        raise HTTPException(422, "This does not look like a text file. Save it as UTF-8 first")
    notes = []
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
        notes.append("The file is not UTF-8. It was read as Windows text, so a few special characters may look different.")
    text = text.replace("\0", "")
    columns, rows = read_json(text) if extension == "json" else read_csv(text)
    if len(columns) > MAX_COLUMNS:
        raise HTTPException(422, f"The file has more than {MAX_COLUMNS} columns")
    if not rows:
        raise HTTPException(422, "The file has column names but no rows" if columns else "No rows were found in the file")
    if len(rows) > MAX_ROWS:
        notes.append(f"Only the first {MAX_ROWS:,} rows were read.")
        rows = rows[:MAX_ROWS]
    return {"name": name, "columns": columns, "rows": rows, "notes": notes, "synthetic": marked(rows)}


def marked(rows: list[dict]) -> bool:
    """Files that this Data Lab made say so in every row."""
    return any(row.get("data_label", "").upper() == SYNTHETIC or row.get("label", "") == SYNTHETIC for row in rows[:50])


def read_csv(text: str) -> tuple[list[str], list[dict]]:
    try:
        dialect = csv.Sniffer().sniff(text[:8_000].partition("\n")[0], ",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    try:
        lines = csv.reader(io.StringIO(text), delimiter=delimiter)
        columns = [c.strip() for c in next(lines)]
        if any(not c for c in columns) or len(set(columns)) != len(columns):
            columns = [f"{c or 'column'} ({i})" if not c or columns.count(c) > 1 else c for i, c in enumerate(columns, 1)]
        rows = []
        for line in lines:
            if not any(cell.strip() for cell in line):
                continue
            row = {c: cell.strip()[:MAX_CELL] for c, cell in zip(columns, line, strict=False)}
            if len(line) != len(columns):
                row[MALFORMED] = f"{len(line)} values for {len(columns)} columns"
            rows.append(row)
            if len(rows) > MAX_ROWS:
                break
    except csv.Error as error:
        raise HTTPException(422, f"The CSV cannot be read: {error}") from None
    return columns, rows


MALFORMED = "\0malformed"


def read_json(text: str) -> tuple[list[str], list[dict]]:
    try:
        found = json.loads(text)
    except (ValueError, RecursionError):
        raise HTTPException(422, "The JSON cannot be read. Check it for a missing bracket or comma") from None
    label = ""
    if isinstance(found, dict):
        label = str(found.get("label", ""))
        found = next((found[k] for k in ("incidents", "records", "data", "urls", "items", "results") if isinstance(found.get(k), list) and found[k]), None)
    if not isinstance(found, list):
        raise HTTPException(422, "Expected a list of records, or an object with a list named incidents, records or data")
    columns, rows = {}, []
    for item in found[: MAX_ROWS + 1]:
        if not isinstance(item, dict):
            rows.append({MALFORMED: "not an object"})
            continue
        row = {str(k)[:100]: ("" if v is None else v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))[:MAX_CELL] for k, v in item.items()}
        if label == SYNTHETIC:
            row["data_label"] = SYNTHETIC
        columns |= dict.fromkeys(row)
        rows.append(row)
    return list(columns), rows


# --- Mapping ---

def detect(columns: list[str]) -> str:
    names = {c.lower() for c in columns}
    for key, adapter in ADAPTERS.items():
        if adapter.signature and adapter.signature <= names:
            return key
    return "phishing-urls" if names & {"url", "link"} and "title" not in names else "incidents"


def suggest(adapter: Adapter, columns: list[str]) -> dict[str, str]:
    names = {c.lower(): c for c in columns}
    return {f: next((names[n] for n in usual if n in names), "") for f, (_, _, usual) in adapter.fields.items()}


def phishing_value(columns: list[str]) -> str:
    """In PhiUSIIL a 0 means phishing and a 1 means genuine, the opposite of most lists."""
    return "0" if {"URLSimilarityIndex", "label"} <= set(columns) else ""


def check_mapping(adapter: Adapter, columns: list[str], mapping: dict[str, str]) -> dict[str, str]:
    chosen = {f: c for f, c in mapping.items() if c}
    if unknown := set(chosen) - set(adapter.fields):
        raise HTTPException(422, f"Unknown field: {sorted(unknown)[0][:40]}")
    if missing := [c for c in chosen.values() if c not in columns]:
        raise HTTPException(422, f"The file has no column named {missing[0][:60]}")
    if absent := [label for f, (required, label, _) in adapter.fields.items() if required and f not in chosen]:
        raise HTTPException(422, f"Choose a column for: {', '.join(absent)}")
    return chosen


def parse_time(value: str, formats: tuple[str, ...]) -> datetime | None:
    value = value.strip()
    if value.isdigit() and len(value) in (10, 13):
        return datetime.fromtimestamp(int(value[:10]), UTC)
    try:
        found = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return found if found.tzinfo else found.replace(tzinfo=UTC)
    except ValueError:
        pass
    for form in formats:
        try:
            return datetime.strptime(value, form).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def judge(key: str, adapter: Adapter, raw: dict, phishing_is: str) -> tuple[str, list[str], dict]:
    """Returns the outcome (valid, missing, invalid, normal), the problems, and the mapped values."""
    missing = [label for f, (required, label, _) in adapter.fields.items() if required and not raw.get(f, "").strip()]
    if key in ("cic-ids2017", "unsw-nb15") and missing:
        # UNSW-NB15 leaves the family empty for normal traffic.
        return ("normal", [], {}) if key == "unsw-nb15" else ("missing", [f"{m} is empty" for m in missing], {})
    if missing:
        return "missing", [f"{m} is empty" for m in missing], {}
    problems, found = [], {f: v for f, v in raw.items() if v}
    if raw.get("time"):
        at = parse_time(raw["time"], adapter.formats)
        if at is None:
            problems.append(f"“{raw['time'][:40]}” is not a date this adapter knows")
        elif at > now():
            problems.append("The date lies in the future")
        elif at.year < 1990:
            problems.append("The date is before 1990")
        else:
            found["time"] = at.isoformat()
    for name in ("source_ip", "destination_ip"):
        if raw.get(name):
            try:
                ipaddress.ip_address(raw[name])
            except ValueError:
                problems.append(f"“{raw[name][:40]}” is not an IP address")
    if raw.get("destination_port") and not (raw["destination_port"].isdigit() and int(raw["destination_port"]) < 65_536):
        problems.append(f"“{raw['destination_port'][:20]}” is not a port")
    if key in ("cic-ids2017", "unsw-nb15"):
        if raw["label"].strip().lower() in NORMAL:
            return ("invalid", problems, {}) if problems else ("normal", [], {})
        found["category"] = category(raw["label"]) or "other"
    elif key == "phishing-urls":
        url = ioc.normalize("url", raw["url"])
        if url is None:
            problems.append("This is not a complete link that starts with http:// or https://")
        found["url"] = url or ""
        if value := raw.get("label", "").strip().lower():
            if phishing_is:
                bad = value == phishing_is.lower()
            elif value in NORMAL or value in PHISHING_WORDS:
                bad = value in PHISHING_WORDS
            else:
                bad = None
                problems.append(f"“{value[:30]}” does not say whether the link is phishing. Enter the value that means phishing")
            if bad is False and not problems:
                return "normal", [], {}
    else:
        found["category"] = category(raw["category"]) or ""
        if not found["category"]:
            problems.append(f"“{raw['category'][:40]}” is not a known type of attack")
        if raw.get("severity"):
            found["severity"] = SEVERITY_WORDS.get(raw["severity"].lower().strip(), "")
            if not found["severity"]:
                problems.append(f"“{raw['severity'][:30]}” is not a severity")
        found["status"] = STATUS_WORDS.get(raw.get("status", "").lower().strip(), "open")
        if raw.get("state") and raw["state"] not in STATES:
            problems.append(f"“{raw['state'][:40]}” is not a state or union territory")
        if len(raw["title"]) < 3 or len(raw["description"]) < 10:
            problems.append("The title or description is too short")
    return ("invalid", problems, {}) if problems else ("valid", [], found)


def evaluate(key: str, content: dict, mapping: dict[str, str], phishing_is: str = "") -> tuple[dict, list[tuple[int, dict, dict]]]:
    """The import report, and the rows worth importing as (row number, original, mapped)."""
    adapter = ADAPTERS[key]
    chosen = check_mapping(adapter, content["columns"], mapping)
    totals, problems, seen, good = Counter(), [], {}, []
    # A flow record without its own ID can truly occur twice, so there a duplicate is a row where every column is the same.
    for number, row in enumerate(content["rows"], 2 if content["name"].lower().endswith(".csv") else 1):
        if MALFORMED in row:
            outcome, why, found = "invalid", [f"Malformed: {row[MALFORMED]}"], {}
        else:
            outcome, why, found = judge(key, adapter, {f: row.get(c, "") for f, c in chosen.items()}, phishing_is)
        if outcome in ("valid", "normal"):
            identity = found["url"] if outcome == "valid" and key == "phishing-urls" else (found["title"].lower(), found["time"]) if outcome == "valid" and key == "incidents" else tuple(row.values())
            if identity in seen:
                outcome, why = "duplicate", [f"The same as row {seen[identity]}"]
            else:
                seen[identity] = number
        totals[outcome] += 1
        if outcome == "valid":
            good.append((number, row, found))
        elif why and len(problems) < 100:
            problems.append({"row": number, "outcome": outcome, "problems": why})
    report = {
        "adapter": key, "rows": len(content["rows"]), "valid": totals["valid"], "missing": totals["missing"], "invalid": totals["invalid"], "duplicates": totals["duplicate"],
        "normal": totals["normal"], "problems": problems, "mapping": chosen, "unused_columns": [c for c in content["columns"] if c not in chosen.values()], "notes": content["notes"],
    }
    return report, good


# --- Importing ---

def run(session: Session, user: User, dataset: Dataset, key: str, report: dict, good: list, captured: date | None) -> Dataset:
    dataset_id = dataset.id
    try:
        org, desk = datasets.import_org(session, dataset, dataset.name)
        day = captured or date.fromisoformat(ADAPTERS[key].captured or now().date().isoformat())
        default = datetime.combine(day, time(), UTC)
        rows = {number: DatasetRecord(dataset_id=dataset.id, row=number, data=row, mapped=found) for number, row, found in good[:KEEP_ROWS]}
        session.add_all(rows.values())
        session.flush()
        made = {"incidents": from_list, "phishing-urls": from_links}.get(key, from_flows)(session, dataset, org, desk, good, rows, default)
        correlation.refresh_many(session, made)
        datasets.describe_indicators(session, dataset, made, dataset.source["name"], unverified=dataset.label != SYNTHETIC)
        dataset.report = report | {"stored_rows": len(rows), "incidents": len(made)}
        return datasets.finish(session, dataset, user, "datalab.import")
    except BaseException:
        session.rollback()
        if left := session.get(Dataset, dataset_id):
            datasets.remove(session, left)
        raise


def add(session: Session, dataset: Dataset, org, desk: User, at: datetime, links: list[str] = (), **values) -> Incident:
    values["description"] += "\n\n[" + ("Synthetic record. This never happened." if dataset.label == SYNTHETIC else
        f"{dataset.label}: a record from {dataset.source['name']}. It does not describe an attack on any organization here.") + "]"
    data = {"severity": "medium", "status": "open", "state": NOT_STATED, "city": "", "visibility": "investigators", "occurred_at": at, "created_at": at, "org": org, "dataset_id": dataset.id} | values
    # Text from outside is not searched for indicators: only a column that the person mapped as links counts.
    incident = incidents.create(session, desk, data, [{"type": "url", "value": v} for v in links], origin=datasets.label_origin(dataset), quiet=True,
                                extract=dataset.label == SYNTHETIC and not links, link=False, plan=dataset.label == SYNTHETIC)
    if incident.status == "resolved":
        incident.resolved_at = incident.created_at
    return incident


def from_list(session, dataset, org, desk, good, rows, default) -> list[Incident]:
    made = []
    for number, _, found in good[:KEEP_INCIDENTS]:
        note = "" if found.get("severity") else "\n\nThe dataset states no severity. It is shown as medium."
        incident = add(session, dataset, org, desk, datetime.fromisoformat(found["time"]), title=found["title"][:200], description=found["description"] + note, category=found["category"],
                       severity=found.get("severity") or "medium", status=found["status"], state=found.get("state") or NOT_STATED)
        if number in rows:
            rows[number].incident_id = incident.id
        made.append(incident)
    return made


def from_links(session, dataset, org, desk, good, rows, default) -> list[Incident]:
    if not good:
        return []
    brands = Counter(f["target"] for _, _, f in good if f.get("target", "").lower() not in ("", "other"))
    threat = dataset.source.get("threat", "phishing")
    text = f"{dataset.source['name']} lists {len(good):,} links as {threat} in the imported file. "
    text += f"{min(len(good), KEEP_LINKS)} of them are attached here as unverified indicators. None was opened or checked."
    if brands:
        text += " Most often imitated, according to the dataset: " + ", ".join(f"{b[:40]} ({n})" for b, n in brands.most_common(5)) + "."
    at = max((datetime.fromisoformat(f["time"]) for _, _, f in good if f.get("time")), default=default)
    incident = add(session, dataset, org, desk, at, [f["url"] for _, _, f in good[:KEEP_LINKS]], title=f"{threat.capitalize()} links listed in {dataset.name}"[:200], description=text, category=threat)
    for record in rows.values():
        record.incident_id = incident.id
    return [incident]


def from_flows(session, dataset, org, desk, good, rows, default) -> list[Incident]:
    groups: dict[str, list] = {}
    for item in good:
        groups.setdefault(item[2]["label"].strip()[:80], []).append(item)
    made = []
    for label, group in sorted(groups.items(), key=lambda g: -len(g[1]))[:KEEP_INCIDENTS]:
        ports = Counter(f["destination_port"] for _, _, f in group if f.get("destination_port"))
        text = f"{dataset.source['name']} labels {len(group):,} of {len(good):,} imported attack flows as “{label}”. The flows were recorded in a research test network. The dataset states no severity, so it is shown as medium."
        if ports:
            text += " Most used destination ports: " + ", ".join(f"{p} ({n})" for p, n in ports.most_common(5)) + "."
        times = [datetime.fromisoformat(f["time"]) for _, _, f in group if f.get("time")]
        incident = add(session, dataset, org, desk, min(times, default=default), title=f"{label}: {len(group):,} flows in {dataset.name}"[:200], description=text, category=group[0][2]["category"])
        for number, _, _ in group:
            if number in rows:
                rows[number].incident_id = incident.id
        made.append(incident)
    return made


def default_label(content: dict) -> str:
    return SYNTHETIC if content["synthetic"] else PUBLIC
