# -*- coding: utf-8 -*-
"""
Business Service for Bottom Slamming Assessment Module (BottomSlamming)
DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [1] & [2] & [3] / bottom_slamming.docx
Provides:
1. Standard single & batch calculation pipelines
2. Markdown calculation reports with LaTeX vertical fractions & complete derivations
3. Professional Word (.docx) calculation reports with complete parameter specifications
4. Section modulus derivation for stiffeners
"""
import io
import math
import os
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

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
from core.registry import REGISTRY
from core.rules.dnv.special_scantling_rules import (
    calculate_effective_plastic_section_modulus,
    calculate_psm_section_properties,
)

_ENGINE = ShipCalcEngine()

SUBMODULE_MAP = {
    "pressure": "bottom_slamming_pressure",
    "bottom_slamming_pressure": "bottom_slamming_pressure",
    "plating": "bottom_plating_scantling",
    "bottom_plating_scantling": "bottom_plating_scantling",
    "stiffener": "bottom_stiffener_scantling",
    "bottom_stiffener_scantling": "bottom_stiffener_scantling",
    "psm": "bottom_psm_scantling",
    "bottom_psm_scantling": "bottom_psm_scantling",
}

SUBMODULE_TITLES = {
    "bottom_slamming_pressure": "船底砰击设计压力计算书 (Bottom Slamming Pressure)",
    "bottom_plating_scantling": "船底外板厚度校核计算书 (Bottom Plating Scantling)",
    "bottom_stiffener_scantling": "船底纵骨腹板与模数校核计算书 (Bottom Stiffener Scantling)",
    "bottom_psm_scantling": "双层底强构件 PSM 尺寸校核计算书 (Bottom PSM Scantling)",
}

# =============================================================================
# 规范参数元数据字典 (覆盖全模块设计输入、计算输出与求解状态)
# 格式: (中文指标名称, 规范物理符号, 工程单位, 规范释义与定义说明)
# =============================================================================
PARAM_INFO_MAP: Dict[str, Tuple[str, str, str, str]] = {
    # 底部砰击压力模块
    "x": ("距艏端纵向距离", "x", "m", "所校核截面距艏端 F.E. 纵向距离 (Fore End)"),
    "T_F": ("艏端设计吃水", "T_F", "m", "设计底部砰击吃水 (正常压载 TF-f 或 空舱营运 TF-e)"),
    "B_B": ("船底计算宽度", "B_B", "m", "基线上方 0.15 TF 高度处测得的船底宽度"),
    "B": ("船体型宽", "B", "m", "船体型宽 (Moulded Breadth)"),
    "L": ("规范船长", "L", "m", "DNV 规范计算船长 (Rule Length, 垂线间长 L_pp)"),
    "Cb": ("方形系数", "C_B", "-", "设计水线方形系数 (Block Coefficient)"),
    "condition": ("压载工况类别", "-", "-", "normal_ballast: 正常压载 (TF-f) / empty_ballast: 空舱营运 (TF-e)"),
    "has_ballast_reduction": ("压载水扣减选项", "-", "-", "是否扣减艏部装满压载舱的内水压力 (14·h kN/m²)"),
    "h_ballast": ("压载水头高度", "h_{ballast}", "m", "压载舱水头垂直高度 (实肋板纵桁处不超过双层底高度)"),

    # 底部外板模块
    "P_SL": ("底部砰击设计压力", "P_{SL}", "kN/m²", "船底承受的底部砰击极值载荷 (DNV Pt.3 Ch.10 Sec.2 [2.1])"),
    "b": ("板格短边 / 肋距", "b", "mm", "板格短边布置跨距或骨材布置间距"),
    "a": ("板格长边 / 肋跨", "a", "mm", "强构件间板格长边布置跨长"),
    "ReH": ("钢材屈服极限", "R_{eH}", "N/mm²", "船体结构钢材标准规定屈服极限强度"),
    "Cd": ("设计许用应力系数", "C_d", "-", "极限承载许用弯曲应力折减系数 (规范取 1.5)"),
    "t_corr": ("腐蚀裕量", "t_{corr}", "mm", "DNV 规范规定耐腐蚀补偿增厚"),
    "t_provided_gross": ("实际提供设计毛厚度", "t_{act}", "mm", "设计图纸实际选用的钢板毛厚度规格"),

    # 底部纵骨与构件
    "s": ("骨材间距", "s", "m", "纵向或横向底部骨材布置间距"),
    "l_bdg": ("弯曲有效跨距", "l_{bdg}", "m", "主支承之间的有效弯曲受力跨长"),
    "l_shr": ("剪切有效跨距", "l_{shr}", "m", "扣除端部加强肘板后的有效抗剪受力跨长"),
    "profile_type": ("型材截面类型", "-", "-", "bulb: 球扁钢 / t: 焊接T型 / angle: 角钢 / flat_bar: 扁钢"),
    "h_w": ("腹板高度", "h_w", "mm", "型材腹板高度尺寸"),
    "b_f": ("面板宽度", "b_f", "mm", "翼缘面板宽度 (T型与角钢)"),
    "t_f": ("面板净厚度", "t_f", "mm", "翼缘面板净厚度"),
    "d_shr": ("有效剪切深度", "d_{shr}", "mm", "型材截面有效抗剪剪切深度"),
    "t_p": ("附连带板净厚度", "t_p", "mm", "骨材相连船体外底板有效净厚度"),
    "n_s": ("端部支撑系数", "n_s", "-", "两端连续取 2.0 / 一端连续取 1.0 / 简支取 0.0"),
    "f_pl": ("塑性弯矩系数", "f_{pl}", "-", "两端连续取 16.0 / 简支取 8.0 (f_pl = 8·(1 + n_s/2))"),
    "f_shr": ("剪力分布系数", "f_{shr}", "-", "端部剪力分布系数 (连续支承取 0.70)"),
    "phi_w_deg": ("腹板安装倾角", "φ_w", "deg", "腹板与外板带板夹角 (垂直安装为 90°)"),
    "has_tripping_bracket": ("防倾肘板配置", "-", "-", "是否设置跨中防倾倒肘板 (Tripping Bracket)"),
    "t_wa": ("实际腹板净厚度", "t_{wa}", "mm", "实际提供的骨材腹板净厚度"),
    "Z_pl_act": ("实际提供塑性模数", "Z_{pl,act}", "cm³", "实际提供或推导的有效净塑性剖面抵抗矩"),

    # 双层底主要支撑构件 PSM (实肋板/纵桁)
    "l_1": ("相邻主跨距 1", "l_1", "m", "实肋板/纵桁一侧相邻主支承构件跨度"),
    "l_2": ("相邻主跨距 2", "l_2", "m", "实肋板/纵桁另一侧相邻主支承构件跨度"),
    "s_w": ("腹板加筋间距", "s_w", "mm", "双层底强构件腹板防屈曲加强筋间距"),
    "f_bdg": ("端部弯矩系数", "f_{bdg}", "-", "端部约束弯矩分布系数 (规范强制下限 >= 10.0，通常取 12.0)"),
    "t_w_act": ("实际提供腹板净厚", "t_{w,act}", "mm", "PSM 腹板实际提供净厚度"),
    "A_shr_off": ("实际提供剪切面积", "A_{shr,off}", "cm²", "PSM 实际有效抗剪切截面积"),
    "A_shr_0": ("基准垂直剪切面积", "A_{shr-0}", "cm²", "DNV Pt.3 Ch.3 Sec.7 [1.4.6] 基准截面剪切面积 (hw + tf + tp) · tw · 10^-2"),
    "Z_off": ("实际提供截面模数", "Z_{off}", "cm³", "PSM 实际抗弯剖面抵抗矩"),
}

