"""Workbook-backed ABS calculation data, import, and export helpers."""

from __future__ import annotations

import csv
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from .spreadsheet import WorkbookFormulaEngine


SHEET_NAME = "TANK BHD"


def _default_workbook_path() -> Path:
    candidates = [Path(__file__).resolve().with_name("tank bhd.xlsx")]
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        candidates.append(Path(bundle_root) / "Rule_Calculate" / "ABS" / "tank bhd.xlsx")
    return next((candidate for candidate in candidates if candidate.is_file()), candidates[0])


WORKBOOK_PATH = _default_workbook_path()


@dataclass
class RuleRow:
    """One editable input row bound to a workbook formula profile."""

    row_id: str
    kind: str
    formula_row: int
    name: str
    values: dict[str, Any] = field(default_factory=dict)
    edits: dict[str, Any] = field(default_factory=dict)
    is_reference_row: bool = True
    location: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.location} / {self.name}" if self.location else self.name

    def effective_values(self) -> dict[str, Any]:
        return {**self.values, **self.edits}


PLATING_FIELDS = {
    "s": ("C", "間距 s (mm)"),
    "k": ("D", "材料系数 k"),
    "C1": ("G", "板厚系数 C1"),
    "C2": ("H", "板厚腐蚀/附加 C2"),
    "N": ("N", "空气管顶 N (m)"),
    "Density": ("P", "液体密度 (t/m³)"),
    "Q": ("Q", "舱顶高程 (m)"),
    "R": ("R", "舱底高程 (m)"),
    "S": ("S", "甲板高程 (m)"),
    "T": ("T", "吃水 (m)"),
    "ReH": ("U", "屈服强度 ReH (MPa)"),
}
TOP_BOTTOM_FIELDS = {
    "c": ("D", "系数 c"),
    "s": ("E", "骨材间距 s (m)"),
    "l": ("F", "跨距 l (m)"),
    "N": ("I", "空气管顶 N (m)"),
    "Q": ("J", "材料因数 Q"),
    "Bottom": ("M", "舱底高程 (m)"),
    "Top": ("N", "舱顶高程 (m)"),
    "Density": ("O", "液体密度 (t/m³)"),
    "bending_span": ("P", "肘板弯曲跨距 l1 (m)"),
    "web_depth": ("Q", "腹板深度 dw (mm)"),
    "end_bracket_depth": ("S", "肘板深度 d (mm)"),
}
SIDE_FIELDS = {
    "c": ("D", "系数 c"),
    "s": ("E", "骨材间距 s (m)"),
    "l": ("F", "跨距 l (m)"),
    "N": ("H", "空气管顶 N (m)"),
    "Q": ("J", "材料因数 Q"),
    "Profile": ("K", "型材"),
    "Actual_SM": ("L", "型材实际 SM (cm³)"),
    "Bottom": ("M", "舱底高程 (m)"),
    "Top": ("N", "舱顶高程 (m)"),
    "Density": ("O", "液体密度 (t/m³)"),
    "bending_span": ("P", "肘板弯曲跨距 l1 (m)"),
    "web_depth": ("Q", "腹板深度 dw (mm)"),
    "end_bracket_depth": ("S", "肘板深度 d (mm)"),
}


