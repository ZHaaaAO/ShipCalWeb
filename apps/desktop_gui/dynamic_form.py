"""
通用动态表单计算页面 (Dynamic Form Page)
=============================================================================
作用：
  为没有手写专属 UI 界面的计算模块自动生成现代、美观、响应式的 CustomTkinter 界面。
  实现方案 A：新模块只需在注册表中声明字段（Field）及算法函数，无需编写一行 GUI 代码，
  桌面客户端即可自动长出完整的输入控件、母型船全局参数同步、格式校验、计算执行与结果展示面板。

特性：
  1. 完整实现 IShipCalcModule 协议（sync_global_params, export_inputs, import_inputs, get_last_result）；
  2. 自动支持深色/浅色自适应主题与母型船同步锁死灰色只读样式（apply_synced_style）；
  3. 输入数据实时类型清洗与安全校验（数值、下拉选项、勾选开关），防止脏输入；
  4. 结构化渲染计算结果，包含合格状态、核心指标卡片与完整报告。
"""

import sys
import tkinter as tk
from typing import Dict, Any, List, Optional, Callable

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False

from apps.desktop_gui.data_bus import (
    IShipCalcModule,
    safe_float,
    apply_synced_style,
    safe_set_entry,
    safe_set_var,
)


class DynamicFormPage(ctk.CTkScrollableFrame if CTK_AVAILABLE else tk.Frame, IShipCalcModule):
    """
    通用动态表单页面控件
    """

    def __init__(self, parent: Any, meta: Any, engine: Any = None):
        if CTK_AVAILABLE:
            super().__init__(parent, corner_radius=10, fg_color=("#f8fafc", "#1e2227"))
        else:
            super().__init__(parent)

        self.meta = meta
        self.engine = engine
        self._last_result: Dict[str, Any] = {}

        # 存储字段控件与变量：{key: {"widget": widget, "var": var, "type": ftype, "field": f}}
        self.field_controls: Dict[str, Dict[str, Any]] = {}

        self._build_header()
        self._build_form()
        self._build_action_bar()
        self._build_result_panel()

    def _build_header(self):
        """构建页面顶部标题、规范出处与描述卡片"""
        header_frame = ctk.CTkFrame(self, corner_radius=8, fg_color=("#ffffff", "#282c34"))
        header_frame.pack(fill=tk.X, padx=12, pady=(10, 8))

        title_text = getattr(self.meta, "title", self.meta.id)
        rule_ref = getattr(self.meta, "rule_ref", "")
        desc = getattr(self.meta, "description", "")

        lbl_title = ctk.CTkLabel(
            header_frame,
            text=title_text,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=17, weight="bold"),
            text_color=("#0f172a", "#f1f5f9"),
            anchor="w"
        )
        lbl_title.pack(fill=tk.X, padx=16, pady=(12, 4))

        sub_info = []
        if rule_ref:
            sub_info.append(f"规范依据: {rule_ref}")
        if desc:
            sub_info.append(desc)

        if sub_info:
            lbl_desc = ctk.CTkLabel(
                header_frame,
                text=" | ".join(sub_info),
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
                text_color=("#64748b", "#94a3b8"),
                anchor="w",
                justify="left"
            )
            lbl_desc.pack(fill=tk.X, padx=16, pady=(0, 10))

    def _build_form(self):
        """根据 fields 元数据自动构建输入表单卡片"""
        fields = getattr(self.meta, "fields", []) or []
        web_fields = [f for f in fields if not f.get("agent_only", False)]

        current_card = None
        card_content = None

        for f in web_fields:
            if "sectionHeader" in f:
                # 分组小标题卡片
                current_card = ctk.CTkFrame(self, corner_radius=8, fg_color=("#ffffff", "#282c34"))
                current_card.pack(fill=tk.X, padx=12, pady=6)

                sec_lbl = ctk.CTkLabel(
                    current_card,
                    text=f["sectionHeader"],
                    font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
                    text_color=("#0284c7", "#60a5fa"),
                    anchor="w"
                )
                sec_lbl.pack(fill=tk.X, padx=16, pady=(10, 6))

                card_content = ctk.CTkFrame(current_card, fg_color="transparent")
                card_content.pack(fill=tk.X, padx=16, pady=(0, 12))
                card_content.columnconfigure(0, weight=0, minsize=180)
                card_content.columnconfigure(1, weight=1)
                continue

            if current_card is None:
                current_card = ctk.CTkFrame(self, corner_radius=8, fg_color=("#ffffff", "#282c34"))
                current_card.pack(fill=tk.X, padx=12, pady=6)
                card_content = ctk.CTkFrame(current_card, fg_color="transparent")
                card_content.pack(fill=tk.X, padx=16, pady=12)
                card_content.columnconfigure(0, weight=0, minsize=180)
                card_content.columnconfigure(1, weight=1)

            key = f.get("key")
            if not key:
                continue

            label_text = f.get("label", key)
            default_val = f.get("val", "")
            ftype = f.get("type", "number")

            row_frame = ctk.CTkFrame(card_content, fg_color="transparent")
            row_frame.pack(fill=tk.X, pady=4)
            row_frame.columnconfigure(0, weight=0, minsize=180)
            row_frame.columnconfigure(1, weight=1)

            lbl = ctk.CTkLabel(
                row_frame,
                text=label_text,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
                text_color=("#334155", "#cbd5e1"),
                anchor="w"
            )
            lbl.grid(row=0, column=0, sticky="w", padx=(0, 10))

            if ftype == "select":
                raw_options = f.get("options", [])
                opt_labels = []
                opt_map = {}
                for opt in raw_options:
                    if isinstance(opt, dict):
                        lbl_str = str(opt.get("label", opt.get("value", "")))
                        v_str = str(opt.get("value", ""))
                        opt_labels.append(lbl_str)
                        opt_map[lbl_str] = v_str
                    else:
                        lbl_str = str(opt)
                        opt_labels.append(lbl_str)
                        opt_map[lbl_str] = lbl_str

                cb = ctk.CTkComboBox(
                    row_frame,
                    values=opt_labels if opt_labels else ["-"],
                    width=280,
                    font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
                )
                if opt_labels:
                    # 匹配默认值
                    match_label = opt_labels[0]
                    for ol, ov in opt_map.items():
                        if ov == str(default_val):
                            match_label = ol
                            break
                    cb.set(match_label)
                cb.grid(row=0, column=1, sticky="w")
                self.field_controls[key] = {
                    "widget": cb,
                    "type": "select",
                    "field": f,
                    "opt_map": opt_map,
                    "rev_map": {v: k for k, v in opt_map.items()}
                }

            elif ftype == "boolean":
                chk_var = tk.BooleanVar(value=bool(default_val))
                chk = ctk.CTkCheckBox(
                    row_frame,
                    text="",
                    variable=chk_var,
                    width=24
                )
                chk.grid(row=0, column=1, sticky="w")
                self.field_controls[key] = {
                    "widget": chk,
                    "var": chk_var,
                    "type": "boolean",
                    "field": f
                }

            else:
                # 默认数值/文本输入框
                entry = ctk.CTkEntry(
                    row_frame,
                    width=220,
                    font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
                )
                safe_set_entry(entry, default_val)
                entry.grid(row=0, column=1, sticky="w")
                self.field_controls[key] = {
                    "widget": entry,
                    "type": ftype,
                    "field": f
                }

    def _build_action_bar(self):
        """构建操作栏：一键计算与重置按钮"""
        action_frame = ctk.CTkFrame(self, fg_color="transparent")
        action_frame.pack(fill=tk.X, padx=12, pady=10)

        self.btn_calc = ctk.CTkButton(
            action_frame,
            text="🚀 执行规范计算 (Calculate)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            fg_color=["#0284c7", "#1f6aa5"],
            hover_color=["#0369a1", "#144870"],
            height=36,
            command=self.calculate
        )
        self.btn_calc.pack(side=tk.LEFT, padx=(0, 10))

        self.lbl_status = ctk.CTkLabel(
            action_frame,
            text="就绪",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("#64748b", "#94a3b8")
        )
        self.lbl_status.pack(side=tk.LEFT, padx=10)

    def _build_result_panel(self):
        """构建结果展示面板"""
        self.result_card = ctk.CTkFrame(self, corner_radius=8, fg_color=("#ffffff", "#282c34"))
        self.result_card.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 14))

        lbl_res_title = ctk.CTkLabel(
            self.result_card,
            text="📊 规范校核与计算结果 (Results)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#0f172a", "#f1f5f9"),
            anchor="w"
        )
        lbl_res_title.pack(fill=tk.X, padx=16, pady=(12, 6))

        # 结果文本/报告输出框
        self.txt_result = ctk.CTkTextbox(
            self.result_card,
            font=("Consolas", 13),
            height=200,
            fg_color=("#f8fafc", "#1e2227"),
            text_color=("#1e293b", "#e2e8f0"),
            border_color=("#cbd5e1", "#334155"),
            border_width=1
        )
        self.txt_result.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 14))

    # =========================================================================
    # IShipCalcModule 标准协议实现
    # =========================================================================

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """从顶栏/方案同步母型船参数 (L, B, D, T_sc, Cb, V, k 等) 并置灰锁定"""
        if not isinstance(params, dict):
            return

        sync_keys = {"L", "B", "D", "T_sc", "T_SC", "T_lc", "T_bal", "Cb", "V", "k", "fr", "fR"}
        for k, v in params.items():
            if k in sync_keys and k in self.field_controls:
                ctrl = self.field_controls[k]
                widget = ctrl.get("widget")
                if ctrl["type"] == "select":
                    rev = ctrl.get("rev_map", {})
                    lbl_val = rev.get(str(v), str(v))
                    if hasattr(widget, "set"):
                        widget.set(lbl_val)
                elif ctrl["type"] == "boolean":
                    if "var" in ctrl:
                        ctrl["var"].set(bool(v))
                else:
                    safe_set_entry(widget, v, readonly=True)

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前界面的全部用户输入为字典"""
        inputs = {}
        for k, ctrl in self.field_controls.items():
            widget = ctrl["widget"]
            ftype = ctrl["type"]
            if ftype == "select":
                cur_label = widget.get() if hasattr(widget, "get") else ""
                val = ctrl.get("opt_map", {}).get(cur_label, cur_label)
                inputs[k] = val
            elif ftype == "boolean":
                inputs[k] = ctrl["var"].get() if "var" in ctrl else False
            else:
                raw_str = widget.get() if hasattr(widget, "get") else ""
                inputs[k] = raw_str
        return inputs

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复输入项"""
        if not isinstance(data, dict):
            return
        for k, val in data.items():
            if k in self.field_controls:
                ctrl = self.field_controls[k]
                widget = ctrl["widget"]
                ftype = ctrl["type"]
                if ftype == "select":
                    rev = ctrl.get("rev_map", {})
                    lbl_val = rev.get(str(val), str(val))
                    if hasattr(widget, "set"):
                        widget.set(lbl_val)
                elif ftype == "boolean":
                    if "var" in ctrl:
                        ctrl["var"].set(bool(val))
                else:
                    safe_set_entry(widget, val)

    def get_last_result(self) -> Dict[str, Any]:
        """获取最近一次计算结果"""
        return self._last_result

    def calculate(self) -> Any:
        """执行规范计算并刷新展示面板"""
        raw_inputs = self.export_inputs()
        clean_inputs = {}

        # 依据字段类型严格转换清洗输入
        for k, ctrl in self.field_controls.items():
            raw_v = raw_inputs.get(k)
            ftype = ctrl["type"]
            f = ctrl["field"]
            if ftype == "number":
                default_f = safe_float(f.get("val", 0.0), 0.0)
                clean_inputs[k] = safe_float(raw_v, default_f)
            elif ftype == "boolean":
                clean_inputs[k] = bool(raw_v)
            else:
                clean_inputs[k] = str(raw_v)

        # 0. 检查是否有未填写的依赖字段需要从响应式数据总线管道自动获取 (Reactive Pipeline)
        req_list = getattr(self.meta, "requires", []) or []
        data_bus = None
        try:
            top = self.winfo_toplevel()
            data_bus = getattr(top, "data_bus", None)
        except Exception:
            pass

        if data_bus and req_list:
            for req_path in req_list:
                parts = req_path.split(".", 1)
                field_key = parts[1] if len(parts) > 1 else parts[0]
                if field_key in clean_inputs and (clean_inputs[field_key] == 0.0 or not clean_inputs[field_key]):
                    pipeline_val = data_bus.get_pipeline_data(req_path)
                    if pipeline_val is not None:
                        clean_inputs[field_key] = pipeline_val
                        # 同步写回界面显示
                        if field_key in self.field_controls:
                            ctrl = self.field_controls[field_key]
                            safe_set_entry(ctrl["widget"], pipeline_val)

        try:
            res = None
            # 优先 1: 直接调用 meta 上的 calc_func 纯计算函数
            if hasattr(self.meta, "calc_func") and callable(self.meta.calc_func):
                import inspect
                sig = inspect.signature(self.meta.calc_func)
                has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
                if has_varkw:
                    target_inputs = clean_inputs
                else:
                    target_inputs = {k: v for k, v in clean_inputs.items() if k in sig.parameters}
                res = self.meta.calc_func(**target_inputs)
            # 优先 2: 通过 engine.execute_tool 统一分发
            elif self.engine is not None and hasattr(self.engine, "execute_tool"):
                res = self.engine.execute_tool(tool_name=self.meta.id, arguments=clean_inputs)
            # 优先 3: 尝试从 core.registry 查找计算函数并绑定 engine
            else:
                from core.registry import REGISTRY
                from core.engine import ShipCalcEngine
                eng = self.engine or ShipCalcEngine()
                calc_fn = REGISTRY.get_calc_func(eng, self.meta.id)
                res = calc_fn(**clean_inputs)

            self._last_result = res if isinstance(res, dict) else {"result": res}
            self.last_result = self._last_result
            if data_bus and isinstance(self._last_result, dict):
                data_bus.store_result(self.meta.id, self._last_result)

            self._render_result(self._last_result)
            self.lbl_status.configure(text="✅ 计算完成", text_color=("#10b981", "#34d399"))
            return res

        except Exception as e:
            err_msg = f"计算出错: {str(e)}"
            self._render_error(err_msg)
            self.lbl_status.configure(text="❌ 计算失败", text_color=("#ef4444", "#f87171"))
            return {"status": "error", "message": str(e)}

    def _render_result(self, res: Dict[str, Any]):
        """渲染格式化计算结果"""
        self.txt_result.delete("1.0", tk.END)
        lines = []

        status = res.get("status", "SUCCESS")
        lines.append(f"【校核状态】: {status}")
        lines.append("-" * 50)

        def _format_dict(d: dict, prefix=""):
            for k, v in d.items():
                if isinstance(v, dict):
                    lines.append(f"{prefix}▶ {k}:")
                    _format_dict(v, prefix + "    ")
                elif isinstance(v, float):
                    lines.append(f"{prefix}  {k}: {v:.4f}")
                else:
                    lines.append(f"{prefix}  {k}: {v}")

        _format_dict(res)
        self.txt_result.insert(tk.END, "\n".join(lines))

    def _render_error(self, err_text: str):
        """渲染错误信息"""
        self.txt_result.delete("1.0", tk.END)
        self.txt_result.insert(tk.END, f"【计算异常】\n\n{err_text}")
