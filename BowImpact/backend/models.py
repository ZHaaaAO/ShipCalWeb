# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Bow Impact Assessment Module (BowImpact)
DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [3] Bow Impact
"""
from typing import Dict, Any, List, Optional, Union
from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# Tab 1: 艏部外飘砰击压力计算 (Bow Impact Pressure)
# =============================================================================
class BowImpactPressureInput(BaseModel):
    L: float = Field(200.0, description="船长 L (m)", gt=0)
    B: float = Field(32.2, description="型宽 B (m)", gt=0)
    T_sc: float = Field(11.5, description="结构吃水 T_sc (m)", gt=0)
    T_lc: float = Field(11.5, description="营运吃水 T_lc (m)", gt=0)
    V: float = Field(14.5, description="服务航速 V (kn)", ge=0)
    fr: float = Field(1.0, description="航区折减系数 f_R (1.0 全球航区 / 0.9 / 0.8 / 0.7 / 0.6 / 0.5)")
    fp_type: Union[str, float] = Field("极值海况 (fps = 1.0)", description="载荷工况评估系数 f_p / f_ps")
    ho: float = Field(2.0, description="垂向计算距离 ho (m)")
    alpha: float = Field(35.0, description="外板外飘角 alpha (deg)", ge=0, le=89)
    beta: float = Field(30.0, description="水线进入夹角 beta (deg)", ge=0, le=89)
    fbk: float = Field(1.0, description="舭龙骨配置 f_BK (1.0 设舭龙骨 / 1.2 未设)")
    GM: float = Field(0.0, description="初稳性高 GM (m, 0 自动估算 0.07*B)")
    kr: float = Field(0.0, description="横摇回转半径 kr (m, 0 自动估算 0.39*B)")


# =============================================================================
# Tab 2: 艏部外板厚度校核 (Bow Plating Scantling)
# =============================================================================
class BowPlatingInput(BaseModel):
    P_FB: float = Field(220.0, description="艏部设计砰击压力 P_FB (kN/m²)", gt=0)
    member_type: str = Field("side_shell", description="构件类型 (side_shell: 舷侧外板 / bulwark: 舷墙板格)")
    curvature_type: str = Field("Flat plate", description="曲率形态 (Flat plate: 平板 / Curved plate: 曲面板)")
    R_curve: float = Field(2500.0, description="曲率半径 R (mm，曲面板生效)")
    b: float = Field(700.0, description="板格短边/肋距 b (mm)", gt=0)
    a: float = Field(2400.0, description="板格长边/肋跨 a (mm)", gt=0)
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    Cd: float = Field(1.5, description="设计许用应力系数 Cd", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    t_provided_gross: float = Field(16.0, description="实际提供设计毛厚度 (mm)", gt=0)


# =============================================================================
# Tab 3: 艏部纵骨与舷墙撑板尺寸 (Bow Stiffener & Stay)
# =============================================================================
class BowStiffenerInput(BaseModel):
    P_FB: float = Field(220.0, description="艏部设计砰击压力 P_FB (kN/m²)", gt=0)
    stiffener_type: str = Field("stiffener", description="构件形式: stiffener (普通外板骨材) / stay (舷墙撑板)")
    is_bulwark_stiffener: bool = Field(False, description="是否为舷墙撑板 (兼容布尔字段)")
    l_st: Optional[float] = Field(None, description="撑板跨长/高度 l_st (m 或 mm)")
    fixation_type: str = Field("both_fixed", description="端部约束类型 (both_fixed / one_fixed / simply_supported / custom)")
    profile_type: str = Field("bulb", description="型材截面类型 (bulb: 球扁钢 / t: 焊接T型钢 / angle: 角钢 / flat_bar: 扁钢)")
    s: float = Field(600.0, description="骨材/撑板间距 s (mm 或 m)", gt=0)
    l_bdg: float = Field(2400.0, description="骨材有效弯曲跨距 l_bdg (mm 或 m)", gt=0)
    l_shr: float = Field(2000.0, description="骨材有效剪切跨距 l_shr (mm 或 m)", gt=0)
    h_w: float = Field(200.0, description="腹板预设高度 h_w (mm)", gt=0)
    b_f: float = Field(100.0, description="面板宽度 b_f (mm)")
    t_f: float = Field(10.0, description="面板净厚度 t_f (mm)")
    d_shr: float = Field(200.0, description="有效剪切深度 d_shr (mm)")
    t_p: float = Field(12.0, description="附连带板净厚度 t_p (mm)")
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板")
    f_pl: float = Field(16.0, description="塑性弯矩系数 f_pl (两端连续固支取 16.0，简支取 8.0)")
    f_shr: float = Field(0.7, description="剪切分布系数 f_shr (连续取 0.7，简支取 0.5)")
    n_s: float = Field(2.0, description="端部支撑系数 n_s (两端连续取 2.0，一端取 1.0，简支取 0.0)")
    ReH: float = Field(235.0, description="屈服极限 ReH (N/mm²)", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    phi_w_deg: float = Field(90.0, description="腹板倾角 phi_w (deg)", ge=1, le=90)
    t_wa: float = Field(9.0, description="实际提供腹板净厚 (mm)", gt=0)
    Z_pl_act: Optional[float] = Field(None, description="实际提供塑性模数/撑板模数 (cm³)")


class DeriveZInput(BaseModel):
    h_w: float = Field(200.0, description="腹板/球扁钢高度 h_w (mm)", gt=0)
    t_wa: float = Field(9.0, description="腹板净厚度 t_wa (mm)", gt=0)
    t_p: float = Field(12.0, description="附连带板净厚度 t_p (mm)", gt=0)
    l_bdg: float = Field(2400.0, description="有效弯曲跨距 l_bdg (m 或 mm)", gt=0)
    profile_type: str = Field("bulb", description="型材截面类型 (bulb / t / flat_bar / angle)")
    b_f: Optional[float] = Field(100.0, description="面板宽度 b_f (mm)")
    t_f: Optional[float] = Field(10.0, description="面板净厚度 t_f (mm)")
    phi_w_deg: float = Field(90.0, description="腹板倾角 phi_w (deg)", ge=1, le=90)


# =============================================================================
# Tab 4: 艏部强框架/纵桁 PSM 尺寸 (Bow Primary Supporting Member)
# =============================================================================
class BowPSMInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    P_FB: float = Field(220.0, description="艏部砰击压力 P_FB (kN/m²)", gt=0)
    l_1: float = Field(3.0, description="相邻主支撑跨距 l1 (m)", gt=0)
    l_2: float = Field(3.0, description="相邻主支撑跨距 l2 (m)", gt=0)
    l_bdg: float = Field(3.0, description="有效弯曲跨长 l_bdg (m)", gt=0)
    l_shr: float = Field(3.0, description="有效剪切跨长 l_shr (m)", gt=0)
    b_panel: float = Field(800.0, description="腹板无屈曲支撑宽度 b_panel (mm)", gt=0)
    f_bdg: float = Field(12.0, description="弯曲系数 f_bdg (连续取 12.0，简支取 8.0)")
    f_shr: float = Field(0.5, description="剪力系数 f_shr (通常取 0.5)")
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    h_w: float = Field(800.0, description="PSM 腹板高度 h_w (mm)")
    b_f: float = Field(250.0, description="PSM 翼缘面板净宽 b_f (mm)", gt=0)
    t_f: float = Field(15.0, description="面板净厚度 t_f (mm)")
    t_p: float = Field(16.0, description="附连带板净厚度 t_p (mm)")
    phi_w_deg: float = Field(90.0, description="腹板倾角 phi_w (deg)", ge=1, le=90)
    t_w_act: float = Field(12.0, description="实际提供腹板净厚 (mm)", gt=0)
    A_shr_off: float = Field(99.72, description="实际提供剪切有效面积 (cm²)", gt=0)
    Z_off: float = Field(4930.0, description="实际提供截面剖面模数 (cm³)", gt=0)

    # 腹板板格局部屈曲校核参数 (DNV Pt.3 Ch.10 Sec.1 [3.3.4])
    h: float = Field(800.0, description="强构件全高 h (mm)")
    h_p: float = Field(0.0, description="开孔/缺口高度 h_p (mm)")
    phi_s_deg: float = Field(45.0, description="外板外倾角 phi_s (deg)")
    S_b: float = Field(0.6, description="外板载荷宽度 S_b (m)")
    a_panel: float = Field(1200.0, description="腹板板格长边 a (mm)")
    A_ns_x: float = Field(0.0, description="x向防屈曲筋面积 A_ns,x (mm²)")
    A_ns_y: float = Field(0.0, description="y向防屈曲筋面积 A_ns,y (mm²)")


class PSMDeriveAshrInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    h_w: float = Field(800.0, description="腹板高度 (mm)", gt=0)
    t_w_act: float = Field(12.0, description="腹板实际净厚度 (mm)", gt=0)
    b_f: float = Field(250.0, description="面板实际净宽度 (mm)", gt=0)
    t_f: float = Field(15.0, description="面板实际净厚度 (mm)", gt=0)
    t_p: float = Field(16.0, description="附连带板净厚度 (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板倾斜角 (deg)", ge=1, le=90)
    l_1: Optional[float] = Field(None, description="相邻主支撑跨距 l1 (m)")
    l_2: Optional[float] = Field(None, description="相邻主支撑跨距 l2 (m)")
    l_bdg: Optional[float] = Field(None, description="有效弯曲跨长 l_bdg (m)")
    b_panel: Optional[float] = Field(None, description="腹板板格/加强筋间距 (mm)")


# =============================================================================
# 导出与报表模型
# =============================================================================
class DocxExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识 (pressure / plating / stiffener / psm)")
    title: str = Field("艏部砰击强度规范校核计算书", description="文档标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="输入参数字典")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="计算结果字典")
    report_md: Optional[str] = Field("", description="渲染出的 Markdown 报告文本")


class MarkdownExportRequest(BaseModel):
    filename: str = Field("bow_impact_report.md", description="保存文件名")
    markdown_content: str = Field(..., description="Markdown 文本内容")


# =============================================================================
# 统一计算响应包装
# =============================================================================
class CalculationResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchCalculateRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识: bow_impact_pressure / bow_plating_scantling / bow_stiffener_scantling / bow_psm_scantling")
    items: List[Dict[str, Any]] = Field(..., description="多工况输入字典列表")
