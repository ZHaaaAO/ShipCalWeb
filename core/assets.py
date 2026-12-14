"""
公共静态资产管理与资源定位器 (Core Assets Manager)
=============================================================================
功能：
  统一管理项目内所有规范示意图、公式图解、图标 (logo.ico) 与标准计算模板 (Excel)。
  同时支持源码开发环境与 PyInstaller 打包后的便携式环境 (_MEIPASS)。
  支持传入完整相对路径或纯文件名模糊匹配检索。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional, Union

# 项目根目录
_ROOT_DIR = Path(__file__).resolve().parent.parent
_ASSETS_DIR = _ROOT_DIR / "assets"

_CACHE_MAP: dict[str, Path] = {}


def get_asset_path(*parts: Union[str, Path]) -> Path:
    """
    统一获取静态资产的绝对路径。
    :param parts: 相对路径片段，如 "images", "branding", "logo.ico"
                  或者直接传文件名如 "Figure_bottom_slam.png"
    :return: 存在的绝对 Path 对象，若都不存在则返回候选路径
    """
    rel_path = Path(*parts)
    filename = rel_path.name

    if filename in _CACHE_MAP and _CACHE_MAP[filename].exists():
        return _CACHE_MAP[filename]

    candidates = [
        _ASSETS_DIR / rel_path,
        _ROOT_DIR / rel_path,
    ]

    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        bundle_path = Path(bundle_root)
        candidates.extend([
            bundle_path / "assets" / rel_path,
            bundle_path / rel_path,
        ])

    for cand in candidates:
        if cand.exists():
            _CACHE_MAP[filename] = cand
            return cand

    # 若未直接命中且为单一文件名，则在 assets 目录下递归搜寻
    if len(parts) == 1 and _ASSETS_DIR.exists():
        found = list(_ASSETS_DIR.rglob(filename))
        if found:
            _CACHE_MAP[filename] = found[0]
            return found[0]

    if bundle_root:
        bundle_assets = Path(bundle_root) / "assets"
        if bundle_assets.exists():
            found = list(bundle_assets.rglob(filename))
            if found:
                _CACHE_MAP[filename] = found[0]
                return found[0]

    return candidates[0]


def get_image_path(*parts: Union[str, Path]) -> Path:
    """获取图片资产路径"""
    return get_asset_path("images", *parts)


def get_template_path(*parts: Union[str, Path]) -> Path:
    """获取计算模板路径"""
    return get_asset_path("templates", *parts)


def get_resource_path(*parts: Union[str, Path]) -> Path:
    """通用资源路径解析别名"""
    return get_asset_path(*parts)


def get_projects_path() -> Path:
    """有限元工程输出路径"""
    p = get_asset_path("projects")
    p.mkdir(parents=True, exist_ok=True)
    return p


# 兼容旧版 dnv_resource_path 签名
def dnv_resource_path(package: str, *parts: str) -> Path:
    filename = parts[-1] if parts else package
    return get_asset_path(filename)


__all__ = ["get_asset_path", "get_image_path", "get_template_path", "dnv_resource_path"]
