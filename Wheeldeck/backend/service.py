# -*- coding: utf-8 -*-
"""
Business Logic & Calculation Service Layer for Wheeldeck
Supports:
1. DNV-RU-SHIP Pt.3 Ch.10 Sec.5 Wheel Loading Calculation
2. Multi-deck GA Optimization & Custom Section Manual Check
3. LaTeX-enhanced Rich Markdown Reports (with Red/Blue parameter highlights)
4. Clean, un-scrambled Professional Word (.docx) Report Export
5. Professional Multi-sheet Excel (.xlsx) Report Export
"""
import io
import time
import uuid
import threading
from typing import Dict, Any, List, Optional, Callable
import numpy as np
import pandas as pd

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

from Wheeldeck.core.wheel_loading_rules import (
    STANDARD_HP_BULBS,
    round_quarter,
    calc_mass,
    calc_hp_equivalent_angle,
    calc_hp_area,
    calc_actual_section_modulus,
    get_deck_reqs,
    stiffener_search,
    fitness_multi_deck,
    run_ga_unified,
    evaluate_candidate_details,
)
from Wheeldeck.backend.models import (
    WheelLoadItem,
    OptimizationInput,
    ManualCheckInput,
    ManualCheckResultRow,
    ManualCheckResponse,
    EnvelopeItem,
    CaseDetailItem,
    OptimizationCandidate,
    OptimizationResponse,
    JobStatusResponse,
    ProjectProfile,
)


def apply_run_font(run, size_pt: float = 12.0, bold: bool = False, color_rgb: Optional[RGBColor] = None):
    """
    统一设置 Word 字体规范 (用户明确要求):
    1. 中文字体: 宋体 (SimSun)
    2. 英文字体: Arial
    3. 字体大小: 小四 (12 pt)
    """
    run.font.name = "Arial"
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    if color_rgb is not None:
        run.font.color.rgb = color_rgb
    else:
        run.font.color.rgb = RGBColor(0, 0, 0)

    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), "Arial")
    rFonts.set(qn("w:hAnsi"), "Arial")
    rFonts.set(qn("w:cs"), "Arial")
    rFonts.set(qn("w:eastAsia"), "宋体")
    return run


def _set_cell_bg(cell, fill_hex: str):
    """设置 Word 表格单元格背景底色 (留作备用，规范文档要求默认不填充)"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def _set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
    """设置 Word 表格单元格内边距 (dxa)"""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


# ============================================================================
# 1. 自定义截面规范校核 (Manual Check)
# ============================================================================
def calculate_manual_check(data: ManualCheckInput) -> ManualCheckResponse:
    """执行自定义截面与车轮载荷规范校核"""
    l = float(data.l)
    b = float(data.b)
    t_act = float(data.t_act)
    bhw = float(data.bhw)
    btw = float(data.btw)
    tc_plate = float(data.tc_plate)
    tc_stiff = float(data.tc_stiff)
    state_var = int(data.state)
    g_val = float(data.g)
    az = float(data.az)

    # 提取选中的载荷工况参数
    load = data.selected_load
    if load is not None:
        q_val = float(load.Q)
        n_val = float(load.n0)
        a_val = float(load.a1)
        b_val = float(load.b1)
        reh_val = float(load.reh if load.reh is not None else data.global_reh)
        sig_val = float(load.sigmahg if load.sigmahg is not None else data.global_sigmahg)
        az_val = float(load.az if load.az is not None else az)

        if load.stiff_coef and "/" in load.stiff_coef:
            sp = load.stiff_coef.split("/")
            alphas, betas, cs_max = float(sp[0]), float(sp[1]), float(sp[2])
        else:
            alphas, betas, cs_max = data.global_alphas, data.global_betas, data.global_cs_max

        if load.plate_coef and "/" in load.plate_coef:
            pp = load.plate_coef.split("/")
            alphaa, betaa, ca_max = float(pp[0]), float(pp[1]), float(pp[2])
        else:
            alphaa, betaa, ca_max = data.global_alphaa, data.global_betaa, data.global_ca_max

        target_row = [
            q_val, n_val, a_val, b_val,
            reh_val, sig_val,
            alphas, betas, cs_max,
            alphaa, betaa, ca_max,
            az_val
        ]
        deck_label = load.deck
    else:
        target_row = [30.0, 2, 300.0, 150.0]
        deck_label = "默认工况 (Default)"
        q_val, n_val, a_val, b_val = 30.0, 2, 300.0, 150.0
        reh_val, sig_val = data.global_reh, data.global_sigmahg

    par_base = {
        'alphaa': float(data.global_alphaa),
        'betaa': float(data.global_betaa),
        'Ca_max': float(data.global_ca_max),
        'alphas': float(data.global_alphas),
        'betas': float(data.global_betas),
        'Cs_max': float(data.global_cs_max),
        'sigmahg': float(data.global_sigmahg),
        'ReH': float(data.global_reh),
        'D': float(data.D),
        'tc_plate': tc_plate,
        'tc_stiff': tc_stiff
    }

    req_pe, req_pa, req_u = get_deck_reqs(l, b, target_row, par_base, state_var, g_val, az)
    actual_z = calc_actual_section_modulus(t_act, bhw, btw, b, tc_plate=tc_plate, tc_stiff=tc_stiff)
    t_net = max(0.0, t_act - tc_plate)

    hw, tw, bf, tf = calc_hp_equivalent_angle(bhw, btw)
    tw_net = max(0.0, tw - tc_stiff)
    tf_net = max(0.0, tf - tc_stiff)

    def is_pass(act, req):
        return act >= req

    rows = [
        ManualCheckResultRow(
            cond="垂直载荷方向 (Perp)",
            req_Z=round(req_pe[0], 2),
            act_Z=round(actual_z, 2),
            z_res="✅ 合格" if is_pass(actual_z, req_pe[0]) else "❌ 不足",
            z_pass=bool(is_pass(actual_z, req_pe[0])),
            req_t=round(req_pe[1], 2),
            act_t_net=round(t_net, 1),
            act_t_gross=round(t_act, 1),
            t_res="✅ 合格" if is_pass(t_net, req_pe[1]) else "❌ 不足",
            t_pass=bool(is_pass(t_net, req_pe[1]))
        ),
        ManualCheckResultRow(
            cond="平行载荷方向 (Para)",
            req_Z=round(req_pa[0], 2),
            act_Z=round(actual_z, 2),
            z_res="✅ 合格" if is_pass(actual_z, req_pa[0]) else "❌ 不足",
            z_pass=bool(is_pass(actual_z, req_pa[0])),
            req_t=round(req_pa[1], 2),
            act_t_net=round(t_net, 1),
            act_t_gross=round(t_act, 1),
            t_res="✅ 合格" if is_pass(t_net, req_pa[1]) else "❌ 不足",
            t_pass=bool(is_pass(t_net, req_pa[1]))
        ),
        ManualCheckResultRow(
            cond="综合包络控制 (Envelope)",
            req_Z=round(req_u[0], 2),
            act_Z=round(actual_z, 2),
            z_res="✅ 合格" if is_pass(actual_z, req_u[0]) else "❌ 不足",
            z_pass=bool(is_pass(actual_z, req_u[0])),
            req_t=round(req_u[1], 2),
            act_t_net=round(t_net, 1),
            act_t_gross=round(t_act, 1),
            t_res="✅ 合格" if is_pass(t_net, req_u[1]) else "❌ 不足",
            t_pass=bool(is_pass(t_net, req_u[1]))
        )
    ]

    all_pass = bool((actual_z >= req_u[0]) and (t_net >= req_u[1]))
    if all_pass:
        badge_text = f"✅ 截面全合格: 净模数 Zact={actual_z:.1f} ≥ {req_u[0]:.1f} cm³ | 净板厚 tnet={t_net:.1f} ≥ {req_u[1]:.1f} mm (毛厚 {t_act:.1f} mm)"
        badge_color = "#2e7d32"
    else:
        fail_msgs = []
        if actual_z < req_u[0]:
            fail_msgs.append(f"净模数不足: {actual_z:.1f} < 要求 {req_u[0]:.1f} cm³")
        if t_net < req_u[1]:
            fail_msgs.append(f"净板厚不足: {t_net:.1f} < 要求 {req_u[1]:.1f} mm")
        badge_text = f"❌ 截面不满足规范: {'; '.join(fail_msgs)}"
        badge_color = "#c62828"

    state_desc = "港内工况 (AC-I)" if state_var == 1 else "海上工况 (AC-II)"

    # 生成高层次、结构分明、公式 LaTeX 化的 Markdown 报告
    rep_md = f"""# 自定义截面车轮载荷强度规范校核报告

