# -*- coding: utf-8 -*-
"""
Business Service for Stern Slamming Assessment Module (SternSlamming)
DNV-RU-SHIP Pt.3 Ch.3 Sec.3 [1.4.1]&[1.4.5]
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
from core.rules.dnv.stern_slamming_rules import (
    calculate_stern_slamming_pressure,
    calculate_stern_plating_scantling,
    calculate_stern_stiffener_scantling,
    calculate_stern_psm_scantling,
)

_ENGINE = ShipCalcEngine()

SUBMODULE_MAP = {
    "pressure": "stern_slamming_pressure",
    "stern_slamming_pressure": "stern_slamming_pressure",
    "plating": "stern_plating_scantling",
    "stern_plating_scantling": "stern_plating_scantling",
    "stiffener": "stern_stiffener_scantling",
    "stern_stiffener_scantling": "stern_stiffener_scantling",
    "psm": "stern_psm_scantling",
    "stern_psm_scantling": "stern_psm_scantling",
}

SUBMODULE_TITLES = {
    "stern_slamming_pressure": "艉部砰击设计压力计算书 (Stern Slamming Pressure)",
    "stern_plating_scantling": "艉部外板厚度校核计算书 (Stern Plating Scantling)",
    "stern_stiffener_scantling": "艉部纵骨腹板与模数校核计算书 (Stern Stiffener Scantling)",
    "stern_psm_scantling": "艉部主要支撑构件 PSM 校核计算书 (Stern PSM Scantling)",
}

PARAM_METADATA = {
    "L": ("船长 (Rule Length)", "L", "m", "DNV 规范船长，基准适用范围 L > 150m"),
    "Cb": ("方形系数 (Block Coefficient)", "C_B", "-", "设计水线下方形系数"),
    "C_B": ("方形系数 (Block Coefficient)", "C_B", "-", "设计水线下方形系数"),
    "X": ("距艉端纵向距离", "X", "m", "计算截面距艉端 A.E. 的纵向距离 (0 <= X <= 0.55L)"),
    "h_o": ("垂向计算距离", "h_o", "m", "从设计最小压载吃水 TBA 到所考虑外板位置垂向距离 (向下为正)"),
    "alpha_deg": ("外板外飘角", "alpha", "deg", "计算点外板切平面与垂线夹角"),
    "T_BA": ("艉端设计最小压载吃水", "T_{BA}", "m", "A.E. 处设计最小压载吃水 (规范参考项)"),
    "C_W": ("波浪系数", "C_W", "-", "根据船长 L 分段函数计算的波浪参数"),
    "a_0": ("纵向加速度参数", "a_0", "-", "公式 a0 = 3*CW/L + 0.16"),
    "C": ("垂向影响系数", "C", "-", "公式 C = clamp(0.18*(CW - 2*ho), 0, 1.0)"),
    "P_SS_raw": ("基础未削峰砰击压力", "P_{SS,raw}", "kN/m²", "未计入规范上限约束的理论冲击压力"),
    "P_SS_max": ("规范允许最大压力上限", "P_{SS,max}", "kN/m²", "根据外飘角和方形系数计算的削峰上限约束"),
    "P_SS": ("设计艉部砰击压力", "P_{SS}", "kN/m²", "取 min(P_SS_raw, P_SS_max) 最终设计冲击压力"),
    "is_capped": ("是否触及上限削峰", "-", "-", "基础压力超过规范允许上限时为 True"),
    "P_pl": ("外板设计冲击压力", "P_{pl}", "kN/m²", "取 Ppl = PSS"),
    "b": ("板格短边跨距 (肋距)", "b", "mm", "外板板格沿短边方向的跨度"),
    "a": ("板格长边跨距 (肋跨)", "a", "mm", "外板板格沿长边方向的跨度"),
    "k_a": ("长宽比综合修正系数", "k_a", "-", "ka = (ka1 - 0.25*ka2)^2"),
    "Cd": ("容许载荷系数", "C_d", "-", "规范取 1.5"),
    "C_d": ("容许载荷系数", "C_d", "-", "规范取 1.5"),
    "ReH": ("材料屈服极限", "R_{eH}", "N/mm²", "钢材标准最小屈服强度 (NV-A/A32/A36/A40)"),
    "R_eH": ("材料屈服极限", "R_{eH}", "N/mm²", "钢材标准最小屈服强度"),
    "tau_eH": ("材料剪切屈服极限", "tau_{eH}", "N/mm²", "tau_eH = ReH / sqrt(3)"),
    "t_net": ("规范最小净厚度要求", "t_{net}", "mm", "根据弯矩与抗剪规范公式算得的最小净板厚"),
    "t_corr": ("腐蚀裕量", "t_c", "mm", "规范腐蚀裕量加厚"),
    "t_gross_req": ("规范最小毛板厚要求", "t_{gross,req}", "mm", "t_gross_req = t_net + t_corr"),
    "t_provided_gross": ("实际提供毛板厚", "t_{act}", "mm", "设计图纸实际标注板厚"),
    "t_provided_net": ("实际提供净板厚", "t_{net,act}", "mm", "t_provided_gross - t_corr"),
    "ratio": ("厚度富裕度比值", "Ratio", "-", "实际提供净厚度 / 规范要求净厚度"),
    "is_compliant": ("合规判定结论", "-", "-", "全部设计尺寸是否满足规范最低要求"),
    "P_st": ("骨材设计冲击压力", "P_{st}", "kN/m²", "取 Pst = 0.5 * PSS"),
    "profile_type": ("型材截面类型", "-", "-", "bulb: 球扁钢 / T: 焊接T型钢 / angle: 角钢 / flat_bar: 扁钢"),
    "s": ("骨材间距", "s", "m", "骨材横向或垂向中心间距"),
    "l_bdg": ("有效弯曲跨长", "l_{bdg}", "m", "骨材或 PSM 弯曲支承跨度"),
    "l_shr": ("有效剪切跨长", "l_{shr}", "m", "骨材或 PSM 剪切计算跨度"),
    "d_shr": ("腹板剪切有效高度", "d_{shr}", "mm", "型材抗剪腹板剪切深度"),
    "h_w": ("腹板/型材公称高度", "h_w", "mm", "型材腹板全高"),
    "t_p": ("附连带板净厚度", "t_p", "mm", "骨材附连外板有效净厚度"),
    "b_f": ("面板宽度", "b_f", "mm", "T型钢或角钢翼缘宽度"),
    "t_f": ("面板净厚度", "t_f", "mm", "T型钢或角钢翼缘净厚度"),
    "phi_w_deg": ("腹板安装夹角", "phi_w", "deg", "腹板与带板夹角，<75°时计入偏心与倾角折减"),
    "has_tripping_bracket": ("是否设置防倾肘板", "-", "-", "影响角钢侧扭屈曲折减系数 beta, gamma"),
    "t_w_req": ("腹板最小净厚度要求", "t_{w,req}", "mm", "由剪力承载力算得的腹板最小净厚"),
    "t_wa": ("实际腹板净厚度", "t_{wa}", "mm", "设计图纸实际腹板净厚度"),
    "Z_pl_bend": ("弯矩项塑性模数要求", "Z_{pl,bend}", "cm³", "由弯矩荷载贡献的理论模数"),
    "Z_pl_shear_add": ("剪力折减附加模数", "Z_{pl,shear}", "cm³", "计入大剪力影响后的剖面模数附加项"),
    "Z_pl_req": ("总要求塑性剖面模数", "Z_{pl,req}", "cm³", "Z_pl_bend + Z_pl_shear_add"),
    "Z_pl_calc": ("截面尺寸推导塑性模数", "Z_{pl,calc}", "cm³", "由 DNV Pt.3 Ch.3 Sec.3 截面几何精确推导"),
    "Z_pl_act": ("实际采用塑性剖面模数", "Z_{pl,act}", "cm³", "最终参与校核的实际有效塑性模数"),
    "ratio_tw": ("腹板厚度裕量比", "tw_ratio", "-", "t_wa / t_w_req"),
    "ratio_Z": ("塑性模数裕量比", "Z_ratio", "-", "Z_pl_act / Z_pl_req"),
    "t_w_compliant": ("腹板厚度是否合格", "-", "-", "t_wa >= t_w_req"),
    "Z_compliant": ("塑性模数是否合格", "-", "-", "Z_pl_act >= Z_pl_req"),
    "P_PSM": ("PSM 作用设计压力", "P_{PSM}", "kN/m²", "取 PPSM = 0.4 * PSS"),
    "l_1": ("相邻跨长 1", "l_1", "m", "相邻支承跨长 l1"),
    "l_2": ("相邻跨长 2", "l_2", "m", "相邻支承跨长 l2"),
    "S": ("构件有效支承间距", "S", "m", "S = (l1 + l2) / 2"),
    "b_panel": ("腹板未加强板格宽", "b_{panel}", "mm", "腹板抗局部屈曲宽度"),
    "f_bdg": ("弯矩系数", "f_{bdg}", "-", "连续支承取 12.0，规范要求 >= 10.0"),
    "f_shr": ("剪力系数", "f_{shr}", "-", "规范固定取 0.50"),
    "t_w_min": ("PSM 腹板最小净厚要求", "t_{w,min}", "mm", "tw_min = (b/75)*sqrt(ReH/235)"),
    "A_shr_req": ("要求有效剪切截面积", "A_{shr,req}", "cm²", "Ashr = 10*fshr*PPSM*S*l_shr / tau_eH"),
    "Z_req": ("要求净截面剖面模数", "Z_{req}", "cm³", "Zreq = 1000*PPSM*S*l_bdg^2 / (fbdg*ReH)"),
    "t_w_act": ("实际提供腹板净厚度", "t_{w,act}", "mm", "设计图纸实际 PSM 腹板净厚"),
    "A_shr_off": ("实际提供剪切有效面积", "A_{shr,off}", "cm²", "设计图纸实际抗剪剖面面积"),
    "Z_off": ("实际提供净剖面模数", "Z_{off}", "cm³", "设计图纸实际提供净截面模数"),
    "sigma_act": ("实际弯曲正应力", "sigma", "N/mm²", "1000*PPSM*S*l_bdg^2 / (fbdg*Zoff)"),
    "sigma_perm": ("许用弯曲正应力", "sigma_{perm}", "N/mm²", "许用正应力 ReH"),
    "tau_act": ("实际剪切应力", "tau", "N/mm²", "10*fshr*PPSM*S*l_shr / Ashr_off"),
    "tau_perm": ("许用剪切应力", "tau_{perm}", "N/mm²", "许用剪应力 tau_eH = ReH / sqrt(3)"),
    "tw_compliant": ("腹板厚度是否合格", "-", "-", "t_w_act >= t_w_min"),
    "Ashr_compliant": ("剪切面积是否合格", "-", "-", "A_shr_off >= A_shr_req"),
    "stress_compliant": ("应力校核是否合格", "-", "-", "sigma_act <= sigma_perm 且 tau_act <= tau_perm"),
}


# =============================================================================
# 1. 规范 Markdown 计算书生成 (含完整 LaTeX 公式与数值代入)
# =============================================================================

def generate_markdown_report_pressure(inputs: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inputs.get("L", 200.0))
    Cb = float(inputs.get("Cb", inputs.get("C_B", 0.8)))
    X = float(inputs.get("X", 20.0))
    ho = float(inputs.get("h_o", inputs.get("ho", 2.0)))
    alpha = float(inputs.get("alpha_deg", inputs.get("alpha", 40.0)))
    T_BA = inputs.get("T_BA", 6.0)

    C_W = res.get("C_W", 10.75)
    a_0 = res.get("a_0", 0.321)
    C = res.get("C", 0.8)
    bracket_term = res.get("bracket_term", 0.8)
    P_SS_raw = res.get("P_SS_raw", 0.0)
    P_SS_max = res.get("P_SS_max", 0.0)
    P_SS = res.get("P_SS", 0.0)
    is_capped = res.get("is_capped", False)

    warning_text = ""
    if L <= 150.0:
        warning_text += "> ⚠️ **规范适用范围提示**：当前船长 $L = " + f"{L:.1f}" + r"\text{ m} \le 150\text{ m}$。根据 DNV 规范规定，船长 $L \le 150\text{ m}$ 的船舶不属于艉部砰击强校核范围，通常无需进行艉部砰击校核。\n\n"
    if is_capped:
        warning_text += f"> 💡 **上限削峰提示**：基础计算压力 $P_{{SS,raw}} = {P_SS_raw:.2f}\\text{{ kN/m}}^2$ 超过了规范允许的最大上限 $P_{{SS,max}} = {P_SS_max:.2f}\\text{{ kN/m}}^2$，最终按上限削峰取为 **{P_SS:.2f} kN/m²**。\n\n"
    if C <= 0:
        warning_text += f"> ⚠️ **水线过深提示**：垂向距离 $h_o = {ho:.2f}\\text{{ m}}$ 过深，垂向影响系数 $C = 0$，此处外板不发生艉部砰击。\n\n"

    md = f"""### 艉部砰击设计压力 (P_SS) 规范计算书
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.3 [2.1]  
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

