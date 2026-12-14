"""
DNV-RU-SHIP-Pt3-Ch13 Welding Rules Pure Python Implementation
Chapter 13: Welding (July 2024 Edition) & Cross-chapter Ch.6 Sec.7 [1.2]

Architecture Layer 1: Pure Calculation Rule Module
No dependencies on GUI, API Server, or Agent frameworks.
Provides complete type annotations, dataclasses, input boundary validations,
unit conversions, and mandatory checklists.
"""

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Tuple


# ==============================================================================
# 0. 规范通用系数与辅助函数 ([1.1])
# ==============================================================================

def get_t_gap(t_as_built: float) -> float:
    """
    间隙裕量 t_gap (mm) - DNV Pt.3 Ch.13 Sec.1 [1.1]
    - t_as_built <= 6.0 mm: 1.0 mm
    - t_as_built >= 12.0 mm: 2.0 mm
    - 6.0 < t_as_built < 12.0 mm: 线性插值
    """
    if t_as_built <= 6.0:
        return 1.0
    elif t_as_built >= 12.0:
        return 2.0
    else:
        return 1.0 + (t_as_built - 6.0) / (12.0 - 6.0) * (2.0 - 1.0)


def get_default_ReH_weld(k: float, ReH: float) -> float:
    """
    焊缝金属规定最小屈服强度 ReH_weld 推荐缺省值 (N/mm²) - [1.1]
    NV235 (k=1.0) -> 305 N/mm²
    NV265-355 (k=0.72~0.86) -> 375 N/mm²
    NV390/40 (k<=0.68) -> 400 N/mm²
    """
    if ReH >= 390.0 or k <= 0.68:
        return 400.0
    elif ReH >= 265.0 or k < 1.0:
        return 375.0
    else:
        return 305.0


def calc_f_yd(k: float, ReH_weld: float) -> Tuple[float, float, float]:
    """
    焊缝金属强度系数 f_yd 与焊材强度上限校验 - [1.1]
    f_yd = (1 / k)^0.5 * (235 / ReH_weld)^0.75
    上限约束：ReH_weld <= 371 / (k^(2/3))
    返回: (f_yd, ReH_weld_limit, ReH_weld_used)
    """
    k_eff = max(0.01, k)
    ReH_limit = 371.0 / math.pow(k_eff, 2.0 / 3.0)
    ReH_used = min(ReH_weld, ReH_limit) if ReH_weld > 0 else get_default_ReH_weld(k_eff, 235.0 / k_eff)
    f_yd = math.pow(1.0 / k_eff, 0.5) * math.pow(235.0 / ReH_used, 0.75)
    return round(f_yd, 4), round(ReH_limit, 1), round(ReH_used, 1)


def get_env_factor_fc(tank_type: str) -> float:
    """
    环境与舱室介质系数 f_c - [1.1]
    - 液体货舱、压载水舱、干散货舱、污水井、薄膜舱边界、独立液化气舱结构: 1.1
    - 其他所有区域: 1.0
    """
    tt = tank_type.lower().strip()
    if any(k in tt for k in ["cargo", "ballast", "bulk", "bilge", "membrane", "gas", "1.1"]):
        return 1.1
    return 1.0


def get_table2_min_leg(t_w: float, f_c: float) -> float:
    """
    角焊缝最小焊脚尺寸 t_leg,min (mm) - DNV Pt.3 Ch.13 Sec.1 Table 2
    """
    if f_c > 1.05:  # f_c = 1.1
        if t_w <= 5.5:
            return 4.0
        elif t_w <= 8.0:
            return 4.5
        elif t_w <= 12.5:
            return 5.0
        else:
            return 5.5
    else:  # f_c = 1.0
        if t_w <= 8.0:
            return 3.5
        elif t_w <= 12.5:
            return 4.0
        else:
            return 4.5


# ==============================================================================
# 1. 模块 1: 常规角焊缝尺寸校核 (dnv_weld_general)
# 对应条款: [1.1], [2.2], [2.3], [2.5.1]-[2.5.5], Table 2, Table 3
# ==============================================================================

# DNV Table 3 典型构件焊缝系数 f_weld 基准库
TABLE_3_WELD_FACTORS: Dict[str, float] = {
    "bottom_shell_floor": 0.15,
    "bottom_shell_girder": 0.20,
    "side_shell_web_frame": 0.20,
    "side_shell_longitudinal": 0.15,
    "deck_plating_beam": 0.15,
    "deck_plating_girder": 0.20,
    "bulkhead_stiffener": 0.15,
    "bulkhead_girder": 0.20,
    "machinery_bedplate_girder": 0.35,
    "machinery_foundation": 0.30,
    "watertight_boundary": 0.25,
    "tank_boundary": 0.25,
    "wash_bulkhead": 0.15,
    "pillar_to_deck": 0.30,
    "hatch_coaming_stay": 0.25,
    "rudder_internal_web": 0.40,
    "general_light_member": 0.15,
    "general_strength_member": 0.25,
}


@dataclass
class WeldGeneralResult:
    t_as_built: float
    t_w: float
    k: float
    ReH_weld: float
    f_yd: float
    f_c: float
    f_1: float
    f_2: float
    f_3: float
    f_0: float
    f_weld: float
    t_gap: float
    t_leg1: float
    t_leg2: float
    t_leg_min: float
    t_leg_raw: float
    t_leg_req: float
    t_throat_req: float
    is_deep_penetration: bool
    reduction_pct: float
    t_leg_reduced: float
    t_leg_actual: Optional[float]
    is_compliant: Optional[bool]
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)


