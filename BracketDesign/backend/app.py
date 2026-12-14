# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Bracket Design & Section Mechanics Module (BracketDesign)
DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from BracketDesign.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("BRACKETDESIGN_ROOT_PATH", "").strip()

app = FastAPI(
    title="肘板设计与截面力学校核系统 (Bracket Design)",
    description="DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10 骨材端部肘板设计、现有校核、防倾肘板与截面力学微服务",
    version="1.1.0",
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
        # 禁用深度浏览器缓存，确保版本更新即时生效
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response


app.add_middleware(PortalIframeMiddleware)

app.include_router(calculate.router)
app.include_router(batch.router)
app.include_router(export_report.router)


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "BracketDesign",
        "rule": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10",
        "version": "1.1.0",
        "root_path": ROOT_PATH
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(os.path.dirname(_CURRENT_DIR), "frontend")

if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="frontend")
