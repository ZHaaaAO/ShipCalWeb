# -*- coding: utf-8 -*-
"""
Business Service for Ship Motions & Accelerations Module (ShipMotion)
DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
Provides:
1. 空间任意位置点 (x, y, z) 运动响应、重心加速度、动态包络加速度与 22 动态工况计算
2. 高质量 Markdown 规范计算书生成 (LaTeX 详细数学推导、高亮参数突出呈现)
3. 专业 Word (.docx) 规范计算报告导出
4. Excel 批量多点计算模板生成、文件解析与转置矩阵对比数据导出
"""
import io
import math
import os
from datetime import datetime
from typing import Dict, Any, List, Optional

import pandas as pd
import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

from core.rules.dnv.acceleration_rules import (
    ShipAccelerationInputs,
    ShipMotionsResult,
    ShipCGAccelerationsResult,
    DynamicLoadCaseAcceleration,
    EnvelopeAccelerationsResult,
    ShipAccelerationFullResult,
    calculate_ship_accelerations,
)
from ShipMotion.backend.models import ShipAccelerationInput


# =============================================================================
# Markdown 报告参数突出呈现格式化辅助函数
# =============================================================================
def _f_red(val: str) -> str:
    """关键控制结果与包络极值: 醒目红色加粗高亮"""
    return f'<span class="param-red"><strong>{val}</strong></span>'


def _f_blue(val: str) -> str:
    """关键特征参数与设计输入: 科技蓝加粗高亮"""
    return f'<span class="param-blue"><strong>{val}</strong></span>'


def _f_tag_pass(val: str) -> str:
    """合格评定状态徽章"""
    return f'<span class="tag-pass">{val}</span>'