def calculate_weld_general(
    member_type: str = "general_strength_member",
    location_desc: str = "",
    t_as_built: float = 12.0,
    tank_type: str = "elsewhere",
    weld_type: str = "double_continuous",
    bevelling_type: str = "none",
    f_root_face: float = 3.0,
    intermittent_pitch: float = 150.0,
    intermittent_length: float = 75.0,
    stiffener_spacing: float = 800.0,
    cutout_web_length: float = 650.0,
    k: float = 1.0,
    ReH_weld: float = 0.0,
    f_weld: float = 0.0,
    is_deep_penetration: bool = False,
    throat_increase_pct: float = 0.0,
    has_wps_prod_test: bool = False,
    is_longitudinal_strength_member_over_25mm: bool = False,
    t_leg_actual: Optional[float] = None,
) -> WeldGeneralResult:
    """
    计算常规角焊缝焊脚与焊喉尺寸 (DNV Pt.3 Ch.13 Sec.1 [2.5])
    """
    checklist: List[Dict[str, Any]] = []
    guidance: List[str] = []

    # 1. 构件有效厚度 t_w ([2.5.3])
    if is_longitudinal_strength_member_over_25mm and t_as_built > 25.0:
        t_w = 25.0 + 0.25 * (t_as_built - 25.0)
        guidance.append("根据 [2.5.3]，总纵弯曲强力构件建造厚度超过 25mm，有效腹板厚度 t_w 按 25 + 0.25*(t-25) 折减。")
    else:
        t_w = t_as_built

    # 2. 材料系数与焊缝金属强度 f_yd ([1.1])
    f_c = get_env_factor_fc(tank_type)
    t_gap = get_t_gap(t_as_built)
    f_yd, ReH_limit, ReH_used = calc_f_yd(k, ReH_weld)

    # 3. 焊接类型系数 f_1 与接头修正 f_2, f_3
    wt = weld_type.lower().strip()
    if "intermittent" in wt or "single" in wt:
        f_1 = 0.38
    else:
        f_1 = 0.30

    # 坡口 f_2
    bv = bevelling_type.lower().strip()
    if "partial" in bv:
        # 单边坡口部分熔透
        f_min = 3.0
        f_max = t_as_built / 3.0
        if f_root_face < f_min or f_root_face > f_max:
            checklist.append({
                "clause": "Pt.3 Ch.13 Sec.1 [2.4.2]",
                "status": "NON_COMPLIANT",
                "item": "部分熔透单边坡口钝边 (Root face)",
                "detail": f"实选钝边 f={f_root_face:.1f} mm 不在规范允许范围 [{f_min:.1f}, {f_max:.1f}] mm 内。",
            })
        else:
            checklist.append({
                "clause": "Pt.3 Ch.13 Sec.1 [2.4.2]",
                "status": "COMPLIANT",
                "item": "部分熔透单边坡口钝边",
                "detail": f"实选钝边 f={f_root_face:.1f} mm 符合要求 (3.0 ~ t/3)。",
            })
        f_2 = min(f_root_face / max(0.1, t_as_built) + 0.35, 1.0)
    else:
        f_2 = 1.0

    # 开孔补偿 f_0 ([2.5.5])
    s = max(1.0, stiffener_spacing)
    lw = max(1.0, cutout_web_length)
    cutout_w = s - lw
    if cutout_w > 0.20 * s:
        f_0 = max(1.0, 0.8 * s / lw)
        guidance.append(f"腹板开孔宽度 (s - l_w) = {cutout_w:.1f} mm 超过 0.2s，按 [2.5.5] 计入开孔补偿系数 f_0 = {f_0:.3f}。")
    else:
        f_0 = 1.0

    # 形式修正 f_3
    if "intermittent" in wt:
        pitch = max(1.0, intermittent_pitch)
        length = max(1.0, intermittent_length)
        f_3 = pitch / length
        checklist.append({
            "clause": "Pt.3 Ch.13 Sec.1 [2.3.1]",
            "status": "CHECK",
            "item": "间歇焊构造限制",
            "detail": "间歇焊接头两端 75mm 范围内必须采用双面连续角焊；机械处所、液舱及受冲击载荷区域严禁使用间歇焊。",
        })
    elif "single" in wt:
        f_3 = 2.0
        checklist.append({
            "clause": "Pt.3 Ch.13 Sec.1 [2.2.1]",
            "status": "CHECK",
            "item": "单面连续焊限制",
            "detail": "单面连续角焊严禁用于主要受拉结构、液舱边界及承受高剪应力区域。",
        })
    else:
        f_3 = f_0

    # 4. 焊缝系数 f_weld 确定
    if f_weld <= 0.0:
        f_weld = TABLE_3_WELD_FACTORS.get(member_type, 0.25)

    # 5. 计算焊脚尺寸 t_leg ([2.5.2])
    t_leg1 = f_c * f_1 * f_2 * t_w
    t_leg2 = f_yd * f_c * f_weld * f_2 * f_3 * t_w + t_gap
    t_leg_min = get_table2_min_leg(t_w, f_c)
    t_leg_raw = max(t_leg1, t_leg2, t_leg_min)

    # 6. 深熔焊折减 ([2.5.4])
    reduction_pct = 0.0
    if is_deep_penetration:
        # 依据 Pt.3 Ch.13 Sec.1 [2.5.4]，深熔角焊缝允许尺寸折减最多 15%~20%
        if throat_increase_pct > 0.0:
            inc_ratio = min(1.0, max(0.0, throat_increase_pct / 100.0))
            reduction_pct = 15.0 * inc_ratio
        else:
            reduction_pct = 15.0  # 默认采用行业通用的 15% 经批准深熔焊折减标准
        if has_wps_prod_test:
            reduction_pct += 5.0
        reduction_pct = min(20.0, reduction_pct)
        guidance.append(f"采用经认可的深熔角焊工艺 (Deep penetration)，依据 DNV Pt.3 Ch.13 Sec.1 [2.5.4] 允许焊脚尺寸折减 {reduction_pct:.1f}% (折减系数 {1.0 - reduction_pct/100.0:.2f})。")

    t_leg_calc = t_leg_raw * (1.0 - reduction_pct / 100.0)
    # 折减后仍不得小于 Table 2 规定的下限最小焊脚
    t_leg_calc = max(t_leg_calc, t_leg_min)
    # 进位取整至 0.5 mm
    t_leg_req = math.ceil(t_leg_calc * 2.0) / 2.0
    # 焊喉厚度取整至最近 0.25 mm
    t_throat_req = round((t_leg_req / math.sqrt(2.0)) * 4.0) / 4.0

    # 7. 实选值校验
    is_compliant = None
    if t_leg_actual is not None and t_leg_actual > 0:
        is_compliant = (t_leg_actual >= t_leg_req)

    # 8. 强制性条款清单整理
    if f_c > 1.05:
        checklist.append({
            "clause": "Pt.3 Ch.13 Sec.1 [2.2.1]",
            "status": "MANDATORY",
            "item": "液舱及水密边界连续角焊",
            "detail": "液体货舱、水密舱壁与附连构件的角焊缝必须采用双面连续焊。",
        })

    return WeldGeneralResult(
        t_as_built=t_as_built,
        t_w=round(t_w, 2),
        k=k,
        ReH_weld=ReH_used,
        f_yd=f_yd,
        f_c=f_c,
        f_1=f_1,
        f_2=round(f_2, 3),
        f_3=round(f_3, 3),
        f_0=round(f_0, 3),
        f_weld=f_weld,
        t_gap=t_gap,
        t_leg1=round(t_leg1, 2),
        t_leg2=round(t_leg2, 2),
        t_leg_min=t_leg_min,
        t_leg_raw=round(t_leg_raw, 2),
        t_leg_req=t_leg_req,
        t_throat_req=t_throat_req,
        is_deep_penetration=is_deep_penetration,
        reduction_pct=reduction_pct,
        t_leg_reduced=round(t_leg_calc, 2),
        t_leg_actual=t_leg_actual,
        is_compliant=is_compliant,
        mandatory_checklist=checklist,
        guidance=guidance,
    )


# ==============================================================================
# 2. 模块 2: 扶强材与主支撑构件 PSM 相交连接焊缝及载荷推导 (dnv_weld_stiffener_psm)
# 对应条款: DNV Pt.3 Ch.13 Sec.1 [2.5.6], [2.5.7], Table 4 及 Ch.6 Sec.7 [1.2] 全套公式
# ==============================================================================

