# -*- coding: utf-8 -*-
"""
Report Export Endpoints (Excel .xlsx, Word .docx, Markdown .md)
"""
import urllib.parse
from typing import List
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, Response

from Wheeldeck.backend.models import (
    OptimizationCandidate,
    DocxExportRequest,
    ManualDocxExportRequest,
    MarkdownExportRequest,
)
from Wheeldeck.backend.service import (
    generate_excel_bytes,
    generate_docx_report,
    generate_manual_docx_report,
)

router = APIRouter(prefix="/api/export", tags=["Export"])


@router.post("/excel")
def export_results_excel(candidates: List[OptimizationCandidate]):
    """导出遗传算法寻优结论为标准专业 Excel 计算报告 (.xlsx)"""
    if not candidates:
        raise HTTPException(status_code=400, detail="无可选优化方案，无法生成 Excel 报告")
    try:
        out_stream = generate_excel_bytes(candidates)
        return StreamingResponse(
            out_stream,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": 'attachment; filename="vehicle_deck_wheel_loading_optimization.xlsx"'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成 Excel 报告失败: {e}")


@router.post("/docx")
def export_results_docx(request: DocxExportRequest):
    """导出指定最优方案的专业 Word 格式规范计算书 (.docx)"""
    try:
        stream = generate_docx_report(request.candidate, request.optimization_input)
        ascii_fn = f"vehicle_deck_optimization_rank_{request.candidate.rank}.docx"
        utf8_fn = urllib.parse.quote(f"车辆甲板构件寻优计算书_Rank{request.candidate.rank}.docx")
        return StreamingResponse(
            stream,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{ascii_fn}"; filename*=UTF-8\'\'{utf8_fn}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成 Word 报告失败: {e}")


@router.post("/docx-manual")
def export_manual_results_docx(request: ManualDocxExportRequest):
    """导出自定义截面校核的专业 Word 格式规范计算书 (.docx)"""
    try:
        stream = generate_manual_docx_report(request.input_data, request.result_data)
        ascii_fn = "vehicle_deck_manual_check_report.docx"
        utf8_fn = urllib.parse.quote("车辆甲板自定义截面校核书.docx")
        return StreamingResponse(
            stream,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{ascii_fn}"; filename*=UTF-8\'\'{utf8_fn}'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成 Word 报告失败: {e}")


@router.post("/markdown")
def export_markdown_file(request: MarkdownExportRequest):
    """导出包含 LaTeX 公式与红蓝参数区分的规范校核 Markdown 文件 (.md)"""
    filename = request.filename or "vehicle_deck_calculation_report.md"
    ascii_fn = "vehicle_deck_calculation_report.md"
    utf8_fn = urllib.parse.quote(filename)
    return Response(
        content=request.markdown_content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_fn}"; filename*=UTF-8\'\'{utf8_fn}'
        }
    )
