# -*- coding: utf-8 -*-
"""
Business Service for SpecialHull Module
DNV-RU-SHIP Pt.3 Ch.10 Sec.6 Special Hull Structures
Provides:
1. Core calculation services for all 8 special structure submodules
2. Markdown calculation report generation with KaTeX vertical fractions
3. Stiffener section modulus online derivation for 4 profiles (DNV Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5])
4. Professional Word (.docx) calculation report export
5. Excel batch template generation and batch calculation processing
"""
import io
import math
from datetime import datetime
from typing import Dict, Any, List, Optional
import pandas as pd
from openpyxl.utils import get_column_letter
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

from core.engine import ShipCalcEngine
from core.rules.dnv.special_scantling_rules import calculate_effective_plastic_section_modulus
from core.rules.dnv.special_hull_structures_rules import calculate_material_factor_k
from SpecialHull.backend.models import (
    StemBreasthookInput,
    PropellerPostInput,
    SeaChestInput,
    ThrusterTunnelInput,
    MachineryFoundationInput,
    BoxCoolerInput,
    BerthingImpactInput,
    WaveBreakerInput,
    StiffenerDeriveZInput,
)

_engine = ShipCalcEngine()


# =============================================================================
# 1. 骨材塑性模数在线推导 (四种型材几何独立推导)
# =============================================================================

def derive_stiffener_z(params: Dict[str, Any]) -> Dict[str, Any]:
    """根据输入的截面几何尺寸按 DNV Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5] 计算有效净塑性模数 Z_pl"""
    hw = float(params.get("h_w", 200.0))
    tw = float(params.get("t_w", params.get("t_wa", 10.0)))
    tp = float(params.get("t_p", 12.0))
    l_bdg = float(params.get("l_bdg", 2.40))
    if l_bdg > 50.0:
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

    if p_type in ("bulb", "flat_bar"):
        bf = None
        tf = None
    else:
        bf = float(params.get("b_f", 100.0)) if params.get("b_f") is not None and float(params.get("b_f", 0)) > 0 else 100.0
        tf = float(params.get("t_f", 10.0)) if params.get("t_f") is not None and float(params.get("t_f", 0)) > 0 else 10.0

    z_val, details = calculate_effective_plastic_section_modulus(
        h_w=hw, t_w=tw, t_p=tp, l_bdg=l_bdg, profile_type=p_type,
        b_f=bf, t_f=tf, phi_w_deg=phi_w, has_tripping_bracket=trip
    )

    return {
        "status": "success",
        "profile_type": p_type,
        "Z_pl": round(z_val, 2),
        "Z_pl_calc": round(z_val, 2),
        "details": details
    }


# =============================================================================
# 2. Markdown 规范计算书生成函数 (8 大子模块)
# =============================================================================


# =============================================================================
# 规范计算书排版生成器 (委托给独立的 report_generator 模块)
# =============================================================================
from SpecialHull.backend.report_generator import (
    generate_markdown_report,
    generate_markdown_report_stem,
    generate_markdown_report_propeller,
    generate_markdown_report_sea_chest,
    generate_markdown_report_thruster,
    generate_markdown_report_machinery,
    generate_markdown_report_foundation,
    generate_markdown_report_box_cooler,
    generate_markdown_report_berthing,
    generate_markdown_report_wave_breaker,
)

