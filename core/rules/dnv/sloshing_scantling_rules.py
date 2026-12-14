"""
晃荡与液体冲击构件尺寸与校核规范模块 (Sloshing & Liquid Impact Scantling Rules Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3], Pt.3 Ch.10 Sec.1 及 sloshing_and_liquid_impact_part3.docx
核心内容:
Part A (Sec. 3.1): 晃荡压力下的构件尺寸要求 (Scantling requirements due to sloshing pressure)
  1. 板格厚度要求 (Sec. 3.1.1):
     - t = 0.0158 * alpha_p * b * sqrt(P_slh / (Ca * ReH))
     - P_slh 取 max(P_slh-l, P_slh-t)，内部防荡构件不小于 P_slh-min
  2. 骨材剖面模数要求 (Sec. 3.1.2):
     - Z = (1000 * fu * P_slh * s * l_bdg^2) / (f_bdg * Cs * ReH)
  3. 主要支撑构件防倾肘板 (Sec. 3.1.3):
     - Z = (1000 * P_slh * s_trip * h^2) / (2 * Cs * ReH)  [Cs = 0.75]
     - Ashr = (10 * P_slh * s_trip * h) / (Ct * tau_eH)   [Ct = 0.75]
     - P_slh 取 max(P_slh-l, P_slh-t, P_slh-wf, P_slh-grd, P_slh-min)

Part B (Sec. 3.2): 液体冲击载荷下的构件尺寸要求 (Scantling requirements due to liquid impact pressure)
  1. 设计冲击压力取值 (Sec. 3.2.1):
     - P_i = max(P_i-l, P_i-t, P_i-corner) (涵盖上部与下部光板冲击的最大值)
  2. 板格加强厚度 (Sec. 3.2.2):
     - P_pl = P_i, 引用 Sec.1 [3.1] 算法 (Cd = 1.5, ka)
  3. 骨材加强剖面模数与腹板 (Sec. 3.2.3):
     - P_st = 0.5 * P_i, 引用 Sec.1 [3.2] 算法
  4. 骨材连接与焊缝角高 (Sec. 3.2.4):
     - 焊脚长度: t_leg = 1.2 * s * P_i * 10^-5 (mm)
  5. 局部支承桁材 (PSM) 弯曲与抗剪能力 (Sec. 3.2.5):
     - Z = (1000 * P_i * S * kp * lp * l_bdg) / (f_bdg * ReH) (cm³)
     - Ashr = (10 * f_shr * P_i * S * l_shr * kp) / tau_eH (cm²)  [f_shr = 0.63]
     - 桁材腹板焊脚长度: t_leg = 1.2 * s * P_i * 10^-5 (mm)
"""

import math
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List

# 导入通用特殊校核模块函数
try:
    from .special_scantling_rules import (
        calculate_ka,
        calculate_plating_scantling,
        calculate_stiffener_scantling,
        PlatingScantlingResult,
        StiffenerScantlingResult,
    )
except ImportError:
    from special_scantling_rules import (
        calculate_ka,
        calculate_plating_scantling,
        calculate_stiffener_scantling,
        PlatingScantlingResult,
        StiffenerScantlingResult,
    )


# ============================================================================
# 数据结构定义 (Data Structures)
# ============================================================================

@dataclass
class SloshingPlateResult:
    """Part A.1: 晃荡压力下的板格尺寸结果 (Sec. 3.1.1)"""
    P_slh_applied: float        # 计算采用的晃荡压力 (kN/m²) = max(P_slh-l, P_slh-t, P_min)
    b_panel: float              # 板格短边 (mm)
    a_panel: float              # 板格长边 (mm)
    alpha_p: float              # 长宽比因子 1.2 - b / (2.1 * a) [0.72 ~ 1.0]
    C_a: float                  # 许用应力系数 AC-I (按规范公式与 Table 1 计算得出)
    R_eH: float                 # 材料屈服强度 (N/mm²)
    t_net: float                # 最小净板厚 (mm)
    t_corr: float               # 腐蚀裕量 (mm)
    t_gross: float              # 最小毛板厚 (mm)
    t_actual: Optional[float] = None
    is_compliant: Optional[bool] = None
    beta_a: float = 0.90        # Table 1 构件系数 beta_a
    alpha_a: float = 0.50       # Table 1 构件系数 alpha_a
    Ca_max: float = 0.80        # Table 1 上限系数 Ca_max
    sigma_hg: float = 0.0       # 船体梁正应力 sigma_hg (N/mm²)
    member_type_desc: str = ""  # 构件分类说明
    notes: str = ""


