"""
Special Scantling Rules Module (特殊规范要求 - 构件尺寸与应力校核核心算法)
=============================================================================
本模块根据 DNV 规范 (及 thickness.docx 文件规定)，封装特殊规范要求下（以艏部抨击载荷 Bow Impact 为典型场景）
的三种关键构件尺寸计算与应力校核通用公式：
1. 板格 (Plating):
   - 外板 (Side Shell Plating) 与 舷墙板 (Bulwark Plating) 的最小净板厚与毛板厚计算。
   - 板格长宽比及曲率修正系数 ka (支持平板与曲板半径 R 计算)。
2. 骨材与舷墙撑板 (Stiffeners & Bulwark Stays):
   - 骨材腹板最小净厚度 tw 计算 (剪力要求)。
   - 骨材塑性剖面模数 Zpl 计算 (考虑高剪力弯矩折减附加项)。
   - 舷墙撑板 (Bulwark Stays) 剖面模数计算。
3. 主要支撑构件 (Primary Supporting Members, PSM):
   - PSM 腹板最小净厚度 tw 计算 (防止局部失稳)。
   - PSM 剖面模数 Zreq 与有效剪切面积 Ashr_req 计算。
   - PSM 腹板正应力 sigma 与剪应力 tau 计算与应力校核。
   - PSM 腹板局部板格屈曲正应力 (sigma_x, sigma_y) 计算 (考虑倾角 phi_s, 腹板夹角 phi_w, 开孔折减 fp)。

本模块完全独立于 UI，可作为通用算法库被任何计算板块、脚本或报告模块复用。
"""

import math
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Tuple


# ============================================================================
# 数据类定义 (Results Data Structures)
# ============================================================================

@dataclass
class PlatingScantlingResult:
    """板格最小厚度计算结果"""
    member_type: str            # "side_shell" 或 "bulwark"
    P_FB: float                 # 艏部冲击基础压力 (kN/m^2)
    P_pl: float                 # 板格计算设计压力 (kN/m^2)
    b: float                    # 短边跨距 (mm)
    a: float                    # 长边跨距 (mm)
    curvature_type: str         # "flat" 或 "curved"
    R_curve: Optional[float]    # 曲率半径 (mm), 若为曲板
    k_a1: float                 # 曲率与长宽比项 1
    k_a2: float                 # 长宽比修正项 2 (clamp[0.4, 1.0])
    k_a: float                  # 综合系数 ka = (ka1 - 0.25*ka2)^2
    C_d: float                  # 容许系数, 规范给定 1.5
    R_eH: float                 # 材料屈服极限 (N/mm^2)
    t_net: float                # 最小净板厚要求 (mm)
    t_corr: float               # 腐蚀裕量 (mm)
    t_gross_req: float          # 最小毛板厚要求 (mm)
    t_provided_gross: Optional[float] = None  # 用户提供的实际毛板厚 (mm)
    t_provided_net: Optional[float] = None    # 实际净板厚 (mm)
    ratio: Optional[float] = None             # 裕量比 = t_provided_net / t_net
    is_compliant: Optional[bool] = None       # 校核是否合格
    formula_latex: str = ""                   # 核心计算公式表示
    notes: str = ""                           # 补充说明


@dataclass
class StiffenerScantlingResult:
    """骨材与舷墙撑板计算结果"""
    is_stay: bool               # True 表示舷墙撑板，False 表示普通壳板加强筋
    P_FB: float                 # 艏部冲击基础压力 (kN/m^2)
    P_st: float                 # 骨材设计冲击压力 (kN/m^2)
    s: float                    # 骨材间距 (m)
    l_bdg: float                # 弯曲跨距 (m)
    l_shr: float                # 剪切跨距 (m)
    f_pl: float                 # 塑性弯矩系数 (规范默认 16)
    f_shr: float                # 剪力分布系数 (规范默认 0.7)
    R_eH: float                 # 材料屈服极限 (N/mm^2)
    tau_eH: float               # 剪切屈服极限 tau_eH = R_eH / sqrt(3) (N/mm^2)
    d_shr: float                # 有效剪切高度 (mm)
    h_w: float = 0.0            # 腹板高度 (mm)
    t_p: float = 0.0            # 附连带板净厚度 (mm)
    n_s: float = 2.0            # 端部支撑系数 (默认 2)
    t_w_req: float = 0.0        # 骨材腹板最小净厚度要求 (mm)
    Z_pl_req: float = 0.0       # 骨材塑性剖面模数总需求 (cm^3)
    Z_pl_bend: float = 0.0      # 弯矩贡献项 (cm^3)
    Z_pl_shear_add: float = 0.0 # 剪力折减附加项 (cm^3)
    # 若为撑板 (Bulwark Stay)
    Z_stay_req: Optional[float] = None  # 撑板要求剖面模数 (cm^3)
    # 实际校核输入与结果
    t_w_act: Optional[float] = None     # 实际腹板厚度 (mm)
    Z_act: Optional[float] = None       # 实际剖面模数 (cm^3)
    t_w_compliant: Optional[bool] = None
    Z_compliant: Optional[bool] = None
    ratio_tw: Optional[float] = None
    ratio_Z: Optional[float] = None
    # 实际有效净塑性模数公式推导与型材截面参数 (DNV Pt.3 Ch.3 Sec.1 [1.4.1] & [1.4.5])
    profile_type: str = "bulb"          # 型材类型: "bulb", "flat_bar", "T", "angle"
    Z_pl_calc: Optional[float] = None   # 由截面尺寸公式算得的有效净塑性模数 (cm^3)
    gamma: float = 1.0                  # 侧扭屈曲综合折减系数
    beta: float = 0.5                   # 侧扭屈曲系数
    h_w_eq: float = 0.0                 # 等效/计算腹板高度 (mm)
    b_f_eq: float = 0.0                 # 等效/计算面板宽度 (mm)
    t_f_eq: float = 0.0                 # 等效/计算面板净厚度 (mm)
    A_f_eq: float = 0.0                 # 等效/计算面板截面积 (mm^2)
    phi_w_deg: float = 90.0             # 腹板夹角 (deg)
    notes: str = ""


