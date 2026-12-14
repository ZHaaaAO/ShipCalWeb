# -*- coding: utf-8 -*-
"""
Business Service for Minimum Scantling Thickness Module (MinThickness)
DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.8 Sec.2 Minimum Scantling & Buckling
Includes:
1. Complete DNV Plating (17 items), PSM (9 items), Stiffener (10 items) rules
2. PSM & Stiffener Buckling Checks (Web & Flange)
3. PSM Web Stiffener Stiffness Calculation & Profile Optimization Iteration
4. Built-in DNV HP Bulb / Welded T / Flat Bar / Angle Profile Mechanical Analysis
5. Professional Markdown Calculation Books with LaTeX KaTeX formatting & Blue Badges
6. Word (.docx) & Excel Batch Analysis Exports
"""
import io
import math
import os
import sys
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_MODULE_ROOT = os.path.dirname(_CURRENT_DIR)
_WORKSPACE_ROOT = os.path.dirname(_MODULE_ROOT)
for p in [_MODULE_ROOT, _WORKSPACE_ROOT]:
    if p not in sys.path:
        sys.path.insert(0, p)

from core.rules.dnv.stiffener_database import STIFFENER_DATA
from core.rules.dnv.min_thickness_calc import THICKNESS_DATA, PSM_DATA, STIFFENER_MIN_DATA, calc_profile_properties


# =============================================================================
# 0. 材料系数与材料极限转换辅助函数
# =============================================================================
def get_k_from_reh(reh: float) -> float:
    """依据 DNV Pt.3 Ch.3 Sec.1 Table 2，根据屈服应力 ReH 线性插值计算材料系数 k"""
    if reh <= 235.0:
        return 1.00
    elif reh >= 460.0:
        return 0.62
    points = [
        (235.0, 1.00),
        (315.0, 0.78),
        (355.0, 0.72),
        (390.0, 0.68),
        (460.0, 0.62)
    ]
    for i in range(len(points) - 1):
        r1, k1 = points[i]
        r2, k2 = points[i + 1]
        if r1 <= reh <= r2:
            return round(k1 + (k2 - k1) * (reh - r1) / (r2 - r1), 4)
    return 1.00


def round_up_to_half(val: float) -> float:
    """规范毛厚度向上圆整至 0.5 mm 模数"""
    return math.ceil(val * 2.0) / 2.0


# =============================================================================
# 1. 全船规范对照总览表生成
# =============================================================================
def get_global_scantling_tables(L: float, k: float, ReH: float = 235.0) -> Dict[str, Any]:
    """生成全船 17 项外板/舱壁、9 项 PSM、10 项骨材最小厚度总览表"""
    L2 = min(L, 300.0)
    L1 = min(L, 250.0)
    sqrt_k = math.sqrt(k)

    # 1. Plating (17 项)
    plating_rows = []
    for idx, item in enumerate(THICKNESS_DATA, start=1):
        a = item["a"]
        b = item["b"]
        t_net = a + b * L2 * sqrt_k
        t_gr = round_up_to_half(t_net + 1.5)
        plating_rows.append({
            "id": idx,
            "element": item["Element"],
            "location": item["Location"],
            "a": a,
            "b": b,
            "t_net": round(t_net, 2),
            "t_gr": round(t_gr, 1),
            "formula": f"{a:.1f} + {b:.3f} × {L2:.1f} × √{k:.3f}"
        })

    # 2. PSM (9 项)
    psm_rows = []
    for idx, item in enumerate(PSM_DATA, start=1):
        a = item["a"]
        b = item["b"]
        t_net = a + b * L2 * sqrt_k
        t_gr = round_up_to_half(t_net + 1.5)
        psm_rows.append({
            "id": idx,
            "element": item["Element"],
            "a": a,
            "b": b,
            "t_net": round(t_net, 2),
            "t_gr": round(t_gr, 1),
            "formula": f"{a:.1f} + {b:.3f} × {L2:.1f} × √{k:.3f}"
        })

    # 3. Stiffeners (10 项)
    stiff_rows = []
    for idx, item in enumerate(STIFFENER_MIN_DATA, start=1):
        a = item["a"]
        b = item["b"]
        t_net = a + b * L1
        t_gr = round_up_to_half(t_net + 1.5)
        stiff_rows.append({
            "id": idx,
            "element": item["Element"],
            "location": item["Location"],
            "a": a,
            "b": b,
            "t_net": round(t_net, 2),
            "t_gr": round(t_gr, 1),
            "formula": f"{a:.1f} + {b:.3f} × {L1:.1f}"
        })

    return {
        "params": {
            "L": L,
            "L1": L1,
            "L2": L2,
            "k": k,
            "ReH": ReH
        },
        "plating_table": plating_rows,
        "psm_table": psm_rows,
        "stiffener_table": stiff_rows
    }


# =============================================================================
# 2. Tab 1: 外壳及舱壁板格最小净厚度计算 (Plating)
# =============================================================================
def calculate_plating(
    element: str,
    location: str,
    L: float,
    k: Optional[float] = None,
    ReH: float = 235.0,
    tc: float = 1.5,
    t_act: Optional[float] = None,
    t_gr_act: Optional[float] = None
) -> Dict[str, Any]:
    if k is None or k <= 0:
        k = get_k_from_reh(ReH)

    # 在 THICKNESS_DATA 中查找匹配系数
    matched = None
    for item in THICKNESS_DATA:
        if item["Location"] == location:
            matched = item
            break
    if not matched:
        for item in THICKNESS_DATA:
            if item["Element"] == element:
                matched = item
                break
    if not matched:
        matched = {"Element": element, "Location": location, "a": 4.5, "b": 0.015}

    a = matched["a"]
    b = matched["b"]
    L2 = min(L, 300.0)
    sqrt_k = math.sqrt(k)

    # 规范净板厚
    t_net_req = a + b * L2 * sqrt_k
    # 规范毛板厚要求 (考虑向上圆整 0.5mm 模数)
    t_gr_req = round_up_to_half(t_net_req + tc)

    # 实供判定
    is_passed = True
    eff_t_net_act = t_act
    if eff_t_net_act is None and t_gr_act is not None:
        eff_t_net_act = t_gr_act - tc

    if eff_t_net_act is not None:
        margin = eff_t_net_act - t_net_req
        margin_pct = (margin / t_net_req) * 100.0 if t_net_req > 0 else 0.0
        is_passed = (eff_t_net_act >= t_net_req - 1e-4)
    else:
        margin = 0.0
        margin_pct = 0.0
        eff_t_net_act = t_net_req

    status_badge = "PASS" if is_passed else "FAIL"
    status_text = "合格 (PASS)" if is_passed else "不满足规范要求 (FAIL)"

    # 生成 Markdown 规范计算书
    md_content = f"""# 外壳及舱壁板格最小净厚度规范计算书 (Plating Minimum Thickness)

**规范依据**: DNV-RU-SHIP Pt.3 Ch.6 Sec.3 Table 1 & Table 2

---

### 一、 校核结论与合规判定

- **综合评定**: <span class="param-blue">**{status_text}**</span>
- **构件分类**: <span class="param-blue">**{matched['Element']}**</span>
- **结构具体位置**: <span class="param-blue">**{matched['Location']}**</span>
- **规范要求最小净板厚**: <span class="param-blue">**{t_net_req:.2f} mm**</span>
- **规范推荐建造毛板厚**: <span class="param-blue">**{t_gr_req:.1f} mm**</span> (含腐蚀裕量 $t_c = {tc:.1f}\\text{{ mm}}$)
- **实际提供净板厚**: <span class="param-blue">**{eff_t_net_act:.2f} mm**</span> (厚度富余量: <span class="param-blue">**{margin:+.2f} mm ({margin_pct:+.1f}%)**</span>)

---

### 二、 设计输入参数表

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范与设计说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范计算船长 | $L$ | {L:.2f} | $\\mathrm{{m}}$ | 规则计算船长，截断长度 $L_2 = \\min(L, 300) = {L2:.2f}\\text{{ m}}$ |
| 材料屈服极限 | $R_{{\\mathrm{{eH}}}}$ | {ReH:.1f} | $\\mathrm{{N/mm^2}}$ | 船体结构钢屈服应力 |
| 材料强度系数 | $k$ | {k:.4f} | $-$ | 依据 DNV Pt.3 Ch.3 Sec.1 计算材料系数 |
| 构件厚度基准常数 | $a$ | {a:.2f} | $-$ | DNV Table 1 构件位置常数 |
| 船长换算尺度系数 | $b$ | {b:.3f} | $-$ | DNV Table 1 船长线性系数 |
| 规范设计腐蚀裕量 | $t_c$ | {tc:.2f} | $\\mathrm{{mm}}$ | 标准结构腐蚀余量 |
| 实际提供净厚度 | $t_{{\\mathrm{{net,act}}}}$ | {eff_t_net_act:.2f} | $\\mathrm{{mm}}$ | 实船施工采用设计净厚度 |

---

### 三、 规范计算过程与公式推导

#### 1. 规范计算船长修正系数
根据 DNV-RU-SHIP Pt.3 Ch.6 Sec.3 [1.1]，板格最小净厚度计算中船长取值受上限约束：
$$L_2 = \\min(L,\\; 300.0) = \\min({L:.2f},\\; 300.0) = {L2:.2f}\\text{{ m}}$$

#### 2. 规范最小净板厚公式推导
依据 DNV Pt.3 Ch.6 Sec.3 Table 1 公式：
$$t_{{\\mathrm{{net,req}}}} = a + b \\cdot L_2 \\sqrt{{k}}$$
代入构件位置常数 $a = {a:.2f}$，$b = {b:.3f}$ 及材料系数 $k = {k:.4f}$：
$$t_{{\\mathrm{{net,req}}}} = {a:.2f} + {b:.3f} \\times {L2:.2f} \\times \\sqrt{{{k:.4f}}} = {t_net_req:.2f}\\text{{ mm}}$$

#### 3. 规范推荐建造毛板厚度
考虑实船施工腐蚀裕量 $t_c = {tc:.1f}\\text{{ mm}}$ 并向上圆整至 $0.5\\text{{ mm}}$ 施工模数：
$$t_{{\\mathrm{{gr,req}}}} = \\mathrm{{round}}_{{0.5}}(t_{{\\mathrm{{net,req}}}} + t_c) = \\mathrm{{round}}_{{0.5}}({t_net_req:.2f} + {tc:.2f}) = {t_gr_req:.1f}\\text{{ mm}}$$

#### 4. 净板厚裕度校核判定
$$t_{{\\mathrm{{net,act}}}} = {eff_t_net_act:.2f}\\text{{ mm}} \\; \\ge \\; t_{{\\mathrm{{net,req}}}} = {t_net_req:.2f}\\text{{ mm}} \\implies \\mathbf{{{status_badge}}}$$
"""

    return {
        "status": status_badge,
        "is_passed": is_passed,
        "element": matched["Element"],
        "location": matched["Location"],
        "a": a,
        "b": b,
        "L": L,
        "L2": L2,
        "k": k,
        "ReH": ReH,
        "tc": tc,
        "t_net_req": round(t_net_req, 2),
        "t_gr_req": round(t_gr_req, 1),
        "t_net_act": round(eff_t_net_act, 2),
        "margin": round(margin, 2),
        "margin_pct": round(margin_pct, 1),
        "markdown_report": md_content
    }


