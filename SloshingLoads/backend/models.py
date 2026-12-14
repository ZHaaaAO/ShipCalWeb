# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Sloshing Loads & Scantling Assessment Module (SloshingLoads)
DNV-RU-SHIP Pt.3 Ch.10 Sec.4 Sloshing & Large Tank Impact
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# Tab 1: 液舱晃荡设计压力 (Sloshing Pressure, DNV Pt.3 Ch.10 Sec.4 [1] & [2])
# =============================================================================
class SloshingPressureInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    B: float = Field(32.0, description="船体型宽 B (m)", gt=0)
    GM: float = Field(2.50, description="初稳性高 GM (m)", ge=0)
    h_tk: float = Field(15.0, description="液舱总高度 h_tk (m)", gt=0)
    V_tk: float = Field(3500.0, description="液舱容积 V_tk (m³)", gt=0)
    tank_type: str = Field("conventional", description="液舱类型类别 (conventional: 常规液舱 Pmin=20 / small: 小型液舱 V<100m³ Pmin=12)")
    rho_L: float = Field(1.025, description="标准货油/压载密度 rho_L (t/m³)", gt=0)

    # 局部高密度液货校核 (Sec. 1.2.1)
    is_high_density: bool = Field(False, description="是否进行局部高密度液货校核 (High density rho_part)")
    rho_part: float = Field(1.25, description="局部高密度液货 rho_part (t/m³)", gt=0)
    f_cd: float = Field(1.0, description="联合设计概率系数 f_CD (0.88: 货油舱有限元结构评估 / 1.00: 其他所有情况)")

    # Table 1: 纵向晃荡防荡构件参数
    is_trans_wash: bool = Field(False, description="横舱壁密闭性质 (False: 水密横舱壁 / True: 防荡横舱壁)")
    n_WT: int = Field(0, description="防荡横舱壁数量 n_WT", ge=0)
    alpha_WT: float = Field(0.0, description="横舱壁有效折减系数 alpha_WT (0~1)", ge=0, le=1.0)
    n_wf: int = Field(0, description="强肋骨数量 n_wf", ge=0)
    alpha_wf: float = Field(0.0, description="强肋骨有效折减系数 alpha_wf (0~1)", ge=0, le=1.0)
    s_wf: float = Field(1.5, description="强肋骨距横舱壁距离 s_wf (m)", gt=0)

    # Table 2: 横向晃荡防荡构件参数
    is_long_wash: bool = Field(False, description="纵舱壁密闭性质 (False: 水密纵舱壁 / True: 防荡纵舱壁)")
    n_WL: int = Field(0, description="防荡纵舱壁数量 n_WL", ge=0)
    alpha_WL: float = Field(0.0, description="纵舱壁有效折减系数 alpha_WL (0~1)", ge=0, le=1.0)
    n_grd: int = Field(0, description="纵桁数量 n_grd", ge=0)
    alpha_grd: float = Field(0.0, description="纵桁有效折减系数 alpha_grd (0~1)", ge=0, le=1.0)
    s_grd: float = Field(1.5, description="纵桁距纵舱壁距离 s_grd (m)", gt=0)

    # 参考装载几何尺度
    l_tk: float = Field(20.0, description="参考舱长 l_tk (m)", gt=0)
    b_tk: float = Field(14.0, description="参考舱宽 b_tk (m)", gt=0)

    # 动态装载高度表格与最危险高度支持
    critical_h: Optional[float] = Field(None, description="最危险装载高度 h (m，批量计算中可选填，不填则自动扫描推算)")
    filling_heights: Optional[List[Dict[str, Any]]] = Field(None, description="装载高度剖面几何离散表格")