@dataclass
class SloshingStiffenerResult:
    """Part A.2: 晃荡压力下的骨材剖面模数结果 (Sec. 3.1.2)"""
    P_slh_applied: float        # 计算采用的晃荡压力 (kN/m²)
    s: float                    # 骨材间距 (m)
    l_bdg: float                # 弯曲跨距 (m)
    f_u: float                  # 非对称型材系数 (T型=1.00, 球扁钢=1.03, 角钢=1.15)
    f_bdg: float                # 弯矩系数 (固定端=12/10, 简支=8)
    C_s: float                  # 许用应力系数 AC-I (按 Table 3 & 4 规范计算或自定义)
    R_eH: float                 # 材料屈服强度 (N/mm²)
    Z_net_req: float            # 要求的剖面模数 (cm³)
    Z_actual: Optional[float] = None
    is_compliant: Optional[bool] = None
    f_m: float = 2.0            # Table 5 弯矩折减修正系数 (两端固定=2.00/2.33, 一端固定=1.77)
    beta_s: float = 0.95        # Table 4 构件系数 beta_s
    alpha_s: float = 1.00       # Table 4 构件系数 alpha_s
    Cs_max: float = 0.85        # Table 4 上限系数 Cs_max
    sigma_hg: float = 0.0       # 船体梁正应力 sigma_hg (N/mm²)
    support_desc: str = ""      # 支承条件与工况描述
    notes: str = ""


@dataclass
class TrippingBracketResult:
    """Part A.3: 支持主支撑构件的防倾肘板结果 (Sec. 3.1.3)"""
    P_slh_applied: float        # 计算压力 (kN/m²) = max(P_l, P_t, P_wf, P_grd, P_min)
    s_trip: float               # 防倾肘板间距 (m)
    h_bracket: float            # 肘板高度 h (m)
    C_s: float                  # 许用弯曲应力系数 = 0.75
    C_t: float                  # 许用剪应力系数 = 0.75
    R_eH: float                 # 材料屈服强度 (N/mm²)
    tau_eH: float               # 剪切屈服强度 = ReH / sqrt(3)
    Z_req: float                # 根部有效范围要求剖面模数 (cm³)
    A_shr_req: float            # 扣除开孔后要求的剪切面积 (cm²)
    b_eff_plate: float          # 计算剖面模数的有效带板宽度 h/3 (m)
    Z_actual: Optional[float] = None
    A_shr_actual: Optional[float] = None
    is_compliant: Optional[bool] = None
    notes: str = ""


@dataclass
class ImpactGirderResult:
    """Part B.5: 承受液体冲击的局部桁材 (PSM) 结果 (Sec. 3.2.5)"""
    P_i_applied: float          # 采用的设计冲击压力 (kN/m²)
    member_type: str            # "horizontal" (水平桁) 或 "vertical" (垂直桁/强肋骨)
    S: float                    # 构件间距 (m)
    l_bdg: float                # 弯曲跨度 (m)
    l_shr: float                # 剪切跨度 (m)
    l_s_ref: float              # 参考晃荡长/宽 l_slh 或 b_slh (m)
    l_p: float                  # 有效受载长度 min(l_p_input, l_bdg, 0.1 l_s_ref) (m)
    b_width: float              # 影响宽度 (m)
    k_p: float                  # 面积折减系数 [0.25 ~ 1.0]
    f_bdg: float                # 弯矩系数 (默认 10.0 或 12.0)
    f_shr: float                # 剪力系数 = 0.63
    R_eH: float                 # 屈服极限 (N/mm²)
    tau_eH: float               # 剪切屈服极限 (N/mm²)
    Z_req: float                # 要求剖面模数 (cm³)
    A_shr_req: float            # 要求剪切面积 (cm²)
    t_leg_weld: float           # 腹板角焊缝焊脚尺寸 (mm)
    l_p_input: float = 0.0      # 用户输入的受载长度 (m)
    l_p_eff: float = 0.0        # 规范内部自动校核后采用的受载长度 (m)
    l_p_limit: float = 0.0      # 规范优惠上限 0.1 * l'_s (m)
    l_slh: float = 0.0          # 晃荡长度 (m)
    b_slh: float = 0.0          # 晃荡宽度 (m)
    impact_direction: str = "longitudinal" # 冲击压力作用方向 ("longitudinal" 或 "transverse")
    Z_actual: Optional[float] = None
    A_shr_actual: Optional[float] = None
    is_compliant: Optional[bool] = None
    notes: str = ""


@dataclass
class SloshingScantlingSummaryResult:
    """整套构件尺寸与校核综合评估报告"""
    # Part A 结果
    slosh_plate: SloshingPlateResult
    slosh_stiffener: SloshingStiffenerResult
    slosh_tripping: TrippingBracketResult
    # Part B 结果
    impact_plate: PlatingScantlingResult
    impact_stiffener: StiffenerScantlingResult
    impact_girder: ImpactGirderResult
    t_leg_stiffener: float      # 骨材连续角焊缝焊脚 (mm)
    warnings: List[str] = field(default_factory=list)
    notes: str = ""


# ============================================================================
# 1. Part A: 晃荡载荷下的构件尺寸算法 (Sec. 3.1)
# ============================================================================

def calculate_alpha_p(b_mm: float, a_mm: float) -> float:
    """
    计算规范板格长宽比修正系数: alpha_p = 1.2 - b / (2.1 * a)
    约束: 0.72 <= alpha_p <= 1.0
    """
    if a_mm <= 0 or b_mm <= 0:
        return 1.0
    b_s = min(b_mm, a_mm)
    a_l = max(b_mm, a_mm)
    val = 1.2 - (b_s / (2.1 * a_l))
    return max(0.72, min(1.0, val))