@dataclass
class PSMScantlingResult:
    """主要支撑构件 (PSM) 尺寸与应力校核结果"""
    P_FB: float                 # 艏部冲击基础压力 (kN/m^2)
    P_PSM: float                # PSM 设计抨击压力 (kN/m^2), 0.4 * P_FB
    l_1: float                  # 相邻主构件跨距 1 (m)
    l_2: float                  # 相邻主构件跨距 2 (m)
    S: float                    # 支撑构件间距 S = (l1 + l2) / 2 (m)
    l_bdg: float                # 有效弯曲跨长 (m)
    l_shr: float                # 有效剪切跨长 (m)
    b_panel: float              # 腹板未加强板格宽度 (mm)
    f_bdg: float                # 弯矩系数 (Table 1, 且 >= 10.0)
    f_shr: float                # 剪力系数 (Table 1)
    R_eH: float                 # 屈服极限 (N/mm^2)
    tau_eH: float               # 剪切屈服极限 (N/mm^2)
    # 构件尺寸需求
    t_w_min: float              # 腹板最小净厚度 (mm)
    Z_req: float                # 要求的剖面模数 (cm^3)
    A_shr_req: float            # 要求的有效剪切面积 (cm^2)
    # 应力校核 (基于用户输入的实际构件属性)
    Z_off: Optional[float] = None        # 实际提供的剖面模数 (cm^3)
    A_shr_off: Optional[float] = None    # 实际提供的有效剪切面积 (cm^2)
    A_shr_0: Optional[float] = None      # 基准垂直剪切面积 (cm^2), (hw + tf + tp) * tw * 10^-2
    h_w: Optional[float] = None          # 实际腹板高度 hw (mm)
    t_f: Optional[float] = None          # 实际面板厚度 tf (mm)
    t_p: Optional[float] = None          # 附连带板净厚度 tp (mm)
    b_f: Optional[float] = None          # 实际面板净宽 bf (mm)
    b_p: Optional[float] = None          # 附连带板有效宽度 bp (mm)
    t_w_act: Optional[float] = None      # 实际腹板净厚度 tw (mm)
    Z_off_calc: Optional[float] = None   # 理论推导组合截面抗弯模数 (cm^3)
    z_NA: Optional[float] = None         # 组合截面中性轴高度 (mm, 自带板外底面起算)
    Iy_cm4: Optional[float] = None       # 组合截面惯性矩 (cm^4)
    sigma_act: Optional[float] = None    # 面板处腹板压应力 (N/mm^2)
    sigma_perm: Optional[float] = None   # 许用压应力 (N/mm^2, 规范准则 ReH)
    tau_act: Optional[float] = None      # 腹板剪应力 (N/mm^2)
    tau_perm: Optional[float] = None     # 许用剪应力 (N/mm^2, tau_eH)
    stress_compliant: Optional[bool] = None
    tw_compliant: Optional[bool] = None
    # 局部板格屈曲正应力
    buckling_stress_x: Optional[float] = None  # sigma_x (N/mm^2)
    buckling_stress_y: Optional[float] = None  # sigma_y (N/mm^2)
    notes: str = ""


# ============================================================================
# 1. 板格计算公式 (Plating Scantling Rules)
# ============================================================================

def calculate_ka(b: float, a: float, curvature_type: str = "flat", R: Optional[float] = None) -> Tuple[float, float, float]:
    """
    计算板格长宽比及曲率修正系数 ka。

    规范公式:
        ka = (ka1 - 0.25 * ka2)^2
        ka2 = clamp(b / a, 0.4, 1.0)
        平板 (flat): ka1 = 1.1
        曲板 (curved): ka1 = clamp(1.95 * (b / (1000 * R))^0.25, 1.1, 1.16)

    参数:
        b: 板格短边长度 (mm)
        a: 板格长边长度 (mm)
        curvature_type: "flat" (平板) 或 "curved" (曲板)
        R: 曲率半径 (mm), 当为曲板时需大于 0

    返回:
        (ka, ka1, ka2)
    """
    if a <= 0 or b <= 0:
        raise ValueError("板格尺寸 a 和 b 必须大于 0")

    # 规范长宽比: b <= a，若用户颠倒则自动修正
    span_short = min(b, a)
    span_long = max(b, a)

    aspect_ratio = span_short / span_long
    ka2 = max(0.4, min(1.0, aspect_ratio))

    if curvature_type.lower() == "curved" and R and R > 0:
        # 单位统一以毫米 (mm) 计算:
        # 若输入 R <= 50 则视为米 (m) 并折算为毫米 (r_mm = R * 1000)
        # 若输入 R > 50 则直接作为毫米 (mm)
        r_mm = float(R) * 1000.0 if float(R) <= 50.0 else float(R)
        val = 1.95 * ((span_short / r_mm) ** 0.25)
        ka1 = max(1.1, min(1.16, val))
    else:
        ka1 = 1.1

    ka = (ka1 - 0.25 * ka2) ** 2
    return ka, ka1, ka2


def calculate_plating_scantling(
    P_FB: float,
    b: float,
    a: float,
    member_type: str = "side_shell",
    curvature_type: str = "flat",
    R: Optional[float] = None,
    R_eH: float = 235.0,
    C_d: float = 1.5,
    t_corr: float = 1.5,
    t_provided_gross: Optional[float] = None
) -> PlatingScantlingResult:
    """
    根据 thickness.docx 第 3.1.1 节计算板格最小净厚度与毛厚度，并进行校核。

    公式:
        t = 0.0158 * ka * b * sqrt(P_pl / (Cd * ReH))  (mm)
        外板 (Side Shell): P_pl = P_FB
        舷墙板 (Bulwark): P_pl = 0.5 * P_FB
    """
    if P_FB < 0:
        raise ValueError("冲击压力 P_FB 必须大于等于 0")
    if R_eH <= 0:
        raise ValueError("材料屈服极限 R_eH 必须大于 0")

    is_bulwark = (member_type.lower() == "bulwark")
    P_pl = 0.5 * P_FB if is_bulwark else float(P_FB)

    ka, ka1, ka2 = calculate_ka(b=b, a=a, curvature_type=curvature_type, R=R)

    # 核心公式计算净板厚 (mm)
    if C_d * R_eH > 0 and P_pl >= 0:
        t_net = 0.0158 * ka * min(b, a) * math.sqrt(P_pl / (C_d * R_eH))
    else:
        t_net = 0.0

    t_gross_req = t_net + t_corr

    # 校核实际板厚
    ratio = None
    is_compliant = None
    t_provided_net = None
    if t_provided_gross is not None and t_provided_gross > 0:
        t_provided_net = max(0.0, t_provided_gross - t_corr)
        if t_net > 0:
            ratio = t_provided_net / t_net
            is_compliant = (t_provided_net >= t_net)
        else:
            ratio = 999.0
            is_compliant = True

    formula_latex = r"t = 0.0158 \cdot k_a \cdot b \cdot \sqrt{\frac{P_{pl}}{C_d \cdot R_{eH}}}"

    notes = (
        f"构件: {'舷墙板 (Bulwark)' if is_bulwark else '舷侧外板 (Side Shell)'}, "
        f"P_pl = {P_pl:.2f} kN/m², ka = {ka:.4f} (ka1={ka1:.4f}, ka2={ka2:.4f}), "
        f"Cd = {C_d}, ReH = {R_eH} N/mm²。"
    )

    return PlatingScantlingResult(
        member_type=member_type,
        P_FB=P_FB,
        P_pl=P_pl,
        b=min(b, a),
        a=max(b, a),
        curvature_type=curvature_type,
        R_curve=R,
        k_a1=ka1,
        k_a2=ka2,
        k_a=ka,
        C_d=C_d,
        R_eH=R_eH,
        t_net=round(t_net, 3),
        t_corr=t_corr,
        t_gross_req=round(t_gross_req, 3),
        t_provided_gross=t_provided_gross,
        t_provided_net=round(t_provided_net, 3) if t_provided_net is not None else None,
        ratio=round(ratio, 3) if ratio is not None else None,
        is_compliant=is_compliant,
        formula_latex=formula_latex,
        notes=notes
    )


