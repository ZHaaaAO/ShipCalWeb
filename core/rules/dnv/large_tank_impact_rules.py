"""
大型液舱冲击压力计算规范模块 (Impact Pressure in Larger Tanks Rules Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [2.4] 及 sloshing_and_liquid_impact_part2.docx
核心内容:
1. 适用范围与条件判据 (Application, Sec. 2.4.1):
   - 船长 L > 100 m
   - 有效晃荡长度 0.13 L < l_slh <= 0.16 L 和/或 有效晃荡宽度 b_slh > 0.56 B
2. GM 限制与液体自然晃荡周期计算 (Restrictions on GM & Natural Period, Sec. 2.4.2):
   - 液体自然固有晃荡周期: T_l,b = 1.132 * sqrt(e_t / f)
     其中 f = tanh(pi * h / e_t)
   - 评估液体晃荡周期与船舶横摇周期 T_roll、纵摇周期 T_pitch 的共振风险
3. 载荷计算 1: 液舱上部冲击压力 (Impact Pressure in Upper Part, Sec. 2.4.3):
   - 适用区域: 水平/倾斜表面 (甲板、水平桁等) 及相邻垂直壁面
   - 纵向冲击压力 P_i-l (横舱壁 0.15 l_slh 范围内)
   - 横向冲击压力 P_i-t (纵舱壁 0.15 b_slh 范围内)
   - 拐角冲击压力 P_i = max(P_i-t; P_i-l + 0.4 P_i-t)
   - 高度影响系数: k_f = min(1.0, 1 - 4*(0.6 - h/H)^2)
4. 载荷计算 2: 光板液舱下部冲击压力 (Impact Pressure in Lower Part of Smooth Tanks, Sec. 2.4.5 & 2.4.6):
   - 适用区域: 双层底光板液舱低装载工况 (2m < h < 0.2 l_slh 或 2m < h < 0.2 b_slh)
   - 横舱壁纵向冲击: P_i-l = 1.42 * rho * g0 * k * kl * l_slh * sin^2(delta)
   - 纵舱壁横向冲击: P_i-t = 1.5 * rho * g0 * kt * b_slh * sin^2(delta)
   - 拐角冲击: P_i = max(P_i-t; P_i-l + 0.4 P_i-t)
   - 舱底高于 D/2 时的放大系数 k_l, k_t (Sec. 2.4.6)
"""

import math
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List


# ============================================================================
# 数据结构定义 (Data Structures)
# ============================================================================

@dataclass
class LiquidResonanceResult:
    """液体晃荡自然周期与共振评估结果 (Sec. 2.4.2)"""
    h_fill: float              # 评估装载高度 (m)
    l_slh: float               # 纵向有效晃荡长度 (m)
    b_slh: float               # 横向有效晃荡宽度 (m)
    f_long: float              # 纵向双曲正切系数 tanh(pi*h/l_slh)
    f_trans: float             # 横向双曲正切系数 tanh(pi*h/b_slh)
    T_liquid_long: float       # 纵向液体自然周期 (s)
    T_liquid_trans: float      # 横向液体自然周期 (s)
    T_ship_pitch: float        # 船舶纵摇周期 (s)
    T_ship_roll: float         # 船舶横摇周期 (s)
    pitch_resonance_risk: bool # 纵向共振风险 (偏差 < 15%)
    roll_resonance_risk: bool  # 横向共振风险 (偏差 < 15%)
    warning_text: str          # 风险提示文案
    k_r: float = 0.0           # 横摇回转半径 (m)
    GM: float = 0.0            # 初稳性高 (m)
    f_T: float = 1.0           # 吃水系数 f_T = T_LC / T_SC (0.5 <= f_T <= 1.0)
    lambda_pitch: float = 0.0  # 纵摇波长 lambda_phi (m)
    roll_calc_mode: str = "auto"   # 横摇周期计算方式 ("auto" 或 "custom")
    pitch_calc_mode: str = "auto"  # 纵摇周期计算方式 ("auto" 或 "custom")


