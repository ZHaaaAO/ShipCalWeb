# -*- coding: utf-8 -*-
"""
Report Export Router for SpecialHull Module
Provides:
1. Professional Word (.docx) calculation report export
2. Markdown calculation report (.md) export
"""
from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from SpecialHull.backend.models import ReportExportRequest
from SpecialHull.backend.service import generate_docx_report, generate_markdown_report

router = APIRouter(prefix="/api/export", tags=["Report Export"])


@router.post("/word")
def export_word_report(req: ReportExportRequest):
    """导出专业 Word (.docx) 规范计算书"""
    try:
        buf = generate_docx_report(
            submodule_key=req.submodule,
            inputs=req.inputs,
            results=req.results,
            project_name=req.project_name or "专项船体结构规范计算书",
            author=req.author or "Antigravity Engineer"
        )
        date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"SpecialHull_{req.submodule}_{date_str}.docx"

        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Word 报告导出失败: {e}")


@router.post("/markdown")
def export_markdown_report(req: ReportExportRequest):
    """导出 Markdown 规范计算书 (.md)"""
    try:
        md_content = req.results.get("report_md", "")
        if not md_content:
            md_content = generate_markdown_report(req.submodule, req.inputs, req.results)

        date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"SpecialHull_{req.submodule}_{date_str}.md"

        return Response(
            content=md_content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Markdown 报告导出失败: {e}")

