# -*- coding: utf-8 -*-
"""
Business Service for Bow Impact Assessment Module (BowImpact)
Integrates:
1. DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3] Bow Impact Scantling & Pressure Rules
2. Stiffener Plastic Section Modulus Z_pl derivation (DNV Pt.3 Ch.3 Sec.1 [1.4.5])
3. Rich LaTeX-enhanced Markdown Reports with parameter highlights & status tags
4. Professional Word (.docx) Calculation Book Export (Arial / SimSun, Table Grid, complete units and notes)
5. Excel Multi-case Batch Template & Execution Engine
"""
import io
import math
import os
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

# 确保核心算法库可导入
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_MODULE_ROOT = os.path.dirname(_CURRENT_DIR)
_WORKSPACE_ROOT = os.path.dirname(_MODULE_ROOT)
for p in [_MODULE_ROOT, _WORKSPACE_ROOT]:
    if p not in sys.path:
        sys.path.insert(0, p)

from core.engine import ShipCalcEngine
from core.registry import REGISTRY
from core.rules.dnv.special_scantling_rules import (
    calculate_effective_plastic_section_modulus,
    calculate_bulwark_stay_scantling,
    calculate_stiffener_scantling,
    calculate_psm_scantling,
    calculate_psm_section_properties,
)

# 实例化轻量引擎
_ENGINE = ShipCalcEngine()

SUBMODULE_MAP = {
    "pressure": "bow_impact_pressure",
    "bow_impact_pressure": "bow_impact_pressure",
    "plating": "bow_plating_scantling",
    "bow_plating_scantling": "bow_plating_scantling",
    "stiffener": "bow_stiffener_scantling",
    "bow_stiffener_scantling": "bow_stiffener_scantling",
    "psm": "bow_psm_scantling",
    "bow_psm_scantling": "bow_psm_scantling",
}

SUBMODULE_TITLES = {
    "bow_impact_pressure": "艏部外飘砰击压力计算书 (Bow Impact Pressure)",
    "bow_plating_scantling": "艏部外板厚度校核计算书 (Bow Plating Scantling)",
    "bow_stiffener_scantling": "艏部纵骨与撑板校核计算书 (Bow Stiffener & Stay)",
    "bow_psm_scantling": "艏部强框架 PSM 尺寸校核计算书 (Bow PSM Scantling)",
    "pressure": "艏部外飘砰击压力计算书 (Bow Impact Pressure)",
    "plating": "艏部外板厚度校核计算书 (Bow Plating Scantling)",
    "stiffener": "艏部纵骨与撑板校核计算书 (Bow Stiffener & Stay)",
    "psm": "艏部强框架 PSM 尺寸校核计算书 (Bow PSM Scantling)",
}

# =============================================================================
# 全局规范参数与指标元数据字典 (用于 Word 报告与批量对比表的高质量排版与解释)
# 字段格式: (中文名称, 规范符号, 工程单位, 物理定义与规范说明)
# =============================================================================
PARAM_INFO_MAP: Dict[str, Tuple[str, str, str, str]] = {
    # 主尺度与工况
    "L": ("规范计算船长", "L", "m", "DNV 规范计算船长 (垂线间长 L_pp)"),
    "B": ("型宽", "B", "m", "船体型宽 (Moulded Breadth)"),
    "T_sc": ("设计结构吃水", "T_sc", "m", "设计满载结构吃水 (Scantling Draught)"),
    "T_lc": ("营运计算吃水", "T_lc", "m", "校核工况营运吃水 (Operating Draught)"),
    "V": ("服务航速", "V", "kn", "船舶设计服务航速 (Service Speed)"),
    "fr": ("航区折减系数", "f_R", "-", "全球航区 R0=1.0 / 近海 R2=0.8 / 沿海 R3=0.7 / 遮蔽 R4=0.6"),
    "ho": ("垂向计算高度", "h_o", "m", "静水吃水线以上计算点垂向垂直距离"),
    "alpha": ("外板外飘角", "α", "deg", "船体横剖面外板与水平面夹角 (Flare Angle)"),
    "beta": ("水线进入夹角", "β", "deg", "艏部水线切线与中纵剖面夹角 (Entry Angle)"),
    "fbk": ("舭龙骨配置系数", "f_BK", "-", "1.0 设有舭龙骨 / 1.2 未设舭龙骨"),
    "GM": ("初稳性高", "GM", "m", "横稳心高度 (GM ≥ 0.05·B，0为按0.07·B自动估算)"),
    "kr": ("横摇回转半径", "k_r", "m", "横摇惯性半径 (0为按0.39·B自动估算)"),
    "fp_type": ("载荷工况评估系数", "f_ps", "-", "极值海况取 1.0 / 压载水更换取 0.8"),

    # 外板与板格
    "P_FB": ("艏部砰击设计压力", "P_FB", "kN/m²", "艏部外板砰击设计压力 (DNV Pt.3 Ch.4 Sec.5 [2.1])"),
    "member_type": ("构件类型", "-", "-", "side_shell: 舷侧外板 / bulwark: 舷墙板格 (压力折减50%)"),
    "curvature_type": ("板格曲率形态", "-", "-", "Flat plate: 平板格 / Curved plate: 曲面板格"),
    "R_curve": ("曲板曲率半径", "R", "mm", "曲面板格外板局部曲率半径"),
    "b": ("板格短边 / 肋距", "b", "mm", "骨材布置间距或肋距之短边跨距"),
    "a": ("板格长边 / 跨距", "a", "mm", "强支撑构件间板格长边跨距"),
    "ReH": ("钢材屈服极限", "R_eH", "N/mm²", "船体钢材规定标准屈服极限强度"),
    "Cd": ("设计许用应力系数", "C_d", "-", "极限承载许用弯曲应力折减系数 (规范取 1.5)"),
    "t_corr": ("腐蚀裕量", "t_corr", "mm", "DNV 规范规定耐腐蚀补偿增厚"),
    "t_provided_gross": ("实际提供设计毛厚度", "t_act", "mm", "设计图纸实际选用的钢板毛厚度规格"),

    # 骨材与撑板
    "stiffener_type": ("构件形式", "-", "-", "stiffener: 普通外板骨材 / stay: 舷墙撑板"),
    "is_bulwark_stiffener": ("构件类别标识", "-", "-", "false: 普通外板纵骨 / true: 舷墙撑板"),
    "s": ("骨材/撑板间距", "s", "mm", "骨材布置间距或撑板间距"),
    "l_st": ("撑板跨长 / 高度", "l_st", "mm", "舷墙撑板根部至顶部有效受力高度"),
    "l_bdg": ("弯曲有效跨距", "l_bdg", "mm", "主支承之间的有效弯曲受力跨长"),
    "l_shr": ("剪切有效跨距", "l_shr", "mm", "扣除端部加强肘板后的有效剪切受力跨长"),
    "profile_type": ("型材截面类型", "-", "-", "bulb: 球扁钢 / t: 焊接T型 / angle: 角钢 / flat_bar: 扁钢"),
    "h_w": ("腹板高度", "h_w", "mm", "型材腹板高度尺寸"),
    "b_f": ("面板宽度", "b_f", "mm", "翼缘面板宽度 (T型与角钢)"),
    "t_f": ("面板净厚度", "t_f", "mm", "翼缘面板净厚度"),
    "d_shr": ("有效剪切深度", "d_shr", "mm", "型材截面有效抗剪剪切深度"),
    "t_p": ("附连带板净厚度", "t_p", "mm", "骨材相连船体外板有效净厚度"),
    "n_s": ("端部支撑系数", "n_s", "-", "两端连续取 2.0 / 一端连续取 1.0 / 简支取 0.0"),
    "f_pl": ("塑性弯矩系数", "f_pl", "-", "f_pl = 8·(1 + n_s / 2)"),
    "f_shr": ("剪切分布系数", "f_shr", "-", "端部剪力分布系数 (连续支承取 0.70)"),
    "phi_w_deg": ("腹板安装倾角", "φ_w", "deg", "腹板与外板带板夹角 (垂直安装为 90°)"),
    "has_tripping_bracket": ("防倾肘板配置", "-", "-", "是否设置跨中防倾倒肘板 (Tripping Bracket)"),
    "t_wa": ("实际腹板净厚度", "t_wa", "mm", "实际提供的骨材腹板净厚度"),
    "Z_pl_act": ("实际提供塑性模数", "Z_pl,act", "cm³", "实际提供或推导的有效净塑性剖面模数"),
    "Z_act": ("实际提供撑板模数", "Z_act", "cm³", "舷墙撑板实际提供的弹性剖面抵抗矩"),

    # 主要支撑构件 PSM
    "l_1": ("相邻主跨距 1", "l_1", "m", "PSM 一侧相邻主支承构件跨度"),
    "l_2": ("相邻主跨距 2", "l_2", "m", "PSM 另一侧相邻主支承构件跨度"),
    "b_panel": ("板格宽度", "b_panel", "mm", "带板未加筋未支撑宽度"),
    "f_bdg": ("端部弯矩系数", "f_bdg", "-", "端部约束弯矩分布系数 (规范强制下限 >= 10.0)"),
    "t_w_act": ("实际提供腹板净厚", "t_w,act", "mm", "PSM 腹板实际提供净厚度"),
    "b_f": ("PSM面板净宽", "b_f", "mm", "PSM 翼缘面板实际净宽度"),
    "b_p": ("附连带板计算宽度", "b_p", "mm", "DNV 规范有效带板计算宽度"),
    "A_shr_off": ("实际提供剪切面积", "A_shr,off", "cm²", "PSM 实际有效抗剪切截面积"),
    "Z_off": ("实际提供截面模数", "Z_off", "cm³", "PSM 实际抗弯剖面抵抗矩"),

    # PSM 局部屈曲参数 (Sec.3.3.4)
    "h": ("PSM构件高度", "h", "mm", "PSM强构件高度尺寸 (默认与hw一致)"),
    "h_p": ("开孔/缺口高度", "h_p", "mm", "骨材穿过处的开孔或缺口高度尺寸"),
    "phi_s_deg": ("外板外倾夹角", "φ_s", "deg", "舷侧外板与水平面的夹角 (外倾角)"),
    "S_b": ("外板载荷宽度", "S_b", "m", "骨材支撑跨距或外板载荷分担宽度"),
    "a_panel": ("腹板板格长边", "a_panel", "mm", "PSM腹板局部板格长边跨度"),
    "A_ns_x": ("x向防屈曲筋面积", "A_ns,x", "mm²", "沿x轴布置的腹板防屈曲加强筋截面净面积"),
    "A_ns_y": ("y向防屈曲筋面积", "A_ns,y", "mm²", "沿y轴布置的腹板防屈曲加强筋截面净面积"),
}