# ============================================================================
# 2. 骨材与舷墙撑板计算公式 (Stiffeners & Bulwark Stays)
# ============================================================================

def convert_bulb_to_equivalent_angle(
    bhw: float,
    btw: float
) -> Tuple[float, float, float, float]:
    """
    根据 DNV Pt.3 Ch.3 Sec.1 [1.4.1]，将球扁钢 (HP Bulb profile) 转换为等效角钢 (Equivalent angle profile) 几何尺寸。

    参数:
        bhw: 球扁钢公称高度 (mm)
        btw: 球扁钢公称腹板厚度 (mm)

    返回:
        (hw, tw, bf, tf) 均为毫米 (mm)
        - hw: 等效角钢腹板高度
        - tw: 等效角钢腹板厚度 (= btw)
        - bf: 等效角钢面板宽度
        - tf: 等效角钢面板厚度
    """
    if bhw <= 0 or btw <= 0:
        return 0.0, 0.0, 0.0, 0.0

    hw = bhw - (bhw / 9.2) + 2.0
    alpha = 1.1 + ((120.0 - bhw) ** 2) / 3000.0 if bhw <= 120.0 else 1.0
    bf = alpha * (btw + (bhw / 6.7) - 2.0)
    tf = (bhw / 9.2) - 2.0
    tw = btw

    return hw, tw, bf, tf


def calculate_effective_plastic_section_modulus(
    h_w: float,
    t_w: float,
    t_p: float,
    l_bdg: float,
    profile_type: str = "bulb",
    b_f: Optional[float] = None,
    t_f: Optional[float] = None,
    phi_w_deg: float = 90.0,
    has_tripping_bracket: bool = False,
    d_e: float = 0.0
) -> Tuple[float, Dict[str, Any]]:
    """
    根据 DNV Pt.3 Ch.3 Sec.1 [1.4.5] 计算骨材有效净塑性剖面模数 Z_pl (cm^3)。

    公式:
        For 75 deg <= phi_w <= 90 deg:
            Z_pl = (hw * tw * (hw + tp)) / 2000 + ((2*gamma - 1) * Af * (hf_ctr + tp / 2)) / 1000
        For phi_w < 75 deg:
            Z_pl = (hw * tw * (hw + tp) * sin(phi_w)) / 2000
                 + ((2*gamma - 1) * Af * [(hf_ctr + tp / 2) * sin(phi_w) - bf_ctr * cos(phi_w)]) / 1000
        其中:
            gamma = (1 + sqrt(3 + 12*beta)) / 4
            beta = (tw^2 * l_bdg^2 / (80 * bf^2 * tf * hf_ctr)) * 10^6 + tw / (2 * bf) (无防倾肘板 L型材，<= 0.5)
            beta = 0.5 (其他情况，如设置防倾肘板、T型材、扁钢等)

    参数:
        h_w: 腹板高度或球扁钢公称高度 bhw (mm)
        t_w: 腹板净厚度或球扁钢厚度 (mm)
        t_p: 附连带板净厚度 (mm)
        l_bdg: 有效弯曲跨长 (m 或 mm，内部自动适配为 m)
        profile_type: 型材类型 ("bulb"/"hp", "flat_bar"/"fb", "t", "angle"/"l")
        b_f: 面板宽度 (mm, 若为 bulb 或 flat_bar 则内部自动确定)
        t_f: 面板净厚度 (mm, 若为 bulb 或 flat_bar 则内部自动确定)
        phi_w_deg: 腹板倾角 (deg, 默认 90.0)
        has_tripping_bracket: 是否有跨中防倾肘板 (布设肘板时 beta=0.5, gamma=1.0)
        d_e: L3型材腹板顶至面板顶距离 (mm)
    """
    if h_w <= 0 or t_w <= 0:
        return 0.0, {}

    # 1. 跨长单位防错: 若传入值 > 50，判定为 mm，转换为 m
    l_m = l_bdg / 1000.0 if l_bdg > 50.0 else l_bdg
    if l_m <= 0:
        l_m = 2.4

    p_type = profile_type.lower()

    # 2. 型材尺寸解析
    if any(k in p_type for k in ["bulb", "hp", "球扁"]):
        hw_calc, tw_calc, bf_calc, tf_calc = convert_bulb_to_equivalent_angle(
            bhw=h_w, btw=t_w
        )
        is_angle_like = True
        is_flat_bar = False
    elif any(k in p_type for k in ["flat", "fb", "扁钢"]):
        hw_calc = h_w
        tw_calc = t_w
        bf_calc = 0.0
        tf_calc = 0.0
        is_angle_like = False
        is_flat_bar = True
    elif any(k in p_type for k in ["t", "t-bar", "t型"]):
        hw_calc = h_w
        tw_calc = t_w
        bf_calc = float(b_f) if (b_f is not None and b_f > 0) else 100.0
        tf_calc = float(t_f) if (t_f is not None and t_f > 0) else max(8.0, tw_calc)
        is_angle_like = False
        is_flat_bar = False
    else:  # angle / L profiles
        hw_calc = h_w
        tw_calc = t_w
        bf_calc = float(b_f) if (b_f is not None and b_f > 0) else 100.0
        tf_calc = float(t_f) if (t_f is not None and t_f > 0) else max(8.0, tw_calc)
        is_angle_like = True
        is_flat_bar = False

    # 3. 面板面积 Af 与偏心参数
    if is_flat_bar or bf_calc <= 0 or tf_calc <= 0:
        A_f = 0.0
        b_f_ctr = 0.0
        h_f_ctr = 0.0
    else:
        A_f = bf_calc * tf_calc
        # h_f_ctr: 面板中厚度至带板高度
        if "l3" in p_type:
            h_f_ctr = hw_calc - d_e - 0.5 * tf_calc
        else:
            h_f_ctr = hw_calc + 0.5 * tf_calc

        # b_f_ctr: 面板形心相对腹板中厚度的偏心距
        if is_angle_like:
            b_f_ctr = max(0.0, 0.5 * (bf_calc - tw_calc))
        else:
            b_f_ctr = 0.0

    # 4. 侧扭屈曲系数 beta 与 gamma
    if is_angle_like and (not has_tripping_bracket) and (not is_flat_bar) and bf_calc > 0 and tf_calc > 0 and h_f_ctr > 0:
        denom = 80.0 * (bf_calc ** 2) * tf_calc * h_f_ctr
        term1 = ((tw_calc ** 2) * (l_m ** 2) / denom) * 1e6
        term2 = tw_calc / (2.0 * bf_calc)
        beta_val = min(0.5, term1 + term2)
    else:
        beta_val = 0.5

    gamma_val = (1.0 + math.sqrt(3.0 + 12.0 * beta_val)) / 4.0

    # 5. 有效净塑性剖面模数 Z_pl 计算
    phi_rad = math.radians(phi_w_deg)
    sin_phi = math.sin(phi_rad)
    cos_phi = math.cos(phi_rad)

    # 避免 sin 为零除异常
    if abs(sin_phi) < 1e-4:
        sin_phi = 1.0

    if phi_w_deg >= 75.0:
        term_web = (hw_calc * tw_calc * (hw_calc + t_p)) / 2000.0
        term_flange = ((2.0 * gamma_val - 1.0) * A_f * (h_f_ctr + t_p / 2.0)) / 1000.0
    else:
        term_web = (hw_calc * tw_calc * (hw_calc + t_p) * sin_phi) / 2000.0
        flange_lever = (h_f_ctr + t_p / 2.0) * sin_phi - b_f_ctr * cos_phi
        term_flange = ((2.0 * gamma_val - 1.0) * A_f * flange_lever) / 1000.0

    Z_pl = term_web + term_flange

    details = {
        "profile_type": profile_type,
        "hw_eq": round(hw_calc, 2),
        "tw_eq": round(tw_calc, 2),
        "bf_eq": round(bf_calc, 2),
        "tf_eq": round(tf_calc, 2),
        "Af_eq": round(A_f, 2),
        "hf_ctr": round(h_f_ctr, 2),
        "bf_ctr": round(b_f_ctr, 2),
        "beta": round(beta_val, 4),
        "gamma": round(gamma_val, 4),
        "term_web": round(term_web, 2),
        "term_flange": round(term_flange, 2),
        "phi_w_deg": phi_w_deg,
        "Z_pl": round(Z_pl, 2),
    }

    return max(0.0, Z_pl), details


