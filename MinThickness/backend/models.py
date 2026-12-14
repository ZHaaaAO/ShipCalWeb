# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Minimum Scantling Thickness Module (MinThickness)
DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.8 Sec.2 Minimum Scantling & Buckling
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field


# =============================================================================
# 1. 规范全量构件对照表请求
# =============================================================================
class GlobalScantlingTablesRequest(BaseModel):
    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    k: float = Field(1.0, description="材料系数 k", gt=0)
    ReH: Optional[float] = Field(235.0, description="屈服极限 ReH (N/mm²)")


# =============================================================================
# 2. Tab 1: 外壳及舱壁板格最小净厚度 (Plating Minimum Thickness)
# =============================================================================
class PlatingScantlingInput(BaseModel):
    element: str = Field("Shell", description="构件大类 (Shell / Deck / Inner bottom / Bulkheads / Peak bulkheads)")
    location: str = Field("Keel", description="具体结构位置描述 (规范 Table 1 完整 17 项之一)")
    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    k: Optional[float] = Field(None, description="材料系数 k (若为空则根据 ReH 计算)")
    ReH: float = Field(235.0, description="材料屈服极限 ReH (N/mm²)", gt=0)
    tc: float = Field(1.5, description="腐蚀裕量 tc (mm)", ge=0)
    t_act: Optional[float] = Field(16.0, description="实供净板厚 t_act (mm)", ge=0)
    t_gr_act: Optional[float] = Field(None, description="实供毛板厚 t_gr_act (mm)")


# =============================================================================
# 3. Tab 2: 主要支撑构件 PSM 最小板厚与屈曲 (PSM Scantling & Buckling)
# =============================================================================
class PSMScantlingInput(BaseModel):
    element_desc: str = Field("Floors in general", description="主要支撑构件类型描述 (规范 Table 1 完整 9 项之一)")
    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    k: Optional[float] = Field(None, description="材料系数 k (若为空则根据 ReH 计算)")
    ReH: float = Field(355.0, description="材料屈服极限 ReH (N/mm²)", gt=0)
    tc: float = Field(1.5, description="腐蚀裕量 tc (mm)", ge=0)
    tw_act: Optional[float] = Field(12.0, description="实供腹板净板厚 tw_act (mm)", ge=0)
    
    # 屈曲校核参数 (DNV Pt.3 Ch.8 Sec.2)
    check_buckling: bool = Field(True, description="是否同时执行 PSM 腹板与面板屈曲校核")
    sw: float = Field(800.0, description="腹板板宽或加强筋间距 sw (mm)", gt=0)
    cw_type: str = Field("100 (default)", description="腹板细长比系数选择: 100 (default) 或 125 (双壳结构)")
    ptype: str = Field("Angle, L2 and L3 bars", description="型材形式 (Angle / T-bars / Bulb bars / Flat bars)")
    bf_out: float = Field(90.0, description="面板自由伸出宽度 bf-out (mm)", ge=0)
    tf_act: Optional[float] = Field(14.0, description="实供面板净厚度 tf_act (mm)", ge=0)
    cf_cond: bool = Field(False, description="非连续直面板并带有端部肘板 (Cf=22，否则为12)")


# =============================================================================
# 4. Tab 3: 骨材及防倾肘板最小净厚度与屈曲 (Stiffeners & Tripping Brackets)
# =============================================================================
class StiffenerScantlingInput(BaseModel):
    element: str = Field("Stiffeners and attached end brackets", description="构件大类 (Stiffeners / Tripping brackets)")
    location: str = Field("Bottom and bilge", description="骨材所在区域位置 (规范 Table 1 完整 10 项之一)")
    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    k: Optional[float] = Field(None, description="材料系数 k (若为空则根据 ReH 计算)")
    ReH: float = Field(355.0, description="材料屈服极限 ReH (N/mm²)", gt=0)
    tc: float = Field(1.5, description="腐蚀裕量 tc (mm)", ge=0)
    tw_act: Optional[float] = Field(9.0, description="实供腹板净板厚 tw_act (mm)", ge=0)
    
    # 骨材屈曲校核参数 (DNV Pt.3 Ch.8 Sec.2)
    check_buckling: bool = Field(True, description="是否同时执行骨材屈曲校核")
    ptype: str = Field("Angle, L2 and L3 bars", description="骨材类型: Angle, L2 and L3 bars / T-bars / Bulb bars / Flat bars")
    hw: float = Field(250.0, description="腹板高度 hw (mm)", gt=0)
    bf_out: float = Field(90.0, description="面板自由边宽度 bf-out (mm)", ge=0)
    tf_act: Optional[float] = Field(12.0, description="实供面板厚度 tf_act (mm)", ge=0)
    cf_cond: bool = Field(False, description="非连续直面板并带有端部肘板 (Cf=22，否则为12)")
    cw_cond: str = Field("Default (Cw=22)", description="扁钢细长比系数 Cw 条件")


