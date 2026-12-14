"""
Stern Slamming Rules Module (特殊规范要求 - 艉部砰击载荷与构件尺寸校核核心算法)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.2] 及 stern_slamming.docx
核心内容:
1. 适用范围判定: L > 150 m (若 L <= 150m，自动提示此船型不需要进行艉部砰击校核)
2. 艉部砰击设计压力计算 (Design Stern Slamming Pressure PSS):
   - 基础公式:
     PSS = 2.2 * C * L * [ 0.6 + 1.65 * a0 * (0.55L - X) * sin^3(alpha) / (CB * L) ]^2  (kN/m²)
   - 上限约束 (Shall not be taken greater than):
     PSS_max = 2.2 * C * L * [ 0.6 + 1.65 * a0 * sin^3(alpha) / (2 * CB) ]^2             (kN/m²)
   - 系数与参数定义:
     • C = 0.18 * (CW - 2 * ho), 范围 clamp[0.0, 1.0]
     • a0 = (3 * CW / L) + 0.16 (加速度参数)
     • CW: 波浪系数 (Pt.3 Ch.4 Sec.4)
     • ho: 从设计最小压载吃水 TBA 水线到所考虑外板位置的垂向距离 (向下为正，m)
     • X: 所考虑位置距艉端 A.E. 的纵向距离 (m)
     • alpha: 外板外飘角 (Flare angle, deg)
     • CB: 方形系数 (Block coefficient)
3. 构件尺寸与应力校核 (Scantling Requirements):
   - 外板 (Plating): Ppl = PSS, t = 0.0158 * ka * b * sqrt(Ppl / (Cd * ReH))
   - 骨材 (Stiffeners): Pst = 0.5 * PSS, tw 腹板最小净厚度与 Zpl 塑性剖面模数
   - 主要支撑构件 (PSM - 纵桁 Girders / 强肋骨 Web Frames):
     • PPSM = 0.4 * PSS (直接计算为 0.375 * PSS)
     • tw_min = (b / 75) * sqrt(ReH / 235) (mm)
     • Ashr = (10 * fshr * PPSM * S * l_shr) / tau_eH (cm²), fshr = 0.5
     • Zreq = (1000 * PPSM * S * l_bdg^2) / (fbdg * ReH) (cm³)
     • 实际应力 sigma 与 tau 校核
"""

import math
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List

try:
    from .special_scantling_rules import (
        calculate_effective_plastic_section_modulus,
        calculate_psm_section_properties
    )
except ImportError:
    from special_scantling_rules import (
        calculate_effective_plastic_section_modulus,
        calculate_psm_section_properties
    )


# ============================================================================
# 数据结构定义 (Data Structures)
# ============================================================================

@dataclass
class SternSlammingPressureResult:
    """艉部砰击压力计算结果"""
    L: float                    # 船长 (m)
    L_applies: bool             # 是否满足适用范围 L > 150m
    C_B: float                  # 方形系数
    h_o: float                  # 垂向距离 (向下为正，m)
    X: float                    # 距艉端 A.E. 距离 (m)
    alpha_deg: float            # 外飘角 (deg)
    T_BA: Optional[float]       # A.E. 处设计最小压载吃水 (m)
    C_W: float                  # 波浪系数
    a_0: float                  # 加速度参数 (3*CW/L + 0.16)
    C_raw: float                # 0.18*(CW - 2*ho)
    C: float                    # 垂向影响系数 clamp[0, 1.0]
    bracket_term: float         # 括号项 0.6 + 1.65*a0*(0.55L-X)*sin^3(alpha)/(CB*L)
    P_SS_raw: float             # 基础未限值压力 (kN/m²)
    bracket_max: float          # 括号上限项 0.6 + 1.65*a0*sin^3(alpha)/(2*CB)
    P_SS_max: float             # 规范允许的最大压力上限 (kN/m²)
    P_SS: float                 # 最终设计艉部砰击压力 (kN/m²)
    is_capped: bool             # 是否触及上限被削峰
    warnings: List[str] = field(default_factory=list)  # 告警与提示
    notes: str = ""             # 计算说明


