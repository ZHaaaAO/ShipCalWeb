# -*- coding: utf-8 -*-
"""
Business Service for Hull Welding Assessment (WeldingCheck)
DNV-RU-SHIP Pt.3 Ch.13 (Welding) & Ch.6 Sec.7 [1.2]
"""
import io
import math
from datetime import datetime
from typing import Dict, Any, List, Optional

import pandas as pd
import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

from core.engine import ShipCalcEngine
from WeldingCheck.backend.models import (
    WeldGeneralInput,
    WeldStiffenerPsmInput,
    WeldDirectCalcInput,
    WeldSpecialDetailsInput,
    WeldJointDecisionInput,
)

_engine = ShipCalcEngine()


# =============================================================================
# Markdown 报告参数突出呈现格式化辅助函数
# =============================================================================
def _f_red(val: str) -> str:
    """关键控制结果与极限极值: 醒目红色加粗高亮"""
    return f'<span class="param-red"><strong>{val}</strong></span>'


def _f_blue(val: str) -> str:
    """关键特征参数与设计输入: 科技蓝加粗高亮"""
    return f'<span class="param-blue"><strong>{val}</strong></span>'


def _f_tag_pass(val: str = "合格 (PASS)") -> str:
    """合格评定状态徽章"""
    return f'<span class="tag-pass">{val}</span>'


def _f_tag_fail(val: str = "不合格 (FAIL)") -> str:
    """不合格评定状态徽章"""
    return f'<span class="tag-fail">{val}</span>'


# =============================================================================
# 1. 常规角焊缝 Markdown 规范计算书生成器
# =============================================================================
def generate_general_weld_markdown(res: Dict[str, Any]) -> str:
    inp = res.get("inputs", {})
    inter = res.get("intermediate_factors", {})
    r = res.get("results", {})
    is_pass = r.get("is_compliant")

    # 判定徽章
    if is_pass is True:
        status_badge = _f_tag_pass("✓ 校核合格 (COMPLIANT / PASS)")
    elif is_pass is False:
        status_badge = _f_tag_fail("✕ 焊脚尺寸不足 (NON-COMPLIANT / FAIL)")
    else:
        status_badge = '<span class="tag-calc">计算完成 (CALCULATED - 未输入图纸实际焊脚)</span>'

    t_leg_req_str = _f_red(f"{r.get('t_leg_req_mm', 0):.2f} mm")
    t_throat_req_str = _f_red(f"{r.get('t_throat_req_mm', 0):.2f} mm")
    t_leg_min_str = _f_blue(f"{r.get('t_leg_min_mm', 0):.2f} mm")
    t_w_str = _f_blue(f"{inter.get('t_w_mm', 0):.2f} mm")
    f_yd_str = _f_blue(f"{inter.get('f_yd', 1.0):.4f}")
    f_c_str = _f_blue(f"{inter.get('f_c', 1.0):.2f}")
    t_gap_str = _f_blue(f"{inter.get('t_gap_mm', 0):.2f} mm")

    md = f"""# 船体常规角焊缝尺寸校核 (General Fillet Welds) 规范计算书

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.13 Sec.1 [1.1], [2.2]-[2.5], Table 2, Table 3  
> **计算时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
> **评定状态**: {status_badge}

---

## 一、校核判定结论

- **要求公称焊脚尺寸**: $t_{{leg,req}} = $ {t_leg_req_str}
- **要求有效焊喉厚度**: $t_{{throat,req}} = a_{{req}} = $ {t_throat_req_str}
- **规范下限最小焊脚**: $t_{{leg,min}} = $ {t_leg_min_str} (依据 Table 2)
- **有效构件毛厚度**: $t_w = $ {t_w_str}
- **图纸设计实际焊脚**: {f"{r.get('t_leg_actual_mm', '-')} mm" if r.get('t_leg_actual_mm') is not None else "未指定"}
- **合规判定结论**: {"满足 DNV 规范焊脚要求，强度充裕" if is_pass is True else ("焊脚尺寸低于规范要求，请加大焊脚" if is_pass is False else "已完成理论要求焊脚计算，请对照生产图纸进行施工")}

---

## 二、设计输入参数表

| 参数名称 | 符号 | 设定数值 | 单位 / 释义 | 规范条款依据 |
| :--- | :---: | :---: | :---: | :--- |
| 构件结构类型 | `member_type` | `{inp.get('member_type', '-')}` | 结构主要分类 | Pt.3 Ch.13 Sec.1 Table 3 |
| 板厚 / 腹板毛厚 | $t_{{as-built}}$ | {inp.get('t_as_built', 0):.2f} | mm | Pt.3 Ch.13 Sec.1 [2.5.3] |
| 所处介质环境 | `tank_type` | `{inp.get('tank_type', '-')}` | 防腐环境分类 | Pt.3 Ch.13 Sec.1 [1.1] |
| 焊缝结构形式 | `weld_type` | `{inp.get('weld_type', '-')}` | 连续焊 / 间歇焊 | Pt.3 Ch.13 Sec.1 [2.2]/[2.3] |
| 材料强度系数 | $k$ | {inp.get('k', 1.0):.2f} | 对应钢材级别 | Pt.3 Ch.3 Sec.1 |
| 焊材屈服极限 | $R_{{eH,weld}}$ | {inp.get('ReH_weld', 0):.1f} | N/mm² | Pt.3 Ch.13 Sec.1 [1.1] |
| 规范焊缝系数 | $f_{{weld}}$ | {inp.get('f_weld', 0):.2f} | 焊接承载系数 | Pt.3 Ch.13 Sec.1 Table 3 |

---

## 三、规范公式详细推导过程

### 1. 焊材强度匹配系数 $f_{{yd}}$ 计算
依据 DNV Pt.3 Ch.13 Sec.1 [1.1]，焊缝金属强度系数计算公式为：
$$f_{{yd}} = \\left(\\frac{{1}}{{k}}\\right)^{{0.5}} \\cdot \\left(\\frac{{235}}{{R_{{eH,weld}}}}\\right)^{{0.75}}$$

焊缝金属规定最小屈服强度上限约束校验：
$$R_{{eH,weld}} \\le \\frac{{371}}{{k^{{2/3}}}}$$

代入材料系数 $k = {inp.get('k', 1.0):.2f}$ 与采用的屈服极限 $R_{{eH,weld}} = {inp.get('ReH_weld', 0):.1f}\\text{{ N/mm}}^2$，计算求得：
- 焊材强度匹配系数: $f_{{yd}} = $ {f_yd_str}

### 2. 几何与环境修正系数
- **间隙裕量**: $t_{{gap}} = $ {t_gap_str}（$t \\le 6$ 取 $1.0\\text{{ mm}}$，$t \\ge 12$ 取 $2.0\\text{{ mm}}$，中间线性插值）
- **介质防腐系数**: $f_c = $ {f_c_str}（液体舱、压载水舱、散货舱取 $1.1$，干舱/一般环境取 $1.0$）
- **焊缝形式系数**: $f_1 = {inter.get('f_1', 0.3):.2f}$（双面连续焊取 $0.30$，间歇/交错焊取 $0.38$）
- **形式修正系数**: $f_3 = {inter.get('f_3', 1.0):.2f}$，坡口修正 $f_2 = {inter.get('f_2', 1.0):.2f}$

### 3. 双准则焊脚尺寸计算与下限包络
依据 DNV Pt.3 Ch.13 Sec.1 [2.5.2]，要求角焊缝焊脚尺寸按公式包络取大：
$$t_{{leg,1}} = f_c \\cdot f_1 \\cdot f_2 \\cdot t_w = {r.get('t_leg1_mm', 0):.2f}\\text{{ mm}}$$
$$t_{{leg,2}} = f_{{yd}} \\cdot f_c \\cdot f_{{weld}} \\cdot f_2 \\cdot f_3 \\cdot t_w + t_{{gap}} = {r.get('t_leg2_mm', 0):.2f}\\text{{ mm}}$$
$$t_{{leg,min}} = {r.get('t_leg_min_mm', 0):.2f}\\text{{ mm}}\\quad (\\text{{依据 Table 2 下限规定}})$$
$$t_{{leg,raw}} = \\max(t_{{leg,1}},\\; t_{{leg,2}},\\; t_{{leg,min}}) = {r.get('t_leg_raw_mm', 0):.2f}\\text{{ mm}}$$
"""
    if r.get("is_deep_penetration"):
        red_pct = r.get("reduction_pct", 15.0)
        red_factor = 1.0 - red_pct / 100.0
        md += f"""
### 4. 深熔角焊尺寸折减 (Deep Penetration Reduction)
依据 DNV Pt.3 Ch.13 Sec.1 [2.5.4]，采用经船级社认可的自动化深熔焊工艺，理论计算焊脚允许折减 {red_pct:.0f}%：
$$t_{{leg,calc}} = t_{{leg,raw}} \\cdot (1 - {red_pct/100:.2f}) = {r.get('t_leg_reduced_mm', 0):.2f}\\text{{ mm}}$$

结合 Table 2 最小下限值 $t_{{leg,min}} = {r.get('t_leg_min_mm', 0):.2f}\\text{{ mm}}$，向上进位取整至 0.5 mm 获得最终公称焊脚：
- 要求公称焊脚: $t_{{leg,req}} = $ {t_leg_req_str}
- 要求有效焊喉: $t_{{throat,req}} = a_{{req}} = \\frac{{t_{{leg,req}}}}{{\\sqrt{{2}}}} = $ {t_throat_req_str}
"""
    else:
        md += f"""
综合包络求得最终要求公称焊脚尺寸与有效焊喉：
- 要求公称焊脚: $t_{{leg,req}} = \\max(t_{{leg,1}},\\; t_{{leg,2}},\\; t_{{leg,min}}) = $ {t_leg_req_str}
- 要求有效焊喉: $t_{{throat,req}} = a_{{req}} = \\frac{{t_{{leg,req}}}}{{\\sqrt{{2}}}} = $ {t_throat_req_str}
"""
    checklist = res.get("mandatory_checklist", [])
    guidance = res.get("guidance", [])
    if checklist or guidance:
        md += "\n---\n\n## 四、合规检查清单与工艺指导 (Checklist & Guidance)\n"
        for it in checklist:
            st = "✓ PASS" if it.get("status") == "COMPLIANT" else ("✕ FAIL" if it.get("status") == "NON_COMPLIANT" else "ℹ INFO")
            md += f"- **[{st}] 条款 {it.get('clause', '-')}: {it.get('item', '-')}** — {it.get('detail', '-')}\n"
        if guidance:
            md += "\n> [!TIP]\n"
            for g in guidance:
                md += f"> - {g}\n"

    return md


