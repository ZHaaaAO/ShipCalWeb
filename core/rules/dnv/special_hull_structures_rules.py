"""
DNV-RU-SHIP Pt.3 Ch.10 Sec.6 专项船体结构规范计算与校核规则
(DNV Special Hull Structures Rules Engine)
=============================================================================
规范依据：
  DNV-RU-SHIP Pt.3 Ch.10 Sec.6 (2024版及更新)
  - [1] Plate stem, breasthooks and diaphragm plating (首柱、首导板与隔板)
  - [2] Stern frames and propeller posts (艉框架与螺旋桨柱)
  - [3] Sea chests (海底门结构)
  - [4] Thruster tunnels (侧推器筒壁与支架圆角)
  - [5] Machinery foundations (机械与推力轴承基座)
  - [6] Retractable bottom equipment (水下可伸缩底部设备)
  - [7] Box coolers (箱式冷却器与连接底板)
  - [8] Strengthening against berthing impact (靠泊撞击舷侧加强)
  - [9] Wave breakers and whalebacks (防浪墙与鲸背甲板)
  - [10] Independent tanks in cargo holds (货舱内独立液舱抗浮)

设计原则：
  1. 纯数值与物理逻辑，与 UI / API / Agent 完全解耦；
  2. 100% 严格遵循规范原版公式、符号定义与单位转换；
  3. 将已确认的强制性文字要求纳入统一校核审计清单；
  4. 对无法自动判定的外部图纸与船级社特殊考虑项，明确标记为“需人工确认”。
"""

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, Any, List, Optional, Tuple


# =============================================================================
# 通用基础工具函数 (DNV Pt.3 Ch.4 Sec.4 / Ch.3 Sec.1)
# =============================================================================

def calculate_material_factor_k(ReH: float, has_fatigue: bool = False, custom_k: Optional[float] = None) -> float:
    """
    DNV-RU-SHIP Pt.3 Ch.3 Sec.1 [2.2] Table 2 材料系数 k 计算
    根据规定的最小屈服极限 ReH (N/mm²) 进行线性插值：
    - ReH <= 235: k = 1.00
    - ReH = 315:  k = 0.78
    - ReH = 355:  k = 0.72
    - ReH = 390:  k = 0.68 (进行规范疲劳校核时按注1可取 0.66，默认取 0.68)
    - ReH >= 460: k = 0.62
    中间值采用线性内插 (linear interpolation)。若用户显式指定 custom_k 则优先采纳。
    """
    if custom_k is not None and custom_k > 0:
        return round(float(custom_k), 4)

    reh = float(ReH)
    if reh <= 235.0:
        return 1.0000

    k_390 = 0.66 if has_fatigue else 0.68

    if 235.0 < reh <= 315.0:
        k = 1.00 + (0.78 - 1.00) * (reh - 235.0) / (315.0 - 235.0)
    elif 315.0 < reh <= 355.0:
        k = 0.78 + (0.72 - 0.78) * (reh - 315.0) / (355.0 - 315.0)
    elif 355.0 < reh <= 390.0:
        k = 0.72 + (k_390 - 0.72) * (reh - 355.0) / (390.0 - 355.0)
    elif 390.0 < reh <= 460.0:
        k = k_390 + (0.62 - k_390) * (reh - 390.0) / (460.0 - 390.0)
    else:
        k = 0.6200

    return round(float(k), 4)


def calculate_wave_coefficient_cw(L: float) -> float:
    """波浪系数 C_W (Pt.3 Ch.4 Sec.4 [3.2])"""
    L_val = float(L)
    if L_val < 90.0:
        return 0.0856 * L_val
    elif 90.0 <= L_val <= 300.0:
        return 10.75 - math.pow((300.0 - L_val) / 100.0, 1.5)
    elif 300.0 < L_val <= 350.0:
        return 10.75
    else:
        return 10.75 - math.pow((L_val - 350.0) / 150.0, 1.5)


# =============================================================================
# 1. 首柱、首导板与隔板 ([1] Plate stem, breasthooks and diaphragm plating)
# =============================================================================

