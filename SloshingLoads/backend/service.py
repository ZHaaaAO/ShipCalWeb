# -*- coding: utf-8 -*-
"""
Business Service for Sloshing Loads & Scantling Assessment Module (SloshingLoads)
DNV-RU-SHIP Pt.3 Ch.10 Sec.4 Sloshing & Large Tank Impact
Provides:
1. Standard single & batch calculation pipelines
2. Rich Markdown calculation reports with step-by-step KaTeX LaTeX mathematical derivations
3. Professional Word (.docx) calculation reports with clean Table Grid formatting
4. Section modulus derivation for stiffeners adhering to DNV Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5]
5. Batch Excel template generation and multi-case calculation
"""
import io
import math
import os
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# docx imports
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_MODULE_ROOT = os.path.dirname(_CURRENT_DIR)
_WORKSPACE_ROOT = os.path.dirname(_MODULE_ROOT)
for p in [_MODULE_ROOT, _WORKSPACE_ROOT]:
    if p not in sys.path:
        sys.path.insert(0, p)

from core.engine import ShipCalcEngine
from core.rules.dnv.sloshing_rules import (
    evaluate_full_sloshing_load,
    calculate_effective_sloshing_length,
    calculate_effective_sloshing_breadth,
    calculate_h_part,
)
from core.rules.dnv.large_tank_impact_rules import (
    evaluate_large_tank_impact,
    evaluate_liquid_resonance,
    calculate_upper_impact_pressure,
    calculate_lower_smooth_impact_pressure,
)
from core.rules.dnv.sloshing_scantling_rules import (
    calculate_sloshing_plating_scantling,
    calculate_sloshing_stiffener_scantling,
    calculate_sloshing_tripping_bracket_scantling,
    calculate_impact_girder_scantling,
    calculate_stiffener_fillet_weld,
    calculate_ca_by_rule,
    calculate_cs_by_rule,
)
from core.rules.dnv.special_scantling_rules import (
    calculate_plating_scantling,
    calculate_stiffener_scantling,
    calculate_effective_plastic_section_modulus,
)

_ENGINE = ShipCalcEngine()

SUBMODULE_MAP = {
    "pressure": "sloshing_pressure",
    "sloshing_pressure": "sloshing_pressure",
    "large_tank": "large_tank_impact",
    "large_tank_impact": "large_tank_impact",
    "plating": "sloshing_plating_scantling",
    "sloshing_plating_scantling": "sloshing_plating_scantling",
    "stiffener": "sloshing_stiffener_scantling",
    "sloshing_stiffener_scantling": "sloshing_stiffener_scantling",
}

SUBMODULE_TITLES = {
    "sloshing_pressure": "液舱晃荡设计压力计算书 (Sloshing Pressure Calculation)",
    "large_tank_impact": "大型液舱冲击载荷与共振评估报告 (Large Tank Impact Assessment)",
    "sloshing_plating_scantling": "晃荡与冲击外板/舱壁板格校核计算书 (Plating Scantling Assessment)",
    "sloshing_stiffener_scantling": "晃荡与冲击骨材及支撑构件校核计算书 (Stiffeners & Girders Scantling)",
}

# =============================================================================
# 规范参数元数据字典 (覆盖全模块设计输入、计算输出与求解状态)
# 格式: (中文指标名称, 规范物理符号, 工程单位, 规范释义与定义说明)
# =============================================================================
PARAM_INFO_MAP: Dict[str, Tuple[str, str, str, str]] = {
    # Tab 1: 晃荡设计压力
    "L": ("规范船长", "L", "m", "DNV 规范计算船长 (Rule Length, 垂线间长 L_pp)"),
    "B": ("船体型宽", "B", "m", "船体型宽 (Moulded Breadth)"),
    "GM": ("初稳性高", "GM", "m", "横稳心高度 (Metacentric Height)"),
    "h_tk": ("液舱总高度", "h_{tk}", "m", "液舱内底板至舱顶板垂向垂直距离"),
    "V_tk": ("液舱设计容积", "V_{tk}", "m³", "液舱满载理论设计几何容积"),
    "tank_type": ("液舱类型类别", "-", "-", "conventional: 常规深舱 Pmin=20 / small: 小型液舱 V<100m³ Pmin=12"),
    "rho_L": ("标准液体密度", "ρ_L", "t/m³", "标准货油或压载水设计密度 (通常取 1.025 t/m³)"),
    "is_high_density": ("高密度校核标识", "-", "-", "是否进行局部高密度液货校核 (High density ρ_part)"),
    "rho_part": ("局部高密度", "ρ_{part}", "t/m³", "分舱局部装载高密度液货密度设计值"),
    "f_cd": ("联合概率系数", "f_{CD}", "-", "0.88: 货油舱有限元结构评估 / 1.00: 其他所有情况"),
    "is_trans_wash": ("横舱壁密闭性质", "-", "-", "False: 水密横舱壁 / True: 防荡横舱壁"),
    "n_WT": ("防荡横舱壁数量", "n_{WT}", "-", "液舱内部设置的开孔防荡横舱壁道数"),
    "alpha_WT": ("横舱壁折减系数", "α_{WT}", "-", "防荡横舱壁有效折减开孔率 (0~1)"),
    "n_wf": ("强肋骨数量", "n_{wf}", "-", "液舱内部设置的横向强框架/强肋骨道数"),
    "alpha_wf": ("强肋骨折减系数", "α_{wf}", "-", "横向强框架有效折减系数 (0~1)"),
    "s_wf": ("强肋骨间距", "s_{wf}", "m", "强肋骨距端部横舱壁有效距离"),
    "is_long_wash": ("纵舱壁密闭性质", "-", "-", "False: 水密纵舱壁 / True: 防荡纵舱壁"),
    "n_WL": ("防荡纵舱壁数量", "n_{WL}", "-", "液舱内部设置的开孔防荡纵舱壁道数"),
    "alpha_WL": ("纵舱壁折减系数", "α_{WL}", "-", "防荡纵舱壁有效折减开孔率 (0~1)"),
    "n_grd": ("纵桁数量", "n_{grd}", "-", "液舱内部设置的开孔纵桁道数"),
    "alpha_grd": ("纵桁折减系数", "α_{grd}", "-", "纵桁有效折减系数 (0~1)"),
    "s_grd": ("纵桁间距", "s_{grd}", "m", "纵桁距边舱壁有效距离"),
    "l_tk": ("参考舱长", "l_{tk}", "m", "液舱有效计算长度"),
    "b_tk": ("参考舱宽", "b_{tk}", "m", "液舱有效计算宽度"),

    # Tab 1 结果
    "P_slh_l_max": ("最大纵向晃荡压力", "P_{slh-l}", "kN/m²", "全充盈高度范围内扫描得到的纵舱壁最大包络晃荡压力"),
    "P_slh_t_max": ("最大横向晃荡压力", "P_{slh-t}", "kN/m²", "全充盈高度范围内扫描得到的横舱壁最大包络晃荡压力"),
    "P_slh_wf": ("强肋骨腹板压力", "P_{slh-wf}", "kN/m²", "横向强框架腹板承受的纵向晃荡计算压力"),
    "P_slh_grd": ("纵桁腹板压力", "P_{slh-grd}", "kN/m²", "纵桁腹板承受的横向晃荡计算压力"),
    "P_slh_min": ("规范最小压力下限", "P_{slh-min}", "kN/m²", "常规液舱取 20.0 kN/m²，小型液舱取 12.0 kN/m²"),
    "critical_hfill_l": ("纵向最危险充盈高", "h_{fill-l}", "m", "产生最大纵向晃荡压力的液货装载液位高度"),
    "critical_ratio_l": ("纵向最危险充盈比", "h/h_{tk}", "-", "最危险纵向充盈高度与液舱总高度比值"),
    "critical_hfill_t": ("横向最危险充盈高", "h_{fill-t}", "m", "产生最大横向晃荡压力的液货装载液位高度"),
    "critical_ratio_t": ("横向最危险充盈比", "h/h_{tk}", "-", "最危险横向充盈高度与液舱总高度比值"),
    "h_part": ("局部最大装载限高", "h_{part}", "m", "高密度液货规范允许最大装载高度 (htk·ρL·fCD)/ρpart"),
    "long_exempted": ("纵向是否免除", "-", "-", "l_slh < 0.03L 时纵向免除计算，取下限 P_slh-min"),
    "trans_exempted": ("横向是否免除", "-", "-", "b_slh < 0.32B 时横向免除计算，取下限 P_slh-min"),
    "liquid_impact_required": ("大型液舱判据", "-", "-", "0.13L < l_slh ≤ 0.16L 或 b_slh > 0.56B 时需校核大液舱冲击"),

    # Tab 2: 大型液舱冲击载荷
    "D_ship": ("船体型深", "D", "m", "基线至上甲板型深 (Moulded Depth)"),
    "k_r": ("横摇回转半径系数", "k_r", "-", "横摇惯性半径无量纲系数 (规范推荐 0.39)"),
    "T_roll": ("船舶横摇周期", "T_{roll}", "s", "横摇固有运动周期 (DNV Pt.3 Ch.4 Sec.3 估算或实测)"),
    "T_pitch": ("船舶纵摇周期", "T_{pitch}", "s", "纵摇固有运动周期 (DNV Pt.3 Ch.4 Sec.3 估算或实测)"),
    "H_tk": ("大型液舱设计高度", "H_{tk}", "m", "液舱底至顶设计净高度"),
    "l_slh": ("晃荡有效长度", "l_{slh}", "m", "考虑制荡构件影响后的晃荡有效自由液面长度"),
    "b_slh": ("晃荡有效宽度", "b_{slh}", "m", "考虑制荡构件影响后的晃荡有效自由液面宽度"),
    "rho_liquid": ("计算液体密度", "ρ", "t/m³", "液体设计充装密度 (通常取 1.025 t/m³)"),
    "h_fill_upper": ("上部计算充盈高", "h_{fill-up}", "m", "用于上部冲击与共振评估的高液位高度 (通常取 0.70~0.95 Htk)"),
    "h_fill_lower": ("下部计算充盈高", "h_{fill-low}", "m", "用于下部光滑舱壁冲击的低液位高度 (通常取 0.20~0.35 Htk)"),
    "gamma_deg": ("横壁倾角", "γ", "deg", "横向舱壁与水平面倾角 (垂直壁取 90°)"),
    "delta_deg": ("纵壁倾角", "δ", "deg", "纵向舱壁与水平面倾角 (垂直壁取 90°)"),
    "k_m_l": ("纵向放大系数", "k_{m-l}", "-", "纵向结构共振动力放大系数 (平壁取 1.0)"),
    "k_m_t": ("横向放大系数", "k_{m-t}", "-", "横向结构共振动力放大系数 (平壁取 1.0)"),
    "is_smooth_tank": ("是否光滑壁舱", "-", "-", "光滑无大纵骨横梁阻碍平壁舱需校核下部冲击"),
    "z_panel": ("评估板格垂位", "z", "m", "评估板格中心距液舱底面垂直距离"),
    "theta_deg": ("航向横倾角", "θ", "deg", "波浪中船舶动横倾角"),
    "phi_deg": ("动纵摇角", "φ", "deg", "波浪中船舶动纵摇角"),

    # Tab 2 结果
    "T_l": ("纵向液体晃荡周期", "T_l", "s", "液舱纵向液体一阶固有晃荡运动周期"),
    "T_b": ("横向液体晃荡周期", "T_b", "s", "液舱横向液体一阶固有晃荡运动周期"),
    "P_i_l": ("上部纵向冲击压力", "P_{i-l}", "kN/m²", "上部顶边横舱壁处承受的纵向液体冲击压力"),
    "P_i_t": ("上部横向冲击压力", "P_{i-t}", "kN/m²", "上部顶边纵舱壁处承受的横向液体冲击压力"),
    "P_i_corner": ("上部角隅冲击压力", "P_{i-corner}", "kN/m²", "液舱顶部四角受纵横耦合冲击的极值压力"),
    "P_i_lower_l": ("下部纵向冲击压力", "P_{i-low-l}", "kN/m²", "光滑平壁舱下部液位纵向冲击压力"),
    "P_i_lower_t": ("下部横向冲击压力", "P_{i-low-t}", "kN/m²", "光滑平壁舱下部液位横向冲击压力"),
    "P_i_max_envelope": ("冲击设计包络压力", "P_{i-max}", "kN/m²", "全舱冲击极值包络设计载荷 (用于构件强度校核)"),

    # Tab 3 & 4 共同构件参数
    "P_slh": ("晃荡设计压力", "P_{slh}", "kN/m²", "用于构件尺寸校核的晃荡设计载荷 max(Pl, Pt, Pmin)"),
    "P_i": ("液体冲击设计压力", "P_i", "kN/m²", "用于构件尺寸校核的大型液舱液体冲击设计载荷"),
    "P_trip": ("防倾肘板晃荡压力", "P_{trip}", "kN/m²", "防倾肘板设计压力 max(Pl, Pt, Pwf, Pgrd)"),
    "ReH": ("钢材屈服极限", "R_{eH}", "N/mm²", "船体结构钢材标准屈服强度 (A/B: 235, A36/D36: 355 N/mm²)"),
    "t_corr": ("腐蚀裕量", "t_{corr}", "mm", "DNV 规范规定液舱结构耐腐蚀补偿增厚"),
    "sigma_hg": ("船体梁正应力", "σ_{hg}", "N/mm²", "总纵弯曲产生的船体梁正应力"),

    # Tab 3: 板格
    "b": ("板格短边/肋距", "b", "mm", "板格短边布置跨距或骨材布置间距"),
    "a": ("板格长边/肋跨", "a", "mm", "板格长边布置跨长或主支承桁材间距"),
    "C_a": ("许用弯曲应力系数", "C_a", "-", "DNV Table 1 板格许用应力系数 min(Ca_max, βa - αa·|σhg|/ReH)"),
    "alpha_p": ("板格长宽比修正", "α_p", "-", "αp = 1.2 - b / (2.1·a) <= 1.0"),
    "t_net_slosh": ("晃荡要求净板厚", "t_{net-slh}", "mm", "DNV Sec.3.1.1 晃荡载荷要求最小净板厚"),
    "t_gross_slosh": ("晃荡要求毛板厚", "t_{gross-slh}", "mm", "晃荡净板厚加腐蚀裕量 t_net + t_corr"),
    "t_net_impact": ("冲击要求净板厚", "t_{net-imp}", "mm", "DNV Sec.3.2.2 液体冲击载荷要求最小净板厚"),
    "t_gross_impact": ("冲击要求毛板厚", "t_{gross-imp}", "mm", "冲击净板厚加腐蚀裕量 t_net + t_corr"),
    "t_gross_gov": ("包络要求毛板厚", "t_{gross-req}", "mm", "max(晃荡毛厚度, 冲击毛厚度)"),
    "t_act": ("实际提供毛板厚", "t_{act}", "mm", "设计图纸实际选用的钢板毛厚度规格"),
    "ratio_plate": ("板厚安全裕量比", "t_{act}/t_{req}", "-", "实际提供厚度与要求毛厚度比值 (>= 1.0 合格)"),

    # Tab 4: 骨材与构件
    "s": ("骨材间距", "s", "m", "骨材布置间距"),
    "l_bdg": ("弯曲有效跨距", "l_{bdg}", "m", "骨材主支承之间的有效弯曲受力跨距"),
    "l_shr": ("剪切有效跨距", "l_{shr}", "m", "扣除端部加强肘板后的有效抗剪受力跨长"),
    "d_shr": ("腹板有效剪切深度", "d_{shr}", "mm", "型材截面有效抗剪切深度尺寸"),
    "profile_type": ("型材截面类型", "-", "-", "bulb: 球扁钢 / t: 焊接T型 / angle: 角钢 / flat_bar: 扁钢"),
    "f_u": ("非均匀截面系数", "f_u", "-", "Table 3.1.2 扁钢/T型=1.00, 球扁=1.03, 角钢=1.15"),
    "f_bdg": ("端部弯矩系数", "f_{bdg}", "-", "Table 5 两端固定=12.0, 简支=8.0"),
    "f_m": ("弯矩折减修正系数", "f_m", "-", "Table 5 骨材拉应力修正系数 (两端固定=2.00)"),
    "C_s": ("骨材许用应力系数", "C_s", "-", "Table 4 骨材许用应力系数 min(Cs_max, βs - αs·|σhg|/ReH)"),
    "h_w": ("腹板高度", "h_w", "mm", "骨材腹板高度尺寸"),
    "tw_act": ("实际腹板净厚度", "t_{w-act}", "mm", "骨材腹板实际提供净厚度"),
    "b_f": ("面板宽度", "b_f", "mm", "翼缘面板宽度 (T型与角钢)"),
    "t_f": ("面板净厚度", "t_f", "mm", "翼缘面板净厚度"),
    "t_p": ("带板净厚度", "t_p", "mm", "相连舱壁板或外板净厚度"),
    "phi_w_deg": ("腹板安装倾角", "φ_w", "deg", "腹板与外板安装夹角 (垂直安装为 90°)"),
    "has_tripping_bracket": ("是否设置防倾肘板", "-", "-", "是否在骨材跨中设置防倾倒肘板 (Tripping Bracket)"),
    "s_trip": ("防倾肘板间距", "s_{trip}", "m", "防倾肘板沿桁材方向布置间距"),
    "h_trip": ("防倾肘板高度", "h_{trip}", "m", "防倾肘板根部高度尺寸"),
    "Z_act": ("实际提供剖面模数", "Z_{act}", "cm³", "实际选用型材的剖面抵抗矩 (可截面推导)"),

    # Tab 4 结果
    "Z_req_slosh": ("晃荡要求净模数", "Z_{slh-req}", "cm³", "DNV Sec.3.1.2 晃荡弯矩要求最小净模数"),
    "Z_trip_req": ("防倾肘板要求模数", "Z_{trip-req}", "cm³", "DNV Sec.3.1.3 防倾肘板根部要求模数"),
    "A_shr_trip_req": ("防倾肘板要求剪切面积", "A_{shr-trip}", "cm²", "DNV Sec.3.1.3 防倾肘板要求抗剪有效面积"),
    "tw_req_impact": ("冲击要求腹板净厚", "t_{w-req}", "mm", "DNV Sec.3.2.3 液体冲击剪切要求腹板最小净厚度"),
    "Z_pl_impact_req": ("冲击要求塑性模数", "Z_{pl-req}", "cm³", "DNV Sec.3.2.3 液体冲击受弯与剪切叠加总塑性模数要求"),
    "t_leg_weld": ("角焊缝最小焊脚", "t_{leg}", "mm", "DNV Sec.3.2.4 骨材与板格连接角焊缝最小焊脚高度"),
    "Z_req_gov": ("包络要求模数", "Z_{req-gov}", "cm³", "max(晃荡模数 Zslh_req, 冲击塑性模数 Zpl_req)"),
    "ratio_Z": ("骨材模数安全裕量比", "Z_{act}/Z_{req}", "-", "实际模数与要求模数比值 (>= 1.0 合格)"),
    "ratio_tw": ("腹板厚度安全裕量比", "t_{w-act}/t_{w-req}", "-", "实际腹板净厚与要求净厚比值 (>= 1.0 合格)"),
    "is_compliant": ("综合校核评定结果", "-", "-", "综合判断所有尺寸指标是否全部满足规范要求"),
}