# =============================================================================
# 3. Tab 2: 主要支撑构件 PSM 最小板厚与屈曲计算 (PSM)
# =============================================================================
def calculate_psm(
    element_desc: str,
    L: float,
    k: Optional[float] = None,
    ReH: float = 355.0,
    tc: float = 1.5,
    tw_act: Optional[float] = None,
    check_buckling: bool = True,
    sw: float = 800.0,
    cw_type: str = "100 (default)",
    ptype: str = "Angle, L2 and L3 bars",
    bf_out: float = 90.0,
    tf_act: Optional[float] = None,
    cf_cond: bool = False
) -> Dict[str, Any]:
    if k is None or k <= 0:
        k = get_k_from_reh(ReH)

    matched = None
    for item in PSM_DATA:
        if item["Element"] == element_desc:
            matched = item
            break
    if not matched:
        matched = {"Element": element_desc, "a": 5.0, "b": 0.015}

    a = matched["a"]
    b = matched["b"]
    L2 = min(L, 300.0)
    sqrt_k = math.sqrt(k)

    # 规范最小净板厚
    t_min_req = a + b * L2 * sqrt_k
    t_min_gr = round_up_to_half(t_min_req + tc)

    # 屈曲校核
    Cw = 125.0 if "125" in str(cw_type) else 100.0
    tw_buck_req = (sw / Cw) * math.sqrt(ReH / 235.0) if Cw > 0 and ReH > 0 else 0.0

    # 面板屈曲
    Cf = (22.0 if cf_cond else 12.0) if ptype in ["Angle, L2 and L3 bars", "T-bars", "焊接T型钢 (Welded T)"] else None
    tf_buck_req = (bf_out / Cf) * math.sqrt(ReH / 235.0) if (Cf is not None and ReH > 0) else None
    bf_max_allow = (Cf * tf_act * math.sqrt(235.0 / ReH)) if (Cf is not None and tf_act is not None and tf_act > 0) else None

    # 控制净板厚 (腹板)
    governing_tw = max(t_min_req, tw_buck_req) if check_buckling else t_min_req

    # 判定
    eff_tw_act = tw_act if tw_act is not None else governing_tw
    tw_passed = (eff_tw_act >= governing_tw - 1e-4)

    tf_passed = True
    if check_buckling and tf_buck_req is not None and tf_act is not None and tf_act > 0:
        tf_passed = (tf_act >= tf_buck_req - 1e-4)

    is_passed = tw_passed and tf_passed
    status_badge = "PASS" if is_passed else "FAIL"
    status_text = "全部合格 (PASS)" if is_passed else "存在不满足指标 (FAIL)"

    # Markdown 计算书
    md_content = f"""# 主要支撑构件 PSM 最小净板厚与受压屈曲规范计算书

**规范依据**: DNV-RU-SHIP Pt.3 Ch.6 Sec.5 (Minimum Scantlings) & Pt.3 Ch.8 Sec.2 (Buckling)

---

### 一、 校核结论与合规判定

- **综合评定**: <span class="param-blue">**{status_text}**</span>
- **主要支撑构件类别**: <span class="param-blue">**{matched['Element']}**</span>
- **PSM 规范最小净板厚 $t_{{\\mathrm{{min}}}}$**: <span class="param-blue">**{t_min_req:.2f} mm**</span> (推荐毛厚度: <span class="param-blue">**{t_min_gr:.1f} mm**</span>)
- **PSM 腹板受压屈曲厚度 $t_{{\\mathrm{{w,buck}}}}$**: <span class="param-blue">**{tw_buck_req:.2f} mm**</span> (细长比系数 $C_w = {Cw:.0f}$)
- **腹板设计控制净板厚 $t_{{\\mathrm{{w,gov}}}}$**: <span class="param-blue">**{governing_tw:.2f} mm**</span> (实供: <span class="param-blue">**{eff_tw_act:.2f} mm**</span>, <span class="param-blue">**{'✅ 满足' if tw_passed else '❌ 不足'}**</span>)
"""

    if check_buckling and tf_buck_req is not None:
        tf_act_str = f"{tf_act:.2f} mm" if tf_act else "未输入"
        md_content += f"""- **面板受压局部屈曲要求 $t_{{\\mathrm{{f,buck}}}}$**: <span class="param-blue">**{tf_buck_req:.2f} mm**</span> (实供: <span class="param-blue">**{tf_act_str}**</span>, <span class="param-blue">**{'✅ 满足' if tf_passed else '❌ 不足'}**</span>)
"""
        if bf_max_allow:
            md_content += f"""- **实供面板厚度对应允许最大自由伸出宽**: <span class="param-blue">**b_max = {bf_max_allow:.2f} mm**</span> (当前: <span class="param-blue">**{bf_out:.1f} mm**</span>)
"""

    md_content += f"""
---

### 二、 设计输入参数表

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范与设计说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范计算船长 | $L$ | {L:.2f} | $\\mathrm{{m}}$ | 截断长度 $L_2 = \\min(L, 300) = {L2:.2f}\\text{{ m}}$ |
| 材料屈服极限 | $R_{{\\mathrm{{eH}}}}$ | {ReH:.1f} | $\\mathrm{{N/mm^2}}$ | 构件钢材屈服应力 |
| 材料系数 | $k$ | {k:.4f} | $-$ | DNV Pt.3 Ch.3 Sec.1 材料系数 |
| 构件位置常数 | $a$ | {a:.2f} | $-$ | DNV Pt.3 Ch.6 Sec.5 常数 |
| 尺度换算系数 | $b$ | {b:.3f} | $-$ | DNV Pt.3 Ch.6 Sec.5 系数 |
| 腹板板格宽度 | $s_w$ | {sw:.1f} | $\\mathrm{{mm}}$ | PSM 腹板未加强板格宽度或间距 |
| 腹板屈曲系数 | $C_w$ | {Cw:.0f} | $-$ | {cw_type} |
| 骨材截面形式 | $-$ | {ptype} | $-$ | 面板屈曲校核形式 |
| 面板自由伸出宽 | $b_{{\\mathrm{{f-out}}}}$ | {bf_out:.1f} | $\\mathrm{{mm}}$ | 翼板自腹板边缘向外自由悬臂宽 |
| 实际腹板净厚度 | $t_{{\\mathrm{{w,act}}}}$ | {eff_tw_act:.2f} | $\\mathrm{{mm}}$ | 实船 PSM 腹板设计净板厚 |

---

### 三、 规范计算推导

#### 1. PSM 构件绝对最小净厚度 (DNV Pt.3 Ch.6 Sec.5 Table 1)
$$t_{{\\mathrm{{min}}}} = a + b \\cdot L_2 \\sqrt{{k}} = {a:.2f} + {b:.3f} \\times {L2:.2f} \\times \\sqrt{{{k:.4f}}} = {t_min_req:.2f}\\text{{ mm}}$$

#### 2. PSM 腹板屈曲最小厚度 (DNV Pt.3 Ch.8 Sec.2 [2.1])
$$t_{{\\mathrm{{w,buck}}}} = \\frac{{s_w}}{{C_w}} \\sqrt{{\\frac{{R_{{\\mathrm{{eH}}}}}}{{235}}}} = \\frac{{{sw:.1f}}}{{{Cw:.0f}}} \\sqrt{{\\frac{{{ReH:.1f}}}{{235}}}} = {tw_buck_req:.2f}\\text{{ mm}}$$

#### 3. 腹板设计控制厚度
$$t_{{\\mathrm{{w,gov}}}} = \\max(t_{{\\mathrm{{min}}}},\\; t_{{\\mathrm{{w,buck}}}}) = \\max({t_min_req:.2f},\\; {tw_buck_req:.2f}) = {governing_tw:.2f}\\text{{ mm}}$$
"""

    if check_buckling and tf_buck_req is not None:
        md_content += f"""
#### 4. 面板自由伸出边屈曲校核 (DNV Pt.3 Ch.8 Sec.2 [2.2])
面板自由伸出宽度 $b_{{\\mathrm{{f-out}}}} = {bf_out:.1f}\\text{{ mm}}$，屈曲系数 $C_f = {Cf:.0f}$：
$$t_{{\\mathrm{{f,buck}}}} = \\frac{{b_{{\\mathrm{{f-out}}}}}}{{C_f}} \\sqrt{{\\frac{{R_{{\\mathrm{{eH}}}}}}{{235}}}} = \\frac{{{bf_out:.1f}}}{{{Cf:.0f}}} \\sqrt{{\\frac{{{ReH:.1f}}}{{235}}}} = {tf_buck_req:.2f}\\text{{ mm}}$$
"""

    return {
        "status": status_badge,
        "is_passed": is_passed,
        "element": matched["Element"],
        "a": a,
        "b": b,
        "L": L,
        "L2": L2,
        "k": k,
        "ReH": ReH,
        "t_min_req": round(t_min_req, 2),
        "t_min_gr": round(t_min_gr, 1),
        "tw_buck_req": round(tw_buck_req, 2),
        "governing_tw": round(governing_tw, 2),
        "tw_act": round(eff_tw_act, 2),
        "tf_buck_req": round(tf_buck_req, 2) if tf_buck_req else None,
        "tf_act": tf_act,
        "bf_max_allow": round(bf_max_allow, 2) if bf_max_allow else None,
        "markdown_report": md_content
    }


