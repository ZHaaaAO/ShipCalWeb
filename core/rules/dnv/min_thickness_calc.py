"""
DNV 最小构件尺寸与剖面力学特性计算规则库 (Pure Algorithm Rules)
=============================================================================
纯数学公式与力学计算，零 GUI / Tkinter 依赖。
"""

import sys
import os
import math

from .stiffener_database import STIFFENER_DATA


# ============================================================================
# 规范基础数据库与公共力学计算函数
# ============================================================================
THICKNESS_DATA = [
    {"Element": "Shell", "Location": "Keel", "a": 5.0, "b": 0.05},
    {"Element": "Shell", "Location": "Bottom, bilge and sea chest boundaries", "a": 4.5, "b": 0.035},
    {"Element": "Shell", "Location": "Side shell and superstructure side: From upper end of bilge plating to T_SC + 4.6 m", "a": 4.0, "b": 0.035},
    {"Element": "Shell", "Location": "Side shell and superstructure side: From T_SC + 4.6 m to T_SC + 6.9 m", "a": 4.0, "b": 0.025},
    {"Element": "Shell", "Location": "Side shell and superstructure side: From T_SC + 6.9 m to T_SC + 9.2 m", "a": 4.0, "b": 0.015},
    {"Element": "Shell", "Location": "Side shell and superstructure side: Elsewhere", "a": 4.0, "b": 0.01},
    {"Element": "Deck", "Location": "Weather deck and strength deck", "a": 4.5, "b": 0.02},
    {"Element": "Deck", "Location": "Boundary for cargo tanks, water ballast tanks and hold intended for cargo in bulk", "a": 4.5, "b": 0.015},
    {"Element": "Deck", "Location": "Other decks", "a": 4.5, "b": 0.01},
    {"Element": "Inner bottom", "Location": "Cargo spaces loaded through cargo hatches except container holds", "a": 5.5, "b": 0.025},
    {"Element": "Inner bottom", "Location": "Other spaces", "a": 4.5, "b": 0.02},
    {"Element": "Bulkheads", "Location": "Bulkheads for cargo tanks, water ballast tanks and hold intended for cargo in bulk", "a": 4.5, "b": 0.015},
    {"Element": "Peak bulkheads", "Location": "Peak bulkheads", "a": 4.5, "b": 0.015},
    {"Element": "Bulkheads", "Location": "Watertight bulkheads and other tanks bulkheads", "a": 4.5, "b": 0.01},
    {"Element": "Bulkheads", "Location": "Non-tight bulkheads in tanks", "a": 5.0, "b": 0.005},
    {"Element": "Bulkheads", "Location": "Other non-tight bulkheads", "a": 5.0, "b": 0.0},
    {"Element": "Bulkheads", "Location": "Walls in accommodation", "a": 4.5, "b": 0.0}
]

PSM_DATA = [
    {"Element": "Bottom centreline girder below longitudinal bulkhead in cargo area if arranged", "a": 5.0, "b": 0.03},
    {"Element": "Bottom centreline girder outside cargo area in general for cargo ships", "a": 5.0, "b": 0.03},
    {"Element": "Bottom centreline girder over full length of other ship types than cargo ships", "a": 5.0, "b": 0.03},
    {"Element": "Bottom longitudinal girders in general", "a": 5.0, "b": 0.017},
    {"Element": "Floors in aft peak tanks including reduced floors or floors with large opening", "a": 5.0, "b": 0.025},
    {"Element": "Floors in general", "a": 5.0, "b": 0.015},
    {"Element": "PSM at tank boundaries, boundaries of holds intended for cargo in bulk, single strength deck and shell up to freeboard deck", "a": 4.5, "b": 0.015},
    {"Element": "PSM in deckhouses and superstructures and decks for vessels with more than 2 continuous decks above 0.7 D from baseline", "a": 4.5, "b": 0.01},
    {"Element": "PSM in other areas", "a": 4.5, "b": 0.01}
]