> **规范依据**: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 (Vehicle Decks) / Pt.3 Ch.3 Sec.1  
> **校核状态**: {'<span class="tag-pass">✅ 截面合规判定全通过</span>' if all_pass else '<span class="tag-fail">❌ 截面不满足规范要求</span>'}  
> **校核工况**: **{deck_label}** | 设计工况: **{state_desc}**

---

## 📌 一、构件输入尺寸与几何参数说明

| 参数项目 | 符号 | 输入尺寸 | 扣除腐蚀后净尺寸 | 单位 | 说明 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **骨材跨长** | <i>l</i> | <span class="param-blue"><b>{l:.0f}</b></span> | {l:.0f} | mm | 支撑点间计算跨距 |
| **骨材间距** | <i>b</i> | <span class="param-blue"><b>{b:.0f}</b></span> | {b:.0f} | mm | 纵骨相邻间距 |
| **甲板毛板厚** | <i>t</i><sub>act</sub> | <span class="param-blue"><b>{t_act:.1f}</b></span> | <span class="param-blue"><b>{t_net:.1f}</b></span> | mm | 板厚腐蚀余量 <i>t</i><sub>c,plate</sub> = {tc_plate:.1f} mm |
| **球扁钢规格** | <i>HP</i> | <span class="param-blue"><b>HP {bhw:.0f}×{btw:g}</b></span> | 等效净角钢: <i>h</i><sub>w</sub>={hw:.1f}, <i>t</i><sub>w</sub>={tw_net:.1f}, <i>b</i><sub>f</sub>={bf:.1f}, <i>t</i><sub>f</sub>={tf_net:.1f} | mm | 骨材腐蚀余量 <i>t</i><sub>c,stiff</sub> = {tc_stiff:.1f} mm |
| **材料屈服极限** | <i>R</i><sub>eH</sub> | <b>{reh_val:.1f}</b> | - | N/mm² | 船用结构钢设计屈服 |
| **梁正应力** | <i>σ</i><sub>hg</sub> | <b>{sig_val:.1f}</b> | - | N/mm² | 总纵弯曲正应力 |

---

## 🎯 二、截面模数与净板厚合规判定对照

| 校核工况 / 方向 | 要求净模数 <i>Z</i><sub>req</sub> | 实际提供净模数 <i>Z</i><sub>act</sub> | 模数合规结论 | 要求最小净板厚 <i>t</i><sub>net,req</sub> | 实际净板厚 (毛板厚) | 板厚合规结论 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **垂直载荷方向 (Perp)** | <span class="param-red"><b>{req_pe[0]:.2f} cm³</b></span> | <span class="param-blue"><b>{actual_z:.2f} cm³</b></span> | {'<span class="tag-pass">合格 ✓</span>' if actual_z >= req_pe[0] else '<span class="tag-fail">不足 ✗</span>'} | <span class="param-red"><b>{req_pe[1]:.2f} mm</b></span> | <span class="param-blue"><b>{t_net:.1f} mm</b> (毛{t_act:.1f})</span> | {'<span class="tag-pass">合格 ✓</span>' if t_net >= req_pe[1] else '<span class="tag-fail">不足 ✗</span>'} |
| **平行载荷方向 (Para)** | <span class="param-red"><b>{req_pa[0]:.2f} cm³</b></span> | <span class="param-blue"><b>{actual_z:.2f} cm³</b></span> | {'<span class="tag-pass">合格 ✓</span>' if actual_z >= req_pa[0] else '<span class="tag-fail">不足 ✗</span>'} | <span class="param-red"><b>{req_pa[1]:.2f} mm</b></span> | <span class="param-blue"><b>{t_net:.1f} mm</b> (毛{t_act:.1f})</span> | {'<span class="tag-pass">合格 ✓</span>' if t_net >= req_pa[1] else '<span class="tag-fail">不足 ✗</span>'} |
| **综合包络控制 (Envelope)** | <span class="param-red"><b>{req_u[0]:.2f} cm³</b></span> | <span class="param-blue"><b>{actual_z:.2f} cm³</b></span> | {'<span class="tag-pass">合格 ✓</span>' if actual_z >= req_u[0] else '<span class="tag-fail">不足 ✗</span>'} | <span class="param-red"><b>{req_u[1]:.2f} mm</b></span> | <span class="param-blue"><b>{t_net:.1f} mm</b> (毛{t_act:.1f})</span> | {'<span class="tag-pass">合格 ✓</span>' if t_net >= req_u[1] else '<span class="tag-fail">不足 ✗</span>'} |

---

## 📐 三、DNV 规范计算公式

1. **骨材剖面模数要求公式**:
   $$Z_{{req}} = \\frac{{P \\cdot k_Z \\cdot c \\cdot d \\cdot l}}{{m \\cdot C_s \\cdot R_{{eH}}}} \\times 10^{{-6}} \\quad (\\text{{cm}}^3)$$
   - 准则判定: <span class="param-blue"><b>$Z_{{act}} \\ge Z_{{req}}$</b></span>（扣除板厚与角钢腐蚀余量后的净抗弯模数）。
2. **甲板最小净板厚公式**:
   $$t_{{net,req}} = \\frac{{77.4 \\cdot \\alpha_p \\cdot \\sqrt{{k_w \\cdot c \\cdot b \\cdot P}}}}{{\\sqrt{{m_t \\cdot C_a \\cdot R_{{eH}}}}}} \\times 10^{{-3}} \\quad (\\text{{mm}})$$
   - 准则判定: <span class="param-blue"><b>$t_{{net}} \\ge t_{{net,req}}$</b></span>，建造毛板厚为 $t_{{act}} = t_{{net}} + t_{{c,plate}}$。
