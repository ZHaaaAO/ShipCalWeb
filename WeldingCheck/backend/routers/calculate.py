# -*- coding: utf-8 -*-
"""
Calculation API Router for WeldingCheck Module
"""
from fastapi import APIRouter, HTTPException
from WeldingCheck.backend.models import (
    WeldGeneralInput,
    WeldStiffenerPsmInput,
    WeldDirectCalcInput,
    WeldSpecialDetailsInput,
    WeldJointDecisionInput,
    CalcResponse,
)
from WeldingCheck.backend.service import (
    check_weld_general,
    check_weld_stiffener_psm,
    check_weld_direct_calc,
    check_weld_special_details,
    check_weld_joint_decision,
)

router = APIRouter(prefix="/api/calculate", tags=["Calculation"])


@router.post("/general", response_model=CalcResponse, summary="常规角焊缝尺寸校核")
def api_weld_general(inp: WeldGeneralInput):
    try:
        data = check_weld_general(inp)
        return CalcResponse(message="常规角焊缝计算完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/stiffener-psm", response_model=CalcResponse, summary="骨材与PSM连接焊缝")
def api_weld_stiffener_psm(inp: WeldStiffenerPsmInput):
    try:
        data = check_weld_stiffener_psm(inp)
        return CalcResponse(message="扶强材与PSM相交连接焊缝计算完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/direct-calc", response_model=CalcResponse, summary="焊缝应力直接计算")
def api_weld_direct_calc(inp: WeldDirectCalcInput):
    try:
        data = check_weld_direct_calc(inp)
        return CalcResponse(message="焊缝截面应力直接计算完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/special-details", response_model=CalcResponse, summary="专项构件节点构造焊")
def api_weld_special_details(inp: WeldSpecialDetailsInput):
    try:
        data = check_weld_special_details(inp)
        return CalcResponse(message="专项构件节点构造焊缝计算完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/joint-decision", response_model=CalcResponse, summary="焊缝形式与熔透等级决策")
def api_weld_joint_decision(inp: WeldJointDecisionInput):
    try:
        data = check_weld_joint_decision(inp)
        return CalcResponse(message="焊缝形式决策推荐完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
