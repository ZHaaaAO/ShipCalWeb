# -*- coding: utf-8 -*-
"""
Batch API Router for ShipMotion Module
DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
"""
from urllib.parse import quote
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import Response
from ShipMotion.backend.models import CalculationResponse
from ShipMotion.backend.service import (
    generate_motion_batch_template,
    process_motion_batch_calculation,
)

router = APIRouter(prefix="/api/batch", tags=["Batch"])


@router.get("/template", summary="下载空间加速度批量计算 Excel 模板")
def download_batch_template():
    """下载空间多计算点标准 Excel 填报模板"""
    try:
        content = generate_motion_batch_template()
        filename = "Ship_Motion_Acceleration_Batch_Template.xlsx"
        encoded_filename = quote(filename)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"模板生成失败: {e}")


@router.post("/calculate", summary="上传 Excel 执行批量加速度计算并回写下载")
async def batch_calculate(file: UploadFile = File(...)):
    """上传 Excel 表格，计算并直接以 Excel 文件形式回写下载"""
    try:
        file_bytes = await file.read()
        res = process_motion_batch_calculation(file_bytes)
        filename = f"Ship_Motion_Calculated_{file.filename or 'Result.xlsx'}"
        if not filename.endswith(".xlsx"):
            filename += ".xlsx"
        encoded_filename = quote(filename)
        return Response(
            content=res["excel_bytes"],
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算导出失败: {e}")


@router.post("/parse", response_model=CalculationResponse, summary="上传 Excel 执行批量计算并返回前端结构化数据")
async def batch_parse(file: UploadFile = File(...)):
    """上传 Excel 表格，解析并返回 JSON 结构化数据供前端表格与转置视图渲染"""
    try:
        file_bytes = await file.read()
        res = process_motion_batch_calculation(file_bytes)
        return CalculationResponse(
            code=200,
            status="success",
            message=f"成功完成 {res['total_count']} 个空间计算点的批量校核计算",
            data={
                "records": res["records"],
                "total_count": res["total_count"],
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 批量解析计算失败: {e}")