@dataclass
class UpperImpactPressureResult:
    """液舱上部水平/倾斜表面及相邻垂直壁面冲击压力 (Sec. 2.4.3)"""
    h_fill: float              # 评估装载高度 (m)
    H_tk: float                # 上部区域液舱高度 (m)
    gamma_deg: float           # 构件板与垂直线夹角 (deg)
    k_f: float                 # 高度影响系数
    k_m_l: float               # 纵向放大系数
    k_m_t: float               # 横向放大系数
    crit_ratio_l: float        # 判据阈值 (350 + L) / 3550
    P_i_l: float               # 纵向冲击压力 (kN/m²) [在 0.15 l_slh 内]
    P_i_t: float               # 横向冲击压力 (kN/m²) [在 0.15 b_slh 内]
    P_i_corner: float          # 拐角区域冲击压力 (kN/m²) max(P_i-t, P_i-l + 0.4*P_i-t)
    decay_len_l: float         # 纵向衰减到0的边界距离 0.3 l_slh (m)
    decay_len_t: float         # 横向衰减到0的边界距离 0.3 b_slh (m)
    refl_vert_depth_l: float   # 纵向垂直壁面反射深度 0.2 l_slh (m)
    refl_vert_depth_t: float   # 横向垂直壁面反射深度 0.2 b_slh (m)


@dataclass
class LowerSmoothImpactPressureResult:
    """光板液舱下部垂直与倾斜表面冲击压力 (Sec. 2.4.5 & 2.4.6)"""
    is_smooth_tank: bool       # 是否为光板液舱且无阻碍构件
    h_fill: float              # 低装载高度 (m)
    delta_deg: float           # 下部边界板与水平面夹角 (deg)
    k_ship_len: float          # 船长影响系数 k
    k_l: float                 # 纵向边界放大系数 (Sec. 2.4.6)
    k_t: float                 # 横向边界放大系数 (Sec. 2.4.6)
    P_i_l: float               # 横舱壁纵向冲击压力 (kN/m²) [高达 0.2 l_slh]
    P_i_t: float               # 纵舱壁横向冲击压力 (kN/m²) [高达 0.2 b_slh]
    P_i_corner: float          # 横舱壁最外侧拐角冲击压力 (kN/m²) [0.15 b_slh 内]
    height_limit_l: float      # 横舱壁作用高度 0.2 l_slh (m)
    height_limit_t: float      # 纵舱壁作用高度 0.2 b_slh (m)


@dataclass
class LargeTankImpactSummaryResult:
    """大型液舱冲击压力综合评估结论"""
    L_ship: float              # 船长 (m)
    B_ship: float              # 船宽 (m)
    D_ship: float              # 船深 (m)
    GM: float                  # 初稳性高 (m)
    rho_liquid: float          # 液体密度 (t/m³)
    l_slh: float               # 有效晃荡长度 (m)
    b_slh: float               # 有效晃荡宽度 (m)
    applies: bool              # 是否满足大液舱适用条件 (Sec. 2.4.1)
    cond_length: bool          # 长度条件 0.13L < l_slh <= 0.16L 是否满足
    cond_breadth: bool         # 宽度条件 b_slh > 0.56B 是否满足
    special_consideration: bool# 是否 l_slh > 0.16L 需专门考虑
    resonance: LiquidResonanceResult
    upper_impact: UpperImpactPressureResult
    lower_impact: LowerSmoothImpactPressureResult
    application_reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: str = ""


# ============================================================================
# 1. 适用条件与共振周期算法
# ============================================================================