{warning_text}#### 一、校核判定结论
* **设计艉部砰击压力 $P_{{SS}}$**：`{P_SS:.2f} kN/m²`
* **规范适用范围**：{'本船长 L > 150m (符合强校核范围)' if L > 150.0 else '本船长 L <= 150m (规范不强制要求校核)'}
* **上限削峰状态**：{'已触发上限削峰 (Capped by P_SS_max)' if is_capped else '正常计算 (Within Limit)'}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 船长 (Rule Length) | $L$ | {L:.2f} | m | DNV 规范计算船长 |
| 方形系数 (Block Coeff) | $C_B$ | {Cb:.4f} | - | 规范方形系数 |
| 距艉端纵向距离 | $X$ | {X:.2f} | m | 距艉端 A.E. 距离 (影响区 0 ~ 0.55L) |
| 垂向计算距离 | $h_o$ | {ho:.2f} | m | 从设计最小压载吃水水线向下为正 |
| 外板外飘角 | $\\alpha$ | {alpha:.2f} | deg | 计算截面外板切平面与垂线夹角 |
| A.E. 最小压载吃水 | $T_{{BA}}$ | {float(T_BA):.2f} | m | 规范参考项 |

#### 三、规范公式详细推导过程
1. **波浪系数 $C_W$ 与加速度参数 $a_0$**：
   $$C_W = {C_W:.4f}$$
   $$a_0 = \\frac{{3 \\cdot C_W}}{{L}} + 0.16 = \\frac{{3 \\times {C_W:.4f}}}{{{L:.2f}}} + 0.16 = {a_0:.4f}$$

2. **垂向影响系数 $C$**：
   $$C = \\text{{clamp}}[0.18 \\cdot (C_W - 2 \\cdot h_o), \\; 0, \\; 1.0] = \\text{{clamp}}[0.18 \\times ({C_W:.4f} - 2 \\times {ho:.2f}), \\; 0, \\; 1.0] = {C:.4f}$$

3. **基础未削峰设计压力 $P_{{SS,raw}}$**：
   $$\\text{{bracket}} = 0.6 + \\frac{{1.65 \\cdot a_0 \\cdot (0.55L - X) \\cdot \\sin^3\\alpha}}{{C_B \\cdot L}} = {bracket_term:.4f}$$
   $$P_{{SS,raw}} = 2.2 \\cdot C \\cdot L \\cdot (\\text{{bracket}})^2 = 2.2 \\times {C:.4f} \\times {L:.2f} \\times ({bracket_term:.4f})^2 = {P_SS_raw:.2f} \\text{{ kN/m}}^2$$

