"""
Sloshing Load Rules Module (特殊规范要求 - 晃荡载荷计算核心算法)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [1], [2.1], [2.2], [2.3] 及 sloshing_and_liquid_impact_part1.docx
核心内容:
1. 适用范围与筛选判据 (Application & Screening):
   - 纵向免除条件: l_slh < 0.03 L => 免除 P_slh-l 计算
   - 横向免除条件: b_slh < 0.32 B => 免除 P_slh-t 计算
   - 最小晃荡压力下限:
     • 小舱 (V_tk < 100 m³) 或蜂窝/双层壳结构: P_slh-min = 12 kN/m²
     • 其他常规液舱: P_slh-min = 20 kN/m²
   - 附加液体冲击评估判据 (Liquid Impact Criteria):
     • b_slh > 0.56 B 或 0.13 L < l_slh <= 0.16 L (在 0.05 htk ~ 0.95 htk 或 h_part 内) => 需附加液体冲击校核
     • l_slh > 0.16 L => 需进行专门考虑 (Special Consideration)
2. 装载高度与部分装载计算 (Filling Heights):
   - h_part = (h_tk * rho_L * f_CD) / rho_part
   - 遍历装载高度: h_fill 从 0.05 h_tk 到 min(0.95 h_tk, h_part)，步长 0.05 h_tk
3. 纵向晃荡载荷计算 (Longitudinal Sloshing P_slh-l):
   - 有效晃荡长度 l_slh (Table 1，区分水密横舱壁与防荡横舱壁)
   - f_slh = 1 - 2 * (0.7 - h_fill / h_tk)^2
   - P_slh-l = rho_slh * g * l_slh * f_slh * [0.4 - (0.39 - 1.7 * l_slh / L) * (L / 350)]
   - 内部构件腹板/强肋骨: P_slh-wf = P_slh-l * (1 - s_wf / l_slh)^2 (当 s_wf <= 0.25 l_slh)
4. 横向晃荡载荷计算 (Transverse Sloshing P_slh-t):
   - 有效晃荡宽度 b_slh (Table 2，区分水密纵舱壁与防荡纵舱壁，下限 0.3 B)
   - P_slh-t = 7 * rho_slh * g * f_slh * (b_slh / B - 0.3) * GM^0.75
   - 内部纵桁/制荡纵壁: P_slh-grd = P_slh-t * (1 - s_grd / b_slh)^2 (当 s_grd <= 0.25 b_slh)
"""

import math
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List


# ============================================================================
# 数据结构定义 (Data Structures)
# ============================================================================

@dataclass
class SloshingLevelPointResult:
    """某一特定装载高度下的晃荡计算结果"""
    ratio: float                # 装载高度比 h_fill / h_tk (0.05 ~ 0.95)
    h_fill: float               # 装载高度 (m)
    l_tk_h: float               # 该高度处液舱长度 (m)
    b_tk_h: float               # 该高度处液舱宽度 (m)
    f_slh: float                # 晃荡系数 f_slh = 1 - 2*(0.7 - h_fill/h_tk)^2
    # 纵向结果
    l_slh: float                # 有效晃荡长度 (m)
    P_slh_l_raw: float          # 纵向基础晃荡压力 (kN/m²)
    P_slh_l_eff: float          # 考虑下限后的纵向压力 (kN/m²)
    # 横向结果
    b_slh: float                # 有效晃荡宽度 (m)
    P_slh_t_raw: float          # 横向基础晃荡压力 (kN/m²)
    P_slh_t_eff: float          # 考虑下限后的横向压力 (kN/m²)
    is_permissible: bool = True # 是否符合规范装载高度限制 (h <= h_part)