def check_large_tank_application(L: float, B: float, l_slh: float, b_slh: float) -> Tuple[bool, bool, bool, bool, List[str]]:
    """
    核对大液舱适用范围 (Sec. 2.4.1):
    - 船长 L > 100 m
    - 且 0.13 L < l_slh <= 0.16 L 和/或 b_slh > 0.56 B
    - 特别考虑: l_slh > 0.16 L
    """
    reasons = []
    length_applies = (L > 100.0)
    if not length_applies:
        reasons.append(f"船长 L = {L:.1f} m <= 100 m，规范 Sec.2.4 仅适用于船长 L > 100 m 的大型船舶。")

    cond_len = (0.13 * L < l_slh <= 0.16 * L)
    cond_breadth = (b_slh > 0.56 * B)
    special_cons = (l_slh > 0.16 * L)

    if cond_len:
        reasons.append(f"满足纵向大液舱判据: 0.13 L ({0.13*L:.2f} m) < l_slh ({l_slh:.2f} m) <= 0.16 L ({0.16*L:.2f} m)。")
    if cond_breadth:
        reasons.append(f"满足横向大液舱判据: b_slh ({b_slh:.2f} m) > 0.56 B ({0.56*B:.2f} m)。")
    if special_cons:
        reasons.append(f"【注意】有效晃荡长度 l_slh ({l_slh:.2f} m) > 0.16 L ({0.16*L:.2f} m)，超出本条通用公式，需进行专门分析考虑 (Special consideration)。")

    if not cond_len and not cond_breadth and not special_cons:
        reasons.append(f"当前液舱尺寸未达到大液舱门槛 (l_slh 未处于 0.13L~0.16L 且 b_slh <= 0.56B)。")

    applies = length_applies and (cond_len or cond_breadth)
    return applies, cond_len, cond_breadth, special_cons, reasons


def calculate_liquid_natural_period(
    e_t: float,
    h_fill: float
) -> Tuple[float, float]:
    """
    计算液体在液舱内的固有晃荡自然周期 (Sec. 2.4.2):
    T_l,b = 1.132 * sqrt(e_t / f)
    其中 f = tanh(pi * h / e_t)
    返回: (T_period, f_val)
    """
    if e_t <= 0 or h_fill <= 0:
        return 0.0, 0.0

    arg = (math.pi * h_fill) / e_t
    # 防 tanh 溢出
    if arg > 15.0:
        f_val = 1.0
    else:
        f_val = math.tanh(arg)

    if f_val <= 1e-6:
        return 0.0, f_val

    T_val = 1.132 * math.sqrt(e_t / f_val)
    return max(0.0, T_val), f_val


# ----------------------------------------------------------------------------
# DNV 规范船舶运动周期标准算法 (Pt.3 Ch.4 Sec.3 [2.1.1] & [2.1.2])
# ----------------------------------------------------------------------------

def calculate_kr_by_rule(B_ship: float, condition: str = "general") -> float:
    """
    根据 DNV Pt.3 Ch.4 Sec.3 [2.1.1] 估算横摇回转半径 k_r (m):
      - 常规船舶 (In general): k_r = 0.39 B
      - 压载油船 (Tankers in ballast): k_r = 0.35 B
    """
    c = str(condition).lower()
    if "ballast" in c or "油船" in c or "tanker" in c:
        return round(0.35 * B_ship, 3)
    return round(0.39 * B_ship, 3)


def calculate_gm_by_rule(B_ship: float, condition: str = "general") -> float:
    """
    根据 DNV Pt.3 Ch.4 Sec.3 [2.1.1] 估算初稳性高 GM (m):
      - 常规船舶 (In general): GM = 0.07 B
      - 油船 (Tankers): GM = 0.12 B
      - 集装箱船 (Container ship):
          B <= 32.2 m: GM = 0.05 B
          B >= 40.0 m: GM = 0.11 B
          32.2 < B < 40.0 m: 线性插值
      - 规范硬性限制: GM 不得小于 0.05 B (minimum 0.05 B)
    """
    c = str(condition).lower()
    if "tanker" in c or "油船" in c:
        gm = 0.12 * B_ship
    elif "container" in c or "集装箱" in c:
        if B_ship <= 32.2:
            gm = 0.05 * B_ship
        elif B_ship >= 40.0:
            gm = 0.11 * B_ship
        else:
            ratio = (B_ship - 32.2) / (40.0 - 32.2)
            coeff = 0.05 + ratio * (0.11 - 0.05)
            gm = coeff * B_ship
    else:
        gm = 0.07 * B_ship

    # 规范强制下限 minimum 0.05 B
    gm = max(0.05 * B_ship, gm)
    return round(gm, 3)