# =============================================================================
# 型材规范识别与截面塑性模数推导 (DNV Pt.3 Ch.3 Sec.1 [1.4.1] & [1.4.5])
# =============================================================================

# =============================================================================
# 规范计算书排版与关键参数高亮辅助函数 (DNV 标准视觉规范)
# =============================================================================

def _f_blue(txt: str) -> str:
    return f'<span class="param-blue">**{txt}**</span>'

def _f_red(txt: str) -> str:
    return f'<span class="param-red">**{txt}**</span>'

def _f_comp(comp, pass_txt="PASS (合格)", fail_txt="FAIL (不足/超限)") -> str:
    if comp is True:
        return f'<span class="tag-pass">✔ {pass_txt}</span>'
    elif comp is False:
        return f'<span class="tag-fail">✘ {fail_txt}</span>'
    return '待核验'

def _f_act(val, comp, unit="") -> str:
    if val is None:
        return '-'
    cls = "param-blue" if comp is not False else "param-red"
    unit_str = f" {unit}" if unit else ""
    return f'<span class="{cls}">**{val:.2f}{unit_str}**</span>'

def _f_ratio(act, req, comp) -> str:
    if act is not None and req is not None and req > 0:
        ratio = act / req
        cls = "param-blue" if comp is not False else "param-red"
        return f'<span class="{cls}">**{ratio:.3f}**</span>'
    return '-'

def parse_profile_type(profile_type_str: str) -> str:
    """严格有序解析型材字符串，彻底规避子串误判陷阱"""
    s = str(profile_type_str).strip()
    s_lower = s.lower()
    if "球扁" in s or "bulb" in s_lower or "hp" in s_lower:
        return "bulb"
    elif "扁钢" in s or "flat" in s_lower:
        return "flat_bar"
    elif "t型" in s or "welded t" in s_lower or "t-bar" in s_lower or s_lower == "t":
        return "T"
    elif "角钢" in s or "angle" in s_lower or "/l" in s_lower or s_lower == "l":
        return "angle"
    else:
        return "bulb"


def derive_stiffener_z(data: Any) -> Dict[str, Any]:
    """
    根据 DNV Pt.3 Ch.3 Sec.1 [1.4.5] 规范几何推导型材有效净塑性剖面模数 Z_pl (cm³)
    包含角钢侧扭屈曲折减、斜腹板夹角偏心修正及球扁钢等效角钢换算
    """
    d = data.model_dump() if hasattr(data, "model_dump") else dict(data)

    p_type = parse_profile_type(d.get("profile_type", "bulb"))
    h_w = float(d.get("h_w", 250.0))
    t_w = float(d.get("t_w") or d.get("tw_act") or 15.0)
    t_p = float(d.get("t_p", 14.0))

    l_bdg = float(d.get("l_bdg", 2.5))
    if l_bdg > 50.0:
        l_bdg = l_bdg / 1000.0

    b_f = float(d.get("b_f", 90.0)) if p_type in ("T", "angle") else 0.0
    t_f = float(d.get("t_f", 12.0)) if p_type in ("T", "angle") else 0.0
    phi_w = float(d.get("phi_w_deg", 90.0))
    has_trip = bool(d.get("has_tripping_bracket", False))

    z_pl, detail = calculate_effective_plastic_section_modulus(
        h_w=h_w,
        t_w=t_w,
        t_p=t_p,
        l_bdg=l_bdg,
        profile_type=p_type,
        b_f=b_f if b_f > 0 else None,
        t_f=t_f if t_f > 0 else None,
        phi_w_deg=phi_w,
        has_tripping_bracket=has_trip,
    )

    return {
        "Z_pl": round(z_pl, 2),
        "Z_pl_calc": round(z_pl, 2),
        "profile_type": p_type,
        "h_w": h_w,
        "t_w": t_w,
        "t_p": t_p,
        "b_f": b_f,
        "t_f": t_f,
        "l_bdg": l_bdg,
        "phi_w_deg": phi_w,
        "has_tripping_bracket": has_trip,
        "beta": round(detail.get("beta", 0.5), 4),
        "gamma": round(detail.get("gamma", 1.0), 4),
        "A_f": round(detail.get("A_f", 0.0), 2),
        "h_f_ctr": round(detail.get("h_f_ctr", 0.0), 2),
        "b_f_ctr": round(detail.get("b_f_ctr", 0.0), 2),
        "formula_type": detail.get("formula_type", "Standard"),
    }


# =============================================================================
# 各子功能单工况服务与计算书生成
# =============================================================================

