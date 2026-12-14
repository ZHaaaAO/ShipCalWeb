# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Hull Welding Check Module (WeldingCheck)
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from WeldingCheck.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("WELDINGCHECK_ROOT_PATH", "").strip()

app = FastAPI(
    title="船体结构焊接设计与校核系统 (Welding Check)",
    description="DNV-RU-SHIP Pt.3 Ch.13 船体角焊缝尺寸、相交连接、应力直接计算、专项构造与熔透形式微服务",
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
        "service": "WeldingCheck",
        "rule": "DNV-RU-SHIP Pt.3 Ch.13",
        "version": "1.0.0",
        "root_path": ROOT_PATH
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(os.path.dirname(_CURRENT_DIR), "frontend")

if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="frontend")
