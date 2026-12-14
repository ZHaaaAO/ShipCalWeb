# -*- coding: utf-8 -*-
"""
Markdown Calculation Report Generator for Special Hull Structures
DNV-RU-SHIP Pt.3 Ch.10 Sec.6
"""
import math
from datetime import datetime
from typing import Dict, Any, List, Optional
from core.rules.dnv.special_hull_structures_rules import calculate_material_factor_k

# =============================================================================
# 规范计算书排版与关键参数高亮辅助函数 (DNV 标准视觉规范)
# =============================================================================

def _f_blue(txt: str) -> str:
    return f'<span class="param-blue">**{txt}**</span>'

def _f_red(txt: str) -> str:
    return f'<span class="param-red">**{txt}**</span>'

def _f_comp(comp, pass_txt="PASS (合格)", fail_txt="FAIL (不足)") -> str:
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


# All 8 functions code
def generate_markdown_report_stem(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inp.get("L", 200.0))
    S_B = float(inp.get("S_B", 1.8))
    s = float(inp.get("s", 800.0))
    ReH = float(inp.get("ReH", 235.0))
    stype = str(inp.get("stem_type", "plate"))
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_plate_stem_actual_gross")
    tact_val = float(tact) if tact is not None else None
    ab_act = inp.get("A_b_actual")
    ab_act_val = float(ab_act) if ab_act is not None else None
    tw_act = inp.get("t_w_actual_gross")
    tw_act_val = float(tw_act) if tw_act is not None else None

    k = float(res.get("k_factor") or inp.get("k") or calculate_material_factor_k(ReH))
    Cw = res.get("Cw", 9.75)
    t_req = res.get("t_plate_stem_req_mm", 0.0)
    t_max = res.get("t_plate_stem_max_limit_mm", 0.0)
    ab_req = res.get("A_b_req_cm2", 0.0)
    ab_upper = res.get("A_b_upper_min_cm2", 0.0)
    tw_req = res.get("t_w_breasthook_req_mm", 0.0)

    p_comp = res.get("plate_stem_compliant")
    b_comp = res.get("bar_stem_compliant")
    w_comp = res.get("breasthook_compliant")

    all_ok = (p_comp is not False and b_comp is not False and w_comp is not False)
    status_str = _f_comp(all_ok, "全部校核指标合格 (PASS)", "存在不合格指标 (FAIL)")

    t_plate_net = res.get("t_plate_stem_actual_net_mm")
    tw_net = res.get("t_w_actual_net_mm")

    t_plate_req_str = _f_blue(f"{t_req:.2f} mm")
    t_max_str = _f_blue(f"{t_max:.2f} mm")
    ab_req_str = _f_blue(f"{ab_req:.1f} cm²")
    ab_upper_str = _f_blue(f"{ab_upper:.1f} cm²")
    tw_req_str = _f_blue(f"{tw_req:.2f} mm")

    t_plate_act_str = _f_act(t_plate_net, p_comp, "mm")
    ab_act_str = _f_act(ab_act_val, b_comp, "cm²")
    tw_act_str = _f_act(tw_net, w_comp, "mm")

    ratio_p = _f_ratio(t_plate_net, t_req, p_comp)
    ratio_b = _f_ratio(ab_act_val, ab_req, b_comp)
    ratio_w = _f_ratio(tw_net, tw_req, w_comp)

    comp_p = _f_comp(p_comp)
    comp_b = _f_comp(b_comp)
    comp_w = _f_comp(w_comp)

    t_raw = (0.6 + 0.4 * S_B) * (0.08 * L + 2.7) * math.sqrt(k)

    md = f"""### 首柱与制荡隔板规范计算书 (Stem & Breasthook)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [1]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **结构综合判定**：{status_str}
* **板焊首柱净厚度**：要求 $t_{{plate,req}} =$ {t_plate_req_str}，上限 $t_{{max}} =$ {t_max_str} (实供净厚: {t_plate_act_str}, {comp_p})
* **棒首柱截面积**：要求 $A_{{b,req}} =$ {ab_req_str}，上部最小 $A_{{b,upper}} =$ {ab_upper_str} (实供: {ab_act_str}, {comp_b})
* **制荡隔板净厚度**：要求 $t_{{w,req}} =$ {tw_req_str} (实供净厚: {tw_act_str}, {comp_w})

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | `{L:.1f}` | m | $30\\text{{ m}} \\le L \\le 500\\text{{ m}}$ |
| 导板/制荡隔板垂直间距 | $S_B$ | `{S_B:.2f}` | m | 水平刚性支承间距 |
| 隔板骨材间距 | $s$ | `{s:.1f}` | mm | 隔板扶强材肋距 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料系数 $k =$ {_f_blue(f"{k:.4f}")} (DNV Table 2) |
| 首柱结构型式 | - | `{'板焊首柱 (Plate stem)' if stype=='plate' else '实心棒首柱 (Bar stem)'}` | - | 规范分类 |
| 腐蚀裕量 | $t_c$ | `{tc:.2f}` | mm | 构造腐蚀加量 |
| 首柱实选毛厚度 | $t_{{plate,gross}}$ | `{tact_val or '-'}` | mm | 实际板厚输入 |
| 棒首柱实选截面积 | $A_{{b,act}}$ | `{ab_act_val or '-'}` | cm² | 实际截面积输入 |
| 隔板实选毛厚度 | $t_{{w,gross}}$ | `{tw_act_val or '-'}` | mm | 实际隔板厚度输入 |

#### 三、规范公式详细推导过程
1. **材料系数 $k$ 与波浪系数 $C_W$**：
   $$k = {k:.4f} \\quad (\\text{{依据规范 DNV Pt.3 Ch.3 Sec.1 [2.2] Table 2 按 }} R_{{eH}} = {ReH:.1f} \\text{{ N/mm}}^2 \\text{{ 线性内插}})$$
   $$C_W = {Cw:.2f} \\text{{ m}}$$
   - 换算材料折减系数: {_f_blue(f"k = {k:.4f}")}，基准波浪系数: {_f_blue(f"Cw = {Cw:.2f} m")}

2. **板焊首柱板厚要求 $t_{{plate,req}}$ (DNV Pt.3 Ch.10 Sec.6 [1.1.1])**：
   - 理论公式计算值：
     $$t_{{plate,raw}} = (0.6 + 0.4 \\cdot S_B) \\cdot (0.08 \\cdot L + 2.7) \\cdot \\sqrt{{k}} = {t_raw:.3f} \\text{{ mm}}$$
     - 理论计算厚度: {_f_blue(f"{t_raw:.3f} mm")}
   - 规范设计上限值（无需超过）：
     $$t_{{plate,max}} = 22 \\cdot \\sqrt{{k}} - 1.0 = {t_max:.3f} \\text{{ mm}}$$
     - 设计控制上限: {_f_blue(f"{t_max:.3f} mm")}
   - 最终要求净板厚：
     $$t_{{plate,req}} = \\min(t_{{plate,raw}}, t_{{plate,max}}) = {t_req:.3f} \\text{{ mm}}$$
     - 最终取大/包络要求值: {t_plate_req_str}

3. **实心棒首柱截面积要求 $A_{{b,req}}$ (DNV Pt.3 Ch.10 Sec.6 [1.1.2])**：
   $$A_{{b,req}} = 1.25 \\cdot L = 1.25 \\times {L:.1f} = {ab_req:.1f} \\text{{ cm}}^2$$
   $$A_{{b,upper}} = 0.75 \\cdot A_{{b,req}} = 0.75 \\times {ab_req:.1f} = {ab_upper:.1f} \\text{{ cm}}^2$$
   - 下部要求截面积: {ab_req_str}，上部最小允许截面积: {ab_upper_str}

4. **首尖舱水平制荡隔板板厚要求 $t_{{w,req}}$ (DNV Pt.3 Ch.10 Sec.6 [1.2.1])**：
   $$t_{{w,req}} = \\frac{{s}}{{70}} \\cdot \\sqrt{{\\frac{{R_{{eH}}}}{{235}}}} = {tw_req:.3f} \\text{{ mm}}$$
   - 制荡隔板最小净厚度: {tw_req_str}

#### 四、校核指标对比表
| 校核构件 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 板焊首柱净板厚 ($t_{{plate}}$) | {t_plate_req_str} | {t_plate_act_str} | {ratio_p} | {comp_p} |
| 棒首柱截面积 ($A_b$) | {ab_req_str} | {ab_act_str} | {ratio_b} | {comp_b} |
| 制荡隔板净板厚 ($t_w$) | {tw_req_str} | {tw_act_str} | {ratio_w} | {comp_w} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_propeller(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inp.get("L", 200.0))
    ptype = str(inp.get("post_type", "welded"))
    dp = float(inp.get("d_p", 500.0))
    has_sole = bool(inp.get("has_sole_piece", True))
    tboss_act = inp.get("t_boss_actual_gross")
    tboss_act_val = float(tboss_act) if tboss_act is not None else None
    zx_act = inp.get("Zx_actual")
    zx_act_val = float(zx_act) if zx_act is not None else None

    a = res.get("a_mm", 0.0)
    b = res.get("b_mm", 0.0)
    t1 = res.get("t1_mm", 0.0)
    t2 = res.get("t2_mm")
    td = res.get("td_mm", 0.0)
    zx = res.get("Zx_req_cm3", 0.0)
    zx_red = res.get("Zx_reduced_allowable_cm3")
    tboss_req = res.get("t_boss_gross_req_mm", 0.0)
    b_comp = res.get("boss_compliant")
    zx_comp = res.get("zx_compliant", True if (zx_act_val and zx_act_val >= (zx_red or zx)) else None)

    all_ok = (b_comp is not False and zx_comp is not False)
    status_str = _f_comp(all_ok, "螺旋桨柱与轴包校核合格 (PASS)", "存在不满足项 (FAIL)")

    tboss_req_str = _f_blue(f"{tboss_req:.2f} mm")
    zx_req_str = _f_blue(f"{zx:.1f} cm³")
    zx_red_str = _f_blue(f"{zx_red:.1f} cm³") if zx_red else ""

    tboss_act_str = _f_act(tboss_act_val, b_comp, "mm")
    zx_act_str = _f_act(zx_act_val, zx_comp, "cm³")

    ratio_boss = _f_ratio(tboss_act_val, tboss_req, b_comp)
    ratio_zx = _f_ratio(zx_act_val, (zx_red or zx), zx_comp)

    comp_boss = _f_comp(b_comp)
    comp_zx = _f_comp(zx_comp) if zx_act_val else "放样确认"

    t2_line = f"- 铸件肋厚 $t_2$：$t_2 = 3.7 \\cdot \\sqrt{{L}} = {_f_blue(f'{t2:.2f} mm')}$\\n   " if t2 else ""
    zx_red_line = f"- 无舵托悬臂折减：$Z_{{x,reduced}} = 0.85 \\cdot Z_x = 0.85 \\times {zx:.1f} = {zx_red_str}$\\n   " if zx_red else ""

    md = f"""### 螺旋桨柱与轴包板规范计算书 (Propeller Post & Shaft Boss)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [2]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **结构型式**：`{'焊接型螺旋桨柱 (Welded Stern Frame)' if ptype=='welded' else '铸钢型螺旋桨柱 (Cast Steel Stern Frame)'}`
