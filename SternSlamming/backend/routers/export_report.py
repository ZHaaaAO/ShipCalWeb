# -*- coding: utf-8 -*-
"""
Report Export Endpoints for Stern Slamming Assessment
Provides:
1. Professional Word (.docx) calculation report export
2. Markdown calculation report export
"""
from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from SternSlamming.backend.models import ReportExportRequest
from SternSlamming.backend.service import generate_docx_report

router = APIRouter(prefix="/api/export", tags=["Report Export"])


@router.post("/word")
def export_word_report(req: ReportExportRequest):
    """导出专业 Word (.docx) 规范计算书"""
    try:
        buf = generate_docx_report(
            submodule_key=req.submodule,
            inputs=req.inputs,
            results=req.results,
            project_name=req.project_name or "艉部砰击规范计算书",
            author=req.author or "Antigravity Engineer"
        )
        date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"SternSlamming_{req.submodule}_{date_str}.docx"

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
            from SternSlamming.backend.service import calculate_submodule
            calc_res = calculate_submodule(req.submodule, req.inputs)
            md_content = calc_res.get("report_md", "# 艉部砰击规范计算书\n未包含详细推导。")

        date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"SternSlamming_{req.submodule}_{date_str}.md"

        return Response(
            content=md_content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Markdown 报告导出失败: {e}")

