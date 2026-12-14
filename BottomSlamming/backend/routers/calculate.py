# -*- coding: utf-8 -*-
"""
Single-Case Calculation Endpoints for Bottom Slamming Assessment
"""
from fastapi import APIRouter, HTTPException
from BottomSlamming.backend.models import (
    BottomSlammingPressureInput,
    BottomPlatingInput,
    BottomStiffenerInput,
    DeriveZInput,
    BottomPSMInput,
    PSMDeriveAshrInput,
    CalculationResponse,
)
from BottomSlamming.backend.service import calculate_submodule, derive_stiffener_z, derive_psm_ashr

router = APIRouter(prefix="/api/calculate", tags=["Single Calculation"])


@router.post("/pressure", response_model=CalculationResponse)
def calc_pressure(data: BottomSlammingPressureInput):
    """计算底部砰击设计压力 P_SL (DNV Pt.3 Ch.10 Sec.1 [1.1])"""
    try:
        res = calculate_submodule("bottom_slamming_pressure", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"底部砰击压力计算失败: {e}")


@router.post("/plating", response_model=CalculationResponse)
def calc_plating(data: BottomPlatingInput):
    """校核底部外板厚度 (DNV Pt.3 Ch.10 Sec.1 [1.2])"""
    try:
        res = calculate_submodule("bottom_plating_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"底部外板厚度校核失败: {e}")


@router.post("/stiffener", response_model=CalculationResponse)
def calc_stiffener(data: BottomStiffenerInput):
    """校核底部纵骨腹板与塑性模数 (DNV Pt.3 Ch.10 Sec.1 [1.3])"""
    try:
        res = calculate_submodule("bottom_stiffener_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"底部纵骨尺寸校核失败: {e}")


@router.post("/stiffener-derive-z", response_model=CalculationResponse)
def calc_stiffener_derive_z(data: DeriveZInput):
    """根据型材几何尺寸推导有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.1 [1.4.5])"""
    try:
        res = derive_stiffener_z(data)
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"塑性模数推导失败: {e}")


@router.post("/psm-derive-ashr", response_model=CalculationResponse)
def calc_psm_derive_ashr(data: PSMDeriveAshrInput):
    """根据主要支撑构件截面尺寸推导剪切面积 Ashr-0 与有效剪切面积 Ashr-off (DNV Pt.3 Ch.3 Sec.7 [1.4.6])"""
    try:
        res = derive_psm_ashr(data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM 剪切面积推导失败: {e}")


@router.post("/psm", response_model=CalculationResponse)
def calc_psm(data: BottomPSMInput):
    """校核双层底主要支撑构件 PSM (DNV Pt.3 Ch.10 Sec.1 [1.4])"""
    try:
        res = calculate_submodule("bottom_psm_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"双层底PSM尺寸校核失败: {e}")
