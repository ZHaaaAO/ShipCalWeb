# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Wheeldeck Web Application
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class WheelLoadItem(BaseModel):
    """单行轮印载荷工况数据 (支持单甲板多工况及层专属参数)"""
    deck: str = Field(default="Deck 1", description="所属甲板层")
    Q: float = Field(default=30.0, description="轴重或轮印载荷 Q (t)")
    n0: int = Field(default=2, description="印痕内车轮数 n0")
    a1: float = Field(default=300.0, description="印痕长边 a1 (mm)")
    b1: float = Field(default=150.0, description="印痕短边 b1 (mm)")
    reh: Optional[float] = Field(default=355.0, description="屈服极限 ReH (N/mm²)")
    sigmahg: Optional[float] = Field(default=80.0, description="船体梁应力 σhg (N/mm²)")
    az: Optional[float] = Field(default=4.50, description="垂向加速度 az (m/s²)")
    stiff_coef: Optional[str] = Field(default="1.0/0.95/0.85", description="骨材系数 αs/βs/Cs")
    plate_coef: Optional[str] = Field(default="1.0/1.90/1.80", description="甲板系数 αa/βa/Ca")


class OptimizationInput(BaseModel):
    """遗传算法多甲板轮印载荷全局寻优输入参数"""
    D: float = Field(default=30.0, description="甲板宽度 B (m)")
    state: int = Field(default=1, description="设计工况 (1: 港内工况 AC-I, 2: 海上工况 AC-II)")
    tc_plate: float = Field(default=1.5, description="甲板板厚腐蚀余量 (mm)")
    tc_stiff: float = Field(default=1.0, description="骨材腐蚀余量 (mm)")

    # 构件布局搜索空间
    l_min: float = Field(default=2000.0, description="骨材跨距 l 下限 (mm)")
    l_max: float = Field(default=3500.0, description="骨材跨距 l 上限 (mm)")
    l_step: float = Field(default=10.0, description="骨材跨距步长 (mm)")
    b_min: float = Field(default=400.0, description="骨材间距 b 下限 (mm)")
    b_max: float = Field(default=800.0, description="骨材间距 b 上限 (mm)")
    b_step: float = Field(default=5.0, description="骨材间距步长 (mm)")

    # 规范强度与应力默认参数
    reh: float = Field(default=235.0, description="屈服极限 ReH (N/mm²)")
    sigmahg: float = Field(default=80.0, description="船体梁正应力 σhg (N/mm²)")
    alphas: float = Field(default=1.0, description="骨材 αs")
    betas: float = Field(default=0.95, description="骨材 βs")
    cs_max: float = Field(default=0.85, description="骨材 Cs_max")
    alphaa: float = Field(default=1.0, description="甲板 αa")
    betaa: float = Field(default=1.90, description="甲板 βa")
    ca_max: float = Field(default=1.80, description="甲板 Ca_max")
    g: float = Field(default=9.81, description="重力加速度 g (m/s²)")
    az: float = Field(default=4.5, description="海浪垂向加速度 az (m/s²)")

    # 算法参数
    pop_size: int = Field(default=80, description="种群数量")
    gen_max: int = Field(default=25, description="最大迭代代数")

    # 载荷表
    loads: List[WheelLoadItem] = Field(default_factory=list, description="各甲板载荷工况清单")


