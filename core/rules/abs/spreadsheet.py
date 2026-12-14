"""Small safe evaluator for the Excel formula subset used by tank bhd.xlsx."""

from __future__ import annotations

import ast
import math
import re
from pathlib import Path
from typing import Any, Callable

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string, get_column_letter


class FormulaEvaluationError(ValueError):
    pass


class WorkbookFormulaEngine:
    """Evaluate formulas from the reference workbook without requiring Excel.

    The workbook remains the source of truth for row-specific hard-coded
    constants and formula variations. Only a constrained arithmetic/Excel
    function subset is accepted; Python ``eval`` is never used.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.formula_book = load_workbook(self.path, data_only=False, read_only=False)
        self.cached_book = load_workbook(self.path, data_only=True, read_only=True)
        self._active: set[tuple[str, str]] = set()

    @property
    def sheet_names(self) -> list[str]:
        return list(self.formula_book.sheetnames)

    def raw(self, sheet: str, coordinate: str) -> Any:
        return self.formula_book[sheet][coordinate].value

    def cached(self, sheet: str, coordinate: str) -> Any:
        return self.cached_book[sheet][coordinate].value

    def value(
        self,
        sheet: str,
        coordinate: str,
        *,
        overrides: dict[str, Any] | None = None,
        template_row: int | None = None,
        template_values: dict[str, Any] | None = None,
    ) -> Any:
        """Evaluate a worksheet cell, optionally applying same-row edits.

        ``template_row`` and ``template_values`` let a newly-added UI record
        reuse a specific workbook row's exact formula profile. Same-row cell
        references resolve against the new record; cross-row references retain
        their workbook meaning, preserving literal workbook exceptions.
        """
        sheet_obj = self.formula_book[sheet]
        coord = coordinate.replace("$", "").upper()
        if overrides and coord in overrides:
            return overrides[coord]
        if template_row is not None:
            col, row = coordinate_from_string(coord)
            if row == template_row and template_values and col in template_values:
                return template_values[col]

        key = (sheet, coord)
        if key in self._active:
            raise FormulaEvaluationError(f"检测到循环引用: {sheet}!{coord}")
        cell_value = sheet_obj[coord].value
        if not (isinstance(cell_value, str) and cell_value.startswith("=")):
            return cell_value

        self._active.add(key)
        try:
            base_row = template_row
            formula = cell_value[1:]
            return self._eval_formula(
                formula,
                lambda cell_coord: self.value(
                    sheet,
                    cell_coord,
                    overrides=overrides,
                    template_row=base_row,
                    template_values=template_values,
                ),
                sheet,
            )
        finally:
            self._active.remove(key)

    def row_values(self, sheet: str, row: int, columns: list[str]) -> dict[str, Any]:
        return {col: self.raw(sheet, f"{col}{row}") for col in columns}

    def evaluate_row_cell(
        self,
        sheet: str,
        formula_row: int,
        output_col: str,
        values: dict[str, Any],
    ) -> Any:
        """Evaluate a cell from a template row against an edited row context."""
        return self.value(
            sheet,
            f"{output_col}{formula_row}",
            template_row=formula_row,
            template_values=values,
        )

    def _eval_formula(self, formula: str, cell_value: Callable[[str], Any], sheet: str) -> Any:
        source = formula.strip().replace("^", "**")
        source = re.sub(
            r"\$?([A-Z]{1,3}\$?\d+)\s*:\s*\$?([A-Z]{1,3}\$?\d+)",
            lambda m: f"RANGE('{m.group(1).replace('$', '')}:{m.group(2).replace('$', '')}')",
            source,
            flags=re.IGNORECASE,
        )
        source = re.sub(
            r"(?<![A-Z0-9_'])\$?([A-Z]{1,3})\$?(\d+)(?![A-Z0-9_'])",
            lambda m: f"CELL('{m.group(1).upper()}{m.group(2)}')",
            source,
            flags=re.IGNORECASE,
        )
        try:
            tree = ast.parse(source, mode="eval")
            return self._visit(tree.body, cell_value, sheet)
        except FormulaEvaluationError:
            raise
        except Exception as exc:
            raise FormulaEvaluationError(f"无法计算公式 ={formula}: {exc}") from exc

    def _visit(self, node: ast.AST, cell_value: Callable[[str], Any], sheet: str) -> Any:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
            return node.value
        if isinstance(node, ast.BinOp):
            left = self._visit(node.left, cell_value, sheet)
            right = self._visit(node.right, cell_value, sheet)
            ops = {
                ast.Add: lambda: left + right,
                ast.Sub: lambda: left - right,
                ast.Mult: lambda: left * right,
                ast.Div: lambda: left / right,
                ast.Pow: lambda: left**right,
            }
            for op_type, operation in ops.items():
                if isinstance(node.op, op_type):
                    return operation()
            raise FormulaEvaluationError(f"不支持的公式运算符: {type(node.op).__name__}")
        if isinstance(node, ast.UnaryOp):
            value = self._visit(node.operand, cell_value, sheet)
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            raise FormulaEvaluationError(f"不支持的一元运算符: {type(node.op).__name__}")
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left = self._visit(node.left, cell_value, sheet)
            right = self._visit(node.comparators[0], cell_value, sheet)
            op = node.ops[0]
            if isinstance(op, ast.GtE):
                return left >= right
            if isinstance(op, ast.Gt):
                return left > right
            if isinstance(op, ast.LtE):
                return left <= right
            if isinstance(op, ast.Lt):
                return left < right
            if isinstance(op, ast.Eq):
                return left == right
            if isinstance(op, ast.NotEq):
                return left != right
            raise FormulaEvaluationError(f"不支持的比较符: {type(op).__name__}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id.upper()
            args = [self._visit(arg, cell_value, sheet) for arg in node.args]
            if name == "CELL":
                return cell_value(str(args[0]))
            if name == "RANGE":
                return self._range_values(str(args[0]), cell_value)
            flat_args = []
            for arg in args:
                flat_args.extend(arg if isinstance(arg, list) else [arg])
            if name == "MAX":
                return max(float(v or 0) for v in flat_args)
            if name == "MIN":
                return min(float(v or 0) for v in flat_args)
            if name == "SUM":
                return sum(float(v or 0) for v in flat_args)
            if name == "INT":
                return math.floor(float(args[0]))
            if name == "IF":
                return args[1] if args[0] else args[2]
            raise FormulaEvaluationError(f"不支持的 Excel 函数: {name}")
        raise FormulaEvaluationError(f"不支持的公式结构: {type(node).__name__}")

    @staticmethod
    def _range_values(range_text: str, cell_value: Callable[[str], Any]) -> list[Any]:
        start, end = range_text.split(":", 1)
        start_col, start_row = coordinate_from_string(start)
        end_col, end_row = coordinate_from_string(end)
        values = []
        for row in range(min(start_row, end_row), max(start_row, end_row) + 1):
            for col_no in range(
                min(column_index_from_string(start_col), column_index_from_string(end_col)),
                max(column_index_from_string(start_col), column_index_from_string(end_col)) + 1,
            ):
                values.append(cell_value(f"{get_column_letter(col_no)}{row}"))
        return values