RESULT_INFO_MAP: Dict[str, Tuple[str, str, str, str]] = {
    # 压力模块
    "P_SL": ("底部砰击设计压力", "P_{SL}", "kN/m²", "极值砰击设计载荷，依据 DNV Pt.3 Ch.10 Sec.2 [2.1] 求解"),
    "P_SL_raw": ("基础砰击压力", "P_{SL,raw}", "kN/m²", "未扣减压载水前的基础底部砰击压力"),
    "in_slamming_region": ("是否位于砰击区", "-", "-", "true 位于砰击影响区 / false 超出尾界不受砰击"),
    "x_1": ("平台期起始边界", "x_1", "m", "砰击纵向包络平台区长度 x1 = [1.2 - CB^(1/3) - L/2500]·L"),
    "x_applied": ("实际采用计算站位", "x_{calc}", "m", "依据规范 x 无需小于 x1，实际计算取 max(x, x1)"),
    "x_aft_limit": ("砰击影响区尾界", "x_{aft}", "m", "砰击影响区尾部边界 (0.56 - L/1250)·L"),
    "B_B_applied": ("实际采用底宽", "B_{B,calc}", "m", "受限值 min(1.35·TF, 0.55·√L) 限制后的有效计算底宽"),
    "c_1": ("船长影响系数", "c_1", "-", "L<=150m 取 L^(1/3); L>150m 取 (225-0.5L)^(1/3)"),
    "c_2": ("吃水深度影响系数", "c_2", "-", "c2 = 1675·(1 - 20·TF/L)"),
    "geo_factor": ("几何纵向分布项", "f_{geo}", "-", "几何纵向分布影响项 0.56 - L/1250 - x/L"),
    "P_reduction": ("压载水扣减压力", "P_{red}", "kN/m²", "压载水内压力扣减量 14·h"),

    # 外板模块
    "P_pl": ("外底板格计算压力", "P_{pl}", "kN/m²", "外底板格承受的局部砰击载荷 Ppl = PSL"),
    "t_net": ("规范最小净厚度", "t_{net}", "mm", "依据 DNV Pt.3 Ch.10 Sec.2 [3.1] 算得的最小净厚度要求"),
    "t_gross_req": ("规范要求最小毛厚度", "t_{gross,req}", "mm", "净厚度加上腐蚀裕量 t_net + t_corr"),
    "k_a": ("板格长宽比修正系数", "k_a", "-", "ka = (ka1 - 0.25·ka2)²"),
    "k_a1": ("板格外形常数", "k_{a1}", "-", "船底板为平板，取 1.10"),
    "k_a2": ("板格长宽比因子", "k_{a2}", "-", "ka2 = clamp(b/a, 0.4, 1.0)"),
    "ratio": ("外板安全裕量比", "t_{act}/t_{req}", "-", "实际提供厚度与规范要求厚度比值 (>= 1.0 合格)"),
    "is_compliant": ("外板厚度合格判定", "-", "-", "true: 满足规范要求 / false: 尺寸超限不足"),

    # 骨材模块
    "P_st": ("骨材设计压力", "P_{st}", "kN/m²", "骨材设计压力 Pst = 0.5 · PSL"),
    "t_w_req": ("腹板最小净厚度要求", "t_{w,req}", "mm", "骨材腹板抗剪净厚度要求 (DNV Pt.3 Ch.10 Sec.2 [3.2])"),
    "Z_pl_bend": ("弯矩要求塑性模数", "Z_{pl,bend}", "cm³", "单纯受弯所需净塑性抵抗矩"),
    "Z_pl_shear_add": ("剪力附加塑性模数", "Z_{pl,shear}", "cm³", "考虑端部剪力相互作用的附加塑性抵抗矩"),
    "Z_pl_req": ("总要求塑性模数", "Z_{pl,req}", "cm³", "总要求塑性模数 Zpl_req = Zpl_bend + Zpl_shear_add"),
    "Z_pl_calc": ("截面理论推导塑性模数", "Z_{pl,calc}", "cm³", "依据 DNV Pt.3 Ch.3 Sec.2 由几何截面尺寸精确推导值"),
    "Z_pl_act": ("实际提供塑性模数", "Z_{pl,act}", "cm³", "用于最终评定的实际截面有效塑性抵抗矩"),
    "t_w_compliant": ("骨材腹板厚度判定", "-", "-", "实际腹板厚度是否满足抗剪要求"),
    "Z_compliant": ("骨材塑性模数判定", "-", "-", "实际塑性抵抗矩是否满足总抗弯要求"),
    "ratio_tw": ("腹板厚度裕量比", "t_{wa}/t_{w,req}", "-", "腹板实测厚度 / 规范要求厚度"),
    "ratio_Z": ("塑性模数裕量比", "Z_{act}/Z_{req}", "-", "实际塑性模数 / 规范要求模数"),

    # 双层底 PSM
    "P_PSM": ("PSM 设计载荷", "P_{PSM}", "kN/m²", "主要支撑构件设计砰击压力 PPSM = 0.4 · PSL"),
    "S": ("PSM 间距/受力宽度", "S", "m", "有效分担承载带宽度 S = (l1 + l2) / 2"),
    "t_w_min": ("PSM 腹板最小净厚度", "t_{w,min}", "mm", "tw_min = (sw/100)·sqrt(ReH/235)"),
    "A_shr_req": ("要求抗剪截面积", "A_{shr,req}", "cm²", "Ashr = (10·fshr·PPSM·S·l_shr)/tau_eH"),
    "Z_req": ("要求抗弯剖面抵抗矩", "Z_{req}", "cm³", "Zreq = (1000·PPSM·S·l_bdg²)/(fbdg·ReH)"),
    "sigma_act": ("实际面板正应力", "σ_{act}", "N/mm²", "实肋板/纵桁面板承受的最大弯曲正应力"),
    "sigma_perm": ("许用正应力限值", "σ_{perm}", "N/mm²", "材料屈服极限 ReH"),
    "tau_act": ("实际腹板剪应力", "τ_{act}", "N/mm²", "实肋板/纵桁腹板承受的最大剪应力"),
    "tau_perm": ("许用剪应力限值", "τ_{perm}", "N/mm²", "剪切屈服极限 tau_eH = ReH / sqrt(3)"),
    "Ashr_compliant": ("PSM 剪切面积判定", "-", "-", "实际剪切面积是否达到规范要求"),
    "stress_compliant": ("PSM 综合应力判定", "-", "-", "正应力与剪应力是否均在规范许用限值以内"),
    "L_applies": ("规范适用范围判定", "-", "-", "是否满足 DNV 规范关于双层底强构件 L > 90m 的适用规定"),
    "warnings": ("规范校核告警/说明", "-", "-", "几何限值、吃水约束或尾界越界提示"),
    "notes": ("规范详细说明", "-", "-", "计算公式与条款说明"),
}


def _resolve_param_meta(key: str, val: Any = None, submodule_key: str = "") -> Tuple[str, str, str, str]:
    """解析参数元数据: (中文名称, 符号, 单位, 说明)"""
    if key in PARAM_INFO_MAP:
        return PARAM_INFO_MAP[key]
    if key in RESULT_INFO_MAP:
        return RESULT_INFO_MAP[key]

    clean_k = key.replace("res_", "").replace("param_", "")
    if clean_k in PARAM_INFO_MAP:
        return PARAM_INFO_MAP[clean_k]
    if clean_k in RESULT_INFO_MAP:
        return RESULT_INFO_MAP[clean_k]

    return (key, key, "-", "规范计算输入参数或中间结果")


