"""SENTINEL DATA LAB. Exists in demo mode only: outside it no role has the permission."""

import csv
import hashlib
import io
import json
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import crypto, out
from ..access import get_evidence, get_incident
from ..audit import audit
from ..config import settings
from ..datalab import LIVE_FEED, PUBLIC, SYNTHETIC, ai_checks, connectors, datasets, files, generator, importer, quality, samples, scenarios, suite
from ..db import Db, write_session
from ..deps import allow, get_or_404
from ..fields import Line, Title
from ..ledger import get_ledger
from ..models import Dataset, TestRun, ThreatAnalysis, now
from ..permissions import can
from ..security import RateLimit, ai_limit
from ..services import custody, pdf
from ..services import evidence as evidence_service
from ..ai import indicators as ioc
from ..ai import providers
from ..services import correlation
from .evidence import MODIFICATIONS, modify

router = APIRouter(prefix="/api/data-lab", tags=["Data Lab"])
LabUser = allow("datalab.use")
_jobs = RateLimit(12, 60)


def begin(user) -> None:
    if not settings.demo_mode:
        raise HTTPException(403, "The Data Lab only works in demo mode")
    if not _jobs.allow(str(user.id)):
        raise HTTPException(429, "Too many jobs in one minute. Wait a moment and try again")


def find(session, key: uuid.UUID) -> Dataset:
    return get_or_404(session, Dataset, key, "Dataset")


@router.get("", summary="Totals, all counted from stored records")
def overview(session: Db, user: LabUser):
    items = session.scalars(select(Dataset).order_by(Dataset.number.desc())).all()
    last = session.scalar(select(TestRun).where(TestRun.finished_at.is_not(None)).order_by(TestRun.number.desc()).limit(1))
    return {
        "totals": datasets.counts(session) | {"datasets": len(items), "test_runs": datasets.finished_runs(session)},
        "datasets": [datasets.summary(session, d) for d in items], "distribution": datasets.distribution(session),
        "last_run": last and suite.out(last) | {"results": []}, "environment": suite.environment(session),
        "presets": generator.PRESETS, "limits": generator.LIMITS, "can_reset": can(user.role, "datalab.reset"),
        "scenarios": [{"key": k} | {f: s[f] for f in ("letter", "title", "about", "minutes")} for k, s in scenarios.SCENARIOS.items()],
        "file_kinds": files.KINDS, "staff": "Reports come from switched-off accounts of the generated organizations. Cases and evidence are handled by the demo investigators.",
    }


# --- Generating ---

@router.post("/datasets", status_code=201, summary="Generate a dataset from options and a seed")
def generate(body: generator.Options, session: Db, user: LabUser):
    begin(user)
    with datasets.one_job():
        plan = generator.plan(body)
        until = generator.anchor(body.until).date()  # stored, so that the same data can be made again on another day
        dataset = datasets.start(session, user, body.name, "generated", SYNTHETIC, seed=body.seed, options=body.model_dump(mode="json") | {"until": until.isoformat()})
        return datasets.summary(session, datasets.build(session, user, dataset, plan))


@router.post("/scenarios/{key}", status_code=201, summary="Create one of the four complete scenarios")
def run_scenario(key: Literal[tuple(scenarios.SCENARIOS)], session: Db, user: LabUser):
    begin(user)
    with datasets.one_job():
        item, plan = scenarios.SCENARIOS[key], scenarios.plan(key)
        dataset = datasets.start(session, user, f"Scenario {item['letter']}: {item['title']}", "scenario", SYNTHETIC, scenario=key, seed=scenarios.SEED,
                                 options={"story": plan["story"], "analysis": plan["analysis"], "minutes": item["minutes"]})
        return datasets.summary(session, datasets.build(session, user, dataset, plan))


