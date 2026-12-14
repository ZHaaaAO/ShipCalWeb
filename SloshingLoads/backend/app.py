# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Sloshing Loads & Scantling Assessment Module (SloshingLoads)
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from SloshingLoads.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("SLOSHINGLOADS_ROOT_PATH", "").strip()

app = FastAPI(
    title="液舱晃荡载荷与构件校核系统 (Sloshing Loads)",
    description="DNV-RU-SHIP Pt.3 Ch.10 Sec.4 常规液舱晃荡压力、大型液舱冲击载荷、舱壁板格与骨材模数校核前后端分离系统",
    version="2.0.0",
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
        "service": "SloshingLoads",
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.4",
        "version": "2.0.0",
        "root_path": ROOT_PATH,
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_FRONTEND_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "..", "frontend"))

if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