4. **规范允许的最大压力上限 $P_{{SS,max}}$ (Shall not be taken greater than)**：
   $$\\text{{bracket}}_{{max}} = 0.6 + \\frac{{1.65 \\cdot a_0 \\cdot \\sin^3\\alpha}}{{2 \\cdot C_B}} = {res.get('bracket_max', 0.8):.4f}$$
   $$P_{{SS,max}} = 2.2 \\cdot C \\cdot L \\cdot (\\text{{bracket}}_{{max}})^2 = {P_SS_max:.2f} \\text{{ kN/m}}^2$$

5. **最终采用设计艉部砰击压力 $P_{{SS}}$**：
   $$P_{{SS}} = \\min(P_{{SS,raw}}, \\; P_{{SS,max}}) = {P_SS:.2f} \\text{{ kN/m}}^2$$

#### 四、关键指标汇总表
| 指标项 | 规范物理量 | 计算数值 | 工程单位 | 判定与状态 |
| :--- | :---: | :---: | :---: | :--- |
| 波浪参数 | $C_W$ | {C_W:.4f} | - | 符合规范分段公式 |
| 加速度参数 | $a_0$ | {a_0:.4f} | - | 正常 |
| 垂向影响系数 | $C$ | {C:.4f} | - | {'有效受载' if C > 0 else '水线过深，载荷为0'} |
| 基础理论压力 | $P_{{SS,raw}}$ | {P_SS_raw:.2f} | kN/m² | - |
| 规范允许上限 | $P_{{SS,max}}$ | {P_SS_max:.2f} | kN/m² | - |
| **最终设计压力** | **$P_{{SS}}$** | **{P_SS:.2f}** | **kN/m²** | **{'削峰限值' if is_capped else '理论值'}** |
"""
    return md


def generate_markdown_report_plating(inputs: Dict[str, Any], res: Dict[str, Any]) -> str:
    pss = float(inputs.get("P_SS", 200.0))
    b = float(inputs.get("b", 600.0))
    a = float(inputs.get("a", 2400.0))
    ReH = float(inputs.get("ReH", 235.0))
    Cd = float(inputs.get("Cd", 1.5))
    tc = float(inputs.get("t_corr", 1.5))
    tact = float(inputs.get("t_provided_gross", 12.0))

    ka = res.get("k_a", 0.95)
    ka1 = res.get("k_a1", 1.1)
    ka2 = res.get("k_a2", 0.4)
    t_net = res.get("t_net", 0.0)
    t_gross = res.get("t_gross_req", 0.0)
    t_provided_net = res.get("t_provided_net", max(0.0, tact - tc))
    ratio = res.get("ratio", 1.0)
    is_ok = res.get("is_compliant", True)

    md = f"""### 艉部外板厚度校核规范计算书 (Stern Plating Scantling)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.3
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **外板校核结果**：{'✅ 满足规范厚度要求 (PASS)' if is_ok else '❌ 外板厚度不足 (FAIL)'}
* **最小净板厚要求 $t_{{net}}$**：`{t_net:.3f} mm`
* **最小毛板厚要求 $t_{{gross,req}}$**：`{t_gross:.3f} mm` (含腐蚀裕量 $t_c = {tc:.2f}\\text{{ mm}}$)
* **实际提供毛板厚 $t_{{act}}$**：`{tact:.2f} mm` (实际净厚 $t_{{net,act}} = {t_provided_net:.2f}\\text{{ mm}}$, 裕量比 = `{ratio:.3f}`)

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 设计艉部砰击压力 | $P_{{SS}}$ | {pss:.2f} | kN/m² | 外板设计压力 $P_{{pl}} = P_{{SS}}$ |
| 板格短边跨距 (肋距) | $b$ | {b:.1f} | mm | 规范板格短边 |
| 板格长边跨距 (肋跨) | $a$ | {a:.1f} | mm | 规范板格长边 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 钢材标称屈服强度 |
| 容许载荷系数 | $C_d$ | {Cd:.2f} | - | 规范固定取 1.5 |
| 腐蚀裕量 | $t_c$ | {tc:.2f} | mm | 规范板厚附加腐蚀余量 |
| 实际提供毛板厚 | $t_{{act}}$ | {tact:.2f} | mm | 供校核实供毛厚度 |

#### 三、规范公式详细推导过程
1. **板格长宽比与修正系数 $k_a$**：
   $$\\text{{aspect\\_ratio}} = \\frac{{\\min(b, a)}}{{\\max(b, a)}} = \\frac{{{min(b, a):.1f}}}{{{max(b, a):.1f}}} = {min(b, a)/max(b, a):.4f}$$
   $$k_{{a1}} = {ka1:.2f}, \\quad k_{{a2}} = \\text{{clamp}}(\\text{{aspect\\_ratio}}, \\; 0.4, \\; 1.0) = {ka2:.4f}$$
   $$k_a = (k_{{a1}} - 0.25 \\cdot k_{{a2}})^2 = ({ka1:.2f} - 0.25 \\times {ka2:.4f})^2 = {ka:.4f}$$

2. **最小净板厚 $t_{{net}}$ 计算**：
   $$t_{{net}} = 0.0158 \\cdot k_a \\cdot b \\cdot \\sqrt{{\\frac{{P_{{pl}}}}{{C_d \\cdot R_{{eH}}}}}} = 0.0158 \\times {ka:.4f} \\times {min(b, a):.1f} \\times \\sqrt{{\\frac{{{pss:.2f}}}{{{Cd:.2f} \\times {ReH:.1f}}}}} = {t_net:.3f} \\text{{ mm}}$$

3. **最小毛板厚度要求 $t_{{gross,req}}$**：
   $$t_{{gross,req}} = t_{{net}} + t_c = {t_net:.3f} + {tc:.2f} = {t_gross:.3f} \\text{{ mm}}$$

4. **实际提供厚度与裕量比判定**：
   $$t_{{net,act}} = t_{{act}} - t_c = {tact:.2f} - {tc:.2f} = {t_provided_net:.3f} \\text{{ mm}}$$
   $$\\text{{Ratio}} = \\frac{{t_{{net,act}}}}{{t_{{net}}}} = \\frac{{{t_provided_net:.3f}}}{{{t_net:.3f}}} = {ratio:.3f} \\quad (\\ge 1.0 \\text{{ 为合格}})$$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实际提供值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 外板净厚度 ($t_{{net}}$) | {t_net:.3f} mm | {t_provided_net:.3f} mm | **{ratio:.3f}** | **{'✅ 合格 (PASS)' if is_ok else '❌ 不足 (FAIL)'}** |
