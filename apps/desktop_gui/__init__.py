"""
桌面客户端应用层 (Desktop GUI App)
"""

from .main_window import ModernPlatingApp, main
from .data_bus import ShipDataBus, IShipCalcModule, EventType, ModuleRegistry
from .dynamic_form import DynamicFormPage
from .profile_manager import ShipProfileManager

__all__ = [
    "ModernPlatingApp",
    "main",
    "ShipDataBus",
    "IShipCalcModule",
    "EventType",
    "ModuleRegistry",
    "DynamicFormPage",
    "ShipProfileManager",
]