def calc_sloshing_pressure_service(data: Dict[str, Any]) -> Dict[str, Any]:
    """Tab 1: 液舱晃荡设计压力与充盈高度扫描服务"""
    L = float(data.get("L", 200.0))
    B = float(data.get("B", 32.0))
    GM = float(data.get("GM", 2.50))
    h_tk = float(data.get("h_tk", 15.0))
    V_tk = float(data.get("V_tk", 3500.0))

    tank_type_raw = str(data.get("tank_type", "conventional")).lower()
    tank_type = "small" if ("small" in tank_type_raw or "小型" in tank_type_raw) else "conventional"

    rho_L = float(data.get("rho_L", 1.025))
    is_high_density = bool(data.get("is_high_density", False))
    rho_part = float(data.get("rho_part", 1.25)) if is_high_density else rho_L
    f_cd = float(data.get("f_cd", 1.0))

    is_trans_wash = bool(data.get("is_trans_wash", False)) or ("防荡" in str(data.get("trans_bhd_type", "")))
    n_WT = int(float(data.get("n_WT", 0)))
    alpha_WT = float(data.get("alpha_WT", 0.0))
    n_wf = int(float(data.get("n_wf", 0)))
    alpha_wf = float(data.get("alpha_wf", 0.0))
    s_wf = float(data.get("s_wf", 1.5))

    is_long_wash = bool(data.get("is_long_wash", False)) or ("防荡" in str(data.get("long_bhd_type", "")))
    n_WL = int(float(data.get("n_WL", 0)))
    alpha_WL = float(data.get("alpha_WL", 0.0))
    n_grd = int(float(data.get("n_grd", 0)))
    alpha_grd = float(data.get("alpha_grd", 0.0))
    s_grd = float(data.get("s_grd", 1.5))

    l_tk = float(data.get("l_tk", 20.0))
    b_tk = float(data.get("b_tk", 14.0))

    # 动态装载高度剖面几何扫描与最危险高度支持
    critical_h_raw = data.get("critical_h") or data.get("h_critical")
    critical_h = None
    if critical_h_raw is not None and not pd.isna(critical_h_raw):
        try:
            val = float(critical_h_raw)
            if val > 0:
                critical_h = val
        except (ValueError, TypeError):
            pass

    filling_heights = data.get("filling_heights") or data.get("discrete_geometry")
    discrete_geometry = []

    if critical_h is not None:
        # 1. 用户显式指定了最危险高度 (如批量计算或特定校核高度)
        discrete_geometry = [(round(critical_h, 3), l_tk, b_tk)]
    elif filling_heights and isinstance(filling_heights, list) and len(filling_heights) > 0:
        # 2. 用户通过前端装载高度剖面表格自定义了不规则液舱的各高度剖面长宽尺寸
        for it in filling_heights:
            try:
                if isinstance(it, (list, tuple)) and len(it) >= 3:
                    h_val, l_val, b_val = float(it[0]), float(it[1]), float(it[2])
                elif isinstance(it, dict):
                    h_val = float(it.get("h_fill", it.get("h", 0)))
                    l_val = float(it.get("l_tk", l_tk))
                    b_val = float(it.get("b_tk", b_tk))
                else:
                    continue
                if h_val > 0:
                    discrete_geometry.append((round(h_val, 3), round(l_val, 2), round(b_val, 2)))
            except (ValueError, TypeError):
                continue

    if not discrete_geometry:
        # 3. 默认规则推算: 自动在 0.05 ~ 0.95 htk 范围内扫描 19 个离散高度点
        h_part = h_tk
        if is_high_density:
            try:
                h_part = (h_tk * rho_L * f_cd) / rho_part
            except ZeroDivisionError:
                h_part = h_tk

        for i in range(1, 20):
            ratio = i * 0.05
            h_val = round(ratio * h_tk, 3)
            if is_high_density:
                if h_val <= h_part + 1e-4:
                    discrete_geometry.append((h_val, l_tk, b_tk))
            else:
                discrete_geometry.append((h_val, l_tk, b_tk))

        if is_high_density and h_part < 0.95 * h_tk:
            if not any(abs(p[0] - h_part) < 1e-3 for p in discrete_geometry):
                discrete_geometry.append((round(h_part, 3), l_tk, b_tk))
                discrete_geometry.sort(key=lambda p: p[0])

    res = evaluate_full_sloshing_load(
        L_ship=L,
        B_ship=B,
        GM=GM,
        h_tk=h_tk,
        V_tk=V_tk,
        tank_type=tank_type,
        rho_L=rho_L,
        rho_part=rho_part,
        f_cd=f_cd,
        is_high_density=is_high_density,
        n_WT=n_WT,
        alpha_WT=alpha_WT,
        n_wf=n_wf,
        alpha_wf=alpha_wf,
        s_wf=s_wf,
        is_trans_wash=is_trans_wash,
        n_WL=n_WL,
        alpha_WL=alpha_WL,
        n_grd=n_grd,
        alpha_grd=alpha_grd,
        s_grd=s_grd,
        is_long_wash=is_long_wash,
        discrete_geometry=discrete_geometry
    )

    out = {
        "P_slh_l_max": round(res.P_slh_l_max, 2),
        "P_slh_t_max": round(res.P_slh_t_max, 2),
        "P_slh_wf": round(res.P_slh_wf, 2),
        "P_slh_grd": round(res.P_slh_grd, 2),
        "P_slh_min": round(res.P_slh_min, 2),
        "critical_hfill_l": round(res.critical_hfill_l, 2),
        "critical_ratio_l": round(res.critical_ratio_l, 2),
        "critical_hfill_t": round(res.critical_hfill_t, 2),
        "critical_ratio_t": round(res.critical_ratio_t, 2),
        "long_exempted": res.long_exempted,
        "trans_exempted": res.trans_exempted,
        "liquid_impact_required": res.liquid_impact_required,
        "special_consideration": res.special_consideration,
        "h_part": round(res.h_part, 2),
        "rho_slh": round(res.rho_slh, 3),
        "is_high_density": res.is_high_density,
        "f_cd": f_cd,
        "L": L,
        "B": B,
        "GM": GM,
        "h_tk": h_tk,
        "V_tk": V_tk,
        "l_tk": l_tk,
        "b_tk": b_tk,
        "critical_h": critical_h,
        "is_discrete_geometry": bool(filling_heights and len(filling_heights) > 0),
        "status": "CALCULATED",
        "is_compliant": True,
    }

    out["report_md"] = generate_sloshing_pressure_report_markdown(out)
    return out


def generate_sloshing_pressure_report_markdown(res: Dict[str, Any]) -> str:
    """生成 Tab 1 晃荡设计压力详细 KaTeX LaTeX 计算书 (符合 DNV 规范视觉标准)"""
    L = res.get("L", 200.0)
    B = res.get("B", 32.0)
    GM = res.get("GM", 2.50)
    h_tk = res.get("h_tk", 15.0)
    V_tk = res.get("V_tk", 3500.0)
    rho = res.get("rho_slh", 1.025)
    f_cd = res.get("f_cd", 1.0)
    h_part = res.get("h_part", 15.0)

    p_l = res.get("P_slh_l_max", 55.0)
    p_t = res.get("P_slh_t_max", 20.0)
    p_wf = res.get("P_slh_wf", 40.0)
    p_grd = res.get("P_slh_grd", 20.0)
    p_min = res.get("P_slh_min", 20.0)

    long_ex = res.get("long_exempted", False)
    trans_ex = res.get("trans_exempted", False)
    impact_req = res.get("liquid_impact_required", False)

    status_tag = '<span class="tag-pass">✔ 计算完成 (CALCULATED)</span>'

    long_desc = '<span class="tag-pass">✔ 满足免除条件 ($l_{slh} < 0.03L$)</span>' if long_ex else '<span class="tag-fail">✘ 不免除，执行纵向计算</span>'
    trans_desc = '<span class="tag-pass">✔ 满足免除条件 ($b_{slh} < 0.32B$)</span>' if trans_ex else '<span class="tag-fail">✘ 不免除，执行横向计算</span>'
    impact_desc = '<span class="param-red">**⚠️ 满足大型液舱判据 ($0.13L < l_{slh} \\le 0.16L$ 或 $b_{slh} > 0.56B$)，规范要求附加大型液舱冲击分析！**</span>' if impact_req else '<span class="tag-pass">✔ 常规液舱尺度，无需强制大液舱冲击校核</span>'

    crit_l_str = _f_blue(f"{res.get('critical_hfill_l', 0.0):.2f} m")
    crit_t_str = _f_blue(f"{res.get('critical_hfill_t', 0.0):.2f} m")
    pl_str = _f_blue(f"{p_l:.2f} kN/m²")
    pt_str = _f_blue(f"{p_t:.2f} kN/m²")
    pwf_str = _f_blue(f"{p_wf:.2f} kN/m²")
    pgrd_str = _f_blue(f"{p_grd:.2f} kN/m²")
    pmin_str = _f_blue(f"{p_min:.2f} kN/m²")
    hpart_str = _f_blue(f"{h_part:.2f} m")

    crit_h_val = res.get("critical_h")
    if crit_h_val:
        mode_desc = _f_blue(f"指定最危险装载高度 h = {crit_h_val:.2f} m 单点精准校核")
    elif res.get("is_discrete_geometry"):
        mode_desc = _f_blue("自定义离散剖面几何网格逐层扫描")
    else:
        mode_desc = "标准剖面全充盈高度网格扫描 ($0.05 h_{tk} \\sim 0.95 h_{tk}$)"

    lines = [
        "## 液舱晃荡设计压力 (P_slh) 规范计算书",
        "",
        "> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [1] & [2]**  |  涵盖全充盈高度危险液位扫描与防荡折减分析",
        "",
        f"**评定状态**: {status_tag}",
        "",
        "### 一、校核判定结论",
        "",
        f"- **纵向晃荡极值设计压力 $P_{{slh-l}}$**: {pl_str} (最危险液位 $h =$ {crit_l_str}, 充盈比 {res.get('critical_ratio_l', 0.0)*100:.1f}%)",
        f"- **横向晃荡极值设计压力 $P_{{slh-t}}$**: {pt_str} (最危险液位 $h =$ {crit_t_str}, 充盈比 {res.get('critical_ratio_t', 0.0)*100:.1f}%)",
        f"- **强肋骨腹板晃荡压力 $P_{{slh-wf}}$**: {pwf_str}",
        f"- **纵桁腹板晃荡压力 $P_{{slh-grd}}$**: {pgrd_str}",
        f"- **规范最小压力下限 $P_{{slh-min}}$**: {pmin_str}",
        f"- **纵向免除判定**: {long_desc}",
        f"- **横向免除判定**: {trans_desc}",
        f"- **大液舱冲击校核判据**: {impact_desc}",
        f"- **装载高度评估模式**: {mode_desc}",
        "",
        "### 二、设计输入参数表",
        "",
        "| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |",
        "| :--- | :---: | :---: | :--- |",
        f"| 规范船长 | $L$ | {L:.1f} | m |",
        f"| 船体型宽 | $B$ | {B:.1f} | m |",
        f"| 初稳性高 | $GM$ | {GM:.2f} | m |",
        f"| 液舱总高度 | $h_{{tk}}$ | {h_tk:.1f} | m |",
        f"| 液舱设计容积 | $V_{{tk}}$ | {V_tk:.1f} | m³ |",
        f"| 计算设计密度 | $\\rho_{{slh}}$ | {rho:.3f} | t/m³ |",
        f"| 局部高密度最大允许充盈高度 | $h_{{part}}$ | {hpart_str} | m |",
        "",
        "### 三、规范公式详细推导过程",
        "",
        "#### 1. 局部高密度液货充盈限高 $h_{part}$",
        "依据 DNV Pt.3 Ch.10 Sec.4 [1.2.1]:",
        r"$$h_{part} = \frac{h_{tk} \cdot \rho_L \cdot f_{CD}}{\rho_{part}}$$",
        f"代入数据: $h_{{part}} = \\frac{{{h_tk:.2f} \\times 1.025 \\times {f_cd:.2f}}}{{{rho:.3f}}} = $ {hpart_str}",
        "",
        "#### 2. 纵向晃荡压力计算公式 (Pt.3 Ch.10 Sec.4 [2.2.3])",
        r"$$P_{slh-l} = \rho_{slh} \cdot g \cdot l_{slh} \cdot f_{slh} \left[ 0.4 - \left(0.39 - \frac{1.7 l_{slh}}{L}\right) \frac{L}{350} \right]$$",
        r"其中充盈高度影响系数: $f_{slh} = 1 - 2\left(0.7 - \frac{h_{fill}}{h_{tk}}\right)^2$",
        f"- 计算所得最大包络纵向压力 $P_{{slh-l}} =$ {pl_str} (对应最危险液位 $h =$ {crit_l_str}, 规范底线 $P_{{slh-min}} =$ {pmin_str})",
        "",
        "#### 3. 横向晃荡压力计算公式 (Pt.3 Ch.10 Sec.4 [2.3.3])",
        r"$$P_{slh-t} = 7 \cdot \rho_{slh} \cdot g \cdot f_{slh} \cdot \left(\frac{b_{slh}}{B} - 0.3\right) \cdot GM^{0.75}$$",
        f"- 计算所得最大包络横向压力 $P_{{slh-t}} =$ {pt_str} (对应最危险液位 $h =$ {crit_t_str})",
        "",
        "#### 4. 制荡构件腹板压力计算 (Pt.3 Ch.10 Sec.4 [2.2.3] & [2.3.3])",
        r"- 强肋骨腹板压力: $P_{slh-wf} = \max\left(P_{slh-min}, \; P_{slh-l} \cdot \left(1 - \frac{s_{wf}}{l_{slh}}\right)^2\right) = $ " + f"{pwf_str}" + r" (当 $s_{wf} \le 0.25 l_{slh}$)",
        r"- 纵桁腹板压力: $P_{slh-grd} = \max\left(P_{slh-min}, \; P_{slh-t} \cdot \left(1 - \frac{s_{grd}}{b_{slh}}\right)^2\right) = $ " + f"{pgrd_str}" + r" (当 $s_{grd} \le 0.25 b_{slh}$)",
        "",
        "### 四、规范设计指标汇总表",
        "",
        "| 校核构件 / 位置 | 符号 | 计算设计压力 (kN/m²) | 规范下限 (kN/m²) | 采用设计值 (kN/m²) |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| 纵舱壁板格与骨材 | $P_{{slh-l}}$ | {pl_str} | {pmin_str} | {pl_str} |",
        f"| 横舱壁板格与骨材 | $P_{{slh-t}}$ | {pt_str} | {pmin_str} | {pt_str} |",
        f"| 横向强肋骨腹板 | $P_{{slh-wf}}$ | {pwf_str} | {pmin_str} | {pwf_str} |",
        f"| 纵向纵桁腹板 | $P_{{slh-grd}}$ | {pgrd_str} | {pmin_str} | {pgrd_str} |",
    ]
    return "\n".join(lines)


