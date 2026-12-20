"""RetailIQ HTTP boundary. Run one server worker for serialized refreshes."""
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import auth, datasets, insights_api, ml_api, reports, sales
from .db import engine

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app):
    auth.signing_key()
    yield


app = FastAPI(title="RetailIQ", version="1.0.0", lifespan=lifespan,
              openapi_url="/api/openapi.json", docs_url="/api/docs", redoc_url=None,
              description="Sign in at /api/auth/login, then authorize with the returned bearer token.")


@app.middleware("http")
async def audit(request: Request, call_next):
    start = time.perf_counter()
    if int(request.headers.get("content-length","0")) > 81 * 1024**2:
        return JSONResponse({"detail":"Request exceeds 81 MiB."}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    log.info("%s %s %d %.0fms", request.method, request.url.path,
             response.status_code, (time.perf_counter()-start)*1000)
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo password or file inputs back in validation errors.
    detail = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors()[:3])
    return JSONResponse({"detail": detail}, 422)


@app.exception_handler(Exception)
async def unknown(request, exc):
    log.exception("Unhandled request failure")
    return JSONResponse({"detail":"Request failed. Check the server log."}, 500)


@app.get("/api/health", tags=["System"])
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status":"ok"}


for module in (auth, datasets, sales, ml_api, insights_api, reports):
    app.include_router(module.router, prefix="/api")