# =============================================================================
# 4. Tab 3: 骨材及防倾肘板最小净厚度与屈曲计算 (Stiffeners)
# =============================================================================
def calculate_stiffener(
    location: str,
    L: float,
    k: Optional[float] = None,
    ReH: float = 355.0,
    tc: float = 1.5,
    tw_act: Optional[float] = None,
    check_buckling: bool = True,
    ptype: str = "Angle, L2 and L3 bars",
    hw: float = 250.0,
    bf_out: float = 90.0,
    tf_act: Optional[float] = None,
    cf_cond: bool = False,
    cw_cond: str = "Default (Cw=22)"
) -> Dict[str, Any]:
    if k is None or k <= 0:
        k = get_k_from_reh(ReH)

    matched = None
    for item in STIFFENER_MIN_DATA:
        if item["Location"] == location:
            matched = item
            break
    if not matched:
        for item in STIFFENER_MIN_DATA:
            if item["Element"] == location:
                matched = item
                break
    if not matched:
        matched = {"Element": "Stiffeners and attached end brackets", "Location": location, "a": 4.0, "b": 0.01}

    a = matched["a"]
    b = matched["b"]
    L1 = min(L, 250.0)

    # 规范最小净板厚: t = a + b * L1
    t_min_req = a + b * L1
    t_min_gr = round_up_to_half(t_min_req + tc)

    # 屈曲系数 Cw, Cf
    Cw = 75.0
    Cf = None
    if "Bulb" in ptype or "球扁钢" in ptype:
        Cw = 45.0
    elif any(k in ptype for k in ["Angle", "角钢", "T-bars", "Welded T", "T型钢"]):
        Cw = 75.0
        Cf = 22.0 if cf_cond else 12.0
    elif "Flat" in ptype or "扁钢" in ptype:
        if "26" in cw_cond:
            Cw = 26.0
        elif "30" in cw_cond:
            Cw = 30.0
        else:
            Cw = 22.0

    tw_buck_req = (hw / Cw) * math.sqrt(ReH / 235.0) if Cw > 0 and ReH > 0 else 0.0
    tf_buck_req = (bf_out / Cf) * math.sqrt(ReH / 235.0) if (Cf is not None and ReH > 0) else None
    bf_max_allow = (Cf * tf_act * math.sqrt(235.0 / ReH)) if (Cf is not None and tf_act is not None and tf_act > 0) else None

    # 控制净板厚
    governing_tw = max(t_min_req, tw_buck_req) if check_buckling else t_min_req

    eff_tw_act = tw_act if tw_act is not None else governing_tw
    tw_passed = (eff_tw_act >= governing_tw - 1e-4)

    tf_passed = True
    if check_buckling and tf_buck_req is not None and tf_act is not None and tf_act > 0:
        tf_passed = (tf_act >= tf_buck_req - 1e-4)

    is_passed = tw_passed and tf_passed
    status_badge = "PASS" if is_passed else "FAIL"
    status_text = "全部合格 (PASS)" if is_passed else "存在不满足指标 (FAIL)"

    # Markdown 计算书
    md_content = f"""# 骨材及防倾肘板最小厚度与屈曲校核规范计算书

**规范依据**: DNV-RU-SHIP Pt.3 Ch.6 Sec.4 (Stiffeners) & Pt.3 Ch.8 Sec.2 (Buckling)

---

### 一、 校核结论与合规判定

- **综合评定**: <span class="param-blue">**{status_text}**</span>
- **骨材区域位置**: <span class="param-blue">**{matched['Location']}**</span>
- **型材结构类型**: <span class="param-blue">**{ptype}**</span>
- **规范最小净厚度 $t_{{\\mathrm{{min}}}}$**: <span class="param-blue">**{t_min_req:.2f} mm**</span> (推荐毛厚度: <span class="param-blue">**{t_min_gr:.1f} mm**</span>)
- **腹板受压屈曲最小厚度 $t_{{\\mathrm{{w,buck}}}}$**: <span class="param-blue">**{tw_buck_req:.2f} mm**</span> (细长比系数 $C_w = {Cw:.0f}$)
- **腹板设计控制厚度 $t_{{\\mathrm{{w,gov}}}}$**: <span class="param-blue">**{governing_tw:.2f} mm**</span> (实供: <span class="param-blue">**{eff_tw_act:.2f} mm**</span>, <span class="param-blue">**{'✅ 满足' if tw_passed else '❌ 不足'}**</span>)
"""

    if check_buckling and tf_buck_req is not None:
        tf_act_str = f"{tf_act:.2f} mm" if tf_act else "未输入"
        md_content += f"""- **面板受压屈曲最小厚度 $t_{{\\mathrm{{f,buck}}}}$**: <span class="param-blue">**{tf_buck_req:.2f} mm**</span> (实供: <span class="param-blue">**{tf_act_str}**</span>, <span class="param-blue">**{'✅ 满足' if tf_passed else '❌ 不足'}**</span>)
"""
        if bf_max_allow:
            md_content += f"""- **实供面板厚度对应允许最大自由伸出宽**: <span class="param-blue">**b_max = {bf_max_allow:.2f} mm**</span> (当前: <span class="param-blue">**{bf_out:.1f} mm**</span>)
"""

    md_content += f"""
---

### 二、 设计输入参数表

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范与设计说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范计算船长 | $L$ | {L:.2f} | $\\mathrm{{m}}$ | 截断长度 $L_1 = \\min(L, 250) = {L1:.2f}\\text{{ m}}$ |
| 材料屈服极限 | $R_{{\\mathrm{{eH}}}}$ | {ReH:.1f} | $\\mathrm{{N/mm^2}}$ | 构件钢材屈服应力 |
| 构件厚度基准常数 | $a$ | {a:.2f} | $-$ | DNV Pt.3 Ch.6 Sec.4 常数 |
| 尺度换算系数 | $b$ | {b:.3f} | $-$ | DNV Pt.3 Ch.6 Sec.4 系数 |
| 腹板计算高度 | $h_w$ | {hw:.1f} | $\\mathrm{{mm}}$ | 骨材腹板高度 |
| 腹板细长比系数 | $C_w$ | {Cw:.0f} | $-$ | 依据骨材截面形式判定 |
| 面板自由伸出宽 | $b_{{\\mathrm{{f-out}}}}$ | {bf_out:.1f} | $\\mathrm{{mm}}$ | 面板自由边悬臂宽度 |
| 实际腹板净厚度 | $t_{{\\mathrm{{w,act}}}}$ | {eff_tw_act:.2f} | $\\mathrm{{mm}}$ | 实船施工采用设计腹板净厚度 |

---

### 三、 规范计算过程与推导

#### 1. 骨材最小净厚度要求 (DNV Pt.3 Ch.6 Sec.4 Table 1)
$$t_{{\\mathrm{{min}}}} = a + b \\cdot L_1 = {a:.2f} + {b:.3f} \\times {L1:.2f} = {t_min_req:.2f}\\text{{ mm}}$$

#### 2. 骨材腹板受压屈曲校核 (DNV Pt.3 Ch.8 Sec.2 [2.1])
$$t_{{\\mathrm{{w,buck}}}} = \\frac{{h_w}}{{C_w}} \\sqrt{{\\frac{{R_{{\\mathrm{{eH}}}}}}{{235}}}} = \\frac{{{hw:.1f}}}{{{Cw:.0f}}} \\sqrt{{\\frac{{{ReH:.1f}}}{{235}}}} = {tw_buck_req:.2f}\\text{{ mm}}$$

#### 3. 腹板控制厚度判定
$$t_{{\\mathrm{{w,gov}}}} = \\max(t_{{\\mathrm{{min}}}},\\; t_{{\\mathrm{{w,buck}}}}) = \\max({t_min_req:.2f},\\; {tw_buck_req:.2f}) = {governing_tw:.2f}\\text{{ mm}}$$
"""

    return {
        "status": status_badge,
        "is_passed": is_passed,
        "location": matched["Location"],
        "element": matched["Element"],
        "ptype": ptype,
        "a": a,
        "b": b,
        "L": L,
        "L1": L1,
        "k": k,
        "ReH": ReH,
        "t_min_req": round(t_min_req, 2),
        "t_min_gr": round(t_min_gr, 1),
        "tw_buck_req": round(tw_buck_req, 2),
        "governing_tw": round(governing_tw, 2),
        "tw_act": round(eff_tw_act, 2),
        "tf_buck_req": round(tf_buck_req, 2) if tf_buck_req else None,
        "tf_act": tf_act,
        "bf_max_allow": round(bf_max_allow, 2) if bf_max_allow else None,
        "markdown_report": md_content
    }