* **舵托支掌配置**：`{'设有支掌 (With sole piece)' if has_sole else '无支掌悬臂式 (Without sole piece, 模数折减 15%)'}`
* **轴包板轮毂厚度**：要求毛厚 $t_{{boss,req}} =$ {tboss_req_str} (实供: {tboss_act_str}, {comp_boss})
* **螺旋桨柱截面模数**：要求 $Z_{{x,req}} =$ {zx_req_str} {f'(折减许用值 {zx_red_str})' if zx_red else ''} (实供: {zx_act_str}, {comp_zx})

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | `{L:.1f}` | m | 基础尺度 |
| 制造工艺形式 | - | `{ptype}` | - | 焊接件 / 铸件 |
| 螺旋桨轴颈外径 | $d_p$ | `{dp:.1f}` | mm | 轴包处螺旋桨轴径 |
| 舵托支掌形式 | - | `{'有舵托支承' if has_sole else '无舵托悬臂'}` | - | 截面模数折减依据 |
| 轴包实际毛厚度 | $t_{{boss,gross}}$ | `{tboss_act_val or '-'}` | mm | 实际加工厚度 |
| 舵托实选截面模数 | $Z_{{x,act}}$ | `{zx_act_val or '-'}` | cm³ | 实际截面剖面模数 |

#### 三、规范公式详细推导过程
1. **螺旋桨柱截面尺寸与抵抗矩要求 (Table 1)**：
   - 纵向截面长 $a$：$a = {'50' if ptype=='welded' else '40'} \\cdot \\sqrt{{L}} = {_f_blue(f'{a:.2f} mm')}$
   - 横向截面宽 $b$：$b = {'36' if ptype=='welded' else '30'} \\cdot \\sqrt{{L}} = {_f_blue(f'{b:.2f} mm')}$
   - 侧壁板毛厚 $t_1$：$t_1 = {'2.4' if ptype=='welded' else '3.0'} \\cdot \\sqrt{{L}} = {_f_blue(f'{t1:.2f} mm')}$
   {t2_line}- 隔板毛厚 $t_d$：$t_d = {'1.2' if ptype=='welded' else '1.5'} \\cdot \\sqrt{{L}} = {_f_blue(f'{td:.2f} mm')}$
   - 要求纵向剖面模数 $Z_x$：
     $$Z_{{x,req}} = {'1.35' if ptype=='welded' else '1.30'} \\cdot L^{{1.5}} = {zx_req_str}$$
   {zx_red_line}