@dataclass
class SloshingSummaryResult:
    """整舱晃荡载荷综合评估结论"""
    L_ship: float               # 船长 (m)
    B_ship: float               # 船宽 (m)
    GM: float                   # 初稳性高 (m)
    h_tk: float                 # 液舱高度 (m)
    V_tk: float                 # 液舱容积 (m³)
    tank_type: str              # "conventional", "small", "cellular"
    rho_L: float                # 标准货物密度 (t/m³)
    rho_part: float             # 高密度货油密度 (t/m³)
    f_cd: float                 # 联合概率系数
    h_part: float               # 最大允许部分装载高度 (m)
    rho_slh: float              # 计算采用的液体密度 (t/m³)
    P_slh_min: float            # 规范最小晃荡压力 (12 或 20 kN/m²)
    # 纵向全局结论
    long_exempted: bool         # 纵向是否免除 (l_slh < 0.03 L)
    P_slh_l_max: float          # 最大纵向晃荡压力 (kN/m²)
    critical_ratio_l: float     # 最大纵向压力对应的装载比
    critical_hfill_l: float     # 最大纵向压力对应的装载高度 (m)
    P_slh_wf: Optional[float]   # 邻近横舱壁的强肋骨/构件压力 (kN/m²)
    s_wf: float                 # 构件距横舱壁距离 (m)
    # 横向全局结论
    trans_exempted: bool        # 横向是否免除 (b_slh < 0.32 B)
    P_slh_t_max: float          # 最大横向晃荡压力 (kN/m²)
    critical_ratio_t: float     # 最大横向压力对应的装载比
    critical_hfill_t: float     # 最大横向压力对应的装载高度 (m)
    P_slh_grd: Optional[float]  # 邻近纵舱壁的纵桁构件压力 (kN/m²)
    s_grd: float                # 构件距纵舱壁距离 (m)
    # 附加冲击与特殊考虑判据
    liquid_impact_required: bool  # 是否需要后续附加液体冲击评估 [2.4]
    special_consideration: bool   # 是否 l_slh > 0.16 L 需要特别考虑
    is_high_density: bool = False # 是否为局部高密度校核
    exceeded_h_part_points: List[float] = field(default_factory=list) # 超过 h_part 的高度
    profile_points: List[SloshingLevelPointResult] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: str = ""


# ============================================================================
# 1. 核心公式与中间参数算法
# ============================================================================

def calculate_h_part(h_tk: float, rho_L: float = 1.025, rho_part: float = 1.025, f_cd: float = 1.0) -> float:
    """
    计算允许的部分装载高度上限 h_part (Sec. 1.2.1)。
    公式: h_part = (h_tk * rho_L * f_cd) / rho_part
    """
    if rho_part <= 0:
        return h_tk
    h_p = (h_tk * rho_L * f_cd) / rho_part
    return min(h_tk, max(0.0, h_p))


def calculate_effective_sloshing_length(
    l_tk_h: float,
    n_WT: int = 0,
    alpha_WT: float = 0.0,
    n_wf: int = 0,
    alpha_wf: float = 0.0,
    is_wash_bulkhead: bool = False
) -> float:
    """
    根据 Table 1 计算横向舱壁有效晃荡长度 l_slh。

    横向水密舱壁 (Transverse tight bulkheads):
        l_slh = [ (1 + n_WT * alpha_WT) * (1 + f_wf * alpha_wf) * l_tk_h ] / [ (1 + n_WT) * (1 + f_wf) ]

    横向防荡舱壁 (Transverse wash bulkheads):
        l_slh = [ (1 + (n_WT - 1) * alpha_WT) * (1 + f_wf * alpha_wf) * l_tk_h ] / [ (1 + n_WT) * (1 + f_wf) ]

    其中: f_wf = n_wf / (1 + n_WT)
    """
    if l_tk_h <= 0:
        return 0.0

    f_wf = n_wf / (1.0 + n_WT) if (1.0 + n_WT) > 0 else 0.0
    den = (1.0 + n_WT) * (1.0 + f_wf)
    if den <= 0:
        return l_tk_h

    wf_term = (1.0 + f_wf * alpha_wf)

    if is_wash_bulkhead:
        wt_term = 1.0 + max(0.0, n_WT - 1.0) * alpha_WT
    else:
        wt_term = 1.0 + n_WT * alpha_WT

    l_slh = (wt_term * wf_term * l_tk_h) / den
    return max(0.0, l_slh)