@dataclass
class SternPlatingScantlingResult:
    """艉部外板厚度计算结果"""
    P_SS: float                 # 艉部砰击设计压力 (kN/m²)
    P_pl: float                 # 外板设计压力 Ppl = PSS (kN/m²)
    b: float                    # 短边跨距 (mm)
    a: float                    # 长边跨距 (mm)
    k_a1: float                 # 平板 1.1
    k_a2: float                 # clamp(b/a, 0.4, 1.0)
    k_a: float                  # 综合系数 ka = (ka1 - 0.25*ka2)^2
    C_d: float                  # 容许系数 1.5
    R_eH: float                 # 材料屈服强度 (N/mm²)
    t_net: float                # 最小净板厚 (mm)
    t_corr: float               # 腐蚀裕量 (mm)
    t_gross_req: float          # 最小毛板厚要求 (mm)
    t_provided_gross: Optional[float] = None
    t_provided_net: Optional[float] = None
    ratio: Optional[float] = None
    is_compliant: Optional[bool] = None
    notes: str = ""


@dataclass
class SternStiffenerScantlingResult:
    """艉部骨材校核结果"""
    P_SS: float                 # 艉部砰击设计压力 (kN/m²)
    P_st: float                 # 骨材设计压力 Pst = 0.5 * PSS (kN/m²)
    s: float                    # 骨材间距 (m)
    l_bdg: float                # 弯曲跨长 (m)
    l_shr: float                # 剪切跨长 (m)
    d_shr: float                # 剪切高度 (mm)
    h_w: float                  # 腹板高 (mm)
    t_p: float                  # 带板净厚 (mm)
    f_pl: float                 # 塑性模数系数 (默认 16.0)
    f_shr: float                # 剪力系数 (默认 0.7)
    n_s: float                  # 支撑系数 (默认 2.0)
    R_eH: float                 # 屈服极限 (N/mm²)
    tau_eH: float               # 剪切屈服极限 (N/mm²)
    t_w_req: float              # 腹板最小净厚度 (mm)
    Z_pl_bend: float            # 弯矩贡献项 (cm³)
    Z_pl_shear_add: float       # 剪力附加项 (cm³)
    Z_pl_req: float             # 塑性模数要求总计 (cm³)
    t_wa: Optional[float] = None
    Z_pl_act: Optional[float] = None
    t_w_compliant: Optional[bool] = None
    Z_compliant: Optional[bool] = None
    ratio_tw: Optional[float] = None
    ratio_Z: Optional[float] = None
    # 实际有效净塑性模数公式推导与型材截面参数 (DNV Pt.3 Ch.3 Sec.1 [1.4.1] & [1.4.5])
    profile_type: str = "bulb"          # 型材类型: "bulb", "flat_bar", "T", "angle"
    Z_pl_calc: Optional[float] = None   # 由截面尺寸公式算得的有效净塑性模数 (cm³)
    gamma: float = 1.0                  # 侧扭屈曲综合折减系数
    beta: float = 0.5                   # 侧扭屈曲系数
    h_w_eq: float = 0.0                 # 等效/计算腹板高度 (mm)
    b_f_eq: float = 0.0                 # 等效/计算面板宽度 (mm)
    t_f_eq: float = 0.0                 # 等效/计算面板净厚度 (mm)
    A_f_eq: float = 0.0                 # 等效/计算面板截面积 (mm²)
    phi_w_deg: float = 90.0             # 腹板夹角 (deg)
    notes: str = ""