# =============================================================================
# 1. 核心单点计算服务
# =============================================================================
def calculate_ship_motion_service(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    根据输入的船舶主尺度、稳性参数与空间坐标，执行 DNV Pt.3 Ch.4 Sec.3 规范计算
    """
    x = float(data.get("x", 50.0))
    y = float(data.get("y", 10.0))
    z = float(data.get("z", 12.0))

    L = float(data.get("L", 180.0))
    B = float(data.get("B", 32.2))
    D = float(data.get("D", 19.0))
    T_sc = float(data.get("T_sc", 11.0))
    T_lc = float(data.get("T_lc", 9.0))

    # 排水量 Delta 与 方形系数 Cb 智能解析
    cb_val = data.get("Cb")
    if cb_val is not None and str(cb_val).strip() != "":
        cb = float(cb_val)
    else:
        cb = 0.80

    delta_val = data.get("Delta")
    if delta_val is not None and str(delta_val).strip() != "":
        delta = float(delta_val)
    else:
        delta = L * B * T_sc * cb * 1.025

    # 稳性参数初稳性高 GM 与横摇回转半径 kr (DNV Pt.3 Ch.4 Sec.3 [2.1.1] Page 28)
    gm_val = data.get("GM")
    gm = float(gm_val) if (gm_val is not None and str(gm_val).strip() != "") else (0.07 * B)
    gm = max(gm, 0.05 * B)

    kr_val = data.get("kr")
    kr = float(kr_val) if (kr_val is not None and str(kr_val).strip() != "") else (0.39 * B)

    f_ps = float(data.get("f_ps", 1.0))
    f_BK = float(data.get("f_BK", 1.0))
    is_fatigue = bool(data.get("is_fatigue", False))

    inputs = ShipAccelerationInputs(
        L=L,
        B=B,
        D=D,
        T_SC=T_sc,
        T_LC=T_lc,
        Delta=delta,
        x=x,
        y=y,
        z=z,
        kr=kr,
        GM=gm,
        f_ps=f_ps,
        f_BK=f_BK,
        is_fatigue=is_fatigue,
    )

    full_res: ShipAccelerationFullResult = calculate_ship_accelerations(inputs)

    # 格式化输出字典
    res_dict: Dict[str, Any] = {
        "inputs": {
            "x": x,
            "y": y,
            "z": z,
            "L": L,
            "B": B,
            "D": D,
            "T_sc": T_sc,
            "T_lc": T_lc,
            "Delta": round(delta, 2),
            "Cb": round(cb, 4),
            "GM": round(gm, 3),
            "kr": round(kr, 3),
            "f_ps": f_ps,
            "f_BK": f_BK,
            "is_fatigue": is_fatigue,
        },
        "motions": {
            "T_theta": round(full_res.motions.T_theta, 3),
            "theta_deg": round(full_res.motions.theta_deg, 3),
            "theta_rad": round(full_res.motions.theta_rad, 4),
            "T_phi": round(full_res.motions.T_phi, 3),
            "phi_deg": round(full_res.motions.phi_deg, 3),
            "phi_rad": round(full_res.motions.phi_rad, 4),
            "lambda_phi": round(full_res.motions.lambda_phi, 2),
            "f_T": round(full_res.motions.f_T, 3),
            "f_p": round(full_res.motions.f_p, 3),
        },
        "cg_accelerations": {
            "C_B": round(full_res.cg_acc.C_B, 4),
            "a_0": round(full_res.cg_acc.a_0, 4),
            "mu": round(full_res.cg_acc.mu, 3),
            "a_surge": round(full_res.cg_acc.a_surge, 3),
            "a_sway": round(full_res.cg_acc.a_sway, 3),
            "a_heave": round(full_res.cg_acc.a_heave, 3),
            "a_roll": round(full_res.cg_acc.a_roll, 4),
            "a_pitch": round(full_res.cg_acc.a_pitch, 4),
            "fp_surge": round(full_res.cg_acc.fp_surge, 4),
            "fp_sway": round(full_res.cg_acc.fp_sway, 4),
            "fp_heave": round(full_res.cg_acc.fp_heave, 4),
            "fp_roll": round(full_res.cg_acc.fp_roll, 4),
            "fp_pitch": round(full_res.cg_acc.fp_pitch, 4),
        },
        "envelope": {
            "R": round(full_res.envelope.R, 3),
            "f_L": round(full_res.envelope.f_L, 3),
            "a_x_env": round(full_res.envelope.a_x_env, 3),
            "a_y_env": round(full_res.envelope.a_y_env, 3),
            "a_z_env": round(full_res.envelope.a_z_env, 3),
            "a_z_env_pitch": round(full_res.envelope.a_z_env_pitch, 3),
            "a_z_env_roll": round(full_res.envelope.a_z_env_roll, 3),
            "env_table": [
                {
                    "comb_id": row["comb_id"],
                    "desc": row["desc"],
                    "a_x": round(row["a_x"], 3),
                    "a_y": round(row["a_y"], 3),
                    "a_z": round(row["a_z"], 3),
                }
                for row in full_res.envelope.env_table
            ],
        },
        "dynamic_cases": [
            {
                "index": c.index,
                "code": c.code,
                "name_cn": c.name_cn,
                "sea_state": c.sea_state,
                "f_beta": round(c.f_beta, 2),
                "a_X": round(c.a_X, 3),
                "a_Y": round(c.a_Y, 3),
                "a_Z": round(c.a_Z, 3),
            }
            for c in full_res.dynamic_cases
        ],
        "extremes": {
            "max_abs_aX": round(full_res.max_abs_aX, 3),
            "critical_case_X": full_res.critical_case_X,
            "max_abs_aY": round(full_res.max_abs_aY, 3),
            "critical_case_Y": full_res.critical_case_Y,
            "max_abs_aZ": round(full_res.max_abs_aZ, 3),
            "critical_case_Z": full_res.critical_case_Z,
        },
        "status": "CALCULATED",
        "is_compliant": True,
    }

    # 提取与计算推导展示所需的中间参数
    L_val = inputs.L
    if L_val < 100.0:
        v_kt = 0.0
        k_heave_val = 0.8 * (1.0 + 0.03 * v_kt) * (0.72 + 2.0 * L_val / 700.0) * (1.15 - 6.5 / math.sqrt(9.807 * L_val))
        k_pitch_val = 0.8 * (1.0 + 0.05 * v_kt) * (0.72 + 2.0 * L_val / 700.0) * (1.75 - 22.0 / math.sqrt(9.807 * L_val))
    elif 100.0 <= L_val < 150.0:
        v_kt = (L_val - 100.0) / 50.0 * 5.0
        k_heave_val = (0.4 + L_val / 250.0) * (1.0 + 0.03 * v_kt * (3.0 - L_val / 50.0)) * (1.15 - 6.5 / math.sqrt(9.807 * L_val))
        k_pitch_val = (0.4 + L_val / 250.0) * (1.0 + 0.05 * v_kt * (3.0 - L_val / 50.0)) * (1.75 - 22.0 / math.sqrt(9.807 * L_val))
    else:
        v_kt = 5.0
        k_heave_val = 1.15 - 6.5 / math.sqrt(9.807 * L_val)
        k_pitch_val = 1.75 - 22.0 / math.sqrt(9.807 * L_val)

    if L_val < 90.0:
        f_L_val = 1.0
    elif 90.0 <= L_val < 150.0:
        f_L_val = 1.3 - L_val / 300.0
    else:
        f_L_val = 0.8
    L0_val = max(L_val, 110.0)

    a_z_pitch_term = (0.95 + math.exp(-L_val / 15.0)) * full_res.cg_acc.a_pitch * abs(1.08 * inputs.x - 0.45 * L_val)
    a_z_roll_term = 1.2 * full_res.cg_acc.a_roll * abs(inputs.y)

    res_dict["intermediate_factors"] = {
        "v_kt": round(v_kt, 2),
        "k_heave": round(k_heave_val, 4),
        "k_pitch": round(k_pitch_val, 4),
        "f_L": round(f_L_val, 4),
        "L0": round(L0_val, 2),
        "L1": round(full_res.motions.L1, 2),
        "theta_deg_fp1": round(full_res.motions.theta_deg_fp1, 3),
        "phi_deg_fp1": round(full_res.motions.phi_deg_fp1, 3),
        "a_z_pitch_term": round(a_z_pitch_term, 3),
        "a_z_roll_term": round(a_z_roll_term, 3),
        "term_surge_bracket": round(1.6 + 1.5 / math.sqrt(9.807 * L_val), 4),
        "term_sway_bracket": round(2.25 - 20.0 / math.sqrt(9.807 * L_val), 4),
    }

    # 关键指标展示列表 (供“关键指标表格”视图)
    res_dict["key_indicators"] = [
        {"name": "纵向包络加速度 a_x_env", "symbol": "a_{x,env}", "value": f"{full_res.envelope.a_x_env:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [3.3.2]"},
        {"name": "横向包络加速度 a_y_env", "symbol": "a_{y,env}", "value": f"{full_res.envelope.a_y_env:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [3.3.3]"},
        {"name": "垂向包络加速度 a_z_env", "symbol": "a_{z,env}", "value": f"{full_res.envelope.a_z_env:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [3.3.4]"},
        {"name": "横摇自然运动周期 T_theta", "symbol": "T_\\theta", "value": f"{full_res.motions.T_theta:.3f}", "unit": "s", "rule": "Pt.3 Ch.4 Sec.3 [2.1.1]"},
        {"name": "横摇角特征幅值 theta", "symbol": "\\theta", "value": f"{full_res.motions.theta_deg:.2f}°", "unit": "deg", "rule": "Pt.3 Ch.4 Sec.3 [2.1.1]"},
        {"name": "纵摇自然运动周期 T_phi", "symbol": "T_\\phi", "value": f"{full_res.motions.T_phi:.3f}", "unit": "s", "rule": "Pt.3 Ch.4 Sec.3 [2.1.2]"},
        {"name": "纵摇角特征幅值 phi", "symbol": "\\phi", "value": f"{full_res.motions.phi_deg:.2f}°", "unit": "deg", "rule": "Pt.3 Ch.4 Sec.3 [2.1.2]"},
        {"name": "重心基准特征加速度 a_0", "symbol": "a_0", "value": f"{full_res.cg_acc.a_0:.4f}", "unit": "-", "rule": "Pt.3 Ch.4 Sec.3 [2.2]"},
        {"name": "重心平荡加速度 a_surge", "symbol": "a_{surge}", "value": f"{full_res.cg_acc.a_surge:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [2.2.1]"},
        {"name": "重心横荡加速度 a_sway", "symbol": "a_{sway}", "value": f"{full_res.cg_acc.a_sway:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [2.2.2]"},
        {"name": "重心垂荡加速度 a_heave", "symbol": "a_{heave}", "value": f"{full_res.cg_acc.a_heave:.3f}", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.3 [2.2.3]"},
        {"name": "重心横摇角加速度 a_roll", "symbol": "a_{roll}", "value": f"{full_res.cg_acc.a_roll:.4f}", "unit": "rad/s²", "rule": "Pt.3 Ch.4 Sec.3 [2.2.4]"},
        {"name": "重心纵摇角加速度 a_pitch", "symbol": "a_{pitch}", "value": f"{full_res.cg_acc.a_pitch:.4f}", "unit": "rad/s²", "rule": "Pt.3 Ch.4 Sec.3 [2.2.5]"},
        {"name": "横摇转动中心高度 R", "symbol": "R", "value": f"{full_res.envelope.R:.3f}", "unit": "m", "rule": "Pt.3 Ch.4 Sec.3 [3.3.1]"},
        {"name": "最大纵向瞬时动态加速度", "symbol": "\\max |a_X|", "value": f"{full_res.max_abs_aX:.3f} ({full_res.critical_case_X})", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.4 Table 1-3"},
        {"name": "最大横向瞬时动态加速度", "symbol": "\\max |a_Y|", "value": f"{full_res.max_abs_aY:.3f} ({full_res.critical_case_Y})", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.4 Table 1-3"},
        {"name": "最大垂向瞬时动态加速度", "symbol": "\\max |a_Z|", "value": f"{full_res.max_abs_aZ:.3f} ({full_res.critical_case_Z})", "unit": "m/s²", "rule": "Pt.3 Ch.4 Sec.4 Table 1-3"},
    ]

    # 生成 Markdown 规范计算书
    res_dict["report_md"] = generate_ship_motion_report_markdown(res_dict)

    return res_dict


# =============================================================================
# 2. Markdown 规范计算书生成
# =============================================================================
def generate_ship_motion_report_markdown(res: Dict[str, Any]) -> str:
    """生成具有严密推导、步骤代入与色彩突出呈现的 Markdown 规范计算书"""
    inp = res["inputs"]
    mot = res["motions"]
    cg = res["cg_accelerations"]
    env = res["envelope"]
    ext = res["extremes"]
    inter = res.get("intermediate_factors", {})

    L_val = inp["L"]
    B_val = inp["B"]
    D_val = inp["D"]
    T_sc_val = inp["T_sc"]
    T_lc_val = inp["T_lc"]
    GM_val = inp["GM"]
    kr_val = inp["kr"]
    fps_val = inp["f_ps"]
    fbk_val = inp["f_BK"]
    is_fatigue = inp["is_fatigue"]

    v_kt = inter.get("v_kt", 5.0 if L_val >= 150.0 else (0.0 if L_val < 100.0 else (L_val - 100.0) / 50.0 * 5.0))
    k_heave_val = inter.get("k_heave", 1.15 - 6.5 / math.sqrt(9.807 * L_val) if L_val >= 150.0 else 1.0)
    k_pitch_val = inter.get("k_pitch", 1.75 - 22.0 / math.sqrt(9.807 * L_val) if L_val >= 150.0 else 1.0)
    f_L_val = inter.get("f_L", 0.8 if L_val >= 150.0 else (1.0 if L_val < 90.0 else 1.3 - L_val / 300.0))
    L0_val = inter.get("L0", max(L_val, 110.0))
    theta_deg_fp1 = inter.get("theta_deg_fp1", mot.get("theta_deg", 0.0) / max(0.001, mot.get("f_p", 1.0)))
    phi_deg_fp1 = inter.get("phi_deg_fp1", mot.get("phi_deg", 0.0) / max(0.001, mot.get("f_p", 1.0)))
    a_z_pitch_term = inter.get("a_z_pitch_term", (0.95 + math.exp(-L_val / 15.0)) * cg["a_pitch"] * abs(1.08 * inp["x"] - 0.45 * L_val))
    a_z_roll_term = inter.get("a_z_roll_term", 1.2 * cg["a_roll"] * abs(inp["y"]))

    eval_type_str = "疲劳评估工况 (Fatigue, f_ps = 0.5)" if is_fatigue else "极限强度评估工况 (Strength, f_ps = 1.0)"

    ax_str = _f_red(f"{env['a_x_env']:.3f} m/s²")
    ay_str = _f_red(f"{env['a_y_env']:.3f} m/s²")
    az_str = _f_red(f"{env['a_z_env']:.3f} m/s²")
    t_theta_str = _f_blue(f"{mot['T_theta']:.3f} s")
    theta_str = _f_blue(f"{mot['theta_deg']:.2f}°")
    t_phi_str = _f_blue(f"{mot['T_phi']:.3f} s")
    phi_str = _f_blue(f"{mot['phi_deg']:.2f}°")

    pt_x_str = _f_blue(f"{inp['x']:.1f} m")
    pt_y_str = _f_blue(f"{inp['y']:.1f} m")
    pt_z_str = _f_blue(f"{inp['z']:.1f} m")
    a0_str = _f_blue(f"{cg['a_0']:.4f}")
    crit_x_str = _f_blue(ext['critical_case_X'])
    crit_y_str = _f_blue(ext['critical_case_Y'])
    crit_z_str = _f_blue(ext['critical_case_Z'])

    lines = [
        "## 船舶运动与空间加速度场规范计算书",
        "",
        "> 规范依据: **DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4**  |  三维动态加速度场与极值工况包络评估",
        "",
        f"**评定状态**: {_f_tag_pass('计算完成 (CALCULATED)')}",
        "",
        "### 一、校核判定结论",
        "",
        f"- **空间计算点坐标**: $x =$ {pt_x_str} (距AP), $y =$ {pt_y_str} (距CL), $z =$ {pt_z_str} (距BL)",
        f"- **纵向包络加速度 $a_{{x,env}}$**: {ax_str} (控制设计载荷)",
        f"- **横向包络加速度 $a_{{y,env}}$**: {ay_str} (控制设计载荷)",
        f"- **垂向包络加速度 $a_{{z,env}}$**: {az_str} (纵摇组合分量: {env['a_z_env_pitch']:.3f} m/s², 横摇组合分量: {env['a_z_env_roll']:.3f} m/s²)",
        f"- **横摇运动特征**: 自然周期 $T_\\theta =$ {t_theta_str}, 特征横摇角 $\\theta =$ {theta_str}",
        f"- **纵摇运动特征**: 自然周期 $T_\\phi =$ {t_phi_str}, 特征纵摇角 $\\phi =$ {phi_str} (特征波长 $\\lambda_\\phi =$ {mot['lambda_phi']:.1f} m)",
        f"- **22 动态工况极值控制**: $a_X$ 控制工况 {crit_x_str} ({ext['max_abs_aX']:.3f} m/s²), $a_Y$ 控制工况 {crit_y_str} ({ext['max_abs_aY']:.3f} m/s²), $a_Z$ 控制工况 {crit_z_str} ({ext['max_abs_aZ']:.3f} m/s²)",
        f"- **评估工况模式**: {eval_type_str}",
        "",
        "### 二、设计输入参数表",
        "",
        "| 参数名称 | 符号 | 设定数值 | 单位 / 说明 |",
        "| :--- | :---: | :---: | :--- |",
        f"| 规范船长 | $L$ | {inp['L']:.1f} | m |",
        f"| 船体型宽 | $B$ | {inp['B']:.1f} | m |",
        f"| 船体型深 | $D$ | {inp['D']:.1f} | m |",
        f"| 夏季设计吃水 | $T_{{SC}}$ | {inp['T_sc']:.1f} | m |",
        f"| 评估工况吃水 | $T_{{LC}}$ | {inp['T_lc']:.1f} | m (吃水比 $f_T = {mot['f_T']:.3f}$) |",
        f"| 设计排水量 | $\\Delta$ | {inp['Delta']:.1f} | t (方形系数 $C_B = {cg['C_B']:.4f}$) |",
        f"| 初稳性高 | $GM$ | {inp['GM']:.3f} | m (基准值: 一般0.07B / 油船0.12B / 集装箱船0.05~0.11B，最小0.05B) |",
        f"| 横摇惯性半径 | $k_r$ | {inp['kr']:.3f} | m (基准值: 一般0.39B / 压载油船0.35B) |",
        f"| 航行工况系数 | $f_{{ps}}$ | {inp['f_ps']:.2f} | 极限取 1.0，疲劳取 0.5 |",
        f"| 舭龙骨系数 | $f_{{BK}}$ | {inp['f_BK']:.2f} | 设有取 1.0，未设取 1.2 |",
        f"| 计算点纵向坐标 | $x$ | {inp['x']:.2f} | m (距艉垂线 AP) |",
        f"| 计算点横向坐标 | $y$ | {inp['y']:.2f} | m (距中纵剖面 CL) |",
        f"| 计算点垂向坐标 | $z$ | {inp['z']:.2f} | m (距基线 BL) |",
        "",
        "### 三、规范公式详细推导过程",
        "",
        "#### 1. 船舶固有运动响应推导 (Pt.3 Ch.4 Sec.3 [2.1])",
        r"依据规范规定，船舶横摇与纵摇固有运动周期及特征角位移计算公式如下:",
        r"- **横摇固有运动周期 $T_\theta$ 与特征横摇角 $\theta$ (Pt.3 Ch.4 Sec.3 [2.1.1])**:",
        r"  $$T_\theta = \frac{2.3 \cdot \pi \cdot k_r}{\sqrt{g \cdot GM}}$$",
        f"  代入数据: $T_\\theta = \\frac{{2.3 \\times \\pi \\times {kr_val:.3f}}}{{\\sqrt{{9.807 \\times {GM_val:.3f}}}}} = $ {t_theta_str}",
        r"  $$\theta = \frac{9000 \cdot (1.4 - 0.035 \cdot T_\theta) \cdot f_p \cdot f_{BK}}{(1.15 \cdot B + 55) \cdot \pi} \quad (\text{deg})$$",
        f"  代入工况系数 $f_p = {mot['f_p']:.3f}$、舭龙骨系数 $f_{{BK}} = {fbk_val:.2f}$，算得特征横摇角幅值: $\\theta =$ {theta_str} (合 {mot['theta_rad']:.4f} rad)",
        r"- **纵摇固有运动周期 $T_\phi$ 与特征纵摇角 $\phi$ (Pt.3 Ch.4 Sec.3 [2.1.2])**:",
        r"  $$\lambda_\phi = 0.6 \cdot (1 + f_T) \cdot L, \quad T_\phi = \sqrt{\frac{2 \cdot \pi \cdot \lambda_\phi}{g}}$$",
        f"  代入吃水比 $f_T = {mot['f_T']:.3f}$ 算得特征波长 $\\lambda_\\phi = {mot['lambda_phi']:.2f}\\text{{ m}}$，纵摇固有周期 $T_\\phi =$ {t_phi_str}",
        r"  $$\phi = 920 \cdot f_p \cdot L^{-0.84} \cdot \left[1.0 + \left(\frac{2.57}{\sqrt{g \cdot L}}\right)^{1.2}\right] \quad (\text{deg})$$",
        f"  代入工况系数 $f_p = {mot['f_p']:.3f}$，算得特征纵摇角幅值: $\\phi =$ {phi_str} (合 {mot['phi_rad']:.4f} rad)",
        "",
        "#### 2. 重心处加速度与特征数推导 (Pt.3 Ch.4 Sec.3 [2.2] / [3.2])",
        r"依据规范规定，船舶基准特征加速度 $a_0$ 及重心处平动与角加速度计算公式如下:",
        r"- **方形系数 $C_B$ 与基准加速度特征数 $a_0$ (Pt.3 Ch.4 Sec.3 [3.2.1])**:",
        r"  $$C_B = \frac{\Delta}{1.025 \cdot L \cdot B \cdot T_{SC}}, \quad a_0 = (1.58 - 0.47 \cdot C_B) \cdot \left(\frac{2.4}{\sqrt{L}} + \frac{34}{L} - \frac{600}{L^2}\right)$$",
        f"  代入船长 $L = {L_val:.1f}\\text{{ m}}$ 与方形系数 $C_B = {cg['C_B']:.4f}$ 算得基准加速度特征数: $a_0 =$ {a0_str}",
        r"- **重心平荡加速度分量 (Pt.3 Ch.4 Sec.3 [2.2.1] ~ [2.2.3])**:",
        r"  - 纵荡加速度 $a_{surge}$:",
        r"    $$a_{surge} = 0.2 \cdot \left(1.6 + \frac{1.5}{\sqrt{g \cdot L}}\right) \cdot f_p \cdot a_0 \cdot g$$",
        f"    代入 $f_{{p,surge}} = {cg['fp_surge']:.3f}$ 算得: $a_{{surge}} = $ " + _f_blue(f"{cg['a_surge']:.3f} m/s²"),
        r"  - 横荡加速度 $a_{sway}$:",
        r"    $$a_{sway} = 0.3 \cdot \left(2.25 - \frac{20.0}{\sqrt{g \cdot L}}\right) \cdot f_p \cdot a_0 \cdot g$$",
        f"    代入 $f_{{p,sway}} = {cg['fp_sway']:.3f}$ 算得: $a_{{sway}} = $ " + _f_blue(f"{cg['a_sway']:.3f} m/s²"),
        r"  - 垂荡加速度 $a_{heave}$:",
        r"    $$a_{heave} = k_{heave} \cdot f_p \cdot a_0 \cdot g$$",
        f"    (其中航速参数 $v = {v_kt:.1f}\\text{{ kn}}$，航速与船长修正系数 $k_{{heave}} = {k_heave_val:.4f}$，代入 $f_{{p,heave}} = {cg['fp_heave']:.3f}$)",
        f"    算得重心垂荡加速度: $a_{{heave}} = $ " + _f_blue(f"{cg['a_heave']:.3f} m/s²"),
        r"- **重心转动角加速度分量 (Pt.3 Ch.4 Sec.3 [2.2.4] ~ [2.2.5])**:",
        r"  - 横摇角加速度 $a_{roll}$:",
        r"    $$a_{roll} = f_p \cdot \theta_{fp=1} \cdot \left(\frac{2\pi}{T_\theta}\right)^2$$",
        f"    (按规范规定，式中 $\\theta_{{fp=1}}$ 采用以 $f_p = 1.0$ 计算的基准横摇角弧度值 {math.radians(theta_deg_fp1):.4f} rad)",
        f"    算得横摇角加速度: $a_{{roll}} = $ " + _f_blue(f"{cg['a_roll']:.4f} rad/s²"),
        r"  - 纵摇角加速度 $a_{pitch}$:",
        r"    $$a_{pitch} = k_{pitch} \cdot f_p \cdot \phi_{fp=1} \cdot \left(\frac{2\pi}{T_\phi}\right)^2$$",
        f"    (按规范规定，式中 $\\phi_{{fp=1}}$ 采用以 $f_p = 1.0$ 计算的基准纵摇角弧度值 {math.radians(phi_deg_fp1):.4f} rad，修正系数 $k_{{pitch}} = {k_pitch_val:.4f}$)",
        f"    算得纵摇角加速度: $a_{{pitch}} = $ " + _f_blue(f"{cg['a_pitch']:.4f} rad/s²"),
        "",
        "#### 3. 空间计算点动态包络加速度推导 (Pt.3 Ch.4 Sec.3 [3.3])",
        f"横摇转动中心高度定义为: $R = \\min\\left(\\frac{{D}}{{4}} + \\frac{{T_{{LC}}}}{{2}}, \\; \\frac{{D}}{{2}}\\right) = {env['R']:.3f}\\text{{ m}}$；",
        f"船长修正系数 $f_L = {f_L_val:.4f}$，基准尺度 $L_0 = \\max(L, 110) = {L0_val:.1f}\\text{{ m}}$。空间计算点处三向包络加速度推导如下:",
        r"- **纵向包络加速度 $a_{x,env}$ (Pt.3 Ch.4 Sec.3 [3.3.2])**:",
        r"  $$a_{x,env} = 0.7 \cdot f_L \cdot \left(0.65 + \frac{2 \cdot z}{7 \cdot T_{SC}}\right) \cdot \sqrt{a_{surge}^2 + \frac{L_0}{325} \cdot \left[g \cdot \sin\phi + a_{pitch} \cdot (z - R)\right]^2}$$",
        f"  代入计算点垂向坐标 $z = {inp['z']:.2f}\\text{{ m}}$ 与运动分量，算得纵向包络加速度: $a_{{x,env}} =$ {ax_str}",
        r"- **横向包络加速度 $a_{y,env}$ (Pt.3 Ch.4 Sec.3 [3.3.3])**:",
        r"  $$a_{y,env} = \left(1.0 - e^{-\frac{B \cdot L}{215 \cdot GM}}\right) \cdot \sqrt{a_{sway}^2 + \left[g \cdot \sin\theta + a_{roll} \cdot (z - R)\right]^2}$$",
        f"  代入初稳性高 $GM = {GM_val:.3f}\\text{{ m}}$ 与回转臂长 $(z - R) = {inp['z'] - env['R']:.2f}\\text{{ m}}$，算得横向包络加速度: $a_{{y,env}} =$ {ay_str}",
        r"- **垂向综合包络加速度 $a_{z,env}$ (Pt.3 Ch.4 Sec.3 [3.3.4])**:",
        f"  - 纵摇垂向分量: $a_{{z,pitch}} = (0.95 + e^{{-L/15}}) \\cdot a_{{pitch}} \\cdot |1.08 \\cdot x - 0.45 \\cdot L| = {a_z_pitch_term:.3f}\\text{{ m/s²}}$",
        f"  - 横摇垂向分量: $a_{{z,roll}} = 1.2 \\cdot a_{{roll}} \\cdot |y| = {a_z_roll_term:.3f}\\text{{ m/s²}}$",
        r"  $$a_{z,env} = \sqrt{a_{heave}^2 + a_{z,pitch}^2 + a_{z,roll}^2}$$",
        f"  算得空间计算点垂向综合包络加速度: $a_{{z,env}} =$ {az_str}",
        f"  (其中纵摇组合分量: $a_{{z,env,pitch}} = \\sqrt{{a_{{heave}}^2 + a_{{z,pitch}}^2}} = {env['a_z_env_pitch']:.3f}\\text{{ m/s²}}$，横摇组合分量: $a_{{z,env,roll}} = \\sqrt{{a_{{heave}}^2 + a_{{z,roll}}^2}} = {env['a_z_env_roll']:.3f}\\text{{ m/s²}}$)",
        "",
        "##### DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1 动态包络加速度 6 种标准组合矩阵",
        "",
        "> 注 ¹⁾: 组合 2 / 4 / 6 (Head sea 2 / Beam sea 2 / Oblique sea 2) 仅适用于上拔/起浮工况 (uplift conditions)；水平加速度按产生最大结构响应的方向施加。",
        "",
        "| 组合序号 | 组合工况特征描述 | 纵向 $a_X$ (m/s²) | 横向 $a_Y$ (m/s²) | 垂向 $a_Z$ (m/s²) |",
        "| :---: | :--- | :---: | :---: | :---: |",
    ]

    for row in env["env_table"]:
        lines.append(f"| {row['comb_id']} | {row['desc']} | {row['a_x']:.3f} | {row['a_y']:.3f} | {row['a_z']:.3f} |")

    lines.extend([
        "",
        "#### 4. 22 种动态载荷工况瞬时加速度推导与明细表 (Pt.3 Ch.4 Sec.4)",
        "",
        r"依据规范规定，空间任意计算点 $(x, y, z)$ 在各动态载荷工况下的瞬时加速度计算公式为:",
        r"$$a_X = f_\beta \cdot \left[ -C_{XG} \cdot g \cdot \sin\phi + C_{XS} \cdot a_{surge} + C_{XP} \cdot a_{pitch} \cdot (z - R) \right]$$",
        r"$$a_Y = f_\beta \cdot \left[ C_{YG} \cdot g \cdot \sin\theta + C_{YS} \cdot a_{sway} - C_{YR} \cdot a_{roll} \cdot (z - R) \right]$$",
        r"$$a_Z = f_\beta \cdot \left[ C_{ZH} \cdot a_{heave} + C_{ZR} \cdot a_{roll} \cdot y - C_{ZP} \cdot a_{pitch} \cdot (x - 0.45 \cdot L) \right]$$",
        r"其中: 航向修正系数 $f_\beta$ 针对迎浪 (HSM, HSA, FSM) 取 $1.0$，横浪 (BSR, BSP) 取 $0.8$，斜浪 (OST, OSA) 取 $1.0$；$C_{XS} \sim C_{ZP}$ 为由吃水比 $f_T$ 与船长确定的动态相关系数矩阵。",
        "",
        "| 序号 | 工况代号 | 工况全称与特征 | 海况类型 | 浪向系数 $f_\\beta$ | $a_X$ (m/s²) | $a_Y$ (m/s²) | $a_Z$ (m/s²) |",
        "| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ])

    for c in res["dynamic_cases"]:
        lines.append(f"| {c['index']} | `{c['code']}` | {c['name_cn']} | {c['sea_state']} | {c['f_beta']:.2f} | {c['a_X']:.3f} | {c['a_Y']:.3f} | {c['a_Z']:.3f} |")

    lines.extend([
        "",
        "### 四、空间加速度与运动极值指标汇总表",
        "",
        "| 校核考核项目 | 规范符号 | 计算包络极值 | 22 动态工况最大响应 | 控制工况代号 | 规范章节依据 |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
        f"| 空间点纵向加速度 | $a_X$ | {ax_str} | {ext['max_abs_aX']:.3f} m/s² | `{ext['critical_case_X']}` | Pt.3 Ch.4 Sec.3 [3.3.2] |",
        f"| 空间点横向加速度 | $a_Y$ | {ay_str} | {ext['max_abs_aY']:.3f} m/s² | `{ext['critical_case_Y']}` | Pt.3 Ch.4 Sec.3 [3.3.3] |",
        f"| 空间点垂向加速度 | $a_Z$ | {az_str} | {ext['max_abs_aZ']:.3f} m/s² | `{ext['critical_case_Z']}` | Pt.3 Ch.4 Sec.3 [3.3.4] |",
        f"| 船舶横摇运动幅值 | $\\theta$ | {theta_str} | 周期: {t_theta_str} | - | Pt.3 Ch.4 Sec.3 [2.1.1] |",
        f"| 船舶纵摇运动幅值 | $\\phi$ | {phi_str} | 周期: {t_phi_str} | - | Pt.3 Ch.4 Sec.3 [2.1.2] |",
    ])

    return "\n".join(lines)


# =============================================================================
# 3. 专业 Word (.docx) 计算书导出
# =============================================================================
def _apply_run_font(run, font_name_ascii="Arial", font_name_east="宋体", size_pt=10, bold=False, color_rgb=(0, 0, 0)):
    """设置 Word 文本运行块的中英文字体"""
    run.font.name = font_name_ascii
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.font.color.rgb = RGBColor(*color_rgb)
    rPr = run._r.get_or_add_rPr()
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:ascii'), font_name_ascii)
    rFonts.set(qn('w:hAnsi'), font_name_ascii)
    rFonts.set(qn('w:eastAsia'), font_name_east)
    rPr.append(rFonts)


def _set_cell_background(cell, fill_hex="F1F5F9"):
    """设置单元格背景颜色"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def _set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """设置单元格内部边距"""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)


def _set_table_borders(table, color="D1D5DB", sz="4"):
    """为表格设置简约浅灰边框"""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def generate_ship_motion_docx(
    title: str,
    input_data: Dict[str, Any],
    result_data: Dict[str, Any],
) -> io.BytesIO:
    """生成排版精美、表格整洁的船舶运动与加速度计算 Word (.docx) 文档"""
    doc = docx.Document()

    # 边距设置
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)

    display_title = title or "船舶运动与空间加速度场规范计算书"

    # 1. 主标题
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run(display_title)
    _apply_run_font(title_run, font_name_ascii="Arial", font_name_east="黑体", size_pt=16, bold=True, color_rgb=(15, 23, 42))

    # 2. 副标题
    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = sub_p.add_run(f"规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4  |  生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    _apply_run_font(sub_run, font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=False, color_rgb=(100, 116, 139))

    # 3. 评定结论
    status_p = doc.add_paragraph()
    status_run = status_p.add_run("评定状态: [ 计算完成 (CALCULATED) ]")
    _apply_run_font(status_run, font_name_ascii="Arial", font_name_east="黑体", size_pt=11, bold=True, color_rgb=(22, 101, 52))

    env = result_data.get("envelope", {})
    mot = result_data.get("motions", {})
    ext = result_data.get("extremes", {})
    cg = result_data.get("cg_accelerations", {})

    h1 = doc.add_paragraph()
    _apply_run_font(h1.add_run("一、校核判定结论"), font_name_ascii="Arial", font_name_east="黑体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    bullets = [
        f"空间计算点位置: x = {input_data.get('x', 50.0):.1f} m (距AP), y = {input_data.get('y', 10.0):.1f} m (距CL), z = {input_data.get('z', 12.0):.1f} m (距BL)",
        f"纵向包络加速度 a_x_env = {env.get('a_x_env', 0.0):.3f} m/s² (控制纵向载荷设计)",
        f"横向包络加速度 a_y_env = {env.get('a_y_env', 0.0):.3f} m/s² (控制横向载荷设计)",
        f"垂向包络加速度 a_z_env = {env.get('a_z_env', 0.0):.3f} m/s² (纵摇分量: {env.get('a_z_env_pitch', 0.0):.3f} m/s², 横摇分量: {env.get('a_z_env_roll', 0.0):.3f} m/s²)",
        f"横摇自然周期 T_θ = {mot.get('T_theta', 0.0):.3f} s, 特征横摇角 θ = {mot.get('theta_deg', 0.0):.2f}°",
        f"纵摇自然周期 T_φ = {mot.get('T_phi', 0.0):.3f} s, 特征纵摇角 φ = {mot.get('phi_deg', 0.0):.2f}°",
        f"22 动态载荷工况瞬时极值控制: a_X 极值 = {ext.get('max_abs_aX', 0.0):.3f} m/s² ({ext.get('critical_case_X', '-')}), a_Y 极值 = {ext.get('max_abs_aY', 0.0):.3f} m/s² ({ext.get('critical_case_Y', '-')}), a_Z 极值 = {ext.get('max_abs_aZ', 0.0):.3f} m/s² ({ext.get('critical_case_Z', '-')})",
    ]
    for b in bullets:
        bp = doc.add_paragraph(style='List Bullet')
        _apply_run_font(bp.add_run(b), font_name_ascii="Arial", font_name_east="宋体", size_pt=10, color_rgb=(51, 65, 85))

    # 4. 设计输入参数表
    h2 = doc.add_paragraph()
    _apply_run_font(h2.add_run("二、设计输入参数表"), font_name_ascii="Arial", font_name_east="黑体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    inp_table_data = [
        ("规范船长 L", "L", f"{input_data.get('L', 180.0):.1f}", "m"),
        ("船体型宽 B", "B", f"{input_data.get('B', 32.2):.1f}", "m"),
        ("船体型深 D", "D", f"{input_data.get('D', 19.0):.1f}", "m"),
        ("夏季吃水 T_SC", "T_{SC}", f"{input_data.get('T_sc', 11.0):.1f}", "m"),
        ("评估吃水 T_LC", "T_{LC}", f"{input_data.get('T_lc', 9.0):.1f}", "m"),
        ("排水量 Delta", "Delta", f"{input_data.get('Delta', 0.0):.1f}", "t"),
        ("方形系数 C_B", "C_B", f"{cg.get('C_B', 0.80):.4f}", "-"),
        ("初稳性高 GM", "GM", f"{input_data.get('GM', 0.0):.3f}", "m (基准值: 一般0.07B / 油船0.12B / 集装箱船0.05~0.11B, ≥0.05B)"),
        ("横摇回转半径 kr", "k_r", f"{input_data.get('kr', 0.0):.3f}", "m (基准值: 一般0.39B / 压载油船0.35B)"),
        ("航行工况系数 f_ps", "f_{ps}", f"{input_data.get('f_ps', 1.0):.2f}", "-"),
        ("舭龙骨系数 f_BK", "f_{BK}", f"{input_data.get('f_BK', 1.0):.2f}", "-"),
        ("计算点纵向坐标 x", "x", f"{input_data.get('x', 50.0):.2f}", "m (距AP)"),
        ("计算点横向坐标 y", "y", f"{input_data.get('y', 10.0):.2f}", "m (距CL)"),
        ("计算点垂向坐标 z", "z", f"{input_data.get('z', 12.0):.2f}", "m (距BL)"),
    ]

    t1 = doc.add_table(rows=len(inp_table_data) + 1, cols=4)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t1)

    headers1 = ["参数名称", "符号", "设定数值", "单位 / 说明"]
    for col_idx, htext in enumerate(headers1):
        cell = t1.cell(0, col_idx)
        _set_cell_background(cell, "F1F5F9")
        _set_cell_margins(cell, 120, 120, 140, 140)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _apply_run_font(p.add_run(htext), font_name_ascii="Arial", font_name_east="黑体", size_pt=10, bold=True, color_rgb=(15, 23, 42))

    for row_idx, row_vals in enumerate(inp_table_data, start=1):
        for col_idx, val_str in enumerate(row_vals):
            cell = t1.cell(row_idx, col_idx)
            _set_cell_margins(cell, 80, 80, 120, 120)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx in [1, 2] else WD_ALIGN_PARAGRAPH.LEFT
            bold_flag = (col_idx == 2)
            color = (15, 23, 42) if bold_flag else (71, 85, 105)
            _apply_run_font(p.add_run(val_str), font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=bold_flag, color_rgb=color)

    # 5. DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1 包络组合表
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before = Pt(14)
    _apply_run_font(h3.add_run("三、DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1 包络组合矩阵表"), font_name_ascii="Arial", font_name_east="黑体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    env_table_data = env.get("env_table", [])
    t2 = doc.add_table(rows=len(env_table_data) + 1, cols=5)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t2)

    headers2 = ["组合序号", "组合工况特征描述", "纵向 a_X (m/s²)", "横向 a_Y (m/s²)", "垂向 a_Z (m/s²)"]
    for col_idx, htext in enumerate(headers2):
        cell = t2.cell(0, col_idx)
        _set_cell_background(cell, "F1F5F9")
        _set_cell_margins(cell, 120, 120, 140, 140)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _apply_run_font(p.add_run(htext), font_name_ascii="Arial", font_name_east="黑体", size_pt=10, bold=True, color_rgb=(15, 23, 42))

    for row_idx, row in enumerate(env_table_data, start=1):
        vals = [str(row.get("comb_id", "")), str(row.get("desc", "")), f"{row.get('a_x', 0.0):.3f}", f"{row.get('a_y', 0.0):.3f}", f"{row.get('a_z', 0.0):.3f}"]
        for col_idx, val_str in enumerate(vals):
            cell = t2.cell(row_idx, col_idx)
            _set_cell_margins(cell, 80, 80, 120, 120)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if col_idx == 1 else WD_ALIGN_PARAGRAPH.CENTER
            bold_flag = (col_idx >= 2)
            color = (220, 38, 38) if bold_flag else (71, 85, 105)
            _apply_run_font(p.add_run(val_str), font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=bold_flag, color_rgb=color)

    # 6. 关键指标汇总
    h4 = doc.add_paragraph()
    h4.paragraph_format.space_before = Pt(14)
    _apply_run_font(h4.add_run("四、空间加速度与运动极值指标汇总"), font_name_ascii="Arial", font_name_east="黑体", size_pt=13, bold=True, color_rgb=(30, 41, 59))

    summary_items = [
        ("空间点纵向加速度", "a_X", f"{env.get('a_x_env', 0.0):.3f} m/s²", f"{ext.get('max_abs_aX', 0.0):.3f} m/s² ({ext.get('critical_case_X', '-')})"),
        ("空间点横向加速度", "a_Y", f"{env.get('a_y_env', 0.0):.3f} m/s²", f"{ext.get('max_abs_aY', 0.0):.3f} m/s² ({ext.get('critical_case_Y', '-')})"),
        ("空间点垂向加速度", "a_Z", f"{env.get('a_z_env', 0.0):.3f} m/s²", f"{ext.get('max_abs_aZ', 0.0):.3f} m/s² ({ext.get('critical_case_Z', '-')})"),
        ("船舶横摇固有运动", "θ / T_θ", f"{mot.get('theta_deg', 0.0):.2f}°", f"自然周期: {mot.get('T_theta', 0.0):.3f} s"),
        ("船舶纵摇固有运动", "φ / T_φ", f"{mot.get('phi_deg', 0.0):.2f}°", f"自然周期: {mot.get('T_phi', 0.0):.3f} s"),
    ]

    t3 = doc.add_table(rows=len(summary_items) + 1, cols=4)
    t3.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t3)

    headers3 = ["校核考核项目", "符号", "计算包络极值", "22 动态工况响应 / 周期"]
    for col_idx, htext in enumerate(headers3):
        cell = t3.cell(0, col_idx)
        _set_cell_background(cell, "F1F5F9")
        _set_cell_margins(cell, 120, 120, 140, 140)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _apply_run_font(p.add_run(htext), font_name_ascii="Arial", font_name_east="黑体", size_pt=10, bold=True, color_rgb=(15, 23, 42))

    for row_idx, row_vals in enumerate(summary_items, start=1):
        for col_idx, val_str in enumerate(row_vals):
            cell = t3.cell(row_idx, col_idx)
            _set_cell_margins(cell, 80, 80, 120, 120)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx in [1, 2] else WD_ALIGN_PARAGRAPH.LEFT
            bold_flag = (col_idx == 2)
            color = (220, 38, 38) if bold_flag else (71, 85, 105)
            _apply_run_font(p.add_run(val_str), font_name_ascii="Arial", font_name_east="宋体", size_pt=9.5, bold=bold_flag, color_rgb=color)

    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out


# =============================================================================
# 4. Excel 批量多点模板与计算
# =============================================================================
def generate_motion_batch_template() -> bytes:
    """生成包含多计算点空间坐标的标准 Excel 填报模板"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df = pd.DataFrame([
            {
                "Point_Name": "Point 1 (货舱前壁甲板)",
                "x": 140.0, "y": 12.0, "z": 18.0,
                "L": 180.0, "B": 32.2, "D": 19.0, "T_sc": 11.0, "T_lc": 9.0,
                "GM": 2.254, "kr": 12.558, "f_ps": 1.0, "f_BK": 1.0, "is_fatigue": False
            },
            {
                "Point_Name": "Point 2 (货舱中部底部)",
                "x": 90.0, "y": 0.0, "z": 2.0,
                "L": 180.0, "B": 32.2, "D": 19.0, "T_sc": 11.0, "T_lc": 9.0,
                "GM": 2.254, "kr": 12.558, "f_ps": 1.0, "f_BK": 1.0, "is_fatigue": False
            },
            {
                "Point_Name": "Point 3 (艉部机舱顶)",
                "x": 30.0, "y": 8.0, "z": 22.0,
                "L": 180.0, "B": 32.2, "D": 19.0, "T_sc": 11.0, "T_lc": 9.0,
                "GM": 2.254, "kr": 12.558, "f_ps": 1.0, "f_BK": 1.0, "is_fatigue": False
            },
            {
                "Point_Name": "Point 4 (疲劳评估工况)",
                "x": 120.0, "y": 14.0, "z": 15.0,
                "L": 180.0, "B": 32.2, "D": 19.0, "T_sc": 11.0, "T_lc": 9.0,
                "GM": 2.254, "kr": 12.558, "f_ps": 0.5, "f_BK": 1.0, "is_fatigue": True
            },
        ])
        df.to_excel(writer, sheet_name="Motion_Points", index=False)
    return output.getvalue()


