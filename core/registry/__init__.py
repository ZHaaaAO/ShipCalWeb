"""
中央单一事实源注册表 (Central SSOT Registry)
"""

from .registry import (
    UnifiedRegistry,
    REGISTRY,
    ModuleMeta,
    NavNodeSpec,
    register_calc_module,
    auto_calc_module,
    MAIN_DIM_KEYS,
    AUTO_INJECT_KEYS,
)

__all__ = [
    "UnifiedRegistry",
    "REGISTRY",
    "ModuleMeta",
    "NavNodeSpec",
    "register_calc_module",
    "auto_calc_module",
    "MAIN_DIM_KEYS",
    "AUTO_INJECT_KEYS",
]
