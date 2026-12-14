"""
Core Ship Calculation Library (船舶结构与规范计算纯核心算法库)
=============================================================================
特点：
  1. 零 GUI / Tkinter 依赖，纯数学公式与物理建模，可无头部署在 Linux / Docker / 云端；
  2. 统一定义全船数据模型 (models)、规范公式 (rules)、工程分析 (analysis)；
  3. 提供统一计算引擎门面 ShipCalcEngine 与中央单一事实源注册表 REGISTRY。
"""

from .assets import get_asset_path, get_image_path, get_template_path
from .models import GlobalShipParameters, ModuleMeta, NavNodeSpec, safe_float
from .engine import (
    ShipCalcEngine,
    BaseEngine,
    DnvImpactMixin,
    DnvSloshingMixin,
    DnvMinScantlingMixin,
    DnvBracketMotionMixin,
    DnvSpecialStructMixin,
    DnvWeldingMixin,
    AbsRulesMixin,
)
from .registry.registry import (
    UnifiedRegistry,
    REGISTRY,
    register_calc_module,
    auto_calc_module,
)

__all__ = [
    "ShipCalcEngine",
    "BaseEngine",
    "UnifiedRegistry",
    "REGISTRY",
    "register_calc_module",
    "auto_calc_module",
    "GlobalShipParameters",
    "ModuleMeta",
    "NavNodeSpec",
    "safe_float",
    "get_asset_path",
    "get_image_path",
    "get_template_path",
]