| 外板毛厚度 ($t_{{gross}}$) | {t_gross:.3f} mm | {tact:.2f} mm | **{tact/t_gross:.3f}** | **{'✅ 合格 (PASS)' if tact >= t_gross else '❌ 不足 (FAIL)'}** |
"""
    return md


def generate_markdown_report_stiffener(inputs: Dict[str, Any], res: Dict[str, Any]) -> str:
    pss = float(inputs.get("P_SS", 200.0))
    pst = 0.5 * pss
    p_type = inputs.get("profile_type", "bulb")
    s = float(inputs.get("s", 0.60))
    l_bdg = float(inputs.get("l_bdg", 2.40))
    l_shr = float(inputs.get("l_shr", 2.00))
    d_shr = float(inputs.get("d_shr", 200.0))
    h_w = float(inputs.get("h_w", 200.0))
    t_p = float(inputs.get("t_p", 12.0))
    ReH = float(inputs.get("ReH", 235.0))
    f_pl = float(inputs.get("f_pl", 16.0))
    f_shr = float(inputs.get("f_shr", 0.70))
    n_s = float(inputs.get("n_s", 2.0))
    phi_w = float(inputs.get("phi_w_deg", 90.0))
    t_wa = float(inputs.get("t_wa", 8.0))

    tau_eH = ReH / math.sqrt(3.0)
    tw_req = res.get("t_w_req", 0.0)
    z_bend = res.get("Z_pl_bend", 0.0)
    z_add = res.get("Z_pl_shear_add", 0.0)
    z_req = res.get("Z_pl_req", 0.0)
    z_calc = res.get("Z_pl_calc", 0.0)
    z_act = res.get("Z_pl_act", z_calc)
    ratio_tw = res.get("ratio_tw")
    if ratio_tw is None:
        ratio_tw = (t_wa / tw_req) if tw_req > 0 else 1.0

    ratio_z = res.get("ratio_Z")
    if ratio_z is None:
        ratio_z = (z_act / z_req) if z_req > 0 else 1.0

    tw_ok = res.get("t_w_compliant")
    if tw_ok is None:
        tw_ok = (t_wa >= tw_req) if tw_req > 0 else True

    z_ok = res.get("Z_compliant")
    if z_ok is None:
        z_ok = (z_act >= z_req) if z_req > 0 else True

    all_ok = bool(tw_ok and z_ok)

    beta = res.get("beta", 0.5)
    gamma = res.get("gamma", 1.0)

    md = f"""### 艉部纵骨尺寸与塑性抵抗矩规范计算书 (Stern Stiffener Scantling)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.3 Sec.3
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **纵骨综合评定**：{'✅ 腹板厚度与塑性模数全部合格 (PASS)' if all_ok else '❌ 存在不合格指标 (FAIL)'}
* **腹板净厚度**：要求 $t_{{w,req}} = {tw_req:.3f}\\text{{ mm}}$，实供 $t_{{wa}} = {t_wa:.2f}\\text{{ mm}}$ (裕量比 = `{ratio_tw:.3f}`, {'✅合格' if tw_ok else '❌不足'})
* **有效塑性剖面模数**：要求 $Z_{{pl,req}} = {z_req:.2f}\\text{{ cm}}^3$，实供 $Z_{{pl,act}} = {z_act:.2f}\\text{{ cm}}^3$ (裕量比 = `{ratio_z:.3f}`, {'✅合格' if z_ok else '❌不足'})

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 设计艉部砰击压力 | $P_{{SS}}$ | {pss:.2f} | kN/m² | 骨材作用载荷 $P_{{st}} = 0.5 P_{{SS}} = {pst:.2f}\\text{{ kN/m}}^2$ |
| 选定型材类型 | - | {p_type} | - | 球扁钢/T型钢/角钢/扁钢 |
| 骨材间距 | $s$ | {s:.2f} | m | 统一米制输入 |
| 有效弯曲跨长 | $l_{{bdg}}$ | {l_bdg:.2f} | m | 弯曲跨距 |
| 有效剪切跨长 | $l_{{shr}}$ | {l_shr:.2f} | m | 剪切跨距 |
| 剪切有效高度 | $d_{{shr}}$ | {d_shr:.1f} | mm | 腹板受剪深度 |
| 腹板/型材公称高度 | $h_w$ | {h_w:.1f} | mm | 型材截面高度 |
| 附连带板净厚 | $t_p$ | {t_p:.1f} | mm | 骨材有效带板净厚 |
| 腹板倾角 | $\\varphi_w$ | {phi_w:.1f} | deg | 腹板安装夹角 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 剪切屈服极限 $\\tau_{{eH}} = {tau_eH:.2f}\\text{{ N/mm}}^2$ |
| 弯曲跨度固定系数 | $f_{{pl}}$ | {f_pl:.1f} | - | 塑性弯矩系数 (两端连续固支取 16.0) |
| 剪力分布系数 | $f_{{shr}}$ | {f_shr:.2f} | - | 端部剪力分布系数 (连续支承取 0.70) |
| 端部支撑固定系数 | $n_s$ | {n_s:.1f} | - | 两端连续固支取 2.0 |
| 实际腹板净厚 | $t_{{wa}}$ | {t_wa:.2f} | mm | 供校核与截面推导 |

#### 三、规范公式详细推导过程
1. **骨材设计载荷与剪切极限**：
   $$P_{{st}} = 0.5 \\cdot P_{{SS}} = 0.5 \\times {pss:.2f} = {pst:.2f} \\text{{ kN/m}}^2$$
   $$\\tau_{{eH}} = \\frac{{R_{{eH}}}}{{\\sqrt{{3}}}} = \\frac{{{ReH:.1f}}}{{\\sqrt{{3}}}} = {tau_eH:.2f} \\text{{ N/mm}}^2$$

2. **腹板最小净厚度要求 $t_{{w,req}}$ (剪力抗剪)**：
   $$t_{{w,req}} = \\frac{{1000 \\cdot f_{{shr}} \\cdot P_{{st}} \\cdot s \\cdot l_{{shr}}}}{{d_{{shr}} \\cdot \\tau_{{eH}}}} = \\frac{{1000 \\times {f_shr:.2f} \\times {pst:.2f} \\times {s:.2f} \\times {l_shr:.2f}}}{{{d_shr:.1f} \\times {tau_eH:.2f}}} = {tw_req:.3f} \\text{{ mm}}$$

3. **要求净塑性剖面模数 $Z_{{pl,req}}$ 推导**：
   - **弯矩贡献项**：
     $$Z_{{pl,bend}} = \\frac{{1000 \\cdot 1.2 \\cdot P_{{st}} \\cdot s \\cdot l_{{bdg}}^2}}{{f_{{pl}} \\cdot R_{{eH}}}} = \\frac{{1000 \\times 1.2 \\times {pst:.2f} \\times {s:.2f} \\times ({l_bdg:.2f})^2}}{{{f_pl:.1f} \\times {ReH:.1f}}} = {z_bend:.2f} \\text{{ cm}}^3$$
   - **剪力折减附加项**：
     $$\\text{{ratio}}_t = \\frac{{t_{{w,req}}}}{{t_{{wa}}}} = \\frac{{{tw_req:.3f}}}{{{t_wa:.2f}}} = {tw_req/t_wa if t_wa > 0 else 1.0:.3f}$$
     $$Z_{{pl,shear\\_add}} = \\frac{{n_s \\cdot \\text{{shear\\_factor}} \\cdot h_w \\cdot t_{{w,req}} \\cdot (h_w + t_p)}}{{8000}} = {z_add:.2f} \\text{{ cm}}^3$$
   - **总要求模数**：
     $$Z_{{pl,req}} = Z_{{pl,bend}} + Z_{{pl,shear\\_add}} = {z_bend:.2f} + {z_add:.2f} = {z_req:.2f} \\text{{ cm}}^3$$

4. **截面几何有效净塑性剖面模数 $Z_{{pl,calc}}$ (DNV Pt.3 Ch.3 Sec.3 [1.4.1]&[1.4.5])**：
   - 侧扭屈曲折减系数：$\\beta = {beta:.4f}, \\; \\gamma = {gamma:.4f}$
   - 截面推导有效净塑性剖面模数：$Z_{{pl,calc}} = {z_calc:.2f} \\text{{ cm}}^3$
   - 实际校核采用模数：$Z_{{pl,act}} = {z_act:.2f} \\text{{ cm}}^3$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实际提供值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 腹板净厚度 ($t_w$) | {tw_req:.3f} mm | {t_wa:.2f} mm | **{ratio_tw:.3f}** | **{'✅ 合格 (PASS)' if tw_ok else '❌ 不足 (FAIL)'}** |