@dataclass
class WeldStiffenerPsmResult:
    # 载荷与几何中间量
    W: float
    alpha_a: float
    A_1d: float
    A_1c: float
    A_1: float
    f_1_shear: float
    f_c_collar: float
    W_1: float
    W_2: float
    # 应力核算
    tau_w: float
    sigma_w: float
    sigma_wc: float
    tau_perm: float
    sigma_perm: float
    stress_compliant: bool
    # 焊脚尺寸 [2.5.6]
    t_leg_s_req: float
    t_leg_s_max: float
    t_leg_w_req: float
    t_leg_w_max: float
    # 小型船简化值对照 [2.5.7]
    f_weld_simplified: Optional[float]
    t_leg_simplified_req: Optional[float]
    # 实选合规
    t_leg_s_actual: Optional[float]
    t_leg_w_actual: Optional[float]
    is_compliant: Optional[bool]
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)
    # 扩展过程量 (带默认值以保持向后兼容)
    l_s_weld_eff: float = 0.0
    f_yd: float = 1.0
    f_c_env: float = 1.0
    t_gap: float = 2.0
    t_leg_s_raw: float = 0.0
    t_leg_w_raw: float = 0.0
    t_leg_min_table2: float = 0.0
    t_leg_min_252: float = 0.0
    t_leg_min_256: float = 0.0