def calculate_stiffener_scantling(
    P_FB: float,
    s: float,
    l_bdg: float,
    l_shr: float,
    d_shr: float,
    h_w: float,
    t_p: float,
    R_eH: float = 235.0,
    f_pl: float = 16.0,
    f_shr: float = 0.7,
    n_s: float = 2.0,
    t_wa: Optional[float] = None,
    Z_pl_act: Optional[float] = None,
    is_bulwark_stiffener: bool = False,
    profile_type: str = "bulb",
    b_f: Optional[float] = None,
    t_f: Optional[float] = None,
    phi_w_deg: float = 90.0,
    has_tripping_bracket: bool = False
) -> StiffenerScantlingResult:
    """
    根据 thickness.docx 第 3.2.1 节计算普通骨材腹板厚度与塑性剖面模数，
    并依据 DNV Pt.3 Ch.3 Sec.1 [1.4.1] 与 [1.4.5] 自动计算实际提供的有效塑性模数进行校核。

    公式:
        P_st = 0.5 * P_FB  (若为舷墙加强筋，可按 0.25 * P_FB 或相应规定)
        tw = (f_shr * P_st * s * l_shr) / (d_shr * tau_eH)  (mm)
        tau_eH = R_eH / sqrt(3)
        Z_pl = (1.2 * P_st * s * l_bdg^2) / (f_pl * R_eH)
               + (n_s * [1 - sqrt(1 - (tw / twa)^2)] * hw * tw * (hw + tp)) / 8000  (cm^3)

    参数:
        P_FB: 艏部冲击压力 (kN/m^2)
        s: 骨材间距 (m)
        l_bdg: 有效弯曲跨长 (m)
        l_shr: 有效剪切跨长 (m)
        d_shr: 有效剪切高度 (mm)
        h_w: 骨材腹板高度 (mm, 球扁钢输入公称高度 bhw)
        t_p: 附连带板净厚度 (mm)
        R_eH: 屈服强度 (N/mm^2)
        f_pl: 塑性弯矩系数 (默认 16)
        f_shr: 剪力分布系数 (默认 0.7)
        n_s: 端部支撑系数 (默认 2)
        t_wa: 实际腹板净厚度 (mm, 可选，用于剪力附加项与模数计算)
        Z_pl_act: 实际塑性模数 (cm^3, 可选；若未传入则根据截面几何尺寸自动计算)
        is_bulwark_stiffener: 是否为舷墙加强筋
        profile_type: 型材类型 ("bulb", "flat_bar", "T", "angle")
        b_f: 面板宽度 (mm, 选填)
        t_f: 面板净厚度 (mm, 选填)
        phi_w_deg: 腹板夹角 (deg, 默认 90.0)
        has_tripping_bracket: 是否有跨中防倾肘板
    """
    if P_FB < 0 or s <= 0 or l_bdg <= 0 or l_shr <= 0 or d_shr <= 0:
        raise ValueError("输入尺寸与跨距参数必须大于 0")

    P_st = 0.25 * P_FB if is_bulwark_stiffener else 0.5 * P_FB
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 腹板最小净厚度 (mm)
    t_w_req = (1000.0 * f_shr * P_st * s * l_shr) / (d_shr * tau_eH)

    # 2. 弯矩项塑性模数 (cm^3)
    Z_pl_bend = (1000.0 * 1.2 * P_st * s * (l_bdg ** 2)) / (f_pl * R_eH)

    # 3. 剪力附加折减项 (cm^3)
    actual_twa = t_wa if (t_wa is not None and t_wa > 0) else t_w_req
    ratio_t = t_w_req / actual_twa

    if ratio_t >= 1.0:
        # 当实际腹板厚度小于等于要求厚度时，取临界折减
        shear_factor = 1.0
    else:
        shear_factor = 1.0 - math.sqrt(1.0 - (ratio_t ** 2))

    Z_pl_shear_add = (n_s * shear_factor * h_w * t_w_req * (h_w + t_p)) / 8000.0
    Z_pl_req = Z_pl_bend + Z_pl_shear_add

    # 4. 根据实际几何截面尺寸计算有效净塑性模数 (DNV Pt.3 Ch.3 Sec.1 [1.4.1] & [1.4.5])
    Z_pl_calc, z_details = calculate_effective_plastic_section_modulus(
        h_w=h_w,
        t_w=actual_twa,
        t_p=t_p,
        l_bdg=l_bdg,
        profile_type=profile_type,
        b_f=b_f,
        t_f=t_f,
        phi_w_deg=phi_w_deg,
        has_tripping_bracket=has_tripping_bracket
    )

    # 若调用方未显式传入 Z_pl_act，则自动以公式计算的 Z_pl_calc 作为实际模数基准
    effective_Z_act = Z_pl_act if (Z_pl_act is not None and Z_pl_act > 0) else Z_pl_calc

    # 校核
    t_w_compliant = None
    ratio_tw = None
    if t_wa is not None:
        t_w_compliant = (t_wa >= t_w_req)
        ratio_tw = t_wa / t_w_req if t_w_req > 0 else 999.0

    Z_compliant = None
    ratio_Z = None
    if effective_Z_act is not None and effective_Z_act > 0:
        Z_compliant = (effective_Z_act >= Z_pl_req)
        ratio_Z = effective_Z_act / Z_pl_req if Z_pl_req > 0 else 999.0

    notes = (
        f"普通骨材 [{profile_type}]: P_st={P_st:.2f} kN/m², 要求 tw={t_w_req:.3f} mm, "
        f"要求 Zpl={Z_pl_req:.2f} cm³ (弯曲={Z_pl_bend:.2f}, 剪力附加={Z_pl_shear_add:.2f}); "
        f"实际截面有效塑性模数 Z_pl_act={effective_Z_act:.2f} cm³ (腹板贡献={z_details.get('term_web', 0.0):.2f}, "
        f"面板贡献={z_details.get('term_flange', 0.0):.2f}, beta={z_details.get('beta', 0.5):.4f}, gamma={z_details.get('gamma', 1.0):.4f})。"
    )

    return StiffenerScantlingResult(
        is_stay=False,
        P_FB=P_FB,
        P_st=P_st,
        s=s,
        l_bdg=l_bdg,
        l_shr=l_shr,
        f_pl=f_pl,
        f_shr=f_shr,
        R_eH=R_eH,
        tau_eH=round(tau_eH, 2),
        d_shr=d_shr,
        h_w=h_w,
        t_p=t_p,
        n_s=n_s,
        t_w_req=round(t_w_req, 3),
        Z_pl_req=round(Z_pl_req, 2),
        Z_pl_bend=round(Z_pl_bend, 2),
        Z_pl_shear_add=round(Z_pl_shear_add, 2),
        t_w_act=actual_twa,
        Z_act=round(effective_Z_act, 2) if effective_Z_act is not None else None,
        t_w_compliant=t_w_compliant,
        Z_compliant=Z_compliant,
        ratio_tw=round(ratio_tw, 3) if ratio_tw is not None else None,
        ratio_Z=round(ratio_Z, 3) if ratio_Z is not None else None,
        profile_type=profile_type,
        Z_pl_calc=round(Z_pl_calc, 2),
        gamma=z_details.get("gamma", 1.0),
        beta=z_details.get("beta", 0.5),
        h_w_eq=z_details.get("hw_eq", h_w),
        b_f_eq=z_details.get("bf_eq", 0.0),
        t_f_eq=z_details.get("tf_eq", 0.0),
        A_f_eq=z_details.get("Af_eq", 0.0),
        phi_w_deg=phi_w_deg,
        notes=notes
    )