| 塑性截面模数 ($Z_{{pl}}$) | {z_req:.2f} cm³ | {z_act:.2f} cm³ | **{ratio_z:.3f}** | **{'✅ 合格 (PASS)' if z_ok else '❌ 不足 (FAIL)'}** |
"""
    return md


def generate_markdown_report_psm(inputs: Dict[str, Any], res: Dict[str, Any]) -> str:
    pss = float(inputs.get("P_SS", 200.0))
    ppsm = 0.4 * pss
    l1 = float(inputs.get("l_1", 2.40))
    l2 = float(inputs.get("l_2", 2.40))
    S = (l1 + l2) / 2.0
    l_bdg = float(inputs.get("l_bdg", 3.60))
    l_shr = float(inputs.get("l_shr", 3.20))
    b_panel = float(inputs.get("b_panel", 800.0))
    f_bdg = float(inputs.get("f_bdg", 12.0))
    f_shr = float(inputs.get("f_shr", 0.50))
    ReH = float(inputs.get("ReH", 235.0))
    tau_eH = ReH / math.sqrt(3.0)

    tw_act = float(inputs.get("t_w_act", 12.0))
    ashr_off = float(inputs.get("A_shr_off", 50.0))
    zoff = float(inputs.get("Z_off", 2000.0))

    tw_min = res.get("t_w_min", 0.0)
    ashr_req = res.get("A_shr_req", 0.0)
    z_req = res.get("Z_req", 0.0)
    sigma_act = res.get("sigma_act")
    sigma_perm = res.get("sigma_perm", ReH)
    tau_act = res.get("tau_act")
    tau_perm = res.get("tau_perm", tau_eH)

    tw_ok = res.get("tw_compliant", True)
    ashr_ok = res.get("Ashr_compliant", True)
    stress_ok = res.get("stress_compliant", True)
    all_ok = bool(tw_ok and ashr_ok and (stress_ok in (True, None)))

    hw = float(res.get("h_w") or inputs.get("h_w") or 800.0)
    tf = float(res.get("t_f") or inputs.get("t_f") or 15.0)
    tp = float(res.get("t_p") or inputs.get("t_p") or 16.0)
    bf = float(res.get("b_f") or inputs.get("b_f") or 250.0)
    bp = float(res.get("b_p") or inputs.get("b_p") or 800.0)
    z_na = res.get("z_NA")
    iy_cm4 = res.get("Iy_cm4")
    z_off_calc = res.get("Z_off_calc")
    phiw = float(res.get("phi_w_deg") or inputs.get("phi_w_deg") or 90.0)
    ashr_0_val = float(res.get("A_shr_0") if res.get("A_shr_0") is not None else ((hw + tf + tp) * tw_act * 0.01))

    sigma_str = f"$\\sigma = {sigma_act:.2f}\\text{{ N/mm}}^2 \\le \\sigma_{{perm}} = {sigma_perm:.1f}\\text{{ N/mm}}^2$ ({'✅合格' if sigma_act <= sigma_perm else '❌超限'})" if sigma_act is not None else "未输入实际模数 Z_off (跳过正应力校核)"
    tau_str = f"$\\tau = {tau_act:.2f}\\text{{ N/mm}}^2 \\le \\tau_{{perm}} = {tau_perm:.1f}\\text{{ N/mm}}^2$ ({'✅合格' if tau_act <= tau_perm else '❌超限'})" if tau_act is not None else "未输入实际剪切面积 A_shr_off (跳过剪应力校核)"

    act_sigma_val_str = f"{sigma_act:.2f} N/mm²" if sigma_act is not None else "-"
    act_tau_val_str = f"{tau_act:.2f} N/mm²" if tau_act is not None else "-"
    sigma_ok_str = ('✅ 合格 (PASS)' if sigma_act <= sigma_perm else '❌ 超限 (FAIL)') if sigma_act is not None else "未校核"
    tau_ok_str = ('✅ 合格 (PASS)' if tau_act <= tau_perm else '❌ 超限 (FAIL)') if tau_act is not None else "未校核"

    sigma_deriv_line = f"$$\\sigma_{{act}} = \\frac{{1000 \\cdot P_{{PSM}} \\cdot S \\cdot l_{{bdg}}^2}}{{f_{{bdg}} \\cdot Z_{{off}}}} = {sigma_act:.2f} \\text{{ N/mm}}^2 \\le {sigma_perm:.1f}$$" if sigma_act is not None else "未提供实际模数 Z_off，跳过正应力数值计算。"
    tau_deriv_line = f"$$\\tau_{{act}} = \\frac{{10 \\cdot f_{{shr}} \\cdot P_{{PSM}} \\cdot S \\cdot l_{{shr}}}}{{A_{{shr,off}}}} = {tau_act:.2f} \\text{{ N/mm}}^2 \\le {tau_perm:.1f}$$" if tau_act is not None else "未提供实际剪切面积 A_shr_off，跳过剪应力数值计算。"

    phi_w_note = f"当 $\\phi_w = {phiw:.1f}^\\circ < 75^\\circ$ 时取倾斜折减: $A_{{shr,off}} = A_{{shr-0}} \\cdot \\sin(\\phi_w) = {ashr_off:.2f}\\text{{ cm}}^2$" if phiw < 75.0 else f"当 $\\phi_w = {phiw:.1f}^\\circ \\ge 75^\\circ$ 时无需角度折减: $A_{{shr,off}} = A_{{shr-0}} = {ashr_off:.2f}\\text{{ cm}}^2$"

    md = f"""### 艉部主要支撑构件 PSM 尺寸与应力规范计算书 (Stern PSM)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.3 & Pt.3 Ch.3 Sec.7 [1.4.6]
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **PSM 构件综合评定**：{'✅ 腹板厚度、剪切面积与截面应力全部合格 (PASS)' if all_ok else '❌ 存在不合格指标 (FAIL)'}
* **腹板净厚度**：要求 $t_{{w,min}} = {tw_min:.2f}\\text{{ mm}}$，实供 $t_{{w,act}} = {tw_act:.2f}\\text{{ mm}}$ ({'✅合格' if tw_ok else '❌不足'})
* **有效剪切面积**：要求 $A_{{shr,req}} = {ashr_req:.2f}\\text{{ cm}}^2$，实供有效 $A_{{shr,off}} = {ashr_off:.2f}\\text{{ cm}}^2$ (基准截面 $A_{{shr-0}} = {ashr_0_val:.2f}\\text{{ cm}}^2$, {'✅合格' if ashr_ok else '❌不足'})
* **正应力校核**：{sigma_str}
* **剪应力校核**：{tau_str}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 设计艉部砰击压力 | $P_{{SS}}$ | {pss:.2f} | kN/m² | PSM 设计压力 $P_{{PSM}} = 0.4 P_{{SS}} = {ppsm:.2f}\\text{{ kN/m}}^2$ |
| 构件支承间距 | $S$ | {S:.2f} | m | $S = (l_1 + l_2)/2$, $l_1={l1:.2f}\\text{{ m}}, l_2={l2:.2f}\\text{{ m}}$ |
| 有效弯曲跨长 | $l_{{bdg}}$ | {l_bdg:.2f} | m | 弯曲跨距 |
| 有效剪切跨长 | $l_{{shr}}$ | {l_shr:.2f} | m | 剪切跨距 |
| 腹板未加强板格宽 | $b_{{panel}}$ | {b_panel:.1f} | mm | 腹板抗局部屈曲宽度 |
| 弯矩系数 | $f_{{bdg}}$ | {f_bdg:.2f} | - | 连续端部取 12.0 (规范要求 $\\ge 10.0$) |
| 剪力系数 | $f_{{shr}}$ | {f_shr:.2f} | - | 规范固定取 0.50 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 剪切屈服极限 $\\tau_{{eH}} = {tau_eH:.2f}\\text{{ N/mm}}^2$ |
| 腹板设计高度 | $h_w$ | {hw:.1f} | mm | 强肋骨/纵桁腹板高度 |
| 实际腹板净厚度 | $t_{{w,act}}$ | {tw_act:.2f} | mm | 实供腹板净厚 |
| 面板设计净宽 | $b_f$ | {bf:.1f} | mm | 翼缘面板净宽度 |
| 面板设计净厚度 | $t_f$ | {tf:.1f} | mm | 翼缘面板净厚度 |
| 附连带板计算宽度 | $b_p$ | {bp:.1f} | mm | DNV 有效带板宽度 |
| 带板有效净厚度 | $t_p$ | {tp:.1f} | mm | 外板相连带板有效净厚度 |
| 腹板安装夹角 | $\\phi_w$ | {phiw:.1f} | deg | 垂直安装为 90° |
| 实际有效剪切面积 | $A_{{shr,off}}$ | {ashr_off:.2f} | cm² | 实供有效剪切面积 |
| 实际提供剖面模数 | $Z_{{off}}$ | {zoff:.1f} | cm³ | 实供净剖面抵抗矩 |