def calculate_weld_stiffener_psm(
    # 载荷推导几何参数 (Ch.6 Sec.7 [1.2.3])
    P_1: float = 50.0,
    P_2: float = 50.0,
    S_1: float = 2.4,
    S_2: float = 2.4,
    s_1: float = 800.0,
    s_2: float = 800.0,
    phi_w1_deg: float = 90.0,
    phi_w2_deg: float = 90.0,
    # 连接形式与构件截面 (Ch.6 Sec.7 [1.2.3], [1.2.4])
    connection_type: str = "direct_plus_collar",
    l_d: float = 120.0,
    t_w_psm: float = 12.0,
    l_c: float = 150.0,
    t_c: float = 10.0,
    stiffener_symmetry: str = "symmetrical",
    cutout_w: float = 100.0,
    has_web_stiffener: bool = True,
    A_w: float = 20.0,
    A_wc: float = 16.0,
    # 许用应力参数 (Ch.6 Sec.7 Table 1)
    ReH: float = 235.0,
    acceptance_criteria: str = "AC-I",
    weld_type_psm_stiffener: str = "double_continuous",
    shear_connection_side: str = "double_sided",
    has_soft_heel: bool = False,
    is_pressure_on_plate_side: bool = False,
    # 直接载荷输入覆盖 (可选)
    W_1_input: float = 0.0,
    W_2_input: float = 0.0,
    # 角焊缝计算参数 (Ch.13 [2.5.6])
    l_s_weld: float = 0.0,
    d_wc: float = 150.0,
    t_s: float = 10.0,
    tank_type: str = "elsewhere",
    k: float = 1.0,
    ReH_weld: float = 0.0,
    L: float = 100.0,
    is_single_deck_ship: bool = False,
    is_within_04L: bool = False,
    t_leg_s_actual: Optional[float] = None,
    t_leg_w_actual: Optional[float] = None,
) -> WeldStiffenerPsmResult:
    """
    全量实现扶强材与主支撑构件 (PSM) 相交连接载荷推导与焊脚尺寸计算
    涵盖 DNV Pt.3 Ch.6 Sec.7 [1.2] 及 Ch.13 Sec.1 [2.5.6], [2.5.7]
    """
    checklist: List[Dict[str, Any]] = []
    guidance: List[str] = []

    # 1. 角度规整 (若 >= 75 deg 取 90 deg)
    phi_1 = 90.0 if phi_w1_deg >= 75.0 else max(15.0, phi_w1_deg)
    phi_2 = 90.0 if phi_w2_deg >= 75.0 else max(15.0, phi_w2_deg)
    sin_phi1 = math.sin(math.radians(phi_1))
    sin_phi2 = math.sin(math.radians(phi_2))

    # 2. 平均跨距与骨材间距
    S_avg = (S_1 + S_2) / 2.0
    s_avg = (s_1 + s_2) / 2.0
    alpha_a_raw = s_avg / (1000.0 * max(0.1, S_avg))
    alpha_a = min(0.25, alpha_a_raw)

    # 3. 总传递载荷 W (kN) - Ch.6 Sec.7 [1.2.3]
    term1 = P_1 * s_1 * (S_1 - s_1 / 2000.0)
    term2 = P_2 * s_2 * (S_2 - s_2 / 2000.0)
    denom_w = 2.0 * sin_phi1 * sin_phi2
    W_calc = ((term1 + term2) / max(0.01, denom_w)) * 1e-3

    # 4. 剪切连接有效净面积 A_1 (cm²)
    # 套板厚度 t_c 截断: 0.75 * t_w_psm <= t_c <= t_w_psm
    tc_min = 0.75 * t_w_psm
    tc_eff = max(tc_min, min(t_c, t_w_psm))

    # 剪切刚度系数 f_1
    is_sym = (stiffener_symmetry.lower().strip() == "symmetrical")
    if is_sym:
        f_1_shear = 1.0
    else:
        w_cut = max(1.0, cutout_w)
        f_1_shear = min(1.0, 140.0 / w_cut)

    A_1d = l_d * t_w_psm * 1e-2
    A_1c = f_1_shear * l_c * tc_eff * 1e-2

    conn_type = connection_type.lower().strip()
    if "slit" in conn_type:
        A_1 = 2.0 * A_1d
    elif "double_collar" in conn_type:
        A_1 = 2.0 * A_1c
    elif "single_collar" in conn_type or "collar_only" in conn_type:
        A_1 = A_1c
    elif "single_direct" in conn_type or "direct_only" in conn_type:
        A_1 = A_1d
    else:  # direct_plus_collar
        A_1 = A_1d + A_1c

    # 5. 套板载荷分配系数 f_c 与防倾筋面积 A_w
    Aw_eff = max(0.1, A_w)
    if is_sym:
        if Aw_eff <= 14.0:
            f_c_collar = 1.85
        elif Aw_eff <= 31.0:
            f_c_collar = 1.85 - 0.0441 * (Aw_eff - 14.0)
        elif Aw_eff <= 58.0:
            f_c_collar = 1.10 - 0.013 * (Aw_eff - 31.0)
        else:
            f_c_collar = 0.75
    else:
        # 非对称截面: fc = 0.68 + 0.0172 * (l_s / Aw)
        if "collar" in conn_type and "direct" in conn_type:
            ls_for_fc = 0.5 * (l_c + l_d)
        elif "collar" in conn_type:
            ls_for_fc = l_c
        else:
            ls_for_fc = l_d
        f_c_collar = 0.68 + 0.0172 * (ls_for_fc / Aw_eff)

    # 6. 载荷传递项 W_1 与 W_2 (kN)
    if not has_web_stiffener:
        W_1_derived = W_calc
        W_2_derived = 0.0
        guidance.append("未连接腹板防倾筋，全部载荷通过剪切连接传递: W1 = W, W2 = 0。")
    else:
        denom_distrib = 4.0 * f_c_collar * Aw_eff + A_1
        ratio = A_1 / max(0.01, denom_distrib)
        W_1_derived = W_calc * (alpha_a + ratio)
        W_2_derived = W_calc * (1.0 - alpha_a - ratio)

    # 若用户显式输入了载荷，则以用户输入为准
    W_1 = W_1_input if W_1_input > 0.0 else W_1_derived
    W_2 = W_2_input if (W_2_input > 0.0 or not has_web_stiffener) else W_2_derived

    # 7. 许用应力确定 (Ch.6 Sec.7 Table 1)
    tau_eH = ReH / math.sqrt(3.0)
    ac = acceptance_criteria.upper().strip()

    # 剪切许用应力
    is_double_shear = ("double" in shear_connection_side.lower())
    if is_double_shear:
        tau_perm = 0.83 * tau_eH if ac == "AC-I" else tau_eH
    else:
        if ac == "AC-I":
            tau_perm = 0.71 * tau_eH
        elif ac == "AC-II":
            tau_perm = 0.85 * tau_eH
        else:
            tau_perm = tau_eH if is_pressure_on_plate_side else 0.90 * tau_eH

    # 正应力许用应力
    w_type_psm = weld_type_psm_stiffener.lower().strip()
    if "continuous" in w_type_psm:
        if ac == "AC-I":
            sigma_perm = 0.58 * ReH
        elif ac == "AC-II":
            sigma_perm = 0.70 * ReH
        else:
            sigma_perm = ReH if is_pressure_on_plate_side else 0.75 * ReH
    elif "partial" in w_type_psm:
        sigma_perm = 0.83 * ReH if ac == "AC-I" else ReH
    else:  # lapped
        if ac == "AC-I":
            sigma_perm = 0.50 * ReH
        elif ac == "AC-II":
            sigma_perm = 0.60 * ReH
        else:
            sigma_perm = 0.65 * ReH

    if has_soft_heel:
        sigma_perm *= 1.05
        guidance.append("设有软趾 soft heel，防倾筋许用正应力提高 5%。")

    # 8. 应力核算 ([1.2.4])
    tau_w = (10.0 * W_1) / max(0.01, A_1)
    sigma_w = (10.0 * W_2) / max(0.1, Aw_eff) if has_web_stiffener else 0.0
    Awc_eff = max(0.1, A_wc)
    sigma_wc = (10.0 * W_2) / max(0.1, Awc_eff) if has_web_stiffener else 0.0

    stress_compliant = (tau_w <= tau_perm) and (sigma_w <= (ReH * 1.05 if has_soft_heel else ReH)) and (sigma_wc <= sigma_perm)

    # 9. 焊脚尺寸物理计算 (Pt.3 Ch.13 Sec.1 [2.5.6])
    fc_env = get_env_factor_fc(tank_type)
    t_gap = get_t_gap(t_w_psm)
    f_yd, _, _ = calc_f_yd(k, ReH_weld)

    # 剪切焊缝有效长度 ls_weld = l_d + l_c ([2.5.6] / Ch.6 Sec.7 Fig.2)
    if l_s_weld > 0.0:
        ls_weld = l_s_weld
    elif "slit" in conn_type:
        ls_weld = 2.0 * l_d
    elif "double_collar" in conn_type:
        ls_weld = 2.0 * l_c
    elif "single_collar" in conn_type or "collar_only" in conn_type:
        ls_weld = l_c
    elif "single_direct" in conn_type or "direct_only" in conn_type:
        ls_weld = l_d
    else:  # direct_plus_collar
        ls_weld = l_d + l_c

    # [2.5.6] 第一段最小焊脚要求: 不得小于 Table 2 及按 [2.5.2] (取 f_weld = 0.25) 计算的 t_leg
    t_leg_min_table2 = get_table2_min_leg(t_w_psm, fc_env)
    t_leg_min_252 = max(fc_env * 0.30 * t_w_psm, f_yd * fc_env * 0.25 * t_w_psm + t_gap)
    t_leg_min_256 = max(t_leg_min_table2, t_leg_min_252)

    # 剪切焊缝焊脚 t_leg-s
    t_leg_s_raw = math.sqrt(2.0) * f_yd * fc_env * (1000.0 * W_1) / (2.0 * max(1.0, ls_weld) * tau_perm) + t_gap
    t_leg_s_max = (math.sqrt(2.0) / 2.0) * f_yd * fc_env * t_s + t_gap
    # 规整取整至 0.5 mm (受 max. 上限截断，同时满足 [2.5.6] 最小焊脚下限)
    t_leg_s_req = math.ceil(max(min(t_leg_s_raw, t_leg_s_max), t_leg_min_256) * 2.0) / 2.0

    # 防倾筋焊缝焊脚 t_leg-w
    if has_web_stiffener and W_2 > 0:
        t_leg_w_raw = math.sqrt(2.0) * f_yd * fc_env * (1000.0 * W_2) / (2.0 * max(1.0, d_wc) * sigma_perm) + t_gap
        t_leg_w_max = (math.sqrt(2.0) / 2.0) * f_yd * fc_env * t_w_psm + t_gap
        t_leg_w_req = math.ceil(max(min(t_leg_w_raw, t_leg_w_max), t_leg_min_256) * 2.0) / 2.0
    else:
        t_leg_w_raw = 0.0
        t_leg_w_max = 0.0
        t_leg_w_req = 0.0

    # 10. 小型船舶简化查表对照 (L < 90m, Table 4) [2.5.7]
    f_weld_simp = None
    t_leg_simp_req = None
    if L < 90.0:
        if has_web_stiffener:
            f_weld_simp = 0.40 if fc_env > 1.05 else 0.30
        else:
            f_weld_simp = 0.25 if has_web_stiffener else 0.30
        # 简化计算焊脚
        t_leg_simp_raw = f_yd * fc_env * f_weld_simp * t_w_psm + t_gap
        t_leg_simp_req = math.ceil(t_leg_simp_raw * 2.0) / 2.0
        guidance.append(f"船长 L={L:.1f} m < 90 m，可按 [2.5.7] Table 4 查表简化计算 (f_weld={f_weld_simp})。")

    # 11. 实选焊脚校核
    is_compliant = stress_compliant
    if t_leg_s_actual is not None and t_leg_s_actual > 0:
        is_compliant = is_compliant and (t_leg_s_actual >= t_leg_s_req)
    if has_web_stiffener and t_leg_w_actual is not None and t_leg_w_actual > 0:
        is_compliant = is_compliant and (t_leg_w_actual >= t_leg_w_req)

    return WeldStiffenerPsmResult(
        W=round(W_calc, 2),
        alpha_a=round(alpha_a, 4),
        A_1d=round(A_1d, 2),
        A_1c=round(A_1c, 2),
        A_1=round(A_1, 2),
        f_1_shear=round(f_1_shear, 3),
        f_c_collar=round(f_c_collar, 3),
        W_1=round(W_1, 2),
        W_2=round(W_2, 2),
        tau_w=round(tau_w, 2),
        sigma_w=round(sigma_w, 2),
        sigma_wc=round(sigma_wc, 2),
        tau_perm=round(tau_perm, 2),
        sigma_perm=round(sigma_perm, 2),
        stress_compliant=stress_compliant,
        t_leg_s_req=t_leg_s_req,
        t_leg_s_max=round(t_leg_s_max, 2),
        t_leg_w_req=t_leg_w_req,
        t_leg_w_max=round(t_leg_w_max, 2),
        f_weld_simplified=f_weld_simp,
        t_leg_simplified_req=t_leg_simp_req,
        t_leg_s_actual=t_leg_s_actual,
        t_leg_w_actual=t_leg_w_actual,
        is_compliant=is_compliant,
        mandatory_checklist=checklist,
        guidance=guidance,
        l_s_weld_eff=round(ls_weld, 1),
        f_yd=f_yd,
        f_c_env=fc_env,
        t_gap=round(t_gap, 2),
        t_leg_s_raw=round(t_leg_s_raw, 2),
        t_leg_w_raw=round(t_leg_w_raw, 2),
        t_leg_min_table2=round(t_leg_min_table2, 2),
        t_leg_min_252=round(t_leg_min_252, 2),
        t_leg_min_256=round(t_leg_min_256, 2),
    )