@dataclass
class SternPSMScantlingResult:
    """艉部主要支撑构件 (纵桁/强肋骨) 校核结果"""
    P_SS: float                 # 艉部砰击设计压力 (kN/m²)
    P_PSM: float                # PSM 设计压力 PPSM = 0.4 * PSS (kN/m²)
    l_1: float                  # 跨距 1 (m)
    l_2: float                  # 跨距 2 (m)
    S: float                    # 构件间距 S = (l1 + l2) / 2 (m)
    l_bdg: float                # 弯曲跨长 (m)
    l_shr: float                # 剪切跨长 (m)
    b_panel: float              # 腹板未加强板格宽度 (mm)
    f_bdg: float                # 弯矩系数 (>= 10.0, 默认 12.0)
    f_shr: float                # 剪力系数 (默认 0.5)
    R_eH: float                 # 材料屈服强度 (N/mm²)
    tau_eH: float               # 剪切屈服极限 (N/mm²)
    t_w_min: float              # 腹板最小净厚度 tw = (b / 75) * sqrt(ReH / 235) (mm)
    A_shr_req: float            # 要求剪切面积 (cm²)
    Z_req: float                # 要求截面模数 (cm³)
    t_w_act: Optional[float] = None
    A_shr_off: Optional[float] = None
    Z_off: Optional[float] = None
    sigma_act: Optional[float] = None
    sigma_perm: Optional[float] = None
    tau_act: Optional[float] = None
    tau_perm: Optional[float] = None
    tw_compliant: Optional[bool] = None
    Ashr_compliant: Optional[bool] = None
    stress_compliant: Optional[bool] = None
    # 截面几何尺寸与基准剪切截面积 (DNV Pt.3 Ch.3 Sec.7 [1.4.6])
    A_shr_0: Optional[float] = None      # 基准垂直剪切截面积 (cm²): (hw + tf + tp) * tw * 10^-2
    h_w: Optional[float] = None          # 腹板高度 hw (mm)
    t_f: Optional[float] = None          # 面板厚度 tf (mm)
    t_p: Optional[float] = None          # 带板厚度 tp (mm)
    b_f: Optional[float] = None          # 面板净宽 bf (mm)
    b_p: Optional[float] = None          # 附连带板有效宽度 bp (mm)
    Z_off_calc: Optional[float] = None   # 理论推导组合截面抗弯模数 (cm³)
    z_NA: Optional[float] = None         # 组合截面中性轴高度 (mm, 自带板外底面起算)
    Iy_cm4: Optional[float] = None       # 组合截面惯性矩 (cm⁴)
    phi_w_deg: float = 90.0              # 腹板夹角 (deg)
    notes: str = ""


# ============================================================================
# 1. 波浪系数与艉部砰击压力核心算法
# ============================================================================

def calculate_wave_coefficient_cw(L: float) -> float:
    """
    根据 DNV Pt.3 Ch.4 Sec.4 计算波浪系数 C_W。
    """
    if L < 90.0:
        return 0.0856 * L
    elif 90.0 <= L <= 300.0:
        return 10.75 - math.pow((300.0 - L) / 100.0, 1.5)
    elif 300.0 < L <= 350.0:
        return 10.75
    elif 350.0 < L <= 500.0:
        return 10.75 - math.pow((L - 350.0) / 150.0, 1.5)
    else:
        return 10.75 - math.pow((500.0 - 350.0) / 150.0, 1.5)