def calculate_ca_by_rule(
    beta_a: float = 0.90,
    alpha_a: float = 0.50,
    sigma_hg: float = 0.0,
    R_eH: float = 235.0,
    Ca_max: float = 0.80
) -> Tuple[float, float]:
    """
    根据 DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3.1.1] 及 Table 1 计算板格许用弯曲应力系数 C_a:
      C_a = beta_a - alpha_a * (|sigma_hg| / R_eH)
      not to be taken greater than C_{a-max}
    返回: (C_a_applied, C_a_raw)
    """
    sigma_abs = abs(sigma_hg)
    reh_eff = max(1.0, R_eH)
    ca_raw = beta_a - alpha_a * (sigma_abs / reh_eff)
    ca_applied = min(Ca_max, ca_raw)
    # 物理安全下限: C_a 必须为正数
    ca_applied = max(0.01, ca_applied)
    return round(ca_applied, 4), round(ca_raw, 4)


def get_ca_table1_coefficients(member_type_key: str) -> Dict[str, float]:
    """
    根据 DNV Table 1 返回预设构件系数:
      - 'longitudinal_long_stiffened': 纵向构件-纵骨架设 (beta_a=0.90, alpha_a=0.50, Ca_max=0.80)
      - 'longitudinal_trans_stiffened': 纵向构件-横骨架设 (beta_a=0.90, alpha_a=1.00, Ca_max=0.80)
      - 'other_members': 其他构件/横舱壁 (beta_a=0.80, alpha_a=0.00, Ca_max=0.80)
    """
    k = str(member_type_key).lower()
    if ("trans" in k or "横骨" in k) and ("long" in k or "纵向" in k):
        return {"beta_a": 0.90, "alpha_a": 1.00, "Ca_max": 0.80}
    elif "other" in k or "其他" in k or "横向" in k or "舱壁" in k:
        return {"beta_a": 0.80, "alpha_a": 0.00, "Ca_max": 0.80}
    else:
        return {"beta_a": 0.90, "alpha_a": 0.50, "Ca_max": 0.80}


def calculate_sloshing_plating_scantling(
    P_slh_l: float,
    P_slh_t: float,
    P_slh_min: float = 20.0,
    b_mm: float = 800.0,
    a_mm: float = 2400.0,
    C_a: Optional[float] = None,
    R_eH: float = 235.0,
    t_corr: float = 2.0,
    t_actual_gross: Optional[float] = None,
    is_internal_member: bool = True,
    beta_a: float = 0.90,
    alpha_a: float = 0.50,
    Ca_max: float = 0.80,
    sigma_hg: float = 0.0,
    member_type_desc: str = "纵向构件-纵骨架设板格"
) -> SloshingPlateResult:
    """
    计算晃荡压力下的板格最小净厚度与毛板厚度 (Sec. 3.1.1)。
    P_slh 取 max(P_slh-l, P_slh-t)，内部防荡构件不小于 P_slh-min。
    C_a = min(Ca_max, beta_a - alpha_a * (|sigma_hg| / R_eH))
    t = 0.0158 * alpha_p * b * sqrt(P_slh / (Ca * ReH))
    """
    if is_internal_member:
        P_slh = max(P_slh_l, P_slh_t, P_slh_min)
    else:
        P_slh = max(P_slh_l, P_slh_t)

    alpha_p = calculate_alpha_p(b_mm, a_mm)
    b_short = min(b_mm, a_mm)

    if C_a is not None and C_a > 0:
        C_a_eff = C_a
        ca_raw = C_a
    else:
        C_a_eff, ca_raw = calculate_ca_by_rule(
            beta_a=beta_a, alpha_a=alpha_a, sigma_hg=sigma_hg, R_eH=R_eH, Ca_max=Ca_max
        )

    if C_a_eff * R_eH > 0 and P_slh >= 0:
        t_net = 0.0158 * alpha_p * b_short * math.sqrt(P_slh / (C_a_eff * R_eH))
    else:
        t_net = 0.0

    t_gross = t_net + t_corr
    is_comp = None
    if t_actual_gross is not None and t_actual_gross > 0:
        is_comp = (t_actual_gross >= t_gross)

    notes = (
        f"采用晃荡设计压力 P_slh = {P_slh:.2f} kPa (P_l={P_slh_l:.2f}, P_t={P_slh_t:.2f}, P_min={P_slh_min:.1f}); "
        f"alpha_p = {alpha_p:.3f}; 构件类型: {member_type_desc}; "
        f"Ca = min(Ca-max({Ca_max:.2f}), {beta_a:.2f} - {alpha_a:.2f}·(|{sigma_hg:.1f}|/{R_eH})) = {C_a_eff:.4f}; "
        f"ReH = {R_eH} N/mm²。"
    )

    return SloshingPlateResult(
        P_slh_applied=round(P_slh, 2),
        b_panel=b_short,
        a_panel=max(b_mm, a_mm),
        alpha_p=round(alpha_p, 4),
        C_a=round(C_a_eff, 4),
        R_eH=R_eH,
        t_net=round(t_net, 3),
        t_corr=t_corr,
        t_gross=round(t_gross, 3),
        t_actual=t_actual_gross,
        is_compliant=is_comp,
        beta_a=beta_a,
        alpha_a=alpha_a,
        Ca_max=Ca_max,
        sigma_hg=sigma_hg,
        member_type_desc=member_type_desc,
        notes=notes
    )