# ==============================================================================
# 3. 模块 3: 焊缝应力直接计算与校核 (dnv_weld_direct_calc)
# 对应条款: DNV Pt.3 Ch.13 Sec.1 [2.6.1], [2.6.2], Table 5, Table 6, Figure 9
# ==============================================================================

# Table 5 钢材关联因子 beta_w 与标称极限抗拉强度 Rm (N/mm²)
STEEL_GRADE_PARAMS: Dict[str, Tuple[float, float, float]] = {
    # grade: (Rm, beta_w, ReH)
    "NV_NS": (400.0, 0.83, 235.0),
    "NV_27S": (400.0, 0.85, 265.0),
    "NV_32": (440.0, 0.87, 315.0),
    "NV_36": (490.0, 0.90, 355.0),
    "NV_40": (510.0, 0.95, 390.0),
}

# Table 6 基本利用率因子 eta_0w
ACCEPTANCE_CRITERIA_FACTORS: Dict[str, float] = {
    "AC-I": 0.62,
    "AC-II": 0.67,
    "AC-III": 0.70,
}


@dataclass
class WeldDirectCalcResult:
    t_as_built: float
    t_throat_actual: float
    t_gap: float
    M_p: float
    sigma_perp: float
    tau_perp: float
    tau_parallel: float
    sigma_eq: float
    sigma_perp_perm: float
    sigma_eq_perm: float
    is_compliant: bool
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)


def calculate_weld_direct_calc(
    t_as_built: float = 14.0,
    t_throat_actual: float = 6.0,
    sigma: float = 50.0,
    tau: float = 30.0,
    sigma_b: float = 40.0,
    bending_mode: str = "elastic",
    steel_grade: str = "NV_36",
    acceptance_criteria: str = "AC-II",
    ReH: float = 0.0,
    Rm: float = 0.0,
) -> WeldDirectCalcResult:
    """
    角焊缝焊喉截面应力直接计算与等效应力验算 (DNV Pt.3 Ch.13 Sec.1 [2.6])
    """
    checklist: List[Dict[str, Any]] = []
    guidance: List[str] = []

    # 1. 材料常数
    grade_key = steel_grade.upper().strip()
    default_rm, beta_w, default_reh = STEEL_GRADE_PARAMS.get(grade_key, (400.0, 0.83, 235.0))
    Rm_eff = Rm if Rm > 0 else default_rm
    ReH_eff = ReH if ReH > 0 else default_reh

    ac_key = acceptance_criteria.upper().strip()
    eta_0w = ACCEPTANCE_CRITERIA_FACTORS.get(ac_key, 0.67)

    # 2. 间隙裕量
    t_gap = get_t_gap(t_as_built)

    # 3. 截面弯矩 M_p (N*mm/mm) - [2.6.2]
    if bending_mode.lower().strip() == "plastic":
        M_p = ReH_eff * math.pow(t_as_built, 2.0) / 4.0
        guidance.append("采用充分塑性铰模式 (Plastic hinge) 计算截面极限弯矩 Mp = ReH * t^2 / 4。")
    else:
        M_p = sigma_b * math.pow(t_as_built, 2.0) / 6.0
        guidance.append("采用弹性截面模量模式 (Elastic bending) 计算截面弯矩 Mp = sigma_b * t^2 / 6。")

    # 4. 焊喉截面应力分量 ([2.6.2])
    # 焊喉平面与腹板呈 45° 夹角，由几何投影可知 sigma_perp 与 tau_perp 公式完全一致
    sqrt2 = math.sqrt(2.0)
    denom_bend = (sqrt2 * t_throat_actual - t_gap) * (t_as_built + (sqrt2 / 2.0) * t_throat_actual - 0.5 * t_gap)
    denom_axial = 2.0 * (sqrt2 * t_throat_actual - t_gap)

    if denom_bend <= 0 or denom_axial <= 0:
        raise ValueError(f"实选焊喉 t_throat={t_throat_actual} mm 过小，焊喉有效截面 (sqrt(2)*t_throat - t_gap) <= 0！")

    sigma_perp = (M_p / denom_bend) + (sigma * t_as_built / denom_axial)
    tau_perp = sigma_perp

    denom_shear = 2.0 * t_throat_actual - sqrt2 * t_gap
    if denom_shear <= 0:
        raise ValueError(f"实选焊喉 t_throat={t_throat_actual} mm 过小，剪切分母 (2*t_throat - sqrt(2)*t_gap) <= 0！")
    tau_parallel = (tau * t_as_built) / denom_shear

    # 5. 等效应力与准则验算 ([2.6.1])
    sigma_eq = math.sqrt(math.pow(sigma_perp, 2.0) + 3.0 * (math.pow(tau_perp, 2.0) + math.pow(tau_parallel, 2.0)))
    sigma_eq_perm = (Rm_eff / beta_w) * eta_0w
    sigma_perp_perm = 0.90 * Rm_eff * eta_0w

    is_compliant = (sigma_eq <= sigma_eq_perm) and (sigma_perp <= sigma_perp_perm)

    checklist.append({
        "clause": "Pt.3 Ch.13 Sec.1 [2.6.1]",
        "status": "COMPLIANT" if is_compliant else "NON_COMPLIANT",
        "item": "焊喉截面强度直接验算",
        "detail": f"等效应力 sigma_eq={sigma_eq:.1f} MPa (许用 {sigma_eq_perm:.1f} MPa)；垂直正应力 sigma_perp={sigma_perp:.1f} MPa (许用 {sigma_perp_perm:.1f} MPa)。",
    })

    return WeldDirectCalcResult(
        t_as_built=t_as_built,
        t_throat_actual=t_throat_actual,
        t_gap=t_gap,
        M_p=round(M_p, 2),
        sigma_perp=round(sigma_perp, 2),
        tau_perp=round(tau_perp, 2),
        tau_parallel=round(tau_parallel, 2),
        sigma_eq=round(sigma_eq, 2),
        sigma_perp_perm=round(sigma_perp_perm, 2),
        sigma_eq_perm=round(sigma_eq_perm, 2),
        is_compliant=is_compliant,
        mandatory_checklist=checklist,
        guidance=guidance,
    )