# =============================================================================
# 1. 骨材塑性模数在线推导
# =============================================================================
def derive_stiffener_z(data: Any) -> Dict[str, Any]:
    """根据输入的截面几何尺寸按 DNV Pt.3 Ch.3 Sec.2 [1.4.5] 计算有效净塑性模数 Z_pl"""
    if isinstance(data, dict):
        l_bdg = float(data.get("l_bdg", 2.40))
        tw = data.get("t_w", data.get("t_wa", 10.0))
        hw = float(data.get("h_w", 200.0))
        tp = float(data.get("t_p", 12.0))
        ptype = str(data.get("profile_type", "bulb"))
        bf = float(data["b_f"]) if data.get("b_f") is not None else None
        tf = float(data["t_f"]) if data.get("t_f") is not None else None
        phi_w = float(data.get("phi_w_deg", 90.0))
    else:
        l_bdg = getattr(data, "l_bdg", 2.40)
        tw = getattr(data, "t_w", getattr(data, "t_wa", 10.0))
        hw = getattr(data, "h_w", 200.0)
        tp = getattr(data, "t_p", 12.0)
        ptype = getattr(data, "profile_type", "bulb")
        bf = getattr(data, "b_f", None)
        tf = getattr(data, "t_f", None)
        phi_w = getattr(data, "phi_w_deg", 90.0)

    l_bdg = l_bdg / 1000.0 if l_bdg > 50.0 else l_bdg
    tw = 10.0 if tw is None else float(tw)
    bf = float(bf) if bf is not None else None
    tf = float(tf) if tf is not None else None

    z_val, geom = calculate_effective_plastic_section_modulus(
        h_w=float(hw),
        t_w=float(tw),
        t_p=float(tp),
        l_bdg=float(l_bdg),
        profile_type=str(ptype),
        b_f=bf,
        t_f=tf,
        phi_w_deg=float(phi_w),
    )
    return {
        "Z_pl": round(z_val, 2),
        "Z_pl_calc": round(z_val, 2),
        "details": geom
    }


# =============================================================================
# 2. Markdown 规范计算报告生成
# =============================================================================
def generate_pressure_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成底部砰击设计压力 (P_SL) Markdown 规范计算报告"""
    p_sl = res.get("P_SL", 0.0)
    p_raw = res.get("P_SL_raw", p_sl)
    p_red = res.get("P_reduction", 0.0)
    c1 = res.get("c_1", 0.0)
    c2 = res.get("c_2", 0.0)
    x1 = res.get("x_1", 0.0)
    x_aft = res.get("x_aft_limit", 0.0)
    x_calc = res.get("x_applied", params.get("x", 20.0))
    bb_calc = res.get("B_B_applied", params.get("B_B", 11.5))
    bb_limit = res.get("B_B_limit", 11.5)
    tf_calc = res.get("T_F_applied", params.get("T_F", 4.8))
    geo = res.get("geo_factor", 0.0)
    in_zone = res.get("in_slamming_region", True)

    cond_raw = params.get("condition", "normal_ballast")
    cond_name = "正常压载工况 (Normal Ballast, TF-f)" if cond_raw == "normal_ballast" else "空舱营运工况 (Empty Ballast, TF-e)"

    warnings_list = res.get("warnings", [])
    warn_md = ""
    if warnings_list:
        items = "\n".join([f"> ⚠️ **约束提示**: {w}" for w in warnings_list])
        warn_md = f"\n{items}\n\n---\n"

    # 根据是否启用压载水扣减呈现标准公式或补充折减
    if p_red > 0:
        eq_block = f"""$$P_{{SL,base}} = \\frac{{c_1 \\cdot c_2}}{{T_F}} \\cdot B_B \\cdot \\left(0.56 - \\frac{{L}}{{1250}} - \\frac{{x}}{{L}}\\right) = \\frac{{{c1:.3f} \\cdot {c2:.2f}}}{{{tf_calc:.2f}}} \\cdot {bb_calc:.2f} \\cdot ({geo:.4f}) = {p_raw:.2f}\\text{{ kN/m}}^2$$

> ℹ️ **压载水内压力扣减 (DNV Pt.3 Ch.10 Sec.2 [2.1.2])**: 艏部压载舱水头 $h={params.get('h_ballast', 0.0):.2f}\\text{{ m}}$，扣减量 $P_{{red}} = 14 \\cdot h = {p_red:.2f}\\text{{ kN/m}}^2$。扣减后净设计压力 $P_{{SL}} = \\max(0, P_{{SL,base}} - P_{{red}}) = {p_sl:.2f}\\text{{ kN/m}}^2$。"""
        summary_psl_line = f"- **设计底部砰击压力 $P_{{SL}}$**: <span class=\"param-blue\">**{p_sl:.2f} kN/m²**</span> (基础砰击载荷: {p_raw:.2f} kN/m², 扣减压载水: -{p_red:.2f} kN/m²)"
        red_bullet = f"\n- **压载水内压力扣减**: <span class=\"param-blue\">**{p_red:.2f} kN/m²**</span> (已按 14·h 扣减)"
        ballast_rows = f"""| 扣减压载水压力 | - | `是 (扣减 14·h)` | 内部压载水内压力反向平衡 |
| 压载舱水头高度 | $h_{{ballast}}$ | `{params.get('h_ballast', 0.0)}` | m |"""
    else:
        eq_block = f"""$$P_{{SL}} = \\frac{{c_1 \\cdot c_2}}{{T_F}} \\cdot B_B \\cdot \\left(0.56 - \\frac{{L}}{{1250}} - \\frac{{x}}{{L}}\\right) = \\frac{{{c1:.3f} \\cdot {c2:.2f}}}{{{tf_calc:.2f}}} \\cdot {bb_calc:.2f} \\cdot ({geo:.4f}) = {p_sl:.2f}\\text{{ kN/m}}^2$$"""
        summary_psl_line = f"- **设计底部砰击压力 $P_{{SL}}$**: <span class=\"param-blue\">**{p_sl:.2f} kN/m²**</span>"
        red_bullet = ""
        ballast_rows = ""

    md = f"""### 船底设计砰击压力 (P_SL) 规范计算书

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [2.1]**  
> 评定状态: <span class="tag-pass">✔ 计算完成 (CALCULATED)</span>

---

#### 一、计算依据与设计压力判定

{eq_block}

{summary_psl_line}
- **砰击受荷区判定**: {'<span class="tag-pass">✔ 位于船底砰击有效受力区</span>' if in_zone else '<span class="tag-fail">✘ 超出尾界，不受砰击</span>'} (计算站位: <span class="param-blue">**x = {x_calc:.2f} m**</span>, 尾界: <span class="param-blue">**x_aft = {x_aft:.2f} m**</span>)
- **船长系数 $c_1$**: <span class="param-blue">**{c1:.3f}**</span> | **吃水深度影响系数 $c_2$**: <span class="param-blue">**{c2:.2f}**</span>
- **底宽取值 $B_B$**: <span class="param-blue">**{bb_calc:.2f} m**</span> (规范上限限值: **{bb_limit:.2f} m**)
- **纵向平台期起始边界 $x_1$**: <span class="param-blue">**{x1:.2f} m**</span> (实际采用计算站位: <span class="param-blue">**{x_calc:.2f} m**</span>)
- **砰击影响区尾部边界 $x_{{aft}}$**: <span class="param-blue">**{x_aft:.2f} m**</span>{red_bullet}

{warn_md}
#### 二、设计输入参数表

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 规范船长 | $L$ | `{params.get('L', 200.0)}` | m |
| 船体型宽 | $B$ | `{params.get('B', 32.2)}` | m |
| 艏端设计吃水 | $T_F$ | `{params.get('T_F', 4.8)}` | m ({cond_name}) |
| 船底计算宽度 | $B_B$ | `{params.get('B_B', 11.5)}` | m (基线上方 0.15 TF 高度处底宽) |
| 截面距艏端距离 | $x$ | `{params.get('x', 20.0)}` | m (距艏端 F.E. 纵向距离) |
| 方形系数 | $C_B$ | `{params.get('Cb', 0.80)}` | - (Block Coefficient) |
| 压载工况类别 | - | `{cond_name}` | 决定吃水 TF 计算工况 |
{ballast_rows}

---

#### 三、规范约束条件与中间计算量推导

1. **船长系数 $c_1$**:
   - 当 $L \\le 150\\text{{ m}}$ 时: $c_1 = L^{{1/3}}$
   - 当 $L > 150\\text{{ m}}$ 时: $c_1 = (225 - 0.5L)^{{1/3}} = (225 - 0.5 \\times {params.get('L', 200.0)})^{{1/3}} = {c1:.3f}$
