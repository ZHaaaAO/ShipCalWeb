"""Embeddable CustomTkinter UI for ABS bulkhead calculations."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from typing import Any, Callable

import customtkinter as ctk

from core.rules.abs.abs_rules import CalculationInputError, calc_watertight
from core.rules.abs.workbook_io import (
    BulkheadWorkbook,
    PLATING_FIELDS,
    SIDE_FIELDS,
    TOP_BOTTOM_FIELDS,
    export_rows,
    import_rows,
)


class CellEditor:
    """Double-click editing for Treeview input cells."""

    def __init__(self, tree: ttk.Treeview, callback: Callable[[str, int, str], None]):
        self.tree = tree
        self.callback = callback
        self.entry: tk.Entry | None = None
        tree.bind("<Double-1>", self._begin_edit)

    def _begin_edit(self, event):
        if self.tree.identify("region", event.x, event.y) != "cell":
            return
        row_id = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if not row_id or not column:
            return
        index = int(column[1:]) - 1
        bbox = self.tree.bbox(row_id, column)
        if not bbox:
            return
        if self.entry and self.entry.winfo_exists():
            self.entry.destroy()
        x, y, width, height = bbox
        values = self.tree.item(row_id, "values")
        mode = ctk.get_appearance_mode()
        foreground = "#ffffff" if mode == "Dark" else "#111827"
        background = "#2b2b2b" if mode == "Dark" else "#ffffff"
        self.entry = tk.Entry(self.tree, relief="solid", bd=1, bg=background, fg=foreground, insertbackground=foreground)
        self.entry.insert(0, str(values[index]))
        self.entry.select_range(0, "end")
        self.entry.place(x=x, y=y, width=width, height=height)
        self.entry.focus_set()

        def commit(_event=None):
            if not self.entry or not self.entry.winfo_exists():
                return
            value = self.entry.get().strip()
            self.entry.destroy()
            self.entry = None
            current = list(self.tree.item(row_id, "values"))
            current[index] = value
            self.tree.item(row_id, values=current)
            self.callback(row_id, index, value)

        def cancel(_event=None):
            if self.entry and self.entry.winfo_exists():
                self.entry.destroy()
                self.entry = None

        self.entry.bind("<Return>", commit)
        self.entry.bind("<FocusOut>", commit)
        self.entry.bind("<Escape>", cancel)


class BulkheadCalculatorFrame(ctk.CTkFrame):
    """CustomTkinter page that works standalone or inside the main app."""

    TAB_KEYS = {
        "abs_watertight_bulkhead": "水密舱壁",
        "abs_tank_plating": "液舱板厚",
        "abs_tank_top_bottom": "舱顶/舱底骨材",
        "abs_tank_side": "侧骨材",
        "abs_workbook_summary": "工作簿汇总",
    }

    def __init__(self, master, *, workbook_path=None, status_callback=None, **kwargs):
        super().__init__(master, **kwargs)
        self.workbook = BulkheadWorkbook(workbook_path) if workbook_path else BulkheadWorkbook()
        self.status_callback = status_callback
        self.ship_context: dict[str, Any] = {}
        self.last_result: dict[str, Any] = {}
        self._closed = False
        self._wt_records = self._default_wt_records()
        self._build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _build_ui(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, corner_radius=10)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        ctk.CTkLabel(
            header,
            text="ABS 舱壁结构计算",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=18, weight="bold"),
        ).pack(side="left", padx=14, pady=10)
        ctk.CTkLabel(
            header,
            text="公式按 tank bhd.xlsx 的单元格计算，保留工作簿中的行级公式差异",
            text_color=("gray40", "gray70"),
            font=ctk.CTkFont(size=12),
        ).pack(side="left", padx=8)

        self.tabs = ctk.CTkTabview(self, corner_radius=10)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self._panels: dict[str, CalculationPanel] = {}

        self._add_panel("水密舱壁", "watertight", self._wt_records)
        self._add_panel("液舱板厚", "plating", self.workbook.plating_rows)
        self._add_panel("舱顶/舱底骨材", "top_bottom", self.workbook.top_bottom_rows)
        self._add_panel("侧骨材", "side", self.workbook.side_rows)
        summary_tab = self.tabs.add("工作簿汇总")
        self.summary_panel = WorkbookSummaryPanel(self, summary_tab)
        self.summary_panel.pack(fill="both", expand=True)

    def _add_panel(self, tab_name: str, kind: str, records):
        tab = self.tabs.add(tab_name)
        panel = CalculationPanel(self, tab, kind, records)
        panel.pack(fill="both", expand=True)
        self._panels[kind] = panel

    def select_tab(self, page_key: str):
        tab_name = self.TAB_KEYS.get(page_key)
        if tab_name:
            self.tabs.set(tab_name)

    def sync_global_params(self, params: dict[str, Any]) -> None:
        """Receive common ship context without conflating DNV k with ABS inputs."""
        self.ship_context = {key: params.get(key) for key in ("name", "L", "B", "D", "T_sc", "T_lc", "Cb")}

    def calculate(self):
        for panel in self._panels.values():
            panel.calculate_all(show_status=False)
        summary = self.summary_panel.calculate_all(show_status=False)
        self.last_result = {
            kind: {row_id: result for row_id, result in panel.results.items()}
            for kind, panel in self._panels.items()
        }
        self.last_result["workbook_summary"] = summary
        return self.last_result

    def export_inputs(self) -> dict[str, Any]:
        return {
            "version": 1,
            "reference_workbook": str(self.workbook.path),
            "ship_context": self.ship_context,
            "summary_inputs": dict(self.summary_panel.inputs),
            "records": {kind: [panel.export_record(record) for record in panel.records] for kind, panel in self._panels.items()},
        }

    def import_inputs(self, data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            return
        reference_path = data.get("reference_workbook")
        if reference_path and Path(reference_path).is_file() and Path(reference_path).resolve() != self.workbook.path.resolve():
            self.import_reference_workbook(reference_path)
        self.ship_context = data.get("ship_context", {}) if isinstance(data.get("ship_context"), dict) else {}
        summary_inputs = data.get("summary_inputs")
        if isinstance(summary_inputs, dict):
            self.summary_panel.set_inputs(summary_inputs)
        saved = data.get("records", {})
        for kind, panel in self._panels.items():
            entries = saved.get(kind) if isinstance(saved, dict) else None
            if not isinstance(entries, list):
                continue
            panel.import_records(entries)
        self.calculate()

    def import_reference_workbook(self, path: str | Path) -> None:
        """Replace all three tank calculation blocks from a source-format XLSX."""
        replacement = BulkheadWorkbook(path)
        previous = self.workbook
        self.workbook = replacement
        previous.close()
        self.summary_panel.load_from_workbook()
        for kind, records in (
            ("plating", replacement.plating_rows),
            ("top_bottom", replacement.top_bottom_rows),
            ("side", replacement.side_rows),
        ):
            self._panels[kind].records = list(records)
            self._panels[kind].reload()

    def close(self):
        if not self._closed:
            self._closed = True
            self.workbook.close()

    def _on_destroy(self, event):
        if event.widget is self:
            self.close()

    def _default_wt_records(self):
        samples = [
            ("TT - Deck 1", 600, 1.0, 355, 7.1, 290, 0.9, 0.6, 7.1, 2.44, 0.72),
            ("Deck 1 - Deck 2", 600, 1.0, 355, 3.8, 290, 0.9, 0.6, 3.8, 2.44, 0.72),
            ("Collision (Lower)", 600, 1.0, 355, 7.0, 254, 0.9, 0.6, 7.0, 2.44, 0.72),
            ("Collision (Upper)", 600, 1.0, 355, 4.89, 254, 0.9, 0.6, 4.89, 2.44, 0.72),
            ("After Peak BHD", 600, 1.0, 355, 5.5, 290, 0.9, 0.6, 5.5, 2.44, 0.72),
        ]
        keys = ["Description", "s", "k", "ReH", "h", "c", "stiff_c", "stiff_s", "stiff_h", "stiff_l", "stiff_Q"]
        return [dict(zip(keys, row)) for row in samples]


class CalculationPanel(ctk.CTkFrame):
    def __init__(self, app: BulkheadCalculatorFrame, master, kind: str, records):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.kind = kind
        self.records = list(records)
        self.results: dict[str, dict[str, Any]] = {}
        self.record_by_id: dict[str, Any] = {}
        self.input_fields = self._input_field_map()
        self.output_fields = self._output_field_map()
        self._build()
        self.reload()

    def _input_field_map(self):
        if self.kind == "watertight":
            return [
                ("Description", "构件描述"), ("s", "间距 s (mm)"), ("k", "材料 k"),
                ("ReH", "屈服 ReH (MPa)"), ("h", "水头 h (m)"), ("c", "板厚系数 c"),
                ("stiff_c", "骨材 c"), ("stiff_s", "骨材间距 s (m)"),
                ("stiff_h", "骨材水头 h (m)"), ("stiff_l", "跨距 l (m)"), ("stiff_Q", "材料 Q"),
            ]
        field_map = {"plating": PLATING_FIELDS, "top_bottom": TOP_BOTTOM_FIELDS, "side": SIDE_FIELDS}[self.kind]
        fields = [("location", "区域/结构位置"), ("name", "舱室/构件"), ("formula_row", "公式模板行")]
        fields.extend((name, label) for name, (_column, label) in field_map.items())
        return fields

    def _output_field_map(self):
        if self.kind == "watertight":
            return [("Description", "构件"), ("q", "q"), ("t_min", "t_min mm"), ("t_req", "t_req mm"), ("sm_req", "SM_req cm³")]
        if self.kind == "plating":
            return [("name", "舱室"), ("h_vert", "侧水头 m"), ("t_side_req", "侧板 mm"), ("h_top", "顶水头 m"), ("t_top_req", "顶板 mm")]
        if self.kind == "top_bottom":
            return [
                ("name", "舱室"), ("span", "跨距 l m"), ("h_top", "顶水头 m"), ("sm_top", "顶 SM_req cm³"),
                ("web_depth", "dw mm"), ("depth_1_5dw", "1.5dw mm"), ("bracket_width", "bkt mm"), ("effective_span", "l_eff m"),
                ("top_profile", "顶型材"), ("actual_top_sm", "顶 SM_actual"), ("actual_top_plating", "顶 Pl eff mm"), ("top_ok", "顶校核"),
                ("h_bottom", "底水头 m"), ("sm_bottom", "底 SM_req cm³"),
                ("bottom_profile", "底型材"), ("actual_bottom_sm", "底 SM_actual"), ("actual_bottom_plating", "底 Pl eff mm"), ("bottom_ok", "底校核"),
            ]
        return [
            ("name", "舱室"), ("head", "控制水头 m"), ("bending_span", "跨距 l m"),
            ("web_depth", "dw mm"), ("depth_1_5dw", "1.5dw mm"), ("bracket_width", "bkt mm"), ("effective_span", "l_eff m"),
            ("sm_required", "要求 SM cm³"),
            ("profile", "型材"), ("actual_sm", "实际 SM cm³"), ("meets_required", "校核"),
        ]

    def _build(self):
        toolbar = ctk.CTkFrame(self, corner_radius=8)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=2, pady=(2, 6))
        actions = [
            ("重新计算", self.calculate_all, "#1f6aa5"),
            ("导入 Excel/CSV", self.import_data, None),
            ("导出结果", self.export_data, "#2b7a4b"),
            ("导出模板", self.export_template, "gray50"),
            ("新增行", self.add_row, "#3a7ebf"),
            ("删除选中", self.delete_row, "#b33939"),
            ("恢复示例", self.restore_defaults, "transparent"),
        ]
        for text, callback, color in actions:
            kwargs = {"fg_color": color} if color else {}
            ctk.CTkButton(toolbar, text=text, command=callback, width=98, height=30, **kwargs).pack(side="left", padx=4, pady=6)
        ctk.CTkLabel(toolbar, text="双击输入表格单元格编辑；行级公式来源见右侧日志", text_color=("gray40", "gray70")).pack(side="right", padx=10)

        self.rowconfigure(1, weight=1)
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)

        input_card = ctk.CTkFrame(self, corner_radius=8)
        input_card.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=2, pady=(0, 6))
        ctk.CTkLabel(input_card, text="输入参数（双击单元格编辑）", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=8, pady=(5, 2))
        self.input_tree = self._create_tree(input_card, self.input_fields, height=6)
        self.editor = CellEditor(self.input_tree, self._on_cell_edited)

        output_card = ctk.CTkFrame(self, corner_radius=8)
        output_card.grid(row=2, column=0, sticky="nsew", padx=(2, 4), pady=(0, 2))
        ctk.CTkLabel(output_card, text="计算结果", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=8, pady=(5, 2))
        self.output_tree = self._create_tree(output_card, self.output_fields, height=8)
        self.output_tree.bind("<<TreeviewSelect>>", self._on_output_select)
        self.input_tree.bind("<<TreeviewSelect>>", self._on_input_select)

        log_card = ctk.CTkFrame(self, corner_radius=8)
        log_card.grid(row=2, column=1, sticky="nsew", padx=(4, 2), pady=(0, 2))
        title = ctk.CTkFrame(log_card, fg_color="transparent")
        title.pack(fill="x", padx=8, pady=(5, 2))
        ctk.CTkLabel(title, text="公式与推导", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkButton(title, text="复制", command=self.copy_log, width=54, height=24).pack(side="right")
        self.log = ctk.CTkTextbox(log_card, font=ctk.CTkFont(family="Consolas", size=11), wrap="word")
        self.log.pack(fill="both", expand=True, padx=6, pady=(2, 6))

    @staticmethod
    def _create_tree(parent, fields, height):
        tree = ttk.Treeview(parent, columns=[item[0] for item in fields], show="headings", selectmode="browse", height=height)
        for key, label in fields:
            tree.heading(key, text=label)
            tree.column(key, width=max(88, min(180, len(label) * 13)), anchor="w" if key in ("name", "Description", "Profile") else "center")
        ybar = ctk.CTkScrollbar(parent, orientation="vertical", command=tree.yview)
        xbar = ctk.CTkScrollbar(parent, orientation="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y", padx=(0, 2), pady=2)
        xbar.pack(side="bottom", fill="x", padx=2, pady=(0, 2))
        tree.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        return tree

    def reload(self):
        self.record_by_id.clear()
        self.results.clear()
        for tree in (self.input_tree, self.output_tree):
            tree.delete(*tree.get_children())
        for index, record in enumerate(self.records):
            row_id = getattr(record, "row_id", f"wt_{index}")
            self.record_by_id[row_id] = record
            input_values = [self._input_value(record, key) for key, _label in self.input_fields]
            self.input_tree.insert("", "end", iid=row_id, values=[self._display(v) for v in input_values])
            self.output_tree.insert("", "end", iid=row_id, values=[""] * len(self.output_fields))
        self.calculate_all(show_status=False)

    def _input_value(self, record, field_name):
        if self.kind == "watertight":
            return record.get(field_name, "")
        if field_name == "name":
            return record.name
        if field_name == "location":
            return record.location
        if field_name == "formula_row":
            return record.formula_row
        return self.app.workbook.input_value(record, field_name)

    def _calculate_record(self, record):
        if self.kind == "watertight":
            return calc_watertight(record)
        return self.app.workbook.calculate(record)

    def calculate_all(self, show_status=True):
        for row_id, record in self.record_by_id.items():
            try:
                result = self._calculate_record(record)
                self.results[row_id] = result
                self.output_tree.item(row_id, values=[self._display(result.get(key, "")) for key, _label in self.output_fields])
            except (CalculationInputError, TypeError, ValueError, ZeroDivisionError) as exc:
                self.results[row_id] = {"log": f"输入/计算错误: {exc}"}
                self.output_tree.item(row_id, values=[record.get("Description", "") if self.kind == "watertight" and key == "Description" else "错误" if i == 0 else "" for i, (key, _label) in enumerate(self.output_fields)])
        selection = self.input_tree.selection()
        if selection:
            self._show_log(selection[0])
        if show_status:
            self._set_status(f"{self._title()}：已计算 {len(self.records)} 行")

    def _on_cell_edited(self, row_id, column_index, new_value):
        if row_id not in self.record_by_id:
            return
        field_name = self.input_fields[column_index][0]
        record = self.record_by_id[row_id]
        if self.kind == "watertight":
            if field_name in ("Description",):
                record[field_name] = new_value
            else:
                try:
                    record[field_name] = float(new_value)
                except ValueError:
                    messagebox.showerror("输入错误", f"{field_name} 必须是数字")
                    self.reload()
                    return
        elif field_name == "name":
            record.name = new_value
        elif field_name == "location":
            record.location = new_value
        elif field_name == "formula_row":
            try:
                profile_row = int(new_value)
                if profile_row < 1 or profile_row > self.app.workbook.engine.formula_book[self.app.workbook.sheet].max_row:
                    raise ValueError
                record.formula_row = profile_row
            except ValueError:
                messagebox.showerror("输入错误", "公式模板行须是工作簿中的有效行号")
                self.reload()
                return
        else:
            try:
                parsed = new_value if field_name in ("Profile",) else float(new_value)
                self.app.workbook.set_input(record, field_name, parsed)
            except ValueError:
                messagebox.showerror("输入错误", f"{field_name} 必须是数字")
                self.reload()
                return
        self.calculate_all(show_status=False)
        self._show_log(row_id)

    def _on_input_select(self, _event=None):
        selection = self.input_tree.selection()
        if selection:
            self._select_peer(selection[0], self.output_tree)
            self._show_log(selection[0])

    def _on_output_select(self, _event=None):
        selection = self.output_tree.selection()
        if selection:
            self._select_peer(selection[0], self.input_tree)
            self._show_log(selection[0])

    @staticmethod
    def _select_peer(row_id, peer):
        if peer.exists(row_id) and peer.selection() != (row_id,):
            peer.selection_set(row_id)
            peer.see(row_id)

    def _show_log(self, row_id):
        result = self.results.get(row_id, {})
        self.log.delete("1.0", "end")
        self.log.insert("end", result.get("log", ""))

    def copy_log(self):
        text = self.log.get("1.0", "end").strip()
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status("计算推导已复制")

    def add_row(self):
        if self.kind == "watertight":
            index = len(self.records) + 1
            self.records.append({
                "Description": f"新构件-{index}", "s": 600, "k": 1.0, "ReH": 355,
                "h": 6.0, "c": 290, "stiff_c": 0.9, "stiff_s": 0.6,
                "stiff_h": 6.0, "stiff_l": 2.44, "stiff_Q": 0.72,
            })
        else:
            defaults = {
                "plating": {"name": "新液舱板", "s": 500, "k": 1, "C1": 254, "C2": 2.5, "N": 12.5, "Density": 1.025, "Q": 1.7, "R": 0, "S": 8.8, "T": 6.2, "ReH": 355},
                "top_bottom": {"name": "新舱顶/底骨材", "c": .9, "s": .5, "N": 15, "Q": .72, "Bottom": 1.7, "Top": 5, "Density": 1.025, "bending_span": 2.4, "web_depth": 160, "end_bracket_depth": 250},
                "side": {"name": "新侧骨材", "c": .9, "s": .5, "l": 1.5, "N": 12.5, "Q": .72, "Profile": "", "Actual_SM": "", "Bottom": 0, "Top": 1.7, "Density": 1.025, "bending_span": 2.2, "web_depth": 160, "end_bracket_depth": 250},
            }[self.kind]
            record = self.app.workbook.new_record(self.kind, defaults.pop("name"), defaults)
            self.records.append(record)
            self._set_status(f"新增行使用工作簿公式模板第 {record.formula_row} 行；可按需要编辑输入")
        self.reload()
        last = self.input_tree.get_children()[-1]
        self.input_tree.selection_set(last)
        self._select_peer(last, self.output_tree)

    def delete_row(self):
        selection = self.input_tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先选择要删除的行")
            return
        row_id = selection[0]
        record = self.record_by_id[row_id]
        self.records.remove(record)
        self.results.pop(row_id, None)
        self.reload()

    def restore_defaults(self):
        if self.kind == "watertight":
            self.records = self.app._default_wt_records()
        else:
            self.records = {
                "plating": list(self.app.workbook.plating_rows),
                "top_bottom": list(self.app.workbook.top_bottom_rows),
                "side": list(self.app.workbook.side_rows),
            }[self.kind]
        self.reload()
        self._set_status(f"{self._title()}已恢复工作簿示例数据")

    def import_data(self):
        path = filedialog.askopenfilename(
            title="选择规范化输入表",
            filetypes=[("Excel/CSV", "*.xlsx *.xlsm *.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            if self.kind != "watertight" and BulkheadWorkbook.is_source_workbook(path):
                self.app.import_reference_workbook(path)
                self._set_status("已按原始 TANK BHD 工作簿结构载入全部计算区")
                return
            imported = import_rows(path, self.kind)
            if self.kind == "watertight":
                for values in imported:
                    values.pop("_source_line", None)
                    self.records.append(values)
            else:
                for values in imported:
                    name = str(values.pop("name", "Imported tank"))
                    location = str(values.pop("location", ""))
                    values.pop("_source_line", None)
                    record = self.app.workbook.new_record(self.kind, name, values)
                    record.location = location
                    self.records.append(record)
            self.reload()
            self._set_status(f"已导入 {len(imported)} 行")
        except Exception as exc:
            messagebox.showerror("导入失败", str(exc))

    def export_data(self):
        if not self.records:
            messagebox.showinfo("提示", "当前无数据可导出")
            return
        path = filedialog.asksaveasfilename(
            title="导出计算报表",
            initialfile=f"ABS_{self.kind}_report.xlsx",
            defaultextension=".xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx"), ("CSV", "*.csv")],
        )
        if not path:
            return
        input_fields = [(key, label) for key, label in self.input_fields if key not in ("name", "Description")]
        output_fields = self.output_fields[1:]
        headers = ["name"] + [key for key, _label in input_fields] + [f"result_{key}" for key, _label in output_fields]
        rows = []
        for row_id, record in self.record_by_id.items():
            result = self.results.get(row_id, {})
            input_values = [self._input_value(record, key) for key, _label in input_fields]
            output_values = [result.get(key, "") for key, _label in output_fields]
            name = record.get("Description", "") if self.kind == "watertight" else record.name
            rows.append([name] + input_values + output_values)
        try:
            export_rows(path, headers, rows)
            self._set_status(f"已导出 {len(rows)} 行至 {Path(path).name}")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))

    def export_template(self):
        path = filedialog.asksaveasfilename(
            title="导出输入模板",
            initialfile=f"ABS_{self.kind}_template.xlsx",
            defaultextension=".xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx"), ("CSV", "*.csv")],
        )
        if not path:
            return
        headers = [key for key, _label in self.input_fields]
        sample = []
        if self.records:
            record = self.records[0]
            sample = [self._input_value(record, key) for key, _label in self.input_fields]
        try:
            export_rows(path, headers, [sample] if sample else [])
            self._set_status(f"输入模板已生成: {Path(path).name}")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))

    def export_record(self, record):
        if self.kind == "watertight":
            return {"kind": "watertight", "values": dict(record)}
        return {
            "kind": self.kind,
            "row_id": record.row_id,
            "formula_row": record.formula_row,
            "name": record.name,
            "location": record.location,
            "values": record.values,
            "edits": record.edits,
            "is_reference_row": record.is_reference_row,
        }

    def import_records(self, entries):
        if self.kind == "watertight":
            self.records = [item.get("values", {}) for item in entries if isinstance(item, dict)]
        else:
            from core.rules.abs.workbook_io import RuleRow
            restored = []
            for item in entries:
                if not isinstance(item, dict) or item.get("kind") != self.kind:
                    continue
                restored.append(RuleRow(
                    row_id=str(item.get("row_id", f"{self.kind}_saved_{len(restored)}")),
                    kind=self.kind,
                    formula_row=int(item.get("formula_row", {"plating": 8, "top_bottom": 51, "side": 94}[self.kind])),
                    name=str(item.get("name", "Saved row")),
                    values=dict(item.get("values", {})),
                    edits=dict(item.get("edits", {})),
                    is_reference_row=bool(item.get("is_reference_row", False)),
                    location=str(item.get("location", "")),
                ))
            self.records = restored
        self.reload()

    def _title(self):
        return {"watertight": "水密舱壁", "plating": "液舱板厚", "top_bottom": "舱顶/舱底骨材", "side": "侧骨材"}[self.kind]

    def _set_status(self, message):
        if self.app.status_callback:
            self.app.status_callback(message)

    @staticmethod
    def _display(value):
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.4f}".rstrip("0").rstrip(".")
        if isinstance(value, bool):
            return "满足" if value else "不满足"
        return str(value)


class WorkbookSummaryPanel(ctk.CTkFrame):
    """Editable view of the two remaining workbook-level summary formulas."""

    LABELS = {
        "X48": "工作簿汇总项 X48 (cm³)",
        "X49": "工作簿汇总项 X49 (cm³)",
        "X50": "工作簿汇总项 X50 (cm³)",
    }

    def __init__(self, app: BulkheadCalculatorFrame, master):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.inputs = app.workbook.summary_defaults()
        self.results: dict[str, Any] = {}
        self._build()
        self.load_from_workbook()

    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(self, text="工作簿汇总公式（原表 X48:X53）", font=ctk.CTkFont(size=15, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=8, pady=(8, 4)
        )
        body = ctk.CTkFrame(self, corner_radius=8)
        body.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        input_card = ctk.CTkFrame(body, corner_radius=8)
        input_card.grid(row=0, column=0, sticky="nsew", padx=(6, 3), pady=6)
        ctk.CTkLabel(input_card, text="工作簿常数输入", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=8, pady=5)
        self.input_tree = ttk.Treeview(input_card, columns=("cell", "label", "value"), show="headings", height=5, selectmode="browse")
        for key, label, width in (("cell", "单元格", 90), ("label", "含义（原表未命名）", 210), ("value", "数值", 140)):
            self.input_tree.heading(key, text=label)
            self.input_tree.column(key, width=width, anchor="w" if key == "label" else "center")
        self.input_tree.pack(fill="both", expand=True, padx=4, pady=4)
        self.editor = CellEditor(self.input_tree, self._on_cell_edited)

        result_card = ctk.CTkFrame(body, corner_radius=8)
        result_card.grid(row=0, column=1, sticky="nsew", padx=(3, 6), pady=6)
        ctk.CTkLabel(result_card, text="计算结果与公式", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=8, pady=5)
        self.total_label = ctk.CTkLabel(result_card, text="X51 汇总体积: — cm³", font=ctk.CTkFont(size=14, weight="bold"))
        self.total_label.pack(anchor="w", padx=10, pady=(4, 2))
        self.weight_label = ctk.CTkLabel(result_card, text="X53 估算钢重: — t", font=ctk.CTkFont(size=14, weight="bold"))
        self.weight_label.pack(anchor="w", padx=10, pady=(2, 6))
        self.log = ctk.CTkTextbox(result_card, font=ctk.CTkFont(family="Consolas", size=11), wrap="word")
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

    def load_from_workbook(self):
        self.inputs = self.app.workbook.summary_defaults()
        self.reload()

    def set_inputs(self, values):
        for cell in self.LABELS:
            if cell in values:
                self.inputs[cell] = values[cell]
        self.reload()

    def reload(self):
        self.input_tree.delete(*self.input_tree.get_children())
        for cell, label in self.LABELS.items():
            self.input_tree.insert("", "end", iid=cell, values=(cell, label, self._display(self.inputs.get(cell))))
        self.calculate_all(show_status=False)

    def _on_cell_edited(self, cell, column_index, text):
        if column_index != 2 or cell not in self.LABELS:
            return
        try:
            self.inputs[cell] = float(text)
        except ValueError:
            messagebox.showerror("输入错误", f"{cell} 必须是数字")
            self.reload()
            return
        self.calculate_all()

    def calculate_all(self, show_status=True):
        try:
            self.results = self.app.workbook.calculate_summary(self.inputs)
            self.total_label.configure(text=f"X51 汇总体积: {self.results['total_cm3']:,.4f} cm³")
            self.weight_label.configure(text=f"X53 估算钢重: {self.results['steel_weight_t']:,.6f} t")
            self.log.delete("1.0", "end")
            self.log.insert("end", self.results["log"])
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            self.results = {"log": f"输入/计算错误: {exc}"}
            self.log.delete("1.0", "end")
            self.log.insert("end", self.results["log"])
        if show_status and self.app.status_callback:
            self.app.status_callback("已重算工作簿汇总")
        return self.results

    @staticmethod
    def _display(value):
        try:
            return f"{float(value):.4f}".rstrip("0").rstrip(".")
        except (TypeError, ValueError):
            return str(value or "")


def create_standalone_app(workbook_path=None):
    """Create a root window around the embeddable frame."""
    ctk.set_appearance_mode("System")
    root = ctk.CTk()
    root.title("ABS 舱壁结构计算")
    root.geometry("1440x900")
    root.minsize(1120, 720)
    frame = BulkheadCalculatorFrame(root, workbook_path=workbook_path)
    frame.pack(fill="both", expand=True)
    return root
