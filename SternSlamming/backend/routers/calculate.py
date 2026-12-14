# -*- coding: utf-8 -*-
"""
Single-Case Calculation Endpoints for Stern Slamming Assessment
"""
from fastapi import APIRouter, HTTPException
from SternSlamming.backend.models import (
    SternSlammingPressureInput,
    SternPlatingInput,
    SternStiffenerInput,
    SternPSMInput,
    PSMDeriveAshrInput,
    StiffenerDeriveZInput,
    CalculationResponse,
)
from SternSlamming.backend.service import calculate_submodule, derive_stiffener_z, derive_psm_ashr

router = APIRouter(prefix="/api/calculate", tags=["Single Calculation"])


@router.post("/pressure", response_model=CalculationResponse)
def calc_pressure(data: SternSlammingPressureInput):
    """计算艉部砰击设计压力 P_SS (DNV Pt.3 Ch.4 Sec.5 [2.2])"""
    try:
        res = calculate_submodule("stern_slamming_pressure", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"艉部砰击压力计算失败: {e}")


@router.post("/plating", response_model=CalculationResponse)
def calc_plating(data: SternPlatingInput):
    """校核艉部外板厚度 (DNV Pt.3 Ch.4 Sec.5 [3.1])"""
    try:
        res = calculate_submodule("stern_plating_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"艉部外板厚度校核失败: {e}")


@router.post("/stiffener", response_model=CalculationResponse)
def calc_stiffener(data: SternStiffenerInput):
    """校核艉部纵骨尺寸与应力 (DNV Pt.3 Ch.4 Sec.5 [3.2])"""
    try:
        res = calculate_submodule("stern_stiffener_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"艉部纵骨尺寸校核失败: {e}")


@router.post("/psm", response_model=CalculationResponse)
def calc_psm(data: SternPSMInput):
    """校核艉部主要支撑构件 PSM (DNV Pt.3 Ch.4 Sec.5 [3.3])"""
    try:
        res = calculate_submodule("stern_psm_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"艉部 PSM 尺寸校核失败: {e}")


@router.post("/psm-derive-ashr", response_model=CalculationResponse)
def calc_psm_derive_ashr(data: PSMDeriveAshrInput):
    """根据主要支撑构件截面尺寸推导剪切面积 Ashr-0 与有效剪切面积 Ashr-off (DNV Pt.3 Ch.3 Sec.7 [1.4.6])"""
    try:
        res = derive_psm_ashr(data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM 剪切面积推导失败: {e}")


@router.post("/stiffener-derive-z", response_model=CalculationResponse)
def calc_stiffener_derive_z(data: StiffenerDeriveZInput):
    """根据型材截面几何尺寸推导实际有效净塑性剖面模数 Z_pl (DNV Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5])"""
    try:
        res = derive_stiffener_z(data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"截面模数推导失败: {e}")
