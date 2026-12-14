# -*- coding: utf-8 -*-
"""
Pydantic Data Models for BracketDesign Module
DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class EndBracketDesignInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    # 1. 结构位置
    L: float = Field(150.0, ge=30.0, le=500.0, description="船长 L (m)")
    location: str = Field("Other structure", description="位置分类: Other structure / Tank/cargo boundary, strength deck or shell / Specified deckhouse/superstructure")
    smaller_stiffener_to_primary: bool = Field(False, description="较小骨材连接至主支撑构件 (PSM) 或舱壁")
    apply_compression_buckling: bool = Field(True, description="考虑受压屈曲校核")

    # 2. 材料屈服极限
    same_material: bool = Field(True, description="骨材、肘板及折边加强筋采用相同材料")
    bracket_reh: float = Field(235.0, ge=200.0, le=460.0, description="肘板屈服极限 ReH (N/mm²)")
    stiffener_reh: float = Field(235.0, ge=200.0, le=460.0, description="骨材屈服极限 ReH (N/mm²)")
    edge_reh: float = Field(235.0, ge=200.0, le=460.0, description="折边/加强筋屈服极限 ReH (N/mm²)")

    # 3. 连接骨材参数 (支持直接输入模数 Zreq 或按型材截面尺寸精确计算)
    z_source: str = Field("required", description="剖面模数来源: 'required' (直接输入 Zreq) 或 'actual' (骨材截面计算)")
    section_modulus: float = Field(380.0, ge=1.0, le=50000.0, description="所需剖面模数 Zreq (cm³)")
    hstf: float = Field(240.0, ge=30.0, le=2500.0, description="骨材高度 hstf (mm)")
    tw_net: float = Field(10.0, ge=1.0, le=100.0, description="净腹板厚 tw,net (mm)")

    # 骨材几何截面尺寸 (当 z_source == 'actual' 时生效)
    stiffener_type: str = Field("Bulb bars", description="骨材截面类型: Bulb bars / Flat bars / Angle, L2, L3 bars / T-bars")
    b: float = Field(800.0, ge=50.0, le=5000.0, description="带板宽 b (mm)")
    tp: float = Field(12.0, ge=2.0, le=100.0, description="带板厚 tp (mm)")
    hw: float = Field(240.0, ge=30.0, le=2500.0, description="腹板高 hw (mm)")
    tw: float = Field(10.0, ge=2.0, le=100.0, description="腹板厚 tw (mm)")
    bf: float = Field(100.0, ge=0.0, le=1500.0, description="面板宽 bf (mm)")
    tf: float = Field(10.0, ge=0.0, le=100.0, description="面板厚 tf (mm)")

    # 4. 肘板自由边形式与边缘加强
    connection_type: str = Field("c", description="端部连接形式: 'c' (无背肘板 / 1.8 hstf) 或 'd' (连续跨或设背肘板 / 2.2 hstf)")
    bracket_edge: str = Field("Auto-select minimum arrangement", description="肘板自由边形式: Auto-select minimum arrangement / Unstiffened edge / Welded edge stiffener / Flanged / bent edge")
    edge_stiffener_type: str = Field("Flat bars", description="边缘加强截面类型: Flat bars / Bulb bars / Angle, L2, L3 bars / T-bars")

    # 5. 几何比例与裕量
    extension_factor: float = Field(1.0, ge=1.0, le=3.0, description="长短肢有效比 q (>= 1.0)")
    corrosion_margin: float = Field(1.5, ge=0.0, le=10.0, description="附连板双面总腐蚀裕量 tc (mm)")
    vol_addition: float = Field(0.0, ge=0.0, le=10.0, description="附加设计储备裕量 t_vol,add (mm)")

    # 兼容字段
    has_edge_reinforcement: bool = Field(False, description="自由边是否有折边/加强筋")


class BracketCheckInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    hstf: float = Field(240.0, ge=30.0, le=2500.0, description="骨材腹板高度 hstf (mm)")
    section_modulus: float = Field(380.0, ge=1.0, le=50000.0, description="骨材截面模数 W (cm³)")
    actual_arm: float = Field(450.0, ge=50.0, le=2500.0, description="实际设计肘板臂长 lbkt (mm)")
    actual_thickness: float = Field(11.0, ge=3.0, le=60.0, description="实际毛板厚 t_gross (mm)")
    corrosion_margin: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 tc (mm)")
    vol_addition: float = Field(0.0, ge=0.0, le=10.0, description="附加储备裕量 t_vol,add (mm)")
    bracket_reh: float = Field(235.0, ge=200.0, le=460.0, description="肘板屈服极限 ReH (N/mm²)")
    stiffener_reh: float = Field(235.0, ge=200.0, le=460.0, description="骨材屈服极限 ReH (N/mm²)")
    edge_reh: float = Field(235.0, ge=200.0, le=460.0, description="折边屈服极限 ReH (N/mm²)")
    same_material: bool = Field(True, description="骨材、肘板及折边采用相同材料")
    L: float = Field(150.0, ge=30.0, le=500.0, description="船长 L (m)")
    connection_type: str = Field("c", description="端部连接形式: 'c' 或 'd'")
    location: str = Field("Other structure", description="位置分类: Other structure / Tank/cargo boundary, strength deck or shell / Specified deckhouse/superstructure")
    smaller_stiffener_to_primary: bool = Field(False, description="较小骨材连接至主支撑构件 (PSM) 或舱壁")
    apply_compression_buckling: bool = Field(True, description="考虑受压屈曲校核")
    extension_factor: float = Field(1.0, ge=1.0, le=3.0, description="长短肢比 q")
    bracket_edge: str = Field("Auto-select minimum arrangement", description="肘板自由边形式")
    edge_stiffener_type: str = Field("Flat bars", description="边缘加强截面类型")
    has_edge_reinforcement: bool = Field(False, description="自由边是否有折边/加强筋")

    # 截面计算模式参数
    z_source: str = Field("required", description="剖面模数来源: 'required' 或 'actual'")
    stiffener_type: str = Field("Bulb bars", description="骨材截面类型")
    b: float = Field(800.0, ge=50.0, le=5000.0, description="带板宽 b (mm)")
    tp: float = Field(12.0, ge=2.0, le=100.0, description="带板厚 tp (mm)")
    hw: float = Field(240.0, ge=30.0, le=2500.0, description="腹板高 hw (mm)")
    tw: float = Field(10.0, ge=2.0, le=100.0, description="腹板厚 tw (mm)")
    bf: float = Field(100.0, ge=0.0, le=1500.0, description="面板宽 bf (mm)")
    tf: float = Field(10.0, ge=0.0, le=100.0, description="面板厚 tf (mm)")


class RoundedDesignRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    input_data: EndBracketDesignInput
    arm_increment: float = Field(5.0, ge=1.0, le=50.0, description="肘板臂长步长 (mm)")
    thickness_increment: float = Field(0.5, ge=0.1, le=5.0, description="肘板板厚步长 (mm)")
    edge_height_increment: float = Field(5.0, ge=1.0, le=50.0, description="边缘加强筋高度步长 (mm)")
    edge_thickness_increment: float = Field(0.5, ge=0.1, le=5.0, description="边缘加强筋厚度步长 (mm)")


class TrippingBracketInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    location: str = Field("Deck and bottom", description="支撑构件位置: Deck and bottom / Bulkheads and side")
    flange_symmetry: str = Field("Symmetrical flange", description="翼板对称性: Symmetrical flange / Unsymmetrical flange")
    face_plate_width: float = Field(200.0, ge=50.0, le=1000.0, description="翼板总宽度 bf (mm)")
    bracket_height: float = Field(600.0, ge=100.0, le=3000.0, description="防倾肘板高度 (腹板高度) h (mm)")
    rule_length: float = Field(150.0, ge=30.0, le=500.0, description="船长 L (m)")
    attached_plating_required_net_thickness: float = Field(10.0, ge=3.0, le=60.0, description="附连板要求净厚度 (mm)")
    total_corrosion_addition: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 tc (mm)")
    bracket_side_flange_outstand: float = Field(90.0, ge=0.0, le=600.0, description="肘板侧翼板外伸宽度 (mm)")
    opposite_side_flange_outstand: float = Field(90.0, ge=0.0, le=600.0, description="反侧翼板外伸宽度 (mm)")


class SectionPropertiesInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    ptype: str = Field("HP Bulb", description="型材形式: HP Bulb / Flat Bar / Angle / T-bar")
    hw: float = Field(240.0, ge=30.0, le=1500.0, description="腹板公称高度 (mm)")
    tw: float = Field(10.0, ge=3.0, le=60.0, description="腹板厚度 (mm)")
    bf: float = Field(0.0, ge=0.0, le=1000.0, description="翼板宽度 bf (mm，球扁钢/扁钢自动忽略)")
    tf: float = Field(0.0, ge=0.0, le=60.0, description="翼板厚度 tf (mm，球扁钢/扁钢自动忽略)")
    b_attached: float = Field(800.0, ge=100.0, le=3000.0, description="附连带板有效宽度 (mm)")
    t_deck: float = Field(12.0, ge=3.0, le=60.0, description="附连带板厚度 (mm)")


class CalcResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]
    markdown_report: Optional[str] = ""


class DocxExportRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    submodule: str = Field(..., description="子模块标识 (end_bracket / bracket_check / tripping_bracket / section_properties)")
    title: str = Field("肘板设计与截面力学校核计算书", description="文档标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="输入参数字典")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="计算结果字典")
    report_md: Optional[str] = Field("", description="渲染出的 Markdown 报告文本")


class MarkdownExportRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    submodule: Optional[str] = Field("", description="子模块标识")
    filename: str = Field("bracket_design_report.md", description="保存文件名")
    markdown_content: str = Field(..., description="Markdown 文本内容")


class BatchCalculateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    submodule: str = Field(..., description="子功能标识: end_bracket / bracket_check / tripping_bracket / section_properties")
    items: List[Dict[str, Any]] = Field(..., description="多工况输入字典列表")
