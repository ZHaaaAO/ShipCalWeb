# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Stern Slamming Assessment Module (SternSlamming)
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from SternSlamming.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("STERNSLAMMING_ROOT_PATH", "").strip()

app = FastAPI(
    title="船艉砰击载荷与构件校核系统 (Stern Slamming)",
    description="DNV-RU-SHIP Pt.3 Ch.10 Sec.3 [2] 艉部砰击设计压力、外板厚度、纵骨与主要支撑构件 PSM 校核前后端分离微服务",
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
        "service": "SternSlamming",
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.3 [2]",
        "version": "1.0.0",
        "root_path": ROOT_PATH,
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_FRONTEND_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "..", "frontend"))

if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
