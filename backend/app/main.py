"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import (
    admin, auth, catalog, customers, dashboard, data, model, outreach, predict,
    reports,
)
from app.config import settings
from app.database.session import db_flavour, init_db
from app.ml.predictor import get_predictor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)
logger = logging.getLogger("telecom-upsell")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    logger.info("Database backend: %s", db_flavour())

    # Load the model ONCE (spec section 39) - never per request.
    predictor = get_predictor()
    if predictor.ready:
        logger.info("Prediction service ready (model v%s)", predictor.model_version)
    else:
        logger.warning("Prediction service NOT ready: %s", predictor.load_error)

    # Overlay any admin-tuned business rules stored in the database.
    try:
        from app.database.session import SessionLocal
        from app.models.entities import BusinessRule
        with SessionLocal() as db:
            stored = {r.key: r.value for r in db.query(BusinessRule).all()}
        if stored:
            predictor.apply_business_rules(stored)
            logger.info("Applied %d stored business rule group(s)", len(stored))
    except SQLAlchemyError as exc:
        logger.warning("Could not load business rules: %s", exc)

    yield
    logger.info("Shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    description=("Predict, explain, prioritise, act and track telecom upsell "
                 "opportunities. React -> FastAPI -> ML -> MySQL."),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def timing_and_logging(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Process-Time-ms"] = f"{duration_ms:.1f}"
    if duration_ms > 1500:
        logger.warning("Slow request %s %s took %.0f ms",
                       request.method, request.url.path, duration_ms)
    return response


# --------------------------------------------------------------------------
# Error handling - readable messages, no stack traces leaked to the client
# --------------------------------------------------------------------------
@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        field = " -> ".join(str(p) for p in err["loc"] if p not in ("body", "query"))
        errors.append({"field": field or "request", "message": err["msg"]})
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Please correct the highlighted fields.", "errors": errors})


@app.exception_handler(SQLAlchemyError)
async def database_handler(_: Request, exc: SQLAlchemyError):
    logger.exception("Database error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "A database error occurred. Please try again."})


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
for _router in (auth.router, dashboard.router, customers.router, predict.router,
                outreach.router, data.router, model.router, reports.router,
                admin.router, catalog.router):
    app.include_router(_router, prefix=settings.API_PREFIX)


@app.get("/api/health", tags=["system"])
def health():
    predictor = get_predictor()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "database": db_flavour(),
        "model_ready": predictor.ready,
        "model_version": predictor.model_version if predictor.ready else None,
    }


@app.get("/", tags=["system"])
def root():
    return {"name": settings.APP_NAME, "docs": "/docs", "health": "/api/health"}
