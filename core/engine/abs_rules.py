"""
ABS 船级社规范计算子引擎 (ABS Rules Engine Mixin)
=============================================================================
涵盖：ABS 水密舱壁校核、深舱及液体舱室板格与骨材计算
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("AbsRulesEngine")

try:
    from core.rules.abs.abs_rules import (
        calc_watertight,
        calc_tank_plating,
    )
except ImportError:
    calc_watertight = None
    calc_tank_plating = None


class AbsRulesMixin:
    """ABS 船级社规范计算领域方法混入类"""

    def calc_abs_watertight_bulkhead(
        self,
        spacing: float = 600.0,
        head: float = 7.1,
        yield_strength: float = 355.0,
        k: float = 1.0,
        stiff_c: float = 0.9,
        stiff_s: float = 0.6,
        stiff_l: float = 2.44,
        description: str = "Watertight Bulkhead",
    ) -> Dict[str, Any]:
        """ABS 规范水密舱壁板厚与骨材剖面模数计算"""
        if calc_watertight is None:
            raise RuntimeError("abs_rules 模块未能成功载入")

        params = {
            "Description": description,
            "s": spacing,
            "h": head,
            "ReH": yield_strength,
            "k": k,
            "stiff_c": stiff_c,
            "stiff_s": stiff_s,
            "stiff_h": head,
            "stiff_l": stiff_l,
            "stiff_Q": 235.0 / yield_strength,
        }
        res = calc_watertight(params)
        return {
            "Description": res.get("Description"),
            "q": round(res.get("q", 1.0), 4),
            "t_min": round(res.get("t_min", 0.0), 3),
            "t_req": round(res.get("t_req", 0.0), 3),
            "sm_req": round(res.get("sm_req", 0.0), 3),
        }

    def calc_abs_tank_plating(
        self,
        spacing: float = 500.0,
        air_pipe: float = 12.5,
        top: float = 1.7,
        bottom: float = 0.0,
        deck: float = 8.8,
        draft: float = 6.2,
        density: float = 1.025,
        yield_strength: float = 355.0,
        k: float = 1.0,
        tank: str = "Deep Tank",
        **kwargs
    ) -> Dict[str, Any]:
        """ABS 规范深舱/油舱板厚计算"""
        if calc_tank_plating is None:
            raise RuntimeError("abs_rules 模块未能成功载入")

        head_val = kwargs.get("head")
        cur_air_pipe = float(head_val if head_val is not None else air_pipe)
        cur_top = float(head_val if head_val is not None else top)

        params = {
            "Tank": tank,
            "s": float(spacing),
            "k": float(k),
            "ReH": float(yield_strength),
            "N": cur_air_pipe,
            "Q": cur_top,
            "R": float(bottom),
            "S": float(deck),
            "T": float(draft),
            "Density": float(density),
        }
        res = calc_tank_plating(params)
        return {
            "Tank": res.get("Tank"),
            "h_side": round(res.get("h_side", 0.0), 3),
            "h_top": round(res.get("h_top", 0.0), 3),
            "t_min": round(res.get("t_min", 0.0), 3),
            "t_side_cal": round(res.get("t_side_cal", 0.0), 3),
            "t_top_cal": round(res.get("t_top_cal", 0.0), 3),
        }