def calculate_f_T(T_lc: float, T_sc: float) -> float:
    """
    计算吃水系数 f_T (DNV Pt.3 Ch.4 Sec.3):
      f_T = T_LC / T_SC，且规范强制限制: 0.5 <= f_T <= 1.0
    """
    if T_sc <= 0.0:
        return 1.0
    ratio = T_lc / T_sc
    return max(0.5, min(1.0, ratio))


def calculate_ship_roll_period(
    B_ship: float,
    kr: float,
    GM: float,
    g: float = 9.81
) -> float:
    """
    根据 DNV Pt.3 Ch.4 Sec.3 [2.1.1] 计算船舶横摇固有周期 T_theta (s):
      T_theta = (2.3 * pi * k_r) / sqrt(g * GM)
    规范要求 GM 不得小于 0.05 B
    """
    eff_gm = max(0.05 * B_ship if B_ship > 0 else 0.05, GM)
    denom = math.sqrt(g * eff_gm)
    if denom <= 1e-6:
        return 0.0
    return (2.3 * math.pi * kr) / denom


def calculate_ship_pitch_period(
    L_ship: float,
    f_T: float = 1.0,
    g: float = 9.81
) -> Tuple[float, float]:
    """
    根据 DNV Pt.3 Ch.4 Sec.3 [2.1.2] 计算船舶纵摇波长与固有周期 T_phi (s):
      lambda_phi = 0.6 * (1 + f_T) * L
      T_phi = sqrt((2 * pi * lambda_phi) / g)
    返回: (T_phi, lambda_phi)
    """
    f_T_eff = max(0.5, min(1.0, f_T))
    lambda_phi = 0.6 * (1.0 + f_T_eff) * max(1.0, L_ship)
    t_phi = math.sqrt((2.0 * math.pi * lambda_phi) / g)
    return max(0.0, t_phi), lambda_phi


def evaluate_liquid_resonance(
    l_slh: float,
    b_slh: float,
    h_fill: float,
    L_ship: float,
    B_ship: float,
    GM: float,
    k_r: Optional[float] = None,
    f_T: float = 1.0,
    T_pitch_input: Optional[float] = None,
    T_roll_input: Optional[float] = None,
    g: float = 9.81
) -> LiquidResonanceResult:
    """
    评估液体晃荡周期与船舶横摇/纵摇周期的共振匹配情况 (Sec. 2.4.2)。
    依据 DNV Pt.3 Ch.4 Sec.3 [2.1.1] & [2.1.2] 规范计算船舶固有周期:
      - 横摇固有周期 T_theta = (2.3 * pi * k_r) / sqrt(g * GM)
      - 纵摇固有周期 T_phi = sqrt(2 * pi * 0.6 * (1 + f_T) * L / g)
    """
    T_long, f_long = calculate_liquid_natural_period(e_t=l_slh, h_fill=h_fill)
    T_trans, f_trans = calculate_liquid_natural_period(e_t=b_slh, h_fill=h_fill)

    # 1. 船舶横摇周期
    actual_kr = k_r if (k_r is not None and k_r > 0) else calculate_kr_by_rule(B_ship, "general")
    rule_T_roll = calculate_ship_roll_period(B_ship=B_ship, kr=actual_kr, GM=GM, g=g)

    if T_roll_input is not None and T_roll_input > 0:
        T_roll = T_roll_input
        roll_calc_mode = "custom"
    else:
        T_roll = rule_T_roll
        roll_calc_mode = "auto"

    # 2. 船舶纵摇周期
    rule_T_pitch, lambda_p = calculate_ship_pitch_period(L_ship=L_ship, f_T=f_T, g=g)

    if T_pitch_input is not None and T_pitch_input > 0:
        T_pitch = T_pitch_input
        pitch_calc_mode = "custom"
    else:
        T_pitch = rule_T_pitch
        pitch_calc_mode = "auto"

    pitch_risk = False
    if T_pitch > 0 and T_long > 0:
        ratio_p = abs(T_long - T_pitch) / T_pitch
        pitch_risk = (ratio_p <= 0.15)

    roll_risk = False
    if T_roll > 0 and T_trans > 0:
        ratio_r = abs(T_trans - T_roll) / T_roll
        roll_risk = (ratio_r <= 0.15)

    warn_msgs = []
    if pitch_risk:
        warn_msgs.append(f"纵向液体晃荡固有周期 T_l={T_long:.2f}s 与船舶纵摇周期 T_pitch={T_pitch:.2f}s 偏差在 15% 以内 (偏差率={abs(T_long-T_pitch)/T_pitch*100:.1f}%)，存在强烈纵向共振风险！")
    if roll_risk:
        warn_msgs.append(f"横向液体晃荡固有周期 T_b={T_trans:.2f}s 与船舶横摇周期 T_roll={T_roll:.2f}s 偏差在 15% 以内 (偏差率={abs(T_trans-T_roll)/T_roll*100:.1f}%)，存在强烈横向共振风险！")

    warning_text = " | ".join(warn_msgs) if warn_msgs else "周期比对正常，未检测到显著共振风险。"

    return LiquidResonanceResult(
        h_fill=h_fill,
        l_slh=l_slh,
        b_slh=b_slh,
        f_long=round(f_long, 4),
        f_trans=round(f_trans, 4),
        T_liquid_long=round(T_long, 2),
        T_liquid_trans=round(T_trans, 2),
        T_ship_pitch=round(T_pitch, 2),
        T_ship_roll=round(T_roll, 2),
        pitch_resonance_risk=pitch_risk,
        roll_resonance_risk=roll_risk,
        warning_text=warning_text,
        k_r=round(actual_kr, 3),
        GM=round(GM, 3),
        f_T=round(f_T, 3),
        lambda_pitch=round(lambda_p, 2),
        roll_calc_mode=roll_calc_mode,
        pitch_calc_mode=pitch_calc_mode,
    )


