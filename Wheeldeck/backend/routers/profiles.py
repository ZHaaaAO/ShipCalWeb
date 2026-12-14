# -*- coding: utf-8 -*-
"""
Profile Management, JSON Import/Export & Excel Load Table Parsing
"""
import json
import io
import urllib.parse
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import Response
import pandas as pd

from Wheeldeck.backend.models import (
    ProjectProfile,
    WheelLoadItem,
)
from Wheeldeck.backend.service import get_default_profile

router = APIRouter(prefix="/api/profile", tags=["Profile & Data IO"])


@router.get("/defaults", response_model=ProjectProfile)
def get_defaults():
    """获取系统默认的演示工程方案与载荷参数"""
    return get_default_profile()


@router.post("/export")
def export_profile(profile: ProjectProfile):
    """导出当前方案完整数据为 JSON 文件供下载保存"""
    json_str = profile.model_dump_json(indent=2)
    ascii_filename = "wheeldeck_profile.json"
    encoded_filename = urllib.parse.quote(f"{profile.profile_name}_wheeldeck.json")
    return Response(
        content=json_str,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'
        }
    )


@router.post("/import", response_model=ProjectProfile)
async def import_profile(file: UploadFile = File(...)):
    """上传并导入已保存的方案 JSON 文件"""
    try:
        content = await file.read()
        data = json.loads(content.decode("utf-8"))
        profile = ProjectProfile.model_validate(data)
        return profile
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"解析方案 JSON 文件失败: {e}")


@router.post("/import-excel", response_model=List[WheelLoadItem])
async def import_loads_excel(file: UploadFile = File(...)):
    """从 Excel (.xlsx/.xls) 或 CSV 文件批量导入车轮载荷工况表"""
    try:
        content = await file.read()
        fname = file.filename.lower() if file.filename else ""
        if fname.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        else:
            df = pd.read_excel(io.BytesIO(content))

        df = df.dropna(how="all")
        if df.empty:
            raise ValueError("导入的文件内容为空")

        items = []
        for idx, r in df.iterrows():
            vals = list(r.values)
            first_val = str(vals[0]).strip()
            if not first_val.replace('.', '', 1).isdigit() and len(vals) >= 5:
                dname = first_val
                q_val = float(vals[1])
                n_val = int(float(vals[2]))
                a_val = float(vals[3])
                b_val = float(vals[4])
                rem = vals[5:]
            else:
                dname = f"Deck {idx + 1}"
                q_val = float(vals[0])
                n_val = int(float(vals[1]))
                a_val = float(vals[2])
                b_val = float(vals[3])
                rem = vals[4:]

            reh_val = float(rem[0]) if len(rem) > 0 and pd.notna(rem[0]) else 235.0
            sig_val = float(rem[1]) if len(rem) > 1 and pd.notna(rem[1]) else 80.0
            az_val = float(rem[2]) if len(rem) > 2 and pd.notna(rem[2]) else 4.50
            stiff_s = str(rem[3]) if len(rem) > 3 and pd.notna(rem[3]) else "1.0/0.95/0.85"
            plate_s = str(rem[4]) if len(rem) > 4 and pd.notna(rem[4]) else "1.0/1.90/1.80"

            items.append(WheelLoadItem(
                deck=dname,
                Q=q_val,
                n0=n_val,
                a1=a_val,
                b1=b_val,
                reh=reh_val,
                sigmahg=sig_val,
                az=az_val,
                stiff_coef=stiff_s,
                plate_coef=plate_s
            ))

        return items
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"导入载荷文件异常: {e}")
