# -*- coding: utf-8 -*-
"""
Ship Calculation Applications - Master Orchestration Launcher (总控启动器)
Simultaneously starts and manages all standalone calculation modules for the Corporate Portal.
"""
import sys
import os
import subprocess
import time
import socket
import signal

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

# 独立微应用服务注册表 (全部 10 大门户计算应用)
APPS_CONFIG = [
    {
        "name": "车辆甲板车轮载荷与构件寻优 (Wheeldeck)",
        "dir": "Wheeldeck",
        "entry": "Wheeldeck.backend.app:app",
        "port": 8010,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.5",
    },
    {
        "name": "艏部冲击载荷与构件校核系统 (Bow Impact)",
        "dir": "BowImpact",
        "entry": "BowImpact.backend.app:app",
        "port": 8011,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3]",
    },
    {
        "name": "船底砰击载荷与构件校核系统 (Bottom Slamming)",
        "dir": "BottomSlamming",
        "entry": "BottomSlamming.backend.app:app",
        "port": 8012,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [1]",
    },
    {
        "name": "船艉砰击载荷与构件校核系统 (Stern Slamming)",
        "dir": "SternSlamming",
        "entry": "SternSlamming.backend.app:app",
        "port": 8013,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [2]",
    },
    {
        "name": "液舱晃荡载荷与构件校核系统 (Sloshing Loads)",
        "dir": "SloshingLoads",
        "entry": "SloshingLoads.backend.app:app",
        "port": 8014,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.2 & 3",
    },
    {
        "name": "规范最小构件厚度与屈曲校核系统 (Min Thickness)",
        "dir": "MinThickness",
        "entry": "MinThickness.backend.app:app",
        "port": 8015,
        "rule": "DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.10 Sec.4",
    },
    {
        "name": "肘板设计与截面力学校核系统 (Bracket Design)",
        "dir": "BracketDesign",
        "entry": "BracketDesign.backend.app:app",
        "port": 8016,
        "rule": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10",
    },
    {
        "name": "船体结构焊接设计与校核系统 (Welding Check)",
        "dir": "WeldingCheck",
        "entry": "WeldingCheck.backend.app:app",
        "port": 8017,
        "rule": "DNV-RU-SHIP Pt.3 Ch.13",
    },
    {
        "name": "专项船体结构校核系统 (Special Hull)",
        "dir": "SpecialHull",
        "entry": "SpecialHull.backend.app:app",
        "port": 8018,
        "rule": "DNV-RU-SHIP Pt.3 Ch.10 Sec.6",
    },
    {
        "name": "船舶运动与空间加速度场计算系统 (Ship Motion)",
        "dir": "ShipMotion",
        "entry": "ShipMotion.backend.app:app",
        "port": 8019,
        "rule": "DNV-RU-SHIP Pt.3 Ch.4 Sec.3",
    },
]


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


def is_port_in_use(port: int) -> bool:
    """检查指定端口是否已被占用"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    local_ip = get_local_ip()
    processes = []

    print("=" * 80)
    print(" 🚢 企业门户 - 船舶结构计算微服务集群总控启动器 (全部 10 大模块)")
    print("=" * 80)

    for cfg in APPS_CONFIG:
        port = cfg["port"]
        name = cfg["name"]
        app_dir = os.path.join(_CURRENT_DIR, cfg["dir"])

        if not os.path.isdir(app_dir):
            print(f"[-] 目录不存在，跳过: {cfg['dir']}")
            continue

        if is_port_in_use(port):
            print(f"[!] 警告: 端口 {port} 已被占用，跳过启动 {name}")
            continue

        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            cfg["entry"],
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
        ]

        p = subprocess.Popen(cmd, cwd=_CURRENT_DIR)
        processes.append((cfg, p))
        print(f"[+] 正在启动 [{name}] -> 端口: {port} (PID: {p.pid})")
        time.sleep(0.4)

    print("\n" + "=" * 80)
    print(" 🚀 各独立计算应用服务运行状态一览表 (可直接配置到图1企业门户菜单中):")
    print("=" * 80)
    for cfg in APPS_CONFIG:
        port = cfg["port"]
        print(f"• {cfg['name']}")
        print(f"  - 规范出处: {cfg['rule']}")
        print(f"  - 本机访问: http://localhost:{port}/")
        print(f"  - 局域网访问: http://{local_ip}:{port}/")
        print(f"  - API 文档: http://localhost:{port}/docs\n")
    print("=" * 80)
    print(" 按 Ctrl + C 可一键安全停止所有服务进程...\n")

    def signal_handler(sig, frame):
        print("\n[*] 正在平稳终止所有计算微服务进程...")
        for cfg, p in processes:
            try:
                p.terminate()
            except Exception:
                pass
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    try:
        while True:
            time.sleep(1)
            # 监控子进程存活状态
            for cfg, p in processes:
                ret = p.poll()
                if ret is not None:
                    print(f"[!] 注意: 服务 [{cfg['name']}] (PID: {p.pid}) 已意外退出，返回码: {ret}")
    except KeyboardInterrupt:
        signal_handler(None, None)


if __name__ == "__main__":
    main()
