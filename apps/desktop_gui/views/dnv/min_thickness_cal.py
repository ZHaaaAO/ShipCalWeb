import sys
import os
import math
import tkinter as tk
import customtkinter as ctk

from core.assets import dnv_resource_path
from core.rules.dnv.stiffener_database import STIFFENER_DATA
from core.rules.dnv.min_thickness_calc import THICKNESS_DATA, calc_profile_properties
from apps.desktop_gui.data_bus import IShipCalcModule, safe_float, safe_int

# ============================================================================
# 表格列宽交互与水平滚动辅助工具类
# ============================================================================
def _enable_shift_hscroll(h_scroll_frame, *widgets):
    """为指定控件绑定 Shift + 鼠标滚轮水平横向拖动平移"""
    def _on_shift_scroll(event):
        try:
            step = -int(event.delta / 60) if getattr(event, "delta", 0) else 0
            if step != 0 and hasattr(h_scroll_frame, "_parent_canvas"):
                h_scroll_frame._parent_canvas.xview("scroll", step, "units")
                return "break"
        except Exception:
            pass

    for w in widgets:
        try:
            w.bind("<Shift-MouseWheel>", _on_shift_scroll, add="+")
        except Exception:
            pass


def _make_hscroll_responsive(h_scroll_frame, min_width=950):
    """
    使 CTkScrollableFrame(orientation='horizontal') 具备全宽自适应与弹性拉伸能力：
    - 当视口宽度 > min_width 时：自动将内部 Canvas 窗口拉宽至全宽，消除右侧空白；
    - 当视口宽度 < min_width 时：锁定最小宽度保护，平滑启用横向滚动条。
    """
    if not hasattr(h_scroll_frame, "_parent_canvas"):
        return

    canvas = h_scroll_frame._parent_canvas
    window_id = getattr(h_scroll_frame, "_create_window_id", None)
    if not window_id:
        return

    last_applied_w = [None]

    def _on_canvas_configure(event):
        target_w = max(event.width, min_width)
        if last_applied_w[0] == target_w:
            return
        last_applied_w[0] = target_w
        try:
            canvas.itemconfigure(window_id, width=target_w)
        except Exception:
            pass

    canvas.bind("<Configure>", _on_canvas_configure, add="+")


class ResizableTableHelper:
    """提供 CTk 表格列宽鼠标拖动拉伸、双击自适应与动态文字折行适配核心逻辑"""
    def __init__(self, col_widths, thead, row_records, min_col_width=70):
        self.col_widths = list(col_widths)
        self.thead = thead
        self.row_records = row_records
        self.min_col_width = min_col_width
        self.dividers = []
        self._build_dividers()
        self.apply_widths()

    def _build_dividers(self):
        for i in range(len(self.col_widths) - 1):
            div = ctk.CTkFrame(self.thead, width=8, fg_color="transparent", cursor="sb_h_double_arrow")
            bar = ctk.CTkFrame(div, width=2, fg_color=("#94a3b8", "#64748b"))
            bar.place(relx=0.5, rely=0.15, relheight=0.7, anchor="center")

            def _make_events(idx, d_frame, d_bar):
                state = {"start_x": 0, "start_w": 0}
                def _on_enter(e):
                    d_bar.configure(fg_color=("#2563eb", "#60a5fa"), width=3)
                def _on_leave(e):
                    d_bar.configure(fg_color=("#94a3b8", "#64748b"), width=2)
                def _on_press(e):
                    state["start_x"] = e.x_root
                    state["start_w"] = self.col_widths[idx]
                    d_bar.configure(fg_color=("#1d4ed8", "#3b82f6"), width=3)
                def _on_motion(e):
                    dx = e.x_root - state["start_x"]
                    new_w = max(self.min_col_width, state["start_w"] + dx)
                    self.col_widths[idx] = new_w
                    self.apply_widths()
                def _on_release(e):
                    d_bar.configure(fg_color=("#94a3b8", "#64748b"), width=2)
                def _on_double_click(e):
                    self.auto_fit_column(idx)

                d_frame.bind("<Enter>", _on_enter)
                d_frame.bind("<Leave>", _on_leave)
                d_frame.bind("<ButtonPress-1>", _on_press)
                d_frame.bind("<B1-Motion>", _on_motion)
                d_frame.bind("<ButtonRelease-1>", _on_release)
                d_frame.bind("<Double-Button-1>", _on_double_click)

            _make_events(i, div, bar)
            self.dividers.append(div)

    def apply_widths(self):
        cum_x = 0
        for c, w in enumerate(self.col_widths):
            self.thead.columnconfigure(c, minsize=w)
            cum_x += w
            if c < len(self.dividers):
                self.dividers[c].place(x=cum_x - 4, y=0, relheight=1.0)
        for rf, wrap_dict in self.row_records:
            for c, w in enumerate(self.col_widths):
                rf.columnconfigure(c, minsize=w)
            for c, lbl in wrap_dict.items():
                offset = getattr(lbl, "_wraplength_offset", 24)
                lbl.configure(wraplength=max(80, self.col_widths[c] - offset))

    def auto_fit_column(self, col_idx: int):
        max_len = 0
        for rf, wrap_dict in self.row_records:
            lbl = wrap_dict.get(col_idx)
            if lbl and hasattr(lbl, "cget"):
                txt = lbl.cget("text")
                if txt:
                    max_len = max(max_len, len(txt))
        if max_len > 0:
            fit_w = max(self.min_col_width, min(900, int(max_len * 9.5) + 36))
            self.col_widths[col_idx] = fit_w
            self.apply_widths()


