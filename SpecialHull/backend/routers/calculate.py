# -*- coding: utf-8 -*-
"""
Calculation API Router for SpecialHull Module
"""
from fastapi import APIRouter, HTTPException
from SpecialHull.backend.models import (
    StemBreasthookInput,
    PropellerPostInput,
    SeaChestInput,
    ThrusterTunnelInput,
    MachineryFoundationInput,
    BoxCoolerInput,
    BerthingImpactInput,
    WaveBreakerInput,
    StiffenerDeriveZInput,
    CalcResponse,
)
from SpecialHull.backend.service import (
    check_stem_and_breasthook,
    check_propeller_post,
    check_sea_chest,
    check_thruster_tunnel,
    check_machinery_foundation,
    check_box_cooler,
    check_berthing_impact,
    check_wave_breaker,
    derive_stiffener_z,
)

router = APIRouter(prefix="/api/calculate", tags=["Calculation"])


@router.post("/stem-breasthook", response_model=CalcResponse, summary="首柱与制荡隔板校核")
def api_stem_breasthook(inp: StemBreasthookInput):
    try:
        data = check_stem_and_breasthook(inp)
        return CalcResponse(message="首柱与制荡隔板校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/propeller-post", response_model=CalcResponse, summary="螺旋桨柱与轴包校核")
def api_propeller_post(inp: PropellerPostInput):
    try:
        data = check_propeller_post(inp)
        return CalcResponse(message="螺旋桨柱与轴包校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sea-chest", response_model=CalcResponse, summary="海底门箱校核")
def api_sea_chest(inp: SeaChestInput):
    try:
        data = check_sea_chest(inp)
        return CalcResponse(message="海底门箱校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/thruster-tunnel", response_model=CalcResponse, summary="侧推器筒体校核")
def api_thruster_tunnel(inp: ThrusterTunnelInput):
    try:
        data = check_thruster_tunnel(inp)
        return CalcResponse(message="侧推器筒体校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/machinery-foundation", response_model=CalcResponse, summary="机械设备基座校核")
def api_machinery_foundation(inp: MachineryFoundationInput):
    try:
        data = check_machinery_foundation(inp)
        return CalcResponse(message="机械基座与内底板校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/box-cooler", response_model=CalcResponse, summary="箱式冷却器校核")
def api_box_cooler(inp: BoxCoolerInput):
    try:
        data = check_box_cooler(inp)
        return CalcResponse(message="箱式冷却器构件校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/berthing-impact", response_model=CalcResponse, summary="靠泊撞击校核")
def api_berthing_impact(inp: BerthingImpactInput):
    try:
        data = check_berthing_impact(inp)
        return CalcResponse(message="靠泊撞击构件校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/wave-breaker", response_model=CalcResponse, summary="首部防浪墙/破浪板校核")
def api_wave_breaker(inp: WaveBreakerInput):
    try:
        data = check_wave_breaker(inp)
        return CalcResponse(message="防浪墙构件校核完成", data=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/stiffener-derive-z", summary="骨材截面几何净塑性模数在线推导")
def api_stiffener_derive_z(inp: StiffenerDeriveZInput):
    try:
        data = derive_stiffener_z(inp.__dict__)
        return {"status": "success", "message": "推导成功", "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

