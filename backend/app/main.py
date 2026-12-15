"""SkinSense API.

Run from backend/:  uvicorn app.main:app --reload
Serves the artifacts built by `python ml/build_all.py` (loaded once at startup).
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from .config import get_settings
from .routers import clusters, products, recommend, system
from .services.store import Store

TAGS = [
    {"name": "products", "description": "Search, detail, ingredient-similar products and cheaper dupes."},
    {"name": "recommend", "description": "Personalized recommendations and ingredient-list analysis."},
    {"name": "clusters", "description": "K-Means product groups and the 2D product map."},
    {"name": "insights", "description": "What drives product ratings (gradient boosting model)."},
    {"name": "system", "description": "Health and filter metadata."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    t0 = time.perf_counter()
    app.state.store = Store(settings.data_dir)
    app.state.load_seconds = time.perf_counter() - t0
    yield


app = FastAPI(
    title="SkinSense API",
    version="1.0.0",
    description="Skincare recommendations from ingredient similarity, review sentiment, product "
                "clusters and a ratings model, served from precomputed artifacts.",
    openapi_tags=TAGS,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Process-Time-Ms"],
)


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - t0) * 1000:.1f}"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """Standard FastAPI 422 body plus a one-line `message` that's easy to show."""
    errors = exc.errors()
    parts = []
    for e in errors:
        loc = ".".join(str(x) for x in e["loc"] if x not in ("body", "query", "path"))
        parts.append(f"{loc}: {e['msg']}" if loc else e["msg"])
    return JSONResponse(status_code=422, content=jsonable_encoder(
        {"detail": errors, "message": "; ".join(parts)}))


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    """404s and hand-raised 422s: `detail` (FastAPI's usual field) + the same `message`."""
    return JSONResponse(status_code=exc.status_code, headers=getattr(exc, "headers", None),
                        content={"detail": exc.detail, "message": str(exc.detail)})


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


for r in (products.router, recommend.router, clusters.router, system.router):
    app.include_router(r)