# 计算结果指标元数据与工程说明生成字典
# 格式: (中文指标名称, 规范符号, 单位, 默认说明/规范依据)
RESULT_INFO_MAP: Dict[str, Tuple[str, str, str, str]] = {
    # 压力模块
    "P_FB": ("艏部砰击设计压力", "P_FB", "kN/m²", "极值砰击设计载荷，依据 DNV Pt.3 Ch.4 Sec.5 [2.1] 求解"),
    "Cw": ("波浪特征系数", "C_W", "-", "依据船长 L 规范分段经验公式计算确定"),
    "C": ("垂向衰减影响系数", "C", "-", "垂向高度衰减截断影响系数 (0.0 ≤ C ≤ 1.0)"),
    "C_raw": ("垂向衰减未截断值", "C_raw", "-", "0.18·(fR·Cw - 0.5·ho) 原始未截断值"),
    "Cf": ("空间外飘影响系数", "C_f", "-", "Cf = 1.5·tan(α_eff)，反映外飘动力挤压抬升效应"),
    "alpha_eff_deg": ("空间合成有效外飘角", "α_eff", "deg", "计入横摇与纵摇姿态耦合后的空间有效外飘角 α_eff = α + γ"),
    "alpha_eff": ("空间合成有效外飘角", "α_eff", "deg", "计入横摇与纵摇姿态耦合后的空间有效外飘角 α_eff = α + γ"),
    "gamma": ("空间运动耦合姿态角", "γ", "deg", "横摇与纵摇空间姿态角 γ = 0.4(θ·cosβ + φ·sinβ)"),
    "theta": ("横摇角特征幅值", "θ", "deg", "DNV Pt.3 Ch.4 Sec.3 [2.1.1] 规范横摇特征角幅值"),
    "T_theta": ("横摇自然固有周期", "T_θ", "s", "横摇固有运动周期 T_θ = 2.3π·kr / √(g·GM)"),
    "phi": ("纵摇角特征幅值", "φ", "deg", "DNV Pt.3 Ch.4 Sec.3 [2.1.2] 规范纵摇特征角幅值"),
    "T_phi": ("纵摇自然固有周期", "T_φ", "s", "纵摇固有运动周期 T_φ = √(2πλ_φ / g)"),
    "Vterm": ("速度与尺度综合项", "V_term", "-", "速度与船长综合项 V_term = (0.4V·sinβ + 0.6√L)²"),
    "GM": ("校核实际采用初稳性高", "GM", "m", "实际计算校验采用初稳心高度 (规范下限 GM ≥ 0.05·B)"),
    "kr": ("校核实际采用横摇半径", "k_r", "m", "实际计算校验采用横摇回转半径 (规范估算 0.39·B)"),
    "fr": ("校核实际采用航区系数", "f_R", "-", "实际计算采用航区折减系数实际取值"),
    "fbk": ("校核实际采用舭龙骨系数", "f_BK", "-", "实际计算采用舭龙骨折减系数实际取值"),
    "fp": ("载荷概率系数", "f_ps", "-", "载荷工况概率评估折减系数"),
    "fp_desc": ("载荷工况评估说明", "-", "-", "DNV 规范载荷情景与工况评定说明"),

    # 外板厚度模块
    "P_pl": ("板格计算设计压力", "P_pl", "kN/m²", "板格实际计算压力 (舷墙按 0.5·P_FB 折减)"),
    "k_a1": ("曲率与长宽比项 1", "k_a1", "-", "平板固定 1.10，曲板为 clamp(1.95·(b/R)^0.25, 1.10, 1.16)"),
    "k_a2": ("长宽比修正项 2", "k_a2", "-", "k_a2 = clamp(b/a, 0.4, 1.0)"),
    "k_a": ("长宽比与曲率综合系数", "k_a", "-", "综合修正系数 k_a = (k_a1 - 0.25·k_a2)²"),
    "R_curve": ("曲板曲率半径", "R", "mm", "曲面板格外板局部曲率半径"),
    "t_net": ("规范要求最小净厚度", "t_net", "mm", "DNV Pt.3 Ch.10 Sec.1 [3.2.1] 抗砰击净厚度要求"),
    "t_gross_req": ("规范要求最小毛厚度", "t_gross,req", "mm", "设计毛厚度要求 t_gross,req = t_net + t_corr"),
    "ratio": ("板厚安全裕量比", "t_act/t_req", "-", "实际毛厚 / 规范要求毛厚 (≥ 1.0 为满足规范)"),
    "is_compliant": ("板厚校核合规判定", "-", "-", "外板毛厚度合规性判定结论"),

    # 骨材与撑板模块
    "is_stay": ("构件受力形态", "-", "-", "true: 舷墙撑板 (悬臂受弯) / false: 外板骨材 (简支/连续)"),
    "P_st": ("撑板设计砰击压力", "P_st", "kN/m²", "舷墙撑板砰击设计压力 (P_st = 0.5·P_FB)"),
    "Z_stay_req": ("撑板要求剖面模数", "Z_stay,req", "cm³", "按悬臂梁根部受弯计算要求截面弹性模数"),
    "t_w_req": ("腹板要求净厚度", "t_w,req", "mm", "抗剪切承载与局部屈曲防止最小净厚度"),
    "t_w_compliant": ("腹板厚度校核判定", "-", "-", "实际腹板净厚度是否达到规范要求"),
    "ratio_tw": ("腹板厚度安全裕量比", "t_wa/t_w,req", "-", "实际腹板净厚 / 要求最小腹板净厚"),
    "Z_pl_req": ("要求塑性截面模数", "Z_pl,req", "cm³", "DNV Pt.3 Ch.10 Sec.1 [3.3.1] 塑性抗弯剖面模数要求"),
    "Z_compliant": ("截面模数校核判定", "-", "-", "实际截面模数是否达到规范要求"),
    "ratio_Z": ("截面模数安全裕量比", "Z_act/Z_req", "-", "实际提供截面模数 / 规范要求截面模数"),
    "Z_pl_calc": ("截面推导有效塑性模数", "Z_pl,calc", "cm³", "由型材截面按 DNV Pt.3 Ch.3 Sec.1 [1.4.5] 理论推导值"),
    "Z_pl_act": ("实际提供塑性模数", "Z_pl,act", "cm³", "设计选用型材实际提供或推导有效塑性模数"),
    "profile_type": ("型材截面类型", "-", "-", "骨材选用型材分类 (球扁钢/焊接T型/角钢/扁钢)"),
    "beta": ("中和轴塑性利用系数", "β", "-", "DNV Pt.3 Ch.3 Sec.1 塑性中和轴位置影响系数"),
    "gamma_stiff": ("抗侧倾几何稳定系数", "γ", "-", "防构件侧倾失稳几何影响折减系数"),
    "h_w_eq": ("腹板等效计算高度", "h_w,eq", "mm", "截面折算腹板等效高度"),
    "b_f_eq": ("面板等效计算宽度", "b_f,eq", "mm", "截面折算面板等效宽度"),
    "t_f_eq": ("面板等效计算厚度", "t_f,eq", "mm", "截面折算面板等效厚度"),
    "A_f_eq": ("面板等效截面积", "A_f,eq", "mm²", "截面折算面板等效截面积"),
    "phi_w_deg": ("腹板安装夹角", "φ_w", "deg", "腹板与外板法向垂直安装角度"),

    # 主要支撑构件 PSM
    "P_PSM": ("PSM 计算砰击载荷", "P_PSM", "kN/m²", "主要支撑构件受力折减 P_PSM = 0.4·P_FB"),
    "S": ("主支撑有效载荷间距", "S", "m", "有效载荷带宽度 S = (l1 + l2) / 2"),
    "t_w_min": ("腹板最小净厚度要求", "t_w,min", "mm", "防止腹板局部失稳最小净厚度 (b_panel/75)·√(ReH/235)"),
    "A_shr_req": ("要求有效剪切面积", "A_shr,req", "cm²", "PSM 剪切承载面积要求 (10·f_shr·P_PSM·S·l_shr) / tau_eH"),
    "A_shr_compliant": ("剪切面积校核判定", "-", "-", "实际有效剪切截面积是否满足规范"),
    "Ashr_compliant": ("剪切面积校核判定", "-", "-", "实际有效剪切截面积是否满足规范"),
    "Z_req": ("要求剖面抵抗矩", "Z_req", "cm³", "PSM 抗弯剖面模数要求 (1000·P_PSM·S·l_bdg²) / (f_bdg·ReH)"),
    "tw_compliant": ("PSM腹板厚度判定", "-", "-", "实际腹板厚度是否达到规范防屈曲要求"),
    "stress_compliant": ("PSM综合应力校核判定", "-", "-", "弯矩与剪力综合应力合规判定结论"),
    "tau_eH": ("材料剪切屈服极限", "τ_eH", "N/mm²", "材料剪切屈服强度 τ_eH = ReH / √3"),
    "sigma_act": ("实际弯曲正应力", "σ_act", "N/mm²", "PSM 实际计算弯曲正应力"),
    "sigma_perm": ("许用弯曲正应力", "σ_perm", "N/mm²", "PSM 许用弯曲正应力"),
    "tau_act": ("实际剪切应力", "τ_act", "N/mm²", "PSM 实际计算剪切应力"),
    "tau_perm": ("许用剪切应力", "τ_perm", "N/mm²", "PSM 许用剪切应力"),
    "A_shr_0": ("基准剪切面积", "A_shr-0", "cm²", "垂直基准截面抗剪面积 (hw + tf + tp)·tw·10⁻²"),
    "buckling_stress_x": ("腹板x向局部屈曲应力", "σ_x", "N/mm²", "PSM腹板沿x向局部板格屈曲压应力 (Sec.3.3.4)"),
    "buckling_stress_y": ("腹板y向局部屈曲应力", "σ_y", "N/mm²", "PSM腹板沿y向局部板格屈曲压应力 (Sec.3.3.4)"),
    "fp_buckling": ("开孔影响折减系数", "f_p", "-", "PSM腹板开孔有效高度折减系数 (h - hp)/h"),
    "notes": ("规范校核详细说明", "-", "-", "DNV 规范计算公式推导与条款评定"),
}


def _resolve_param_meta(key: str, val: Any = None, submodule_key: str = "") -> Tuple[str, str, str, str]:
    """解析输入参数的元数据 (中文名, 符号, 单位, 说明)"""
    # 针对跨长/间距参数，在 PSM 模块或数值较小(<=50)时单位为 m，在普通骨材(>50)时单位为 mm
    if key in ["l_bdg", "l_shr"]:
        if "psm" in submodule_key.lower():
            return ("主构件有效跨长", key, "m", "强支撑主框架构件之间的有效跨长")
        elif val is not None and isinstance(val, (int, float)) and val <= 50.0:
            return ("主构件有效跨长", key, "m", "主支承之间的有效受力跨长")
        else:
            return ("弯曲有效跨距" if key == "l_bdg" else "剪切有效跨距", key, "mm", "主支承之间的有效跨距尺寸")

    if key in ["l_st", "s"] and "psm" in submodule_key.lower():
        return ("跨长/间距", key, "m", "主要构件间距或有效跨长")

    if key in PARAM_INFO_MAP:
        return PARAM_INFO_MAP[key]
    k_clean = key.strip()
    # 尝试模糊匹配单位
    unit = "-"
    k_low = k_clean.lower()
    if k_low.endswith(("_deg", "alpha", "beta", "gamma", "theta", "phi")):
        unit = "deg"
    elif k_low.startswith(("p_", "p_fb", "press")):
        unit = "kN/m²"
    elif any(dim in k_low for dim in ["length", "breadth", "span", "_l", "l_bdg", "l_shr", "l_st"]):
        unit = "m" if ("_m" in k_low or k_clean in ["L", "B", "T_sc", "T_lc", "l_1", "l_2"]) else "mm"
    elif "thickness" in k_low or k_low.startswith("t_") or k_low in ["b", "a", "h_w", "b_f", "t_f", "t_wa"]:
        unit = "mm"
    elif "speed" in k_low or k_clean == "V":
        unit = "kn"
    elif "reh" in k_low or "stress" in k_low:
        unit = "N/mm²"
    elif "ashr" in k_low or "area" in k_low:
        unit = "cm²"
    elif "z_" in k_low or "modulus" in k_low:
        unit = "cm³"

    return (k_clean, k_clean, unit, f"设计输入参数: {k_clean}")