def calculate_bulwark_stay_scantling(
    P_FB: float,
    s: float,
    l_st: float,
    R_eH: float = 235.0,
    Z_act: Optional[float] = None
) -> StiffenerScantlingResult:
    """
    根据 thickness.docx 第 3.2.2 节计算舷墙撑板 (Bulwark Stay) 根部要求剖面模数。

    公式:
        P_st = 0.5 * P_FB
        Z = (1000 * P_st * s * l_st^2) / (6 * R_eH)  (cm^3)
        悬臂梁承受均布载荷: M = 0.5 * q * l^2 (或三角形载荷 1/6 * q * l^2)
        规范规定根部剖面模数公式分母为 6 * ReH。
    """
    if P_FB < 0 or s <= 0 or l_st <= 0 or R_eH <= 0:
        raise ValueError("撑板间距、高度及材料强度必须大于 0")

    P_st = 0.5 * P_FB
    # 单位换算: P_st (kN/m^2) * s (m) * l_st^2 (m^2) = kN*m = 10^6 N*mm
    # Z (cm^3) = M / (6 * ReH) * 1000
    Z_stay_req = (1000.0 * P_st * s * (l_st ** 2)) / (6.0 * R_eH)

    Z_compliant = None
    ratio_Z = None
    if Z_act is not None:
        Z_compliant = (Z_act >= Z_stay_req)
        ratio_Z = Z_act / Z_stay_req if Z_stay_req > 0 else 999.0

    notes = (
        f"舷墙撑板 (Bulwark Stay): P_st={P_st:.2f} kN/m², 撑板间距 s={s:.2f} m, "
        f"撑板跨长/高度 lst={l_st:.2f} m, 要求剖面模数 Z={Z_stay_req:.2f} cm³。"
    )

    return StiffenerScantlingResult(
        is_stay=True,
        P_FB=P_FB,
        P_st=P_st,
        s=s,
        l_bdg=l_st,
        l_shr=l_st,
        f_pl=6.0,
        f_shr=0.0,
        R_eH=R_eH,
        tau_eH=round(R_eH / math.sqrt(3.0), 2),
        d_shr=0.0,
        t_w_req=0.0,
        Z_pl_req=round(Z_stay_req, 2),
        Z_pl_bend=round(Z_stay_req, 2),
        Z_pl_shear_add=0.0,
        Z_stay_req=round(Z_stay_req, 2),
        Z_act=Z_act,
        Z_compliant=Z_compliant,
        ratio_Z=round(ratio_Z, 3) if ratio_Z is not None else None,
        notes=notes
    )


# ============================================================================
# 3. 主要支撑构件 (PSM) 计算公式与应力校核 (Primary Supporting Members)
# ============================================================================

