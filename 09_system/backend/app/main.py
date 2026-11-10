"""FallGuard API - hệ thống MLOps phát hiện té ngã qua camera.

Chạy (dev):  cd 09_system/backend && uvicorn app.main:app --reload
Tài liệu API: http://localhost:8000/docs
"""
import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .api import alerts, auth, cameras, family, models_api, ops, retrain, stats, users, video_tests, worker, ws
from .core.config import SYSTEM_DIR, get_settings
from .core.db import Base, engine, ensure_columns
from .services import background, prom
from .services.realtime import hub

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)   # tạo bảng còn thiếu (SQLite khi dev, PostgreSQL khi chạy Docker)
    ensure_columns()                   # thêm cột mới vào bảng đã có (DB cũ)
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(background.bootstrap)
    hub.bind_loop(asyncio.get_running_loop())
    task = asyncio.create_task(background.loop())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


app = FastAPI(title=f"{settings.app_name} API", version="1.0.0", lifespan=lifespan,
              description="Hệ thống MLOps phát hiện té ngã qua camera quan sát - KLTN IUH")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, users.router, cameras.router, alerts.router, stats.router, stats.mon, models_api.router,
          models_api.audit, models_api.mlflow_api, ops.router, family.router, retrain.router, video_tests.router, video_tests.worker, worker.router, ws.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.app_name}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(prom.render(), media_type="text/plain; version=0.0.4")


# Phục vụ bản build của web (09_system/web/dist) cùng cổng với API khi triển khai một máy
WEB_DIST = SYSTEM_DIR / "web" / "dist"
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = WEB_DIST / path
        return FileResponse(f if path and f.is_file() and WEB_DIST in f.resolve().parents else WEB_DIST / "index.html")