@router.post("/evidence-samples", status_code=201, summary="Create sample evidence files in a case of their own")
def evidence_samples(body: generator.SampleOptions, session: Db, user: LabUser):
    begin(user)
    with datasets.one_job():
        dataset = datasets.start(session, user, body.name, "evidence", SYNTHETIC, seed=body.seed, options=body.model_dump(mode="json"))
        return datasets.summary(session, datasets.build(session, user, dataset, generator.samples(body)))


# --- One dataset ---

@router.get("/datasets/{dataset_id}")
def read(dataset_id: uuid.UUID, session: Db, user: LabUser):
    dataset = find(session, dataset_id)
    return datasets.summary(session, dataset) | datasets.content_for(session, dataset, user) | {
        "quality": dataset.quality, "report": dataset.report, "blockers": datasets.blockers(session, dataset),
        "sees_evidence": can(user.role, "evidence.view"), "can_reset": can(user.role, "datalab.reset"),
    }


@router.get("/datasets/{dataset_id}/records", summary="Imported rows as they were read")
def read_records(dataset_id: uuid.UUID, session: Db, user: LabUser, limit: Annotated[int, Query(ge=1, le=500)] = 50):
    return datasets.records(session, find(session, dataset_id), limit)


@router.get("/datasets/{dataset_id}/export", summary="Download a dataset. Evidence files are listed with their hash, not included")
def export(dataset_id: uuid.UUID, user: LabUser, form: Literal["json", "csv"] = "json"):
    with write_session() as session:  # the download is written to the audit log
        content, kind, name = datasets.export(session, find(session, dataset_id), user, form)
        session.commit()
    return Response(content, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/datasets/{dataset_id}/quality", summary="Check the data quality rules again")
def check_quality(dataset_id: uuid.UUID, session: Db, user: LabUser):
    dataset = find(session, dataset_id)
    dataset.quality = quality.check(session, dataset)
    session.commit()
    return dataset.quality


@router.post("/datasets/{dataset_id}/analyze", status_code=201, summary="Analyse the scenario's message with the platform's copilot")
def analyze(dataset_id: uuid.UUID, session: Db, user: LabUser):
    dataset = find(session, dataset_id)
    if "analysis" not in dataset.options:
        raise HTTPException(409, "Only scenarios have a message to analyse")
    if not ai_limit.allow(str(user.id)):
        raise HTTPException(429, "Too many analyses. Wait a minute and try again.")
    kind, text = dataset.options["analysis"]
    first = datasets.content_for(session, dataset, user)["incidents"][:1]
    seen = correlation.sightings(session, ioc.extract(text))
    session.commit()  # frees the database while a model works
    result, label, uses_ai = providers.analyze(text, kind, seen)
    if first:
        get_incident(session, user, first[0]["id"])  # it may have been removed meanwhile
    analysis = ThreatAnalysis(user_id=user.id, input_type=kind, input_text=text, engine=label, uses_ai=uses_ai, result=result, incident_id=first[0]["id"] if first else None, origin="synthetic")
    session.add(analysis)
    audit(session, user, "copilot.analyze", dataset.reference, f"{result['category']}, {result['risk_score']}/100, {label}", entity=analysis)
    session.commit()
    session.refresh(analysis)
    return out.analysis(analysis) | {"mode": "AI_MODEL" if uses_ai else "RULE_BASED_DEMO"}


@router.get("/datasets/{dataset_id}/custody", summary="Every evidence file with its history, checked now")
def read_custody(dataset_id: uuid.UUID, session: Db, user: LabUser):
    if not can(user.role, "evidence.view"):
        raise HTTPException(403, "Your role cannot see evidence")
    result = []
    for item in datasets.content_for(session, find(session, dataset_id), user)["evidence"]:
        events = custody.load(session, item["id"])
        result.append(item | {"check": custody.check(session, item["id"], events), "events": [out.custody_event(e) for e in events]})
    ledger = get_ledger()
    return {"evidence": result, "ledger": {"label": ledger.label, "is_blockchain": ledger.is_blockchain} | ledger.status(session)}


class TamperIn(BaseModel):
    evidence_id: uuid.UUID
    how: Literal[tuple(MODIFICATIONS)] = "flip_byte"


@router.post("/datasets/{dataset_id}/tamper", summary="Change a copy in memory and compare it. The original is only read")
def tamper(dataset_id: uuid.UUID, body: TamperIn, session: Db, user: LabUser):
    item = get_evidence(session, user, body.evidence_id)
    if item.dataset_id != dataset_id or not can(user.role, "evidence.verify"):
        raise HTTPException(404, "This evidence is not part of the dataset")
    try:
        content = b"".join(crypto.read(str(item.id)))
    except crypto.VaultError as error:
        raise HTTPException(409, str(error)) from None
    changed, label = modify(content, body.how)
    stem, dot, extension = item.filename.rpartition(".")
    first = evidence_service.verify(session, item, user)
    second = evidence_service.verify(session, item, user, (f"{stem}-changed{dot}{extension}", hashlib.sha256(changed).hexdigest()))
    return {
        "evidence": {"id": item.id, "reference": item.reference, "filename": item.filename}, "change": label, "changed_bytes": sum(a != b for a, b in zip(content, changed, strict=False)) + abs(len(content) - len(changed)),
        "original": out.verification(first), "copy": out.verification(second), "detected": second.result == "fail", "original_unchanged": crypto.hash_stored(str(item.id)) == item.sha256,
        "ledger": out.ledger_info(item.ledger_mode, item.ledger_tx, item.ledger_block),
    }


# --- Importing ---

@router.get("/imports", summary="Supported datasets, sample files and limits")
def import_options(user: LabUser):
    return {
        "adapters": [{"key": k, "name": a.name, "about": a.about, "result": a.result, "source": a.source, "captured": a.captured,
                      "fields": [{"key": f, "required": need, "label": label} for f, (need, label, _) in a.fields.items()]} for k, a in importer.ADAPTERS.items()],
        "samples": [{"name": n, "about": samples.ABOUT[n]} for n in samples.FILES],
        "limits": {"megabytes": importer.MAX_MB, "rows": importer.MAX_ROWS, "stored_rows": importer.KEEP_ROWS, "incidents": importer.KEEP_INCIDENTS},
    }


@router.get("/imports/samples/{name}")
def sample(name: str, user: LabUser):
    if name not in samples.FILES:
        raise HTTPException(404, "Sample not found")
    return Response(samples.FILES[name], media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/imports/preview", summary="Read a file and suggest a mapping. Nothing is stored")
def preview(file: UploadFile, user: LabUser):
    content = importer.read(file.file, file.filename, file.size or 0)
    adapter = importer.detect(content["columns"])
    return {
        "name": content["name"], "columns": content["columns"], "rows": len(content["rows"]), "notes": content["notes"], "adapter": adapter, "label": importer.default_label(content),
        "preview": [{c: row.get(c, "") for c in content["columns"]} for row in content["rows"][:8]], "phishing_value": importer.phishing_value(content["columns"]),
        "suggestions": {k: importer.suggest(a, content["columns"]) for k, a in importer.ADAPTERS.items()},
    }


AdapterKey = Literal[tuple(importer.ADAPTERS)]


def parse_mapping(text: str) -> dict[str, str]:
    try:
        found = json.loads(text)
    except ValueError:
        found = None
    if not isinstance(found, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in found.items()):
        raise HTTPException(422, "The column choice cannot be read")
    return found


@router.post("/imports/check", summary="Validate every row with the chosen columns. Nothing is stored")
def check_import(file: UploadFile, user: LabUser, adapter: Annotated[AdapterKey, Form()], mapping: Annotated[str, Form(max_length=5000)], phishing_value: Annotated[Line, Form()] = ""):
    content = importer.read(file.file, file.filename, file.size or 0)
    return importer.evaluate(adapter, content, parse_mapping(mapping), phishing_value)[0]


@router.post("/imports", status_code=201, summary="Import the valid rows")
def run_import(file: UploadFile, session: Db, user: LabUser, adapter: Annotated[AdapterKey, Form()], mapping: Annotated[str, Form(max_length=5000)], name: Annotated[Title, Form()],
               source_name: Annotated[Title, Form()], source_url: Annotated[Line, Form(pattern=r"^(https?://\S+)?$")] = "", licence: Annotated[Line, Form()] = "",
               captured: Annotated[date | None, Form()] = None, phishing_value: Annotated[Line, Form()] = ""):
    begin(user)
    if captured and captured > now().date():
        raise HTTPException(422, "The date cannot be in the future")
    content = importer.read(file.file, file.filename, file.size or 0)
    label = importer.default_label(content)
    if label == PUBLIC and not licence:
        raise HTTPException(422, "Write down the licence or terms of the dataset. If you do not know them, write “unknown”")
    report, good = importer.evaluate(adapter, content, parse_mapping(mapping), phishing_value)
    if not good:
        raise HTTPException(422, "No valid row was found, so nothing was imported. Check the chosen columns")
    with datasets.one_job():
        dataset = datasets.start(session, user, name, "import", label, options={"adapter": adapter, "file": content["name"]},
                                 source={"name": source_name, "url": source_url, "licence": licence or "Made by the Data Lab", "retrieved_at": now().isoformat()})
        return datasets.summary(session, importer.run(session, user, dataset, adapter, report, good, captured))


# --- Live sources ---

@router.get("/connectors")
def list_connectors(session: Db, user: LabUser):
    return connectors.status(session)


@router.post("/connectors/{key}/fetch", status_code=201, summary="Download the newest entries of a live feed")
def fetch(key: Literal[tuple(connectors.SOURCES)], session: Db, user: LabUser):
    begin(user)
    with datasets.one_job():
        content = connectors.fetch(session, key)
        source = connectors.SOURCES[key]
        report, good = importer.evaluate("phishing-urls", content, {"url": "url"} | {f: c for f, c in (("time", "dateadded"), ("time", "submission_time"), ("target", "target")) if c in content["columns"]})
        if not good:
            raise HTTPException(502, f"{source['name']} sent no usable entry. Nothing was imported")
        at = now()
        dataset = datasets.start(session, user, f"{source['name']}, {at:%d %b %Y %H:%M} UTC", "feed", LIVE_FEED, options={"connector": key},
                                 source={"name": source["name"], "url": source["url"], "licence": source["licence"], "retrieved_at": at.isoformat(), "threat": source["threat"]})
        return datasets.summary(session, importer.run(session, user, dataset, "phishing-urls", report, good, None))


# --- AI checks ---

@router.get("/ai-checks")
def list_ai_checks(user: LabUser):
    return {"engine": providers.describe(), "checks": [ai_checks.describe(k) for k in ai_checks.CHECKS]}


@router.post("/ai-checks/{key}", summary="Ask the copilot one prepared question")
def run_ai_check(key: Literal[tuple(ai_checks.CHECKS)], session: Db, user: LabUser):
    if not ai_limit.allow(str(user.id)):
        raise HTTPException(429, "Too many analyses. Wait a minute and try again.")
    result = ai_checks.run(session, key)
    audit(session, user, "datalab.ai_check", key, f"{'passed' if result['passed'] else 'failed'}, {result['mode']}, {result['engine']}")
    session.commit()
    return result


# --- Automated tests ---

class RunIn(BaseModel):
    categories: list[Literal[tuple(suite.CATEGORIES)]] = Field(default=[], max_length=len(suite.CATEGORIES))


@router.get("/tests", summary="All tests and the latest runs")
def tests(session: Db, user: LabUser):
    runs = session.scalars(select(TestRun).order_by(TestRun.number.desc()).limit(10)).all()
    return {"categories": suite.CATEGORIES, "tests": suite.catalogue(), "environment": suite.environment(session), "runs": [suite.out(r) | ({} if i == 0 else {"results": []}) for i, r in enumerate(runs)]}


@router.post("/runs", status_code=201, summary="Start a run. Each test is then executed with /next")
def start_run(session: Db, user: LabUser, body: RunIn = RunIn()):
    begin(user)
    return suite.out(suite.start(session, user, body.categories))


@router.post("/runs/{run_id}/next", summary="Execute the next test of a run")
def next_test(run_id: uuid.UUID, session: Db, user: LabUser):
    run = get_or_404(session, TestRun, run_id, "Test run")
    if run.user_id != user.id:
        raise HTTPException(403, "Only the person who started a run can continue it")
    code = suite.out(run)["next"]
    if code is None:
        return suite.out(run)
    session.commit()  # the test sends requests of its own, which must be able to write
    result = suite.execute(code, user.id)
    session.execute(select(TestRun.id).where(TestRun.id == run_id).with_for_update())  # two windows cannot save the same run at once
    session.refresh(run)
    if code not in {r["code"] for r in run.results}:
        run.results = [*run.results, result]
    if len(run.results) == len(run.planned):
        run.finished_at = now()
        totals = suite.out(run)["totals"]
        audit(session, user, "datalab.test_run", run.reference, ", ".join(f"{n} {s}" for s, n in totals.items()), "success" if not totals["FAIL"] else "alert", entity=run)
    session.commit()
    return suite.out(run)


@router.get("/runs/{run_id}")
def read_run(run_id: uuid.UUID, session: Db, user: LabUser):
    return suite.out(get_or_404(session, TestRun, run_id, "Test run"))


@router.get("/runs/{run_id}/report.csv")
def run_csv(run_id: uuid.UUID, session: Db, user: LabUser):
    run = get_or_404(session, TestRun, run_id, "Test run")
    rows = [{"run": run.reference, "id": r["code"], "category": r["category"], "name": r["name"], "description": r["about"], "expected": r["expected"], "actual": r["actual"], "status": r["status"],
             "duration_ms": r["duration_ms"], "time_utc": r["at"], "error": r["error"]} for r in run.results]
    return Response(datasets.table(rows), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{run.reference}.csv"'})


@router.get("/runs/{run_id}/report.pdf")
def run_pdf(run_id: uuid.UUID, session: Db, user: LabUser):
    run = get_or_404(session, TestRun, run_id, "Test run")
    shown = suite.out(run)
    totals, env = shown["totals"], run.environment
    sections = [
        ("Result", {"Run": run.reference, "Started": pdf.when(run.created_at), "Finished": pdf.when(run.finished_at) if run.finished_at else "Not finished", "Started by": run.user.full_name,
                    "Totals": ", ".join(f"{n} {s}" for s, n in totals.items()) + f", {len(run.planned)} planned"}),
        ("Environment", {"Mode": env["mode"], "Database": env["database"], "Ledger": f"{env['ledger']} ({'online' if env['ledger_online'] else 'offline'})", "Analysis engine": env["ai"]}),
        ("Problems", [f"{r['code']} {r['name']}: {r['error'] or r['actual']}" for r in run.results if r["status"] == "FAIL"]),
        ("Tests", run.results and [["Test", "Expected", "What happened", "Result"]] + [[f"{r['code']} {r['name']} ({r['category']})", r["expected"], r["actual"], f"{r['status']}, {r['duration_ms']} ms"] for r in run.results]),
        ("How to read this", "Every line was measured by running the platform. SKIPPED means that the test does not apply here, and PENDING that an answer is still missing. Neither counts as passed."),
    ]
    content = pdf.build(f"Test report {run.reference}", "SENTINEL DATA LAB, automated tests on synthetic records", sections, demo=True)
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{run.reference}.pdf"'})


# --- Reset ---

class ResetIn(BaseModel):
    dataset_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    confirm: str


@router.post("/reset", summary="Delete the selected datasets, and nothing else")
def reset(body: ResetIn, session: Db, user: allow("datalab.reset")):
    begin(user)
    if body.confirm != "RESET":
        raise HTTPException(422, "Type RESET to confirm")
    with datasets.one_job():
        return {"removed": datasets.reset(session, user, body.dataset_ids)}
