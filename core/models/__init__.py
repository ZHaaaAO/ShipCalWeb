"""
全局强类型数据模型与元数据契约 (Core Models)
"""

from .ship_models import GlobalShipParameters, safe_float
from .registry_meta import NavNodeSpec, ModuleMeta

__all__ = [
    "GlobalShipParameters",
    "safe_float",
    "NavNodeSpec",
    "ModuleMeta",
]