# =============================================================================
# Tab 2: 大型液舱冲击载荷与共振评估 (Large Tank Impact, DNV Pt.3 Ch.10 Sec.4 [2])
# =============================================================================
class LargeTankImpactInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    L_ship: float = Field(200.0, description="规范船长 L (m)", gt=0)
    B_ship: float = Field(32.0, description="船体型宽 B (m)", gt=0)
    D_ship: float = Field(19.0, description="型深 D (m)", gt=0)
    GM: float = Field(2.24, description="初稳性高 GM (m，默认按 0.07*B 估算)", ge=0)
    k_r: float = Field(0.39, description="横摇回转半径系数 k_r (规范推荐 0.39)", gt=0)
    T_roll: Optional[float] = Field(None, description="横摇固有周期 T_roll (s，空则按规范估算)")
    T_pitch: Optional[float] = Field(None, description="纵摇固有周期 T_pitch (s，空则按规范估算)")

    H_tk: float = Field(15.0, description="液舱设计高度 H_tk (m)", gt=0)
    l_slh: float = Field(28.0, description="晃荡有效长度 l_slh (m)", gt=0)
    b_slh: float = Field(19.0, description="晃荡有效宽度 b_slh (m)", gt=0)
    rho_liquid: float = Field(1.025, description="液体密度 rho (t/m³)", gt=0)
    h_fill_upper: float = Field(9.0, description="上部共振计算充盈高度 h_fill_upper (m)", gt=0)
    gamma_deg: float = Field(90.0, description="横壁倾角 gamma (deg)", ge=1, le=90)
    delta_deg: float = Field(90.0, description="纵壁倾角 delta (deg)", ge=1, le=90)
    k_m_l: float = Field(1.0, description="纵向结构放大系数 k_m_l", ge=0.5)
    k_m_t: float = Field(1.0, description="横向结构放大系数 k_m_t", ge=0.5)

    # 下部光滑壁舱冲击参数
    is_smooth_tank: bool = Field(True, description="是否为光滑平壁液舱 (Smooth Tank)")
    h_fill_lower: float = Field(3.5, description="下部冲击计算充盈高 h_fill_lower (m)", gt=0)
    z_panel: float = Field(2.0, description="评估板格垂向位置 z (m)", ge=0)
    theta_deg: float = Field(20.0, description="航向横倾角 theta (deg)", ge=0, le=45)
    phi_deg: float = Field(5.0, description="纵摇角 phi (deg)", ge=0, le=30)


# =============================================================================
# Tab 3: 晃荡与冲击外板/舱壁板格校核 (Sloshing & Impact Plating Scantling)
# =============================================================================
class SloshingPlatingInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    P_slh: float = Field(55.16, description="晃荡设计压力 P_slh (kN/m²)", ge=0)
    P_i: float = Field(400.0, description="冲击设计压力 P_i (kN/m²)", ge=0)
    check_impact: bool = Field(True, description="是否进行液体冲击载荷校核 (Sec. 3.2)")

    b: float = Field(800.0, description="板格短边/肋距 b (mm)", gt=0)
    a: float = Field(2400.0, description="板格长边/肋跨 a (mm)", gt=0)
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    t_corr: float = Field(2.0, description="腐蚀裕量 t_corr (mm)", ge=0)

    # Ca 系数设置 (Table 1)
    ca_type: str = Field("纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)", description="构件分类准则")
    beta_a: float = Field(0.90, description="Table 1 系数 beta_a")
    alpha_a: float = Field(0.50, description="Table 1 系数 alpha_a")
    ca_max: float = Field(0.80, description="Table 1 上限系数 Ca_max")
    sigma_hg: float = Field(0.0, description="船体梁正应力 sigma_hg (N/mm²)")

    # 实际提供尺寸
    t_act: float = Field(16.0, description="实际提供设计毛厚度 (mm)", gt=0)


