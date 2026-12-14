# -*- coding: utf-8 -*-
"""
Single-Case Calculation Endpoints for Minimum Scantling Thickness Module
"""
from fastapi import APIRouter, HTTPException
from MinThickness.backend.models import (
    PlatingScantlingInput,
    PSMScantlingInput,
    StiffenerScantlingInput,
    PSMWebStiffenerInput,
    SectionPropertiesInput,
    GlobalScantlingTablesRequest,
    CalculationResponse,
)
from MinThickness.backend.service import (
    get_global_scantling_tables,
    calculate_plating,
    calculate_psm,
    calculate_stiffener,
    calculate_psm_web_stiffener,
    calculate_section_properties,
)

router = APIRouter(prefix="/api/calculate", tags=["Single Calculation"])


@router.post("/global-tables", response_model=CalculationResponse)
def get_global_tables(data: GlobalScantlingTablesRequest):
    """获取全船 17 项外板/舱壁、9 项 PSM、10 项骨材最小板厚实时总览表"""
    try:
        res = get_global_scantling_tables(L=data.L, k=data.k, ReH=data.ReH or 235.0)
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"生成规范总览表失败: {e}")


@router.post("/plating", response_model=CalculationResponse)
def calc_plating(data: PlatingScantlingInput):
    """校核外壳及舱壁板格最小净厚度 (DNV Pt.3 Ch.6 Sec.3 Table 1 & Table 2)"""
    try:
        res = calculate_plating(
            element=data.element,
            location=data.location,
            L=data.L,
            k=data.k,
            ReH=data.ReH,
            tc=data.tc,
            t_act=data.t_act,
            t_gr_act=data.t_gr_act
        )
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"板格最小厚度校核失败: {e}")


@router.post("/psm", response_model=CalculationResponse)
def calc_psm(data: PSMScantlingInput):
    """校核主要支撑构件 PSM 最小板厚与受压屈曲 (DNV Pt.3 Ch.6 Sec.5 & Pt.3 Ch.8 Sec.2)"""
    try:
        res = calculate_psm(
            element_desc=data.element_desc,
            L=data.L,
            k=data.k,
            ReH=data.ReH,
            tc=data.tc,
            tw_act=data.tw_act,
            check_buckling=data.check_buckling,
            sw=data.sw,
            cw_type=data.cw_type,
            ptype=data.ptype,
            bf_out=data.bf_out,
            tf_act=data.tf_act,
            cf_cond=data.cf_cond
        )
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM最小厚度及屈曲校核失败: {e}")


@router.post("/stiffener", response_model=CalculationResponse)
def calc_stiffener(data: StiffenerScantlingInput):
    """校核骨材与防倾肘板最小净厚度与局部受压屈曲 (DNV Pt.3 Ch.6 Sec.4 & Pt.3 Ch.8 Sec.2)"""
    try:
        res = calculate_stiffener(
            location=data.location,
            L=data.L,
            k=data.k,
            ReH=data.ReH,
            tc=data.tc,
            tw_act=data.tw_act,
            check_buckling=data.check_buckling,
            ptype=data.ptype,
            hw=data.hw,
            bf_out=data.bf_out,
            tf_act=data.tf_act,
            cf_cond=data.cf_cond,
            cw_cond=data.cw_cond
        )
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"骨材最小厚度校核失败: {e}")


@router.post("/psm-web", response_model=CalculationResponse)
def calc_psm_web(data: PSMWebStiffenerInput):
    """校核 PSM 腹板加强筋刚度与最优型材推荐 (DNV Pt.3 Ch.8 Sec.2)"""
    try:
        res = calculate_psm_web_stiffener(
            arrangement=data.arrangement,
            ReH=data.ReH,
            L=data.L,
            k=data.k,
            l_span=data.l_span,
            s_spacing=data.s_spacing,
            c_ratio=data.c_ratio,
            psm_type_sel=data.psm_type_sel,
            tw_psm=data.tw_psm,
            iter_ptype=data.iter_ptype,
            iter_cf_cond=data.iter_cf_cond,
            iter_cw_cond=data.iter_cw_cond,
            manual_check=data.manual_check,
            manual_hw=data.manual_hw,
            manual_tw=data.manual_tw,
            manual_bf=data.manual_bf,
            manual_tf=data.manual_tf
        )
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"PSM 腹板加强筋刚度校核失败: {e}")


@router.post("/section", response_model=CalculationResponse)
def calc_section(data: SectionPropertiesInput):
    """计算骨材组合剖面几何与截面模数力学特性 (含 DNV 球扁钢映射算法)"""
    try:
        res = calculate_section_properties(
            ptype=data.ptype,
            b=data.b,
            t_deck=data.t_deck,
            hp_bhw=data.hp_bhw,
            hp_btw=data.hp_btw,
            hw=data.hw,
            tw=data.tw,
            bf=data.bf,
            tf=data.tf
        )
        return CalculationResponse(data=res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"组合剖面力学计算失败: {e}")