def get_table1_factors(support_type: str = "continuous_both") -> Tuple[float, float, str]:
    """
    根据规范 DNV-Part3-Chp3-Sec6 Table 1 获取弯矩系数 f_bdg 和剪力系数 f_shr。

    规范要求 (Ch.1 Sec.1 & Table 1 Note 3):
        - 艏部冲击载荷下 f_bdg 强制下限要求: f_bdg >= 10.0
        - 支撑端 0.2*l_bdg 范围内 f_bdg 上限: f_bdg <= 12.0
        - 支撑端 0.2*l_shr 范围内剪力系数: f_shr 取适用的 f_shr1, f_shr3 与 0.5 中的较大值
    """
    table1_map = {
        # 1. 经典兼容键
        "continuous_both": (12.0, 0.50, "模型 A: 两端连续或刚性固定 (支撑端 1/3)"),
        "simply_supported": (10.0, 0.50, "模型 C: 两端简支 (跨中区, 艏部冲击下限10)"),
        "one_fixed_one_simple": (10.0, 0.63, "模型 B: 左简右固 (固定端 3, 艏部冲击下限10)"),
        "table1_bending_min": (10.0, 0.50, "规范强制下限要求 (f_bdg >= 10.0)"),
        "custom": (12.0, 0.50, "自定义支撑条件 (Custom condition)"),

        # 2. DNV-Part3-Chp3-Sec6 Table 1 规范细分模型
        "model_A_support": (12.0, 0.50, "模型 A (均布载荷-两端固定) 支撑端 1/3: fbdg=12.0, fshr=0.50"),
        "model_A_field":   (24.0, 0.50, "模型 A (均布载荷-两端固定) 跨中区 2: fbdg=24.0, fshr=0.50"),
        "model_B_support1":(10.0, 0.50, "模型 B (均布载荷-左简右固) 简支端 1: 规范下限10.0, 连接fshr=0.50 (查表0.38)"),
        "model_B_field":   (14.2, 0.38, "模型 B (均布载荷-左简右固) 跨中区 2: fbdg=14.2, fshr=0.38"),
        "model_B_clamp":   (10.0, 0.63, "模型 B (均布载荷-左简右固) 固定端 3: 查表8.0->规范下限10.0, fshr=0.63"),
        "model_C_support": (10.0, 0.50, "模型 C (均布载荷-两端简支) 简支端 1/3: 规范下限10.0, fshr=0.50"),
        "model_C_field":   (10.0, 0.50, "模型 C (均布载荷-两端简支) 跨中区 2: 查表8.0->规范下限10.0, fshr=0.50"),
        "model_D_support1":(12.0, 0.50, "模型 D (三角载荷-两端固定) 弱载端 1: 查表15.0->上限12.0, 连接fshr=0.50 (查表0.30)"),
        "model_D_field":   (23.3, 0.50, "模型 D (三角载荷-两端固定) 跨中区 2: fbdg=23.3, fshr=0.50"),
        "model_D_support3":(10.0, 0.70, "模型 D (三角载荷-两端固定) 强载端 3: fbdg=10.0, fshr=0.70"),
        "model_E_support1":(10.0, 0.50, "模型 E (三角载荷-左简右固) 简支端 1: 规范下限10.0, 连接fshr=0.50 (查表0.20)"),
        "model_E_field":   (16.8, 0.50, "模型 E (三角载荷-左简右固) 跨中区 2: fbdg=16.8, fshr=0.50"),
        "model_E_clamp":   (10.0, 0.80, "模型 E (三角载荷-左简右固) 固定端 3: 查表7.5->规范下限10.0, fshr=0.80"),
        "model_F_cantilever":(10.0, 1.00, "模型 F (均布载荷-悬臂梁) 固定端 3: 查表2.0->规范下限10.0, fshr=1.00"),
    }
    f_bdg, f_shr, desc = table1_map.get(support_type, (12.0, 0.50, "默认两端连续"))
    return max(10.0, f_bdg), f_shr, desc


def calculate_psm_section_properties(
    h_w: float,
    t_w: float,
    b_f: float,
    t_f: float,
    t_p: float,
    b_p: Optional[float] = None,
    phi_w_deg: float = 90.0,
    l_1: Optional[float] = None,
    l_2: Optional[float] = None,
    l_bdg: Optional[float] = None,
    b_panel: Optional[float] = None,
) -> Dict[str, Any]:
    """
    根据带板、腹板、翼缘面板几何尺寸及中性轴积分，计算主要支撑构件 (PSM) 组合截面的高精度抗弯模数与剪切截面积。
    
    1. 构件组成与形心 (自带板外底面起算):
       - 附连带板 (Attached Plating):
         净厚度 t_p (mm)
         有效带板宽度 b_p (mm):
           若显式指定则取该值；若未指定则根据 PSM 间距 S = (l_1 + l_2)/2 与跨距 l_bdg 按 DNV Pt.3 Ch.3 Sec.7 [1.3.2] 选取
           b_eff = C_x * S (mm)，或取板格宽 b_panel (默认 800 mm)
         A_p = b_p * t_p (mm²)
         y_p = t_p / 2 (mm)
         I_0p = b_p * t_p³ / 12 (mm⁴)
       - 腹板 (Web):
         高度 h_w (mm), 净厚度 t_w (mm)
         A_w = h_w * t_w (mm²)
         y_w = t_p + h_w / 2 (mm)
         I_0w = t_w * h_w³ / 12 (mm⁴)
       - 翼缘面板 (Face Plate):
         净宽度 b_f (mm), 净厚度 t_f (mm)
         A_f = b_f * t_f (mm²)
         y_f = t_p + h_w + t_f / 2 (mm)
         I_0f = b_f * t_f³ / 12 (mm⁴)

    2. 中性轴与惯性矩积分 (平行移轴定理):
       A_tot = A_p + A_w + A_f (mm²)
       z_NA = (A_p * y_p + A_w * y_w + A_f * y_f) / A_tot (mm)
       I_y = [I_0p + A_p * (z_NA - y_p)²] + [I_0w + A_w * (y_w - z_NA)²] + [I_0f + A_f * (y_f - z_NA)²] (mm⁴)

    3. 弹性截面模数 Z (cm³):
       e_f = (t_p + h_w + t_f) - z_NA (mm, 面板外缘距离)
       e_p = z_NA (mm, 带板外缘距离)
       Z_f = (I_y / e_f) * 10⁻³ (cm³)
       Z_p = (I_y / e_p) * 10⁻³ (cm³)
       Z_min = min(Z_f, Z_p) = (I_y / max(e_f, e_p)) * 10⁻³ (cm³)
       当腹板倾角 phi_w < 75° 时按照 sin(phi_w) 折减

    4. 剪切面积 (DNV Pt.3 Ch.3 Sec.7 [1.4.6]):
       A_shr_0 = (h_w + t_f + t_p) * t_w * 10⁻² (cm²)
       A_shr_off = A_shr_0 * sin(phi_w) (当 phi_w < 75° 时) 否则 A_shr_0
    """
    hw = float(h_w)
    tw = float(t_w)
    bf = float(b_f)
    tf = float(t_f)
    tp = float(t_p)
    phiw = float(phi_w_deg)

    # 1. 确定有效带板宽度 bp (mm)
    bp = None
    if b_p is not None and float(b_p) > 0:
        bp = float(b_p)
    elif b_panel is not None and float(b_panel) > 0:
        bp = float(b_panel)
    elif l_1 is not None and l_2 is not None and l_bdg is not None:
        l1 = float(l_1) / 1000.0 if float(l_1) > 20.0 else float(l_1)
        l2 = float(l_2) / 1000.0 if float(l_2) > 20.0 else float(l_2)
        lbdg = float(l_bdg) / 1000.0 if float(l_bdg) > 20.0 else float(l_bdg)
        S = (l1 + l2) / 2.0
        r = lbdg / S if S > 0 else 1.0
        if r >= 4.0:
            cx = 1.0
        elif r >= 3.0:
            cx = 0.90 + (r - 3.0) * 0.10
        elif r >= 2.0:
            cx = 0.76 + (r - 2.0) * 0.14
        elif r >= 1.0:
            cx = 0.42 + (r - 1.0) * 0.34
        else:
            cx = max(0.15, 0.42 * r)
        bp = round(cx * S * 1000.0, 1)
    else:
        bp = 800.0

    Ap = bp * tp
    yp = tp / 2.0
    I0_p = bp * (tp ** 3) / 12.0

    Aw = hw * tw
    yw = tp + hw / 2.0
    I0_w = tw * (hw ** 3) / 12.0

    Af = bf * tf
    yf = tp + hw + tf / 2.0
    I0_f = bf * (tf ** 3) / 12.0

    Atot = Ap + Aw + Af
    if Atot <= 0:
        return {"Z_off": 0.0, "A_shr_0": 0.0, "A_shr_off": 0.0}
    zna = (Ap * yp + Aw * yw + Af * yf) / Atot

    Iy = (
        (I0_p + Ap * ((zna - yp) ** 2)) +
        (I0_w + Aw * ((yw - zna) ** 2)) +
        (I0_f + Af * ((yf - zna) ** 2))
    )

    e_f = (tp + hw + tf) - zna
    e_p = zna

    Z_f = (Iy / e_f) * 1e-3 if e_f > 0 else 0.0
    Z_p = (Iy / e_p) * 1e-3 if e_p > 0 else 0.0
    Z_min = (Iy / max(e_f, e_p)) * 1e-3 if max(e_f, e_p) > 0 else 0.0

    if phiw < 75.0:
        rad = math.radians(phiw)
        sin_val = math.sin(rad)
        Z_f *= sin_val
        Z_p *= sin_val
        Z_min *= sin_val

    ashr0 = (hw + tf + tp) * tw * 0.01
    if phiw < 75.0:
        ashroff = ashr0 * math.sin(math.radians(phiw))
    else:
        ashroff = ashr0

    return {
        "A_shr_0": round(ashr0, 2),
        "A_shr_off": round(ashroff, 2),
        "Z_off": round(Z_f, 1),
        "Z_min": round(Z_min, 1),
        "Z_flange": round(Z_f, 1),
        "Z_plate": round(Z_p, 1),
        "z_NA": round(zna, 2),
        "Iy_cm4": round(Iy * 1e-4, 1),
        "b_p": round(bp, 1),
        "b_f": round(bf, 1),
        "h_w": round(hw, 1),
        "t_w_act": round(tw, 1),
        "t_f": round(tf, 1),
        "t_p": round(tp, 1),
        "phi_w_deg": round(phiw, 1),
        "e_flange": round(e_f, 1),
        "e_plate": round(e_p, 1),
    }