# ============================================================================
# 2. 载荷计算 1: 液舱上部冲击压力 (Sec. 2.4.3)
# ============================================================================

def calculate_upper_impact_pressure(
    L: float,
    B: float,
    l_slh: float,
    b_slh: float,
    H_tk: float,
    GM: float,
    h_fill: float,
    gamma_deg: float = 90.0,
    rho_liquid: float = 1.025,
    k_m_l: float = 1.0,
    k_m_t: float = 1.0,
    g: float = 9.81
) -> UpperImpactPressureResult:
    """
    计算液舱上部水平和倾斜表面及其相邻垂直表面冲击压力 (Sec. 2.4.3)。
    """
    if H_tk <= 0:
        H_tk = max(1.0, h_fill)

    # 1. 高度影响系数 k_f = min(1.0; 1 - 4*(0.6 - h/H)^2)
    h_H_ratio = h_fill / H_tk
    k_f_raw = 1.0 - 4.0 * ((0.6 - h_H_ratio) ** 2)
    k_f = max(0.0, min(1.0, k_f_raw))

    # 2. 夹角 gamma (deg) => sin^2(gamma)
    sin_sq_gamma = math.sin(math.radians(gamma_deg)) ** 2

    # 3. 纵向冲击压力 P_i-l
    crit_ratio = (350.0 + L) / 3550.0
    actual_ratio = l_slh / L if L > 0 else 0.0

    if actual_ratio < crit_ratio:
        geom_l = (220.0 * l_slh / L) - 7.5
    else:
        geom_l = (25.0 + (L / 13.0)) * (0.5 + (l_slh / L))

    geom_l = max(0.0, geom_l)
    # P_i-l = rho * g * k_f * k_m_l * geom_l * sin^2(gamma)
    P_i_l = rho_liquid * g * k_f * k_m_l * geom_l * sin_sq_gamma

    # 4. 横向冲击压力 P_i-t
    breadth_term = (b_slh / B) - 0.3 if B > 0 else 0.0
    if breadth_term <= 0 or GM <= 0:
        P_i_t = 0.0
    else:
        gm_factor = math.pow(GM, 1.5)
        P_i_t = (240.0 * rho_liquid * g * k_f * k_m_t / B) * breadth_term * gm_factor * sin_sq_gamma

    P_i_l = max(0.0, P_i_l)
    P_i_t = max(0.0, P_i_t)

    # 5. 拐角冲击压力 P_i = max(P_i-t; P_i-l + 0.4 * P_i-t)
    P_i_corner = max(P_i_t, P_i_l + 0.4 * P_i_t)

    return UpperImpactPressureResult(
        h_fill=h_fill,
        H_tk=H_tk,
        gamma_deg=gamma_deg,
        k_f=round(k_f, 4),
        k_m_l=k_m_l,
        k_m_t=k_m_t,
        crit_ratio_l=round(crit_ratio, 4),
        P_i_l=round(P_i_l, 2),
        P_i_t=round(P_i_t, 2),
        P_i_corner=round(P_i_corner, 2),
        decay_len_l=round(0.3 * l_slh, 2),
        decay_len_t=round(0.3 * b_slh, 2),
        refl_vert_depth_l=round(0.2 * l_slh, 2),
        refl_vert_depth_t=round(0.2 * b_slh, 2),
    )