def calculate_effective_sloshing_breadth(
    b_tk_h: float,
    B_ship: float,
    n_WL: int = 0,
    alpha_WL: float = 0.0,
    n_grd: int = 0,
    alpha_grd: float = 0.0,
    is_wash_bulkhead: bool = False
) -> float:
    """
    根据 Table 2 计算纵向舱壁有效晃荡宽度 b_slh。

    纵向水密舱壁 (Longitudinal tight bulkheads):
        b_slh = [ (1 + n_WL * alpha_WL) * (1 + f_grd * alpha_grd) * b_tk_h ] / [ (1 + n_WL) * (1 + f_grd) ]

    纵向防荡舱壁 (Longitudinal wash bulkheads):
        b_slh = [ (1 + (n_WL - 1) * alpha_WL) * (1 + f_grd * alpha_grd) * b_tk_h ] / [ (1 + n_WL) * (1 + f_grd) ]

    下限约束: b_slh 不得小于 0.3 * B_ship。
    """
    if b_tk_h <= 0:
        return 0.3 * B_ship

    f_grd = n_grd / (1.0 + n_WL) if (1.0 + n_WL) > 0 else 0.0
    den = (1.0 + n_WL) * (1.0 + f_grd)
    if den <= 0:
        raw_b = b_tk_h
    else:
        grd_term = 1.0 + f_grd * alpha_grd
        if is_wash_bulkhead:
            wl_term = 1.0 + max(0.0, n_WL - 1.0) * alpha_WL
        else:
            wl_term = 1.0 + n_WL * alpha_WL
        raw_b = (wl_term * grd_term * b_tk_h) / den

    # 规范强制下限: but not less than 0.3 B
    b_slh = max(raw_b, 0.3 * B_ship)
    return b_slh


def calculate_f_slh(h_fill: float, h_tk: float) -> float:
    """
    计算晃荡形状影响系数 f_slh = 1 - 2 * (0.7 - h_fill / h_tk)^2
    """
    if h_tk <= 0:
        return 0.0
    fill_ratio = h_fill / h_tk
    return 1.0 - 2.0 * ((0.7 - fill_ratio) ** 2)


def calculate_longitudinal_sloshing_pressure(
    rho_slh: float,
    l_slh: float,
    L_ship: float,
    h_fill: float,
    h_tk: float,
    g: float = 9.81
) -> float:
    """
    计算特定装载高度下的纵向晃荡压力 P_slh-l (Sec. 2.2.3)。

    公式:
        P_slh-l = rho_slh * g * l_slh * f_slh * [ 0.4 - (0.39 - 1.7 * l_slh / L) * (L / 350) ]  (kN/m²)
    """
    if l_slh <= 0 or L_ship <= 0 or h_tk <= 0:
        return 0.0

    f_slh = calculate_f_slh(h_fill, h_tk)
    if f_slh <= 0:
        return 0.0

    geom_bracket = 0.4 - (0.39 - (1.7 * l_slh / L_ship)) * (L_ship / 350.0)
    geom_bracket = max(0.0, geom_bracket)

    # rho_slh 单位为 t/m³ = 1000 kg/m³
    # P = rho * g * l * f * bracket:
    # 1000 kg/m³ * 9.81 m/s² * m = N/m² = 10^-3 kN/m²
    # rho_slh (t/m³) * g (9.81) * l (m) 直接得出 kN/m² (因为 1 t * 9.81 m/s² = 9.81 kN)
    P_slh_l = rho_slh * g * l_slh * f_slh * geom_bracket
    return max(0.0, P_slh_l)


def calculate_transverse_sloshing_pressure(
    rho_slh: float,
    b_slh: float,
    B_ship: float,
    GM: float,
    h_fill: float,
    h_tk: float,
    g: float = 9.81
) -> float:
    """
    计算特定装载高度下的横向晃荡压力 P_slh-t (Sec. 2.3.3)。

    公式:
        P_slh-t = 7 * rho_slh * g * f_slh * (b_slh / B - 0.3) * GM^0.75  (kN/m²)
    """
    if b_slh <= 0 or B_ship <= 0 or GM <= 0 or h_tk <= 0:
        return 0.0

    f_slh = calculate_f_slh(h_fill, h_tk)
    if f_slh <= 0:
        return 0.0

    breadth_term = (b_slh / B_ship) - 0.3
    if breadth_term <= 0:
        return 0.0

    gm_term = math.pow(GM, 0.75)
    # 7 * rho(t/m³) * g(9.81) * f * breadth_term * gm_term -> kN/m²
    P_slh_t = 7.0 * rho_slh * g * f_slh * breadth_term * gm_term
    return max(0.0, P_slh_t)


def calculate_web_frame_sloshing_pressure(P_slh_l: float, l_slh: float, s_wf: float, P_slh_min: float = 20.0) -> float:
    """
    计算邻近横舱壁的横向强肋骨/构件腹板压力 P_slh-wf (Sec. 2.2.4)。
    当 s_wf <= 0.25 * l_slh 时: P_slh-wf = P_slh-l * (1 - s_wf / l_slh)^2
    否则取 P_slh-min。
    """
    if l_slh <= 0 or s_wf < 0:
        return P_slh_min

    if s_wf <= 0.25 * l_slh:
        val = P_slh_l * math.pow(1.0 - (s_wf / l_slh), 2.0)
        return max(val, P_slh_min)
    else:
        return P_slh_min