def calculate_psm_scantling(
    P_FB: float,
    l_1: float,
    l_2: float,
    l_bdg: float,
    l_shr: float,
    b_panel: float,
    f_bdg: float = 12.0,
    f_shr: float = 0.5,
    R_eH: float = 235.0,
    Z_off: Optional[float] = None,
    A_shr_off: Optional[float] = None,
    t_w_act: Optional[float] = None,
    h_w: Optional[float] = None,
    t_f: Optional[float] = None,
    t_p: Optional[float] = None,
    b_f: Optional[float] = None,
    b_p: Optional[float] = None,
    phi_w_deg: float = 90.0
) -> PSMScantlingResult:
    """
    根据 thickness.docx 第 3.3.1, 3.3.3, 3.3.4 节计算 PSM 尺寸与应力。

    公式:
        P_PSM = 0.4 * P_FB  (kN/m^2)
        S = (l_1 + l_2) / 2  (m)
        tw_min = (b_panel / 75) * sqrt(R_eH / 235)  (mm)
        Z_req = (1000 * P_PSM * S * l_bdg^2) / (f_bdg * R_eH)  (cm^3)  (f_bdg >= 10)
        Ashr_req = (10 * f_shr * P_PSM * S * l_shr) / tau_eH  (cm^2)
        tau_eH = R_eH / sqrt(3)  (N/mm^2)

    实际剪切面积 (DNV-Part3-Chp3-Sec7 [1.4.6]):
        Ashr_0 = (hw + tf + tp) * tw * 10^-2  (cm^2)
        当 phi_w < 75 deg 时: Ashr_off = Ashr_0 * sin(phi_w)
        当 phi_w >= 75 deg 时: Ashr_off = Ashr_0

    实际构件应力:
        sigma = (1000 * P_PSM * S * l_bdg^2) / (f_bdg * Z_off)  (N/mm^2)
        tau = (10 * f_shr * P_PSM * S * l_shr) / A_shr_off  (N/mm^2)
    """
    if P_FB < 0 or l_bdg <= 0 or l_shr <= 0 or b_panel <= 0 or R_eH <= 0:
        raise ValueError("PSM 跨长、板格宽度及材料强度必须大于 0")

    # 规范强制: f_bdg >= 10.0
    f_bdg_applied = max(10.0, f_bdg)

    P_PSM = 0.4 * P_FB
    S = (l_1 + l_2) / 2.0
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 腹板最小净厚度 (mm)
    t_w_min = (b_panel / 75.0) * math.sqrt(R_eH / 235.0)

    # 2. 要求剖面模数 (cm^3)
    # 分子单位: 1000 * P_PSM (kN/m^2) * S (m) * l_bdg^2 (m^2) -> kN*m * 1000 = 10^6 N*mm
    # 分母: f_bdg * R_eH (N/mm^2)
    # 结果 mm^3 / 1000 = cm^3
    Z_req = (1000.0 * P_PSM * S * (l_bdg ** 2)) / (f_bdg_applied * R_eH)

    # 3. 要求剪切面积 (cm^2)
    # Q = f_shr * P_PSM * S * l_shr (kN) = 1000 N
    # Ashr (mm^2) = 1000 * Q / tau_eH
    # Ashr (cm^2) = Ashr (mm^2) / 100 = 10 * Q / tau_eH
    A_shr_req = (10.0 * f_shr * P_PSM * S * l_shr) / tau_eH

    # 4. 截面精确积分推导与实际剪切/抗弯模数 (DNV Pt.3 Ch.3 Sec.7 [1.4.6])
    A_shr_0 = None
    Z_off_calc = None
    z_NA = None
    Iy_cm4 = None
    b_p_calc = b_p
    if h_w is not None and t_f is not None and t_p is not None and t_w_act is not None:
        actual_bf = b_f if (b_f is not None and b_f > 0) else 250.0
        sec_res = calculate_psm_section_properties(
            h_w=h_w, t_w=t_w_act, b_f=actual_bf, t_f=t_f, t_p=t_p,
            b_p=b_p, phi_w_deg=phi_w_deg, l_1=l_1, l_2=l_2, l_bdg=l_bdg, b_panel=b_panel
        )
        A_shr_0 = sec_res["A_shr_0"]
        if A_shr_off is None or A_shr_off <= 0:
            A_shr_off = sec_res["A_shr_off"]
        Z_off_calc = sec_res["Z_off"]
        z_NA = sec_res["z_NA"]
        Iy_cm4 = sec_res["Iy_cm4"]
        b_p_calc = sec_res["b_p"]
        if Z_off is None or Z_off <= 0:
            Z_off = Z_off_calc

    # 5. 实际应力计算与校核 (统一保留两位小数后再判定，避免界面报告与顶部徽章临界值矛盾)
    sigma_act = None
    sigma_perm = round(R_eH, 2)
    if Z_off is not None and Z_off > 0:
        sigma_act = round((1000.0 * P_PSM * S * (l_bdg ** 2)) / (f_bdg_applied * Z_off), 2)

    tau_act = None
    tau_perm = round(tau_eH, 2)
    if A_shr_off is not None and A_shr_off > 0:
        tau_act = round((10.0 * f_shr * P_PSM * S * l_shr) / A_shr_off, 2)

    # 综合判定
    stress_compliant = None
    if sigma_act is not None and tau_act is not None:
        stress_compliant = (sigma_act <= sigma_perm) and (tau_act <= tau_perm)
    elif sigma_act is not None:
        stress_compliant = (sigma_act <= sigma_perm)
    elif tau_act is not None:
        stress_compliant = (tau_act <= tau_perm)

    tw_compliant = None
    if t_w_act is not None:
        tw_compliant = (t_w_act >= t_w_min)

    notes = (
        f"PSM 构件: P_PSM={P_PSM:.2f} kN/m², 间距 S={S:.2f} m, "
        f"要求 tw={t_w_min:.2f} mm, Z={Z_req:.1f} cm³, Ashr={A_shr_req:.2f} cm²。"
    )

    return PSMScantlingResult(
        P_FB=P_FB,
        P_PSM=P_PSM,
        l_1=l_1,
        l_2=l_2,
        S=round(S, 3),
        l_bdg=l_bdg,
        l_shr=l_shr,
        b_panel=b_panel,
        f_bdg=f_bdg_applied,
        f_shr=f_shr,
        R_eH=R_eH,
        tau_eH=round(tau_eH, 2),
        t_w_min=round(t_w_min, 3),
        Z_req=round(Z_req, 2),
        A_shr_req=round(A_shr_req, 2),
        Z_off=Z_off,
        A_shr_off=A_shr_off,
        A_shr_0=A_shr_0,
        h_w=h_w,
        t_f=t_f,
        t_p=t_p,
        b_f=b_f,
        b_p=b_p_calc,
        t_w_act=t_w_act,
        Z_off_calc=Z_off_calc,
        z_NA=z_NA,
        Iy_cm4=Iy_cm4,
        sigma_act=round(sigma_act, 2) if sigma_act is not None else None,
        sigma_perm=round(sigma_perm, 2),
        tau_act=round(tau_act, 2) if tau_act is not None else None,
        tau_perm=round(tau_perm, 2),
        stress_compliant=stress_compliant,
        tw_compliant=tw_compliant,
        notes=notes
    )