class BulkheadWorkbook:
    """Read and evaluate the reference workbook's three calculation blocks."""

    def __init__(self, path: str | Path = WORKBOOK_PATH):
        self.path = Path(path)
        self.engine = WorkbookFormulaEngine(self.path)
        if SHEET_NAME not in self.engine.sheet_names:
            raise ValueError(f"参考工作簿中缺少工作表 {SHEET_NAME!r}")
        self.sheet = SHEET_NAME
        self.plating_rows: list[RuleRow] = []
        self.top_bottom_rows: list[RuleRow] = []
        self.side_rows: list[RuleRow] = []
        self.profile_rows: dict[str, dict[str, Any]] = {}
        self._new_record_counter = 0
        self._load_reference_rows()

    def close(self) -> None:
        self.engine.formula_book.close()
        self.engine.cached_book.close()

    def _load_reference_rows(self) -> None:
        ws = self.engine.formula_book[self.sheet]
        # Plating rows: preserve the two-level component/tank labels from A/B.
        for row in range(7, 44):
            if not self._is_numeric(ws[f"C{row}"].value):
                continue
            label_a, label_b = ws[f"A{row}"].value, ws[f"B{row}"].value
            name = " / ".join(str(v).strip() for v in (label_a, label_b) if v not in (None, ""))
            self.plating_rows.append(
                RuleRow(
                    row_id=f"plating_{row}",
                    kind="plating",
                    formula_row=row,
                    name=name or f"Tank plating row {row}",
                    values=self._raw_inputs(row, PLATING_FIELDS),
                )
            )

        # Top/bottom stiffeners. Blank tank labels continue the previous tank.
        current_name = ""
        current_location = ""
        for row in range(51, 68):
            if not self._is_numeric(ws[f"D{row}"].value):
                continue
            if ws[f"B{row}"].value not in (None, ""):
                current_name = str(ws[f"B{row}"].value).strip()
            if ws[f"A{row}"].value not in (None, ""):
                current_location = str(ws[f"A{row}"].value).strip()
            name = current_name or str(ws[f"A{row}"].value or f"Tank stiffener row {row}")
            self.top_bottom_rows.append(
                RuleRow(
                    row_id=f"top_bottom_{row}",
                    kind="top_bottom",
                    formula_row=row,
                    name=name,
                    values=self._raw_inputs(row, TOP_BOTTOM_FIELDS),
                    location=current_location,
                )
            )

        # The actual top/bottom profile schedule is a separate block in the file.
        current_name = ""
        for row in range(72, 84):
            if ws[f"B{row}"].value not in (None, ""):
                current_name = str(ws[f"B{row}"].value).strip()
            name = current_name
            if not name:
                continue
            key = self._name_key(name)
            top_profile = ws[f"D{row}"].value
            bottom_profile = ws[f"G{row}"].value
            self.profile_rows[key] = {
                "name": name,
                "top_profile": top_profile,
                "top_sm": self._as_number(ws[f"E{row}"].value),
                "top_plating": self._as_number(ws[f"F{row}"].value),
                "bottom_profile": bottom_profile,
                "bottom_sm": self._as_number(ws[f"H{row}"].value),
                "bottom_plating": self._as_number(ws[f"I{row}"].value),
            }

        # Side stiffeners.
        current_name = ""
        current_location = ""
        for row in range(86, 106):
            if not self._is_numeric(ws[f"D{row}"].value):
                continue
            if ws[f"B{row}"].value not in (None, ""):
                current_name = str(ws[f"B{row}"].value).strip()
            if ws[f"A{row}"].value not in (None, ""):
                current_location = str(ws[f"A{row}"].value).strip()
            name = current_name or str(ws[f"A{row}"].value or f"Side stiffener row {row}")
            self.side_rows.append(
                RuleRow(
                    row_id=f"side_{row}",
                    kind="side",
                    formula_row=row,
                    name=name,
                    values=self._raw_inputs(row, SIDE_FIELDS),
                    location=current_location,
                )
            )

    @staticmethod
    def is_source_workbook(path: str | Path) -> bool:
        try:
            wb = load_workbook(path, data_only=False, read_only=True)
            if SHEET_NAME not in wb.sheetnames:
                wb.close()
                return False
            ws = wb[SHEET_NAME]
            result = (
                str(ws["C6"].value or "").strip().casefold().startswith("s")
                and str(ws["D6"].value or "").strip().casefold() == "k"
            )
            wb.close()
            return result
        except Exception:
            return False

    def _raw_inputs(self, row: int, fields: dict[str, tuple[str, str]]) -> dict[str, Any]:
        ws = self.engine.formula_book[self.sheet]
        values: dict[str, Any] = {}
        for column, _label in fields.values():
            value = ws[f"{column}{row}"].value
            # Formula inputs (e.g. a span derived from bracket geometry) stay
            # formulas and are resolved by the engine until the user edits them.
            if not (isinstance(value, str) and value.startswith("=")):
                values[column] = value
        return values

    def input_value(self, record: RuleRow, field_name: str) -> Any:
        field_map = self._fields_for(record.kind)
        column = field_map[field_name][0]
        values = record.effective_values()
        if column in values:
            return values[column]
        return self.engine.evaluate_row_cell(self.sheet, record.formula_row, column, values)

    def set_input(self, record: RuleRow, field_name: str, value: Any) -> None:
        column = self._fields_for(record.kind)[field_name][0]
        record.edits[column] = value

    def calculate(self, record: RuleRow) -> dict[str, Any]:
        values = record.effective_values()
        row = record.formula_row
        if record.kind == "plating":
            get = lambda col: self.engine.evaluate_row_cell(self.sheet, row, col, values)
            results = {
                "q": get("E"),
                "h_vert": get("F"),
                "t_side_cal": get("I"),
                "t_side_req": get("J"),
                "h_top": get("K"),
                "t_top_cal": get("L"),
                "t_top_req": get("M"),
                "heads_side": {col: get(col) for col in "VWXY"},
                "heads_top": {col: get(col) for col in ("Z", "AA", "AB", "AC")},
                "name": record.display_name,
                "profile_row": row,
                "formulas": {
                    col: self.engine.raw(self.sheet, f"{col}{row}")
                    for col in ("E", "F", "I", "J", "K", "L", "M", "V", "W", "X", "Y", "Z", "AA", "AB", "AC")
                },
            }
            results["log"] = self._plating_log(record, results)
            return results

        if record.kind == "top_bottom":
            get = lambda col: self.engine.evaluate_row_cell(self.sheet, row, col, values)
            profile = self.profile_for(record.name)
            sm_top, sm_bottom = get("K"), get("L")
            results = {
                "name": record.display_name,
                "h_top": get("G"),
                "h_bottom": get("H"),
                "span": get("F"),
                "web_depth": get("Q"),
                "depth_1_5dw": get("R"),
                "bracket_width": get("T"),
                "effective_span": get("U"),
                "sm_top": sm_top,
                "sm_bottom": sm_bottom,
                "actual_top_sm": profile.get("top_sm"),
                "actual_top_plating": profile.get("top_plating"),
                "actual_bottom_sm": profile.get("bottom_sm"),
                "actual_bottom_plating": profile.get("bottom_plating"),
                "top_profile": profile.get("top_profile"),
                "bottom_profile": profile.get("bottom_profile"),
                "top_ok": self._meets(profile.get("top_sm"), sm_top),
                "bottom_ok": self._meets(profile.get("bottom_sm"), sm_bottom),
                "profile": profile,
                "profile_row": row,
                "log": "",
            }
            results["log"] = self._stiffener_log(record, results, "舱顶/舱底")
            return results

        if record.kind == "side":
            get = lambda col: self.engine.evaluate_row_cell(self.sheet, row, col, values)
            actual_sm = get("L")
            required = get("I")
            results = {
                "name": record.display_name,
                "head": get("G"),
                "bending_span": get("F"),
                "web_depth": get("Q"),
                "depth_1_5dw": get("R"),
                "bracket_width": get("T"),
                "effective_span": get("U"),
                "sm_required": required,
                "profile": get("K"),
                "actual_sm": actual_sm,
                "meets_required": self._meets(actual_sm, required),
                "profile_row": row,
                "log": "",
            }
            results["log"] = self._stiffener_log(record, results, "侧骨材")
            return results
        raise ValueError(f"未知计算分区: {record.kind}")

    def summary_defaults(self) -> dict[str, Any]:
        return {cell: self.engine.raw(self.sheet, cell) for cell in ("X48", "X49", "X50")}

    def calculate_summary(self, inputs: dict[str, Any]) -> dict[str, Any]:
        overrides = {}
        for cell in ("X48", "X49", "X50"):
            value = inputs.get(cell, self.engine.raw(self.sheet, cell))
            try:
                overrides[cell] = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"工作簿汇总参数 {cell} 必须是数字") from exc
        total = self.engine.value(self.sheet, "X51", overrides=overrides)
        weight = self.engine.value(self.sheet, "X53", overrides=overrides)
        return {
            "inputs": overrides,
            "total_cm3": total,
            "steel_weight_t": weight,
            "formulas": {"X51": self.engine.raw(self.sheet, "X51"), "X53": self.engine.raw(self.sheet, "X53")},
            "log": (
                "========== ABS WORKBOOK SUMMARY ==========\n"
                f"X48={overrides['X48']:g}; X49={overrides['X49']:g}; X50={overrides['X50']:g}\n"
                f"X51 = {self.engine.raw(self.sheet, 'X51')} = {total:.4f} cm³\n"
                f"X53 = {self.engine.raw(self.sheet, 'X53')} = {weight:.6f} t\n"
            ),
        }

    def profile_for(self, name: str) -> dict[str, Any]:
        return self.profile_rows.get(self._name_key(name), {})

    def new_record(self, kind: str, name: str, values: dict[str, Any], profile_row: int | None = None) -> RuleRow:
        default_profile = {"plating": 8, "top_bottom": 51, "side": 94}.get(kind)
        if default_profile is None:
            raise ValueError(f"未知计算分区: {kind}")
        defaults = {
            "plating": {"s": 500, "k": 1.0, "C1": 254, "C2": 2.5, "N": 12.5, "Density": 1.025,
                        "Q": 1.7, "R": 0.0, "S": 8.8, "T": 6.2, "ReH": 355},
            "top_bottom": {"c": 0.9, "s": 0.5, "N": 15.0, "Q": 0.72,
                           "Bottom": 1.7, "Top": 5.0, "Density": 1.025,
                           "bending_span": 2.4, "web_depth": 160, "end_bracket_depth": 250},
            "side": {"c": 0.9, "s": 0.5, "l": 1.5, "N": 12.5, "Q": 0.72, "Profile": "",
                     "Actual_SM": "", "Bottom": 0.0, "Top": 1.7, "Density": 1.025,
                     "bending_span": 2.2, "web_depth": 160, "end_bracket_depth": 250},
        }[kind]
        supplied = dict(values)
        explicit_profile = supplied.pop("formula_row", None) or supplied.pop("profile_row", None)
        has_explicit_profile = profile_row is not None or explicit_profile is not None
        profile_row = profile_row or explicit_profile
        profile_row = int(profile_row) if profile_row is not None else default_profile
        normalized = dict(defaults)
        for key, value in supplied.items():
            if value in (None, "") and key not in ("Profile", "Actual_SM"):
                continue
            normalized[key] = value
        density = normalized.get("Density", 1.025) or 1.025
        if not has_explicit_profile and abs(float(density) - 1.025) > 1e-9:
            profile_row = {"plating": 32, "top_bottom": 56, "side": 94}[kind]
        if profile_row < 1 or profile_row > self.engine.formula_book[self.sheet].max_row:
            raise ValueError(f"公式模板行超出工作簿范围: {profile_row}")
        fields = self._fields_for(kind)
        cell_values = {}
        for field_name, value in normalized.items():
            if field_name in fields:
                if field_name != "Profile" and value not in (None, ""):
                    try:
                        value = float(value)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"输入 {field_name} 必须是数字: {value!r}") from exc
                cell_values[fields[field_name][0]] = value
        self._new_record_counter += 1
        counter = self._new_record_counter
        return RuleRow(
            row_id=f"{kind}_new_{counter}",
            kind=kind,
            formula_row=profile_row,
            name=name or f"新建项目-{counter}",
            values=cell_values,
            is_reference_row=False,
        )

    def _records_for(self, kind):
        return {"plating": self.plating_rows, "top_bottom": self.top_bottom_rows, "side": self.side_rows}[kind]

    @staticmethod
    def _fields_for(kind):
        return {"plating": PLATING_FIELDS, "top_bottom": TOP_BOTTOM_FIELDS, "side": SIDE_FIELDS}[kind]

    @staticmethod
    def _name_key(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", value.casefold())

    @staticmethod
    def _meets(actual: Any, required: Any) -> bool | None:
        try:
            if actual in (None, "") or required in (None, ""):
                return None
            return float(actual) >= float(required)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _is_numeric(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    @staticmethod
    def _as_number(value):
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    def _plating_log(self, record: RuleRow, res: dict[str, Any]) -> str:
        row = record.formula_row
        lines = [
            f"========== ABS TANK PLATING · {record.display_name} =========",
            f"公式配置: 工作簿第 {row} 行；计算严格按该行的 Excel 公式/硬编码常量执行。",
            f"q={res['q']:.6f}; h-vert={res['h_vert']:.4f} m; h-top={res['h_top']:.4f} m",
            "侧壁 h1..h4: " + ", ".join(f"{col}={value:.4f}" for col, value in res["heads_side"].items()),
            "顶部 h1..h4: " + ", ".join(f"{col}={value:.4f}" for col, value in res["heads_top"].items()),
            f"t-side-cal={res['t_side_cal']:.4f} mm → t-side-req={res['t_side_req']:.1f} mm",
            f"t-top-cal={res['t_top_cal']:.4f} mm → t-top-req={res['t_top_req']:.1f} mm",
            "",
            "引用的 Excel 公式:",
        ]
        for cell in (f"E{row}", f"F{row}", f"I{row}", f"J{row}", f"K{row}", f"L{row}", f"M{row}"):
            lines.append(f"{cell}: {self.engine.raw(self.sheet, cell)}")
        return "\n".join(lines)

    def _stiffener_log(self, record: RuleRow, res: dict[str, Any], title: str) -> str:
        row = record.formula_row
        if record.kind == "top_bottom":
            formulas = (f"F{row}", f"G{row}", f"H{row}", f"K{row}", f"L{row}", f"R{row}", f"T{row}", f"U{row}")
            lines = [
                f"========== ABS {title} · {record.display_name} =========",
                f"公式配置: 工作簿第 {row} 行。",
                f"跨距 l={res['span']}; 水头: 顶部 {res['h_top']:.4f} m; 底部 {res['h_bottom']:.4f} m",
                f"端部几何: dw={res['web_depth']}; 1.5dw={res['depth_1_5dw']}; bkt={res['bracket_width']}; l_eff={res['effective_span']}",
                f"要求 SM: 顶部 {res['sm_top']:.3f} cm³; 底部 {res['sm_bottom']:.3f} cm³",
                f"实际型材: 顶部 {res['top_profile'] or '未给定'} / SM={res['actual_top_sm']} / Pl eff={res['actual_top_plating']}; "
                f"底部 {res['bottom_profile'] or '未给定'} / SM={res['actual_bottom_sm']} / Pl eff={res['actual_bottom_plating']}",
                f"校核: 顶部 {self._status(res['top_ok'])}; 底部 {self._status(res['bottom_ok'])}",
            ]
        else:
            formulas = (f"F{row}", f"G{row}", f"I{row}", f"R{row}", f"T{row}", f"U{row}")
            lines = [
                f"========== ABS {title} · {record.display_name} =========",
                f"公式配置: 工作簿第 {row} 行。",
                f"控制水头 h={res['head']:.4f} m; 跨距 l={res['bending_span']}; 要求 SM={res['sm_required']:.3f} cm³",
                f"端部几何: dw={res['web_depth']}; 1.5dw={res['depth_1_5dw']}; bkt={res['bracket_width']}; l_eff={res['effective_span']}",
                f"型材 {res['profile'] or '未给定'}; 实际 SM={res['actual_sm']}; 校核={self._status(res['meets_required'])}",
            ]
        lines.append("引用的 Excel 公式:")
        lines.extend(f"{cell}: {self.engine.raw(self.sheet, cell)}" for cell in formulas)
        return "\n".join(lines)

    @staticmethod
    def _status(value):
        return "满足" if value is True else ("不满足" if value is False else "未校核（型材数据缺失）")


def import_rows(path: str | Path, kind: str) -> list[dict[str, Any]]:
    """Read a normalized CSV/XLSX table by explicit, unit-aware aliases."""
    file_path = Path(path)
    if kind != "watertight" and file_path.suffix.casefold() in (".xlsx", ".xlsm") and BulkheadWorkbook.is_source_workbook(file_path):
        raise ValueError("这是原始 TANK BHD 分区工作簿，请使用 BulkheadWorkbook 按原表结构载入全部计算区")
    if file_path.suffix.casefold() == ".csv":
        with file_path.open("r", newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.reader(stream))
    else:
        wb = load_workbook(file_path, data_only=True, read_only=True)
        ws = wb.active
        rows = [list(row) for row in ws.iter_rows(values_only=True)]
        wb.close()
    if not rows:
        return []

    header_idx = _find_header_row(rows, kind)
    raw_headers = [str(value or "").strip() for value in rows[header_idx]]
    headers = [_normalize_header(value) for value in raw_headers]
    if kind == "plating":
        # Uppercase Q/R/S/T are the legacy normalized-template fields for
        # tank top/bottom/deck/draft. Lowercase s is the plate spacing; keeping
        # this distinction avoids the old q-versus-z-top and s-versus-S clash.
        legacy_tokens = {"Q": "ztop", "R": "zbottom", "S": "zdeck", "T": "draft"}
        for index, token in enumerate(raw_headers):
            if token in legacy_tokens:
                headers[index] = legacy_tokens[token]
    aliases = _aliases(kind)
    if kind != "watertight":
        aliases["formula_row"] = {"formularow", "formulatemplate", "公式模板行", "公式行"}
    col_by_field: dict[str, int] = {}
    for field_name, names in aliases.items():
        hits = [i for i, header in enumerate(headers) if header in names]
        if hits:
            col_by_field[field_name] = hits[0]
    if not col_by_field:
        raise ValueError("未找到可识别的输入列；请使用导出的规范模板或明确列标题")

    result = []
    for line_no, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        if not row or not any(value not in (None, "") for value in row):
            continue
        item = {}
        for field_name, index in col_by_field.items():
            if index < len(row) and row[index] not in (None, ""):
                item[field_name] = row[index]
        if not item:
            continue
        item.setdefault("name", f"Imported row {line_no}")
        item["_source_line"] = line_no
        result.append(item)
    return result


def export_rows(path: str | Path, headers: list[str], rows: list[list[Any]]) -> None:
    file_path = Path(path)
    if file_path.suffix.casefold() == ".csv":
        with file_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(rows)
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "ABS Bulkhead"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for column_cells in ws.columns:
        width = min(max(max(len(str(cell.value or "")) for cell in column_cells) + 2, 12), 36)
        ws.column_dimensions[column_cells[0].column_letter].width = width
    wb.save(file_path)


def _normalize_header(value: Any) -> str:
    text = str(value or "").casefold().strip()
    text = re.sub(r"[\[\](){}（）\s_\-·/]+", "", text)
    text = text.replace("³", "3").replace("²", "2")
    return text


def _find_header_row(rows: list[list[Any]], kind: str) -> int:
    preferred = {"plating": {"tank", "name", "舱室", "舱室名称", "description", "构件描述"},
                 "top_bottom": {"tank", "舱室", "name", "舱室名称"},
                 "side": {"tank", "舱室", "name", "舱室名称"},
                 "watertight": {"description", "name", "构件描述"}}[kind]
    for index, row in enumerate(rows[:20]):
        normalized = {_normalize_header(value) for value in row if value not in (None, "")}
        if normalized & preferred and len(normalized) >= 2:
            return index
    return 0


def _aliases(kind: str) -> dict[str, set[str]]:
    common_name = {"tank", "tankname", "name", "舱室", "舱室名称", "构件描述", "description"}
    if kind == "watertight":
        return {
            "Description": common_name,
            "s": {"s", "smm", "spacing", "间距", "板间距", "stiffenerspacingsmm"},
            "k": {"k", "materialfactor", "材料系数"},
            "ReH": {"reh", "rehmpa", "yieldstress", "yield", "屈服强度", "屈服"},
            "h": {"h", "head", "loadhead", "水头"},
            "c": {"c", "coefficient", "板厚系数c"},
            "stiff_c": {"stiffc", "骨材c", "骨材系数c"},
            "stiff_s": {"stiffs", "骨材间距", "stiffenerspacingsm"},
            "stiff_h": {"stiffh", "骨材水头", "stiffenerhead"},
            "stiff_l": {"stiffl", "span", "跨距", "骨材跨距"},
            "stiff_Q": {"stiffq", "材料q", "骨材材料因数"},
        }
    if kind == "plating":
        return {
            "name": common_name,
            "location": {"location", "position", "区域", "结构位置", "位置"},
            "s": {"s", "smm", "spacing", "间距", "板间距", "stiffenerspacing", "间距smm"},
            "k": {"k", "materialfactor", "材料系数"},
            "C1": {"c1", "板厚系数c1", "platingc1"},
            "C2": {"c2", "板厚系数c2", "platingc2", "腐蚀裕量"},
            "N": {"n", "nairpipe", "airpipetop", "透气管顶", "空气管顶nm"},
            "Density": {"density", "rho", "液体密度", "密度"},
            # Deliberately do not map an ambiguous bare 'q' to tank elevation.
            "Q": {"ztop", "ztanktop", "tanktop", "舱顶", "舱顶高程", "舱顶高程m"},
            "R": {"zbottom", "ztankbottom", "tankbottom", "舱底", "舱底高程", "舱底高程m"},
            "S": {"zdeck", "deck", "甲板", "甲板高程", "甲板高程m"},
            "T": {"t", "draft", "吃水", "设计吃水", "吃水m"},
            "ReH": {"reh", "yieldstress", "yield", "屈服强度", "屈服"},
        }
    if kind == "top_bottom":
        return {
            "name": common_name,
            "location": {"location", "position", "区域", "结构位置", "位置"},
            "c": {"c", "coefficient", "系数c", "骨材系数"},
            "s": {"s", "spacing", "间距", "骨材间距", "骨材间距sm"},
            "l": {"l", "span", "跨距", "骨材跨距", "跨距lm"},
            "N": {"n", "nairpipe", "airpipetop", "透气管顶"},
            "Q": {"q", "qfactor", "materialq", "materialfactorq", "材料因数q", "材料因数"},
            "Bottom": {"bottom", "zbottom", "舱底", "舱底高程"},
            "Top": {"top", "ztop", "舱顶", "舱顶高程"},
            "Density": {"density", "rho", "液体密度", "密度"},
            "bending_span": {"l1", "bendingspan", "spanl1", "弯曲跨距"},
            "web_depth": {"dw", "webdepth", "腹板深度"},
            "end_bracket_depth": {"d", "endbracketdepth", "bracketdepth", "肘板深度"},
        }
    return {
        "name": common_name,
        "location": {"location", "position", "区域", "结构位置", "位置"},
        "c": {"c", "coefficient", "系数c", "骨材系数"},
        "s": {"s", "spacing", "间距", "骨材间距", "骨材间距sm"},
        "l": {"l", "span", "跨距", "骨材跨距", "跨距lm"},
        "N": {"n", "nairpipe", "airpipetop", "透气管顶"},
        "Q": {"q", "qfactor", "materialq", "materialfactorq", "材料因数q", "材料因数"},
        "Profile": {"profile", "profiles", "型材", "骨材型材"},
        "Actual_SM": {"actualsm", "sma", "实际sm", "型材实际模数"},
        "Bottom": {"bottom", "zbottom", "舱底", "舱底高程"},
        "Top": {"top", "ztop", "舱顶", "舱顶高程"},
        "Density": {"density", "rho", "液体密度", "密度"},
        "bending_span": {"l1", "bendingspan", "spanl1", "弯曲跨距"},
        "web_depth": {"dw", "webdepth", "腹板深度"},
        "end_bracket_depth": {"d", "endbracketdepth", "bracketdepth", "肘板深度"},
    }