def process_motion_batch_calculation(file_bytes: bytes) -> Dict[str, Any]:
    """批量计算 Excel 中的多个空间点，返回结构化列表与回写后的 Excel 二进制数据"""
    excel_file = io.BytesIO(file_bytes)
    xls = pd.ExcelFile(excel_file, engine='openpyxl')
    out_io = io.BytesIO()

    records = []

    with pd.ExcelWriter(out_io, engine='openpyxl') as writer:
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            calc_results = []
            for idx, row in df.iterrows():
                pt_name = str(row.get("Point_Name", f"Point {idx+1}"))
                inp_dict = {
                    "x": float(row.get("x", 50.0)),
                    "y": float(row.get("y", 10.0)),
                    "z": float(row.get("z", 12.0)),
                    "L": float(row.get("L", 180.0)),
                    "B": float(row.get("B", 32.2)),
                    "D": float(row.get("D", 19.0)),
                    "T_sc": float(row.get("T_sc", 11.0)),
                    "T_lc": float(row.get("T_lc", 9.0)),
                    "GM": float(row.get("GM", 0.07 * float(row.get("B", 32.2)))),
                    "kr": float(row.get("kr", 0.39 * float(row.get("B", 32.2)))),
                    "f_ps": float(row.get("f_ps", 1.0)),
                    "f_BK": float(row.get("f_BK", 1.0)),
                    "is_fatigue": bool(row.get("is_fatigue", False)),
                }
                res = calculate_ship_motion_service(inp_dict)
                env = res["envelope"]
                mot = res["motions"]
                ext = res["extremes"]

                item = {
                    "Point_Name": pt_name,
                    "x (m)": inp_dict["x"],
                    "y (m)": inp_dict["y"],
                    "z (m)": inp_dict["z"],
                    "a_x_env (m/s2)": env["a_x_env"],
                    "a_y_env (m/s2)": env["a_y_env"],
                    "a_z_env (m/s2)": env["a_z_env"],
                    "T_theta (s)": mot["T_theta"],
                    "theta (deg)": mot["theta_deg"],
                    "T_phi (s)": mot["T_phi"],
                    "phi (deg)": mot["phi_deg"],
                    "max_aX_case": f"{ext['max_abs_aX']:.3f} ({ext['critical_case_X']})",
                    "max_aY_case": f"{ext['max_abs_aY']:.3f} ({ext['critical_case_Y']})",
                    "max_aZ_case": f"{ext['max_abs_aZ']:.3f} ({ext['critical_case_Z']})",
                    "status": "PASS",
                }
                records.append(item)
                calc_results.append({
                    "纵向包络加速度_ax_env(m/s2)": env["a_x_env"],
                    "横向包络加速度_ay_env(m/s2)": env["a_y_env"],
                    "垂向包络加速度_az_env(m/s2)": env["a_z_env"],
                    "横摇固有周期_Ttheta(s)": mot["T_theta"],
                    "横摇幅值_theta(deg)": mot["theta_deg"],
                    "纵摇固有周期_Tphi(s)": mot["T_phi"],
                    "纵摇幅值_phi(deg)": mot["phi_deg"],
                    "22工况最大纵向加速度": f"{ext['max_abs_aX']:.3f} ({ext['critical_case_X']})",
                    "22工况最大横向加速度": f"{ext['max_abs_aY']:.3f} ({ext['critical_case_Y']})",
                    "22工况最大垂向加速度": f"{ext['max_abs_aZ']:.3f} ({ext['critical_case_Z']})",
                })

            res_df = pd.concat([df, pd.DataFrame(calc_results)], axis=1)
            res_df.to_excel(writer, sheet_name=sheet_name, index=False)

    return {
        "records": records,
        "excel_bytes": out_io.getvalue(),
        "total_count": len(records),
    }