def _resolve_result_meta_and_note(key: str, val: Any) -> Tuple[str, str, str, str]:
    """解析计算结果指标的元数据及生成详尽的工程结论说明 (指标名, 符号, 单位, 结论说明)"""
    clean_k = key.replace("res_", "").strip()
    name, sym, unit, default_desc = RESULT_INFO_MAP.get(clean_k, (clean_k, clean_k, "-", "规范计算分析结果项"))

    # 特殊标识项单独处理
    if clean_k == "is_stay":
        explanation = "按舷墙撑板悬臂梁受弯公式评定 (P_st = 0.5·P_FB)" if val else "按两端支承连续外板骨材抗弯抗剪规范公式评定"
        return ("构件受力形态", "-", "-", explanation)

    # 生成详细严密的工程结论与物理意义说明
    explanation = default_desc
    if isinstance(val, bool):
        explanation = "✔ 满足 DNV 规范安全要求 (COMPLIANT)" if val else "✘ 尺寸不足或超限，不满足规范要求 (DEFICIENT)"
    elif clean_k in ["P_FB", "P_pl", "P_st"]:
        if isinstance(val, (int, float)):
            explanation = f"规范设计砰击载荷为 {val:.2f} kN/m²，严格按 DNV-RU-SHIP 规范推导"
    elif clean_k in ["ratio", "ratio_tw", "ratio_Z"]:
        if isinstance(val, (int, float)):
            explanation = f"安全裕量比为 {val:.3f} ({'满足且留有安全储备' if val >= 1.0 else '不足，需加大构件规格'})"
    elif clean_k in ["C", "C_raw"]:
        if isinstance(val, (int, float)):
            explanation = f"垂向衰减影响系数取值 {val:.3f} (根据静水吃水以上垂向高度 ho 衰减)"
    elif clean_k == "Cw":
        if isinstance(val, (int, float)):
            explanation = f"根据船长分段经验公式求得波浪特征参数 Cw = {val:.3f}"
    elif clean_k in ["theta", "phi", "gamma", "alpha_eff_deg", "alpha_eff"]:
        if isinstance(val, (int, float)):
            explanation = f"空间特征运动角度计算值为 {val:.2f}°，计入横纵摇与空间夹角耦合效应"
    elif clean_k in ["T_theta", "T_phi"]:
        if isinstance(val, (int, float)):
            explanation = f"船舶运动固有周期为 {val:.2f} s，满足耐波性物理特征"
    elif clean_k in ["t_net", "t_gross_req", "t_w_req", "t_w_min"]:
        if isinstance(val, (int, float)):
            explanation = f"规范要求最小板厚尺寸为 {val:.2f} mm"
    elif clean_k in ["Z_pl_req", "Z_stay_req", "Z_req"]:
        if isinstance(val, (int, float)):
            explanation = f"规范要求最小抗弯截面模数为 {val:.2f} cm³"
    elif clean_k == "A_shr_req":
        if isinstance(val, (int, float)):
            explanation = f"规范要求最小抗剪截面积为 {val:.2f} cm²"

    return (name, sym, unit, explanation)


# =============================================================================
# 1. 骨材塑性截面模数自动推导
# =============================================================================
def derive_stiffener_z(data: Any) -> Dict[str, Any]:
    """
    根据输入的截面几何尺寸按 DNV Pt.3 Ch.3 Sec.1 [1.4.5] 计算有效净塑性模数 Z_pl
    """
    l_bdg = data.l_bdg / 1000.0 if data.l_bdg > 50.0 else data.l_bdg
    z_val, geom = calculate_effective_plastic_section_modulus(
        h_w=float(data.h_w),
        t_w=float(data.t_wa),
        t_p=float(data.t_p),
        l_bdg=float(l_bdg),
        profile_type=str(data.profile_type),
        b_f=float(data.b_f) if data.b_f is not None else None,
        t_f=float(data.t_f) if data.t_f is not None else None,
        phi_w_deg=float(data.phi_w_deg),
    )
    return {
        "Z_pl": round(z_val, 2),
        "details": geom
    }


# =============================================================================
# 2. Markdown 规范计算报告生成
# =============================================================================
def generate_pressure_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成艏部外飘砰击压力 Markdown 规范计算报告 (严格基于 DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1] 真实公式与结果)"""
    p_fb = res.get("P_FB", 0.0)
    cw = res.get("Cw", 0.0)
    c_val = res.get("C", 0.0)
    c_raw = res.get("C_raw", 0.0)
    cf_val = res.get("Cf", 0.0)
    gamma = res.get("gamma", 0.0)
    theta = res.get("theta", 0.0)
    phi = res.get("phi", 0.0)
    t_theta = res.get("T_theta", 0.0)
    t_phi = res.get("T_phi", 0.0)
    vterm = res.get("Vterm", 0.0)
    alpha_eff = res.get("alpha_eff_deg", res.get("alpha_eff", 0.0))
    gm_val = res.get("GM", params.get("GM", 0.0))
    kr_val = res.get("kr", params.get("kr", 0.0))
    fr_val = res.get("fr", params.get("fr", 1.0))
    fbk_val = res.get("fbk", params.get("fbk", 1.0))
    fp_val = res.get("fp", 1.0)
    fp_desc = res.get("fp_desc", "极值海况 (fps = 1.0)")

    md = f"""### 艏部外飘砰击设计压力计算书 (Bow Impact Pressure Assessment)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1] / Pt.3 Ch.10 Sec.1 [3.1]**  
> 评定状态: <span class="tag-pass">✔ 计算完成 (CALCULATED)</span>

---

#### 一、计算依据与设计压力判定

$$P_{{FB}} = C \\cdot (2.2 + C_f) \\cdot V_{{term}} = {p_fb:.2f}\\text{{ kN/m}}^2$$

- **艏部砰击设计压力 $P_{{FB}}$**: <span class="param-blue">**{p_fb:.2f} kN/m²**</span>
- **垂向高度衰减系数 $C$**: <span class="param-blue">**{c_val:.3f}**</span> (计算未截断值 $C_{{raw}} = {c_raw:.3f}$)
- **外飘影响系数 $C_f$**: <span class="param-blue">**{cf_val:.3f}**</span> (合成有效外飘角 $\\alpha_{{eff}} = {alpha_eff:.2f}^\\circ$)
- **速度与尺度综合项 $V_{{term}}$**: <span class="param-blue">**{vterm:.2f}**</span>

---

#### 二、设计输入参数表

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 规范船长 | $L$ | `{params.get('L', '-')}` | m |
| 型宽 | $B$ | `{params.get('B', '-')}` | m |
| 结构吃水 | $T_{{sc}}$ | `{params.get('T_sc', '-')}` | m |
| 营运吃水 | $T_{{lc}}$ | `{params.get('T_lc', '-')}` | m |
| 服务航速 | $V$ | `{params.get('V', '-')}` | kn |
| 航区折减系数 | $f_R$ | `{fr_val}` | R0: 1.0 ~ RE: 0.5 |
| 垂向计算距离 | $h_o$ | `{params.get('ho', '-')}` | m (高于结构吃水水线) |
| 外板外飘角 | $\\alpha$ | `{params.get('alpha', '-')}` | deg |
| 水线进入夹角 | $\\beta$ | `{params.get('beta', '-')}` | deg |
| 舭龙骨配置系数 | $f_{{BK}}$ | `{fbk_val}` | 1.0: 设有舭龙骨 / 1.2: 未设 |
| 初稳性高 | $GM$ | `{gm_val}` | m |
| 横摇回转半径 | $k_r$ | `{kr_val}` | m |
| 载荷工况系数 | $f_{{ps}}$ | `{fp_val}` | {fp_desc} |

---

#### 三、计算公式与公式中关键参数取值表

根据 DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1]，艏部外飘砰击压力核心计算公式为：

$$P_{{FB}} = C \\cdot (2.2 + C_f) \\cdot (0.4 V \\sin\\beta + 0.6 \\sqrt{{L}})^2$$

各项规范计算公式与公式中关键控制参数取值如下：

| 关键参数名称 | 符号 | 计算取值 | 规范公式与物理定义 |
| :--- | :--- | :--- | :--- |
| 波浪系数 | $C_W$ | `{cw:.3f}` | 根据船长 $L$ 规范分段公式计算 |
| 垂向衰减影响系数 | $C$ | `{c_val:.3f}` | $C = \\max(0.0, \\min(1.0, 0.18(f_R \\cdot C_W - 0.5 h_o)))$ (计算值: `{c_raw:.3f}`) |
| 横摇自然周期 | $T_\\theta$ | `{t_theta:.2f} s` | $T_\\theta = \\frac{{2.3 \\pi k_r}}{{\\sqrt{{g \\cdot GM}}}}$ (横摇运动固有周期) |
| 横摇角幅值 | $\\theta$ | `{theta:.2f}°` | $\\theta = \\max\\left(0, \\frac{{9000 (1.4 - 0.035 T_\\theta) f_{{ps}} f_{{BK}}}}{{(1.15 B + 55) \\pi}}\\right)$ |
| 纵摇自然周期 | $T_\\phi$ | `{t_phi:.2f} s` | $\\lambda_\\phi = 0.6(1 + f_T)L, \\quad T_\\phi = \\sqrt{{\\frac{{2\\pi \\lambda_\\phi}}{{g}}}}$ |
| 纵摇角幅值 | $\\phi$ | `{phi:.2f}°` | $\\phi = \\min\\left(20 f_R, 920 f_{{ps}} L^{{-0.84}} [1 + (2.57/\\sqrt{{gL}})^{{1.2}}]\\right)$ |
| 运动姿态耦合角 | $\\gamma$ | `{gamma:.2f}°` | $\\gamma = 0.4(\\theta \\cos\\beta + \\phi \\sin\\beta)$ (横纵摇运动姿态耦合角) |
| 合成有效外飘角 | $\\alpha_{{eff}}$ | `{alpha_eff:.2f}°` | $\\alpha_{{eff}} = \\alpha + \\gamma$ (计入运动姿态后空间有效外飘角) |
| 外飘影响系数 | $C_f$ | `{cf_val:.3f}` | $C_f = \\max(0.0, \\min(10.0, 1.5 \\tan\\alpha_{{eff}}))$ |
| 速度与尺度综合项 | $V_{{term}}$ | `{vterm:.2f}` | $V_{{term}} = (0.4 V \\sin\\beta + 0.6 \\sqrt{{L}})^2$ |
| 艏部砰击设计压力 | $P_{{FB}}$ | `{p_fb:.2f} kN/m²` | $P_{{FB}} = C \\cdot (2.2 + C_f) \\cdot V_{{term}}$ (极值砰击载荷设计值) |