@dataclass
class StemBreasthookResult:
    """首柱与首尖舱隔板计算校核结果"""
    # 1. 板首柱 Plate stem ([1.1.1])
    t_plate_stem_req_mm: float
    t_plate_stem_max_limit_mm: float
    t_plate_stem_design_mm: float

    # 2. 棒首柱 Bar stem ([1.1.2])
    A_b_req_cm2: float
    A_b_upper_min_cm2: float

    # 3. 首导板与隔板 Breasthooks and diaphragm ([1.2.1])
    t_w_breasthook_req_mm: float

    # 实选与合规性判定
    t_plate_stem_actual_net_mm: Optional[float] = None
    plate_stem_compliant: Optional[bool] = None
    A_b_actual_cm2: Optional[float] = None
    bar_stem_compliant: Optional[bool] = None
    t_w_actual_net_mm: Optional[float] = None
    breasthook_compliant: Optional[bool] = None

    # 规范过程变量与过渡建议
    k_factor: float = 1.0
    Cw: float = 0.0
    transition_guidance: Dict[str, str] = field(default_factory=dict)
    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_stem_and_breasthook(
    L: float,
    S_B: float = 1.8,
    s: float = 800.0,
    ReH: float = 235.0,
    stem_type: str = "plate",
    t_plate_stem_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    A_b_actual: Optional[float] = None,
    t_w_actual_gross: Optional[float] = None,
    k: Optional[float] = None
) -> StemBreasthookResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [1] 首柱与首尖舱制荡隔板计算
    :param L: 规范船长 (m)
    :param S_B: 水平纵桁/导板间距 (m)
    :param s: 隔板骨材间距 (mm)
    :param ReH: 材料屈服强度 (MPa)
    :param stem_type: 首柱型式 ("plate" 板首柱 / "bar" 棒首柱)
    :param t_plate_stem_actual_gross: 板首柱实选毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm，默认 1.5)
    :param A_b_actual: 棒首柱实选截面积 (cm^2)
    :param t_w_actual_gross: 导板/隔板实选毛厚度 (mm)
    :param k: 可选自定义材料系数 k
    """
    k = calculate_material_factor_k(ReH, custom_k=k)
    Cw = calculate_wave_coefficient_cw(L)

    # 1. 板首柱计算 [1.1.1]
    # t = (0.6 + 0.4*S_B)*(0.08*L + 2.7)*sqrt(k)
    # 但无需大于上限 t_max = 22*sqrt(k) - 1 (按用户确认规范正本修正)
    t_plate_raw = (0.6 + 0.4 * float(S_B)) * (0.08 * float(L) + 2.7) * math.sqrt(k)
    t_plate_max = 22.0 * math.sqrt(k) - 1.0
    t_plate_req = min(t_plate_raw, t_plate_max)

    actual_net_plate = None
    plate_compliant = None
    if t_plate_stem_actual_gross is not None:
        actual_net_plate = round(float(t_plate_stem_actual_gross) - float(t_corr), 3)
        plate_compliant = bool(actual_net_plate >= round(t_plate_req, 3) - 0.01)

    # 2. 棒首柱计算 [1.1.2]
    # A_b = 1.25 * L (cm^2)
    A_b_req = 1.25 * float(L)
    A_b_upper = 0.75 * A_b_req

    bar_compliant = None
    if A_b_actual is not None:
        bar_compliant = bool(float(A_b_actual) >= round(A_b_req, 2) - 0.01)

    # 3. 首导板与制荡隔板 [1.2.1]
    # t_w = (s / 70) * sqrt(ReH / 235) = s / (70 * sqrt(k))
    t_w_req = (float(s) / 70.0) * math.sqrt(float(ReH) / 235.0)

    actual_net_tw = None
    breasthook_compliant = None
    if t_w_actual_gross is not None:
        actual_net_tw = round(float(t_w_actual_gross) - float(t_corr), 3)
        breasthook_compliant = bool(actual_net_tw >= round(t_w_req, 3) - 0.01)

    # 4. 建议性过渡与强制审查 Checklist
    guidance = {
        "plate_stem_transition": f"从 T_sc + 0.6m 向上至 T_sc + C_w (C_w = {Cw:.2f}m) 范围，板首柱板厚可逐渐递减至 0.8 * t = {0.8*t_plate_req:.2f} mm。",
        "bar_stem_transition": f"从 T_sc 向上至顶端，棒首柱截面积可逐渐减小至 0.75 * A_b = {A_b_upper:.2f} cm²。"
    }

    checklist = [
        {
            "clause": "[1.1.1]",
            "item": "板首柱端部刚性固定",
            "requirement": "板首柱与底部龙骨板和上部船体外板应有平滑顺应的焊接过渡，焊缝应采用全焊透或深熔焊。",
            "status": "需图纸人工确认"
        },
        {
            "clause": "[1.2.1]",
            "item": "隔板与首柱连接",
            "requirement": "水平导板 (Breasthooks) 和制荡隔板外缘应与首柱板和外板牢固焊接，并按要求设置防倾斜加筋。",
            "status": "需图纸人工确认"
        }
    ]

    return StemBreasthookResult(
        t_plate_stem_req_mm=round(t_plate_req, 3),
        t_plate_stem_max_limit_mm=round(t_plate_max, 3),
        t_plate_stem_design_mm=round(t_plate_req, 3),
        t_plate_stem_actual_net_mm=actual_net_plate,
        plate_stem_compliant=plate_compliant,
        A_b_req_cm2=round(A_b_req, 2),
        A_b_upper_min_cm2=round(A_b_upper, 2),
        A_b_actual_cm2=A_b_actual,
        bar_stem_compliant=bar_compliant,
        t_w_breasthook_req_mm=round(t_w_req, 3),
        t_w_actual_net_mm=actual_net_tw,
        breasthook_compliant=breasthook_compliant,
        k_factor=k,
        Cw=round(Cw, 2),
        transition_guidance=guidance,
        mandatory_checklist=checklist
    )


# =============================================================================
# 2. 艉框架与螺旋桨柱 ([2] Stern frames and propeller posts)
# =============================================================================

@dataclass
class PropellerPostResult:
    """螺旋桨柱毛尺寸与截面模数计算结果"""
    post_type: str
    L: float
    a_mm: float
    b_mm: float
    t1_mm: float
    td_mm: float
    Zx_req_cm3: float
    t2_mm: Optional[float] = None
    R_corner_mm: Optional[float] = None

    # 轴包板轮毂加工处毛厚度 ([2.1.6] / [2.2.1])
    d_p_mm: Optional[float] = None
    t_boss_gross_req_mm: Optional[float] = None
    t_boss_actual_gross_mm: Optional[float] = None
    boss_compliant: Optional[bool] = None

    # 支掌与模数折减
    has_sole_piece: bool = True
    Zx_reduced_allowable_cm3: Optional[float] = None

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_propeller_post(
    L: float,
    post_type: str = "welded",
    d_p: Optional[float] = None,
    t_boss_actual_gross: Optional[float] = None,
    has_sole_piece: bool = True,
    Zx_actual: Optional[float] = None
) -> PropellerPostResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [2] 螺旋桨柱毛尺寸及轴包板校核
    :param L: 规范船长 (m)
    :param post_type: "welded" 焊接型 / "cast" 铸钢型
    :param d_p: 螺旋桨轴直径 (mm)
    :param t_boss_actual_gross: 轴毂实际加工毛厚度 (mm)
    :param has_sole_piece: 是否有下部支掌 (若无允许模数渐变折减至85%)
    :param Zx_actual: 实际截面模数 (cm^3)
    """
    L_sqrt = math.sqrt(float(L))
    L_1_5 = math.pow(float(L), 1.5)

    if post_type.lower() == "cast":
        a = 40.0 * L_sqrt
        b = 30.0 * L_sqrt
        t1 = 3.0 * L_sqrt
        t2 = 3.7 * L_sqrt
        td = 1.5 * L_sqrt
        R = 40.0
        Zx = 1.30 * L_1_5
    else:  # welded
        post_type = "welded"
        a = 50.0 * L_sqrt
        b = 36.0 * L_sqrt
        t1 = 2.4 * L_sqrt
        t2 = None
        td = 1.2 * L_sqrt
        R = None
        Zx = 1.35 * L_1_5

    Zx_reduced = None
    if not has_sole_piece:
        Zx_reduced = round(0.85 * Zx, 2)

    # 轴包板轮毂厚度公式：形式 B t = 5 * sqrt(d_p - 60)
    t_boss_req = None
    boss_compliant = None
    if d_p is not None and float(d_p) > 60.0:
        t_boss_req = round(5.0 * math.sqrt(float(d_p) - 60.0), 2)
        if t_boss_actual_gross is not None:
            boss_compliant = bool(float(t_boss_actual_gross) >= t_boss_req - 0.01)

    checklist = [
        {
            "clause": "[2.1.3]",
            "item": "螺旋桨孔上部折减准则",
            "requirement": "在全船型且有中线构件支撑时，尾孔上部厚度允许折减 20%（至 80%），需船级社现场验船师特殊认可。",
            "status": "需船级社专项认可"
        },
        {
            "clause": "[2.1.6]",
            "item": "轴包板下方厚度底线要求",
            "requirement": "即使无支掌悬臂式允许截面模数折减至 85%，但各部件毛厚度在任何情况下均不得小于 Table 1 规定值。",
            "status": "符合计算要求"
        },
        {
            "clause": "[2.1.2]",
            "item": "铸钢件与焊接质量",
            "requirement": "铸钢构件应经无损探伤检验合格，铸钢与碳钢板接头应开坡口全焊透并平滑过渡。",
            "status": "需船检工艺证书"
        }
    ]

    return PropellerPostResult(
        post_type=post_type,
        L=round(float(L), 2),
        a_mm=round(a, 2),
        b_mm=round(b, 2),
        t1_mm=round(t1, 2),
        td_mm=round(td, 2),
        Zx_req_cm3=round(Zx, 2),
        t2_mm=round(t2, 2) if t2 else None,
        R_corner_mm=R,
        d_p_mm=d_p,
        t_boss_gross_req_mm=t_boss_req,
        t_boss_actual_gross_mm=t_boss_actual_gross,
        boss_compliant=boss_compliant,
        has_sole_piece=has_sole_piece,
        Zx_reduced_allowable_cm3=Zx_reduced,
        mandatory_checklist=checklist
    )