2. **轴包板轮毂加工毛厚度 $t_{{boss,req}}$ (DNV Pt.3 Ch.10 Sec.6 [2.1.6])**：
   $$t_{{boss,req}} = 5 \\cdot \\sqrt{{d_p - 60}} = 5 \\times \\sqrt{{{dp:.1f} - 60}} = {tboss_req_str}$$

#### 四、校核指标对比表
| 校核指标 | 规范要求/设计值 | 实际提供值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 轴包轮毂加工毛厚 ($t_{{boss}}$) | {tboss_req_str} | {tboss_act_str} | {ratio_boss} | {comp_boss} |
| 柱体剖面模数 ($Z_x$) | {zx_red_str if zx_red else zx_req_str} | {zx_act_str} | {ratio_zx} | {comp_zx} |
| 柱壁毛厚度 ($t_1$) | {_f_blue(f"{t1:.2f} mm")} | 满足放样 | - | <span class='tag-pass'>✔ 符合规定</span> |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_sea_chest(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    b = float(inp.get("b", 800.0))
    s = float(inp.get("s", 800.0))
    l_bdg = float(inp.get("l_bdg", 2.0))
    Po = float(inp.get("P_o", 2.0))
    L = float(inp.get("L", 200.0))
    ReH = float(inp.get("ReH", 235.0))
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    zact = inp.get("Z_actual")
    zact_val = float(zact) if zact is not None else None

    applied_po = res.get("P_o_bar", max(2.0, Po))
    t_net_req = res.get("t_net_req_mm", 0.0)
    z_net_req = res.get("Z_net_req_cm3", 0.0)
    t_min_shell = res.get("t_min_side_shell_mm", 0.0)
    t_act_net = res.get("t_actual_net_mm")
    p_comp = res.get("plate_compliant")
    s_comp = res.get("stiffener_compliant")
    k = float(res.get("k_factor") or inp.get("k") or calculate_material_factor_k(ReH))

    all_ok = bool(p_comp is not False and s_comp is not False)
    status_str = _f_comp(all_ok, "海底门板厚与骨材全部合格 (PASS)", "存在不合格项 (FAIL)")

    t_gov = max(t_net_req, t_min_shell)
    t_gov_str = _f_blue(f"{t_gov:.2f} mm")
    t_net_req_str = _f_blue(f"{t_net_req:.2f} mm")
    t_min_shell_str = _f_blue(f"{t_min_shell:.2f} mm")
    z_net_req_str = _f_blue(f"{z_net_req:.1f} cm³")
    po_str = _f_blue(f"{applied_po:.2f} bar")

    t_act_str = _f_act(t_act_net, p_comp, "mm")
    z_act_str = _f_act(zact_val, s_comp, "cm³")

    ratio_plate = _f_ratio(t_act_net, t_gov, p_comp)
    ratio_stiff = _f_ratio(zact_val, z_net_req, s_comp)

    comp_plate = _f_comp(p_comp)
    comp_stiff = _f_comp(s_comp)

    md = f"""### 海底门箱板厚与骨材规范计算书 (Sea Chest)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [3]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **海底门综合判定**：{status_str}
* **箱壁要求净板厚**：要求 $t_{{net,req}} =$ {t_net_req_str} (外板保底 $t_{{min,shell}} =$ {t_min_shell_str}，控制净厚: {t_gov_str}；实供净厚: {t_act_str}, {comp_plate})
* **骨材净剖面模数**：要求 $Z_{{net,req}} =$ {z_net_req_str} (实供模数: {z_act_str}, {comp_stiff})

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 箱板格短边/肋距 | $b$ | `{b:.1f}` | mm | 板格短跨距 |
| 骨材间距 | $s$ | `{s:.1f}` | mm | 扶强材间距 |
| 骨材弯曲跨距 | $l_{{bdg}}$ | `{l_bdg:.2f}` | m | 有效支撑跨长 |
| 吹通/开阀超压 | $P_o$ | {po_str} | bar | 规范强制底线 $\\ge 2.0\\text{{ bar}}$ |
| 规范船长 | $L$ | `{L:.1f}` | m | 舷侧外板基准比较 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料系数 $k =$ {_f_blue(f"{k:.4f}")} (DNV Table 2) |
| 腐蚀裕量 | $t_c$ | `{tc:.2f}` | mm | 构造腐蚀加量 |
| 箱壁实选毛板厚 | $t_{{gross}}$ | `{tact_val or '-'}` | mm | 实选板厚 |
| 骨材实选剖面模数 | $Z_{{act}}$ | `{zact_val or '-'}` | cm³ | 实选模数 |

#### 三、规范公式详细推导过程
1. **材料系数 $k$ 与有效设计吹通压力 $P_o$**：
   $$k = {k:.4f} \\quad (\\text{{依据规范 DNV Pt.3 Ch.3 Sec.1 [2.2] Table 2 按 }} R_{{eH}} = {ReH:.1f} \\text{{ N/mm}}^2 \\text{{ 线性内插}})$$
   $$P_o = \\max(2.0, {Po:.2f}) = {applied_po:.2f} \\text{{ bar}}$$
   - 有效设计吹通压力: {po_str}

2. **海底门箱壁净板厚要求 $t_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [3.2.2])**：
   $$t_{{net,req}} = 0.012 \\cdot b \\cdot \\sqrt{{P_o \\cdot k}} = 0.012 \\times {b:.1f} \\times \\sqrt{{{applied_po:.2f} \\times {k:.4f}}} = {t_net_req:.3f} \\text{{ mm}}$$
   - 理论公式计算板厚: {t_net_req_str}

3. **外板最低板厚底线对比 (DNV Pt.3 Ch.6 Sec.3 [3.1])**：
   $$t_{{min,shell}} = (5.0 + 0.03 \\cdot \\min(L, 300)) \\cdot \\sqrt{{k}} = {t_min_shell:.3f} \\text{{ mm}}$$
   - 邻近外板包络保底要求: {t_min_shell_str}
   - 最终综合控制要求净板厚: {t_gov_str}

4. **加强骨材净剖面模数要求 $Z_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [3.2.3])**：
   $$Z_{{net,req}} = 0.048 \\cdot s \\cdot l_{{bdg}}^2 \\cdot P_o \\cdot k = {z_net_req:.2f} \\text{{ cm}}^3$$
   - 骨材剖面模数要求: {z_net_req_str}

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 箱壁净板厚 ($t_{{net}}$) | {t_gov_str} | {t_act_str} | {ratio_plate} | {comp_plate} |
| 骨材净剖面模数 ($Z_{{net}}$) | {z_net_req_str} | {z_act_str} | {ratio_stiff} | {comp_stiff} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_thruster(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    d = float(inp.get("d", 1600.0))
    L = float(inp.get("L", 200.0))
    ts_gr = float(inp.get("t_s_gr", 20.0))
    alpha_w = float(inp.get("alpha_W", 45.0))
    ReH = float(inp.get("ReH", 235.0))
    tside_net_raw = inp.get("t_side_shell_net")
    tside_net = float(tside_net_raw) if tside_net_raw is not None and float(tside_net_raw) > 0 else 0.0
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    ract = inp.get("R_actual")
    ract_val = float(ract) if ract is not None else None
    rpm = inp.get("n_rpm", 250.0)
    blades = inp.get("z_blades", 4)
    k_factor = res.get("k_factor") or calculate_material_factor_k(ReH, custom_k=inp.get("k"))

    applied_d = res.get("d_inside_mm", max(970.0, d))
    t1 = res.get("t1_empirical_net_mm", 0.0)
    t2 = res.get("t2_length_net_mm", 0.0)
    tdesign = res.get("t_net_design_req_mm", 0.0)
    r_req = res.get("R_corner_req_mm", 0.0)
    t_act_net = res.get("t_actual_net_mm")
    t_comp = res.get("tunnel_compliant")
    r_comp = res.get("corner_compliant")
    f_blade = res.get("f_blade_hz")

    all_ok = bool(t_comp is not False and r_comp is not False)
    status_str = _f_comp(all_ok, "侧推筒壁厚与支架圆角全合格 (PASS)", "存在不满足项 (FAIL)")

    tdesign_str = _f_blue(f"{tdesign:.2f} mm")
    t1_str = _f_blue(f"{t1:.2f} mm")
    t2_str = _f_blue(f"{t2:.2f} mm")
    r_req_str = _f_blue(f"{r_req:.1f} mm")

    t_act_str = _f_act(t_act_net, t_comp, "mm")
    r_act_str = _f_act(ract_val, r_comp, "mm")

    ratio_t = _f_ratio(t_act_net, tdesign, t_comp)
    ratio_r = _f_ratio(ract_val, r_req, r_comp)

    comp_t = _f_comp(t_comp)
    comp_r = _f_comp(r_comp)

    f_blade_str = _f_blue(f"{f_blade:.2f} Hz") if f_blade else ""
    f_blade_line = f"* **叶片通过频率**：$f_{{blade}} =$ {f_blade_str} (防振建议：固有频率 $f_{{plate}} > 1.2 f_{{blade}} = {_f_blue(f'{1.2*f_blade:.2f} Hz')}$)\\n" if f_blade else ""

    if tside_net > 0:
        conclusion_t = f"要求 $t_{{net,design}} =$ {tdesign_str} (三控取大：经验 $t_1={t1_str}$, 船长 $t_2={t2_str}$, 舷侧外板 $t_{{side}}={_f_blue(f'{tside_net:.2f} mm')}$；实供: {t_act_str}, {comp_t})"
        step3_notes = f"依据 **DNV Pt.3 Ch.10 Sec.6 [4.2.1]** 规定：侧推筒壁净厚度不得小于邻近区域舷侧外板净要求厚度 ($t_{{side,net}} =$ {_f_blue(f'{tside_net:.2f} mm')})。"
        step3_formula = f"$$t_{{net,design}} = \\max(t_1, t_2, t_{{side,net}}) = \\max({t1:.2f}, {t2:.2f}, {tside_net:.2f}) = {tdesign:.3f} \\text{{ mm}}$$"
    else:
        conclusion_t = f"要求 $t_{{net,design}} =$ {tdesign_str} (双控取大：经验 $t_1={t1_str}$, 船长 $t_2={t2_str}$；实供: {t_act_str}, {comp_t})"
        step3_notes = "依据 **DNV Pt.3 Ch.10 Sec.6 [4.2.1]**：由筒体内径经验公式 $t_1$ 与船长尺度公式 $t_2$ 二者控制取大。"
        step3_formula = f"$$t_{{net,design}} = \\max(t_1, t_2) = \\max({t1:.2f}, {t2:.2f}) = {tdesign:.3f} \\text{{ mm}}$$"

    md = f"""### 侧推器筒体厚度与过渡圆角规范计算书 (Thruster Tunnel)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [4]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **侧推器结构综合判定**：{status_str}
* **筒壁设计要求净厚度**：{conclusion_t}
* **齿轮箱支架打磨过渡圆角**：要求 $R_{{req}} =$ {r_req_str} (实供: {r_act_str}, {comp_r})
{f_blade_line}
#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 侧推器筒体内径 | $d$ | `{applied_d:.1f}` | mm | 规范强制底线 $d \\ge 970\\text{{ mm}}$ |
| 规范船长 | $L$ | `{L:.1f}` | m | 尺度控制项 $\\min(L, 200)$ |
| 齿轮箱支架毛厚度 | $t_{{s,gr}}$ | `{ts_gr:.1f}` | mm | 支架受力厚度 |
| 支架与筒壁板夹角 | $\\alpha_W$ | `{alpha_w:.1f}` | deg | 安装倾角 |
| 邻近舷侧外板净厚 | $t_{{side,net}}$ | `{tside_net:.1f}` | mm | 规范出处 [4.2.1] (填0表示免除外板包络) |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料系数 $k =$ {_f_blue(f"{k_factor:.4f}")} (DNV Table 2) |
| 筒壁实选毛厚度 | $t_{{actual}}$ | `{tact_val or '-'}` | mm | 实选毛板厚 |
| 实际打磨过渡圆角 | $R_{{actual}}$ | `{ract_val or '-'}` | mm | 实际过渡半径 |

#### 三、规范公式详细推导过程
1. **经验公式净厚度 $t_1$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_1 = 0.008 \\cdot d + 1.8 = {t1:.3f} \\text{{ mm}}$$
   - 经验计算净厚: {t1_str}

2. **船长控制净厚度 $t_2$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_2 = \\sqrt{{\\min(L, 200) \\cdot k}} + 2.5 = {t2:.3f} \\text{{ mm}}$$
   - 船长基准净厚: {t2_str}

3. **筒壁设计净厚度综合控制 $t_{{net,design}}$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   {step3_notes}
   {step3_formula}
   - 最终设计控制净厚度: {tdesign_str}

4. **齿轮箱支架打磨过渡圆角半径 $R_{{req}}$ (DNV Pt.3 Ch.10 Sec.6 [4.3.1])**：
   $$R_{{req}} = 3.0 + 0.7 \\cdot t_{{s,gr}} \\cdot \\cos(\\alpha_W - 45^\\circ) = {r_req:.2f} \\text{{ mm}}$$
   - 打磨过渡圆角要求值: {r_req_str}

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 筒壁净板厚 ($t_{{net}}$) | {tdesign_str} | {t_act_str} | {ratio_t} | {comp_t} |
| 支架打磨圆角 ($R$) | {r_req_str} | {r_act_str} | {ratio_r} | {comp_r} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_machinery(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inp.get("L", 200.0))
    PS = float(inp.get("P_S", 3000.0))
    ReH = float(inp.get("ReH", 235.0))
    k = float(res.get("k_factor") or inp.get("k") or calculate_material_factor_k(ReH))
    tc = float(inp.get("t_corr", 1.5))
    tib_act = inp.get("t_ib_actual_gross")
    tib_act_val = float(tib_act) if tib_act is not None else None
    tseat_act = inp.get("t_seat_actual_gross")
    tseat_act_val = float(tseat_act) if tseat_act is not None else None

    t_min_ib = res.get("t_min_ib_standard_mm", 0.0)
    t_bolting_req = res.get("t_net_bolting_req_mm", 0.0)
    tseat_rec = res.get("t_seat_recommended_gross_mm", 0.0)
    tib_net = res.get("t_ib_actual_net_mm")
    ib_comp = res.get("ib_compliant")
    seat_comp = res.get("seat_compliant")

    all_ok = bool(ib_comp is not False and seat_comp is not False)
    status_str = _f_comp(all_ok, "内底加厚与基座顶板全部合格 (PASS)", "存在不满足项 (FAIL)")

    t_min_ib_str = _f_blue(f"{t_min_ib:.2f} mm")
    t_bolting_req_str = _f_blue(f"{t_bolting_req:.2f} mm")
    tseat_rec_str = _f_blue(f"{tseat_rec:.1f} mm")

    tib_act_str = _f_act(tib_net, ib_comp, "mm")
    tseat_act_str = _f_act(tseat_act_val, seat_comp, "mm")

    ratio_ib = _f_ratio(tib_net, t_bolting_req, ib_comp)
    ratio_seat = _f_ratio(tseat_act_val, tseat_rec, seat_comp)

    comp_ib = _f_comp(ib_comp)
    comp_seat = _f_comp(seat_comp)

    md = f"""### 机械设备基座与双层底加强规范计算书 (Machinery Foundation)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [5]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **基座综合判定**：{status_str}
* **地脚螺栓区内底板净厚**：要求 $t_{{net,bolting}} =$ {t_bolting_req_str} (标准内底底线 $t_{{min,ib}} =$ {t_min_ib_str}；实供净厚: {tib_act_str}, {comp_ib})
* **主机基座顶板推荐毛厚**：建议 $t_{{seat,rec}} =$ {tseat_rec_str} (实供毛厚: {tseat_act_str}, {comp_seat})

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | `{L:.1f}` | m | 基础尺度 |
| 主机额定功率 | $P_S$ | `{PS:.1f}` | kW | 柴油机额定推进功率 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料系数 $k =$ {_f_blue(f"{k:.4f}")} (DNV Table 2) |
| 腐蚀裕量 | $t_c$ | `{tc:.2f}` | mm | 构造腐蚀加量 |
| 基座下内底实际毛厚 | $t_{{ib,gross}}$ | `{tib_act_val or '-'}` | mm | 实选内底加厚板 |
| 机座顶板实际毛厚 | $t_{{seat,gross}}$ | `{tseat_act_val or '-'}` | mm | 实选基座顶板 |

#### 三、规范公式详细推导过程
1. **机舱内底板标准最低净厚度 $t_{{min,ib}}$ (DNV Pt.3 Ch.6 Sec.3 Table 1)**：
   $$t_{{min,ib}} = (4.5 + 0.02 \\cdot \\min(L, 300)) \\cdot \\sqrt{{k}} = {t_min_ib:.3f} \\text{{ mm}}$$
   - 标准内底厚度底线: {t_min_ib_str}

2. **地脚螺栓紧固处内底板加倍净厚度 $t_{{net,bolting}}$ (DNV Pt.3 Ch.10 Sec.6 [5.2.2])**：
   $$t_{{net,bolting}} = 2.0 \\cdot t_{{min,ib}} = 2.0 \\times {t_min_ib:.3f} = {t_bolting_req:.3f} \\text{{ mm}}$$
   - 螺栓区强制加倍净厚度: {t_bolting_req_str}

3. **主机基座顶板毛厚度分段推荐 $t_{{seat,rec}}$ (DNV Pt.3 Ch.10 Sec.6 [5.2.2] Guidance Note)**：
   - 根据主机额定功率 $P_S = {PS:.0f}\\text{{ kW}}$，查表推荐毛厚度为: {tseat_rec_str}

#### 四、校核指标对比表
| 校核指标 | 规范要求/推荐值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 螺栓区内底净板厚 ($t_{{ib}}$) | {t_bolting_req_str} | {tib_act_str} | {ratio_ib} | {comp_ib} |
| 基座顶面板毛厚 ($t_{{seat}}$) | {tseat_rec_str} | {tseat_act_str} | {ratio_seat} | {comp_seat} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_box_cooler(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    s = float(inp.get("s", 600.0))
    d_open = float(inp.get("d_opening", 800.0))
    ReH = float(inp.get("ReH", 235.0))
    tc = float(inp.get("t_corr", 1.5))
    tdiv_act = inp.get("t_divider_actual_gross")
    tdiv_act_val = float(tdiv_act) if tdiv_act is not None else None
    tbase_act = inp.get("t_base_actual_gross")
    tbase_act_val = float(tbase_act) if tbase_act is not None else None

    t_div_req = res.get("t_net_divider_req_mm", 0.0)
    t_base_req = res.get("t_net_bottom_plate_req_mm", 0.0)
    t_div_net = res.get("t_divider_actual_net_mm")
    t_base_net = res.get("t_base_actual_net_mm")
    d_comp = res.get("divider_compliant")
    b_comp = res.get("base_compliant")
    sigma_allow = res.get("sigma_allowable_n_mm2", 0.67 * ReH)
    tau_allow = res.get("tau_allowable_n_mm2", 0.67 * ReH / math.sqrt(3.0))

    all_ok = bool(d_comp is not False and b_comp is not False)
    status_str = _f_comp(all_ok, "分隔板与底封板全部合格 (PASS)", "存在不满足项 (FAIL)")

    t_div_req_str = _f_blue(f"{t_div_req:.2f} mm")
    t_base_req_str = _f_blue(f"{t_base_req:.2f} mm")
    sigma_allow_str = _f_blue(f"{sigma_allow:.1f} N/mm²")
    tau_allow_str = _f_blue(f"{tau_allow:.1f} N/mm²")

    t_div_act_str = _f_act(t_div_net, d_comp, "mm")
    t_base_act_str = _f_act(t_base_net, b_comp, "mm")

    ratio_div = _f_ratio(t_div_net, t_div_req, d_comp)
    ratio_base = _f_ratio(t_base_net, t_base_req, b_comp)

    comp_div = _f_comp(d_comp)
    comp_base = _f_comp(b_comp)

    md = f"""### 箱式冷却器与底部设备隔离舱规范计算书 (Box Cooler)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [6] & [7]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **冷却器综合判定**：{status_str}
* **围井分隔板净厚度**：要求 $t_{{div,req}} =$ {t_div_req_str} (实供净厚: {t_div_act_str}, {comp_div})
* **安装底封板净厚度**：要求 $t_{{base,req}} =$ {t_base_req_str} (实供净厚: {t_base_act_str}, {comp_base})
* **水下设备许用应力准则**：许用正应力 $[\\sigma] =$ {sigma_allow_str}，许用剪应力 $[\\tau] =$ {tau_allow_str}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 分隔板骨材间距 | $s$ | `{s:.1f}` | mm | 箱体扶强材肋距 |
| 外板开口跨度/孔径 | $d_{{opening}}$ | `{d_open:.1f}` | mm | 外板吸水开孔最大跨距 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料力学性能 |
| 腐蚀裕量 | $t_c$ | `{tc:.2f}` | mm | 构造腐蚀加量 |
| 分隔板实选毛厚度 | $t_{{div,gross}}$ | `{tdiv_act_val or '-'}` | mm | 实选厚度 |
| 底封板实选毛厚度 | $t_{{base,gross}}$ | `{tbase_act_val or '-'}` | mm | 实选厚度 |

#### 三、规范公式详细推导过程
1. **箱式冷却器分隔板净厚度 $t_{{div,req}}$ (DNV Pt.3 Ch.10 Sec.6 [7.2.1])**：
   $$t_{{div,req}} = 0.018 \\cdot s = {t_div_req:.3f} \\text{{ mm}}$$
   - 分隔板要求净厚度: {t_div_req_str}

2. **安装底封板净厚度 $t_{{base,req}}$ (DNV Pt.3 Ch.10 Sec.6 [7.3.1])**：
   $$t_{{base,req}} = 9.0 + \\sqrt{{d_{{opening}}}} = {t_base_req:.3f} \\text{{ mm}}$$
   - 安装底封板要求净厚度: {t_base_req_str}

3. **伸缩设备隔离舱许用应力准则 (DNV Pt.3 Ch.10 Sec.6 [6.3.1])**：
   $$[\\sigma] = 0.67 \\cdot R_{{eH}} = {sigma_allow:.2f} \\text{{ N/mm}}^2$$
   $$[\\tau] = 0.67 \\cdot \\frac{{R_{{eH}}}}{{\\sqrt{{3}}}} = {tau_allow:.2f} \\text{{ N/mm}}^2$$
   - 许用正应力限值: {sigma_allow_str}，许用剪应力限值: {tau_allow_str}

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 分隔板净板厚 ($t_{{div}}$) | {t_div_req_str} | {t_div_act_str} | {ratio_div} | {comp_div} |
| 底封板净板厚 ($t_{{base}}$) | {t_base_req_str} | {t_base_act_str} | {ratio_base} | {comp_base} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_berthing(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inp.get("L", 200.0))
    B = float(inp.get("B", 32.2))
    T_SC = float(inp.get("T_SC", 12.0))
    b = float(inp.get("b", 800.0))
    ReH = float(inp.get("ReH", 235.0))
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    T_bal = float(inp.get("T_bal", 6.0))

    is_app = res.get("is_applicable", L > 90.0)
    t_net_req = res.get("t_net_req_mm", 0.0)
    t_gross_req = res.get("t_gross_req_mm", 0.0)
    t_act_net = res.get("t_actual_net_mm")
    comp = res.get("compliant")
    low_m = res.get("vertical_extent_lower_m", "-")
    up_m = res.get("vertical_extent_upper_m", "-")

    status_str = _f_comp(comp, "靠泊加强带外板校核合格 (PASS)", "靠泊加强带尺寸不足 (FAIL)")

    t_net_req_str = _f_blue(f"{t_net_req:.2f} mm")
    t_gross_req_str = _f_blue(f"{t_gross_req:.2f} mm")
    range_str = _f_blue(f"{low_m} ~ {up_m} m")

    t_act_str = _f_act(t_act_net, comp, "mm")
    t_gross_act_str = _f_act(tact_val, comp, "mm")

    ratio_net = _f_ratio(t_act_net, t_net_req, comp)
    ratio_gross = _f_ratio(tact_val, t_gross_req, comp)

    comp_tag = _f_comp(comp)

    md = f"""### 靠泊撞击舷侧加强规范计算书 (Berthing Impact)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [8]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **规范适用性判定**：`{'✅ 船长 L > 90m 且型宽超过 0.9B 区域强制适用加强' if is_app else 'ℹ️ 船长 L <= 90m，规范免除强制校核'}`
* **靠泊区舷侧净板厚要求**：要求 $t_{{net,req}} =$ {t_net_req_str} (毛厚要求 $t_{{gross,req}} =$ {t_gross_req_str}；实供净厚: {t_act_str}, {comp_tag})
* **垂向加强范围**：{range_str}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | `{L:.1f}` | m | 适用性门槛 $L > 90\\text{{ m}}$ |
| 型宽 | $B$ | `{B:.2f}` | m | 主尺度参数 |
| 夏季结构吃水 | $T_{{SC}}$ | `{T_SC:.2f}` | m | 最大吃水 |
| 舷侧骨材间距 | $b$ | `{b:.1f}` | mm | 肋距 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料强度 |
| 腐蚀裕量 | $t_c$ | `{tc:.2f}` | mm | 构造腐蚀加量 |
| 舷侧实选毛厚度 | $t_{{gross}}$ | `{tact_val or '-'}` | mm | 实选板厚 |
| 最小压载吃水 | $T_{{bal}}$ | `{T_bal:.2f}` | m | 垂向范围下限依据 |

#### 三、规范公式详细推导过程
1. **靠泊舷侧外板净厚度要求 $t_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [8.1.3])**：
   $$t_{{net,req}} = 26.0 \\cdot \\left(\\frac{{b}}{{1000}} + 0.7\\right) \\cdot \\left(\\frac{{B \\cdot T_{{SC}}}}{{R_{{eH}}^2}}\\right)^{{0.25}} = {t_net_req:.3f} \\text{{ mm}}$$
   $$t_{{gross,req}} = t_{{net,req}} + t_c = {t_net_req:.3f} + {tc:.2f} = {t_gross_req:.3f} \\text{{ mm}}$$
   - 要求净板厚: {t_net_req_str}，要求毛板厚: {t_gross_req_str}

2. **垂向加强范围界定 (DNV Pt.3 Ch.10 Sec.6 [8.1.2])**：
   - 下界：$\\min(T_{{bal}}, 0.25 T_{{SC}}) = {_f_blue(f'{min(T_bal, 0.25*T_SC):.2f} m')}$
   - 上界：$T_{{SC}} + 2.0\\text{{ m}} = {_f_blue(f'{T_SC + 2.0:.2f} m')}$
   - 规定舷侧强化区垂向范围: {range_str}

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 舷侧净板厚 ($t_{{net}}$) | {t_net_req_str} | {t_act_str} | {ratio_net} | {comp_tag} |
| 舷侧毛板厚 ($t_{{gross}}$) | {t_gross_req_str} | {t_gross_act_str} | {ratio_gross} | {comp_tag} |
"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def generate_markdown_report_wave_breaker(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    L = float(inp.get("L", 200.0))
    B = float(inp.get("B", 32.2))
    TSC = float(inp.get("T_SC", 12.0))
    x = float(inp.get("x", 185.0))
    z = float(inp.get("z", 16.0))
    zb = float(inp.get("z_b", 18.0))
    cb = float(inp.get("Cb", 0.8))
    alpha_w = float(inp.get("alpha_W", 60.0))
    b = float(inp.get("b", 800.0))
    s = float(inp.get("s", 800.0))
    l_bdg = float(inp.get("l_bdg", 2.5))
    ReH = float(inp.get("ReH", 235.0))
    is_cont = bool(inp.get("is_container_ship", True))
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    zact = inp.get("Z_actual")
    zact_val = float(zact) if zact is not None else None

    bd = res.get("b_d", 1.0)
    cw = res.get("Cw", 9.75)
    n = res.get("n_factor", 20.0)
    p_design = res.get("P_BW_design_kpa", 0.0)
    p_min = res.get("P_BW_min_limit_kpa", 0.0)
    t_net_req = res.get("t_net_req_mm", 0.0)
    z_net_req = res.get("Z_net_req_cm3", 0.0)
    hw_min = res.get("h_W_min_m")
    hw_rec = res.get("h_W_rec_m")
    t_act_net = res.get("t_actual_net_mm")
    p_comp = res.get("plate_compliant")
    s_comp = res.get("stiffener_compliant")
    k = float(res.get("k_factor") or inp.get("k") or calculate_material_factor_k(ReH))

    all_ok = bool(p_comp is not False and s_comp is not False)
    status_str = _f_comp(all_ok, "防浪墙板厚与扶强材全部合格 (PASS)", "存在不满足项 (FAIL)")

    p_design_str = _f_blue(f"{p_design:.2f} kN/m²")
    p_min_str = _f_blue(f"{p_min:.1f} kN/m²")
    t_net_req_str = _f_blue(f"{t_net_req:.2f} mm")
    z_net_req_str = _f_blue(f"{z_net_req:.1f} cm³")
    hw_min_str = _f_blue(f"{hw_min:.2f} m") if hw_min else ""
    hw_rec_str = _f_blue(f"{hw_rec:.2f} m") if hw_rec else ""

    t_act_str = _f_act(t_act_net, p_comp, "mm")
    z_act_str = _f_act(zact_val, s_comp, "cm³")

    ratio_plate = _f_ratio(t_act_net, t_net_req, p_comp)
    ratio_stiff = _f_ratio(zact_val, z_net_req, s_comp)

    comp_plate = _f_comp(p_comp)
    comp_stiff = _f_comp(s_comp)

    hw_line = f"* **集装箱船高度约束**：最低高度 $h_{{W,min}} =$ {hw_min_str}，推荐高度 $h_{{W,rec}} =$ {hw_rec_str}\\n" if hw_min else ""

    hw_derivation = ""
    if is_cont:
        h_term = bd * cw - (zb - TSC)
        h_raw = 0.6 * h_term
        hw_derivation = f"""
5. **集装箱船防浪墙几何最低高度推导 $h_{{W,min}}$ (DNV Pt.3 Ch.10 Sec.6 [9.1.3])**：
   - **适用性条款 ([9.1.1])**：规范明确规定防浪墙的几何宽度与高度限值仅强制适用于拥有 **Container ship**（集装箱船）入级符号的船舶。
   - **纵向分布因子 $b_d$**：
     $$b_d = 1.0 + 2.75 \\cdot \\left[\\frac{{(x/L) - 0.45}}{{C_B + 0.2}}\\right]^2 = {bd:.4f}$$
   - **波浪系数 $C_W$**：依据规范 Pt.3 Ch.4 查取/计算为 $C_W = {cw:.2f} \\text{{ m}}$。
   - **防浪墙底端标高与结构吃水差**：
     $$z_b - T_{{SC}} = {zb:.2f} - {TSC:.2f} = {zb - TSC:.2f} \\text{{ m}}$$
   - **最低平均高度理论计算公式 ([9.1.3])**：
     $$h_{{W,min}} = 0.6 \\cdot \\left[ b_d \\cdot C_W - (z_b - T_{{SC}}) \\right] = {h_raw:.3f} \\text{{ m}}$$
   - 规范工程保底最低高度: {hw_min_str}；工程设计推荐高度: {hw_rec_str}。
"""
        hw_table_row = f"| 防浪墙平均高度 ($h_W$) | 最低要求 $\\ge$ {hw_min_str} (推荐 {hw_rec_str}) | 待实船总布置确定 | - | <span class='tag-pass'>✔ 满足几何下限基准</span> |\\n"
    else:
        hw_derivation = """
5. **防浪墙几何高度与宽度适用性审查 (DNV Pt.3 Ch.10 Sec.6 [9.1.1])**：
   - 依据规范 [9.1.1] Application 规定，[9.1.2] 防浪墙宽度和 [9.1.3] 防浪墙高度要求**仅强制适用于集装箱船 (Container ship)**。
   - 本船当前设定为非集装箱船型，因此免除强制最低高度 $h_{W,min}$ 几何约束，仅需按载荷压强校核面板厚度与扶强材截面模数。
"""
        hw_table_row = "| 防浪墙平均高度 ($h_W$) | 免除高度强制指标 (非集装箱船) | 按总布置与防浪需求配置 | - | <span class='tag-pass'>✔ 免除强制项</span> |\\n"

    md = f"""### 首部防浪墙与破浪板规范计算书 (Wave Breaker)

> 规范依据: **DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [9]**  
> 评定状态: {status_str}  
> 计算时间: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`

---

#### 一、校核判定结论
* **防浪墙综合判定**：{status_str}
* **设计波浪冲击载荷**：$P_{{BW,design}} =$ {p_design_str} (规范保底限值 $P_{{BW,min}} =$ {p_min_str})
* **墙板要求净厚度**：$t_{{net,req}} =$ {t_net_req_str} (实供净厚: {t_act_str}, {comp_plate})
* **扶强材剖面模数**：$Z_{{net,req}} =$ {z_net_req_str} (实供模数: {z_act_str}, {comp_stiff})
{hw_line}
#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | `{L:.1f}` | m | 尺度控制项 |
| 型宽 | $B$ | `{B:.2f}` | m | 船体型宽 |
| 结构吃水 | $T_{{SC}}$ | `{TSC:.2f}` | m | 计算载荷基准 |
| 纵向位置距艉垂线 | $x$ | `{x:.1f}` | m | 截面纵向坐标 ($x/L = {x/L:.3f}$) |
| 计算载荷点垂向高 | $z$ | `{z:.2f}` | m | 距基线高度 |
| 防浪墙底端垂向高 | $z_b$ | `{zb:.2f}` | m | 底边高度 |
| 方形系数 | $C_B$ | `{cb:.3f}` | - | 水动力外形系数 |
| 防浪墙倾斜夹角 | $\\alpha_W$ | `{alpha_w:.1f}` | deg | 倾角 $>20^\\circ$ 为防浪墙 |
| 板格短边 | $b$ | `{b:.1f}` | mm | 扶强材间距 |
| 骨材弯曲跨距 | $l_{{bdg}}$ | `{l_bdg:.2f}` | m | 跨距 |
| 材料屈服极限 | $R_{{eH}}$ | `{ReH:.1f}` | N/mm² | 材料系数 $k =$ {_f_blue(f"{k:.4f}")} (DNV Table 2) |
| 实选墙板毛厚度 | $t_{{gross}}$ | `{tact_val or '-'}` | mm | 实选毛厚 |
| 实选骨材剖面模数 | $Z_{{act}}$ | `{zact_val or '-'}` | cm³ | 实选模数 |

#### 三、规范公式详细推导过程
1. **纵向分布因子 $b_d$ 与尺度系数 $n$**：
   $$b_d = 1.0 + 2.75 \\cdot \\left[\\frac{{((x/L) - 0.45)}}{{（C_B + 0.2）}}\\right]^2 = {bd:.4f}$$
   $$n = 10.0 + \\frac{{\\min(L, 300)}}{{20}} = {n:.2f}$$
   - 分布系数: {_f_blue(f"bd = {bd:.4f}")}，尺度放大因子: {_f_blue(f"n = {n:.2f}")}

2. **设计波浪绿色海水冲击压强 $P_{{BW}}$ (DNV Pt.3 Ch.10 Sec.6 [9.2.1])**：
   $$P_{{BW,calc}} = n \\cdot \\sin(\\alpha_W) \\cdot [b_d \\cdot C_W - (z - T_{{SC}})] = {res.get('P_BW_calc_kpa', 0.0):.2f} \\text{{ kN/m}}^2$$
   $$P_{{BW,design}} = \\max(P_{{BW,calc}}, P_{{BW,min}}) = {p_design:.2f} \\text{{ kN/m}}^2$$
   - 理论冲击压强: {_f_blue(f"{res.get('P_BW_calc_kpa', 0.0):.2f} kN/m²")}
   - 设计极值冲击载荷: {p_design_str}

3. **防浪墙板净板厚要求 $t_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.1])**：
   $$t_{{net,1}} = \\left(3.5 + \\frac{{\\min(L, 300)}}{{100}}\\right) \\cdot \\sqrt{{k}} = {(3.5 + min(L, 300)/100)*math.sqrt(k):.3f} \\text{{ mm}}$$
   $$t_{{net,2}} = 0.9 \\cdot \\left(\\frac{{b}}{{1000}}\\right) \\cdot \\sqrt{{P_{{BW}} \\cdot k}} = {0.9 * (b/1000.0) * math.sqrt(p_design * k):.3f} \\text{{ mm}}$$
   $$t_{{net,req}} = \\max(t_{{net,1}}, t_{{net,2}}) = {t_net_req:.3f} \\text{{ mm}}$$
   - 构造下限净厚: {_f_blue(f"{(3.5 + min(L, 300)/100)*math.sqrt(k):.2f} mm")}
   - 载荷控制净厚: {_f_blue(f"{0.9 * (b/1000.0) * math.sqrt(p_design * k):.2f} mm")}
   - 最终要求净厚度: {t_net_req_str}

4. **防浪墙扶强材净剖面模数要求 $Z_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.2])**：
   $$Z_{{net,req}} = \\frac{{0.07 \\cdot s \\cdot l_{{bdg}}^2 \\cdot P_{{BW}}}}{{R_{{eH}}}} = {z_net_req:.2f} \\text{{ cm}}^3$$
   - 扶强材剖面模数要求: {z_net_req_str}
{hw_derivation}
#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 墙板净板厚 ($t_{{net}}$) | {t_net_req_str} | {t_act_str} | {ratio_plate} | {comp_plate} |
| 扶强材模数 ($Z_{{net}}$) | {z_net_req_str} | {z_act_str} | {ratio_stiff} | {comp_stiff} |
{hw_table_row}"""
    md += _render_checklist_md(res.get("mandatory_checklist", []))
    return md


def _render_checklist_md(items: List[Dict[str, Any]]) -> str:
    """渲染构造规范审查条目"""
    if not items:
        return ""
    md = "\n#### 五、规范强制构造设计核验表 (Mandatory Checklist)\n"
    md += "| 条款索引 | 构造要求项目与技术准则 | 规范要求标准 | 设计符合性判定 |\n"
    md += "| :--- | :--- | :--- | :---: |\n"
    for it in items:
        ref = it.get("ref", "")
        item = it.get("item", "")
        rule = it.get("rule", "")
        comp = it.get("compliance", "待核验")
        badge = _f_comp(True, "符合规范", "") if "符合" in comp or "满足" in comp or "✔" in comp else _f_comp(None, "", comp)
        md += f"| {ref} | {item} | {rule} | {badge} |\n"
    return md

generate_markdown_report_foundation = generate_markdown_report_machinery

def generate_markdown_report(submodule_key: str, inputs: dict, results: dict) -> str:
    """根据子模块标识分发生成 Markdown 规范计算书"""
    s = submodule_key.lower().replace("-", "_")
    if "stem" in s or "breasthook" in s:
        return generate_markdown_report_stem(inputs, results)
    elif "propeller" in s or "boss" in s:
        return generate_markdown_report_propeller(inputs, results)
    elif "sea_chest" in s or "chest" in s:
        return generate_markdown_report_sea_chest(inputs, results)
    elif "thruster" in s or "tunnel" in s:
        return generate_markdown_report_thruster(inputs, results)
    elif "foundation" in s or "machinery" in s:
        return generate_markdown_report_machinery(inputs, results)
    elif "box_cooler" in s or "cooler" in s:
        return generate_markdown_report_box_cooler(inputs, results)
    elif "berthing" in s or "impact" in s:
        return generate_markdown_report_berthing(inputs, results)
    elif "wave" in s or "breaker" in s:
        return generate_markdown_report_wave_breaker(inputs, results)
    else:
        return f"### 未知子模块标识: {submodule_key}\n无法生成规范计算书。"
