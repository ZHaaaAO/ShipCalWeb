# -*- coding: utf-8 -*-
"""
Batch Processing & Excel Template Endpoints for Stern Slamming Assessment
"""
import io
import urllib.parse
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
import pandas as pd

from SternSlamming.backend.models import BatchCalculateRequest
from SternSlamming.backend.service import (
    generate_excel_template,
    run_batch_calculation,
    export_batch_results_excel,
)

router = APIRouter(prefix="/api/batch", tags=["Batch Processing"])


@router.get("/template")
def download_template(submodule: str = Query("pressure", description="子功能标识: pressure / plating / stiffener / psm")):
    """动态生成并下载指定子功能的空白标准 Excel 模板 (.xlsx)"""
    try:
        buf = generate_excel_template(submodule)
        filename = f"stern_slamming_{submodule}_template.xlsx"
        encoded_name = urllib.parse.quote(filename)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{encoded_name}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"生成 Excel 模板失败: {e}")


@router.post("/calculate")
def batch_calculate(req: BatchCalculateRequest):
    """基于 JSON 数组的多工况批量计算"""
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


@router.post("/upload")
async def upload_batch_file(
    file: UploadFile = File(...),
    submodule: str = Query("pressure", description="子功能标识: pressure / plating / stiffener / psm")
):
    """上传 Excel (.xlsx/.xls) 或 CSV 文件执行批量计算并即时返回结果"""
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


@router.post("/export_excel")
@router.post("/export")
def export_results_excel(req: BatchCalculateRequest):
    """将批量计算结果导出为标准 Excel 计算报告 (.xlsx)"""
    items_to_export = req.items or getattr(req, "results", None)
    if not items_to_export:
        raise HTTPException(status_code=400, detail="无有效计算结果数据，无法生成 Excel 报告")
    try:
        buf = export_batch_results_excel(req.submodule, items_to_export)
        filename = f"stern_slamming_{req.submodule}_calculated.xlsx"
        encoded_name = urllib.parse.quote(filename)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{encoded_name}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出 Excel 报告失败: {e}")
