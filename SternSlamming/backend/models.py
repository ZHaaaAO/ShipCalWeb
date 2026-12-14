# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Stern Slamming Assessment Module (SternSlamming)
DNV-RU-SHIP Pt.3 Ch.3 Sec.3 [1.4.1]&[1.4.5]
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


# =============================================================================
# Tab 1: 艉部砰击设计压力 P_SS (Stern Slamming Pressure)
# =============================================================================
class SternSlammingPressureInput(BaseModel):
    L: float = Field(200.0, description="船长 L (m)", gt=0)
    Cb: float = Field(0.80, description="方形系数 Cb (0 < Cb <= 1.0)", gt=0, le=1.0)
    X: float = Field(20.0, description="距艉端 A.E. 纵向距离 X (m)", ge=0)
    h_o: float = Field(2.0, description="最小压载吃水水线到计算位置垂向距离 (m，向下为正)")
    alpha_deg: float = Field(40.0, description="外板外飘角 alpha (deg)", ge=0, le=90)
    T_BA: Optional[float] = Field(6.0, description="A.E. 处设计最小压载吃水 T_BA (m) [参考项]")


# =============================================================================
# Tab 2: 艉部外板厚度校核 (Stern Plating Scantling)
# =============================================================================
class SternPlatingInput(BaseModel):
    P_SS: float = Field(200.0, description="艉部设计砰击压力 P_SS (kN/m²)", gt=0)
    b: float = Field(600.0, description="板格短边/肋距 b (mm)", gt=0)
    a: float = Field(2400.0, description="板格长边/肋跨 a (mm)", gt=0)
    ReH: float = Field(235.0, description="材料屈服极限 ReH (N/mm²)", gt=0)
    Cd: float = Field(1.5, description="设计容许载荷系数 Cd (规范固定 1.5)", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    t_provided_gross: Optional[float] = Field(12.0, description="实际提供设计毛板厚 t_act (mm)", gt=0)


# =============================================================================
# Tab 3: 艉部纵骨尺寸与模数校核 (Stern Stiffener Scantling)
# =============================================================================
class SternStiffenerInput(BaseModel):
    P_SS: float = Field(200.0, description="艉部设计砰击压力 P_SS (kN/m²)", gt=0)
    profile_type: str = Field("bulb", description="型材类型 (bulb: 球扁钢 / T: 焊接T型钢 / angle: 角钢 / flat_bar: 扁钢)")
    b_f: Optional[float] = Field(100.0, description="面板宽度 b_f (mm，仅用于T型钢与角钢)")
    t_f: Optional[float] = Field(10.0, description="面板净厚度 t_f (mm，仅用于T型钢与角钢)")
    s: float = Field(0.60, description="骨材间距 s (m)", gt=0)
    l_bdg: float = Field(2.40, description="有效弯曲跨距 l_bdg (m)", gt=0)
    l_shr: float = Field(2.00, description="有效剪切跨距 l_shr (m)", gt=0)
    d_shr: float = Field(200.0, description="腹板剪切有效高度 d_shr (mm)", gt=0)
    h_w: float = Field(200.0, description="腹板/球扁公称高度 h_w (mm)", gt=0)
    t_p: float = Field(12.0, description="附连带板净厚度 t_p (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板安装夹角 phi_w (deg)", ge=1, le=90)
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板 (影响角钢屈曲折减)")
    t_wa: Optional[float] = Field(8.0, description="实际腹板净厚度 t_wa (mm)", gt=0)
    Z_pl_act: Optional[float] = Field(None, description="实际提供有效塑性剖面模数 (cm³，留空则由截面自动推导)")
    ReH: float = Field(235.0, description="屈服极限 ReH (N/mm²)", gt=0)
    t_corr: float = Field(1.5, description="腐蚀裕量 t_corr (mm)", ge=0)
    # 规范固定系数
    f_pl: float = Field(16.0, description="塑性弯矩系数 f_pl (默认 16.0)")
    f_shr: float = Field(0.70, description="剪力系数 f_shr (默认 0.70)")
    n_s: float = Field(2.0, description="端部支撑系数 n_s (默认 2.0)")

    @field_validator("s", "l_bdg", "l_shr", mode="before")
    @classmethod
    def auto_convert_mm_to_m(cls, v):
        """自适应保护：若用户误传入 > 10.0 的毫米数值，自动换算为米 (m)"""
        if v is not None:
            v_flt = float(v)
            if v_flt > 15.0:
                return v_flt / 1000.0
            return v_flt
        return v


# =============================================================================
# Tab 4: 艉部主要支撑构件 PSM 尺寸与应力校核 (Stern PSM Scantling)
# =============================================================================
class SternPSMInput(BaseModel):
    P_SS: float = Field(200.0, description="艉部砰击设计压力 P_SS (kN/m²)", gt=0)
    l_1: float = Field(2.40, description="相邻主支撑跨长 1 (m)", gt=0)
    l_2: float = Field(2.40, description="相邻主支撑跨长 2 (m)", gt=0)
    l_bdg: float = Field(3.60, description="有效弯曲跨长 l_bdg (m)", gt=0)
    l_shr: float = Field(3.20, description="有效剪切跨长 l_shr (m)", gt=0)
    b_panel: float = Field(800.0, description="腹板未加强板格宽度 b (mm)", gt=0)
    f_bdg: float = Field(12.0, description="弯矩系数 f_bdg (规范要求 >= 10.0，默认 12.0)", ge=10.0)
    f_shr: float = Field(0.50, description="剪力系数 f_shr (规范默认 0.50)")
    ReH: float = Field(235.0, description="钢材屈服极限 ReH (N/mm²)", gt=0)
    t_w_act: Optional[float] = Field(12.0, description="实际提供腹板净厚度 t_w_act (mm)", gt=0)
    A_shr_off: Optional[float] = Field(50.0, description="实际提供剪切有效面积 A_shr_off (cm²)", gt=0)
    Z_off: Optional[float] = Field(2000.0, description="实际提供截面剖面模数 Z_off (cm³)", gt=0)
    h_w: Optional[float] = Field(800.0, description="腹板高度 h_w (mm)", gt=0)
    t_f: Optional[float] = Field(15.0, description="面板净厚度 t_f (mm)", gt=0)
    t_p: Optional[float] = Field(16.0, description="附连带板净厚度 t_p (mm)", gt=0)
    b_f: Optional[float] = Field(250.0, description="翼缘面板净宽 b_f (mm)", gt=0)
    b_p: Optional[float] = Field(None, description="附连带板有效宽度 b_p (mm)")
    phi_w_deg: float = Field(90.0, description="腹板夹角 phi_w (deg)", ge=1, le=90)

    @field_validator("l_1", "l_2", "l_bdg", "l_shr", mode="before")
    @classmethod
    def auto_convert_psm_mm_to_m(cls, v):
        if v is not None:
            v_flt = float(v)
            if v_flt > 20.0:
                return v_flt / 1000.0
            return v_flt
        return v


class PSMDeriveAshrInput(BaseModel):
    h_w: float = Field(800.0, description="腹板高度 (mm)", gt=0)
    t_w_act: float = Field(12.0, description="腹板实际净厚度 (mm)", gt=0)
    t_f: float = Field(15.0, description="面板实际净厚度 (mm)", gt=0)
    t_p: float = Field(16.0, description="附连带板净厚度 (mm)", gt=0)
    b_f: float = Field(250.0, description="翼缘面板净宽 b_f (mm)", gt=0)
    phi_w_deg: float = Field(90.0, description="腹板倾斜角 (deg)", ge=1, le=90)
    b_p: Optional[float] = Field(None, description="附连带板有效宽度 (mm)")
    l_1: Optional[float] = Field(None, description="相邻主支撑跨长 1 (m)")
    l_2: Optional[float] = Field(None, description="相邻主支撑跨长 2 (m)")
    l_bdg: Optional[float] = Field(None, description="有效弯曲跨长 l_bdg (m)")
    b_panel: Optional[float] = Field(None, description="腹板未加强板格宽度 (mm)")


# =============================================================================
# 截面模数推导模型
# =============================================================================
class StiffenerDeriveZInput(BaseModel):
    profile_type: str = Field("bulb", description="型材截面类型 (bulb/T/angle/flat_bar)")
    h_w: float = Field(..., description="腹板高度 (mm)", gt=0)
    t_w: float = Field(..., description="实际腹板净厚 (mm)", gt=0)
    t_p: float = Field(..., description="附连带板净厚 (mm)", gt=0)
    l_bdg: float = Field(..., description="有效弯曲跨长 (m)", gt=0)
    b_f: Optional[float] = Field(None, description="面板宽度 (mm)")
    t_f: Optional[float] = Field(None, description="面板净厚度 (mm)")
    phi_w_deg: float = Field(90.0, description="腹板夹角 (deg)", ge=1, le=90)
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板")


# =============================================================================
# 通用响应与批量请求模型
# =============================================================================
class CalculationResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchCalculateRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识: stern_slamming_pressure / stern_plating_scantling / stern_stiffener_scantling / stern_psm_scantling")
    items: Optional[List[Dict[str, Any]]] = Field(None, description="多工况输入字典列表")
    results: Optional[List[Dict[str, Any]]] = Field(None, description="别名字段")

    @model_validator(mode="before")
    @classmethod
    def unify_items(cls, values):
        if isinstance(values, dict):
            if not values.get("items") and values.get("results"):
                values["items"] = values["results"]
            elif not values.get("results") and values.get("items"):
                values["results"] = values["items"]
        return values


class ReportExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识")
    inputs: Dict[str, Any] = Field(..., description="输入参数字典")
    results: Dict[str, Any] = Field(..., description="计算输出指标字典")
    project_name: Optional[str] = Field("艉部砰击规范计算书", description="工程项目名称")
    author: Optional[str] = Field("Antigravity Engineer", description="编制人")