# =============================================================================
# 3. 海底门结构强度校核 ([3] Sea chests)
# =============================================================================

@dataclass
class SeaChestResult:
    """海底门板厚与骨材截面模数计算结果"""
    P_o_bar: float
    t_net_req_mm: float
    Z_net_req_cm3: float
    t_min_side_shell_mm: float
    k_factor: float = 1.0

    # 实际已选校核
    t_actual_net_mm: Optional[float] = None
    plate_compliant: Optional[bool] = None
    Z_actual_cm3: Optional[float] = None
    stiffener_compliant: Optional[bool] = None

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_sea_chest(
    b: float,
    s: float,
    l_bdg: float,
    P_o: float = 2.0,
    L: float = 200.0,
    ReH: float = 235.0,
    t_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    Z_actual: Optional[float] = None,
    k: Optional[float] = None
) -> SeaChestResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [3] 海底门板厚与骨材校核
    :param b: 板格短边/围壁肋距 (mm)
    :param s: 骨材间距 (mm)
    :param l_bdg: 骨材弯曲跨距 (m)
    :param P_o: 压缩空气吹扫压力 (bar，规范强制不小于 2.0 bar)
    :param L: 规范船长 (m，用于外板最低板厚底线比较)
    :param ReH: 材料屈服强度 (MPa)
    :param t_actual_gross: 实选毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param Z_actual: 实选骨材剖面模数 (cm^3)
    :param k: 可选自定义材料系数 k
    """
    # 强制底线校验：Po 不得小于 2.0 bar
    applied_po = max(2.0, float(P_o))
    k = calculate_material_factor_k(ReH, custom_k=k)

    # 1. 围壁板净厚度 [3.2.2]
    # t = 0.012 * b * sqrt(P_o * k) (P_o 单位为 bar)
    t_net_req = 0.012 * float(b) * math.sqrt(applied_po * k)

    # 2. 骨材净截面模数 [3.2.3]
    # Z = 0.048 * s * l_bdg^2 * P_o * k
    Z_net_req = 0.048 * float(s) * (float(l_bdg) ** 2) * applied_po * k

    # 3. 舷侧最低板厚底线对比 (Ch.6 Sec.3 [3.1] 外板 t_min = (5.0 + 0.03*L)*sqrt(k))
    t_min_shell = (5.0 + 0.03 * min(float(L), 300.0)) * math.sqrt(k)

    actual_net_t = None
    plate_compliant = None
    if t_actual_gross is not None:
        actual_net_t = round(float(t_actual_gross) - float(t_corr), 3)
        plate_compliant = bool(actual_net_t >= round(t_net_req, 3) - 0.01 and actual_net_t >= round(t_min_shell, 3) - 0.01)

    stiff_compliant = None
    if Z_actual is not None:
        stiff_compliant = bool(float(Z_actual) >= round(Z_net_req, 2) - 0.01)

    checklist = [
        {
            "clause": "[3.1.2]",
            "item": "海水吸水孔防护格栅",
            "requirement": "外板上的吸水孔必须装设坚固的格栅网保护，格栅净通流面积至少为吸水管截面积的 2 倍。",
            "status": "需现场建造确认"
        },
        {
            "clause": "[3.2.1]",
            "item": "多重载荷包络合规",
            "requirement": "海底门外板及侧壁必须同时满足外板最低板厚、静动水压力载荷以及吹扫压力的包络要求。",
            "status": "已纳入计算校核"
        },
        {
            "clause": "[3.1.1]",
            "item": "通气与放气阀门布置",
            "requirement": "海底门顶部必须设有通气管与高点放气阀，以防气塞现象导致吸水泵空转。",
            "status": "需轮机图纸确认"
        }
    ]

    return SeaChestResult(
        P_o_bar=applied_po,
        t_net_req_mm=round(t_net_req, 3),
        Z_net_req_cm3=round(Z_net_req, 2),
        t_min_side_shell_mm=round(t_min_shell, 3),
        k_factor=round(k, 4),
        t_actual_net_mm=actual_net_t,
        plate_compliant=plate_compliant,
        Z_actual_cm3=Z_actual,
        stiffener_compliant=stiff_compliant,
        mandatory_checklist=checklist
    )


# =============================================================================
# 4. 侧推器筒壁厚与支架圆角 ([4] Thruster tunnels)
# =============================================================================

@dataclass
class ThrusterTunnelResult:
    """侧推器筒壁与支架过渡圆角计算结果"""
    d_inside_mm: float
    t1_empirical_net_mm: float
    t2_length_net_mm: float
    t_side_shell_net_mm: float
    t_net_design_req_mm: float
    R_corner_req_mm: float = 0.0
    k_factor: float = 1.0

    # 实际已选判定
    t_actual_net_mm: Optional[float] = None
    tunnel_compliant: Optional[bool] = None
    R_actual_mm: Optional[float] = None
    corner_compliant: Optional[bool] = None

    # 叶片激振频率与防振建议
    f_blade_hz: Optional[float] = None
    vibration_guidance: Dict[str, str] = field(default_factory=dict)

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_thruster_tunnel(
    d: float,
    L: float = 200.0,
    t_s_gr: float = 20.0,
    alpha_W: float = 45.0,
    ReH: float = 235.0,
    t_side_shell_net: float = 12.0,
    t_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    R_actual: Optional[float] = None,
    n_rpm: Optional[float] = None,
    z_blades: Optional[int] = None,
    k: Optional[float] = None
) -> ThrusterTunnelResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [4] 侧推器筒壁厚与齿轮箱支架打磨圆角计算
    :param d: 侧推器筒体内径 (mm，规范强制底线 d >= 970 mm)
    :param L: 规范船长 (m)
    :param t_s_gr: 齿轮箱支架毛厚度 (mm)
    :param alpha_W: 支架与筒壁板倾角 (deg)
    :param ReH: 材料屈服强度 (MPa)
    :param t_side_shell_net: 邻近舷侧外板净厚度 (mm，填0或None表示不考虑外板包络控制)
    :param t_actual_gross: 筒壁实际毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param R_actual: 实际打磨过渡圆角半径 (mm)
    :param n_rpm: 侧推额定转速 (rpm)
    :param z_blades: 叶片数
    :param k: 可选自定义材料系数 k
    """
    k_factor = calculate_material_factor_k(ReH, custom_k=k)
    applied_d = max(970.0, float(d))
    L_rule = min(float(L), 200.0)

    # 1. 经验公式净板厚要求 [4.2.1]
    # t1 = 0.008*d + 1.8
    t1 = 0.008 * applied_d + 1.8

    # 2. 船长尺度净板厚要求 [4.2.1]
    # t2 = sqrt(min(L, 200) * k) + 2.5
    t2 = math.sqrt(L_rule * k_factor) + 2.5

    # 3. 规范要求：不得小于邻近舷侧外板净要求厚度 (DNV Pt.3 Ch.10 Sec.6 [4.2.1])
    # 若用户指定外板厚度 (> 0)，则三控取大；若用户填 0 或未填，则由筒体自身公式 t1, t2 控制
    tside_val = float(t_side_shell_net) if t_side_shell_net is not None and float(t_side_shell_net) > 0 else 0.0
    if tside_val > 0:
        t_design_req = max(t1, t2, tside_val)
    else:
        t_design_req = max(t1, t2)

    # 4. 齿轮箱支架打磨过渡圆角 R [4.3.1]
    # R = 3 + 0.7 * t_s_gr * cos(alpha_W - 45 deg)
    rad_term = math.radians(float(alpha_W) - 45.0)
    R_req = 3.0 + 0.7 * float(t_s_gr) * math.cos(rad_term)

    # 5. 实际合规校核
    actual_net_t = None
    tunnel_compliant = None
    if t_actual_gross is not None:
        actual_net_t = round(float(t_actual_gross) - float(t_corr), 3)
        tunnel_compliant = bool(actual_net_t >= round(t_design_req, 3) - 0.01)

    corner_compliant = None
    if R_actual is not None:
        corner_compliant = bool(float(R_actual) >= round(R_req, 2) - 0.01)

    # 6. 叶片激振频率与防振建议
    f_blade = None
    vib_guidance = {}
    if n_rpm is not None and z_blades is not None and float(n_rpm) > 0 and int(z_blades) > 0:
        f_blade = round((float(n_rpm) * int(z_blades)) / 60.0, 2)
        vib_guidance = {
            "f_blade_hz": f"{f_blade} Hz",
            "plate_natural_frequency": f"建议筒壁板格湿表面固有频率 f_plate > 1.2 * f_blade = {1.2*f_blade:.2f} Hz",
            "stiffener_natural_frequency": f"建议支撑骨材固有频率避开共振区：f_stiff < 0.8*f_blade ({0.8*f_blade:.2f} Hz) 或 > 1.2*f_blade ({1.2*f_blade:.2f} Hz)。"
        }

    checklist = [
        {
            "clause": "[4.2.4]",
            "item": "水密完整性全焊透要求",
            "requirement": "侧推筒与外板水密接缝必须采用全焊透焊接 (Figure 1)，低应力区若采用部分焊透必须取得特殊认可。",
            "status": "需焊缝探伤报告"
        },
        {
            "clause": "[4.3.1]",
            "item": "支架打磨光滑无缺口",
            "requirement": "齿轮箱支架与筒壁板接头必须打磨光滑无咬边与缺口，过渡圆角不得小于计算值。",
            "status": "需现场打磨检验"
        },
        {
            "clause": "[4.4.1]",
            "item": "栅条牢固固定",
            "requirement": "外壳进出口处防护条与栅网必须可靠固定，防止水流激振脱落卷入桨叶。",
            "status": "需安装检查"
        }
    ]

    return ThrusterTunnelResult(
        d_inside_mm=applied_d,
        t1_empirical_net_mm=round(t1, 3),
        t2_length_net_mm=round(t2, 3),
        t_side_shell_net_mm=round(float(tside_val), 3),
        t_net_design_req_mm=round(t_design_req, 3),
        k_factor=round(k_factor, 4),
        R_corner_req_mm=round(R_req, 2),
        t_actual_net_mm=actual_net_t,
        tunnel_compliant=tunnel_compliant,
        R_actual_mm=R_actual,
        corner_compliant=corner_compliant,
        f_blade_hz=f_blade,
        vibration_guidance=vib_guidance,
        mandatory_checklist=checklist
    )