# =============================================================================
# 5. Tab 4: PSM 腹板加强筋刚度与最优选型 (PSM Web Stiffeners)
# =============================================================================
def calculate_psm_web_stiffener(
    arrangement: str,
    ReH: float,
    L: float = 200.0,
    k: Optional[float] = None,
    l_span: float = 2.4,
    s_spacing: float = 800.0,
    c_ratio: float = 0.72,
    psm_type_sel: str = "-- 自定义PSM板厚 --",
    tw_psm: float = 12.0,
    iter_ptype: str = "球扁钢 (HP Bulb)",
    iter_cf_cond: bool = False,
    iter_cw_cond: str = "Default (Cw=22)",
    manual_check: bool = False,
    manual_hw: float = 160.0,
    manual_tw: float = 8.0,
    manual_bf: float = 0.0,
    manual_tf: float = 0.0
) -> Dict[str, Any]:
    if k is None or k <= 0:
        k = get_k_from_reh(ReH)

    # 联动 PSM 腹板厚度
    if psm_type_sel != "-- 自定义PSM板厚 --":
        L2 = min(L, 300.0)
        for item in PSM_DATA:
            if item["Element"] == psm_type_sel:
                tw_psm = round(item["a"] + item["b"] * L2 * math.sqrt(k), 2)
                break

    Cw = 75.0
    Cf = None
    lib_key = "FB"
    if "HP Bulb" in iter_ptype or "球扁钢" in iter_ptype:
        Cw = 45.0
        lib_key = "HP"
    elif "Welded T" in iter_ptype or "T型钢" in iter_ptype:
        Cw = 75.0
        Cf = 22.0 if iter_cf_cond else 12.0
        lib_key = "Welded T"
    else:
        lib_key = "FB"
        if "26" in iter_cw_cond:
            Cw = 26.0
        elif "30" in iter_cw_cond:
            Cw = 30.0
        else:
            Cw = 22.0

    is_arr_a = arrangement.startswith("A")

    # 手动校核模式
    if manual_check:
        hw_calc = manual_hw
        tw_calc = manual_tw
        cur_bf = 0.0 if lib_key in ["FB", "HP"] else manual_bf
        cur_tf = 0.0 if lib_key in ["FB", "HP"] else manual_tf

        tw_req = (hw_calc / Cw) * math.sqrt(ReH / 235.0)
        tw_ok = (tw_calc >= tw_req - 1e-4)

        tf_ok = True
        tf_req = 0.0
        if Cf is not None and cur_bf > 0:
            bf_out = (cur_bf - tw_calc) / 2.0
            tf_req = (bf_out / Cf) * math.sqrt(ReH / 235.0)
            tf_ok = (cur_tf >= tf_req - 1e-4)

        A_stiff, Area_full, z, Iy_full, Wy, _, _, _, _ = calc_profile_properties(
            iter_ptype, hw_calc, tw_calc, cur_bf, cur_tf, s_spacing, tw_psm
        )
        Ist_act = Iy_full / 1e4
        Aeff_act = Area_full / 100.0

        if is_arr_a:
            Ist_req = c_ratio * (l_span**2) * Aeff_act * (ReH / 235.0)
        else:
            Ist_req = 1.14 * l_span * (s_spacing**2) * tw_psm * (
                (2.5 * 1000.0 * l_span / s_spacing) - (2.0 * s_spacing / (1000.0 * l_span))
            ) * (ReH / 235.0) * 1e-5

        ist_ok = (Ist_act >= Ist_req - 1e-4)
        all_ok = tw_ok and tf_ok and ist_ok
        status_badge = "PASS" if all_ok else "FAIL"
        status_text = "手动截面校核合格 (PASS)" if all_ok else "手动截面校核不满足要求 (FAIL)"

        md_content = f"""# PSM 腹板加强筋手动指定截面刚度与屈曲校核报告

**规范依据**: DNV-RU-SHIP Pt.3 Ch.8 Sec.2 [4.1] & [4.2]

---

### 一、 校核判定结论

- **综合评定**: <span class="param-blue">**{status_text}**</span>
- **布置方式**: <span class="param-blue">**{arrangement}**</span>
- **校核截面形式**: <span class="param-blue">**{iter_ptype}**</span> (尺寸: <span class="param-blue">**{hw_calc:.1f} × {tw_calc:.1f}{f' + {cur_bf:.1f}×{cur_tf:.1f}' if cur_bf > 0 else ''} mm**</span>)
- **腹板屈曲校核**: 实供 $t_w = {tw_calc:.1f}\\text{{ mm}}$ vs 要求 $t_{{\\mathrm{{w,buck}}}} = {tw_req:.2f}\\text{{ mm}}$ ... <span class="param-blue">**{'✅ 满足' if tw_ok else '❌ 不足'}**</span>
"""
        if Cf is not None and cur_bf > 0:
            md_content += f"""- **面板屈曲校核**: 实供 $t_f = {cur_tf:.1f}\\text{{ mm}}$ vs 要求 $t_{{\\mathrm{{f,buck}}}} = {tf_req:.2f}\\text{{ mm}}$ ... <span class="param-blue">**{'✅ 满足' if tf_ok else '❌ 不足'}**</span>
"""
        md_content += f"""- **惯性矩刚度校核**: 实际截面惯性矩 <span class="param-blue">**{Ist_act:.2f} cm⁴**</span> vs 规范要求 <span class="param-blue">**{Ist_req:.2f} cm⁴**</span> ... <span class="param-blue">**{'✅ 满足' if ist_ok else '❌ 不足'}**</span>

---

### 二、 设计输入与力学特性表

| 参数名称 | 物理符号 | 数值 | 单位 | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| 加强筋跨长 | $l$ | {l_span:.2f} | $\\mathrm{{m}}$ | 腹板加强筋支承跨距 |
| 加强筋间距 | $s$ | {s_spacing:.1f} | $\\mathrm{{mm}}$ | PSM 腹板加强筋分布间距 |
| 细长比常数 | $C$ | {c_ratio:.2f} | $-$ | 平行布置方式系数 |
| PSM 腹板净厚 | $t_{{w,\\mathrm{{psm}}}}$ | {tw_psm:.2f} | $\\mathrm{{mm}}$ | 主要支撑构件腹板净板厚 |
| 骨材截面积 | $A_{{stiff}}$ | {A_stiff / 100:.2f} | $\\mathrm{{cm^2}}$ | 骨材本体净截面积 |
| 含带板总面积 | $A_{{\\mathrm{{eff}}}}$ | {Aeff_act:.2f} | $\\mathrm{{cm^2}}$ | 组合截面有效总面积 |
| 截面中性轴 | $z$ | {z:.2f} | $\\mathrm{{mm}}$ | 自带板底面至中性轴高 |
| 实际组合惯性矩 | $I_{{st}}$ | {Ist_act:.2f} | $\\mathrm{{cm^4}}$ | 附连有效带板后组合惯性矩 |
| 弹性剖面模数 | $W_y$ | {Wy:.2f} | $\\mathrm{{cm^3}}$ | 组合截面最小剖面模数 |

---

### 三、 规范公式推导

#### 1. 规范要求最小惯性矩计算 (DNV Pt.3 Ch.8 Sec.2)
"""
        if is_arr_a:
            md_content += f"""平行于跨距布置方式 A：
$$I_{{st,\\mathrm{{req}}}} = C \\cdot l^2 A_{{\\mathrm{{eff}}}} \\frac{{R_{{\\mathrm{{eH}}}}}}{{235}} = {c_ratio:.2f} \\times {l_span:.2f}^2 \\times {Aeff_act:.2f} \\times \\frac{{{ReH:.1f}}}{{235}} = {Ist_req:.2f}\\text{{ cm^4}}$$
"""
        else:
            md_content += f"""垂直于跨距布置方式 B：
$$I_{{st,\\mathrm{{req}}}} = 1.14 \\cdot l \\cdot s^2 t_w \\left( \\frac{{2.5 \\times 1000 l}}{{s}} - \\frac{{2 s}}{{1000 l}} \\right) \\frac{{R_{{\\mathrm{{eH}}}}}}{{235}} \\times 10^{{-5}} = {Ist_req:.2f}\\text{{ cm^4}}$$
"""

        return {
            "status": status_badge,
            "is_passed": all_ok,
            "manual_mode": True,
            "profile_desc": f"{iter_ptype} {hw_calc}x{tw_calc}" + (f"+{cur_bf}x{cur_tf}" if cur_bf > 0 else ""),
            "Ist_act": round(Ist_act, 2),
            "Ist_req": round(Ist_req, 2),
            "Aeff_act": round(Aeff_act, 2),
            "z": round(z, 2),
            "Wy": round(Wy, 2),
            "tw_psm": tw_psm,
            "markdown_report": md_content
        }

    # 自动搜索最优型材
    raw_profiles = STIFFENER_DATA.get(lib_key, [])
    sorted_profiles = sorted(
        raw_profiles,
        key=lambda x: calc_profile_properties(
            iter_ptype, x.get("hw", x.get("h", 0)), x.get("tw", 0), x.get("bf", 0), x.get("tf", 0), 0, 0
        )[0]
    )

    best_prof = None
    best_Ist = 0.0
    best_Ist_req = 0.0
    best_Aeff = 0.0
    best_dim_str = ""

    for prof in sorted_profiles:
        h = prof.get("hw") or prof.get("h", 0)
        t = prof.get("tw", 0)
        cur_bf = prof.get("bf", 0)
        cur_tf = prof.get("tf", 0)
        hw_calc = prof.get("hw", h - cur_tf) if "Welded T" in lib_key else h

        # 腹板屈曲初筛
        if t < (hw_calc / Cw) * math.sqrt(ReH / 235.0):
            continue
        # 面板屈曲初筛
        if Cf is not None and cur_bf > 0 and cur_tf < (((cur_bf - t) / 2.0) / Cf) * math.sqrt(ReH / 235.0):
            continue

        _, Area_full, _, Iy_full, _, _, _, _, _ = calc_profile_properties(
            iter_ptype, hw_calc, t, cur_bf, cur_tf, s_spacing, tw_psm
        )
        if Area_full <= 0:
            continue

        Ist_search = Iy_full / 1e4
        Aeff_search = Area_full / 100.0

        if is_arr_a:
            Ist_req_search = c_ratio * (l_span**2) * Aeff_search * (ReH / 235.0)
        else:
            Ist_req_search = 1.14 * l_span * (s_spacing**2) * tw_psm * (
                (2.5 * 1000.0 * l_span / s_spacing) - (2.0 * s_spacing / (1000.0 * l_span))
            ) * (ReH / 235.0) * 1e-5

        if Ist_search >= Ist_req_search:
            best_prof = prof
            best_Ist = Ist_search
            best_Ist_req = Ist_req_search
            best_Aeff = Aeff_search
            hw_p = prof.get("hw", prof.get("h", 0))
            tw_p = prof.get("tw", 0)
            bf_p = prof.get("bf", 0)
            tf_p = prof.get("tf", 0)
            best_dim_str = f"{hw_p}x{tw_p}" + (f" x {bf_p}x{tf_p}" if bf_p > 0 else "")
            break

    is_found = (best_prof is not None)
    status_badge = "PASS" if is_found else "FAIL"
    status_text = f"推荐成功: {best_dim_str}" if is_found else "未检索到满足条件的标准型材"

    md_content = f"""# PSM 腹板加强筋最优截面智能推荐与刚度校核报告

**规范依据**: DNV-RU-SHIP Pt.3 Ch.8 Sec.2 [4.1] & [4.2]

---

### 一、 选型结论与最优推荐

- **综合评定**: <span class="param-blue">**{status_text}**</span>
- **布置方式**: <span class="param-blue">**{arrangement}**</span>
- **目标截面族**: <span class="param-blue">**{iter_ptype}**</span>
- **推荐标准规格**: <span class="param-blue">**{best_dim_str if is_found else '无合适规格'}**</span> (自重最轻且屈曲与刚度均合格)
- **实际组合惯性矩**: <span class="param-blue">**{best_Ist:.2f} cm⁴**</span>
- **规范要求最小惯性矩**: <span class="param-blue">**{best_Ist_req:.2f} cm⁴**</span>
- **刚度安全裕度**: <span class="param-blue">**{'+' if best_Ist >= best_Ist_req else ''}{best_Ist - best_Ist_req:.2f} cm⁴ ({((best_Ist - best_Ist_req) / best_Ist_req * 100.0) if best_Ist_req > 0 else 0:+.1f}%)**</span>

---

### 二、 设计输入参数表

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范与设计说明 |
| :--- | :---: | :---: | :---: | :--- |
| 加强筋跨长 | $l$ | {l_span:.2f} | $\\mathrm{{m}}$ | PSM 腹板未支撑跨距 |
| 加强筋间距 | $s$ | {s_spacing:.1f} | $\\mathrm{{mm}}$ | PSM 腹板加强筋间距 |
| 细长比常数 | $C$ | {c_ratio:.2f} | $-$ | 平行布置方式刚度系数 |
| PSM 腹板净厚 | $t_{{w,\\mathrm{{psm}}}}$ | {tw_psm:.2f} | $\\mathrm{{mm}}$ | PSM 腹板设计厚度 |
| 材料屈服极限 | $R_{{\\mathrm{{eH}}}}$ | {ReH:.1f} | $\\mathrm{{N/mm^2}}$ | 构件钢材屈服应力 |
| 组合有效截面积 | $A_{{\\mathrm{{eff}}}}$ | {best_Aeff:.2f} | $\\mathrm{{cm^2}}$ | 含 PSM 腹板有效带板之组合总面积 |

---

### 三、 规范计算过程推导

#### 1. 规范最小刚度惯性矩公式
"""
    if is_arr_a:
        md_content += f"""平行于跨距布置方式 A：
$$I_{{st,\\mathrm{{req}}}} = C \\cdot l^2 A_{{\\mathrm{{eff}}}} \\frac{{R_{{\\mathrm{{eH}}}}}}{{235}} = {c_ratio:.2f} \\times {l_span:.2f}^2 \\times {best_Aeff:.2f} \\times \\frac{{{ReH:.1f}}}{{235}} = {best_Ist_req:.2f}\\text{{ cm^4}}$$
"""
    else:
        md_content += f"""垂直于跨距布置方式 B：
$$I_{{st,\\mathrm{{req}}}} = 1.14 \\cdot l \\cdot s^2 t_w \\left( \\frac{{2.5 \\times 1000 l}}{{s}} - \\frac{{2 s}}{{1000 l}} \\right) \\frac{{R_{{\\mathrm{{eH}}}}}}{{235}} \\times 10^{{-5}} = {best_Ist_req:.2f}\\text{{ cm^4}}$$
"""

    return {
        "status": status_badge,
        "is_passed": is_found,
        "manual_mode": False,
        "recommended_profile": f"{iter_ptype} {best_dim_str}" if is_found else None,
        "Ist_act": round(best_Ist, 2),
        "Ist_req": round(best_Ist_req, 2),
        "Aeff_act": round(best_Aeff, 2),
        "tw_psm": tw_psm,
        "markdown_report": md_content
    }