def calculate_girder_sloshing_pressure(P_slh_t: float, b_slh: float, s_grd: float, P_slh_min: float = 20.0) -> float:
    """
    计算邻近纵舱壁的纵桁/内部构件腹板压力 P_slh-grd (Sec. 2.3.4)。
    当 s_grd <= 0.25 * b_slh 时: P_slh-grd = P_slh-t * (1 - s_grd / b_slh)^2
    否则取 P_slh-min。
    """
    if b_slh <= 0 or s_grd < 0:
        return P_slh_min

    if s_grd <= 0.25 * b_slh:
        val = P_slh_t * math.pow(1.0 - (s_grd / b_slh), 2.0)
        return max(val, P_slh_min)
    else:
        return P_slh_min


# ============================================================================
# 2. 整舱全工况扫描与综合评估计算入口
# ============================================================================

def evaluate_full_sloshing_load(
    L_ship: float,
    B_ship: float,
    GM: float,
    h_tk: float,
    V_tk: float,
    tank_type: str = "conventional",
    rho_L: float = 1.025,
    rho_part: float = 1.025,
    f_cd: float = 1.0,
    is_high_density: bool = False,
    # 纵向构件参数
    n_WT: int = 0,
    alpha_WT: float = 0.0,
    n_wf: int = 0,
    alpha_wf: float = 0.0,
    s_wf: float = 1.5,
    is_trans_wash: bool = False,
    # 横向构件参数
    n_WL: int = 0,
    alpha_WL: float = 0.0,
    n_grd: int = 0,
    alpha_grd: float = 0.0,
    s_grd: float = 1.5,
    is_long_wash: bool = False,
    # 几何高度剖面离散表 [(h_fill, l_tk_h, b_tk_h), ...]
    discrete_geometry: Optional[List[Tuple[float, float, float]]] = None
) -> SloshingSummaryResult:
    """
    执行完整的液舱晃荡载荷评估 (覆盖纵向和横向两种载荷，遍历 0.05 ~ 0.95 htk 查找包络最大值)。
    依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [1.2.1]:
      - 未勾选高密度校核: 货物密度取 rho_L，装载高度全范围不受限制 (unrestricted filling height)
      - 勾选局部高密度校核: 货物密度取 rho_part，装载高度限制为 h <= h_part = htk * rho_L * f_CD / rho_part
    """
    if L_ship <= 0 or B_ship <= 0 or h_tk <= 0 or GM <= 0:
        raise ValueError("船长、船宽、液舱高度及初稳性高 GM 必须大于 0！")

    warnings: List[str] = []

    # 1. 最小晃荡压力 P_slh-min 判定 (Sec. 1.1.3 & 1.1.4)
    if tank_type.lower() in ["small", "cellular"] or V_tk < 100.0:
        P_slh_min = 12.0
        warnings.append("液舱容积 V_tk < 100 m³ 或属于双层壳/蜂窝舱室，最小晃荡压力取 P_slh-min = 12 kN/m²。")
    else:
        P_slh_min = 20.0

    # 2. 密度与部分装载高度 h_part (Sec. 1.2.1)
    exceeded_h_part_points: List[float] = []
    if is_high_density:
        rho_slh = rho_part
        h_part = calculate_h_part(h_tk=h_tk, rho_L=rho_L, rho_part=rho_part, f_cd=f_cd)
        warnings.append(
            f"启用局部高密度液货校核 (Sec. 1.2.1): 采用重质液体密度 rho_part = {rho_part:.3f} t/m³，"
            f"规范最大允许局部装载高度 h_part = {h_part:.2f} m (h_part/htk = {h_part/h_tk:.1%})。"
        )
    else:
        rho_slh = rho_L
        h_part = h_tk

    # 3. 构建或校验离散装载高度列表
    # 规范要求: typically in 0.05 htk increments, from 0.05 htk to 0.95 htk and/or h_part
    points_to_eval: List[Tuple[float, float, float]] = []
    if discrete_geometry and len(discrete_geometry) > 0:
        points_to_eval = discrete_geometry
    else:
        # 若未提供自建表格，默认按等截面长方体（以默认长宽 L_tk=0.1L, B_tk=0.5B）按 0.05 步长自动生成
        default_l = max(5.0, 0.10 * L_ship)
        default_b = max(5.0, 0.40 * B_ship)
        for i in range(1, 20):
            ratio = i * 0.05
            h_val = ratio * h_tk
            if is_high_density:
                if h_val <= h_part + 1e-4:
                    points_to_eval.append((h_val, default_l, default_b))
            else:
                points_to_eval.append((h_val, default_l, default_b))
        if is_high_density and h_part < 0.95 * h_tk:
            if not any(abs(p[0] - h_part) < 1e-3 for p in points_to_eval):
                points_to_eval.append((h_part, default_l, default_b))
                points_to_eval.sort(key=lambda p: p[0])

    profile_results: List[SloshingLevelPointResult] = []

    max_P_l = 0.0
    crit_ratio_l = 0.70
    crit_h_l = 0.70 * h_tk

    max_P_t = 0.0
    crit_ratio_t = 0.70
    crit_h_t = 0.70 * h_tk

    # 液体冲击判断标记
    any_liquid_impact = False
    any_special_consideration = False

    for (h_val, l_geom, b_geom) in points_to_eval:
        ratio = h_val / h_tk if h_tk > 0 else 0.0
        f_val = calculate_f_slh(h_val, h_tk)

        # 检查是否满足高密度液货局部允许装载高度限制 (Sec. 1.2.1)
        is_perm = True
        if is_high_density and (h_val > h_part + 1e-4):
            is_perm = False
            exceeded_h_part_points.append(round(h_val, 2))

        # 纵向计算
        l_eff = calculate_effective_sloshing_length(
            l_tk_h=l_geom, n_WT=n_WT, alpha_WT=alpha_WT,
            n_wf=n_wf, alpha_wf=alpha_wf, is_wash_bulkhead=is_trans_wash
        )
        P_l_raw = calculate_longitudinal_sloshing_pressure(
            rho_slh=rho_slh, l_slh=l_eff, L_ship=L_ship, h_fill=h_val, h_tk=h_tk
        )
        P_l_eff = max(P_l_raw, P_slh_min)

        # 横向计算
        b_eff = calculate_effective_sloshing_breadth(
            b_tk_h=b_geom, B_ship=B_ship, n_WL=n_WL, alpha_WL=alpha_WL,
            n_grd=n_grd, alpha_grd=alpha_grd, is_wash_bulkhead=is_long_wash
        )
        P_t_raw = calculate_transverse_sloshing_pressure(
            rho_slh=rho_slh, b_slh=b_eff, B_ship=B_ship, GM=GM, h_fill=h_val, h_tk=h_tk
        )
        P_t_eff = max(P_t_raw, P_slh_min)

        # 仅在合规允许的高度范围内寻找设计包络最大值
        if is_perm:
            if P_l_raw > max_P_l:
                max_P_l = P_l_raw
                crit_ratio_l = ratio
                crit_h_l = h_val

            if P_t_raw > max_P_t:
                max_P_t = P_t_raw
                crit_ratio_t = ratio
                crit_h_t = h_val

        # 液体冲击条件监测 (Sec. 1.1.5)
        # b_slh > 0.56 B 或 0.13 L < l_slh <= 0.16 L
        if (b_eff > 0.56 * B_ship) or (0.13 * L_ship < l_eff <= 0.16 * L_ship):
            any_liquid_impact = True
        if l_eff > 0.16 * L_ship:
            any_special_consideration = True

        profile_results.append(SloshingLevelPointResult(
            ratio=round(ratio, 3),
            h_fill=round(h_val, 3),
            l_tk_h=round(l_geom, 2),
            b_tk_h=round(b_geom, 2),
            f_slh=round(f_val, 4),
            l_slh=round(l_eff, 3),
            P_slh_l_raw=round(P_l_raw, 2),
            P_slh_l_eff=round(P_l_eff, 2),
            b_slh=round(b_eff, 3),
            P_slh_t_raw=round(P_t_raw, 2),
            P_slh_t_eff=round(P_t_eff, 2),
            is_permissible=is_perm
        ))

    if is_high_density and exceeded_h_part_points:
        warnings.append(
            f"【装载高度超限警告】高度离散表中有 {len(exceeded_h_part_points)} 个工况高度 "
            f"(例如 {exceeded_h_part_points[:3]} m) 超过了规范允许的最大局部装载高度 h_part = {h_part:.2f} m！"
            f"按 Sec.1.2.1 规范规定，高密度液货严禁装载超过 h_part，超限工况已自动排除在设计包络最大载荷之外。"
        )

    # 4. 免除判据 (Sec. 1.1.2)
    # 直接从已计算的剖面列表中提取危险工况或最大有效晃荡长宽，避免自定义高度比时回退到默认值
    if profile_results:
        crit_pt_l = min(profile_results, key=lambda p: abs(p.ratio - crit_ratio_l))
        crit_l_slh = crit_pt_l.l_slh
        crit_pt_t = min(profile_results, key=lambda p: abs(p.ratio - crit_ratio_t))
        crit_b_slh = crit_pt_t.b_slh
    else:
        crit_l_slh = 0.0
        crit_b_slh = 0.3 * B_ship

    long_exempted = (crit_l_slh < 0.03 * L_ship)
    if long_exempted:
        warnings.append(
            f"有效晃荡长度 l_slh={crit_l_slh:.2f} m < 0.03*L={0.03*L_ship:.2f} m，"
            f"根据规范 Sec.1.1.2，纵向液货晃荡压力 P_slh-l 免除计算！"
        )
        final_P_l_max = P_slh_min
    else:
        final_P_l_max = max(max_P_l, P_slh_min)

    trans_exempted = (crit_b_slh < 0.32 * B_ship)
    if trans_exempted:
        warnings.append(
            f"有效晃荡宽度 b_slh={crit_b_slh:.2f} m < 0.32*B={0.32*B_ship:.2f} m，"
            f"根据规范 Sec.1.1.2，横向液货晃荡压力 P_slh-t 免除计算！"
        )
        final_P_t_max = P_slh_min
    else:
        final_P_t_max = max(max_P_t, P_slh_min)

    # 5. 内部强肋骨与纵桁压力
    P_wf = calculate_web_frame_sloshing_pressure(P_slh_l=final_P_l_max, l_slh=crit_l_slh, s_wf=s_wf, P_slh_min=P_slh_min)
    P_grd = calculate_girder_sloshing_pressure(P_slh_t=final_P_t_max, b_slh=crit_b_slh, s_grd=s_grd, P_slh_min=P_slh_min)

    if any_liquid_impact:
        warnings.append("【特别提醒】该液舱满足大尺度液舱判据 (b_slh > 0.56 B 或 0.13 L < l_slh <= 0.16 L)，后续需按 Sec.2.4 补充液体冲击评估！")
    if any_special_consideration:
        warnings.append("【特别提醒】该液舱有效晃荡长度 l_slh > 0.16 L，按规范需进行专门分析考虑 (Special consideration)！")

    notes = (
        f"船长 L={L_ship:.1f} m, 船宽 B={B_ship:.1f} m, GM={GM:.2f} m, 液舱高 htk={h_tk:.2f} m; "
        f"最小晃荡压力={P_slh_min:.0f} kN/m²; 液体密度={rho_slh:.3f} t/m³; "
        f"最大纵向晃荡压力 P_slh-l={final_P_l_max:.2f} kN/m² (危险高度={crit_h_l:.2f} m, 比率={crit_ratio_l:.2f}); "
        f"最大横向晃荡压力 P_slh-t={final_P_t_max:.2f} kN/m² (危险高度={crit_h_t:.2f} m, 比率={crit_ratio_t:.2f})。"
    )

    return SloshingSummaryResult(
        L_ship=L_ship,
        B_ship=B_ship,
        GM=GM,
        h_tk=h_tk,
        V_tk=V_tk,
        tank_type=tank_type,
        rho_L=rho_L,
        rho_part=rho_part,
        f_cd=f_cd,
        h_part=round(h_part, 2),
        rho_slh=round(rho_slh, 3),
        P_slh_min=P_slh_min,
        long_exempted=long_exempted,
        P_slh_l_max=round(final_P_l_max, 2),
        critical_ratio_l=round(crit_ratio_l, 2),
        critical_hfill_l=round(crit_h_l, 2),
        P_slh_wf=round(P_wf, 2),
        s_wf=s_wf,
        trans_exempted=trans_exempted,
        P_slh_t_max=round(final_P_t_max, 2),
        critical_ratio_t=round(crit_ratio_t, 2),
        critical_hfill_t=round(crit_h_t, 2),
        P_slh_grd=round(P_grd, 2),
        s_grd=s_grd,
        liquid_impact_required=any_liquid_impact,
        special_consideration=any_special_consideration,
        is_high_density=is_high_density,
        exceeded_h_part_points=exceeded_h_part_points,
        profile_points=profile_results,
        warnings=warnings,
        notes=notes
    )