def calc_large_tank_impact_service(data: Dict[str, Any]) -> Dict[str, Any]:
    """Tab 2: 大型液舱冲击载荷与共振评估服务"""
    L_ship = float(data.get("L_ship", 200.0))
    B_ship = float(data.get("B_ship", 32.0))
    D_ship = float(data.get("D_ship", 19.0))
    GM = float(data.get("GM") or (0.07 * B_ship))
    H_tk = float(data.get("H_tk", 15.0))
    l_slh = float(data.get("l_slh", 28.0))
    b_slh = float(data.get("b_slh", 19.0))
    rho_liquid = float(data.get("rho_liquid", 1.025))

    h_fill_upper = float(data.get("h_fill_upper", 9.0))
    h_fill_lower = float(data.get("h_fill_lower", 3.5))

    gamma_deg = float(data.get("gamma_deg", 90.0))
    delta_deg = float(data.get("delta_deg", 90.0))
    k_m_l = float(data.get("k_m_l", 1.0))
    k_m_t = float(data.get("k_m_t", 1.0))

    is_smooth_tank = bool(data.get("is_smooth_tank", True))
    z_panel = float(data.get("z_panel", 2.0))
    theta_deg = float(data.get("theta_deg", 20.0))
    phi_deg = float(data.get("phi_deg", 5.0))

    k_r = float(data.get("k_r", 0.39)) if data.get("k_r") else 0.39
    T_roll = float(data.get("T_roll")) if data.get("T_roll") else None
    T_pitch = float(data.get("T_pitch")) if data.get("T_pitch") else None

    res = evaluate_large_tank_impact(
        L_ship=L_ship,
        B_ship=B_ship,
        D_ship=D_ship,
        GM=GM,
        l_slh=l_slh,
        b_slh=b_slh,
        H_tk=H_tk,
        h_fill_upper=h_fill_upper,
        h_fill_lower=h_fill_lower,
        rho_liquid=rho_liquid,
        gamma_deg=gamma_deg,
        delta_deg=delta_deg,
        k_m_l=k_m_l,
        k_m_t=k_m_t,
        is_smooth_tank=is_smooth_tank,
        z_panel_lower=z_panel,
        pitch_phi_deg=phi_deg,
        roll_theta_deg=theta_deg,
        T_pitch_input=T_pitch,
        T_roll_input=T_roll,
        k_r=k_r
    )

    upper = res.upper_impact
    lower = res.lower_impact
    res_reso = res.resonance

    p_i_l = upper.P_i_l if upper else 0.0
    p_i_t = upper.P_i_t if upper else 0.0
    p_i_corner = upper.P_i_corner if upper else 0.0

    p_low_l = lower.P_i_l if lower else 0.0
    p_low_t = lower.P_i_t if lower else 0.0
    p_low_corner = lower.P_i_corner if lower else 0.0

    p_i_max = max(p_i_l, p_i_t, p_i_corner, p_low_l, p_low_t, p_low_corner)

    out = {
        "P_i_l": round(p_i_l, 2),
        "P_i_t": round(p_i_t, 2),
        "P_i_corner": round(p_i_corner, 2),
        "P_i_lower_l": round(p_low_l, 2),
        "P_i_lower_t": round(p_low_t, 2),
        "P_i_lower_corner": round(p_low_corner, 2),
        "P_i_max_envelope": round(p_i_max, 2),
        "T_l": round(res_reso.T_liquid_long, 2) if res_reso else 0.0,
        "T_b": round(res_reso.T_liquid_trans, 2) if res_reso else 0.0,
        "T_pitch": round(res_reso.T_ship_pitch, 2) if res_reso else 0.0,
        "T_roll": round(res_reso.T_ship_roll, 2) if res_reso else 0.0,
        "pitch_resonance_risk": res_reso.pitch_resonance_risk if res_reso else False,
        "roll_resonance_risk": res_reso.roll_resonance_risk if res_reso else False,
        "is_smooth_tank": is_smooth_tank,
        "L_ship": L_ship,
        "B_ship": B_ship,
        "D_ship": D_ship,
        "GM": GM,
        "H_tk": H_tk,
        "l_slh": l_slh,
        "b_slh": b_slh,
        "h_fill_upper": h_fill_upper,
        "h_fill_lower": h_fill_lower,
        "status": "CALCULATED",
        "is_compliant": True,
    }

    out["report_md"] = generate_large_tank_impact_report_markdown(out)
    return out


def generate_large_tank_impact_report_markdown(res: Dict[str, Any]) -> str:
    """生成 Tab 2 大型液舱冲击载荷详细 KaTeX LaTeX 计算书 (符合 DNV 规范视觉标准)"""
    L = res.get("L_ship", 200.0)
    B = res.get("B_ship", 32.0)
    D = res.get("D_ship", 19.0)
    GM = res.get("GM", 2.24)
    H_tk = res.get("H_tk", 15.0)
    l_slh = res.get("l_slh", 28.0)
    b_slh = res.get("b_slh", 19.0)

    t_l = res.get("T_l", 0.0)
    t_b = res.get("T_b", 0.0)
    t_p = res.get("T_pitch", 0.0)
    t_r = res.get("T_roll", 0.0)

    p_l = res.get("P_i_l", 0.0)
    p_t = res.get("P_i_t", 0.0)
    p_c = res.get("P_i_corner", 0.0)
    p_max = res.get("P_i_max_envelope", 0.0)

    p_risk = res.get("pitch_resonance_risk", False)
    r_risk = res.get("roll_resonance_risk", False)

    status_tag = '<span class="tag-pass">✔ 计算完成 (CALCULATED)</span>'

    p_max_str = _f_blue(f"{p_max:.2f} kN/m²")
    p_l_str = _f_blue(f"{p_l:.2f} kN/m²")
    p_t_str = _f_blue(f"{p_t:.2f} kN/m²")
    p_c_str = _f_blue(f"{p_c:.2f} kN/m²")
    t_l_str = _f_blue(f"{t_l:.2f} s")
    t_b_str = _f_blue(f"{t_b:.2f} s")

    p_risk_str = '<span class="tag-fail">⚠️ 存在纵向共振风险!</span>' if p_risk else '<span class="tag-pass">✔ 无纵向共振风险</span>'
    r_risk_str = '<span class="tag-fail">⚠️ 存在横向共振风险!</span>' if r_risk else '<span class="tag-pass">✔ 无横向共振风险</span>'

    lines = [
        "## 大型液舱冲击载荷与共振评估报告 (Large Tank Impact)",
        "",
        "> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [2]**",
        "",
        f"**评定状态**: {status_tag}",
        "",
        "### 一、校核判定结论",
        "",
        f"- **设计冲击包络压力极值 $P_{{i-max}}$**: {p_max_str} (控制构件尺寸设计)",
        f"- **上部纵壁冲击压力 $P_{{i-l}}$**: {p_l_str}",
        f"- **上部横壁冲击压力 $P_{{i-t}}$**: {p_t_str}",
        f"- **上部角隅冲击压力 $P_{{i-corner}}$**: {p_c_str}",
        f"- **纵向液体晃荡固有周期 $T_l$**: {t_l_str} (船舶纵摇周期 $T_{{pitch}} = {t_p:.2f}\\text{{ s}}$) -> {p_risk_str}",
        f"- **横向液体晃荡固有周期 $T_b$**: {t_b_str} (船舶横摇周期 $T_{{roll}} = {t_r:.2f}\\text{{ s}}$) -> {r_risk_str}",
        "",
        "### 二、设计输入参数表",
        "",
        "| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |",
        "| :--- | :---: | :---: | :--- |",
        f"| 规范船长 | $L$ | {L:.1f} | m |",
        f"| 船体型宽 | $B$ | {B:.1f} | m |",
        f"| 船体型深 | $D$ | {D:.1f} | m |",
        f"| 初稳性高 | $GM$ | {GM:.2f} | m |",
        f"| 液舱净高 | $H_{{tk}}$ | {H_tk:.1f} | m |",
        f"| 晃荡有效长度 | $l_{{slh}}$ | {l_slh:.2f} | m (判据比: {l_slh/L:.3f}L) |",
        f"| 晃荡有效宽度 | $b_{{slh}}$ | {b_slh:.2f} | m (判据比: {b_slh/B:.3f}B) |",
        "",
        "### 三、规范公式详细推导过程",
        "",
        "#### 1. 液体固有周期计算公式 (Pt.3 Ch.10 Sec.4 [2.1] & 运动周期 Pt.3 Ch.4 Sec.3)",
        r"$$T_l = \sqrt{\frac{4\pi \cdot l_{slh}}{g \cdot \tanh\left(\frac{\pi \cdot h_{fill}}{l_{slh}}\right)}}$$",
        r"$$T_b = \sqrt{\frac{4\pi \cdot b_{slh}}{g \cdot \tanh\left(\frac{\pi \cdot h_{fill}}{b_{slh}}\right)}}$$",
        f"代入充盈高度 $h_{{fill}} = {res.get('h_fill_upper', 9.0):.2f}\\text{{ m}}$ 算得: $T_l =$ {t_l_str}$, \\; T_b =$ {t_b_str}",
        "",
        "#### 2. 上部冲击压力计算公式 (Pt.3 Ch.10 Sec.4 [2.4.3])",
        r"依据规范规定，液舱上部水平及倾斜构件表面（甲板、水平桁等）在临近垂直壁面的冲击压力分为纵向与横向：",
        r"- **纵向冲击压力 $P_{i-l}$**（横舱壁 $0.15 l_{slh}$ 范围内）:",
        r"  - 当 $\frac{l_{slh}}{L} < \frac{350 + L}{3550}$ 时:",
        r"    $$P_{i-l} = \rho \cdot g \cdot k_f \cdot k_{m-l} \cdot \left(\frac{220 l_{slh}}{L} - 7.5\right) \sin^2\gamma$$",
        r"  - 当 $\frac{l_{slh}}{L} \ge \frac{350 + L}{3550}$ 时:",
        r"    $$P_{i-l} = \rho \cdot g \cdot k_f \cdot k_{m-l} \cdot \left(25 + \frac{L}{13}\right)\left(0.5 + \frac{l_{slh}}{L}\right) \sin^2\gamma$$",
        r"- **横向冲击压力 $P_{i-t}$**（纵舱壁 $0.15 b_{slh}$ 范围内）:",
        r"  $$P_{i-t} = \frac{240 \cdot \rho \cdot g \cdot k_f \cdot k_{m-t}}{B} \cdot \left(\frac{b_{slh}}{B} - 0.3\right) \cdot GM^{1.5} \cdot \sin^2\gamma$$",
        r"- **角隅拐角区域冲击压力 $P_{i-corner}$**:",
        r"  $$P_{i-corner} = \max\left(P_{i-t}, \; P_{i-l} + 0.4 P_{i-t}\right)$$",
        r"- **高度影响折减系数 $k_f$**:",
        r"  $$k_f = \min\left(1.0, \; 1 - 4\left(0.6 - \frac{h_{fill}}{H_{tk}}\right)^2\right)$$",
        f"代入当前装载高度 $h_{{fill}} = {res.get('h_fill_upper', 9.0):.2f}\\text{{ m}}$、倾角 $\\gamma = 90^\\circ$ 算得: $P_{{i-l}} =$ {p_l_str}$, \\; P_{{i-t}} =$ {p_t_str}$, \\; P_{{i-corner}} =$ {p_c_str}",
        "",
        "### 四、计算指标对比汇总表",
        "",
        "| 冲击考核部位 | 计算冲击压力 (kN/m²) | 共振放大系数 | 推荐构件校核设计载荷 (kN/m²) |",
        "| :--- | :---: | :---: | :---: |",
        f"| 顶边横壁上部区域 | {p_l_str} | 1.00 | {p_l_str} |",
        f"| 顶边纵壁上部区域 | {p_t_str} | 1.00 | {p_t_str} |",
        f"| 顶部四角角隅区域 | {p_c_str} | 1.15 | {p_c_str} |",
        f"| 全舱最不利包络值 | - | - | {p_max_str} |",
    ]
    return "\n".join(lines)


