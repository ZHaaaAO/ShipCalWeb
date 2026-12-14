# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Bottom Slamming Assessment Module (BottomSlamming)
DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [1] Bottom Slamming
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# Tab 1: 底部砰击设计压力 P_SL (Bottom Slamming Pressure)
# =============================================================================
class BottomSlammingPressureInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    x: float = Field(20.0, description="距艏端 F.E. 纵向距离 (m)", ge=0)
    T_F: float = Field(4.8, description="艏端设计吃水 TF (m)", gt=0)
    B_B: float = Field(11.5, description="船底宽度 BB (m)", gt=0)
    B: float = Field(32.2, description="型宽 B (m)", gt=0)
    L: float = Field(200.0, description="船长 L (m)", gt=0)
    Cb: float = Field(0.8, description="方形系数 Cb", gt=0, le=1.0)
    condition: str = Field("normal_ballast", description="压载工况类别 (normal_ballast: 正常压载 TF-f / empty_ballast: 空舱营运 TF-e)")
    has_ballast_reduction: bool = Field(False, description="是否扣减内部压载水内压力")
    h_ballast: float = Field(0.0, description="压载水头高度 h_ballast (m)", ge=0)


# =============================================================================
# Tab 2: 底部外板厚度校核 (Bottom Plating Scantling)
# =============================================================================
class BottomPlatingInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    P_SL: float = Field(250.0, description="底部设计压力 P_SL (kN/m²)", gt=0)
    b: float = Field(700.0, description="板格短边/肋距 b (mm)", gt=0)
    a: float = Field(2400.0, description="板格长边/肋跨 a (mm)", gt=0)
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    Cd: float = Field(1.5, description="设计许用应力系数 Cd", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    t_provided_gross: float = Field(16.0, description="实际提供设计毛厚度 (mm)", gt=0)


# =============================================================================
# Tab 3: 底部纵骨腹板与塑性模数 (Bottom Stiffener Scantling)
# =============================================================================
class BottomStiffenerInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    P_SL: float = Field(1106.0, description="底部设计压力 P_SL (kN/m²)", gt=0)
    profile_type: str = Field("bulb", description="型材截面类型 (bulb: 球扁钢 / t: 焊接T型钢 / angle: 角钢 / flat_bar: 扁钢)")
    s: float = Field(0.65, description="骨材间距 s (m)", gt=0)
    l_bdg: float = Field(2.4, description="骨材弯曲有效跨距 l_bdg (m)", gt=0)
    l_shr: float = Field(2.0, description="骨材剪切有效跨距 l_shr (m)", gt=0)
    d_shr: float = Field(250.0, description="有效剪切深度 d_shr (mm)", gt=0)
    h_w: float = Field(250.0, description="腹板预设高度 h_w (mm)", gt=0)
    b_f: Optional[float] = Field(None, description="面板宽度 b_f (mm)")
    t_f: Optional[float] = Field(None, description="面板净厚度 t_f (mm)")
    t_p: float = Field(16.0, description="附连带板净厚度 t_p (mm)")
    phi_w_deg: float = Field(90.0, description="腹板倾角 phi_w (deg)", ge=1, le=90)
    ReH: float = Field(355.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    t_wa: float = Field(15.0, description="实际腹板净厚 (mm)", gt=0)
    Z_pl_act: Optional[float] = Field(None, description="实际提供塑性模数 (cm³)")
    f_pl: float = Field(16.0, description="塑性弯矩系数 f_pl (两端连续固支取 16.0，简支取 8.0)")
    f_shr: float = Field(0.7, description="剪力系数 f_shr")
    n_s: float = Field(2.0, description="连续支撑系数 n_s")
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板")


class DeriveZInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    profile_type: str = Field("bulb", description="型材类型")
    h_w: float = Field(250.0, description="腹板高度 (mm)")
    t_w: Optional[float] = Field(None, description="腹板净厚度 (mm)")
    t_wa: Optional[float] = Field(None, description="腹板净厚度 (mm)")
    b_f: Optional[float] = Field(None, description="面板宽度 (mm)")
    t_f: Optional[float] = Field(None, description="面板净厚度 (mm)")
    t_p: float = Field(16.0, description="带板净厚度 (mm)")
    l_bdg: float = Field(2.4, description="有效弯曲跨距 (m 或 mm)")
    phi_w_deg: float = Field(90.0, description="腹板夹角 (deg)")
    has_tripping_bracket: bool = Field(False, description="防倾肘板配置")


# =============================================================================
# Tab 4: 双层底主要支撑构件 PSM 尺寸 (Bottom PSM Scantling)
# =============================================================================
class BottomPSMInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    P_SL: float = Field(250.0, description="底部砰击压力 P_SL (kN/m²)", gt=0)
    l_1: float = Field(3.0, description="相邻主支撑跨距 l1 (m)", gt=0)
    l_2: float = Field(3.0, description="相邻主支撑跨距 l2 (m)", gt=0)
    l_bdg: float = Field(3.0, description="有效弯曲跨长 l_bdg (m)", gt=0)
    l_shr: float = Field(3.0, description="有效剪切跨长 l_shr (m)", gt=0)
    s_w: float = Field(800.0, description="腹板无屈曲支撑宽度/加筋间距 s_w (mm)", gt=0)
    L: float = Field(200.0, description="船长 L (m)", gt=0)
    f_bdg: float = Field(12.0, description="弯曲系数 f_bdg (连续取 12.0，简支取 10.0)")
    f_shr: float = Field(0.5, description="剪力系数 f_shr (通常取 0.5)")
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    t_w_act: float = Field(12.0, description="实际提供腹板净厚 (mm)", gt=0)
    A_shr_off: Optional[float] = Field(None, description="实际提供剪切有效面积 (cm²)")
    Z_off: Optional[float] = Field(None, description="实际提供截面剖面模数 (cm³)")
    h_w: Optional[float] = Field(800.0, description="腹板高度 h_w (mm)", gt=0)
    b_f: float = Field(250.0, description="翼缘面板净宽 b_f (mm)", gt=0)
    t_f: Optional[float] = Field(15.0, description="翼缘面板净厚度 t_f (mm)", gt=0)
    t_p: Optional[float] = Field(16.0, description="附连带板净厚度 t_p (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板夹角 phi_w (deg)", ge=1, le=90)


class PSMDeriveAshrInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    h_w: float = Field(800.0, description="腹板高度 (mm)", gt=0)
    t_w_act: float = Field(12.0, description="腹板实际净厚度 (mm)", gt=0)
    b_f: float = Field(250.0, description="面板实际净宽度 (mm)", gt=0)
    t_f: float = Field(15.0, description="面板实际净厚度 (mm)", gt=0)
    t_p: float = Field(16.0, description="附连带板净厚度 (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板倾斜角 (deg)", ge=1, le=90)


# =============================================================================
# 导出与报表模型
# =============================================================================
class DocxExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识 (pressure / plating / stiffener / psm)")
    title: str = Field("船底砰击强度规范校核计算书", description="文档标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="输入参数字典")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="计算结果字典")
    report_md: Optional[str] = Field("", description="渲染出的 Markdown 报告文本")


class MarkdownExportRequest(BaseModel):
    filename: str = Field("bottom_slamming_report.md", description="保存文件名")
    markdown_content: str = Field(..., description="Markdown 文本内容")


# =============================================================================
# 统一计算响应包装
# =============================================================================
class CalculationResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchCalculateRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识: bottom_slamming_pressure / bottom_plating_scantling / bottom_stiffener_scantling / bottom_psm_scantling")
    items: List[Dict[str, Any]] = Field(..., description="多工况输入字典列表")