def calculate_stern_slamming_pressure(
    L: float,
    C_B: float,
    h_o: float,
    X: float,
    alpha_deg: float,
    T_BA: Optional[float] = None
) -> SternSlammingPressureResult:
    """
    根据 DNV 规范 (stern_slamming.docx 第 2 节) 计算设计艉部砰击压力 PSS。

    公式:
        PSS = 2.2 * C * L * [ 0.6 + 1.65 * a0 * (0.55L - X) * sin^3(alpha) / (CB * L) ]^2
        上限: PSS_max = 2.2 * C * L * [ 0.6 + 1.65 * a0 * sin^3(alpha) / (2 * CB) ]^2

    适用范围:
        L > 150 m (若 L <= 150m，自动提示此船型不需要砰击校核)
    """
    if L <= 0:
        raise ValueError("船长 L 必须大于 0！")
    if C_B <= 0:
        raise ValueError("方形系数 CB 必须大于 0！")

    warnings: List[str] = []

    # 1. 适用范围判断 (L > 150m)
    L_applies = (L > 150.0)
    if not L_applies:
        warnings.append(
            f"【规范适用范围提示】当前船长 L = {L:.1f} m ≤ 150 m。"
            f"根据 DNV 规范规定，船长 L ≤ 150 m 的船舶不属于艉部砰击强校核范围，通常无需进行艉部砰击校核！"
        )

    # 2. 波浪系数 CW 与加速度参数 a0
    C_W = calculate_wave_coefficient_cw(L)
    a_0 = (3.0 * C_W / L) + 0.16

    # 3. 垂向距离系数 C = 0.18 * (CW - 2 * ho), clamp[0, 1.0]
    C_raw = 0.18 * (C_W - 2.0 * h_o)
    C = max(0.0, min(1.0, C_raw))

    if C_raw <= 0:
        warnings.append(
            f"垂向距离 ho={h_o:.2f} m 偏大，导致 (CW - 2*ho) = ({C_W:.2f} - {2*h_o:.2f}) ≤ 0。"
            f"此处外板位置距水线过深，垂向影响系数 C = 0，计算艉部砰击压力为 0 kN/m²。"
        )

    # 4. 纵向位置 X 范围检查 (X from A.E.)
    if X < 0:
        warnings.append(f"距艉端距离 X={X:.2f} m < 0，已自动修正为 0 m (A.E. 处)。")
        X_eff = 0.0
    else:
        X_eff = X

    if X_eff > 0.55 * L:
        warnings.append(
            f"距艉端距离 X = {X_eff:.2f} m 已超出艉部砰击影响区范围 (0.55·L = {0.55*L:.2f} m)。"
            f"此处位于船中部/艏部，括号中 (0.55L - X) < 0，不属于艉部砰击区域！"
        )

    # 5. 外飘角 alpha
    alpha_rad = math.radians(max(0.0, min(90.0, alpha_deg)))
    sin3_alpha = math.sin(alpha_rad) ** 3.0

    # 6. 计算基础压力 PSS 与上限 PSS_max
    # 括号项: 0.6 + 1.65 * a0 * (0.55L - X) * sin^3(alpha) / (CB * L)
    bracket_term = 0.6 + (1.65 * a_0 * (0.55 * L - X_eff) * sin3_alpha) / (C_B * L)
    bracket_term = max(0.0, bracket_term)
    P_SS_raw = 2.2 * C * L * (bracket_term ** 2.0)

    # 上限项: 0.6 + 1.65 * a0 * sin^3(alpha) / (2 * CB)
    bracket_max = 0.6 + (1.65 * a_0 * sin3_alpha) / (2.0 * C_B)
    P_SS_max = 2.2 * C * L * (bracket_max ** 2.0)

    # 削峰取较小值
    if P_SS_raw > P_SS_max:
        P_SS = P_SS_max
        is_capped = True
        warnings.append(
            f"基础计算压力 P_SS_raw = {P_SS_raw:.2f} kN/m² 超过了规范允许的最大上限 P_SS_max = {P_SS_max:.2f} kN/m²。"
            f"规范计算已自动按上限削峰取为 {P_SS_max:.2f} kN/m²。"
        )
    else:
        P_SS = P_SS_raw
        is_capped = False

    if not L_applies:
        # 虽然公式可计算出理论值，但在说明中着重强调非强制要求
        notes_applies = "注意: 本船 L <= 150m，规范不强制要求本校核"
    else:
        notes_applies = "本船 L > 150m，符合规范适用范围"

    notes = (
        f"船长 L={L:.1f} m ({notes_applies}), 方形系数 CB={C_B:.3f}; "
        f"位置 X={X_eff:.2f} m (距A.E.), 垂向距离 ho={h_o:.2f} m, 外飘角 alpha={alpha_deg:.1f}°; "
        f"CW={C_W:.3f}, a0={a_0:.4f}, C={C:.4f}; "
        f"基础压力={P_SS_raw:.2f} kN/m², 上限={P_SS_max:.2f} kN/m², 最终采用={P_SS:.2f} kN/m²。"
    )

    return SternSlammingPressureResult(
        L=L,
        L_applies=L_applies,
        C_B=C_B,
        h_o=h_o,
        X=X_eff,
        alpha_deg=alpha_deg,
        T_BA=T_BA,
        C_W=round(C_W, 3),
        a_0=round(a_0, 4),
        C_raw=round(C_raw, 4),
        C=round(C, 4),
        bracket_term=round(bracket_term, 4),
        P_SS_raw=round(P_SS_raw, 2),
        bracket_max=round(bracket_max, 4),
        P_SS_max=round(P_SS_max, 2),
        P_SS=round(P_SS, 2),
        is_capped=is_capped,
        warnings=warnings,
        notes=notes
    )