# =============================================================================
# 6. Tab 5: 组合剖面力学特性与模数计算 (Section Properties)
# =============================================================================
def calculate_section_properties(
    ptype: str,
    b: float = 800.0,
    t_deck: float = 12.0,
    hp_bhw: float = 200.0,
    hp_btw: float = 10.0,
    hw: float = 250.0,
    tw: float = 10.0,
    bf: float = 90.0,
    tf: float = 14.0
) -> Dict[str, Any]:
    if "HP Bulb" in ptype or "球扁钢" in ptype:
        hw_in, tw_in, bf_in, tf_in = hp_bhw, hp_btw, 0.0, 0.0
    else:
        hw_in, tw_in = hw, tw
        has_fl = any(k in ptype for k in ["Welded T", "Angle", "角钢"])
        bf_in, tf_in = (bf if has_fl else 0.0), (tf if has_fl else 0.0)

    A_stiff, Area, z, Iy, Wy, hw_eff, tw_eff, bf_eff, tf_eff = calc_profile_properties(
        ptype, hw_in, tw_in, bf_in, tf_in, b, t_deck
    )

    A_stiff_cm2 = A_stiff / 100.0
    Area_cm2 = Area / 100.0
    Iy_cm4 = Iy / 1e4
    Wy_cm3 = Wy

    status_badge = "PASS"
    status_text = "计算完成 (CALCULATED)"

    md_content = f"""# 组合剖面几何与力学特性计算书 (Section Properties & Z-Modulus)

**计算依据**: DNV-RU-SHIP Pt.3 Ch.3 Sec.6 (Profile & Plate Combination Section Analysis)

---

### 一、 剖面力学特性分析结论

- **计算状态**: <span class="param-blue">**{status_text}**</span>
- **骨材截面形式**: <span class="param-blue">**{ptype}**</span>
- **骨材净截面积 $A_{{\\mathrm{{stiff}}}}$**: <span class="param-blue">**{A_stiff_cm2:.2f} cm²**</span>
- **含附连带板总截面积 $A_{{\\mathrm{{total}}}}$**: <span class="param-blue">**{Area_cm2:.2f} cm²**</span>
- **截面形心中性轴高度 $z$**: <span class="param-blue">**{z:.2f} mm**</span> (距附连带板外底面)
- **组合惯性矩 $I_y$**: <span class="param-blue">**{Iy_cm4:.2f} cm⁴**</span>
- **弹性剖面模数 $W_y$**: <span class="param-blue">**{Wy_cm3:.2f} cm³**</span>

---

### 二、 设计输入参数表

| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 几何与设计说明 |
| :--- | :---: | :---: | :---: | :--- |
| 附连带板宽度 | $b$ | {b:.1f} | $\\mathrm{{mm}}$ | 有效附连带板宽度 |
| 附连带板净厚 | $t_p$ | {t_deck:.1f} | $\\mathrm{{mm}}$ | 带板设计净厚度 |
| 骨材计算高度 | $h_w$ | {hw_eff:.1f} | $\\mathrm{{mm}}$ | 腹板高度 {f'(球扁钢 bhw={hp_bhw:.0f}mm 等效)' if 'HP' in ptype or '球扁钢' in ptype else ''} |
| 骨材腹板净厚 | $t_w$ | {tw_eff:.1f} | $\\mathrm{{mm}}$ | 腹板厚度 |
| 面板宽度 | $b_f$ | {bf_eff:.1f} | $\\mathrm{{mm}}$ | 翼板总宽度 |
| 面板净厚 | $t_f$ | {tf_eff:.1f} | $\\mathrm{{mm}}$ | 翼板厚度 |

---

### 三、 力学积分推导过程

#### 1. 球扁钢等效映射算法 (依据 DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.2])
"""
    if "HP Bulb" in ptype or "球扁钢" in ptype:
        md_content += f"""对于球扁钢规格 $b_{{\\mathrm{{hw}}}} = {hp_bhw:.1f}\\text{{ mm}}, b_{{\\mathrm{{tw}}}} = {hp_btw:.1f}\\text{{ mm}}$，DNV 规范等效角钢映射模型为：
- 等效腹板高度: $h_w = b_{{\\mathrm{{hw}}}} - \\frac{{b_{{\\mathrm{{hw}}}}}}{{9.2}} + 2 = {hw_eff:.2f}\\text{{ mm}}$
- 形状修正因子: $\\alpha = 1.0$
- 等效翼板宽度: $b_f = \\alpha \\cdot \\left( b_{{\\mathrm{{tw}}}} + \\frac{{b_{{\\mathrm{{hw}}}}}}{{6.7}} - 2 \\right) = {bf_eff:.2f}\\text{{ mm}}$
- 等效翼板厚度: $t_f = \\frac{{b_{{\\mathrm{{hw}}}}}}{{9.2}} - 2 = {tf_eff:.2f}\\text{{ mm}}$
"""
    else:
        md_content += f"""采用用户指定的标准焊接/轧制型材实际尺寸直接积分求解。\n"""

    md_content += f"""
#### 2. 中性轴形心高度 $z$ 计算
以附连带板外表面为基准零轴：
$$z = \\frac{{\\sum A_i z_i}}{{\\sum A_i}} = \\frac{{\\frac{{b t_p^2}}{{2}} + t_w h_w (\\frac{{h_w}}{{2}} + t_p) + b_f t_f (\\frac{{t_f}}{{2}} + h_w + t_p)}}{{A_{{\\mathrm{{total}}}}}} = {z:.2f}\\text{{ mm}}$$

#### 3. 截面惯性矩 $I_y$ 与剖面模数 $W_y$
应用平行轴定理求解：
$$I_y = \\sum (I_{{0,i}} + A_i d_i^2) = {Iy_cm4:.2f}\\text{{ cm^4}}$$
$$y_{{\\mathrm{{max}}}} = \\max(z,\\; h_w + t_p + t_f - z) \\implies W_y = \\frac{{I_y}}{{y_{{\\mathrm{{max}}}}}} = {Wy_cm3:.2f}\\text{{ cm^3}}$$
"""

    return {
        "status": status_badge,
        "is_passed": True,
        "ptype": ptype,
        "b": b,
        "t_deck": t_deck,
        "hw_eff": round(hw_eff, 2),
        "tw_eff": round(tw_eff, 2),
        "bf_eff": round(bf_eff, 2),
        "tf_eff": round(tf_eff, 2),
        "A_stiff_cm2": round(A_stiff_cm2, 2),
        "Area_cm2": round(Area_cm2, 2),
        "z": round(z, 2),
        "Iy_cm4": round(Iy_cm4, 2),
        "Wy_cm3": round(Wy_cm3, 2),
        "markdown_report": md_content
    }