> **计算说明**: 本计算严格按 DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1] 与 Pt.3 Ch.10 Sec.1 [3.1] 真实规范公式推导，计算得到的 $P_{{FB}}$ 可一键同步至外板厚度、骨材模数及强框架 PSM 构件校核模块。
"""
    return md


def generate_plating_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成艏部外板厚度规范校核 Markdown 报告 (严格遵守 DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.2.1] 真实算法)"""
    is_compliant = res.get("is_compliant", True)
    status_tag = '<span class="tag-pass">✔ 校核合格 (COMPLIANT)</span>' if is_compliant else '<span class="tag-fail">✘ 尺寸不足 (DEFICIENT)</span>'
    t_net = res.get("t_net", 0.0)
    t_gross_req = res.get("t_gross_req", 0.0)
    t_prov = res.get("t_provided_gross", params.get("t_provided_gross", 0.0))
    ratio = res.get("ratio", (t_prov / t_gross_req if t_gross_req > 0 else 1.0))

    mem_type = params.get("member_type", "side_shell")
    mem_name = "舷侧外板 / 船底外板 (P_pl = P_FB)" if mem_type == "side_shell" else "舷墙板格 Bulwark (P_pl = 0.5·P_FB)"
    curv_type = params.get("curvature_type", "Flat plate")
    is_curved = "curv" in str(curv_type).lower() or "曲" in str(curv_type)

    b = float(params.get("b", 700.0))
    a = float(params.get("a", 2400.0))
    r_val = float(params.get("R_curve", params.get("R", 2500.0)))

    ka = res.get("k_a", 1.0)
    ka1 = res.get("k_a1", 1.10)
    ka2 = res.get("k_a2", min(1.0, max(0.4, b / a if a > 0 else 0.4)))

    if is_curved:
        ka1_desc = f"$k_{{a1}} = \\min\\left(1.16, \\max\\left(1.10, 1.95 \\cdot (b / R)^{{0.25}}\\right)\\right) = {ka1:.4f}$ (曲板局部修正，曲率半径 $R = {r_val:.1f}\\text{{ mm}}$)"
        curv_row = f"| 曲板曲率半径 | $R$ | `{r_val:.1f}` | mm |\n"
    else:
        ka1_desc = f"$k_{{a1}} = 1.1000$ (平板格标准规定常数)"
        curv_row = ""

    md = f"""### 艏部外板砰击强度规范计算书 (Bow Plating Assessment)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.2]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **规范要求最小净厚度 $t_{{net}}$**: <span class="param-blue">**{t_net:.2f} mm**</span>
- **规范要求最小毛厚度 $t_{{gross,req}}$**: <span class="param-blue">**{t_gross_req:.2f} mm**</span> (腐蚀裕量 $t_{{corr}} = {params.get('t_corr', 1.5):.1f}\\text{{ mm}}$)
- **实际提供设计毛厚度 $t_{{act}}$**: <span class="param-{'blue' if is_compliant else 'red'}">**{t_prov:.2f} mm**</span>
- **板厚安全裕量比 ($t_{{act}} / t_{{gross,req}}$)**: **{ratio:.3f}** ({'满足规范要求' if is_compliant else '不足，需加厚'})

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 构件类型 | - | `{mem_name}` | 构件受力类型 |
| 板格形态 | - | `{curv_type}` | 平板 / 曲面板 |
{curv_row}| 艏部砰击压力 | $P_{{FB}}$ | `{params.get('P_FB', 0.0):.2f}` | $\\text{{kN/m}}^2$ |
| 计算设计压力 | $P_{{pl}}$ | `{res.get('P_pl', params.get('P_FB', 0.0)):.2f}` | $\\text{{kN/m}}^2$ (有效受载压力) |
| 板格短边 / 肋距 | $b$ | `{b:.1f}` | mm |
| 板格长边 / 跨长 | $a$ | `{a:.1f}` | mm |
| 钢材屈服极限 | $R_{{eH}}$ | `{params.get('ReH', 235.0):.1f}` | $\\text{{N/mm}}^2$ |
| 设计许用应力系数 | $C_d$ | `{params.get('Cd', 1.5):.2f}` | 规范系数 (默认 1.5) |

---

#### 三、规范公式与尺寸校核表

根据 DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.2.1]，外板最小净厚度计算公式为：

$$t_{{net}} = 0.0158 \\cdot k_a \\cdot b \\cdot \\sqrt{{\\frac{{P_{{pl}}}}{{C_d \\cdot R_{{eH}}}}}}$$

其中长宽比与曲率综合修正系数 $k_a$ 计算准则：
$$k_a = (k_{{a1}} - 0.25 \\cdot k_{{a2}})^2 = ({ka1:.4f} - 0.25 \\times {ka2:.4f})^2 = {ka:.4f}$$
- 长宽比修正项: $k_{{a2}} = \\text{{clamp}}(b/a, 0.4, 1.0) = {ka2:.4f}$
- 曲率修正项: {ka1_desc}

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 结论判定 |
| :--- | :--- | :--- | :--- | :--- |
| 外板净厚度 $t_{{net}}$ | `{t_net:.2f} mm` | `{t_prov - params.get('t_corr', 1.5):.2f} mm` | `{ratio:.3f}` | {'<span class="tag-pass">PASS</span>' if is_compliant else '<span class="tag-fail">FAIL</span>'} |
| 外板毛厚度 $t_{{gross}}$ | `{t_gross_req:.2f} mm` | `{t_prov:.2f} mm` | `{ratio:.3f}` | {'<span class="tag-pass">PASS</span>' if is_compliant else '<span class="tag-fail">FAIL</span>'} |
"""
    return md


def generate_stiffener_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成艏部纵骨或舷墙撑板规范计算报告 (Markdown)"""
    is_stay = res.get("is_stay", False) or params.get("stiffener_type") == "stay" or params.get("is_bulwark_stiffener", False)

    if is_stay:
        z_compliant = res.get("Z_compliant", True)
        status_tag = '<span class="tag-pass">✔ 撑板模数合格 (PASS)</span>' if z_compliant else '<span class="tag-fail">✘ 撑板模数不足 (FAIL)</span>'
        p_fb = float(params.get("P_FB", 220.0))
        p_st = res.get("P_st", 0.5 * p_fb)
        s = float(params.get("s", 1.5))
        s_m = s / 1000.0 if s > 10.0 else s
        lst = float(params.get("l_st", params.get("l_bdg", 1.2)))
        lst_m = lst / 1000.0 if lst > 50.0 else lst
        reh = float(params.get("ReH", 235.0))
        z_req = res.get("Z_stay_req", res.get("Z_pl_req", 0.0)) or 0.0
        z_act = res.get("Z_act") or params.get("Z_act") or params.get("Z_pl_act")
        ratio_z = res.get("ratio_Z")
        if ratio_z is None:
            ratio_z = (float(z_act) / z_req) if (z_act and z_req > 0) else 1.0

        md = f"""### 舷墙撑板 (Bulwark Stay) 截面模数规范计算书

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.3.2] / Sec.1 [3.2.2]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **基础砰击压力 $P_{{FB}}$**: `{p_fb:.2f} kN/m²`
- **撑板设计砰击压力 $P_{{st}} = 0.5 \\cdot P_{{FB}}$**: <span class="param-blue">**{p_st:.2f} kN/m²**</span>
- **根部规范要求剖面模数 $Z_{{stay,req}}$**: <span class="param-blue">**{z_req:.2f} cm³**</span>
- **实际提供截面剖面模数 $Z_{{act}}$**: <span class="param-{'blue' if z_compliant else 'red'}">**{z_act if z_act else '-'} cm³**</span>
- **安全裕量比 ($Z_{{act}} / Z_{{stay,req}}$)**: **{ratio_z:.3f}** ({'满足规范要求' if z_compliant else '不足，需加大撑板截面'})

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 构件形式 | - | `舷墙撑板 (Bulwark Stay)` | 悬臂受力结构 |
| 撑板间距 | $s$ | `{s_m:.2f}` | m |
| 撑板跨距 / 高度 | $l_{{st}}$ | `{lst_m:.2f}` | m |
| 钢材屈服极限 | $R_{{eH}}$ | `{reh:.1f}` | $\\text{{N/mm}}^2$ |
| 实际提供截面模数 | $Z_{{act}}$ | `{z_act if z_act else '-'}` | $\\text{{cm}}^3$ |

---

#### 三、计算公式与规范要求

根据 DNV Pt.3 Ch.10 Sec.1 [3.3.2]，舷墙撑板受外飘拍击载荷折减后按悬臂梁受力，其根部截面模数计算公式为：

$$P_{{st}} = 0.5 \\cdot P_{{FB}} = {p_st:.2f}\\text{{ kN/m}}^2$$

$$Z_{{stay,req}} = \\frac{{1000 \\cdot P_{{st}} \\cdot s \\cdot l_{{st}}^2}}{{6 \\cdot R_{{eH}}}} = {z_req:.2f}\\text{{ cm}}^3$$

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 评定结果 |
| :--- | :--- | :--- | :--- | :--- |
| 撑板根部截面模数 $Z$ | `{z_req:.2f} cm³` | `{z_act if z_act else '-'} cm³` | `{ratio_z:.3f}` | {'<span class="tag-pass">PASS</span>' if z_compliant else '<span class="tag-fail">FAIL</span>'} |
"""
        return md

    # 常规外板骨材
    tw_comp = res.get("t_w_compliant", True)
    z_comp = res.get("Z_compliant", True)
    all_pass = (tw_comp is not False) and (z_comp is not False)
    status_tag = '<span class="tag-pass">✔ 骨材腹板厚度与塑性模数全合格 (PASS)</span>' if all_pass else '<span class="tag-fail">✘ 骨材存在不合格项 (FAIL)</span>'

    tw_req = res.get("t_w_req", 0.0) or 0.0
    tw_act = res.get("t_wa") or params.get("t_wa") or 0.0
    ratio_tw = res.get("ratio_tw")
    if ratio_tw is None:
        ratio_tw = (float(tw_act) / float(tw_req)) if float(tw_req) > 0 else 1.0

    z_pl_req = res.get("Z_pl_req", 0.0) or 0.0
    z_pl_act = res.get("Z_pl_act") or params.get("Z_pl_act") or 0.0
    ratio_z = res.get("ratio_Z")
    if ratio_z is None:
        ratio_z = (float(z_pl_act) / float(z_pl_req)) if (z_pl_act and float(z_pl_req) > 0) else 1.0

    ns_val = params.get("n_s", 2.0)
    fpl_val = params.get("f_pl", 8.0 * (1.0 + float(ns_val) / 2.0))

    md = f"""### 艏部外板骨材 (Shell Stiffener) 尺寸与塑性模数规范计算书

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.3.1] / Pt.3 Ch.3 Sec.1 [1.4.5]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **腹板要求净厚度 $t_{{w,req}}$**: <span class="param-blue">**{tw_req:.2f} mm**</span> vs 实际提供 $t_{{wa}}$: <span class="param-{'blue' if tw_comp else 'red'}">**{tw_act:.2f} mm**</span> ({'✔ 合格' if tw_comp else '✘ 不足'})
- **有效塑性截面模数要求 $Z_{{pl,req}}$**: <span class="param-blue">**{z_pl_req:.2f} cm³**</span> vs 实际提供 $Z_{{pl,act}}$: <span class="param-{'blue' if z_comp else 'red'}">**{z_pl_act if z_pl_act else '-'} cm³**</span> ({'✔ 合格' if z_comp else '✘ 不足'})
- **腹板安全裕量比**: **{ratio_tw:.3f}**  |  **模数安全裕量比**: **{ratio_z:.3f}**

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 构件形式 | - | `普通外板骨材 (Shell Stiffener)` | 承受砰击弯曲与剪切 |
| 型材类型 | - | `{params.get('profile_type', 'bulb')}` | bulb / t / angle / flat_bar |
| 砰击压力 | $P_{{FB}}$ | `{params.get('P_FB', 220.0):.2f}` | $\\text{{kN/m}}^2$ |
| 骨材间距 | $s$ | `{params.get('s', 600.0)}` | mm |
| 弯曲有效跨长 | $l_{{bdg}}$ | `{params.get('l_bdg', 2400.0)}` | mm |
| 剪切有效跨长 | $l_{{shr}}$ | `{params.get('l_shr', 2000.0)}` | mm |
| 腹板高度 | $h_w$ | `{params.get('h_w', 200.0)}` | mm |
| 带板厚度 | $t_p$ | `{params.get('t_p', 12.0)}` | mm |
| 端部支撑系数 | $n_s$ | `{ns_val}` | 两端连续取 2.0，一端取 1.0，简支取 0.0 |
| 塑性弯矩系数 | $f_{{pl}}$ | `{fpl_val}` | $f_{{pl}} = 8 \\cdot (1 + n_s / 2)$ |
| 剪切分布系数 | $f_{{shr}}$ | `{params.get('f_shr', 0.7)}` | 连续支承取 0.7 |
| 钢材屈服极限 | $R_{{eH}}$ | `{params.get('ReH', 235.0)}` | $\\text{{N/mm}}^2$ |

---

#### 三、计算公式与详细校核表

根据 DNV Pt.3 Ch.10 Sec.1 [3.3.1]，砰击骨材腹板厚度与有效塑性模数要求为：

$$t_{{w,net}} = \\frac{{f_{{shr}} \\cdot P_{{FB}} \\cdot s \\cdot l_{{shr}}}}{{d_{{shr}} \\cdot \\tau_{{eH}}}} = {tw_req:.2f}\\text{{ mm}}$$