# ============================================================================
# 2. 艉部外板校核算法 (Stern Plating Scantling)
# ============================================================================

def calculate_stern_plating_scantling(
    P_SS: float,
    b: float,
    a: float,
    R_eH: float = 235.0,
    C_d: float = 1.5,
    t_corr: float = 1.5,
    t_provided_gross: Optional[float] = None
) -> SternPlatingScantlingResult:
    """
    根据 DNV 规范 (stern_slamming.docx 第 3.1 节) 计算艉部外板最小厚度。

    公式:
        Ppl = PSS
        t = 0.0158 * ka * b * sqrt(Ppl / (Cd * ReH))   (mm)
        Cd = 1.5
    """
    if P_SS < 0 or b <= 0 or a <= 0 or R_eH <= 0:
        raise ValueError("载荷、尺寸与材料参数必须大于 0！")

    span_short = min(b, a)
    span_long = max(b, a)

    aspect_ratio = span_short / span_long
    k_a2 = max(0.4, min(1.0, aspect_ratio))
    k_a1 = 1.1  # 平板
    k_a = (k_a1 - 0.25 * k_a2) ** 2

    if C_d * R_eH > 0 and P_SS > 0:
        t_net = 0.0158 * k_a * span_short * math.sqrt(P_SS / (C_d * R_eH))
    else:
        t_net = 0.0

    t_gross_req = t_net + t_corr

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

    notes = (
        f"艉部外板: Ppl = PSS = {P_SS:.2f} kN/m², 短边 b={span_short:.0f} mm, 长边 a={span_long:.0f} mm; "
        f"ka={k_a:.4f}, ReH={R_eH:.0f} N/mm², Cd={C_d:.1f}; "
        f"最小净板厚 t_net={t_net:.3f} mm, 毛板厚要求 t_gross={t_gross_req:.3f} mm (tc={t_corr:.1f} mm)。"
    )

    return SternPlatingScantlingResult(
        P_SS=P_SS,
        P_pl=P_SS,
        b=span_short,
        a=span_long,
        k_a1=k_a1,
        k_a2=round(k_a2, 4),
        k_a=round(k_a, 4),
        C_d=C_d,
        R_eH=R_eH,
        t_net=round(t_net, 3),
        t_corr=t_corr,
        t_gross_req=round(t_gross_req, 3),
        t_provided_gross=t_provided_gross,
        t_provided_net=round(t_provided_net, 3) if t_provided_net is not None else None,
        ratio=round(ratio, 3) if ratio is not None else None,
        is_compliant=is_compliant,
        notes=notes
    )


# ============================================================================
# 3. 艉部骨材校核算法 (Stern Stiffener Scantling)
# ============================================================================