#### 三、规范公式详细推导过程
1. **PSM 设计压力与有效支撑间距**：
   $$P_{{PSM}} = 0.4 \\cdot P_{{SS}} = 0.4 \\times {pss:.2f} = {ppsm:.2f} \\text{{ kN/m}}^2$$
   $$S = \\frac{{l_1 + l_2}}{{2}} = \\frac{{{l1:.2f} + {l2:.2f}}}{{2}} = {S:.2f} \\text{{ m}}$$

2. **腹板最小净厚度要求 $t_{{w,min}}$ (抗屈曲要求)**：
   $$t_{{w,min}} = \\frac{{b_{{panel}}}}{{75}} \\cdot \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = \\frac{{{b_panel:.1f}}}{{75}} \\times \\sqrt{{\\frac{{{ReH:.1f}}}{{235}}}} = {tw_min:.3f} \\text{{ mm}}$$

3. **要求有效剪切面积 $A_{{shr,req}}$ 与剖面模数 $Z_{{req}}$**：
   $$A_{{shr,req}} = \\frac{{10 \\cdot f_{{shr}} \\cdot P_{{PSM}} \\cdot S \\cdot l_{{shr}}}}{{\\tau_{{eH}}}} = \\frac{{10 \\times {f_shr:.2f} \\times {ppsm:.2f} \\times {S:.2f} \\times {l_shr:.2f}}}{{{tau_eH:.2f}}} = {ashr_req:.2f} \\text{{ cm}}^2$$
   $$Z_{{req}} = \\frac{{1000 \\cdot P_{{PSM}} \\cdot S \\cdot l_{{bdg}}^2}}{{f_{{bdg}} \\cdot R_{{eH}}}} = \\frac{{1000 \\times {ppsm:.2f} \\times {S:.2f} \\times ({l_bdg:.2f})^2}}{{{f_bdg:.2f} \\times {ReH:.1f}}} = {z_req:.2f} \\text{{ cm}}^3$$

4. **基准垂直剪切截面积 $A_{{shr-0}}$ 与有效剪切截面积 (DNV Pt.3 Ch.3 Sec.7 [1.4.6])**：
   $$A_{{shr-0}} = (h_w + t_f + t_p) \\cdot t_{{w,act}} \\cdot 10^{{-2}} = ({hw:.1f} + {tf:.1f} + {tp:.1f}) \\times {tw_act:.1f} \\times 10^{{-2}} = {ashr_0_val:.2f} \\text{{ cm}}^2$$
   - {phi_w_note}

5. **含带板主要支撑构件截面抗弯模数理论推导 (中性轴积分与移轴定理)**：
   - 截面构成：附连带板 $b_p \\times t_p = {bp:.1f} \\times {tp:.1f}\\text{{ mm}}^2$，腹板 $h_w \\times t_{{w,act}} = {hw:.1f} \\times {tw_act:.1f}\\text{{ mm}}^2$，翼缘面板 $b_f \\times t_f = {bf:.1f} \\times {tf:.1f}\\text{{ mm}}^2$
   - 组合截面中性轴高度 $z_{{NA}}$：${f'{z_na:.2f}' if z_na is not None else '-'} \\text{{ mm}}$ (自带板外表面起算)
   - 截面抗弯惯性矩 $I_y$：${f'{iy_cm4:.1f}' if iy_cm4 is not None else '-'} \\text{{ cm}}^4$
   - 理论净弹性抗弯模数 $Z_{{calc}}$：${f'{z_off_calc:.1f}' if z_off_calc is not None else '-'} \\text{{ cm}}^3$

6. **实际截面正应力与剪应力校核 (防矛盾舍入)**：
   {sigma_deriv_line}
   {tau_deriv_line}

#### 四、校核指标对比表
| 校核指标 | 规范要求/许用值 | 实际提供/计算值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 腹板净厚度 ($t_w$) | {tw_min:.2f} mm | {tw_act:.2f} mm | **{tw_act/tw_min if tw_min > 0 else 1.0:.3f}** | **{'✅ 合格 (PASS)' if tw_ok else '❌ 不足 (FAIL)'}** |
| 基准垂直剪切截面积 ($A_{{shr-0}}$) | - | {ashr_0_val:.2f} cm² | - | 理论推导值 |
| 有效剪切面积 ($A_{{shr,off}}$) | {ashr_req:.2f} cm² | {ashr_off:.2f} cm² | **{ashr_off/ashr_req if ashr_req > 0 else 1.0:.3f}** | **{'✅ 合格 (PASS)' if ashr_ok else '❌ 不足 (FAIL)'}** |
| 截面剖面模数 ($Z$) | {z_req:.2f} cm³ | {zoff:.1f} cm³ | **{zoff/z_req if z_req > 0 else 1.0:.3f}** | **{'✅ 合格 (PASS)' if zoff >= z_req else '❌ 不足 (FAIL)'}** |
| 弯曲正应力 ($\\sigma$) | {sigma_perm:.1f} N/mm² | {act_sigma_val_str} | - | **{sigma_ok_str}** |
| 剪应力 ($\\tau$) | {tau_perm:.1f} N/mm² | {act_tau_val_str} | - | **{tau_ok_str}** |
"""
    return md


def generate_markdown_report(submodule_key: str, inputs: Dict[str, Any], results: Dict[str, Any]) -> str:
    """分发各子模块的 Markdown 规范计算书生成"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    if mod_id in ("stern_slamming_pressure", "pressure"):
        return generate_markdown_report_pressure(inputs, results)
    elif mod_id in ("stern_plating_scantling", "plating"):
        return generate_markdown_report_plating(inputs, results)
    elif mod_id in ("stern_stiffener_scantling", "stiffener"):
        return generate_markdown_report_stiffener(inputs, results)
    elif mod_id in ("stern_psm_scantling", "psm"):
        return generate_markdown_report_psm(inputs, results)
    return ""


# =============================================================================
# 2. 单工况与批量核心服务
# =============================================================================

