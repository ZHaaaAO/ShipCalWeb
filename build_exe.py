# -*- coding: utf-8 -*-
"""
PyInstaller 一键自动打包脚本 (One-Click Build Script for Ship Rules Calculator)
=============================================================================
功能:
  将本独立规范计算工具（DNV-RU-SHIP 各章节、ABS 规范、多级导航树与计算模板）
  一键打包为便携独立可执行文件 (.exe)。

使用方法:
  1. 默认独立文件夹目录模式 (推荐, 启动秒开且最稳定):
     python build_exe.py
  2. 调试模式 (保留控制台黑框以观察日志输出):
     python build_exe.py --console
  3. 单文件便携模式:
     python build_exe.py --onefile
  4. 深度清理旧缓存并重新打包:
     python build_exe.py --clean-all
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def find_preferred_python() -> str:
    """自动探测包含 PyInstaller 和 customtkinter 的 Python 解释器路径"""
    current_py = sys.executable
    try:
        import PyInstaller  # type: ignore # noqa: F401
        import customtkinter  # type: ignore # noqa: F401
        return current_py
    except ImportError:
        pass

    candidates = [
        r"D:\miniconda3\envs\ship_gui\python.exe",
        r"C:\miniconda3\envs\ship_gui\python.exe",
        r"D:\miniconda3\python.exe",
        r"C:\miniconda3\python.exe",
        r"D:\anaconda3\python.exe",
        r"C:\anaconda3\python.exe",
        os.path.expanduser(r"~\miniconda3\envs\ship_gui\python.exe"),
        os.path.expanduser(r"~\miniconda3\python.exe"),
    ]

    for cand in candidates:
        cand_path = Path(cand)
        if cand_path.is_file():
            try:
                ret = subprocess.run(
                    [str(cand_path), "-c", "import PyInstaller, customtkinter; print('OK')"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if ret.returncode == 0 and "OK" in ret.stdout:
                    return str(cand_path)
            except Exception:
                continue

    return current_py


def format_size(num_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:.2f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} TB"


def get_dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    for entry in path.rglob("*"):
        if entry.is_file():
            total += entry.stat().st_size
    return total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="船舶规范计算工具箱 (Ship Rules Calculator) PyInstaller 自动化打包工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="打包为单个 .exe 文件 (默认生成独立目录便于启动提速)",
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="保留控制台窗口 (默认无控制台窗口 --windowed)",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="清理 PyInstaller 编译缓存",
    )
    parser.add_argument(
        "--clean-all",
        action="store_true",
        help="彻底清理 build/ 与 dist/ 历史产物并重新打包",
    )
    parser.add_argument(
        "--name",
        type=str,
        default="ShipRulesCalculator",
        help="生成的可执行文件名 (默认: ShipRulesCalculator)",
    )
    return parser.parse_args()


def build():
    args = parse_args()
    root_dir = Path(__file__).resolve().parent
    python_exe = find_preferred_python()

    print("=" * 72)
    print(" 🚀 船舶规范计算工具箱 (Ship Rules Calculator) 一键自动打包程序")
    print("=" * 72)
    print(f"[*] 根目录路径 : {root_dir}")
    print(f"[*] Python环境 : {python_exe}")
    print(f"[*] 目标产物名 : {args.name}")

    # 1. 核心文件检查
    entry_script = root_dir / "Ship_Calc_main.py"
    if not entry_script.is_file():
        entry_script = root_dir / "main.py"
    if not entry_script.is_file():
        print(f"[!] 错误: 未找到主入口程序 {entry_script}")
        return

    assets_dir = root_dir / "assets"
    abs_workbook = assets_dir / "templates" / "tank bhd.xlsx"
    if not abs_workbook.is_file():
        print(f"[!] 警告: 缺少 ABS 模板 {abs_workbook}")

    ship_profiles_file = root_dir / "ship_profiles.json"

    # 2. 清理旧产物
    build_dir = root_dir / "build" / args.name
    dist_dir = root_dir / "dist" / args.name if not args.onefile else root_dir / "dist"

    if args.clean_all:
        print("[*] 正在执行深度清理 (--clean-all)...")
        shutil.rmtree(root_dir / "build", ignore_errors=True)
        if args.onefile:
            single_exe = root_dir / "dist" / f"{args.name}.exe"
            if single_exe.exists():
                try:
                    single_exe.unlink()
                except Exception:
                    pass
        else:
            shutil.rmtree(root_dir / "dist" / args.name, ignore_errors=True)
        print("[√] 旧编译与发布目录清理完成。")

    build_dir.mkdir(parents=True, exist_ok=True)

    # 3. 构造数据文件映射
    add_datas = [
        ("assets", "assets"),
    ]
    if ship_profiles_file.is_file():
        add_datas.append(("ship_profiles.json", "."))

    # 4. 构造 PyInstaller 命令行
    cmd = [
        python_exe, "-m", "PyInstaller",
        "--noconfirm",
        f"--name={args.name}",
        f"--paths={root_dir}",
    ]

    if args.onefile:
        cmd.append("--onefile")
        print("[*] 打包模式: 单文件便携版 (--onefile)")
    else:
        cmd.append("--onedir")
        print("[*] 打包模式: 独立文件夹目录版 (--onedir, 启动秒开)")

    if args.console:
        cmd.append("--console")
        print("[*] 窗口模式: 控制台调试模式 (--console)")
    else:
        cmd.append("--windowed")
        print("[*] 窗口模式: 无控制台黑框模式 (--windowed)")

    if args.clean or args.clean_all:
        cmd.append("--clean")

    # 应用图标
    logo_icon = assets_dir / "images" / "branding" / "logo.ico"
    if logo_icon.is_file():
        cmd.extend(["--icon", str(logo_icon)])
        print(f"[*] 绑定应用图标: {logo_icon}")

    # 数据资源
    for src, dst in add_datas:
        cmd.extend(["--add-data", f"{src};{dst}"])

    # 隐藏导入列表
    hidden_imports = [
        "customtkinter",
        "PIL",
        "PIL.Image",
        "PIL.ImageTk",
        "PIL._tkinter_finder",
        "tkinter",
        "tkinter.ttk",
        "tkinter.filedialog",
        "tkinter.messagebox",
        "openpyxl",
        "numpy",
        "core",
        "core.engine",
        "core.rules",
        "core.rules.dnv",
        "core.rules.abs",
        "core.models",
        "core.registry",
        "apps.desktop_gui",
        "apps.desktop_gui.workspaces",
        "apps.desktop_gui.data_bus",
        "apps.desktop_gui.dynamic_form",
        "apps.desktop_gui.views.dnv.min_thickness_cal",
        "apps.desktop_gui.views.dnv.bracket_ui",
        "apps.desktop_gui.views.dnv.bracket_pages",
        "apps.desktop_gui.views.dnv.bow_impact_ui",
        "apps.desktop_gui.views.dnv.bow_scantling_ui",
        "apps.desktop_gui.views.dnv.bottom_slamming_ui",
        "apps.desktop_gui.views.dnv.stern_slamming_ui",
        "apps.desktop_gui.views.dnv.sloshing_pressure_ui",
        "apps.desktop_gui.views.dnv.large_tank_impact_ui",
        "apps.desktop_gui.views.dnv.sloshing_scantling_ui",
        "apps.desktop_gui.views.dnv.wheel_loading_ui",
        "apps.desktop_gui.views.dnv.acceleration_ui",
        "apps.desktop_gui.views.dnv.special_hull_structures_ui",
        "apps.desktop_gui.views.dnv.welding_ui",
        "apps.desktop_gui.views.abs.ui",
        "apps.desktop_gui.views.abs.tank_bulkhead",
    ]

    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    # 深度递归收集桌面 GUI 与规则引擎的所有子模块
    cmd.extend(["--collect-submodules", "apps.desktop_gui"])
    cmd.extend(["--collect-submodules", "core"])

    # 收集 CustomTkinter 的主题 JSON 与字体资源
    cmd.extend(["--collect-all", "customtkinter"])

    # 排除不需要的重量级 Qt 库、开发组件与冲突模块
    excludes = [
        "PySide6",
        "PyQt6",
        "PySide2",
        "PyQt5",
        "shiboken6",
        "matplotlib.backends.backend_qtagg",
        "matplotlib.backends.backend_qt5agg",
        "matplotlib.backends.qt_compat",
        "IPython",
        "jedi",
        "notebook",
        "nbformat",
        "nbconvert",
        "zmq",
        "tornado",
        "sqlite3",
        "pytest",
    ]
    for ex in excludes:
        cmd.extend(["--exclude-module", ex])

    cmd.append(str(entry_script))

    # 5. 执行打包命令
    print("\n[*] 正在启动 PyInstaller 打包构建流程...")
    start_time = time.time()
    try:
        proc = subprocess.run(cmd, cwd=root_dir, check=True)
    except subprocess.CalledProcessError as e:
        print(f"\n[X] 打包失败，PyInstaller 返回非零退出码: {e.returncode}")
        sys.exit(e.returncode)
    except FileNotFoundError:
        print(f"\n[X] 无法执行 PyInstaller，请确认环境中已安装 pyinstaller: pip install pyinstaller")
        sys.exit(1)

    elapsed = time.time() - start_time

    # 6. 打包后产物核验
    print("\n" + "=" * 72)
    print(" 🎉 打包流程顺利完成！")
    print("=" * 72)
    print(f"[*] 编译总耗时 : {elapsed:.2f} 秒")

    if args.onefile:
        exe_path = root_dir / "dist" / f"{args.name}.exe"
        if exe_path.is_file():
            print(f"[√] 生成便携可执行文件: {exe_path}")
            print(f"[*] 文件大小: {format_size(exe_path.stat().st_size)}")
        else:
            print(f"[!] 警告: 未在预期位置找到可执行文件: {exe_path}")
    else:
        app_dir = root_dir / "dist" / args.name
        exe_path = app_dir / f"{args.name}.exe"
        if exe_path.is_file():
            print(f"[√] 生成应用程序目录 : {app_dir}")
            print(f"[√] 主程序可执行入口 : {exe_path}")
            print(f"[*] 目录总大小: {format_size(get_dir_size(app_dir))}")
        else:
            print(f"[!] 警告: 未在发布目录找到可执行文件: {exe_path}")

    print("\n[TIP] 双击生成的 .exe 即可启动独立规范计算桌面系统。")


if __name__ == "__main__":
    build()