2. **吃水深度影响系数 $c_2$ 与深度约束**:
   - $c_2 = 1675 \\cdot (1 - \\frac{{20 \\cdot T_F}}{{L}}) = 1675 \\cdot (1 - \\frac{{20 \\times {tf_calc:.2f}}}{{{params.get('L', 200.0)}}}) = {c2:.2f}$
   - 若 $20 T_F / L \\ge 1.0$ (即 $T_F \\ge 0.05 L$)，吃水极深不发生剧烈脱空，规范取 $c_2 = 0, P_{{SL}} = 0$。
3. **底宽上限约束**:
   - $B_B$ 不得大于 $\\min(1.35 T_F, 0.55 \\sqrt{{L}}) = \\min({1.35*tf_calc:.2f}, {0.55*math.sqrt(float(params.get('L', 200.0))):.2f}) = {bb_limit:.2f}\\text{{ m}}$。
4. **纵向计算位置与平台期边界 $x_1$**:
   - $x_1 = \\left[1.2 - C_B^{{1/3}} - \\frac{{L}}{{2500}}\\right] \\cdot L = {x1:.2f}\\text{{ m}}$。规范规定 $x$ 计算中无需取小于 $x_1$，即包络取 $\\max(x, x_1) = {x_calc:.2f}\\text{{ m}}$。
5. **砰击区尾部边界**:
   - $x_{{aft}} = \\left(0.56 - \\frac{{L}}{{1250}}\\right) \\cdot L = {x_aft:.2f}\\text{{ m}}$。所选截面 $x={params.get('x', 20.0)}\\text{{ m}}$ {'≤ 尾界，在砰击区内' if in_zone else '> 尾界，超出砰击影响区'}。
"""
    return md


def generate_plating_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成外底板格厚度校核 Markdown 规范计算报告"""
    is_comp = res.get("is_compliant", True)
    status_tag = '<span class="tag-pass">✔ 校核合格 (COMPLIANT)</span>' if is_comp else '<span class="tag-fail">✘ 尺寸不足 (NON-COMPLIANT)</span>'

    p_sl = float(params.get("P_SL", 250.0))
    t_net = res.get("t_net", 0.0)
    t_gross = res.get("t_gross_req", 0.0)
    t_act = res.get("t_provided_gross", params.get("t_provided_gross", 0.0))
    t_corr = res.get("t_corr", params.get("t_corr", 1.5))
    ka = res.get("k_a", 1.0)
    ka1 = res.get("k_a1", 1.1)
    ka2 = res.get("k_a2", 0.4)
    b_val = float(params.get("b", 700.0))
    a_val = float(params.get("a", 2400.0))
    reh = float(params.get("ReH", 235.0))
    cd = float(params.get("Cd", 1.5))

    ratio = (float(t_act) / t_gross) if (t_gross > 0 and t_act) else 1.0

    md = f"""### 船底外板厚度校核规范计算书 (Bottom Plating Scantling)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.1] **  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **规范要求最小净厚度 $t_{{net}}$**: <span class="param-blue">**{t_net:.2f} mm**</span>
- **规范要求最小毛厚度 $t_{{gross,req}}$**: <span class="param-blue">**{t_gross:.2f} mm**</span> (腐蚀裕量 $t_{{corr}} = {t_corr:.1f}\\text{{ mm}}$)
- **实际提供设计毛厚度 $t_{{act}}$**: <span class="param-{'blue' if is_comp else 'red'}">**{float(t_act):.2f} mm**</span>
- **板厚安全裕量比 ($t_{{act}} / t_{{gross,req}}$)**: <span class="param-{'blue' if is_comp else 'red'}">**{ratio:.3f}**</span> ({'✔ 满足规范要求' if is_comp else '✘ 不满足规范要求，需加厚'})
- **长宽比修正系数 $k_a$**: <span class="param-blue">**{ka:.4f}**</span> (短长比 $b/a = {b_val/a_val:.3f}$)

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 底部砰击压力 | $P_{{SL}}$ | `{p_sl:.2f}` | $\\text{{kN/m}}^2$ |
| 板格计算压力 | $P_{{pl}}$ | `{p_sl:.2f}` | $\\text{{kN/m}}^2$ (按规范 $P_{{pl}} = P_{{SL}}$) |
| 板格短边 / 肋距 | $b$ | `{b_val:.0f}` | mm |
| 板格长边 / 跨距 | $a$ | `{a_val:.0f}` | mm |
| 钢材屈服极限 | $R_{{eH}}$ | `{reh:.0f}` | $\\text{{N/mm}}^2$ |
| 设计许用应力系数 | $C_d$ | `{cd:.2f}` | 规范取 1.50 |
| 腐蚀裕量 | $t_{{corr}}$ | `{t_corr:.1f}` | mm |
| 实际提供毛板厚 | $t_{{act}}$ | `{float(t_act):.1f}` | mm |

---

#### 三、规范公式推导过程

根据 DNV Pt.3 Ch.10 Sec.2 [3.1]，船底外板板格最小净厚度计算公式为：

$$k_a = \\left(k_{{a1}} - 0.25 \\cdot k_{{a2}}\\right)^2 = \\left(1.10 - 0.25 \\cdot {ka2:.4f}\\right)^2 = {ka:.4f}$$

$$t_{{net}} = 0.0158 \\cdot k_a \\cdot b \\cdot \\sqrt{{\\frac{{P_{{pl}}}}{{C_d \\cdot R_{{eH}}}}}} = 0.0158 \\times {ka:.4f} \\times {b_val:.0f} \\times \\sqrt{{\\frac{{{p_sl:.2f}}}{{{cd:.2f} \\times {reh:.0f}}}}} = {t_net:.2f}\\text{{ mm}}$$

$$t_{{gross,req}} = t_{{net}} + t_{{corr}} = {t_net:.2f} + {t_corr:.1f} = {t_gross:.2f}\\text{{ mm}}$$

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 结论判定 |
| :--- | :--- | :--- | :--- | :--- |
| 外底板毛厚度 $t$ | **`{t_gross:.2f} mm`** | <span class="param-{'blue' if is_comp else 'red'}">**`{float(t_act):.2f} mm`**</span> | **`{ratio:.3f}`** | {'<span class="tag-pass">PASS</span>' if is_comp else '<span class="tag-fail">FAIL</span>'} |
"""
    return md


