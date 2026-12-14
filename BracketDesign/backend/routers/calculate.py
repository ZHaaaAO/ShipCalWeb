# -*- coding: utf-8 -*-
"""
Calculation API Router for BracketDesign Module
"""
from fastapi import APIRouter, HTTPException
from BracketDesign.backend.models import (
    EndBracketDesignInput,
    BracketCheckInput,
    TrippingBracketInput,
    SectionPropertiesInput,
    RoundedDesignRequest,
    CalcResponse,
)
from BracketDesign.backend.service import (
    design_end_bracket,
    check_existing_bracket,
    design_tripping_bracket,
    calculate_section_properties,
    calculate_rounded_design_service,
    generate_end_bracket_markdown,
    generate_bracket_check_markdown,
    generate_tripping_markdown,
    generate_section_markdown,
)

router = APIRouter(prefix="/api/calculate", tags=["Calculation"])


@router.post("/end-bracket", response_model=CalcResponse, summary="端部肘板推荐设计")
def api_end_bracket_design(inp: EndBracketDesignInput):
    try:
        data = design_end_bracket(inp)
        md = generate_end_bracket_markdown(inp, data)
        return CalcResponse(message="端部肘板设计计算完成", data=data, markdown_report=md)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/rounded-design", summary="端部肘板工程圆整初步设计")
def api_rounded_design(req: RoundedDesignRequest):
    try:
        data = calculate_rounded_design_service(
            req.input_data,
            arm_inc=req.arm_increment,
            thick_inc=req.thickness_increment,
            edge_h_inc=req.edge_height_increment,
            edge_t_inc=req.edge_thickness_increment,
        )
        return {"status": "success", "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/bracket-check", response_model=CalcResponse, summary="现有肘板合规校核")
def api_bracket_check(inp: BracketCheckInput):
    try:
        data = check_existing_bracket(inp)
        md = generate_bracket_check_markdown(inp, data)
        return CalcResponse(message="肘板方案校核完成", data=data, markdown_report=md)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tripping-bracket", response_model=CalcResponse, summary="防倾肘板设计与选型")
def api_tripping_bracket_design(inp: TrippingBracketInput):
    try:
        data = design_tripping_bracket(inp)
        md = generate_tripping_markdown(inp, data)
        return CalcResponse(message="防倾肘板计算完成", data=data, markdown_report=md)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/section-properties", response_model=CalcResponse, summary="组合截面力学特性分析")
def api_section_properties(inp: SectionPropertiesInput):
    try:
        data = calculate_section_properties(inp)
        md = generate_section_markdown(inp, data)
        return CalcResponse(message="截面几何与力学特性计算完成", data=data, markdown_report=md)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
