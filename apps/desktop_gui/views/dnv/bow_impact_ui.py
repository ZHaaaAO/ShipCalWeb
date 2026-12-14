"""艏部冲击载荷计算模块 (Design Bow Impact Pressure)
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1], Pt.3 Ch.4 Sec.3 [2.1], Pt.3 Ch.4 Sec.4
插件式架构: 继承 ctk.CTkFrame，支持嵌入主程序或独立运行调试。
"""

import os
import math
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path
from typing import Optional, Dict, Any

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


def _enable_shift_hscroll(h_scroll_frame, *widgets):
    """为指定控件及其子容器绑定 Shift + 鼠标滚轮水平横向拖动平移"""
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


def _make_hscroll_responsive(h_scroll_frame, min_width=1040):
    """
    使 CTkScrollableFrame(orientation='horizontal') 具备全宽自适应与弹性拉伸能力：
    - 当窗口宽度 > min_width 时：自动将内部 Canvas 窗口拉宽至视口可用全宽，彻底消除右侧空白；
    - 当窗口宽度 < min_width 时：锁定最小宽度保护，平滑启用横向滚动条，防止内容被挤压截断。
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


class BowImpactFrame(ctk.CTkFrame):
    """
    艏部冲击载荷计算面板 (Bow Impact Pressure Calculator)
    继承自 ctk.CTkFrame，支持在任意父级容器中作为子组件挂载，也可独立运行调试。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[Dict[str, Any]] = None
        self._init_variables()
        self._build_ui()
        self.calculate()

    def _init_variables(self):
        """初始化 UI 数据绑定变量"""
        # 1. 船舶主尺度与航行参数
        self.var_L = tk.StringVar(value="180.0")       # 规范船长 L (m)
        self.var_B = tk.StringVar(value="32.2")        # 型宽 B (m)
        self.var_T_sc = tk.StringVar(value="12.0")     # 结构吃水 T_SC (m)
        self.var_T_lc = tk.StringVar(value="12.0")     # 工况吃水 T_LC (m)
        self.var_V = tk.StringVar(value="14.5")        # 航速 V (knots)
        self.var_fr_notation = tk.StringVar(value="R0: 1.0 (No reduction)")
        self.var_fp_type = tk.StringVar(value="极值海况 (fps = 1.0)")

        # 2. 计算点位置与几何参数
        self.var_ho = tk.StringVar(value="3.0")        # 垂向距离 h_o (m)
        self.var_alpha = tk.StringVar(value="42.0")    # 外飘角 alpha (deg)
        self.var_beta = tk.StringVar(value="35.0")     # 进流角 beta (deg)

        # 3. 运动响应参数 (Roll & Pitch)
        self.var_fbk_type = tk.StringVar(value="设有舭龙骨 (fBK = 1.0)")
        self.var_gm_mode = tk.StringVar(value="一般船舶默认 (GM = 0.07 B)")
        self.var_gm_val = tk.StringVar(value="2.25")   # GM (m)
        self.var_kr_mode = tk.StringVar(value="一般船舶默认 (kr = 0.39 B)")
        self.var_kr_val = tk.StringVar(value="12.56")  # kr (m)

        # 4. 计算结果显示变量
        self.var_res_Pfb = tk.StringVar(value="-- kN/m²")
        self.var_res_Cw = tk.StringVar(value="--")
        self.var_res_C = tk.StringVar(value="--")
        self.var_res_Cf = tk.StringVar(value="--")
        self.var_res_gamma = tk.StringVar(value="--°")
        self.var_res_theta = tk.StringVar(value="--°")
        self.var_res_T_theta = tk.StringVar(value="-- s")
        self.var_res_phi = tk.StringVar(value="--°")
        self.var_res_T_phi = tk.StringVar(value="-- s")
        self.var_res_Vterm = tk.StringVar(value="--")
        self.var_status_msg = tk.StringVar(value="请输入参数后点击【执行计算】")

    def _build_ui(self):
        """构建主界面控件布局"""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # ================= 顶部导航与操作工具栏 =================
        header_frame = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        header_frame.columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=15, pady=8)

        lbl_title = ctk.CTkLabel(
            title_box,
            text="🌊 艏部冲击载荷计算 (Design Bow Impact Pressure)",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        lbl_title.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1]  |  公式: P_FB = C(2.2 + C_f)(0.4V·sinβ + 0.6√L)²",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        )
        lbl_sub.pack(anchor="w")

        btn_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        btn_box.grid(row=0, column=1, sticky="e", padx=15, pady=8)

        btn_calc = ctk.CTkButton(
            btn_box,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self.calculate,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        btn_calc.pack(side="left", padx=4)

        # ================= 中间可滚动主要内容区 (支持水平平移与卡片固定尺寸) =================
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        _make_hscroll_responsive(self.h_scroll, min_width=1040)

        # 左列卡片容器 (固定宽度 480px)
        self.left_col = ctk.CTkScrollableFrame(self.h_scroll, width=480, corner_radius=8, label_text="🚢 船舶主尺度与几何参数 (Inputs)")
        self.left_col.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.left_col.columnconfigure(0, weight=1)

        # 右列卡片容器 (开启 expand=True 吸收全宽)
        self.right_col = ctk.CTkScrollableFrame(self.h_scroll, width=540, corner_radius=8, label_text="📊 运动响应与冲击压力计算结论 (Results)")
        self.right_col.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.right_col.columnconfigure(0, weight=1)

        _enable_shift_hscroll(self.h_scroll, self.left_col, self.right_col)

        # 左列卡片 1: 船舶主尺度与航行环境
        self._build_particulars_card(parent=self.left_col)

        # 左列卡片 2: 计算点位置与外板几何角度 (含 ? 帮助按钮)
        self._build_geometry_card(parent=self.left_col)

        # 右列卡片 3: 运动响应参数 (横摇 θ 与纵摇 φ)
        self._build_motions_card(parent=self.right_col)

        # 右列卡片 4: 计算结果展示卡片
        self._build_results_card(parent=self.right_col)

    # ------------------------------------------------------------------------
    # 卡片 1: 船舶主尺度与航行环境
    # ------------------------------------------------------------------------
    def _build_particulars_card(self, parent=None):
        parent = parent or self
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="1. 船舶主要参数 (从全局船型参数同步 · 不可编辑)",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        lbl_sec.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 8))

        items = [
            ("规范船长 L (m):", self.var_L, self._on_dimension_change),
            ("型宽 B (m):", self.var_B, self._on_dimension_change),
            ("结构吃水 T_SC (m):", self.var_T_sc, self._on_dimension_change),
            ("工况吃水 T_LC (m):", self.var_T_lc, None),
            ("服务航速 V (knots):", self.var_V, None),
        ]

        self.ship_param_entries = {}
        r = 1
        for label_text, var, cb in items:
            lbl = ctk.CTkLabel(card, text=label_text, anchor="w", font=ctk.CTkFont(size=13))
            lbl.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
            entry = ctk.CTkEntry(card, textvariable=var, width=150, height=32, font=ctk.CTkFont(size=13))
            entry.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
            self.ship_param_entries[label_text] = entry
            if cb:
                entry.bind("<FocusOut>", lambda e, c=cb: c())
            r += 1

        # 航区系数 fr 下拉选择框
        lbl_fr = ctk.CTkLabel(card, text="航区系数 fr :", anchor="w", font=ctk.CTkFont(size=13))
        lbl_fr.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
        fr_options = [
            "R0: 1.0 (No reduction)",
            "R1: 0.9 (10% reduction)",
            "R2: 0.8 (20% reduction)",
            "R3: 0.7 (30% reduction)",
            "R4: 0.6 (40% reduction)",
            "RE: 0.5 (50% reduction)"
        ]
        self.cmb_fr = ctk.CTkComboBox(
            card,
            values=fr_options,
            variable=self.var_fr_notation,
            width=230,
            height=32,
            font=ctk.CTkFont(size=13),
            state="readonly",
            command=self._on_fr_selected
        )
        self.cmb_fr.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
        r += 1

        # 评估类型 (fp / fps)
        lbl_fp = ctk.CTkLabel(card, text="载荷工况系数 (fp):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_fp.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
        fp_options = [
            "极值海况 (fps = 1.0)",
            "极值海况 & 有航区限制 (fps = fr)",
            "压载水更换工况 (fps = 0.8)",
            "压载水更换工况 & 有航区限制 (fps = 0.8·fr)",
            "疲劳评估"
        ]
        self.cmb_fp = ctk.CTkComboBox(
            card,
            values=fp_options,
            variable=self.var_fp_type,
            width=290,
            height=32,
            font=ctk.CTkFont(size=13),
            state="readonly"
        )
        self.cmb_fp.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=(4, 12))
        self.set_ship_params_readonly(True)

    def set_ship_params_readonly(self, readonly=True):
        st = "readonly" if readonly else "normal"
        # 专属同步不可编辑样式: 颜色明显区别于可输入项，便于后续直接识别与删除
        bg_col = ("#e2e8f0", "#181f2a") if readonly else ("#f8fafc", "#2b2b2b")
        txt_col = ("#334155", "#94a3b8") if readonly else ("#0f172a", "#f8fafc")
        border_col = ("#cbd5e1", "#334155") if readonly else ("#94a3b8", "#565b6e")
        for entry in getattr(self, "ship_param_entries", {}).values():
            try:
                entry.configure(state=st, fg_color=bg_col, text_color=txt_col, border_color=border_col)
            except Exception:
                pass
        if hasattr(self, "cmb_fr"):
            try:
                self.cmb_fr.configure(
                    state="disabled" if readonly else "readonly",
                    fg_color=bg_col,
                    text_color=txt_col
                )
            except Exception:
                pass

    # ------------------------------------------------------------------------
    # 卡片 2: 计算点位置与外板几何角度 (含带问号注释按钮与示意图引用)
    # ------------------------------------------------------------------------
    def _build_geometry_card(self, parent=None):
        parent = parent or self
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="2. 计算点位置与船体外板几何",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        lbl_sec.grid(row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(10, 8))

        # ho 输入
        lbl_ho = ctk.CTkLabel(
            card,
            text="垂向距离 hₒ (从T_SC水线向上, m):",
            anchor="w",
            font=ctk.CTkFont(size=13)
        )
        lbl_ho.grid(row=1, column=0, sticky="w", padx=(12, 6), pady=5)
        entry_ho = ctk.CTkEntry(card, textvariable=self.var_ho, width=150, height=32, font=ctk.CTkFont(size=13))
        entry_ho.grid(row=1, column=1, sticky="ew", padx=(6, 6), pady=5)

        btn_ho_q = ctk.CTkButton(
            card,
            text="?",
            width=30,
            height=30,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=lambda: messagebox.showinfo(
                "hₒ 参数说明",
                "hₒ: 所考虑点高于吃水 T_SC 水线的垂向距离 (向上为正, 单位 m)。\n"
                "规范规定: 对于位于压载吃水 T_BAL 与结构吃水 T_SC 之间的点，hₒ 取为 0。"
            )
        )
        btn_ho_q.grid(row=1, column=2, padx=(2, 12), pady=5)

        # 外飘角 alpha 输入
        lbl_alpha = ctk.CTkLabel(
            card,
            text="外飘角 α (Flare Angle, °):",
            anchor="w",
            font=ctk.CTkFont(size=13)
        )
        lbl_alpha.grid(row=2, column=0, sticky="w", padx=(12, 6), pady=5)
        entry_alpha = ctk.CTkEntry(card, textvariable=self.var_alpha, width=150, height=32, font=ctk.CTkFont(size=13))
        entry_alpha.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(6, 12), pady=5)

        # 水线进流角 beta 输入
        lbl_beta = ctk.CTkLabel(
            card,
            text="水线进流角 β (Plan View Angle, °):",
            anchor="w",
            font=ctk.CTkFont(size=13)
        )
        lbl_beta.grid(row=3, column=0, sticky="w", padx=(12, 6), pady=5)
        entry_beta = ctk.CTkEntry(card, textvariable=self.var_beta, width=150, height=32, font=ctk.CTkFont(size=13))
        entry_beta.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(6, 12), pady=5)

    # ------------------------------------------------------------------------
    # 卡片 3: 运动响应参数 (横摇 θ 与纵摇 φ 估算与输入)
    # ------------------------------------------------------------------------
    def _build_motions_card(self, parent=None):
        parent = parent or self
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="3. 船舶运动响应计算",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        lbl_sec.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 8))

        # 舭龙骨配置 fBK
        lbl_fbk = ctk.CTkLabel(card, text="舭龙骨配置 f_BK (Bilge Keel):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_fbk.grid(row=1, column=0, sticky="w", padx=(12, 6), pady=4)
        fbk_options = [
            "设有舭龙骨 (fBK = 1.0)",
            "未设舭龙骨 (fBK = 1.2)"
        ]
        self.cmb_fbk = ctk.CTkComboBox(
            card,
            values=fbk_options,
            variable=self.var_fbk_type,
            width=230,
            height=32,
            font=ctk.CTkFont(size=13),
            state="readonly"
        )
        self.cmb_fbk.grid(row=1, column=1, sticky="ew", padx=(6, 12), pady=4)

        # 初稳性高 GM 模式
        lbl_gm_mode = ctk.CTkLabel(card, text="初稳性高 GM 估算方式:", anchor="w", font=ctk.CTkFont(size=13))
        lbl_gm_mode.grid(row=2, column=0, sticky="w", padx=(12, 6), pady=4)
        gm_options = [
            "一般船舶默认 (GM = 0.07 B)",
            "油船标准工况 (GM = 0.12 B)",
            "集装箱船 B<=32.2m (GM = 0.05 B)",
            "集装箱船按型宽插值 (32.2<B<40.0m)",
            "集装箱船 B>=40.0m (GM = 0.11 B)",
            "手动输入 GM"
        ]
        self.cmb_gm = ctk.CTkComboBox(
            card,
            values=gm_options,
            variable=self.var_gm_mode,
            width=230,
            height=32,
            font=ctk.CTkFont(size=13),
            state="readonly",
            command=self._on_gm_mode_selected
        )
        self.cmb_gm.grid(row=2, column=1, sticky="ew", padx=(6, 12), pady=4)

        # GM 具体数值
        lbl_gm_val = ctk.CTkLabel(card, text="初稳性高 GM (m, ≥ 0.05 B):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_gm_val.grid(row=3, column=0, sticky="w", padx=(12, 6), pady=4)
        self.entry_gm = ctk.CTkEntry(card, textvariable=self.var_gm_val, width=150, height=32, font=ctk.CTkFont(size=13))
        self.entry_gm.grid(row=3, column=1, sticky="ew", padx=(6, 12), pady=4)

        # 回转半径 kr 模式
        lbl_kr_mode = ctk.CTkLabel(card, text="横摇惯性半径 kr 估算方式:", anchor="w", font=ctk.CTkFont(size=13))
        lbl_kr_mode.grid(row=4, column=0, sticky="w", padx=(12, 6), pady=4)
        kr_options = [
            "一般船舶默认 (kr = 0.39 B)",
            "油船压载工况 (kr = 0.35 B)",
            "手动输入 kr"
        ]
        self.cmb_kr = ctk.CTkComboBox(
            card,
            values=kr_options,
            variable=self.var_kr_mode,
            width=230,
            height=32,
            font=ctk.CTkFont(size=13),
            state="readonly",
            command=self._on_kr_mode_selected
        )
        self.cmb_kr.grid(row=4, column=1, sticky="ew", padx=(6, 12), pady=4)

        # kr 具体数值
        lbl_kr_val = ctk.CTkLabel(card, text="惯性半径 kr (Roll Radius, m):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_kr_val.grid(row=5, column=0, sticky="w", padx=(12, 6), pady=4)
        self.entry_kr = ctk.CTkEntry(card, textvariable=self.var_kr_val, width=150, height=32, font=ctk.CTkFont(size=13))
        self.entry_kr.grid(row=5, column=1, sticky="ew", padx=(6, 12), pady=4)

        # 动态联动提示
        lbl_motion_note = ctk.CTkLabel(
            card,
            text="注: 纵摇周期 T_φ 与纵摇角 φ 自动按吃水比 f_T = T_LC/T_SC 及船长 L 依规范公式计算。",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
            wraplength=350
        )
        lbl_motion_note.grid(row=6, column=0, columnspan=2, sticky="w", padx=12, pady=(6, 12))

    # ------------------------------------------------------------------------
    # 卡片 4: 结果显示与规范参数表
    # ------------------------------------------------------------------------
    def _build_results_card(self, parent=None):
        parent = parent or self
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(0, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="4. 计算结果核查",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        lbl_sec.pack(anchor="w", padx=12, pady=(10, 8))

        # 核心结果醒目高亮框
        res_highlight = ctk.CTkFrame(card, corner_radius=8, fg_color=("#E8F5E9", "#1B3B2B"))
        res_highlight.pack(fill="x", padx=12, pady=6)
        res_highlight.columnconfigure(0, weight=1)
        res_highlight.columnconfigure(1, weight=1)

        lbl_pfb_title = ctk.CTkLabel(
            res_highlight,
            text="艏部冲击压强 P_FB",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=("#1B5E20", "#81C784")
        )
        lbl_pfb_title.grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

        lbl_pfb_val = ctk.CTkLabel(
            res_highlight,
            textvariable=self.var_res_Pfb,
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color=("#2E7D32", "#A5D6A7")
        )
        lbl_pfb_val.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        # 规范过程参数明细表 (两列键值对)
        grid_params = ctk.CTkFrame(card, fg_color="transparent")
        grid_params.pack(fill="x", padx=12, pady=6)
        grid_params.columnconfigure(1, weight=1)
        grid_params.columnconfigure(3, weight=1)

        param_rows = [
            ("波浪系数 C_W:", self.var_res_Cw, "垂向衰减系数 C:", self.var_res_C),
            ("外飘影响系数 C_f:", self.var_res_Cf, "运动耦合角 γ (deg):", self.var_res_gamma),
            ("横摇周期 T_θ (s):", self.var_res_T_theta, "横摇角 θ (deg):", self.var_res_theta),
            ("纵摇周期 T_φ (s):", self.var_res_T_phi, "纵摇角 φ (deg):", self.var_res_phi),
            ("速度与尺度项 V_term:", self.var_res_Vterm, "", None),
        ]

        for idx, (k1, v1, k2, v2) in enumerate(param_rows):
            ctk.CTkLabel(grid_params, text=k1, anchor="w", font=ctk.CTkFont(size=13)).grid(row=idx, column=0, sticky="w", padx=4, pady=3)
            ctk.CTkLabel(grid_params, textvariable=v1, anchor="w", font=ctk.CTkFont(size=13, weight="bold")).grid(row=idx, column=1, sticky="w", padx=4, pady=3)
            if k2 and v2:
                ctk.CTkLabel(grid_params, text=k2, anchor="w", font=ctk.CTkFont(size=13)).grid(row=idx, column=2, sticky="w", padx=4, pady=3)
                ctk.CTkLabel(grid_params, textvariable=v2, anchor="w", font=ctk.CTkFont(size=13, weight="bold")).grid(row=idx, column=3, sticky="w", padx=4, pady=3)

        # 状态指示与复制按钮
        status_box = ctk.CTkFrame(card, fg_color="transparent")
        status_box.pack(fill="x", padx=12, pady=(8, 12))

        lbl_status = ctk.CTkLabel(
            status_box,
            textvariable=self.var_status_msg,
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        )
        lbl_status.pack(side="left")

        btn_copy = ctk.CTkButton(
            status_box,
            text="复制计算清单",
            width=105,
            height=32,
            font=ctk.CTkFont(size=12),
            command=self.copy_summary_report,
            fg_color=("gray75", "gray28"),
            hover_color=("gray65", "gray35")
        )
        btn_copy.pack(side="right")

    # ------------------------------------------------------------------------
    # 动态联动估算逻辑
    # ------------------------------------------------------------------------
    def _on_dimension_change(self, event=None):
        """当主尺度 B 发生改变时，自动更新默认的 GM 与 kr 估算值"""
        try:
            B = float(self.var_B.get().strip())
            if B <= 0:
                return
            mode_gm = self.var_gm_mode.get()
            if "GM = 0.07 B" in mode_gm:
                self.var_gm_val.set(f"{0.07 * B:.2f}")
            elif "GM = 0.12 B" in mode_gm:
                self.var_gm_val.set(f"{0.12 * B:.2f}")
            elif "B<=32.2m" in mode_gm:
                self.var_gm_val.set(f"{0.05 * B:.2f}")
            elif "插值" in mode_gm:
                coef = 0.05 if B <= 32.2 else (0.11 if B >= 40.0 else 0.05 + 0.06 * (B - 32.2) / 7.8)
                self.var_gm_val.set(f"{coef * B:.2f}")
            elif "B>=40.0m" in mode_gm:
                self.var_gm_val.set(f"{0.11 * B:.2f}")

            mode_kr = self.var_kr_mode.get()
            if "kr = 0.39 B" in mode_kr:
                self.var_kr_val.set(f"{0.39 * B:.2f}")
            elif "kr = 0.35 B" in mode_kr:
                self.var_kr_val.set(f"{0.35 * B:.2f}")
        except ValueError:
            pass

    def _on_gm_mode_selected(self, choice):
        try:
            B = float(self.var_B.get().strip())
            if "0.07 B" in choice:
                self.var_gm_val.set(f"{0.07 * B:.2f}")
            elif "0.12 B" in choice:
                self.var_gm_val.set(f"{0.12 * B:.2f}")
            elif "B<=32.2m" in choice:
                self.var_gm_val.set(f"{0.05 * B:.2f}")
            elif "插值" in choice:
                coef = 0.05 if B <= 32.2 else (0.11 if B >= 40.0 else 0.05 + 0.06 * (B - 32.2) / 7.8)
                self.var_gm_val.set(f"{coef * B:.2f}")
            elif "B>=40.0m" in choice:
                self.var_gm_val.set(f"{0.11 * B:.2f}")
        except ValueError:
            pass

    def _on_kr_mode_selected(self, choice):
        try:
            B = float(self.var_B.get().strip())
            if "0.39 B" in choice:
                self.var_kr_val.set(f"{0.39 * B:.2f}")
            elif "0.35 B" in choice:
                self.var_kr_val.set(f"{0.35 * B:.2f}")
        except ValueError:
            pass

    def _on_fr_selected(self, choice=None):
        """当航区系数 fr 发生改变时，自动智能推荐切换对应的 fps 限制选项"""
        fr_str = self.var_fr_notation.get()
        cur_fp = self.var_fp_type.get()
        if "疲劳" in cur_fp or "Fatigue" in cur_fp:
            return
        is_restricted = ("R0" not in fr_str)
        if "压载水" in cur_fp:
            if is_restricted:
                self.var_fp_type.set("压载水更换工况 & 有航区限制 (fps = 0.8·fr)")
            else:
                self.var_fp_type.set("压载水更换工况 (fps = 0.8)")
        else:
            if is_restricted:
                self.var_fp_type.set("极值海况 & 有航区限制 (fps = fr)")
            else:
                self.var_fp_type.set("极值海况 (fps = 1.0)")

    # ------------------------------------------------------------------------
    # 核心算法计算
    # ------------------------------------------------------------------------
    def calculate(self):
        """执行艏部冲击载荷核心计算"""
        try:
            # 读取数值
            L = float(self.var_L.get().strip())
            B = float(self.var_B.get().strip())
            T_sc = float(self.var_T_sc.get().strip())
            T_lc_str = self.var_T_lc.get().strip()
            T_lc = float(T_lc_str) if T_lc_str else T_sc
            V = float(self.var_V.get().strip())
            ho = float(self.var_ho.get().strip())
            alpha = float(self.var_alpha.get().strip())
            beta = float(self.var_beta.get().strip())
            GM = float(self.var_gm_val.get().strip())
            kr = float(self.var_kr_val.get().strip())
        except ValueError:
            messagebox.showerror("输入错误", "请确保所有主尺度及几何角度输入均为合法的数值！")
            return

        if L <= 0 or B <= 0 or T_sc <= 0 or V < 0:
            messagebox.showerror("参数越界", "船长 L、型宽 B、结构吃水 T_SC 必须大于 0！")
            return

        if alpha < 0:
            messagebox.showwarning("参数警告", "外飘角 α 规范要求不得小于 0°，已自动取为 0°。")
            alpha = 0.0
            self.var_alpha.set("0.0")

        # 1. 航区系数 fr 解析
        fr_str = self.var_fr_notation.get()
        if "R0" in fr_str:
            fr = 1.0
        elif "R1" in fr_str:
            fr = 0.9
        elif "R2" in fr_str:
            fr = 0.8
        elif "R3" in fr_str:
            fr = 0.7
        elif "R4" in fr_str:
            fr = 0.6
        elif "RE" in fr_str:
            fr = 0.5
        else:
            fr = 1.0

        # 2. 评估系数 fp (强度评估取 fps，疲劳评估取对应公式)
        # 规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1] & Pt.3 Ch.4 Sec.4 [4.3]
        # 强度评估:
        #   - fps = 1.0 for extreme sea loads design load scenario
        #   - fps = fr for extreme sea loads design load scenario for vessels with service restriction
        #   - fps = 0.8 for the ballast water exchange design load scenario
        #   - fps = 0.8 * fr for the ballast water exchange design load scenario for vessels with service restriction
        # 疲劳评估:
        #   - Sec.4 [4.3]: 规范处方载荷计算中操作系数取 f_R = 0.76
        #   - Sec.3 [2.1.1] 横摇角计算: fp_roll = f_R * (0.23 - 4.0 * fT * B * 10^-4)
        #   - Sec.3 [2.1.2] 纵摇角计算: fp_pitch = f_R * [(0.27 - 0.02 * fT) - (13 - 5 * fT) * L * 10^-5]
        fp_type_str = self.var_fp_type.get()
        is_fatigue = "疲劳" in fp_type_str or "Fatigue" in fp_type_str
        fT = max(0.5, min(1.0, T_lc / T_sc))

        if is_fatigue:
            f_R = 0.76  # 规范 Ch.4 Sec.4 [4.3] 规定处方载荷计算中操作系数固定为 0.76
            # 横摇角计算系数 (Ch.4 Sec.3 [2.1.1]):
            fp_roll = f_R * (0.23 - 4.0 * fT * B * 1e-4)
            # 纵摇角计算系数 (Ch.4 Sec.3 [2.1.2]):
            fp_pitch = f_R * ((0.27 - 0.02 * fT) - (13.0 - 5.0 * fT) * L * 1e-5)
            fp = fp_roll
            fp_desc = f"疲劳评估 (f_R=0.76, fp_roll={fp_roll:.4f}, fp_pitch={fp_pitch:.4f})"
        elif "压载水" in fp_type_str or "Ballast" in fp_type_str:
            if "限制" in fp_type_str or "restriction" in fp_type_str or "0.8·fr" in fp_type_str or "0.8*fr" in fp_type_str:
                fp = 0.8 * fr
                fp_desc = f"压载水更换-有航区限制 (fps = 0.8·fr = {fp:.3f})"
            elif "0.8" in fp_type_str and "fr" not in fp_type_str:
                fp = 0.8
                fp_desc = "压载水更换 (fps = 0.8)"
            else:
                has_restriction = ("R0" not in fr_str) or (fr < 1.0)
                fp = 0.8 * fr if has_restriction else 0.8
                fp_desc = f"压载水更换 (fps = {fp:.3f})"
            fp_roll = fp
            fp_pitch = fp
        else:
            if "限制" in fp_type_str or "restriction" in fp_type_str or "fps = fr" in fp_type_str:
                fp = fr
                fp_desc = f"极值海况-有航区限制 (fps = fr = {fp:.3f})"
            elif "1.0" in fp_type_str and "fr" not in fp_type_str:
                fp = 1.0
                fp_desc = "极值海况 (fps = 1.0)"
            else:
                has_restriction = ("R0" not in fr_str) or (fr < 1.0)
                fp = fr if has_restriction else 1.0
                fp_desc = f"极值海况 (fps = {fp:.3f})"
            fp_roll = fp
            fp_pitch = fp

        # 3. 舭龙骨系数 fBK
        fbk = 1.0 if "设有舭龙骨" in self.var_fbk_type.get() else 1.2

        # 4. 初稳性高 GM 规范校验 (GM ≥ 0.05 B)
        gm_min = 0.05 * B
        if GM < gm_min:
            GM = gm_min
            self.var_gm_val.set(f"{GM:.2f}")

        # 5. 波浪系数 C_W 计算 (Pt.3 Ch.4 Sec.4)
        if L < 90.0:
            Cw = 0.0856 * L
        elif 90.0 <= L <= 300.0:
            Cw = 10.75 - math.pow((300.0 - L) / 100.0, 1.5)
        elif 300.0 < L <= 350.0:
            Cw = 10.75
        elif 350.0 < L <= 500.0:
            Cw = 10.75 - math.pow((L - 350.0) / 150.0, 1.5)
        else:
            Cw = 10.75 - math.pow((500.0 - 350.0) / 150.0, 1.5)

        # 6. 系数 C = 0.18 (fr * Cw - 0.5 * ho), [0, 1.0]
        C_raw = 0.18 * (fr * Cw - 0.5 * ho)
        C = max(0.0, min(1.0, C_raw))

        # 7. 横摇周期与横摇角计算 (Sec.3 [2.1.1])
        g = 9.81
        T_theta = (2.3 * math.pi * kr) / math.sqrt(g * GM)
        theta_raw = (9000.0 * (1.4 - 0.035 * T_theta) * fp_roll * fbk) / ((1.15 * B + 55.0) * math.pi)
        theta = max(0.0, theta_raw)
        theta_r = theta * math.pi / 180.0

        # 8. 纵摇波长、周期与纵摇角计算 (Sec.3 [2.1.2])
        lambda_phi = 0.6 * (1.0 + fT) * L
        T_phi = math.sqrt((2.0 * math.pi * lambda_phi) / g)
        phi_term = 1.0 + math.pow(2.57 / math.sqrt(g * L), 1.2)
        phi_raw = 920.0 * fp_pitch * math.pow(L, -0.84) * phi_term
        # 限制条件: 不超过 20 * fr 度
        phi_limit = 20.0 * fr
        phi = min(phi_limit, phi_raw)
        phi_r = phi * math.pi / 180.0

        # 9. 运动耦合角 γ (deg) 与 外飘影响系数 Cf
        beta_r = beta * math.pi / 180.0
        gamma = 0.4 * (theta_r * math.cos(beta_r) + phi_r * math.sin(beta_r)) * 180.0 / math.pi

        alpha_eff_deg = alpha + gamma
        # 限制 tan 输入域
        if alpha_eff_deg >= 89.9:
            Cf = 10.0
        elif alpha_eff_deg <= -89.9:
            Cf = 0.0
        else:
            Cf_raw = 1.5 * math.tan(alpha_eff_deg * math.pi / 180.0)
            Cf = max(0.0, min(10.0, Cf_raw))

        # 10. 速度与尺度综合项与最终艏部冲击压头 P_FB
        Vterm = math.pow(0.4 * V * math.sin(beta_r) + 0.6 * math.sqrt(L), 2.0)
        Pfb = C * (2.2 + Cf) * Vterm  # kN/m^2

        # 更新 UI 结果
        self.var_res_Pfb.set(f"{Pfb:.1f} kN/m²")
        self.var_res_Cw.set(f"{Cw:.3f}")
        self.var_res_C.set(f"{C:.3f} (原值:{C_raw:.3f})")
        self.var_res_Cf.set(f"{Cf:.3f}")
        self.var_res_gamma.set(f"{gamma:.2f}°")
        self.var_res_theta.set(f"{theta:.2f}°")
        self.var_res_T_theta.set(f"{T_theta:.2f} s")
        self.var_res_phi.set(f"{phi:.2f}°")
        self.var_res_T_phi.set(f"{T_phi:.2f} s")
        self.var_res_Vterm.set(f"{Vterm:.2f}")

        # 12. 保存结构化计算结果供下游模块（如 bow_scantling_ui）读取与联动
        self.last_result = {
            "P_FB": Pfb,
            "Pfb": Pfb,
            "Cw": Cw,
            "C": C,
            "C_raw": C_raw,
            "Cf": Cf,
            "gamma": gamma,
            "theta": theta,
            "T_theta": T_theta,
            "phi": phi,
            "T_phi": T_phi,
            "Vterm": Vterm,
            "L": L,
            "B": B,
            "T_sc": T_sc,
            "T_lc": T_lc,
            "V": V,
            "alpha": alpha,
            "beta": beta,
            "ho": ho,
            "fr": fr,
            "f_R": 0.76 if is_fatigue else None,
            "fp": fp,
            "fp_roll": fp_roll,
            "fp_pitch": fp_pitch,
            "fp_desc": fp_desc,
        }

        if alpha > 70.0:
            self.var_status_msg.set(f"⚠️ 注意: 外飘角 α > 70°，规范要求需特殊考虑/直接计算。({fp_desc})")
        else:
            self.var_status_msg.set(f"✅ 计算完成，所有系数在规范限定范围内。({fp_desc})")

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局船型参数并联动重算 GM、kr 与冲击压力"""
        if not isinstance(params, dict):
            return
        for key, var_attr in [("L", "var_L"), ("B", "var_B"), ("T_sc", "var_T_sc"), ("T_lc", "var_T_lc"), ("V", "var_V")]:
            if key in params and params.get(key) is not None and hasattr(self, var_attr):
                getattr(self, var_attr).set(str(params.get(key)))
        if "fR" in params and params.get("fR") is not None:
            try:
                fr_val = float(params.get("fR"))
                if abs(fr_val - 0.9) < 0.05:
                    self.var_fr_notation.set("R1: 0.9 (10% reduction)")
                elif abs(fr_val - 0.8) < 0.05:
                    self.var_fr_notation.set("R2: 0.8 (20% reduction)")
                elif abs(fr_val - 0.7) < 0.05:
                    self.var_fr_notation.set("R3: 0.7 (30% reduction)")
                elif abs(fr_val - 0.6) < 0.05:
                    self.var_fr_notation.set("R4: 0.6 (40% reduction)")
                elif fr_val <= 0.55:
                    self.var_fr_notation.set("RE: 0.5 (50% reduction)")
                else:
                    self.var_fr_notation.set("R0: 1.0 (No reduction)")
                self._on_fr_selected()
            except (ValueError, TypeError):
                pass
        self._on_dimension_change()
        self.set_ship_params_readonly(True)
        self.calculate()

    def get_last_result(self) -> Dict[str, Any]:
        """获取最新计算结果，若尚未计算则立即自动触发计算并返回"""
        if self.last_result is None:
            self.calculate()
        return self.last_result or {}

    def copy_summary_report(self):
        """将计算结果报告复制到系统剪贴板"""
        lr = self.last_result or {}
        if lr.get("f_R") is not None:
            cond_desc = f"{self.var_fr_notation.get()}, 疲劳评估 (f_R=0.76, fp_roll={lr.get('fp_roll', 0.0):.4f}, fp_pitch={lr.get('fp_pitch', 0.0):.4f})"
        else:
            cond_desc = f"{self.var_fr_notation.get()}, {self.var_fp_type.get()}"

        summary_text = (
            "==================================================\n"
            "   DNV 船舶艏部冲击载荷计算报告 (Bow Impact Report)\n"
            "==================================================\n"
            f"1. 主尺度参数: L = {self.var_L.get()} m, B = {self.var_B.get()} m, "
            f"T_SC = {self.var_T_sc.get()} m, T_LC = {self.var_T_lc.get()} m, V = {self.var_V.get()} kn\n"
            f"2. 航区与工况: {cond_desc}\n"
            f"3. 几何参数: h_o = {self.var_ho.get()} m, α = {self.var_alpha.get()}°, β = {self.var_beta.get()}°\n"
            f"4. 运动响应: θ = {self.var_res_theta.get()} (T_θ = {self.var_res_T_theta.get()}), "
            f"φ = {self.var_res_phi.get()} (T_φ = {self.var_res_T_phi.get()}), γ = {self.var_res_gamma.get()}\n"
            f"5. 规范系数: C_W = {self.var_res_Cw.get()}, C = {self.var_res_C.get()}, C_f = {self.var_res_Cf.get()}\n"
            "--------------------------------------------------\n"
            f"★ 设计冲击压头 P_FB: {self.var_res_Pfb.get()}\n"
            f"★ 状态提示: {self.var_status_msg.get()}\n"
            "=================================================="
        )
        self.clipboard_clear()
        self.clipboard_append(summary_text)
        messagebox.showinfo("复制成功", "完整的艏部冲击计算报告已复制至剪贴板！")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前艏部冲击压力计算面板的所有输入参数"""
        return {
            "L": self.var_L.get(),
            "B": self.var_B.get(),
            "T_sc": self.var_T_sc.get(),
            "T_lc": self.var_T_lc.get(),
            "V": self.var_V.get(),
            "fr_notation": self.var_fr_notation.get(),
            "fp_type": self.var_fp_type.get(),
            "ho": self.var_ho.get(),
            "alpha": self.var_alpha.get(),
            "beta": self.var_beta.get(),
            "fbk_type": self.var_fbk_type.get(),
            "gm_mode": self.var_gm_mode.get(),
            "gm_val": self.var_gm_val.get(),
            "kr_mode": self.var_kr_mode.get(),
            "kr_val": self.var_kr_val.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复艏部冲击压力计算面板的输入参数，并自动触发计算"""
        if not data or not isinstance(data, dict):
            return
        if "L" in data: self.var_L.set(str(data["L"]))
        if "B" in data: self.var_B.set(str(data["B"]))
        if "T_sc" in data: self.var_T_sc.set(str(data["T_sc"]))
        if "T_lc" in data: self.var_T_lc.set(str(data["T_lc"]))
        if "V" in data: self.var_V.set(str(data["V"]))
        if "fr_notation" in data: self.var_fr_notation.set(str(data["fr_notation"]))
        if "fp_type" in data: self.var_fp_type.set(str(data["fp_type"]))
        if "ho" in data: self.var_ho.set(str(data["ho"]))
        if "alpha" in data: self.var_alpha.set(str(data["alpha"]))
        if "beta" in data: self.var_beta.set(str(data["beta"]))
        if "fbk_type" in data: self.var_fbk_type.set(str(data["fbk_type"]))
        if "gm_mode" in data: self.var_gm_mode.set(str(data["gm_mode"]))
        if "gm_val" in data: self.var_gm_val.set(str(data["gm_val"]))
        if "kr_mode" in data: self.var_kr_mode.set(str(data["kr_mode"]))
        if "kr_val" in data: self.var_kr_val.set(str(data["kr_val"]))
        try:
            self.calculate()
        except Exception:
            pass


# ============================================================================
# 独立调试入口: 方便独立启动运行与界面微调测试
# ============================================================================
if __name__ == "__main__":
    if CTK_AVAILABLE:
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
    else:
        root = tk.Tk()

    root.title("船舶特殊规范要求 - 艏部冲击载荷计算器 (独立调试)")
    root.geometry("1100, 850")
    root.minsize(900, 650)

    app = BowImpactFrame(root)
    app.pack(fill="both", expand=True, padx=10, pady=10)

    root.mainloop()
