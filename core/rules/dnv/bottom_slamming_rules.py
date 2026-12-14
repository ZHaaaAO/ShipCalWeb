"""
Bottom Slamming Rules Module (特殊规范要求 - 底部砰击载荷与构件尺寸校核核心算法)
=============================================================================
规范依据: DNV 规范及 bottom_slamming.docx
包含两大核心模块:
1. 底部砰击压力计算 (Design Bottom Slamming Pressure PSL):
   - 基础公式: PSL = (c1 * c2 / TF) * BB * (0.56 - L / 1250 - x / L)
   - 关键系数与约束:
     • c1 = L^(1/3) (L <= 150m), c1 = (225 - 0.5L)^(1/3) (L > 150m)
     • c2 = 1675 * (1 - 20 * TF / L)
     • x1 = [1.2 - CB^(1/3) - L / 2500] * L, x 不得小于 x1
     • BB: 基线上方 0.15 TF 高度处的船底宽度，BB 不得大于 min(1.35 TF, 0.55 * sqrt(L))
     • TF: 艏端设计底部砰击吃水 (正常压载 TF-f 或 空舱营运 TF-e)，当 CB > 0.75 时不得大于 1.15 * L^(1/3)
     • 压载舱满载扣减 (可选): 扣减 14 * h (kN/m²)
2. 构件尺寸与应力校核 (Scantling & Stress Assessment):
   - 外底板格 (Plating): Ppl = PSL, t = 0.0158 * ka * b * sqrt(Ppl / (Cd * ReH))
   - 底部骨材 (Stiffeners): Pst = 0.5 * PSL, tw 腹板剪力厚度与 Zpl 塑性模数
   - 双层底主要支撑构件 (PSM - 实肋板 Floors / 纵桁 Girders):
     • 适用范围: L > 90 m
     • PPSM = 0.4 * PSL, S = (l1 + l2) / 2
     • 腹板最小净厚度: tw = (sw / 100) * sqrt(ReH / 235) (mm)
     • 有效剪切面积: Ashr = (10 * fshr * PPSM * S * l_shr) / tau_eH (cm²), fshr = 0.5
     • 剖面模数 Zreq 与应力校核 (sigma <= ReH, tau <= tau_eH)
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
class BottomSlammingPressureResult:
    """底部砰击压力计算结果"""
    L: float                    # 船长 (m)
    T_F_input: float            # 用户输入的吃水 TF (m)
    T_F_applied: float          # 规范限制后实际采用的 TF (m)
    condition: str              # "normal_ballast" 或 "empty_ballast"
    C_B: float                  # 方形系数
    B_B_input: float            # 用户输入的底宽 BB (m)
    B_B_limit: float            # 规范允许的最大底宽 min(1.35 TF, 0.55 sqrt(L)) (m)
    B_B_applied: float          # 规范限制后实际采用的底宽 (m)
    x_input: float              # 用户输入的距艏端 F.E. 距离 (m)
    x_1: float                  # 平台期/最小计算位置 x1 (m)
    x_applied: float            # 规范实际采用的计算位置 max(x, x1) (m)
    x_aft_limit: float          # 砰击区尾界位置 (0.56 - L/1250) * L (m)
    in_slamming_region: bool    # 是否位于砰击影响区内
    c_1: float                  # 船长系数 c1
    c_2: float                  # 吃水深度系数 c2
    geo_factor: float           # 几何位置项 (0.56 - L/1250 - x/L)
    P_SL_raw: float             # 基础砰击压力 (kN/m²)
    has_ballast_reduction: bool # 是否考虑压载水扣减
    h_ballast: float            # 压载舱高度 (m)
    P_reduction: float          # 扣减压力 14 * h (kN/m²)
    P_SL: float                 # 最终设计底部砰击压力 (kN/m²)
    warnings: List[str] = field(default_factory=list)  # 约束与告警信息
    notes: str = ""             # 计算说明


@dataclass
class BottomPlatingScantlingResult:
    """外底板格厚度计算结果"""
    P_SL: float                 # 底部砰击设计压力 (kN/m²)
    P_pl: float                 # 板格计算压力 Ppl = PSL (kN/m²)
    b: float                    # 短边跨距 (mm)
    a: float                    # 长边跨距 (mm)
    k_a1: float                 # 长宽比常数 (平板 1.1)
    k_a2: float                 # 长宽比修正 clamp(b/a, 0.4, 1.0)
    k_a: float                  # 综合系数 ka = (ka1 - 0.25*ka2)^2
    C_d: float                  # 容许系数 (1.5)
    R_eH: float                 # 屈服强度 (N/mm²)
    t_net: float                # 最小净板厚 (mm)
    t_corr: float               # 腐蚀裕量 (mm)
    t_gross_req: float          # 最小毛板厚要求 (mm)
    t_provided_gross: Optional[float] = None  # 实际毛板厚 (mm)
    t_provided_net: Optional[float] = None    # 实际净板厚 (mm)
    ratio: Optional[float] = None             # 裕量比
    is_compliant: Optional[bool] = None       # 是否合格
    notes: str = ""


@dataclass
class BottomStiffenerScantlingResult:
    """底部长骨材校核结果"""
    P_SL: float                 # 底部砰击设计压力 (kN/m²)
    P_st: float                 # 骨材设计压力 Pst = 0.5 * PSL (kN/m²)
    s: float                    # 骨材间距 (m)
    l_bdg: float                # 有效弯曲跨长 (m)
    l_shr: float                # 有效剪切跨长 (m)
    d_shr: float                # 有效剪切高度 (mm)
    h_w: float                  # 腹板高度 (mm)
    t_p: float                  # 附连带板净厚度 (mm)
    f_pl: float                 # 塑性弯矩系数 (默认 16.0)
    f_shr: float                # 剪力系数 (默认 0.7)
    n_s: float                  # 支撑形式系数 (默认 2.0)
    R_eH: float                 # 材料屈服强度 (N/mm²)
    tau_eH: float               # 剪切屈服强度 ReH / sqrt(3) (N/mm²)
    t_w_req: float              # 腹板最小净厚度 (mm)
    Z_pl_bend: float            # 弯矩贡献项 (cm³)
    Z_pl_shear_add: float       # 剪力附加项 (cm³)
    Z_pl_req: float             # 总要求塑性模数 (cm³)
    t_wa: Optional[float] = None     # 实际腹板净厚 (mm)
    Z_pl_act: Optional[float] = None # 实际塑性模数 (cm³)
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
class BottomPSMScantlingResult:
    """双层底主要支撑构件 (实肋板/纵桁) 校核结果"""
    L: float                    # 船长 (m)
    L_applies: bool             # 是否满足 L > 90m 适用范围
    P_SL: float                 # 底部砰击设计压力 (kN/m²)
    P_PSM: float                # PSM 设计压力 PPSM = 0.4 * PSL (kN/m²)
    l_1: float                  # 相邻跨距 1 (m)
    l_2: float                  # 相邻跨距 2 (m)
    S: float                    # 构件间距 S = (l1 + l2) / 2 (m)
    l_bdg: float                # 弯曲跨长 (m)
    l_shr: float                # 剪切跨长 (m)
    s_w: float                  # 腹板加强筋间距 (mm)
    f_bdg: float                # 弯矩系数 (>= 10.0, 默认 12.0)
    f_shr: float                # 剪力系数 (规范明确 0.5)
    R_eH: float                 # 材料屈服强度 (N/mm²)
    tau_eH: float               # 剪切屈服强度 (N/mm²)
    t_w_min: float              # 腹板最小净厚度 tw = (sw / 100) * sqrt(ReH / 235) (mm)
    A_shr_req: float            # 要求剪切面积 Ashr = (10 * fshr * PPSM * S * l_shr) / tau_eH (cm²)
    Z_req: float                # 要求剖面模数 (cm³)
    t_w_act: Optional[float] = None     # 实际腹板净厚 (mm)
    A_shr_off: Optional[float] = None   # 实际剪切面积 (cm²)
    Z_off: Optional[float] = None       # 实际剖面模数 (cm³)
    sigma_act: Optional[float] = None   # 正应力 (N/mm²)
    sigma_perm: Optional[float] = None  # 许用正应力 (N/mm²)
    tau_act: Optional[float] = None     # 剪应力 (N/mm²)
    tau_perm: Optional[float] = None    # 许用剪应力 (N/mm²)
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
# 1. 底部砰击压力计算核心算法 (Bottom Slamming Pressure Calculation)
# ============================================================================

def calculate_bottom_slamming_pressure(
    L: float,
    T_F: float,
    B_B: float,
    x: float,
    C_B: float = 0.80,
    condition: str = "normal_ballast",
    has_ballast_reduction: bool = False,
    h_ballast: float = 0.0
) -> BottomSlammingPressureResult:
    """
    根据 DNV 规范 (bottom_slamming.docx 第 2 节) 计算设计底部砰击压力 PSL。

    公式:
        PSL = (c1 * c2 / TF) * BB * (0.56 - L / 1250 - x / L)   (kN/m²)

    参数:
        L: 船长 (m)
        T_F: 艏端设计底部砰击吃水 (m)
        B_B: 在基线上方 0.15 TF 高度处测得的底宽 (m)
        x: 距艏端 F.E. 的纵向距离 (m)
        C_B: 方形系数 (Block coefficient)
        condition: 工况描述 ("normal_ballast" 为 TF-f, "empty_ballast" 为 TF-e)
        has_ballast_reduction: 是否扣减压载水压力
        h_ballast: 压载舱高度 (m)

    返回:
        BottomSlammingPressureResult 数据对象
    """
    if L <= 0:
        raise ValueError("船长 L 必须大于 0！")
    if T_F <= 0:
        raise ValueError("吃水 TF 必须大于 0！")
    if B_B <= 0:
        raise ValueError("底宽 BB 必须大于 0！")
    if C_B <= 0:
        raise ValueError("方形系数 CB 必须大于 0！")

    warnings: List[str] = []

    # 1. 船长系数 c1
    if L <= 150.0:
        c_1 = L ** (1.0 / 3.0)
    else:
        term = max(0.0, 225.0 - 0.5 * L)
        c_1 = term ** (1.0 / 3.0)

    # 2. 吃水约束判断 (TF Limit for CB > 0.75)
    T_F_applied = T_F
    if C_B > 0.75:
        tf_max = 1.15 * (L ** (1.0 / 3.0))
        if T_F > tf_max:
            warnings.append(
                f"当 CB={C_B:.3f} > 0.75 时，TF 不得大于 1.15*L^(1/3)={tf_max:.3f} m。"
                f"输入 TF={T_F:.3f} m 超限，规范计算中已自动按 {tf_max:.3f} m 计入。"
            )
            T_F_applied = tf_max

    # 3. 系数 c2 及吃水深度合理性判断 (TF < 0.05 L)
    depth_ratio = 20.0 * T_F_applied / L
    c_2 = 1675.0 * (1.0 - depth_ratio)

    if depth_ratio >= 1.0:
        warnings.append(
            f"吃水 TF={T_F_applied:.2f} m 偏大 (20*TF/L = {depth_ratio:.2f} >= 1.0，即 TF >= 0.05*L)。"
            f"根据规范原理，吃水过深时底部不会发生剧烈砰击脱空现象，系数 c2 <= 0，砰击压力为 0！"
        )
        c_2 = 0.0

    # 4. 底宽 BB 上限约束 (BB shall not be taken greater than min(1.35 TF, 0.55 sqrt(L)))
    b_limit_1 = 1.35 * T_F_applied
    b_limit_2 = 0.55 * math.sqrt(L)
    B_B_limit = min(b_limit_1, b_limit_2)

    if B_B > B_B_limit:
        warnings.append(
            f"底宽 BB={B_B:.2f} m 超过规范允许上限 min(1.35*TF={b_limit_1:.2f}, 0.55*√L={b_limit_2:.2f}) = {B_B_limit:.2f} m。"
            f"规范计算中已自动取上限值 {B_B_limit:.2f} m。"
        )
        B_B_applied = B_B_limit
    else:
        B_B_applied = B_B

    # 5. 纵向位置 x 与 x1 约束 (x need not to be taken smaller than x1)
    x_1 = (1.2 - (C_B ** (1.0 / 3.0)) - (L / 2500.0)) * L
    x_applied = max(x, x_1)
    if x < x_1:
        warnings.append(
            f"所考虑剖面距艏端距离 x={x:.2f} m 小于平台期边界 x1={x_1:.2f} m。"
            f"根据规范规定，计算中 x 无需取小于 x1，已自动取包络极大值位置 x1={x_1:.2f} m。"
        )

    # 6. 砰击影响区范围判断 (Aft Boundary: 0.56 - L/1250 - x/L > 0)
    x_aft_limit = (0.56 - (L / 1250.0)) * L
    geo_factor = 0.56 - (L / 1250.0) - (x_applied / L)

    if geo_factor <= 0 or x > x_aft_limit:
        in_slamming_region = False
        warnings.append(
            f"所选截面 x={x:.2f} m 已超出船底砰击影响区尾界 (x_aft = {x_aft_limit:.2f} m)。"
            f"此处不承受底部砰击载荷，设计砰击压力 PSL = 0 kN/m²。"
        )
        P_SL_raw = 0.0
    else:
        in_slamming_region = True
        P_SL_raw = (c_1 * c_2 / T_F_applied) * B_B_applied * geo_factor
        P_SL_raw = max(0.0, P_SL_raw)

    # 7. 压载舱满载扣减 (Sec. 2.1.2)
    P_reduction = 0.0
    if has_ballast_reduction and h_ballast > 0:
        P_reduction = 14.0 * h_ballast
        if condition == "empty_ballast":
            warnings.append("注意: 当前选择为『空舱工况 (TF-e)』，但勾选了压载舱满载扣减，请确认该舱室是否确实装满压载水。")

    P_SL = max(0.0, P_SL_raw - P_reduction)

    cond_name = "正常压载工况 (Normal Ballast, TF-f)" if condition == "normal_ballast" else "空舱营运工况 (Empty Ballast, TF-e)"
    notes = (
        f"船长 L={L:.1f} m, 吃水 TF={T_F_applied:.2f} m ({cond_name}), 方形系数 CB={C_B:.3f}; "
        f"底宽 BB={B_B_applied:.2f} m (限值={B_B_limit:.2f} m); "
        f"计算位置 x={x_applied:.2f} m (x1={x_1:.2f} m, 尾界={x_aft_limit:.2f} m); "
        f"c1={c_1:.3f}, c2={c_2:.2f}, 几何项={geo_factor:.4f}。"
    )

    return BottomSlammingPressureResult(
        L=L,
        T_F_input=T_F,
        T_F_applied=round(T_F_applied, 3),
        condition=condition,
        C_B=C_B,
        B_B_input=B_B,
        B_B_limit=round(B_B_limit, 3),
        B_B_applied=round(B_B_applied, 3),
        x_input=x,
        x_1=round(x_1, 3),
        x_applied=round(x_applied, 3),
        x_aft_limit=round(x_aft_limit, 3),
        in_slamming_region=in_slamming_region,
        c_1=round(c_1, 3),
        c_2=round(c_2, 2),
        geo_factor=round(geo_factor, 4),
        P_SL_raw=round(P_SL_raw, 2),
        has_ballast_reduction=has_ballast_reduction,
        h_ballast=h_ballast,
        P_reduction=round(P_reduction, 2),
        P_SL=round(P_SL, 2),
        warnings=warnings,
        notes=notes
    )


# ============================================================================
# 2. 外底板格校核算法 (Bottom Plating Scantling)
# ============================================================================

def calculate_bottom_plating_scantling(
    P_SL: float,
    b: float,
    a: float,
    R_eH: float = 235.0,
    C_d: float = 1.5,
    t_corr: float = 1.5,
    t_provided_gross: Optional[float] = None
) -> BottomPlatingScantlingResult:
    """
    根据 DNV 规范 (bottom_slamming.docx 第 3.1 节) 计算外底板格最小板厚。

    公式:
        Ppl = PSL
        ka1 = 1.1 (平板)
        ka2 = clamp(b / a, 0.4, 1.0)
        ka = (ka1 - 0.25 * ka2)^2
        t_net = 0.0158 * ka * b * sqrt(Ppl / (Cd * ReH))   (mm)
        t_gross = t_net + t_corr
    """
    if P_SL < 0:
        raise ValueError("抨击压力 PSL 必须大于等于 0！")
    if b <= 0 or a <= 0:
        raise ValueError("板格短边 b 与长边 a 必须大于 0！")
    if R_eH <= 0:
        raise ValueError("屈服强度 ReH 必须大于 0！")

    span_short = min(b, a)
    span_long = max(b, a)

    aspect_ratio = span_short / span_long
    k_a2 = max(0.4, min(1.0, aspect_ratio))
    k_a1 = 1.1  # 船底板为平板
    k_a = (k_a1 - 0.25 * k_a2) ** 2

    if C_d * R_eH > 0 and P_SL > 0:
        t_net = 0.0158 * k_a * span_short * math.sqrt(P_SL / (C_d * R_eH))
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
        f"外底板格: Ppl = PSL = {P_SL:.2f} kN/m², 短边 b={span_short:.0f} mm, 长边 a={span_long:.0f} mm; "
        f"ka={k_a:.4f}, ReH={R_eH:.0f} N/mm², Cd={C_d:.1f}; "
        f"最小净板厚 t_net={t_net:.3f} mm, 毛板厚要求 t_gross={t_gross_req:.3f} mm (tc={t_corr:.1f} mm)。"
    )

    return BottomPlatingScantlingResult(
        P_SL=P_SL,
        P_pl=P_SL,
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
# 3. 底部长骨材校核算法 (Bottom Stiffener Scantling)
# ============================================================================

def calculate_bottom_stiffener_scantling(
    P_SL: float,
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
) -> BottomStiffenerScantlingResult:
    """
    根据 DNV 规范 (bottom_slamming.docx 第 3.2 节 & Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5])
    计算底部骨材腹板厚度、要求塑性模数与实际截面净塑性模数推导校核。
    """
    if P_SL < 0 or s <= 0 or l_bdg <= 0 or l_shr <= 0 or d_shr <= 0:
        raise ValueError("输入尺寸与载荷必须大于 0！")

    P_st = 0.5 * P_SL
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
        f"底部骨材 [{profile_type}]: Pst = 0.5 * PSL = {P_st:.2f} kN/m², 间距 s={s:.2f} m, 跨长 l_bdg={l_bdg:.2f} m; "
        f"要求腹板 tw={t_w_req:.3f} mm, 要求塑性模数 Zpl={Z_pl_req:.2f} cm³ (弯曲={Z_pl_bend:.2f}, 剪力附加={Z_pl_shear_add:.2f}); "
        f"实际截面有效塑性模数 Z_pl_act={effective_Z_act:.2f} cm³ (腹板贡献={z_details.get('term_web', 0.0):.2f}, "
        f"面板贡献={z_details.get('term_flange', 0.0):.2f}, beta={z_details.get('beta', 0.5):.4f}, gamma={z_details.get('gamma', 1.0):.4f})。"
    )

    return BottomStiffenerScantlingResult(
        P_SL=P_SL,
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
# 4. 双层底主要支撑构件 PSM 校核 (实肋板 Floors / 纵桁 Girders)
# ============================================================================

def calculate_bottom_psm_scantling(
    L: float,
    P_SL: float,
    l_1: float,
    l_2: float,
    l_bdg: float,
    l_shr: float,
    s_w: float,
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
) -> BottomPSMScantlingResult:
    """
    根据 DNV 规范 (bottom_slamming.docx 第 3.3 节 & Pt.3 Ch.3 Sec.7 [1.4.6]) 计算实肋板与纵桁尺寸及应力。

    公式:
        适用范围: L > 90 m (Sec. 3.3.1)
        PPSM = 0.4 * PSL  (Sec. 3.3.2)
        S = (l1 + l2) / 2
        fshr = 0.5
        Ashr = (10 * fshr * PPSM * S * l_shr) / tau_eH   (cm²)  (Sec. 3.3.2)
        tw = (sw / 100) * sqrt(ReH / 235)                (mm)   (Sec. 3.3.3)
        Zreq = (1000 * PPSM * S * l_bdg^2) / (fbdg * ReH) (cm³)

    实际剪切面积 (DNV Pt.3 Ch.3 Sec.7 [1.4.6]):
        Ashr_0 = (hw + tf + tp) * tw * 10^-2  (cm²)
        当 phi_w < 75 deg 时: Ashr_off = Ashr_0 * sin(phi_w)
        当 phi_w >= 75 deg 时: Ashr_off = Ashr_0

    构件应力:
        sigma = (1000 * PPSM * S * l_bdg^2) / (fbdg * Zoff) <= ReH
        tau = (10 * fshr * PPSM * S * l_shr) / Ashr_off <= tau_eH
    """
    if P_SL < 0 or l_bdg <= 0 or l_shr <= 0 or s_w <= 0 or R_eH <= 0:
        raise ValueError("尺寸、材料强度及载荷参数必须大于 0！")

    L_applies = (L > 90.0)
    P_PSM = 0.4 * P_SL
    S = (l_1 + l_2) / 2.0
    f_bdg_applied = max(10.0, f_bdg)
    tau_eH = R_eH / math.sqrt(3.0)

    # 1. 腹板最小净厚度 tw (Sec. 3.3.3)
    t_w_min = (s_w / 100.0) * math.sqrt(R_eH / 235.0)

    # 2. 要求剪切面积 Ashr (Sec. 3.3.2, fshr = 0.5)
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
            b_p=b_p, phi_w_deg=phi_w_deg, l_1=l_1, l_2=l_2, l_bdg=l_bdg, b_panel=s_w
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
        f"双层底 PSM (实肋板/纵桁): PPSM = 0.4 * PSL = {P_PSM:.2f} kN/m², 间距 S={S:.2f} m; "
        f"适用范围: L={L:.1f} m ({'适用 L>90m' if L_applies else '注意: 规范规定适用于 L>90m'}); "
        f"要求腹板 tw_min={t_w_min:.2f} mm (sw={s_w:.0f} mm), 要求剪切面积 Ashr={A_shr_req:.2f} cm² (fshr={f_shr}), "
        f"要求模数 Zreq={Z_req:.1f} cm³。"
    )

    return BottomPSMScantlingResult(
        L=L,
        L_applies=L_applies,
        P_SL=P_SL,
        P_PSM=round(P_PSM, 2),
        l_1=l_1,
        l_2=l_2,
        S=round(S, 3),
        l_bdg=l_bdg,
        l_shr=l_shr,
        s_w=s_w,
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