class ManualCheckInput(BaseModel):
    """自定义截面规范校核输入参数"""
    l: float = Field(default=2400.0, description="骨材跨长 l (mm)")
    b: float = Field(default=600.0, description="骨材间距 b (mm)")
    t_act: float = Field(default=16.0, description="甲板毛板厚 t_act (mm)")
    bhw: float = Field(default=200.0, description="球扁钢高度 bhw (mm)")
    btw: float = Field(default=10.0, description="球扁钢腹板厚度 btw (mm)")
    tc_plate: float = Field(default=1.5, description="板厚腐蚀余量 tc_plate (mm)")
    tc_stiff: float = Field(default=1.0, description="骨材腐蚀余量 tc_stiff (mm)")
    D: float = Field(default=30.0, description="甲板宽度 B (m)")
    state: int = Field(default=1, description="设计工况 (1: 港内 AC-I, 2: 海上 AC-II)")
    g: float = Field(default=9.81, description="重力加速度 (m/s²)")
    az: float = Field(default=4.5, description="垂向加速度 (m/s²)")

    # 关联载荷
    selected_load: Optional[WheelLoadItem] = Field(default=None, description="选用的载荷工况")

    # 全局回退参数
    global_reh: float = Field(default=235.0)
    global_sigmahg: float = Field(default=80.0)
    global_alphas: float = Field(default=1.0)
    global_betas: float = Field(default=0.95)
    global_cs_max: float = Field(default=0.85)
    global_alphaa: float = Field(default=1.0)
    global_betaa: float = Field(default=1.90)
    global_ca_max: float = Field(default=1.80)


class ManualCheckResultRow(BaseModel):
    cond: str
    req_Z: float
    act_Z: float
    z_res: str
    z_pass: bool
    req_t: float
    act_t_net: float
    act_t_gross: float
    t_res: str
    t_pass: bool


class ManualCheckResponse(BaseModel):
    success: bool
    all_pass: bool
    badge_text: str
    badge_color: str
    rows: List[ManualCheckResultRow]
    report: str


class EnvelopeItem(BaseModel):
    deck: str
    cases_count: int
    cases_summary: str
    req_z_env: float
    act_z: float
    safe_gross_thickness: str
    safe_net_thickness: str
    safe_stiffener: str
    safe_weight: float
    perp_thickness: str
    perp_stiffener: str
    perp_weight: float
    para_thickness: str
    para_stiffener: str
    para_weight: float
    tc_plate: float
    tc_stiff: float
    n_stiff: int


class CaseDetailItem(BaseModel):
    case_no: int
    deck_name: str
    deck_level: str
    Q: float
    n0: int
    a1: float
    b1: float
    reh: float
    sigmahg: float
    az: float
    req_z: float
    req_t_net: float
    act_z: float
    safe_thickness: str
    safe_net_thickness: str
    safe_stiffener: str
    safe_weight: float
    perp_thickness: str
    perp_stiffener: str
    para_thickness: str
    para_stiffener: str


class OptimizationCandidate(BaseModel):
    rank: int
    l: float
    b: float
    total_weight: float
    envelopes: List[EnvelopeItem]
    cases: List[CaseDetailItem]
    report: str
    summary_lines: List[str]


class OptimizationResponse(BaseModel):
    success: bool
    badge_text: str
    badge_color: str
    candidates: List[OptimizationCandidate]
    history: Dict[str, Any]
    message: Optional[str] = None


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # "queued", "running", "done", "error"
    progress_phase: Optional[str] = None
    gen: Optional[int] = None
    gen_max: Optional[int] = None
    best_mass: Optional[float] = None
    result: Optional[OptimizationResponse] = None
    error: Optional[str] = None


class ProjectProfile(BaseModel):
    """方案整体存档模型，支持双向导入与导出"""
    profile_name: str = Field(default="Default Vehicle Deck Profile")
    version: str = Field(default="1.0.0")
    optimization: OptimizationInput
    manual_check: ManualCheckInput


class DocxExportRequest(BaseModel):
    candidate: OptimizationCandidate
    optimization_input: Optional[OptimizationInput] = None
    title: Optional[str] = "车辆甲板结构尺寸优化计算书"


class ManualDocxExportRequest(BaseModel):
    input_data: ManualCheckInput
    result_data: ManualCheckResponse


class MarkdownExportRequest(BaseModel):
    markdown_content: str
    filename: Optional[str] = "vehicle_deck_calculation_report.md"

