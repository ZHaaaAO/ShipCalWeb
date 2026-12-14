# -*- coding: utf-8 -*-
"""
Batch API Router for WeldingCheck Module
"""
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import Response
from WeldingCheck.backend.service import (
    generate_welding_batch_template,
    process_welding_batch_calculation,
)

router = APIRouter(prefix="/api/batch", tags=["Batch"])


@router.get("/template", summary="下载焊接校核批量计算 Excel 模板")
def download_batch_template(submodule: Optional[str] = Query(None, description="子模块标识，如 general, stiffener-psm 等")):
    try:
        content = generate_welding_batch_template(submodule=submodule)
        fname = f"Welding_Batch_Template_{submodule}.xlsx" if submodule else "Welding_Check_Batch_Template.xlsx"
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={fname}"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"模板生成失败: {e}")


@router.post("/calculate", summary="上传 Excel 并执行批量焊接校核计算")
async def batch_calculate(file: UploadFile = File(...), submodule: Optional[str] = Query(None)):
    try:
        file_bytes = await file.read()
        res = process_welding_batch_calculation(file_bytes, target_submodule=submodule)
        excel_bytes = res["excel_bytes"] if isinstance(res, dict) else res
        fname = f"Welding_Calculated_{submodule or 'Result'}.xlsx"
        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={fname}"}
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算失败: {e}")


@router.post("/parse", summary="上传 Excel 并返回解析计算后的多表结构化数据")
async def batch_parse(file: UploadFile = File(...), submodule: Optional[str] = Query(None)):
    try:
        file_bytes = await file.read()
        res = process_welding_batch_calculation(file_bytes, target_submodule=submodule)
        sheets_data = res["sheets"] if isinstance(res, dict) else {}
        return {
            "status": "success",
            "message": "批量解析计算完成",
            "data": {
                "sheets": sheets_data
            }
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量解析计算失败: {e}")