STIFFENER_MIN_DATA = [
    {"Element": "Stiffeners and attached end brackets", "Location": "Keel", "a": 5.0, "b": 0.04},
    {"Element": "Stiffeners and attached end brackets", "Location": "Bottom and bilge", "a": 4.5, "b": 0.03},
    {"Element": "Stiffeners and attached end brackets", "Location": "Side shell and superstructure side: From upper end of bilge plating to T_SC + 4.6 m", "a": 4.0, "b": 0.03},
    {"Element": "Stiffeners and attached end brackets", "Location": "Side shell and superstructure side: From T_SC + 4.6 m to T_SC + 6.9 m", "a": 4.0, "b": 0.02},
    {"Element": "Stiffeners and attached end brackets", "Location": "Side shell and superstructure side: From T_SC + 6.9 m to T_SC + 9.2 m", "a": 4.0, "b": 0.01},
    {"Element": "Stiffeners and attached end brackets", "Location": "Side shell and superstructure side: Elsewhere", "a": 4.0, "b": 0.01},
    {"Element": "Stiffeners and attached end brackets", "Location": "Tank boundary, boundary of cargo holds for dry bulk cargo, single strength deck and shell up to freeboard deck", "a": 4.0, "b": 0.015},
    {"Element": "Stiffeners and attached end brackets", "Location": "Structures in deckhouse and superstructure and decks for vessels with more than 2 continuous decks above 0.7 D from baseline", "a": 4.0, "b": 0.01},
    {"Element": "Stiffeners and attached end brackets", "Location": "Other structure", "a": 4.0, "b": 0.01},
    {"Element": "Tripping brackets", "Location": "-", "a": 5.0, "b": 0.01}
]


def calc_profile_properties(ptype, hw_in, tw_in, bf_in, tf_in, b, t_deck):
    """统一计算组合剖面几何与力学特性，内置 DNV 球扁钢等效角钢精确映射"""
    if "HP Bulb" in ptype or "球扁钢" in ptype:
        bhw, btw = hw_in, tw_in
        hw = bhw - bhw / 9.2 + 2
        alpha = 1.1 + (120 - bhw) ** 2 / 3000 if bhw <= 120 else 1.0
        bf = alpha * (btw + bhw / 6.7 - 2)
        tf = bhw / 9.2 - 2
        tw = btw
    elif any(k in ptype for k in ["Welded T", "T-bar", "T型钢", "Angle", "角钢"]):
        hw, tw, bf, tf = hw_in, tw_in, bf_in, tf_in
    elif "Flat Bar" in ptype or "扁钢" in ptype:
        hw, tw, bf, tf = hw_in, tw_in, 0.0, 0.0
    else:
        return 0, 0, 0, 0, 0, hw_in, tw_in, bf_in, tf_in

    A_stiff = hw * tw + bf * tf
    Area = A_stiff + b * t_deck
    if Area == 0:
        return 0, 0, 0, 0, 0, hw, tw, bf, tf

    z = (t_deck**2 / 2 * b + tw * hw * (hw / 2 + t_deck) + bf * tf * (tf / 2 + hw + t_deck)) / Area
    Iy = (
        (b * t_deck**3 / 12 + b * t_deck * (z - t_deck / 2) ** 2)
        + (tw / 12 * hw**3 + hw * tw * (hw / 2 + t_deck - z) ** 2)
        + (bf * tf**3 / 12 + bf * tf * (tf / 2 + hw + t_deck - z) ** 2)
    )
    y_max = max(z, hw + t_deck + tf - z)
    Wy = Iy / y_max * 1e-3 if y_max != 0 else 0
    return A_stiff, Area, z, Iy, Wy, hw, tw, bf, tf


__all__ = [
    "THICKNESS_DATA",
    "PSM_DATA",
    "STIFFENER_MIN_DATA",
    "STIFFENER_DATA",
    "calc_profile_properties",
]
