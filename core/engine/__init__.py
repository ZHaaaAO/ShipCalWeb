"""
Ship Calculation Engine (船舶规范与结构计算核心引擎)
=============================================================================
定位：无 GUI 依赖、高性能、纯 Python 算法计算核心。
架构：采用多重混入模式 (Mixin Pattern) 组合各专业领域子引擎，
      保持 100% 原生方法签名、参数反射与向后兼容性。
"""

from typing import Dict, Any, Optional

from .base import BaseEngine
from .dnv_impact import DnvImpactMixin
from .dnv_sloshing import DnvSloshingMixin
from .dnv_min_scantling import DnvMinScantlingMixin
from .dnv_bracket_motion import DnvBracketMotionMixin
from .dnv_special_struct import DnvSpecialStructMixin
from .dnv_welding import DnvWeldingMixin
from .abs_rules import AbsRulesMixin


class ShipCalcEngine(
    DnvImpactMixin,
    DnvSloshingMixin,
    DnvMinScantlingMixin,
    DnvBracketMotionMixin,
    DnvSpecialStructMixin,
    DnvWeldingMixin,
    AbsRulesMixin,
    BaseEngine,
):
    """
    统一船舶规范与结构计算核心引擎门面类 (Unified Facade Engine)
    =========================================================================
    多重继承各专业领域 Mixin，提供全船 60+ 规范计算与一体化校核方法。
    """
    pass


# 各专业领域独立子引擎 (Domain Engines for modular usage)
class DnvImpactEngine(DnvImpactMixin, BaseEngine):
    """DNV 冲击与砰击载荷校核子引擎"""
    pass


class DnvSloshingEngine(DnvSloshingMixin, BaseEngine):
    """DNV 液舱晃荡与冲击校核子引擎"""
    pass


class DnvMinScantlingEngine(DnvMinScantlingMixin, BaseEngine):
    """DNV 最小构件尺寸与屈曲校核子引擎"""
    pass


class DnvBracketMotionEngine(DnvBracketMotionMixin, BaseEngine):
    """DNV 船舶运动加速度、构件力学与车轮载荷子引擎"""
    pass


class DnvSpecialStructEngine(DnvSpecialStructMixin, BaseEngine):
    """DNV 专项船体结构校核子引擎"""
    pass


class DnvWeldingEngine(DnvWeldingMixin, BaseEngine):
    """DNV 船体焊接规范校核子引擎"""
    pass


class AbsRulesEngine(AbsRulesMixin, BaseEngine):
    """ABS 船级社规范计算子引擎"""
    pass


# 默认全局单例实例
_default_engine = ShipCalcEngine()

__all__ = [
    "ShipCalcEngine",
    "BaseEngine",
    "DnvImpactMixin",
    "DnvSloshingMixin",
    "DnvMinScantlingMixin",
    "DnvBracketMotionMixin",
    "DnvSpecialStructMixin",
    "DnvWeldingMixin",
    "AbsRulesMixin",
    "DnvImpactEngine",
    "DnvSloshingEngine",
    "DnvMinScantlingEngine",
    "DnvBracketMotionEngine",
    "DnvSpecialStructEngine",
    "DnvWeldingEngine",
    "AbsRulesEngine",
]
