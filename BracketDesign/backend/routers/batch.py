# -*- coding: utf-8 -*-
"""
Batch Processing & Excel Template Endpoints for BracketDesign Module
"""
import io
import urllib.parse
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Response
from fastapi.responses import StreamingResponse
import pandas as pd

from BracketDesign.backend.models import BatchCalculateRequest
from BracketDesign.backend.service import (
    generate_excel_template,
    run_batch_calculation,
    export_batch_results_excel,
    generate_bracket_batch_template,
    process_bracket_batch_calculation,
)

router = APIRouter(prefix="/api/batch", tags=["Batch Processing"])


@router.get("/template", summary="下载指定子功能或全部的批量 Excel 模板")
def download_template(submodule: str = Query("end_bracket", description="子功能标识: end_bracket / bracket_check / tripping_bracket / section_properties / all")):
    try:
        buf = generate_excel_template(submodule)
        filename = f"Bracket_{submodule}_Template.xlsx"
        encoded_name = urllib.parse.quote(filename)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{encoded_name}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"模板生成失败: {e}")


@router.post("/calculate", summary="基于 JSON 数据的批量计算")
def api_batch_calculate(req: BatchCalculateRequest):
    try:
        results = run_batch_calculation(req.submodule, req.items)
        return {
            "status": "success",
            "submodule": req.submodule,
            "total_count": len(results),
            "data": results,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算失败: {e}")


@router.post("/upload", summary="上传 Excel/CSV 执行批量计算并返回结果")
async def upload_batch_file(
    file: UploadFile = File(...),
    submodule: str = Query("end_bracket", description="子功能标识: end_bracket / bracket_check / tripping_bracket / section_properties")
):
    try:
        content = await file.read()
        fname = file.filename.lower() if file.filename else ""
        if fname.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        else:
            df = pd.read_excel(io.BytesIO(content))

        df = df.dropna(how="all")
        df = df.where(pd.notnull(df), None)
        records = df.to_dict(orient="records")
        results = run_batch_calculation(submodule, records)
        return {
            "status": "success",
            "filename": file.filename,
            "submodule": submodule,
            "count": len(results),
            "data": results,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"解析或批量计算文件失败: {e}")


@router.post("/export_excel", summary="将批量计算结果导出为标准 Excel 文件")
def export_results_excel(req: BatchCalculateRequest):
    if not req.items:
        raise HTTPException(status_code=400, detail="无有效计算结果数据，无法生成 Excel 报告")
    try:
        buf = export_batch_results_excel(req.submodule, req.items)
        filename = f"Bracket_{req.submodule}_Calculated.xlsx"
        encoded_name = urllib.parse.quote(filename)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{encoded_name}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"生成结果 Excel 失败: {e}")


# 兼容老版上传直接返回流式 Excel 的接口
@router.post("/calculate-legacy", summary="老版上传 Excel 并直接下载结果文件")
async def batch_calculate_legacy(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        res_bytes = process_bracket_batch_calculation(file_bytes)
        return Response(
            content=res_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=Bracket_Calculated_Result.xlsx"}
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算失败: {e}")