# ============================================================================
# 子页面 1：外壳及舱壁最小板厚 (支持列宽拉伸与水平平移)
# ============================================================================
class PlatingMinThicknessFrame(ctk.CTkFrame):
    def __init__(self, master, l_val=200.0, k_val=1.0, **kwargs):
        super().__init__(master, corner_radius=8, fg_color="transparent", **kwargs)
        self.l_val, self.k_val = l_val, k_val
        self.value_labels = []
        self._build_ui()
        self.update_global_params(self.l_val, self.k_val)

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # 顶部公式卡片
        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="外壳及舱壁板最小净厚度规范要求 (Minimum Net Thickness of Plating)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        self.lbl_formula = ctk.CTkLabel(
            header_card, text="", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_formula.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=lambda: self.update_global_params(self.l_val, self.k_val)
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        # 横向水平响应式滚动容器 (支持列宽拉伸与横向滚动平移)
        self.col_widths = [180, 420, 95, 95, 160]
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=2)
        _make_hscroll_responsive(self.h_scroll, min_width=sum(self.col_widths))

        self.table_inner = ctk.CTkFrame(self.h_scroll, fg_color="transparent")
        self.table_inner.pack(fill="both", expand=True)
        self.table_inner.columnconfigure(0, weight=1)
        self.table_inner.rowconfigure(1, weight=1)

        # 表头 (支持鼠标悬浮拖动分隔线)
        self.thead = ctk.CTkFrame(self.table_inner, corner_radius=6, fg_color=("#e2e8f0", "#1f538d"), height=40)
        self.thead.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        self.thead.grid_propagate(False)

        headers = [
            ("构件类别 (Element)", 0, "w"),
            ("结构位置 (Location)", 1, "w"),
            ("系数 a", 2, "center"),
            ("系数 b", 3, "center"),
            ("最小净板厚 t (mm)", 4, "center")
        ]
        for text, col, anchor in headers:
            ctk.CTkLabel(
                self.thead, text=text, anchor=anchor,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"),
                text_color=("#0f172a", "#ffffff")
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=6)

        # 表体滚动容器
        self.scroll_table = ctk.CTkScrollableFrame(self.table_inner, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.scroll_table.grid(row=1, column=0, sticky="nsew")
        self.scroll_table.columnconfigure(0, weight=1)

        _enable_shift_hscroll(self.h_scroll, self.table_inner, self.scroll_table)

        self.row_records = []
        for i, item in enumerate(THICKNESS_DATA):
            row_bg = ("#ffffff", "#2b2b2b") if i % 2 == 0 else ("#f1f5f9", "#212121")
            row_frame = ctk.CTkFrame(self.scroll_table, corner_radius=6, fg_color=row_bg)
            row_frame.grid(row=i, column=0, sticky="ew", padx=2, pady=2)

            lbl_elem = ctk.CTkLabel(row_frame, text=item["Element"], anchor="w", font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"))
            lbl_elem.grid(row=0, column=0, sticky="ew", padx=10, pady=7)
            lbl_elem._wraplength_offset = 20

            lbl_loc = ctk.CTkLabel(row_frame, text=item["Location"], anchor="w", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=11))
            lbl_loc.grid(row=0, column=1, sticky="ew", padx=10, pady=7)
            lbl_loc._wraplength_offset = 24

            ctk.CTkLabel(row_frame, text=f"{item['a']:.2f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=2, sticky="ew", padx=8, pady=7)
            ctk.CTkLabel(row_frame, text=f"{item['b']:.3f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=3, sticky="ew", padx=8, pady=7)

            lbl_t = ctk.CTkLabel(
                row_frame, text="0.00", width=95, corner_radius=6,
                fg_color=("#dbeafe", "#1e3a8a"), text_color=("#1e40af", "#93c5fd"),
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold")
            )
            lbl_t.grid(row=0, column=4, padx=16, pady=5)
            self.value_labels.append((item, lbl_t))
            self.row_records.append((row_frame, {0: lbl_elem, 1: lbl_loc}))

        # 启用列宽鼠标拖动拉伸与自适应辅助器
        self.col_helper = ResizableTableHelper(self.col_widths, self.thead, self.row_records, min_col_width=70)

    def update_global_params(self, L: float, k: float):
        self.l_val, self.k_val = float(L), max(0.0, float(k))
        L2, sqrt_k = min(self.l_val, 300.0), math.sqrt(self.k_val)
        self.lbl_formula.configure(text=f"当前计算参数: L = {self.l_val:.2f} m (L2 = {L2:.2f} m), k = {self.k_val:.3f}  |  公式: t = a + b · L2 · √k")
        for item, lbl in self.value_labels:
            lbl.configure(text=f"{item['a'] + item['b'] * L2 * sqrt_k:.2f} mm")


# ============================================================================
# 子页面 2：PSM 最小板厚 (支持列宽拖动拉伸与横向自适应)
# ============================================================================
class PSMMinThicknessFrame(ctk.CTkFrame):
    def __init__(self, master, l_val=200.0, k_val=1.0, **kwargs):
        super().__init__(master, corner_radius=8, fg_color="transparent", **kwargs)
        self.l_val, self.k_val = l_val, k_val
        self.value_labels = []
        self._build_ui()
        self.update_global_params(self.l_val, self.k_val)

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="主要支撑构件最小净板厚规范要求 (Minimum Net Thickness of PSM)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        self.lbl_formula = ctk.CTkLabel(
            header_card, text="", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_formula.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=lambda: self.update_global_params(self.l_val, self.k_val)
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        # 横向水平响应式滚动容器 (支持列宽拉伸与横向滚动平移)
        self.col_widths = [560, 100, 100, 160]
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=2)
        _make_hscroll_responsive(self.h_scroll, min_width=sum(self.col_widths))

        self.table_inner = ctk.CTkFrame(self.h_scroll, fg_color="transparent")
        self.table_inner.pack(fill="both", expand=True)
        self.table_inner.columnconfigure(0, weight=1)
        self.table_inner.rowconfigure(1, weight=1)

        # 表头 (支持鼠标悬浮拖动分隔线)
        self.thead = ctk.CTkFrame(self.table_inner, corner_radius=6, fg_color=("#e2e8f0", "#1f538d"), height=40)
        self.thead.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        self.thead.grid_propagate(False)

        headers = [
            ("主要支撑构件类别 (Primary Supporting Member)", 0, "w"),
            ("系数 a", 1, "center"),
            ("系数 b", 2, "center"),
            ("最小净板厚 t (mm)", 3, "center")
        ]
        for text, col, anchor in headers:
            ctk.CTkLabel(
                self.thead, text=text, anchor=anchor,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"),
                text_color=("#0f172a", "#ffffff")
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=6)

        # 表体滚动容器
        self.scroll_table = ctk.CTkScrollableFrame(self.table_inner, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.scroll_table.grid(row=1, column=0, sticky="nsew")
        self.scroll_table.columnconfigure(0, weight=1)

        _enable_shift_hscroll(self.h_scroll, self.table_inner, self.scroll_table)

        self.row_records = []
        for i, item in enumerate(PSM_DATA):
            row_bg = ("#ffffff", "#2b2b2b") if i % 2 == 0 else ("#f1f5f9", "#212121")
            row_frame = ctk.CTkFrame(self.scroll_table, corner_radius=6, fg_color=row_bg)
            row_frame.grid(row=i, column=0, sticky="ew", padx=2, pady=3)

            lbl_elem = ctk.CTkLabel(row_frame, text=item["Element"], anchor="w", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=11))
            lbl_elem.grid(row=0, column=0, sticky="ew", padx=12, pady=8)
            lbl_elem._wraplength_offset = 24

            ctk.CTkLabel(row_frame, text=f"{item['a']:.2f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=1, sticky="ew", padx=8, pady=8)
            ctk.CTkLabel(row_frame, text=f"{item['b']:.3f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=2, sticky="ew", padx=8, pady=8)

            lbl_t = ctk.CTkLabel(
                row_frame, text="0.00", width=95, corner_radius=6,
                fg_color=("#dbeafe", "#1e3a8a"), text_color=("#1e40af", "#93c5fd"),
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold")
            )
            lbl_t.grid(row=0, column=3, padx=16, pady=6)
            self.value_labels.append((item, lbl_t))
            self.row_records.append((row_frame, {0: lbl_elem}))

        # 启用列宽鼠标拖动拉伸与自适应辅助器
        self.col_helper = ResizableTableHelper(self.col_widths, self.thead, self.row_records, min_col_width=70)

    def update_global_params(self, L: float, k: float):
        self.l_val, self.k_val = float(L), max(0.0, float(k))
        L2, sqrt_k = min(self.l_val, 300.0), math.sqrt(self.k_val)
        self.lbl_formula.configure(text=f"当前计算参数: L = {self.l_val:.2f} m (L2 = {L2:.2f} m), k = {self.k_val:.3f}  |  公式: t = a + b · L2 · √k")
        for item, lbl in self.value_labels:
            lbl.configure(text=f"{item['a'] + item['b'] * L2 * sqrt_k:.2f} mm")


# ============================================================================
# 子页面 3：PSM 屈曲板厚校核
# ============================================================================
class PSMBucklingFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.psmb_reh_var = tk.DoubleVar(value=235.0)
        self.psmb_sw_var = tk.DoubleVar(value=800.0)
        self.psmb_bf_var = tk.DoubleVar(value=150.0)
        self.psmb_tf_act_var = tk.DoubleVar(value=15.0)
        self.psmb_cw_var = tk.StringVar(value="100 (default)")
        self.psmb_ptype_var = tk.StringVar(value="Angle, L2 and L3 bars")
        self.psmb_cf_cond_var = tk.BooleanVar(value=False)
        self._build_ui()

    def _build_ui(self):
        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.pack(fill=tk.X, padx=8, pady=(8, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="主要支撑构件屈曲板厚校核 (Buckling Thickness of PSM)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            header_card, text="规范依据: DNV-RU-SHIP Pt.3 Ch.8 Sec.2  |  腹板 tw ≥ (sw/Cw)·√(ReH/235)，面板 tf ≥ (bf-out/Cf)·√(ReH/235)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray40", "gray70")
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=self.calculate
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill=tk.X, padx=8, pady=6)

        ctk.CTkLabel(card, text="PSM 屈曲输入参数 (PSM Buckling Parameters)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))
        ctk.CTkLabel(card, text="材料屈服强度 ReH (N/mm²):").grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psmb_reh_var, width=140).grid(row=1, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="板宽/加强筋间距 sw (mm):").grid(row=2, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psmb_sw_var, width=140).grid(row=2, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="腹板细长比系数 Cw:").grid(row=3, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(card, values=["100 (default)", "125 (双壳结构)"], variable=self.psmb_cw_var, width=200, state="readonly").grid(row=3, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="骨材截面类型 (Profile):").grid(row=4, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(card, variable=self.psmb_ptype_var, values=["Angle, L2 and L3 bars", "T-bars", "Bulb bars", "Flat bars"], width=200, state="readonly", command=self.on_psmb_ptype_change).grid(row=4, column=1, padx=14, pady=6, sticky="w")

        self.lbl_psmb_bf = ctk.CTkLabel(card, text="面板自由伸出宽度 bf-out (mm):")
        self.lbl_psmb_bf.grid(row=5, column=0, padx=14, pady=6, sticky="w")
        self.ent_psmb_bf = ctk.CTkEntry(
            card,
            textvariable=self.psmb_bf_var,
            width=140,
            fg_color=("#ffffff", "#2b2b2b"),
            text_color=("#0f172a", "#f8fafc"),
            border_color=("#cbd5e1", "#475569"),
        )
        self.ent_psmb_bf.grid(row=5, column=1, padx=14, pady=6, sticky="w")

        self.lbl_psmb_tf = ctk.CTkLabel(card, text="实际面板厚度 tf_act (mm, 选填):")
        self.lbl_psmb_tf.grid(row=6, column=0, padx=14, pady=6, sticky="w")
        self.ent_psmb_tf = ctk.CTkEntry(card, textvariable=self.psmb_tf_act_var, width=140)
        self.ent_psmb_tf.grid(row=6, column=1, padx=14, pady=6, sticky="w")

        self.chk_psmb_cf = ctk.CTkCheckBox(card, text="非连续直面板并带有端部肘板 (Cf=22)", variable=self.psmb_cf_cond_var)
        self.chk_psmb_cf.grid(row=7, column=0, columnspan=2, padx=14, pady=8, sticky="w")

        res_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        res_card.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        ctk.CTkLabel(res_card, text="计算结果 (Minimum Thickness Results)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).pack(anchor="w", padx=12, pady=(10, 4))
        self.txt_psmb_res = ctk.CTkTextbox(res_card, height=220, font=("Consolas", 13))
        self.txt_psmb_res.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

    def on_psmb_ptype_change(self, event=None):
        if self.psmb_ptype_var.get() in ["Flat bars", "Bulb bars"]:
            self.ent_psmb_bf.configure(
                state="disabled",
                fg_color=("#e2e8f0", "#1e293b"),
                text_color=("#64748b", "#94a3b8"),
                border_color=("#cbd5e1", "#334155"),
            )
            self.ent_psmb_tf.configure(state="disabled")
            self.chk_psmb_cf.grid_remove()
        else:
            self.ent_psmb_bf.configure(
                state="normal",
                fg_color=("#ffffff", "#2b2b2b"),
                text_color=("#0f172a", "#f8fafc"),
                border_color=("#94a3b8", "#565b6e"),
            )
            self.ent_psmb_tf.configure(state="normal")
            self.chk_psmb_cf.grid()

    def calculate(self):
        try:
            ReH, sw = self.psmb_reh_var.get(), self.psmb_sw_var.get()
            Cw = 125 if "125" in str(self.psmb_cw_var.get()) else 100
            ptype = self.psmb_ptype_var.get()
            bf_out, tf_act = self.psmb_bf_var.get(), self.psmb_tf_act_var.get()

            tw_req = (sw / Cw) * math.sqrt(ReH / 235) if Cw > 0 and ReH > 0 else 0
            res = f"【PSM 屈曲最小板厚计算结果】\n{'-'*50}\n材料 ReH: {ReH} N/mm²\n\n"
            res += f"a) 腹板 (Web plate):\n   - 板宽/加强筋间距 sw = {sw} mm | Cw = {Cw}\n   ▶ 要求腹板净厚度 tw ≥ {tw_req:.2f} mm\n\n"

            Cf = (22 if self.psmb_cf_cond_var.get() else 12) if ptype in ["Angle, L2 and L3 bars", "T-bars"] else None
            if Cf is not None and ReH > 0:
                tf_req = (bf_out / Cf) * math.sqrt(ReH / 235)
                res += f"b) 面板 (Flange):\n   - 自由伸出宽度 bf-out = {bf_out} mm | Cf = {Cf}\n   ▶ 要求面板净厚度 tf ≥ {tf_req:.2f} mm\n"
                if tf_act > 0:
                    if tf_act < tf_req:
                        bf_max = Cf * tf_act * math.sqrt(235 / ReH)
                        res += f"\n⚠️ 实际面板厚度 tf_act ({tf_act} mm) < {tf_req:.2f} mm，有效自由伸出宽度应 ≤ {bf_max:.2f} mm\n"
                    else:
                        res += f"\n✅ 实际面板厚度 tf_act ({tf_act} mm) 满足规范要求。\n"
            else:
                res += "b) 面板 (Flange): 该截面类型无需校核面板屈曲。\n"

            self.txt_psmb_res.delete("1.0", tk.END)
            self.txt_psmb_res.insert(tk.END, res)
        except Exception as e:
            self.txt_psmb_res.delete("1.0", tk.END)
            self.txt_psmb_res.insert(tk.END, f"计算异常: {e}")

    def export_inputs(self) -> dict:
        return {
            "reh": float(self.psmb_reh_var.get()), "sw": float(self.psmb_sw_var.get()),
            "cw": str(self.psmb_cw_var.get()), "ptype": str(self.psmb_ptype_var.get()),
            "bf": float(self.psmb_bf_var.get()), "tf_act": float(self.psmb_tf_act_var.get()),
            "cf_cond": bool(self.psmb_cf_cond_var.get())
        }

    def import_inputs(self, d: dict):
        if not isinstance(d, dict): return
        if "reh" in d: self.psmb_reh_var.set(d["reh"])
        if "sw" in d: self.psmb_sw_var.set(d["sw"])
        if "cw" in d: self.psmb_cw_var.set(d["cw"])
        if "ptype" in d: self.psmb_ptype_var.set(d["ptype"])
        if "bf" in d: self.psmb_bf_var.set(d["bf"])
        if "tf_act" in d: self.psmb_tf_act_var.set(d["tf_act"])
        if "cf_cond" in d: self.psmb_cf_cond_var.set(d["cf_cond"])
        self.on_psmb_ptype_change()
        self.calculate()


# ============================================================================
# 子页面 4：骨材及防倾肘板最小板厚 (纯 CTk 卡片表格)
# ============================================================================
class StiffenerMinThicknessFrame(ctk.CTkFrame):
    def __init__(self, master, l_val=200.0, k_val=1.0, **kwargs):
        super().__init__(master, corner_radius=8, fg_color="transparent", **kwargs)
        self.l_val, self.k_val = l_val, k_val
        self.value_labels = []
        self._build_ui()
        self.update_global_params(self.l_val, self.k_val)

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="骨材及防倾肘板最小净板厚要求 (Minimum Net Thickness of Stiffeners)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        self.lbl_formula = ctk.CTkLabel(
            header_card, text="", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_formula.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=lambda: self.update_global_params(self.l_val, self.k_val)
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        # 横向水平响应式滚动容器 (支持列宽拉伸与横向滚动平移)
        self.col_widths = [260, 480, 95, 95, 160]
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=2)
        _make_hscroll_responsive(self.h_scroll, min_width=sum(self.col_widths))

        self.table_inner = ctk.CTkFrame(self.h_scroll, fg_color="transparent")
        self.table_inner.pack(fill="both", expand=True)
        self.table_inner.columnconfigure(0, weight=1)
        self.table_inner.rowconfigure(1, weight=1)

        # 表头 (支持鼠标悬浮拖动分隔线)
        self.thead = ctk.CTkFrame(self.table_inner, corner_radius=6, fg_color=("#e2e8f0", "#1f538d"), height=40)
        self.thead.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        self.thead.grid_propagate(False)

        headers = [
            ("构件类别 (Element)", 0, "w"),
            ("结构位置 (Location)", 1, "w"),
            ("系数 a", 2, "center"),
            ("系数 b", 3, "center"),
            ("最小净板厚 t (mm)", 4, "center")
        ]
        for text, col, anchor in headers:
            ctk.CTkLabel(
                self.thead, text=text, anchor=anchor,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"),
                text_color=("#0f172a", "#ffffff")
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=6)

        # 表体滚动容器
        self.scroll_table = ctk.CTkScrollableFrame(self.table_inner, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.scroll_table.grid(row=1, column=0, sticky="nsew")
        self.scroll_table.columnconfigure(0, weight=1)

        _enable_shift_hscroll(self.h_scroll, self.table_inner, self.scroll_table)

        self.row_records = []
        for i, item in enumerate(STIFFENER_MIN_DATA):
            row_bg = ("#ffffff", "#2b2b2b") if i % 2 == 0 else ("#f1f5f9", "#212121")
            row_frame = ctk.CTkFrame(self.scroll_table, corner_radius=6, fg_color=row_bg)
            row_frame.grid(row=i, column=0, sticky="ew", padx=2, pady=3)

            lbl_elem = ctk.CTkLabel(row_frame, text=item["Element"], anchor="w", font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"))
            lbl_elem.grid(row=0, column=0, sticky="ew", padx=10, pady=8)
            lbl_elem._wraplength_offset = 20

            lbl_loc = ctk.CTkLabel(row_frame, text=item["Location"], anchor="w", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=11))
            lbl_loc.grid(row=0, column=1, sticky="ew", padx=10, pady=8)
            lbl_loc._wraplength_offset = 20

            ctk.CTkLabel(row_frame, text=f"{item['a']:.2f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=2, sticky="ew", padx=8, pady=8)
            ctk.CTkLabel(row_frame, text=f"{item['b']:.3f}", anchor="center", font=ctk.CTkFont(family="Consolas", size=11)).grid(row=0, column=3, sticky="ew", padx=8, pady=8)

            lbl_t = ctk.CTkLabel(
                row_frame, text="0.00", width=95, corner_radius=6,
                fg_color=("#dbeafe", "#1e3a8a"), text_color=("#1e40af", "#93c5fd"),
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold")
            )
            lbl_t.grid(row=0, column=4, padx=16, pady=6)
            self.value_labels.append((item, lbl_t))
            self.row_records.append((row_frame, {0: lbl_elem, 1: lbl_loc}))

        # 启用列宽鼠标拖动拉伸与自适应辅助器
        self.col_helper = ResizableTableHelper(self.col_widths, self.thead, self.row_records, min_col_width=70)

    def update_global_params(self, L: float, k: float):
        self.l_val, self.k_val = float(L), max(0.0, float(k))
        L1 = min(self.l_val, 250.0)
        self.lbl_formula.configure(text=f"当前计算参数: L = {self.l_val:.2f} m (L1 = {L1:.2f} m)  |  公式: t = a + b · L1")
        for item, lbl in self.value_labels:
            lbl.configure(text=f"{item['a'] + item['b'] * L1:.2f} mm")


# ============================================================================
# 子页面 5：加强筋屈曲板厚要求
# ============================================================================
class StiffenerBucklingFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.bk_reh_var = tk.DoubleVar(value=235.0)
        self.bk_ptype_var = tk.StringVar(value="Angle, L2 and L3 bars")
        self.bk_hw_var = tk.DoubleVar(value=250.0)
        self.bk_bf_var = tk.DoubleVar(value=90.0)
        self.bk_tf_act_var = tk.DoubleVar(value=12.0)
        self.bk_cf_cond_var = tk.BooleanVar(value=False)
        self.bk_cw_cond_var = tk.StringVar(value="Default (Cw=22)")
        self._build_ui()

    def _build_ui(self):
        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.pack(fill=tk.X, padx=8, pady=(8, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="加强筋屈曲板厚校核 (Buckling Thickness of Stiffeners)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            header_card, text="规范依据: DNV-RU-SHIP Pt.3 Ch.8 Sec.2  |  腹板 tw ≥ (hw/Cw)·√(ReH/235)，面板 tf ≥ (bf-out/Cf)·√(ReH/235)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray40", "gray70")
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=self.calculate
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill=tk.X, padx=8, pady=6)
        ctk.CTkLabel(card, text="加强筋屈曲参数输入 (Stiffener Buckling Parameters)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))

        ctk.CTkLabel(card, text="材料屈服强度 ReH (N/mm²):").grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.bk_reh_var, width=140).grid(row=1, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="骨材类型 (Type of Profile):").grid(row=2, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(card, variable=self.bk_ptype_var, values=["Angle, L2 and L3 bars", "T-bars", "Bulb bars", "Flat bars"], width=200, state="readonly", command=self.on_bk_ptype_change).grid(row=2, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="腹板高度 hw (mm):").grid(row=3, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.bk_hw_var, width=140).grid(row=3, column=1, padx=14, pady=6, sticky="w")

        self.lbl_bk_bf = ctk.CTkLabel(card, text="面板自由边宽度 bf-out (mm):")
        self.lbl_bk_bf.grid(row=4, column=0, padx=14, pady=6, sticky="w")
        self.ent_bk_bf = ctk.CTkEntry(card, textvariable=self.bk_bf_var, width=140)
        self.ent_bk_bf.grid(row=4, column=1, padx=14, pady=6, sticky="w")

        self.lbl_bk_tf = ctk.CTkLabel(card, text="实际面板厚度 tf_act (mm, 选填):")
        self.lbl_bk_tf.grid(row=5, column=0, padx=14, pady=6, sticky="w")
        self.ent_bk_tf = ctk.CTkEntry(card, textvariable=self.bk_tf_act_var, width=140)
        self.ent_bk_tf.grid(row=5, column=1, padx=14, pady=6, sticky="w")

        cond_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        cond_card.pack(fill=tk.X, padx=8, pady=8)
        cond_title_row = ctk.CTkFrame(cond_card, fg_color="transparent")
        cond_title_row.pack(anchor="w", padx=14, pady=(10, 6))
        ctk.CTkLabel(
            cond_title_row,
            text="特殊约束条件 (Special Conditions)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            text_color=("#0284c7", "#38bdf8"),
        ).pack(side=tk.LEFT)
        self.buckling_help_label = ctk.CTkLabel(
            cond_title_row,
            text="?",
            width=20,
            height=20,
            corner_radius=10,
            fg_color=("#e0f2fe", "#153047"),
            text_color=("#0284c7", "#38bdf8"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            cursor="hand2",
        )
        self.buckling_help_label.pack(side=tk.LEFT, padx=(8, 0))
        self.buckling_help_label.bind("<Enter>", self._show_buckling_tooltip)
        self.buckling_help_label.bind("<Leave>", self._hide_buckling_tooltip)
        self._buckling_tooltip_window = None
        self._buckling_photo = None

        self.chk_bk_cf = ctk.CTkCheckBox(cond_card, text="非连续直面板并带有端部肘板 (Cf=22)", variable=self.bk_cf_cond_var)
        self.chk_bk_cf.pack(anchor="w", padx=14, pady=6)

        self.cw_box = ctk.CTkFrame(cond_card, fg_color="transparent")
        self.cw_box.pack(fill=tk.X, padx=14, pady=6)
        ctk.CTkLabel(self.cw_box, text="扁钢约束条件 (Cw):").pack(side=tk.LEFT, padx=(0, 8))
        ctk.CTkComboBox(self.cw_box, variable=self.bk_cw_cond_var, values=["Default (Cw=22)", "横向受载&不参与总纵(Cw=26)", "于压载舱水密肋板上(Cw=30)"], width=230, state="readonly").pack(side=tk.LEFT)

        res_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        res_card.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        ctk.CTkLabel(res_card, text="计算结果 (Calculation Results)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).pack(anchor="w", padx=12, pady=(10, 4))
        self.txt_bk_res = ctk.CTkTextbox(res_card, height=220, font=("Consolas", 13))
        self.txt_bk_res.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
        self.on_bk_ptype_change()

    def _show_buckling_tooltip(self, event):
        if self._buckling_tooltip_window is not None:
            return

        self._buckling_tooltip_window = tk.Toplevel(self)
        self._buckling_tooltip_window.wm_overrideredirect(True)
        self._buckling_tooltip_window.wm_geometry(f"+{event.x_root + 15}+{event.y_root + 10}")
        self._buckling_tooltip_window.attributes("-topmost", True)
        frame = tk.Frame(self._buckling_tooltip_window, background="#ffffff", relief="solid", borderwidth=1)
        frame.pack(fill="both", expand=True)

        try:
            from pathlib import Path
            from PIL import Image, ImageTk

            image_path = dnv_resource_path("bracket_calc", "buckling.png")
            with Image.open(image_path) as source_image:
                image = source_image.copy()
            image.thumbnail((480, 360), getattr(Image, "Resampling", Image).LANCZOS)
            self._buckling_photo = ImageTk.PhotoImage(image, master=self._buckling_tooltip_window)
            tk.Label(frame, image=self._buckling_photo, background="#ffffff").pack(padx=5, pady=5)
        except (ImportError, OSError, AttributeError):
            self._buckling_photo = None
            tk.Label(frame, text="屈曲特殊约束示意图不可用", background="#ffffff").pack(padx=10, pady=8)

    def _hide_buckling_tooltip(self, event=None):
        if self._buckling_tooltip_window is not None:
            self._buckling_tooltip_window.destroy()
            self._buckling_tooltip_window = None
            self._buckling_photo = None

    def on_bk_ptype_change(self, event=None):
        ptype = self.bk_ptype_var.get()
        if ptype == "Flat bars":
            self.lbl_bk_bf.grid_remove(); self.ent_bk_bf.grid_remove()
            self.lbl_bk_tf.grid_remove(); self.ent_bk_tf.grid_remove()
            self.chk_bk_cf.pack_forget()
            self.cw_box.pack(fill=tk.X, padx=14, pady=6)
        elif ptype == "Bulb bars":
            self.lbl_bk_bf.grid_remove(); self.ent_bk_bf.grid_remove()
            self.lbl_bk_tf.grid_remove(); self.ent_bk_tf.grid_remove()
            self.chk_bk_cf.pack_forget(); self.cw_box.pack_forget()
        else:
            self.lbl_bk_bf.grid(); self.ent_bk_bf.grid()
            self.lbl_bk_tf.grid(); self.ent_bk_tf.grid()
            self.chk_bk_cf.pack(anchor="w", padx=14, pady=6)
            self.cw_box.pack_forget()

    def calculate(self):
        try:
            ReH, ptype = self.bk_reh_var.get(), self.bk_ptype_var.get()
            hw, bf_out, tf_act = self.bk_hw_var.get(), self.bk_bf_var.get(), self.bk_tf_act_var.get()
            Cw, Cf = 75, None
            if ptype == "Bulb bars": Cw = 45
            elif ptype in ["Angle, L2 and L3 bars", "T-bars"]: Cw, Cf = 75, (22 if self.bk_cf_cond_var.get() else 12)
            elif ptype == "Flat bars":
                cond = self.bk_cw_cond_var.get()
                Cw = 26 if "26" in cond else (30 if "30" in cond else 22)

            tw_req = (hw / Cw) * math.sqrt(ReH / 235) if Cw > 0 and ReH > 0 else 0
            res = f"【加强筋屈曲板厚校核结果】\n{'-'*50}\n材料 ReH: {ReH} N/mm² | 骨材类型: {ptype}\n"
            res += f"腹板细长比系数 Cw = {Cw}\n▶ 腹板最小板厚要求 tw ≥ {tw_req:.2f} mm\n\n"
            if Cf is not None and ReH > 0:
                tf_req = (bf_out / Cf) * math.sqrt(ReH / 235)
                res += f"面板细长比系数 Cf = {Cf}\n▶ 面板最小板厚要求 tf ≥ {tf_req:.2f} mm\n"
                if tf_act > 0:
                    if tf_act < tf_req:
                        bf_max = Cf * tf_act * math.sqrt(235 / ReH)
                        res += f"\n⚠️ 实际面板厚度 tf_act ({tf_act} mm) < {tf_req:.2f} mm，有效自由伸出宽度应 ≤ {bf_max:.2f} mm\n"
                    else:
                        res += f"\n✅ 实际面板厚度 tf_act ({tf_act} mm) 满足规范要求。\n"
            else:
                res += "注: 该骨材类型无需校核面板屈曲。\n"

            self.txt_bk_res.delete("1.0", tk.END)
            self.txt_bk_res.insert(tk.END, res)
        except Exception as e:
            self.txt_bk_res.delete("1.0", tk.END)
            self.txt_bk_res.insert(tk.END, f"计算异常: {e}")

    def export_inputs(self) -> dict:
        return {
            "reh": float(self.bk_reh_var.get()), "ptype": str(self.bk_ptype_var.get()),
            "hw": float(self.bk_hw_var.get()), "bf": float(self.bk_bf_var.get()),
            "tf_act": float(self.bk_tf_act_var.get()), "cf_cond": bool(self.bk_cf_cond_var.get()),
            "cw_cond": str(self.bk_cw_cond_var.get())
        }

    def import_inputs(self, d: dict):
        if not isinstance(d, dict): return
        if "reh" in d: self.bk_reh_var.set(d["reh"])
        if "ptype" in d: self.bk_ptype_var.set(d["ptype"])
        if "hw" in d: self.bk_hw_var.set(d["hw"])
        if "bf" in d: self.bk_bf_var.set(d["bf"])
        if "tf_act" in d: self.bk_tf_act_var.set(d["tf_act"])
        if "cf_cond" in d: self.bk_cf_cond_var.set(d["cf_cond"])
        if "cw_cond" in d: self.bk_cw_cond_var.set(d["cw_cond"])
        self.on_bk_ptype_change()
        self.calculate()


# ============================================================================
# 子页面 6：PSM 腹板加强筋刚度与选型
# ============================================================================
class PSMWebStiffenerFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, l_val=200.0, k_val=1.0, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.l_val, self.k_val = l_val, k_val
        self.psm_arr_var = tk.StringVar(value="A: 平行于PSM跨距 (Fitted along PSM span)")
        self.psm_reh_var = tk.DoubleVar(value=235.0)
        self.psm_l_var = tk.DoubleVar(value=2.4)
        self.psm_c_var = tk.DoubleVar(value=0.72)
        self.psm_s_var = tk.DoubleVar(value=800.0)
        self.psm_tw_var = tk.DoubleVar(value=12.0)
        self.psm_type_sel_var = tk.StringVar(value="-- 自定义PSM板厚 --")

        self.psm_iter_ptype_var = tk.StringVar(value="球扁钢 (HP Bulb)")
        self.psm_iter_cf_cond_var = tk.BooleanVar(value=False)
        self.psm_iter_cw_cond_var = tk.StringVar(value="Default (Cw=22)")
        self.psm_manual_check_var = tk.BooleanVar(value=False)
        self.psm_manual_hw_var = tk.DoubleVar(value=160.0)
        self.psm_manual_tw_var = tk.DoubleVar(value=8.0)
        self.psm_manual_bf_var = tk.DoubleVar(value=0.0)
        self.psm_manual_tf_var = tk.DoubleVar(value=0.0)
        self._build_ui()

    def _build_ui(self):
        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.pack(fill=tk.X, padx=8, pady=(8, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="PSM 腹板加强筋刚度与选型 (Web Stiffeners of PSM)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            header_card, text="规范依据: DNV-RU-SHIP Pt.3 Ch.8 Sec.2  |  腹板加强筋最小惯性矩 Ist 与最优骨材迭代推荐",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray40", "gray70")
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=self.calculate
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill=tk.X, padx=8, pady=6)
        ctk.CTkLabel(card, text="PSM 腹板加强筋参数输入 (Web Stiffeners of PSM)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))

        ctk.CTkLabel(card, text="布置方式:").grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(card, variable=self.psm_arr_var, values=["A: 平行于PSM跨距 (Fitted along PSM span)", "B: 垂直于PSM跨距 (Fitted normal to PSM span)"], width=340, state="readonly", command=self.on_psm_arr_change).grid(row=1, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="材料屈服强度 ReH (N/mm²):").grid(row=2, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psm_reh_var, width=140).grid(row=2, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="板格长度/加强筋跨距 l (m):").grid(row=3, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psm_l_var, width=140).grid(row=3, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="细长比系数 C:").grid(row=4, column=0, padx=14, pady=6, sticky="w")
        self.ent_psm_c = ctk.CTkEntry(card, textvariable=self.psm_c_var, width=140)
        self.ent_psm_c.grid(row=4, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="加强筋间距 s (mm):").grid(row=5, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psm_s_var, width=140).grid(row=5, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="PSM 所属类别 (自动联动板厚):").grid(row=6, column=0, padx=14, pady=6, sticky="w")
        psm_type_list = ["-- 自定义PSM板厚 --"] + [item["Element"] for item in PSM_DATA]
        ctk.CTkComboBox(card, variable=self.psm_type_sel_var, values=psm_type_list, width=420, state="readonly", command=self.on_psm_type_for_tw_change).grid(row=6, column=1, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="PSM 腹板净厚度 tw (mm):").grid(row=7, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.psm_tw_var, width=140).grid(row=7, column=1, padx=14, pady=6, sticky="w")

        self.iter_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.iter_card.pack(fill=tk.X, padx=8, pady=8)
        ctk.CTkLabel(self.iter_card, text="迭代寻求最优骨材规格 (Profile Optimization)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))

        ctk.CTkLabel(self.iter_card, text="骨材截面形式:").grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(self.iter_card, variable=self.psm_iter_ptype_var, values=["球扁钢 (HP Bulb)", "焊接T型钢 (Welded T)", "扁钢 (Flat Bar)"], width=220, state="readonly", command=self.on_psm_iter_type_change).grid(row=1, column=1, padx=14, pady=6, sticky="w")

        self.chk_iter_cf = ctk.CTkCheckBox(self.iter_card, text="非连续直面板并带有端部肘板 (Cf=22)", variable=self.psm_iter_cf_cond_var)
        self.chk_iter_cf.grid(row=2, column=0, columnspan=2, padx=14, pady=6, sticky="w")

        self.cw_iter_box = ctk.CTkFrame(self.iter_card, fg_color="transparent")
        self.cw_iter_box.grid(row=3, column=0, columnspan=2, padx=14, pady=6, sticky="w")
        ctk.CTkLabel(self.cw_iter_box, text="扁钢额外约束 (Cw):").pack(side=tk.LEFT, padx=(0, 8))
        ctk.CTkComboBox(self.cw_iter_box, variable=self.psm_iter_cw_cond_var, values=["Default (Cw=22)", "横向受载，不参与船体梁总纵弯曲(Cw=26)", "于压载舱水密肋板上(Cw=30)"], width=280, state="readonly").pack(side=tk.LEFT)

        self.psm_manual_frame = ctk.CTkFrame(self.iter_card, fg_color="transparent")
        for lbl_txt, var, attr in [("hw:", self.psm_manual_hw_var, None), ("tw:", self.psm_manual_tw_var, None), ("bf:", self.psm_manual_bf_var, "ent_manual_bf"), ("tf:", self.psm_manual_tf_var, "ent_manual_tf")]:
            ctk.CTkLabel(self.psm_manual_frame, text=lbl_txt).pack(side=tk.LEFT, padx=(4, 2))
            ent = ctk.CTkEntry(self.psm_manual_frame, textvariable=var, width=70)
            ent.pack(side=tk.LEFT, padx=(0, 6))
            if attr: setattr(self, attr, ent)

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill=tk.X, padx=8, pady=8)
        ctk.CTkCheckBox(btn_row, text="手动输入骨材规格进行校核", variable=self.psm_manual_check_var, command=self.on_psm_manual_check).pack(side=tk.LEFT, padx=(0, 14))
        self.lbl_psm_rec = ctk.CTkLabel(btn_row, text="", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#1f538d", "#60a5fa"))
        self.lbl_psm_rec.pack(side=tk.LEFT)

        res_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        res_card.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        ctk.CTkLabel(res_card, text="校核与推荐规格结果 (Scantling Results)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).pack(anchor="w", padx=12, pady=(10, 4))
        self.txt_psm_res = ctk.CTkTextbox(res_card, height=240, font=("Consolas", 13))
        self.txt_psm_res.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

        self.on_psm_arr_change()
        self.on_psm_iter_type_change()

    def update_global_params(self, L: float, k: float):
        self.l_val, self.k_val = float(L), max(0.0, float(k))
        self.on_psm_type_for_tw_change()

    def on_psm_arr_change(self, event=None):
        self.ent_psm_c.configure(state="normal" if self.psm_arr_var.get().startswith("A") else "disabled")

    def on_psm_type_for_tw_change(self, event=None):
        sel = self.psm_type_sel_var.get()
        if sel == "-- 自定义PSM板厚 --": return
        L2 = min(self.l_val, 300.0)
        for item in PSM_DATA:
            if item["Element"] == sel:
                self.psm_tw_var.set(round(item["a"] + item["b"] * L2 * math.sqrt(self.k_val), 2))
                break

    def on_psm_iter_type_change(self, event=None):
        ptype = self.psm_iter_ptype_var.get()
        self.chk_iter_cf.grid_remove(); self.cw_iter_box.grid_remove()
        if "Welded T" in ptype or "T型钢" in ptype: self.chk_iter_cf.grid()
        elif "Flat Bar" in ptype or "扁钢" in ptype: self.cw_iter_box.grid()
        state = "disabled" if ptype in ["Flat Bar", "扁钢 (Flat Bar)", "球扁钢 (HP Bulb)"] else "normal"
        self.ent_manual_bf.configure(state=state); self.ent_manual_tf.configure(state=state)

    def on_psm_manual_check(self):
        if self.psm_manual_check_var.get():
            self.psm_manual_frame.grid(row=4, column=0, columnspan=2, padx=14, pady=6, sticky="w")
        else:
            self.psm_manual_frame.grid_remove()

    def calculate(self):
        try:
            l, arr, ptype = self.psm_l_var.get(), self.psm_arr_var.get(), self.psm_iter_ptype_var.get()
            s, tw_psm, ReH = self.psm_s_var.get(), self.psm_tw_var.get(), self.psm_reh_var.get()
            if l <= 0 or s <= 0 or tw_psm <= 0 or ReH <= 0:
                self.txt_psm_res.delete("1.0", tk.END)
                self.txt_psm_res.insert(tk.END, "错误：跨距 l、间距 s、腹板厚度 tw 及材料 ReH 必须大于 0！")
                return

            Cw, Cf = 75, None
            if "HP Bulb" in ptype or "球扁钢" in ptype: Cw, lib_key = 45, "HP"
            elif "Welded T" in ptype or "T型钢" in ptype: Cw, Cf, lib_key = 75, (22 if self.psm_iter_cf_cond_var.get() else 12), "Welded T"
            else:
                cond = self.psm_iter_cw_cond_var.get()
                Cw, lib_key = (26 if "26" in cond else (30 if "30" in cond else 22)), "FB"

            if self.psm_manual_check_var.get():
                hw_for_calc, t = self.psm_manual_hw_var.get(), self.psm_manual_tw_var.get()
                cur_bf = 0.0 if lib_key in ["FB", "HP"] else self.psm_manual_bf_var.get()
                cur_tf = 0.0 if lib_key in ["FB", "HP"] else self.psm_manual_tf_var.get()
                tw_req = (hw_for_calc / Cw) * math.sqrt(ReH / 235)
                tw_ok = (t >= tw_req)
                res = f"目标骨材类型: {ptype} (手动校核模式)\n{'-'*60}\n"
                res += f"  - 腹板屈曲要求: tw ({t:.1f} mm) >= {tw_req:.2f} mm ... {'✅ 满足' if tw_ok else '❌ 不满足'}\n"
                tf_ok = True
                if Cf is not None and cur_bf > 0:
                    bf_out = (cur_bf - t) / 2.0
                    tf_req = (bf_out / Cf) * math.sqrt(ReH / 235)
                    tf_ok = (cur_tf >= tf_req)
                    res += f"  - 面板屈曲要求: tf ({cur_tf:.1f} mm) >= {tf_req:.2f} mm ... {'✅ 满足' if tf_ok else '❌ 不满足'}\n"
                _, Area_full, _, Iy_full, _, _, _, _, _ = calc_profile_properties(ptype, hw_for_calc, t, cur_bf, cur_tf, s, tw_psm)
                Ist_search, Aeff_search = Iy_full / 1e4, Area_full / 100.0
                Ist_req_search = self.psm_c_var.get() * (l**2) * Aeff_search * (ReH / 235.0) if arr.startswith("A") else 1.14 * l * (s**2) * tw_psm * ((2.5 * 1000 * l / s) - (2 * s / (1000 * l))) * (ReH / 235.0) * 1e-5
                ist_ok = (Ist_search >= Ist_req_search)
                res += f"  - 实际惯性矩 I_st: {Ist_search:.2f} cm⁴ vs 要求 {Ist_req_search:.2f} cm⁴ ... {'✅ 满足' if ist_ok else '❌ 不满足'}\n"
                all_ok = tw_ok and tf_ok and ist_ok
                self.lbl_psm_rec.configure(
                    text="✅ 手动截面校核合格" if all_ok else "❌ 手动截面校核不满足",
                    text_color=("#2e7d32", "#4ade80") if all_ok else "red"
                )
                self.txt_psm_res.delete("1.0", tk.END); self.txt_psm_res.insert(tk.END, res)
                return

            profiles = sorted(STIFFENER_DATA.get(lib_key, []), key=lambda x: calc_profile_properties(ptype, x.get("hw", x.get("h", 0)), x.get("tw", 0), x.get("bf", 0), x.get("tf", 0), 0, 0)[0])
            best_profile, best_Ist, best_Ist_req = None, 0, 0
            for prof in profiles:
                h, t = prof.get("hw") or prof.get("h", 0), prof.get("tw", 0)
                cur_bf, cur_tf = prof.get("bf", 0), prof.get("tf", 0)
                hw_for_calc = prof.get("hw", h - cur_tf) if "Welded T" in lib_key else h
                if t < (hw_for_calc / Cw) * math.sqrt(ReH / 235): continue
                if Cf is not None and cur_bf > 0 and cur_tf < (((cur_bf - t) / 2.0) / Cf) * math.sqrt(ReH / 235): continue
                _, Area_full, _, Iy_full, _, _, _, _, _ = calc_profile_properties(ptype, hw_for_calc, t, cur_bf, cur_tf, s, tw_psm)
                if Area_full == 0: continue
                Ist_search, Aeff_search = Iy_full / 1e4, Area_full / 100.0
                Ist_req_search = self.psm_c_var.get() * (l**2) * Aeff_search * (ReH / 235.0) if arr.startswith("A") else 1.14 * l * (s**2) * tw_psm * ((2.5 * 1000 * l / s) - (2 * s / (1000 * l))) * (ReH / 235.0) * 1e-5
                if Ist_search >= Ist_req_search:
                    best_profile, best_Ist, best_Ist_req = prof, Ist_search, Ist_req_search
                    break

            res = f"目标骨材类型: {ptype}\n{'-'*60}\n"
            if not best_profile:
                res += f"⚠️ 未找到满足要求的截面，请检查输入参数。\n"
                self.lbl_psm_rec.configure(text="⚠️ 未找到合适规格", text_color="red")
            else:
                hw_p, tw_p = best_profile.get("hw", best_profile.get("h", 0)), best_profile.get("tw", 0)
                bf_p, tf_p = best_profile.get("bf", 0), best_profile.get("tf", 0)
                dim_str = f"{hw_p}x{tw_p}" + (f" x {bf_p}x{tf_p}" if bf_p > 0 else "")
                res += f"✅ 推荐最优标准规格: {ptype} {dim_str}（净厚度要求）\n  - 实际净惯性矩 I_st: {best_Ist:.2f} cm⁴ >= 要求 {best_Ist_req:.2f} cm⁴ (满足)\n"
                self.lbl_psm_rec.configure(text=f"💡 推荐: {ptype} {dim_str}", text_color=("#1f538d", "#60a5fa"))

            self.txt_psm_res.delete("1.0", tk.END); self.txt_psm_res.insert(tk.END, res)
        except Exception as e:
            self.txt_psm_res.delete("1.0", tk.END); self.txt_psm_res.insert(tk.END, f"计算异常: {e}")

    def export_inputs(self) -> dict:
        return {
            "arr": str(self.psm_arr_var.get()), "reh": float(self.psm_reh_var.get()),
            "l": float(self.psm_l_var.get()), "c": float(self.psm_c_var.get()),
            "s": float(self.psm_s_var.get()), "tw": float(self.psm_tw_var.get()),
            "type_sel": str(self.psm_type_sel_var.get()), "iter_ptype": str(self.psm_iter_ptype_var.get()),
            "iter_cf": bool(self.psm_iter_cf_cond_var.get()), "iter_cw": str(self.psm_iter_cw_cond_var.get()),
            "manual_check": bool(self.psm_manual_check_var.get()), "manual_hw": float(self.psm_manual_hw_var.get()),
            "manual_tw": float(self.psm_manual_tw_var.get()), "manual_bf": float(self.psm_manual_bf_var.get()),
            "manual_tf": float(self.psm_manual_tf_var.get())
        }

    def import_inputs(self, d: dict):
        if not isinstance(d, dict): return
        for k, var in [
            ("arr", self.psm_arr_var), ("reh", self.psm_reh_var), ("l", self.psm_l_var),
            ("c", self.psm_c_var), ("s", self.psm_s_var), ("tw", self.psm_tw_var),
            ("type_sel", self.psm_type_sel_var), ("iter_ptype", self.psm_iter_ptype_var),
            ("iter_cf", self.psm_iter_cf_cond_var), ("iter_cw", self.psm_iter_cw_cond_var),
            ("manual_check", self.psm_manual_check_var), ("manual_hw", self.psm_manual_hw_var),
            ("manual_tw", self.psm_manual_tw_var), ("manual_bf", self.psm_manual_bf_var),
            ("manual_tf", self.psm_manual_tf_var)
        ]:
            if k in d: var.set(d[k])
        self.on_psm_arr_change(); self.on_psm_iter_type_change(); self.on_psm_manual_check(); self.calculate()


# ============================================================================
# 子页面 7：组合剖面模数计算
# ============================================================================
class SectionModulusFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.sec_ptype_var = tk.StringVar(value="球扁钢 (HP Bulb)")
        self.sec_b_var = tk.DoubleVar(value=800.0)
        self.sec_t_deck_var = tk.DoubleVar(value=12.0)
        self.sec_hp_bhw_var = tk.DoubleVar(value=200.0)
        self.sec_hp_btw_var = tk.DoubleVar(value=10.0)
        self.sec_hw_var = tk.DoubleVar(value=250.0)
        self.sec_tw_var = tk.DoubleVar(value=10.0)
        self.sec_bf_var = tk.DoubleVar(value=90.0)
        self.sec_tf_var = tk.DoubleVar(value=14.0)
        self._build_ui()

    def _build_ui(self):
        header_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_card.pack(fill=tk.X, padx=8, pady=(8, 4))
        header_card.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header_card, text="组合剖面属性与截面模数计算 (Section Properties & Z-Modulus)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            header_card, text="计算组合型材与附连带板的形心高度、惯性矩 I、弹性剖面模数 Z 与塑性模数 Z_pl",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray40", "gray70")
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            header_card, text="⚡ 执行计算", width=115, height=34,
            fg_color="#2FA572", hover_color="#207a52",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            command=self.calculate
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=8)

        card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill=tk.X, padx=8, pady=6)
        ctk.CTkLabel(card, text="组合剖面与带板参数输入 (Section Properties)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=14, pady=(10, 6))

        ctk.CTkLabel(card, text="骨材截面形式:").grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkComboBox(card, variable=self.sec_ptype_var, values=["球扁钢 (HP Bulb)", "焊接T型钢 (Welded T)", "扁钢 (Flat Bar)", "角钢 (Angle, L2 and L3 Bars)"], width=230, state="readonly", command=self.on_section_profile_change).grid(row=1, column=1, columnspan=3, padx=14, pady=6, sticky="w")

        ctk.CTkLabel(card, text="带板宽度 b (mm):").grid(row=2, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.sec_b_var, width=120).grid(row=2, column=1, padx=14, pady=6, sticky="w")
        ctk.CTkLabel(card, text="带板厚度 tp (mm):").grid(row=2, column=2, padx=14, pady=6, sticky="w")
        ctk.CTkEntry(card, textvariable=self.sec_t_deck_var, width=120).grid(row=2, column=3, padx=14, pady=6, sticky="w")

        self.sec_inputs_frame = ctk.CTkFrame(card, fg_color="transparent")
        self.sec_inputs_frame.grid(row=3, column=0, columnspan=4, padx=14, pady=6, sticky="w")

        self.lbl_bhw = ctk.CTkLabel(self.sec_inputs_frame, text="球扁钢 bhw (mm):")
        self.ent_bhw = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_hp_bhw_var, width=120)
        self.lbl_btw = ctk.CTkLabel(self.sec_inputs_frame, text="球扁钢 btw (mm):")
        self.ent_btw = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_hp_btw_var, width=120)
        self.lbl_hw = ctk.CTkLabel(self.sec_inputs_frame, text="腹板高 hw (mm):")
        self.ent_hw = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_hw_var, width=120)
        self.lbl_tw = ctk.CTkLabel(self.sec_inputs_frame, text="腹板厚 tw (mm):")
        self.ent_tw = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_tw_var, width=120)
        self.lbl_bf = ctk.CTkLabel(self.sec_inputs_frame, text="面板宽 bf (mm):")
        self.ent_bf = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_bf_var, width=120)
        self.lbl_tf = ctk.CTkLabel(self.sec_inputs_frame, text="面板厚 tf (mm):")
        self.ent_tf = ctk.CTkEntry(self.sec_inputs_frame, textvariable=self.sec_tf_var, width=120)

        self.on_section_profile_change()

        res_card = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        res_card.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        ctk.CTkLabel(res_card, text="剖面力学特性结果", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")).pack(anchor="w", padx=12, pady=(10, 4))
        self.txt_sec_res = ctk.CTkTextbox(res_card, height=230, font=("Consolas", 13))
        self.txt_sec_res.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

    def on_section_profile_change(self, event=None):
        ptype = self.sec_ptype_var.get()
        for w in [self.lbl_bhw, self.ent_bhw, self.lbl_btw, self.ent_btw, self.lbl_hw, self.ent_hw, self.lbl_tw, self.ent_tw, self.lbl_bf, self.ent_bf, self.lbl_tf, self.ent_tf]:
            w.grid_forget()
        if "HP Bulb" in ptype or "球扁钢" in ptype:
            self.lbl_bhw.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="w"); self.ent_bhw.grid(row=0, column=1, padx=(0, 16), pady=4, sticky="w")
            self.lbl_btw.grid(row=0, column=2, padx=(0, 8), pady=4, sticky="w"); self.ent_btw.grid(row=0, column=3, padx=(0, 16), pady=4, sticky="w")
        elif any(k in ptype for k in ["Welded T", "焊接T型钢", "Angle", "角钢"]):
            self.lbl_hw.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="w"); self.ent_hw.grid(row=0, column=1, padx=(0, 16), pady=4, sticky="w")
            self.lbl_tw.grid(row=0, column=2, padx=(0, 8), pady=4, sticky="w"); self.ent_tw.grid(row=0, column=3, padx=(0, 16), pady=4, sticky="w")
            self.lbl_bf.grid(row=1, column=0, padx=(0, 8), pady=4, sticky="w"); self.ent_bf.grid(row=1, column=1, padx=(0, 16), pady=4, sticky="w")
            self.lbl_tf.grid(row=1, column=2, padx=(0, 8), pady=4, sticky="w"); self.ent_tf.grid(row=1, column=3, padx=(0, 16), pady=4, sticky="w")
        else:
            self.lbl_hw.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="w"); self.ent_hw.grid(row=0, column=1, padx=(0, 16), pady=4, sticky="w")
            self.lbl_tw.grid(row=0, column=2, padx=(0, 8), pady=4, sticky="w"); self.ent_tw.grid(row=0, column=3, padx=(0, 16), pady=4, sticky="w")

    def calculate(self):
        try:
            b, t_deck, ptype = self.sec_b_var.get(), self.sec_t_deck_var.get(), self.sec_ptype_var.get()
            if "HP Bulb" in ptype or "球扁钢" in ptype:
                hw_in, tw_in, bf_in, tf_in = self.sec_hp_bhw_var.get(), self.sec_hp_btw_var.get(), 0.0, 0.0
            else:
                hw_in, tw_in = self.sec_hw_var.get(), self.sec_tw_var.get()
                has_fl = any(k in ptype for k in ["Welded T", "Angle", "角钢"])
                bf_in, tf_in = (self.sec_bf_var.get() if has_fl else 0.0), (self.sec_tf_var.get() if has_fl else 0.0)

            A_stiff, Area, z, Iy, Wy, hw, tw, bf, tf = calc_profile_properties(ptype, hw_in, tw_in, bf_in, tf_in, b, t_deck)
            res = f"【组合剖面力学特性计算结果】(输入类型: {ptype})\n{'-'*50}\n"
            res += f"  - 骨材净截面积 A_stiff: {A_stiff / 100:.2f} cm² | 含带板总截面积 Area: {Area / 100:.2f} cm²\n"
            res += f"  - 中性轴高度 z: {z:.2f} mm | 惯性矩 Iy: {Iy / 1e4:.2f} cm⁴ | 剖面模数 Wy: {Wy:.2f} cm³\n"
            self.txt_sec_res.delete("1.0", tk.END); self.txt_sec_res.insert(tk.END, res)
        except Exception as e:
            self.txt_sec_res.delete("1.0", tk.END); self.txt_sec_res.insert(tk.END, f"计算异常: {e}")

    def export_inputs(self) -> dict:
        return {
            "ptype": str(self.sec_ptype_var.get()), "b": float(self.sec_b_var.get()),
            "t_deck": float(self.sec_t_deck_var.get()), "hp_bhw": float(self.sec_hp_bhw_var.get()),
            "hp_btw": float(self.sec_hp_btw_var.get()), "hw": float(self.sec_hw_var.get()),
            "tw": float(self.sec_tw_var.get()), "bf": float(self.sec_bf_var.get()),
            "tf": float(self.sec_tf_var.get())
        }

    def import_inputs(self, d: dict):
        if not isinstance(d, dict): return
        for k, var in [
            ("ptype", self.sec_ptype_var), ("b", self.sec_b_var), ("t_deck", self.sec_t_deck_var),
            ("hp_bhw", self.sec_hp_bhw_var), ("hp_btw", self.sec_hp_btw_var),
            ("hw", self.sec_hw_var), ("tw", self.sec_tw_var), ("bf", self.sec_bf_var), ("tf", self.sec_tf_var)
        ]:
            if k in d: var.set(d[k])
        self.on_section_profile_change(); self.calculate()


# ============================================================================
# 总控容器类 `min_thickness_cal` (注册于 Rule_Calculate.DNV.min_thickness_calc)
# 像 BracketCalculatorUI 一样，一个组件统一调度所有最小板厚、屈曲与剖面子页面！
# ============================================================================
class min_thickness_cal(ctk.CTkFrame):
    PAGE_KEYS = [
        "plating", "psm_min", "psm_buckling",
        "stiff_min", "stiff_buckling", "stiff_psm_web", "section"
    ]

    def __init__(self, master, l_val=200.0, k_val=1.0, standalone_mode=False, **kwargs):
        super().__init__(master, corner_radius=8, fg_color="transparent", **kwargs)
        self.l_val = l_val
        self.k_val = k_val
        self.standalone_mode = standalone_mode
        self.sub_pages = {}
        self._cached_inputs = {}
        self._build_ui()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1 if self.standalone_mode else 0, weight=1)

        if self.standalone_mode:
            # 独立调试时顶部显示分段导航切换器
            self.seg_nav = ctk.CTkSegmentedButton(
                self,
                values=self.PAGE_KEYS,
                command=self.select_page
            )
            self.seg_nav.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 8))
            self.seg_nav.set("plating")

        container_row = 1 if self.standalone_mode else 0
        self.body = ctk.CTkFrame(self, corner_radius=8, fg_color="transparent")
        self.body.grid(row=container_row, column=0, sticky="nsew")
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)

        # 延迟构建工厂表：仅在用户点开对应页面时才真正构建对应子 Frame
        self.sub_page_factories = {
            "plating": lambda: PlatingMinThicknessFrame(self.body, self.l_val, self.k_val),
            "psm_min": lambda: PSMMinThicknessFrame(self.body, self.l_val, self.k_val),
            "psm_buckling": lambda: PSMBucklingFrame(self.body),
            "stiff_min": lambda: StiffenerMinThicknessFrame(self.body, self.l_val, self.k_val),
            "stiff_buckling": lambda: StiffenerBucklingFrame(self.body),
            "stiff_psm_web": lambda: PSMWebStiffenerFrame(self.body, self.l_val, self.k_val),
            "section": lambda: SectionModulusFrame(self.body),
        }

        self.select_page("plating")

    def _get_or_create_sub_page(self, page_key: str):
        """按需实例化单个子页面 Frame 并注入缓存历史输入与最新材料参数"""
        if page_key in self.sub_pages:
            return self.sub_pages[page_key]

        factory = self.sub_page_factories.get(page_key)
        if factory is None:
            return None

        frame = factory()
        frame.grid(row=0, column=0, sticky="nsew")

        # 恢复该子页面的历史缓存输入
        if page_key in self._cached_inputs and hasattr(frame, "import_inputs"):
            try:
                frame.import_inputs(self._cached_inputs[page_key])
            except Exception as e:
                print(f"[警告] 恢复子页面 {page_key} 输入失败: {e}")

        # 注入最新的屈服应力
        if page_key in ("psm_buckling", "stiff_buckling", "stiff_psm_web"):
            reh = 390.0 if self.k_val <= 0.69 else (355.0 if self.k_val <= 0.75 else (315.0 if self.k_val <= 0.85 else 235.0))
            if page_key == "psm_buckling" and hasattr(frame, "psmb_reh_var"):
                frame.psmb_reh_var.set(reh)
            elif page_key == "stiff_buckling" and hasattr(frame, "bk_reh_var"):
                frame.bk_reh_var.set(reh)
            elif page_key == "stiff_psm_web" and hasattr(frame, "psm_reh_var"):
                frame.psm_reh_var.set(reh)

        self.sub_pages[page_key] = frame
        return frame

    def select_page(self, page_key: str):
        """切换展示对应的最小板厚/屈曲/剖面子页面 (按需延迟实例化)"""
        target_frame = self._get_or_create_sub_page(page_key)
        for key, frame in self.sub_pages.items():
            if key == page_key:
                frame.grid()
            else:
                frame.grid_remove()
        if self.standalone_mode and hasattr(self, "seg_nav"):
            self.seg_nav.set(page_key)

    def sync_global_params(self, params: dict) -> None:
        """标准 IShipCalcModule 接口：从全局船型参数字典同步 L 与 k 并刷新已实例化子页面"""
        if not isinstance(params, dict):
            return
        cur_l = float(params.get("L", self.l_val) or self.l_val)
        cur_k = float(params.get("k", self.k_val) or self.k_val)
        self.update_global_params(cur_l, cur_k)

    def update_global_params(self, L: float, k: float):
        """接收主界面广播的 L 和 k 并刷新所有关联表格与默认材料屈服强度 (仅刷新已实例化页面)"""
        self.l_val, self.k_val = float(L), float(k)
        reh = 390.0 if self.k_val <= 0.69 else (355.0 if self.k_val <= 0.75 else (315.0 if self.k_val <= 0.85 else 235.0))

        for key, frame in self.sub_pages.items():
            if key == "psm_buckling" and hasattr(frame, "psmb_reh_var"):
                frame.psmb_reh_var.set(reh)
            elif key == "stiff_buckling" and hasattr(frame, "bk_reh_var"):
                frame.bk_reh_var.set(reh)
            elif key == "stiff_psm_web" and hasattr(frame, "psm_reh_var"):
                frame.psm_reh_var.set(reh)

            if key in ["plating", "psm_min", "stiff_min", "stiff_psm_web"] and hasattr(frame, "update_global_params"):
                frame.update_global_params(self.l_val, self.k_val)

            if key in ["psm_buckling", "stiff_buckling", "stiff_psm_web", "section"] and hasattr(frame, "calculate"):
                frame.calculate()

    def export_inputs(self) -> dict:
        """一键导出所有子页面参数供船型工程 JSON 保存 (合并未实例化缓存与已修改 UI 值)"""
        data = self._cached_inputs.copy()
        for key, frame in self.sub_pages.items():
            if hasattr(frame, "export_inputs"):
                data[key] = frame.export_inputs()
        self._cached_inputs = data.copy()
        return data

    def import_inputs(self, data: dict):
        """一键恢复所有子页面参数（兼容旧版字典结构与延迟加载）"""
        if not isinstance(data, dict):
            return
        self._cached_inputs.update(data)
        for key, frame in self.sub_pages.items():
            if key in data and hasattr(frame, "import_inputs"):
                try:
                    frame.import_inputs(data[key])
                except Exception as e:
                    print(f"[警告] 恢复子页面 {key} 输入失败: {e}")


# ============================================================================
# 独立调试请从 Min_thickness_cal 根目录导入 Rule_Calculate.DNV.min_thickness_calc
# ============================================================================
if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title("【独立调试】min_thickness_cal 模块 (CustomTkinter Edition)")
    root.geometry("1120x780")

    l_var = tk.DoubleVar(value=200.0)
    k_var = tk.DoubleVar(value=1.0)

    top_bar = ctk.CTkFrame(root, corner_radius=8)
    top_bar.pack(fill=tk.X, padx=12, pady=(10, 4))

    ctk.CTkLabel(top_bar, text="规范船长 L (m):", font=ctk.CTkFont(weight="bold")).pack(side=tk.LEFT, padx=(14, 4), pady=10)
    ctk.CTkEntry(top_bar, textvariable=l_var, width=90).pack(side=tk.LEFT, padx=(0, 14))

    ctk.CTkLabel(top_bar, text="材料系数 k:", font=ctk.CTkFont(weight="bold")).pack(side=tk.LEFT, padx=(4, 4))
    ctk.CTkEntry(top_bar, textvariable=k_var, width=80).pack(side=tk.LEFT, padx=(0, 14))

    ui = min_thickness_cal(root, l_val=200.0, k_val=1.0, standalone_mode=True)
    ui.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 12))

    ctk.CTkButton(
        top_bar, text="重新计算 (同步 L, k)", width=150,
        command=lambda: ui.update_global_params(l_var.get(), k_var.get())
    ).pack(side=tk.LEFT, padx=8)

    ctk.CTkOptionMenu(top_bar, values=["System", "Dark", "Light"], command=ctk.set_appearance_mode, width=100).pack(side=tk.RIGHT, padx=14)

    root.mainloop()
