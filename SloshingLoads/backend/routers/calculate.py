# -*- coding: utf-8 -*-
"""
Single-Case Calculation Endpoints for Sloshing Loads Assessment Module
"""
from fastapi import APIRouter, HTTPException
from SloshingLoads.backend.models import (
    SloshingPressureInput,
    LargeTankImpactInput,
    SloshingPlatingInput,
    SloshingStiffenerInput,
    DeriveZInput,
    CalculationResponse,
)
from SloshingLoads.backend.service import calculate_submodule, derive_stiffener_z

router = APIRouter(prefix="/api/calculate", tags=["Single Calculation"])


@router.post("/pressure", response_model=CalculationResponse)
def calc_pressure(data: SloshingPressureInput):
    """计算液舱晃荡设计压力 P_slh (DNV Pt.3 Ch.10 Sec.4 [1] & [2])"""
    try:
        res = calculate_submodule("sloshing_pressure", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"液舱晃荡设计压力计算失败: {e}")


@router.post("/large_tank", response_model=CalculationResponse)
def calc_large_tank(data: LargeTankImpactInput):
    """计算大型液舱冲击压力与液体共振 (DNV Pt.3 Ch.10 Sec.4 [2])"""
    try:
        res = calculate_submodule("large_tank_impact", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"大型液舱冲击载荷评估失败: {e}")


@router.post("/plating", response_model=CalculationResponse)
def calc_plating(data: SloshingPlatingInput):
    """校核晃荡与冲击外板/舱壁板格厚度 (DNV Pt.3 Ch.10 Sec.4 [3.1.1] & [3.2.2])"""
    try:
        res = calculate_submodule("sloshing_plating_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"舱壁板格厚度校核失败: {e}")


@router.post("/stiffener", response_model=CalculationResponse)
def calc_stiffener(data: SloshingStiffenerInput):
    """校核晃荡与冲击骨材截面模数、防倾肘板及支撑构件 (DNV Pt.3 Ch.10 Sec.4 [3.1.2], [3.1.3], [3.2.3], [3.2.5])"""
    try:
        res = calculate_submodule("sloshing_stiffener_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"骨材与支撑构件校核失败: {e}")


@router.post("/stiffener-derive-z", response_model=CalculationResponse)
def calc_stiffener_derive_z(data: DeriveZInput):
    """根据型材几何尺寸推导有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.1 [1.4.5])"""
    try:
        res = derive_stiffener_z(data)
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"截面模数推导失败: {e}")
