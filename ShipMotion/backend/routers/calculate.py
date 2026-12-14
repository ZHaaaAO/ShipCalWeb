# -*- coding: utf-8 -*-
"""
Calculation API Router for ShipMotion Module
DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
"""
from fastapi import APIRouter, HTTPException
from ShipMotion.backend.models import ShipAccelerationInput, CalculationResponse
from ShipMotion.backend.service import calculate_ship_motion_service

router = APIRouter(prefix="/api/calculate", tags=["Calculation"])


@router.post("", response_model=CalculationResponse, summary="空间运动与动态加速度规范校核计算")
@router.post("/acceleration", response_model=CalculationResponse, summary="空间运动与动态加速度规范校核计算 (兼容)")
def api_calculate_motion(inp: ShipAccelerationInput):
    """
    执行船舶运动与空间加速度规范校核计算
    包含：
    1. 船舶横摇与纵摇自然周期及特征角位移
    2. 重心处六自由度平荡、横荡、垂荡加速度与横纵摇角加速度
    3. 空间任意位置点 (x, y, z) 处三向动态包络加速度 (DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1 标准 6 种组合)
    4. 22 种动态载荷工况瞬时加速度全工况明细表与极值统计
    5. 步骤详尽、参数高亮的 Markdown 规范计算书
    """
    try:
        data = calculate_ship_motion_service(inp.model_dump())
        return CalculationResponse(
            code=200,
            status="success",
            message="船舶运动与空间动态加速度校核计算完成",
            data=data,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"船舶运动计算失败: {str(e)}")