# =============================================================================
# 7. Word (.docx) 规范计算书导出生成器
# =============================================================================
def generate_min_thickness_docx(
    submodule: str,
    title: str,
    input_data: Dict[str, Any],
    result_data: Dict[str, Any]
) -> io.BytesIO:
    """生成 DNV 规范构件最小厚度与屈曲校核计算书 Word 报告 (中文宋体，英文 Arial)"""
    import docx
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from datetime import datetime

    def apply_run_font(run, size_pt: float = 11.0, bold: bool = False, color_rgb: Optional[RGBColor] = None):
        """设置 Word 字体规范: 中文宋体，英文 Arial"""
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

    def _set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = OxmlElement('w:tcMar')
        for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
            node = OxmlElement(f'w:{m}')
            node.set(qn('w:w'), str(val))
            tcMar.append(node)
        tcPr.append(tcMar)

    param_meta = {
        'element': ('构件大类', 'Element', '-', 'DNV 规范指定结构构件分类'),
        'location': ('结构具体位置', 'Location', '-', '构件全船纵向与垂向区域'),
        'a': ('基准常数项', 'a', 'mm', '板格/构件基础常数'),
        'b': ('尺度系数', 'b', '-', '受船长 L 影响的增量系数'),
        'L': ('设计计算船长', 'L', 'm', '主尺度船长 L (100m ≤ L ≤ 300m)'),
        'L1': ('骨材截断船长', 'L_1', 'm', 'min(L, 200m)'),
        'L2': ('板格截断船长', 'L_2', 'm', 'min(L, 300m)'),
        'k': ('材料强度系数', 'k', '-', '由钢材屈服极限 ReH 查表确定'),
        'ReH': ('材料屈服极限', 'R_{eH}', 'N/mm²', '钢材标称屈服强度'),
        'tc': ('腐蚀裕量', 't_c', 'mm', '规范单面/双面腐蚀增量'),
        't_act': ('实供毛板厚', 't_{act}', 'mm', '实船采用毛板厚度'),
        't_net_req': ('要求最小净厚度', 't_{net,min}', 'mm', 'DNV 规范最低净厚度设计下限'),
        't_gr_req': ('要求最低毛厚度', 't_{gr,min}', 'mm', '净厚加腐蚀裕量向上修约至 0.5mm'),
        't_net_act': ('实供有效净厚度', 't_{net,act}', 'mm', '实供毛板厚扣减腐蚀裕量所得'),
        'margin': ('设计富余裕量', 'Δt', 'mm', '实供净厚度 - 要求最小净厚度'),
        'margin_pct': ('安全裕量比例', 'η', '%', '实供超出要求的富余百分比'),
        'element_desc': ('PSM 构件大类', 'Element', '-', '主要支撑构件类型'),
        'tw_act': ('实供腹板净厚', 't_{w,act}', 'mm', '实船 PSM/骨材腹板净厚'),
        'tf_act': ('实供面板净厚', 't_{f,act}', 'mm', '实船面板净厚'),
        'sw': ('腹板支撑跨距', 's_w', 'mm', 'PSM 腹板无支撑跨距'),
        'cw_type': ('细长比系数', 'C_w', '-', '受压腹板细长比系数'),
        'ptype': ('截面型材形式', 'Type', '-', '角钢/球扁钢/T型材/平钢'),
        'bf_out': ('面板外伸宽度', 'b_{f-out}', 'mm', '面板自由伸出长度'),
        't_min_req': ('规范绝对最小净厚', 't_{min,req}', 'mm', 'DNV 构件最小净厚度下限'),
        'tw_buck_req': ('屈曲要求最小腹板净厚', 't_{w,buck}', 'mm', '受压腹板防失稳屈曲下限'),
        'governing_tw': ('控制腹板净厚度', 't_{w,gov}', 'mm', 'max(t_min, t_buck) 设计控制厚度'),
        't_min_gr': ('控制最低毛厚度', 't_{gr,req}', 'mm', '控制净厚加腐蚀裕量修约毛厚'),
        'tf_buck_req': ('面板屈曲要求净厚', 't_{f,buck}', 'mm', '面板局部屈曲防失稳要求'),
        'bf_max_allow': ('最大允许面板外伸宽', 'b_{f-out,max}', 'mm', '面板外伸抗失稳上限值'),
        'margin_tw': ('腹板设计裕量', 'Δt_w', 'mm', '实供腹板净厚 - 控制腹板净厚'),
        'margin_tf': ('面板设计裕量', 'Δt_f', 'mm', '实供面板净厚 - 屈曲要求净厚'),
        'hw': ('型材腹板高度', 'h_w', 'mm', '腹板高度'),
        'tw': ('型材腹板厚度', 't_w', 'mm', '腹板厚度'),
        'bf': ('型材翼板宽度', 'b_f', 'mm', '翼板宽度'),
        'tf': ('型材翼板厚度', 't_f', 'mm', '翼板厚度'),
        'tbkt_req': ('防倾肘板要求净厚', 't_{bkt,req}', 'mm', '防倾肘板最小厚度准则'),
        'tbkt_act': ('实供防倾肘板净厚', 't_{bkt,act}', 'mm', '实船防倾肘板净厚'),
        'margin_bkt': ('防倾肘板裕量', 'Δt_{bkt}', 'mm', '实供肘板厚度 - 规范要求厚度'),
        'recommended_profile': ('推荐最优型材', 'Profile', '-', '智能优选最轻截面'),
        'Ist_act': ('实供组合截面惯性矩', 'I_{st,act}', 'cm⁴', '型材带板组合截面惯性矩'),
        'Ist_req': ('规范要求最小惯性矩', 'I_{st,req}', 'cm⁴', 'DNV 刚度下限要求'),
        'Aeff_act': ('有效组合截面面积', 'A_{eff}', 'cm²', '带板有效截面总面积'),
        'tw_psm': ('PSM 腹板净厚度', 't_{w,PSM}', 'mm', '附连 PSM 主结构腹板净厚'),
        't_deck': ('附连带板厚度', 't_p', 'mm', '甲板/外板净厚度'),
        'hw_eff': ('计算腹板高度', 'h_w', 'mm', '型材有效腹板高度'),
        'tw_eff': ('计算腹板厚度', 't_w', 'mm', '型材有效腹板厚度'),
        'bf_eff': ('计算翼板宽度', 'b_f', 'mm', '型材有效翼板宽度'),
        'tf_eff': ('计算翼板厚度', 't_f', 'mm', '型材有效翼板厚度'),
        'A_stiff_cm2': ('型材本身净面积', 'A_{stf}', 'cm²', '不含带板型材截面积'),
        'Area_cm2': ('组合截面总面积', 'A_{total}', 'cm²', '型材加附连带板总面积'),
        'z': ('截面中和轴高度', 'z_{NA}', 'mm', '距带板底表面的中和轴距离'),
        'Iy_cm4': ('组合截面惯性矩', 'I_y', 'cm⁴', '绕水平中和轴截面二次矩'),
        'Wy_cm3': ('截面抵抗模数', 'W_y', 'cm³', '型材面板处的剖面模数')
    }

    doc = docx.Document()

    # 统一 Normal 样式: 中文宋体，英文 Arial
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Arial'
    normal_style.font.size = Pt(11.0)
    rPr = normal_style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:ascii'), 'Arial')
    rFonts.set(qn('w:hAnsi'), 'Arial')
    rFonts.set(qn('w:cs'), 'Arial')
    rFonts.set(qn('w:eastAsia'), '宋体')

    # 页边距
    for s in doc.sections:
        s.top_margin = Inches(0.8)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(0.8)
        s.right_margin = Inches(0.8)

    # 1. 标题与副标题
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_t = p_title.add_run(f"DNV 规范构件最小厚度与屈曲校核计算书\n({title})")
    apply_run_font(r_t, size_pt=16.0, bold=True, color_rgb=RGBColor(30, 64, 175))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("规范依据: DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.8 Sec.2  |  企业门户结构计算应用")
    apply_run_font(r_sub, size_pt=10.5, color_rgb=RGBColor(100, 116, 139))

    # 2. 状态判定横幅
    status = result_data.get("status", "PASS")
    is_pass = (status == "PASS" or result_data.get("is_passed") is True)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    p_status = doc.add_paragraph()
    r_meta = p_status.add_run(f"校核时间: {now_str}   |   计算书类型: 规范工程校核书   |   评定状态: ")
    apply_run_font(r_meta, size_pt=11.0, color_rgb=RGBColor(71, 85, 105))

    if is_pass:
        r_verdict = p_status.add_run("✔ 满足规范要求 (PASS)")
        apply_run_font(r_verdict, size_pt=11.0, bold=True, color_rgb=RGBColor(22, 163, 74))
    else:
        r_verdict = p_status.add_run("✖ 存在不合规项 (FAIL)")
        apply_run_font(r_verdict, size_pt=11.0, bold=True, color_rgb=RGBColor(220, 38, 38))

    doc.add_paragraph()

    # =========================================================================
    # 一、设计输入参数表 (5 列标准表格)
    # =========================================================================
    p_h1 = doc.add_paragraph()
    r_h1 = p_h1.add_run("一、 设计输入参数表")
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
        apply_run_font(r, size_pt=11.0, bold=True)

    for k, v in input_data.items():
        if str(k).startswith("_"):
            continue
        row = t_in.add_row()
        for idx, w in enumerate(col_widths_in):
            row.cells[idx].width = w
            _set_cell_margins(row.cells[idx])

        name, sym, unit, desc = param_meta.get(str(k), (str(k), str(k), "-", "-"))
        if str(k) == 'b' and submodule == 'section':
            name, sym, unit, desc = ('附连带板宽度', 'b_p', 'mm', '参与受力的骨材间距带板宽度')

        r0 = row.cells[0].paragraphs[0].add_run(name)
        apply_run_font(r0, size_pt=10.5, bold=True)

        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p1.add_run(sym)
        apply_run_font(r1, size_pt=10.5)

        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        val_str = f"{v:.2f}" if isinstance(v, float) else str(v)
        r2 = p2.add_run(val_str)
        apply_run_font(r2, size_pt=10.5, bold=True)

        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(unit)
        apply_run_font(r3, size_pt=10.5)

        p4 = row.cells[4].paragraphs[0]
        r4 = p4.add_run(desc)
        apply_run_font(r4, size_pt=10.0, color_rgb=RGBColor(71, 85, 105))

    doc.add_paragraph()

    # =========================================================================
    # 二、规范计算与指标校核表 (5 列标准表格)
    # =========================================================================
    p_h2 = doc.add_paragraph()
    r_h2 = p_h2.add_run("二、 规范校核与计算结果表")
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
        apply_run_font(r, size_pt=11.0, bold=True)

    for k, v in result_data.items():
        if k in ["markdown_report", "is_passed", "status", "manual_mode"] or str(k).startswith("_"):
            continue
        row = t_out.add_row()
        for idx, w in enumerate(col_widths_out):
            row.cells[idx].width = w
            _set_cell_margins(row.cells[idx])

        name, sym, unit, desc = param_meta.get(str(k), (str(k), str(k), "-", "-"))
        if str(k) == 'b' and submodule == 'section':
            name, sym, unit, desc = ('附连带板宽度', 'b_p', 'mm', '参与受力的骨材间距带板宽度')

        r0 = row.cells[0].paragraphs[0].add_run(name)
        apply_run_font(r0, size_pt=10.5, bold=True)

        p1 = row.cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p1.add_run(sym)
        apply_run_font(r1, size_pt=10.5)

        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if isinstance(v, bool):
            val_str = "合格 (PASS)" if v else "不合格 (FAIL)"
            r2 = p2.add_run(val_str)
            apply_run_font(r2, size_pt=10.5, bold=True, color_rgb=RGBColor(22, 163, 74) if v else RGBColor(220, 38, 38))
        elif isinstance(v, float):
            val_str = f"{v:.2f}"
            r2 = p2.add_run(val_str)
            apply_run_font(r2, size_pt=10.5, bold=True, color_rgb=RGBColor(30, 64, 175))
        else:
            val_str = str(v)
            r2 = p2.add_run(val_str)
            apply_run_font(r2, size_pt=10.5, bold=True)

        p3 = row.cells[3].paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(unit)
        apply_run_font(r3, size_pt=10.5)

        note_str = desc
        if isinstance(v, (int, float)) and ("margin" in k or "pct" in k):
            note_str = "✔ 满足规范要求且留有安全储备" if v >= 0 else "✖ 安全储备不足"
        elif v is True:
            note_str = "✔ 完全满足 DNV 规范规定要求"
        elif v is False:
            note_str = "✖ 尺寸不足或屈曲超限，需加固"

        p4 = row.cells[4].paragraphs[0]
        r4 = p4.add_run(note_str)
        apply_run_font(r4, size_pt=10.0, color_rgb=RGBColor(71, 85, 105))

    doc.add_paragraph()

    # =========================================================================
    # 三、详细规范计算书与推导说明
    # =========================================================================
    if result_data.get("markdown_report"):
        p_h3 = doc.add_paragraph()
        r_h3 = p_h3.add_run("三、 详细规范计算书与公式推导过程")
        apply_run_font(r_h3, size_pt=12.5, bold=True, color_rgb=RGBColor(30, 41, 59))

        md_text = result_data["markdown_report"]
        for line in md_text.splitlines():
            clean_l = line.strip()
            if not clean_l or clean_l.startswith("|") or clean_l.startswith("---"):
                continue
            
            p = doc.add_paragraph()
            # 标题
            if clean_l.startswith("### "):
                r = p.add_run(clean_l.replace("### ", ""))
                apply_run_font(r, size_pt=11.5, bold=True, color_rgb=RGBColor(30, 41, 59))
            elif clean_l.startswith("## "):
                r = p.add_run(clean_l.replace("## ", ""))
                apply_run_font(r, size_pt=12.0, bold=True, color_rgb=RGBColor(30, 64, 175))
            elif clean_l.startswith("# "):
                r = p.add_run(clean_l.replace("# ", ""))
                apply_run_font(r, size_pt=13.0, bold=True, color_rgb=RGBColor(30, 64, 175))
            elif clean_l.startswith("- ") or clean_l.startswith("* "):
                p.paragraph_format.left_indent = Inches(0.2)
                item_text = clean_l[2:].replace("**", "").replace("$$", "").replace("$", "")
                r = p.add_run("• " + item_text)
                apply_run_font(r, size_pt=10.5, color_rgb=RGBColor(30, 41, 59))
            elif clean_l.startswith("$$"):
                # 公式行
                formula_clean = clean_l.replace("$$", "").strip()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.left_indent = Inches(0.4)
                r = p.add_run(formula_clean)
                apply_run_font(r, size_pt=10.5, bold=True, color_rgb=RGBColor(30, 64, 175))
            else:
                text_clean = clean_l.replace("**", "").replace("$$", "").replace("$", "")
                r = p.add_run(text_clean)
                apply_run_font(r, size_pt=10.5, color_rgb=RGBColor(51, 65, 85))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# 8. Excel 模板生成与批量计算
