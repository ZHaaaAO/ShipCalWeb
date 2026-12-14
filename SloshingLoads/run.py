# -*- coding: utf-8 -*-
"""
SloshingLoads Application Launcher
DNV-RU-SHIP Pt.3 Ch.10 Sec.4 Sloshing Loads Assessment
"""
import sys
import os
import socket
import argparse

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PARENT_DIR = os.path.dirname(_CURRENT_DIR)
for p in [_CURRENT_DIR, _PARENT_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

import uvicorn


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="液舱晃荡载荷与构件校核系统 (Sloshing Loads)")
    parser.add_argument("--host", default="0.0.0.0", help="监听主机 IP (默认: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8015, help="服务端口 (默认: 8015)")
    parser.add_argument("--root-path", default=os.getenv("SLOSHINGLOADS_ROOT_PATH", ""), help="企业门户子路径前缀 (如 /sloshing)")
    parser.add_argument("--reload", action="store_true", help="启用热更新模式")

    args = parser.parse_args()

    if args.root_path:
        os.environ["SLOSHINGLOADS_ROOT_PATH"] = args.root_path

    local_ip = get_local_ip()
    prefix = args.root_path.rstrip('/')

    print("=" * 72)
    print(" 🛢️ 液舱晃荡载荷与构件校核系统 (Sloshing Loads)")
    print(" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.4")
    print("=" * 72)
    print(f" 本地访问 (Local):   http://localhost:{args.port}{prefix}/")
    print(f" 局域网访问 (LAN):   http://{local_ip}:{args.port}{prefix}/")
    print(f" 接口文档 (Docs):   http://localhost:{args.port}{prefix}/docs")
    if prefix:
        print(f" 门户子路径 (Prefix): {prefix}")
    print("=" * 72)
    print(" 按 Ctrl + C 可安全停止服务。\n")

    uvicorn.run(
        "SloshingLoads.backend.app:app",
        host=args.host,
        port=args.port,
        root_path=args.root_path,
        reload=args.reload
    )


if __name__ == "__main__":
    main()
