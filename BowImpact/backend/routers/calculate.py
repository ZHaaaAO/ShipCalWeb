# -*- coding: utf-8 -*-
"""
Single-Case Calculation Endpoints for Bow Impact Assessment
"""
from fastapi import APIRouter, HTTPException
from BowImpact.backend.models import (
    BowImpactPressureInput,
    BowPlatingInput,
    BowStiffenerInput,
    BowPSMInput,
    DeriveZInput,
    PSMDeriveAshrInput,
    CalculationResponse,
)
from BowImpact.backend.service import calculate_submodule, derive_stiffener_z, derive_psm_ashr

router = APIRouter(prefix="/api/calculate", tags=["Single Calculation"])


@router.post("/pressure", response_model=CalculationResponse)
def calc_pressure(data: BowImpactPressureInput):
    """计算艏部外飘冲击压力 P_FB (DNV Pt.3 Ch.10 Sec.1 [3.1])"""
    try:
        res = calculate_submodule("bow_impact_pressure", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"艏部冲击压力计算失败: {e}")


@router.post("/plating", response_model=CalculationResponse)
def calc_plating(data: BowPlatingInput):
    """校核艏部外板厚度 (DNV Pt.3 Ch.10 Sec.1 [3.2])"""
    try:
        res = calculate_submodule("bow_plating_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"外板厚度校核失败: {e}")


@router.post("/stiffener", response_model=CalculationResponse)
def calc_stiffener(data: BowStiffenerInput):
    """校核艏部纵骨与舷墙撑板 (DNV Pt.3 Ch.10 Sec.1 [3.3])"""
    try:
        res = calculate_submodule("bow_stiffener_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"骨材尺寸校核失败: {e}")


@router.post("/stiffener-derive-z", response_model=CalculationResponse)
def calc_stiffener_derive_z(data: DeriveZInput):
    """根据型材尺寸自动推导有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.1 [1.4.5])"""
    try:
        res = derive_stiffener_z(data)
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"塑性模数推导失败: {e}")


@router.post("/psm", response_model=CalculationResponse)
def calc_psm(data: BowPSMInput):
    """校核艏部主要支撑构件 PSM (DNV Pt.3 Ch.10 Sec.1 [3.4])"""
    try:
        res = calculate_submodule("bow_psm_scantling", data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM尺寸校核失败: {e}")


@router.post("/psm-derive-ashr", response_model=CalculationResponse)
def calc_psm_derive_ashr(data: PSMDeriveAshrInput):
    """根据腹板、带板与翼缘尺寸推导主要支撑构件剪切面积与截面模数 (DNV Pt.3 Ch.3 Sec.7 [1.4.6])"""
    try:
        res = derive_psm_ashr(data.model_dump())
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM截面特性推导失败: {e}")