def calculate_stern_stiffener_scantling(
    P_SS: float,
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
    profile_type: str = "bulb",
    b_f: Optional[float] = None,
    t_f: Optional[float] = None,
    phi_w_deg: float = 90.0,
    has_tripping_bracket: bool = False
) -> SternStiffenerScantlingResult:
    """
    根据 DNV 规范 (stern_slamming.docx 第 3.2 节 & Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5])
    计算艉部骨材腹板厚度、要求塑性模数与实际截面净塑性模数推导校核。
    """
    if P_SS < 0 or s <= 0 or l_bdg <= 0 or l_shr <= 0 or d_shr <= 0:
        raise ValueError("输入尺寸与载荷必须大于 0！")

    P_st = 0.5 * P_SS
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 腹板净厚度
    t_w_req = (1000.0 * f_shr * P_st * s * l_shr) / (d_shr * tau_eH)

    # 2. 弯矩项塑性模数
    Z_pl_bend = (1000.0 * 1.2 * P_st * s * (l_bdg ** 2)) / (f_pl * R_eH)

    # 3. 剪力折减附加项
    actual_twa = t_wa if (t_wa is not None and t_wa > 0) else t_w_req
    ratio_t = t_w_req / actual_twa

    if ratio_t >= 1.0:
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

    # 若未显式输入 Z_pl_act，则以公式推导出的 Z_pl_calc 为校核基准
    effective_Z_act = Z_pl_act if (Z_pl_act is not None and Z_pl_act > 0) else Z_pl_calc

    # 校核判定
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
        f"艉部骨材 [{profile_type}]: Pst = 0.5 * PSS = {P_st:.2f} kN/m², 间距 s={s:.2f} m, 跨长 l_bdg={l_bdg:.2f} m; "
        f"要求腹板 tw={t_w_req:.3f} mm, 要求塑性模数 Zpl={Z_pl_req:.2f} cm³ (弯曲={Z_pl_bend:.2f}, 剪力附加={Z_pl_shear_add:.2f}); "
        f"实际截面有效塑性模数 Z_pl_act={effective_Z_act:.2f} cm³ (腹板贡献={z_details.get('term_web', 0.0):.2f}, "
        f"面板贡献={z_details.get('term_flange', 0.0):.2f}, beta={z_details.get('beta', 0.5):.4f}, gamma={z_details.get('gamma', 1.0):.4f})。"
    )

    return SternStiffenerScantlingResult(
        P_SS=P_SS,
        P_st=P_st,
        s=s,
        l_bdg=l_bdg,
        l_shr=l_shr,
        d_shr=d_shr,
        h_w=h_w,
        t_p=t_p,
        f_pl=f_pl,
        f_shr=f_shr,
        n_s=n_s,
        R_eH=R_eH,
        tau_eH=round(tau_eH, 2),
        t_w_req=round(t_w_req, 3),
        Z_pl_bend=round(Z_pl_bend, 2),
        Z_pl_shear_add=round(Z_pl_shear_add, 2),
        Z_pl_req=round(Z_pl_req, 2),
        t_wa=t_wa,
        Z_pl_act=effective_Z_act,
        t_w_compliant=t_w_compliant,
        Z_compliant=Z_compliant,
        ratio_tw=round(ratio_tw, 3) if ratio_tw is not None else None,
        ratio_Z=round(ratio_Z, 3) if ratio_Z is not None else None,
        profile_type=profile_type,
        Z_pl_calc=Z_pl_calc,
        gamma=z_details.get("gamma", 1.0),
        beta=z_details.get("beta", 0.5),
        h_w_eq=z_details.get("hw_eq", h_w),
        b_f_eq=z_details.get("bf_eq", 0.0),
        t_f_eq=z_details.get("tf_eq", 0.0),
        A_f_eq=z_details.get("Af_eq", 0.0),
        phi_w_deg=phi_w_deg,
        notes=notes
    )


# ============================================================================
# 4. 艉部主要支撑构件 PSM 校核 (纵桁 / 强肋骨)
# ============================================================================

