# -*- coding: utf-8 -*-
"""
Business Service for BracketDesign Module
DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10
"""
import io
import math
from datetime import datetime
from typing import Dict, Any, List, Optional
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

from core.rules.dnv.dnv_bracket_rules import (
    bracket_geometry,
    bracket_coefficients,
    minimum_connection_arm,
    minimum_location_thickness,
    bracket_buckling_thickness,
    formula_arm_length,
    required_gross_thickness,
    edge_web_height,
    end_bracket_edge_web_height,
    edge_web_thickness,
    edge_flange_thickness,
    round_up,
)
from core.rules.dnv.tripping_bracket_design import (
    calculate_tripping_bracket,
    calculate_tripping_edge_stiffener,
)
from core.rules.dnv.min_thickness_calc import (
    calc_profile_properties,
)
from BracketDesign.backend.models import (
    EndBracketDesignInput,
    BracketCheckInput,
    TrippingBracketInput,
    SectionPropertiesInput,
)

SUBMODULE_MAP = {
    "end_bracket": "end_bracket",
    "end-bracket": "end_bracket",
    "end": "end_bracket",
    "bracket_check": "bracket_check",
    "bracket-check": "bracket_check",
    "check": "bracket_check",
    "tripping_bracket": "tripping_bracket",
    "tripping-bracket": "tripping_bracket",
    "tripping": "tripping_bracket",
    "section_properties": "section_properties",
    "section-properties": "section_properties",
    "section": "section_properties",
}

SUBMODULE_TITLES = {
    "end_bracket": "非连续骨材端部肘板设计规范计算书 (End Bracket Design)",
    "bracket_check": "现有肘板方案合规校核计算书 (Bracket Compliance Check)",
    "tripping_bracket": "防倾肘板计算与选型计算书 (Tripping Bracket Design)",
    "section_properties": "骨材与带板组合截面力学特性报告 (Section Properties)",
}


def clean_nan_inf(val: Any) -> Any:
    """清理 float('nan') 与 'inf' 转换为 None，避免 FastAPI JSON 序列化失败"""
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
    elif isinstance(val, dict):
        return {k: clean_nan_inf(v) for k, v in val.items()}
    elif isinstance(val, list):
        return [clean_nan_inf(v) for v in val]
    return val


def normalize_location_string(location: str) -> str:
    loc_lower = str(location).strip().lower()
    if any(k in loc_lower for k in ["tank", "cargo", "液舱", "货舱"]):
        return "Tank/cargo boundary, strength deck or shell"
    elif any(k in loc_lower for k in ["deckhouse", "superstructure", "上层建筑"]):
        return "Specified deckhouse/superstructure"
    return "Other structure"


# =============================================================================
# 1. 核心计算函数 (Core Calculations)
# =============================================================================

def design_end_bracket(inp: EndBracketDesignInput) -> Dict[str, Any]:
    """
    非连续骨材端部肘板推荐设计 (DNV Pt.3 Ch.3 Sec.6 [4.3])
    完全对齐桌面端端部肘板算法，支持直接模数/截面计算、受压屈曲开关、自由边形式优选
    """
    norm_loc = normalize_location_string(inp.location)
    hstf_val = inp.hw if (inp.z_source == "actual" and inp.hw > 0) else inp.hstf
    
    # 1. 确定剖面模数与净腹板厚
    stiff_calc_data = None
    if inp.z_source == "actual":
        A_stiff, Area, z, Iy, Wy, hw_act, tw_act, bf_act, tf_act = calc_profile_properties(
            ptype=inp.stiffener_type,
            hw_in=inp.hw,
            tw_in=inp.tw,
            bf_in=inp.bf,
            tf_in=inp.tf,
            b=inp.b,
            t_deck=inp.tp,
        )
        design_z = Wy
        tw_net_val = tw_act
        hstf_val = hw_act
        stiff_calc_data = {
            "stiffener_type": inp.stiffener_type,
            "hw_act": round(hw_act, 1),
            "tw_act": round(tw_act, 1),
            "bf_act": round(bf_act, 1),
            "tf_act": round(tf_act, 1),
            "z_cm3": round(Wy, 2),
            "Iy_cm4": round(Iy * 1e-4, 2),
            "z_na_mm": round(z, 2),
        }
    else:
        design_z = inp.section_modulus
        tw_net_val = inp.tw_net

    # 2. 最小连接臂长 (形式 c = 1.8 hstf, 形式 d = 2.2 hstf, 若连接到PSM则下限提高为 2.0 hstf)
    min_arm = minimum_connection_arm(
        hstf_val,
        inp.connection_type,
        smaller_to_primary=inp.smaller_stiffener_to_primary,
    )
    t_loc_min = minimum_location_thickness(inp.L, norm_loc)

    # 3. 自由边折边与加强形式初选
    edge_mode = inp.bracket_edge
    if "auto" in edge_mode.lower():
        has_edge_reinforcement = False
    elif any(k in edge_mode.lower() for k in ["flange", "bent", "weld", "折边", "加强"]):
        has_edge_reinforcement = True
    else:
        has_edge_reinforcement = False

    # 4. 试算肘板臂长与几何
    trial_arm = max(min_arm, 1.5 * hstf_val + 50.0)
    geom_trial = bracket_geometry(trial_arm, hstf_val, inp.extension_factor)
    cbkt, c_val = bracket_coefficients(geom_trial, has_edge_reinforcement)

    # 5. 屈曲与净厚度候选集
    bracket_reh = inp.bracket_reh if not inp.same_material else inp.bracket_reh
    thickness_candidates = {
        "船长与结构位置最小板厚": t_loc_min
    }
    if inp.apply_compression_buckling:
        t_buckling_trial = bracket_buckling_thickness(geom_trial.db, c_val, bracket_reh)
        thickness_candidates["受压屈曲与肘板几何"] = t_buckling_trial
    else:
        t_buckling_trial = 0.0

    if inp.connection_type == "d":
        thickness_candidates["骨材腹板厚度 tw"] = tw_net_val

    t_net = max(thickness_candidates.values())

    # 6. 公式臂长推导
    formula_arm = formula_arm_length(cbkt, design_z, t_net)
    final_arm = max(min_arm, formula_arm)

    # 7. 基于最终臂长重新更新几何
    geom_final = bracket_geometry(final_arm, hstf_val, inp.extension_factor)
    
    # 自动优选自由边检查
    edge_limit = 45.0 * (1.0 + t_net / 1000.0) * math.sqrt(235.0 / bracket_reh) * 10.0
    needs_edge_reinforcement = geom_final.lb > edge_limit

    if "auto" in edge_mode.lower() and needs_edge_reinforcement:
        has_edge_reinforcement = True
        cbkt, c_val = bracket_coefficients(geom_final, True)
        if inp.apply_compression_buckling:
            t_buckling_final = bracket_buckling_thickness(geom_final.db, c_val, bracket_reh)
            thickness_candidates["受压屈曲与肘板几何"] = t_buckling_final
            t_net = max(thickness_candidates.values())
        formula_arm = formula_arm_length(cbkt, design_z, t_net)
        final_arm = max(min_arm, formula_arm)
        geom_final = bracket_geometry(final_arm, hstf_val, inp.extension_factor)

    t_buckling_final = bracket_buckling_thickness(geom_final.db, c_val, bracket_reh) if inp.apply_compression_buckling else 0.0
    if inp.apply_compression_buckling:
        thickness_candidates["受压屈曲与肘板几何"] = t_buckling_final
    t_net_final = max(thickness_candidates.values())

    # 判定板厚与臂长控制准则
    governing_thick_keys = [k for k, v in thickness_candidates.items() if abs(v - t_net_final) <= 1e-4]
    governing_thick_desc = ", ".join(governing_thick_keys) if governing_thick_keys else "受压屈曲与肘板几何"

    governing_arm_desc = "截面模数公式 (section-modulus formula)" if formula_arm >= min_arm else "端部连接最小臂长 (connection minimum arm)"

    # 毛厚度与附加完工厚度
    t_gross_raw, t_gross_rounded = required_gross_thickness(t_net_final, inp.corrosion_margin)
    t_as_built_min = t_gross_rounded + inp.vol_addition

    # 自由边加强筋详细尺寸计算
    edge_reh_val = inp.edge_reh if not inp.same_material else bracket_reh
    edge_stiff_h = 0.0
    edge_stiff_tw = 0.0
    edge_stiff_bf = 0.0
    edge_stiff_tf = 0.0
    edge_type_str = inp.edge_stiffener_type

    if has_edge_reinforcement or needs_edge_reinforcement:
        edge_stiff_h = end_bracket_edge_web_height(design_z, geom_final.lb, edge_reh_val)
        edge_stiff_tw = max(edge_web_thickness(edge_stiff_h, 75.0, edge_reh_val), 5.0)
        if any(k in edge_type_str for k in ["T", "Angle", "角钢", "T型"]):
            edge_stiff_bf = max(50.0, edge_stiff_h * 0.4)
            edge_stiff_tf = max(edge_flange_thickness(edge_stiff_bf * 0.5, 12.0, edge_reh_val), 5.0)

    # 自由边形式判定文本
    if has_edge_reinforcement:
        if "auto" in edge_mode.lower():
            edge_decision_text = "折边/加强筋 (自由边超限自动优选)"
        else:
            edge_decision_text = "焊接加强筋 / 折边加强"
    else:
        edge_decision_text = "平边/无加强边缘 (自由边未超限)"

    res = {
        "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]",
        "hstf_mm": round(hstf_val, 1),
        "section_modulus_cm3": round(design_z, 1),
        "z_source": inp.z_source,
        "stiffener_calc_data": stiff_calc_data,
        "min_connection_arm_mm": round(min_arm, 1),
        "formula_arm_mm": round(formula_arm, 1),
        "recommended_arm_lbkt_mm": round(final_arm, 1),
        "arm_governing_rule": governing_arm_desc,
        "effective_x_mm": round(geom_final.support_arm, 1),
        "effective_y_mm": round(geom_final.stiffener_extension, 1),
        "extension_factor": inp.extension_factor,
        "free_edge_length_lb_mm": round(geom_final.lb, 1),
        "bracket_depth_db_mm": round(geom_final.db, 1),
        "depth_edge_ratio": round(geom_final.db / geom_final.lb, 3) if geom_final.lb > 0 else 0.0,
        "cbkt_coeff": round(cbkt, 1),
        "buckling_c_coeff": round(c_val, 2),
        "t_location_min_mm": round(t_loc_min, 2),
        "t_buckling_net_mm": round(t_buckling_final, 2),
        "t_net_required_mm": round(t_net_final, 2),
        "thickness_governing_rule": governing_thick_desc,
        "t_gross_required_mm": round(t_gross_rounded, 1),
        "t_gross_raw_mm": round(t_gross_raw, 2),
        "corrosion_margin_mm": inp.corrosion_margin,
        "vol_addition_mm": inp.vol_addition,
        "t_as_built_min_mm": round(t_as_built_min, 1),
        "edge_decision_text": edge_decision_text,
        "edge_reinforcement_suggested": needs_edge_reinforcement or has_edge_reinforcement,
        "edge_stiffener": {
            "type": edge_type_str if (needs_edge_reinforcement or has_edge_reinforcement) else "None",
            "hw_mm": round(edge_stiff_h, 1),
            "tw_mm": round(edge_stiff_tw, 1),
            "bf_mm": round(edge_stiff_bf, 1),
            "tf_mm": round(edge_stiff_tf, 1),
        },
        "connection_type": inp.connection_type,
        "location": norm_loc,
        "bracket_reh": bracket_reh,
        "apply_compression_buckling": inp.apply_compression_buckling,
    }
    # 自动附带工程圆整初步设计结果
    res["rounded_design"] = calculate_rounded_design_service(inp)
    return clean_nan_inf(res)


