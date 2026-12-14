"""
DNV 规范计算桌面 GUI 视图组件包 (Desktop GUI Views: DNV)
采用 PEP 562 延迟属性分发机制，彻底消除冷启动时的全量子模块贪婪导入。
"""

from typing import Any
import importlib

_LAZY_EXPORTS = {
    "BowImpactFrame": (".bow_impact_ui", "BowImpactFrame"),
    "BowScantlingFrame": (".bow_scantling_ui", "BowScantlingFrame"),
    "BottomSlamPressureFrame": (".bottom_slamming_ui", "BottomSlamPressureFrame"),
    "BottomSlamScantlingFrame": (".bottom_slamming_ui", "BottomSlamScantlingFrame"),
    "SternSlamPressureFrame": (".stern_slamming_ui", "SternSlamPressureFrame"),
    "SternSlamScantlingFrame": (".stern_slamming_ui", "SternSlamScantlingFrame"),
    "SloshingPressureFrame": (".sloshing_pressure_ui", "SloshingPressureFrame"),
    "SloshingScantlingFrame": (".sloshing_scantling_ui", "SloshingScantlingFrame"),
    "LargeTankImpactFrame": (".large_tank_impact_ui", "LargeTankImpactFrame"),
    "WheelLoadingFrame": (".wheel_loading_ui", "WheelLoadingFrame"),
    "AccelerationFrame": (".acceleration_ui", "AccelerationFrame"),
    "SpecialHullStructuresFrame": (".special_hull_structures_ui", "SpecialHullStructuresFrame"),
    "WeldingUI": (".welding_ui", "WeldingUI"),
    "BracketCalculatorUI": (".bracket_ui", "BracketCalculatorUI"),
    "min_thickness_cal": (".min_thickness_cal", "min_thickness_cal"),
}

__all__ = list(_LAZY_EXPORTS.keys())


def __getattr__(name: str) -> Any:
    if name in _LAZY_EXPORTS:
        mod_relative, attr_name = _LAZY_EXPORTS[name]
        mod = importlib.import_module(mod_relative, package=__name__)
        attr = getattr(mod, attr_name)
        globals()[name] = attr
        return attr
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return __all__