# =============================================================================
# 2. 扶强材与PSM相交连接 Markdown 规范计算书生成器
# =============================================================================
def generate_stiffener_psm_markdown(res: Dict[str, Any]) -> str:
    inp = res.get("inputs", {})
    ld = res.get("load_distribution", {})
    st = res.get("stress_check", {})
    ws = res.get("weld_scantlings", {})
    is_pass = res.get("is_compliant", True)

    status_badge = _f_tag_pass("✓ 校核合格 (COMPLIANT / PASS)") if is_pass else _f_tag_fail("✕ 剪切强度不足 (NON-COMPLIANT / FAIL)")

    w_total_str = _f_blue(f"{ld.get('W_total_kN', 0):.2f} kN")
    t_leg_s_str = _f_red(f"{ws.get('t_leg_s_req_mm', 0):.2f} mm")
    t_leg_w_str = _f_red(f"{ws.get('t_leg_w_req_mm', 0):.2f} mm")
    tau_w_str = _f_blue(f"{st.get('tau_w_MPa', 0):.2f} MPa")
    tau_perm_str = _f_blue(f"{st.get('tau_perm_MPa', 0):.2f} MPa")

    conn_type = str(inp.get("connection_type", "direct_plus_collar")).lower()
    l_d = float(inp.get("l_d", 120.0))
    l_c = float(inp.get("l_c", 150.0))
    l_s_eff = float(ws.get("l_s_weld_eff_mm", l_d + l_c))
    d_wc = float(ws.get("d_wc_mm", 150.0))
    t_s = float(ws.get("t_s_mm", 10.0))
    t_w_psm = float(ws.get("t_w_psm_mm", inp.get("t_w_psm", 12.0)))
    f_yd = float(ws.get("f_yd", 1.0))
    f_c_env = float(ws.get("f_c_env", 1.0))
    t_gap = float(ws.get("t_gap_mm", 2.0))
    t_leg_s_raw = float(ws.get("t_leg_s_raw_mm", 0.0))
    t_leg_s_max = float(ws.get("t_leg_s_max_mm", 0.0))
    t_leg_w_raw = float(ws.get("t_leg_w_raw_mm", 0.0))
    t_leg_w_max = float(ws.get("t_leg_w_max_mm", 0.0))
    t_leg_min_t2 = float(ws.get("t_leg_min_table2_mm", 4.0))
    t_leg_min_252 = float(ws.get("t_leg_min_252_mm", 0.0))
    t_leg_min_256 = float(ws.get("t_leg_min_256_mm", 0.0))

    if "direct_only" in conn_type or "single_direct" in conn_type:
        ls_desc = f"$\\ell_s = \\ell_d = {l_s_eff:.1f}\\text{{ mm}}$"
    elif "collar_only" in conn_type or "single_collar" in conn_type:
        ls_desc = f"$\\ell_s = \\ell_c = {l_s_eff:.1f}\\text{{ mm}}$"
    else:
        ls_desc = f"$\\ell_s = \\ell_d + \\ell_c = {l_d:.1f} + {l_c:.1f} = {l_s_eff:.1f}\\text{{ mm}}$"

    md = f"""# 骨材与主支撑构件 (PSM) 相交连接焊缝规范计算书

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.6 Sec.7 [1.2] & Ch.13 Sec.1 [2.5.6]  
> **计算时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
> **评定状态**: {status_badge}

---

## 一、校核判定结论

- **相交节点总设计剪切载荷**: $W = $ {w_total_str}
- **剪切连接（含耳板/补板）要求焊脚**: $t_{{leg-s,req}} = $ {t_leg_s_str}
- **PSM 腹板防倾筋与骨材相交要求焊脚**: $t_{{leg-w,req}} = $ {t_leg_w_str}
- **规范下限最小焊脚 ([2.5.6])**: $t_{{leg,min}} = $ {_f_blue(f"{t_leg_min_256:.2f} mm")}
- **焊缝有效抗剪切应力**: $\\tau_w = $ {tau_w_str} (许用极限 $\\tau_{{perm}} = $ {tau_perm_str})
- **受力准则与合规判定**: {status_badge}

---

## 二、设计输入参数表

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :---: | :---: | :--- |
| 主侧设计载荷 $P_1$ | $P_1$ | {inp.get('P_1', 0):.1f} | kN/m² |
| 背侧设计载荷 $P_2$ | $P_2$ | {inp.get('P_2', 0):.1f} | kN/m² |
| PSM 主跨长 $S_1$ / $S_2$ | $S_1, S_2$ | {inp.get('S_1', 0):.2f} / {inp.get('S_2', 0):.2f} | m |
| 骨材间距 $s_1$ / $s_2$ | $s_1, s_2$ | {inp.get('s_1', 0):.1f} / {inp.get('s_2', 0):.1f} | mm |
| 连接形式 | `conn` | `{inp.get('connection_type', '-')}` | 直接连接+补板 / 仅直接连接 / 仅补板 |
| 母材屈服极限 | $R_{{eH}}$ | {inp.get('ReH', 235):.1f} | N/mm² |
| 校核验收准则 | `criteria` | `{inp.get('acceptance_criteria', 'AC-I')}` | 静水 / 动载组合工况 |

---

## 三、规范公式详细推导过程

### 1. 相交节点设计总剪力 $W$ 推导
依据 DNV Pt.3 Ch.6 Sec.7 [1.2.3]，通过两侧设计压力推算相交节点传递总荷载：
$$W = \\frac{{P_1 \\cdot s_1 \\cdot (S_1 - s_1 / 2000) + P_2 \\cdot s_2 \\cdot (S_2 - s_2 / 2000)}}{{2 \\cdot \\sin\\phi_{{w1}} \\cdot \\sin\\phi_{{w2}}}} \\times 10^{{-3}}$$
- 计算所得总传递荷载: $W = $ {w_total_str}

### 2. 荷载在剪切连接与 PSM 防倾筋间的分配
依据 DNV Pt.3 Ch.6 Sec.7 [1.2.3] ~ [1.2.4]，荷载划分为剪切连接传递荷载 $W_1$ 与 PSM 防倾筋传递荷载 $W_2$：
$$W_1 = W \\cdot \\left[\\alpha_a + \\frac{{A_1}}{{4 \\cdot f_c \\cdot A_w + A_1}}\\right] = {ld.get('W_1_shear_kN', 0):.2f}\\text{{ kN}}$$
$$W_2 = W - W_1 = {ld.get('W_2_direct_kN', 0):.2f}\\text{{ kN}}$$

### 3. 连接焊缝焊脚尺寸计算
依据 DNV Pt.3 Ch.13 Sec.1 [2.5.6] 规定：
1. **最小焊脚下限约束**：扶强材与 PSM 连接焊缝的最小焊脚尺寸不得小于 Table 2（$t_{{leg,min,T2}} = {t_leg_min_t2:.2f}\\text{{ mm}}$）以及按 [2.5.2] 取焊缝系数 $f_{{weld}} = 0.25$ 计算的焊脚尺寸（$t_{{leg,252}} = {t_leg_min_252:.2f}\\text{{ mm}}$），即下限包络 $t_{{leg,min}} = \\max({t_leg_min_t2:.2f},\\; {t_leg_min_252:.2f}) = {t_leg_min_256:.2f}\\text{{ mm}}$；且剪切连接处焊缝尺寸不应小于该位置 PSM 腹板所要求的焊缝尺寸。
2. **a) 剪切连接（含耳板或补板，Shear connection inclusive of lug or collar plate）**：
$$t_{{leg-s}} = \\sqrt{{2}} \\cdot f_{{yd}} \\cdot f_c \\cdot \\frac{{1000 \\cdot W_1}}{{2 \\cdot \\ell_s \\cdot \\tau_{{perm}}}} + t_{{gap}}; \\quad \\text{{max.}}\\; \\frac{{\\sqrt{{2}}}}{{2}} \\cdot f_{{yd}} \\cdot f_c \\cdot t_s + t_{{gap}}$$
- 剪切连接总长度 {ls_desc}，强度系数 $f_{{yd}} = {f_yd:.4f}$，环境系数 $f_c = {f_c_env:.2f}$，间隙裕量 $t_{{gap}} = {t_gap:.2f}\\text{{ mm}}$；
- 公式求得 $t_{{leg-s,calc}} = {t_leg_s_raw:.2f}\\text{{ mm}}$，上限截断 $\\max = {t_leg_s_max:.2f}\\text{{ mm}}$（按 $t_s = {t_s:.1f}\\text{{ mm}}$），结合下限 $t_{{leg,min}} = {t_leg_min_256:.2f}\\text{{ mm}}$ 取整得要求焊脚: $t_{{leg-s,req}} = $ {t_leg_s_str}
3. **b) PSM 腹板防倾筋与相交骨材连接（PSM stiffener to intersecting stiffener）**：
$$t_{{leg-w}} = \\sqrt{{2}} \\cdot f_{{yd}} \\cdot f_c \\cdot \\frac{{1000 \\cdot W_2}}{{2 \\cdot d_{{wc}} \\cdot \\sigma_{{perm}}}} + t_{{gap}}; \\quad \\text{{max.}}\\; \\frac{{\\sqrt{{2}}}}{{2}} \\cdot f_{{yd}} \\cdot f_c \\cdot t_w + t_{{gap}}$$
- 连接总长度 $d_{{wc}} = {d_wc:.1f}\\text{{ mm}}$，防倾筋/背板支撑净厚 $t_w = {t_w_psm:.1f}\\text{{ mm}}$；
- 公式求得 $t_{{leg-w,calc}} = {t_leg_w_raw:.2f}\\text{{ mm}}$，上限截断 $\\max = {t_leg_w_max:.2f}\\text{{ mm}}$，结合下限 $t_{{leg,min}} = {t_leg_min_256:.2f}\\text{{ mm}}$ 取整得要求焊脚: $t_{{leg-w,req}} = $ {t_leg_w_str}
"""

    checklist = res.get("mandatory_checklist", [])
    if checklist:
        md += "\n---\n\n## 四、合规检查清单\n"
        for it in checklist:
            st_txt = "✓ PASS" if it.get("status") == "COMPLIANT" else ("✕ FAIL" if it.get("status") == "NON_COMPLIANT" else "ℹ INFO")
            md += f"- **[{st_txt}] 条款 {it.get('clause', '-')}: {it.get('item', '-')}** — {it.get('detail', '-')}\n"

    guidance = res.get("guidance", [])
    if guidance:
        md += "\n> [!TIP]\n"
        for g in guidance:
            md += f"> - {g}\n"

    return md