def calculate_upper_magnification_factors(
    L: float,
    B: float,
    GM: float,
    z_panel: float,
    T_lc: float,
    T_sc: float = 0.0,
) -> Tuple[float, float, float, float]:
    """
    根据 DNV Pt.3 Ch.4 Sec.6 [2.4.4] 计算液舱上部构件冲击压力放大系数:
    For tanks with upper panels higher than L/20 in m above lowest seagoing waterline:
      k_{m-l} = 1 + 18 * (z_e / L)               for longitudinal impact
      k_{m-t} = 1 + 17.5 * ((z_e * GM) / B^2)   for transverse impact
    where:
      z_e = max(0; z - T_S - L/20), in m
      T_S = T_LC (= 0.50 T_SC unless otherwise specified)
    返回: (k_m_l, k_m_t, z_e, threshold_height)
    """
    T_S = T_lc if T_lc > 0 else (0.5 * T_sc if T_sc > 0 else 0.0)
    threshold = T_S + (L / 20.0 if L > 0 else 0.0)
    z_e = max(0.0, z_panel - threshold)

    if z_e > 0 and L > 0:
        k_m_l = 1.0 + 18.0 * (z_e / L)
    else:
        k_m_l = 1.0

    if z_e > 0 and B > 0:
        k_m_t = 1.0 + 17.5 * ((z_e * GM) / (B ** 2))
    else:
        k_m_t = 1.0

    return round(k_m_l, 4), round(k_m_t, 4), round(z_e, 3), round(threshold, 3)


def calculate_lower_smooth_magnification_factors(
    D_ship: float,
    z_panel: float,
    l_slh: float,
    b_slh: float,
    roll_theta_deg: float,
    pitch_phi_deg: float,
) -> Tuple[float, float, float, float]:
    """
    根据 DNV Pt.3 Ch.4 Sec.6 [2.4.6] 计算光板液舱下部低装载冲击压力放大系数:
    For tanks with smooth boundaries with tank bottom higher than D/2:
      k_l = (1 + 2*z_i*phi_r / l_slh)^2    in longitudinal direction
      k_t = (1 + 2*z_i*theta_r / b_slh)^2  in transverse direction
    where:
      theta_r = pi * theta / 180
      phi_r = pi * phi / 180
      z_i = max(0; z - D/2), in m
    返回: (k_l, k_t, z_i, threshold_height)
    """
    threshold = D_ship / 2.0 if D_ship > 0 else 0.0
    z_i = max(0.0, z_panel - threshold)

    phi_r = math.radians(pitch_phi_deg)
    theta_r = math.radians(roll_theta_deg)

    if z_i > 0 and l_slh > 0:
        k_l = math.pow(1.0 + (2.0 * z_i * phi_r / l_slh), 2.0)
    else:
        k_l = 1.0

    if z_i > 0 and b_slh > 0:
        k_t = math.pow(1.0 + (2.0 * z_i * theta_r / b_slh), 2.0)
    else:
        k_t = 1.0

    return round(k_l, 4), round(k_t, 4), round(z_i, 3), round(threshold, 3)


