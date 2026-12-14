from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.demo import router as demo_router
from .api.hotspots import router as hotspots_router
from .api.publish import router as publish_router
from .api.scripts import router as scripts_router
from .api.topics import router as topics_router
from .api.videos import router as videos_router
from .config import get_settings
from .db import init_db
from .schemas import HealthRead, StyleProfileRead
from .style.profiles import list_profiles

log = logging.getLogger(__name__)
settings = get_settings()

app = FastAPI(
    title="xhs-pla",
    version="0.1.0",
    description="AI 博主内容流水线：热点 -> 选题 -> 分镜 -> 视频 -> 小红书出片包",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    hotspots_router,
    topics_router,
    scripts_router,
    videos_router,
    publish_router,
    demo_router,
):
    app.include_router(router, prefix=settings.api_prefix)


@app.on_event("startup")
def _startup() -> None:
    settings.ensure_dirs()
    init_db()
    log.info("xhs-pla started: llm_backend=%s video_model=%s", settings.llm_backend, settings.video_model)


@app.get(f"{settings.api_prefix}/health", response_model=HealthRead, tags=["meta"])
def health() -> HealthRead:
    return HealthRead(
        status="ok",
        version="0.1.0",
        llm_backend=settings.llm_backend,
        video_model=settings.video_model,
    )


@app.get(
    f"{settings.api_prefix}/style-profiles",
    response_model=list[StyleProfileRead],
    tags=["meta"],
)
def style_profiles() -> list[StyleProfileRead]:
    return [StyleProfileRead(**p) for p in list_profiles()]


# The built workbench is served from the same origin so the browser needs no CORS dance.
WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"

if WEB_DIST.exists():
    assets_dir = WEB_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        """Serve the SPA shell for any non-API route.

        An unknown /api path must stay a 404: returning index.html there would turn
        every mistyped endpoint into a 200 with HTML in it, which is miserable to
        debug from the browser console.
        """
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = WEB_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