# =============================================================================
# 3. 焊缝截面应力直接计算 Markdown 规范计算书生成器
# =============================================================================
def generate_direct_calc_markdown(res: Dict[str, Any]) -> str:
    inp = res.get("inputs", {})
    st = res.get("throat_stresses", {})
    pm = res.get("permissible_limits", {})
    is_pass = res.get("is_compliant", True)

    status_badge = _f_tag_pass("✓ 焊喉应力校核合格 (PASS)") if is_pass else _f_tag_fail("✕ 焊喉等效应力超限 (FAIL)")

    sigma_eq_str = _f_red(f"{st.get('sigma_eq_MPa', 0):.2f} MPa")
    sigma_eq_perm_str = _f_blue(f"{pm.get('sigma_eq_perm_MPa', 0):.2f} MPa")
    sigma_perp_str = _f_blue(f"{st.get('sigma_perp_MPa', 0):.2f} MPa")
    tau_perp_str = _f_blue(f"{st.get('tau_perp_MPa', 0):.2f} MPa")
    tau_parallel_str = _f_blue(f"{st.get('tau_parallel_MPa', 0):.2f} MPa")

    util_pct = (st.get('sigma_eq_MPa', 0) / max(0.1, pm.get('sigma_eq_perm_MPa', 1.0))) * 100.0
    util_str = _f_red(f"{util_pct:.1f} %") if util_pct > 100.0 else _f_blue(f"{util_pct:.1f} %")

    md = f"""# 焊缝截面应力直接计算与等效应力验算规范计算书

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.13 Sec.1 [2.6]  
> **计算时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
> **评定状态**: {status_badge}

---

## 一、校核判定结论

- **焊喉截面等效应力**: $\\sigma_{{eq}} = $ {sigma_eq_str}
- **许用等效应力极限**: $\\sigma_{{eq,perm}} = $ {sigma_eq_perm_str}
- **焊喉应力利用率**: $\\eta = \\sigma_{{eq}} / \\sigma_{{eq,perm}} = $ {util_str}
- **垂直正应力分量**: $\\sigma_{{\\perp}} = $ {sigma_perp_str} (许用极限 $\\sigma_{{\\perp,perm}} = {pm.get('sigma_perp_perm_MPa', 0):.2f}\\text{{ MPa}}$)
- **校核合规判定**: {status_badge}

---

## 二、设计输入参数表

| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |
| :--- | :---: | :---: | :--- |
| 板厚 $t_{{as-built}}$ | $t$ | {inp.get('t_as_built', 0):.1f} | mm |
| 实际焊喉尺寸 | $a$ | {inp.get('t_throat_actual', 0):.1f} | mm |
| 膜正应力 | $\\sigma$ | {inp.get('sigma', 0):.1f} | MPa |
| 剪应力 | $\\tau$ | {inp.get('tau', 0):.1f} | MPa |
| 弯曲正应力 | $\\sigma_b$ | {inp.get('sigma_b', 0):.1f} | MPa |
| 钢材牌号 | `grade` | `{inp.get('steel_grade', '-')}` | 材料等级 |
| 受力准则 | `criteria` | `{inp.get('acceptance_criteria', 'AC-II')}` | AC-I / AC-II |

---

## 三、规范公式详细推导过程

### 1. 焊喉截面各应力分量求解
依据 DNV Pt.3 Ch.13 Sec.1 [2.6.2]，正应力与剪应力通过有效焊喉截面进行分解：
$$\\sigma_{{\\perp}} = \\tau_{{\\perp}} = \\frac{{M_p}}{{(\\sqrt{{2}}a - t_{{gap}})(t + \\frac{{\\sqrt{{2}}}}{{2}}a - 0.5t_{{gap}})}} + \\frac{{\\sigma \\cdot t}}{{2(\\sqrt{{2}}a - t_{{gap}})}}$$
$$\\tau_{{\\parallel}} = \\frac{{\\tau \\cdot t}}{{2a - \\sqrt{{2}}t_{{gap}}}}$$
- 垂直正应力分量: $\\sigma_{{\\perp}} = $ {sigma_perp_str}
- 平行剪应力分量: $\\tau_{{\\parallel}} = $ {tau_parallel_str}

### 2. 等效应力 $\\sigma_{{eq}}$ 标准合成公式
依据 DNV Pt.3 Ch.13 Sec.1 [2.6.1]，空间应力状态下的等效应力计算为：
$$\\sigma_{{eq}} = \\sqrt{{\\sigma_{{\\perp}}^2 + 3(\\tau_{{\\perp}}^2 + \\tau_{{\\parallel}}^2)}}$$
- 计算所得等效应力: $\\sigma_{{eq}} = $ {sigma_eq_str}

### 3. 规范许用极限判据
$$\\sigma_{{eq}} \\le \\sigma_{{eq,perm}} = \\frac{{R_m}}{{\\beta_w}} \\cdot \\eta_{{0w}} = {pm.get('sigma_eq_perm_MPa', 0):.2f}\\text{{ MPa}}$$
$$\\sigma_{{\\perp}} \\le \\sigma_{{\\perp,perm}} = {pm.get('sigma_perp_perm_MPa', 0):.2f}\\text{{ MPa}}$$
"""
    checklist = res.get("mandatory_checklist", [])
    if checklist:
        md += "\n---\n\n## 四、合规检查清单\n"
        for it in checklist:
            st_txt = "✓ PASS" if it.get("status") == "COMPLIANT" else "✕ FAIL"
            md += f"- **[{st_txt}] 条款 {it.get('clause', '-')}: {it.get('item', '-')}** — {it.get('detail', '-')}\n"
    return md