def calculate_submodule(submodule_key: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """核心计算路由并生成规范 Markdown 计算书"""
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)

    if mod_id in ("stern_slamming_pressure", "pressure"):
        L = float(params.get("L", 200.0))
        Cb = float(params.get("Cb", params.get("C_B", 0.8)))
        ho = float(params.get("h_o", params.get("ho", 2.0)))
        X = float(params.get("X", 20.0))
        alpha = float(params.get("alpha_deg", params.get("alpha", 40.0)))
        T_BA = params.get("T_BA", 6.0)
        res_obj = calculate_stern_slamming_pressure(L=L, C_B=Cb, h_o=ho, X=X, alpha_deg=alpha, T_BA=T_BA)
        res = res_obj.__dict__
        res["report_md"] = generate_markdown_report_pressure(params, res)
        return res

    elif mod_id in ("stern_plating_scantling", "plating"):
        pss = float(params.get("P_SS", 200.0))
        b = float(params.get("b", 600.0))
        a = float(params.get("a", 2400.0))
        ReH = float(params.get("ReH", 235.0))
        Cd = float(params.get("Cd", 1.5))
        tc = float(params.get("t_corr", 1.5))
        tact = float(params.get("t_provided_gross", 12.0))
        res_obj = calculate_stern_plating_scantling(P_SS=pss, b=b, a=a, R_eH=ReH, C_d=Cd, t_corr=tc, t_provided_gross=tact)
        res = res_obj.__dict__
        res["report_md"] = generate_markdown_report_plating(params, res)
        return res

    elif mod_id in ("stern_stiffener_scantling", "stiffener"):
        pss = float(params.get("P_SS", 200.0))
        p_type = params.get("profile_type", "bulb")
        s = float(params.get("s", 0.60))
        if s > 15.0:
            s /= 1000.0
        l_bdg = float(params.get("l_bdg", 2.40))
        if l_bdg > 15.0:
            l_bdg /= 1000.0
        l_shr = float(params.get("l_shr", 2.00))
        if l_shr > 15.0:
            l_shr /= 1000.0
        d_shr = float(params.get("d_shr", 200.0))
        h_w = float(params.get("h_w", 200.0))
        t_p = float(params.get("t_p", 12.0))
        b_f = float(params.get("b_f", 100.0)) if params.get("b_f") else None
        t_f = float(params.get("t_f", 10.0)) if params.get("t_f") else None
        phi_w = float(params.get("phi_w_deg", 90.0))
        trip = bool(params.get("has_tripping_bracket", False))
        twa = float(params.get("t_wa", 8.0)) if params.get("t_wa") else None
        zact = float(params.get("Z_pl_act")) if params.get("Z_pl_act") else None
        ReH = float(params.get("ReH", 235.0))

        f_pl = float(params.get("f_pl", 16.0))
        f_shr = float(params.get("f_shr", 0.70))
        n_s = float(params.get("n_s", 2.0))

        res_obj = calculate_stern_stiffener_scantling(
            P_SS=pss, s=s, l_bdg=l_bdg, l_shr=l_shr, d_shr=d_shr, h_w=h_w, t_p=t_p,
            R_eH=ReH, f_pl=f_pl, f_shr=f_shr, n_s=n_s,
            t_wa=twa, Z_pl_act=zact, profile_type=p_type, b_f=b_f, t_f=t_f,
            phi_w_deg=phi_w, has_tripping_bracket=trip
        )
        res = res_obj.__dict__
        res["report_md"] = generate_markdown_report_stiffener(params, res)
        return res

    elif mod_id in ("stern_psm_scantling", "psm"):
        pss = float(params.get("P_SS", 200.0))
        l1 = float(params.get("l_1", 2.40))
        if l1 > 20.0:
            l1 /= 1000.0
        l2 = float(params.get("l_2", 2.40))
        if l2 > 20.0:
            l2 /= 1000.0
        l_bdg = float(params.get("l_bdg", 3.60))
        if l_bdg > 20.0:
            l_bdg /= 1000.0
        l_shr = float(params.get("l_shr", 3.20))
        if l_shr > 20.0:
            l_shr /= 1000.0
        b_panel = float(params.get("b_panel", 800.0))
        f_bdg = float(params.get("f_bdg", 12.0))
        f_shr = float(params.get("f_shr", 0.50))
        ReH = float(params.get("ReH", 235.0))
        tw_act = float(params.get("t_w_act", 12.0)) if params.get("t_w_act") else None
        ashr_off = float(params.get("A_shr_off", 50.0)) if params.get("A_shr_off") else None
        zoff = float(params.get("Z_off", 2000.0)) if params.get("Z_off") else None
        hw = float(params.get("h_w", 800.0)) if params.get("h_w") else None
        tf = float(params.get("t_f", 15.0)) if params.get("t_f") else None
        tp = float(params.get("t_p", 16.0)) if params.get("t_p") else None
        bf = float(params.get("b_f", 250.0)) if params.get("b_f") else None
        bp = float(params.get("b_p")) if params.get("b_p") else None
        phi_w = float(params.get("phi_w_deg", 90.0))

        res_obj = calculate_stern_psm_scantling(
            P_SS=pss, l_1=l1, l_2=l2, l_bdg=l_bdg, l_shr=l_shr, b_panel=b_panel,
            f_bdg=f_bdg, f_shr=f_shr, R_eH=ReH, t_w_act=tw_act, A_shr_off=ashr_off, Z_off=zoff,
            h_w=hw, t_f=tf, t_p=tp, b_f=bf, b_p=bp, phi_w_deg=phi_w
        )
        res = res_obj.__dict__
        res["report_md"] = generate_markdown_report_psm(params, res)
        return res

    else:
        raise ValueError(f"未识别的子模块标识: {submodule_key}")


def derive_stiffener_z(params: Dict[str, Any]) -> Dict[str, Any]:
    """截面几何尺寸推导实际有效净塑性剖面模数 Z_pl"""
    hw = float(params.get("h_w", 200.0))
    tw = float(params.get("t_w", 8.0))
    tp = float(params.get("t_p", 12.0))
    l_bdg = float(params.get("l_bdg", 2.40))
    if l_bdg > 15.0:
        l_bdg /= 1000.0
    phi_w = float(params.get("phi_w_deg", 90.0))
    trip = bool(params.get("has_tripping_bracket", False))
    p_raw = str(params.get("profile_type", "bulb")).strip().lower()

    if "球扁" in p_raw or "bulb" in p_raw or "hp" in p_raw:
        p_type = "bulb"
    elif "扁钢" in p_raw or "flat" in p_raw:
        p_type = "flat_bar"
    elif "t型" in p_raw or "welded t" in p_raw or "t-bar" in p_raw or p_raw == "t" or "tee" in p_raw:
        p_type = "T"
    elif "角钢" in p_raw or "angle" in p_raw or "/l" in p_raw or p_raw == "l":
        p_type = "angle"
    else:
        p_type = "bulb"

    bf = float(params.get("b_f", 100.0)) if params.get("b_f") else None
    tf = float(params.get("t_f", 10.0)) if params.get("t_f") else None

    z_val, details = calculate_effective_plastic_section_modulus(
        h_w=hw, t_w=tw, t_p=tp, l_bdg=l_bdg, profile_type=p_type,
        b_f=bf, t_f=tf, phi_w_deg=phi_w, has_tripping_bracket=trip
    )

    return {
        "status": "success",
        "profile_type": p_type,
        "Z_pl_calc": round(z_val, 2),
        "details": details
    }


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
        "b_f": sec_res["b_f"],
        "h_w": hw,
        "t_w_act": tw,
        "t_f": tf,
        "t_p": tp,
        "phi_w_deg": phiw,
        "formula": "Z_off = I_y / ((tp + hw + tf) - z_NA) * 10^-3 (cm³), A_shr_0 = (hw + tf + tp) * tw * 10^-2 (cm²)"
    }


