# -*- coding: utf-8 -*-
"""
Report Export Router for Bottom Slamming Module
Provides:
1. POST /api/export/docx: Generates professional Word (.docx) calculation book
2. POST /api/export/markdown: Exports LaTeX-enhanced Markdown calculation report
"""
from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, Response
from BottomSlamming.backend.models import DocxExportRequest, MarkdownExportRequest
from BottomSlamming.backend.service import generate_bottom_slamming_docx

router = APIRouter(prefix="/api/export", tags=["Report Export"])


@router.post("/docx")
def export_docx(req: DocxExportRequest):
    """导出专业 Word (.docx) 规范计算书"""
    try:
        buf = generate_bottom_slamming_docx(
            submodule=req.submodule,
            title=req.title,
            input_data=req.input_data,
            result_data=req.result_data,
        )
        filename = f"BottomSlamming_{req.submodule}_Report.docx"
        encoded_filename = quote(filename)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Word 报告生成失败: {e}")


@router.post("/markdown")
def export_markdown(req: MarkdownExportRequest):
    """导出 Markdown 规范计算书 (.md)"""
    try:
        filename = req.filename if req.filename.endswith(".md") else f"{req.filename}.md"
        encoded_filename = quote(filename)
        return Response(
            content=req.markdown_content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Markdown 报告导出失败: {e}")