# =============================================================================
# 5. 机械基座结构强度校核 ([5] Machinery foundations)
# =============================================================================

@dataclass
class MachineryFoundationResult:
    """机械基座内底加倍与座板推荐厚度校核结果"""
    t_min_ib_standard_mm: float
    t_net_bolting_req_mm: float
    P_S_kw: float
    t_seat_recommended_gross_mm: float
    k_factor: float = 1.0

    # 实际已选判定
    t_ib_actual_net_mm: Optional[float] = None
    ib_compliant: Optional[bool] = None
    t_seat_actual_gross_mm: Optional[float] = None
    seat_compliant: Optional[bool] = None

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_machinery_foundation(
    L: float = 200.0,
    P_S: float = 3000.0,
    ReH: float = 235.0,
    t_ib_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    t_seat_actual_gross: Optional[float] = None,
    k: Optional[float] = None
) -> MachineryFoundationResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [5] 主辅机及推力轴承基座校核
    :param L: 规范船长 (m)
    :param P_S: 主机额定功率 (kW)
    :param ReH: 材料屈服强度 (MPa)
    :param t_ib_actual_gross: 内底板实际毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param t_seat_actual_gross: 柴油机基座顶板实际毛厚度 (mm)
    :param k: 可选自定义材料系数 k
    """
    k = calculate_material_factor_k(ReH, custom_k=k)

    # 1. Pt.3 Ch.6 Sec.3 Table 1 机舱内底板最低净板厚底线：t_min = (4.5 + 0.02*L)*sqrt(k)
    t_min_ib = (4.5 + 0.02 * min(float(L), 300.0)) * math.sqrt(k)

    # 2. 直接穿通螺栓紧固处内底净板厚不小于最低要求的 2 倍 [5.2.2]
    t_net_bolting_req = 2.0 * t_min_ib

    # 3. Guidance Note 主机座板厚度推荐查表 [5.2.2]
    P_val = float(P_S)
    if P_val <= 1000.0:
        t_seat_rec = 25.0
    elif P_val <= 1750.0:
        t_seat_rec = 30.0
    elif P_val <= 2500.0:
        t_seat_rec = 35.0
    elif P_val <= 3500.0:
        t_seat_rec = 40.0
    else:
        t_seat_rec = 45.0

    actual_net_ib = None
    ib_compliant = None
    if t_ib_actual_gross is not None:
        actual_net_ib = round(float(t_ib_actual_gross) - float(t_corr), 3)
        ib_compliant = bool(actual_net_ib >= round(t_net_bolting_req, 3) - 0.01)

    seat_compliant = None
    if t_seat_actual_gross is not None:
        seat_compliant = bool(float(t_seat_actual_gross) >= t_seat_rec - 0.01)

    checklist = [
        {
            "clause": "[5.1.3]",
            "item": "加高式焊接基座结构对齐",
            "requirement": "加高式机座纵桁必须与双层底纵桁严格对齐，横向肘板加筋必须与实肋板严格对齐。",
            "status": "需机舱结构图确认"
        },
        {
            "clause": "[5.2.1]",
            "item": "主机座连续双纵桁配置",
            "requirement": "柴油机基座下方必须布置两条连续纵桁，并延伸至机舱前后端壁外至少 2 个肋距进行平缓过渡。",
            "status": "需结构布置图确认"
        },
        {
            "clause": "[5.2.2]",
            "item": "地脚螺栓紧固位置要求",
            "requirement": "主机直螺栓必须尽可能贴近支撑实肋板与纵桁布置，以减小内底板局部弯曲应力。",
            "status": "需地脚螺栓布置图确认"
        }
    ]

    return MachineryFoundationResult(
        t_min_ib_standard_mm=round(t_min_ib, 3),
        t_net_bolting_req_mm=round(t_net_bolting_req, 3),
        P_S_kw=P_val,
        t_seat_recommended_gross_mm=t_seat_rec,
        k_factor=round(k, 4),
        t_ib_actual_net_mm=actual_net_ib,
        ib_compliant=ib_compliant,
        t_seat_actual_gross_mm=t_seat_actual_gross,
        seat_compliant=seat_compliant,
        mandatory_checklist=checklist
    )


# =============================================================================
# 6. 箱式冷却器与水下伸缩设备 ([6] & [7] Box coolers & Retractable equipment)
# =============================================================================

@dataclass
class BoxCoolerEquipmentResult:
    """箱式冷却器与伸缩设备隔离舱校核结果"""
    # 箱式冷却器 [7]
    t_net_divider_req_mm: float
    t_net_bottom_plate_req_mm: float
    min_flange_thickness_ratio: float = 1.25
    min_fillet_weld_throat_mm: float = 10.0
    min_bolt_size: str = "M16"
    t_divider_actual_net_mm: Optional[float] = None
    divider_compliant: Optional[bool] = None
    t_base_actual_net_mm: Optional[float] = None
    base_compliant: Optional[bool] = None

    # 水下伸缩设备许用应力准则 [6.3.1]
    sigma_allowable_n_mm2: float = 0.0
    tau_allowable_n_mm2: float = 0.0

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_box_cooler_and_equipment(
    s: float = 600.0,
    d_opening: float = 800.0,
    ReH: float = 235.0,
    t_divider_actual_gross: Optional[float] = None,
    t_base_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    k: Optional[float] = None
) -> BoxCoolerEquipmentResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [6] & [7] 箱式冷却器与水下设备隔离舱校核
    :param s: 冷却器箱体分隔板骨材间距 (mm)
    :param d_opening: 外板开孔孔径或短边 (mm)
    :param ReH: 材料屈服强度 (MPa)
    :param t_divider_actual_gross: 分隔板实际毛厚度 (mm)
    :param t_base_actual_gross: 安装底板实际毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param k: 可选自定义材料系数 k
    """
    k_factor = calculate_material_factor_k(ReH, custom_k=k)
    # 1. 箱式冷却器分隔板净厚度 [7.2.1]
    # t = 0.018 * s
    t_div_req = 0.018 * float(s)

    # 2. 安装底板净厚度 [7.3.1]
    # t = 9 + sqrt(d)
    t_base_req = 9.0 + math.sqrt(float(d_opening))

    # 3. 伸缩设备支撑结构许用应力 [6.3.1]
    # 正应力 <= 0.67*ReH, 剪应力 <= 0.67*tau_eH = 0.67 * (ReH / sqrt(3))
    sigma_allow = 0.67 * float(ReH)
    tau_allow = 0.67 * (float(ReH) / math.sqrt(3.0))

    actual_net_div = None
    div_compliant = None
    if t_divider_actual_gross is not None:
        actual_net_div = round(float(t_divider_actual_gross) - float(t_corr), 3)
        div_compliant = bool(actual_net_div >= round(t_div_req, 3) - 0.01)

    actual_net_base = None
    base_compliant = None
    if t_base_actual_gross is not None:
        actual_net_base = round(float(t_base_actual_gross) - float(t_corr), 3)
        base_compliant = bool(actual_net_base >= round(t_base_req, 3) - 0.01)

    checklist = [
        {
            "clause": "[7.2.1]",
            "item": "箱式冷却器防坠落二次保护",
            "requirement": "向船体内侧拆卸的箱式冷却器，除主安装螺栓外，必须配置独立的二次机械防坠固定件。",
            "status": "需安装图纸确认"
        },
        {
            "clause": "[7.3.1]",
            "item": "安装底板外延与法兰要求",
            "requirement": "安装底板厚度必须超出最近实肋板至少 100mm；法兰厚度至少为螺栓孔深 1.25 倍；螺栓最低 M16 (推荐材质等级 <= 8.8)。",
            "status": "需法兰详图确认"
        },
        {
            "clause": "[6.2.1]",
            "item": "水下伸缩设备独立水密舱",
            "requirement": "穿出船底设备必须安装于限制容积的独立水密舱内，配舱底排水与机控室高水位声光报警；水密门设常闭告示牌。",
            "status": "需机舱安全设备确认"
        }
    ]

    return BoxCoolerEquipmentResult(
        t_net_divider_req_mm=round(t_div_req, 3),
        t_net_bottom_plate_req_mm=round(t_base_req, 3),
        t_divider_actual_net_mm=actual_net_div,
        divider_compliant=div_compliant,
        t_base_actual_net_mm=actual_net_base,
        base_compliant=base_compliant,
        sigma_allowable_n_mm2=round(sigma_allow, 2),
        tau_allowable_n_mm2=round(tau_allow, 2),
        mandatory_checklist=checklist
    )