$$Z_{{pl,req}} = \\frac{{1000 \\cdot P_{{FB}} \\cdot s \\cdot l_{{bdg}}^2}}{{f_{{pl}} \\cdot R_{{eH}}}} + \\Delta Z_{{pl,shear}} = {z_pl_req:.2f}\\text{{ cm}}^3$$

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 判定结论 |
| :--- | :--- | :--- | :--- | :--- |
| 腹板净厚度 $t_w$ | `{tw_req:.2f} mm` | `{tw_act:.2f} mm` | `{ratio_tw:.3f}` | {'<span class="tag-pass">PASS</span>' if tw_comp else '<span class="tag-fail">FAIL</span>'} |
| 有效塑性模数 $Z_{{pl}}$ | `{z_pl_req:.2f} cm³` | `{z_pl_act if z_pl_act else '-'} cm³` | `{ratio_z:.3f}` | {'<span class="tag-pass">PASS</span>' if z_comp else '<span class="tag-fail">FAIL</span>'} |
"""
    return md


def generate_psm_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成艏部强框架 PSM Markdown 规范计算报告 (集成尺寸要求、截面性质与局部屈曲应力校核)"""
    tw_comp = res.get("tw_compliant", res.get("t_w_compliant", True))
    ashr_comp = res.get("Ashr_compliant", res.get("A_shr_compliant", True))
    z_comp = res.get("stress_compliant", res.get("Z_compliant", True))
    all_pass = (tw_comp is not False) and (ashr_comp is not False) and (z_comp is not False)
    status_tag = '<span class="tag-pass">✔ 强框架尺寸与应力全合格 (PASS)</span>' if all_pass else '<span class="tag-fail">✘ 强框架存在超限项 (FAIL)</span>'

    tw_req = float(res.get("t_w_min") or res.get("t_w_req") or 0.0)
    tw_act_val = float(res.get("t_w_act") or params.get("t_w_act") or 0.0)
    ashr_req = float(res.get("A_shr_req") or 0.0)
    ashr_act_val = float(res.get("A_shr_off") or params.get("A_shr_off") or 0.0)
    ashr_0_val = float(res.get("A_shr_0") or ashr_act_val or 0.0)
    z_req = float(res.get("Z_req") or 0.0)
    z_act_val = float(res.get("Z_off") or params.get("Z_off") or 0.0)

    hw = float(res.get("h_w") or params.get("h_w") or 800.0)
    bf = float(res.get("b_f") or params.get("b_f") or 250.0)
    tf = float(res.get("t_f") or params.get("t_f") or 15.0)
    tp = float(res.get("t_p") or params.get("t_p") or 16.0)
    phiw = float(res.get("phi_w_deg") or params.get("phi_w_deg") or 90.0)
    bp = float(res.get("b_p") or params.get("b_p") or 800.0)
    z_na = res.get("z_NA")
    iy_cm4 = res.get("Iy_cm4")
    z_off_calc = res.get("Z_off_calc")

    # 局部屈曲参数
    h_buckle = float(res.get("h_buckling") if res.get("h_buckling") is not None else (params.get("h") or hw))
    hp_buckle = float(res.get("hp_buckling") if res.get("hp_buckling") is not None else (params.get("h_p") if params.get("h_p") is not None else 0.0))
    phis_buckle = float(res.get("phi_s_deg") if res.get("phi_s_deg") is not None else (params.get("phi_s_deg") or 45.0))
    sb_buckle = float(res.get("S_b") if res.get("S_b") is not None else (params.get("S_b") or 0.6))
    apan_buckle = float(res.get("a_panel") if res.get("a_panel") is not None else (params.get("a_panel") or 1200.0))
    bpan_buckle = float(res.get("b_panel") if res.get("b_panel") is not None else (params.get("b_panel") or 800.0))
    ansx_buckle = float(res.get("A_ns_x") if res.get("A_ns_x") is not None else (params.get("A_ns_x") or 0.0))
    ansy_buckle = float(res.get("A_ns_y") if res.get("A_ns_y") is not None else (params.get("A_ns_y") or 0.0))

    tw_buckle = tw_act_val if tw_act_val > 0 else tw_req

    sig_x = res.get("buckling_stress_x")
    sig_y = res.get("buckling_stress_y")
    fp_val = res.get("fp_buckling")
    if fp_val is None and h_buckle > 0:
        fp_val = max(0.0, (h_buckle - hp_buckle) / h_buckle)
    sigma_act = res.get("sigma_act")
    tau_act = res.get("tau_act")
    tau_perm = res.get("tau_perm", round(float(params.get("ReH", 235.0)) / math.sqrt(3.0), 2))

    p_fb = float(params.get("P_FB", 220.0))
    p_psm = 0.4 * p_fb
    l1 = float(params.get("l_1", 3.0))
    l2 = float(params.get("l_2", 3.0))
    s_psm = (l1 + l2) / 2.0

    ratio_tw = (tw_act_val / tw_req) if tw_req > 0 and tw_act_val > 0 else 1.0
    ratio_ashr = (ashr_act_val / ashr_req) if ashr_req > 0 and ashr_act_val > 0 else 1.0
    ratio_z = (z_act_val / z_req) if z_req > 0 and z_act_val > 0 else 1.0

    tau_row_md = ""
    if tau_act is not None:
        tau_tag = '<span class="tag-pass">PASS</span>' if tau_act <= tau_perm else '<span class="tag-fail">FAIL</span>'
        tau_ratio = (tau_perm / tau_act) if tau_act > 0 else 1.0
        tau_row_md = f"| 腹板剪应力 $\\tau$ | `{tau_perm:.2f} N/mm²` | `{tau_act:.2f} N/mm²` | `{tau_ratio:.3f}` | {tau_tag} |\n"

    reh_val = float(params.get("ReH", 235.0))
    sigma_row_md = ""
    if sigma_act is not None:
        sig_tag = '<span class="tag-pass">PASS</span>' if sigma_act <= reh_val else '<span class="tag-fail">FAIL</span>'
        sig_ratio = (reh_val / sigma_act) if sigma_act > 0 else 1.0
        sigma_row_md = f"| 面板弯曲压应力 $\\sigma$ | `{reh_val:.2f} N/mm²` | `{sigma_act:.2f} N/mm²` | `{sig_ratio:.3f}` | {sig_tag} |\n"

    buckle_section_md = ""
    if sig_x is not None and sig_y is not None:
        fp_display = fp_val if fp_val is not None else 1.0
        buckle_section_md = f"""
#### 四、腹板板格局部屈曲应力校核 (DNV Pt.3 Ch.10 Sec.1 [3.3.4])

开孔折减系数与局部板格压应力计算公式为：

$$f_p = \\frac{{(h - h_p)}}{{h}} = \\frac{{{h_buckle:.1f} - {hp_buckle:.1f}}}{{{h_buckle:.1f}}} = {fp_display:.4f}$$

$$\\sigma_x = \\frac{{f_p \\cdot \\sin\\varphi_s \\cdot P_{{PSM}} \\cdot S_b}}{{\\sin\\varphi_w \\cdot \\left(t_w + \\frac{{A_{{ns,x}}}}{{b_{{panel}}}}\\right)}} = \\frac{{{fp_display:.4f} \\cdot \\sin({phis_buckle:.1f}^\\circ) \\cdot {p_psm:.2f} \\cdot {sb_buckle:.2f}}}{{\\sin({phiw:.1f}^\\circ) \\cdot \\left({tw_buckle:.1f} + \\frac{{{ansx_buckle:.1f}}}{{{bpan_buckle:.0f}}}\\right)}} = {sig_x:.3f}\\text{{ N/mm}}^2$$

$$\\sigma_y = \\frac{{f_p \\cdot \\cos\\varphi_s \\cdot P_{{PSM}} \\cdot S_b}}{{\\sin\\varphi_w \\cdot \\left(t_w + \\frac{{A_{{ns,y}}}}{{a_{{panel}}}}\\right)}} = \\frac{{{fp_display:.4f} \\cdot \\cos({phis_buckle:.1f}^\\circ) \\cdot {p_psm:.2f} \\cdot {sb_buckle:.2f}}}{{\\sin({phiw:.1f}^\\circ) \\cdot \\left({tw_buckle:.1f} + \\frac{{{ansy_buckle:.1f}}}{{{apan_buckle:.0f}}}\\right)}} = {sig_y:.3f}\\text{{ N/mm}}^2$$

- **外板外倾角 $\\varphi_s$**: `{phis_buckle:.1f}°` | **腹板夹角 $\\varphi_w$**: `{phiw:.1f}°`
- **外板载荷宽度 $S_b$**: `{sb_buckle:.2f} m` | **板格尺寸**: `{apan_buckle:.0f} mm × {bpan_buckle:.0f} mm`
- **局部屈曲压应力 $\\sigma_x$ (垂直骨材向)**: <span class="param-blue">**{sig_x:.3f} N/mm²**</span>
- **局部屈曲压应力 $\\sigma_y$ (平行骨材向)**: <span class="param-blue">**{sig_y:.3f} N/mm²**</span>
"""

    md = f"""### 艏部强框架 (PSM) 尺寸、截面应力与局部屈曲规范计算书

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.4] / Pt.3 Ch.3 Sec.6 Table 1 / Sec.7 [1.4.6]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **PSM 设计砰击压力 $P_{{PSM}} = 0.4 \\cdot P_{{FB}}$**: <span class="param-blue">**{p_psm:.2f} kN/m²**</span> (有效承载带宽度 $S = {s_psm:.2f}\\text{{ m}}$)
- **腹板最小净厚度要求 $t_{{w,min}}$**: <span class="param-blue">**{tw_req:.2f} mm**</span> vs 实际提供: <span class="param-{'blue' if tw_comp else 'red'}">**{tw_act_val:.2f} mm**</span> (裕量比: **{ratio_tw:.3f}**)
- **剪切面积要求 $A_{{shr,req}}$**: <span class="param-blue">**{ashr_req:.2f} cm²**</span> vs 实际有效: <span class="param-{'blue' if ashr_comp else 'red'}">**{ashr_act_val:.2f} cm²**</span> (基准截面 $A_{{shr-0}} = {ashr_0_val:.2f}\\text{{ cm}}^2$)
- **剖面模数要求 $Z_{{req}}$**: <span class="param-blue">**{z_req:.2f} cm³**</span> vs 实际提供: <span class="param-{'blue' if z_comp else 'red'}">**{z_act_val:.2f} cm³**</span> (裕量比: **{ratio_z:.3f}**)

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 艏部砰击压力 | $P_{{FB}}$ | `{p_fb:.2f}` | $\\text{{kN/m}}^2$ |
| 框架有效弯曲跨距 | $l_{{bdg}}$ | `{params.get('l_bdg', 3.0)}` | m |
| 框架有效剪切跨距 | $l_{{shr}}$ | `{params.get('l_shr', 3.0)}` | m |
| 相邻主支撑跨距 $l_1, l_2$ | $l_1, l_2$ | `{l1}, {l2}` | m (有效载荷带宽度 $S = {s_psm:.2f}\\text{{ m}}$) |
| 板格宽度 | $b_{{panel}}$ | `{bpan_buckle:.1f}` | mm (防局部失稳计算) |
| 弯矩系数 | $f_{{bdg}}$ | `{params.get('f_bdg', 12.0)}` | 连续支承取 12.0，简支取 10.0 (强制下限 ≥ 10) |
| 剪力系数 | $f_{{shr}}$ | `{params.get('f_shr', 0.5)}` | 通常取 0.50 |
| 钢材屈服极限 | $R_{{eH}}$ | `{params.get('ReH', 235.0)}` | $\\text{{N/mm}}^2$ |
| 腹板设计高度 | $h_w$ | `{hw:.1f}` | mm (型材腹板高度) |
| 腹板实际净厚度 | $t_{{w,act}}$ | `{tw_act_val:.1f}` | mm |
| 面板设计净宽 | $b_f$ | `{bf:.1f}` | mm (翼缘面板净宽度) |
| 面板实际净厚度 | $t_f$ | `{tf:.1f}` | mm (翼缘面板净厚度) |
| 附连带板计算宽度 | $b_p$ | `{bp:.1f}` | mm (DNV 规范有效带板计算宽度) |
| 带板净厚度 | $t_p$ | `{tp:.1f}` | mm (相连船体外板有效净厚度) |
| 腹板倾斜角 | $\\varphi_w$ | `{phiw:.1f}` | deg (垂直为 90°，倾斜时抗剪折减) |
| PSM高度 / 开孔高度 | $h, h_p$ | `{h_buckle:.1f}, {hp_buckle:.1f}` | mm (开孔折减系数 $f_p = {fp_val:.4f}$) |
| 外板外倾角 | $\\varphi_s$ | `{phis_buckle:.1f}` | deg (局部屈曲外板法向分力) |
| 外板载荷宽度 | $S_b$ | `{sb_buckle:.2f}` | m (骨材间距/载荷分担宽度) |
| 腹板板格长边 | $a_{{panel}}$ | `{apan_buckle:.1f}` | mm (局部板格受压跨距) |
| 防屈曲加强筋面积 | $A_{{ns,x}}, A_{{ns,y}}$ | `{ansx_buckle:.1f}, {ansy_buckle:.1f}` | $\\text{{mm}}^2$ (x向与y向加强筋净截面积) |

---

#### 三、构件尺寸与截面强度校核表

根据 DNV Pt.3 Ch.10 Sec.1 [3.4] 与 Ch.3 Sec.7 [1.4.6]，主要支撑构件尺寸要求为：

$$t_{{w,min}} = \\frac{{b_{{panel}}}}{{75}} \\cdot \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = {tw_req:.2f}\\text{{ mm}}$$

$$A_{{shr,req}} = \\frac{{10 \\cdot f_{{shr}} \\cdot P_{{PSM}} \\cdot S \\cdot l_{{shr}}}}{{\\tau_{{eH}}}} = {ashr_req:.2f}\\text{{ cm}}^2$$

$$Z_{{req}} = \\frac{{1000 \\cdot P_{{PSM}} \\cdot S \\cdot l_{{bdg}}^2}}{{f_{{bdg}} \\cdot R_{{eH}}}} = {z_req:.2f}\\text{{ cm}}^3$$

$$A_{{shr-0}} = (h_w + t_f + t_p) \\cdot t_{{w,act}} \\cdot 10^{{-2}} = ({hw:.1f} + {tf:.1f} + {tp:.1f}) \\cdot {tw_act_val:.1f} \\cdot 10^{{-2}} = {ashr_0_val:.2f}\\text{{ cm}}^2$$

**含带板截面抗弯模数理论推导 (中性轴积分与移轴定理)**：
- 截面构成：附连带板 $b_p \\times t_p = {bp:.1f} \\times {tp:.1f}\\text{{ mm}}^2$，腹板 $h_w \\times t_{{w,act}} = {hw:.1f} \\times {tw_act_val:.1f}\\text{{ mm}}^2$，翼缘面板 $b_f \\times t_f = {bf:.1f} \\times {tf:.1f}\\text{{ mm}}^2$
- 组合截面中性轴高度 $z_{{NA}}$：`{f'{z_na:.2f}' if z_na is not None else '-'}` mm (自带板外表面起算)
- 截面抗弯惯性矩 $I_y$：`{f'{iy_cm4:.1f}' if iy_cm4 is not None else '-'}` cm⁴
- 理论净弹性抗弯模数 $Z_{{calc}}$：`{f'{z_off_calc:.1f}' if z_off_calc is not None else '-'}` cm³

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 结论判定 |
| :--- | :--- | :--- | :--- | :--- |
| 腹板最小净厚度 $t_w$ | `{tw_req:.2f} mm` | `{tw_act_val:.2f} mm` | `{ratio_tw:.3f}` | {'<span class="tag-pass">PASS</span>' if tw_comp else '<span class="tag-fail">FAIL</span>'} |
| 剪切面积 $A_{{shr}}$ | `{ashr_req:.2f} cm²` | `{ashr_act_val:.2f} cm²` | `{ratio_ashr:.3f}` | {'<span class="tag-pass">PASS</span>' if ashr_comp else '<span class="tag-fail">FAIL</span>'} |
| 截面剖面模数 $Z$ | `{z_req:.2f} cm³` | `{z_act_val:.2f} cm³` | `{ratio_z:.3f}` | {'<span class="tag-pass">PASS</span>' if z_comp else '<span class="tag-fail">FAIL</span>'} |
{tau_row_md}{sigma_row_md}{buckle_section_md}"""
    return md