# =============================================================================
SAMPLE_TEMPLATES = {
    "plating": [
        {"element": "Shell", "location": "Keel", "L": 200.0, "ReH": 235.0, "tc": 1.5, "t_act": 16.0},
        {"element": "Shell", "location": "Bottom, bilge and sea chest boundaries", "L": 200.0, "ReH": 235.0, "tc": 1.5, "t_act": 14.5},
        {"element": "Deck", "location": "Weather deck and strength deck", "L": 200.0, "ReH": 355.0, "tc": 1.5, "t_act": 12.0},
        {"element": "Bulkheads", "location": "Watertight bulkheads and other tanks bulkheads", "L": 200.0, "ReH": 235.0, "tc": 1.5, "t_act": 10.0}
    ],
    "psm": [
        {"element_desc": "Floors in general", "L": 200.0, "ReH": 355.0, "tw_act": 12.0, "sw": 800.0, "cw_type": "100 (default)", "ptype": "Angle, L2 and L3 bars", "bf_out": 90.0, "tf_act": 14.0},
        {"element_desc": "Bottom longitudinal girders in general", "L": 200.0, "ReH": 355.0, "tw_act": 14.0, "sw": 850.0, "cw_type": "100 (default)", "ptype": "T-bars", "bf_out": 120.0, "tf_act": 16.0}
    ],
    "stiffener": [
        {"location": "Bottom and bilge", "L": 200.0, "ReH": 355.0, "ptype": "Angle, L2 and L3 bars", "hw": 250.0, "tw_act": 10.0, "bf_out": 90.0, "tf_act": 12.0},
        {"location": "Side shell and superstructure side: From upper end of bilge plating to T_SC + 4.6 m", "L": 200.0, "ReH": 355.0, "ptype": "Bulb bars", "hw": 220.0, "tw_act": 9.5, "bf_out": 0.0, "tf_act": 0.0}
    ],
    "psm_web": [
        {"arrangement": "A: 平行于PSM跨距 (Fitted along PSM span)", "ReH": 355.0, "l_span": 2.4, "s_spacing": 800.0, "tw_psm": 12.0, "iter_ptype": "球扁钢 (HP Bulb)", "manual_check": False},
        {"arrangement": "B: 垂直于PSM跨距 (Fitted normal to PSM span)", "ReH": 355.0, "l_span": 2.4, "s_spacing": 800.0, "tw_psm": 12.0, "iter_ptype": "焊接T型钢 (Welded T)", "manual_check": False}
    ],
    "section": [
        {"ptype": "球扁钢 (HP Bulb)", "b": 800.0, "t_deck": 12.0, "hp_bhw": 200.0, "hp_btw": 10.0, "hw": 0.0, "tw": 0.0, "bf": 0.0, "tf": 0.0},
        {"ptype": "焊接T型钢 (Welded T)", "b": 800.0, "t_deck": 14.0, "hp_bhw": 0.0, "hp_btw": 0.0, "hw": 300.0, "tw": 10.0, "bf": 120.0, "tf": 15.0}
    ]
}