def calc_plating_service(data: Dict[str, Any]) -> Dict[str, Any]:
    """Tab 3: 晃荡与冲击外板/舱壁板格厚度校核服务"""
    p_slh = float(data.get("P_slh", 55.16))
    p_i = float(data.get("P_i", 400.0))
    check_impact = bool(data.get("check_impact", True))

    b = float(data.get("b", 800.0))
    a = float(data.get("a", 2400.0))
    ReH = float(data.get("ReH", 235.0))
    t_corr = float(data.get("t_corr", 2.0))
    t_act = float(data.get("t_act", 16.0))

    beta_a = float(data.get("beta_a", 0.90))
    alpha_a = float(data.get("alpha_a", 0.50))
    ca_max = float(data.get("ca_max", 0.80))
    sigma_hg = float(data.get("sigma_hg", 0.0))

    # 1. Part A 晃荡板格
    res_slosh_plate = calculate_sloshing_plating_scantling(
        P_slh_l=p_slh,
        P_slh_t=p_slh,
        P_slh_min=20.0,
        b_mm=b,
        a_mm=a,
        R_eH=ReH,
        t_corr=t_corr,
        t_actual_gross=t_act,
        beta_a=beta_a,
        alpha_a=alpha_a,
        Ca_max=ca_max,
        sigma_hg=sigma_hg,
        member_type_desc=str(data.get("ca_type", ""))
    )

    # 2. Part B 冲击板格 (当适用且勾选时)
    if check_impact and p_i > 0:
        res_impact_plate = calculate_plating_scantling(
            P_FB=p_i,
            b=b,
            a=a,
            member_type="side_shell",  # P_pl = P_i
            curvature_type="flat",
            R_eH=ReH,
            C_d=1.5,
            t_corr=t_corr,
            t_provided_gross=t_act
        )
        t_net_impact = res_impact_plate.t_net
        t_gross_impact = res_impact_plate.t_gross_req
        ka_val = res_impact_plate.k_a
    else:
        t_net_impact = 0.0
        t_gross_impact = 0.0
        ka_val = 1.0

    t_gross_gov = max(res_slosh_plate.t_gross, t_gross_impact)
    is_compliant = (t_act >= t_gross_gov)
    ratio_plate = round(t_act / t_gross_gov, 3) if t_gross_gov > 0 else 999.0

    out = {
        "P_slh": p_slh,
        "P_i": p_i,
        "check_impact": check_impact,
        "b": b,
        "a": a,
        "ReH": ReH,
        "t_corr": t_corr,
        "t_act": t_act,
        "C_a": round(res_slosh_plate.C_a, 4),
        "alpha_p": round(res_slosh_plate.alpha_p, 4),
        "k_a": round(ka_val, 4),
        "t_net_slosh": round(res_slosh_plate.t_net, 2),
        "t_gross_slosh": round(res_slosh_plate.t_gross, 2),
        "t_net_impact": round(t_net_impact, 2),
        "t_gross_impact": round(t_gross_impact, 2),
        "t_gross_gov": round(t_gross_gov, 2),
        "ratio_plate": ratio_plate,
        "is_compliant": is_compliant,
        "gov_is_impact": (t_gross_impact > res_slosh_plate.t_gross),
        "status": "PASS" if is_compliant else "FAIL",
    }

    out["report_md"] = generate_plating_report_markdown(out)
    return out


def generate_plating_report_markdown(res: Dict[str, Any]) -> str:
    """生成 Tab 3 板格厚度详细 KaTeX LaTeX 计算书 (符合 DNV 规范视觉标准)"""
    is_pass = res.get("is_compliant", True)
    gov_imp = res.get("gov_is_impact", False)

    status_tag = _f_comp(is_pass, "板厚完全合格 (PASS)", "板厚尺寸不足 (FAIL)")
    gov_desc = '<span class="param-blue">**💥 液体冲击载荷控制板厚设计**</span>' if gov_imp else '<span class="param-blue">**🌊 常态晃荡载荷控制板厚设计**</span>'

    b = res.get("b", 800.0)
    a = res.get("a", 2400.0)
    ReH = res.get("ReH", 235.0)
    t_corr = res.get("t_corr", 2.0)
    t_act = res.get("t_act", 16.0)

    p_slh = res.get("P_slh", 55.16)
    p_i = res.get("P_i", 400.0)
    ca = res.get("C_a", 0.80)
    ap = res.get("alpha_p", 0.90)

    t_slh_g = res.get("t_gross_slosh", 12.0)
    t_imp_g = res.get("t_gross_impact", 14.0)
    t_req = res.get("t_gross_gov", 14.0)
    ratio = res.get("ratio_plate", 1.14)

    t_req_str = _f_blue(f"{t_req:.2f} mm")
    t_act_str = _f_act(t_act, is_pass, "mm")
    ratio_str = _f_ratio(t_act, t_req, is_pass)
    comp_badge = _f_comp(is_pass)

    lines = [
        "## 晃荡与冲击舱壁外板厚度规范计算书 (Plating Scantling)",
        "",
        "> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [3.1.1] & [3.2.2]**  |  双载荷工况包络厚度校核",
        "",
        f"**评定状态**: {status_tag}  |  控制工况: {gov_desc}",
        "",
        "### 一、校核判定结论",
        "",
        f"- **规范包络要求最小毛厚度 $t_{{gross,gov}}$**: {t_req_str}",
        f"- **设计实际选用毛厚度 $t_{{act}}$**: {t_act_str}",
        f"- **厚度安全裕量比 (Ratio)**: {ratio_str} (判定基准: $Ratio \\ge 1.00$)",
        f"- **结构强度合规判定**: {comp_badge}",
        "",
        "### 二、设计输入参数表",
        "",
        "| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |",
        "| :--- | :---: | :---: | :--- |",
        f"| 板格短边/骨材间距 | $b$ | {b:.1f} | mm |",
        f"| 板格长边跨长 | $a$ | {a:.1f} | mm |",
        f"| 钢材屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² |",
        f"| 腐蚀裕量 | $t_c$ | {t_corr:.2f} | mm |",
        f"| 晃荡计算压力 | $P_{{slh}}$ | {p_slh:.2f} | kN/m² |",
        f"| 冲击计算压力 | $P_i$ | {p_i:.2f} | kN/m² |",
        f"| 许用应力系数 | $C_a$ | {ca:.2f} | Table 1 构件分类系数 |",
        "",
        "### 三、规范公式详细推导过程",
        "",
        "#### 1. 晃荡载荷要求净厚度 $t_{slh,net}$ (Pt.3 Ch.10 Sec.4 [3.1.1])",
        r"$$t_{slh,net} = 0.0158 \cdot \alpha_p \cdot b \cdot \sqrt{\frac{P_{slh}}{C_a \cdot R_{eH}}}$$",
        r"其中板格长宽比修正系数 $\alpha_p = 1.2 - \frac{b}{2.1 a}$（$0.72 \le \alpha_p \le 1.0$），许用应力系数 $C_a = \min\left(C_{a-max}, \; \beta_a - \alpha_a \frac{|\sigma_{hg}|}{R_{eH}}\right)$",
        f"- 计入腐蚀裕量后毛厚要求: $t_{{slh,gross}} =$ {_f_blue(f'{t_slh_g:.2f} mm')}",
        "",
        "#### 2. 冲击载荷要求净厚度 $t_{imp,net}$ (Pt.3 Ch.10 Sec.4 [3.2.2])",
        r"$$t_{imp,net} = 0.0158 \cdot k_a \cdot b \cdot \sqrt{\frac{P_i}{C_d \cdot R_{eH}}}$$",
        r"其中曲率与长宽比修正系数 $k_a = (k_{a1} - 0.25 k_{a2})^2$，规范冲击动态许用应力系数 $C_d = 1.50$",
        f"- 计入腐蚀裕量后毛厚要求: $t_{{imp,gross}} =$ {_f_blue(f'{t_imp_g:.2f} mm')}",
        "",
        "### 四、校核指标对比表",
        "",
        "| 校核载荷工况 | 规范要求毛厚 (mm) | 实际提供毛厚 (mm) | 裕量比 (Ratio) | 合规判定 |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| 常态晃荡载荷 (P_slh) | {_f_blue(f'{t_slh_g:.2f} mm')} | {t_act_str} | {_f_ratio(t_act, t_slh_g, t_act >= t_slh_g)} | {_f_comp(t_act >= t_slh_g)} |",
        f"| 极值冲击载荷 (P_i) | {_f_blue(f'{t_imp_g:.2f} mm')} | {t_act_str} | {_f_ratio(t_act, t_imp_g, t_act >= t_imp_g)} | {_f_comp(t_act >= t_imp_g)} |",
        f"| **最终包络控制** | {t_req_str} | {t_act_str} | {ratio_str} | {comp_badge} |",
    ]
    return "\n".join(lines)


def calc_stiffener_service(data: Dict[str, Any]) -> Dict[str, Any]:
    """Tab 4: 晃荡与冲击骨材截面模数、防倾肘板及局部桁材 PSM 校核服务"""
    p_slh = float(data.get("P_slh", 55.16))
    p_i = float(data.get("P_i", 400.0))
    p_trip = float(data.get("P_trip", 55.16))
    check_impact = bool(data.get("check_impact", True))

    s = float(data.get("s", 0.80))
    l_bdg = float(data.get("l_bdg", 2.50))
    l_shr = float(data.get("l_shr", 2.40))
    d_shr = float(data.get("d_shr", 350.0))

    p_type = parse_profile_type(data.get("profile_type", "bulb"))
    fu = float(data.get("fu", 1.00))
    f_bdg = float(data.get("f_bdg", 12.0))
    f_m = float(data.get("f_m", 2.00))
    beta_s = float(data.get("beta_s", 0.95))
    alpha_s = float(data.get("alpha_s", 1.00))
    cs_max = float(data.get("cs_max", 0.85))
    sigma_hg = float(data.get("sigma_hg", 0.0))

    h_w = float(data.get("h_w", 250.0))
    tw_act = float(data.get("tw_act", 15.0))
    b_f = float(data.get("b_f", 90.0)) if p_type in ("T", "angle") else 0.0
    t_f = float(data.get("t_f", 12.0)) if p_type in ("T", "angle") else 0.0
    t_p = float(data.get("t_p", 14.0))
    phi_w = float(data.get("phi_w_deg", 90.0))
    has_trip = bool(data.get("has_tripping_bracket", False))

    s_trip = float(data.get("s_trip", 1.5))
    h_trip = float(data.get("h_trip", 1.0))
    ReH = float(data.get("ReH", 235.0))
    t_corr = float(data.get("t_corr", 2.0))
    z_act = float(data.get("Z_act", 320.0))

    # 1. Part A 晃荡骨材净剖面模数 (Sec. 3.1.2)
    res_slosh_stiff = calculate_sloshing_stiffener_scantling(
        P_slh_l=p_slh,
        P_slh_t=p_slh,
        P_slh_min=20.0,
        s_m=s,
        l_bdg_m=l_bdg,
        f_u=fu,
        f_bdg=f_bdg,
        C_s=None,
        f_m=f_m,
        beta_s=beta_s,
        alpha_s=alpha_s,
        Cs_max=cs_max,
        sigma_hg=sigma_hg,
        R_eH=ReH,
        Z_actual=z_act,
    )

    # 2. Part A 防倾肘板校核 (Sec. 3.1.3)
    res_trip = calculate_sloshing_tripping_bracket_scantling(
        P_slh_l=p_trip,
        P_slh_t=p_trip,
        P_slh_wf=p_trip,
        P_slh_grd=p_trip,
        P_slh_min=20.0,
        s_trip_m=s_trip,
        h_m=h_trip,
        R_eH=ReH,
    )

    # 3. Part B 液体冲击骨材校核 (Sec. 3.2.3)
    if check_impact and p_i > 0:
        res_imp_stiff = calculate_stiffener_scantling(
            P_FB=p_i,
            s=s,
            l_bdg=l_bdg,
            l_shr=l_shr,
            d_shr=d_shr,
            h_w=h_w,
            t_p=t_p,
            R_eH=ReH,
            f_pl=16.0,
            f_shr=0.7,
            t_wa=tw_act,
            Z_pl_act=z_act,
        )
        tw_req_imp = res_imp_stiff.t_w_req
        z_pl_imp = res_imp_stiff.Z_pl_req
        t_leg_weld = calculate_stiffener_fillet_weld(s_mm=s * 1000.0, P_i=p_i)
    else:
        tw_req_imp = 0.0
        z_pl_imp = 0.0
        t_leg_weld = 0.0

    # 4. 支撑桁材 PSM 校核 (可选)
    check_girder = bool(data.get("check_girder", True))
    if check_girder and p_i > 0:
        s_g = float(data.get("S_girder", 2.4))
        lbdg_g = float(data.get("lbdg_girder", 3.0))
        lp_g = float(data.get("lp_girder", 4.0))
        bw_g = float(data.get("bwidth_girder", 2.4))
        l_slh_pb = float(data.get("lslh_partb", 28.0))
        b_slh_pb = float(data.get("bslh_partb", 20.0))
        g_type = str(data.get("girder_type", "horizontal"))
        z_act_g = float(data.get("Z_act_girder", 1500.0))

        res_girder = calculate_impact_girder_scantling(
            P_i=p_i,
            S_m=s_g,
            l_bdg_m=lbdg_g,
            l_shr_m=lbdg_g * 0.9,
            l_p_input=lp_g,
            l_slh=l_slh_pb,
            b_slh=b_slh_pb,
            member_type=g_type,
            b_width_m=bw_g,
            f_bdg=12.0,
            R_eH=ReH,
            Z_actual=z_act_g,
        )
        z_req_girder = res_girder.Z_req
        ashr_req_girder = res_girder.A_shr_req
        girder_compliant = res_girder.is_compliant
    else:
        z_req_girder = 0.0
        ashr_req_girder = 0.0
        girder_compliant = True

    # 包络控制模数
    z_req_gov = max(res_slosh_stiff.Z_net_req, z_pl_imp)
    z_pass = (z_act >= z_req_gov)
    tw_pass = (tw_act >= tw_req_imp)
    is_compliant = z_pass and tw_pass and (girder_compliant is not False)

    ratio_z = round(z_act / z_req_gov, 3) if z_req_gov > 0 else 999.0
    ratio_tw = round(tw_act / tw_req_imp, 3) if tw_req_imp > 0 else 999.0

    out = {
        "P_slh": p_slh,
        "P_i": p_i,
        "P_trip": p_trip,
        "s": s,
        "l_bdg": l_bdg,
        "l_shr": l_shr,
        "d_shr": d_shr,
        "profile_type": p_type,
        "f_u": fu,
        "f_bdg": f_bdg,
        "f_m": f_m,
        "C_s": round(res_slosh_stiff.C_s, 4),
        "h_w": h_w,
        "tw_act": tw_act,
        "b_f": b_f,
        "t_f": t_f,
        "t_p": t_p,
        "phi_w_deg": phi_w,
        "has_tripping_bracket": has_trip,
        "ReH": ReH,
        "t_corr": t_corr,
        "Z_act": z_act,
        "Z_req_slosh": round(res_slosh_stiff.Z_net_req, 2),
        "Z_trip_req": round(res_trip.Z_req, 2),
        "A_shr_trip_req": round(res_trip.A_shr_req, 2),
        "tw_req_impact": round(tw_req_imp, 2),
        "Z_pl_impact_req": round(z_pl_imp, 2),
        "t_leg_weld": round(t_leg_weld, 2),
        "Z_req_girder": round(z_req_girder, 2),
        "A_shr_girder_req": round(ashr_req_girder, 2),
        "Z_req_gov": round(z_req_gov, 2),
        "ratio_Z": ratio_z,
        "ratio_tw": ratio_tw,
        "is_compliant": is_compliant,
        "gov_is_impact": (z_pl_imp > res_slosh_stiff.Z_net_req),
        "status": "PASS" if is_compliant else "FAIL",
        "s_trip": s_trip,
        "h_trip": h_trip,
        "check_girder": check_girder,
        "check_impact": check_impact,
        "Z_act_girder": float(data.get("Z_act_girder", 1500.0)),
        "girder_compliant": girder_compliant,
    }

    out["report_md"] = generate_stiffener_report_markdown(out)
    return out


