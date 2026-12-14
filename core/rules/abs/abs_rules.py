"""Pure ABS bulkhead calculations and workbook formula compatibility."""

from __future__ import annotations

import math
from typing import Any, Mapping


class CalculationInputError(ValueError):
    """Raised when a calculation input is missing or outside its valid domain."""


def _number(params: Mapping[str, Any], key: str, default: float | None = None) -> float:
    value = params.get(key, default)
    if value is None or (isinstance(value, str) and not value.strip()):
        if default is not None:
            return float(default)
        raise CalculationInputError(f"缺少必要参数: {key}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise CalculationInputError(f"参数 {key} 不是有效数字: {value!r}") from exc
    if not math.isfinite(result):
        raise CalculationInputError(f"参数 {key} 必须是有限数值")
    return result


def excel_round_to_half(value: float) -> float:
    """Match the workbook's nested IF/INT rounding to the nearest 0.5 mm."""
    integer = math.floor(value)
    remainder = value - integer
    if remainder >= 0.75:
        return float(integer + 1)
    if remainder >= 0.25:
        return integer + 0.5
    return float(integer)


def calc_watertight(params: Mapping[str, Any]) -> dict[str, Any]:
    """Calculate watertight bulkhead plating and stiffener modulus.

    Retains the pre-refactor watertight formula set. The supplied tank bhd.xlsx
    has no watertight-bulkhead formula block, so this rule remains separate
    from workbook-backed tank calculations.
    """
    description = str(params.get("Description", "未命名构件"))
    spacing = _number(params, "s", 600.0)
    material_factor = _number(params, "k", 1.0)
    yield_strength = _number(params, "ReH", 355.0)
    head = _number(params, "h", 7.1)
    coefficient = _number(params, "c", 290.0)
    stiff_c = _number(params, "stiff_c", 0.9)
    stiff_s = _number(params, "stiff_s", 0.6)
    stiff_h = _number(params, "stiff_h", head)
    stiff_l = _number(params, "stiff_l", 2.44)
    stiff_q = _number(params, "stiff_Q", 0.72)

    if spacing <= 0 or material_factor <= 0 or yield_strength <= 0 or coefficient <= 0 or head < 0:
        raise CalculationInputError("间距、屈服强度和板厚系数须为正数，水头不能为负数")
    if stiff_c < 0 or stiff_s <= 0 or stiff_h < 0 or stiff_l <= 0 or stiff_q <= 0:
        raise CalculationInputError("骨材参数必须为非负值，骨材间距/跨距及材料因数须为正数")

    q = 235.0 / yield_strength
    t_min = max(6.0, spacing / 200.0 + 2.5)
    t_theoretical = spacing * material_factor * math.sqrt(q * head) / coefficient + 1.5
    t_required = max(t_theoretical, t_min)
    sm_required = 7.8 * stiff_c * stiff_h * stiff_s * stiff_l**2 * stiff_q
    log = (
        "========== ABS WATERTIGHT BULKHEAD =========="
        f"\n构件: {description}\n"
        f"q = 235 / {yield_strength:g} = {q:.6f}\n"
        f"t_min = max(6.0, {spacing:g}/200 + 2.5) = {t_min:.3f} mm\n"
        f"t_req = max({spacing:g}·{material_factor:g}·sqrt(q·{head:g})/{coefficient:g} + 1.5, t_min)"
        f" = {t_required:.3f} mm\n"
        f"SM_req = 7.8·{stiff_c:g}·{stiff_h:g}·{stiff_s:g}·{stiff_l:g}²·{stiff_q:g}"
        f" = {sm_required:.3f} cm³\n"
    )
    return {
        "Description": description,
        "q": q,
        "t_min": t_min,
        "t_req": t_required,
        "sm_req": sm_required,
        "log": log,
    }


def calc_tank_plating(params: Mapping[str, Any]) -> dict[str, Any]:
    """Calculate a new tank-plating row using the parameterized rule profile.

    Existing workbook rows are evaluated from their actual Excel formulas by
    :class:`WorkbookFormulaEngine`; this function is the reusable rule profile
    for normalized imports and newly-created rows.
    """
    tank = str(params.get("Tank", "未命名舱室"))
    spacing = _number(params, "s", 500.0)
    material_factor = _number(params, "k", 1.0)
    yield_strength = _number(params, "ReH", 355.0)
    air_pipe = _number(params, "N", 12.5)
    top = _number(params, "Q", 1.7)
    bottom = _number(params, "R", 0.0)
    deck = _number(params, "S", 8.8)
    draft = _number(params, "T", 6.2)
    density = _number(params, "Density", 1.025)
    c1 = _number(params, "C1", 254.0)
    c2 = _number(params, "C2", 2.5)

    if spacing <= 0 or material_factor <= 0 or yield_strength <= 0 or c1 <= 0 or density <= 0:
        raise CalculationInputError("板间距、屈服强度、C1 和密度须为正数")

    q = 235.0 / yield_strength
    density_factor = density / 1.025
    side_heads = {
        "h1": ((2.0 / 3.0) * (air_pipe - top) + (top - bottom)) * density_factor,
        "h2": (1.3 + (top - bottom)) * density_factor,
        "h3": (draft - bottom) * density_factor,
        "h4": ((deck - bottom) * (2.0 / 3.0)) * density_factor,
    }
    top_heads = {
        "h1": ((2.0 / 3.0) * (air_pipe - top)) * density_factor,
        "h2": 1.3 * density_factor,
        "h3": (draft - top) * density_factor,
        "h4": ((deck - top) * (2.0 / 3.0)) * density_factor,
    }
    h_side = max(side_heads.values())
    h_top = max(top_heads.values())
    if h_side < 0 or h_top < 0:
        raise CalculationInputError("控制水头为负值，无法按开方板厚公式计算")
    t_min = max(6.5, spacing / 150.0 + c2)
    t_side_cal = max(spacing * material_factor * math.sqrt(q * h_side) / c1 + c2, t_min)
    # The workbook's top-plating formula explicitly uses 2.5+1.0, while its
    # minimum-thickness term uses H(row). Retain that distinction here.
    t_top_cal = max(spacing * material_factor * math.sqrt(q * h_top) / c1 + 2.5 + 1.0, t_min)
    t_side_req = excel_round_to_half(t_side_cal)
    t_top_req = excel_round_to_half(t_top_cal)

    return {
        "Tank": tank,
        "q": q,
        "side_heads": side_heads,
        "top_heads": top_heads,
        "h_vert": h_side,
        "h_top": h_top,
        "t_min": t_min,
        "t_side_cal": t_side_cal,
        "t_top_cal": t_top_cal,
        "t_side_req": t_side_req,
        "t_top_req": t_top_req,
        "density_factor": density_factor,
        "log": _format_tank_plating_log(tank, q, side_heads, top_heads, t_min, t_side_cal, t_top_cal, density_factor),
    }


def calc_tank_stiffener(params: Mapping[str, Any], *, location: str = "side") -> dict[str, Any]:
    """Calculate tank bulkhead stiffener section modulus for a new row."""
    c = _number(params, "c", 0.9)
    spacing = _number(params, "s", 0.5)
    span = _number(params, "l", 2.44)
    factor_q = _number(params, "Q", 0.72)
    density = _number(params, "Density", 1.025)
    if c < 0 or spacing <= 0 or span <= 0 or factor_q <= 0 or density <= 0:
        raise CalculationInputError("骨材系数、间距、跨距、材料因数或密度无效")
    multiplier = density / 1.025 if params.get("density_adjusted", False) else 1.0

    if location == "side":
        air_pipe = _number(params, "N", 12.5)
        top = _number(params, "Top", 1.7)
        bottom = _number(params, "Bottom", 0.0)
        head = (2.0 / 3.0) * (air_pipe - top) + top - ((top - bottom) / 2.0 + bottom)
        if head < 0:
            raise CalculationInputError("侧骨材控制水头为负值")
        head *= multiplier
        required = 7.8 * c * spacing * span**2 * head * factor_q
        return {"h": head, "sm_required": required, "log": f"侧骨材 h={head:.4f} m; SM_req=7.8·c·s·l²·h·Q={required:.3f} cm³"}

    air_pipe = _number(params, "N", 15.0)
    top = _number(params, "Top", 5.0)
    bottom = _number(params, "Bottom", 1.7)
    h_top = (2.0 / 3.0) * (air_pipe - top) * multiplier
    h_bottom = ((2.0 / 3.0) * (air_pipe - top) + (top - bottom)) * multiplier
    if h_top < 0 or h_bottom < 0:
        raise CalculationInputError("舱顶/舱底骨材控制水头为负值")
    sm_top = 7.8 * c * h_top * spacing * span**2 * factor_q * multiplier
    sm_bottom = 7.8 * c * spacing * factor_q * h_bottom * span**2 * multiplier
    return {
        "h_top": h_top,
        "h_bottom": h_bottom,
        "sm_top": sm_top,
        "sm_bottom": sm_bottom,
        "log": f"舱顶 SM_req={sm_top:.3f} cm³; 舱底 SM_req={sm_bottom:.3f} cm³",
    }


def _format_tank_plating_log(tank, q, side_heads, top_heads, t_min, side_cal, top_cal, density_factor):
    side_text = ", ".join(f"{key}={value:.4f}" for key, value in side_heads.items())
    top_text = ", ".join(f"{key}={value:.4f}" for key, value in top_heads.items())
    return (
        f"========== ABS TANK PLATING: {tank} ==========\n"
        f"密度修正因数 ρ/1.025 = {density_factor:.6f}\n"
        f"q = 235 / ReH = {q:.6f}\n"
        f"侧壁水头: {side_text}; 控制值={max(side_heads.values()):.4f} m\n"
        f"顶部水头: {top_text}; 控制值={max(top_heads.values()):.4f} m\n"
        f"t_min={t_min:.3f} mm; t_side_cal={side_cal:.3f} mm; t_top_cal={top_cal:.3f} mm\n"
        f"圆整后: 侧板 {excel_round_to_half(side_cal):.1f} mm; 顶板 {excel_round_to_half(top_cal):.1f} mm\n"
    )