def generate_stiffener_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成底部纵骨尺寸与模数校核 Markdown 规范计算报告"""
    tw_comp = res.get("t_w_compliant", True)
    z_comp = res.get("Z_compliant", True)
    all_pass = (tw_comp is not False) and (z_comp is not False)
    status_tag = '<span class="tag-pass">✔ 骨材腹板与模数全合格 (PASS)</span>' if all_pass else '<span class="tag-fail">✘ 骨材存在尺寸超限项 (FAIL)</span>'

    p_sl = float(params.get("P_SL", 250.0))
    p_st = res.get("P_st", 0.5 * p_sl)
    tw_req = res.get("t_w_req", 0.0)
    tw_act = res.get("t_wa", params.get("t_wa", 0.0))
    z_req = res.get("Z_pl_req", 0.0)
    z_act = res.get("Z_pl_act") or res.get("Z_pl_calc") or params.get("Z_pl_act") or 0.0
    z_bend = res.get("Z_pl_bend", 0.0)
    z_shear = res.get("Z_pl_shear_add", 0.0)
    z_calc = res.get("Z_pl_calc")
    prof = res.get("profile_type", params.get("profile_type", "bulb"))

    s_val = float(params.get("s", 0.65))
    s_m = s_val / 1000.0 if s_val > 10.0 else s_val
    s_mm = s_m * 1000.0
    l_bdg_val = float(params.get("l_bdg", 2.4))
    l_bdg_m = l_bdg_val / 1000.0 if l_bdg_val > 50.0 else l_bdg_val
    l_bdg_mm = l_bdg_m * 1000.0
    l_shr_val = float(params.get("l_shr", 2.0))
    l_shr_m = l_shr_val / 1000.0 if l_shr_val > 50.0 else l_shr_val
    l_shr_mm = l_shr_m * 1000.0
    d_shr = float(params.get("d_shr", 250.0))
    hw = float(params.get("h_w", 250.0))
    tp = float(params.get("t_p", 16.0))
    reh = float(params.get("ReH", 355.0))
    tau_eh = reh / math.sqrt(3.0)
    phiw = float(params.get("phi_w_deg", params.get("phi_w", 90.0)))
    f_pl = float(params.get("f_pl", 16.0))
    f_shr = float(params.get("f_shr", 0.70))
    n_s = float(params.get("n_s", 2.0))

    ratio_tw = (float(tw_act) / tw_req) if tw_req > 0 and tw_act else 1.0
    ratio_z = (float(z_act) / z_req) if z_req > 0 and z_act else 1.0

    z_calc_bullet = f"\n- **截面尺寸理论推导塑性模数 $Z_{{pl,calc}}$**: <span class=\"param-blue\">**{z_calc:.2f} cm³**</span>" if z_calc else ""

    md = f"""### 船底纵骨尺寸与塑性抵抗矩规范计算书 (Bottom Stiffener Scantling)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.2] & Pt.3 Ch.3 Sec.2 [1.4]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **骨材设计压力 $P_{{st}} = 0.5 \\cdot P_{{SL}}$**: <span class="param-blue">**{p_st:.2f} kN/m²**</span>
- **腹板净厚度要求 $t_{{w,req}}$**: <span class="param-blue">**{tw_req:.2f} mm**</span> vs 实际提供: <span class="param-{'blue' if tw_comp else 'red'}">**{float(tw_act):.2f} mm**</span> (裕量比: <span class="param-{'blue' if tw_comp else 'red'}">**{ratio_tw:.3f}**</span>)
- **要求塑性模数 $Z_{{pl,req}}$**: <span class="param-blue">**{z_req:.2f} cm³**</span> (纯弯项: **{z_bend:.2f} cm³**, 剪力附加项: **{z_shear:.2f} cm³**)
- **实际有效塑性模数 $Z_{{pl,act}}$**: <span class="param-{'blue' if z_comp else 'red'}">**{float(z_act):.2f} cm³**</span> (裕量比: <span class="param-{'blue' if z_comp else 'red'}">**{ratio_z:.3f}**</span>){z_calc_bullet}

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 底部砰击压力 | $P_{{SL}}$ | `{p_sl:.2f}` | $\\text{{kN/m}}^2$ |
| 骨材设计压力 | $P_{{st}}$ | `{p_st:.2f}` | $\\text{{kN/m}}^2$ ($P_{{st}} = 0.5 \\cdot P_{{SL}}$) |
| 骨材布置间距 | $s$ | `{s_m:.2f}` | m ({s_mm:.0f} mm) |
| 弯曲有效跨距 | $l_{{bdg}}$ | `{l_bdg_m:.2f}` | m ({l_bdg_mm:.0f} mm) |
| 剪切有效跨距 | $l_{{shr}}$ | `{l_shr_m:.2f}` | m ({l_shr_mm:.0f} mm) |
| 型材类型 | - | `{prof}` | 型材截面形式 |
| 腹板高度 / 剪切深度 | $h_w, d_{{shr}}$ | `{hw:.0f}, {d_shr:.0f}` | mm |
| 带板有效净厚度 | $t_p$ | `{tp:.1f}` | mm |
| 腹板安装夹角 | $\\varphi_w$ | `{phiw:.1f}` | deg |
| 钢材屈服极限 | $R_{{eH}}$ | `{reh:.0f}` | $\\text{{N/mm}}^2$ (剪切极限 $\\tau_{{eH}} = {tau_eh:.1f}\\text{{ N/mm}}^2$) |
| 腐蚀裕量 | $t_{{corr}}$ | `{float(params.get('t_corr', 1.5)):.1f}` | mm |
| 弯曲跨度固定系数 | $f_{{pl}}$ | `{f_pl:.1f}` | 塑性弯矩系数 (两端连续固支取 16.0) |
| 剪力分布系数 | $f_{{shr}}$ | `{f_shr:.2f}` | 端部剪力分布系数 (连续支承取 0.70) |
| 端部支撑系数 | $n_s$ | `{n_s:.1f}` | 两端连续固支取 2.0 |
| 是否设防倾肘板 | - | `{'是' if bool(params.get('has_tripping_bracket', False)) else '否'}` | 侧扭屈曲折减判定 |
| 实际腹板净厚 | $t_{{wa}}$ | `{float(tw_act):.2f}` | mm |
| 实际提供塑性模数 | $Z_{{pl,act}}$ | `{float(z_act):.2f}` | $\\text{{cm}}^3$ |

---

#### 三、规范公式推导过程

根据 DNV Pt.3 Ch.10 Sec.2 [3.2]，底部骨材抗剪腹板厚度与抗弯塑性模数公式为：

$$t_{{w,req}} = \\frac{{1000 \\cdot f_{{shr}} \\cdot P_{{st}} \\cdot s \\cdot l_{{shr}}}}{{d_{{shr}} \\cdot \\tau_{{eH}}}} = \\frac{{1000 \\times {f_shr:.2f} \\times {p_st:.2f} \\times {s_m:.3f} \\times {l_shr_m:.2f}}}{{{d_shr:.0f} \\times {tau_eh:.1f}}} = {tw_req:.2f}\\text{{ mm}}$$

$$Z_{{pl,bend}} = \\frac{{1000 \\times 1.2 \\cdot P_{{st}} \\cdot s \\cdot l_{{bdg}}^2}}{{f_{{pl}} \\cdot R_{{eH}}}} = \\frac{{1200 \\times {p_st:.2f} \\times {s_m:.3f} \\times {l_bdg_m:.2f}^2}}{{{f_pl:.1f} \\times {reh:.0f}}} = {z_bend:.2f}\\text{{ cm}}^3$$