def calculate_cs_by_rule(
    beta_s: float = 0.95,
    alpha_s: float = 1.00,
    sigma_hg: float = 0.0,
    R_eH: float = 235.0,
    Cs_max: float = 0.85,
    f_m: float = 2.00,
    use_fm: bool = False,
    is_simply_supported_cs_max: bool = False
) -> Tuple[float, float]:
    """
    根据 DNV-RU-SHIP Pt.3 Ch.4 Sec.6 Table 3 及 Table 4 计算骨材许用弯曲应力系数 C_s。
    - 基础公式: Cs = beta_s - alpha_s * (|sigma_hg| / R_eH) (不超过 Cs_max)
    - 乘 fm 工况: Cs = fm * (beta_s - alpha_s * (|sigma_hg| / R_eH)) (不超过 Cs_max)
    - 简支特定工况: Cs = Cs_max
    返回: (Cs_applied, Cs_raw)
    """
    if is_simply_supported_cs_max:
        return round(Cs_max, 4), round(Cs_max, 4)

    sigma_abs = abs(sigma_hg)
    reh_eff = max(1.0, R_eH)
    term = beta_s - alpha_s * (sigma_abs / reh_eff)

    if use_fm and f_m > 0:
        raw = f_m * term
    else:
        raw = term

    cs_applied = min(Cs_max, raw)
    cs_applied = max(0.01, cs_applied)
    return round(cs_applied, 4), round(raw, 4)


def get_cs_table4_coefficients(member_type_key: str) -> Dict[str, float]:
    """
    根据 DNV Table 4 返回骨材预设系数 (AC-I):
      - 'longitudinal_members': 纵向构件 (beta_s=0.95, alpha_s=1.00, Cs_max=0.85)
      - 'other_members': 其他构件/横向构件/横舱壁 (beta_s=0.85, alpha_s=0.00, Cs_max=0.85)
    """
    k = str(member_type_key).lower()
    if "other" in k or "其他" in k or "横向" in k or "横舱壁" in k:
        return {"beta_s": 0.85, "alpha_s": 0.00, "Cs_max": 0.85}
    else:
        return {"beta_s": 0.95, "alpha_s": 1.00, "Cs_max": 0.85}


def get_fu_coefficient(profile_type_key: str) -> float:
    """
    根据 DNV Pt.3 Ch.4 Sec.6 [3.1.2] 返回非对称截面系数 fu:
      - 扁钢与对称截面(T型钢): fu = 1.00
      - 球扁钢 (Bulb profiles): fu = 1.03
      - 不对称截面(角钢/不等边角钢 L-profiles): fu = 1.15
    """
    k = str(profile_type_key).lower()
    if "bulb" in k or "球" in k:
        return 1.03
    elif "unsym" in k or "角" in k or "l-profile" in k or "l型" in k or "不等边" in k:
        return 1.15
    else:
        return 1.00


def get_fbdg_and_fm_table5(support_key: str) -> Tuple[float, float]:
    """
    根据 DNV Table 5 返回弯矩系数 f_bdg 与修正系数 f_m (AC-I):
      - 'fixed_horizontal_or_upper': 两端固定-水平骨材及垂直骨材上端 (f_bdg=12.00, fm=2.00)
      - 'fixed_vertical_lower': 两端固定-垂直骨材下端 (f_bdg=10.00, fm=2.33)
      - 'one_fixed_one_simply': 一端固定一端简支 (f_bdg=8.00, fm=1.77)
      - 'simply_supported': 两端简支 (f_bdg=8.00, fm=1.00)
    """
    k = str(support_key).lower()
    if "lower" in k or "下端" in k:
        return 10.00, 2.33
    elif "one" in k or "一端" in k:
        return 8.00, 1.77
    elif "simply" in k or "简支" in k:
        return 8.00, 1.00
    else:
        return 12.00, 2.00