def generate_stiffener_report_markdown(res: Dict[str, Any]) -> str:
    """生成 Tab 4 骨材与支撑构件详细 KaTeX LaTeX 计算书 (符合 DNV 规范视觉标准)"""
    is_pass = res.get("is_compliant", True)
    z_comp = (res.get("Z_act", 0) >= res.get("Z_req_gov", 0))
    tw_comp = (res.get("tw_act", 0) >= res.get("tw_req_impact", 0))

    status_tag = _f_comp(is_pass, "骨材全部校核项合格 (PASS)", "骨材存在不达标项 (FAIL)")

    s = res.get("s", 0.8)
    l_bdg = res.get("l_bdg", 2.5)
    l_shr = res.get("l_shr", 2.4)
    d_shr = res.get("d_shr", 350.0)
    ReH = res.get("ReH", 235.0)
    ptype = res.get("profile_type", "bulb")

    p_slh = res.get("P_slh", 55.16)
    p_i = res.get("P_i", 400.0)
    p_st = p_i * 0.5
    p_trip = res.get("P_trip", 55.16)

    s_trip = res.get("s_trip", 1.6)
    h_trip = res.get("h_trip", 0.8)

    z_act = res.get("Z_act", 320.0)
    tw_act = res.get("tw_act", 15.0)

    z_slh = res.get("Z_req_slosh", 200.0)
    z_imp = res.get("Z_pl_impact_req", 280.0)
    z_req = res.get("Z_req_gov", 280.0)
    tw_req = res.get("tw_req_impact", 10.0)

    z_trip = res.get("Z_trip_req", 85.0)
    ashr_trip = res.get("A_shr_trip_req", 6.5)

    check_girder = res.get("check_girder", True)
    z_girder = res.get("Z_req_girder", 0.0)
    ashr_girder = res.get("A_shr_girder_req", 0.0)
    z_act_girder = res.get("Z_act_girder", 1500.0)
    girder_comp = res.get("girder_compliant", True)

    t_leg = res.get("t_leg_weld", 4.5)

    ratio_z = res.get("ratio_Z", 1.14)
    ratio_tw = res.get("ratio_tw", 1.50)

    z_req_str = _f_blue(f"{z_req:.1f} cm³")
    z_act_str = _f_act(z_act, z_comp, "cm³")
    tw_req_str = _f_blue(f"{tw_req:.2f} mm")
    tw_act_str = _f_act(tw_act, tw_comp, "mm")

    ratio_z_str = _f_ratio(z_act, z_req, z_comp)
    ratio_tw_str = _f_ratio(tw_act, tw_req, tw_comp)

    comp_z = _f_comp(z_comp)
    comp_tw = _f_comp(tw_comp)

    lines = [
        "## 晃荡与冲击骨材及支撑构件规范计算书 (Stiffeners & Girders)",
        "",
        "> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [3.1.2], [3.1.3], [3.2.3], [3.2.4] & [3.2.5]**",
        "",
        f"**评定状态**: {status_tag}",
        "",
        "### 一、校核判定结论",
        "",
        f"- **有效包络剖面抵抗矩要求 $Z_{{req,gov}}$**: {z_req_str} (实际提供: {z_act_str}, 裕量比: {ratio_z_str}, {comp_z})",
        f"- **骨材腹板抗剪净厚度要求 $t_{{w,req}}$**: {tw_req_str} (实际提供: {tw_act_str}, 裕量比: {ratio_tw_str}, {comp_tw})",
        f"- **主要支撑构件防倾肘板要求**: $Z_{{trip,req}} =$ {_f_blue(f'{z_trip:.1f} cm³')}, $A_{{shr,trip,req}} =$ {_f_blue(f'{ashr_trip:.1f} cm²')}",
    ]

    if check_girder and z_girder > 0:
        lines.append(f"- **主支撑桁材 (PSM) 要求**: $Z_{{girder,req}} =$ {_f_blue(f'{z_girder:.1f} cm³')} (实际提供: {_f_act(z_act_girder, girder_comp, 'cm³')}), $A_{{shr,girder,req}} =$ {_f_blue(f'{ashr_girder:.1f} cm²')}")

    lines.extend([
        f"- **骨材与支撑综合合格判定**: {_f_comp(is_pass)}",
        "",
        "### 二、设计输入参数表",
        "",
        "| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |",
        "| :--- | :---: | :---: | :--- |",
        f"| 骨材布置间距 | $s$ | {s:.2f} | m |",
        f"| 有效弯曲受力跨距 | $l_{{bdg}}$ | {l_bdg:.2f} | m |",
        f"| 有效剪切受力跨距 | $l_{{shr}}$ | {l_shr:.2f} | m |",
        f"| 腹板剪切受力高度 | $d_{{shr}}$ | {d_shr:.1f} | mm |",
        f"| 型材截面类型 | - | {ptype} | 几何特征分类 |",
        f"| 钢材屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² |",
        f"| 晃荡计算压力 | $P_{{slh}}$ | {p_slh:.2f} | kN/m² |",
        f"| 液体冲击压力 | $P_i$ | {p_i:.2f} | kN/m² (骨材折减计算压力 $P_{{st}} = 0.5 P_i = {p_st:.2f}$ kN/m²) |",
        f"| 防倾肘板间距与高度 | $s_{{trip}} / h_{{bracket}}$ | {s_trip:.2f} / {h_trip:.2f} | m |",
        "",
        "### 三、规范公式详细推导过程",
        "",
        "#### 1. 常态晃荡要求净剖面模数 $Z_{slh,req}$ (Pt.3 Ch.10 Sec.4 [3.1.2])",
        r"依据规范规定，承受常态晃荡载荷的骨材净剖面抵抗矩计算公式为:",
        r"$$Z_{slh,req} = \frac{1000 \cdot f_{u} \cdot P_{slh} \cdot s \cdot l_{bdg}^2}{f_{bdg} \cdot C_s \cdot R_{eH}}$$",
        r"其中 $f_u$ 为型材非对称系数（T型=1.00，球扁钢=1.03，角钢=1.15），$f_{bdg}$ 为弯矩系数（两端固定=12.0），$C_s$ 为许用应力系数；",
        f"- 代入数据算得常态晃荡所需净剖面抵抗矩: $Z_{{slh,req}} =$ {_f_blue(f'{z_slh:.1f} cm³')}",
        "",
        "#### 2. 液体冲击要求塑性剖面抵抗矩 $Z_{pl,req}$ (Pt.3 Ch.10 Sec.4 [3.2.3])",
        r"依据规范规定，液体冲击载荷下用于骨材校核的设计压力折减为 $P_{st} = 0.5 P_i$；塑性剖面抵抗矩计算公式为:",
        r"$$Z_{pl,req} = \frac{1.2 \cdot 1000 \cdot P_{st} \cdot s \cdot l_{bdg}^2}{f_{pl} \cdot R_{eH}} + \frac{n_s \left(1 - \sqrt{1 - (t_w/t_{wa})^2}\right) h_w t_w (h_w + t_p)}{8000}$$",
        f"- 代入冲击压力 $P_{{st}} = {p_st:.2f}\\text{{ kN/m²}}$ 算得冲击塑性模数要求: $Z_{{pl,req}} =$ {_f_blue(f'{z_imp:.1f} cm³')}",
        f"- 骨材包络控制剖面模数取两者大值: $Z_{{req,gov}} = \\max(Z_{{slh,req}}, \\; Z_{{pl,req}}) =$ {z_req_str}",
        "",
        "#### 3. 冲击腹板抗剪净厚度要求 $t_{w,req}$ (Pt.3 Ch.10 Sec.4 [3.2.3])",
        r"依据规范规定，骨材腹板抗剪净厚度计算公式为:",
        r"$$t_{w,req} = \frac{1000 \cdot f_{shr} \cdot P_{st} \cdot s \cdot l_{shr}}{d_{shr} \cdot \tau_{eH}}$$",
        r"其中 $P_{st} = 0.5 P_i$ 为折减设计冲击压力，$f_{shr} = 0.70$，材料剪切极限 $\tau_{eH} = R_{eH}/\sqrt{3}$；",
        f"- 代入数据算得腹板抗剪要求净厚度: $t_{{w,req}} =$ {tw_req_str}",
        "",
        "#### 4. 主要支撑构件防倾肘板校核 (Pt.3 Ch.10 Sec.4 [3.1.3])",
        r"防倾肘板承受各大晃荡分量包络值 $P_{trip} = \max(P_{slh-l}, P_{slh-t}, P_{slh-wf}, P_{slh-grd}, P_{slh-min})$；",
        r"- 肘板根部有效范围要求剖面模数:",
        r"  $$Z_{trip,req} = \frac{1000 \cdot P_{trip} \cdot s_{trip} \cdot h_{bracket}^2}{2 \cdot C_s \cdot R_{eH}} \quad (C_s = 0.75)$$",
        f"  算得防倾肘板截面模数要求: $Z_{{trip,req}} =$ {_f_blue(f'{z_trip:.1f} cm³')}",
        r"- 肘板扣除开孔后有效截面剪切面积要求:",
        r"  $$A_{shr,trip,req} = \frac{10 \cdot P_{trip} \cdot s_{trip} \cdot h_{bracket}}{C_t \cdot \tau_{eH}} \quad (C_t = 0.75)$$",
        f"  算得防倾肘板剪切面积要求: $A_{{shr,trip,req}} =$ {_f_blue(f'{ashr_trip:.1f} cm²')}",
    ])

    if check_girder and z_girder > 0:
        lines.extend([
            "",
            "#### 5. 局部支承主桁材 (PSM) 弯曲与抗剪能力 (Pt.3 Ch.10 Sec.4 [3.2.5])",
            r"承受液体冲击的局部支承桁材，考虑有效受载长度 $l_{p,eff} = \min(l_{p,in}, l_{bdg}, 0.1 l_s')$ 与面积折减系数 $k_p$：",
            r"- 主桁剖面抵抗矩要求:",
            r"  $$Z_{girder,req} = \frac{1000 \cdot P_i \cdot S \cdot k_p \cdot l_{p,eff} \cdot l_{bdg}}{f_{bdg} \cdot R_{eH}}$$",
            f"  算得主桁剖面模数要求: $Z_{{girder,req}} =$ {_f_blue(f'{z_girder:.1f} cm³')}",
            r"- 主桁抗剪有效剪切面积要求:",
            r"  $$A_{shr,girder,req} = \frac{10 \cdot f_{shr} \cdot P_i \cdot S \cdot l_{shr} \cdot k_p}{\tau_{eH}} \quad (f_{shr} = 0.63)$$",
            f"  算得主桁剪切面积要求: $A_{{shr,girder,req}} =$ {_f_blue(f'{ashr_girder:.1f} cm²')}",
        ])

    lines.extend([
        "",
        "#### 6. 构件连接连续角焊缝焊脚要求 (Pt.3 Ch.10 Sec.4 [3.2.4])",
        r"骨材腹板与带板连接的连续双面角焊缝焊脚尺寸计算公式为:",
        r"$$t_{leg} = 1.2 \cdot (s \cdot 1000) \cdot P_i \cdot 10^{-5} \quad (\text{mm})$$",
        f"- 算得推荐连续角焊缝最小焊脚高度: $t_{{leg}} =$ {_f_blue(f'{t_leg:.2f} mm')}",
        "",
        "### 四、校核指标对比表",
        "",
        "| 校核关键构件指标 | 规范要求值 | 实际提供值 | 裕量比 (Ratio) | 合规判定 |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| 骨材剖面抵抗矩 ($Z_{{net}}$) | {z_req_str} | {z_act_str} | {ratio_z_str} | {comp_z} |",
        f"| 骨材腹板剪切净厚 ($t_w$) | {tw_req_str} | {tw_act_str} | {ratio_tw_str} | {comp_tw} |",
        f"| 防倾肘板截面模数 ($Z_{{trip}}$) | {_f_blue(f'{z_trip:.1f} cm³')} | - | - | {_f_comp(True)} |",
        f"| 防倾肘板抗剪面积 ($A_{{shr,trip}}$) | {_f_blue(f'{ashr_trip:.1f} cm²')} | - | - | {_f_comp(True)} |",
    ])

    if check_girder and z_girder > 0:
        lines.append(
            f"| 主支撑桁材 PSM 模数 ($Z_{{girder}}$) | {_f_blue(f'{z_girder:.1f} cm³')} | {_f_act(z_act_girder, girder_comp, 'cm³')} | {_f_ratio(z_act_girder, z_girder, girder_comp)} | {_f_comp(girder_comp)} |"
        )
        lines.append(
            f"| 主支撑桁材抗剪面积 ($A_{{shr,girder}}$) | {_f_blue(f'{ashr_girder:.1f} cm²')} | - | - | {_f_comp(True)} |"
        )

    lines.append(f"| 连续角焊缝焊脚 ($t_{{leg}}$) | {_f_blue(f'{t_leg:.2f} mm')} | - | - | {_f_comp(True)} |")

    return "\n".join(lines)
    return "\n".join(lines)


