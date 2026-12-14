# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Special Hull Structures Module (SpecialHull)
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from SpecialHull.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("SPECIALHULL_ROOT_PATH", "").strip()

app = FastAPI(
    title="专项船体结构校核系统 (Special Hull)",
    description="DNV-RU-SHIP Pt.3 Ch.10 Sec.6 首柱、螺旋桨柱、海底门箱、侧推器筒、机械基座、箱式冷却器、靠泊撞击与破浪板独立微服务",
    version="1.0.0",
    root_path=ROOT_PATH,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PortalIframeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "ALLOWALL"
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        if "Content-Security-Policy" in response.headers:
            csp = response.headers["Content-Security-Policy"]
            if "frame-ancestors" in csp:
                del response.headers["Content-Security-Policy"]
        return response


app.add_middleware(PortalIframeMiddleware)

app.include_router(calculate.router)
app.include_router(batch.router)
app.include_router(export_report.router)


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "SpecialHull",
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.6",
        "version": "1.0.0",
        "root_path": ROOT_PATH
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(os.path.dirname(_CURRENT_DIR), "frontend")

if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="frontend")