def calculate_sloshing_stiffener_scantling(
    P_slh_l: float,
    P_slh_t: float,
    P_slh_min: float = 20.0,
    s_m: float = 0.8,
    l_bdg_m: float = 2.5,
    f_u: float = 1.00,
    f_bdg: float = 12.0,
    C_s: Optional[float] = None,
    f_m: float = 2.00,
    beta_s: float = 0.95,
    alpha_s: float = 1.00,
    Cs_max: float = 0.85,
    sigma_hg: float = 0.0,
    use_fm: bool = False,
    is_simply_supported_cs_max: bool = False,
    R_eH: float = 235.0,
    Z_actual: Optional[float] = None,
    is_internal_member: bool = True,
    support_desc: str = "两端固定-水平/上端 (f_bdg=12.0, fm=2.00)"
) -> SloshingStiffenerResult:
    """
    计算晃荡压力下的骨材剖面模数 Z (Sec. 3.1.2)。
    Z = (1000 * fu * P_slh * s * l_bdg^2) / (f_bdg * Cs * ReH)  (cm³)
    """
    if is_internal_member:
        P_slh = max(P_slh_l, P_slh_t, P_slh_min)
    else:
        P_slh = max(P_slh_l, P_slh_t)

    if C_s is not None and C_s > 0:
        C_s_eff = C_s
        cs_raw = C_s
    else:
        C_s_eff, cs_raw = calculate_cs_by_rule(
            beta_s=beta_s,
            alpha_s=alpha_s,
            sigma_hg=sigma_hg,
            R_eH=R_eH,
            Cs_max=Cs_max,
            f_m=f_m,
            use_fm=use_fm,
            is_simply_supported_cs_max=is_simply_supported_cs_max
        )

    den = f_bdg * C_s_eff * R_eH
    if den > 0 and P_slh >= 0:
        Z_req = (1000.0 * f_u * P_slh * s_m * (l_bdg_m ** 2)) / den
    else:
        Z_req = 0.0

    is_comp = None
    if Z_actual is not None and Z_actual > 0:
        is_comp = (Z_actual >= Z_req)

    notes = (
        f"采用晃荡设计压力 P_slh = {P_slh:.2f} kPa; fu = {f_u:.2f}; f_bdg = {f_bdg:.2f}, fm = {f_m:.2f}; "
        f"Cs = {C_s_eff:.4f} (Table 4: beta_s={beta_s:.2f}, alpha_s={alpha_s:.2f}, Cs_max={Cs_max:.2f}); "
        f"支承工况: {support_desc}; ReH = {R_eH} N/mm²。"
    )

    return SloshingStiffenerResult(
        P_slh_applied=round(P_slh, 2),
        s=s_m,
        l_bdg=l_bdg_m,
        f_u=f_u,
        f_bdg=f_bdg,
        C_s=C_s_eff,
        R_eH=R_eH,
        Z_net_req=round(Z_req, 2),
        Z_actual=Z_actual,
        is_compliant=is_comp,
        f_m=f_m,
        beta_s=beta_s,
        alpha_s=alpha_s,
        Cs_max=Cs_max,
        sigma_hg=sigma_hg,
        support_desc=support_desc,
        notes=notes
    )


def calculate_sloshing_tripping_bracket_scantling(
    P_slh_l: float,
    P_slh_t: float,
    P_slh_wf: float = 0.0,
    P_slh_grd: float = 0.0,
    P_slh_min: float = 20.0,
    s_trip_m: float = 1.5,
    h_m: float = 1.0,
    R_eH: float = 235.0,
    Z_actual: Optional[float] = None,
    A_shr_actual: Optional[float] = None
) -> TrippingBracketResult:
    """
    计算主支撑构件防倾肘板的剖面模数与剪切面积 (Sec. 3.1.3)。
    P_slh = max(P_slh-l, P_slh-t, P_slh-wf, P_slh-grd, P_slh-min)
    Z = (1000 * P_slh * s_trip * h^2) / (2 * Cs * ReH)   [Cs = 0.75]
    Ashr = 10 * P_slh * s_trip * h / (Ct * tau_eH)        [Ct = 0.75, tau_eH = ReH / sqrt(3)]
    有效带板宽 = h / 3
    """
    P_slh = max(P_slh_l, P_slh_t, P_slh_wf, P_slh_grd, P_slh_min)
    C_s = 0.75
    C_t = 0.75
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 剖面模数 Z (cm³)
    den_z = 2.0 * C_s * R_eH
    if den_z > 0 and P_slh >= 0:
        Z_req = (1000.0 * P_slh * s_trip_m * (h_m ** 2)) / den_z
    else:
        Z_req = 0.0

    # 2. 净剪切面积 Ashr (cm²)
    den_a = C_t * tau_eH
    if den_a > 0 and P_slh >= 0:
        A_shr_req = (10.0 * P_slh * s_trip_m * h_m) / den_a
    else:
        A_shr_req = 0.0

    b_eff = h_m / 3.0

    is_comp = None
    if Z_actual is not None and A_shr_actual is not None:
        is_comp = (Z_actual >= Z_req) and (A_shr_actual >= A_shr_req)
    elif Z_actual is not None:
        is_comp = (Z_actual >= Z_req)
    elif A_shr_actual is not None:
        is_comp = (A_shr_actual >= A_shr_req)

    notes = (
        f"防倾肘板采用四大晃荡压力包络最大值: P_slh = {P_slh:.2f} kPa "
        f"(Pl={P_slh_l:.1f}, Pt={P_slh_t:.1f}, Pwf={P_slh_wf:.1f}, Pgrd={P_slh_grd:.1f}); "
        f"Cs=0.75, Ct=0.75, tau_eH={tau_eH:.1f} N/mm²。"
    )

    return TrippingBracketResult(
        P_slh_applied=round(P_slh, 2),
        s_trip=s_trip_m,
        h_bracket=h_m,
        C_s=C_s,
        C_t=C_t,
        R_eH=R_eH,
        tau_eH=round(tau_eH, 2),
        Z_req=round(Z_req, 2),
        A_shr_req=round(A_shr_req, 2),
        b_eff_plate=round(b_eff, 3),
        Z_actual=Z_actual,
        A_shr_actual=A_shr_actual,
        is_compliant=is_comp,
        notes=notes
    )