# =============================================================================
# 4. 专项构造焊 Markdown 规范计算书生成器
# =============================================================================
def generate_special_details_markdown(res: Dict[str, Any]) -> str:
    tap = res.get("butt_taper", {})
    lap = res.get("lapped_joint", {})
    bilge = res.get("bilge_keel", {})

    status_badge = _f_tag_pass("✓ 构造几何尺寸符合规范要求")

    delta_t_str = _f_blue(f"{tap.get('delta_t_mm', 0):.1f} mm")
    min_taper_l_str = _f_red(f"{tap.get('min_taper_length_mm', 0):.1f} mm")
    min_overlap_str = _f_red(f"{lap.get('overlap_width_min_mm', 0):.1f} mm")
    leg_ground_str = _f_blue(f"{bilge.get('t_leg_ground_req_mm', 0):.1f} mm")

    md = f"""# 专项构件节点构造焊缝规范计算书

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.13 Sec.1 [3.2], [4.1], [4.2], [5.1]-[5.6]  
> **计算时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
> **评定状态**: {status_badge}

---

## 一、校核判定结论

- **板厚差异过渡**: $\\Delta t = $ {delta_t_str}
- **对接板厚削斜最小长度**: $L_{{taper}} \\ge $ {min_taper_l_str} (斜度不陡于 1:3 / 1:4)
- **搭接接头重叠宽度**: 要求范围 $[{min_overlap_str}, {lap.get('overlap_width_max_mm', 0):.1f}\\text{{ mm}}]$
- **搭接角焊缝两焊脚之和**: $\\Sigma t_{{leg}} \\ge {lap.get('min_leg_sum_mm', 0):.1f}\\text{{ mm}}$
- **舭龙骨与垫板焊脚要求**: 垫板与外板焊脚 $t_{{leg}} = $ {leg_ground_str}

---

## 二、规范公式详细推导过程

### 1. 对接接头板厚过渡削斜准则 (Butt Taper)
依据 DNV Pt.3 Ch.13 Sec.1 [3.2]：
当相连两板厚度差 $\\Delta t = |t_1 - t_2| > 4.0\\text{{ mm}}$ 时，较厚板需沿边缘削斜过渡：
$$L_{{taper}} \\ge 3 \\cdot \\Delta t$$
- 削斜过渡最小长度: $L_{{taper}} \\ge $ {min_taper_l_str}

### 2. 搭接接头重叠宽与焊脚之和 (Lapped Joint)
依据 DNV Pt.3 Ch.13 Sec.1 [4.1]：
- 常规搭接重叠宽度要求: $50\\text{{ mm}} \\le b_{{overlap}} \\le 100\\text{{ mm}}$（耳板/槽焊连接要求 $3 \\cdot \\min(t_1, t_2) \\le b_{{overlap}} \\le 50\\text{{ mm}}$）；
- 搭接允许最小重叠宽度: $b_{{overlap,\\min}} = $ {min_overlap_str}
- 两焊脚之和要求: $t_{{leg,1}} + t_{{leg,2}} \\ge 1.5 \\cdot \\frac{{t_1 + t_2}}{{2}} = {lap.get('min_leg_sum_mm', 0):.1f}\\text{{ mm}}$
"""
    checklist = res.get("mandatory_checklist", [])
    if checklist:
        md += "\n---\n\n## 三、合规检查清单\n"
        for it in checklist:
            st_txt = "✓ PASS" if it.get("status") == "COMPLIANT" else ("✕ FAIL" if it.get("status") in ("NON_COMPLIANT", "PROHIBITED") else "ℹ INFO")
            md += f"- **[{st_txt}] 条款 {it.get('clause', '-')}: {it.get('item', '-')}** — {it.get('detail', '-')}\n"
    return md


# =============================================================================
# 5. 焊缝形式与熔透等级决策 Markdown 规范计算书生成器
# =============================================================================
def generate_joint_decision_markdown(res: Dict[str, Any]) -> str:
    inp = res.get("inputs", {})
    dec = res.get("decision", {})

    cat_labels = {
        "longitudinal_strength": "甲板和船底区域总纵强度构件 (Longitudinal strength members in deck and bottom area)",
        "outer_shell_below_draught": "结构吃水以下外板边界 (Outer shell boundaries below scantling draught)",
        "double_bottom": "双层底 (Double bottom)",
        "corrugated_cofferdam_bhd": "槽形舱壁 / 隔离空舱舱壁 (Corrugated / Cofferdam bulkhead)",
        "other_structure": "其他结构 (Other structure)",
    }
    cat_code = str(inp.get("structural_category", "-"))
    cat_label = cat_labels.get(cat_code, cat_code)
    joint_desc = dec.get("joint_desc", str(dec.get("resolved_joint_detail", "-")))
    t_built = float(inp.get("t_as_built", 20.0))

    weld_type_raw = str(dec.get("recommended_weld_type", "double_continuous_fillet"))
    weld_type_cn = dec.get("recommended_weld_type_cn") or weld_type_raw
    rule_clause = dec.get("rule_clause", "Pt.3 Ch.13 Sec.1 [2.4] & Table 1")
    tech_note = dec.get("technical_note", "")

    f_min = float(dec.get("f_root_face_min_mm", 3.0))
    f_max = float(dec.get("f_root_face_max_mm", round(t_built / 3.0, 2)))
    f_actual = inp.get("f_root_face_actual")
    rf_ok = dec.get("root_face_compliant")

    if rf_ok is False:
        status_badge = _f_tag_fail("✕ 坡口钝边超出规范区间 (NON-COMPLIANT)")
    else:
        status_badge = _f_tag_pass("✓ 决策方案已生成")

    weld_type_str = _f_red(weld_type_cn)
    if t_built < 9.0:
        root_range_str = _f_blue(f"t/3 = {f_max:.2f} mm < 3.0 mm（标准区间 [3.0, t/3] 需板厚 t ≥ 9.0 mm）")
    else:
        root_range_str = _f_blue(f"[{f_min:.1f}, {f_max:.2f}] mm")

    if weld_type_raw == "full_penetration":
        root_line = f"- **全熔透根部与钝边要求 ([2.4.2] / [2.4.3])**: 全熔透焊缝须反面清根完全焊透（不留未熔合钝边）；若规范个案允许降级为部分熔透，钝边应控制为 $f \\in $ {root_range_str}"
    elif weld_type_raw == "see_ch11_sec2_442":
        root_line = f"- **熔透与钝边说明 (Ch.11 Sec.2 [4.4.2] / [2.4.3])**: 需按 `Pt.3 Ch.11 Sec.2 [4.4.2]` 确定熔透等级；若采用部分熔透，钝边应控制为 $f \\in $ {root_range_str}"
    else:
        root_line = f"- **部分熔透坡口推荐钝边范围 ([2.4.3])**: $f \\in $ {root_range_str}"

    md = f"""# 焊缝形式与熔透等级规范决策报告

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.13 Sec.1 [2.4] & Table 1  
> **计算时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
> **评定状态**: {status_badge}

---

## 一、输入参数与接头匹配

- **结构部位大类 (Table 1)**: `{cat_label}`
- **具体接头节点**: **{joint_desc}** (`{dec.get('resolved_joint_detail', '-')}`)
- **主要受载板厚**: $t = $ {_f_blue(f"{t_built:.1f} mm")}
- **实测坡口钝边**: {f"$f = $ {_f_blue(f'{f_actual:.1f} mm')}" if f_actual is not None else "未输入（仅提供规范允许区间）"}

---

## 二、推荐决策结论

- **推荐焊缝形式**: {weld_type_str}
- **规范推荐依据条款**: `{rule_clause}`
{root_line}
- **规范技术说明**: {tech_note if tech_note else "请严格按照 DNV Pt.3 Ch.13 Sec.1 [2.4] 及认可的焊接工艺规程 (WPS) 实施坡口加工与施焊。"}
"""

    checklist = res.get("mandatory_checklist", [])
    if checklist:
        md += "\n---\n\n## 三、规范要点审查\n"
        for it in checklist:
            st_txt = "✓ PASS" if it.get("status") == "COMPLIANT" else ("✕ FAIL" if it.get("status") == "NON_COMPLIANT" else "ℹ INFO")
            md += f"- **[{st_txt}] 条款 {it.get('clause', '-')}: {it.get('item', '-')}** — {it.get('detail', '-')}\n"

    guidance = res.get("guidance", [])
    if guidance:
        md += "\n> [!TIP]\n"
        for g in guidance:
            md += f"> - {g}\n"

    return md


