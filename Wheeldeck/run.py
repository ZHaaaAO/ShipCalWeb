# -*- coding: utf-8 -*-
"""
Wheeldeck One-Click Web Server Launcher
Provides support for Local, LAN, and Corporate Portal reverse-proxy deployment.
"""
import sys
import os
import socket
import argparse

# 确保当前目录及其父目录均在 Python 模块搜索路径中
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PARENT_DIR = os.path.dirname(_CURRENT_DIR)
for p in [_CURRENT_DIR, _PARENT_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

import uvicorn


def get_local_ip():
    """获取本机局域网通信 IP 地址"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="车辆甲板轮印载荷计算与轻量化优化")
    parser.add_argument("--host", default="0.0.0.0", help="监听主机 IP (默认: 0.0.0.0，支持局域网直接访问)")
    parser.add_argument("--port", type=int, default=8000, help="服务端口 (默认: 8000)")
    parser.add_argument("--root-path", default=os.getenv("WHEELDECK_ROOT_PATH", ""), help="反向代理前缀路径 (如 /wheeldeck，企业门户子路径部署时使用)")
    parser.add_argument("--reload", action="store_true", help="启用代码热更新调试模式")

    args = parser.parse_args()

    # 若指定了 root-path，注入环境变量以供 FastAPI 初始化
    if args.root_path:
        os.environ["WHEELDECK_ROOT_PATH"] = args.root_path

    local_ip = get_local_ip()
    prefix = args.root_path.rstrip('/')

    print("=" * 72)
    print(" 🚗 车辆甲板轮印载荷计算与轻量化优化")
    print(" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 ")
    print("=" * 72)
    print(f" 本地访问地址 (Local):   http://localhost:{args.port}{prefix}/")
    print(f" 局域网访问 (LAN IP):    http://{local_ip}:{args.port}{prefix}/")
    print(f" 交互式 API 文档 (Docs): http://localhost:{args.port}{prefix}/docs")
    if prefix:
        print(f" 反向代理子路径 (Prefix): {prefix}")
    print("=" * 72)
    print(" 按 Ctrl + C 可安全停止服务。\n")

    uvicorn.run(
        "Wheeldeck.backend.app:app",
        host=args.host,
        port=args.port,
        root_path=args.root_path,
        reload=args.reload
    )


if __name__ == "__main__":
    main()