$$Z_{{pl,req}} = Z_{{pl,bend}} + Z_{{pl,shear}} = {z_bend:.2f} + {z_shear:.2f} = {z_req:.2f}\\text{{ cm}}^3$$

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 结论判定 |
| :--- | :--- | :--- | :--- | :--- |
| 腹板净厚度 $t_w$ | **`{tw_req:.2f} mm`** | <span class="param-{'blue' if tw_comp else 'red'}">**`{float(tw_act):.2f} mm`**</span> | **`{ratio_tw:.3f}`** | {'<span class="tag-pass">PASS</span>' if tw_comp else '<span class="tag-fail">FAIL</span>'} |
| 塑性模数 $Z_{{pl}}$ | **`{z_req:.2f} cm³`** | <span class="param-{'blue' if z_comp else 'red'}">**`{float(z_act):.2f} cm³`**</span> | **`{ratio_z:.3f}`** | {'<span class="tag-pass">PASS</span>' if z_comp else '<span class="tag-fail">FAIL</span>'} |
"""
    return md


def generate_psm_report_markdown(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    """生成双层底主要支撑构件 PSM (实肋板/纵桁) Markdown 规范计算报告"""
    tw_comp = res.get("tw_compliant", res.get("t_w_compliant", True))
    ashr_comp = res.get("Ashr_compliant", res.get("A_shr_compliant", True))
    z_comp = res.get("stress_compliant", res.get("Z_compliant", True))
    all_pass = (tw_comp is not False) and (ashr_comp is not False) and (z_comp is not False)
    status_tag = '<span class="tag-pass">✔ 双层底强构件全合格 (PASS)</span>' if all_pass else '<span class="tag-fail">✘ 强构件存在超限项 (FAIL)</span>'

    p_sl = float(params.get("P_SL", 250.0))
    p_psm = res.get("P_PSM", 0.4 * p_sl)
    l1 = float(params.get("l_1", 3.0))
    l2 = float(params.get("l_2", 3.0))
    s_psm = (l1 + l2) / 2.0
    l_bdg = float(params.get("l_bdg", 3.0))
    l_shr = float(params.get("l_shr", 3.0))
    sw = float(params.get("s_w", 800.0))
    if sw <= 10.0:
        sw = sw * 1000.0
    l_ship = float(params.get("L", 200.0))
    l_applies = l_ship > 90.0

    f_bdg = float(params.get("f_bdg", 12.0))
    f_shr = float(params.get("f_shr", 0.50))
    reh = float(params.get("ReH", 235.0))
    tau_eh = reh / math.sqrt(3.0)

    tw_req = float(res.get("t_w_min") or res.get("t_w_req") or 0.0)
    tw_act_val = float(res.get("t_w_act") or params.get("t_w_act") or 0.0)
    ashr_req = float(res.get("A_shr_req") or 0.0)
    ashr_act_val = float(res.get("A_shr_off") or params.get("A_shr_off") or 0.0)
    z_req = float(res.get("Z_req") or 0.0)
    z_act_val = float(res.get("Z_off") or params.get("Z_off") or 0.0)

    hw = float(res.get("h_w") or params.get("h_w") or 800.0)
    tf = float(res.get("t_f") or params.get("t_f") or 15.0)
    tp = float(res.get("t_p") or params.get("t_p") or 16.0)
    bf = float(res.get("b_f") or params.get("b_f") or 250.0)
    bp = float(res.get("b_p") or params.get("b_p") or 800.0)
    z_na = res.get("z_NA")
    iy_cm4 = res.get("Iy_cm4")
    z_off_calc = res.get("Z_off_calc")
    phiw = float(res.get("phi_w_deg") or params.get("phi_w_deg") or 90.0)

    ashr_0_val = float(res.get("A_shr_0") if res.get("A_shr_0") is not None else ((hw + tf + tp) * tw_act_val * 0.01))

    sigma_act = res.get("sigma_act")
    sigma_perm = res.get("sigma_perm", reh)
    tau_act = res.get("tau_act")
    tau_perm = res.get("tau_perm", round(tau_eh, 2))

    ratio_tw = (tw_act_val / tw_req) if (tw_req > 0 and tw_act_val > 0) else 1.0
    ratio_ashr = (ashr_act_val / ashr_req) if (ashr_req > 0 and ashr_act_val > 0) else 1.0
    ratio_z = (z_act_val / z_req) if (z_req > 0 and z_act_val > 0) else 1.0

    tau_row_md = ""
    if tau_act is not None:
        tau_tag = '<span class="tag-pass">PASS</span>' if tau_act <= tau_perm else '<span class="tag-fail">FAIL</span>'
        tau_ratio = (tau_perm / tau_act) if tau_act > 0 else 1.0
        tau_row_md = f"| 腹板剪应力 $\\tau$ | `{tau_perm:.2f} N/mm²` | `{tau_act:.2f} N/mm²` | `{tau_ratio:.3f}` | {tau_tag} |\n"

    sigma_row_md = ""
    if sigma_act is not None:
        sig_tag = '<span class="tag-pass">PASS</span>' if sigma_act <= sigma_perm else '<span class="tag-fail">FAIL</span>'
        sig_ratio = (sigma_perm / sigma_act) if sigma_act > 0 else 1.0
        sigma_row_md = f"| 面板弯曲正应力 $\\sigma$ | `{sigma_perm:.2f} N/mm²` | `{sigma_act:.2f} N/mm²` | `{sig_ratio:.3f}` | {sig_tag} |\n"

    phi_w_note = f"当 $\\phi_w = {phiw:.1f}^\\circ < 75^\\circ$ 时取倾斜折减: $A_{{shr,off}} = A_{{shr-0}} \\cdot \\sin(\\phi_w) = {ashr_act_val:.2f}\\text{{ cm}}^2$" if phiw < 75.0 else f"当 $\\phi_w = {phiw:.1f}^\\circ \\ge 75^\\circ$ 时无需角度折减: $A_{{shr,off}} = A_{{shr-0}} = {ashr_act_val:.2f}\\text{{ cm}}^2$"

    md = f"""### 双层底主要支撑构件 (实肋板/纵桁) 规范计算书

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.3] & Pt.3 Ch.3 Sec.7 [1.4.6]**  
> 评定状态: {status_tag}

---

#### 一、校核判定结论

- **双层底 PSM 设计载荷 $P_{{PSM}} = 0.4 \\cdot P_{{SL}}$**: <span class="param-blue">**{p_psm:.2f} kN/m²**</span> (有效承载带宽度 $S = {s_psm:.2f}\\text{{ m}}$)
- **适用船长范围判断**: {'<span class="tag-pass">✔ 满足 L > 90m 规范适用规定</span>' if l_applies else '<span class="tag-fail">⚠️ 船长 L ≤ 90m，规范主要适用于 L > 90m 船舶</span>'} (当前 $L={l_ship:.1f}\\text{{ m}}$)
- **腹板最小净厚度要求 $t_{{w,min}}$**: <span class="param-blue">**{tw_req:.2f} mm**</span> vs 实际提供: <span class="param-{'blue' if tw_comp else 'red'}">**{tw_act_val:.2f} mm**</span> (裕量比: <span class="param-{'blue' if tw_comp else 'red'}">**{ratio_tw:.3f}**</span>)
- **要求剪切截面积 $A_{{shr,req}}$**: <span class="param-blue">**{ashr_req:.2f} cm²**</span> vs 实际有效 $A_{{shr,off}}$: <span class="param-{'blue' if ashr_comp else 'red'}">**{ashr_act_val:.2f} cm²**</span> (基准截面 $A_{{shr-0}} = {ashr_0_val:.2f}\\text{{ cm}}^2$, 裕量比: <span class="param-{'blue' if ashr_comp else 'red'}">**{ratio_ashr:.3f}**</span>)
- **要求剖面模数 $Z_{{req}}$**: <span class="param-blue">**{z_req:.2f} cm³**</span> vs 实际提供: <span class="param-{'blue' if z_comp else 'red'}">**{z_act_val:.2f} cm³**</span> (裕量比: <span class="param-{'blue' if z_comp else 'red'}">**{ratio_z:.3f}**</span>)

---

#### 二、设计输入参数

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :--- | :--- | :--- |
| 底部砰击压力 | $P_{{SL}}$ | `{p_sl:.2f}` | $\\text{{kN/m}}^2$ |
| 强构件有效跨距 | $l_{{bdg}}, l_{{shr}}$ | `{l_bdg:.2f}, {l_shr:.2f}` | m (有效弯曲与剪切跨距) |
| 相邻主跨距 $l_1, l_2$ | $l_1, l_2$ | `{l1:.2f}, {l2:.2f}` | m (有效承载宽度 $S={s_psm:.2f}\\text{{ m}}$) |
| 腹板加筋间距 | $s_w$ | `{sw:.0f}` | mm (防失稳加筋间距) |
| 弯矩系数 | $f_{{bdg}}$ | `{f_bdg:.1f}` | 连续支承取 12.0，简支取 10.0 (强制下限 ≥ 10) |
| 剪力系数 | $f_{{shr}}$ | `{f_shr:.2f}` | 规范明确取 0.50 |
| 钢材屈服极限 | $R_{{eH}}$ | `{reh:.0f}` | $\\text{{N/mm}}^2$ (许用剪力 $\\tau_{{eH}} = {tau_eh:.1f}\\text{{ N/mm}}^2$) |
| 腹板设计高度 | $h_w$ | `{hw:.1f}` | mm (实肋板/纵桁腹板高度) |
| 腹板实际净厚度 | $t_{{w,act}}$ | `{tw_act_val:.1f}` | mm |
| 面板设计净宽 | $b_f$ | `{bf:.1f}` | mm (翼缘面板净宽度) |
| 面板实际净厚度 | $t_f$ | `{tf:.1f}` | mm (翼缘面板净厚度) |
| 附连带板计算宽度 | $b_p$ | `{bp:.1f}` | mm (DNV 有效带板宽度) |
| 带板实际净厚度 | $t_p$ | `{tp:.1f}` | mm (外底板有效净厚度) |
| 腹板倾斜夹角 | $\\phi_w$ | `{phiw:.1f}` | deg (垂直安装为 90°) |
| 实际有效剪切面积 | $A_{{shr,off}}$ | `{ashr_act_val:.2f}` | $\\text{{cm}}^2$ |
| 实际剖面抵抗矩 | $Z_{{off}}$ | `{z_act_val:.1f}` | $\\text{{cm}}^3$ |