def calculate_rounded_design_service(
    inp: EndBracketDesignInput,
    arm_inc: float = 5.0,
    thick_inc: float = 0.5,
    edge_h_inc: float = 5.0,
    edge_t_inc: float = 0.5,
) -> Dict[str, Any]:
    """端部肘板工程圆整初步设计 (Rounded Design) 30 步迭代求解"""
    try:
        norm_loc = normalize_location_string(inp.location)
        hstf_val = inp.hw if (inp.z_source == "actual" and inp.hw > 0) else inp.hstf
        if inp.z_source == "actual":
            A_stiff, Area, z, Iy, Wy, hw_act, tw_act, bf_act, tf_act = calc_profile_properties(
                ptype=inp.stiffener_type,
                hw_in=inp.hw,
                tw_in=inp.tw,
                bf_in=inp.bf,
                tf_in=inp.tf,
                b=inp.b,
                t_deck=inp.tp,
            )
            design_z = Wy
            hstf_val = hw_act
            tw_net_val = tw_act
        else:
            design_z = inp.section_modulus
            tw_net_val = inp.tw_net

        minimum_lbkt = minimum_connection_arm(
            hstf_val,
            inp.connection_type,
            smaller_to_primary=inp.smaller_stiffener_to_primary,
        )
        minimum_location_tb = minimum_location_thickness(inp.L, norm_loc)
        extension_factor = max(1.0, inp.extension_factor)
        bracket_reh = inp.bracket_reh
        edge_reh_val = inp.edge_reh if not inp.same_material else bracket_reh

        edge_mode = inp.bracket_edge
        has_edge_reinforcement = not ("auto" in edge_mode.lower()) and any(k in edge_mode.lower() for k in ["flange", "bent", "weld", "折边", "加强"])

        adopted_lbkt = round_up(max(minimum_lbkt, 1.8 * hstf_val), arm_inc)
        previous_signature = None
        overall_pass = False
        check_summary = ""
        iteration_count = 0
        support_arm = adopted_lbkt - hstf_val
        stiffener_extension = extension_factor * support_arm
        free_edge = math.hypot(support_arm, stiffener_extension)
        bracket_depth = (support_arm * stiffener_extension / free_edge) if free_edge > 0 else 0.0
        adopted_net_tb = 8.0
        adopted_gross_tb = 10.0
        formula_lbkt = minimum_lbkt
        edge_hw_net = edge_tw_net = edge_hw_gross = edge_tw_gross = 0.0

        for iteration in range(1, 31):
            iteration_count = iteration
            if adopted_lbkt <= hstf_val:
                adopted_lbkt = hstf_val + arm_inc

            support_arm = round_up(adopted_lbkt - hstf_val, arm_inc)
            adopted_lbkt = hstf_val + support_arm
            required_long_leg = extension_factor * support_arm
            stiffener_extension = round_up(required_long_leg, arm_inc)

            free_edge = math.hypot(support_arm, stiffener_extension)
            bracket_depth = (support_arm * stiffener_extension / free_edge) if free_edge > 0 else 0.0

            geom = bracket_geometry(adopted_lbkt, hstf_val, extension_factor)
            cbkt, c_val = bracket_coefficients(geom, has_edge_reinforcement)

            thickness_candidates = {"location": minimum_location_tb}
            if inp.apply_compression_buckling:
                thickness_candidates["buckling"] = bracket_buckling_thickness(
                    bracket_depth, c_val, bracket_reh
                )
            if inp.connection_type == "d":
                thickness_candidates["stiffener web"] = tw_net_val

            required_net_tb = max(thickness_candidates.values())
            adopted_net_tb = round_up(required_net_tb, thick_inc)

            formula_lbkt = formula_arm_length(cbkt, design_z, adopted_net_tb)
            required_lbkt = max(formula_lbkt, minimum_lbkt)

            if adopted_lbkt + 1e-9 < required_lbkt:
                adopted_lbkt = round_up(required_lbkt, arm_inc)
                previous_signature = None
                continue

            if not has_edge_reinforcement and free_edge > 75.0 * adopted_net_tb:
                if "auto" in edge_mode.lower():
                    has_edge_reinforcement = True
                    previous_signature = None
                    continue

            _, rule_gross_tb = required_gross_thickness(adopted_net_tb, max(0.0, inp.corrosion_margin))
            voluntary_reserve = max(0.0, inp.vol_addition)
            adopted_gross_tb = round_up(rule_gross_tb + voluntary_reserve, thick_inc)

            uses_welded_edge = has_edge_reinforcement and "flange" not in edge_mode.lower()

            if uses_welded_edge:
                edge_hw_req = end_bracket_edge_web_height(design_z, free_edge, edge_reh_val)
                edge_hw_net = round_up(edge_hw_req, edge_h_inc)
                edge_tw_net = round_up(
                    edge_web_thickness(edge_hw_net, 75.0, edge_reh_val), edge_t_inc
                )
                edge_tc = max(0.0, inp.corrosion_margin)
                edge_hw_gross = edge_hw_net
                edge_tw_gross = round_up(edge_tw_net + edge_tc, edge_t_inc)

            checks = {
                "arm": adopted_lbkt + 1e-9 >= required_lbkt,
                "extension": stiffener_extension + 1e-9 >= required_long_leg,
                "thickness": adopted_net_tb + 1e-9 >= required_net_tb,
                "free_edge": has_edge_reinforcement or free_edge <= 75.0 * adopted_net_tb + 1e-9,
            }
            signature = (
                adopted_lbkt, stiffener_extension, adopted_net_tb, adopted_gross_tb,
                has_edge_reinforcement, edge_hw_net, edge_tw_net
            )
            if signature != previous_signature:
                previous_signature = signature
                continue

            overall_pass = all(checks.values())
            check_summary = "; ".join(f"{k}: {'PASS' if v else 'FAIL'}" for k, v in checks.items())
            break

        return clean_nan_inf({
            "adopted_lbkt_mm": round(adopted_lbkt, 1),
            "adopted_support_arm_x_mm": round(support_arm, 1),
            "adopted_stiffener_extension_y_mm": round(stiffener_extension, 1),
            "adopted_free_edge_lb_mm": round(free_edge, 1),
            "adopted_bracket_depth_db_mm": round(bracket_depth, 1),
            "adopted_net_thickness_mm": round(adopted_net_tb, 2),
            "adopted_gross_thickness_mm": round(adopted_gross_tb, 1),
            "formula_arm_mm": round(formula_lbkt, 1),
            "min_connection_arm_mm": round(minimum_lbkt, 1),
            "has_edge_reinforcement": has_edge_reinforcement,
            "edge_hw_net_mm": round(edge_hw_net, 1),
            "edge_tw_net_mm": round(edge_tw_net, 1),
            "edge_hw_gross_mm": round(edge_hw_gross, 1),
            "edge_tw_gross_mm": round(edge_tw_gross, 1),
            "iterations": iteration_count,
            "overall_pass": overall_pass,
            "check_summary": check_summary,
            "increments": {
                "arm": arm_inc,
                "thickness": thick_inc,
                "edge_height": edge_h_inc,
                "edge_thickness": edge_t_inc,
            }
        })
    except Exception as e:
        return {
            "overall_pass": False,
            "error": str(e),
            "adopted_lbkt_mm": round(inp.hstf * 2.0, 1),
            "adopted_gross_thickness_mm": 10.0,
            "adopted_net_thickness_mm": 8.5,
            "iterations": 0,
        }


