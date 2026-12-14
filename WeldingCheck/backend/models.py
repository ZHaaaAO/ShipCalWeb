# -*- coding: utf-8 -*-
"""
Pydantic Data Models for WeldingCheck Module
DNV-RU-SHIP Pt.3 Ch.13 Welding & Joint Details
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class WeldGeneralInput(BaseModel):
    member_type: str = Field("general_strength_member", description="构件结构类型 (如 general_strength_member, watertight_bulkhead 等)")
    location_desc: str = Field("", description="具体工程位置说明")
    t_as_built: float = Field(12.0, ge=2.0, le=100.0, description="板厚/腹板毛厚 t_as_built (mm)")
    tank_type: str = Field("elsewhere", description="所处介质环境: elsewhere / ballast_tank / cargo_tank")
    weld_type: str = Field("double_continuous", description="焊缝形式: double_continuous / intermittent / partial_penetration / full_penetration")
    bevelling_type: str = Field("none", description="开坡口形式: none / single_bevel / double_bevel")
    f_root_face: float = Field(3.0, ge=0.0, le=20.0, description="钝边厚度 f_root_face (mm)")
    intermittent_pitch: float = Field(150.0, ge=30.0, le=1000.0, description="断续焊节距 p (mm)")
    intermittent_length: float = Field(75.0, ge=20.0, le=500.0, description="断续焊单段长 l (mm)")
    stiffener_spacing: float = Field(800.0, ge=100.0, le=2000.0, description="骨材间距 (mm)")
    cutout_web_length: float = Field(650.0, ge=0.0, le=2000.0, description="腹板开孔后实际焊长 (mm)")
    k: float = Field(1.0, ge=0.5, le=1.5, description="材料系数 k")
    ReH_weld: float = Field(0.0, ge=0.0, le=800.0, description="焊材屈服极限 (0 表示自动匹配母材)")
    f_weld: float = Field(0.0, ge=0.0, le=1.0, description="焊缝系数 f_weld (0 表示依据表格自动确定)")
    is_deep_penetration: bool = Field(False, description="是否采用深熔焊工艺")
    t_leg_actual: Optional[float] = Field(None, ge=1.0, le=60.0, description="图纸实际设计焊脚尺寸 (mm)")


class WeldStiffenerPsmInput(BaseModel):
    P_1: float = Field(50.0, ge=0.0, le=1000.0, description="主侧设计载荷 P1 (kN/m²)")
    P_2: float = Field(50.0, ge=0.0, le=1000.0, description="背侧设计载荷 P2 (kN/m²)")
    S_1: float = Field(2.4, ge=0.5, le=10.0, description="PSM 跨长 S1 (m)")
    S_2: float = Field(2.4, ge=0.5, le=10.0, description="PSM 跨长 S2 (m)")
    s_1: float = Field(800.0, ge=200.0, le=2000.0, description="骨材间距 s1 (mm)")
    s_2: float = Field(800.0, ge=200.0, le=2000.0, description="骨材间距 s2 (mm)")
    connection_type: str = Field("direct_plus_collar", description="连接形式: direct_only / direct_plus_collar / lug / collar_only")
    l_d: float = Field(120.0, ge=0.0, le=1000.0, description="直接连接接触长度 ld (mm)")
    t_w_psm: float = Field(12.0, ge=3.0, le=60.0, description="PSM 腹板厚度 (mm)")
    l_c: float = Field(150.0, ge=0.0, le=1000.0, description="补板/防倾肘板焊长 lc (mm)")
    t_c: float = Field(10.0, ge=3.0, le=60.0, description="补板厚度 tc (mm)")
    stiffener_symmetry: str = Field("symmetrical", description="对称性: symmetrical / asymmetrical")
    has_web_stiffener: bool = Field(True, description="PSM 腹板是否设垂直加强筋")
    A_w: float = Field(20.0, ge=1.0, le=200.0, description="骨材腹板剖面积 (cm²)")
    A_wc: float = Field(16.0, ge=0.0, le=200.0, description="补板有效剪切面积 (cm²)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="母材屈服强度 (N/mm²)")
    acceptance_criteria: str = Field("AC-I", description="许用准则: AC-I / AC-II")
    t_leg_s_actual: Optional[float] = Field(None, description="骨材与PSM焊缝实际焊脚 (mm)")
    t_leg_w_actual: Optional[float] = Field(None, description="补板与PSM焊缝实际焊脚 (mm)")


class WeldDirectCalcInput(BaseModel):
    t_as_built: float = Field(14.0, ge=2.0, le=100.0, description="板厚 t_as_built (mm)")
    t_throat_actual: float = Field(6.0, ge=1.0, le=50.0, description="实际焊喉尺寸 a (mm)")
    sigma: float = Field(50.0, description="板中膜正应力 σ (MPa)")
    tau: float = Field(30.0, description="板中剪应力 τ (MPa)")
    sigma_b: float = Field(40.0, description="弯曲正应力 σb (MPa)")
    bending_mode: str = Field("elastic", description="弯曲应力截面模式: elastic / plastic")
    steel_grade: str = Field("NV_36", description="钢级牌号: NV_NS / NV_32 / NV_36 / NV_40")
    acceptance_criteria: str = Field("AC-II", description="校核准则: AC-I / AC-II")


class WeldSpecialDetailsInput(BaseModel):
    t_thick: float = Field(16.0, ge=2.0, le=100.0, description="较厚板厚度 t_thick (mm)")
    t_thin: float = Field(10.0, ge=2.0, le=100.0, description="较薄板厚度 t_thin (mm)")
    actual_taper_length: Optional[float] = Field(None, description="削斜实际长度 (mm)")
    overlap_width: float = Field(60.0, ge=10.0, le=300.0, description="搭接接头重叠宽度 (mm)")
    t_1: float = Field(10.0, ge=2.0, le=60.0, description="搭接件 1 厚度 (mm)")
    t_2: float = Field(10.0, ge=2.0, le=60.0, description="搭接件 2 厚度 (mm)")
    t_leg1_actual: Optional[float] = Field(None, description="搭接侧 1 实际焊脚 (mm)")
    t_leg2_actual: Optional[float] = Field(None, description="搭接侧 2 实际焊脚 (mm)")
    is_lug_slot: bool = Field(False, description="是否为槽焊/塞焊连接")
    l_slot: float = Field(80.0, description="槽长 (mm)")
    w_slot: float = Field(30.0, description="槽宽 (mm)")
    s_slot: float = Field(120.0, description="槽间距 (mm)")
    t_backing: float = Field(10.0, description="衬垫板厚度 (mm)")
    t_web_gross: float = Field(12.0, description="腹板毛厚度 (mm)")
    t_ground_bar: float = Field(14.0, description="垫板厚度 (mm)")
    t_bilge_web: float = Field(12.0, description="舭龙骨腹板厚度 (mm)")


class WeldJointDecisionInput(BaseModel):
    structural_category: str = Field("longitudinal_strength", description="结构部位大类 (Table 1 5 大类: longitudinal_strength, outer_shell_below_draught, double_bottom, corrugated_cofferdam_bhd, other_structure)")
    joint_detail: Optional[str] = Field(None, description="具体节点接头 (为空时按结构部位大类自动匹配默认节点)")
    t_as_built: float = Field(20.0, ge=2.0, le=100.0, description="主要板厚 (mm)")
    f_root_face_actual: Optional[float] = Field(None, description="实际钝边尺寸 (mm)")


class CalcResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class DocxExportRequest(BaseModel):
    title: str = "船体结构焊接设计与校核规范计算书"
    submodule: str = "general"
    input_data: Dict[str, Any] = Field(default_factory=dict)
    result_data: Dict[str, Any] = Field(default_factory=dict)
    report_md: Optional[str] = None


class MarkdownExportRequest(BaseModel):
    filename: str = "Welding_Calculation_Report.md"
    markdown_content: str