# =============================================================================
# 3. 专业 Word (.docx) 规范计算书生成
# =============================================================================

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('w:top', top), ('w:bottom', bottom), ('w:left', left), ('w:right', right)]:
        node = OxmlElement(m)
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def generate_docx_report(submodule_key: str, inputs: Dict[str, Any], results: Dict[str, Any], project_name: str = "艉部砰击规范计算书", author: str = "Antigravity Engineer") -> io.BytesIO:
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    title = SUBMODULE_TITLES.get(mod_id, "艉部结构规范校核计算书")

    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_t = title_p.add_run(f"DNV 规范计算书\n{title}")
    run_t.font.name = "Arial"
    run_t._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run_t.font.size = Pt(16)
    run_t.font.bold = True
    run_t.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.style = 'Table Grid'
    meta_data = [
        [("项目名称", True), (project_name, False), ("规范依据", True), ("DNV Pt.3 Ch.10 Sec.3", False)],
        [("编制人员", True), (author, False), ("生成时间", True), (datetime.now().strftime("%Y-%m-%d %H:%M"), False)],
    ]
    for r_idx, row in enumerate(meta_data):
        for c_idx, (text, is_hdr) in enumerate(row):
            cell = meta_table.cell(r_idx, c_idx)
            cell.text = text
            set_cell_margins(cell, 80, 80, 120, 120)
            p = cell.paragraphs[0]
            run = p.runs[0]
            run.font.name = "Arial"
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(9.5)
            if is_hdr:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    h1 = doc.add_paragraph()
    run_h1 = h1.add_run("一、校核评定结论")
    run_h1.font.name = "Arial"
    run_h1._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run_h1.font.size = Pt(13)
    run_h1.font.bold = True
    run_h1.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    p_badge = doc.add_paragraph()
    p_badge.paragraph_format.left_indent = Inches(0.2)
    is_pass = results.get("is_compliant", results.get("Z_compliant", results.get("stress_compliant", True)))
    badge_run = p_badge.add_run("【评定结论】: " + ("✅ 全部指标满足 DNV 规范要求 (COMPLIANT)" if is_pass else "❌ 存在指标不足/超限项 (NON-COMPLIANT)"))
    badge_run.font.name = "Arial"
    badge_run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    badge_run.font.size = Pt(11)
    badge_run.font.bold = True
    badge_run.font.color.rgb = RGBColor(0x15, 0x80, 0x3D) if is_pass else RGBColor(0xB9, 0x1C, 0x1C)

    h2 = doc.add_paragraph()
    run_h2 = h2.add_run("二、设计输入参数表")
    run_h2.font.name = "Arial"
    run_h2._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run_h2.font.size = Pt(13)
    run_h2.font.bold = True

    in_table = doc.add_table(rows=1, cols=5)
    in_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    in_table.style = 'Table Grid'
    hdr_cells = in_table.rows[0].cells
    for idx, name in enumerate(["序号", "参数中文名称", "规范符号", "设计取值", "单位"]):
        hdr_cells[idx].text = name
        set_cell_margins(hdr_cells[idx], 80, 80, 100, 100)
        p = hdr_cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.runs[0]
        r.font.name = "Arial"
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        r.font.size = Pt(9.5)
        r.font.bold = True

    row_count = 1
    for k, v in inputs.items():
        if k in PARAM_METADATA:
            name, sym, unit, _ = PARAM_METADATA[k]
            row_cells = in_table.add_row().cells
            row_cells[0].text = str(row_count)
            row_cells[1].text = name
            row_cells[2].text = sym
            row_cells[3].text = str(v)
            row_cells[4].text = unit
            for cell in row_cells:
                set_cell_margins(cell, 60, 60, 80, 80)
                p = cell.paragraphs[0]
                if cell == row_cells[0] or cell == row_cells[4]:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.runs[0]
                r.font.name = "Arial"
                r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                r.font.size = Pt(9)
            row_count += 1

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    h3 = doc.add_paragraph()
    run_h3 = h3.add_run("三、规范计算关键指标对比表")
    run_h3.font.name = "Arial"
    run_h3._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run_h3.font.size = Pt(13)
    run_h3.font.bold = True

    res_table = doc.add_table(rows=1, cols=5)
    res_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    res_table.style = 'Table Grid'
    r_hdr = res_table.rows[0].cells
    for idx, name in enumerate(["序号", "关键物理指标", "符号", "计算结果", "单位"]):
        r_hdr[idx].text = name
        set_cell_margins(r_hdr[idx], 80, 80, 100, 100)
        p = r_hdr[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.runs[0]
        r.font.name = "Arial"
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        r.font.size = Pt(9.5)
        r.font.bold = True

    r_cnt = 1
    for k, v in results.items():
        if k in ("report_md", "notes", "warnings"):
            continue
        if k in PARAM_METADATA:
            name, sym, unit, _ = PARAM_METADATA[k]
            row_cells = res_table.add_row().cells
            row_cells[0].text = str(r_cnt)
            row_cells[1].text = name
            row_cells[2].text = sym
            row_cells[3].text = str(v)
            row_cells[4].text = unit
            for cell in row_cells:
                set_cell_margins(cell, 60, 60, 80, 80)
                p = cell.paragraphs[0]
                if cell == row_cells[0] or cell == row_cells[4]:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.runs[0]
                r.font.name = "Arial"
                r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                r.font.size = Pt(9)
            r_cnt += 1

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 4. 批量 Excel 模板与批量计算
# =============================================================================

def get_template_sample_data(submodule_key: str) -> List[Dict[str, Any]]:
    mod_id = SUBMODULE_MAP.get(submodule_key, submodule_key)
    if mod_id == "stern_slamming_pressure":
        return [
            {"工况名称": "艉端工况1 (A.E.处)", "L": 200.0, "Cb": 0.80, "X": 10.0, "h_o": 1.0, "alpha_deg": 35.0, "T_BA": 6.0},
            {"工况名称": "艉部典型工况2", "L": 200.0, "Cb": 0.80, "X": 25.0, "h_o": 2.5, "alpha_deg": 45.0, "T_BA": 6.0},
            {"工况名称": "艉部深水线工况3", "L": 200.0, "Cb": 0.80, "X": 40.0, "h_o": 3.5, "alpha_deg": 50.0, "T_BA": 6.0},
        ]
    elif mod_id == "stern_plating_scantling":
        return [
            {"工况名称": "外板典型板格1", "P_SS": 200.0, "b": 600.0, "a": 2400.0, "ReH": 235.0, "Cd": 1.5, "t_corr": 1.5, "t_provided_gross": 14.0},
            {"工况名称": "外板加强区板格2", "P_SS": 280.0, "b": 650.0, "a": 2600.0, "ReH": 315.0, "Cd": 1.5, "t_corr": 1.5, "t_provided_gross": 16.0},
        ]
    elif mod_id == "stern_stiffener_scantling":
        return [
            {"工况名称": "球扁钢骨材1", "P_SS": 200.0, "profile_type": "bulb", "s": 0.60, "l_bdg": 2.40, "l_shr": 2.00, "d_shr": 200.0, "h_w": 200.0, "t_p": 12.0, "phi_w_deg": 90.0, "t_wa": 9.0, "ReH": 235.0, "t_corr": 1.5},
            {"工况名称": "T型钢骨材2", "P_SS": 240.0, "profile_type": "T", "b_f": 120.0, "t_f": 10.0, "s": 0.65, "l_bdg": 2.40, "l_shr": 2.00, "d_shr": 250.0, "h_w": 250.0, "t_p": 14.0, "phi_w_deg": 90.0, "t_wa": 10.0, "ReH": 315.0, "t_corr": 1.5},
        ]
    elif mod_id == "stern_psm_scantling":
        return [
            {"工况名称": "强肋骨典型跨1", "P_SS": 200.0, "l_1": 2.40, "l_2": 2.40, "l_bdg": 3.60, "l_shr": 3.20, "b_panel": 800.0, "f_bdg": 12.0, "f_shr": 0.50, "ReH": 235.0, "h_w": 800.0, "t_w_act": 12.0, "b_f": 250.0, "t_f": 15.0, "t_p": 16.0, "A_shr_off": 99.72, "Z_off": 4930.0},
            {"工况名称": "纵桁重载跨2", "P_SS": 260.0, "l_1": 2.60, "l_2": 2.60, "l_bdg": 4.00, "l_shr": 3.50, "b_panel": 850.0, "f_bdg": 12.0, "f_shr": 0.50, "ReH": 355.0, "h_w": 900.0, "t_w_act": 14.0, "b_f": 300.0, "t_f": 18.0, "t_p": 18.0, "A_shr_off": 131.04, "Z_off": 6850.0},
        ]
    return []


def generate_excel_template(submodule_key: str) -> io.BytesIO:
    data = get_template_sample_data(submodule_key)
    df = pd.DataFrame(data)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="输入参数表")
    buf.seek(0)
    return buf


def run_batch_calculation(submodule_key: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    results = []
    for idx, row in enumerate(items):
        try:
            clean_row = {}
            for k, v in row.items():
                if k is None or str(k).strip() == "" or str(k).startswith("_"):
                    continue
                k_clean = str(k).strip()
                if v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and v.strip() == ""):
                    continue
                if isinstance(v, str):
                    v_str = v.strip().lower()
                    if v_str in ("true", "yes", "是"):
                        clean_row[k_clean] = True
                        continue
                    elif v_str in ("false", "no", "否"):
                        clean_row[k_clean] = False
                        continue
                clean_row[k_clean] = v

            res = calculate_submodule(submodule_key, clean_row)
            out_item = dict(row)
            out_item["_batch_status"] = "SUCCESS"
            out_item["_batch_index"] = idx + 1

            for k, v in res.items():
                if k in ("report_md", "notes", "warnings"):
                    continue
                if isinstance(v, (str, int, float, bool)) or v is None:
                    out_item[f"res_{k}"] = v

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