def check_existing_bracket(inp: BracketCheckInput) -> Dict[str, Any]:
    """现有肘板方案合规性校核 (DNV Pt.3 Ch.3 Sec.6 [4.3])"""
    norm_loc = normalize_location_string(inp.location)
    hstf_val = inp.hw if (inp.z_source == "actual" and inp.hw > 0) else inp.hstf
    stiff_calc_data = None
    if inp.z_source == "actual":
        A_stiff, Area, z, Iy, Wy, hw_act, tw_act, bf_act, tf_act = calc_profile_properties(
            ptype=inp.stiffener_type,
            hw_in=inp.hw,
            tw_in=inp.tw,
            bf_in=inp.bf,
            tf_in=inp.tf,
            b=inp.b,
            t_deck=inp.tp,
        )
        design_z = Wy
        hstf_val = hw_act
        stiff_calc_data = {
            "stiffener_type": inp.stiffener_type,
            "hw_act": round(hw_act, 1),
            "tw_act": round(tw_act, 1),
            "bf_act": round(bf_act, 1),
            "tf_act": round(tf_act, 1),
            "z_cm3": round(Wy, 2),
            "Iy_cm4": round(Iy * 1e-4, 2),
            "z_na_mm": round(z, 2),
        }
    else:
        design_z = inp.section_modulus

    t_net_act = inp.actual_thickness - inp.corrosion_margin
    min_arm_req = minimum_connection_arm(
        hstf_val,
        inp.connection_type,
        smaller_to_primary=inp.smaller_stiffener_to_primary,
    )
    t_loc_min = minimum_location_thickness(inp.L, norm_loc)

    if inp.actual_arm <= hstf_val:
        return clean_nan_inf({
            "compliant": False,
            "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]",
            "error_detail": f"实际臂长 ({inp.actual_arm} mm) 小于等于骨材高度 ({hstf_val} mm)，无法形成有效肘板三角形",
            "arm_status": "FAIL",
            "thickness_status": "FAIL",
            "required_arm_mm": round(min_arm_req, 1),
            "actual_arm_mm": inp.actual_arm,
            "required_thickness_gross_mm": 0.0,
            "actual_thickness_gross_mm": inp.actual_thickness,
            "t_as_built_min_mm": 0.0,
        })

    geom = bracket_geometry(inp.actual_arm, hstf_val, inp.extension_factor)
    cbkt, c_val = bracket_coefficients(geom, inp.has_edge_reinforcement)

    thickness_candidates = {
        "船长与结构位置最小板厚": t_loc_min
    }
    if inp.apply_compression_buckling:
        t_buckling = bracket_buckling_thickness(geom.db, c_val, inp.bracket_reh)
        thickness_candidates["受压屈曲与肘板几何"] = t_buckling
    else:
        t_buckling = 0.0

    t_net_req = max(thickness_candidates.values())
    t_gross_raw, t_gross_req = required_gross_thickness(t_net_req, inp.corrosion_margin)
    t_as_built_min = t_gross_req + inp.vol_addition

    formula_arm = formula_arm_length(cbkt, design_z, max(t_net_act, 1.0))
    arm_req = max(min_arm_req, formula_arm)

    is_arm_pass = inp.actual_arm >= arm_req
    is_t_pass = inp.actual_thickness >= t_gross_req
    is_pass = is_arm_pass and is_t_pass

    res = {
        "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]",
        "compliant": is_pass,
        "actual_arm_mm": inp.actual_arm,
        "required_arm_mm": round(arm_req, 1),
        "min_connection_arm_mm": round(min_arm_req, 1),
        "formula_arm_mm": round(formula_arm, 1),
        "arm_utilization_ratio": round(arm_req / inp.actual_arm, 3) if inp.actual_arm > 0 else 999.0,
        "arm_status": "PASS" if is_arm_pass else "FAIL",
        "actual_thickness_gross_mm": inp.actual_thickness,
        "actual_thickness_net_mm": round(t_net_act, 2),
        "required_thickness_gross_mm": round(t_gross_req, 2),
        "required_thickness_net_mm": round(t_net_req, 2),
        "t_location_min_mm": round(t_loc_min, 2),
        "t_buckling_net_mm": round(t_buckling, 2),
        "thickness_utilization_ratio": round(t_gross_req / inp.actual_thickness, 3) if inp.actual_thickness > 0 else 999.0,
        "thickness_status": "PASS" if is_t_pass else "FAIL",
        "t_as_built_min_mm": round(t_as_built_min, 1),
        "free_edge_length_lb_mm": round(geom.lb, 1),
        "bracket_depth_db_mm": round(geom.db, 1),
        "depth_edge_ratio": round(geom.db / geom.lb, 3) if geom.lb > 0 else 0.0,
        "cbkt_coeff": round(cbkt, 1),
        "buckling_c_coeff": round(c_val, 2),
        "hstf_mm": hstf_val,
        "section_modulus_cm3": round(design_z, 1),
        "stiffener_calc_data": stiff_calc_data,
        "connection_type": inp.connection_type,
        "location": norm_loc,
        "corrosion_margin": inp.corrosion_margin,
        "vol_addition": inp.vol_addition,
        "bracket_reh": inp.bracket_reh,
        "apply_compression_buckling": inp.apply_compression_buckling,
    }
    return clean_nan_inf(res)
    min_arm_req = minimum_connection_arm(
        inp.hstf,
        inp.connection_type,
        smaller_to_primary=inp.smaller_stiffener_to_primary,
    )
    t_loc_min = minimum_location_thickness(inp.L, norm_loc)

    if inp.actual_arm <= inp.hstf:
        return clean_nan_inf({
            "compliant": False,
            "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]",
            "error_detail": f"实际臂长 ({inp.actual_arm} mm) 小于等于骨材高度 ({inp.hstf} mm)，无法形成有效肘板三角形",
            "arm_status": "FAIL",
            "thickness_status": "FAIL",
            "required_arm_mm": round(min_arm_req, 1),
            "actual_arm_mm": inp.actual_arm,
            "required_thickness_gross_mm": 0.0,
            "actual_thickness_gross_mm": inp.actual_thickness,
        })

    geom = bracket_geometry(inp.actual_arm, inp.hstf, inp.extension_factor)
    cbkt, c_val = bracket_coefficients(geom, inp.has_edge_reinforcement)

    thickness_candidates = {
        "船长与结构位置最小板厚": t_loc_min
    }
    if inp.apply_compression_buckling:
        t_buckling = bracket_buckling_thickness(geom.db, c_val, inp.bracket_reh)
        thickness_candidates["受压屈曲与肘板几何"] = t_buckling
    else:
        t_buckling = 0.0

    t_net_req = max(thickness_candidates.values())
    t_gross_raw, t_gross_req = required_gross_thickness(t_net_req, inp.corrosion_margin)

    formula_arm = formula_arm_length(cbkt, inp.section_modulus, max(t_net_act, 1.0))
    arm_req = max(min_arm_req, formula_arm)

    is_arm_pass = inp.actual_arm >= arm_req
    is_t_pass = inp.actual_thickness >= t_gross_req
    is_pass = is_arm_pass and is_t_pass

    res = {
        "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]",
        "compliant": is_pass,
        "actual_arm_mm": inp.actual_arm,
        "required_arm_mm": round(arm_req, 1),
        "min_connection_arm_mm": round(min_arm_req, 1),
        "formula_arm_mm": round(formula_arm, 1),
        "arm_utilization_ratio": round(arm_req / inp.actual_arm, 3) if inp.actual_arm > 0 else 999.0,
        "arm_status": "PASS" if is_arm_pass else "FAIL",
        "actual_thickness_gross_mm": inp.actual_thickness,
        "actual_thickness_net_mm": round(t_net_act, 2),
        "required_thickness_gross_mm": round(t_gross_req, 2),
        "required_thickness_net_mm": round(t_net_req, 2),
        "t_location_min_mm": round(t_loc_min, 2),
        "t_buckling_net_mm": round(t_buckling, 2),
        "thickness_utilization_ratio": round(t_gross_req / inp.actual_thickness, 3) if inp.actual_thickness > 0 else 999.0,
        "thickness_status": "PASS" if is_t_pass else "FAIL",
        "free_edge_length_lb_mm": round(geom.lb, 1),
        "bracket_depth_db_mm": round(geom.db, 1),
        "depth_edge_ratio": round(geom.db / geom.lb, 3) if geom.lb > 0 else 0.0,
        "cbkt_coeff": round(cbkt, 1),
        "buckling_c_coeff": round(c_val, 2),
        "hstf_mm": inp.hstf,
        "section_modulus_cm3": inp.section_modulus,
        "connection_type": inp.connection_type,
        "location": norm_loc,
        "corrosion_margin": inp.corrosion_margin,
        "bracket_reh": inp.bracket_reh,
    }
    return clean_nan_inf(res)


def normalize_tripping_location_and_symmetry(location: str, flange_symmetry: str):
    loc_str = str(location).strip().lower()
    if any(k in loc_str for k in ["deck", "bottom", "甲板", "底"]):
        norm_loc = "Deck and bottom"
    else:
        norm_loc = "Bulkheads and side"

    sym_str = str(flange_symmetry).strip().lower()
    if any(k in sym_str for k in ["asym", "unsym", "不对称"]):
        norm_sym = "Unsymmetrical flange"
    else:
        norm_sym = "Symmetrical flange"

    return norm_loc, norm_sym


def design_tripping_bracket(inp: TrippingBracketInput) -> Dict[str, Any]:
    """DNV 防倾肘板校核与选型 (DNV Pt.3 Ch.10 Sec.5 & Ch.3 Sec.6)"""
    norm_loc, norm_sym = normalize_tripping_location_and_symmetry(inp.location, inp.flange_symmetry)
    res = calculate_tripping_bracket(
        location=norm_loc,
        flange_symmetry=norm_sym,
        face_plate_width=inp.face_plate_width,
        bracket_height=inp.bracket_height,
        rule_length=inp.rule_length,
        attached_plating_required_net_thickness=inp.attached_plating_required_net_thickness,
        total_corrosion_addition=inp.total_corrosion_addition,
        bracket_side_flange_outstand=inp.bracket_side_flange_outstand,
        opposite_side_flange_outstand=inp.opposite_side_flange_outstand,
    )
    data = {
        "rule_basis": "DNV-RU-SHIP Pt.3 Ch.10 Sec.5 & Ch.3 Sec.6 [4.3]",
        "location": res.location,
        "flange_symmetry": res.flange_symmetry,
        "spacing_coefficient": res.spacing_coefficient,
        "allowable_spacing_m": round(res.allowable_spacing, 2),
        "maximum_table_spacing_m": round(res.maximum_table_spacing, 2),
        "minimum_arm_length_mm": round(res.minimum_arm_length, 1),
        "minimum_net_thickness_mm": round(res.minimum_net_thickness, 2),
        "required_gross_thickness_mm": round(res.required_gross_thickness, 2),
        "backing_bracket_required": res.backing_bracket_required,
        "bracket_side_flange_connection_required": res.bracket_side_flange_connection_required,
        "opposite_side_flange_connection_required": res.opposite_side_flange_connection_required,
        "face_plate_width_mm": inp.face_plate_width,
        "bracket_height_mm": inp.bracket_height,
        "rule_length_m": inp.rule_length,
        "attached_plate_net_t_mm": inp.attached_plating_required_net_thickness,
        "corrosion_margin_mm": inp.total_corrosion_addition,
        "bracket_side_flange_outstand_mm": inp.bracket_side_flange_outstand,
        "opposite_side_flange_outstand_mm": inp.opposite_side_flange_outstand,
    }
    return clean_nan_inf(data)