# ==============================================================================
# 4. 模块 4: 专项构件与节点构造焊缝 (dnv_weld_special_details)
# 对应条款: DNV Pt.3 Ch.13 Sec.1 [3.2], [4.1], [4.2], [5.1]-[5.6], Table 7
# ==============================================================================

@dataclass
class WeldSpecialDetailsResult:
    # 削斜 [3.2]
    delta_t: float
    taper_required: bool
    min_taper_length: float
    taper_compliant: Optional[bool]
    # 搭接 [4.1]
    overlap_width_min: float
    overlap_width_max: float
    overlap_width_compliant: Optional[bool]
    min_leg_sum: float
    leg_sum_compliant: Optional[bool]
    # 塞焊 [4.2]
    slot_geometry_compliant: bool
    is_slot_prohibited: bool
    # 舭龙骨 [5.1]
    t_leg_ground_req: float
    t_leg_web_req: float
    bilge_crack_hole_min_dia: float
    bilge_compliant: Optional[bool]
    # 受拉支柱 [5.2]
    t_leg_pillar_req: float
    pillar_compliant: Optional[bool]
    # 舵套筒肩部过渡圆角 [5.3]
    r_trunk_req: float
    r_trunk_compliant: Optional[bool]
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)


def calculate_weld_special_details(
    # 削斜对接参数 [3.2]
    t_thick: float = 16.0,
    t_thin: float = 10.0,
    actual_taper_length: Optional[float] = None,
    # 搭接接头参数 [4.1]
    overlap_width: float = 60.0,
    t_1: float = 10.0,
    t_2: float = 10.0,
    t_leg1_actual: Optional[float] = None,
    t_leg2_actual: Optional[float] = None,
    is_lug_slot: bool = False,
    # 塞焊参数 [4.2]
    l_slot: float = 80.0,
    w_slot: float = 30.0,
    s_slot: float = 120.0,
    t_backing: float = 10.0,
    t_web_gross: float = 12.0,
    is_strength_deck_or_shell_06L: bool = False,
    # 舭龙骨参数 [5.1]
    t_ground_bar: float = 14.0,
    t_bilge_web: float = 12.0,
    is_end_zone_B: bool = False,
    actual_leg_ground: Optional[float] = None,
    actual_leg_web: Optional[float] = None,
    # 受拉支柱端部参数 [5.2]
    F_tension_kN: float = 0.0,
    l_dep_mm: float = 200.0,
    acceptance_criteria: str = "AC-I",
    k: float = 1.0,
    ReH_weld: float = 0.0,
    actual_leg_pillar: Optional[float] = None,
    # 舵套筒肩部圆角参数 [5.3]
    d_c_rudder_stock: float = 300.0,
    sigma_trunk_mpa: float = 50.0,
    k_trunk: float = 1.0,
    actual_trunk_radius: Optional[float] = None,
) -> WeldSpecialDetailsResult:
    """
    专项构件与节点构造焊缝几何与力学校核
    """
    checklist: List[Dict[str, Any]] = []
    guidance: List[str] = []

    # 1. 削斜对接 [3.2]
    delta_t = abs(t_thick - t_thin)
    taper_required = (delta_t > 4.0)
    min_taper_length = 3.0 * delta_t if taper_required else 0.0
    taper_compliant = None
    if taper_required and actual_taper_length is not None:
        taper_compliant = (actual_taper_length >= min_taper_length)
        if not taper_compliant:
            checklist.append({
                "clause": "Pt.3 Ch.13 Sec.1 [3.2.1]",
                "status": "NON_COMPLIANT",
                "item": "板厚差削斜坡度 (Taper)",
                "detail": f"厚度差 Delta_t = {delta_t:.1f} mm > 4mm，要求削斜长度 >= {min_taper_length:.1f} mm，实测仅 {actual_taper_length:.1f} mm。",
            })

    # 2. 搭接接头 [4.1]
    if is_lug_slot:
        overlap_width_min = 3.0 * min(t_1, t_2)
        overlap_width_max = 50.0
    else:
        overlap_width_min = 50.0
        overlap_width_max = 100.0
    overlap_compliant = (overlap_width_min <= overlap_width <= overlap_width_max)
    t_avg = (t_1 + t_2) / 2.0
    min_leg_sum = 1.5 * t_avg
    leg_sum_compliant = None
    if t_leg1_actual is not None and t_leg2_actual is not None:
        leg_sum_compliant = ((t_leg1_actual + t_leg2_actual) >= min_leg_sum)

    # 3. 塞焊几何 [4.2]
    is_slot_prohibited = is_strength_deck_or_shell_06L
    slot_geom_ok = (l_slot >= 75.0) and (w_slot >= 2.0 * t_web_gross) and (s_slot <= 140.0) and (t_backing >= 0.70 * t_web_gross)
    if is_slot_prohibited:
        checklist.append({
            "clause": "Pt.3 Ch.13 Sec.1 [4.2.1]",
            "status": "PROHIBITED",
            "item": "塞焊应用禁区",
            "detail": "强力甲板与外板 0.6L 区域内严禁使用塞焊结构！",
        })

    # 4. 舭龙骨焊缝 [5.1] & Table 7
    if is_end_zone_B:
        leg_ground_raw = 0.60 * t_ground_bar
        leg_web_raw = 0.50 * t_bilge_web
    else:
        leg_ground_raw = 0.45 * t_ground_bar
        leg_web_raw = 0.30 * t_bilge_web
    t_leg_ground_req = math.ceil(max(leg_ground_raw, get_table2_min_leg(t_ground_bar, 1.0)) * 2.0) / 2.0
    t_leg_web_req = math.ceil(max(leg_web_raw, get_table2_min_leg(t_bilge_web, 1.0)) * 2.0) / 2.0
    bilge_crack_hole_min_dia = 25.0

    bilge_compliant = True
    if actual_leg_ground is not None:
        bilge_compliant = bilge_compliant and (actual_leg_ground >= t_leg_ground_req)
    if actual_leg_web is not None:
        bilge_compliant = bilge_compliant and (actual_leg_web >= t_leg_web_req)

    # 5. 受拉支柱 [5.2]
    Cp = 1.0 if acceptance_criteria.upper() == "AC-I" else 1.25
    f_yd, _, _ = calc_f_yd(k, ReH_weld)
    t_leg_pillar_raw = (19.8 * f_yd * math.sqrt(max(0.1, k)) / (Cp * max(1.0, l_dep_mm))) * F_tension_kN
    t_leg_pillar_req = math.ceil(t_leg_pillar_raw * 2.0) / 2.0
    pillar_compliant = (actual_leg_pillar >= t_leg_pillar_req) if actual_leg_pillar is not None else None

    # 6. 舵套筒肩部圆角 [5.3]
    k_tr = max(0.1, k_trunk)
    sigma_limit = 40.0 / k_tr
    r_calc = 0.1 * d_c_rudder_stock / k_tr
    min_cutoff = 60.0 if sigma_trunk_mpa >= sigma_limit else 30.0
    r_trunk_req = max(r_calc, min_cutoff)
    r_trunk_compliant = (actual_trunk_radius >= r_trunk_req) if actual_trunk_radius is not None else None

    return WeldSpecialDetailsResult(
        delta_t=round(delta_t, 2),
        taper_required=taper_required,
        min_taper_length=round(min_taper_length, 1),
        taper_compliant=taper_compliant,
        overlap_width_min=overlap_width_min,
        overlap_width_max=overlap_width_max,
        overlap_width_compliant=overlap_compliant,
        min_leg_sum=round(min_leg_sum, 1),
        leg_sum_compliant=leg_sum_compliant,
        slot_geometry_compliant=slot_geom_ok,
        is_slot_prohibited=is_slot_prohibited,
        t_leg_ground_req=t_leg_ground_req,
        t_leg_web_req=t_leg_web_req,
        bilge_crack_hole_min_dia=bilge_crack_hole_min_dia,
        bilge_compliant=bilge_compliant,
        t_leg_pillar_req=t_leg_pillar_req,
        pillar_compliant=pillar_compliant,
        r_trunk_req=round(r_trunk_req, 1),
        r_trunk_compliant=r_trunk_compliant,
        mandatory_checklist=checklist,
        guidance=guidance,
    )