# ============================================================================
# 2. Part B: 液体冲击载荷下的构件尺寸算法 (Sec. 3.2)
# ============================================================================

def calculate_impact_girder_scantling(
    P_i: float,
    S_m: float = 3.0,
    l_bdg_m: float = 4.0,
    l_shr_m: float = 3.6,
    l_p_input: Optional[float] = None,
    l_s_ref: Optional[float] = None,
    l_slh: float = 28.0,
    b_slh: float = 20.0,
    impact_direction: Optional[str] = None,
    member_type: str = "horizontal",
    b_width_m: float = 2.0,
    f_bdg: float = 12.0,
    R_eH: float = 235.0,
    Z_actual: Optional[float] = None,
    A_shr_actual: Optional[float] = None
) -> ImpactGirderResult:
    """
    计算承受液体冲击的主支撑构件 (PSM, 水平桁与垂直强肋骨) 的剖面模数与抗剪面积 (Sec. 3.2.5)。
    - 参考尺度 l'_s:
        依据 DNV Pt.3 Ch.4 Sec.6 [3.2.5]: l'_s = l_slh (纵向冲击) 或 b_slh (横向冲击)。
        若指定了有效的 l_s_ref > 0，则优先采用该设定值；否则由构件/冲击方向自动确定。
    - 受载长度 lp (loaded length of girder):
        由用户输入 l_p_input，物理上限为构件跨度 l_bdg (maximum l_bdg)；
        规范给出优惠限值规定: 'need not be taken greater than 0.1 l_slh or 0.1 b_slh respectively';
        因此程序内部自动校核取有效计算受载长度:
        lp_eff = min(l_p_in, l_bdg_m, 0.1 * l'_s)
    - 面积折减系数 kp:
        水平桁 (horizontals): kp = 1.1 - 10 * (b / l'_s), min 0.25 (上限 1.0)
        垂直构件 (verticals):   kp = 1.1 - 10 * (lp_eff / l'_s), min 0.25 (上限 1.0)
    - 剖面模数: Z = (1000 * P_i * S * kp * lp_eff * l_bdg) / (f_bdg * ReH) (cm³)
    - 剪切面积: Ashr = (10 * f_shr * P_i * S * l_shr * kp) / tau_eH (cm²)  [f_shr = 0.63]
    - 腹板连续角焊缝焊脚: t_leg = 1.2 * s(mm) * P_i * 10^-5 (mm)
    """
    f_shr = 0.63
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 确定冲击作用方向与参考尺度 l'_s
    is_vert = ("vert" in member_type.lower() or "垂直" in member_type)
    if impact_direction:
        direction = impact_direction.lower()
    else:
        direction = "transverse" if is_vert else "longitudinal"

    if l_s_ref is not None and l_s_ref > 0:
        eff_ls_ref = l_s_ref
    else:
        eff_ls_ref = b_slh if direction == "transverse" else l_slh
        if eff_ls_ref <= 0:
            eff_ls_ref = 28.0

    # 2. 受载长度 lp 用户输入与内部自动校核
    # 物理上限为 l_bdg，规范限值不必大于 0.1 l's
    l_p_in = l_p_input if (l_p_input is not None and l_p_input > 0) else l_bdg_m
    l_p_capped = min(l_p_in, l_bdg_m)
    l_p_limit = 0.1 * eff_ls_ref if eff_ls_ref > 0 else l_bdg_m
    l_p_eff = min(l_p_capped, l_p_limit)

    # 3. 面积折减系数 kp
    if not is_vert:
        term = 10.0 * (b_width_m / eff_ls_ref) if eff_ls_ref > 0 else 0.0
        kp_raw = 1.1 - term
    else:
        term = 10.0 * (l_p_eff / eff_ls_ref) if eff_ls_ref > 0 else 0.0
        kp_raw = 1.1 - term

    k_p = max(0.25, min(1.0, kp_raw))

    # 4. 剖面模数 Z (cm³)
    den_z = f_bdg * R_eH
    if den_z > 0 and P_i >= 0:
        Z_req = (1000.0 * P_i * S_m * k_p * l_p_eff * l_bdg_m) / den_z
    else:
        Z_req = 0.0

    # 5. 剪切面积 Ashr (cm²)
    if tau_eH > 0 and P_i >= 0:
        A_shr_req = (10.0 * f_shr * P_i * S_m * l_shr_m * k_p) / tau_eH
    else:
        A_shr_req = 0.0

    # 6. 腹板焊脚长度
    s_web_spacing_mm = S_m * 1000.0
    t_leg = 1.2 * s_web_spacing_mm * P_i * 1e-5

    is_comp = None
    if Z_actual is not None and A_shr_actual is not None:
        is_comp = (Z_actual >= Z_req) and (A_shr_actual >= A_shr_req)
    elif Z_actual is not None:
        is_comp = (Z_actual >= Z_req)
    elif A_shr_actual is not None:
        is_comp = (A_shr_actual >= A_shr_req)

    notes = (
        f"构件类型: {'垂直强肋骨' if is_vert else '水平桁'} (冲击方向: {direction}); "
        f"P_i = {P_i:.2f} kPa, l's = {eff_ls_ref:.2f} m (l_slh={l_slh:.2f}, b_slh={b_slh:.2f}); "
        f"lp输入 = {l_p_in:.2f} m, 规范限值 0.1·l's = {l_p_limit:.2f} m, 采用 lp = {l_p_eff:.3f} m; "
        f"kp = {k_p:.3f}, f_bdg = {f_bdg:.2f}, f_shr = {f_shr}, tau_eH = {tau_eH:.1f} N/mm²。"
    )

    return ImpactGirderResult(
        P_i_applied=round(P_i, 2),
        member_type=member_type,
        S=S_m,
        l_bdg=l_bdg_m,
        l_shr=l_shr_m,
        l_s_ref=round(eff_ls_ref, 3),
        l_p=round(l_p_eff, 3),
        b_width=b_width_m,
        k_p=round(k_p, 3),
        f_bdg=f_bdg,
        f_shr=f_shr,
        R_eH=R_eH,
        tau_eH=round(tau_eH, 2),
        Z_req=round(Z_req, 2),
        A_shr_req=round(A_shr_req, 2),
        t_leg_weld=round(t_leg, 2),
        l_p_input=round(l_p_in, 3),
        l_p_eff=round(l_p_eff, 3),
        l_p_limit=round(l_p_limit, 3),
        l_slh=round(l_slh, 3),
        b_slh=round(b_slh, 3),
        impact_direction=direction,
        Z_actual=Z_actual,
        A_shr_actual=A_shr_actual,
        is_compliant=is_comp,
        notes=notes
    )


