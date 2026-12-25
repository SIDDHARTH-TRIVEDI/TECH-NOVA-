"""Attack digital twin, and the Demo & Testing Centre."""

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from .. import out
from ..audit import audit
from ..config import settings
from ..db import Db
from ..deps import CurrentUser, allow
from ..models import DemoRun, Evidence, Incident, Investigation, TwinRun, now
from ..permissions import can
from ..services import demo_tests, twin
from ..services import incidents as incident_service

twin_router = APIRouter(prefix="/api/twin", tags=["Attack digital twin"])
router = APIRouter(prefix="/api/demo", tags=["Demo and testing"])


class Controls(BaseModel):
    email_filter: bool = False
    mfa: bool = False
    segmentation: bool = False
    awareness: bool = False


def twin_out(run: TwinRun) -> dict:
    steps = twin.build(run.controls)
    return {
        "id": run.id, "controls": run.controls, "position": run.position, "total": len(steps),
        "steps": steps[: run.position], "states": twin.state_at(steps, run.position), "finished": run.position >= len(steps),
        "outcome": twin.outcome(run.controls) if run.position >= len(steps) else None, "incident_id": run.incident_id,
    }


def own_run(session, user, run_id) -> TwinRun:
    run = session.get(TwinRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(404, "Simulation not found")
    return run


@twin_router.get("/scenario")
def scenario(user: CurrentUser):
    baseline = twin.outcome({})
    return {
        "title": "Phishing campaign against a pretend bank", "email": twin.EMAIL, "nodes": twin.NODES,
        "edges": [{"source": a, "target": b} for a, b in twin.EDGES], "baseline": baseline,
        "controls": [{"key": k, "label": label, "description": text, "outcome": twin.outcome({k: True})} for k, (label, text) in twin.CONTROLS.items()],
    }


@twin_router.post("/runs", status_code=201)
def start(body: Controls, session: Db, user: CurrentUser):
    run = TwinRun(user_id=user.id, controls=body.model_dump())
    session.add(run)
    session.commit()
    return twin_out(run)


@twin_router.post("/runs/{run_id}/step")
def step(run_id: uuid.UUID, session: Db, user: CurrentUser):
    run = own_run(session, user, run_id)
    if run.position < len(twin.build(run.controls)):
        run.position += 1
        session.commit()
    return twin_out(run)


@twin_router.post("/runs/{run_id}/reset")
def reset_run(run_id: uuid.UUID, session: Db, user: CurrentUser):
    run = own_run(session, user, run_id)
    run.position, run.incident_id = 0, None
    session.commit()
    return twin_out(run)


@twin_router.post("/runs/{run_id}/incident", status_code=201, summary="Save the finished simulation as an incident marked SIMULATION")
def save_incident(run_id: uuid.UUID, session: Db, user: allow("incident.create")):
    run = own_run(session, user, run_id)
    steps = twin.build(run.controls)
    if run.position < len(steps):
        raise HTTPException(409, "Finish the simulation first")
    if run.incident_id:
        raise HTTPException(409, "This simulation was already saved")
    result = twin.outcome(run.controls)
    story = "\n".join(f"T+{s['minute']} min: {s['title']}" for s in steps)
    incident = incident_service.create(session, user, {
        "title": "SIMULATION: phishing campaign from the digital twin", "category": "phishing",
        "severity": "high" if result["compromised"] > 1 else "medium", "state": user.org.state, "city": user.org.city,
        "visibility": "organization", "occurred_at": now(), "description": f"Simulated events only. No real system was involved.\n\n{story}\n\n{twin.EMAIL}",
    }, origin="simulation")
    run.incident_id = incident.id
    session.commit()
    return {"incident": out.incident(incident)}


def run_out(run: DemoRun, focus=None) -> dict:
    return {"id": run.id, "key": run.test_key, "status": run.status, "input": run.input, "expected": run.expected, "actual": run.actual,
            "duration_ms": run.duration_ms, "logs": run.logs, "user": run.user.full_name, "created_at": run.created_at, "graph_focus": focus}


@router.get("/tests")
def tests(session: Db, user: CurrentUser):
    result = []
    for test in demo_tests.TESTS:
        last = session.scalar(select(DemoRun).where(DemoRun.test_key == test.key).order_by(DemoRun.created_at.desc()).limit(1))
        result.append({"key": test.key, "name": test.name, "description": test.description, "input": test.input,
                       "expected": test.expected, "last": last and run_out(last)})
    user_records = {
        "incidents": session.scalar(select(func.count()).select_from(Incident).where(Incident.origin.in_(("live", "simulation")))),
        "investigations": session.scalar(select(func.count()).select_from(Investigation).where(Investigation.origin == "live")),
        "evidence": session.scalar(select(func.count()).select_from(Evidence).where(Evidence.origin == "live")),
    }
    return {"tests": result, "can_reset": settings.demo_mode and can(user.role, "demo.reset"), "user_records": user_records}


@router.post("/tests/{key}", summary="Run one test")
def run_test(key: Literal[tuple(demo_tests.CHECKS)], session: Db, user: allow("demo.run")):
    record, focus = demo_tests.execute(session, user, key)
    return run_out(record, focus)


class ResetIn(BaseModel):
    confirm: str


@router.post("/reset", summary="Delete every case record and load the demo scenario again")
def reset(body: ResetIn, session: Db, user: allow("demo.reset")):
    from ..seed import reset as reset_data

    if not settings.demo_mode:
        raise HTTPException(403, "Resetting is only possible in demo mode")
    if body.confirm != "RESET":
        raise HTTPException(422, "Type RESET to confirm")
    user_id = user.id
    session.rollback()
    return reset_data(session, user_id)
