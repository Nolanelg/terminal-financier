"""FastAPI application entry point.

Run:  uvicorn app.main:app --port 8000   (from backend/)
If the frontend has been built (frontend/dist), it is served at / so the whole
terminal runs from a single process.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, get_settings
from app.core.http import UpstreamError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("terminal")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services import alerts, history

    if not get_settings().sec_user_agent:
        log.warning("SEC EDGAR: no contact set. Put TF_SEC_USER_AGENT=\"TerminalFinancier/1.0 your@email\" "
                    "in .env, otherwise the SEC may refuse requests (US filings/fundamentals).")
    tasks = []
    if not get_settings().offline:
        tasks.append(asyncio.create_task(history.loop()))
        if get_settings().alerts_enabled:
            tasks.append(asyncio.create_task(alerts.engine_loop()))
    yield
    for task in tasks:
        task.cancel()
    from app.core.http import get_http

    await get_http().aclose()


app = FastAPI(title="Terminal Financier API", version="1.0.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(UpstreamError)
async def upstream_error(_: Request, exc: UpstreamError):
    return JSONResponse(status_code=503, content={"detail": {"status": "error", "source": exc.provider,
                                                             "message": str(exc)}})


def _include_routers() -> None:
    from app.api import (alerts, calendar, centralbanks, cot, crypto, equity, etf, history, macro, market, news,
                         portfolio, rates, system, workspace)

    for mod in (system, market, equity, etf, crypto, rates, macro, centralbanks, news, calendar, portfolio,
                alerts, history, cot, workspace):
        app.include_router(mod.router)


_include_routers()

DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = DIST / path
        if path and f.is_file() and Path(f).resolve().is_relative_to(DIST.resolve()):
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
