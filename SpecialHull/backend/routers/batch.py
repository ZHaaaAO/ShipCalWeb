# -*- coding: utf-8 -*-
"""
Batch API Router for SpecialHull Module
"""
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Query, HTTPException
from fastapi.responses import Response
from SpecialHull.backend.models import BatchExportExcelRequest
from SpecialHull.backend.service import (
    generate_special_hull_batch_template,
    process_special_hull_batch_calculation,
    run_multisheet_batch_preview,
    generate_submodule_batch_template,
    run_submodule_batch_upload,
    export_submodule_batch_excel,
    normalize_submodule_key,
)

router = APIRouter(prefix="/api/batch", tags=["Batch"])


@router.get("/template", summary="下载专项船体结构批量计算 Excel 模板")
def download_batch_template(submodule: Optional[str] = Query(None, description="子模块标识，不传则返回全模块综合模板")):
    try:
        if submodule:
            norm_key = normalize_submodule_key(submodule)
            content = generate_submodule_batch_template(norm_key)
            filename = f"Special_Hull_{norm_key}_Template.xlsx"
        else:
            content = generate_special_hull_batch_template()
            filename = "Special_Hull_Batch_Template.xlsx"

        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"模板生成失败: {e}")


@router.post("/upload", summary="上传单子模块 Excel 批量计算并返回结果与规范计算书")
async def upload_batch_submodule(
    file: UploadFile = File(...),
    submodule: str = Query("stem-breasthook", description="子模块标识")
):
    try:
        file_bytes = await file.read()
        rows = run_submodule_batch_upload(file_bytes, submodule)
        return {
            "status": "success",
            "submodule": submodule,
            "filename": file.filename,
            "total": len(rows),
            "data": rows
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算与解析失败: {e}")


@router.post("/export_excel", summary="将单子模块的批量计算结果导出为标准 Excel 报告")
def export_batch_excel(req: BatchExportExcelRequest):
    if not req.items:
        raise HTTPException(status_code=400, detail="无有效计算结果数据，无法导出 Excel")
    try:
        content = export_submodule_batch_excel(req.submodule, req.items)
        norm_key = normalize_submodule_key(req.submodule)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=Special_Hull_{norm_key}_Calculated.xlsx"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出 Excel 失败: {e}")


@router.post("/calculate", summary="上传 Excel 并执行批量专项结构校核 (全表回写)")
async def batch_calculate(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        res_bytes = process_special_hull_batch_calculation(file_bytes)
        return Response(
            content=res_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=Special_Hull_Calculated_Result.xlsx"}
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算失败: {e}")


@router.post("/preview", summary="上传多 Sheet Excel 文件并返回多 Sheet 交互式预览与详细计算书数据")
async def batch_preview(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        sheets_data = run_multisheet_batch_preview(file_bytes)
        return {
            "status": "success",
            "filename": file.filename,
            "sheets": sheets_data
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"批量计算与解析预览失败: {e}")