def calculate_section_properties(inp: SectionPropertiesInput) -> Dict[str, Any]:
    """骨材与带板组合截面力学特性 (DNV Pt.3 Ch.3 Sec.7)"""
    A_stiff, Area, z, Iy, Wy, hw_act, tw_act, bf_act, tf_act = calc_profile_properties(
        ptype=inp.ptype,
        hw_in=inp.hw,
        tw_in=inp.tw,
        bf_in=inp.bf,
        tf_in=inp.tf,
        b=inp.b_attached,
        t_deck=inp.t_deck,
    )
    data = {
        "rule_basis": "DNV-RU-SHIP Pt.3 Ch.3 Sec.7",
        "ptype": inp.ptype,
        "stiffener_area_cm2": round(A_stiff * 1e-2, 2),
        "total_area_cm2": round(Area * 1e-2, 2),
        "neutral_axis_z_mm": round(z, 2),
        "moment_of_inertia_Iy_cm4": round(Iy * 1e-4, 2),
        "section_modulus_Wy_cm3": round(Wy, 2),
        "effective_flange_width_mm": round(inp.b_attached, 1),
        "attached_plate_thickness_mm": round(inp.t_deck, 1),
        "hw_input_mm": inp.hw,
        "tw_input_mm": inp.tw,
        "bf_input_mm": inp.bf,
        "tf_input_mm": inp.tf,
        "equivalent_profile": {
            "hw_mm": round(hw_act, 1),
            "tw_mm": round(tw_act, 1),
            "bf_mm": round(bf_act, 1),
            "tf_mm": round(tf_act, 1),
        }
    }
    return clean_nan_inf(data)


# =============================================================================
# 2. Markdown 规范计算书生成 (带关键参数突出显示)
# =============================================================================

def generate_end_bracket_markdown(inp: EndBracketDesignInput, res: Dict[str, Any]) -> str:
    """生成端部肘板推荐设计 Markdown 规范计算书（对所有关键物理量进行突出显示）"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    edge_text = (
        '⚠️ <span class="param-red">自由边长度超出屈曲限制 ($l_b > 450(1+t/1000)$)，建议沿自由边设置折边或加强扁钢！</span>'
        if res["edge_reinforcement_suggested"]
        else '✅ <span class="param-green">自由边长度在未加强允许限值内，可采用平直自由边。</span>'
    )

    edge_info = res.get("edge_stiffener", {})
    if edge_info.get("hw_mm", 0) > 0:
        stiff_text = f"- **自由边加强截面要求**: <span class=\"param-blue\">**{edge_info.get('type', 'Flat bars')} {edge_info.get('hw_mm')} × {edge_info.get('tw_mm')} mm**</span> (式 $75\\times 10^{{-3}} l_b \\sqrt{{R_{{eH}}/235}}$)"
    else:
        stiff_text = "- **自由边加强截面要求**: <span class=\"param-blue\">**无需设置加强筋**</span>"

    stiff_section_md = ""
    if res.get("stiffener_calc_data"):
        sc = res["stiffener_calc_data"]
        stiff_section_md = f"""
> 💡 **骨材截面几何验算**: 类型: `{sc['stiffener_type']}`, 实际等效尺寸: `hw={sc['hw_act']} mm, tw={sc['tw_act']} mm, bf={sc['bf_act']} mm, tf={sc['tf_act']} mm`  
> 经积分计算实际提供剖面模数: <span class="param-blue">**Z = {sc['z_cm3']} cm³**</span>, 惯性矩: <span class="param-blue">**Iy = {sc['Iy_cm4']} cm⁴**</span>, 中性轴高: <span class="param-blue">**z_NA = {sc['z_na_mm']} mm**</span>
"""

    md = f"""# 非连续骨材端部肘板设计规范计算书 (End Bracket Design)

**规范依据**: DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]  
**计算时间**: {now_str}  

---

### 一、校核判定结论

- **综合推荐肘板臂长 $l_{{bkt,rec}}$**: <span class="param-blue">**{res['recommended_arm_lbkt_mm']:.1f} mm**</span> (控制准则: `{res['arm_governing_rule']}`)
- **综合要求肘板毛厚度 $t_{{gross,req}}$**: <span class="param-blue">**{res['t_gross_required_mm']:.1f} mm**</span> (控制准则: `{res['thickness_governing_rule']}`)
- **净厚度要求 $t_{{net,req}}$**: <span class="param-blue">**{res['t_net_required_mm']:.2f} mm**</span> (腐蚀裕量 $t_c = {res['corrosion_margin_mm']:.1f}\\text{{ mm}}$)
- **最小完工厚度要求 $t_{{as-built,min}}$**: <span class="param-blue">**{res['t_as_built_min_mm']:.1f} mm**</span> (附加储备裕量 $t_{{vol,add}} = {res['vol_addition_mm']:.1f}\\text{{ mm}}$)
- **自由边构造判定**: {edge_text}
{stiff_text}
{stiff_section_md}
---

### 二、设计输入参数

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 连接骨材高度 | $h_{{stf}}$ | {res['hstf_mm']:.1f} | mm | 决定端部最小支承连接长度 |
| 骨材设计剖面模数 | $W$ | {res['section_modulus_cm3']:.1f} | $\\text{{cm}}^3$ | 构件强度等效所需模数 |
| 肘板屈服极限 | $R_{{eH}}$ | {res['bracket_reh']:.1f} | $\\text{{N/mm}}^2$ | 材料强度系数 $k = 235/R_{{eH}}$ |
| 腐蚀裕量 | $t_c$ | {res['corrosion_margin_mm']:.1f} | mm | 规范腐蚀附加增量 |
| 附加储备裕量 | $t_{{vol,add}}$ | {res['vol_addition_mm']:.1f} | mm | 船东/设计附加厚度裕量 |
| 规范船长 | $L$ | {inp.L:.1f} | m | 确定位置最低板厚依据 |
| 端部连接形式 | Type | {res['connection_type']} | - | 形式 c: 1.8 hstf; 形式 d: 2.2 hstf |
| 构件位置分类 | Location | {res['location']} | - | 通用位置 / 液舱货舱内部 / 上层建筑 |
| 长短肢有效比 | $q$ | {res['extension_factor']:.2f} | - | 肘板直角边比例 ($q \\ge 1.0$) |

---

### 三、详细规范公式推导过程

#### 1. 最小几何连接臂长计算 (DNV Pt.3 Ch.3 Sec.6 [4.3.1])
根据规范连接形式，端部连接臂长下限要求为：
- **最小几何连接臂长**: $l_{{bkt,min}} = {'1.8' if res['connection_type'] == 'c' else '2.2'} \\times h_{{stf}} = {'1.8' if res['connection_type'] == 'c' else '2.2'} \\times {res['hstf_mm']:.1f} =$ <span class="param-blue">**{res['min_connection_arm_mm']:.1f} mm**</span>

#### 2. 有效直边三角形几何与屈曲深度 (DNV Pt.3 Ch.3 Sec.6 Figure 18 & 19)
肘板自由边自骨材趾部起算，有效直角边与自由边长度为：
- **有效短边长度**: $x = l_{{bkt}} - h_{{stf}} =$ <span class="param-blue">**{res['effective_x_mm']:.1f} mm**</span>
- **有效长边长度**: $y = q \\times x = {res['extension_factor']:.2f} \\times {res['effective_x_mm']:.1f} =$ <span class="param-blue">**{res['effective_y_mm']:.1f} mm**</span>
- **自由边跨距**: $l_b = \\sqrt{{x^2 + y^2}} =$ <span class="param-blue">**{res['free_edge_length_lb_mm']:.1f} mm**</span>
- **截面有效深度**: $d_b = \\frac{{x \\cdot y}}{{l_b}} =$ <span class="param-blue">**{res['bracket_depth_db_mm']:.1f} mm**</span>
- **几何深长比**: $d_b / l_b =$ <span class="param-blue">**{res['depth_edge_ratio']:.3f}**</span>

#### 3. 屈曲系数与板厚推导 (DNV Pt.3 Ch.3 Sec.6 [4.3.2])
- **自由边系数**: $C =$ <span class="param-blue">**{res['buckling_c_coeff']:.2f}**</span>，$c_{{bkt}} =$ <span class="param-blue">**{res['cbkt_coeff']:.1f}**</span>
- **构件位置最小净厚度** (Ch.6 Sec.3 Table 2): $t_{{loc,min}} =$ <span class="param-blue">**{res['t_location_min_mm']:.2f} mm**</span>
- **肘板受压屈曲净厚度要求**:
$$t_{{buckling}} = \\frac{{d_b}}{{C}} \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = \\frac{{{res['bracket_depth_db_mm']:.1f}}}{{{res['buckling_c_coeff']:.2f}}} \\sqrt{{\\frac{{{res['bracket_reh']:.1f}}}{{235}}}} = \\mathbf{{{res['t_buckling_net_mm']:.2f}\\text{{ mm}}}}$$
- **设计控制净板厚**:
$$t_{{net,req}} = \\max(t_{{loc,min}}, t_{{buckling}}) = \\max({res['t_location_min_mm']:.2f}, {res['t_buckling_net_mm']:.2f}) = \\mathbf{{{res['t_net_required_mm']:.2f}\\text{{ mm}}}}$$
- **规范毛板厚要求** (Pt.3 Ch.3 Sec.2 [1.2.1]):
$$t_{{gross,raw}} = \\min(t_{{net}} + t_c, 1.25 t_{{net}}) = {res['t_gross_raw_mm']:.2f}\\text{{ mm}} \\implies t_{{gross,req}} = \\mathbf{{{res['t_gross_required_mm']:.1f}\\text{{ mm}}}}$$
- **最小要求完工厚度**:
$$t_{{as-built,min}} = t_{{gross,req}} + t_{{vol,add}} = {res['t_gross_required_mm']:.1f} + {res['vol_addition_mm']:.1f} = \\mathbf{{{res['t_as_built_min_mm']:.1f}\\text{{ mm}}}}$$