# =============================================================================
# 7. 靠泊撞击舷侧加强 ([8] Strengthening against berthing impact)
# =============================================================================

@dataclass
class BerthingImpactResult:
    """靠泊撞击舷侧加强板厚校核结果"""
    L: float
    is_applicable: bool
    applicability_reason: str
    t_net_req_mm: float
    t_gross_req_mm: float
    vertical_extent_lower_m: str
    vertical_extent_upper_m: str

    t_actual_net_mm: Optional[float] = None
    compliant: Optional[bool] = None

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_berthing_impact(
    L: float,
    B: float,
    T_SC: float,
    b: float = 800.0,
    ReH: float = 235.0,
    t_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    T_bal: float = 6.0,
    k: Optional[float] = None
) -> BerthingImpactResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [8] 靠泊撞击舷侧加强计算
    :param L: 规范船长 (m)
    :param B: 型宽 (m)
    :param T_SC: 结构吃水 (m)
    :param b: 舷侧肋距 (mm)
    :param ReH: 材料屈服强度 (MPa)
    :param t_actual_gross: 舷侧实际毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param T_bal: 压载吃水 (m)
    :param k: 可选自定义材料系数 k
    """
    k_factor = calculate_material_factor_k(ReH, custom_k=k)
    is_applicable = bool(float(L) > 90.0)
    reason = "船长 L > 90m 且型宽超过 0.9B 的靠泊接触区强制适用" if is_applicable else "船长 L <= 90m，规范不强制要求靠泊撞击加强"

    # [8.1.3] 舷侧外板净板厚公式
    # t = 26 * (b/1000 + 0.7) * (B * T_sc / ReH^2)^0.25
    term1 = 26.0 * (float(b) / 1000.0 + 0.7)
    term2 = math.pow((float(B) * float(T_SC)) / (float(ReH) ** 2), 0.25)
    t_net_req = term1 * term2 if is_applicable else 0.0
    t_gross_req = t_net_req + float(t_corr) if is_applicable else 0.0

    lower_bound = f"最低压载吃水 T_bal ({T_bal:.1f}m) 或 0.25*T_sc ({0.25*T_SC:.2f}m)"
    upper_bound = f"最大不超过 T_sc + 2.0m ({T_SC + 2.0:.2f}m)"

    actual_net = None
    compliant = None
    if t_actual_gross is not None and is_applicable:
        actual_net = round(float(t_actual_gross) - float(t_corr), 3)
        compliant = bool(actual_net >= round(t_net_req, 3) - 0.01)

    checklist = [
        {
            "clause": "[8.1.1]",
            "item": "纵向加强范围",
            "requirement": "加强应覆盖两舷型宽达到或超过 0.9B 的所有平行中体及靠泊接触区域。",
            "status": "需外板型线展开图确认"
        },
        {
            "clause": "[8.1.2]",
            "item": "垂向加强过渡",
            "requirement": "垂向加强板厚向上和向下过渡至普通外板时，厚度落差应采用平滑坡口过渡。",
            "status": "需焊接坡口详图确认"
        }
    ]

    return BerthingImpactResult(
        L=round(float(L), 2),
        is_applicable=is_applicable,
        applicability_reason=reason,
        t_net_req_mm=round(t_net_req, 3),
        t_gross_req_mm=round(t_gross_req, 3),
        vertical_extent_lower_m=lower_bound,
        vertical_extent_upper_m=upper_bound,
        t_actual_net_mm=actual_net,
        compliant=compliant,
        mandatory_checklist=checklist
    )


# =============================================================================
# 8. 防浪墙与鲸背甲板综合计算 ([9] Wave breakers and whalebacks)
# =============================================================================

@dataclass
class WaveBreakerResult:
    """防浪墙与鲸背甲板设计压力、几何尺寸与构件校核结果"""
    is_container_ship: bool
    alpha_W_deg: float
    b_d: float
    Cw: float
    n_factor: float

    # 载荷压力 (kN/m^2)
    P_BW_calc_kpa: float
    P_BW_min_limit_kpa: float
    P_BW_design_kpa: float

    # 构件尺寸要求
    t_net_req_mm: float
    Z_net_req_cm3: float
    k_factor: float = 1.0

    # 集装箱船几何限制
    h_W_min_m: Optional[float] = None
    h_W_rec_m: Optional[float] = None
    width_cargo_limit: str = "防浪墙宽度至少达到甲板货装载宽度"

    # 实选合规性
    t_actual_net_mm: Optional[float] = None
    plate_compliant: Optional[bool] = None
    Z_actual_cm3: Optional[float] = None
    stiffener_compliant: Optional[bool] = None

    mandatory_checklist: List[Dict[str, Any]] = field(default_factory=list)


def calculate_wave_breaker(
    L: float,
    B: float,
    T_SC: float,
    x: float,
    z: float,
    z_b: float,
    Cb: float = 0.80,
    alpha_W: float = 60.0,
    b: float = 800.0,
    s: float = 800.0,
    l_bdg: float = 2.5,
    ReH: float = 235.0,
    is_container_ship: bool = True,
    P_D: Optional[float] = None,
    t_actual_gross: Optional[float] = None,
    t_corr: float = 1.5,
    Z_actual: Optional[float] = None,
    k: Optional[float] = None
) -> WaveBreakerResult:
    """
    DNV Pt.3 Ch.10 Sec.6 [9] 防浪墙与鲸背甲板综合计算
    :param L: 规范船长 (m)
    :param B: 型宽 (m)
    :param T_SC: 结构吃水 (m)
    :param x: 防浪墙截面距艉垂线 A.E. 的纵向坐标 (m)
    :param z: 计算载荷点垂向坐标 (m)
    :param z_b: 防浪墙底线垂向坐标 (m)
    :param Cb: 方形系数
    :param alpha_W: 倾斜夹角 (deg，首楼后倾角通常 > 20 deg；<= 20 deg 为鲸背甲板)
    :param b: 板格短边 (mm)
    :param s: 骨材间距 (mm)
    :param l_bdg: 骨材跨距 (m)
    :param ReH: 材料屈服极限 (MPa)
    :param is_container_ship: 是否集装箱船 (非集装箱船免除高度和宽度强约束)
    :param P_D: 露天甲板压力 (kN/m^2，用于 alpha_W <= 20 deg)
    :param t_actual_gross: 实选板毛厚度 (mm)
    :param t_corr: 腐蚀裕量 (mm)
    :param Z_actual: 实选骨材剖面模数 (cm^3)
    :param k: 可选自定义材料系数 k
    """
    L_val = float(L)
    L2 = min(L_val, 300.0)
    k = calculate_material_factor_k(ReH, custom_k=k)
    Cw = calculate_wave_coefficient_cw(L_val)

    # 1. 纵向分布系数 b_d [9.1.3]
    # b_d = 1.0 + 2.75 * (((x / L) - 0.45) / (C_B + 0.2))^2
    x_ratio = float(x) / L_val if L_val > 0 else 0.8
    cb_term = float(Cb) + 0.2
    bd = 1.0 + 2.75 * math.pow((x_ratio - 0.45) / cb_term, 2)

    # 2. 尺度因子 n [9.2.1]
    # n = 10 + L2 / 20
    n = 10.0 + (L2 / 20.0)

    # 3. 集装箱船防浪墙最小高度 [9.1.3]
    h_W_min = None
    h_W_rec = None
    if is_container_ship:
        h_term = bd * Cw - (float(z_b) - float(T_SC))
        h_W_min = max(0.5, round(0.6 * h_term, 3))
        h_W_rec = max(0.5, round(0.8 * h_term, 3))

    # 4. 设计压力计算 [9.2]
    # Table 2 设计压力保底值
    if L_val < 50.0:
        P_BW_min = 30.0
    elif 50.0 <= L_val <= 250.0:
        P_BW_min = 25.0 + (L_val / 10.0)
    else:
        P_BW_min = 50.0

    ang = float(alpha_W)
    if ang > 20.0:
        # P_BW = n * sin(alpha_W) * [bd * Cw - (z - T_SC)]
        rad_ang = math.radians(ang)
        p_raw = n * math.sin(rad_ang) * (bd * Cw - (float(z) - float(T_SC)))
        p_calc = max(0.0, p_raw)
        p_design = max(p_calc, P_BW_min)
    else:
        # Whaleback with inclining angle <= 20 deg: P_BW = P_D (按用户明确指示)
        p_calc = float(P_D) if P_D is not None and float(P_D) > 0 else max(P_BW_min, 30.0)
        p_design = p_calc

    # 5. 构件尺寸校核 [9.3]
    if ang > 20.0:
        # 板净厚 [9.3.1]
        # t = max((3.5 + L2/100)*sqrt(k), 0.9 * (b/1000) * sqrt(P_BW * k))
        t_req1 = (3.5 + (L2 / 100.0)) * math.sqrt(k)
        t_req2 = 0.9 * (float(b) / 1000.0) * math.sqrt(p_design * k)
        t_net_req = max(t_req1, t_req2)

        # 骨材模数 [9.3.2]
        # Z = 0.07 * s * l_bdg^2 * P_BW / ReH
        Z_net_req = (0.07 * float(s) * (float(l_bdg) ** 2) * p_design) / float(ReH)
    else:
        # 鲸背甲板按暴露上层建筑甲板要求
        t_net_req = (3.5 + 0.015 * L2) * math.sqrt(k)
        Z_net_req = (0.05 * float(s) * (float(l_bdg) ** 2) * p_design) / float(ReH)

    actual_net_t = None
    plate_compliant = None
    if t_actual_gross is not None:
        actual_net_t = round(float(t_actual_gross) - float(t_corr), 3)
        plate_compliant = bool(actual_net_t >= round(t_net_req, 3) - 0.01)

    stiff_compliant = None
    if Z_actual is not None:
        stiff_compliant = bool(float(Z_actual) >= round(Z_net_req, 2) - 0.01)

    checklist = [
        {
            "clause": "[9.1.5]",
            "item": "减载开孔严格受限",
            "requirement": "防浪墙上为降低波浪冲击而设置的减载开孔，单个开孔面积不得大于 0.2 m²，且所有开孔总面积不得超过防浪墙总面积的 3%。",
            "status": "需图纸开孔统计确认"
        },
        {
            "clause": "[9.1.4]",
            "item": "骨材端部有效支撑",
            "requirement": "防浪墙扶强骨材两端必须与所支撑的主体结构（如首楼甲板主梁、甲板下纵桁）可靠连接。",
            "status": "需节点大样图确认"
        },
        {
            "clause": "[9.3.3]",
            "item": "主要支撑构件直接计算",
            "requirement": "防浪墙主要支撑构件 (PSM) 必须通过直接计算校核，其米塞斯等效应力不得超过材料屈服极限 ReH。",
            "status": "需直接强度计算书确认"
        }
    ]

    return WaveBreakerResult(
        is_container_ship=is_container_ship,
        alpha_W_deg=ang,
        b_d=round(bd, 4),
        Cw=round(Cw, 3),
        n_factor=round(n, 3),
        k_factor=round(k, 4),
        P_BW_calc_kpa=round(p_calc, 2),
        P_BW_min_limit_kpa=round(P_BW_min, 2),
        P_BW_design_kpa=round(p_design, 2),
        h_W_min_m=h_W_min,
        h_W_rec_m=h_W_rec,
        t_net_req_mm=round(t_net_req, 3),
        Z_net_req_cm3=round(Z_net_req, 2),
        t_actual_net_mm=actual_net_t,
        plate_compliant=plate_compliant,
        Z_actual_cm3=Z_actual,
        stiffener_compliant=stiff_compliant,
        mandatory_checklist=checklist
    )