# ==============================================================================
# 5. 模块 5: 焊缝形式与熔透等级决策看门狗 (dnv_weld_joint_decision)
# 对应条款: DNV Pt.3 Ch.13 Sec.1 [2.4], Table 1
# ==============================================================================

# DNV Pt.3 Ch.13 Sec.1 Table 1 完整 5 大类 12 项连接规范映射库
JOINT_RULES_DATABASE: Dict[str, Dict[str, Any]] = {
    # 1. longitudinal_strength: 甲板和船底区域总纵强度构件 (Longitudinal strength members in deck and bottom area)
    "long_strength_general": {
        "category": "longitudinal_strength",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "总纵强度构件的一般连接 (Connections of longitudinal strength members in general)",
        "note": "依据 Table 1，甲板和船底区域总纵强度构件的一般连接推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    "deck_bottom_opening_06L": {
        "category": "longitudinal_strength",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1, [2.4.2] & Figure 5",
        "weld_type": "full_penetration",
        "weld_type_cn": "全熔透焊缝 (Full Penetration)",
        "desc": "船中 0.6L 内强力甲板、舷顶列板和船底外板处开口 >300 mm 边缘加强或管路穿透",
        "note": "依据 Table 1 及 Figure 5，船中 0.6L 区域内强力甲板、舷顶列板和船底外板处开口尺寸超过 300 mm 时，边缘加强或管路穿透须采用全熔透焊 [2.4.2]；若所有板边均经机加工切割，可个案考虑采用部分熔透焊或贴板封闭结构 (collar type closing plate)。",
    },
    # 2. outer_shell_below_draught: 结构吃水以下外板边界 (Outer shell boundaries below scantling draught)
    "outer_shell_abutting_panels": {
        "category": "outer_shell_below_draught",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "相接板格（含海底门、舵套筒及部分艉封板等结构吃水以下外板边界）(Abutting plate panels)",
        "note": "依据 Table 1，结构吃水以下外板边界（包括但不限于海底门、舵套筒及部分艉封板等）的相接板格应考虑部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    # 3. double_bottom: 双层底 (Double bottom)
    "inner_side_hopper_to_inner_bottom": {
        "category": "double_bottom",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "横向主支撑构件 (PSM) 处内舷侧或舭部斜板与内底板的连接 (Inner side or hopper plate to inner bottom in way of transverse PSM)",
        "note": "依据 Table 1，在横向主支撑构件 (PSM) 处内舷侧或舭部斜板与内底板的连接推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    "floor_to_margin_girder": {
        "category": "double_bottom",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "内底处肋板与边纵桁的连接 (Floor connection to margin girders, in way of inner bottom)",
        "note": "依据 Table 1，内底处肋板与边纵桁的连接推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3；单边坡口时另一侧角焊缝尺寸不得小于双面连续角焊要求的 80%。",
    },
    "floor_hopper_to_curved_corner": {
        "category": "double_bottom",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "肋板/舭部强肋骨与圆弧舭部折角的连接 (Floor/hopper web frame to curved hopper corner)",
        "note": "依据 Table 1，肋板或舭部强肋骨与圆弧舭部折角 (curved hopper corner) 的连接推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    # 4. corrugated_cofferdam_bhd: 槽形舱壁 / 隔离空舱舱壁 (Corrugated bulkhead / Cofferdam bulkhead)
    "stool_to_inner_bottom_girder": {
        "category": "corrugated_cofferdam_bhd",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "双层底纵桁处舱壁底凳板与内底板的连接 (Bulkhead stool plate to inner bottom in way of DB girders)",
        "note": "依据 Table 1，双层底纵桁处舱壁底凳板与内底板的连接推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    "db_below_corrugated_stool": {
        "category": "corrugated_cofferdam_bhd",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.3]",
        "weld_type": "partial_penetration",
        "weld_type_cn": "部分熔透焊缝 (Partial Penetration)",
        "desc": "槽形舱壁及底凳板连接下方的双层底结构构件 (Structural elements in DB below corrugated bulkhead and stool plate)",
        "note": "依据 Table 1，槽形舱壁及底凳板连接下方的双层底结构构件推荐采用部分熔透焊 [2.4.3]，控制坡口钝边 3.0 mm ≤ f ≤ t/3。",
    },
    "corrugated_bhd_no_stool": {
        "category": "corrugated_cofferdam_bhd",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.2]",
        "weld_type": "full_penetration",
        "weld_type_cn": "全熔透焊缝 (Full Penetration)",
        "desc": "货舱区内（不设下底凳时）垂直槽形舱壁与下斜板及内底板的连接 (Vertical corrugated bhd to lower hopper & inner bottom without lower stool)",
        "note": "依据 Table 1，货舱区内当垂直槽形舱壁未设下底凳时，其与下斜板及内底板的连接须采用全熔透焊 [2.4.2]，反面清根完全焊透。",
    },
    "corrugated_bhd_to_stool_top": {
        "category": "corrugated_cofferdam_bhd",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.2]",
        "weld_type": "full_penetration",
        "weld_type_cn": "全熔透焊缝 (Full Penetration)",
        "desc": "垂直槽形舱壁与下底凳顶板的连接 (Vertical corrugated bulkhead to top plating of lower stool)",
        "note": "依据 Table 1，垂直槽形舱壁与下底凳顶板的连接须采用全熔透焊 [2.4.2]，反面清根完全焊透。",
    },
    # 5. other_structure: 其他结构 (Other structure)
    "crane_pedestals_deck": {
        "category": "other_structure",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 → Pt.3 Ch.11 Sec.2 [4.4.2]",
        "weld_type": "see_ch11_sec2_442",
        "weld_type_cn": "参见 Pt.3 Ch.11 Sec.2 [4.4.2] 专项规定",
        "desc": "甲板处起重机基座及相关肘板 (Crane pedestals and associated bracketing in way the deck)",
        "note": "依据 Table 1，甲板处起重机基座及相关肘板的部分/全熔透要求须具体参见 DNV Pt.3 Ch.11 Sec.2 [4.4.2]。",
    },
    "propeller_shaft_brackets": {
        "category": "other_structure",
        "rule_ref": "Pt.3 Ch.13 Sec.1 Table 1 & [2.4.2]",
        "weld_type": "full_penetration",
        "weld_type_cn": "全熔透焊缝 (Full Penetration)",
        "desc": "螺旋桨尾轴支架与船体外板结构的连接 (Propeller shaft brackets to shell structure)",
        "note": "依据 Table 1，螺旋桨尾轴支架与船体外板结构的连接须采用全熔透焊 [2.4.2]，反面清根完全焊透。",
    },
}

