"""
Secondary Tkinter / CustomTkinter pages for rounded design, compliance and tripping brackets.
端部圆整设计、规范校核及防倾肘板计算辅助页面模块
"""

import math
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image, ImageTk

try:
    import customtkinter as ctk
    from .ctk_widgets import (
        CTK_AVAILABLE,
        CTkCard,
        CTkScrollableFrame2D,
        CTkEntryAdapter,
        CTkComboBoxAdapter,
        CTkButtonAdapter,
        CTkCheckBoxAdapter,
        CTkLabelAdapter,
        make_adaptive_diagram_image,
    )
except ImportError:
    CTK_AVAILABLE = False

from core.rules.dnv.tripping_bracket_design import determine_tripping_edge_requirement
from core.assets import dnv_resource_path


TRIPPING_LOCATION_OPTIONS = (
    "舱壁与舷侧 (Bulkheads and side)",
    "甲板与船底 (Deck and bottom)",
)

TRIPPING_FLANGE_OPTIONS = (
    "对称翼板 (Symmetrical flange)",
    "不对称翼板 (Unsymmetrical flange)",
)


class BracketPagesMixin:
    """Provides auxiliary dialogs and the tripping-bracket calculation UI."""

    # ========================================================================
    # 1. DNV 毛厚度与净厚度定义说明弹窗
    # ========================================================================
    def show_end_bracket_gross_formula(self):
        """Show DNV required, offered and net-offered definitions."""
        window = getattr(self, "_end_gross_formula_window", None)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_force()
            return

        photo = self.images.get("end_bracket_gross_formula")
        if photo is None:
            with rc_context(
                {
                    "mathtext.fontset": "stix",
                    "font.family": "STIXGeneral",
                    "text.color": "#111111",
                }
            ):
                width, height, dpi = 920, 610, 150
                figure = Figure(
                    figsize=(width / dpi, height / dpi),
                    dpi=dpi,
                    facecolor="#ffffff",
                )
                figure.text(
                    0.04,
                    0.88,
                    "DNV gross and net scantling definitions (DNV 毛厚度与净厚度规范定义)",
                    fontsize=15,
                    fontweight="bold",
                    color="#1f2933",
                )
                figure.text(
                    0.5,
                    0.75,
                    r"$t_{\mathrm{gr,raw}}=\min\left(t_{\mathrm{net}}+t_c,\;1.25t_{\mathrm{net}}\right)$",
                    fontsize=19,
                    ha="center",
                    va="center",
                )
                figure.text(
                    0.5,
                    0.56,
                    r"$t_{\mathrm{gr,off}}=t_{\mathrm{as-built}}-t_{\mathrm{vol,add}}$",
                    fontsize=19,
                    ha="center",
                    va="center",
                )
                figure.text(
                    0.5,
                    0.37,
                    r"$t_{\mathrm{off}}=t_{\mathrm{gr,off}}-t_c=t_{\mathrm{as-built}}-t_{\mathrm{vol,add}}-t_c$",
                    fontsize=19,
                    ha="center",
                    va="center",
                )
                figure.text(
                    0.05,
                    0.21,
                    "规范要求: tgr 为规则最低毛厚度。实船提供: tgr,off 与 toff 表征实际提供的构件截面厚度。",
                    fontsize=11,
                    color="#374151",
                )
                figure.text(
                    0.05,
                    0.12,
                    "满足规范的最低竣工厚度: tas-built,min = tgr + tvol,add。",
                    fontsize=11,
                    color="#374151",
                )
                figure.add_artist(
                    Rectangle(
                        (0.005, 0.005),
                        0.99,
                        0.99,
                        transform=figure.transFigure,
                        fill=False,
                        edgecolor="#9ea7b3",
                        linewidth=0.8,
                    )
                )
                canvas = FigureCanvasAgg(figure)
                canvas.draw()
                rgba = Image.fromarray(np.asarray(canvas.buffer_rgba()))
                photo = ImageTk.PhotoImage(rgba, master=self)
                self.images["end_bracket_gross_formula"] = photo

        window = tk.Toplevel(self)
        self._end_gross_formula_window = window
        window.title("DNV 规范厚度定义说明 (DNV Thickness Definitions)")
        window.transient(self)
        window.resizable(False, False)
        ttk.Label(window, image=photo, padding=12).grid(
            row=0, column=0, sticky="nsew"
        )
        ttk.Label(
            window,
            text=(
                "规范参考依据: DNV-RU-SHIP Pt.3 Ch.3 Sec.2 [1.2.1] 至 [1.2.3] 及 [1.3.1]."
            ),
            foreground="#404040",
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 8))
        ttk.Button(
            window, text="关闭 (Close)", command=window.withdraw
        ).grid(row=2, column=0, sticky="e", padx=12, pady=(0, 12))
        window.protocol("WM_DELETE_WINDOW", window.withdraw)

    # ========================================================================
    # 2. 端部肘板圆整设计弹窗
    # ========================================================================
    def create_rounded_design_window(self):
        """Create the reusable rounded-design dialog and keep it hidden."""
        page = tk.Toplevel(self)
        self.rounded_design_window = page
        page.title("端部肘板圆整初步设计尺寸 (Rounded Preliminary Adopted Dimensions)")
        page.geometry("1120x560")
        page.minsize(900, 500)
        page.transient(self)
        page.protocol("WM_DELETE_WINDOW", page.withdraw)
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        heading = ttk.Frame(page, padding=(18, 16, 18, 8))
        heading.grid(row=0, column=0, sticky="ew")
        heading.columnconfigure(0, weight=1)
        ttk.Label(
            heading,
            text="端部肘板工程圆整设计 (Rounded Preliminary Adopted Dimensions)",
            font=("TkDefaultFont", 13, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            heading,
            text=(
                "理论最小尺寸保持不变。物理加工尺寸向上圆整并进行全流程重新校核，"
                "仅当各项安全及应力准则全部合格时才予以采纳。"
            ),
            foreground="#404040",
            wraplength=1050,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(5, 0))

        content = ttk.Frame(page, padding=(18, 8, 18, 18))
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)

        settings = ttk.LabelFrame(
            content,
            text="向上圆整步长设置 (Upward-Rounding Increments)",
            padding=12,
        )
        settings.grid(row=0, column=0, sticky="new", padx=(0, 8))
        settings.columnconfigure(1, weight=1)
        settings.columnconfigure(3, weight=1)

        _, self.roundArmIncrementEntry = self._label_entry(
            settings, "肘板臂长步长 [mm] =", 0, 0
        )
        _, self.roundThicknessIncrementEntry = self._label_entry(
            settings, "肘板板厚步长 [mm] =", 0, 2
        )
        _, self.roundEdgeHeightIncrementEntry = self._label_entry(
            settings, "边缘加强筋高步长 [mm] =", 1, 0
        )
        _, self.roundEdgeThicknessIncrementEntry = self._label_entry(
            settings, "边缘加强筋厚步长 [mm] =", 1, 2
        )
        self.set_val(self.roundArmIncrementEntry, 5.0)
        self.set_val(self.roundThicknessIncrementEntry, 0.5)
        self.set_val(self.roundEdgeHeightIncrementEntry, 5.0)
        self.set_val(self.roundEdgeThicknessIncrementEntry, 0.5)

        ttk.Label(
            settings,
            text=(
                "所有选用的物理加工尺寸均向上圆整。材料系数、尺寸比例和截面几何特性保持完整内部高精度计算。"
            ),
            foreground="#404040",
            wraplength=600,
            justify="left",
        ).grid(
            row=2,
            column=0,
            columnspan=4,
            sticky="w",
            pady=(8, 0),
        )

        results = ttk.LabelFrame(
            content,
            text="圆整后采用结果 (Rounded Adopted Results)",
            padding=12,
        )
        results.grid(row=0, column=1, sticky="new", padx=(8, 0))
        results.columnconfigure(1, weight=1)
        results.columnconfigure(3, weight=1)

        _, self.roundedLbktOutput = self._label_entry(
            results, "圆整基准臂长 lbkt [mm] =", 0, 0, readonly=True
        )
        _, self.roundedTbOutput = self._label_entry(
            results, "圆整净板厚 tb [mm] =", 0, 2, readonly=True
        )
        _, self.roundedSupportArmOutput = self._label_entry(
            results, "圆整有效短边 x [mm] =", 1, 0, readonly=True
        )
        _, self.roundedExtensionOutput = self._label_entry(
            results, "圆整有效长边 y [mm] =", 1, 2, readonly=True
        )
        _, self.roundedLbOutput = self._label_entry(
            results, "重新计算自由边 lb [mm] =", 2, 0, readonly=True
        )
        _, self.roundedDbOutput = self._label_entry(
            results, "重新计算肘板深 db [mm] =", 2, 2, readonly=True
        )
        _, self.roundedGrossTbOutput = self._label_entry(
            results, "圆整毛板厚 [mm] =", 3, 0, readonly=True
        )
        _, self.roundedCOutput = self._label_entry(
            results, "重新计算系数 C [-] =", 3, 2, readonly=True
        )
        _, self.roundedEdgeHwOutput = self._label_entry(
            results, "圆整边缘腹板高 hw,net [mm] =", 4, 0, readonly=True
        )
        _, self.roundedEdgeTwOutput = self._label_entry(
            results, "圆整边缘腹板厚 tw,net [mm] =", 4, 2, readonly=True
        )

        check_frame = ttk.LabelFrame(
            content,
            text="圆整设计最终验证状态 (Verification Status)",
            padding=12,
        )
        check_frame.grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(16, 0),
        )
        check_frame.columnconfigure(0, weight=1)
        self.roundedStatusLabel = ttk.Label(
            check_frame,
            text="尚未计算 (Not calculated).",
            justify="left",
            wraplength=1100,
        )
        self.roundedStatusLabel.grid(row=0, column=0, sticky="w")
        self.roundedIterationsLabel = ttk.Label(
            check_frame,
            text="",
            foreground="#404040",
        )
        self.roundedIterationsLabel.grid(row=1, column=0, sticky="w", pady=(5, 0))

        ttk.Button(
            check_frame,
            text="重新计算圆整设计 (Recalculate Rounded Design)",
            command=lambda: self.CalculateButtonPushed(
                calculate_rounded=True
            ),
        ).grid(row=2, column=0, sticky="w", pady=(12, 0), ipadx=18, ipady=5)
        page.withdraw()

    def show_rounded_design_window(self):
        """Show the existing rounded-design window without losing its data."""
        window = self.rounded_design_window
        window.deiconify()
        window.lift()
        window.focus_force()

    def OpenRoundedDesignButtonPushed(self):
        """Open the dialog and calculate from the current Minimum inputs."""
        self.show_rounded_design_window()
        self.clear_rounded_design_results()
        self.roundedStatusLabel.configure(
            text="正在根据当前端部肘板设计输入参数计算圆整设计...",
            foreground="#404040",
        )
        self.CalculateButtonPushed(calculate_rounded=True)

    # ========================================================================
    # 3. 防倾肘板计算主界面 (Tripping Bracket Scantling & Arrangement)
    # ========================================================================
    def create_tripping_bracket_page(self):
        """构建防倾肘板计算与校核模块界面 (双栏响应式 CTkCard 布局)"""
        tab = self.tripping_bracket_tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        container = getattr(tab, "content_frame", tab)

        content_wrap = ctk.CTkFrame(container, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(container)
        content_wrap.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        content_wrap.columnconfigure(0, weight=1, uniform="col")
        content_wrap.columnconfigure(1, weight=1, uniform="col")
        content_wrap.rowconfigure(0, weight=1)

        left = ctk.CTkFrame(content_wrap, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(content_wrap)
        right = ctk.CTkFrame(content_wrap, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(content_wrap)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        left.columnconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)

        # 预加载公式图片
        formula_images = self._create_tripping_formula_images()
        for key, photo in formula_images.items():
            self.images[f"tripping_formula_{key}"] = photo

        # ====================================================================
        # 左栏 卡片 1: 强支撑构件布置与主尺寸 (PSM Arrangement & Dimensions)
        # ====================================================================
        card1 = CTkCard(left, text="1. 强支撑构件布置与主尺寸 (PSM Arrangement & Dimensions)") if CTK_AVAILABLE else ttk.LabelFrame(
            left, text="1. 强支撑构件布置与主尺寸 (PSM Arrangement & Dimensions)", padding=10
        )
        card1.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        geom_body = card1.body if CTK_AVAILABLE else card1
        geom_body.columnconfigure(1, weight=1)

        self._label(geom_body, text="PSM 所在结构位置 =").grid(
            row=0, column=0, sticky="e", padx=(4, 4), pady=4
        )
        self.tripping_location_var = tk.StringVar(value=TRIPPING_LOCATION_OPTIONS[0])
        if CTK_AVAILABLE:
            self.trippingLocationCombo = CTkComboBoxAdapter(
                geom_body,
                textvariable=self.tripping_location_var,
                values=TRIPPING_LOCATION_OPTIONS,
                width=240,
            )
        else:
            self.trippingLocationCombo = ttk.Combobox(
                geom_body,
                textvariable=self.tripping_location_var,
                values=TRIPPING_LOCATION_OPTIONS,
                state="readonly",
                width=24,
            )
        self.trippingLocationCombo.grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        self._label(geom_body, text="翼板布置对称形式 =").grid(
            row=1, column=0, sticky="e", padx=(4, 4), pady=4
        )
        self.tripping_flange_var = tk.StringVar(value=TRIPPING_FLANGE_OPTIONS[0])
        if CTK_AVAILABLE:
            self.trippingFlangeCombo = CTkComboBoxAdapter(
                geom_body,
                textvariable=self.tripping_flange_var,
                values=TRIPPING_FLANGE_OPTIONS,
                width=240,
            )
        else:
            self.trippingFlangeCombo = ttk.Combobox(
                geom_body,
                textvariable=self.tripping_flange_var,
                values=TRIPPING_FLANGE_OPTIONS,
                state="readonly",
                width=24,
            )
        self.trippingFlangeCombo.grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        _, self.trippingFacePlateWidthEditField = self._label_entry(
            geom_body, "强支撑构件翼板总宽 bf [mm] =", 2, 0, width=12
        )
        _, self.trippingBracketHeightEditField = self._label_entry(
            geom_body, "防倾肘板计算高度 h [mm] =", 3, 0, width=12
        )

        # 示意图展示 (Figure 6) - 自适应双模透明图
        fig_frame = ctk.CTkFrame(geom_body, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(geom_body)
        fig_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 4))
        fig_frame.columnconfigure(0, weight=1)

        figure_path = dnv_resource_path("bracket_calc", "tripping_bkt.png")
        try:
            raw_fig = Image.open(figure_path)
            if CTK_AVAILABLE:
                figure_photo = make_adaptive_diagram_image(raw_fig, size=(300, 190))
            else:
                raw_fig = raw_fig.convert("RGBA")
                raw_fig.thumbnail((300, 190), Image.Resampling.LANCZOS)
                figure_photo = ImageTk.PhotoImage(raw_fig, master=self)
            self.images["tripping_figure_6"] = figure_photo
        except Exception:
            figure_photo = None

        if figure_photo:
            if CTK_AVAILABLE:
                fig_label = ctk.CTkLabel(fig_frame, image=figure_photo, text="")
            else:
                fig_label = ttk.Label(fig_frame, image=figure_photo)
            fig_label.grid(row=0, column=0, pady=(2, 2))

        caption_text = "图 6: 强支撑构件翼板宽度 bf、肘板高度 h 及面板外伸宽 bf,out 测量示意 (DNV Figure 6)"
        if CTK_AVAILABLE:
            ctk.CTkLabel(
                fig_frame,
                text=caption_text,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
                text_color=("gray40", "gray70"),
            ).grid(row=1, column=0, pady=(0, 2))
        else:
            ttk.Label(
                fig_frame,
                text=caption_text,
                foreground="#666666",
            ).grid(row=1, column=0, pady=(0, 2))

        # ====================================================================
        # 左栏 卡片 2: 背部防倾肘板与翼板外伸连接判定 (Backing & Outstand Requirements)
        # ====================================================================
        card2 = CTkCard(left, text="2. 背部防倾肘板与翼板连接判定 (Backing Bracket & Flange Outstand)") if CTK_AVAILABLE else ttk.LabelFrame(
            left, text="2. 背部防倾肘板与翼板连接判定 (Backing Bracket & Flange Outstand)", padding=10
        )
        card2.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        arr_body = card2.body if CTK_AVAILABLE else card2
        arr_body.columnconfigure(1, weight=1)

        _, self.trippingBracketSideOutstandEditField = self._label_entry(
            arr_body, "肘板侧翼板外伸宽 bf,out [mm] =", 0, 0, width=12
        )
        _, self.trippingOppositeSideOutstandEditField = self._label_entry(
            arr_body, "对侧翼板外伸宽 bf,out [mm] =", 1, 0, width=12
        )

        rule_btn_row = ctk.CTkFrame(arr_body, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(arr_body)
        rule_btn_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        rule_btn_row.columnconfigure(0, weight=1)
        if CTK_AVAILABLE:
            CTkButtonAdapter(
                rule_btn_row,
                text="查看布置与连接规范条文公式...",
                command=lambda: self.show_tripping_formula("arrangement"),
                fg_color=("#e2e8f0", "#334155"),
                text_color=("#0f172a", "#f8fafc"),
                hover_color=("#cbd5e1", "#475569"),
                height=26,
            ).pack(fill=tk.X, expand=True)
        else:
            ttk.Button(
                rule_btn_row,
                text="查看布置与连接规范条文公式...",
                command=lambda: self.show_tripping_formula("arrangement"),
            ).pack(fill=tk.X, expand=True)

        # 状态指示框 1: 背部防倾肘板
        status_box1 = ctk.CTkFrame(arr_body, fg_color=("#f1f5f9", "#1e293b"), corner_radius=6) if CTK_AVAILABLE else ttk.Frame(arr_body)
        status_box1.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(2, 6))
        status_box1.columnconfigure(0, weight=1)

        self.trippingBackingStatusLabel = self._label(
            status_box1,
            text="背部防倾肘板要求: 尚未计算 (Not calculated)",
            font=("Segoe UI", 11, "bold") if not CTK_AVAILABLE else ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            anchor="w",
        )
        self.trippingBackingStatusLabel.grid(row=0, column=0, sticky="w", padx=8, pady=(6, 2))
        self.trippingBackingReasonLabel = self._label(
            status_box1,
            text="根据 DNV [4.3.3]：当对称翼板总宽 bf > 400 mm 时强制要求设置背部防倾肘板。",
            anchor="w",
            wraplength=480,
            text_color=("gray40", "gray70") if CTK_AVAILABLE else None,
        )
        self.trippingBackingReasonLabel.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))

        # 状态指示框 2: 肘板侧翼板外伸连接
        status_box2 = ctk.CTkFrame(arr_body, fg_color=("#f1f5f9", "#1e293b"), corner_radius=6) if CTK_AVAILABLE else ttk.Frame(arr_body)
        status_box2.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(2, 6))
        status_box2.columnconfigure(0, weight=1)

        self.trippingBracketSideStatusLabel = self._label(
            status_box2,
            text="肘板侧翼板外伸连接: 尚未计算 (Not calculated)",
            font=("Segoe UI", 11, "bold") if not CTK_AVAILABLE else ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            anchor="w",
        )
        self.trippingBracketSideStatusLabel.grid(row=0, column=0, sticky="w", padx=8, pady=(6, 2))
        self.trippingBracketSideReasonLabel = self._label(
            status_box2,
            text="根据 DNV [4.3.4]：当肘板侧翼板外伸宽 bf,out > 180 mm 时，必须与防倾肘板相连接。",
            anchor="w",
            wraplength=480,
            text_color=("gray40", "gray70") if CTK_AVAILABLE else None,
        )
        self.trippingBracketSideReasonLabel.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))

        # 状态指示框 3: 对侧附加防倾肋板
        status_box3 = ctk.CTkFrame(arr_body, fg_color=("#f1f5f9", "#1e293b"), corner_radius=6) if CTK_AVAILABLE else ttk.Frame(arr_body)
        status_box3.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 4))
        status_box3.columnconfigure(0, weight=1)

        self.trippingOppositeSideStatusLabel = self._label(
            status_box3,
            text="对侧附加防倾肋板要求: 尚未计算 (Not calculated)",
            font=("Segoe UI", 11, "bold") if not CTK_AVAILABLE else ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            anchor="w",
        )
        self.trippingOppositeSideStatusLabel.grid(row=0, column=0, sticky="w", padx=8, pady=(6, 2))
        self.trippingOppositeSideReasonLabel = self._label(
            status_box3,
            text="根据 DNV [4.3.4]：当对侧翼板外伸宽 bf,out > 180 mm 时，必须在对侧增设附加防倾肋板/连接。",
            anchor="w",
            wraplength=480,
            text_color=("gray40", "gray70") if CTK_AVAILABLE else None,
        )
        self.trippingOppositeSideReasonLabel.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))

        # 兼容旧版引用的隐藏/空标签
        self.trippingBackingRequirementLabel = ttk.Label(arr_body)
        self.trippingFlangeConnectionRequirementLabel = ttk.Label(arr_body)
        self.tripping_installation_reason_vars = {}
        self.tripping_installation_reason_labels = {}
        self.trippingInstallationReasonResultLabel = None

        # ====================================================================
        # 右栏 卡片 3: 最大允许间距与最小臂长校核 (Maximum Spacing & Minimum Arm)
        # ====================================================================
        card3 = CTkCard(right, text="3. 最大允许间距与最小臂长校核 (Maximum Spacing & Minimum Arm)") if CTK_AVAILABLE else ttk.LabelFrame(
            right, text="3. 最大允许间距与最小臂长校核 (Maximum Spacing & Minimum Arm)", padding=10
        )
        card3.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        spacing_body = card3.body if CTK_AVAILABLE else card3
        spacing_body.columnconfigure(1, weight=1)

        self.SbEditFieldLabel, self.SbEditField = self._label_entry(
            spacing_body, "最大允许跨距 Sb [m] =", 0, 0, readonly=True, width=12
        )
        self.ArmlengthdLabel, self.MinarmlengthdEditField = self._label_entry(
            spacing_body, "防倾肘板最小臂长 dmin [mm] =", 1, 0, readonly=True, width=12
        )

        btn_row_spacing = ctk.CTkFrame(spacing_body, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(spacing_body)
        btn_row_spacing.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        btn_row_spacing.columnconfigure(0, weight=1)
        btn_row_spacing.columnconfigure(1, weight=1)
        btn_row_spacing.columnconfigure(2, weight=1)

        if CTK_AVAILABLE:
            CTkButtonAdapter(
                btn_row_spacing,
                text="查看 DNV Table 4...",
                command=self.show_tripping_spacing_table,
                fg_color=("#e2e8f0", "#334155"),
                text_color=("#0f172a", "#f8fafc"),
                hover_color=("#cbd5e1", "#475569"),
                height=24,
            ).grid(row=0, column=0, padx=2, sticky="ew")
            CTkButtonAdapter(
                btn_row_spacing,
                text="间距计算公式...",
                command=lambda: self.show_tripping_formula("spacing"),
                fg_color=("#e2e8f0", "#334155"),
                text_color=("#0f172a", "#f8fafc"),
                hover_color=("#cbd5e1", "#475569"),
                height=24,
            ).grid(row=0, column=1, padx=2, sticky="ew")
            CTkButtonAdapter(
                btn_row_spacing,
                text="臂长计算公式...",
                command=lambda: self.show_tripping_formula("arm"),
                fg_color=("#e2e8f0", "#334155"),
                text_color=("#0f172a", "#f8fafc"),
                hover_color=("#cbd5e1", "#475569"),
                height=24,
            ).grid(row=0, column=2, padx=2, sticky="ew")
        else:
            ttk.Button(
                btn_row_spacing,
                text="查看 DNV Table 4...",
                command=self.show_tripping_spacing_table,
            ).grid(row=0, column=0, padx=2, sticky="ew")
            ttk.Button(
                btn_row_spacing,
                text="间距计算公式...",
                command=lambda: self.show_tripping_formula("spacing"),
            ).grid(row=0, column=1, padx=2, sticky="ew")
            ttk.Button(
                btn_row_spacing,
                text="臂长计算公式...",
                command=lambda: self.show_tripping_formula("arm"),
            ).grid(row=0, column=2, padx=2, sticky="ew")

        # 可展开的中间计算细节折叠框
        spacing_details = ctk.CTkFrame(spacing_body, fg_color=("#f8fafc", "#1e293b"), corner_radius=6) if CTK_AVAILABLE else ttk.LabelFrame(
            spacing_body, text="间距详细计算参数", padding=6
        )
        spacing_details.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 2))
        spacing_details.columnconfigure(1, weight=1)
        spacing_details.columnconfigure(3, weight=1)

        _, self.trippingCoefficientEditField = self._label_entry(
            spacing_details, "跨距系数 C [-] =", 0, 0, readonly=True, width=9
        )
        _, self.trippingSbMaxEditField = self._label_entry(
            spacing_details, "间距上限 Sb,max [m] =", 0, 2, readonly=True, width=9
        )
        _, self.trippingRawSpacingEditField = self._label_entry(
            spacing_details, "未限值 C × bf [m] =", 1, 0, readonly=True, width=9
        )
        spacing_details.grid_remove()

        detail_toggle_btn = CTkButtonAdapter(
            spacing_body,
            text="查看中间细节 (Show Details)",
            fg_color="transparent",
            text_color=("#0284c7", "#38bdf8"),
            hover_color=("#e0f2fe", "#0f172a"),
            height=22,
        ) if CTK_AVAILABLE else ttk.Button(spacing_body, text="查看中间细节 (Show Details)")
        detail_toggle_btn.configure(
            command=lambda: self._toggle_tripping_details(spacing_details, detail_toggle_btn)
        )
        detail_toggle_btn.grid(row=3, column=0, columnspan=2, sticky="e", pady=(2, 2))

        # ====================================================================
        # 右栏 卡片 4: 最小净厚度与毛厚度设计 (Minimum Net & Gross Thickness)
        # ====================================================================
        card4 = CTkCard(right, text="4. 最小净厚度与毛厚度设计 (Minimum Net & Gross Thickness)") if CTK_AVAILABLE else ttk.LabelFrame(
            right, text="4. 最小净厚度与毛厚度设计 (Minimum Net & Gross Thickness)", padding=10
        )
        card4.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        thick_body = card4.body if CTK_AVAILABLE else card4
        thick_body.columnconfigure(1, weight=1)

        _, self.trippingRuleLengthEditField = self._label_entry(
            thick_body, "规范船长 L [m] =", 0, 0, readonly=True, width=12
        )
        if hasattr(self.winfo_toplevel(), 'l_var'):
            self.trippingRuleLengthEditField.value_var = self.winfo_toplevel().l_var
            self.trippingRuleLengthEditField.configure(textvariable=self.trippingRuleLengthEditField.value_var)
        else:
            self.set_val(self.trippingRuleLengthEditField, 200.0)

        _, self.trippingAttachedPlateThicknessEditField = self._label_entry(
            thick_body, "附连带板所需净厚度 tp,net [mm] =", 1, 0, width=12
        )
        _, self.trippingCorrosionAdditionEditField = self._label_entry(
            thick_body, "双面腐蚀裕量总和 tc [mm] =", 2, 0, width=12
        )
        self.set_val(self.trippingCorrosionAdditionEditField, 0.0)

        # 结果输出项
        _, self.trippingMinimumNetThicknessEditField = self._label_entry(
            thick_body, "肘板所需最小净厚度 tb,net [mm] =", 3, 0, readonly=True, width=12
        )
        _, self.trippingRequiredGrossThicknessEditField = self._label_entry(
            thick_body, "肘板所需毛厚度 tgr [mm] =", 4, 0, readonly=True, width=12
        )
        _, self.trippingSuggestedPlateThicknessEditField = self._label_entry(
            thick_body, "推荐选用规格钢板 [mm] =", 5, 0, readonly=True, width=12
        )

        thick_btn_row = ctk.CTkFrame(thick_body, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(thick_body)
        thick_btn_row.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(4, 2))
        thick_btn_row.columnconfigure(0, weight=1)
        if CTK_AVAILABLE:
            CTkButtonAdapter(
                thick_btn_row,
                text="查看厚度计算公式...",
                command=lambda: self.show_tripping_formula("thickness"),
                fg_color=("#e2e8f0", "#334155"),
                text_color=("#0f172a", "#f8fafc"),
                hover_color=("#cbd5e1", "#475569"),
                height=24,
            ).pack(fill=tk.X, expand=True)
        else:
            ttk.Button(
                thick_btn_row,
                text="查看厚度计算公式...",
                command=lambda: self.show_tripping_formula("thickness"),
            ).pack(fill=tk.X, expand=True)

        # 厚度中间计算细节
        thick_details = ctk.CTkFrame(thick_body, fg_color=("#f8fafc", "#1e293b"), corner_radius=6) if CTK_AVAILABLE else ttk.LabelFrame(
            thick_body, text="厚度详细计算参数", padding=6
        )
        thick_details.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 2))
        thick_details.columnconfigure(1, weight=1)
        thick_details.columnconfigure(3, weight=1)

        _, self.trippingL1EditField = self._label_entry(
            thick_details, "计算有效船长 L1 [m] =", 0, 0, readonly=True, width=9
        )
        _, self.trippingTableThicknessEditField = self._label_entry(
            thick_details, "表2最小厚度候选 [mm] =", 0, 2, readonly=True, width=9
        )
        _, self.trippingPlateFractionEditField = self._label_entry(
            thick_details, "40%带板净厚候选 [mm] =", 1, 0, readonly=True, width=9
        )
        _, self.trippingGrossBeforeRoundingEditField = self._label_entry(
            thick_details, "修约前原始毛厚 [mm] =", 1, 2, readonly=True, width=9
        )
        thick_details.grid_remove()

        thick_toggle_btn = CTkButtonAdapter(
            thick_body,
            text="查看厚度计算细节 (Show Details)",
            fg_color="transparent",
            text_color=("#0284c7", "#38bdf8"),
            hover_color=("#e0f2fe", "#0f172a"),
            height=22,
        ) if CTK_AVAILABLE else ttk.Button(thick_body, text="查看厚度计算细节 (Show Details)")
        thick_toggle_btn.configure(
            command=lambda: self._toggle_tripping_details(thick_details, thick_toggle_btn)
        )
        thick_toggle_btn.grid(row=7, column=0, columnspan=2, sticky="e", pady=(2, 2))

        # ====================================================================
        # 右栏 卡片 5: 自由边校核与操作控制 (Free Edge Check & Actions)
        # ====================================================================
        card5 = CTkCard(right, text="5. 自由边加强校核与执行操作 (Free Edge Check & Actions)") if CTK_AVAILABLE else ttk.LabelFrame(
            right, text="5. 自由边加强校核与执行操作 (Free Edge Check & Actions)", padding=10
        )
        card5.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        act_body = card5.body if CTK_AVAILABLE else card5
        act_body.columnconfigure(0, weight=1)

        if CTK_AVAILABLE:
            CTkButtonAdapter(
                act_body,
                text="独立校核: 防倾肘板自由边是否需加强 (DNV [5.1.2])...",
                command=self.show_tripping_edge_check_window,
                fg_color=("#f8fafc", "#1e293b"),
                text_color=("#0284c7", "#38bdf8"),
                hover_color=("#e0f2fe", "#334155"),
                height=32,
            ).pack(fill=tk.X, expand=True, pady=(2, 4))
        else:
            ttk.Button(
                act_body,
                text="独立校核: 防倾肘板自由边是否需加强 (DNV [5.1.2])...",
                command=self.show_tripping_edge_check_window,
            ).pack(fill=tk.X, expand=True, pady=(2, 4))

    def _toggle_tripping_details(self, frame, button):
        """展开或折叠中间计算参数详情块"""
        if frame.winfo_manager():
            frame.grid_remove()
            button.configure(text="查看中间细节 (Show Details)")
        else:
            frame.grid()
            button.configure(text="隐藏中间细节 (Hide Details)")

    # ========================================================================
    # 4. 规范公式展示弹窗
    # ========================================================================
    def show_tripping_formula(self, formula_key):
        """Show one rule formula without occupying the main workflow."""
        windows = getattr(self, "_tripping_formula_windows", {})
        window = windows.get(formula_key)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_force()
            return

        titles = {
            "spacing": "DNV [5.1.1] 强支撑构件防倾肘板最大允许间距公式",
            "arm": "DNV [5.1.2] 防倾肘板最小臂长计算公式",
            "thickness": "DNV [5.1.3] 防倾肘板最小净厚度与毛厚度计算公式",
            "arrangement": "DNV [4.3.3] & [4.3.4] 背部防倾肘板与翼板外伸连接要求",
            "edge_check": "DNV [5.1.2] 防倾肘板自由边加强判别准则",
        }
        window = tk.Toplevel(self)
        windows[formula_key] = window
        self._tripping_formula_windows = windows
        window.title(titles.get(formula_key, "防倾肘板规范公式 (Tripping Bracket Rule Formula)"))
        window.transient(self)
        photo = self.images.get(f"tripping_formula_{formula_key}")
        if photo:
            ttk.Label(window, image=photo, padding=12).grid(
                row=0, column=0, sticky="nsew"
            )
        ttk.Button(
            window, text="关闭 (Close)", command=window.withdraw
        ).grid(row=1, column=0, sticky="e", padx=12, pady=(0, 12))
        window.protocol("WM_DELETE_WINDOW", window.withdraw)

    # ========================================================================
    # 5. 防倾肘板自由边加强独立校核弹窗 (DNV [5.1.2])
    # ========================================================================
    def show_tripping_edge_check_window(self):
        """Open the independent DNV [5.1.2] free-edge check dialog."""
        window = getattr(self, "_tripping_edge_check_window", None)
        if window is not None and window.winfo_exists():
            adopted_tb = self.get_val(self.trippingMinimumNetThicknessEditField)
            if adopted_tb > 0 and not self.trippingEdgeCheckThicknessEntry.value_var.get():
                self.set_val(self.trippingEdgeCheckThicknessEntry, adopted_tb)
            window.deiconify()
            window.lift()
            window.focus_force()
            return

        window = tk.Toplevel(self)
        self._tripping_edge_check_window = window
        window.title("【规范校核】防倾肘板自由边是否需加强 (DNV Ch.8 Sec.2 [5.1.2])")
        window.geometry("680x440")
        window.minsize(620, 390)
        window.transient(self)
        window.columnconfigure(0, weight=1)

        heading = ttk.Frame(window, padding=(16, 14, 16, 6))
        heading.grid(row=0, column=0, sticky="ew")
        ttk.Label(
            heading,
            text="防倾肘板自由边加强校核 (Free-Edge Stiffening Requirement)",
            font=("TkDefaultFont", 12, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            heading,
            text=(
                "根据 DNV 规范 Ch.8 Sec.2 [5.1.2]：当防倾肘板有效自由边长 lb > 75 tb 时，"
                "自由边必须设置折边或焊接边缘加强筋。"
            ),
            foreground="#404040",
            wraplength=640,
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        inputs = ttk.LabelFrame(
            window,
            text="实际采用的几何尺寸输入 (Adopted Geometry Inputs)",
            padding=12,
        )
        inputs.grid(row=1, column=0, sticky="ew", padx=16, pady=(6, 8))
        inputs.columnconfigure(1, weight=1)

        _, self.trippingEdgeCheckLengthEntry = self._label_entry(
            inputs, "有效自由边长度 lb [mm] =", 0, 0, width=12
        )
        _, self.trippingEdgeCheckThicknessEntry = self._label_entry(
            inputs, "实际采用净腹板厚度 tb [mm] =", 1, 0, width=12
        )
        adopted_tb = self.get_val(self.trippingMinimumNetThicknessEditField)
        if adopted_tb > 0:
            self.set_val(self.trippingEdgeCheckThicknessEntry, adopted_tb)

        ttk.Button(
            inputs,
            text="查看判别公式...",
            command=lambda: self.show_tripping_formula("edge_check"),
        ).grid(row=2, column=1, sticky="e", pady=(7, 0))

        results = ttk.LabelFrame(window, text="规范判定结果 (Check Result)", padding=12)
        results.grid(row=2, column=0, sticky="ew", padx=16, pady=8)
        results.columnconfigure(1, weight=1)

        _, self.trippingEdgeCheckLimitOutput = self._label_entry(
            results, "允许无加强自由边长度上限 75tb [mm] =", 0, 0, readonly=True, width=12
        )
        _, self.trippingEdgeCheckRatioOutput = self._label_entry(
            results, "实际边缘长厚比 lb / tb [-] =", 1, 0, readonly=True, width=12
        )

        self.trippingEdgeCheckStatusLabel = ttk.Label(
            results,
            text="尚未进行校核 (NOT CALCULATED)",
            font=("TkDefaultFont", 11, "bold"),
            justify="left",
        )
        self.trippingEdgeCheckStatusLabel.grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.trippingEdgeCheckReasonLabel = ttk.Label(
            results,
            text="",
            foreground="#404040",
            wraplength=600,
            justify="left",
        )
        self.trippingEdgeCheckReasonLabel.grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(3, 0)
        )

        btn_box = ttk.Frame(window)
        btn_box.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 12))
        btn_box.columnconfigure(0, weight=1)

        ttk.Button(
            btn_box,
            text="执行自由边加强判定 (Check Edge Requirement)",
            command=self.calculate_tripping_edge_check,
        ).pack(side=tk.LEFT, ipadx=16, ipady=4)

        ttk.Button(
            btn_box,
            text="关闭 (Close)",
            command=window.withdraw,
        ).pack(side=tk.RIGHT)

        window.protocol("WM_DELETE_WINDOW", window.withdraw)

    def calculate_tripping_edge_check(self):
        """Evaluate lb > 75tb and report the exact rule status."""
        try:
            edge_length = self.get_val(self.trippingEdgeCheckLengthEntry)
            net_thickness = self.get_val(self.trippingEdgeCheckThicknessEntry)
            if edge_length <= 0 or net_thickness <= 0:
                raise ValueError("自由边长度 lb 与净板厚 tb 必须为正数！")

            required = determine_tripping_edge_requirement(edge_length, net_thickness)
        except ValueError as error:
            messagebox.showerror("自由边校核错误", str(error))
            return

        unstiffened_limit = 75.0 * net_thickness
        ratio = edge_length / net_thickness
        self.set_val(self.trippingEdgeCheckLimitOutput, unstiffened_limit)
        self.set_val(self.trippingEdgeCheckRatioOutput, ratio)

        if required:
            self.trippingEdgeCheckStatusLabel.configure(
                text="【必须设置边缘加强】(EDGE STIFFENING REQUIRED)",
                foreground="#dc2626",
            )
            reason = (
                f"当前自由边 lb = {edge_length:g} mm > 75tb = {unstiffened_limit:g} mm（长厚比 lb/tb = {ratio:.1f} > 75）。"
                f"根据 DNV Pt.3 Ch.8 Sec.2 [5.1.2]，必须设置折边或焊接边缘加强筋！"
            )
        else:
            self.trippingEdgeCheckStatusLabel.configure(
                text="【无需设置边缘加强】(EDGE STIFFENING NOT REQUIRED)",
                foreground="#16a34a",
            )
            reason = (
                f"当前自由边 lb = {edge_length:g} mm <= 75tb = {unstiffened_limit:g} mm（长厚比 lb/tb = {ratio:.1f} <= 75）。"
                f"满足 DNV [5.1.2] 平边无加强要求。其他特定高应力情况可根据工程经验保留折边。"
            )
        self.trippingEdgeCheckReasonLabel.configure(text=reason)

    # ========================================================================
    # 6. DNV Table 4 跨距系数表展示弹窗
    # ========================================================================
    def show_tripping_spacing_table(self):
        """Show the Table 4 values used by the tripping-spacing calculation."""
        window = getattr(self, "_tripping_table4_window", None)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_force()
            return

        window = tk.Toplevel(self)
        self._tripping_table4_window = window
        window.title("DNV-RU-SHIP Pt.3 Ch.8 Sec.2 Table 4 - 防倾肘板跨距系数表")
        window.geometry("820x350")
        window.minsize(720, 300)
        window.transient(self)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(1, weight=1)

        ttk.Label(
            window,
            text=(
                "DNV-RU-SHIP Pt.3 Ch.8 Sec.2 [5.1.1], 表 4 (Table 4)\n"
                "强支撑构件无支撑面板长度计算系数 (Coefficients for unsupported face-plate length)"
            ),
            font=("TkDefaultFont", 10, "bold"),
            justify="left",
            padding=(14, 12, 14, 8),
        ).grid(row=0, column=0, sticky="w")

        content = ttk.Frame(window, padding=(14, 0, 14, 12))
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)

        table = ttk.Treeview(
            content,
            columns=("location", "symmetric_c", "unsymmetric_c", "sb_max"),
            show="headings",
            height=3,
        )
        table.heading("location", text="强支撑构件所在结构位置 (PSM Location)")
        table.heading("symmetric_c", text="对称翼板系数 C (Symmetrical)")
        table.heading("unsymmetric_c", text="不对称翼板系数 C (Unsymmetrical)")
        table.heading("sb_max", text="最大间距上限 Sb,max [m]")
        table.column("location", width=300, anchor="w")
        table.column("symmetric_c", width=160, anchor="center")
        table.column("unsymmetric_c", width=180, anchor="center")
        table.column("sb_max", width=110, anchor="center")
        for row in (
            ("甲板与船底 (Deck and bottom)", "0.020", "0.025", "6.0"),
            ("舱壁与舷侧 (Bulkheads and side)", "0.015", "0.020", "5.0"),
        ):
            table.insert("", "end", values=row)
        table.grid(row=0, column=0, sticky="ew")

        ttk.Label(
            content,
            text=(
                "规范准则说明：程序将自动根据所选位置与翼板对称形式提取 C 和 Sb,max，"
                "并根据 Sb = min(max(C × bf, 3.0 m), Sb,max) 计算最大允许间距。"
                "注意：输入翼板宽度 bf 单位为毫米 [mm]，计算得出的 C × bf 单位自动换算为米 [m]。"
            ),
            justify="left",
            wraplength=780,
            foreground="#404040",
        ).grid(row=1, column=0, sticky="w", pady=(14, 0))

        ttk.Button(
            content,
            text="关闭 (Close)",
            command=window.withdraw,
        ).grid(row=2, column=0, sticky="e", pady=(14, 0))

        window.protocol("WM_DELETE_WINDOW", window.withdraw)

    # ========================================================================
    # 7. 生成高清公式卡片图像 (Matplotlib)
    # ========================================================================
    def _create_tripping_formula_images(self):
        """Render high-resolution cards with typeset math formulas."""
        cards = (
            (
                "spacing",
                "[1] Maximum Spacing (DNV [5.1.1])",
                (
                    r"$S_b=\min\left[\max\left(Cb_f,\;3.0\,\mathrm{m}\right),\;S_{b\text{-}\max}\right]$",
                ),
            ),
            (
                "arm",
                "[2] Minimum Arm Length (DNV [5.1.2])",
                (
                    r"$d_{\min}=0.38h$",
                ),
            ),
            (
                "thickness",
                "[3] Minimum Thickness Criteria (DNV [5.1.3])",
                (
                    r"$L_1=\min\left(L,\;250\right)$",
                    r"$t_{\mathrm{net}}=\max\left(4.5+0.01L_1,\;0.4t_{\mathrm{plate}}\right)$",
                    r"$t_{\mathrm{gr,raw}}=\min\left(t_{\mathrm{net}}+t_c,\;1.25t_{\mathrm{net}}\right)$",
                ),
            ),
            (
                "arrangement",
                "[4] Backing & Outstand Connection Criteria (DNV [4.3.3]/[4.3.4])",
                (
                    r"$\mathrm{Backing\ Bracket:}\quad b_f > 400\,\mathrm{mm}\quad (\text{Symmetrical Flange})$",
                    r"$\mathrm{Flange\ Outstand\ Connection:}\quad b_{f,\mathrm{out}} > 180\,\mathrm{mm}$",
                ),
            ),
            (
                "edge_check",
                "[5] Free-Edge Stiffening Criteria (DNV [5.1.2])",
                (
                    r"$\mathrm{Unstiffened\ limit:}\quad l_b \leq 75\,t_b$",
                    r"$\mathrm{Stiffening\ required:}\quad l_b > 75\,t_b$",
                ),
            ),
        )
        photos = {}
        with rc_context(
            {
                "mathtext.fontset": "stix",
                "font.family": "STIXGeneral",
                "text.color": "#111111",
            }
        ):
            for item in cards:
                key, title, lines = item[0], item[1], item[2]
                width, height, dpi = 540, 140, 140
                figure = Figure(
                    figsize=(width / dpi, height / dpi),
                    dpi=dpi,
                    facecolor="#ffffff",
                )
                figure.text(
                    0.04,
                    0.86,
                    title,
                    fontsize=11,
                    fontweight="bold",
                    color="#1f2933",
                    va="center",
                )
                if len(lines) == 1:
                    y_positions = (0.40,)
                    formula_size = 15
                elif len(lines) == 2:
                    y_positions = (0.53, 0.27)
                    formula_size = 13
                else:
                    y_positions = (0.61, 0.37, 0.14)
                    formula_size = 11
                for line, y in zip(lines, y_positions):
                    figure.text(
                        0.5,
                        y,
                        line,
                        fontsize=formula_size,
                        ha="center",
                        va="center",
                        color="#111111",
                    )
                figure.add_artist(
                    Rectangle(
                        (0.005, 0.005),
                        0.99,
                        0.99,
                        transform=figure.transFigure,
                        fill=False,
                        edgecolor="#9ea7b3",
                        linewidth=0.8,
                    )
                )
                canvas = FigureCanvasAgg(figure)
                canvas.draw()
                rgba = Image.fromarray(np.asarray(canvas.buffer_rgba()))
                photos[key] = ImageTk.PhotoImage(rgba, master=self)
        return photos
