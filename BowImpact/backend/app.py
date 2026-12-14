# -*- coding: utf-8 -*-
"""
FastAPI Application Entry for Bow Impact Assessment Module (BowImpact)
Supports Local, LAN, and Corporate Portal reverse proxy / iframe deployment.
"""
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from BowImpact.backend.routers import calculate, batch, export_report

# 支持通过环境变量配置企业门户子路径反向代理前缀 (如 /bow_impact)
ROOT_PATH = os.getenv("BOWIMPACT_ROOT_PATH", "").strip()

app = FastAPI(
    title="艏部砰击载荷与构件校核系统 (Bow Impact)",
    description="DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3] 艏部外飘砰击压力、外板厚度、骨材与主要支撑构件 PSM 校核前后端分离微服务",
    version="1.1.0",
    root_path=ROOT_PATH,
)

# 允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 门户 iframe 嵌入兼容性中间件：允许被外部门户页面 iframe 嵌套
class PortalIframeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "ALLOWALL"
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        # 移除可能阻断 iframe 的安全头
        if "Content-Security-Policy" in response.headers:
            csp = response.headers["Content-Security-Policy"]
            if "frame-ancestors" in csp:
                del response.headers["Content-Security-Policy"]
        return response


app.add_middleware(PortalIframeMiddleware)

# 注册 API 路由
app.include_router(calculate.router)
app.include_router(batch.router)
app.include_router(export_report.router)


@app.get("/api/health", tags=["System"])
def health_check():
    """系统健康检查端点 (供企业门户网关与探针调用)"""
    return {
        "status": "healthy",
        "service": "BowImpact",
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3]",
        "version": "1.1.0",
    }


# 挂载前端静态文件目录
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(STATIC_DIR):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")
