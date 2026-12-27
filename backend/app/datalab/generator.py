"""Turns options and a seed into a plan. Nothing is stored here, and the same input always gives the same plan."""

import random
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, Field, model_validator

from ..fields import Title
from . import content, files

PRESETS = {
    "small": {"organizations": 3, "incidents": 10, "evidence_files": 3, "days": 14},
    "medium": {"organizations": 6, "incidents": 40, "evidence_files": 8, "days": 30},
    "large": {"organizations": 12, "incidents": 120, "evidence_files": 15, "days": 60},
}
LIMITS = {"organizations": 20, "incidents": 150, "evidence_files": 20, "days": 365}


class Options(BaseModel):
    name: Title = "Generated dataset"
    seed: int = Field(default=2027, ge=0, le=2_000_000_000)
    organizations: int = Field(default=3, ge=1, le=LIMITS["organizations"])
    incidents: int = Field(default=10, ge=1, le=LIMITS["incidents"])
    evidence_files: int = Field(default=3, ge=0, le=LIMITS["evidence_files"])
    days: int = Field(default=14, ge=1, le=LIMITS["days"])
    until: date | None = None  # the last day of the period. Today when empty
    categories: dict[str, int] = Field(default_factory=lambda: dict.fromkeys(content.STORIES, 1))
    severities: dict[str, int] | None = None  # empty: whatever is usual for the category

    @model_validator(mode="after")
    def check(self):
        for name, chosen, known in (("category", self.categories, content.STORIES), ("severity", self.severities or {"low": 1}, ("low", "medium", "high", "critical"))):
            if unknown := set(chosen) - set(known):
                raise ValueError(f"Unknown {name}: {sorted(unknown)[0][:40]}")
            if any(not 0 <= weight <= 100 for weight in chosen.values()) or not any(chosen.values()):
                raise ValueError(f"Give at least one {name} a share between 1 and 100")
        if self.until and self.until > datetime.now(UTC).date():
            raise ValueError("The period cannot end in the future")
        return self


def anchor(until: date | None) -> datetime:
    """The newest possible time of a record: midnight at the start of the last day, so the plan does not depend on the hour."""
    day = until or datetime.now(UTC).date()
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def organizations(rng: random.Random, count: int) -> list[dict]:
    names, result = rng.sample(content.INVENTED, count), []
    kinds = list(content.KINDS)
    offset = rng.randrange(len(kinds))
    for index, first in enumerate(names):
        kind = kinds[(index + offset) % len(kinds)]
        ending, department, contact, factors = content.KINDS[kind]
        city, state = rng.choice(content.PLACES)
        result.append({"key": f"org{index}", "name": f"{first} {ending}", "kind": kind, "city": city, "state": state, "profile": {
            "department": department, "contact_role": contact, "risk_level": rng.choice(content.RISK_LEVELS), "risk_factors": factors}})
    return result


def pick(rng: random.Random, weights: dict[str, int]) -> str:
    return rng.choices(list(weights), list(weights.values()))[0]


def plan(options: Options) -> dict:
    rng, end = random.Random(options.seed), anchor(options.until)
    orgs = organizations(rng, options.organizations)
    earlier: dict[str, list[dict]] = {}  # indicator values by category, so that some reports share them
    incidents = []
    for index in range(options.incidents):
        category = pick(rng, options.categories)
        severity = pick(rng, options.severities or dict(zip(("low", "medium", "high", "critical"), content.USUAL_SEVERITY[category], strict=True)))
        values = content.indicator_values(rng)
        if earlier.get(category) and rng.random() < 0.3:
            values = rng.choice(earlier[category])
        else:
            earlier.setdefault(category, []).append(values)
        title, text = rng.choice(content.STORIES[category])
        words = values | {
            "n": rng.randint(12, 480), "few": rng.randint(2, 9), "host": f"WS-{rng.randint(100, 999)}", "topic": rng.choice(content.TOPICS),
            "account": f"{rng.choice(('finance', 'sales', 'support', 'library', 'admissions', 'planning'))}-{rng.randint(10, 99)}",
        }
        hours = rng.uniform(1, options.days * 24)
        status = "open" if hours < 30 else pick(rng, {"open": 2, "investigating": 3, "contained": 2, "resolved": 4})
        occurred = end - timedelta(hours=hours)
        incidents.append({
            "key": f"inc{index}", "org": rng.choice(orgs)["key"], "title": title.format(**words), "description": text.format(**words), "category": category,
            "severity": severity, "status": status, "occurred_at": occurred, "created_at": occurred + timedelta(minutes=min(rng.randint(10, 600), hours * 60)),
            "resolved_after": timedelta(hours=rng.randint(4, 60)), "values": words,
        })
    incidents.sort(key=lambda i: i["occurred_at"])
    return {"orgs": orgs, "incidents": incidents, "investigations": cases(rng, orgs, incidents, options.evidence_files), "campaign": None, "story": []}


def file_case(incident: dict, org: dict, rng: random.Random) -> dict:
    return incident["values"] | {"at": incident["occurred_at"], "org": org["name"], "title": incident["title"], "description": incident["description"],
                                 "token": f"{rng.getrandbits(64):016x}"}


def cases(rng: random.Random, orgs: list[dict], incidents: list[dict], count: int) -> list[dict]:
    """Up to six files for each investigation, starting with the most serious incidents."""
    if not count:
        return []
    order = ("critical", "high", "medium", "low")
    serious = sorted(incidents, key=lambda i: (order.index(i["severity"]), i["occurred_at"]))
    by_key, kinds, result = {o["key"]: o for o in orgs}, list(files.KINDS), []
    for number in range((count + 5) // 6):
        lead = serious[number % len(serious)]
        case = file_case(lead, by_key[lead["org"]], rng)
        size = min(6, count - number * 6)
        result.append({
            "title": f"Review: {lead['title']}"[:200], "summary": f"Practice case about one incident at {by_key[lead['org']]['name']}. All of it is synthetic.",
            "incidents": [lead["key"]], "files": [(files.make(kinds[i], case, rng), lead["occurred_at"]) for i in range(size)],
            "transfer": number == 0, "note": "Compare the address in the log with other reports before drawing conclusions.",
        })
    return result


class SampleOptions(BaseModel):
    name: Title = "Evidence samples"
    seed: int = Field(default=2027, ge=0, le=2_000_000_000)
    kinds: list[str] = Field(default_factory=lambda: list(files.KINDS), min_length=1, max_length=len(files.KINDS))

    @model_validator(mode="after")
    def check(self):
        if unknown := set(self.kinds) - set(files.KINDS):
            raise ValueError(f"Unknown file type: {sorted(unknown)[0][:40]}")
        self.kinds = list(dict.fromkeys(self.kinds))
        return self


def samples(options: SampleOptions) -> dict:
    """One incident and one case, to hold the chosen files."""
    result = plan(Options(name=options.name, seed=options.seed, organizations=1, incidents=1, evidence_files=0, days=3, categories={"phishing": 1}))
    rng, lead, org = random.Random(options.seed + 1), result["incidents"][0], result["orgs"][0]
    case = file_case(lead, org, rng)
    result["investigations"] = [{
        "title": f"Evidence samples: {lead['title']}"[:200], "summary": "Holds sample files for trying the evidence functions. All of it is synthetic.", "incidents": [lead["key"]],
        "files": [(files.make(kind, case, rng), lead["occurred_at"]) for kind in options.kinds], "transfer": False, "note": "",
    }]
    return result
