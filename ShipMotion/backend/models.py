# -*- coding: utf-8 -*-
"""
Pydantic Data Models for Ship Motions & Accelerations Module (ShipMotion)
DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# 1. 单点空间运动与动态加速度计算输入参数模型
# =============================================================================
class ShipAccelerationInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    # 空间计算点位置坐标
    x: float = Field(50.0, description="距艉垂线 AP 纵向距离 (m)")
    y: float = Field(10.0, description="距中纵剖面 CL 横向距离 (m)")
    z: float = Field(12.0, description="距基线 BL 垂向距离 (m)")

    # 船舶主尺度与浮性参数
    L: float = Field(180.0, ge=5.0, le=600.0, description="规范船长 L (m)")
    B: float = Field(32.2, ge=2.0, le=100.0, description="船体型宽 B (m)")
    D: float = Field(19.0, ge=1.0, le=60.0, description="船体型深 D (m)")
    T_sc: float = Field(11.0, ge=0.5, le=40.0, description="夏季吃水 T_SC (m)")
    T_lc: float = Field(9.0, ge=0.5, le=40.0, description="评估工况吃水 T_LC (m)")
    Delta: Optional[float] = Field(None, gt=0, description="设计排水量 Delta (t，留空自动按主尺度估算)")
    Cb: Optional[float] = Field(None, ge=0.1, le=1.2, description="方形系数 C_B (留空按排水量或经验值估算)")

    # 稳性与控制参数 (依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1.1] Page 28)
    GM: Optional[float] = Field(None, description="初稳性高 GM (m，留空按一般船舶默认 0.07*B；油船 0.12*B，集装箱船 0.05~0.11*B，最小 0.05*B)")
    kr: Optional[float] = Field(None, description="横摇惯性半径 kr (m，留空按一般船舶默认 0.39*B；压载油船 0.35*B)")
    f_ps: float = Field(1.0, ge=0.5, le=1.0, description="航行工况系数 f_ps (极值工况取 1.0，疲劳评估取 0.5)")
    f_BK: float = Field(1.0, description="舭龙骨系数 f_BK (设有舭龙骨取 1.0，未设取 1.2)")
    is_fatigue: bool = Field(False, description="是否为疲劳评估工况 (默认 False)")


# =============================================================================
# 2. 标准通用计算响应模型
# =============================================================================
class CalculationResponse(BaseModel):
    code: int = 200
    status: str = "success"
    message: str = "计算成功"
    data: Dict[str, Any]


# =============================================================================
# 3. 规范计算书导出请求模型
# =============================================================================
class DocxExportRequest(BaseModel):
    title: str = Field("船舶运动与空间加速度场规范计算书", description="文档主标题")
    input_data: Dict[str, Any] = Field(default_factory=dict, description="输入参数字典")
    result_data: Dict[str, Any] = Field(default_factory=dict, description="计算结果字典")
    report_md: Optional[str] = Field("", description="Markdown 格式计算书源码")


class MarkdownExportRequest(BaseModel):
    filename: str = Field("ShipMotion_Report.md", description="导出的 Markdown 文件名")
    markdown_content: str = Field(..., description="Markdown 文本内容")