# =============================================================================
# Tab 4: 晃荡与冲击骨材截面及防倾支撑校核 (Sloshing Stiffeners & PSM)
# =============================================================================
class SloshingStiffenerInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    # 设计压力
    P_slh: float = Field(55.16, description="骨材晃荡设计压力 P_slh (kN/m²)", ge=0)
    P_i: float = Field(400.0, description="液体冲击设计压力 P_i (kN/m²)", ge=0)
    P_trip: float = Field(55.16, description="防倾肘板晃荡压力 P_trip (kN/m²)", ge=0)
    check_impact: bool = Field(True, description="是否进行液体冲击载荷校核 (Sec. 3.2)")

    # 骨材布置几何
    s: float = Field(0.80, description="骨材布置间距 s (m)", gt=0)
    l_bdg: float = Field(2.50, description="弯曲有效跨度 l_bdg (m)", gt=0)
    l_shr: float = Field(2.40, description="剪切有效跨长 l_shr (m)", gt=0)
    d_shr: float = Field(350.0, description="腹板有效剪切深度 d_shr (mm)", gt=0)

    # 型材截面与系数
    profile_type: str = Field("bulb", description="型材截面类型 (bulb: 球扁钢 / t: 焊接T型 / angle: 角钢 / flat_bar: 扁钢)")
    fu_type: str = Field("扁钢/T型截面 (fu = 1.00)", description="非均匀载荷系数类型")
    fu: float = Field(1.00, description="非均匀截面系数 f_u (Table 3.1.2: 扁钢/T型=1.00, 球扁=1.03, 角钢=1.15)")
    support_type: str = Field("两端固定-水平/上端 (f_bdg=12, fm=2.00)", description="支承条件类型")
    f_bdg: float = Field(12.0, description="弯矩分布系数 f_bdg (Table 5)")
    f_m: float = Field(2.00, description="弯矩折减修正系数 f_m (Table 5)")

    # Cs 准则 (Table 4)
    cs_type: str = Field("固定端-控制包络 (Cs = min(Cs_max, βs-αs·σ/R))", description="Cs 准则工况")
    beta_s: float = Field(0.95, description="Table 4 系数 beta_s")
    alpha_s: float = Field(1.00, description="Table 4 系数 alpha_s")
    cs_max: float = Field(0.85, description="Table 4 上限系数 Cs_max")
    sigma_hg: float = Field(0.0, description="船体梁正应力 sigma_hg (N/mm²)")

    # 截面几何尺寸 (用于截面推导)
    h_w: float = Field(250.0, description="腹板高度 h_w (mm)", gt=0)
    tw_act: float = Field(15.0, description="实际腹板净厚度 tw_act (mm)", gt=0)
    b_f: float = Field(90.0, description="面板宽度 b_f (mm)")
    t_f: float = Field(12.0, description="面板净厚度 t_f (mm)")
    t_p: float = Field(14.0, description="附连带板净厚度 t_p (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板倾角 phi_w (deg)", ge=1, le=90)
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板")

    # 防倾肘板参数
    s_trip: float = Field(1.5, description="防倾肘板间距 s_trip (m)", gt=0)
    h_trip: float = Field(1.0, description="防倾肘板高度 h_trip (m)", gt=0)

    # 材料强度与实供尺寸
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    t_corr: float = Field(2.0, description="腐蚀裕量 t_corr (mm)", ge=0)
    Z_act: float = Field(320.0, description="实际提供剖面模数 Z_act (cm³)", gt=0)

    # 支撑桁材 PSM (Part B Girder，可选校核)
    check_girder: bool = Field(True, description="是否进行支撑桁材 PSM 校核")
    girder_type: str = Field("horizontal", description="桁材形式 (horizontal: 水平桁 / vertical: 垂直强框)")
    S_girder: float = Field(2.4, description="桁材间距 S_girder (m)", gt=0)
    lbdg_girder: float = Field(3.0, description="桁材跨距 lbdg_girder (m)", gt=0)
    lp_girder: float = Field(4.0, description="载荷有效长度 lp (m)", gt=0)
    bwidth_girder: float = Field(2.4, description="有效承载宽 b (m)", gt=0)
    lslh_partb: float = Field(28.0, description="舱长 l_slh (m)", gt=0)
    bslh_partb: float = Field(20.0, description="舱宽 b_slh (m)", gt=0)
    Z_act_girder: Optional[float] = Field(1500.0, description="现有局部桁材模数 Z_act (cm³)")


class DeriveZInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    profile_type: str = Field("bulb", description="型材类型 (bulb/flat_bar/T/angle)")
    h_w: float = Field(250.0, description="腹板高度 (mm)")
    t_w: Optional[float] = Field(None, description="腹板净厚度 (mm)")
    tw_act: Optional[float] = Field(None, description="腹板净厚度 (mm)")
    b_f: float = Field(90.0, description="面板宽度 (mm)")
    t_f: float = Field(12.0, description="面板净厚度 (mm)")
    t_p: float = Field(14.0, description="带板净厚度 (mm)")
    l_bdg: float = Field(2.5, description="有效弯曲跨距 (m)")
    phi_w_deg: float = Field(90.0, description="腹板夹角 (deg)")
    has_tripping_bracket: bool = Field(False, description="防倾肘板配置")


# =============================================================================
# 导出与报表模型
# =============================================================================
class DocxExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识 (pressure / large_tank / plating / stiffener)")
    title: str = Field("液舱晃荡载荷与构件校核计算书", description="文档标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="输入参数字典")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="计算结果字典")
    report_md: Optional[str] = Field("", description="渲染出的 Markdown 报告文本")


class MarkdownExportRequest(BaseModel):
    filename: str = Field("sloshing_loads_report.md", description="保存文件名")
    markdown_content: str = Field(..., description="Markdown 文本内容")


# =============================================================================
# 统一计算响应与批量模型
# =============================================================================
class CalculationResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchCalculateRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识: sloshing_pressure / large_tank_impact / sloshing_plating_scantling / sloshing_stiffener_scantling")
    items: List[Dict[str, Any]] = Field(..., description="多工况输入字典列表")
