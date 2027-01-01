import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from . import logs
from .audit import client_ip, request_id
from .chain.contracts import NotReady
from .chain.worker import worker
from .config import settings
from .db import read_session, replica, upgrade_database, write_session
from .ledger import LedgerUnavailable, get_ledger
from .routers import admin, auth, chain, dashboard, datalab, demo, evidence, feed, incidents, intel, investigations, rooms
from .seed import prepare
from .services.custody import recorder
from .services.feed import updater

logs.configure()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_database()
    with write_session() as session:
        prepare(session)
    if replica:
        replica.start()
    recorder.start()
    worker.start()
    updater.start()
    yield
    updater.stop()
    worker.stop()
    recorder.stop()
    if replica:
        replica.stop()


app = FastAPI(
    title="SENTINEL CORE API",
    version="1.0.0",
    lifespan=lifespan,
    description=(
        "Prototype for cyber threat intelligence and digital evidence. **Not connected to any government system.**\n\n"
        "Use **Authorize** and sign in to try requests. Every rule about roles and organizations is enforced here, not in the website.\n\n"
        "A matching SHA-256 hash shows a file is identical to the recorded one. It does not show the file was genuine when collected."
    ),
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
for router in (
    auth.router, dashboard.router, incidents.router, incidents.tasks_router, intel.router, evidence.router, evidence.custody_router,
    evidence.lab_router, investigations.router, rooms.router, feed.router, demo.twin_router, demo.router,
    datalab.router, chain.router, chain.wallet_router, admin.router,
):
    app.include_router(router, dependencies=[Depends(auth.swagger_login)])


@app.middleware("http")
async def protect(request: Request, call_next):
    started = time.perf_counter()
    client_ip.set(request.client.host if request.client else "")
    request_id.set(uuid.uuid4().hex)
    status = 500
    try:
        response = await answer(request, call_next)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id.get()
        return response
    finally:
        logs.request_finished(request.method, request.url.path, status, time.perf_counter() - started, client_ip.get())


async def answer(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        length = request.headers.get("content-length", "")
        if "chunked" in request.headers.get("transfer-encoding", "") or (length.isdigit() and int(length) > 501 * 1024 * 1024):
            return JSONResponse({"detail": "The request is too large"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, error: RequestValidationError):
    """One readable sentence, plus the fields, and never the submitted values."""
    fields = {}
    for item in error.errors():
        name = ".".join(str(part) for part in item["loc"][1:]) or "request"
        fields[name] = item["msg"].removeprefix("Value error, ")
    first = next(iter(fields.items()))
    return JSONResponse({"detail": f"{first[0].replace('_', ' ').capitalize()}: {first[1]}", "fields": fields}, 422)


@app.exception_handler(IntegrityError)
async def conflict(request: Request, error: IntegrityError):
    logger.warning("%s %s conflicted", request.method, request.url.path)
    return JSONResponse({"detail": "This was changed by someone else at the same time. Reload and try again."}, 409)


@app.exception_handler(NotReady)
async def not_ready(request: Request, error: NotReady):
    return JSONResponse({"detail": str(error)}, 503)


@app.exception_handler(LedgerUnavailable)
@app.exception_handler(DBAPIError)
async def unavailable(request: Request, error: Exception):
    logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
    return JSONResponse({"detail": "A required service is unavailable. Try again shortly."}, 503)


@app.exception_handler(Exception)
async def unexpected(request: Request, error: Exception):
    # The details stay in the log.
    return JSONResponse({"detail": "Something went wrong on the server. The error was logged."}, 500)


@app.get("/api/health", tags=["Overview and analytics"])
def health():
    try:
        with read_session() as session:
            session.execute(text("select 1"))
            ledger = get_ledger()
            online = ledger.status(session)["online"]
    except DBAPIError:
        raise HTTPException(503, "The database is unavailable") from None
    # Without D1 everything can still be read, so the service stays up. Docker asks every few seconds: no call to D1 here.
    saving = replica.online if replica else True
    return {"status": "ok" if online and saving else "degraded", "ledger": ledger.mode, "ledger_online": online, "demo_mode": settings.demo_mode,
            "database": settings.database_backend, "database_online": saving}