def calculate_psm_local_buckling_stress(
    P_PSM: float,
    S_b: float,
    h: float,
    h_p: float,
    phi_s_deg: float,
    phi_w_deg: float = 90.0,
    t_web: float = 12.0,
    a_panel: float = 1200.0,
    b_panel: float = 800.0,
    A_ns_x: float = 0.0,
    A_ns_y: float = 0.0
) -> Tuple[float, float, float]:
    """
    根据 thickness.docx 第 3.3.4 节计算 PSM 腹板局部板格屈曲应力。

    公式:
        fp = (h - hp) / h
        sigma_x = (fp * sin(phi_s) * P_PSM * S_b) / [sin(phi_w) * (t + A_ns_x / b)]  (N/mm^2)
        sigma_y = (fp * cos(phi_s) * P_PSM * S_b) / [sin(phi_w) * (t + A_ns_y / a)]  (N/mm^2)

    参数:
        P_PSM: PSM 冲击载荷 (kN/m^2)
        S_b: 骨材支撑跨距间距 (m)
        h: 强构件高度 (mm)
        h_p: 开孔或缺口高度 (mm)
        phi_s_deg: 外板倾斜角 (度) (见图 5)
        phi_w_deg: 腹板与带板夹角 (度) (见图 18, 默认 90度)
        t_web: 腹板净厚度 (mm)
        a_panel: 腹板板格长边 (mm)
        b_panel: 腹板板格短边 (mm)
        A_ns_x: x 方向加强筋截面积 (mm^2)
        A_ns_y: y 方向加强筋截面积 (mm^2)

    返回:
        (sigma_x, sigma_y, f_p)
    """
    if h <= 0 or t_web <= 0 or a_panel <= 0 or b_panel <= 0:
        raise ValueError("构件高度、板格尺寸与腹板厚度必须大于 0")

    # 开孔折减系数 fp
    f_p = max(0.0, (h - h_p) / h)

    phi_s_rad = math.radians(phi_s_deg)
    phi_w_rad = math.radians(phi_w_deg)
    sin_phi_w = math.sin(phi_w_rad)
    if abs(sin_phi_w) < 1e-4:
        sin_phi_w = 1.0  # 避免夹角为0导致除零

    # 分子单位换算:
    # P_PSM (kN/m^2) * S_b (m) -> kN/m = N/mm
    # 1 kN/m = 1000 N / 1000 mm = 1 N/mm
    # 所以分子 = fp * sin(phi_s) * P_PSM * S_b (N/mm)
    # 分母: sin(phi_w) * (t + Ans_x / b) (mm)
    # 结果应力单位: (N/mm) / mm = N/mm^2
    num_x = f_p * math.sin(phi_s_rad) * P_PSM * S_b
    den_x = sin_phi_w * (t_web + (A_ns_x / b_panel))
    sigma_x = num_x / den_x if den_x > 0 else 0.0

    num_y = f_p * math.cos(phi_s_rad) * P_PSM * S_b
    den_y = sin_phi_w * (t_web + (A_ns_y / a_panel))
    sigma_y = num_y / den_y if den_y > 0 else 0.0

    return round(sigma_x, 3), round(sigma_y, 3), round(f_p, 4)