#### 4. 基于剖面模数 $W$ 的公式臂长推导 (DNV Pt.3 Ch.3 Sec.6 [4.3.1])
$$l_{{bkt,Z}} = c_{{bkt}} \\sqrt{{\\frac{{W}}{{t_{{net,req}}}}}} = {res['cbkt_coeff']:.1f} \\times \\sqrt{{\\frac{{{res['section_modulus_cm3']:.1f}}}{{{res['t_net_required_mm']:.2f}}}}} = \\mathbf{{{res['formula_arm_mm']:.1f}\\text{{ mm}}}}$$
最终推荐肘板臂长:
$$l_{{bkt,rec}} = \\max(l_{{bkt,min}}, l_{{bkt,Z}}) = \\max({res['min_connection_arm_mm']:.1f}, {res['formula_arm_mm']:.1f}) = \\mathbf{{{res['recommended_arm_lbkt_mm']:.1f}\\text{{ mm}}}}$$
"""
    return md


def generate_bracket_check_markdown(inp: BracketCheckInput, res: Dict[str, Any]) -> str:
    """生成现有肘板合规校核 Markdown 规范计算书（带关键参数突出显示）"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    is_pass = res.get("compliant", False)
    status_pill = '<span class="tag-pass">✅ 全部合格 (PASS)</span>' if is_pass else '<span class="tag-fail">❌ 存在不合格项 (FAIL)</span>'
    arm_pill = '<span class="tag-pass">PASS</span>' if res.get("arm_status") == "PASS" else '<span class="tag-fail">FAIL</span>'
    t_pill = '<span class="tag-pass">PASS</span>' if res.get("thickness_status") == "PASS" else '<span class="tag-fail">FAIL</span>'

    arm_comp_sym = r"\ge" if res.get("arm_status") == "PASS" else "<"
    t_comp_sym = r"\ge" if res.get("thickness_status") == "PASS" else "<"

    md = f"""# 现有肘板方案合规校核规范计算书 (Bracket Compliance Check)

**规范依据**: DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3]  
**计算时间**: {now_str}  

---

### 一、校核判定结论

- **肘板方案综合合规判定**: {status_pill}
- **肘板臂长校核**: 实设 $l_{{bkt,act}} =$ <span class="param-blue">**{inp.actual_arm:.1f} mm**</span>, 规范要求 $l_{{bkt,req}} =$ <span class="param-blue">**{res.get('required_arm_mm', 0.0):.1f} mm**</span> (利用率 $\\eta = {res.get('arm_utilization_ratio', 1.0):.3f}$, {arm_pill})
- **肘板毛板厚校核**: 实设 $t_{{gross,act}} =$ <span class="param-blue">**{inp.actual_thickness:.1f} mm**</span>, 规范要求 $t_{{gross,req}} =$ <span class="param-blue">**{res.get('required_thickness_gross_mm', 0.0):.1f} mm**</span> (利用率 $\\eta = {res.get('thickness_utilization_ratio', 1.0):.3f}$, {t_pill})

---

### 二、设计输入参数

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 连接骨材腹板高度 | $h_{{stf}}$ | {inp.hstf:.1f} | mm | 决定肘板有效起始三角形与连接下限 |
| 骨材设计剖面模数 | $W$ | {inp.section_modulus:.1f} | $\\text{{cm}}^3$ | 构件所传递之设计抗弯强度要求 |
| 实际设计肘板臂长 | $l_{{bkt,act}}$ | {inp.actual_arm:.1f} | mm | 设计图纸或现场提供实设肘板臂长 |
| 实际设计毛板厚 | $t_{{gross,act}}$ | {inp.actual_thickness:.1f} | mm | 肘板实设毛板厚度 |
| 腐蚀裕量 | $t_c$ | {inp.corrosion_margin:.1f} | mm | 实际净厚 $t_{{net,act}} =$ <span class="param-blue">**{res.get('actual_thickness_net_mm', 0.0):.2f} mm**</span> |
| 肘板材料屈服极限 | $R_{{eH}}$ | {inp.bracket_reh:.1f} | $\\text{{N/mm}}^2$ | 材料强度系数 $k = 235/R_{{eH}}$ |
| 船长 | $L$ | {inp.L:.1f} | m | 确定位置最低板厚依据 |
| 端部连接形式 | Type | {inp.connection_type} | - | 形式 c: 1.8 hstf; 形式 d: 2.2 hstf |
| 构件位置分类 | Loc | {res.get('location', inp.location)} | - | 通用位置 / 液舱货舱内部 / 上层建筑 |

---

### 三、详细规范指标校核

#### 1. 臂长尺寸合规校核 (DNV Pt.3 Ch.3 Sec.6 [4.3.1])
- **最小几何连接臂长要求**:
$$l_{{bkt,min}} = {'1.8' if inp.connection_type == 'c' else '2.2'} \\times h_{{stf}} = \\mathbf{{{res.get('min_connection_arm_mm', 0.0):.1f}\\text{{ mm}}}}$$
- **截面模数要求计算臂长**:
$$l_{{bkt,Z}} = c_{{bkt}} \\sqrt{{\\frac{{W}}{{t_{{net,act}}}}}} = {res.get('cbkt_coeff', 70.0):.1f} \\times \\sqrt{{\\frac{{{inp.section_modulus:.1f}}}{{{res.get('actual_thickness_net_mm', 1.0):.2f}}}}} = \\mathbf{{{res.get('formula_arm_mm', 0.0):.1f}\\text{{ mm}}}}$$
- **规范控制要求臂长**: $l_{{bkt,req}} = \\max(l_{{bkt,min}}, l_{{bkt,Z}}) =$ <span class="param-blue">**{res.get('required_arm_mm', 0.0):.1f} mm**</span>
- **臂长判定**: $l_{{bkt,act}} = {inp.actual_arm:.1f}\\text{{ mm}} {arm_comp_sym} l_{{bkt,req}} = {res.get('required_arm_mm', 0.0):.1f}\\text{{ mm}} \\implies$ {arm_pill}

#### 2. 肘板厚度与屈曲强度校核 (DNV Pt.3 Ch.3 Sec.6 [4.3.2])
- **自由边跨距与计算深度**: $l_b =$ <span class="param-blue">**{res.get('free_edge_length_lb_mm', 0.0):.1f} mm**</span>，$d_b =$ <span class="param-blue">**{res.get('bracket_depth_db_mm', 0.0):.1f} mm**</span>
- **位置最低净厚度要求**: $t_{{loc,min}} =$ <span class="param-blue">**{res.get('t_location_min_mm', 0.0):.2f} mm**</span>
- **面内受压屈曲净厚度要求**:
$$t_{{buckling}} = \\frac{{d_b}}{{C}} \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = \\frac{{{res.get('bracket_depth_db_mm', 0.0):.1f}}}{{{res.get('buckling_c_coeff', 20.0):.2f}}} \\sqrt{{\\frac{{{inp.bracket_reh:.1f}}}{{235}}}} = \\mathbf{{{res.get('t_buckling_net_mm', 0.0):.2f}\\text{{ mm}}}}$$
- **规范要求最小净板厚**: $t_{{net,req}} = \\max(t_{{loc,min}}, t_{{buckling}}) =$ <span class="param-blue">**{res.get('required_thickness_net_mm', 0.0):.2f} mm**</span>
- **规范要求毛板厚度**: $t_{{gross,req}} =$ <span class="param-blue">**{res.get('required_thickness_gross_mm', 0.0):.1f} mm**</span>
- **板厚判定**: $t_{{gross,act}} = {inp.actual_thickness:.1f}\\text{{ mm}} {t_comp_sym} t_{{gross,req}} = {res.get('required_thickness_gross_mm', 0.0):.1f}\\text{{ mm}} \\implies$ {t_pill}
"""
    return md


def generate_tripping_markdown(inp: TrippingBracketInput, res: Dict[str, Any]) -> str:
    """生成防倾肘板计算与选型 Markdown 规范计算书（带关键参数突出显示）"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    backing_pill = '<span class="tag-fail">⚠️ 必须设置背肘板 (Backing Bracket Required)</span>' if res["backing_bracket_required"] else '<span class="tag-pass">✅ 无需设置对侧背肘板</span>'
    flange_conn_bkt = '<span class="param-red">⚠️ 必须焊接固定至翼板边缘</span>' if res["bracket_side_flange_connection_required"] else '<span class="param-green">✅ 无需延伸至翼板外缘焊接</span>'
    flange_conn_opp = '<span class="param-red">⚠️ 必须焊接固定至翼板边缘</span>' if res["opposite_side_flange_connection_required"] else '<span class="param-green">✅ 无需延伸至翼板外缘焊接</span>'

    md = f"""# 防倾肘板计算与选型规范计算书 (Tripping Bracket Design)

**规范依据**: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 & Pt.3 Ch.3 Sec.6 [4.3]  
**计算时间**: {now_str}  

---

### 一、校核判定结论