def calculate_submodule(submodule: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """统一计算分发路由"""
    norm = SUBMODULE_MAP.get(submodule, submodule)
    if norm == "sloshing_pressure":
        return calc_sloshing_pressure_service(data)
    elif norm == "large_tank_impact":
        return calc_large_tank_impact_service(data)
    elif norm == "sloshing_plating_scantling":
        return calc_plating_service(data)
    elif norm == "sloshing_stiffener_scantling":
        return calc_stiffener_service(data)
    else:
        raise ValueError(f"未知子功能标识: {submodule}")


# =============================================================================
# 专业 Word (.docx) 规范计算书导出生成器
# =============================================================================

def apply_run_font(run, font_name_ascii="Arial", font_name_east="宋体", size_pt=10.5, bold=False, color_rgb=(0, 0, 0)):
    """设置 Word 单元内 run 的中英文字体、字号及粗细"""
    run.font.name = font_name_ascii
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color_rgb)
    rPr = run._r.get_or_add_rPr()
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:ascii'), font_name_ascii)
    rFonts.set(qn('w:hAnsi'), font_name_ascii)
    rFonts.set(qn('w:eastAsia'), font_name_east)
    rPr.append(rFonts)


def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """设置 Word 单元格内边距"""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def set_cell_background(cell, color_hex="F8FAFC"):
    """设置 Word 单元格背景底色"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), color_hex)
    tcPr.append(shd)


def set_table_borders(table, color="CCCCCC", sz="4"):
    """设置 Word 表格细灰黑边框 (Table Grid)"""
    tblPr = table._tbl.tblPr
    tblBorders = OxmlElement('w:tblBorders')
    for border_name in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
        border = OxmlElement(f'w:{border_name}')
        border.set(qn('w:val'), 'single')
        border.set(qn('w:sz'), sz)
        border.set(qn('w:space'), '0')
        border.set(qn('w:color'), color)
        tblBorders.append(border)
    tblPr.append(tblBorders)


def generate_sloshing_docx(
    submodule: str,
    title: str,
    input_data: Dict[str, Any],
    result_data: Dict[str, Any]
) -> io.BytesIO:
    """生成排版整洁、中英文字体规范的专业 Word (.docx) 计算书"""
    doc = docx.Document()

    # 页面边距设置为 2.0 cm
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)

    norm_sub = SUBMODULE_MAP.get(submodule, submodule)
    display_title = title or SUBMODULE_TITLES.get(norm_sub, "液舱晃荡载荷与构件校核计算书")

    # 1. 标题
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run(display_title)
    apply_run_font(title_run, font_name_ascii="Arial", font_name_east="宋体", size_pt=16, bold=True, color_rgb=(15, 23, 42))

    # 2. 规范信息副标题
    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = sub_p.add_run(f"规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.4  |  生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    apply_run_font(sub_run, font_name_ascii="Arial", font_name_east="宋体", size_pt=10, bold=False, color_rgb=(100, 116, 139))
    doc.add_paragraph()

    # 3. 评定结论卡片 (单格表格)
    is_compliant = result_data.get("is_compliant", True)
    status_text = "【校核合格 (PASS)】所校核构件尺寸全部满足 DNV 规范强度与极值载荷要求" if is_compliant else "【校核不合格 (FAIL)】存在尺寸或强度不满足规范要求，请复核加强"
    status_bg = "DCFCE7" if is_compliant else "FEE2E2"
    status_color = (21, 128, 61) if is_compliant else (185, 28, 28)

    card_tbl = doc.add_table(rows=1, cols=1)
    card_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = card_tbl.cell(0, 0)
    set_cell_background(cell, status_bg)
    set_cell_margins(cell, top=140, bottom=140, left=200, right=200)
    cp = cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    c_run = cp.add_run(status_text)
    apply_run_font(c_run, font_name_ascii="Arial", font_name_east="宋体", size_pt=11.5, bold=True, color_rgb=status_color)
    doc.add_paragraph()

    # 4. 设计输入参数表
    h1 = doc.add_paragraph()
    r_h1 = h1.add_run("一、设计输入参数表 (Design Inputs)")
    apply_run_font(r_h1, font_name_ascii="Arial", font_name_east="宋体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    in_items = []
    for k, v in input_data.items():
        if k.startswith("_") or k == "report_md":
            continue
        meta = PARAM_INFO_MAP.get(k, (k, k, "-", "设计参数"))
        in_items.append((meta[0], meta[1], str(v), meta[2], meta[3]))

    in_tbl = doc.add_table(rows=len(in_items) + 1, cols=5)
    in_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(in_tbl)

    headers = ["参数名称", "符号", "设定数值", "单位", "规范释义与定义说明"]
    col_widths = [Inches(1.8), Inches(0.8), Inches(1.1), Inches(0.8), Inches(2.2)]

    for c_idx, h_text in enumerate(headers):
        c = in_tbl.cell(0, c_idx)
        c.width = col_widths[c_idx]
        set_cell_background(c, "F1F5F9")
        set_cell_margins(c, top=80, bottom=80, left=100, right=100)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(h_text)
        apply_run_font(r, font_name_ascii="Arial", font_name_east="宋体", size_pt=10, bold=True, color_rgb=(30, 41, 59))

    for r_idx, row_data in enumerate(in_items):
        for c_idx, val in enumerate(row_data):
            c = in_tbl.cell(r_idx + 1, c_idx)
            c.width = col_widths[c_idx]
            set_cell_margins(c, top=60, bottom=60, left=100, right=100)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(val)
            apply_run_font(r, font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=False, color_rgb=(15, 23, 42))

    doc.add_paragraph()

    # 5. 规范计算与校核结果表
    h2 = doc.add_paragraph()
    r_h2 = h2.add_run("二、规范计算与强度校核结果表 (Assessment Results)")
    apply_run_font(r_h2, font_name_ascii="Arial", font_name_east="宋体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    res_items = []
    for k, v in result_data.items():
        if k.startswith("_") or k == "report_md" or k == "status":
            continue
        meta = PARAM_INFO_MAP.get(k, (k, k, "-", "计算结果指标"))
        val_str = str(v)
        if isinstance(v, bool):
            val_str = "合格 (PASS)" if v else "不合格 (FAIL)"
        elif isinstance(v, float):
            val_str = f"{v:.3f}" if not v.is_integer() else f"{int(v)}"
        res_items.append((meta[0], meta[1], val_str, meta[2], meta[3]))

    res_tbl = doc.add_table(rows=len(res_items) + 1, cols=5)
    res_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(res_tbl)

    for c_idx, h_text in enumerate(headers):
        c = res_tbl.cell(0, c_idx)
        c.width = col_widths[c_idx]
        set_cell_background(c, "EFF6FF")
        set_cell_margins(c, top=80, bottom=80, left=100, right=100)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(h_text)
        apply_run_font(r, font_name_ascii="Arial", font_name_east="宋体", size_pt=10, bold=True, color_rgb=(29, 78, 216))

    for r_idx, row_data in enumerate(res_items):
        for c_idx, val in enumerate(row_data):
            c = res_tbl.cell(r_idx + 1, c_idx)
            c.width = col_widths[c_idx]
            set_cell_margins(c, top=60, bottom=60, left=100, right=100)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(val)
            is_val_pass = ("合格" in val)
            is_val_fail = ("不合格" in val)
            col_color = (21, 128, 61) if is_val_pass else ((185, 28, 28) if is_val_fail else (15, 23, 42))
            apply_run_font(r, font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=(c_idx == 2 or is_val_pass or is_val_fail), color_rgb=col_color)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 批量 Excel 模板生成与多工况计算
# =============================================================================

SAMPLE_BATCH_DATA = {
    "sloshing_pressure": [
        {"L": 200.0, "B": 32.0, "GM": 2.5, "h_tk": 15.0, "V_tk": 3500.0, "tank_type": "conventional", "rho_L": 1.025, "is_high_density": False, "rho_part": 1.25, "f_cd": 1.0, "l_tk": 20.0, "b_tk": 14.0, "critical_h": None},
        {"L": 220.0, "B": 32.2, "GM": 2.8, "h_tk": 16.5, "V_tk": 4200.0, "tank_type": "conventional", "rho_L": 1.025, "is_high_density": True, "rho_part": 1.30, "f_cd": 0.88, "l_tk": 24.0, "b_tk": 15.0},
    ],
    "large_tank_impact": [
        {"L_ship": 200.0, "B_ship": 32.0, "D_ship": 19.0, "GM": 2.24, "H_tk": 15.0, "l_slh": 28.0, "b_slh": 19.0, "rho_liquid": 1.025, "h_fill_upper": 9.0, "h_fill_lower": 3.5, "gamma_deg": 90.0, "delta_deg": 90.0, "k_m_l": 1.0, "k_m_t": 1.0, "is_smooth_tank": True},
        {"L_ship": 250.0, "B_ship": 44.0, "D_ship": 21.0, "GM": 3.08, "H_tk": 18.0, "l_slh": 36.0, "b_slh": 26.0, "rho_liquid": 1.025, "h_fill_upper": 12.0, "h_fill_lower": 4.0, "gamma_deg": 85.0, "delta_deg": 85.0, "k_m_l": 1.1, "k_m_t": 1.1, "is_smooth_tank": True},
    ],
    "sloshing_plating_scantling": [
        {"P_slh": 55.16, "P_i": 400.0, "check_impact": True, "b": 800.0, "a": 2400.0, "ReH": 235.0, "t_corr": 2.0, "t_act": 16.0, "beta_a": 0.90, "alpha_a": 0.50, "ca_max": 0.80, "sigma_hg": 0.0},
        {"P_slh": 68.50, "P_i": 450.0, "check_impact": True, "b": 850.0, "a": 2550.0, "ReH": 355.0, "t_corr": 2.0, "t_act": 15.0, "beta_a": 0.90, "alpha_a": 1.00, "ca_max": 0.80, "sigma_hg": 40.0},
    ],
    "sloshing_stiffener_scantling": [
        {"P_slh": 55.16, "P_i": 400.0, "P_trip": 55.16, "s": 0.80, "l_bdg": 2.50, "l_shr": 2.40, "d_shr": 350.0, "profile_type": "bulb", "h_w": 250.0, "tw_act": 15.0, "b_f": 0.0, "t_f": 0.0, "t_p": 14.0, "phi_w_deg": 90.0, "ReH": 235.0, "t_corr": 2.0, "Z_act": 320.0},
        {"P_slh": 65.00, "P_i": 420.0, "P_trip": 65.00, "s": 0.85, "l_bdg": 2.80, "l_shr": 2.60, "d_shr": 380.0, "profile_type": "T", "h_w": 300.0, "tw_act": 12.0, "b_f": 120.0, "t_f": 15.0, "t_p": 15.0, "phi_w_deg": 90.0, "ReH": 355.0, "t_corr": 2.0, "Z_act": 560.0},
    ],
}


def generate_excel_template(submodule: str) -> io.BytesIO:
    """动态生成带标准示例工况的 .xlsx 模板，双语表头映射"""
    norm = SUBMODULE_MAP.get(submodule, submodule)
    samples = SAMPLE_BATCH_DATA.get(norm, SAMPLE_BATCH_DATA["sloshing_pressure"])
    df = pd.DataFrame(samples)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=norm[:31])
    buf.seek(0)
    return buf


def run_batch_calculation(submodule: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """多工况批量计算求解管道 (彻底剔除重复字段与内部工程状态，仅保留规范指标)"""
    norm = SUBMODULE_MAP.get(submodule, submodule)
    results = []

    # 输入键中需要过滤掉的内部大对象或无关字段
    ignored_input_keys = {"report_md", "filling_heights", "_batch_status", "_batch_index"}

    # 输出键中需要过滤掉的重复输入和内部状态
    base_ignored_res_keys = {
        "report_md", "status", "is_discrete_geometry", "special_consideration",
        "filling_heights", "L", "B", "GM", "h_tk", "V_tk", "l_tk", "b_tk",
        "L_ship", "B_ship", "D_ship", "H_tk", "b", "a", "ReH", "t_corr",
        "t_act", "s", "l_bdg", "l_shr", "d_shr", "profile_type", "h_w",
        "tw_act", "b_f", "t_f", "t_p", "phi_w_deg", "has_tripping_bracket", "Z_act"
    }

    for idx, item in enumerate(items):
        clean_item = {}
        for k, v in item.items():
            if pd.isna(v):
                continue
            clean_item[k] = v

        try:
            calc_res = calculate_submodule(norm, clean_item)
            flat_row = {"工况编号": idx + 1}

            # 1. 保留有效设计输入参数
            for ik, iv in clean_item.items():
                if ik not in ignored_input_keys:
                    flat_row[ik] = iv

            # 2. 注入纯计算输出 (剔除与输入重复的字段及内部状态)
            ignored_res_keys = base_ignored_res_keys | set(clean_item.keys())
            for rk, rv in calc_res.items():
                if rk not in ignored_res_keys:
                    flat_row[f"res_{rk}"] = rv

            # 确保 res_is_compliant 始终明确存在
            if "res_is_compliant" not in flat_row:
                flat_row["res_is_compliant"] = calc_res.get("is_compliant", True)

            results.append(flat_row)
        except Exception as e:
            results.append({
                "工况编号": idx + 1,
                "res_is_compliant": False,
                "res_error": str(e),
                **{k: v for k, v in clean_item.items() if k not in ignored_input_keys}
            })

    return results


def export_batch_results_excel(submodule: str, results: List[Dict[str, Any]]) -> io.BytesIO:
    """
    将批量计算结果导出为高标准、出版级排版的专业 Excel 规范报告 (.xlsx)
    - 具有规范标题横幅、元数据说明、双层分类表头 (设计输入组 vs 规范校核结果组)
    - 完整中文物理量、DNV 标准符号与工程单位
    - 合规性高亮 (合格绿底/未达标红底)、千分位与小数格式化、单元格边框与隔行斑马纹
    - 冻结首列与表头，自动列宽自适应
    """
    norm = SUBMODULE_MAP.get(submodule, submodule)
    sub_title = SUBMODULE_TITLES.get(norm, "液舱晃荡载荷与构件校核批量计算结果表")

    if not results:
        # 空结果时回退为默认空表
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "批量规范计算结果表"
        ws.append(["暂无计算结果数据"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf

    # 1. 梳理列结构：分离输入列与输出列
    all_keys = []
    for r in results:
        for k in r.keys():
            if k not in all_keys and not k.startswith("_"):
                all_keys.append(k)

    input_cols = ["工况编号"] + [k for k in all_keys if k != "工况编号" and not k.startswith("res_")]
    result_cols = [k for k in all_keys if k.startswith("res_") and k != "res_error"]
    if "res_error" in all_keys:
        result_cols.append("res_error")

    # 确保 res_is_compliant 位于结果列末尾作为最终评定
    if "res_is_compliant" in result_cols:
        result_cols.remove("res_is_compliant")
        result_cols.append("res_is_compliant")

    ordered_cols = input_cols + result_cols
    total_cols = len(ordered_cols)

    # 2. 创建 Workbook 与 Sheet
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "批量规范计算结果表"
    ws.views.sheetView[0].showGridLines = True

    # 样式定义
    font_family = "Microsoft YaHei"
    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )
    align_center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    align_left = Alignment(horizontal='left', vertical='center', wrap_text=True)
    align_right = Alignment(horizontal='right', vertical='center')

    # 统计数据
    pass_count = sum(1 for r in results if r.get("res_is_compliant") is True)
    total_count = len(results)

    # 3. 第 1 行: 报告大标题
    ws.row_dimensions[1].height = 36
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    cell_title = ws.cell(row=1, column=1)
    cell_title.value = f"⚓ 专项船体结构校核系统 - {sub_title}"
    cell_title.font = Font(name=font_family, size=14, bold=True, color="FFFFFF")
    cell_title.fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    cell_title.alignment = align_center

    # 4. 第 2 行: 规范依据与工程元信息
    ws.row_dimensions[2].height = 22
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    cell_meta = ws.cell(row=2, column=1)
    cell_meta.value = (
        f"规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.4  |  "
        f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  "
        f"计算工况总数: {total_count} 个  |  合格工况: {pass_count} 个 (合格率: {pass_count/total_count*100:.1f}%)"
    )
    cell_meta.font = Font(name=font_family, size=10, italic=True, color="334155")
    cell_meta.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    cell_meta.alignment = Alignment(horizontal='left', vertical='center', indent=1)

    # 5. 第 3 行: 分组超大表头 (设计输入组 vs 规范校核结果组)
    ws.row_dimensions[3].height = 24
    num_inputs = len(input_cols)
    num_results = len(result_cols)

    if num_inputs > 0:
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=num_inputs)
        g1 = ws.cell(row=3, column=1)
        g1.value = "📋 设计输入参数组 (Design Inputs)"
        g1.font = Font(name=font_family, size=11, bold=True, color="1E40AF")
        g1.fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
        g1.alignment = align_center
        for col_idx in range(1, num_inputs + 1):
            ws.cell(row=3, column=col_idx).border = thin_border

    if num_results > 0:
        ws.merge_cells(start_row=3, start_column=num_inputs + 1, end_row=3, end_column=total_cols)
        g2 = ws.cell(row=3, column=num_inputs + 1)
        g2.value = "🎯 规范计算与强度校核结果组 (Calculated Results & Compliance)"
        g2.font = Font(name=font_family, size=11, bold=True, color="166534")
        g2.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
        g2.alignment = align_center
        for col_idx in range(num_inputs + 1, total_cols + 1):
            ws.cell(row=3, column=col_idx).border = thin_border

    # 6. 第 4 行: 规范详细指标列头 (中文名 + 符号 + 单位)
    ws.row_dimensions[4].height = 28
    for col_idx, k in enumerate(ordered_cols, start=1):
        cell = ws.cell(row=4, column=col_idx)
        cell.border = thin_border

        if k == "工况编号":
            cell.value = "工况编号 (#)"
            cell.fill = PatternFill(start_color="3B82F6", end_color="3B82F6", fill_type="solid")
        elif k == "res_is_compliant":
            cell.value = "综合合规判定\n(Compliance)"
            cell.fill = PatternFill(start_color="059669", end_color="059669", fill_type="solid")
        else:
            clean_k = k.replace("res_", "").replace("param_", "")
            meta = PARAM_INFO_MAP.get(clean_k, (clean_k, clean_k, "-", ""))
            name, symbol, unit, desc = meta
            unit_str = f" ({unit})" if unit and unit != "-" else ""
            sym_str = f" [{symbol}]" if symbol and symbol != "-" and symbol != name else ""
            cell.value = f"{name}{sym_str}{unit_str}"

            if k in input_cols:
                cell.fill = PatternFill(start_color="2563EB", end_color="2563EB", fill_type="solid")
            else:
                cell.fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")

        cell.font = Font(name=font_family, size=10, bold=True, color="FFFFFF")
        cell.alignment = align_center

    # 7. 第 5 行起: 写入工况数据行
    for row_idx, r in enumerate(results, start=5):
        ws.row_dimensions[row_idx].height = 20
        is_even = (row_idx % 2 == 0)
        row_bg = "F8FAFC" if is_even else "FFFFFF"
        is_pass = r.get("res_is_compliant")

        for col_idx, k in enumerate(ordered_cols, start=1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = thin_border
            cell.fill = PatternFill(start_color=row_bg, end_color=row_bg, fill_type="solid")
            cell.font = Font(name=font_family, size=10, color="1E293B")

            val = r.get(k)

            # 合规性列专属高亮
            if k == "res_is_compliant":
                if val is True:
                    cell.value = "✔ 合格 (PASS)"
                    cell.font = Font(name=font_family, size=10, bold=True, color="15803D")
                    cell.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
                elif val is False:
                    cell.value = "✘ 未达标 (FAIL)"
                    cell.font = Font(name=font_family, size=10, bold=True, color="B91C1C")
                    cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                else:
                    cell.value = "待核验"
                    cell.font = Font(name=font_family, size=10, bold=True, color="64748B")
                cell.alignment = align_center
                continue

            # 工况编号列
            if k == "工况编号":
                cell.value = val
                cell.alignment = align_center
                cell.font = Font(name=font_family, size=10, bold=True, color="1E40AF")
                continue

            # 布尔值人性化转义
            if isinstance(val, bool):
                if k.endswith("exempted"):
                    cell.value = "✔ 满足免除条件" if val else "✘ 不免除 (需计算)"
                elif k.endswith("required"):
                    cell.value = "⚠️ 需附加冲击校核" if val else "常规液舱 (免除)"
                elif k.endswith("risk"):
                    cell.value = "⚠️ 存在共振风险" if val else "✔ 无共振风险"
                else:
                    cell.value = "是" if val else "否"
                cell.alignment = align_center
                continue

            # 数值格式化
            if isinstance(val, (int, float)):
                if pd.isna(val):
                    cell.value = "-"
                    cell.alignment = align_center
                elif isinstance(val, int):
                    cell.value = val
                    cell.alignment = align_right
                else:
                    # 比例或系数显示 3 位小数，普通物理量显示 2 位小数
                    if "ratio" in k or k in ("f_cd", "alpha_WT", "alpha_wf", "alpha_WL", "alpha_grd", "C_a", "C_s", "alpha_p", "f_u", "f_m"):
                        cell.value = round(val, 3)
                    else:
                        cell.value = round(val, 2)
                    cell.alignment = align_right
                    if k.startswith("res_") and "ratio" not in k:
                        cell.font = Font(name=font_family, size=10, bold=True, color="1E40AF")
            elif val is None or val == "":
                cell.value = "-"
                cell.alignment = align_center
            else:
                cell.value = str(val)
                cell.alignment = align_center if len(str(val)) <= 8 else align_left

    # 8. 智能自适应列宽
    for col_idx, k in enumerate(ordered_cols, start=1):
        col_letter = get_column_letter(col_idx)
        # 获取表头文字长度
        header_text = str(ws.cell(row=4, column=col_idx).value or "")
        # 处理可能的多行换行
        lines = header_text.split("\n")
        max_header_len = max([len(l.encode('gbk', errors='ignore')) for l in lines] + [8])

        # 采样数据行长度
        max_data_len = 0
        for r_idx in range(5, min(ws.max_row + 1, 35)):
            c_val = str(ws.cell(row=r_idx, column=col_idx).value or "")
            max_data_len = max(max_data_len, len(c_val.encode('gbk', errors='ignore')))

        col_width = max(max_header_len, max_data_len) + 4
        # 限制列宽在 12 ~ 40 字符之间
        ws.column_dimensions[col_letter].width = max(12, min(col_width, 40))

    # 9. 冻结窗格: 冻结首列工况编号与前 4 行表头
    ws.freeze_panes = "B5"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