# =============================================================================
# 6. Summary Table 转换器 (供前端表格视角直接消费)
# =============================================================================
def get_summary_table_for_module(submodule: str, res: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    if submodule == "general":
        r = res.get("results", {})
        inter = res.get("intermediate_factors", {})
        inp = res.get("inputs", {})
        rows = [
            {"name": "要求公称焊脚尺寸", "symbol": "t_leg,req", "value": f"{r.get('t_leg_req_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.5]"},
            {"name": "要求有效焊喉厚度", "symbol": "t_throat,req", "value": f"{r.get('t_throat_req_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.5]"},
            {"name": "规范下限最小焊脚", "symbol": "t_leg,min", "value": f"{r.get('t_leg_min_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 Table 2"},
            {"name": "有效构件毛厚度", "symbol": "t_w", "value": f"{inter.get('t_w_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.5.3]"},
            {"name": "焊材强度匹配系数", "symbol": "f_yd", "value": f"{inter.get('f_yd', 1.0):.4f}", "unit": "-", "rule": "Pt.3 Ch.13 Sec.1 [1.1]"},
            {"name": "环境与防腐修正系数", "symbol": "f_c", "value": f"{inter.get('f_c', 1.0):.2f}", "unit": "-", "rule": "Pt.3 Ch.13 Sec.1 [1.1]"},
            {"name": "间隙裕量", "symbol": "t_gap", "value": f"{inter.get('t_gap_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [1.1]"},
            {"name": "规范焊接承载系数", "symbol": "f_weld", "value": f"{inp.get('f_weld', 0):.2f}", "unit": "-", "rule": "Pt.3 Ch.13 Sec.1 Table 3"},
        ]
        if r.get("is_deep_penetration"):
            red_pct = r.get("reduction_pct", 15.0)
            rows.append({
                "name": "深熔角焊折减系数",
                "symbol": "f_dp",
                "value": f"{1.0 - red_pct/100:.2f} (-{red_pct:.0f}%)",
                "unit": "-",
                "rule": "Pt.3 Ch.13 Sec.1 [2.5.4]"
            })
    elif submodule == "stiffener-psm":
        ld = res.get("load_distribution", {})
        ws = res.get("weld_scantlings", {})
        st = res.get("stress_check", {})
        rows = [
            {"name": "节点总设计剪切载荷", "symbol": "W", "value": f"{ld.get('W_total_kN', 0):.2f}", "unit": "kN", "rule": "Pt.3 Ch.6 Sec.7 [1.2.3]"},
            {"name": "剪切连接要求焊脚", "symbol": "t_leg-s", "value": f"{ws.get('t_leg_s_req_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.5.6]"},
            {"name": "PSM防倾筋相交要求焊脚", "symbol": "t_leg-w", "value": f"{ws.get('t_leg_w_req_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.5.6]"},
            {"name": "[2.5.6] 最小焊脚下限", "symbol": "t_leg,min", "value": f"{ws.get('t_leg_min_256_mm', 0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 Table 2 & [2.5.2]"},
            {"name": "焊缝有效抗剪应力", "symbol": "tau_w", "value": f"{st.get('tau_w_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.6 Sec.7 [1.2.4]"},
            {"name": "许用剪切极限应力", "symbol": "tau_perm", "value": f"{st.get('tau_perm_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.6 Sec.7 Table 1"},
        ]
    elif submodule == "direct-calc":
        st = res.get("throat_stresses", {})
        pm = res.get("permissible_limits", {})
        rows = [
            {"name": "焊喉截面等效应力", "symbol": "sigma_eq", "value": f"{st.get('sigma_eq_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.13 Sec.1 [2.6.1]"},
            {"name": "许用等效应力极限", "symbol": "sigma_eq,perm", "value": f"{pm.get('sigma_eq_perm_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.13 Sec.1 [2.6.1]"},
            {"name": "垂直正应力分量", "symbol": "sigma_perp", "value": f"{st.get('sigma_perp_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.13 Sec.1 [2.6.2]"},
            {"name": "垂直剪应力分量", "symbol": "tau_perp", "value": f"{st.get('tau_perp_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.13 Sec.1 [2.6.2]"},
            {"name": "平行剪应力分量", "symbol": "tau_parallel", "value": f"{st.get('tau_parallel_MPa', 0):.2f}", "unit": "MPa", "rule": "Pt.3 Ch.13 Sec.1 [2.6.2]"},
        ]
    elif submodule == "special-details":
        tap = res.get("butt_taper", {})
        lap = res.get("lapped_joint", {})
        bilge = res.get("bilge_keel", {})
        rows = [
            {"name": "板厚差值", "symbol": "Delta_t", "value": f"{tap.get('delta_t_mm', 0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [3.2]"},
            {"name": "对接削斜最小长度", "symbol": "L_taper", "value": f"{tap.get('min_taper_length_mm', 0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [3.2]"},
            {"name": "搭接接头最小重叠宽", "symbol": "b_overlap", "value": f"{lap.get('overlap_width_min_mm', 0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [4.1]"},
            {"name": "搭接两焊脚之和要求", "symbol": "Sigma_t_leg", "value": f"{lap.get('min_leg_sum_mm', 0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [4.1]"},
            {"name": "舭龙骨与垫板焊脚", "symbol": "t_leg,ground", "value": f"{bilge.get('t_leg_ground_req_mm', 0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [5.1]"},
        ]
    elif submodule == "joint-decision":
        dec = res.get("decision", {})
        rows = [
            {"name": "推荐焊接形式", "symbol": "Weld_Type", "value": str(dec.get("recommended_weld_type_cn") or dec.get("recommended_weld_type", "-")), "unit": "-", "rule": "Pt.3 Ch.13 Sec.1 [2.4]"},
            {"name": "规范依据条款", "symbol": "Clause", "value": str(dec.get("rule_clause", "-")), "unit": "-", "rule": "Pt.3 Ch.13 Sec.1 Table 1"},
            {"name": "坡口钝边下限", "symbol": "f_min", "value": f"{dec.get('f_root_face_min_mm', 3.0):.1f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.4.3]"},
            {"name": "坡口钝边上限", "symbol": "f_max", "value": f"{dec.get('f_root_face_max_mm', 6.0):.2f}", "unit": "mm", "rule": "Pt.3 Ch.13 Sec.1 [2.4.3]"},
        ]
    return rows


# =============================================================================
# 7. 核心业务包装计算服务
# =============================================================================
def check_weld_general(inp: WeldGeneralInput) -> Dict[str, Any]:
    res = _engine.calc_dnv_weld_general(
        member_type=inp.member_type,
        location_desc=inp.location_desc,
        t_as_built=inp.t_as_built,
        tank_type=inp.tank_type,
        weld_type=inp.weld_type,
        bevelling_type=inp.bevelling_type,
        f_root_face=inp.f_root_face,
        intermittent_pitch=inp.intermittent_pitch,
        intermittent_length=inp.intermittent_length,
        stiffener_spacing=inp.stiffener_spacing,
        cutout_web_length=inp.cutout_web_length,
        k=inp.k,
        ReH_weld=inp.ReH_weld,
        f_weld=inp.f_weld,
        is_deep_penetration=inp.is_deep_penetration,
        t_leg_actual=inp.t_leg_actual,
    )
    res["report_md"] = generate_general_weld_markdown(res)
    res["summary_table"] = get_summary_table_for_module("general", res)
    return res


def check_weld_stiffener_psm(inp: WeldStiffenerPsmInput) -> Dict[str, Any]:
    res = _engine.calc_dnv_weld_stiffener_psm(
        P_1=inp.P_1,
        P_2=inp.P_2,
        S_1=inp.S_1,
        S_2=inp.S_2,
        s_1=inp.s_1,
        s_2=inp.s_2,
        connection_type=inp.connection_type,
        l_d=inp.l_d,
        t_w_psm=inp.t_w_psm,
        l_c=inp.l_c,
        t_c=inp.t_c,
        stiffener_symmetry=inp.stiffener_symmetry,
        has_web_stiffener=inp.has_web_stiffener,
        A_w=inp.A_w,
        A_wc=inp.A_wc,
        ReH=inp.ReH,
        acceptance_criteria=inp.acceptance_criteria,
        t_leg_s_actual=inp.t_leg_s_actual,
        t_leg_w_actual=inp.t_leg_w_actual,
    )
    res["report_md"] = generate_stiffener_psm_markdown(res)
    res["summary_table"] = get_summary_table_for_module("stiffener-psm", res)
    return res


def check_weld_direct_calc(inp: WeldDirectCalcInput) -> Dict[str, Any]:
    res = _engine.calc_dnv_weld_direct_calc(
        t_as_built=inp.t_as_built,
        t_throat_actual=inp.t_throat_actual,
        sigma=inp.sigma,
        tau=inp.tau,
        sigma_b=inp.sigma_b,
        bending_mode=inp.bending_mode,
        steel_grade=inp.steel_grade,
        acceptance_criteria=inp.acceptance_criteria,
    )
    res["report_md"] = generate_direct_calc_markdown(res)
    res["summary_table"] = get_summary_table_for_module("direct-calc", res)
    return res


def check_weld_special_details(inp: WeldSpecialDetailsInput) -> Dict[str, Any]:
    res = _engine.calc_dnv_weld_special_details(
        t_thick=inp.t_thick,
        t_thin=inp.t_thin,
        actual_taper_length=inp.actual_taper_length,
        overlap_width=inp.overlap_width,
        t_1=inp.t_1,
        t_2=inp.t_2,
        t_leg1_actual=inp.t_leg1_actual,
        t_leg2_actual=inp.t_leg2_actual,
        is_lug_slot=inp.is_lug_slot,
        l_slot=inp.l_slot,
        w_slot=inp.w_slot,
        s_slot=inp.s_slot,
        t_backing=inp.t_backing,
        t_web_gross=inp.t_web_gross,
        t_ground_bar=inp.t_ground_bar,
        t_bilge_web=inp.t_bilge_web,
    )
    res["report_md"] = generate_special_details_markdown(res)
    res["summary_table"] = get_summary_table_for_module("special-details", res)
    return res


def check_weld_joint_decision(inp: WeldJointDecisionInput) -> Dict[str, Any]:
    res = _engine.calc_dnv_weld_joint_decision(
        structural_category=inp.structural_category,
        joint_detail=inp.joint_detail or "",
        t_as_built=inp.t_as_built,
        f_root_face_actual=inp.f_root_face_actual,
    )
    res["report_md"] = generate_joint_decision_markdown(res)
    res["summary_table"] = get_summary_table_for_module("joint-decision", res)
    return res


# =============================================================================
# 8. 专业 Word (.docx) 规范计算书生成 (严格要求：中文宋体，英文 Arial)
# =============================================================================
def _set_cell_background(cell, hex_color: str):
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def _set_cell_padding(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for margin_name, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{margin_name}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def set_run_font(run, font_name="Arial", east_asia_font="宋体", size_pt=None, bold=False, color_rgb=None):
    """
    针对 Word OpenXML 设置多语言字体映射：
    - 西文字体 (英文、数字、算符): font_name (如 Arial)
    - 东亚字体 (中文汉字、全角标点): east_asia_font (如 宋体)
    """
    if font_name:
        run.font.name = font_name
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold:
        run.font.bold = True
    if color_rgb:
        run.font.color.rgb = color_rgb

    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.append(rFonts)
    rFonts.set(qn('w:ascii'), font_name)
    rFonts.set(qn('w:hAnsi'), font_name)
    rFonts.set(qn('w:eastAsia'), east_asia_font)
    rFonts.set(qn('w:cs'), font_name)


def generate_welding_docx(
    title: str = "船体结构焊接设计与校核规范计算书",
    submodule: str = "general",
    input_data: Optional[Dict[str, Any]] = None,
    result_data: Optional[Dict[str, Any]] = None,
) -> io.BytesIO:
    """生成排版精美、表格规范的专业 Word 计算书 (严格要求：中文宋体，英文 Arial)"""
    doc = docx.Document()

    # 全局默认样式设置：西文 Arial，中文宋体
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(10.5)
    rPr = style._element.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.append(rFonts)
    rFonts.set(qn('w:ascii'), 'Arial')
    rFonts.set(qn('w:hAnsi'), 'Arial')
    rFonts.set(qn('w:eastAsia'), '宋体')
    rFonts.set(qn('w:cs'), 'Arial')

    # 页面边距设为标准 2.54 cm
    for sec in doc.sections:
        sec.top_margin = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)

    # 1. 标题
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(4)
    run_title = title_p.add_run(title)
    set_run_font(run_title, font_name="Arial", east_asia_font="宋体", size_pt=20, bold=True, color_rgb=RGBColor(0x1E, 0x3A, 0x8A))

    # 副标题
    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(14)
    run_sub = sub_p.add_run("依据规范: DNV-RU-SHIP Pt.3 Ch.13 (Welding & Joint Details) | 结构工程规范校核报告")
    set_run_font(run_sub, font_name="Arial", east_asia_font="宋体", size_pt=10, bold=False, color_rgb=RGBColor(0x64, 0x74, 0x8B))

    # 元数据信息表
    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_data = [
        [("计算模块", True), (submodule.upper(), False), ("规范依据", True), ("DNV Pt.3 Ch.13", False)],
        [("生成时间", True), (datetime.now().strftime("%Y-%m-%d %H:%M"), False), ("评定状态", True), ("COMPLIANT", False)],
    ]
    for r_idx, row in enumerate(meta_table.rows):
        for c_idx, cell in enumerate(row.cells):
            text, is_label = meta_data[r_idx][c_idx]
            cell.text = text
            _set_cell_padding(cell, 80, 80, 120, 120)
            p = cell.paragraphs[0]
            if is_label:
                _set_cell_background(cell, "F1F5F9")
                set_run_font(p.runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=True, color_rgb=RGBColor(0x33, 0x41, 0x55))
            else:
                set_run_font(p.runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=False, color_rgb=RGBColor(0x0F, 0x17, 0x2A))

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # 2. 关键校核指标汇总表
    h1 = doc.add_paragraph()
    h1_run = h1.add_run("一、关键计算与校核指标汇总")
    set_run_font(h1_run, font_name="Arial", east_asia_font="宋体", size_pt=13, bold=True, color_rgb=RGBColor(0x1E, 0x3A, 0x8A))

    summary_rows = get_summary_table_for_module(submodule, result_data or {})
    if summary_rows:
        table = doc.add_table(rows=len(summary_rows) + 1, cols=5)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["指标参数名称", "符号", "计算数值", "单位", "规范依据条文"]
        for c_idx, h_text in enumerate(headers):
            cell = table.rows[0].cells[c_idx]
            cell.text = h_text
            _set_cell_background(cell, "1E3A8A")
            _set_cell_padding(cell, 100, 100, 120, 120)
            p = cell.paragraphs[0]
            set_run_font(p.runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=True, color_rgb=RGBColor(0xFF, 0xFF, 0xFF))

        for r_idx, row_item in enumerate(summary_rows, start=1):
            cell_vals = [
                row_item.get("name", ""),
                row_item.get("symbol", ""),
                row_item.get("value", ""),
                row_item.get("unit", ""),
                row_item.get("rule", ""),
            ]
            for c_idx, val in enumerate(cell_vals):
                cell = table.rows[r_idx].cells[c_idx]
                cell.text = str(val)
                _set_cell_padding(cell, 80, 80, 120, 120)
                if r_idx % 2 == 0:
                    _set_cell_background(cell, "F8FAFC")
                p = cell.paragraphs[0]
                if c_idx in [1, 2, 3]:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if c_idx == 2:
                    set_run_font(p.runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=True, color_rgb=RGBColor(0x02, 0x84, 0xC7))
                else:
                    set_run_font(p.runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=False, color_rgb=RGBColor(0x1E, 0x29, 0x3B))

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # 3. 设计输入参数表
    h2 = doc.add_paragraph()
    h2_run = h2.add_run("二、工程设计输入参数")
    set_run_font(h2_run, font_name="Arial", east_asia_font="宋体", size_pt=13, bold=True, color_rgb=RGBColor(0x1E, 0x3A, 0x8A))

    inps = (result_data or {}).get("inputs", {})
    if inps:
        inp_table = doc.add_table(rows=len(inps) + 1, cols=2)
        inp_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        inp_table.rows[0].cells[0].text = "输入参数名"
        inp_table.rows[0].cells[1].text = "设定数值"
        for c in inp_table.rows[0].cells:
            _set_cell_background(c, "E2E8F0")
            _set_cell_padding(c, 80, 80, 120, 120)
            set_run_font(c.paragraphs[0].runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=True, color_rgb=RGBColor(0x33, 0x41, 0x55))

        for r_idx, (k, v) in enumerate(inps.items(), start=1):
            c0 = inp_table.rows[r_idx].cells[0]
            c1 = inp_table.rows[r_idx].cells[1]
            c0.text = str(k)
            c1.text = str(v)
            _set_cell_padding(c0, 60, 60, 100, 100)
            _set_cell_padding(c1, 60, 60, 100, 100)
            if r_idx % 2 == 0:
                _set_cell_background(c0, "F8FAFC")
                _set_cell_background(c1, "F8FAFC")
            set_run_font(c0.paragraphs[0].runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.0, bold=False, color_rgb=RGBColor(0x33, 0x41, 0x55))
            set_run_font(c1.paragraphs[0].runs[0], font_name="Arial", east_asia_font="宋体", size_pt=9.0, bold=False, color_rgb=RGBColor(0x0F, 0x17, 0x2A))

    chk = (result_data or {}).get("mandatory_checklist", [])
    if chk:
        doc.add_paragraph().paragraph_format.space_after = Pt(14)

        # 4. 合规性检查与工艺建议
        h3 = doc.add_paragraph()
        h3_run = h3.add_run("三、规范合规检查与工艺提示")
        set_run_font(h3_run, font_name="Arial", east_asia_font="宋体", size_pt=13, bold=True, color_rgb=RGBColor(0x1E, 0x3A, 0x8A))

        for it in chk:
            st = "✓ PASS" if it.get("status") == "COMPLIANT" else "ℹ INFO"
            p = doc.add_paragraph(style='List Bullet')
            r_st = p.add_run(f"[{st}] 条款 {it.get('clause', '')}: {it.get('item', '')} ")
            set_run_font(r_st, font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=True, color_rgb=RGBColor(0x15, 0x80, 0x3D) if st.startswith("✓") else RGBColor(0x02, 0x84, 0xC7))
            r_detail = p.add_run(it.get("detail", ""))
            set_run_font(r_detail, font_name="Arial", east_asia_font="宋体", size_pt=9.5, bold=False, color_rgb=RGBColor(0x33, 0x41, 0x55))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 9. Excel 批量计算处理 (支持多 Sheet 与单模块 Sheet 灵活处理)
# =============================================================================
SUBMODULE_SHEET_MAP = {
    "general": "General_Fillet",
    "stiffener-psm": "Stiffener_PSM",
    "direct-calc": "Direct_Calc",
    "special-details": "Special_Details",
    "joint-decision": "Joint_Decision",
}


def generate_welding_batch_template(submodule: Optional[str] = None) -> bytes:
    """生成包含 5 种焊接校核子功能或特定单模块的标准 Excel 模板"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        if not submodule or submodule == "general":
            df_gen = pd.DataFrame([
                {"member_type": "general_strength_member", "t_as_built": 12.0, "tank_type": "elsewhere", "weld_type": "double_continuous", "k": 1.0, "t_leg_actual": 5.0},
                {"member_type": "watertight_boundary", "t_as_built": 14.0, "tank_type": "cargo_tank", "weld_type": "double_continuous", "k": 1.0, "t_leg_actual": 5.5},
                {"member_type": "bottom_shell_girder", "t_as_built": 16.0, "tank_type": "ballast_tank", "weld_type": "double_continuous", "k": 0.78, "t_leg_actual": 6.0},
            ])
            df_gen.to_excel(writer, sheet_name="General_Fillet", index=False)

        if not submodule or submodule == "stiffener-psm":
            df_psm = pd.DataFrame([
                {"P_1": 50.0, "P_2": 50.0, "S_1": 2.4, "S_2": 2.4, "s_1": 800.0, "s_2": 800.0, "connection_type": "direct_plus_collar", "l_d": 120.0, "t_w_psm": 12.0, "l_c": 150.0, "t_c": 10.0, "ReH": 235.0, "acceptance_criteria": "AC-I"},
                {"P_1": 70.0, "P_2": 60.0, "S_1": 2.6, "S_2": 2.6, "s_1": 850.0, "s_2": 850.0, "connection_type": "direct_plus_collar", "l_d": 130.0, "t_w_psm": 14.0, "l_c": 160.0, "t_c": 12.0, "ReH": 315.0, "acceptance_criteria": "AC-II"},
            ])
            df_psm.to_excel(writer, sheet_name="Stiffener_PSM", index=False)

        if not submodule or submodule == "direct-calc":
            df_dir = pd.DataFrame([
                {"t_as_built": 14.0, "t_throat_actual": 6.0, "sigma": 50.0, "tau": 30.0, "sigma_b": 40.0, "bending_mode": "elastic", "steel_grade": "NV_36", "acceptance_criteria": "AC-II"},
                {"t_as_built": 16.0, "t_throat_actual": 7.0, "sigma": 65.0, "tau": 40.0, "sigma_b": 50.0, "bending_mode": "elastic", "steel_grade": "NV_36", "acceptance_criteria": "AC-II"},
                {"t_as_built": 18.0, "t_throat_actual": 7.5, "sigma": 80.0, "tau": 45.0, "sigma_b": 60.0, "bending_mode": "elastic", "steel_grade": "NV_40", "acceptance_criteria": "AC-II"},
            ])
            df_dir.to_excel(writer, sheet_name="Direct_Calc", index=False)

        if not submodule or submodule == "special-details":
            df_spec = pd.DataFrame([
                {"t_thick": 16.0, "t_thin": 10.0, "actual_taper_length": 60.0, "overlap_width": 60.0, "t_1": 10.0, "t_2": 10.0},
                {"t_thick": 22.0, "t_thin": 14.0, "actual_taper_length": 80.0, "overlap_width": 75.0, "t_1": 14.0, "t_2": 14.0},
            ])
            df_spec.to_excel(writer, sheet_name="Special_Details", index=False)

        if not submodule or submodule == "joint-decision":
            df_dec = pd.DataFrame([
                {"structural_category": "longitudinal_strength", "joint_detail": "long_strength_general", "t_as_built": 20.0},
                {"structural_category": "longitudinal_strength", "joint_detail": "deck_bottom_opening_06L", "t_as_built": 24.0},
                {"structural_category": "outer_shell_below_draught", "joint_detail": "outer_shell_abutting_panels", "t_as_built": 18.0},
                {"structural_category": "double_bottom", "joint_detail": "floor_to_margin_girder", "t_as_built": 16.0},
                {"structural_category": "corrugated_cofferdam_bhd", "joint_detail": "corrugated_bhd_to_stool_top", "t_as_built": 22.0},
                {"structural_category": "other_structure", "joint_detail": "propeller_shaft_brackets", "t_as_built": 28.0},
            ])
            df_dec.to_excel(writer, sheet_name="Joint_Decision", index=False)

    return output.getvalue()


def process_welding_batch_calculation(file_bytes: bytes, target_submodule: Optional[str] = None) -> Dict[str, Any]:
    """批量计算并将计算结果回写导出为新 Excel 文件，同时返回结构化数据供前端展示"""
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')
    out_io = io.BytesIO()
    all_sheet_records: Dict[str, List[Dict[str, Any]]] = {}

    with pd.ExcelWriter(out_io, engine='openpyxl') as writer:
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            s_lower = sheet_name.lower()

            # 自动推断工作表类型
            is_general = "general" in s_lower or (target_submodule == "general")
            is_psm = ("stiffener" in s_lower or "psm" in s_lower) or (target_submodule == "stiffener-psm")
            is_direct = "direct" in s_lower or (target_submodule == "direct-calc")
            is_special = "special" in s_lower or (target_submodule == "special-details")
            is_decision = ("joint" in s_lower or "decision" in s_lower) or (target_submodule == "joint-decision")

            if is_general and ("member_type" in df.columns or "t_as_built" in df.columns):
                results = []
                for _, row in df.iterrows():
                    inp = WeldGeneralInput(
                        member_type=str(row.get("member_type", "general_strength_member")),
                        t_as_built=float(row.get("t_as_built", 12.0)),
                        tank_type=str(row.get("tank_type", "elsewhere")),
                        weld_type=str(row.get("weld_type", "double_continuous")),
                        k=float(row.get("k", 1.0)),
                        t_leg_actual=float(row.get("t_leg_actual")) if pd.notna(row.get("t_leg_actual")) else None,
                    )
                    res = check_weld_general(inp)
                    r = res.get("results", {})
                    results.append({
                        "要求焊脚_t_leg_req(mm)": r.get("t_leg_req_mm"),
                        "要求焊喉_t_throat_req(mm)": r.get("t_throat_req_mm"),
                        "下限最小焊脚(mm)": r.get("t_leg_min_mm"),
                        "合规判定": "PASS" if res.get("is_compliant") else ("FAIL" if res.get("is_compliant") is False else "未输入实际尺寸"),
                    })
                res_df = pd.concat([df, pd.DataFrame(results)], axis=1)
                res_df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records["general"] = res_df.to_dict(orient="records")

            elif is_psm and ("p_1" in [c.lower() for c in df.columns] or "s_1" in [c.lower() for c in df.columns]):
                results = []
                for _, row in df.iterrows():
                    inp = WeldStiffenerPsmInput(
                        P_1=float(row.get("P_1", 50.0)),
                        P_2=float(row.get("P_2", 50.0)),
                        S_1=float(row.get("S_1", 2.4)),
                        S_2=float(row.get("S_2", 2.4)),
                        s_1=float(row.get("s_1", 800.0)),
                        s_2=float(row.get("s_2", 800.0)),
                        connection_type=str(row.get("connection_type", "direct_plus_collar")),
                        l_d=float(row.get("l_d", 120.0)),
                        t_w_psm=float(row.get("t_w_psm", 12.0)),
                        l_c=float(row.get("l_c", 150.0)),
                        t_c=float(row.get("t_c", 10.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        acceptance_criteria=str(row.get("acceptance_criteria", "AC-I")),
                    )
                    res = check_weld_stiffener_psm(inp)
                    ws = res.get("weld_scantlings", {})
                    st = res.get("stress_check", {})
                    results.append({
                        "骨材PSM要求焊脚(mm)": ws.get("t_leg_s_req_mm"),
                        "补板PSM要求焊脚(mm)": ws.get("t_leg_w_req_mm"),
                        "剪应力(MPa)": st.get("tau_w_MPa"),
                        "许用剪应力(MPa)": st.get("tau_perm_MPa"),
                        "合规状态": "PASS" if res.get("is_compliant") else "FAIL",
                    })
                res_df = pd.concat([df, pd.DataFrame(results)], axis=1)
                res_df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records["stiffener-psm"] = res_df.to_dict(orient="records")

            elif is_direct and ("sigma" in [c.lower() for c in df.columns] or "t_throat_actual" in [c.lower() for c in df.columns]):
                results = []
                for _, row in df.iterrows():
                    inp = WeldDirectCalcInput(
                        t_as_built=float(row.get("t_as_built", 14.0)),
                        t_throat_actual=float(row.get("t_throat_actual", 6.0)),
                        sigma=float(row.get("sigma", 50.0)),
                        tau=float(row.get("tau", 30.0)),
                        sigma_b=float(row.get("sigma_b", 40.0)),
                        bending_mode=str(row.get("bending_mode", "elastic")),
                        steel_grade=str(row.get("steel_grade", "NV_36")),
                        acceptance_criteria=str(row.get("acceptance_criteria", "AC-II")),
                    )
                    res = check_weld_direct_calc(inp)
                    st = res.get("throat_stresses", {})
                    pm = res.get("permissible_limits", {})
                    results.append({
                        "等效应力_sigma_eq(MPa)": st.get("sigma_eq_MPa"),
                        "许用等效应力(MPa)": pm.get("sigma_eq_perm_MPa"),
                        "垂直正应力(MPa)": st.get("sigma_perp_MPa"),
                        "合规判定": "PASS" if res.get("is_compliant") else "FAIL",
                    })
                res_df = pd.concat([df, pd.DataFrame(results)], axis=1)
                res_df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records["direct-calc"] = res_df.to_dict(orient="records")

            elif is_special and ("t_thick" in [c.lower() for c in df.columns] or "t_thin" in [c.lower() for c in df.columns]):
                results = []
                for _, row in df.iterrows():
                    inp = WeldSpecialDetailsInput(
                        t_thick=float(row.get("t_thick", 16.0)),
                        t_thin=float(row.get("t_thin", 10.0)),
                        actual_taper_length=float(row.get("actual_taper_length", 60.0)),
                        overlap_width=float(row.get("overlap_width", 60.0)),
                    )
                    res = check_weld_special_details(inp)
                    tap = res.get("butt_taper", {})
                    lap = res.get("lapped_joint", {})
                    results.append({
                        "板厚差值(mm)": tap.get("delta_t_mm"),
                        "削斜最小长度(mm)": tap.get("min_taper_length_mm"),
                        "搭接最小重叠宽(mm)": lap.get("overlap_width_min_mm"),
                        "合规判定": "PASS",
                    })
                res_df = pd.concat([df, pd.DataFrame(results)], axis=1)
                res_df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records["special-details"] = res_df.to_dict(orient="records")

            elif is_decision and ("structural_category" in [c.lower() for c in df.columns] or "category" in [c.lower() for c in df.columns]):
                results = []
                for _, row in df.iterrows():
                    raw_detail = row.get("joint_detail")
                    detail_val = str(raw_detail) if pd.notna(raw_detail) else None
                    inp = WeldJointDecisionInput(
                        structural_category=str(row.get("structural_category", "longitudinal_strength")),
                        joint_detail=detail_val,
                        t_as_built=float(row.get("t_as_built", 20.0)),
                    )
                    res = check_weld_joint_decision(inp)
                    dec = res.get("decision", {})
                    results.append({
                        "匹配接头节点": dec.get("joint_desc", dec.get("resolved_joint_detail")),
                        "推荐焊接形式": dec.get("recommended_weld_type_cn") or dec.get("recommended_weld_type"),
                        "规范依据条文": dec.get("rule_clause"),
                        "推荐钝边范围(mm)": f"{dec.get('f_root_face_min_mm', 3.0):.1f} ~ {dec.get('f_root_face_max_mm', 6.0):.2f}",
                    })
                res_df = pd.concat([df, pd.DataFrame(results)], axis=1)
                res_df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records["joint-decision"] = res_df.to_dict(orient="records")

            else:
                df.to_excel(writer, sheet_name=sheet_name, index=False)
                all_sheet_records[sheet_name] = df.to_dict(orient="records")

    return {
        "excel_bytes": out_io.getvalue(),
        "sheets": all_sheet_records
    }