- **防倾肘板允许最大间距**: $s_{{b,allow}} =$ <span class="param-blue">**{res['allowable_spacing_m']:.2f} m**</span> (表列上限 $s_{{b,max}} = {res['maximum_table_spacing_m']:.2f}\\text{{ m}}$)
- **最小连接臂长要求**: $d_{{min}} =$ <span class="param-blue">**{res['minimum_arm_length_mm']:.1f} mm**</span> (式 $0.38h$)
- **防倾肘板要求毛板厚**: $t_{{b,gross}} =$ <span class="param-blue">**{res['required_gross_thickness_mm']:.1f} mm**</span> (净厚度 $t_{{b,net}} = {res['minimum_net_thickness_mm']:.2f}\\text{{ mm}}$)
- **背肘板设置判定**: {backing_pill}
- **翼板边缘连接要求**:
  - 肘板侧翼板外伸 ($b_{{out}} = {inp.bracket_side_flange_outstand:.1f}\\text{{ mm}}$): {flange_conn_bkt}
  - 反侧翼板外伸 ($b_{{out}} = {inp.opposite_side_flange_outstand:.1f}\\text{{ mm}}$): {flange_conn_opp}

---

### 二、设计输入参数

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 主支撑构件所在位置 | Location | {res['location']} | - | 底部与甲板 (Deck and bottom) / 舱壁与舷侧 (Bulkheads and side) |
| 构件翼板对称形式 | Symmetry | {res['flange_symmetry']} | - | 对称翼板 (Symmetrical) / 不对称翼板 (Unsymmetrical) |
| 构件翼板总宽度 | $b_f$ | {inp.face_plate_width:.1f} | mm | 主构件面板总宽度 |
| 腹板设计高度 / 肘板高度 | $h$ | {inp.bracket_height:.1f} | mm | 构件腹板高度，决定防倾肘板最小臂长 |
| 规范船长 | $L$ | {inp.rule_length:.1f} | m | 计算位置最低板厚依据 |
| 附连板要求净厚度 | $t_{{p,net}}$ | {inp.attached_plating_required_net_thickness:.1f} | mm | 外板或甲板设计计算净厚度 |
| 腐蚀裕量 | $t_c$ | {inp.total_corrosion_addition:.1f} | mm | 规范腐蚀裕量附加值 |
| 肘板侧翼板外伸宽度 | $b_{{f1}}$ | {inp.bracket_side_flange_outstand:.1f} | mm | 判定是否须连接面板边缘标准 (> 180mm) |
| 反侧翼板外伸宽度 | $b_{{f2}}$ | {inp.opposite_side_flange_outstand:.1f} | mm | 判定是否须连接面板边缘标准 (> 180mm) |

---

### 三、详细规范计算与推导过程

#### 1. 允许最大间距推导 (DNV Pt.3 Ch.10 Sec.5 Table 4)
- 间距系数: $C =$ <span class="param-blue">**{res['spacing_coefficient']:.3f}**</span>，表列最大允许间距: $s_{{b,max}} =$ <span class="param-blue">**{res['maximum_table_spacing_m']:.2f} m**</span>
- 经验计算跨距: $s_{{b,calc}} = C \\times b_f = {res['spacing_coefficient']:.3f} \\times {inp.face_plate_width:.1f} \\times 10^{{-3}} =$ <span class="param-blue">**{res['spacing_coefficient'] * inp.face_plate_width * 1e-3:.2f} m**</span>
- 规范允许设计间距:
$$s_{{b,allow}} = \\min(\\max(s_{{b,calc}}, 3.0), s_{{b,max}}) = \\mathbf{{{res['allowable_spacing_m']:.2f}\\text{{ m}}}}$$

#### 2. 防倾肘板几何与板厚尺寸 (DNV Pt.3 Ch.3 Sec.6 [4.3.3])
- **最小连接臂长**: $d_{{min}} = 0.38 \\times h = 0.38 \\times {inp.bracket_height:.1f} =$ <span class="param-blue">**{res['minimum_arm_length_mm']:.1f} mm**</span>
- **最低净板厚**: $t_{{b,net}} = \\max(4.5 + 0.01 \\min(L, 250), 0.4 t_{{p,net}}) =$ <span class="param-blue">**{res['minimum_net_thickness_mm']:.2f} mm**</span>
- **规范要求毛板厚度**: $t_{{b,gross}} = \\min(t_{{b,net}} + t_c, 1.25 t_{{b,net}}) =$ <span class="param-blue">**{res['required_gross_thickness_mm']:.1f} mm**</span>

#### 3. 构造与防侧倾构造要求 (DNV Pt.3 Ch.3 Sec.6 [4.3.3] & [4.3.4])
- **背肘板要求**: 当翼板对称且总宽度 $b_f > 400\\text{{ mm}}$ 时，腹板对侧必须设置有效背肘板以防扭曲侧倾。当前翼板宽度为 **{inp.face_plate_width:.1f} mm** $\\implies$ **{'需设背肘板' if res['backing_bracket_required'] else '无需设背肘板'}**。
- **翼板边缘焊接要求**: 当单侧外伸宽度大于 $180\\text{{ mm}}$ 时，肘板必须延伸并焊至翼板外侧以提供有效侧向抗扭约束。
"""
    return md


def generate_section_markdown(inp: SectionPropertiesInput, res: Dict[str, Any]) -> str:
    """生成组合截面特性分析 Markdown 规范计算书（带关键参数突出显示）"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    eq = res["equivalent_profile"]
    is_bulb = "Bulb" in inp.ptype or "球扁" in inp.ptype

    bulb_mapping_md = ""
    if is_bulb:
        bulb_mapping_md = f"""
#### DNV 球扁钢等效角钢映射 (DNV Pt.3 Ch.3 Sec.7 [1.4.1])
根据规范标准，公称球扁钢 (HP {inp.hw:.0f}×{inp.tw:.1f}) 精确转换为等效角钢几何：
- 等效腹板高度: $h_w = h_w^* - \\frac{{h_w^*}}{{9.2}} + 2 =$ <span class="param-blue">**{eq['hw_mm']:.1f} mm**</span>
- 等效腹板厚度: $t_w = t_w^* =$ <span class="param-blue">**{eq['tw_mm']:.1f} mm**</span>
- 等效翼板宽度: $b_f = \\alpha \\left(t_w^* + \\frac{{h_w^*}}{{6.7}} - 2\\right) =$ <span class="param-blue">**{eq['bf_mm']:.1f} mm**</span>
- 等效翼板厚度: $t_f = \\frac{{h_w^*}}{{9.2}} - 2 =$ <span class="param-blue">**{eq['tf_mm']:.1f} mm**</span>
"""

    md = f"""# 骨材与带板组合截面力学特性报告 (Section Properties)

**规范依据**: DNV-RU-SHIP Pt.3 Ch.3 Sec.7 [1.4]  
**计算时间**: {now_str}  

---

### 一、核心力学特性计算结果

- **组合截面剖面模数 $W_y$**: <span class="param-blue">**{res['section_modulus_Wy_cm3']:.1f} cm³**</span>
- **组合截面惯性矩 $I_y$**: <span class="param-blue">**{res['moment_of_inertia_Iy_cm4']:.1f} cm⁴**</span>
- **截面塑性中性轴高度 $z_{{NA}}$**: <span class="param-blue">**{res['neutral_axis_z_mm']:.2f} mm**</span> (自附连带板外表面计)
- **骨材净截面面积 $A_{{stiff}}$**: <span class="param-blue">**{res['stiffener_area_cm2']:.2f} cm²**</span> (组合总面积 $A_{{total}} =$ <span class="param-blue">**{res['total_area_cm2']:.2f} cm²**</span>)

---

### 二、几何输入参数

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 型材类型 | Type | {inp.ptype} | - | HP Bulb (球扁钢) / T-bar / Angle / Flat Bar |
| 腹板公称高度 | $h_w$ | {inp.hw:.1f} | mm | 型材腹板高度 |
| 腹板公称厚度 | $t_w$ | {inp.tw:.1f} | mm | 型材腹板厚度 |
| 翼板宽度 | $b_f$ | {inp.bf:.1f} | mm | 翼板总宽度 (球扁钢/扁钢自动推导或忽略) |
| 翼板厚度 | $t_f$ | {inp.tf:.1f} | mm | 翼板厚度 (球扁钢/扁钢自动推导或忽略) |
| 附连带板有效宽度 | $b$ | {inp.b_attached:.1f} | mm | DNV Pt.3 Ch.3 Sec.7 [1.3] 有效带板宽度 |
| 附连带板厚度 | $t_p$ | {inp.t_deck:.1f} | mm | 外板或甲板净厚度 |

---

### 三、详细截面力学积分推导过程
{bulb_mapping_md}
#### 1. 各微元面积与一阶面积矩 (自带板外底面起算)
- 附连带板面积: $A_{{deck}} = b \\cdot t_p =$ <span class="param-blue">**{inp.b_attached * inp.t_deck * 1e-2:.2f} cm²**</span>, 形心 $z_1 =$ <span class="param-blue">**{inp.t_deck / 2:.2f} mm**</span>
- 型材腹板面积: $A_w = h_w \\cdot t_w =$ <span class="param-blue">**{eq['hw_mm'] * eq['tw_mm'] * 1e-2:.2f} cm²**</span>, 形心 $z_2 =$ <span class="param-blue">**{inp.t_deck + eq['hw_mm'] / 2:.2f} mm**</span>
- 型材翼板面积: $A_f = b_f \\cdot t_f =$ <span class="param-blue">**{eq['bf_mm'] * eq['tf_mm'] * 1e-2:.2f} cm²**</span>, 形心 $z_3 =$ <span class="param-blue">**{inp.t_deck + eq['hw_mm'] + eq['tf_mm'] / 2:.2f} mm**</span>
- 组合总面积: $A_{{total}} = A_{{deck}} + A_w + A_f =$ <span class="param-blue">**{res['total_area_cm2']:.2f} cm²**</span>

#### 2. 中性轴中位高度计算
$$z_{{NA}} = \\frac{{\\sum A_i z_i}}{{A_{{total}}}} = \\mathbf{{{res['neutral_axis_z_mm']:.2f}\\text{{ mm}}}}$$

#### 3. 移轴定理求惯性矩与剖面模数
采用移轴定理积分求取平行于带板主轴的截面惯性矩 $I_y$：
$$I_y = \\sum \\left( I_{{0,i}} + A_i (z_i - z_{{NA}})^2 \\right) = \\mathbf{{{res['moment_of_inertia_Iy_cm4']:.1f}\\text{{ cm}}^4}}$$
截面最外边缘到中性轴距离为 $y_{{max}} = {inp.t_deck + eq['hw_mm'] + eq['tf_mm'] - res['neutral_axis_z_mm']:.2f}\\text{{ mm}}$，构件截面剖面模数:
$$W_y = \\frac{{I_y}}{{y_{{max}}}} = \\mathbf{{{res['section_modulus_Wy_cm3']:.1f}\\text{{ cm}}^3}}$$
"""
    return md


