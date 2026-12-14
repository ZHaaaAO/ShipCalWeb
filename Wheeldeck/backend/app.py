# -*- coding: utf-8 -*-
"""
FastAPI Application Entry & Configuration for Wheeldeck
Supports local dev, LAN access, and company portal reverse proxy deployment.
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from Wheeldeck.backend.routers import calculate, profiles, export_excel

# 支持通过环境变量动态配置反向代理前缀 (如 /wheeldeck 或 /apps/wheeldeck)
ROOT_PATH = os.getenv("WHEELDECK_ROOT_PATH", "").strip()

app = FastAPI(
    title="Wheeldeck - 车辆甲板车轮载荷与构件寻优系统",
    description="DNV-RU-SHIP Pt.3 Ch.10 Sec.5 车辆与车轮载荷甲板计算、多甲板构件遗传算法寻优与截面校核前后端分离系统",
    version="1.0.0",
    root_path=ROOT_PATH,
)

# 允许跨域请求 (便于前后端分离独立部署、局域网访问或跨域门户接入)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
app.include_router(calculate.router)
app.include_router(profiles.router)
app.include_router(export_excel.router)


@app.get("/api/health", tags=["System"])
def health_check():
    """企业门户与反向代理健康检查端点"""
    return {
        "status": "healthy",
        "service": "Wheeldeck",
        "root_path": ROOT_PATH,
        "version": "1.0.0"
    }


# 挂载前端静态文件目录 (自适应直接运行模式)
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_FRONTEND_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "..", "frontend"))

if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")