CATEGORY_DEFAULT_DETAIL: Dict[str, str] = {
    "longitudinal_strength": "long_strength_general",
    "outer_shell_below_draught": "outer_shell_abutting_panels",
    "double_bottom": "inner_side_hopper_to_inner_bottom",
    "corrugated_cofferdam_bhd": "stool_to_inner_bottom_girder",
    "other_structure": "crane_pedestals_deck",
}


@dataclass
class WeldJointDecisionResult:
    structural_category: str
    joint_detail: str
    t_as_built: float
    recommended_weld_type: str
    rule_clause: str
    f_root_face_min: float
    f_root_face_max: float
    f_root_face_actual: Optional[float]
    root_face_compliant: Optional[bool]
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)
    weld_type_cn: str = ""
    joint_desc: str = ""
    technical_note: str = ""


def calculate_weld_joint_decision(
    structural_category: str = "longitudinal_strength",
    joint_detail: str = "",
    t_as_built: float = 20.0,
    f_root_face_actual: Optional[float] = None,
) -> WeldJointDecisionResult:
    """
    焊缝形式决策与坡口/熔透等级合规性看门狗 (DNV Pt.3 Ch.13 Sec.1 [2.4] & Table 1)
    """
    checklist: List[Dict[str, Any]] = []
    guidance: List[str] = []

    cat_key = (structural_category or "").lower().strip()
    detail_key = (joint_detail or "").lower().strip()
    ci_rules_map = {k.lower(): k for k in JOINT_RULES_DATABASE}

    if not detail_key or detail_key == "auto" or detail_key not in ci_rules_map:
        resolved_detail = CATEGORY_DEFAULT_DETAIL.get(cat_key, "")
    else:
        resolved_detail = ci_rules_map[detail_key]

    if resolved_detail and resolved_detail in JOINT_RULES_DATABASE:
        rule_info = JOINT_RULES_DATABASE[resolved_detail]
    else:
        resolved_detail = detail_key or cat_key or "general_joint"
        rule_info = {
            "rule_ref": "Pt.3 Ch.13 Sec.1 [2.4.1]",
            "weld_type": "double_continuous_fillet",
            "weld_type_cn": "双面连续角焊缝 (Double Continuous Fillet)",
            "desc": "常规船体结构接头",
            "note": "未匹配到 Table 1 强制熔透节点时，按 [2.4.1] 及 [2.5] 评估常规角焊缝；若对接板件处于高应力利用区域，应考虑采用部分熔透或全熔透焊。",
        }

    rec_weld = rule_info["weld_type"]
    rec_weld_cn = rule_info["weld_type_cn"]
    clause = rule_info["rule_ref"]

    f_min = 3.0
    f_max = round(t_as_built / 3.0, 2)
    if t_as_built < 9.0:
        guidance.append(
            f"当前板厚 t = {t_as_built:.1f} mm < 9.0 mm，导致 t/3 = {f_max:.2f} mm < 3.0 mm；按 Pt.3 Ch.13 Sec.1 [2.4.3]，标准部分熔透坡口钝边区间 [3.0, t/3] 通常适用于 t ≥ 9.0 mm 板厚。"
        )

    root_face_compliant = None
    if f_root_face_actual is not None:
        root_face_compliant = (f_min <= f_root_face_actual <= f_max)
        if not root_face_compliant:
            checklist.append({
                "clause": "Pt.3 Ch.13 Sec.1 [2.4.3]",
                "status": "NON_COMPLIANT",
                "item": "部分熔透坡口钝边校核",
                "detail": f"实测钝边 f={f_root_face_actual:.1f} mm 超出规范 [2.4.3] 允许范围 [{f_min:.1f}, {f_max:.2f}] mm。",
            })
        else:
            checklist.append({
                "clause": "Pt.3 Ch.13 Sec.1 [2.4.3]",
                "status": "COMPLIANT",
                "item": "部分熔透坡口钝边校核",
                "detail": f"实测钝边 f={f_root_face_actual:.1f} mm 满足规范 [2.4.3] 允许范围 [{f_min:.1f}, {f_max:.2f}] mm。",
            })

    checklist.append({
        "clause": clause,
        "status": "MANDATORY",
        "item": f"接头形式审查: {rule_info['desc']}",
        "detail": f"规范推荐焊接形式: {rec_weld_cn}。{rule_info['note']}",
    })

    return WeldJointDecisionResult(
        structural_category=structural_category,
        joint_detail=resolved_detail,
        t_as_built=t_as_built,
        recommended_weld_type=rec_weld,
        rule_clause=clause,
        f_root_face_min=f_min,
        f_root_face_max=f_max,
        f_root_face_actual=f_root_face_actual,
        root_face_compliant=root_face_compliant,
        mandatory_checklist=checklist,
        guidance=guidance,
        weld_type_cn=rec_weld_cn,
        joint_desc=rule_info["desc"],
        technical_note=rule_info["note"],
    )