# =============================================================================
# 3. 专业 Word (.docx) 导出服务
# =============================================================================

def generate_bracket_docx(
    submodule: str,
    title: str,
    input_data: Dict[str, Any],
    result_data: Dict[str, Any]
) -> io.BytesIO:
    """生成专业 Word (.docx) 规范计算书"""
    doc = docx.Document()

    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Arial'
    normal_style.font.size = Pt(12.0)
    rPr = normal_style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:ascii'), 'Arial')
    rFonts.set(qn('w:hAnsi'), 'Arial')
    rFonts.set(qn('w:cs'), 'Arial')
    rFonts.set(qn('w:eastAsia'), '宋体')

    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    doc_title = title or SUBMODULE_TITLES.get(sub_key, "肘板设计与截面力学校核计算书")

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(8)
    p_title.paragraph_format.space_after = Pt(14)
    run_title = p_title.add_run(doc_title)
    run_title.font.size = Pt(16.0)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(15, 23, 42)

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_meta.paragraph_format.space_after = Pt(12)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    run_meta = p_meta.add_run(f"规范依据: DNV-RU-SHIP Pt.3 | 计算时间: {now_str}")
    run_meta.font.size = Pt(9.5)
    run_meta.font.color.rgb = RGBColor(100, 116, 139)

    def set_cell_border(cell, **kwargs):
        tcPr = cell._element.get_or_add_tcPr()
        tcBorders = parse_xml(r'''
            <w:tcBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                <w:top w:val="{top}" w:sz="4" w:space="0" w:color="CCCCCC"/>
                <w:left w:val="{left}" w:sz="4" w:space="0" w:color="CCCCCC"/>
                <w:bottom w:val="{bottom}" w:sz="4" w:space="0" w:color="CCCCCC"/>
                <w:right w:val="{right}" w:sz="4" w:space="0" w:color="CCCCCC"/>
            </w:tcBorders>
        '''.format(
            top=kwargs.get('top', 'single'),
            left=kwargs.get('left', 'single'),
            bottom=kwargs.get('bottom', 'single'),
            right=kwargs.get('right', 'single')
        ))
        tcPr.append(tcBorders)

    def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
        tcPr = cell._element.get_or_add_tcPr()
        tcMar = parse_xml(r'''
            <w:tcMar xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                <w:top w:w="{top}" w:type="dxa"/>
                <w:bottom w:w="{bottom}" w:type="dxa"/>
                <w:left w:w="{left}" w:type="dxa"/>
                <w:right w:w="{right}" w:type="dxa"/>
            </w:tcMar>
        '''.format(top=top, bottom=bottom, left=left, right=right))
        tcPr.append(tcMar)

    p_sec1 = doc.add_paragraph()
    p_sec1.paragraph_format.space_before = Pt(10)
    p_sec1.paragraph_format.space_after = Pt(6)
    r_s1 = p_sec1.add_run("一、校核结论与判定 (Assessment Verdict)")
    r_s1.font.size = Pt(13.0)
    r_s1.font.bold = True
    r_s1.font.color.rgb = RGBColor(30, 58, 138)

    table_sum = doc.add_table(rows=1, cols=4)
    table_sum.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table_sum.rows[0].cells
    hdr[0].text = "校核项目"
    hdr[1].text = "计算要求值"
    hdr[2].text = "实际/提供值"
    hdr[3].text = "结论判定"

    for c in hdr:
        set_cell_border(c, top="single", bottom="single", left="none", right="none")
        set_cell_margins(c, 120, 120, 150, 150)
        c.paragraphs[0].runs[0].font.bold = True
        c.paragraphs[0].runs[0].font.size = Pt(10.5)

    if sub_key == "end_bracket":
        row1 = table_sum.add_row().cells
        row1[0].text = "推荐肘板臂长 lbkt"
        row1[1].text = f"≥ {result_data.get('recommended_arm_lbkt_mm', 0):.1f} mm"
        row1[2].text = f"{result_data.get('recommended_arm_lbkt_mm', 0):.1f} mm"
        row1[3].text = "推荐采用"

        row2 = table_sum.add_row().cells
        row2[0].text = "推荐毛板厚度 t_gross"
        row2[1].text = f"≥ {result_data.get('t_gross_required_mm', 0):.1f} mm"
        row2[2].text = f"{result_data.get('t_gross_required_mm', 0):.1f} mm"
        row2[3].text = "推荐采用"

        row3 = table_sum.add_row().cells
        row3[0].text = "最小完工厚度要求"
        row3[1].text = f"≥ {result_data.get('t_as_built_min_mm', 0):.1f} mm"
        row3[2].text = f"{result_data.get('t_as_built_min_mm', 0):.1f} mm"
        row3[3].text = "满足完工要求"

    elif sub_key == "bracket_check":
        row1 = table_sum.add_row().cells
        row1[0].text = "肘板臂长校核"
        row1[1].text = f"≥ {result_data.get('required_arm_mm', 0):.1f} mm"
        row1[2].text = f"{result_data.get('actual_arm_mm', 0):.1f} mm"
        row1[3].text = "PASS" if result_data.get("arm_status") == "PASS" else "FAIL"

        row2 = table_sum.add_row().cells
        row2[0].text = "肘板毛板厚校核"
        row2[1].text = f"≥ {result_data.get('required_thickness_gross_mm', 0):.1f} mm"
        row2[2].text = f"{result_data.get('actual_thickness_gross_mm', 0):.1f} mm"
        row2[3].text = "PASS" if result_data.get("thickness_status") == "PASS" else "FAIL"

        row3 = table_sum.add_row().cells
        row3[0].text = "综合合规判定"
        row3[1].text = "所有指标达标"
        row3[2].text = "-"
        row3[3].text = "PASS" if result_data.get("compliant") else "FAIL"

    elif sub_key == "tripping_bracket":
        row1 = table_sum.add_row().cells
        row1[0].text = "防倾肘板最大允许间距"
        row1[1].text = f"≤ {result_data.get('allowable_spacing_m', 0):.2f} m"
        row1[2].text = f"上限 {result_data.get('maximum_table_spacing_m', 0):.2f} m"
        row1[3].text = "满足跨距约束"

        row2 = table_sum.add_row().cells
        row2[0].text = "最小肘板臂长"
        row2[1].text = f"≥ {result_data.get('minimum_arm_length_mm', 0):.1f} mm"
        row2[2].text = "0.38h"
        row2[3].text = "设计要求"

        row3 = table_sum.add_row().cells
        row3[0].text = "对侧背肘板要求"
        row3[1].text = "bf > 400mm且对称"
        row3[2].text = f"bf = {result_data.get('face_plate_width_mm', 0):.1f} mm"
        row3[3].text = "必须设置背肘板" if result_data.get("backing_bracket_required") else "无需背肘板"

    elif sub_key == "section_properties":
        row1 = table_sum.add_row().cells
        row1[0].text = "组合剖面模数 Wy"
        row1[1].text = "-"
        row1[2].text = f"{result_data.get('section_modulus_Wy_cm3', 0):.1f} cm³"
        row1[3].text = "计算完成"

        row2 = table_sum.add_row().cells
        row2[0].text = "组合惯性矩 Iy"
        row2[1].text = "-"
        row2[2].text = f"{result_data.get('moment_of_inertia_Iy_cm4', 0):.1f} cm⁴"
        row2[3].text = "计算完成"

        row3 = table_sum.add_row().cells
        row3[0].text = "塑性中性轴高度 z"
        row3[1].text = "-"
        row3[2].text = f"{result_data.get('neutral_axis_z_mm', 0):.2f} mm"
        row3[3].text = "自带板底表面起算"

    for row in table_sum.rows[1:]:
        for c in row.cells:
            set_cell_border(c, top="single", bottom="single", left="none", right="none")
            set_cell_margins(c, 100, 100, 150, 150)
            c.paragraphs[0].runs[0].font.size = Pt(10.0)

    p_sec2 = doc.add_paragraph()
    p_sec2.paragraph_format.space_before = Pt(14)
    p_sec2.paragraph_format.space_after = Pt(6)
    r_s2 = p_sec2.add_run("二、设计输入参数表 (Design Input Parameters)")
    r_s2.font.size = Pt(13.0)
    r_s2.font.bold = True
    r_s2.font.color.rgb = RGBColor(30, 58, 138)

    table_inp = doc.add_table(rows=1, cols=4)
    table_inp.alignment = WD_TABLE_ALIGNMENT.CENTER
    ihdr = table_inp.rows[0].cells
    ihdr[0].text = "参数名称"
    ihdr[1].text = "物理符号"
    ihdr[2].text = "输入数值"
    ihdr[3].text = "工程单位"

    for c in ihdr:
        set_cell_border(c, top="single", bottom="single", left="none", right="none")
        set_cell_margins(c, 120, 120, 150, 150)
        c.paragraphs[0].runs[0].font.bold = True
        c.paragraphs[0].runs[0].font.size = Pt(10.5)

    for k, v in input_data.items():
        if k in ["submodule", "title"]:
            continue
        r = table_inp.add_row().cells
        r[0].text = str(k)
        r[1].text = "-"
        r[2].text = str(v)
        r[3].text = "mm" if any(x in k.lower() for x in ["arm", "h", "b", "t", "w", "thick", "width", "height"]) else "-"
        for c in r:
            set_cell_border(c, top="single", bottom="single", left="none", right="none")
            set_cell_margins(c, 90, 90, 150, 150)
            c.paragraphs[0].runs[0].font.size = Pt(10.0)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 4. 批量处理与模板生成服务
