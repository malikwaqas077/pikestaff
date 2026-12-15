"""FastAPI application factory.

One service: the REST API under /api, OpenAPI docs at /docs, and the built React
front end served as static files. With PIKE_BASE_PATH set (e.g. /pikequote) the
whole app is mounted under that path for hosting behind a reverse proxy.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .api.lab import router as lab_router
from .api.routes import router
from .api.workflows import router as workflow_router
from .config import Settings
from .db import Database
from .services import actuals, providers, synthetic
from .services.capture import SpeechService
from .services.llm import LLMClient, RateLimiter, get_chat_llm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("pike")


def create_app(settings: Settings | None = None, llm: LLMClient | None | str = "auto", seed: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()
    db = Database(settings.db_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> Any:
        db.create_all()
        if seed:
            with db.session() as s:
                if llm == "auto":
                    providers.restore(app.state, s)
                made = synthetic.bootstrap(s, settings.synthetic_count)
                actuals.seed(s)
                if settings.synthetic_count >= 200:
                    from .services import patterns

                    patterns.seed(s)
                if made["synthetic"]:
                    log.info("seeded %s golden and %s synthetic quotes", made["golden"], made["synthetic"])
        yield

    app = FastAPI(
        title="Pikestaff API (Pike Textiles quote builder)",
        version="0.1.0",
        description=(
            "Configure-price-quote prototype for Pike Textiles sample books (University of Suffolk KTP technical task). "
            "Prices come only from the deterministic pricing engine; rules and rates are versioned data. "
            "Demo users are chosen with the `X-Pike-User` header (sam.designer, alex.admin, jo.approver). "
            "All costs are estimates and all history is synthetic."
        ),
        lifespan=lifespan,
    )
    app.state.db = db
    app.state.settings = settings
    app.state.llm = providers.select_client("replay") if llm == "auto" else llm
    app.state.selected = "replay"
    app.state.notice = ""
    app.state.ai_limiter = RateLimiter(settings.ai_per_hour, settings.ai_per_day)
    # The customer chat has its own client (a faster model) and its own, looser limit:
    # one conversation takes several turns.
    app.state.chat_llm = get_chat_llm(app.state.llm) if llm == "auto" else None
    app.state.chat_limiter = RateLimiter(settings.chat_per_hour, settings.chat_per_day)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.include_router(router)
    app.include_router(lab_router)
    app.include_router(workflow_router)
    app.state.speech = SpeechService()

    @app.exception_handler(ValueError)
    async def _value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    static = settings.static_dir
    if static is not None and (static / "index.html").exists():
        assets = static / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            candidate = (static / path).resolve()
            if path and candidate.is_file() and Path(static).resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    if settings.base_path:
        outer = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)  # mounted apps get no lifespan of their own
        outer.mount(settings.base_path, app)

        @outer.get("/", include_in_schema=False)
        async def root() -> RedirectResponse:
            return RedirectResponse(settings.base_path + "/")

        outer.state.inner = app
        return outer
    return app


def app_factory() -> FastAPI:
    return create_app()