---

#### 三、规范公式推导过程


根据 DNV Pt.3 Ch.10 Sec.2 [3.3] 及 Pt.3 Ch.3 Sec.7 [1.4.6]，双层底实肋板与纵桁构件尺寸及有效剪切面积计算公式为：

$$t_{{w,min}} = \\frac{{s_w}}{{100}} \\cdot \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = \\frac{{{sw:.0f}}}{{100}} \\times \\sqrt{{\\frac{{{reh:.0f}}}{{235}}}} = {tw_req:.2f}\\text{{ mm}}$$

$$A_{{shr,req}} = \\frac{{10 \\cdot f_{{shr}} \\cdot P_{{PSM}} \\cdot S \\cdot l_{{shr}}}}{{\\tau_{{eH}}}} = \\frac{{10 \\times {f_shr:.2f} \\times {p_psm:.2f} \\times {s_psm:.2f} \\times {l_shr:.2f}}}{{{tau_eh:.1f}}} = {ashr_req:.2f}\\text{{ cm}}^2$$

$$Z_{{req}} = \\frac{{1000 \\cdot P_{{PSM}} \\cdot S \\cdot l_{{bdg}}^2}}{{f_{{bdg}} \\cdot R_{{eH}}}} = \\frac{{1000 \\times {p_psm:.2f} \\times {s_psm:.2f} \\times {l_bdg:.2f}^2}}{{{f_bdg:.1f} \\times {reh:.0f}}} = {z_req:.2f}\\text{{ cm}}^3$$

根据 DNV Pt.3 Ch.3 Sec.7 [1.4.6]，主要支撑构件垂直剪切基准截面积 $A_{{shr-0}}$ 与有效剪切面积 $A_{{shr,off}}$ 为：

$$A_{{shr-0}} = (h_w + t_f + t_p) \\cdot t_{{w,act}} \\cdot 10^{{-2}} = ({hw:.1f} + {tf:.1f} + {tp:.1f}) \\times {tw_act_val:.1f} \\times 10^{{-2}} = {ashr_0_val:.2f}\\text{{ cm}}^2$$

- {phi_w_note}

**含带板主要支撑构件截面抗弯模数理论推导 (中性轴积分与移轴定理)**：
- 截面构成：附连带板 $b_p \\times t_p = {bp:.1f} \\times {tp:.1f}\\text{{ mm}}^2$，腹板 $h_w \\times t_{{w,act}} = {hw:.1f} \\times {tw_act_val:.1f}\\text{{ mm}}^2$，翼缘面板 $b_f \\times t_f = {bf:.1f} \\times {tf:.1f}\\text{{ mm}}^2$
- 组合截面中性轴高度 $z_{{NA}}$：${f'{z_na:.2f}' if z_na is not None else '-'} \\text{{ mm}}$ (自带板外表面起算)
- 截面抗弯惯性矩 $I_y$：${f'{iy_cm4:.1f}' if iy_cm4 is not None else '-'} \\text{{ cm}}^4$
- 理论净弹性抗弯模数 $Z_{{calc}}$：${f'{z_off_calc:.1f}' if z_off_calc is not None else '-'} \\text{{ cm}}^3$

| 检验项目 | 规范要求值 | 实际提供值 | 安全裕量比 | 结论判定 |
| :--- | :--- | :--- | :--- | :--- |
| 腹板最小净厚度 $t_w$ | **`{tw_req:.2f} mm`** | <span class="param-{'blue' if tw_comp else 'red'}">**`{tw_act_val:.2f} mm`**</span> | **`{ratio_tw:.3f}`** | {'<span class="tag-pass">PASS</span>' if tw_comp else '<span class="tag-fail">FAIL</span>'} |
| 垂直剪切基准面积 $A_{{shr-0}}$ | - | **`{ashr_0_val:.2f} cm²`** | - | 理论截面面积 |
| 有效剪切面积 $A_{{shr,off}}$ | **`{ashr_req:.2f} cm²`** | <span class="param-{'blue' if ashr_comp else 'red'}">**`{ashr_act_val:.2f} cm²`**</span> | **`{ratio_ashr:.3f}`** | {'<span class="tag-pass">PASS</span>' if ashr_comp else '<span class="tag-fail">FAIL</span>'} |
| 截面剖面模数 $Z$ | **`{z_req:.2f} cm³`** | <span class="param-{'blue' if z_comp else 'red'}">**`{z_act_val:.2f} cm³`**</span> | **`{ratio_z:.3f}`** | {'<span class="tag-pass">PASS</span>' if z_comp else '<span class="tag-fail">FAIL</span>'} |
{tau_row_md}{sigma_row_md}"""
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
    sw = float(params.get("s_w") or params.get("b_panel") or 800.0)

    sec_res = calculate_psm_section_properties(
        h_w=hw, t_w=tw, b_f=bf, t_f=tf, t_p=tp,
        b_p=bp, phi_w_deg=phiw, l_1=l1, l_2=l2, l_bdg=lbdg, b_panel=sw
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
        "b_f": sec_res["b_f"],
        "h_w": hw,
        "t_w_act": tw,
        "t_f": tf,
        "t_p": tp,
        "phi_w_deg": phiw,
        "formula": "Z_off = I_y / ((tp + hw + tf) - z_NA) * 10^-3 (cm³), A_shr_0 = (hw + tf + tp) * tw * 10^-2 (cm²)"
    }


# =============================================================================
# 3. 统一单工况计算入口 (挂载 Markdown 报告)
# =============================================================================
def calculate_submodule(submodule_key: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """执行单工况计算并生成富文本规范计算报告"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    calc_func = REGISTRY.get_calc_func(_ENGINE, mod_id)
    if not calc_func:
        raise ValueError(f"未找到对应的计算函数: {submodule_key}")

    calc_params = dict(params)
    res = calc_func(**calc_params)

    # 针对 PSM 模块，若提供了 A_shr_off 或 Z_off，确保判定布尔值完整生成
    if mod_id == "bottom_psm_scantling":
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
        res["is_compliant"] = (res.get("t_w_compliant", True) is not False) and (res.get("A_shr_compliant", True) is not False) and (res.get("Z_compliant", True) is not False)

    elif mod_id == "bottom_stiffener_scantling":
        res["is_compliant"] = (res.get("t_w_compliant", True) is not False) and (res.get("Z_compliant", True) is not False)

    # 生成对应的 Markdown 计算书并注入返回对象
    if mod_id == "bottom_slamming_pressure":
        res["report_md"] = generate_pressure_report_markdown(params, res)
    elif mod_id == "bottom_plating_scantling":
        res["report_md"] = generate_plating_report_markdown(params, res)
    elif mod_id == "bottom_stiffener_scantling":
        res["report_md"] = generate_stiffener_report_markdown(params, res)
    elif mod_id == "bottom_psm_scantling":
        res["report_md"] = generate_psm_report_markdown(params, res)

    return res


# =============================================================================
# 4. 专业 Word (.docx) 规范计算书生成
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