# =============================================================================

SUBMODULE_FIELDS = {
    "end_bracket": [
        ("L", "船长(m)", 150.0),
        ("location", "位置分类", "Other structure"),
        ("connection_type", "连接形式(c/d)", "c"),
        ("smaller_stiffener_to_primary", "连接至主构件(TRUE/FALSE)", False),
        ("apply_compression_buckling", "考虑受压屈曲(TRUE/FALSE)", True),
        ("bracket_reh", "屈服极限(N/mm2)", 235.0),
        ("section_modulus", "所需模数Zreq(cm3)", 380.0),
        ("hstf", "骨材高度(mm)", 240.0),
        ("tw_net", "净腹板厚(mm)", 10.0),
        ("corrosion_margin", "腐蚀裕量(mm)", 1.5),
        ("vol_addition", "附加储备裕量(mm)", 0.0),
        ("extension_factor", "长短肢比q", 1.0),
    ],
    "bracket_check": [
        ("hstf", "骨材腹板高度(mm)", 240.0),
        ("section_modulus", "骨材截面模数(cm3)", 380.0),
        ("actual_arm", "实设臂长(mm)", 450.0),
        ("actual_thickness", "实设毛厚(mm)", 11.0),
        ("corrosion_margin", "腐蚀裕量(mm)", 1.5),
        ("bracket_reh", "屈服极限(N/mm2)", 235.0),
        ("L", "船长(m)", 150.0),
        ("connection_type", "连接形式(c/d)", "c"),
        ("location", "位置分类", "Other structure"),
        ("extension_factor", "长短肢比q", 1.0),
        ("has_edge_reinforcement", "是否折边(TRUE/FALSE)", False),
    ],
    "tripping_bracket": [
        ("location", "构件位置", "Deck and bottom"),
        ("flange_symmetry", "翼板对称性", "Symmetrical flange"),
        ("face_plate_width", "翼板宽度(mm)", 200.0),
        ("bracket_height", "腹板/肘板高度(mm)", 600.0),
        ("rule_length", "船长(m)", 150.0),
        ("attached_plating_required_net_thickness", "附连板净厚(mm)", 10.0),
        ("total_corrosion_addition", "腐蚀裕量(mm)", 1.5),
        ("bracket_side_flange_outstand", "肘板侧外伸(mm)", 90.0),
        ("opposite_side_flange_outstand", "反侧外伸(mm)", 90.0),
    ],
    "section_properties": [
        ("ptype", "型材类型", "HP Bulb"),
        ("hw", "腹板高度(mm)", 240.0),
        ("tw", "腹板厚度(mm)", 10.0),
        ("bf", "翼板宽度(mm)", 0.0),
        ("tf", "翼板厚度(mm)", 0.0),
        ("b_attached", "附连带板宽(mm)", 800.0),
        ("t_deck", "附连带板厚(mm)", 12.0),
    ]
}


def generate_excel_template(submodule: str) -> io.BytesIO:
    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    hdr_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    hdr_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    data_font = Font(name="Arial", size=10)
    thin_border = Border(
        left=Side(style="thin", color="CCCCCC"),
        right=Side(style="thin", color="CCCCCC"),
        top=Side(style="thin", color="CCCCCC"),
        bottom=Side(style="thin", color="CCCCCC"),
    )

    targets = [sub_key] if sub_key in SUBMODULE_FIELDS else list(SUBMODULE_FIELDS.keys())

    for tgt in targets:
        fields = SUBMODULE_FIELDS[tgt]
        ws = wb.create_sheet(title=tgt)

        for col_idx, (fkey, flabel, _) in enumerate(fields, 1):
            cell = ws.cell(row=1, column=col_idx, value=fkey)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        for col_idx, (_, _, dval) in enumerate(fields, 1):
            cell = ws.cell(row=2, column=col_idx, value=dval)
            cell.font = data_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def run_batch_calculation(submodule: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    results = []

    for item in items:
        cleaned = {k: (v if pd.notnull(v) else None) for k, v in item.items()}

        try:
            if sub_key == "end_bracket":
                inp = EndBracketDesignInput(
                    L=float(cleaned.get("L") or 150.0),
                    location=str(cleaned.get("location") or "Other structure").strip(),
                    connection_type=str(cleaned.get("connection_type") or "c").strip(),
                    smaller_stiffener_to_primary=bool(cleaned.get("smaller_stiffener_to_primary", False)),
                    apply_compression_buckling=bool(cleaned.get("apply_compression_buckling", True)),
                    bracket_reh=float(cleaned.get("bracket_reh") or 235.0),
                    section_modulus=float(cleaned.get("section_modulus") or 380.0),
                    hstf=float(cleaned.get("hstf") or 240.0),
                    tw_net=float(cleaned.get("tw_net") or 10.0),
                    corrosion_margin=float(cleaned.get("corrosion_margin") or 1.5),
                    vol_addition=float(cleaned.get("vol_addition") or 0.0),
                    extension_factor=float(cleaned.get("extension_factor") or 1.0),
                )
                calc_res = design_end_bracket(inp)
                merged = {**cleaned, **calc_res}
                merged["status"] = "SUCCESS"

            elif sub_key == "bracket_check":
                inp = BracketCheckInput(
                    hstf=float(cleaned.get("hstf") or 240.0),
                    section_modulus=float(cleaned.get("section_modulus") or 380.0),
                    actual_arm=float(cleaned.get("actual_arm") or 450.0),
                    actual_thickness=float(cleaned.get("actual_thickness") or 11.0),
                    corrosion_margin=float(cleaned.get("corrosion_margin") or 1.5),
                    bracket_reh=float(cleaned.get("bracket_reh") or 235.0),
                    L=float(cleaned.get("L") or 150.0),
                    connection_type=str(cleaned.get("connection_type") or "c").strip(),
                    location=str(cleaned.get("location") or "Other structure").strip(),
                    extension_factor=float(cleaned.get("extension_factor") or 1.0),
                    has_edge_reinforcement=bool(cleaned.get("has_edge_reinforcement", False)),
                )
                calc_res = check_existing_bracket(inp)
                merged = {**cleaned, **calc_res}
                merged["status"] = "SUCCESS"

            elif sub_key == "tripping_bracket":
                inp = TrippingBracketInput(
                    location=str(cleaned.get("location") or "Deck and bottom").strip(),
                    flange_symmetry=str(cleaned.get("flange_symmetry") or "Symmetrical flange").strip(),
                    face_plate_width=float(cleaned.get("face_plate_width") or 200.0),
                    bracket_height=float(cleaned.get("bracket_height") or 600.0),
                    rule_length=float(cleaned.get("rule_length") or 150.0),
                    attached_plating_required_net_thickness=float(cleaned.get("attached_plating_required_net_thickness") or 10.0),
                    total_corrosion_addition=float(cleaned.get("total_corrosion_addition") or 1.5),
                    bracket_side_flange_outstand=float(cleaned.get("bracket_side_flange_outstand") or 90.0),
                    opposite_side_flange_outstand=float(cleaned.get("opposite_side_flange_outstand") or 90.0),
                )
                calc_res = design_tripping_bracket(inp)
                merged = {**cleaned, **calc_res}
                merged["status"] = "SUCCESS"

            elif sub_key == "section_properties":
                inp = SectionPropertiesInput(
                    ptype=str(cleaned.get("ptype") or "HP Bulb").strip(),
                    hw=float(cleaned.get("hw") or 240.0),
                    tw=float(cleaned.get("tw") or 10.0),
                    bf=float(cleaned.get("bf") or 0.0),
                    tf=float(cleaned.get("tf") or 0.0),
                    b_attached=float(cleaned.get("b_attached") or 800.0),
                    t_deck=float(cleaned.get("t_deck") or 12.0),
                )
                calc_res = calculate_section_properties(inp)
                merged = {**cleaned, **calc_res}
                merged["status"] = "SUCCESS"
            else:
                merged = {**cleaned, "status": "ERROR", "error": f"未知子模块: {submodule}"}

        except Exception as e:
            merged = {**cleaned, "status": "ERROR", "error": str(e)}

        results.append(clean_nan_inf(merged))

    return results


def export_batch_results_excel(submodule: str, items: List[Dict[str, Any]]) -> io.BytesIO:
    df = pd.DataFrame(items)
    df = df.where(pd.notnull(df), None)

    wb = openpyxl.Workbook()
    ws = wb.active
    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    ws.title = f"{sub_key}_Results"

    hdr_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    hdr_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    data_font = Font(name="Arial", size=10)
    thin_border = Border(
        left=Side(style="thin", color="CCCCCC"),
        right=Side(style="thin", color="CCCCCC"),
        top=Side(style="thin", color="CCCCCC"),
        bottom=Side(style="thin", color="CCCCCC"),
    )

    for col_idx, col_name in enumerate(df.columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=str(col_name))
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, row_data in enumerate(df.itertuples(index=False), 2):
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=str(val) if val is not None else "")
            cell.font = data_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def generate_bracket_batch_template() -> bytes:
    buf = generate_excel_template("all")
    return buf.getvalue()


def process_bracket_batch_calculation(file_bytes: bytes) -> bytes:
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')
    out_io = io.BytesIO()

    with pd.ExcelWriter(out_io, engine='openpyxl') as writer:
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            df = df.where(pd.notnull(df), None)
            records = df.to_dict(orient="records")
            s_lower = sheet_name.lower()

            if "end" in s_lower:
                res_records = run_batch_calculation("end_bracket", records)
            elif "check" in s_lower:
                res_records = run_batch_calculation("bracket_check", records)
            elif "trip" in s_lower:
                res_records = run_batch_calculation("tripping_bracket", records)
            elif "sec" in s_lower:
                res_records = run_batch_calculation("section_properties", records)
            else:
                res_records = records

            pd.DataFrame(res_records).to_excel(writer, sheet_name=sheet_name, index=False)

    return out_io.getvalue()