# =============================================================================
# 5. Tab 4: PSM 腹板加强筋刚度与最优选型 (PSM Web Stiffeners Optimization)
# =============================================================================
class PSMWebStiffenerInput(BaseModel):
    arrangement: str = Field("A: 平行于PSM跨距 (Fitted along PSM span)", description="布置方式 A / B")
    ReH: float = Field(355.0, description="材料屈服极限 ReH (N/mm²)", gt=0)
    L: float = Field(200.0, description="规范船长 L (m)", gt=0)
    k: Optional[float] = Field(None, description="材料系数 k")
    l_span: float = Field(2.4, description="板格长度/加强筋跨距 l (m)", gt=0)
    s_spacing: float = Field(800.0, description="加强筋间距 s (mm)", gt=0)
    c_ratio: float = Field(0.72, description="细长比系数 C (默认 0.72)")
    
    # PSM 腹板参数联动
    psm_type_sel: str = Field("-- 自定义PSM板厚 --", description="所属 PSM 构件类别 (自动联动板厚)")
    tw_psm: float = Field(12.0, description="PSM 腹板净厚度 tw (mm)", gt=0)
    
    # 型材选型迭代或手动校核
    iter_ptype: str = Field("球扁钢 (HP Bulb)", description="目标骨材类型: 球扁钢 (HP Bulb) / 焊接T型钢 (Welded T) / 扁钢 (Flat Bar)")
    iter_cf_cond: bool = Field(False, description="非连续直面板并带有端部肘板 (Cf=22)")
    iter_cw_cond: str = Field("Default (Cw=22)", description="扁钢细长比 Cw 条件")
    
    # 手动输入校核
    manual_check: bool = Field(False, description="是否启用手动输入型材规格校核")
    manual_hw: float = Field(160.0, description="手动腹板高 hw (mm)")
    manual_tw: float = Field(8.0, description="手动腹板厚 tw (mm)")
    manual_bf: float = Field(0.0, description="手动面板宽 bf (mm)")
    manual_tf: float = Field(0.0, description="手动面板厚 tf (mm)")


# =============================================================================
# 6. Tab 5: 组合剖面力学特性与截面模数 (Section Properties & Z-Modulus)
# =============================================================================
class SectionPropertiesInput(BaseModel):
    ptype: str = Field("球扁钢 (HP Bulb)", description="截面形式: 球扁钢 (HP Bulb) / 焊接T型钢 (Welded T) / 扁钢 (Flat Bar) / 角钢 (Angle, L2 and L3 Bars)")
    b: float = Field(800.0, description="有效带板宽度 b (mm)", gt=0)
    t_deck: float = Field(12.0, description="带板净厚度 tp (mm)", gt=0)
    
    # 球扁钢尺寸
    hp_bhw: float = Field(200.0, description="球扁钢公称高度 bhw (mm)")
    hp_btw: float = Field(10.0, description="球扁钢公称厚度 btw (mm)")
    
    # T型钢/角钢/扁钢尺寸
    hw: float = Field(250.0, description="腹板高度 hw (mm)")
    tw: float = Field(10.0, description="腹板净厚 tw (mm)")
    bf: float = Field(90.0, description="面板宽度 bf (mm)")
    tf: float = Field(14.0, description="面板净厚 tf (mm)")


# =============================================================================
# 通用响应与导出模型
# =============================================================================
class CalculationResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchCalculateRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识: plating / psm / stiffener / psm_web / section")
    items: List[Dict[str, Any]] = Field(..., description="多工况输入字典列表")


class DocxExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识")
    title: str = Field("DNV 规范最小构件厚度与屈曲校核报告", description="报告标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="设计输入参数")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="校核计算结果")


class MarkdownExportRequest(BaseModel):
    markdown_content: str = Field(..., description="Markdown 计算书文本")
    filename: str = Field("MinThickness_Report.md", description="保存文件名")