def generate_excel_template(submodule: str) -> io.BytesIO:
    sample_data = SAMPLE_TEMPLATES.get(submodule, SAMPLE_TEMPLATES["plating"])
    df = pd.DataFrame(sample_data)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="输入参数表")
    buf.seek(0)
    return buf


def run_batch_calculation(submodule: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    results = []
    for idx, row in enumerate(items, start=1):
        try:
            clean_row = {k: v for k, v in row.items() if k and not str(k).startswith("_") and v is not None}
            res = {}
            if submodule in ["plating", "min_thickness_plating"]:
                res = calculate_plating(
                    element=str(clean_row.get("element", "Shell")),
                    location=str(clean_row.get("location", "Keel")),
                    L=float(clean_row.get("L", 200.0)),
                    k=float(clean_row.get("k", 1.0)) if clean_row.get("k") else None,
                    ReH=float(clean_row.get("ReH", 235.0)),
                    tc=float(clean_row.get("tc", 1.5)),
                    t_act=float(clean_row.get("t_act", 16.0)) if "t_act" in clean_row else None
                )
            elif submodule in ["psm", "min_thickness_psm"]:
                res = calculate_psm(
                    element_desc=str(clean_row.get("element_desc", "Floors in general")),
                    L=float(clean_row.get("L", 200.0)),
                    k=float(clean_row.get("k", 1.0)) if clean_row.get("k") else None,
                    ReH=float(clean_row.get("ReH", 355.0)),
                    tc=float(clean_row.get("tc", 1.5)),
                    tw_act=float(clean_row.get("tw_act", 12.0)) if "tw_act" in clean_row else None,
                    check_buckling=bool(clean_row.get("check_buckling", True)),
                    sw=float(clean_row.get("sw", 800.0)),
                    cw_type=str(clean_row.get("cw_type", "100 (default)")),
                    ptype=str(clean_row.get("ptype", "Angle, L2 and L3 bars")),
                    bf_out=float(clean_row.get("bf_out", 90.0)),
                    tf_act=float(clean_row.get("tf_act", 14.0)) if "tf_act" in clean_row else None,
                    cf_cond=bool(clean_row.get("cf_cond", False))
                )
            elif submodule in ["stiffener", "min_thickness_stiffener"]:
                res = calculate_stiffener(
                    location=str(clean_row.get("location", "Bottom and bilge")),
                    L=float(clean_row.get("L", 200.0)),
                    k=float(clean_row.get("k", 1.0)) if clean_row.get("k") else None,
                    ReH=float(clean_row.get("ReH", 355.0)),
                    tc=float(clean_row.get("tc", 1.5)),
                    tw_act=float(clean_row.get("tw_act", 10.0)) if "tw_act" in clean_row else None,
                    check_buckling=bool(clean_row.get("check_buckling", True)),
                    ptype=str(clean_row.get("ptype", "Angle, L2 and L3 bars")),
                    hw=float(clean_row.get("hw", 250.0)),
                    bf_out=float(clean_row.get("bf_out", 90.0)),
                    tf_act=float(clean_row.get("tf_act", 12.0)) if "tf_act" in clean_row else None,
                    cf_cond=bool(clean_row.get("cf_cond", False)),
                    cw_cond=str(clean_row.get("cw_cond", "Default (Cw=22)"))
                )
            elif submodule in ["psm_web"]:
                res = calculate_psm_web_stiffener(
                    arrangement=str(clean_row.get("arrangement", "A: 平行于PSM跨距 (Fitted along PSM span)")),
                    ReH=float(clean_row.get("ReH", 355.0)),
                    L=float(clean_row.get("L", 200.0)),
                    k=float(clean_row.get("k", 1.0)) if clean_row.get("k") else None,
                    l_span=float(clean_row.get("l_span", 2.4)),
                    s_spacing=float(clean_row.get("s_spacing", 800.0)),
                    c_ratio=float(clean_row.get("c_ratio", 0.72)),
                    psm_type_sel=str(clean_row.get("psm_type_sel", "-- 自定义PSM板厚 --")),
                    tw_psm=float(clean_row.get("tw_psm", 12.0)),
                    iter_ptype=str(clean_row.get("iter_ptype", "球扁钢 (HP Bulb)")),
                    iter_cf_cond=bool(clean_row.get("iter_cf_cond", False)),
                    iter_cw_cond=str(clean_row.get("iter_cw_cond", "Default (Cw=22)")),
                    manual_check=bool(clean_row.get("manual_check", False)),
                    manual_hw=float(clean_row.get("manual_hw", 160.0)),
                    manual_tw=float(clean_row.get("manual_tw", 8.0)),
                    manual_bf=float(clean_row.get("manual_bf", 0.0)),
                    manual_tf=float(clean_row.get("manual_tf", 0.0))
                )
            elif submodule in ["section"]:
                res = calculate_section_properties(
                    ptype=str(clean_row.get("ptype", "球扁钢 (HP Bulb)")),
                    b=float(clean_row.get("b", 800.0)),
                    t_deck=float(clean_row.get("t_deck", 12.0)),
                    hp_bhw=float(clean_row.get("hp_bhw", 200.0)),
                    hp_btw=float(clean_row.get("hp_btw", 10.0)),
                    hw=float(clean_row.get("hw", 250.0)),
                    tw=float(clean_row.get("tw", 10.0)),
                    bf=float(clean_row.get("bf", 90.0)),
                    tf=float(clean_row.get("tf", 14.0))
                )

            out_item = dict(row)
            out_item["_batch_status"] = "SUCCESS"
            out_item["_batch_index"] = idx
            for k_res, v_res in res.items():
                if k_res != "markdown_report":
                    out_item[f"res_{k_res}"] = v_res
            results.append(out_item)
        except Exception as e:
            err_item = dict(row)
            err_item["_batch_status"] = f"ERROR: {str(e)}"
            err_item["_batch_index"] = idx
            results.append(err_item)
    return results


def export_batch_results_excel(submodule: str, items: List[Dict[str, Any]]) -> io.BytesIO:
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

    df = pd.DataFrame(items)
    df = df.where(pd.notnull(df), None)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{submodule}_Results"

    hdr_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    hdr_font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    data_font = Font(name="Microsoft YaHei", size=10)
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
        ws.row_dimensions[1].height = 28

    for row_idx, row_data in enumerate(df.values, 2):
        ws.row_dimensions[row_idx].height = 22
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = data_font
            cell.border = thin_border
            if isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            v_str = str(cell.value or "")
            max_len = max(max_len, len(v_str))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf

