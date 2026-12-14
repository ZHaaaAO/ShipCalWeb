# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Ship Motions & Accelerations Module (ShipMotion)
DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from ShipMotion.backend.routers import calculate, batch, export_report

ROOT_PATH = os.getenv("SHIPMOTION_ROOT_PATH", "").strip()

app = FastAPI(
    title="船舶运动与空间加速度场计算系统 (Ship Motion)",
    description="DNV-RU-SHIP Pt.3 Ch.4 Sec.3 空间三维动态加速度场与 6 大极值工况包络独立前后端分离微服务",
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

# 注册子路由
app.include_router(calculate.router)
app.include_router(batch.router)
app.include_router(export_report.router)


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "ShipMotion",
        "rule": "DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4",
        "version": "2.0.0",
        "root_path": ROOT_PATH,
    }


_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(os.path.dirname(_CURRENT_DIR), "frontend")

if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="frontend")
