# -*- coding: utf-8 -*-
"""
Calculation Endpoints (Manual Check & GA Optimization)
"""
from fastapi import APIRouter, HTTPException
from Wheeldeck.backend.models import (
    ManualCheckInput,
    ManualCheckResponse,
    OptimizationInput,
    OptimizationResponse,
    JobStatusResponse,
)
from Wheeldeck.backend.service import (
    calculate_manual_check,
    run_optimization_sync,
    create_optimization_job,
    get_job_status,
)

router = APIRouter(prefix="/api", tags=["Calculation"])


@router.post("/check/manual", response_model=ManualCheckResponse)
def check_manual(data: ManualCheckInput):
    """执行自定义截面与车轮载荷规范校核"""
    try:
        return calculate_manual_check(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"校核计算失败: {e}")


@router.post("/optimize/sync", response_model=OptimizationResponse)
def optimize_sync(data: OptimizationInput):
    """同步运行遗传算法车轮载荷全局寻优 (适合 API 直接调用或快速测试)"""
    try:
        return run_optimization_sync(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"优化计算异常: {e}")


@router.post("/optimize/start")
def optimize_start(data: OptimizationInput):
    """异步启动遗传算法车轮载荷全局寻优任务，返回 job_id 供轮询进度"""
    try:
        job_id = create_optimization_job(data)
        return {"job_id": job_id, "status": "started", "message": "优化寻优任务已在后台启动"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"启动寻优任务失败: {e}")


@router.get("/optimize/status/{job_id}", response_model=JobStatusResponse)
def optimize_status(job_id: str):
    """轮询异步寻优任务进度与最终结果"""
    res = get_job_status(job_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"任务 {job_id} 不存在或已过期")
    return res