def generate_bottom_slamming_docx(submodule: str, title: str, input_data: Dict[str, Any], result_data: Dict[str, Any]) -> io.BytesIO:
    """
    生成船底砰击校核专业 Word (.docx) 规范计算书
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

    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    sub_key = SUBMODULE_MAP.get(submodule, submodule)
    doc_title = title or SUBMODULE_TITLES.get(sub_key, "船底砰击载荷与构件校核计算书")

    # 1. 标题与副标题
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(doc_title)
    apply_run_font(r_title, size_pt=16.0, bold=True, color_rgb=RGBColor(30, 64, 175))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.2")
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
    # 一、设计输入参数表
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

        name, sym, unit, desc = _resolve_param_meta(k, v, sub_key)

        p0 = row.cells[0].paragraphs[0]
        apply_run_font(p0.add_run(name), size_pt=11.0)

        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        apply_run_font(p1.add_run(sym), size_pt=11.0, bold=True)

        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        val_str = f"{v:.3f}" if isinstance(v, float) else str(v)
        apply_run_font(p2.add_run(val_str), size_pt=11.0, bold=True)

        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        apply_run_font(p3.add_run(unit if unit != "-" else "无量纲"), size_pt=10.5)

        p4 = row.cells[4].paragraphs[0]
        apply_run_font(p4.add_run(desc if desc != "-" else "设计输入基准"), size_pt=10.0, color_rgb=RGBColor(71, 85, 105))

    doc.add_paragraph()

    # =========================================================================
    # 二、规范计算与校核结果表
    # =========================================================================
    p_h2 = doc.add_paragraph()
    r_h2 = p_h2.add_run("二、规范计算与校核结果表")
    apply_run_font(r_h2, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

    t_out = doc.add_table(rows=1, cols=5)
    t_out.style = 'Table Grid'
    t_out.alignment = WD_TABLE_ALIGNMENT.CENTER

    headers_out = ["指标名称与校核项目", "规范符号", "计算数值", "工程单位", "规范判定结论与依据"]
    col_widths_out = [Inches(2.2), Inches(0.9), Inches(1.1), Inches(0.9), Inches(2.1)]

    for i, h in enumerate(headers_out):
        c = t_out.cell(0, i)
        c.width = col_widths_out[i]
        _set_cell_margins(c)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        apply_run_font(r, size_pt=11.5, bold=True)

    for k, v in result_data.items():
        if str(k).startswith("_") or k in ("report_md", "notes", "warnings"):
            continue
        row = t_out.add_row()
        for idx, w in enumerate(col_widths_out):
            row.cells[idx].width = w
            _set_cell_margins(row.cells[idx])

        name, sym, unit, desc = _resolve_param_meta(k, v, sub_key)

        p0 = row.cells[0].paragraphs[0]
        apply_run_font(p0.add_run(name), size_pt=11.0)

        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        apply_run_font(p1.add_run(sym), size_pt=11.0, bold=True)

        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if isinstance(v, bool):
            val_str = "PASS" if v else "FAIL"
        elif isinstance(v, float):
            val_str = f"{v:.3f}"
        else:
            val_str = str(v)
        apply_run_font(p2.add_run(val_str), size_pt=11.0, bold=True)

        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        apply_run_font(p3.add_run(unit if unit != "-" else "状态判定"), size_pt=10.5)

        p4 = row.cells[4].paragraphs[0]
        note_str = desc
        if v is True:
            note_str = "✔ 完全符合 DNV 规范规定要求 (PASS)"
        elif v is False:
            note_str = "✘ 尺寸不足或应力超限 (FAIL)"
        elif "ratio" in k and isinstance(v, (int, float)):
            note_str = f"安全裕量充足 (裕量比 = {v:.3f})" if v >= 1.0 else f"安全裕量不足 (裕量比 = {v:.3f} < 1.0)"
        apply_run_font(p4.add_run(note_str), size_pt=10.0, color_rgb=RGBColor(71, 85, 105))

    # 3. 规范尾注与说明
    notes_txt = result_data.get("notes") or result_data.get("warnings")
    if notes_txt:
        doc.add_paragraph()
        p_n = doc.add_paragraph()
        r_nh = p_n.add_run("三、规范计算详细说明与工程建议\n")
        apply_run_font(r_nh, size_pt=12.0, bold=True, color_rgb=RGBColor(30, 41, 59))
        if isinstance(notes_txt, list):
            for item in notes_txt:
                r_item = p_n.add_run(f"• {item}\n")
                apply_run_font(r_item, size_pt=10.5, color_rgb=RGBColor(71, 85, 105))
        else:
            r_nb = p_n.add_run(str(notes_txt))
            apply_run_font(r_nb, size_pt=10.5, color_rgb=RGBColor(71, 85, 105))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 5. 批量 Excel 计算与导出
# =============================================================================
def get_template_sample_data(submodule_key: str) -> List[Dict[str, Any]]:
    """获取标准 Excel 填报模板示例数据"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)

    if mod_id == "bottom_slamming_pressure":
        return [
            {
                "x": 15.0,
                "T_F": 4.8,
                "B_B": 11.5,
                "B": 32.2,
                "L": 200.0,
                "Cb": 0.8,
                "condition": "normal_ballast",
                "has_ballast_reduction": False,
                "h_ballast": 0.0
            },
            {
                "x": 25.0,
                "T_F": 4.5,
                "B_B": 12.0,
                "B": 32.2,
                "L": 200.0,
                "Cb": 0.8,
                "condition": "normal_ballast",
                "has_ballast_reduction": True,
                "h_ballast": 2.5
            }
        ]
    elif mod_id == "bottom_plating_scantling":
        return [
            {
                "P_SL": 250.0,
                "b": 700.0,
                "a": 2400.0,
                "ReH": 235.0,
                "Cd": 1.5,
                "t_corr": 1.5,
                "t_provided_gross": 16.0
            },
            {
                "P_SL": 300.0,
                "b": 750.0,
                "a": 2400.0,
                "ReH": 315.0,
                "Cd": 1.5,
                "t_corr": 1.5,
                "t_provided_gross": 18.0
            }
        ]
    elif mod_id == "bottom_stiffener_scantling":
        return [
            {
                "P_SL": 1106.0,
                "profile_type": "bulb",
                "s": 0.65,
                "l_bdg": 2.4,
                "l_shr": 2.0,
                "d_shr": 250.0,
                "h_w": 250.0,
                "b_f": 0.0,
                "t_f": 0.0,
                "t_p": 16.0,
                "phi_w_deg": 90.0,
                "ReH": 355.0,
                "t_corr": 1.5,
                "t_wa": 15.0,
                "Z_pl_act": 498.75
            }
        ]
    elif mod_id == "bottom_psm_scantling":
        return [
            {
                "P_SL": 250.0,
                "l_1": 3.0,
                "l_2": 3.0,
                "l_bdg": 3.0,
                "l_shr": 3.0,
                "s_w": 800.0,
                "L": 200.0,
                "f_bdg": 12.0,
                "f_shr": 0.50,
                "ReH": 235.0,
                "h_w": 800.0,
                "t_w_act": 12.0,
                "b_f": 250.0,
                "t_f": 15.0,
                "t_p": 16.0,
                "A_shr_off": 99.72,
                "Z_off": 4930.0
            }
        ]

    return REGISTRY.get_sample_template_data(mod_id)


def generate_excel_template(submodule_key: str) -> io.BytesIO:
    sample_data = get_template_sample_data(submodule_key)
    df = pd.DataFrame(sample_data)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="输入参数表")
    buf.seek(0)
    return buf


def run_batch_calculation(submodule_key: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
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

            res = calc_func(**clean_row)
            out_item = dict(row)
            out_item["_batch_status"] = "SUCCESS"
            out_item["_batch_index"] = idx + 1
            if isinstance(res, dict):
                for k, v in res.items():
                    if k in ("report_md", "notes", "warnings"):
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


def export_batch_results_excel(submodule_key: str, results: List[Dict[str, Any]]) -> io.BytesIO:
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    title = SUBMODULE_TITLES.get(mod_id, "批量计算结果")
    df = pd.DataFrame(results)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=title[:31])
    buf.seek(0)
    return buf