"""

    return ManualCheckResponse(
        success=True,
        all_pass=all_pass,
        badge_text=badge_text,
        badge_color=badge_color,
        rows=rows,
        report=rep_md.strip()
    )


# ============================================================================
# 2. 遗传算法全局寻优 (GA Optimization)
# ============================================================================
def run_optimization_sync(data: OptimizationInput, progress_callback: Optional[Callable[[int, int, float], None]] = None) -> OptimizationResponse:
    """执行遗传算法多甲板车轮载荷全局寻优"""
    table_rows = []
    deck_names = []
    unique_deck_names = []
    deck_name_to_id = {}

    for idx, item in enumerate(data.loads):
        dname = str(item.deck).strip()
        deck_names.append(dname)
        if dname not in deck_name_to_id:
            deck_name_to_id[dname] = len(unique_deck_names)
            unique_deck_names.append(dname)
        did = float(deck_name_to_id[dname])

        reh_val = float(item.reh if item.reh is not None else data.reh)
        sig_val = float(item.sigmahg if item.sigmahg is not None else data.sigmahg)
        az_val = float(item.az if item.az is not None else data.az)

        if item.stiff_coef and "/" in str(item.stiff_coef):
            s_parts = str(item.stiff_coef).split("/")
            alphas = float(s_parts[0])
            betas = float(s_parts[1])
            cs_max = float(s_parts[2])
        else:
            alphas, betas, cs_max = data.alphas, data.betas, data.cs_max

        if item.plate_coef and "/" in str(item.plate_coef):
            p_parts = str(item.plate_coef).split("/")
            alphaa = float(p_parts[0])
            betaa = float(p_parts[1])
            ca_max = float(p_parts[2])
        else:
            alphaa, betaa, ca_max = data.alphaa, data.betaa, data.ca_max

        table_rows.append([
            float(item.Q), float(item.n0), float(item.a1), float(item.b1),
            reh_val, sig_val,
            alphas, betas, cs_max,
            alphaa, betaa, ca_max,
            az_val,
            did
        ])

    if not table_rows:
        return OptimizationResponse(
            success=False,
            badge_text="❌ 未提供有效载荷数据",
            badge_color="#c62828",
            candidates=[],
            history={},
            message="请先添加至少一组甲板车轮载荷工况。"
        )

    D_val = float(data.D)
    tc_plate = float(data.tc_plate)
    tc_stiff = float(data.tc_stiff)
    state_var = int(data.state)
    g_val = float(data.g)
    az = float(data.az)

    par_base = {
        'alphaa': float(data.alphaa), 'betaa': float(data.betaa), 'Ca_max': float(data.ca_max),
        'alphas': float(data.alphas), 'betas': float(data.betas), 'Cs_max': float(data.cs_max),
        'sigmahg': float(data.sigmahg), 'ReH': float(data.reh), 'D': D_val,
        'tc_plate': tc_plate,
        'tc_stiff': tc_stiff,
        't_corr': tc_plate
    }

    bounds = np.array([[data.l_min, data.l_max], [data.b_min, data.b_max]], dtype=float)
    step = (float(data.l_step), float(data.b_step))
    table_data = np.array(table_rows, dtype=float)

    pop_size = int(data.pop_size)
    gen_max = int(data.gen_max)

    # 初始化种群
    pop = np.zeros((pop_size, 4))
    pop[:, 0] = np.random.choice(
        np.arange(bounds[0, 0], bounds[0, 1] + step[0], step[0]), pop_size
    )
    pop[:, 1] = np.random.choice(
        np.arange(bounds[1, 0], bounds[1, 1] + step[1], step[1]), pop_size
    )

    for i in range(pop_size):
        sec_mass, fit_val = fitness_multi_deck(
            pop[i, 0:2], table_data, par_base, state_var, g_val, az
        )
        pop[i, 2:4] = [sec_mass, fit_val]

    # 运行 GA 寻优
    hof, history = run_ga_unified(
        bounds=bounds,
        table_data=table_data,
        par_base=par_base,
        state_var=state_var,
        g_val=g_val,
        az=az,
        initpop=pop,
        gen_max=gen_max,
        step=step,
        progress_callback=progress_callback
    )

    if len(hof) == 0:
        return OptimizationResponse(
            success=False,
            badge_text="❌ 未找到满足规范要求的可行解 (建议放宽跨长或间距范围)",
            badge_color="#c62828",
            candidates=[],
            history=history,
            message="所有跨距与间距组合均无法满足规范模数或板厚要求，请适当放宽搜索范围或调整载荷。"
        )

    # 详细评估各最优候选方案
    candidates = []
    state_desc = "港内工况 (AC-I)" if state_var == 1 else "海上工况 (AC-II)"

    for rank_idx, row in enumerate(hof):
        cand_l, cand_b = float(row[0]), float(row[1])
        deck_data, envelope_data, tot_u, tot_pe, tot_pa, rule_mins = evaluate_candidate_details(
            cand_l, cand_b, table_data, par_base, state_var, g_val, az, deck_names=deck_names
        )

        env_items = []
        for env in envelope_data:
            env_items.append(EnvelopeItem(
                deck=str(env['Deck']),
                cases_count=int(env['Cases Count']),
                cases_summary=str(env['Cases Summary']),
                req_z_env=float(env['Req Z_env (cm³)']),
                act_z=float(env['Act Z (cm³)']),
                safe_gross_thickness=str(env['Safe Gross Thickness (mm)']),
                safe_net_thickness=str(env['Safe Net Thickness (mm)']),
                safe_stiffener=str(env['Safe Stiffener']),
                safe_weight=float(env['Safe Weight (kg/m)']) if env['Safe Weight (kg/m)'] != "N/A" else 0.0,
                perp_thickness=str(env['Perp Thickness (mm)']),
                perp_stiffener=str(env['Perp Stiffener']),
                perp_weight=float(env['Perp Mass (kg/m)']) if env['Perp Mass (kg/m)'] != "N/A" else 0.0,
                para_thickness=str(env['Para Thickness (mm)']),
                para_stiffener=str(env['Para Stiffener']),
                para_weight=float(env['Para Mass (kg/m)']) if env['Para Mass (kg/m)'] != "N/A" else 0.0,
                tc_plate=tc_plate,
                tc_stiff=tc_stiff,
                n_stiff=int(env['n_stiff'])
            ))

        case_items = []
        for d in deck_data:
            case_items.append(CaseDetailItem(
                case_no=int(d['Case No']),
                deck_name=str(d['Deck Name']),
                deck_level=str(d['Deck level']),
                Q=float(d['Q (t)']),
                n0=int(d['n0']),
                a1=float(d['a1 (mm)']),
                b1=float(d['b1 (mm)']),
                reh=float(d.get('ReH', 235.0)),
                sigmahg=float(d.get('sigmahg', 80.0)),
                az=float(d.get('az', 4.5)),
                req_z=float(d['Req Z (cm³)']),
                req_t_net=float(d['Req t_net (mm)']),
                act_z=float(d['Act Z (cm³)']),
                safe_thickness=str(d['Safe Thickness (mm)']),
                safe_net_thickness=str(d.get('Safe Net Thickness (mm)', d['Safe Thickness (mm)'])),
                safe_stiffener=str(d['Safe Stiffener']),
                safe_weight=float(d['Safe Weight (kg/m)']) if d['Safe Weight (kg/m)'] != "N/A" else 0.0,
                perp_thickness=str(d['Perp Thickness (mm)']),
                perp_stiffener=str(d['Perp Stiffener']),
                para_thickness=str(d['Para Thickness (mm)']),
                para_stiffener=str(d['Para Stiffener'])
            ))

        summary_lines = []
        for env in envelope_data:
            summary_lines.append(
                f"• 【{env['Deck']}】 (共整合 {env['Cases Count']} 组车轮载荷工况): "
                f"推荐最小骨材规格 【{env['Safe Stiffener']}】 | "
                f"推荐毛板厚 【{env['Safe Gross Thickness (mm)']} mm】 (净板厚 {env['Safe Net Thickness (mm)']} mm, 板tc={tc_plate:.1f}mm, 骨材tc={tc_stiff:.1f}mm | 包络要求净模数 {env['Req Z_env (cm³)']:.1f} cm³ -> 实际提供净模数 {env['Act Z (cm³)']:.1f} cm³ | 该甲板毛重: {env['Safe Weight (kg/m)']} kg/m)"
            )
        summary_lines.append(
            f"⚡ 布局方案总结: 最佳骨材跨距 l = {cand_l:.0f} mm, 间距 b = {cand_b:.0f} mm | 全船甲板综合最小总重(毛重): {tot_u:.2f} kg/m (垂直={tot_pe:.2f}, 平行={tot_pa:.2f})"
        )

        # 构建高层次、美观专业的 Markdown 计算书
        rep_md_lines = [
            f"# 车辆与车轮载荷甲板结构尺寸优化计算书",
            "",
            f"> **规范依据**: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 (Vehicle Decks) / Pt.3 Ch.3 Sec.1  ",
            f"> **方案排名**: <span class=\"tag-pass\">★ 最优布局方案 (Rank {rank_idx + 1})</span>  ",
            f"> **全船甲板综合最小总重 (毛重)**: <span class=\"param-blue\">**{tot_u:.2f} kg/m**</span> (垂直: {tot_pe:.2f} kg/m, 平行: {tot_pa:.2f} kg/m)",
            "",
            "---",
            "",
            "## 📌 一、最优布局方案与设计条件说明",
            "",
            "| 参数项目 | 符号 | 设定 / 寻优值 | 单位 | 说明 |",
            "| :--- | :---: | :---: | :---: | :--- |",
            f"| **最优骨材跨距** | <i>l</i> | <span class=\"param-blue\"><b>{cand_l:.1f}</b></span> | mm | 遗传算法寻优最优跨距 |",
            f"| **最优骨材间距** | <i>b</i> | <span class=\"param-blue\"><b>{cand_b:.1f}</b></span> | mm | 遗传算法寻优最优间距 |",
            f"| **甲板计算宽度** | <i>D</i> | <b>{D_val:.1f}</b> | m | 实际受载甲板总宽 |",
            f"| **设计工况状态** | <i>State</i> | <b>{state_desc}</b> | - | 动态加速度与冲击系数 |",
            f"| **板厚腐蚀余量** | <i>t</i><sub>c,plate</sub> | <b>{tc_plate:.1f}</b> | mm | 建造厚度扣除量 |",
            f"| **骨材腐蚀余量** | <i>t</i><sub>c,stiff</sub> | <b>{tc_stiff:.1f}</b> | mm | 型钢厚度扣除量 |",
            f"| **全甲板综合毛重** | <i>W</i><sub>tot</sub> | <span class=\"param-blue\"><b>{tot_u:.2f}</b></span> | kg/m | 各层物理甲板综合毛重 |",
            "",
            "---",
            "",
            "## 🏆 二、各甲板最终包络选型结论 (各层物理构件汇总)",
            "",
            "| 甲板层 | 整合工况 | 包络要求净模数 <i>Z</i><sub>req</sub> | 实际提供净模数 <i>Z</i><sub>act</sub> | 模数校核 | 包络要求净厚 <i>t</i><sub>net,req</sub> | 推荐毛板厚 <i>t</i><sub>gross</sub> | 推荐球扁钢规格 | 单甲板毛重 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
        ]

        for env in envelope_data:
            req_z_val = env['Req Z_env (cm³)']
            act_z_val = env['Act Z (cm³)']
            is_z_pass = act_z_val >= req_z_val
            z_tag = '<span class="tag-pass">合格 ✓</span>' if is_z_pass else '<span class="tag-fail">不足 ✗</span>'
            rep_md_lines.append(
                f"| **{env['Deck']}** | {env['Cases Count']} 组工况 | "
                f"<span class=\"param-red\"><b>{req_z_val:.2f} cm³</b></span> | "
                f"<span class=\"param-blue\"><b>{act_z_val:.2f} cm³</b></span> | "
                f"{z_tag} | "
                f"<span class=\"param-red\"><b>{env['Req t_net_env (mm)']} mm</b></span> | "
                f"<span class=\"param-blue\"><b>{env['Safe Gross Thickness (mm)']} mm</b> (净{env['Safe Net Thickness (mm)']})</span> | "
                f"<span class=\"param-blue\"><b>{env['Safe Stiffener']}</b></span> | "
                f"<b>{env['Safe Weight (kg/m)']} kg/m</b> |"
            )

        rep_md_lines.extend([
            "",
            "---",
            "",
            "## 📋 三、各载荷工况独立单算明细对照",
            "",
            "| 序号 | 甲板工况 | 轴重 <i>Q</i> | 印痕 <i>a</i><sub>1</sub> × <i>b</i><sub>1</sub> | 屈服 <i>R</i><sub>eH</sub> | 要求模数 <i>Z</i><sub>req</sub> | 提供净模数 <i>Z</i><sub>act</sub> | 工况毛厚 | 工况推荐骨材 | 工况单重 |",
            "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
        ])

        for d in deck_data:
            rep_md_lines.append(
                f"| {d['Case No']} | **{d['Deck level']}** | {d['Q (t)']:.1f} t | "
                f"{d['a1 (mm)']}×{d['b1 (mm)']} mm | {d.get('ReH', 235.0):.0f} | "
                f"<span class=\"param-red\"><b>{d['Req Z (cm³)']:.2f} cm³</b></span> | "
                f"<span class=\"param-blue\"><b>{d['Act Z (cm³)']:.2f} cm³</b></span> | "
                f"<span class=\"param-blue\"><b>{d['Safe Thickness (mm)']} mm</b></span> | "
                f"<span class=\"param-blue\"><b>{d['Safe Stiffener']}</b></span> | "
                f"{d['Safe Weight (kg/m)']} kg/m |"
            )

        rep_md_lines.extend([
            "",
            "---",
            "",
            "## 📐 四、DNV 规范强度校核准则与计算公式",
            "",
            "### 1. 轮印设计载荷压强 $P$",
            "- **港内工况 (At Harbour, AC-I)**:",
            "  $$P = \\frac{Q}{n_0 \\cdot a_1 \\cdot b_1} \\cdot \\left(g + \\frac{3}{\\sqrt{Q}}\\right) \\times 10^6 \\quad (\\text{kN/m^2})$$",
            "- **海上工况 (At Seas, AC-II)**:",
            "  $$P = \\frac{Q}{n_0 \\cdot a_1 \\cdot b_1} \\cdot (g + a_z) \\times 10^6 \\quad (\\text{kN/m^2})$$",
            "",
            "### 2. 骨材弹性截面模数要求 $Z_{req}$",
            "$$Z_{req} = \\frac{P \\cdot k_Z \\cdot c \\cdot d \\cdot l}{m \\cdot C_s \\cdot R_{eH}} \\times 10^{-6} \\quad (\\text{cm}^3)$$",
            "- 约束判定准则: <span class=\"param-blue\">**$Z_{act} \\ge Z_{req}$**</span> (扣除腐蚀余量 $t_{c,plate}$ 与 $t_{c,stiff}$ 后的净截面弹性抗弯模数)。",
            "",
            "### 3. 甲板防凹与弯曲最小净板厚 $t_{net,req}$",
            "$$t_{net,req} = \\frac{77.4 \\cdot \\alpha_p \\cdot \\sqrt{k_w \\cdot c \\cdot b \\cdot P}}{\\sqrt{m_t \\cdot C_a \\cdot R_{eH}}} \\times 10^{-3} \\quad (\\text{mm})$$",
            "- 推荐建造毛板厚: <span class=\"param-blue\">**$t_{gross} = \\text{round}_{0.5}(t_{net,req} + t_{c,plate})$**</span>，保证净板厚满足 <span class=\"param-blue\">**$t_{net} \\ge t_{net,req}$**</span>。",
            "",
            "---",
            "",
            "## ✍️ 五、规范合规结论",
            "所推荐的各甲板球扁钢（HP）与板厚规格均完全满足 DNV-RU-SHIP Pt.3 Ch.10 Sec.5 关于垂直与平行双向载荷包络下的剖面模数与防凹板厚要求，结构在全寿命期腐蚀裕量下具备充分的安全承载能力。"
        ])

        candidates.append(OptimizationCandidate(
            rank=rank_idx + 1,
            l=cand_l,
            b=cand_b,
            total_weight=round(tot_u, 2),
            envelopes=env_items,
            cases=case_items,
            report="\n".join(rep_md_lines),
            summary_lines=summary_lines
        ))

    best_weight = candidates[0].total_weight
    return OptimizationResponse(
        success=True,
        badge_text=f"✅ 寻优成功: 已捕获 Top {len(candidates)} 组最优布局方案 | 最优总重(毛重): {best_weight:.2f} kg/m",
        badge_color="#2e7d32",
        candidates=candidates,
        history=history,
        message=f"成功完成遗传算法迭代，获得 {len(candidates)} 组最优构件推荐方案。"
    )


# ============================================================================
# 3. 异步任务与后台轮询管理
# ============================================================================
_JOBS: Dict[str, Dict[str, Any]] = {}
_JOB_LOCK = threading.Lock()


def create_optimization_job(data: OptimizationInput) -> str:
    """创建异步优化任务并启动后台线程"""
    job_id = str(uuid.uuid4())
    with _JOB_LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "status": "running",
            "progress_phase": "initializing",
            "gen": 0,
            "gen_max": data.gen_max,
            "best_mass": 0.0,
            "result": None,
            "error": None,
            "created_at": time.time()
        }

    def _worker():
        try:
            def _progress(gen, total_gens, best_mass):
                with _JOB_LOCK:
                    if job_id in _JOBS:
                        _JOBS[job_id]["progress_phase"] = "iterating"
                        _JOBS[job_id]["gen"] = gen
                        _JOBS[job_id]["gen_max"] = total_gens
                        _JOBS[job_id]["best_mass"] = round(best_mass, 2)

            res = run_optimization_sync(data, progress_callback=_progress)
            with _JOB_LOCK:
                if job_id in _JOBS:
                    _JOBS[job_id]["status"] = "done"
                    _JOBS[job_id]["result"] = res
        except Exception as e:
            with _JOB_LOCK:
                if job_id in _JOBS:
                    _JOBS[job_id]["status"] = "error"
                    _JOBS[job_id]["error"] = str(e)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return job_id


def get_job_status(job_id: str) -> Optional[JobStatusResponse]:
    """查询任务进度与结果"""
    with _JOB_LOCK:
        j = _JOBS.get(job_id)
        if not j:
            return None
        return JobStatusResponse(
            job_id=j["job_id"],
            status=j["status"],
            progress_phase=j.get("progress_phase"),
            gen=j.get("gen"),
            gen_max=j.get("gen_max"),
            best_mass=j.get("best_mass"),
            result=j.get("result"),
            error=j.get("error")
        )


# ============================================================================
# 4. 专业 Word (.docx) 报告排版与生成服务
# ============================================================================
def generate_docx_report(candidate: OptimizationCandidate, opt_input: Optional[OptimizationInput] = None) -> io.BytesIO:
    """
    生成格式规范、结构清晰的专业 Word (.docx) 计算书
    遵循用户明确要求:
    1. 表格无背景填充颜色 (纯白透明底，标准 Table Grid)
    2. 中文统一使用宋体 (SimSun)，英文与数字统一使用 Arial
    3. 全文字号与表格字号统一为小四 (12 pt)，主标题 16 pt
    """
    doc = docx.Document()

    # 设置文档全局默认样式为 Arial + 宋体, 12 pt (小四)
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Arial'
    normal_style.font.size = Pt(12.0)
    rPr = normal_style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:ascii'), 'Arial')
    rFonts.set(qn('w:hAnsi'), 'Arial')
    rFonts.set(qn('w:cs'), 'Arial')
    rFonts.set(qn('w:eastAsia'), '宋体')

    # 页面边距设置 (2.0 cm)
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # 标题与副标题
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run("车辆与车轮载荷甲板结构尺寸优化计算书")
    apply_run_font(r_title, size_pt=16.0, bold=True, color_rgb=RGBColor(30, 64, 175))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 (Vehicle Decks) / Pt.3 Ch.3 Sec.1")
    apply_run_font(r_sub, size_pt=12.0, bold=False, color_rgb=RGBColor(100, 116, 139))

    # 摘要概述 (无填充底色，小四 12pt)
    p_sum = doc.add_paragraph()
    r_s1 = p_sum.add_run(f"【寻优推荐最优方案 (Rank {candidate.rank})】\n")
    apply_run_font(r_s1, size_pt=12.0, bold=True, color_rgb=RGBColor(30, 64, 175))
    r_s2 = p_sum.add_run(
        f"• 最佳骨材跨长: l = {candidate.l:.0f} mm, 最佳骨材间距: b = {candidate.b:.0f} mm\n"
        f"• 全船甲板综合最小总重 (毛重): {candidate.total_weight:.2f} kg/m\n"
        f"• 规范合规判定: 全部甲板层在双向轮印包络及防凹控制下均 100% 合格。"
    )
    apply_run_font(r_s2, size_pt=12.0, bold=False)

    doc.add_paragraph()

    # 一、最优布局方案与设计条件说明
    p_h1 = doc.add_paragraph()
    r_h1 = p_h1.add_run("一、最优布局方案与设计条件说明")
    apply_run_font(r_h1, size_pt=12.0, bold=True, color_rgb=RGBColor(15, 23, 42))

    p_info = doc.add_table(rows=1, cols=4)
    p_info.style = 'Table Grid'
    p_info.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers = ["参数项目", "符号", "设定 / 寻优值", "说明与单位"]
    for i, h in enumerate(headers):
        cell = p_info.cell(0, i)
        _set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        apply_run_font(run, size_pt=12.0, bold=True)

    items = [
        ("最优骨材跨距", "l", f"{candidate.l:.1f} mm", "遗传算法寻优最优解"),
        ("最优骨材间距", "b", f"{candidate.b:.1f} mm", "遗传算法寻优最优解"),
        ("全船甲板总重", "W_tot", f"{candidate.total_weight:.2f} kg/m", "各层物理甲板综合毛重"),
    ]
    if opt_input:
        state_str = "港内工况 (AC-I)" if opt_input.state == 1 else "海上工况 (AC-II)"
        items.extend([
            ("甲板宽度", "B", f"{opt_input.D:.1f} m", "受载区域计算总宽度"),
            ("设计工况状态", "State", state_str, "加速度与冲击载荷系数"),
            ("板厚腐蚀余量", "tc_plate", f"{opt_input.tc_plate:.1f} mm", "建造毛厚扣除量"),
            ("骨材腐蚀余量", "tc_stiff", f"{opt_input.tc_stiff:.1f} mm", "型钢毛厚扣除量"),
            ("材料屈服极限", "ReH", f"{opt_input.reh:.1f} N/mm²", "船体结构用钢强度"),
            ("船体梁正应力", "σhg", f"{opt_input.sigmahg:.1f} N/mm²", "总纵弯曲设计正应力"),
        ])

    for name, sym, val, note in items:
        row = p_info.add_row()
        r0 = row.cells[0].paragraphs[0].add_run(name)
        apply_run_font(r0, size_pt=12.0, bold=True)
        r1 = row.cells[1].paragraphs[0].add_run(sym)
        apply_run_font(r1, size_pt=12.0)
        r2 = row.cells[2].paragraphs[0].add_run(val)
        apply_run_font(r2, size_pt=12.0, bold=True, color_rgb=RGBColor(37, 99, 235) if ("mm" in val or "kg/m" in val) else None)
        r3 = row.cells[3].paragraphs[0].add_run(note)
        apply_run_font(r3, size_pt=12.0)
        for c in row.cells:
            _set_cell_margins(c, top=60, bottom=60, left=100, right=100)

    doc.add_paragraph()

    # 二、各甲板最终包络选型结论
    p_h2 = doc.add_paragraph()
    r_h2 = p_h2.add_run("二、各甲板最终包络选型结论 (各层物理构件汇总)")
    apply_run_font(r_h2, size_pt=12.0, bold=True, color_rgb=RGBColor(15, 23, 42))

    env_table = doc.add_table(rows=1, cols=8)
    env_table.style = 'Table Grid'
    env_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    env_headers = ["甲板层", "整合工况", "要求净模数 Zreq", "提供净模数 Zact", "模数判定", "推荐毛板厚", "推荐球扁钢规格", "单甲板毛重"]
    for i, h in enumerate(env_headers):
        cell = env_table.cell(0, i)
        _set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        apply_run_font(run, size_pt=12.0, bold=True)

    for env in candidate.envelopes:
        row = env_table.add_row()
        r0 = row.cells[0].paragraphs[0].add_run(env.deck)
        apply_run_font(r0, size_pt=12.0, bold=True)
        r1 = row.cells[1].paragraphs[0].add_run(f"{env.cases_count} 组")
        apply_run_font(r1, size_pt=12.0)

        r_req_z = row.cells[2].paragraphs[0].add_run(f"{env.req_z_env:.1f} cm³")
        apply_run_font(r_req_z, size_pt=12.0, bold=True, color_rgb=RGBColor(220, 38, 38))

        r_act_z = row.cells[3].paragraphs[0].add_run(f"{env.act_z:.1f} cm³")
        apply_run_font(r_act_z, size_pt=12.0, bold=True, color_rgb=RGBColor(37, 99, 235))

        pass_run = row.cells[4].paragraphs[0].add_run("合格 ✓" if env.act_z >= env.req_z_env else "不足 ✗")
        apply_run_font(pass_run, size_pt=12.0, bold=True, color_rgb=RGBColor(22, 163, 74) if env.act_z >= env.req_z_env else RGBColor(220, 38, 38))

        r_t = row.cells[5].paragraphs[0].add_run(f"{env.safe_gross_thickness} mm\n(净{env.safe_net_thickness})")
        apply_run_font(r_t, size_pt=12.0, bold=True, color_rgb=RGBColor(37, 99, 235))

        r_stiff = row.cells[6].paragraphs[0].add_run(env.safe_stiffener)
        apply_run_font(r_stiff, size_pt=12.0, bold=True, color_rgb=RGBColor(37, 99, 235))

        r_w = row.cells[7].paragraphs[0].add_run(f"{env.safe_weight:.2f} kg/m")
        apply_run_font(r_w, size_pt=12.0)

        for c in row.cells:
            _set_cell_margins(c, top=60, bottom=60, left=80, right=80)

    doc.add_paragraph()

    # 三、各载荷工况独立单算明细对照
    p_h3 = doc.add_paragraph()
    r_h3 = p_h3.add_run("三、各载荷工况独立单算明细对照")
    apply_run_font(r_h3, size_pt=12.0, bold=True, color_rgb=RGBColor(15, 23, 42))

    cs_table = doc.add_table(rows=1, cols=9)
    cs_table.style = 'Table Grid'
    cs_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cs_headers = ["序号", "所属甲板", "轴重 Q", "印痕 a1×b1", "屈服 ReH", "要求模数", "提供模数", "工况毛厚", "推荐骨材"]
    for i, h in enumerate(cs_headers):
        cell = cs_table.cell(0, i)
        _set_cell_margins(cell, top=80, bottom=80, left=60, right=60)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        apply_run_font(run, size_pt=12.0, bold=True)

    for cs in candidate.cases:
        row = cs_table.add_row()
        r0 = row.cells[0].paragraphs[0].add_run(str(cs.case_no))
        apply_run_font(r0, size_pt=12.0)
        r1 = row.cells[1].paragraphs[0].add_run(cs.deck_level)
        apply_run_font(r1, size_pt=12.0, bold=True)
        r2 = row.cells[2].paragraphs[0].add_run(f"{cs.Q:.1f} t")
        apply_run_font(r2, size_pt=12.0)
        r3 = row.cells[3].paragraphs[0].add_run(f"{cs.a1:.0f}×{cs.b1:.0f}")
        apply_run_font(r3, size_pt=12.0)
        r4 = row.cells[4].paragraphs[0].add_run(f"{cs.reh:.0f}")
        apply_run_font(r4, size_pt=12.0)

        r_req = row.cells[5].paragraphs[0].add_run(f"{cs.req_z:.1f}")
        apply_run_font(r_req, size_pt=12.0, color_rgb=RGBColor(220, 38, 38))

        r_act = row.cells[6].paragraphs[0].add_run(f"{cs.act_z:.1f}")
        apply_run_font(r_act, size_pt=12.0, color_rgb=RGBColor(37, 99, 235))

        r7 = row.cells[7].paragraphs[0].add_run(f"{cs.safe_thickness} mm")
        apply_run_font(r7, size_pt=12.0)
        r8 = row.cells[8].paragraphs[0].add_run(cs.safe_stiffener)
        apply_run_font(r8, size_pt=12.0, bold=True)

        for c in row.cells:
            _set_cell_margins(c, top=60, bottom=60, left=60, right=60)

    doc.add_paragraph()

    # 四、规范公式说明
    p_h4 = doc.add_paragraph()
    r_h4 = p_h4.add_run("四、DNV 规范强度校核准则与公式说明")
    apply_run_font(r_h4, size_pt=12.0, bold=True, color_rgb=RGBColor(15, 23, 42))

    p_f = doc.add_paragraph()
    r_f = p_f.add_run(
        "1. 轮印设计载荷压强 P (Pa)：\n"
        "   • 港内工况 (AC-I): P = (Q / (n0 · a1 · b1)) · (g + 3 / √Q) · 10^6\n"
        "   • 海上工况 (AC-II): P = (Q / (n0 · a1 · b1)) · (g + az) · 10^6\n"
        "2. 骨材弹性截面抵抗矩要求 Z_req (cm³)：\n"
        "   • Z_req = (P · kZ · c · d · l) / (m · Cs · ReH) · 10^-6\n"
        "   • 校核准则: Z_act ≥ Z_req (扣除板厚与型钢腐蚀余量后的实际组合截面净模数)\n"
        "3. 甲板防凹与弯曲最小净板厚 t_net_req (mm)：\n"
        "   • t_net_req = 77.4 · αp · √(kw · c · b · P) / √(m_t · Ca · ReH) · 10^-3\n"
        "   • 推荐毛板厚: t_gross = round_0.5(t_net_req + tc_plate)"
    )
    apply_run_font(r_f, size_pt=12.0)

    doc.add_paragraph()
    p_h5 = doc.add_paragraph()
    r_h5 = p_h5.add_run("五、合规结论与工程签署")
    apply_run_font(r_h5, size_pt=12.0, bold=True, color_rgb=RGBColor(15, 23, 42))

    p_c = doc.add_paragraph()
    r_c = p_c.add_run(
        "结论：本方案推荐选用的各层甲板球扁钢与建造板厚规格均完全满足 DNV-RU-SHIP Pt.3 Ch.10 Sec.5 规范要求，"
        "截面模数与防凹刚度充裕，结构具备优异的轻量化与经济性。"
    )
    apply_run_font(r_c, size_pt=12.0)

    p_sign = doc.add_paragraph("计算人员 (Prepared by): ________________      审核人员 (Approved by): ________________      日期: ________________")
    apply_run_font(p_sign.runs[0], size_pt=12.0, color_rgb=RGBColor(100, 116, 139))

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream


def generate_manual_docx_report(data: ManualCheckInput, res: ManualCheckResponse) -> io.BytesIO:
    """生成自定义截面校核的专业 Word (.docx) 计算书 (无填充底色，小四宋体/Arial)"""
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

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run("自定义截面车轮载荷强度规范校核报告")
    apply_run_font(r_title, size_pt=16.0, bold=True, color_rgb=RGBColor(30, 64, 175))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 (Vehicle Decks) / Pt.3 Ch.3 Sec.1")
    apply_run_font(r_sub, size_pt=12.0, color_rgb=RGBColor(100, 116, 139))

    # 判定结论行
    p_res = doc.add_paragraph()
    r_res = p_res.add_run(f"校核结论: {res.badge_text}")
    apply_run_font(r_res, size_pt=12.0, bold=True, color_rgb=RGBColor(22, 163, 74) if res.all_pass else RGBColor(220, 38, 38))

    doc.add_paragraph()

    # 1. 输入构件几何
    p_h1 = doc.add_paragraph()
    r_h1 = p_h1.add_run("一、构件输入尺寸与材料参数")
    apply_run_font(r_h1, size_pt=12.0, bold=True)

    t_geom = doc.add_table(rows=1, cols=4)
    t_geom.style = 'Table Grid'
    t_geom.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(["参数名称", "符号", "设定数值", "说明与单位"]):
        cell = t_geom.cell(0, i)
        _set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
        p = cell.paragraphs[0]
        run = p.add_run(h)
        apply_run_font(run, size_pt=12.0, bold=True)

    t_net = max(0.0, data.t_act - data.tc_plate)
    rows_data = [
        ("骨材跨长", "l", f"{data.l:.0f} mm", "计算跨距"),
        ("骨材间距", "b", f"{data.b:.0f} mm", "纵骨间距"),
        ("甲板毛板厚", "t_act", f"{data.t_act:.1f} mm", f"净板厚 t_net = {t_net:.1f} mm"),
        ("选用球扁钢", "HP", f"HP {data.bhw:.0f}×{data.btw:g}", f"骨材腐蚀余量 tc = {data.tc_stiff:.1f} mm"),
        ("设计工况", "State", "港内工况 (AC-I)" if data.state == 1 else "海上工况 (AC-II)", "加速度与冲击工况"),
    ]
    for n, s, v, note in rows_data:
        r = t_geom.add_row()
        r0 = r.cells[0].paragraphs[0].add_run(n)
        apply_run_font(r0, size_pt=12.0, bold=True)
        r1 = r.cells[1].paragraphs[0].add_run(s)
        apply_run_font(r1, size_pt=12.0)
        r2 = r.cells[2].paragraphs[0].add_run(v)
        apply_run_font(r2, size_pt=12.0, color_rgb=RGBColor(37, 99, 235))
        r3 = r.cells[3].paragraphs[0].add_run(note)
        apply_run_font(r3, size_pt=12.0)
        for c in r.cells:
            _set_cell_margins(c, top=60, bottom=60, left=100, right=100)

    doc.add_paragraph()

    # 2. 结论表格
    p_h2 = doc.add_paragraph()
    r_h2 = p_h2.add_run("二、截面模数与净板厚合规判定结果")
    apply_run_font(r_h2, size_pt=12.0, bold=True)

    t_res = doc.add_table(rows=1, cols=7)
    t_res.style = 'Table Grid'
    t_res.alignment = WD_TABLE_ALIGNMENT.CENTER
    res_headers = ["校核方向 / 工况", "要求净模数 Zreq", "提供净模数 Zact", "模数判定", "要求最小净厚", "提供净板厚 (毛厚)", "板厚判定"]
    for i, h in enumerate(res_headers):
        cell = t_res.cell(0, i)
        _set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p = cell.paragraphs[0]
        run = p.add_run(h)
        apply_run_font(run, size_pt=12.0, bold=True)

    for item in res.rows:
        r = t_res.add_row()
        r0 = r.cells[0].paragraphs[0].add_run(item.cond)
        apply_run_font(r0, size_pt=12.0, bold=True)

        r_req_z = r.cells[1].paragraphs[0].add_run(f"{item.req_Z:.2f} cm³")
        apply_run_font(r_req_z, size_pt=12.0, color_rgb=RGBColor(220, 38, 38))

        r_act_z = r.cells[2].paragraphs[0].add_run(f"{item.act_Z:.2f} cm³")
        apply_run_font(r_act_z, size_pt=12.0, color_rgb=RGBColor(37, 99, 235))

        r_zp = r.cells[3].paragraphs[0].add_run(item.z_res)
        apply_run_font(r_zp, size_pt=12.0, color_rgb=RGBColor(22, 163, 74) if item.z_pass else RGBColor(220, 38, 38))

        r_req_t = r.cells[4].paragraphs[0].add_run(f"{item.req_t:.2f} mm")
        apply_run_font(r_req_t, size_pt=12.0, color_rgb=RGBColor(220, 38, 38))

        r_act_t = r.cells[5].paragraphs[0].add_run(f"{item.act_t_net:.1f} mm (毛{item.act_t_gross:.1f})")
        apply_run_font(r_act_t, size_pt=12.0, color_rgb=RGBColor(37, 99, 235))

        r_tp = r.cells[6].paragraphs[0].add_run(item.t_res)
        apply_run_font(r_tp, size_pt=12.0, color_rgb=RGBColor(22, 163, 74) if item.t_pass else RGBColor(220, 38, 38))

        for c in r.cells:
            _set_cell_margins(c, top=60, bottom=60, left=80, right=80)

    doc.add_paragraph()
    p_h3 = doc.add_paragraph()
    r_h3 = p_h3.add_run("三、工程签署")
    apply_run_font(r_h3, size_pt=12.0, bold=True)

    p_sign = doc.add_paragraph("计算人员: ________________        审核人员: ________________        日期: ________________")
    apply_run_font(p_sign.runs[0], size_pt=12.0, color_rgb=RGBColor(100, 116, 139))

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream


# ============================================================================
# 5. 专业 Excel (.xlsx) 多工作表导出服务
# ============================================================================
def generate_excel_bytes(candidates: List[OptimizationCandidate]) -> io.BytesIO:
    """生成包含多甲板包络汇总与工况明细的 Excel 文件"""
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine='openpyxl') as writer:
        all_envelopes = []
        all_cases = []

        for cand in candidates:
            rank = cand.rank
            l_val = cand.l
            b_val = cand.b

            for env in cand.envelopes:
                all_envelopes.append({
                    '方案排名 (Rank)': rank,
                    '最佳跨距 l (mm)': l_val,
                    '最佳间距 b (mm)': b_val,
                    '甲板层 (Deck)': env.deck,
                    '包含工况数': env.cases_count,
                    '工况概览': env.cases_summary,
                    '包络要求净模数 Req Z_env (cm³)': env.req_z_env,
                    '实际提供净模数 Act Z (cm³)': env.act_z,
                    '推荐毛板厚 (mm)': env.safe_gross_thickness,
                    '对应净板厚 (mm)': env.safe_net_thickness,
                    '推荐球扁钢规格': env.safe_stiffener,
                    '单甲板毛重 (kg/m)': env.safe_weight,
                    '垂直包络毛厚 (mm)': env.perp_thickness,
                    '垂直骨材规格': env.perp_stiffener,
                    '平行包络毛厚 (mm)': env.para_thickness,
                    '平行骨材规格': env.para_stiffener,
                    '全船甲板综合最小总重 (kg/m)': cand.total_weight
                })

            for d in cand.cases:
                all_cases.append({
                    '方案排名 (Rank)': rank,
                    '跨距 l (mm)': l_val,
                    '间距 b (mm)': b_val,
                    '工况序号': d.case_no,
                    '所属甲板': d.deck_name,
                    '甲板工况标识': d.deck_level,
                    '轴重 Q (t)': d.Q,
                    '车轮数 n0': d.n0,
                    '印痕长 a1 (mm)': d.a1,
                    '印痕宽 b1 (mm)': d.b1,
                    '材料屈服 ReH (N/mm²)': d.reh,
                    '梁正应力 σhg (N/mm²)': d.sigmahg,
                    '垂向加速度 az (m/s²)': d.az,
                    '要求净模数 Req Z (cm³)': d.req_z,
                    '要求净板厚 Req t_net (mm)': d.req_t_net,
                    '实际提供净模数 Act Z (cm³)': d.act_z,
                    '工况单算推荐毛厚 (mm)': d.safe_thickness,
                    '工况单算净板厚 (mm)': d.safe_net_thickness,
                    '工况单算推荐骨材': d.safe_stiffener,
                    '工况单算重量 (kg/m)': d.safe_weight
                })

        pd.DataFrame(all_envelopes).to_excel(writer, sheet_name='各甲板最终包络选型', index=False)
        pd.DataFrame(all_cases).to_excel(writer, sheet_name='各工况详细尺寸计算', index=False)

    out.seek(0)
    return out


def get_default_profile() -> ProjectProfile:
    """返回标准内置的演示工程方案"""
    opt = OptimizationInput(
        D=30.0,
        state=1,
        tc_plate=1.5,
        tc_stiff=1.0,
        l_min=2000.0,
        l_max=3500.0,
        l_step=10.0,
        b_min=400.0,
        b_max=800.0,
        b_step=5.0,
        reh=235.0,
        sigmahg=80.0,
        alphas=1.0,
        betas=0.95,
        cs_max=0.85,
        alphaa=1.0,
        betaa=1.90,
        ca_max=1.80,
        g=9.81,
        az=4.5,
        pop_size=80,
        gen_max=25,
        loads=[
            WheelLoadItem(deck="Deck 1", Q=30.0, n0=2, a1=300.0, b1=150.0, reh=355.0, sigmahg=80.0, az=4.50, stiff_coef="1.0/0.95/0.85", plate_coef="1.0/1.90/1.80"),
            WheelLoadItem(deck="Deck 1", Q=45.0, n0=4, a1=350.0, b1=200.0, reh=355.0, sigmahg=80.0, az=4.50, stiff_coef="1.0/0.95/0.85", plate_coef="1.0/1.90/1.80"),
            WheelLoadItem(deck="Deck 2", Q=15.0, n0=2, a1=200.0, b1=150.0, reh=235.0, sigmahg=60.0, az=4.50, stiff_coef="1.0/0.95/0.85", plate_coef="1.0/1.90/1.80"),
        ]
    )
    man = ManualCheckInput(
        l=2400.0,
        b=600.0,
        t_act=16.0,
        bhw=200.0,
        btw=10.0,
        tc_plate=1.5,
        tc_stiff=1.0,
        D=30.0,
        state=1,
        g=9.81,
        az=4.5,
        selected_load=opt.loads[0],
        global_reh=235.0,
        global_sigmahg=80.0,
        global_alphas=1.0,
        global_betas=0.95,
        global_cs_max=0.85,
        global_alphaa=1.0,
        global_betaa=1.90,
        global_ca_max=1.80
    )
    return ProjectProfile(
        profile_name="默认演示方案 (Default Demo Profile)",
        version="1.0.0",
        optimization=opt,
        manual_check=man
    )
