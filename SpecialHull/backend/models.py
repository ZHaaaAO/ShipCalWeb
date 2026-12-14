# -*- coding: utf-8 -*-
"""
Pydantic Data Models for SpecialHull Module
DNV-RU-SHIP Pt.3 Ch.10 Sec.6 Special Hull Structures
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class StemBreasthookInput(BaseModel):
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    S_B: float = Field(1.8, ge=0.5, le=5.0, description="制荡隔板垂直间距 (m)")
    s: float = Field(800.0, ge=300.0, le=1500.0, description="骨材间距 (mm)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    stem_type: str = Field("plate", description="首柱类型: plate (板焊首柱) 或 bar (实心棒首柱)")
    t_plate_stem_actual_gross: Optional[float] = Field(None, description="板焊首柱实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    A_b_actual: Optional[float] = Field(None, description="首柱实际剖面积 (cm²)")
    t_w_actual_gross: Optional[float] = Field(None, description="制荡隔板实际毛厚 (mm)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k (DNV Pt.3 Ch.3 Sec.1 [2.2] Table 2)")


class PropellerPostInput(BaseModel):
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    post_type: str = Field("welded", description="螺旋桨柱形式: welded (焊接结构) 或 cast (铸钢结构)")
    d_p: Optional[float] = Field(320.0, ge=100.0, le=2000.0, description="螺旋桨轴轴颈外径 (mm)")
    t_boss_actual_gross: Optional[float] = Field(None, description="轴包实际毛厚 (mm)")
    has_sole_piece: bool = Field(True, description="是否设有舵托 (Sole piece)")
    Zx_actual: Optional[float] = Field(None, description="舵托实际剖面模数 (cm³)")


class SeaChestInput(BaseModel):
    b: float = Field(800.0, ge=200.0, le=3000.0, description="格栅间距或板格短边 (mm)")
    s: float = Field(800.0, ge=200.0, le=3000.0, description="骨材间距 (mm)")
    l_bdg: float = Field(2.5, ge=0.5, le=8.0, description="骨材跨距 (m)")
    P_o: float = Field(2.0, ge=0.5, le=10.0, description="吹通压力或开阀过压 (bar)")
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    t_actual_gross: Optional[float] = Field(None, description="箱壁板实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    Z_actual: Optional[float] = Field(None, description="加强骨材实际剖面模数 (cm³)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class ThrusterTunnelInput(BaseModel):
    d: float = Field(1200.0, ge=300.0, le=5000.0, description="侧推器筒体内径 (mm)")
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    t_s_gr: float = Field(20.0, ge=5.0, le=60.0, description="相连齿轮箱支架毛厚 (mm)")
    alpha_W: float = Field(45.0, ge=10.0, le=90.0, description="筒体轴线与船体夹角 (deg)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    t_side_shell_net: float = Field(12.0, ge=0.0, le=50.0, description="邻近舷侧外板净厚度 (mm，填0表示不考虑外板包络)")
    t_actual_gross: Optional[float] = Field(None, description="筒体实际设计毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    R_actual: Optional[float] = Field(None, description="外板开口圆角半径 (mm)")
    n_rpm: Optional[float] = Field(250.0, ge=10.0, le=2000.0, description="额定转速 (rpm)")
    z_blades: Optional[int] = Field(4, ge=2, le=8, description="叶片数")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class MachineryFoundationInput(BaseModel):
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    P_S: float = Field(4500.0, ge=100.0, le=80000.0, description="主机额定功率 (kW)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    t_ib_actual_gross: Optional[float] = Field(None, description="基座下内底板实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    t_seat_actual_gross: Optional[float] = Field(None, description="基座面板实际毛厚 (mm)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class BoxCoolerInput(BaseModel):
    s: float = Field(600.0, ge=200.0, le=2000.0, description="隔壁扶强材间距 (mm)")
    d_opening: float = Field(800.0, ge=200.0, le=3000.0, description="外板开口最大跨度 (mm)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    t_divider_actual_gross: Optional[float] = Field(None, description="分隔板实际毛厚 (mm)")
    t_base_actual_gross: Optional[float] = Field(None, description="箱底封板实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class BerthingImpactInput(BaseModel):
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    B: float = Field(32.2, ge=5.0, le=80.0, description="型宽 B (m)")
    T_SC: float = Field(11.5, ge=2.0, le=30.0, description="夏季吃水 T_SC (m)")
    b: float = Field(800.0, ge=300.0, le=2000.0, description="舷侧骨材间距 (mm)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    t_actual_gross: Optional[float] = Field(None, description="靠泊带外板实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    T_bal: float = Field(6.0, ge=1.0, le=20.0, description="压载吃水 (m)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class WaveBreakerInput(BaseModel):
    L: float = Field(200.0, ge=30.0, le=500.0, description="船长 L (m)")
    B: float = Field(32.2, ge=5.0, le=80.0, description="型宽 B (m)")
    T_SC: float = Field(11.5, ge=2.0, le=30.0, description="吃水 (m)")
    x: float = Field(170.0, ge=0.0, le=500.0, description="距艉垂线纵向位置 x (m)")
    z: float = Field(15.0, ge=0.0, le=100.0, description="防浪墙下缘距基线高 z (m)")
    z_b: float = Field(18.5, ge=0.0, le=100.0, description="防浪墙顶端距基线高 zb (m)")
    Cb: float = Field(0.8, ge=0.4, le=0.95, description="方形系数 Cb")
    alpha_W: float = Field(60.0, ge=10.0, le=90.0, description="防浪墙与船首中纵剖面夹角 (deg)")
    b: float = Field(800.0, ge=200.0, le=2000.0, description="板格短边/扶强材间距 (mm)")
    s: float = Field(800.0, ge=200.0, le=2000.0, description="骨材间距 (mm)")
    l_bdg: float = Field(2.5, ge=0.5, le=10.0, description="扶强材跨距 (m)")
    ReH: float = Field(235.0, ge=200.0, le=450.0, description="材料屈服极限 (N/mm²)")
    is_container_ship: bool = Field(True, description="是否为集装箱船")
    P_D: Optional[float] = Field(None, description="露天甲板载荷 P_D (kN/m²)")
    t_actual_gross: Optional[float] = Field(None, description="墙板实际毛厚 (mm)")
    t_corr: float = Field(1.5, ge=0.0, le=10.0, description="腐蚀裕量 (mm)")
    Z_actual: Optional[float] = Field(None, description="扶强材实际剖面模数 (cm³)")
    k: Optional[float] = Field(None, ge=0.4, le=1.5, description="材料系数 k")


class StiffenerDeriveZInput(BaseModel):
    profile_type: str = Field("bulb", description="型材类型: bulb(球扁钢), flat(扁钢), tee(T型钢), angle(角钢)")
    h_w: float = Field(200.0, description="腹板高度 (mm)")
    t_w: float = Field(10.0, description="腹板净厚 (mm)")
    b_f: Optional[float] = Field(None, description="面板宽度 (mm)")
    t_f: Optional[float] = Field(None, description="面板净厚 (mm)")
    t_p: float = Field(12.0, description="附连带板净厚 (mm)")
    l_bdg: float = Field(2.4, description="跨距 (m)")
    phi_w_deg: float = Field(90.0, description="腹板安装角 (deg)")
    has_tripping_bracket: bool = Field(False, description="是否设置防倾肘板")


class ReportExportRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识 (如 stem, propeller, sea_chest 等)")
    inputs: Dict[str, Any] = Field(default_factory=dict, description="输入参数")
    results: Dict[str, Any] = Field(default_factory=dict, description="计算结果")
    project_name: Optional[str] = Field("专项船体结构规范计算书", description="工程名称")
    author: Optional[str] = Field("Antigravity Engineer", description="计算人")


class CalcResponse(BaseModel):
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


class BatchExportExcelRequest(BaseModel):
    submodule: str = Field(..., description="子模块标识")
    items: List[Dict[str, Any]] = Field(default_factory=list, description="批量计算结果数据行")

