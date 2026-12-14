# -*- coding: utf-8 -*-
"""Compatibility entry point for the standalone ABS bulkhead calculator.

The reusable page is :class:`BulkheadCalculatorFrame`; this module only owns
the standalone application shell and keeps the historical ``BulkheadApp`` API.
"""

import customtkinter as ctk

if __package__ in (None, ""):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from core.rules.abs.abs_rules import calc_tank_plating, calc_tank_stiffener, calc_watertight
    from apps.desktop_gui.views.abs.ui import BulkheadCalculatorFrame, create_standalone_app
else:
    from core.rules.abs.abs_rules import calc_tank_plating, calc_tank_stiffener, calc_watertight
    from .ui import BulkheadCalculatorFrame, create_standalone_app


class BulkheadApp(ctk.CTk):
    def __init__(self, workbook_path=None):
        super().__init__()
        self.title("ABS 舱壁结构计算")
        self.geometry("1440x900")
        self.minsize(1120, 720)
        self.calculator = BulkheadCalculatorFrame(self, workbook_path=workbook_path)
        self.calculator.pack(fill="both", expand=True)


def main():
    app = create_standalone_app()
    app.mainloop()


__all__ = [
    "BulkheadApp",
    "BulkheadCalculatorFrame",
    "calc_tank_plating",
    "calc_tank_stiffener",
    "calc_watertight",
    "main",
]


if __name__ == "__main__":
    main()