def calculate_stern_psm_scantling(
    P_SS: float,
    l_1: float,
    l_2: float,
    l_bdg: float,
    l_shr: float,
    b_panel: float,
    f_bdg: float = 12.0,
    f_shr: float = 0.5,
    R_eH: float = 235.0,
    t_w_act: Optional[float] = None,
    A_shr_off: Optional[float] = None,
    Z_off: Optional[float] = None,
    h_w: Optional[float] = None,
    t_f: Optional[float] = None,
    t_p: Optional[float] = None,
    b_f: Optional[float] = None,
    b_p: Optional[float] = None,
    phi_w_deg: float = 90.0
) -> SternPSMScantlingResult:
    """
    根据 DNV 规范 (stern_slamming.docx 第 3.3 节 & Pt.3 Ch.3 Sec.7 [1.4.6]) 计算艉部主要支撑构件 (纵桁/强肋骨)。

    公式:
        PPSM = 0.4 * PSS
        S = (l1 + l2) / 2
        fshr = 0.5
        Ashr = (10 * fshr * PPSM * S * l_shr) / tau_eH   (cm²)
        tw_min = (b_panel / 75) * sqrt(ReH / 235)        (mm)
        Zreq = (1000 * PPSM * S * l_bdg^2) / (fbdg * ReH) (cm³)

    实际剪切面积 (DNV Pt.3 Ch.3 Sec.7 [1.4.6]):
        Ashr_0 = (hw + tf + tp) * tw * 10^-2  (cm²)
        当 phi_w < 75 deg 时: Ashr_off = Ashr_0 * sin(phi_w)
        当 phi_w >= 75 deg 时: Ashr_off = Ashr_0

    构件应力:
        sigma = (1000 * PPSM * S * l_bdg^2) / (fbdg * Zoff) <= ReH
        tau = (10 * fshr * PPSM * S * l_shr) / Ashr_off <= tau_eH
    """
    if P_SS < 0 or l_bdg <= 0 or l_shr <= 0 or b_panel <= 0 or R_eH <= 0:
        raise ValueError("尺寸、材料强度及载荷参数必须大于 0！")

    P_PSM = 0.4 * P_SS
    S = (l_1 + l_2) / 2.0
    f_bdg_applied = max(10.0, f_bdg)
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 腹板最小净厚度 tw
    t_w_min = (b_panel / 75.0) * math.sqrt(R_eH / 235.0)

    # 2. 要求剪切面积 Ashr
    A_shr_req = (10.0 * f_shr * P_PSM * S * l_shr) / tau_eH

    # 3. 要求剖面模数 Zreq
    Z_req = (1000.0 * P_PSM * S * (l_bdg ** 2)) / (f_bdg_applied * R_eH)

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

    # 判定
    tw_compliant = None
    if t_w_act is not None:
        tw_compliant = (t_w_act >= t_w_min)

    Ashr_compliant = None
    if A_shr_off is not None:
        Ashr_compliant = (A_shr_off >= A_shr_req)

    stress_compliant = None
    if sigma_act is not None and tau_act is not None:
        stress_compliant = (sigma_act <= sigma_perm) and (tau_act <= tau_perm)
    elif sigma_act is not None:
        stress_compliant = (sigma_act <= sigma_perm)
    elif tau_act is not None:
        stress_compliant = (tau_act <= tau_perm)

    notes = (
        f"艉部 PSM (纵桁/强肋骨): PPSM = 0.4 * PSS = {P_PSM:.2f} kN/m², 间距 S={S:.2f} m; "
        f"要求腹板 tw_min={t_w_min:.2f} mm (b={b_panel:.0f} mm), 要求剪切面积 Ashr={A_shr_req:.2f} cm², "
        f"要求模数 Zreq={Z_req:.1f} cm³。"
    )

    return SternPSMScantlingResult(
        P_SS=P_SS,
        P_PSM=round(P_PSM, 2),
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
        A_shr_req=round(A_shr_req, 2),
        Z_req=round(Z_req, 2),
        t_w_act=t_w_act,
        A_shr_off=A_shr_off,
        Z_off=Z_off,
        sigma_act=round(sigma_act, 2) if sigma_act is not None else None,
        sigma_perm=round(sigma_perm, 2),
        tau_act=round(tau_act, 2) if tau_act is not None else None,
        tau_perm=round(tau_perm, 2),
        tw_compliant=tw_compliant,
        Ashr_compliant=Ashr_compliant,
        stress_compliant=stress_compliant,
        A_shr_0=A_shr_0,
        h_w=h_w,
        t_f=t_f,
        t_p=t_p,
        b_f=b_f,
        b_p=b_p_calc,
        Z_off_calc=Z_off_calc,
        z_NA=z_NA,
        Iy_cm4=Iy_cm4,
        phi_w_deg=phi_w_deg,
        notes=notes
    )