def calculate_stiffener_fillet_weld(s_mm: float, P_i: float) -> float:
    """
    计算冲击压力作用在骨材侧时骨材至板格的连续角焊缝焊脚长度 (Sec. 3.2.4):
    t_leg = 1.2 * s * P_i * 10^-5 (mm)
    """
    if s_mm <= 0 or P_i <= 0:
        return 0.0
    return 1.2 * s_mm * P_i * 1e-5


# ============================================================================
# 3. 综合多构件校核计算入口
# ============================================================================

def evaluate_full_sloshing_scantling(
    # --- 压力输入源 (从 Part 1 & Part 2 传递或手动输入) ---
    P_slh_l: float,
    P_slh_t: float,
    P_slh_wf: float = 0.0,
    P_slh_grd: float = 0.0,
    P_slh_min: float = 20.0,
    P_i_selected: float = 250.0,
    # --- 构件几何与材料参数 ---
    R_eH: float = 235.0,
    t_corr: float = 2.0,
    # Part A 板与骨材
    b_panel_mm: float = 800.0,
    a_panel_mm: float = 2400.0,
    C_a: Optional[float] = None,
    beta_a: float = 0.90,
    alpha_a: float = 0.50,
    Ca_max: float = 0.80,
    sigma_hg: float = 0.0,
    member_type_ca: str = "纵向构件-纵骨架设板格",
    s_stiff_m: float = 0.8,
    l_bdg_stiff_m: float = 2.5,
    f_u: float = 1.00,
    f_bdg_stiff: float = 12.0,
    f_m_stiff: float = 2.00,
    C_s_stiff: Optional[float] = None,
    beta_s: float = 0.95,
    alpha_s: float = 1.00,
    Cs_max: float = 0.85,
    use_fm_stiff: bool = False,
    is_simply_supported_cs_max: bool = False,
    support_desc_stiff: str = "两端固定-水平/上端 (f_bdg=12.0, fm=2.00)",
    # Part A 防倾肘板
    s_trip_m: float = 1.5,
    h_trip_m: float = 1.0,
    # Part B 骨材冲击与剪切
    l_shr_stiff_m: float = 2.3,
    d_shr_mm: float = 200.0,
    h_w_mm: float = 250.0,
    t_p_mm: float = 12.0,
    # Part B 局部桁材
    S_girder_m: float = 3.0,
    l_bdg_girder_m: float = 4.0,
    l_shr_girder_m: float = 3.6,
    l_p_girder_m: Optional[float] = None,
    l_s_ref: Optional[float] = None,
    l_slh_partb: float = 28.0,
    b_slh_partb: float = 20.0,
    girder_type: str = "horizontal",
    impact_dir_girder: Optional[str] = None,
    b_width_girder_m: float = 2.0,
    f_bdg_girder: float = 12.0,
    # 用户实际尺寸 (用于校核)
    actual_scantlings: Optional[Dict[str, float]] = None
) -> SloshingScantlingSummaryResult:
    """
    综合执行 Part A (晃荡载荷) 与 Part B (液体冲击载荷) 的全套构件尺寸计算与应力校核。
    """
    warnings: List[str] = []
    actuals = actual_scantlings or {}

    # 1. Part A.1 晃荡板格
    res_slosh_plate = calculate_sloshing_plating_scantling(
        P_slh_l=P_slh_l,
        P_slh_t=P_slh_t,
        P_slh_min=P_slh_min,
        b_mm=b_panel_mm,
        a_mm=a_panel_mm,
        C_a=C_a,
        R_eH=R_eH,
        t_corr=t_corr,
        t_actual_gross=actuals.get("t_plate_gross"),
        beta_a=beta_a,
        alpha_a=alpha_a,
        Ca_max=Ca_max,
        sigma_hg=sigma_hg,
        member_type_desc=member_type_ca
    )

    # 2. Part A.2 晃荡骨材
    res_slosh_stiff = calculate_sloshing_stiffener_scantling(
        P_slh_l=P_slh_l,
        P_slh_t=P_slh_t,
        P_slh_min=P_slh_min,
        s_m=s_stiff_m,
        l_bdg_m=l_bdg_stiff_m,
        f_u=f_u,
        f_bdg=f_bdg_stiff,
        C_s=C_s_stiff,
        f_m=f_m_stiff,
        beta_s=beta_s,
        alpha_s=alpha_s,
        Cs_max=Cs_max,
        sigma_hg=sigma_hg,
        use_fm=use_fm_stiff,
        is_simply_supported_cs_max=is_simply_supported_cs_max,
        R_eH=R_eH,
        Z_actual=actuals.get("Z_stiff"),
        support_desc=support_desc_stiff
    )

    # 3. Part A.3 晃荡防倾肘板
    res_tripping = calculate_sloshing_tripping_bracket_scantling(
        P_slh_l=P_slh_l,
        P_slh_t=P_slh_t,
        P_slh_wf=P_slh_wf,
        P_slh_grd=P_slh_grd,
        P_slh_min=P_slh_min,
        s_trip_m=s_trip_m,
        h_m=h_trip_m,
        R_eH=R_eH,
        Z_actual=actuals.get("Z_tripping"),
        A_shr_actual=actuals.get("Ashr_tripping")
    )

    # 4. Part B.2 冲击板格 (P_pl = P_i)
    res_impact_plate = calculate_plating_scantling(
        P_FB=P_i_selected,
        b=b_panel_mm,
        a=a_panel_mm,
        member_type="side_shell",  # P_pl = P_i
        curvature_type="flat",
        R_eH=R_eH,
        C_d=1.5,
        t_corr=t_corr,
        t_provided_gross=actuals.get("t_plate_gross")
    )

    # 5. Part B.3 冲击骨材 (P_st = 0.5 * P_i)
    res_impact_stiff = calculate_stiffener_scantling(
        P_FB=P_i_selected,
        s=s_stiff_m,
        l_bdg=l_bdg_stiff_m,
        l_shr=l_shr_stiff_m,
        d_shr=d_shr_mm,
        h_w=h_w_mm,
        t_p=t_p_mm,
        R_eH=R_eH,
        f_pl=16.0,
        f_shr=0.7,
        t_wa=actuals.get("tw_stiff_net"),
        Z_pl_act=actuals.get("Z_stiff"),
        is_bulwark_stiffener=False
    )

    # 6. Part B.4 骨材角焊缝焊脚
    t_leg_stiff = calculate_stiffener_fillet_weld(s_mm=s_stiff_m * 1000.0, P_i=P_i_selected)

    # 7. Part B.5 冲击支承桁材 (PSM)
    res_impact_girder = calculate_impact_girder_scantling(
        P_i=P_i_selected,
        S_m=S_girder_m,
        l_bdg_m=l_bdg_girder_m,
        l_shr_m=l_shr_girder_m,
        l_p_input=l_p_girder_m,
        l_s_ref=l_s_ref,
        l_slh=l_slh_partb,
        b_slh=b_slh_partb,
        impact_direction=impact_dir_girder,
        member_type=girder_type,
        b_width_m=b_width_girder_m,
        f_bdg=f_bdg_girder,
        R_eH=R_eH,
        Z_actual=actuals.get("Z_girder"),
        A_shr_actual=actuals.get("Ashr_girder")
    )

    # 比较晃荡厚度 vs 冲击厚度
    if res_impact_plate.t_gross_req > res_slosh_plate.t_gross:
        warnings.append(
            f"【控制工况提示】液体冲击载荷控制板厚要求: 冲击板厚毛厚度要求 {res_impact_plate.t_gross_req:.2f} mm "
            f"> 晃荡板厚要求 {res_slosh_plate.t_gross:.2f} mm。"
        )
    else:
        warnings.append(
            f"【控制工况提示】常态晃荡载荷控制板厚要求: 晃荡板厚毛厚度要求 {res_slosh_plate.t_gross:.2f} mm "
            f"≥ 冲击板厚要求 {res_impact_plate.t_gross_req:.2f} mm。"
        )

    notes = (
        f"Part A 晃荡压力采用: P_slh={res_slosh_plate.P_slh_applied:.2f} kPa, 防倾肘板 P_trip={res_tripping.P_slh_applied:.2f} kPa; "
        f"Part B 设计冲击压力采用: P_i={P_i_selected:.2f} kPa; 材料 ReH={R_eH} N/mm²。"
    )

    return SloshingScantlingSummaryResult(
        slosh_plate=res_slosh_plate,
        slosh_stiffener=res_slosh_stiff,
        slosh_tripping=res_tripping,
        impact_plate=res_impact_plate,
        impact_stiffener=res_impact_stiff,
        impact_girder=res_impact_girder,
        t_leg_stiffener=round(t_leg_stiff, 2),
        warnings=warnings,
        notes=notes
    )