def check_stem_and_breasthook(inp: StemBreasthookInput) -> Dict[str, Any]:
    res = _engine.calc_stem_and_breasthook(
        L=inp.L, S_B=inp.S_B, s=inp.s, ReH=inp.ReH, stem_type=inp.stem_type,
        t_plate_stem_actual_gross=inp.t_plate_stem_actual_gross, t_corr=inp.t_corr,
        A_b_actual=inp.A_b_actual, t_w_actual_gross=inp.t_w_actual_gross,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_stem(inp.__dict__, res)
    return res


def check_propeller_post(inp: PropellerPostInput) -> Dict[str, Any]:
    res = _engine.calc_propeller_post(
        L=inp.L, post_type=inp.post_type, d_p=inp.d_p,
        t_boss_actual_gross=inp.t_boss_actual_gross, has_sole_piece=inp.has_sole_piece,
        Zx_actual=inp.Zx_actual,
        k=getattr(inp, 'k', None)
    )
    res["report_md"] = generate_markdown_report_propeller(inp.__dict__, res)
    return res


def check_sea_chest(inp: SeaChestInput) -> Dict[str, Any]:
    res = _engine.calc_sea_chest(
        b=inp.b, s=inp.s, l_bdg=inp.l_bdg, P_o=inp.P_o, L=inp.L, ReH=inp.ReH,
        t_actual_gross=inp.t_actual_gross, t_corr=inp.t_corr, Z_actual=inp.Z_actual,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_sea_chest(inp.__dict__, res)
    return res


def check_thruster_tunnel(inp: ThrusterTunnelInput) -> Dict[str, Any]:
    res = _engine.calc_thruster_tunnel(
        d=inp.d, L=inp.L, t_s_gr=inp.t_s_gr, alpha_W=inp.alpha_W, ReH=inp.ReH,
        t_side_shell_net=inp.t_side_shell_net, t_actual_gross=inp.t_actual_gross,
        t_corr=inp.t_corr, R_actual=inp.R_actual,
        n_rpm=inp.n_rpm, z_blades=inp.z_blades,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_thruster(inp.__dict__, res)
    return res


def check_machinery_foundation(inp: MachineryFoundationInput) -> Dict[str, Any]:
    res = _engine.calc_machinery_foundation(
        L=inp.L, P_S=inp.P_S, ReH=inp.ReH, t_ib_actual_gross=inp.t_ib_actual_gross,
        t_corr=inp.t_corr, t_seat_actual_gross=inp.t_seat_actual_gross,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_machinery(inp.__dict__, res)
    return res


def check_box_cooler(inp: BoxCoolerInput) -> Dict[str, Any]:
    res = _engine.calc_box_cooler_and_equipment(
        s=inp.s, d_opening=inp.d_opening, ReH=inp.ReH,
        t_divider_actual_gross=inp.t_divider_actual_gross,
        t_base_actual_gross=inp.t_base_actual_gross, t_corr=inp.t_corr,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_box_cooler(inp.__dict__, res)
    return res


def check_berthing_impact(inp: BerthingImpactInput) -> Dict[str, Any]:
    res = _engine.calc_berthing_impact(
        L=inp.L, B=inp.B, T_SC=inp.T_SC, b=inp.b, ReH=inp.ReH,
        t_actual_gross=inp.t_actual_gross, t_corr=inp.t_corr, T_bal=inp.T_bal,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_berthing(inp.__dict__, res)
    return res


def check_wave_breaker(inp: WaveBreakerInput) -> Dict[str, Any]:
    res = _engine.calc_wave_breaker(
        L=inp.L, B=inp.B, T_SC=inp.T_SC, x=inp.x, z=inp.z, z_b=inp.z_b, Cb=inp.Cb,
        alpha_W=inp.alpha_W, b=inp.b, s=inp.s, l_bdg=inp.l_bdg, ReH=inp.ReH,
        is_container_ship=inp.is_container_ship, P_D=inp.P_D,
        t_actual_gross=inp.t_actual_gross, t_corr=inp.t_corr, Z_actual=inp.Z_actual,
        k=inp.k
    )
    res["report_md"] = generate_markdown_report_wave_breaker(inp.__dict__, res)
    return res


# =============================================================================
# 4. 专业 Word (.docx) 规范计算书导出引擎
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


def generate_docx_report(
    submodule_key: str,
    inputs: Dict[str, Any],
    results: Dict[str, Any],
    project_name: str = "专项船体结构规范计算书",
    author: str = "Antigravity Engineer"
) -> io.BytesIO:
    """生成排版精美的三线表专业 Word 规范计算书"""
    doc = docx.Document()

    # 页面边距 (2.0 cm)
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # 标题
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run(f"DNV 专项船体结构计算书 - {submodule_key.upper()}")
    title_run.font.name = "Arial"
    title_run._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
    title_run.font.size = Pt(16)
    title_run.font.bold = True
    title_run.font.color.rgb = RGBColor(15, 23, 42)

    # 工程元数据表
    meta_p = doc.add_paragraph()
    meta_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta_run = meta_p.add_run(f"工程项目: {project_name}   |   计算人: {author}   |   依据规范: DNV-RU-SHIP Pt.3 Ch.10 Sec.6   |   日期: {datetime.now().strftime('%Y-%m-%d')}")
    meta_run.font.name = "Arial"
    meta_run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    meta_run.font.size = Pt(9.5)
    meta_run.font.color.rgb = RGBColor(100, 116, 139)

    doc.add_paragraph()

    # 一、设计输入参数表
    h1 = doc.add_heading("一、设计输入参数表 (Design Inputs)", level=2)
    h1.paragraph_format.space_before = Pt(8)
    h1.paragraph_format.space_after = Pt(4)

    in_items = list(inputs.items())
    table_in = doc.add_table(rows=len(in_items) + 1, cols=3)
    table_in.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers_in = ["参数字段标识", "设定数值", "说明"]
    for i, title in enumerate(headers_in):
        cell = table_in.rows[0].cells[i]
        set_cell_margins(cell, 120, 120, 150, 150)
        p = cell.paragraphs[0]
        if i > 0:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(title)
        r.font.bold = True
        r.font.size = Pt(10)
        r.font.name = "Arial"
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
        shading = parse_xml(r'<w:shd {} w:fill="F1F5F9"/>'.format(nsdecls('w')))
        cell._tc.get_or_add_tcPr().append(shading)

    for idx, (k, v) in enumerate(in_items):
        row = table_in.rows[idx + 1]
        v_str = f"{v:.3f}" if isinstance(v, float) else str(v)
        row.cells[0].paragraphs[0].add_run(str(k))
        row.cells[1].paragraphs[0].add_run(v_str)
        row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row.cells[2].paragraphs[0].add_run("用户输入")
        for cell in row.cells:
            set_cell_margins(cell, 60, 60, 100, 100)
            r = cell.paragraphs[0].runs[0]
            r.font.name = "Arial"
            r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            r.font.size = Pt(9.5)

    doc.add_paragraph()

    # 二、规范校核计算结论
    h2 = doc.add_heading("二、规范校核计算结论 (Verification Results)", level=2)
    h2.paragraph_format.space_before = Pt(8)
    h2.paragraph_format.space_after = Pt(4)

    res_items = [(k, v) for k, v in results.items() if k not in ("report_md", "mandatory_checklist", "transition_guidance", "vibration_guidance") and v is not None]
    table_res = doc.add_table(rows=len(res_items) + 1, cols=3)
    table_res.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, title in enumerate(["校核指标", "计算数值 / 状态", "结论判定"]):
        cell = table_res.rows[0].cells[i]
        set_cell_margins(cell, 120, 120, 150, 150)
        p = cell.paragraphs[0]
        if i > 0:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(title)
        r.font.bold = True
        r.font.size = Pt(10)
        r.font.name = "Arial"
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
        shading = parse_xml(r'<w:shd {} w:fill="F1F5F9"/>'.format(nsdecls('w')))
        cell._tc.get_or_add_tcPr().append(shading)

    for idx, (k, v) in enumerate(res_items):
        row = table_res.rows[idx + 1]
        v_str = f"{v:.3f}" if isinstance(v, float) else str(v)
        row.cells[0].paragraphs[0].add_run(str(k))
        row.cells[1].paragraphs[0].add_run(v_str)
        row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        flag_str = "合格 (PASS)" if v is True else ("超限 (FAIL)" if v is False else "正常")
        r_flag = row.cells[2].paragraphs[0].add_run(flag_str)
        if v is True:
            r_flag.font.color.rgb = RGBColor(22, 163, 74)
        elif v is False:
            r_flag.font.color.rgb = RGBColor(220, 38, 38)
        row.cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for cell in row.cells:
            set_cell_margins(cell, 60, 60, 100, 100)
            r = cell.paragraphs[0].runs[0]
            r.font.name = "Arial"
            r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            r.font.size = Pt(9.5)

    # 三、强制审查清单 (Mandatory Checklist)
    checklist = results.get("mandatory_checklist", [])
    if checklist:
        doc.add_paragraph()
        h3 = doc.add_heading("三、规范强制审查与人工确认清单 (Mandatory Checklist)", level=2)
        h3.paragraph_format.space_before = Pt(8)
        h3.paragraph_format.space_after = Pt(4)

        table_chk = doc.add_table(rows=len(checklist) + 1, cols=4)
        table_chk.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, title in enumerate(["规范条款", "审查项目", "技术要求", "核验状态"]):
            cell = table_chk.rows[0].cells[i]
            set_cell_margins(cell, 120, 120, 150, 150)
            p = cell.paragraphs[0]
            if i in (0, 3):
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(title)
            r.font.bold = True
            r.font.size = Pt(10)
            r.font.name = "Arial"
            r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
            shading = parse_xml(r'<w:shd {} w:fill="F1F5F9"/>'.format(nsdecls('w')))
            cell._tc.get_or_add_tcPr().append(shading)

        for idx, item in enumerate(checklist):
            row = table_chk.rows[idx + 1]
            row.cells[0].paragraphs[0].add_run(str(item.get("clause", "-")))
            row.cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            row.cells[1].paragraphs[0].add_run(str(item.get("item", "-")))
            row.cells[2].paragraphs[0].add_run(str(item.get("requirement", "-")))
            st = str(item.get("status", "需人工确认"))
            r_st = row.cells[3].paragraphs[0].add_run(st)
            r_st.font.bold = True
            row.cells[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            for cell in row.cells:
                set_cell_margins(cell, 60, 60, 100, 100)
                r = cell.paragraphs[0].runs[0]
                r.font.name = "Arial"
                r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                r.font.size = Pt(9.0)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# 5. Excel 批量模板与批量计算服务
# =============================================================================

def generate_special_hull_batch_template() -> bytes:
    """生成包含 8 大专项结构的统一 Excel 模板"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        pd.DataFrame([
            {"工况名称": "板焊首柱工况1", "L": 200.0, "S_B": 1.8, "s": 800.0, "ReH": 235.0, "stem_type": "plate", "t_plate_stem_actual_gross": 22.0, "t_corr": 1.5, "t_w_actual_gross": 14.0},
            {"工况名称": "板焊首柱工况2", "L": 150.0, "S_B": 1.5, "s": 750.0, "ReH": 315.0, "stem_type": "plate", "t_plate_stem_actual_gross": 18.0, "t_corr": 1.5, "t_w_actual_gross": 12.0},
            {"工况名称": "实心棒首柱工况3", "L": 120.0, "S_B": 1.5, "s": 700.0, "ReH": 235.0, "stem_type": "bar", "A_b_actual": 160.0, "t_corr": 1.5, "t_w_actual_gross": 12.0},
        ]).to_excel(writer, sheet_name="Stem_Breasthook", index=False)

        pd.DataFrame([
            {"工况名称": "焊接螺旋桨柱1", "L": 200.0, "post_type": "welded", "d_p": 500.0, "t_boss_actual_gross": 110.0, "has_sole_piece": True},
            {"工况名称": "铸钢螺旋桨柱2", "L": 180.0, "post_type": "cast", "d_p": 450.0, "t_boss_actual_gross": 105.0, "has_sole_piece": False},
        ]).to_excel(writer, sheet_name="Propeller_Post", index=False)

        pd.DataFrame([
            {"工况名称": "常规吸水门1", "b": 800.0, "s": 800.0, "l_bdg": 2.0, "P_o": 2.0, "L": 200.0, "ReH": 235.0, "t_actual_gross": 16.0, "t_corr": 1.5, "Z_actual": 350.0},
            {"工况名称": "深水大开阀2", "b": 850.0, "s": 800.0, "l_bdg": 2.2, "P_o": 2.5, "L": 240.0, "ReH": 315.0, "t_actual_gross": 18.0, "t_corr": 1.5, "Z_actual": 420.0},
        ]).to_excel(writer, sheet_name="Sea_Chest", index=False)

        pd.DataFrame([
            {"工况名称": "艏侧推筒1", "d": 1600.0, "L": 200.0, "t_s_gr": 20.0, "alpha_W": 45.0, "ReH": 235.0, "t_side_shell_net": 12.0, "t_actual_gross": 18.0, "t_corr": 1.5, "R_actual": 20.0},
            {"工况名称": "大功率侧推筒2", "d": 2000.0, "L": 250.0, "t_s_gr": 25.0, "alpha_W": 45.0, "ReH": 315.0, "t_side_shell_net": 14.0, "t_actual_gross": 22.0, "t_corr": 1.5, "R_actual": 25.0},
        ]).to_excel(writer, sheet_name="Thruster_Tunnel", index=False)

        pd.DataFrame([
            {"工况名称": "3000kW主机基座", "L": 200.0, "P_S": 3000.0, "ReH": 235.0, "t_ib_actual_gross": 20.0, "t_seat_actual_gross": 40.0, "t_corr": 1.5},
            {"工况名称": "6000kW主机基座", "L": 260.0, "P_S": 6000.0, "ReH": 315.0, "t_ib_actual_gross": 22.0, "t_seat_actual_gross": 45.0, "t_corr": 1.5},
        ]).to_excel(writer, sheet_name="Machinery_Foundation", index=False)

        pd.DataFrame([
            {"工况名称": "箱冷围井1", "s": 600.0, "d_opening": 800.0, "ReH": 235.0, "t_divider_actual_gross": 13.0, "t_base_actual_gross": 40.0, "t_corr": 1.5},
            {"工况名称": "箱冷围井2", "s": 650.0, "d_opening": 900.0, "ReH": 315.0, "t_divider_actual_gross": 14.0, "t_base_actual_gross": 42.0, "t_corr": 1.5},
        ]).to_excel(writer, sheet_name="Box_Cooler", index=False)

        pd.DataFrame([
            {"工况名称": "散货船靠泊带1", "L": 200.0, "B": 32.2, "T_SC": 12.0, "b": 800.0, "ReH": 235.0, "t_actual_gross": 14.0, "t_corr": 1.5, "T_bal": 6.0},
            {"工况名称": "大型矿砂船靠泊带2", "L": 280.0, "B": 45.0, "T_SC": 18.0, "b": 850.0, "ReH": 315.0, "t_actual_gross": 16.5, "t_corr": 1.5, "T_bal": 8.0},
        ]).to_excel(writer, sheet_name="Berthing_Impact", index=False)

        pd.DataFrame([
            {"工况名称": "集装箱船防浪墙1", "L": 200.0, "B": 32.2, "T_SC": 12.0, "x": 185.0, "z": 16.0, "z_b": 18.0, "Cb": 0.80, "alpha_W": 60.0, "b": 800.0, "s": 800.0, "l_bdg": 2.5, "ReH": 235.0, "is_container_ship": True, "t_actual_gross": 14.0, "t_corr": 1.5, "Z_actual": 350.0},
            {"工况名称": "超大型集装箱船防浪墙2", "L": 300.0, "B": 48.2, "T_SC": 14.5, "x": 280.0, "z": 18.0, "z_b": 21.0, "Cb": 0.65, "alpha_W": 55.0, "b": 800.0, "s": 800.0, "l_bdg": 2.8, "ReH": 355.0, "is_container_ship": True, "t_actual_gross": 16.0, "t_corr": 1.5, "Z_actual": 480.0},
        ]).to_excel(writer, sheet_name="Wave_Breaker", index=False)

    return output.getvalue()


def process_special_hull_batch_calculation(file_bytes: bytes) -> bytes:
    """批量计算 8 大专项结构，注入完整规范推导并回写结果"""
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')
    out_io = io.BytesIO()

    with pd.ExcelWriter(out_io, engine='openpyxl') as writer:
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            s_lower = sheet_name.lower()

            if "stem" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = StemBreasthookInput(
                        L=float(row.get("L", 200.0)),
                        S_B=float(row.get("S_B", 1.8)),
                        s=float(row.get("s", 800.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        stem_type=str(row.get("stem_type", "plate")),
                        t_plate_stem_actual_gross=float(row["t_plate_stem_actual_gross"]) if pd.notna(row.get("t_plate_stem_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        t_w_actual_gross=float(row["t_w_actual_gross"]) if pd.notna(row.get("t_w_actual_gross")) else None,
                    )
                    res = check_stem_and_breasthook(inp)
                    results.append({
                        "首柱要求净厚(mm)": res.get("t_plate_stem_req_mm"),
                        "首柱设计上限(mm)": res.get("t_plate_stem_max_limit_mm"),
                        "隔板要求净厚(mm)": res.get("t_w_breasthook_req_mm"),
                        "首柱判定": "PASS" if res.get("plate_stem_compliant") else ("FAIL" if res.get("plate_stem_compliant") is False else "未校核"),
                        "隔板判定": "PASS" if res.get("breasthook_compliant") else ("FAIL" if res.get("breasthook_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "propeller" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = PropellerPostInput(
                        L=float(row.get("L", 200.0)),
                        post_type=str(row.get("post_type", "welded")),
                        d_p=float(row.get("d_p", 500.0)),
                        t_boss_actual_gross=float(row["t_boss_actual_gross"]) if pd.notna(row.get("t_boss_actual_gross")) else None,
                        has_sole_piece=bool(row.get("has_sole_piece", True)),
                    )
                    res = check_propeller_post(inp)
                    results.append({
                        "柱宽a(mm)": res.get("a_mm"),
                        "柱宽b(mm)": res.get("b_mm"),
                        "侧壁厚t1(mm)": res.get("t1_mm"),
                        "要求模数Zx(cm3)": res.get("Zx_req_cm3"),
                        "轴包要求厚度(mm)": res.get("t_boss_gross_req_mm"),
                        "轴包判定": "PASS" if res.get("boss_compliant") else ("FAIL" if res.get("boss_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "chest" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = SeaChestInput(
                        b=float(row.get("b", 800.0)),
                        s=float(row.get("s", 800.0)),
                        l_bdg=float(row.get("l_bdg", 2.0)),
                        P_o=float(row.get("P_o", 2.0)),
                        L=float(row.get("L", 200.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        t_actual_gross=float(row["t_actual_gross"]) if pd.notna(row.get("t_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        Z_actual=float(row["Z_actual"]) if pd.notna(row.get("Z_actual")) else None,
                    )
                    res = check_sea_chest(inp)
                    results.append({
                        "吹扫压力(bar)": res.get("P_o_bar"),
                        "箱壁要求净厚(mm)": res.get("t_net_req_mm"),
                        "骨材要求模数(cm3)": res.get("Z_net_req_cm3"),
                        "箱壁判定": "PASS" if res.get("plate_compliant") else ("FAIL" if res.get("plate_compliant") is False else "未校核"),
                        "骨材判定": "PASS" if res.get("stiffener_compliant") else ("FAIL" if res.get("stiffener_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "tunnel" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = ThrusterTunnelInput(
                        d=float(row.get("d", 1600.0)),
                        L=float(row.get("L", 200.0)),
                        t_s_gr=float(row.get("t_s_gr", 20.0)),
                        alpha_W=float(row.get("alpha_W", 45.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        t_side_shell_net=float(row["t_side_shell_net"]) if pd.notna(row.get("t_side_shell_net")) else 0.0,
                        k=float(row["k"]) if pd.notna(row.get("k")) else None,
                        t_actual_gross=float(row["t_actual_gross"]) if pd.notna(row.get("t_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        R_actual=float(row["R_actual"]) if pd.notna(row.get("R_actual")) else None,
                    )
                    res = check_thruster_tunnel(inp)
                    results.append({
                        "筒壁要求净厚(mm)": res.get("t_net_design_req_mm"),
                        "支架要求圆角(mm)": res.get("R_corner_req_mm"),
                        "筒壁判定": "PASS" if res.get("tunnel_compliant") else ("FAIL" if res.get("tunnel_compliant") is False else "未校核"),
                        "圆角判定": "PASS" if res.get("corner_compliant") else ("FAIL" if res.get("corner_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "machinery" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = MachineryFoundationInput(
                        L=float(row.get("L", 200.0)),
                        P_S=float(row.get("P_S", 3000.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        t_ib_actual_gross=float(row["t_ib_actual_gross"]) if pd.notna(row.get("t_ib_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        t_seat_actual_gross=float(row["t_seat_actual_gross"]) if pd.notna(row.get("t_seat_actual_gross")) else None,
                    )
                    res = check_machinery_foundation(inp)
                    results.append({
                        "内底要求净厚(mm)": res.get("t_net_bolting_req_mm"),
                        "座板推荐毛厚(mm)": res.get("t_seat_recommended_gross_mm"),
                        "内底判定": "PASS" if res.get("ib_compliant") else ("FAIL" if res.get("ib_compliant") is False else "未校核"),
                        "座板判定": "PASS" if res.get("seat_compliant") else ("FAIL" if res.get("seat_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "cooler" in s_lower or "box" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = BoxCoolerInput(
                        s=float(row.get("s", 600.0)),
                        d_opening=float(row.get("d_opening", 800.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        t_divider_actual_gross=float(row["t_divider_actual_gross"]) if pd.notna(row.get("t_divider_actual_gross")) else None,
                        t_base_actual_gross=float(row["t_base_actual_gross"]) if pd.notna(row.get("t_base_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                    )
                    res = check_box_cooler(inp)
                    results.append({
                        "分隔板要求净厚(mm)": res.get("t_net_divider_req_mm"),
                        "底封板要求净厚(mm)": res.get("t_net_bottom_plate_req_mm"),
                        "分隔板判定": "PASS" if res.get("divider_compliant") else ("FAIL" if res.get("divider_compliant") is False else "未校核"),
                        "底封板判定": "PASS" if res.get("base_compliant") else ("FAIL" if res.get("base_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "berthing" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = BerthingImpactInput(
                        L=float(row.get("L", 200.0)),
                        B=float(row.get("B", 32.2)),
                        T_SC=float(row.get("T_SC", 12.0)),
                        b=float(row.get("b", 800.0)),
                        ReH=float(row.get("ReH", 235.0)),
                        t_actual_gross=float(row["t_actual_gross"]) if pd.notna(row.get("t_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        T_bal=float(row.get("T_bal", 6.0)),
                    )
                    res = check_berthing_impact(inp)
                    results.append({
                        "是否强制适用": "是" if res.get("is_applicable") else "否",
                        "舷侧要求净厚(mm)": res.get("t_net_req_mm"),
                        "舷侧要求毛厚(mm)": res.get("t_gross_req_mm"),
                        "合规判定": "PASS" if res.get("compliant") else ("FAIL" if res.get("compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

            elif "wave" in s_lower or "breaker" in s_lower:
                results = []
                for _, row in df.iterrows():
                    inp = WaveBreakerInput(
                        L=float(row.get("L", 200.0)),
                        B=float(row.get("B", 32.2)),
                        T_SC=float(row.get("T_SC", 12.0)),
                        x=float(row.get("x", 185.0)),
                        z=float(row.get("z", 16.0)),
                        z_b=float(row.get("z_b", 18.0)),
                        Cb=float(row.get("Cb", 0.8)),
                        alpha_W=float(row.get("alpha_W", 60.0)),
                        b=float(row.get("b", 800.0)),
                        s=float(row.get("s", 800.0)),
                        l_bdg=float(row.get("l_bdg", 2.5)),
                        ReH=float(row.get("ReH", 235.0)),
                        is_container_ship=bool(row.get("is_container_ship", True)),
                        t_actual_gross=float(row["t_actual_gross"]) if pd.notna(row.get("t_actual_gross")) else None,
                        t_corr=float(row.get("t_corr", 1.5)),
                        Z_actual=float(row["Z_actual"]) if pd.notna(row.get("Z_actual")) else None,
                    )
                    res = check_wave_breaker(inp)
                    results.append({
                        "设计冲击压力(kN/m2)": res.get("P_BW_design_kpa"),
                        "墙板要求净厚(mm)": res.get("t_net_req_mm"),
                        "扶强材要求模数(cm3)": res.get("Z_net_req_cm3"),
                        "最小高度(m)": res.get("h_W_min_m"),
                        "墙板判定": "PASS" if res.get("plate_compliant") else ("FAIL" if res.get("plate_compliant") is False else "未校核"),
                        "扶强材判定": "PASS" if res.get("stiffener_compliant") else ("FAIL" if res.get("stiffener_compliant") is False else "未校核"),
                    })
                pd.concat([df, pd.DataFrame(results)], axis=1).to_excel(writer, sheet_name=sheet_name, index=False)

    return out_io.getvalue()


def run_multisheet_batch_preview(file_bytes: bytes) -> Dict[str, Any]:
    """解析上传的多 Sheet Excel 文件，执行计算并返回前端用于表格呈现与弹窗计算书的 JSON 结构"""
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')
    sheets_data = {}

    for sheet_name in xls.sheet_names:
        df = pd.read_excel(xls, sheet_name=sheet_name)
        s_lower = sheet_name.lower()
        rows_list = []

        for idx, row in df.iterrows():
            row_dict = row.to_dict()
            clean_inputs = {k: v for k, v in row_dict.items() if pd.notna(v) and not str(k).startswith("Unnamed")}

            try:
                if "stem" in s_lower:
                    inp = StemBreasthookInput(**clean_inputs)
                    res = check_stem_and_breasthook(inp)
                elif "propeller" in s_lower:
                    inp = PropellerPostInput(**clean_inputs)
                    res = check_propeller_post(inp)
                elif "chest" in s_lower:
                    inp = SeaChestInput(**clean_inputs)
                    res = check_sea_chest(inp)
                elif "tunnel" in s_lower:
                    inp = ThrusterTunnelInput(**clean_inputs)
                    res = check_thruster_tunnel(inp)
                elif "machinery" in s_lower:
                    inp = MachineryFoundationInput(**clean_inputs)
                    res = check_machinery_foundation(inp)
                elif "cooler" in s_lower or "box" in s_lower:
                    inp = BoxCoolerInput(**clean_inputs)
                    res = check_box_cooler(inp)
                elif "berthing" in s_lower:
                    inp = BerthingImpactInput(**clean_inputs)
                    res = check_berthing_impact(inp)
                elif "wave" in s_lower or "breaker" in s_lower:
                    inp = WaveBreakerInput(**clean_inputs)
                    res = check_wave_breaker(inp)
                else:
                    continue

                rows_list.append({
                    "row_index": idx + 1,
                    "case_name": str(clean_inputs.get("工况名称", f"工况 {idx + 1}")),
                    "inputs": clean_inputs,
                    "results": res,
                    "report_md": res.get("report_md", "")
                })
            except Exception as e:
                rows_list.append({
                    "row_index": idx + 1,
                    "case_name": str(clean_inputs.get("工况名称", f"工况 {idx + 1}")),
                    "inputs": clean_inputs,
                    "error": str(e)
                })

        if rows_list:
            sheets_data[sheet_name] = rows_list

    return sheets_data


# =============================================================================
# 7. 单子模块专属 Excel 批量模板、批量计算与结果导出
# =============================================================================

SUBMODULE_TEMPLATE_DATA: Dict[str, List[Dict[str, Any]]] = {
    "stem-breasthook": [
        {"工况名称": "板焊首柱-常规工况1", "L": 200.0, "S_B": 1.8, "s": 800.0, "ReH": 235.0, "stem_type": "plate", "t_plate_stem_actual_gross": 22.0, "t_corr": 1.5, "t_w_actual_gross": 14.0},
        {"工况名称": "板焊首柱-高强钢工况2", "L": 150.0, "S_B": 1.5, "s": 750.0, "ReH": 315.0, "stem_type": "plate", "t_plate_stem_actual_gross": 18.0, "t_corr": 1.5, "t_w_actual_gross": 12.0},
        {"工况名称": "实心棒首柱-工况3", "L": 120.0, "S_B": 1.5, "s": 700.0, "ReH": 235.0, "stem_type": "bar", "A_b_actual": 160.0, "t_corr": 1.5, "t_w_actual_gross": 12.0},
    ],
    "propeller-post": [
        {"工况名称": "焊接螺旋桨柱-标准吃水", "L": 200.0, "post_type": "welded", "d_p": 500.0, "t_boss_actual_gross": 110.0, "has_sole_piece": True},
        {"工况名称": "铸钢螺旋桨柱-大轴径", "L": 180.0, "post_type": "cast", "d_p": 450.0, "t_boss_actual_gross": 105.0, "has_sole_piece": False},
    ],
    "sea-chest": [
        {"工况名称": "主海水门吸水箱-工况1", "b": 800.0, "s": 800.0, "l_bdg": 2.0, "P_o": 2.0, "L": 200.0, "ReH": 235.0, "t_actual_gross": 16.0, "t_corr": 1.5, "Z_actual": 350.0},
        {"工况名称": "应急吸水门箱-深水工况2", "b": 850.0, "s": 800.0, "l_bdg": 2.2, "P_o": 2.5, "L": 240.0, "ReH": 315.0, "t_actual_gross": 18.0, "t_corr": 1.5, "Z_actual": 420.0},
    ],
    "thruster-tunnel": [
        {"工况名称": "艏侧推器筒体-常规工况1", "d": 1600.0, "L": 200.0, "ts_gr": 20.0, "alpha_w": 45.0, "ReH": 235.0, "tside_net": 12.0, "t_actual": 18.0, "t_corr": 1.5, "R_actual": 20.0, "n_rpm": 1200.0, "z_blades": 4},
        {"工况名称": "大推力侧推筒体-重载工况2", "d": 2000.0, "L": 250.0, "ts_gr": 25.0, "alpha_w": 45.0, "ReH": 315.0, "tside_net": 14.0, "t_actual": 22.0, "t_corr": 1.5, "R_actual": 25.0, "n_rpm": 1000.0, "z_blades": 4},
    ],
    "machinery-foundation": [
        {"工况名称": "中速柴油机主机基座1", "ship_type": "standard", "L": 200.0, "P_S": 3000.0, "ReH": 235.0, "t_top_actual": 20.0, "t_web_actual": 14.0, "t_corr": 1.5},
        {"工况名称": "大功率低速机基座2", "ship_type": "standard", "L": 260.0, "P_S": 6000.0, "ReH": 315.0, "t_top_actual": 25.0, "t_web_actual": 16.0, "t_corr": 1.5},
    ],
    "box-cooler": [
        {"工况名称": "常规机舱箱式冷却器1", "L": 200.0, "t_side_gross": 16.0, "t_duct_actual": 18.0, "t_box_actual": 14.0, "t_corr": 1.5},
        {"工况名称": "大型集装箱船箱冷2", "L": 250.0, "t_side_gross": 18.0, "t_duct_actual": 20.0, "t_box_actual": 15.0, "t_corr": 1.5},
    ],
    "berthing-impact": [
        {"工况名称": "常规靠泊工况-散货船", "displacement": 50000.0, "v_berthing": 0.2, "t_side_actual": 20.0, "t_corr": 1.5},
        {"工况名称": "重载靠泊工况-大型油船", "displacement": 80000.0, "v_berthing": 0.25, "t_side_actual": 24.0, "t_corr": 1.5},
    ],
    "wave-breaker": [
        {"工况名称": "集装箱船首部防浪墙1", "L": 200.0, "B": 32.2, "TSC": 12.0, "x": 185.0, "z": 16.0, "zb": 18.0, "cb": 0.80, "alpha_w": 60.0, "b": 800.0, "s": 800.0, "l_bdg": 2.5, "ReH": 235.0, "is_container_ship": True, "t_actual_gross": 14.0, "t_corr": 1.5, "Z_actual": 350.0},
        {"工况名称": "超大型集装箱船防浪墙2", "L": 300.0, "B": 48.2, "TSC": 14.5, "x": 280.0, "z": 18.0, "zb": 21.0, "cb": 0.65, "alpha_w": 55.0, "b": 800.0, "s": 800.0, "l_bdg": 2.8, "ReH": 355.0, "is_container_ship": True, "t_actual_gross": 16.0, "t_corr": 1.5, "Z_actual": 480.0},
    ],
}


def normalize_submodule_key(submodule: str) -> str:
    s = str(submodule).lower().replace("-", "_")
    if "stem" in s or "breasthook" in s:
        return "stem-breasthook"
    if "propeller" in s or "boss" in s:
        return "propeller-post"
    if "chest" in s:
        return "sea-chest"
    if "tunnel" in s or "thruster" in s:
        return "thruster-tunnel"
    if "machinery" in s or "foundation" in s:
        return "machinery-foundation"
    if "cooler" in s or "box" in s:
        return "box-cooler"
    if "berthing" in s or "impact" in s:
        return "berthing-impact"
    if "wave" in s or "breaker" in s:
        return "wave-breaker"
    return submodule.lower().replace("_", "-")


def generate_submodule_batch_template(submodule: str) -> bytes:
    """生成指定子模块的单 Sheet 标准批量计算 Excel 模板"""
    norm_key = normalize_submodule_key(submodule)
    data = SUBMODULE_TEMPLATE_DATA.get(norm_key, SUBMODULE_TEMPLATE_DATA["stem-breasthook"])
    sheet_name = norm_key.replace("-", "_").title()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df = pd.DataFrame(data)
        df.to_excel(writer, sheet_name=sheet_name, index=False)
        # 自动调整列宽
        worksheet = writer.sheets[sheet_name]
        for col in worksheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            worksheet.column_dimensions[col_letter].width = max(max_len + 4, 12)

    return output.getvalue()


def run_submodule_batch_upload(file_bytes: bytes, submodule: str) -> List[Dict[str, Any]]:
    """解析上传的单子模块 Excel 文件，执行批量计算并返回结果列表与详细计算书"""
    norm_key = normalize_submodule_key(submodule)
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')

    # 优先选取名称匹配的 sheet，否则取第 1 个 sheet
    target_sheet = xls.sheet_names[0]
    for s_name in xls.sheet_names:
        if norm_key.replace("-", "") in s_name.lower().replace("_", ""):
            target_sheet = s_name
            break

    df = pd.read_excel(xls, sheet_name=target_sheet)
    rows_list: List[Dict[str, Any]] = []

    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        clean_inputs = {k: v for k, v in row_dict.items() if pd.notna(v) and not str(k).startswith("Unnamed")}

        try:
            if norm_key == "stem-breasthook":
                inp = StemBreasthookInput(**clean_inputs)
                res = check_stem_and_breasthook(inp)
                pOk = res.get("plate_stem_compliant")
                bOk = res.get("bar_stem_compliant")
                wOk = res.get("breasthook_compliant")
                is_pass = bool(pOk is not False and bOk is not False and wOk is not False)
            elif norm_key == "propeller-post":
                inp = PropellerPostInput(**clean_inputs)
                res = check_propeller_post(inp)
                is_pass = bool(res.get("boss_compliant") is not False)
            elif norm_key == "sea-chest":
                inp = SeaChestInput(**clean_inputs)
                res = check_sea_chest(inp)
                is_pass = bool(res.get("plate_compliant") is not False and res.get("stiffener_compliant") is not False)
            elif norm_key == "thruster-tunnel":
                inp = ThrusterTunnelInput(**clean_inputs)
                res = check_thruster_tunnel(inp)
                is_pass = bool(res.get("tunnel_compliant") is not False and res.get("corner_compliant") is not False)
            elif norm_key == "machinery-foundation":
                inp = MachineryFoundationInput(**clean_inputs)
                res = check_machinery_foundation(inp)
                is_pass = bool(res.get("ib_compliant") is not False and res.get("seat_compliant") is not False)
            elif norm_key == "box-cooler":
                inp = BoxCoolerInput(**clean_inputs)
                res = check_box_cooler(inp)
                is_pass = bool(res.get("divider_compliant") is not False and res.get("base_compliant") is not False)
            elif norm_key == "berthing-impact":
                inp = BerthingImpactInput(**clean_inputs)
                res = check_berthing_impact(inp)
                is_pass = bool(res.get("compliant") is not False)
            elif norm_key == "wave-breaker":
                inp = WaveBreakerInput(**clean_inputs)
                res = check_wave_breaker(inp)
                is_pass = bool(res.get("plate_compliant") is not False and res.get("stiffener_compliant") is not False)
            else:
                raise ValueError(f"不支持的子模块标识: {submodule}")

            rows_list.append({
                "row_index": idx + 1,
                "case_name": str(clean_inputs.get("工况名称", f"工况 {idx + 1}")),
                "inputs": clean_inputs,
                "results": res,
                "report_md": res.get("report_md", ""),
                "status": "PASS" if is_pass else "FAIL",
                "is_compliant": is_pass
            })
        except Exception as e:
            rows_list.append({
                "row_index": idx + 1,
                "case_name": str(clean_inputs.get("工况名称", f"工况 {idx + 1}")),
                "inputs": clean_inputs,
                "results": {},
                "report_md": f"# 计算错误\n\n该工况参数解析或计算失败: {e}",
                "status": "ERROR",
                "error": str(e),
                "is_compliant": False
            })

    return rows_list


def export_submodule_batch_excel(submodule: str, items: List[Dict[str, Any]]) -> bytes:
    """将单子模块的批量计算结果导出为带结论与排版的 Excel 文件"""
    norm_key = normalize_submodule_key(submodule)
    sheet_name = norm_key.replace("-", "_").title()

    flat_rows = []
    for it in items:
        row_data = {"序号": it.get("row_index", len(flat_rows) + 1), "工况名称": it.get("case_name", "")}
        inputs = it.get("inputs", {})
        for k, v in inputs.items():
            if k != "工况名称":
                row_data[f"输入_{k}"] = v

        results = it.get("results", {})
        for k, v in results.items():
            if k not in ["report_md", "mandatory_checklist", "transition_guidance", "vibration_guidance"]:
                if isinstance(v, (int, float, str, bool)) or v is None:
                    row_data[f"输出_{k}"] = v

        row_data["合规结论"] = it.get("status", "PASS" if it.get("is_compliant") else "FAIL")
        flat_rows.append(row_data)

    df = pd.DataFrame(flat_rows)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
        worksheet = writer.sheets[sheet_name]
        for col in worksheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            worksheet.column_dimensions[col_letter].width = max(max_len + 4, 12)

    return output.getvalue()