# ============================================================================
# 3. 载荷计算 2: 光板液舱下部冲击压力 (Sec. 2.4.5 & 2.4.6)
# ============================================================================

def calculate_lower_smooth_impact_pressure(
    L: float,
    l_slh: float,
    b_slh: float,
    D_ship: float,
    h_fill: float,
    delta_deg: float = 90.0,
    rho_liquid: float = 1.025,
    is_smooth_tank: bool = True,
    z_panel: Optional[float] = None,
    pitch_phi_deg: float = 5.0,
    roll_theta_deg: float = 20.0,
    g0: float = 9.81
) -> LowerSmoothImpactPressureResult:
    """
    计算双层底光板液舱低装载工况垂直与倾斜表面冲击压力 (Sec. 2.4.5 & 2.4.6)。
    """
    # 船长影响系数 k
    if L < 200.0:
        k_len = 1.0
    else:
        k_len = 1.4 - 0.002 * L

    # 放大系数 k_l, k_t (Sec. 2.4.6): 舱底高于 D/2 时
    if is_smooth_tank and z_panel is not None and D_ship > 0:
        k_l, k_t, z_i, _ = calculate_lower_smooth_magnification_factors(
            D_ship=D_ship,
            z_panel=z_panel,
            l_slh=l_slh,
            b_slh=b_slh,
            roll_theta_deg=roll_theta_deg,
            pitch_phi_deg=pitch_phi_deg
        )
    else:
        k_l = 1.0
        k_t = 1.0

    sin_sq_delta = math.sin(math.radians(delta_deg)) ** 2

    # P_i-l = 1.42 * rho * g0 * k * k_l * l_slh * sin^2(delta)
    P_i_l = 1.42 * rho_liquid * g0 * k_len * k_l * l_slh * sin_sq_delta

    # P_i-t = 1.5 * rho * g0 * k_t * b_slh * sin^2(delta)
    P_i_t = 1.5 * rho_liquid * g0 * k_t * b_slh * sin_sq_delta

    P_i_l = max(0.0, P_i_l)
    P_i_t = max(0.0, P_i_t)

    # 拐角区域冲击压力
    P_i_corner = max(P_i_t, P_i_l + 0.4 * P_i_t)

    return LowerSmoothImpactPressureResult(
        is_smooth_tank=is_smooth_tank,
        h_fill=h_fill,
        delta_deg=delta_deg,
        k_ship_len=round(k_len, 3),
        k_l=round(k_l, 3),
        k_t=round(k_t, 3),
        P_i_l=round(P_i_l, 2),
        P_i_t=round(P_i_t, 2),
        P_i_corner=round(P_i_corner, 2),
        height_limit_l=round(0.2 * l_slh, 2),
        height_limit_t=round(0.2 * b_slh, 2),
    )


# ============================================================================
# 4. 综合评估计算入口
# ============================================================================