def derive_psm_ashr(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    根据腹板、带板与翼缘面板几何尺寸高精度积分推导主要支撑构件剪切截面积与含带板截面模数 Z_off (DNV Pt.3 Ch.3 Sec.7 [1.4.6])
    """
    hw = float(params.get("h_w") or 800.0)
    tw = float(params.get("t_w_act") or params.get("t_w") or 12.0)
    tf = float(params.get("t_f") or 15.0)
    tp = float(params.get("t_p") or 16.0)
    bf = float(params.get("b_f") or 250.0)
    phiw = float(params.get("phi_w_deg") or params.get("phi_w") or 90.0)
    bp = float(params.get("b_p")) if params.get("b_p") else None
    l1 = float(params.get("l_1")) if params.get("l_1") else None
    l2 = float(params.get("l_2")) if params.get("l_2") else None
    lbdg = float(params.get("l_bdg")) if params.get("l_bdg") else None
    bpanel = float(params.get("b_panel")) if params.get("b_panel") else None

    sec_res = calculate_psm_section_properties(
        h_w=hw, t_w=tw, b_f=bf, t_f=tf, t_p=tp,
        b_p=bp, phi_w_deg=phiw, l_1=l1, l_2=l2, l_bdg=lbdg, b_panel=bpanel
    )

    return {
        "status": "success",
        "A_shr_0": sec_res["A_shr_0"],
        "A_shr_off": sec_res["A_shr_off"],
        "Z_off_est": sec_res["Z_off"],
        "Z_off": sec_res["Z_off"],
        "Z_min": sec_res["Z_min"],
        "z_NA": sec_res["z_NA"],
        "Iy_cm4": sec_res["Iy_cm4"],
        "b_p": sec_res["b_p"],
    }


# =============================================================================
# 3. 统一单工况计算入口 (挂载 Markdown 报告)
# =============================================================================
def calculate_submodule(submodule_key: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """执行单工况计算并生成富文本规范计算报告"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)

    calc_params = dict(params)
    if mod_id == "bow_stiffener_scantling":
        stiff_type = str(calc_params.get("stiffener_type", "stiffener")).lower()
        if stiff_type == "stay" or calc_params.get("is_bulwark_stiffener"):
            calc_params["is_bulwark_stiffener"] = True
            if "l_st" in calc_params and calc_params["l_st"] is not None:
                calc_params["l_bdg"] = calc_params["l_st"]
        else:
            ns_val = float(calc_params.get("n_s", 2.0))
            if "f_pl" not in calc_params or calc_params["f_pl"] is None:
                calc_params["f_pl"] = 8.0 * (1.0 + ns_val / 2.0)

    calc_func = REGISTRY.get_calc_func(_ENGINE, mod_id)
    if not calc_func:
        raise ValueError(f"未找到对应的计算函数: {submodule_key}")

    res = calc_func(**calc_params)

    # 针对 PSM 模块，若提供了 A_shr_off 或 Z_off，确保判定布尔值完整生成
    if mod_id == "bow_psm_scantling":
        ashr_req = res.get("A_shr_req", 0.0)
        ashr_off = res.get("A_shr_off") if res.get("A_shr_off") is not None else calc_params.get("A_shr_off")
        if ashr_off is not None and float(ashr_off) > 0 and ashr_req > 0:
            res["A_shr_compliant"] = (float(ashr_off) >= float(ashr_req))
            res["Ashr_compliant"] = res["A_shr_compliant"]
        z_req = res.get("Z_req", 0.0)
        z_off = res.get("Z_off") if res.get("Z_off") is not None else calc_params.get("Z_off")
        if z_off is not None and float(z_off) > 0 and z_req > 0:
            res["Z_compliant"] = (float(z_off) >= float(z_req))
            res["stress_compliant"] = res["Z_compliant"]

    # 生成对应的 Markdown 计算书并注入返回对象
    if mod_id == "bow_impact_pressure":
        res["report_md"] = generate_pressure_report_markdown(params, res)
    elif mod_id == "bow_plating_scantling":
        res["report_md"] = generate_plating_report_markdown(params, res)
    elif mod_id == "bow_stiffener_scantling":
        res["report_md"] = generate_stiffener_report_markdown(params, res)
    elif mod_id == "bow_psm_scantling":
        res["report_md"] = generate_psm_report_markdown(params, res)

    return res


# =============================================================================
# 4. 专业 Word (.docx) 规范计算书生成 (严格遵守企业与行业标准)
# =============================================================================
def apply_run_font(run, size_pt: float = 12.0, bold: bool = False, color_rgb: Optional[RGBColor] = None):
    """设置 Word 字体规范: 中文宋体，英文 Arial，正文小四 12pt"""
    run.font.name = "Arial"
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    if color_rgb is not None:
        run.font.color.rgb = color_rgb
    else:
        run.font.color.rgb = RGBColor(15, 23, 42)

    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), "Arial")
    rFonts.set(qn("w:hAnsi"), "Arial")
    rFonts.set(qn("w:cs"), "Arial")
    rFonts.set(qn("w:eastAsia"), "宋体")
    return run


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130):
    """设置 Word 单元格边距"""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def generate_bow_impact_docx(submodule: str, title: str, input_data: Dict[str, Any], result_data: Dict[str, Any]) -> io.BytesIO:
    """
    生成艏部砰击校核专业 Word (.docx) 规范计算书
    严格遵守：
    1. 中文宋体，英文与数字 Arial，小四 12pt，标题 16pt 加粗
    2. 表格透明纯白 Table Grid，无背景底色，合理单元格边距
    3. 彻底消除 '-'，完整补充参数名称、物理符号、规范单位与结论说明
    """
    doc = docx.Document()

    # 设置默认 Normal 样式
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Arial'
    normal_style.font.size = Pt(12.0)
    rPr = normal_style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:ascii'), 'Arial')
    rFonts.set(qn('w:hAnsi'), 'Arial')
    rFonts.set(qn('w:cs'), 'Arial')
    rFonts.set(qn('w:eastAsia'), '宋体')

    # 页面边距 0.8 英寸 (约 2.0 cm)
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    doc_title = title or SUBMODULE_TITLES.get(sub_key, "艏部砰击载荷与构件校核计算书")

    # 1. 标题与副标题
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(doc_title)
    apply_run_font(r_title, size_pt=16.0, bold=True, color_rgb=RGBColor(30, 64, 175))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3] Bow Impact  |  企业门户结构计算应用")
    apply_run_font(r_sub, size_pt=11.0, color_rgb=RGBColor(100, 116, 139))

    # 2. 判定结论概览横幅
    is_pass = None
    if result_data.get("is_compliant") is not None:
        is_pass = bool(result_data["is_compliant"])
    elif result_data.get("Z_compliant") is not None:
        is_pass = (result_data.get("t_w_compliant") is not False) and (result_data.get("Z_compliant") is not False)
    elif result_data.get("stress_compliant") is not None:
        is_pass = (result_data.get("tw_compliant") is not False) and (result_data.get("stress_compliant") is not False)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    p_meta = doc.add_paragraph()
    r_m1 = p_meta.add_run(f"校核日期: {now_str}   |   计算书类型: 规范工程校核书   |   计算状态: ")
    apply_run_font(r_m1, size_pt=11.0, color_rgb=RGBColor(71, 85, 105))

    if is_pass is True:
        r_m2 = p_meta.add_run("✔ 满足规范要求 (PASS)")
        apply_run_font(r_m2, size_pt=11.0, bold=True, color_rgb=RGBColor(22, 163, 74))
    elif is_pass is False:
        r_m2 = p_meta.add_run("✘ 构件尺寸不足/超限 (FAIL)")
        apply_run_font(r_m2, size_pt=11.0, bold=True, color_rgb=RGBColor(220, 38, 38))
    else:
        r_m2 = p_meta.add_run("✔ 计算成功完成 (CALCULATED)")
        apply_run_font(r_m2, size_pt=11.0, bold=True, color_rgb=RGBColor(37, 99, 235))

    doc.add_paragraph()

    # =========================================================================
    # 一、设计输入参数表 (含参数名称、符号、设定数值、准确单位与规范定义)
    # =========================================================================
    p_h1 = doc.add_paragraph()
    r_h1 = p_h1.add_run("一、设计输入参数表")
    apply_run_font(r_h1, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

    t_in = doc.add_table(rows=1, cols=5)
    t_in.style = 'Table Grid'
    t_in.alignment = WD_TABLE_ALIGNMENT.CENTER

    headers_in = ["参数项目与物理定义", "规范符号", "设定数值", "工程单位", "说明与规范备注"]
    col_widths_in = [Inches(2.2), Inches(0.9), Inches(1.1), Inches(0.9), Inches(2.1)]

    for i, h in enumerate(headers_in):
        c = t_in.cell(0, i)
        c.width = col_widths_in[i]
        _set_cell_margins(c)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        apply_run_font(r, size_pt=11.5, bold=True)

    for k, v in input_data.items():
        if str(k).startswith("_"):
            continue
        row = t_in.add_row()
        for idx, w in enumerate(col_widths_in):
            row.cells[idx].width = w
            _set_cell_margins(row.cells[idx])

        name, sym, unit, desc = _resolve_param_meta(str(k), v, sub_key)

        # 单元格0: 参数项目
        p0 = row.cells[0].paragraphs[0]
        r0 = p0.add_run(name)
        apply_run_font(r0, size_pt=11.0, bold=True)

        # 单元格1: 符号 (居中)
        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p1.add_run(sym)
        apply_run_font(r1, size_pt=11.0)

        # 单元格2: 设定数值 (居右)
        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        val_str = str(v)
        if isinstance(v, float):
            val_str = f"{v:.3f}".rstrip('0').rstrip('.') if '.' in f"{v:.3f}" else f"{v:.0f}"
        r2 = p2.add_run(val_str)
        apply_run_font(r2, size_pt=11.0, bold=True)

        # 单元格3: 工程单位 (居中)
        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(unit)
        apply_run_font(r3, size_pt=11.0)

        # 单元格4: 说明与规范备注
        p4 = row.cells[4].paragraphs[0]
        r4 = p4.add_run(desc)
        apply_run_font(r4, size_pt=10.5, color_rgb=RGBColor(71, 85, 105))

    doc.add_paragraph()

    # =========================================================================
    # 二、规范计算与校核结果表 (彻底补充单位与结论说明，杜绝全为 '-')
    # =========================================================================
    p_h2 = doc.add_paragraph()
    r_h2 = p_h2.add_run("二、规范计算与校核结果表")
    apply_run_font(r_h2, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

    t_out = doc.add_table(rows=1, cols=5)
    t_out.style = 'Table Grid'
    t_out.alignment = WD_TABLE_ALIGNMENT.CENTER

    headers_out = ["指标名称 / 校核项目", "规范符号", "计算数值", "物理单位", "规范依据与结论说明"]
    col_widths_out = [Inches(2.1), Inches(0.9), Inches(1.1), Inches(0.9), Inches(2.2)]

    for i, h in enumerate(headers_out):
        c = t_out.cell(0, i)
        c.width = col_widths_out[i]
        _set_cell_margins(c)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        apply_run_font(r, size_pt=11.5, bold=True)

    seen_keys = set()
    for k, v in result_data.items():
        if k in ["report_md", "details", "warnings", "notes"] or str(k).startswith("_"):
            continue
        # 针对 PSM 模块，过滤输入中已有的重复字段及重复指标
        if sub_key in ["bow_psm_scantling", "psm"]:
            if k in ["P_FB", "l_bdg", "l_shr", "b_panel", "t_w_req"]:
                continue
        # 针对撑板，过滤冗余的 Z_pl_req (已有 Z_stay_req)
        if (result_data.get("is_stay") or "Z_stay_req" in result_data) and k == "Z_pl_req":
            continue
        # alpha_eff 冗余去重
        if k == "alpha_eff" and "alpha_eff_deg" in result_data:
            continue
        # t_w_req 与 t_w_min 冗余去重
        if k == "t_w_req" and "t_w_min" in result_data:
            continue
        if k in seen_keys:
            continue
        seen_keys.add(k)

        row = t_out.add_row()
        for idx, w in enumerate(col_widths_out):
            row.cells[idx].width = w
            _set_cell_margins(row.cells[idx])

        name, sym, unit, explanation = _resolve_result_meta_and_note(str(k), v)

        # 单元格0: 指标名称
        p0 = row.cells[0].paragraphs[0]
        r0 = p0.add_run(name)
        apply_run_font(r0, size_pt=11.0, bold=True)

        # 单元格1: 规范符号 (居中)
        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p1.add_run(sym)
        apply_run_font(r1, size_pt=11.0)

        # 单元格2: 计算数值 (居右)
        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if k == "is_stay":
            val_display = "舷墙撑板 (Bulwark Stay)" if v else "外板纵骨 (Shell Stiffener)"
            r2 = p2.add_run(val_display)
            apply_run_font(r2, size_pt=11.0, bold=True, color_rgb=RGBColor(30, 41, 59))
        elif isinstance(v, bool):
            val_display = "合格 (PASS)" if v else "不合格 (FAIL)"
            r2 = p2.add_run(val_display)
            apply_run_font(r2, size_pt=11.0, bold=True, color_rgb=RGBColor(22, 163, 74) if v else RGBColor(220, 38, 38))
        elif isinstance(v, float):
            val_display = f"{v:.3f}"
            r2 = p2.add_run(val_display)
            apply_run_font(r2, size_pt=11.0, bold=True, color_rgb=RGBColor(30, 64, 175))
        else:
            val_display = str(v)
            r2 = p2.add_run(val_display)
            apply_run_font(r2, size_pt=11.0, bold=True)

        # 单元格3: 物理单位 (居中)
        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(unit)
        apply_run_font(r3, size_pt=11.0)

        # 单元格4: 结论与工程说明 (彻底填充，杜绝 '-')
        p4 = row.cells[4].paragraphs[0]
        r4 = p4.add_run(explanation)
        apply_run_font(r4, size_pt=10.5, color_rgb=RGBColor(51, 65, 85))

    doc.add_paragraph()

    # 规范计算综合说明呼应与标注
    notes_content = result_data.get("notes") or result_data.get("warnings")
    if notes_content and str(notes_content).strip():
        p_note = doc.add_paragraph()
        r_n1 = p_note.add_run("📋 规范校核说明与依据: ")
        apply_run_font(r_n1, size_pt=10.5, bold=True, color_rgb=RGBColor(30, 64, 175))
        r_n2 = p_note.add_run(str(notes_content).strip())
        apply_run_font(r_n2, size_pt=10.5, color_rgb=RGBColor(71, 85, 105))
        doc.add_paragraph()

    # =========================================================================
    # 三、关键构件合规判定汇总表 (针对 plating / stiffener / psm 构件模块呈现)
    # =========================================================================
    if sub_key in ["bow_plating_scantling", "bow_stiffener_scantling", "bow_psm_scantling", "plating", "stiffener", "psm"]:
        p_h3 = doc.add_paragraph()
        r_h3 = p_h3.add_run("三、构件尺寸要求与合规判定汇总表")
        apply_run_font(r_h3, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

        t_chk = doc.add_table(rows=1, cols=5)
        t_chk.style = 'Table Grid'
        t_chk.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers_chk = ["校核构件与项目", "规范要求值", "实际提供设计值", "安全裕量比", "合规判定结论"]
        col_widths_chk = [Inches(2.1), Inches(1.3), Inches(1.3), Inches(1.1), Inches(1.4)]

        for i, h in enumerate(headers_chk):
            c = t_chk.cell(0, i)
            c.width = col_widths_chk[i]
            _set_cell_margins(c)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(h)
            apply_run_font(r, size_pt=11.5, bold=True)

        chk_items = []
        if "plating" in sub_key:
            t_net = result_data.get("t_net", 0.0)
            t_req = result_data.get("t_gross_req", 0.0)
            t_act = input_data.get("t_provided_gross", result_data.get("t_provided_gross", 0.0))
            ratio = result_data.get("ratio", (t_act / t_req if t_req > 0 else 1.0))
            is_comp = result_data.get("is_compliant", (t_act >= t_req))
            chk_items.append(("外板设计毛厚度 (Gross)", f"{t_req:.2f} mm", f"{t_act:.2f} mm", f"{ratio:.3f}", is_comp))
            t_corr = float(input_data.get("t_corr", 1.5))
            chk_items.append(("外板设计净厚度 (Net)", f"{t_net:.2f} mm", f"{t_act - t_corr:.2f} mm", f"{ratio:.3f}", is_comp))

        elif "stiffener" in sub_key:
            if result_data.get("is_stay"):
                z_req = result_data.get("Z_stay_req", 0.0)
                z_act = input_data.get("Z_act", input_data.get("Z_pl_act", 0.0))
                ratio_z = result_data.get("ratio_Z", (z_act / z_req if z_req > 0 else 1.0))
                z_comp = result_data.get("Z_compliant", (z_act >= z_req))
                chk_items.append(("舷墙撑板剖面模数 Z", f"{z_req:.2f} cm³", f"{z_act:.2f} cm³", f"{ratio_z:.3f}", z_comp))
            else:
                tw_req = result_data.get("t_w_req", 0.0)
                tw_act = input_data.get("t_wa", result_data.get("t_wa", 0.0))
                ratio_tw = result_data.get("ratio_tw", (tw_act / tw_req if tw_req > 0 else 1.0))
                tw_comp = result_data.get("t_w_compliant", (tw_act >= tw_req))
                chk_items.append(("骨材腹板净厚度 t_w", f"{tw_req:.2f} mm", f"{tw_act:.2f} mm", f"{ratio_tw:.3f}", tw_comp))

                z_req = result_data.get("Z_pl_req", 0.0)
                z_act = input_data.get("Z_pl_act", result_data.get("Z_pl_act", 0.0))
                ratio_z = result_data.get("ratio_Z", (z_act / z_req if z_req > 0 else 1.0))
                z_comp = result_data.get("Z_compliant", (z_act >= z_req))
                chk_items.append(("有效塑性剖面模数 Z_pl", f"{z_req:.2f} cm³", f"{z_act:.2f} cm³", f"{ratio_z:.3f}", z_comp))

        elif "psm" in sub_key:
            tw_req = result_data.get("t_w_min", result_data.get("t_w_req", 0.0))
            tw_act = input_data.get("t_w_act", 0.0)
            ratio_tw = (tw_act / tw_req) if tw_req > 0 else 1.0
            tw_comp = result_data.get("tw_compliant", (tw_act >= tw_req))
            chk_items.append(("PSM 腹板防屈曲净厚度", f"{tw_req:.2f} mm", f"{tw_act:.2f} mm", f"{ratio_tw:.3f}", tw_comp))

            ashr_req = result_data.get("A_shr_req", 0.0)
            ashr_act = input_data.get("A_shr_off", 0.0)
            ratio_ashr = (ashr_act / ashr_req) if ashr_req > 0 else 1.0
            ashr_comp = result_data.get("Ashr_compliant", (ashr_act >= ashr_req))
            chk_items.append(("PSM 有效抗剪面积 A_shr", f"{ashr_req:.2f} cm²", f"{ashr_act:.2f} cm²", f"{ratio_ashr:.3f}", ashr_comp))

            z_req = result_data.get("Z_req", 0.0)
            z_act = input_data.get("Z_off", 0.0)
            ratio_z = (z_act / z_req) if z_req > 0 else 1.0
            z_comp = result_data.get("stress_compliant", (z_act >= z_req))
            chk_items.append(("PSM 抗弯剖面模数 Z", f"{z_req:.2f} cm³", f"{z_act:.2f} cm³", f"{ratio_z:.3f}", z_comp))

        for item_name, req_v, act_v, r_val, comp in chk_items:
            row = t_chk.add_row()
            for idx, w in enumerate(col_widths_chk):
                row.cells[idx].width = w
                _set_cell_margins(row.cells[idx])

            r0 = row.cells[0].paragraphs[0].add_run(item_name)
            apply_run_font(r0, size_pt=11.0, bold=True)

            p1 = row.cells[1].paragraphs[0]
            p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r1 = p1.add_run(req_v)
            apply_run_font(r1, size_pt=11.0)

            p2 = row.cells[2].paragraphs[0]
            p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r2 = p2.add_run(act_v)
            apply_run_font(r2, size_pt=11.0, bold=True)

            p3 = row.cells[3].paragraphs[0]
            p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r3 = p3.add_run(r_val)
            apply_run_font(r3, size_pt=11.0)

            p4 = row.cells[4].paragraphs[0]
            p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_text = "✔ 合格 (PASS)" if comp else "✘ 不合格 (FAIL)"
            r4 = p4.add_run(p_text)
            apply_run_font(r4, size_pt=11.0, bold=True, color_rgb=RGBColor(22, 163, 74) if comp else RGBColor(220, 38, 38))

        doc.add_paragraph()

    # =========================================================================
    # 四、规范公式依据与条款详细说明
    # =========================================================================
    p_h4 = doc.add_paragraph()
    r_h4 = p_h4.add_run("四、规范依据与计算公式详细说明")
    apply_run_font(r_h4, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

    p_desc = doc.add_paragraph()
    r_desc = p_desc.add_run(
        "1. 艏部外飘砰击压力 (Bow Impact Pressure):\n"
        "   遵循 DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1] 与 Pt.3 Ch.10 Sec.1 [3.1]，核心公式为：\n"
        "   P_FB = C · (2.2 + C_f) · (0.4·V·sinβ + 0.6·√L)² (kN/m²)\n"
        "   其中垂向高度衰减系数 C = max(0, min(1.0, 0.18·(f_R·C_W - 0.5·h_o)))；空间有效外飘角 α_eff = α + γ；\n"
        "   横纵摇空间姿态耦合角 γ = 0.4·(θ·cosβ + φ·sinβ)，动力外飘系数 C_f = 1.5·tan(α_eff)。\n\n"
        "2. 艏部外板厚度校核 (Plating Scantling):\n"
        "   遵循 DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3.2]，最小净厚度公式为：\n"
        "   t_net = 0.0158 · k_a · b · √(P_pl / (C_d · R_eH)) (mm)\n"
        "   其中长宽比与曲率综合修正系数 k_a = (k_a1 - 0.25·k_a2)²；\n"
        "   - 长宽比修正项 k_a2 = clamp(b/a, 0.4, 1.0)；\n"
        "   - 平板 k_a1 = 1.10；曲面板 (R 以 mm 为单位) k_a1 = clamp(1.95·(b/R)^0.25, 1.10, 1.16)；\n"
        "   - 舷侧外板 P_pl = P_FB，舷墙板格 P_pl = 0.5·P_FB；要求毛厚度 t_gross,req = t_net + t_corr。\n\n"
        "3. 艏部纵骨与舷墙撑板 (Stiffener & Bulwark Stay):\n"
        "   遵循 DNV Pt.3 Ch.10 Sec.1 [3.3] 及 Pt.3 Ch.3 Sec.1 [1.4.5]：\n"
        "   对于舷墙撑板 (Bulwark Stay)，按悬臂梁受力，P_st = 0.5·P_FB，根部截面模数 Z_stay,req = (1000·P_st·s·l_st²) / (6·R_eH) (cm³)；\n"
        "   对于外板纵骨，腹板最小抗剪净厚度 t_w,net = (f_shr·P_FB·s·l_shr) / (d_shr·τ_eH) (mm)；\n"
        "   塑性截面模数 Z_pl,req = (1000·P_FB·s·l_bdg²) / (f_pl·R_eH) + ΔZ_pl,shear (cm³)。\n\n"
        "4. 艏部主要支撑构件 PSM (Primary Supporting Members):\n"
        "   遵循 DNV Pt.3 Ch.10 Sec.1 [3.4] 与 Pt.3 Ch.3 Sec.6 Table 1：\n"
        "   PSM 计算载荷 P_PSM = 0.4·P_FB，腹板最小防失稳厚度 t_w,min = (b_panel / 75) · √(R_eH / 235) (mm)；\n"
        "   有效抗剪截面积要求 A_shr,req = (10·f_shr·P_PSM·S·l_shr) / τ_eH (cm²)；\n"
        "   抗弯剖面模数要求 Z_req = (1000·P_PSM·S·l_bdg²) / (f_bdg·R_eH) (cm³)，规范强制 f_bdg ≥ 10.0。"
    )
    apply_run_font(r_desc, size_pt=10.5, color_rgb=RGBColor(51, 65, 85))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 5. Excel 批量导入导出与计算
# =============================================================================
def get_template_sample_data(submodule_key: str) -> List[Dict[str, Any]]:
    """获取指定子功能的标准 Excel 示例数据 (覆盖全模块完整参数)"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)

    if mod_id == "bow_impact_pressure":
        return [
            {
                "L": 200.0,
                "B": 32.2,
                "T_sc": 11.5,
                "T_lc": 11.5,
                "V": 14.5,
                "fr": 1.0,
                "fp_type": "极值海况 (fps = 1.0)",
                "ho": 2.0,
                "alpha": 35.0,
                "beta": 30.0,
                "fbk": 1.0,
                "GM": 0.0,
                "kr": 0.0,
            },
            {
                "L": 225.0,
                "B": 32.26,
                "T_sc": 12.0,
                "T_lc": 10.5,
                "V": 15.0,
                "fr": 0.8,
                "fp_type": "压载水更换工况 (fps = 0.8)",
                "ho": 2.5,
                "alpha": 38.0,
                "beta": 32.0,
                "fbk": 1.0,
                "GM": 2.5,
                "kr": 12.5,
            }
        ]

    elif mod_id == "bow_plating_scantling":
        return [
            {
                "P_FB": 479.83,
                "member_type": "side_shell",
                "curvature_type": "Flat plate",
                "R_curve": 2500.0,
                "b": 700.0,
                "a": 2400.0,
                "ReH": 235.0,
                "Cd": 1.5,
                "t_corr": 1.5,
                "t_provided_gross": 18.0,
            },
            {
                "P_FB": 479.83,
                "member_type": "bulwark",
                "curvature_type": "Curved plate (r <= 2500mm)",
                "R_curve": 2200.0,
                "b": 650.0,
                "a": 2000.0,
                "ReH": 315.0,
                "Cd": 1.5,
                "t_corr": 1.5,
                "t_provided_gross": 14.0,
            }
        ]

    elif mod_id == "bow_stiffener_scantling":
        return [
            {
                "stiffener_type": "stiffener",
                "P_FB": 479.83,
                "s": 600.0,
                "l_bdg": 2400.0,
                "l_shr": 2000.0,
                "h_w": 240.0,
                "b_f": 100.0,
                "t_f": 10.0,
                "d_shr": 240.0,
                "t_p": 14.0,
                "profile_type": "bulb",
                "n_s": 2.0,
                "f_pl": 16.0,
                "f_shr": 0.7,
                "ReH": 235.0,
                "t_corr": 1.5,
                "phi_w_deg": 90.0,
                "t_wa": 10.0,
                "Z_pl_act": 420.0,
            },
            {
                "stiffener_type": "stay",
                "P_FB": 479.83,
                "s": 1500.0,
                "l_st": 1200.0,
                "ReH": 235.0,
                "Z_act": 280.0,
            }
        ]

    elif mod_id == "bow_psm_scantling":
        return [
            {
                "P_FB": 479.83,
                "l_1": 3.0,
                "l_2": 3.0,
                "l_bdg": 3.0,
                "l_shr": 3.0,
                "b_panel": 800.0,
                "f_bdg": 12.0,
                "f_shr": 0.5,
                "ReH": 235.0,
                "h_w": 800.0,
                "b_f": 250.0,
                "t_f": 15.0,
                "t_p": 16.0,
                "phi_w_deg": 90.0,
                "t_w_act": 12.0,
                "A_shr_off": 99.72,
                "Z_off": 4930.0,
                "h": 800.0,
                "h_p": 0.0,
                "phi_s_deg": 45.0,
                "S_b": 0.6,
                "a_panel": 1200.0,
                "A_ns_x": 0.0,
                "A_ns_y": 0.0,
            },
            {
                "P_FB": 479.83,
                "l_1": 3.2,
                "l_2": 3.2,
                "l_bdg": 3.2,
                "l_shr": 3.2,
                "b_panel": 850.0,
                "f_bdg": 10.0,
                "f_shr": 0.5,
                "ReH": 315.0,
                "h_w": 850.0,
                "b_f": 250.0,
                "t_f": 18.0,
                "t_p": 15.0,
                "phi_w_deg": 90.0,
                "t_w_act": 13.0,
                "A_shr_off": 114.79,
                "Z_off": 5500.0,
                "h": 850.0,
                "h_p": 0.0,
                "phi_s_deg": 45.0,
                "S_b": 0.6,
                "a_panel": 1200.0,
                "A_ns_x": 0.0,
                "A_ns_y": 0.0,
            }
        ]

    return REGISTRY.get_sample_template_data(mod_id)


def generate_excel_template(submodule_key: str) -> io.BytesIO:
    """生成标准 Excel 导入模板 (.xlsx)"""
    sample_data = get_template_sample_data(submodule_key)
    df = pd.DataFrame(sample_data)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="输入参数表")
    buf.seek(0)
    return buf


def export_batch_results_excel(submodule_key: str, results: List[Dict[str, Any]]) -> io.BytesIO:
    """将批量计算结果导出为格式化 Excel 报告 (.xlsx)"""
    df = pd.DataFrame(results)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="批量计算成果表")
    buf.seek(0)
    return buf


def run_batch_calculation(submodule_key: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """多工况批量计算"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    calc_func = REGISTRY.get_calc_func(_ENGINE, mod_id)
    if not calc_func:
        raise ValueError(f"未找到对应的计算函数: {submodule_key}")

    results = []
    for idx, row in enumerate(items):
        try:
            clean_row = {}
            for k, v in row.items():
                if k is None:
                    continue
                k_str = str(k).strip()
                if not k_str or k_str.startswith("_"):
                    continue
                if v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and v.strip() == ""):
                    continue
                if isinstance(v, str):
                    v_lower = v.strip().lower()
                    if v_lower in ("true", "yes", "是"):
                        clean_row[k_str] = True
                        continue
                    elif v_lower in ("false", "no", "否"):
                        clean_row[k_str] = False
                        continue
                clean_row[k_str] = v

            # 针对 stiffener 处理 stay / fixation 参数
            if mod_id == "bow_stiffener_scantling":
                stiff_type = str(clean_row.get("stiffener_type", "stiffener")).lower()
                if stiff_type == "stay" or clean_row.get("is_stay") or clean_row.get("is_bulwark_stiffener"):
                    clean_row["is_bulwark_stiffener"] = True
                    if "l_st" in clean_row and clean_row["l_st"] is not None:
                        clean_row["l_bdg"] = clean_row["l_st"]
                else:
                    ns_val = float(clean_row.get("n_s", 2.0))
                    if "f_pl" not in clean_row or clean_row["f_pl"] is None:
                        clean_row["f_pl"] = 8.0 * (1.0 + ns_val / 2.0)

            res = calc_func(**clean_row)
            out_item = dict(row)
            out_item["_batch_status"] = "SUCCESS"
            out_item["_batch_index"] = idx + 1
            if isinstance(res, dict):
                for k, v in res.items():
                    if k == "report_md":
                        continue
                    if isinstance(v, (str, int, float, bool)) or v is None:
                        out_item[f"res_{k}"] = v
                    elif isinstance(v, dict):
                        for sub_k, sub_v in v.items():
                            if isinstance(sub_v, (str, int, float, bool)):
                                out_item[f"res_{k}_{sub_k}"] = sub_v
            clean_out = {}
            for ok, ov in out_item.items():
                if isinstance(ov, float) and (math.isnan(ov) or math.isinf(ov)):
                    clean_out[ok] = None
                else:
                    clean_out[ok] = ov
            results.append(clean_out)
        except Exception as e:
            err_item = dict(row)
            err_item["_batch_status"] = f"ERROR: {str(e)}"
            err_item["_batch_index"] = idx + 1
            clean_err = {}
            for ek, ev in err_item.items():
                if isinstance(ev, float) and (math.isnan(ev) or math.isinf(ev)):
                    clean_err[ek] = None
                else:
                    clean_err[ek] = ev
            results.append(clean_err)

    return results
