"""
ABS 规范计算桌面 GUI 视图组件包 (Desktop GUI Views: ABS)
"""

from .ui import BulkheadCalculatorFrame, create_standalone_app
from .tank_bulkhead import BulkheadApp

__all__ = [
    "BulkheadCalculatorFrame",
    "create_standalone_app",
    "BulkheadApp",
]