def evaluate_large_tank_impact(
    L_ship: float,
    B_ship: float,
    D_ship: float,
    GM: float,
    l_slh: float,
    b_slh: float,
    H_tk: float,
    h_fill_upper: float,
    h_fill_lower: float,
    rho_liquid: float = 1.025,
    gamma_deg: float = 90.0,
    delta_deg: float = 90.0,
    k_m_l: float = 1.0,
    k_m_t: float = 1.0,
    is_smooth_tank: bool = True,
    z_panel_lower: Optional[float] = None,
    pitch_phi_deg: float = 5.0,
    roll_theta_deg: float = 20.0,
    T_pitch_input: Optional[float] = None,
    T_roll_input: Optional[float] = None,
    k_r: Optional[float] = None,
    f_T: Optional[float] = None,
    T_sc: Optional[float] = None,
    T_lc: Optional[float] = None,
) -> LargeTankImpactSummaryResult:
    """
    执行完整的大型液舱冲击压力与晃荡特性综合评估。
    """
    warnings = []

    # 1. 适用性核查
    applies, cond_len, cond_breadth, special_cons, reasons = check_large_tank_application(
        L=L_ship, B=B_ship, l_slh=l_slh, b_slh=b_slh
    )

    if not applies:
        warnings.append("当前船舶或液舱尺寸不符合大型液舱校核强制适用条件，下方计算供参考比对。")
    if special_cons:
        warnings.append("有效晃荡长度 l_slh > 0.16L，规范要求进行专门考虑 (Special consideration)！")

    # 确定实际吃水系数 f_T
    if f_T is not None and f_T > 0:
        eff_f_T = max(0.5, min(1.0, f_T))
    elif T_sc is not None and T_lc is not None and T_sc > 0:
        eff_f_T = calculate_f_T(T_lc, T_sc)
    else:
        eff_f_T = 1.0

    # 2. 液体自然晃荡周期与共振 (根据 DNV Pt.3 Ch.4 Sec.3 规范算法)
    res_resonance = evaluate_liquid_resonance(
        l_slh=l_slh,
        b_slh=b_slh,
        h_fill=h_fill_upper,
        L_ship=L_ship,
        B_ship=B_ship,
        GM=GM,
        k_r=k_r,
        f_T=eff_f_T,
        T_pitch_input=T_pitch_input,
        T_roll_input=T_roll_input
    )
    if res_resonance.pitch_resonance_risk or res_resonance.roll_resonance_risk:
        warnings.append(f"【共振风险】{res_resonance.warning_text}")

    # 3. 液舱上部冲击压力
    res_upper = calculate_upper_impact_pressure(
        L=L_ship,
        B=B_ship,
        l_slh=l_slh,
        b_slh=b_slh,
        H_tk=H_tk,
        GM=GM,
        h_fill=h_fill_upper,
        gamma_deg=gamma_deg,
        rho_liquid=rho_liquid,
        k_m_l=k_m_l,
        k_m_t=k_m_t
    )

    # 4. 光板液舱下部冲击压力
    res_lower = calculate_lower_smooth_impact_pressure(
        L=L_ship,
        l_slh=l_slh,
        b_slh=b_slh,
        D_ship=D_ship,
        h_fill=h_fill_lower,
        delta_deg=delta_deg,
        rho_liquid=rho_liquid,
        is_smooth_tank=is_smooth_tank,
        z_panel=z_panel_lower,
        pitch_phi_deg=pitch_phi_deg,
        roll_theta_deg=roll_theta_deg
    )

    notes = (
        f"船长 L={L_ship:.1f}m, 船宽 B={B_ship:.1f}m, GM={GM:.2f}m; "
        f"有效晃荡长 l_slh={l_slh:.2f}m ({(l_slh/L_ship):.3f}L), 宽 b_slh={b_slh:.2f}m ({(b_slh/B_ship):.3f}B); "
        f"上部设计冲击压头: 纵向 P_i-l={res_upper.P_i_l:.2f} kPa, 横向 P_i-t={res_upper.P_i_t:.2f} kPa, 拐角 P_i={res_upper.P_i_corner:.2f} kPa; "
        f"下部光板冲击压头: 纵向 P_i-l={res_lower.P_i_l:.2f} kPa, 横向 P_i-t={res_lower.P_i_t:.2f} kPa, 拐角 P_i={res_lower.P_i_corner:.2f} kPa。"
    )

    return LargeTankImpactSummaryResult(
        L_ship=L_ship,
        B_ship=B_ship,
        D_ship=D_ship,
        GM=GM,
        rho_liquid=rho_liquid,
        l_slh=l_slh,
        b_slh=b_slh,
        applies=applies,
        cond_length=cond_len,
        cond_breadth=cond_breadth,
        special_consideration=special_cons,
        resonance=res_resonance,
        upper_impact=res_upper,
        lower_impact=res_lower,
        application_reasons=reasons,
        warnings=warnings,
        notes=notes
    )
