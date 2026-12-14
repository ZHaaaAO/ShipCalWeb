
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageChops, ImageTk
from .end_bracket_design import EndBracketDesignMixin
from .bracket_pages import BracketPagesMixin
from .existing_design_check import ExistingDesignCheckMixin
from core.rules.dnv.bracket_models import (
    MaterialInput,
    StiffenerInput,
)
from core.rules.dnv.dnv_bracket_rules import (
    EDGE_PROFILE_COEFFICIENTS,
    bracket_coefficients,
    bracket_geometry,
    minimum_connection_arm,
    minimum_location_thickness,
)
from .connection_selector import EndBracketConnectionSelector
from core.assets import dnv_resource_path
from core.rules.dnv.section_utils import (
    calculate_net_section_properties,
    empty_section_properties,
    convert_profile_dimensions,
    stiffener_height,
)
from .end_bracket_rounding import RoundedBracketDesignMixin
from core.rules.dnv.tripping_bracket_design import calculate_tripping_bracket

try:
    import customtkinter as ctk
    from .ctk_widgets import (
        CTK_AVAILABLE,
        CTkCard,
        CTkEntryAdapter,
        CTkComboBoxAdapter,
        CTkCheckBoxAdapter,
        CTkButtonAdapter,
        CTkLabelAdapter,
        CTkScrollableFrame2D,
        _make_vscroll_responsive,
        make_adaptive_diagram_image,
    )
except ImportError:
    CTK_AVAILABLE = False


class BracketCalculatorUI(
    EndBracketDesignMixin,
    RoundedBracketDesignMixin,
    ExistingDesignCheckMixin,
    BracketPagesMixin,
    ctk.CTkFrame if CTK_AVAILABLE else ttk.Frame,
):
    """Standalone bracket calculator with a modular calculation pipeline."""

    # ========================================================================
    # Block 0 - Standalone GUI construction and common widget helpers
    # ========================================================================

    PROFILE_TYPE_MAP = {
        "Angle, L2, L3 bars": 1,
        "角钢 (Angle, L2, L3 bars)": 1,
        "T-bars": 2,
        "T型钢 (T-bars)": 2,
        "Bulb bars": 3,
        "球扁钢 (Bulb bars)": 3,
        "Flat bars": 4,
        "扁钢 (Flat bars)": 4,
    }
    PROFILE_IMAGE_MAP = {
        "Angle, L2, L3 bars": "angle.png",
        "角钢 (Angle, L2, L3 bars)": "angle.png",
        "T-bars": "Tbar.png",
        "T型钢 (T-bars)": "Tbar.png",
        "Bulb bars": "Bulb.png",
        "球扁钢 (Bulb bars)": "Bulb.png",
        "Flat bars": "FB.png",
        "扁钢 (Flat bars)": "FB.png",
    }
    LOCATION_MAP = {
        "Other structure": "Other structure",
        "其他结构 (Other structure)": "Other structure",
        "Tank/cargo boundary, strength deck or shell": "Tank/cargo boundary, strength deck or shell",
        "液舱/货舱边界、强力甲板或外板 (Tank/cargo boundary, strength deck or shell)": "Tank/cargo boundary, strength deck or shell",
        "Specified deckhouse/superstructure": "Specified deckhouse/superstructure",
        "指定上层建筑/甲板室 (Specified deckhouse/superstructure)": "Specified deckhouse/superstructure",
    }
    EDGE_STIFFENER_MAP = {
        "Angle, L2, L3 bars": "Angle, L2, L3 bars",
        "角钢 (Angle, L2, L3 bars)": "Angle, L2, L3 bars",
        "T-bars": "T-bars",
        "T型钢 (T-bars)": "T-bars",
        "Bulb bars": "Bulb bars",
        "球扁钢 (Bulb bars)": "Bulb bars",
        "Flat bars": "Flat bars",
        "扁钢 (Flat bars)": "Flat bars",
    }
    BRACKET_EDGE_MAP = {
        "Auto-select minimum arrangement": "Auto-select minimum arrangement",
        "自动优选最小规范形式 (Auto-select)": "Auto-select minimum arrangement",
        "Unstiffened edge": "Unstiffened edge",
        "平边/无加强边缘 (Unstiffened edge)": "Unstiffened edge",
        "Welded edge stiffener": "Welded edge stiffener",
        "焊接加强筋 (Welded edge stiffener)": "Welded edge stiffener",
        "Flanged / bent edge": "Flanged / bent edge",
        "折边加强 (Flanged / bent edge)": "Flanged / bent edge",
    }
    TRIPPING_LOCATION_MAP = {
        "舱壁与舷侧 (Bulkheads and side)": "Bulkheads and side",
        "甲板与船底 (Deck and bottom)": "Deck and bottom",
        "Bulkheads and side": "Bulkheads and side",
        "Deck and bottom": "Deck and bottom",
    }
    TRIPPING_FLANGE_MAP = {
        "对称翼板 (Symmetrical flange)": "Symmetrical flange",
        "不对称翼板 (Unsymmetrical flange)": "Unsymmetrical flange",
        "Symmetrical flange": "Symmetrical flange",
        "Unsymmetrical flange": "Unsymmetrical flange",
    }

    def get_canonical_bracket_edge(self):
        val = self.bracket_edge_var.get()
        return self.BRACKET_EDGE_MAP.get(val, val)

    def __init__(self, master=None, **kwargs):
        kwargs.setdefault("fg_color", "transparent")
        super().__init__(master, **kwargs)

        self.type = SimpleNamespace(stiffener_type=3)
        self.hide_edge_flange_thickness = True
        self.images = {}
        self.input_vars = []
        self.output_vars = []

        self.stiffener_var = tk.StringVar(value="球扁钢 (Bulb bars)")
        self.edge_stiffener_var = tk.StringVar(value="扁钢 (Flat bars)")
        self.bracket_edge_var = tk.StringVar(
            value="自动优选最小规范形式 (Auto-select)"
        )
        self.z_source_var = tk.StringVar(value="actual")
        self.end_bracket_location_var = tk.StringVar(
            value="其他结构 (Other structure)"
        )
        self.smaller_stiffener_to_primary_var = tk.BooleanVar(value=False)
        self.apply_compression_buckling_var = tk.BooleanVar(value=True)
        self.same_material_var = tk.BooleanVar(value=True)

        self.create_components()
        self.TypeofstiffenersButtonGroupSelectionChanged()
        self.TypeofedgestiffenersButtonGroupSelectionChanged()
        self.BracketFreeEdgeSelectionChanged()
        self.SectionModulusSourceChanged()
        self.CompressionAssumptionChanged()
        self.MaterialModeChanged()

    def get_val(self, entry):
        """Read a number from the StringVar bound to an input widget."""
        try:
            return float(entry.value_var.get())
        except (TypeError, ValueError):
            return 0.0

    def set_val(self, entry, value):
        """Update a widget through its StringVar without changing widget state."""
        if value == "":
            text = ""
        elif isinstance(value, float):
            text = f"{value:.4f}".rstrip("0").rstrip(".")
        else:
            text = str(value)
        entry.value_var.set(text)

    def set_visible(self, widget, visible):
        if visible:
            widget.grid()
        else:
            widget.grid_remove()

    def _entry(self, parent, row, column, readonly=False, width=10):
        value_var = tk.StringVar()
        state = "readonly" if readonly else "normal"
        if CTK_AVAILABLE:
            entry = CTkEntryAdapter(
                parent,
                width=width,
                justify="center",
                state=state,
                textvariable=value_var,
            )
        else:
            entry = ttk.Entry(
                parent,
                width=width,
                justify="center",
                state=state,
                textvariable=value_var,
            )
        entry.value_var = value_var
        if readonly:
            self.output_vars.append(value_var)
        else:
            self.input_vars.append(value_var)
        entry.grid(row=row, column=column, padx=5, pady=4, sticky="ew")
        return entry

    def _label(self, parent, text="", **kwargs):
        if CTK_AVAILABLE:
            return CTkLabelAdapter(parent, text=text, **kwargs)
        else:
            return ttk.Label(parent, text=text, **kwargs)

    def _label_entry(
        self, parent, text, row, column, readonly=False, width=10
    ):
        label = self._label(parent, text=text)
        label.grid(row=row, column=column, padx=(8, 2), pady=4, sticky="e")
        entry = self._entry(
            parent,
            row,
            column + 1,
            readonly=readonly,
            width=width,
        )
        return label, entry

    def select_tab(self, index):
        self._active_tab_index = index
        for tab in (self.minimum_design_tab, self.compliance_check_tab, self.tripping_bracket_tab):
            tab.grid_remove()
        tab_headers = {
            0: (
                "📐 非连续骨材端部肘板设计 (End Bracket Design for Non-Continuous Stiffeners)",
                "规范依据: DNV-RU-SHIP Pt.3 Ch.6 Sec.3  |  计算所需肘板净/毛厚度、臂长及边缘加强尺寸",
            ),
            1: (
                "🛡️ 现有肘板设计合规校核 (Existing Scantling Compliance Check)",
                "规范依据: DNV-RU-SHIP Pt.3 Ch.6 Sec.3  |  校核现有肘板板厚、有效臂长与边缘加强筋刚度",
            ),
            2: (
                "📐 防倾肘板设计与校核 (Tripping Brackets Design & Assessment)",
                "规范依据: DNV-RU-SHIP Pt.3 Ch.6 Sec.3 [4 & 5]  |  计算防倾肘板板厚、自由边加强与对侧支撑要求",
            ),
        }
        if hasattr(self, "header_title_lbl") and index in tab_headers:
            t_txt, s_txt = tab_headers[index]
            self.header_title_lbl.configure(text=t_txt)
            self.header_sub_lbl.configure(text=s_txt)
        if index == 0:
            self.minimum_design_tab.grid(row=1, column=0, sticky="nsew")
        elif index == 1:
            self.compliance_check_tab.grid(row=1, column=0, sticky="nsew")
        elif index == 2:
            self.tripping_bracket_tab.grid(row=1, column=0, sticky="nsew")

    def calculate_active_tab(self):
        idx = getattr(self, "_active_tab_index", 0)
        if idx == 1:
            return self.check_existing_design()
        if idx == 2:
            return self.CalculateTrippingBracketButtonPushed()
        return self.CalculateButtonPushed()

    def sync_global_params(self, params: dict) -> None:
        """标准 IShipCalcModule 接口：同步全局规范船长 L"""
        if not isinstance(params, dict):
            return
        if "L" in params and params.get("L") is not None:
            l_val = params.get("L")
            for attr in ("ruleLengthEditField", "checkRuleLength", "trippingRuleLengthEditField"):
                field = getattr(self, attr, None)
                if field is not None and not hasattr(self.winfo_toplevel(), "l_var"):
                    try:
                        self.set_val(field, l_val)
                    except Exception:
                        pass

    def create_components(self):
        self._active_tab_index = 0
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)

        if CTK_AVAILABLE:
            header_frame = ctk.CTkFrame(
                self,
                corner_radius=10,
                fg_color=("#ffffff", "#21252b"),
                border_width=1,
                border_color=("#e2e8f0", "#2d3748"),
            )
            header_frame.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 4))
            header_frame.columnconfigure(0, weight=1)

            title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
            title_box.grid(row=0, column=0, sticky="w", padx=15, pady=8)

            self.header_title_lbl = ctk.CTkLabel(
                title_box,
                text="📐 非连续骨材端部肘板设计 (End Bracket Design for Non-Continuous Stiffeners)",
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            )
            self.header_title_lbl.pack(anchor="w")

            self.header_sub_lbl = ctk.CTkLabel(
                title_box,
                text="规范依据: DNV-RU-SHIP Pt.3 Ch.6 Sec.3  |  计算所需肘板净/毛厚度、臂长及边缘加强尺寸",
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
                text_color=("gray40", "gray70"),
            )
            self.header_sub_lbl.pack(anchor="w")

            btn_box = ctk.CTkFrame(header_frame, fg_color="transparent")
            btn_box.grid(row=0, column=1, sticky="e", padx=15, pady=8)

            self.CalculateButton = ctk.CTkButton(
                btn_box,
                text="⚡ 执行计算",
                width=115,
                height=34,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
                fg_color="#2FA572",
                hover_color="#207a52",
                command=self.calculate_active_tab,
            )
            self.CalculateButton.pack(side=tk.LEFT, padx=4)

            self.minimum_design_tab = ctk.CTkScrollableFrame(self, orientation="vertical", fg_color="transparent")
            self.compliance_check_tab = ctk.CTkScrollableFrame(self, orientation="vertical", fg_color="transparent")
            self.tripping_bracket_tab = ctk.CTkScrollableFrame(self, orientation="vertical", fg_color="transparent")

            # 绑定全宽自适应与弹性拉伸 (与全应用其它专业模块规范架构保持严格一致)
            _make_vscroll_responsive(self.minimum_design_tab, min_width=920)
            _make_vscroll_responsive(self.compliance_check_tab, min_width=920)
            _make_vscroll_responsive(self.tripping_bracket_tab, min_width=920)

            self.minimum_design_tab.content_frame = self.minimum_design_tab
            self.compliance_check_tab.content_frame = self.compliance_check_tab
            self.tripping_bracket_tab.content_frame = self.tripping_bracket_tab

            content_wrap = ctk.CTkFrame(self.minimum_design_tab, fg_color="transparent")
            content_wrap.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
            content_wrap.columnconfigure(0, weight=1, uniform="col")
            content_wrap.columnconfigure(1, weight=1, uniform="col")
            content_wrap.rowconfigure(0, weight=1)

            left = ctk.CTkFrame(content_wrap, fg_color="transparent")
            right = ctk.CTkFrame(content_wrap, fg_color="transparent")
            left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
            right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
            left.columnconfigure(0, weight=1)
            right.columnconfigure(0, weight=1)
        else:
            header_frame = ttk.Frame(self, padding=6)
            header_frame.grid(row=0, column=0, sticky="ew")
            header_frame.columnconfigure(0, weight=1)
            self.CalculateButton = ttk.Button(
                header_frame,
                text="执行计算",
                command=self.calculate_active_tab,
            )
            self.CalculateButton.grid(row=0, column=1, sticky="e")

            self.minimum_design_tab = ttk.Frame(self)
            self.compliance_check_tab = ttk.Frame(self)
            self.tripping_bracket_tab = ttk.Frame(self)
            self.minimum_design_tab.columnconfigure(0, weight=3)
            self.minimum_design_tab.columnconfigure(1, weight=2)
            self.minimum_design_tab.rowconfigure(0, weight=1)

            left = ttk.Frame(self.minimum_design_tab, padding=10)
            right = ttk.Frame(self.minimum_design_tab, padding=10)
            left.grid(row=0, column=0, sticky="nsew")
            right.grid(row=0, column=1, sticky="nsew")
            left.columnconfigure(0, weight=1)
            right.columnconfigure(0, weight=1)

        self.minimum_design_tab.grid(row=1, column=0, sticky="nsew")

        # ----------------- 卡片 1: 船体与构件位置 -----------------
        if CTK_AVAILABLE:
            design_card = CTkCard(left, text="船体与构件位置 (Ship & Structural Location)")
            design_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
            design_basis = design_card.body
        else:
            design_basis = ttk.LabelFrame(
                left,
                text="船体与构件位置 (Ship & Structural Location)",
                padding=8,
            )
            design_basis.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        design_basis.columnconfigure(1, weight=1)
        self._label(design_basis, text="规范船长 L [m] =").grid(
            row=0, column=0, padx=(4, 2), pady=4, sticky="e"
        )
        self.ruleLengthEditField = self._entry(
            design_basis,
            row=0,
            column=1,
            width=12,
            readonly=True,
        )
        if hasattr(self.winfo_toplevel(), 'l_var'):
            self.ruleLengthEditField.value_var = self.winfo_toplevel().l_var
            self.ruleLengthEditField.configure(textvariable=self.ruleLengthEditField.value_var)
        else:
            self.set_val(self.ruleLengthEditField, 200.0)
        self._label(design_basis, text="端部肘板所在结构位置 =").grid(
            row=1, column=0, padx=(4, 2), pady=4, sticky="e"
        )
        if CTK_AVAILABLE:
            self.endBracketLocationCombo = CTkComboBoxAdapter(
                design_basis,
                textvariable=self.end_bracket_location_var,
                values=(
                    "其他结构 (Other structure)",
                    "液舱/货舱边界、强力甲板或外板 (Tank/cargo boundary, strength deck or shell)",
                    "指定上层建筑/甲板室 (Specified deckhouse/superstructure)",
                ),
                width=300,
            )
        else:
            self.endBracketLocationCombo = ttk.Combobox(
                design_basis,
                textvariable=self.end_bracket_location_var,
                values=(
                    "其他结构 (Other structure)",
                    "液舱/货舱边界、强力甲板或外板 (Tank/cargo boundary, strength deck or shell)",
                    "指定上层建筑/甲板室 (Specified deckhouse/superstructure)",
                ),
                state="readonly",
                width=34,
            )
        self.endBracketLocationCombo.grid(
            row=1,
            column=1,
            columnspan=3,
            padx=5,
            pady=4,
            sticky="ew",
        )
        if CTK_AVAILABLE:
            CTkCheckBoxAdapter(
                design_basis,
                text="较小骨材连接至主支撑构件 (PSM) 或舱壁",
                variable=self.smaller_stiffener_to_primary_var,
            ).grid(
                row=2,
                column=0,
                columnspan=4,
                sticky="w",
                padx=4,
                pady=(4, 0),
            )
            CTkCheckBoxAdapter(
                design_basis,
                text="考虑受压屈曲校核",
                variable=self.apply_compression_buckling_var,
                command=self.CompressionAssumptionChanged,
            ).grid(
                row=3,
                column=0,
                columnspan=4,
                sticky="w",
                padx=4,
                pady=(4, 0),
            )
            self.compressionAssumptionLabel = CTkLabelAdapter(
                design_basis,
                text="",
                justify="left",
                wraplength=520,
            )
        else:
            ttk.Checkbutton(
                design_basis,
                text="较小骨材连接至主支撑构件 (PSM) 或舱壁",
                variable=self.smaller_stiffener_to_primary_var,
            ).grid(
                row=2,
                column=0,
                columnspan=4,
                sticky="w",
                padx=4,
                pady=(4, 0),
            )
            ttk.Checkbutton(
                design_basis,
                text="考虑受压屈曲校核",
                variable=self.apply_compression_buckling_var,
                command=self.CompressionAssumptionChanged,
            ).grid(
                row=3,
                column=0,
                columnspan=4,
                sticky="w",
                padx=4,
                pady=(4, 0),
            )
            self.compressionAssumptionLabel = ttk.Label(
                design_basis,
                text="",
                justify="left",
                wraplength=520,
            )
        self.compressionAssumptionLabel.grid(
            row=4,
            column=0,
            columnspan=4,
            sticky="w",
            padx=(24, 4),
            pady=(2, 0),
        )

        # ----------------- 卡片 2: 材料屈服极限 -----------------
        if CTK_AVAILABLE:
            mat_card = CTkCard(left, text="材料屈服极限 (Material Yield Strengths)")
            mat_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
            material_frame = mat_card.body
        else:
            material_frame = ttk.LabelFrame(
                left,
                text="材料屈服极限 (Material Yield Strengths)",
                padding=8,
            )
            material_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for column in range(6):
            material_frame.columnconfigure(column, weight=1)

        if CTK_AVAILABLE:
            CTkCheckBoxAdapter(
                material_frame,
                text="骨材、肘板及折边加强筋采用相同材料",
                variable=self.same_material_var,
                command=self.MaterialModeChanged,
            ).grid(
                row=0, column=0, columnspan=6, sticky="w", padx=4, pady=(0, 4)
            )
        else:
            ttk.Checkbutton(
                material_frame,
                text="骨材、肘板及折边加强筋采用相同材料",
                variable=self.same_material_var,
                command=self.MaterialModeChanged,
            ).grid(
                row=0, column=0, columnspan=6, sticky="w", padx=4, pady=(0, 4)
            )

        self.commonReHLabel = self._label(
            material_frame, text="统一屈服极限 ReH [N/mm²] ="
        )
        self.commonReHLabel.grid(row=1, column=0, sticky="e", padx=(4, 2))
        if CTK_AVAILABLE:
            self.commonReHCombo = CTkComboBoxAdapter(
                material_frame,
                values=("235", "315", "355", "390", "460"),
                width=85,
            )
        else:
            self.commonReHCombo = ttk.Combobox(
                material_frame,
                values=("235", "315", "355", "390", "460"),
                state="readonly",
                width=9,
            )
        self.commonReHCombo.set("235")
        self.commonReHCombo.grid(row=1, column=1, sticky="ew", padx=5)

        material_specs = (
            ("骨材 ReH [N/mm²] =", "stiffenerReHLabel", "stiffenerReHCombo"),
            ("肘板 ReH [N/mm²] =", "bracketReHLabel", "bracketReHCombo"),
            ("折边 ReH [N/mm²] =", "edgeReHLabel", "edgeReHCombo"),
        )
        for column, (text, label_name, combo_name) in enumerate(material_specs):
            label = self._label(material_frame, text=text)
            if CTK_AVAILABLE:
                combo = CTkComboBoxAdapter(
                    material_frame,
                    values=("235", "315", "355", "390", "460"),
                    width=85,
                )
            else:
                combo = ttk.Combobox(
                    material_frame,
                    values=("235", "315", "355", "390", "460"),
                    state="readonly",
                    width=9,
                )
            combo.set("235")
            label.grid(row=2, column=2 * column, sticky="e", padx=(4, 2))
            combo.grid(row=2, column=2 * column + 1, sticky="ew", padx=5)
            setattr(self, label_name, label)
            setattr(self, combo_name, combo)

        # ----------------- 卡片 3: 连接骨材参数输入 -----------------
        if CTK_AVAILABLE:
            stiff_card = CTkCard(left, text="连接骨材参数输入 (Stiffener Input)")
            stiff_card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
            stiffener_frame = stiff_card.body
            stiffener_content = ctk.CTkFrame(stiffener_frame, fg_color="transparent")
        else:
            stiffener_frame = ttk.LabelFrame(
                left, text="连接骨材参数输入 (Stiffener Input)", padding=8
            )
            stiffener_frame.grid(
                row=2, column=0, sticky="ew", pady=(0, 8)
            )
            stiffener_content = ttk.Frame(stiffener_frame)
        stiffener_frame.columnconfigure(0, weight=1)

        stiffener_content.grid(row=0, column=0, sticky="nsew")
        stiffener_content.columnconfigure(0, weight=1)
        stiffener_content.columnconfigure(1, weight=0)

        self.z_source_var = tk.StringVar(value="actual")
        if CTK_AVAILABLE:
            self.z_source_check = CTkCheckBoxAdapter(
                stiffener_content,
                text="直接输入所需剖面模数 Zreq（用于确定肘板尺寸）",
                command=self.SectionModulusSourceChanged,
                variable=self.z_source_var,
                onvalue="required",
                offvalue="actual",
            )
        else:
            self.z_source_check = ttk.Checkbutton(
                stiffener_content,
                text="直接输入所需剖面模数 Zreq（用于确定肘板尺寸）",
                command=self.SectionModulusSourceChanged,
                variable=self.z_source_var,
                onvalue="required",
                offvalue="actual",
            )
        self.z_source_check.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        if CTK_AVAILABLE:
            self.actual_z_frame = ctk.CTkFrame(stiffener_content, fg_color="transparent")
            self.required_z_frame = ctk.CTkFrame(stiffener_content, fg_color="transparent")
            stiffener_controls = ctk.CTkFrame(self.actual_z_frame, fg_color="transparent")
        else:
            self.actual_z_frame = ttk.Frame(stiffener_content)
            self.required_z_frame = ttk.Frame(stiffener_content)
            stiffener_controls = ttk.Frame(self.actual_z_frame)

        self.actual_z_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.actual_z_frame.columnconfigure(0, weight=1)
        self.actual_z_frame.columnconfigure(1, weight=0)

        self.required_z_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.required_z_frame.columnconfigure(1, weight=1)
        self.required_z_frame.grid_remove()

        stiffener_controls.grid(
            row=0, column=0, sticky="nw", padx=(0, 8)
        )
        stiffener_controls.columnconfigure(1, weight=1)

        self._label(stiffener_controls, text="骨材截面类型 =").grid(
            row=0, column=0, padx=(8, 4), pady=4, sticky="e"
        )
        if CTK_AVAILABLE:
            self.stiffener_type_combo = CTkComboBoxAdapter(
                stiffener_controls,
                textvariable=self.stiffener_var,
                values=(
                    "球扁钢 (Bulb bars)",
                    "扁钢 (Flat bars)",
                    "角钢 (Angle, L2, L3 bars)",
                    "T型钢 (T-bars)",
                ),
                width=180,
            )
        else:
            self.stiffener_type_combo = ttk.Combobox(
                stiffener_controls,
                textvariable=self.stiffener_var,
                values=(
                    "球扁钢 (Bulb bars)",
                    "扁钢 (Flat bars)",
                    "角钢 (Angle, L2, L3 bars)",
                    "T型钢 (T-bars)",
                ),
                state="readonly",
                width=20,
            )
        self.stiffener_type_combo.grid(
            row=0, column=1, padx=5, pady=4, sticky="ew"
        )
        self.stiffener_type_combo.bind(
            "<<ComboboxSelected>>",
            self.TypeofstiffenersButtonGroupSelectionChanged,
        )

        if CTK_AVAILABLE:
            self.profile_image_box = ctk.CTkFrame(
                self.actual_z_frame,
                width=190,
                height=180,
                fg_color="transparent"
            )
            self.profile_image_label = ctk.CTkLabel(
                self.profile_image_box,
                text="",
                width=190,
                height=180,
            )
        else:
            self.profile_image_box = ttk.Frame(
                self.actual_z_frame,
                width=190,
                height=180,
            )
            self.profile_image_label = ttk.Label(
                self.profile_image_box,
                anchor="center",
            )
        self.profile_image_box.grid(
            row=0,
            column=1,
            padx=(8, 0),
            pady=0,
            sticky="ne",
        )
        self.profile_image_box.grid_propagate(False)
        if CTK_AVAILABLE:
            self.profile_image_label.place(
                relx=0.5, rely=0.0, anchor="n"
            )
        else:
            self.profile_image_label.place(
                relx=0.5, rely=0.0, anchor="n", width=190, height=180
            )

        if CTK_AVAILABLE:
            stiffener_dimensions = ctk.CTkFrame(stiffener_controls, fg_color="transparent")
            left_dimensions = ctk.CTkFrame(stiffener_dimensions, fg_color="transparent")
            right_dimensions = ctk.CTkFrame(stiffener_dimensions, fg_color="transparent")
        else:
            stiffener_dimensions = ttk.Frame(stiffener_controls)
            left_dimensions = ttk.Frame(stiffener_dimensions)
            right_dimensions = ttk.Frame(stiffener_dimensions)

        stiffener_dimensions.grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        left_dimensions.grid(row=0, column=0, sticky="nw")
        right_dimensions.grid(row=0, column=1, sticky="nw", padx=(12, 0))

        _, self.bEditField = self._label_entry(
            left_dimensions, "带板宽 b [mm] =", 0, 0, width=8
        )
        _, self.tpEditField = self._label_entry(
            right_dimensions, "带板厚 tp [mm] =", 0, 0, width=8
        )
        _, self.hwEditField = self._label_entry(
            left_dimensions, "腹板高 hw [mm] =", 1, 0, width=8
        )
        _, self.twEditField = self._label_entry(
            right_dimensions, "腹板厚 tw [mm] =", 1, 0, width=8
        )
        self.bfEditFieldLabel, self.bfEditField = self._label_entry(
            left_dimensions, "面板宽 bf [mm] =", 2, 0, width=8
        )
        self.tfEditFieldLabel, self.tfEditField = self._label_entry(
            right_dimensions, "面板厚 tf [mm] =", 2, 0, width=8
        )

        if CTK_AVAILABLE:
            z_result_row = ctk.CTkFrame(stiffener_dimensions, fg_color="transparent")
        else:
            z_result_row = ttk.Frame(stiffener_dimensions)
        z_result_row.grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )
        self.ZEditFieldLabel, self.ZEditField = self._label_entry(
            z_result_row,
            "计算所得净截面模数 Z =",
            0,
            0,
            readonly=True,
            width=8,
        )
        self._label(z_result_row, text="cm³").grid(
            row=0, column=2, sticky="w", padx=(8, 2)
        )

        self._label(self.required_z_frame, text="所需净模数 Zreq [cm³] =").grid(
            row=0, column=0, padx=(4, 2), sticky="e"
        )
        self.requiredZEditField = self._entry(
            self.required_z_frame,
            row=0,
            column=1,
            width=10,
        )
        self._label(self.required_z_frame, text="骨材高度 hstf [mm] =").grid(
            row=1, column=0, padx=(4, 2), pady=(4, 0), sticky="e"
        )
        self.requiredHstfEditField = self._entry(
            self.required_z_frame,
            row=1,
            column=1,
            width=10,
        )
        self._label(self.required_z_frame, text="净腹板厚 tw,net [mm] =").grid(
            row=2, column=0, padx=(4, 2), pady=(4, 0), sticky="e"
        )
        self.requiredTwEditField = self._entry(
            self.required_z_frame,
            row=2,
            column=1,
            width=10,
        )
        self.zCheckLabel = self._label(
            self.required_z_frame,
            text="采用规范直接输入参数；无需输入骨材完整截面尺寸。",
            foreground="#404040",
            wraplength=300,
            justify="left",
        )
        self.zCheckLabel.grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="w",
            padx=4,
            pady=(8, 0),
        )

        # ----------------- 卡片 4: 肘板自由边形式与边缘加强 -----------------
        if CTK_AVAILABLE:
            edge_card = CTkCard(
                left,
                text="肘板自由边形式与边缘加强 (Free-Edge & Stiffener)",
            )
            edge_card.grid(
                row=3, column=0, sticky="ew", pady=(0, 8)
            )
            edge_input = edge_card.body
        else:
            edge_input = ttk.LabelFrame(
                left,
                text="肘板自由边形式与边缘加强 (Free-Edge & Stiffener)",
                padding=8,
            )
            edge_input.grid(
                row=3, column=0, sticky="ew", pady=(0, 8)
            )
        self.end_connection_selector = EndBracketConnectionSelector(
            edge_input,
            allowed_codes=("c", "d"),
            image_size=(220, 150),
        )
        self.end_connection_selector.grid(
            row=0, column=0, columnspan=3, sticky="nsew", pady=(0, 6)
        )
        self.end_connection_selector.configure(text="") # Remove frame title since it's already in Free-edge
        
        self._label(edge_input, text="肘板自由边形式 =").grid(
            row=1, column=0, sticky="e", padx=(0, 5), pady=(0, 6)
        )
        if CTK_AVAILABLE:
            self.bracket_edge_combo = CTkComboBoxAdapter(
                edge_input,
                textvariable=self.bracket_edge_var,
                values=(
                    "自动优选最小规范形式 (Auto-select)",
                    "平边/无加强边缘 (Unstiffened edge)",
                    "焊接加强筋 (Welded edge stiffener)",
                    "折边加强 (Flanged / bent edge)",
                ),
                width=240,
            )
        else:
            self.bracket_edge_combo = ttk.Combobox(
                edge_input,
                textvariable=self.bracket_edge_var,
                values=(
                    "自动优选最小规范形式 (Auto-select)",
                    "平边/无加强边缘 (Unstiffened edge)",
                    "焊接加强筋 (Welded edge stiffener)",
                    "折边加强 (Flanged / bent edge)",
                ),
                state="readonly",
                width=24,
            )
        self.bracket_edge_combo.grid(
            row=1, column=1, columnspan=2, sticky="ew", pady=(0, 6)
        )
        self.bracket_edge_combo.bind(
            "<<ComboboxSelected>>",
            self.BracketFreeEdgeSelectionChanged,
        )

        self._label(edge_input, text="边缘加强截面类型 =").grid(
            row=2, column=0, sticky="e", padx=(0, 5), pady=4
        )
        if CTK_AVAILABLE:
            self.edge_type_combo = CTkComboBoxAdapter(
                edge_input,
                textvariable=self.edge_stiffener_var,
                values=(
                    "扁钢 (Flat bars)",
                    "球扁钢 (Bulb bars)",
                    "角钢 (Angle, L2, L3 bars)",
                    "T型钢 (T-bars)",
                ),
                width=220,
            )
        else:
            self.edge_type_combo = ttk.Combobox(
                edge_input,
                textvariable=self.edge_stiffener_var,
                values=(
                    "扁钢 (Flat bars)",
                    "球扁钢 (Bulb bars)",
                    "角钢 (Angle, L2, L3 bars)",
                    "T型钢 (T-bars)",
                ),
                state="readonly",
                width=22,
            )
        self.edge_type_combo.grid(
            row=2, column=1, columnspan=2, sticky="ew", pady=4
        )
        self.edge_type_combo.bind(
            "<<ComboboxSelected>>",
            self.TypeofedgestiffenersButtonGroupSelectionChanged,
        )

        self.CwEditFieldLabel, self.CwEditField = self._label_entry(
            edge_input, "Cw [-] =", 3, 0
        )
        self.CfEditFieldLabel, self.CfEditField = self._label_entry(
            edge_input, "Cf [-] =", 4, 0
        )
        
        # Hide Cw/Cf as requested
        self.CwEditFieldLabel.grid_remove()
        self.CwEditField.grid_remove()
        self.CfEditFieldLabel.grid_remove()
        self.CfEditField.grid_remove()

        if CTK_AVAILABLE:
            self.buckling_help_label = ctk.CTkLabel(
                edge_input,
                text="?",
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
                text_color="#1f538d",
                cursor="hand2"
            )
        else:
            style = ttk.Style()
            style.configure("HelpIcon.TLabel", foreground="blue", font=('Microsoft YaHei', 10, 'bold'))
            self.buckling_help_label = ttk.Label(edge_input, text="?", style="HelpIcon.TLabel", cursor="hand2")
        self.buckling_help_label.grid(row=2, column=3, padx=(4, 0))
        self.buckling_help_label.bind("<Enter>", self._show_buckling_tooltip)
        self.buckling_help_label.bind("<Leave>", self._hide_buckling_tooltip)
        self._buckling_tooltip_window = None

        # ----------------- 卡片 5: 规范要求尺寸 -----------------
        if CTK_AVAILABLE:
            bracket_res_card = CTkCard(
                right,
                text="非连续骨材端部肘板 — 规范要求尺寸 (End Bracket Requirements)",
            )
            bracket_res_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
            bracket_results = bracket_res_card.body
        else:
            bracket_results = ttk.LabelFrame(
                right,
                text="非连续骨材端部肘板 — 规范要求尺寸 (End Bracket Requirements)",
                padding=8,
            )
            bracket_results.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.tbtwEditFieldLabel, self.tbtwEditField = self._label_entry(
            bracket_results, "骨材腹板厚 tw [mm] =", 0, 0, readonly=True
        )
        self.lbktEditField_2Label, self.lbktEditField_2 = self._label_entry(
            bracket_results,
            "肘板比例屈曲系数 C [-] =",
            0,
            2,
            readonly=True,
        )
        self.set_visible(self.tbtwEditFieldLabel, False)
        self.set_visible(self.tbtwEditField, False)
        self.lbktEditField_2Label.grid(
            row=0, column=0, padx=(8, 2), pady=4, sticky="e"
        )
        self.lbktEditField_2.grid(
            row=0, column=1, padx=5, pady=4, sticky="ew"
        )
        self.tbEditFieldLabel, self.tbEditField = self._label_entry(
            bracket_results, "所需净板厚 tb [mm] =", 1, 0, readonly=True
        )
        self.lbktFormulaEditFieldLabel, self.lbktFormulaEditField = self._label_entry(
            bracket_results, "由模数导出臂长 lbkt,Z [mm] =", 1, 2, readonly=True
        )
        self.lbktMinimumEditFieldLabel, self.lbktMinimumEditField = self._label_entry(
            bracket_results, "连接形式最小臂长 lbkt,min [mm] =", 2, 0, readonly=True
        )
        self.lbktEditFieldLabel, self.lbktEditField = self._label_entry(
            bracket_results, "所需肘板臂长 lbkt [mm] =", 2, 2, readonly=True
        )

        # Keep the two candidate values available internally, but present only
        # their governing maximum in the main result panel.
        self.set_visible(self.lbktFormulaEditFieldLabel, False)
        self.set_visible(self.lbktFormulaEditField, False)
        self.set_visible(self.lbktMinimumEditFieldLabel, False)
        self.set_visible(self.lbktMinimumEditField, False)
        self.lbktEditFieldLabel.grid(
            row=2, column=0, padx=(8, 2), pady=4, sticky="e"
        )
        self.lbktEditField.grid(
            row=2, column=1, padx=5, pady=4, sticky="ew"
        )
        self.thicknessGoverningLabel = self._label(
            bracket_results,
            text="板厚控制准则：未计算",
        )
        self.thicknessGoverningLabel.grid(
            row=0,
            column=2,
            columnspan=2,
            pady=4,
            padx=10,
            sticky="w",
        )
        self.lbktGoverningLabel = self._label(
            bracket_results,
            text="尺寸控制准则：未计算",
        )
        self.lbktGoverningLabel.grid(
            row=1,
            column=2,
            columnspan=2,
            pady=4,
            padx=10,
            sticky="w",
        )
        self.psLabel_2 = self._label(
            bracket_results,
            text="自由边校核：未计算",
        )
        self.psLabel_2.grid(row=2, column=2, columnspan=2, pady=4, padx=10, sticky="w")

        # ----------------- 卡片 6: 肘板净厚度与毛厚度 -----------------
        if CTK_AVAILABLE:
            thick_card = CTkCard(
                right, text="肘板净厚度与毛厚度 (Net & Gross Thickness)"
            )
            thick_card.grid(row=1, column=0, sticky="ew", pady=8)
            thickness_frame = thick_card.body
        else:
            thickness_frame = ttk.LabelFrame(
                right, text="肘板净厚度与毛厚度 (Net & Gross Thickness)", padding=8
            )
            thickness_frame.grid(row=1, column=0, sticky="ew", pady=8)

        _, self.corrosionAdditionEditField = self._label_entry(
            thickness_frame,
            "肘板双面总腐蚀裕量 tc [mm] =",
            0,
            0,
        )
        _, self.thicknessReserveEditField = self._label_entry(
            thickness_frame, "附加设计储备裕量 [mm] =", 0, 2
        )
        _, self.grossThicknessEditField = self._label_entry(
            thickness_frame,
            "DNV 规范毛厚度 tgr [mm] =",
            1,
            0,
            readonly=True,
        )
        _, self.targetAsBuiltThicknessEditField = self._label_entry(
            thickness_frame,
            "最小要求完工厚度 [mm] =",
            1,
            2,
            readonly=True,
        )
        self.targetAsBuiltExplanationLabel = self._label(
            thickness_frame,
            text=(
                "输入 tc,total 为双面腐蚀裕量总和 (tc1 + tc2)。DNV 毛厚度 tgr = min(tnet + tc,total, "
                "1.25tnet)，向上修约至 0.5 mm。附加储备为工程自选裕量，不参与规范入级判定。"
            ),
            wraplength=480,
            justify="left",
        )
        self.targetAsBuiltExplanationLabel.grid(
            row=2, column=0, columnspan=4, sticky="w", padx=8, pady=(4, 0)
        )
        if CTK_AVAILABLE:
            ctk.CTkButton(
                thickness_frame,
                text="DNV 厚度定义说明...",
                width=160,
                height=30,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
                fg_color=("#1f538d", "#144870"),
                command=self.show_end_bracket_gross_formula,
            ).grid(
                row=3,
                column=0,
                columnspan=4,
                sticky="w",
                padx=8,
                pady=(6, 2),
            )
        else:
            ttk.Button(
                thickness_frame,
                text="DNV 厚度定义说明...",
                command=self.show_end_bracket_gross_formula,
            ).grid(
                row=3,
                column=0,
                columnspan=4,
                sticky="w",
                padx=8,
                pady=(6, 2),
            )

        # ----------------- 卡片 7: 边缘折边/加强筋尺寸 -----------------
        if CTK_AVAILABLE:
            edge_res_card = CTkCard(
                right, text="端部肘板边缘折边/加强筋尺寸 (Edge Stiffener Dimensions)"
            )
            edge_res_card.grid(row=2, column=0, sticky="ew", pady=8)
            edge_results = edge_res_card.body
        else:
            edge_results = ttk.LabelFrame(
                right, text="端部肘板边缘折边/加强筋尺寸 (Edge Stiffener Dimensions)", padding=8
            )
            edge_results.grid(row=2, column=0, sticky="ew", pady=8)
        
        self.edgeNotRequiredLabel = self._label(
            edge_results,
            text="本设计无需设置边缘加强。",
            foreground="#606060",
            justify="center",
        )
        self.edgeNotRequiredLabel.grid(row=0, column=0, columnspan=2, pady=10, sticky="ew")
        self.edgeNotRequiredLabel.grid_remove()  # Hidden by default
        
        self.hwendEditFieldLabel, self.hwendEditField = self._label_entry(
            edge_results,
            "最小净腹板高度 hw,net [mm] =",
            0,
            0,
            readonly=True,
        )
        self.edgeHwGoverningLabel = self._label(
            edge_results,
            text="腹板高度控制准则：未计算",
            wraplength=470,
            justify="left",
        )
        self.edgeHwGoverningLabel.grid(
            row=1,
            column=0,
            columnspan=4,
            sticky="w",
            padx=8,
            pady=(2, 4),
        )
        self.twendEditFieldLabel, self.twendEditField = self._label_entry(
            edge_results,
            "最小净腹板厚度 tw,net [mm] =",
            2,
            0,
            readonly=True,
        )
        self.edgeCorrosionAdditionLabel, self.edgeCorrosionAdditionEditField = (
            self._label_entry(
                edge_results,
                "折边/加强筋双面总腐蚀裕量 tc [mm] =",
                3,
                0,
            )
        )
        self.set_val(self.edgeCorrosionAdditionEditField, 0.0)
        self.hwGrossEndEditFieldLabel, self.hwGrossEndEditField = (
            self._label_entry(
                edge_results,
                "所需毛腹板高度 hw,gr [mm] =",
                4,
                0,
                readonly=True,
            )
        )
        self.twGrossEndEditFieldLabel, self.twGrossEndEditField = (
            self._label_entry(
                edge_results,
                "所需毛腹板厚度 tw,gr [mm] =",
                5,
                0,
                readonly=True,
            )
        )
        self.tfendEditFieldLabel, self.tfendEditField = self._label_entry(
            edge_results,
            "最小净面板厚度 tf,net [mm] =",
            6,
            0,
            readonly=True,
        )
        self.edgeGrossDimensionNote = self._label(
            edge_results,
            text=(
                "输入双面腐蚀裕量总和 tc,total = tc1 + tc2。腐蚀裕量仅加在厚度上；腹板高度不增加。"
            ),
            foreground="#404040",
        )
        self.edgeGrossDimensionNote.grid(
            row=7, column=0, columnspan=4, sticky="w", padx=8, pady=(4, 0)
        )

        # ----------------- 卡片 8: 定向肘板有效几何尺寸 -----------------
        if CTK_AVAILABLE:
            geom_card = CTkCard(
                right,
                text="规范图 4(c)/(d) 定向肘板有效几何尺寸 (Effective Directional Geometry)",
            )
            geom_card.grid(row=3, column=0, sticky="ew", pady=8)
            geometry_model = geom_card.body
        else:
            geometry_model = ttk.LabelFrame(
                right,
                text="规范图 4(c)/(d) 定向肘板有效几何尺寸 (Effective Directional Geometry)",
                padding=8,
            )
            geometry_model.grid(row=3, column=0, sticky="ew", pady=8)
        geometry_model.columnconfigure(1, weight=1)
        self._label(
            geometry_model,
            text="有效长/短臂长度比 q =",
        ).grid(row=0, column=0, padx=(8, 4), pady=4, sticky="e")
        self.stiffener_extension_factor_entry = self._entry(
            geometry_model,
            row=0,
            column=1,
            width=12,
        )
        self.set_val(self.stiffener_extension_factor_entry, 1.0)
        _, self.supportArmOutput = self._label_entry(
            geometry_model,
            "有效短边长度 x [mm] =",
            1,
            0,
            readonly=True,
        )
        _, self.stiffenerExtensionOutput = self._label_entry(
            geometry_model,
            "有效长边长度 y [mm] =",
            2,
            0,
            readonly=True,
        )
        self.directionalRuleNoteLabel = self._label(
            geometry_model,
            text=(
                "图 4(c)/(d) 有效受力三角形：x = lbkt - hstf；y = qx。q >= 1，当 q = 1 时两直角边相等。总规范连接臂长仍为 lbkt。"
            ),
            foreground="#404040",
            wraplength=620,
            justify="left",
        )
        self.directionalRuleNoteLabel.grid(row=3, column=0, columnspan=2, padx=8, sticky="w")

        # ----------------- 底部辅助操作按钮行 -----------------
        if CTK_AVAILABLE:
            action_buttons = ctk.CTkFrame(right, fg_color="transparent")
            action_buttons.grid(row=4, column=0, pady=12)
            self.OpenRoundedDesignButton = ctk.CTkButton(
                action_buttons,
                text="⚙️ 实际圆整工程设计 (Rounded Design)...",
                height=38,
                width=260,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
                fg_color=("#1f538d", "#144870"),
                command=self.OpenRoundedDesignButtonPushed,
            )
            self.OpenRoundedDesignButton.grid(
                row=0,
                column=0,
                padx=4,
            )
        else:
            action_buttons = ttk.Frame(right)
            action_buttons.grid(row=4, column=0, pady=12)
            self.OpenRoundedDesignButton = ttk.Button(
                action_buttons,
                text="实际圆整工程设计 (Rounded Design)...",
                command=self.OpenRoundedDesignButtonPushed,
            )
            self.OpenRoundedDesignButton.grid(
                row=0,
                column=0,
                padx=4,
                ipadx=16,
                ipady=6,
            )

        self.create_rounded_design_window()
        self.create_compliance_check_page()
        self.create_tripping_bracket_page()

    def load_selected_profile_image(self):
        profile_name = self.stiffener_var.get()
        img_name = self.PROFILE_IMAGE_MAP.get(profile_name, "Bulb.png")
        path = dnv_resource_path("bracket_calc", img_name)
        try:
            image = Image.open(path).convert("RGB")
            white_background = Image.new("RGB", image.size, "white")
            content_box = ImageChops.difference(
                image, white_background
            ).getbbox()
            if content_box:
                left, top, right, bottom = content_box
                padding = max(4, int(min(image.size) * 0.01))
                content_box = (
                    max(0, left - padding),
                    max(0, top - padding),
                    min(image.width, right + padding),
                    min(image.height, bottom + padding),
                )
                image = image.crop(content_box)
            self._profile_source_image = image
            self._render_profile_image()
        except OSError:
            self._profile_source_image = None
            self.profile_image_label.configure(
                image=None if CTK_AVAILABLE else "", text=f"Image unavailable: {path.name}"
            )

    def _render_profile_image(self):
        source = getattr(self, "_profile_source_image", None)
        if source is None or not hasattr(self, "profile_image_label"):
            return
        image = source.copy()
        image.thumbnail((180, 170), Image.Resampling.LANCZOS)
        if CTK_AVAILABLE:
            photo = make_adaptive_diagram_image(image, size=image.size)
            self.images["selected_profile"] = photo
            self.profile_image_label.configure(image=photo, text="")
        else:
            photo = ImageTk.PhotoImage(image, master=self)
            self.images["selected_profile"] = photo
            self.profile_image_label.configure(image=photo, text="")

    def TypeofstiffenersButtonGroupSelectionChanged(self, event=None):
        selected = self.stiffener_var.get()
        self.type.stiffener_type = self.PROFILE_TYPE_MAP.get(selected, 3)

        has_explicit_flange = self.type.stiffener_type in (1, 2)
        if not has_explicit_flange:
            self.bfEditField.configure(state="normal")
            self.tfEditField.configure(state="normal")
            self.set_val(self.bfEditField, "")
            self.set_val(self.tfEditField, "")
            self.bfEditField.configure(state="disabled")
            self.tfEditField.configure(state="disabled")
        else:
            self.bfEditField.configure(state="normal")
            self.tfEditField.configure(state="normal")

        self.load_selected_profile_image()

    def TypeofedgestiffenersButtonGroupSelectionChanged(self, event=None):
        selected = self.edge_stiffener_var.get()
        canonical = self.EDGE_STIFFENER_MAP.get(selected, selected)
        cw, cf = EDGE_PROFILE_COEFFICIENTS[canonical]
        self.set_val(self.CwEditField, cw)
        self.set_val(self.CfEditField, cf)

        self.hide_edge_flange_thickness = canonical in ("Bulb bars", "Flat bars")
        show_flange = cf != 0
        # self.set_visible(self.edgeBfOutEditField, show_flange)
        # self.set_visible(self.edgeBfOutLabel, show_flange)
        self.set_visible(self.tfendEditField, show_flange)
        self.set_visible(self.tfendEditFieldLabel, show_flange)

    def show_edge_slenderness_table(self):
        """Show DNV Pt.3 Ch.8 Sec.2 Table 2 and its applicability notes."""
        window = getattr(self, "_edge_table_window", None)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_force()
            return

        window = tk.Toplevel(self)
        self._edge_table_window = window
        window.title("DNV Table 2 — Slenderness coefficients")
        window.geometry("760x510")
        window.minsize(680, 470)
        window.transient(self)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(1, weight=1)

        ttk.Label(
            window,
            text=(
                "DNV-RU-SHIP Pt.3 Ch.8 Sec.2 [3.1.1], Table 2\n"
                "Net scantling slenderness coefficients for stiffeners"
            ),
            justify="left",
            padding=(14, 12, 14, 8),
        ).grid(row=0, column=0, sticky="w")

        content = ttk.Frame(window, padding=(14, 0, 14, 12))
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        table = ttk.Treeview(
            content,
            columns=("profile", "cw", "cf"),
            show="headings",
            height=4,
        )
        table.heading("profile", text="Type of profile")
        table.heading("cw", text="Cw")
        table.heading("cf", text="Cf")
        table.column("profile", width=330, anchor="w")
        table.column("cw", width=120, anchor="center")
        table.column("cf", width=120, anchor="center")
        for row in (
            ("Angle, L2 and L3 bars", "75", "12 ²"),
            ("T-bars", "75", "12 ²"),
            ("Bulb bars", "45", "—"),
            ("Flat bars", "22 ³ ⁴", "—"),
        ):
            table.insert("", "end", values=row)
        table.grid(row=0, column=0, sticky="ew")

        notes = (
            "1) The coefficients may be exceeded when strength is documented "
            "by non-linear FEA in accordance with DNV-CG-0128 Sec.6.\n\n"
            "2) Cf = 22 for non-continuous straight flanges with end bracket.\n\n"
            "3) Cw = 26 for laterally loaded flat-bar stiffeners that do not "
            "take part in hull-girder bending.\n\n"
            "4) Cw = 30 for flat-bar stiffeners on tight floors when the "
            "stiffeners are inside a ballast tank and double-bottom girders "
            "are arranged at every third longitudinal spacing.\n\n"
            "The displayed defaults are reset when the profile type changes. "
            "If a footnote applies, close this window and enter the permitted "
            "coefficient directly in the Cw or Cf field."
        )
        ttk.Label(
            content,
            text=notes,
            justify="left",
            wraplength=700,
        ).grid(row=1, column=0, sticky="nw", pady=(14, 0))

        ttk.Button(
            content,
            text="Close",
            command=window.withdraw,
        ).grid(row=2, column=0, sticky="e", pady=(14, 0))

        window.protocol("WM_DELETE_WINDOW", window.withdraw)

    def BracketFreeEdgeSelectionChanged(self, event=None):
        """Enable edge-profile controls only for a welded edge stiffener."""
        edge_mode = self.get_canonical_bracket_edge()
        uses_welded_edge_stiffener = edge_mode in (
            "Auto-select minimum arrangement",
            "Welded edge stiffener",
        )
        self.edge_type_combo.configure(
            state="readonly" if uses_welded_edge_stiffener else "disabled"
        )

        # Table 2 supplies defaults, while applicable footnotes may permit the
        # user to enter a different coefficient.
        coefficient_state = (
            "normal" if uses_welded_edge_stiffener else "disabled"
        )
        self.CwEditField.configure(state=coefficient_state)
        self.CfEditField.configure(state=coefficient_state)
        if not uses_welded_edge_stiffener:
            self.edgeBfOutEditField.configure(state="disabled")
        elif self.get_val(self.CfEditField) > 0:
            self.edgeBfOutEditField.configure(state="normal")

    def CompressionAssumptionChanged(self):
        """Explain whether the conditional DNV buckling rule is applied."""
        if self.apply_compression_buckling_var.get():
            self.compressionAssumptionLabel.configure(
                text=(
                    "已假定为受压状态；计入 DNV 规范肘板受压屈曲板厚要求。"
                ),
                foreground="#404040",
            )
        else:
            self.compressionAssumptionLabel.configure(
                text=(
                    "警告：已排除屈曲板厚要求。仅在结构分析确认肘板不受压应力时方可禁用此项。"
                ),
                foreground="#b00020",
            )

    def MaterialModeChanged(self):
        """Switch between one common steel grade and three material grades."""
        uses_same_material = self.same_material_var.get()
        self.set_visible(self.commonReHLabel, uses_same_material)
        self.set_visible(self.commonReHCombo, uses_same_material)
        for widget in (
            self.stiffenerReHLabel,
            self.stiffenerReHCombo,
            self.bracketReHLabel,
            self.bracketReHCombo,
            self.edgeReHLabel,
            self.edgeReHCombo,
        ):
            self.set_visible(widget, not uses_same_material)

    def SectionModulusSourceChanged(self, event=None):
        """Switch between required Z input and preliminary actual Z use."""
        uses_required = self.z_source_var.get() == "required"
        
        if uses_required:
            self.actual_z_frame.grid_remove()
            self.required_z_frame.grid()
        else:
            self.required_z_frame.grid_remove()
            self.actual_z_frame.grid()
            self.TypeofstiffenersButtonGroupSelectionChanged()
    # ========================================================================
    # Block 1 - Read and validate GUI input
    # ========================================================================

    def read_stiffener_input(self):
        return StiffenerInput(
            profile_type=self.type.stiffener_type,
            tp=self.get_val(self.tpEditField),
            b=self.get_val(self.bEditField),
            hw_input=self.get_val(self.hwEditField),
            tw_input=self.get_val(self.twEditField),
            bf_input=self.get_val(self.bfEditField),
            tf_input=self.get_val(self.tfEditField),
        )

    def read_material_input(self):
        if self.same_material_var.get():
            common_reh = float(self.commonReHCombo.get())
            return MaterialInput(common_reh, common_reh, common_reh)
        return MaterialInput(
            stiffener_reh=float(self.stiffenerReHCombo.get()),
            bracket_reh=float(self.bracketReHCombo.get()),
            edge_reh=float(self.edgeReHCombo.get()),
        )

    # ========================================================================
    # Block 2 - Convert the selected profile into an equivalent section
    # ========================================================================

    def equivalent_profile_dimensions(self, data):
        return convert_profile_dimensions(data)

    # ========================================================================
    # Block 3 - Calculate A, neutral axis, Iy and Z
    # ========================================================================

    def calculate_section_properties(self, data):
        # Direct Zreq mode intentionally does not require a complete profile.
        # Return an empty section instead of trying to convert disabled,
        # blank profile fields into a preliminary Zactual.
        if self.z_source_var.get() == "required":
            return empty_section_properties()
        return calculate_net_section_properties(data)

    # ========================================================================
    # Block 4 - Generate Figure 4(c)/(d) directional bracket geometry
    # ========================================================================

    def design_stiffener_height(self, data, section):
        if self.z_source_var.get() == "required":
            hstf = self.get_val(self.requiredHstfEditField)
            if hstf <= 0:
                raise ValueError("Stiffener height hstf must be positive.")
            return hstf

        return stiffener_height(data)

    def design_stiffener_web_thickness(self, section):
        if self.z_source_var.get() == "required":
            tw = self.get_val(self.requiredTwEditField)
            if tw <= 0:
                raise ValueError(
                    "Net stiffener web thickness tw must be positive."
                )
            return tw
        return section.tw

    def get_bracket_geometry(self, data, section, lbkt):
        return bracket_geometry(
            lbkt=lbkt,
            hstf=self.design_stiffener_height(data, section),
            extension_factor=self.get_val(
                self.stiffener_extension_factor_entry
            ),
        )

    # ========================================================================
    # Block 5 - Select DNV coefficients and calculate tb, lbkt and d
    # ========================================================================

    def select_bracket_coefficients(
        self,
        geometry,
        has_edge_reinforcement,
    ):
        return bracket_coefficients(geometry, has_edge_reinforcement)

    def minimum_end_bracket_arm(self, data, section):
        connection_type = self.end_connection_selector.get_connection_type()
        stiffener_height = self.design_stiffener_height(data, section)
        return minimum_connection_arm(
            hstf=stiffener_height,
            connection_type=connection_type,
            smaller_to_primary=self.smaller_stiffener_to_primary_var.get(),
        )

    def minimum_end_bracket_location_thickness(self):
        """Return Ch.6 Sec.3 Table 2 minimum net thickness in mm."""
        rule_length = self.get_val(self.ruleLengthEditField)
        raw_loc = self.end_bracket_location_var.get()
        loc = self.LOCATION_MAP.get(raw_loc, raw_loc)
        return minimum_location_thickness(
            rule_length,
            loc,
        )

    def section_modulus_for_bracket(self, section):
        """Return Z used by the bracket rule and validate the selected source."""
        if self.z_source_var.get() == "required":
            required_z = self.get_val(self.requiredZEditField)
            if required_z <= 0:
                raise ValueError(
                    "Required section modulus Zreq must be positive."
                )
            return required_z

        if section.section_modulus <= 0:
            raise ValueError(
                "The calculated actual section modulus Z must be positive."
            )
        return section.section_modulus

    def display_numerical_results(self, section, bracket, geometry, edge):
        self.set_val(self.ZEditField, section.section_modulus)
        self.set_val(self.supportArmOutput, geometry.support_arm)
        self.set_val(
            self.stiffenerExtensionOutput,
            geometry.stiffener_extension,
        )
        if self.z_source_var.get() == "required":
            required_z = self.get_val(self.requiredZEditField)
            self.zCheckLabel.configure(
                text=(
                    f"采用输入值 Zreq = {required_z:g} cm³；"
                    "未输入骨材截面尺寸时不进行实际截面模数校核。"
                ),
                foreground="#404040",
            )
        else:
            self.zCheckLabel.configure(
                text="采用计算所得实际截面模数 Z 进行初步尺寸估算。",
                foreground="#404040",
            )
        self.set_val(self.tbtwEditField, section.tw)
        self.set_val(
            self.lbktEditField_2,
            bracket.slenderness_coefficient,
        )
        self.set_val(self.tbEditField, bracket.tb)
        self.set_val(self.grossThicknessEditField, bracket.gross_thickness)
        voluntary_reserve = max(
            0.0, self.get_val(self.thicknessReserveEditField)
        )
        target_as_built = bracket.gross_thickness + voluntary_reserve
        self.set_val(
            self.targetAsBuiltThicknessEditField,
            target_as_built,
        )
        self.targetAsBuiltExplanationLabel.configure(
            text=(
                f"最小完工厚度要求 = DNV 规范毛厚度 "
                f"{bracket.gross_thickness:.2f} + 附加设计储备 "
                f"{voluntary_reserve:.2f} = {target_as_built:.2f} mm。"
            )
        )
        self.set_val(self.lbktFormulaEditField, bracket.formula_lbkt)
        self.set_val(self.lbktMinimumEditField, bracket.minimum_size_lbkt)
        self.set_val(self.lbktEditField, bracket.lbkt)
        self.thicknessGoverningLabel.configure(
            text=(
                f"板厚控制准则: {bracket.thickness_governing}"
            )
        )
        if bracket.formula_lbkt > bracket.minimum_size_lbkt + 1e-6:
            governing_text = "截面模数公式 (section-modulus formula)"
        elif bracket.minimum_size_lbkt > bracket.formula_lbkt + 1e-6:
            governing_text = "连接形式最小尺寸 (connection minimum)"
        else:
            governing_text = "两项要求同时控制 (both requirements)"
        self.lbktGoverningLabel.configure(
            text=f"臂长控制准则: {governing_text}"
        )

        self.set_val(self.hwendEditField, edge.hw_end)
        self.edgeHwGoverningLabel.configure(
            text=(
                f"腹板高度要求: 由模数 Z 算得 = {edge.hw_from_z:.2f} mm; "
                f"由自由边臂长 lb 算得 = {edge.hw_from_free_edge:.2f} mm. "
                f"控制准则: {edge.hw_governing}."
            )
        )
        self.set_val(self.twendEditField, edge.tw_end)
        self.set_val(self.tfendEditField, edge.tf_end)
        edge_tc = self.get_val(self.edgeCorrosionAdditionEditField)
        if edge_tc < 0:
            edge_tc = 0.0
        self.set_val(self.hwGrossEndEditField, edge.hw_end)
        self.set_val(self.twGrossEndEditField, edge.tw_end + edge_tc)

    def clear_rounded_design_results(self):
        """Clear adopted outputs after a failed or incomplete calculation."""
        for entry in (
            self.roundedLbktOutput,
            self.roundedTbOutput,
            self.roundedSupportArmOutput,
            self.roundedExtensionOutput,
            self.roundedLbOutput,
            self.roundedDbOutput,
            self.roundedGrossTbOutput,
            self.roundedCOutput,
            self.roundedEdgeHwOutput,
            self.roundedEdgeTwOutput,
        ):
            self.set_val(entry, "")
        self.roundedIterationsLabel.configure(text="")

    def display_rounded_design_results(self, rounded):
        """Write the verified rounded adopted dimensions to their tab."""
        self.set_val(self.roundedLbktOutput, rounded.lbkt)
        self.set_val(
            self.roundedSupportArmOutput,
            rounded.support_arm,
        )
        self.set_val(
            self.roundedExtensionOutput,
            rounded.stiffener_extension,
        )
        self.set_val(self.roundedLbOutput, rounded.lb)
        self.set_val(self.roundedDbOutput, rounded.db)
        self.set_val(self.roundedCOutput, rounded.coefficient_c)
        self.set_val(
            self.roundedTbOutput,
            rounded.adopted_net_thickness,
        )
        self.set_val(
            self.roundedGrossTbOutput,
            rounded.adopted_gross_thickness,
        )
        self.set_val(
            self.roundedEdgeHwOutput,
            rounded.edge_hw_net if rounded.edge_hw_net > 0 else "",
        )
        self.set_val(
            self.roundedEdgeTwOutput,
            rounded.edge_tw_net if rounded.edge_tw_net > 0 else "",
        )
        self.roundedStatusLabel.configure(
            text=(
                "Overall rounded-design result: PASS\n"
                + rounded.check_summary
            ),
            foreground="#167a2e",
        )
        self.roundedIterationsLabel.configure(
            text=(
                f"Rounded dimensions stabilized after "
                f"{rounded.iterations} iteration(s). All calculations use "
                "the rounded physical dimensions and unrounded coefficients."
            )
        )

    # ========================================================================
    # Block 8 - Show/hide edge-stiffener output according to the result
    # ========================================================================

    def set_edge_result_visibility(self, edge, bracket):
        widgets = (
            self.hwendEditField,
            self.hwendEditFieldLabel,
            self.edgeHwGoverningLabel,
            self.twendEditField,
            self.twendEditFieldLabel,
            self.edgeCorrosionAdditionEditField,
            self.edgeCorrosionAdditionLabel,
            self.hwGrossEndEditField,
            self.hwGrossEndEditFieldLabel,
            self.twGrossEndEditField,
            self.twGrossEndEditFieldLabel,
            self.edgeGrossDimensionNote,
            self.tfendEditField,
            self.tfendEditFieldLabel,
        )

        if bracket.has_edge_reinforcement:
            edge_mode = self.get_canonical_bracket_edge()
            arrangement = (
                "折边加强 (flanged / bent edge)"
                if edge_mode == "Flanged / bent edge"
                else "焊接加强筋 (welded edge stiffener)"
            )
        else:
            arrangement = "无加强平边 (unstiffened edge)"
        self.psLabel_2.configure(
            text=(
                f"自由边形式判定: {arrangement}。 "
                f"{bracket.edge_selection_reason}"
            )
        )

        for widget in widgets:
            self.set_visible(widget, edge.needs_edge_stiffener)
            
        self.set_visible(self.edgeNotRequiredLabel, not edge.needs_edge_stiffener)

        # Bulb and flat edge stiffeners have no separately displayed flange.
        if self.hide_edge_flange_thickness:
            self.set_visible(self.tfendEditField, False)
            self.set_visible(self.tfendEditFieldLabel, False)

        self.hide_edge_flange_thickness = False

    # ========================================================================
    # Main calculation pipeline - called by the existing Calculate button
    # ========================================================================

    def CalculateButtonPushed(self, calculate_rounded=False, show_dialog=True):
        try:
            data = self.read_stiffener_input()
            material = self.read_material_input()
            section = self.calculate_section_properties(data)
            bracket, geometry = self.select_end_bracket_free_edge(
                data, section, material
            )
            edge = self.calculate_end_edge_stiffener(
                bracket,
                geometry,
                section,
                material,
            )
        except ValueError as error:
            if calculate_rounded:
                self.clear_rounded_design_results()
                self.roundedStatusLabel.configure(
                    text=f"Overall rounded-design result: FAIL\n{error}",
                    foreground="#b00020",
                )
            if show_dialog:
                try:
                    messagebox.showerror("Calculation error", str(error))
                except Exception:
                    pass
            return

        self.display_numerical_results(section, bracket, geometry, edge)
        self.set_edge_result_visibility(edge, bracket)
        if not calculate_rounded:
            return

        try:
            rounded = self.calculate_rounded_design(
                data,
                section,
                material,
                bracket,
            )
        except ValueError as error:
            self.clear_rounded_design_results()
            self.roundedStatusLabel.configure(
                text=f"Overall rounded-design result: FAIL\n{error}",
                foreground="#b00020",
            )
            if show_dialog:
                try:
                    messagebox.showerror("Rounded design error", str(error))
                except Exception:
                    pass
            return
        self.display_rounded_design_results(rounded)

    EndBracket_cal = CalculateButtonPushed

    def CalculateTrippingBracketButtonPushed(self, show_dialog=True):
        """Run the independent tripping-bracket arrangement calculation."""
        try:
            raw_loc = self.tripping_location_var.get()
            canonical_loc = self.TRIPPING_LOCATION_MAP.get(raw_loc, raw_loc)

            raw_flange = self.tripping_flange_var.get()
            canonical_flange = self.TRIPPING_FLANGE_MAP.get(raw_flange, raw_flange)

            result = calculate_tripping_bracket(
                location=canonical_loc,
                flange_symmetry=canonical_flange,
                face_plate_width=self.get_val(
                    self.trippingFacePlateWidthEditField
                ),
                bracket_height=self.get_val(
                    self.trippingBracketHeightEditField
                ),
                rule_length=self.get_val(
                    self.trippingRuleLengthEditField
                ),
                attached_plating_required_net_thickness=self.get_val(
                    self.trippingAttachedPlateThicknessEditField
                ),
                total_corrosion_addition=self.get_val(
                    self.trippingCorrosionAdditionEditField
                ),
                bracket_side_flange_outstand=self.get_val(
                    self.trippingBracketSideOutstandEditField
                ),
                opposite_side_flange_outstand=self.get_val(
                    self.trippingOppositeSideOutstandEditField
                ),
            )
        except ValueError as error:
            if show_dialog:
                try:
                    messagebox.showerror("防倾肘板计算错误", str(error))
                except Exception:
                    pass
            return

        self.set_val(self.trippingCoefficientEditField, result.spacing_coefficient)
        self.set_val(self.trippingSbMaxEditField, result.maximum_table_spacing)
        self.set_val(self.trippingRawSpacingEditField, result.raw_spacing)
        self.set_val(self.MinarmlengthdEditField, result.minimum_arm_length)
        self.set_val(self.SbEditField, result.allowable_spacing)
        self.set_val(self.trippingL1EditField, result.rule_length_l1)
        self.set_val(self.trippingTableThicknessEditField, result.table_minimum_net_thickness)
        self.set_val(self.trippingPlateFractionEditField, result.plating_fraction_minimum_thickness)
        self.set_val(self.trippingMinimumNetThicknessEditField, result.minimum_net_thickness)
        self.set_val(self.trippingGrossBeforeRoundingEditField, result.gross_thickness_before_rounding)
        self.set_val(self.trippingRequiredGrossThicknessEditField, result.required_gross_thickness)
        self.set_val(self.trippingSuggestedPlateThicknessEditField, result.required_gross_thickness)

        # 判定状态 1: 背部防倾肘板 (Backing Bracket)
        if result.backing_bracket_required:
            self.trippingBackingStatusLabel.configure(
                text="【强制要求设置背部防倾肘板】(REQUIRED)",
            )
            if hasattr(self.trippingBackingStatusLabel, "configure_color"):
                self.trippingBackingStatusLabel.configure_color("#dc2626")
            elif CTK_AVAILABLE and isinstance(self.trippingBackingStatusLabel, ctk.CTkLabel):
                self.trippingBackingStatusLabel.configure(text_color=("#dc2626", "#ef4444"))
            else:
                try:
                    self.trippingBackingStatusLabel.configure(foreground="#dc2626")
                except Exception:
                    pass
            self.trippingBackingReasonLabel.configure(
                text=f"对称翼板且总宽度 bf = {result.face_plate_width:g} mm > 400 mm，符合 DNV [4.3.3] 强制设置背部防倾肘板要求。"
            )
        else:
            self.trippingBackingStatusLabel.configure(
                text="【根据 DNV [4.3.3] 非强制设置】(NOT MANDATORY)",
            )
            if hasattr(self.trippingBackingStatusLabel, "configure_color"):
                self.trippingBackingStatusLabel.configure_color("#16a34a")
            elif CTK_AVAILABLE and isinstance(self.trippingBackingStatusLabel, ctk.CTkLabel):
                self.trippingBackingStatusLabel.configure(text_color=("#16a34a", "#22c55e"))
            else:
                try:
                    self.trippingBackingStatusLabel.configure(foreground="#16a34a")
                except Exception:
                    pass
            self.trippingBackingReasonLabel.configure(
                text=f"当前面板布置形式（{raw_flange}）且总宽 bf = {result.face_plate_width:g} mm，DNV [4.3.3] 未作强制要求。"
            )

        # 判定状态 2: 肘板侧翼板外伸连接 (Bracket-side Flange Outstand Connection)
        bf_bracket = self.get_val(self.trippingBracketSideOutstandEditField)
        if result.bracket_side_flange_connection_required:
            self.trippingBracketSideStatusLabel.configure(
                text="【必须与防倾肘板连接】(REQUIRED)",
            )
            if hasattr(self.trippingBracketSideStatusLabel, "configure_color"):
                self.trippingBracketSideStatusLabel.configure_color("#dc2626")
            elif CTK_AVAILABLE and isinstance(self.trippingBracketSideStatusLabel, ctk.CTkLabel):
                self.trippingBracketSideStatusLabel.configure(text_color=("#dc2626", "#ef4444"))
            else:
                try:
                    self.trippingBracketSideStatusLabel.configure(foreground="#dc2626")
                except Exception:
                    pass
            self.trippingBracketSideReasonLabel.configure(
                text=f"肘板侧翼板外伸宽 bf,out = {bf_bracket:g} mm > 180 mm，根据 DNV [4.3.4] 必须与防倾肘板连接！"
            )
        else:
            self.trippingBracketSideStatusLabel.configure(
                text="【非强制连接】(NOT MANDATORY BY [4.3.4])",
            )
            if hasattr(self.trippingBracketSideStatusLabel, "configure_color"):
                self.trippingBracketSideStatusLabel.configure_color("#16a34a")
            elif CTK_AVAILABLE and isinstance(self.trippingBracketSideStatusLabel, ctk.CTkLabel):
                self.trippingBracketSideStatusLabel.configure(text_color=("#16a34a", "#22c55e"))
            else:
                try:
                    self.trippingBracketSideStatusLabel.configure(foreground="#16a34a")
                except Exception:
                    pass
            self.trippingBracketSideReasonLabel.configure(
                text=f"肘板侧翼板外伸宽 bf,out = {bf_bracket:g} mm <= 180 mm，DNV [4.3.4] 未强制要求翼板外伸连接。"
            )

        # 判定状态 3: 对侧附加防倾肋板 (Opposite-side Flange Connection / Rib)
        bf_opp = self.get_val(self.trippingOppositeSideOutstandEditField)
        if result.opposite_side_flange_connection_required:
            self.trippingOppositeSideStatusLabel.configure(
                text="【对侧必须设置附加防倾肋板/连接】(REQUIRED)",
            )
            if hasattr(self.trippingOppositeSideStatusLabel, "configure_color"):
                self.trippingOppositeSideStatusLabel.configure_color("#dc2626")
            elif CTK_AVAILABLE and isinstance(self.trippingOppositeSideStatusLabel, ctk.CTkLabel):
                self.trippingOppositeSideStatusLabel.configure(text_color=("#dc2626", "#ef4444"))
            else:
                try:
                    self.trippingOppositeSideStatusLabel.configure(foreground="#dc2626")
                except Exception:
                    pass
            self.trippingOppositeSideReasonLabel.configure(
                text=f"对侧翼板外伸宽 bf,out = {bf_opp:g} mm > 180 mm，根据 DNV [4.3.4] 必须在对侧设置附加肋板支撑外伸翼板！"
            )
        else:
            self.trippingOppositeSideStatusLabel.configure(
                text="【对侧非强制设置附加肋板】(NOT MANDATORY BY [4.3.4])",
            )
            if hasattr(self.trippingOppositeSideStatusLabel, "configure_color"):
                self.trippingOppositeSideStatusLabel.configure_color("#16a34a")
            elif CTK_AVAILABLE and isinstance(self.trippingOppositeSideStatusLabel, ctk.CTkLabel):
                self.trippingOppositeSideStatusLabel.configure(text_color=("#16a34a", "#22c55e"))
            else:
                try:
                    self.trippingOppositeSideStatusLabel.configure(foreground="#16a34a")
                except Exception:
                    pass
            self.trippingOppositeSideReasonLabel.configure(
                text=f"对侧翼板外伸宽 bf,out = {bf_opp:g} mm <= 180 mm，DNV [4.3.4] 未强制要求设置附加防倾肋板。"
            )
    def _show_buckling_tooltip(self, event):
        if self._buckling_tooltip_window is not None:
            return

        x = event.x_root + 15
        y = event.y_root + 10

        self._buckling_tooltip_window = tk.Toplevel(self)
        self._buckling_tooltip_window.wm_overrideredirect(True)
        self._buckling_tooltip_window.wm_geometry(f"+{x}+{y}")
        self._buckling_tooltip_window.attributes("-topmost", True)

        frame = tk.Frame(self._buckling_tooltip_window, background="#ffffe0", relief="solid", borderwidth=1)
        frame.pack(fill="both", expand=True)

        try:
            from pathlib import Path
            from PIL import Image, ImageTk
            image_path = dnv_resource_path("bracket_calc", "buckling.png")
            source_image = Image.open(image_path).copy()
            source_image.thumbnail((400, 300), Image.Resampling.LANCZOS)
            self._buckling_photo = ImageTk.PhotoImage(source_image, master=self._buckling_tooltip_window)
            img_label = tk.Label(frame, image=self._buckling_photo, background="#ffffe0")
            img_label.grid(row=0, column=0, padx=5, pady=5)
        except OSError:
            self._buckling_photo = None
            tk.Label(frame, text="Image not found", background="#ffffe0").grid(row=0, column=0)

    def _hide_buckling_tooltip(self, event):
        if self._buckling_tooltip_window:
            self._buckling_tooltip_window.destroy()
            self._buckling_tooltip_window = None
            self._buckling_photo = None

    def export_inputs(self) -> dict:
        """导出肘板计算器的当前输入参数 (包含全部三个子模块)"""
        data = {
            # 1. 端部肘板设计
            "stiffener_type": self.stiffener_var.get(),
            "edge_stiffener_type": self.edge_stiffener_var.get(),
            "bracket_edge": self.bracket_edge_var.get(),
            "location": self.end_bracket_location_var.get(),
            "smaller_stiffener": self.smaller_stiffener_to_primary_var.get(),
            "compression_buckling": self.apply_compression_buckling_var.get(),
            "same_material": self.same_material_var.get(),
            "common_reh": self.commonReHCombo.get() if hasattr(self, 'commonReHCombo') else "235",
            "stiffener_reh": self.stiffenerReHCombo.get() if hasattr(self, 'stiffenerReHCombo') else "235",
            "bracket_reh": self.bracketReHCombo.get() if hasattr(self, 'bracketReHCombo') else "235",
            "edge_reh": self.edgeReHCombo.get() if hasattr(self, 'edgeReHCombo') else "235",
            "z_source": self.z_source_var.get(),
            "b": self.get_val(self.bEditField) if hasattr(self, 'bEditField') else 0.0,
            "tp": self.get_val(self.tpEditField) if hasattr(self, 'tpEditField') else 0.0,
            "hw": self.get_val(self.hwEditField) if hasattr(self, 'hwEditField') else 0.0,
            "tw": self.get_val(self.twEditField) if hasattr(self, 'twEditField') else 0.0,
            "bf": self.get_val(self.bfEditField) if hasattr(self, 'bfEditField') else 0.0,
            "tf": self.get_val(self.tfEditField) if hasattr(self, 'tfEditField') else 0.0,
            "required_z": self.get_val(self.requiredZEditField) if hasattr(self, 'requiredZEditField') else 0.0,
            "required_hstf": self.get_val(self.requiredHstfEditField) if hasattr(self, 'requiredHstfEditField') else 0.0,
            "required_tw": self.get_val(self.requiredTwEditField) if hasattr(self, 'requiredTwEditField') else 0.0,

            # 2. 现有设计校核
            "check_basis_source": getattr(self, "check_basis_source_var", None) and self.check_basis_source_var.get(),
            "check_profile": getattr(self, "check_profile_var", None) and self.check_profile_var.get(),
            "check_b": self.get_val(self.checkB) if hasattr(self, 'checkB') else 0.0,
            "check_tp": self.get_val(self.checkTp) if hasattr(self, 'checkTp') else 0.0,
            "check_hw": self.get_val(self.checkHw) if hasattr(self, 'checkHw') else 0.0,
            "check_tw": self.get_val(self.checkTw) if hasattr(self, 'checkTw') else 0.0,
            "check_bf": self.get_val(self.checkBf) if hasattr(self, 'checkBf') else 0.0,
            "check_tf": self.get_val(self.checkTf) if hasattr(self, 'checkTf') else 0.0,
            "check_zreq": self.get_val(self.checkZreq) if hasattr(self, 'checkZreq') else 0.0,
            "check_hstf": self.get_val(self.checkHstf) if hasattr(self, 'checkHstf') else 0.0,
            "check_tw_basis": self.get_val(self.checkTwBasis) if hasattr(self, 'checkTwBasis') else 0.0,
            "check_location": getattr(self, "check_location_var", None) and self.check_location_var.get(),
            "check_stiffener_reh": self.get_val(self.check_stiffener_reh) if hasattr(self, 'check_stiffener_reh') else 235.0,
            "check_bracket_reh": self.get_val(self.check_bracket_reh) if hasattr(self, 'check_bracket_reh') else 235.0,
            "check_compression": getattr(self, "check_compression_var", None) and self.check_compression_var.get(),
            "check_smaller_to_primary": getattr(self, "check_smaller_to_primary_var", None) and self.check_smaller_to_primary_var.get(),
            "check_connection": getattr(self, "check_connection_selector", None) and self.check_connection_selector.get_connection_type(),
            "actual_tb": self.get_val(self.checkActualTb) if hasattr(self, 'checkActualTb') else 0.0,
            "actual_arm1": self.get_val(self.checkActualSupportArm) if hasattr(self, 'checkActualSupportArm') else 0.0,
            "actual_arm2": self.get_val(self.checkActualExtension) if hasattr(self, 'checkActualExtension') else 0.0,
            "actual_edge_mode": getattr(self, "check_edge_arrangement_var", None) and self.check_edge_arrangement_var.get(),
            "check_edge_profile": getattr(self, "check_edge_profile_var", None) and self.check_edge_profile_var.get(),
            "check_edge_reh": self.get_val(self.checkEdgeReh) if hasattr(self, 'checkEdgeReh') else 235.0,
            "actual_edge_hw": self.get_val(self.checkEdgeHw) if hasattr(self, 'checkEdgeHw') else 0.0,
            "actual_edge_tw": self.get_val(self.checkEdgeTw) if hasattr(self, 'checkEdgeTw') else 0.0,
            "actual_edge_bf": self.get_val(self.checkEdgeBf) if hasattr(self, 'checkEdgeBf') else 0.0,
            "actual_edge_tf": self.get_val(self.checkEdgeTf) if hasattr(self, 'checkEdgeTf') else 0.0,

            # 3. 防倾肘板
            "tripping_location": getattr(self, "tripping_location_var", None) and self.tripping_location_var.get(),
            "tripping_flange": getattr(self, "tripping_flange_var", None) and self.tripping_flange_var.get(),
            "tripping_bf": self.get_val(self.trippingFacePlateWidthEditField) if hasattr(self, 'trippingFacePlateWidthEditField') else 0.0,
            "tripping_h": self.get_val(self.trippingBracketHeightEditField) if hasattr(self, 'trippingBracketHeightEditField') else 0.0,
            "tripping_attached_plate_t": self.get_val(self.trippingAttachedPlateThicknessEditField) if hasattr(self, 'trippingAttachedPlateThicknessEditField') else 0.0,
            "tripping_tc": self.get_val(self.trippingCorrosionAdditionEditField) if hasattr(self, 'trippingCorrosionAdditionEditField') else 0.0,
            "tripping_bf_out_bracket": self.get_val(self.trippingBracketSideOutstandEditField) if hasattr(self, 'trippingBracketSideOutstandEditField') else 0.0,
            "tripping_bf_out_opposite": self.get_val(self.trippingOppositeSideOutstandEditField) if hasattr(self, 'trippingOppositeSideOutstandEditField') else 0.0,
        }
        return data

    def import_inputs(self, data: dict) -> None:
        """导入恢复肘板计算器的全部输入参数并触发联动更新"""
        if not isinstance(data, dict):
            return
        try:
            # 1. 恢复端部肘板设计
            if "stiffener_type" in data:
                self.stiffener_var.set(data["stiffener_type"])
                self.TypeofstiffenersButtonGroupSelectionChanged()
            if "edge_stiffener_type" in data:
                self.edge_stiffener_var.set(data["edge_stiffener_type"])
                self.TypeofedgestiffenersButtonGroupSelectionChanged()
            if "bracket_edge" in data:
                self.bracket_edge_var.set(data["bracket_edge"])
                self.BracketFreeEdgeSelectionChanged()
            if "location" in data:
                self.end_bracket_location_var.set(data["location"])
            if "smaller_stiffener" in data:
                self.smaller_stiffener_to_primary_var.set(bool(data["smaller_stiffener"]))
            if "compression_buckling" in data:
                self.apply_compression_buckling_var.set(bool(data["compression_buckling"]))
                self.CompressionAssumptionChanged()
            if "same_material" in data:
                self.same_material_var.set(bool(data["same_material"]))
                self.MaterialModeChanged()
            if "common_reh" in data and hasattr(self, 'commonReHCombo'):
                self.commonReHCombo.set(str(data["common_reh"]))
            if "stiffener_reh" in data and hasattr(self, 'stiffenerReHCombo'):
                self.stiffenerReHCombo.set(str(data["stiffener_reh"]))
            if "bracket_reh" in data and hasattr(self, 'bracketReHCombo'):
                self.bracketReHCombo.set(str(data["bracket_reh"]))
            if "edge_reh" in data and hasattr(self, 'edgeReHCombo'):
                self.edgeReHCombo.set(str(data["edge_reh"]))
            if "z_source" in data:
                self.z_source_var.set(data["z_source"])
                self.SectionModulusSourceChanged()
            if "b" in data and hasattr(self, 'bEditField'):
                self.set_val(self.bEditField, data["b"])
            if "tp" in data and hasattr(self, 'tpEditField'):
                self.set_val(self.tpEditField, data["tp"])
            if "hw" in data and hasattr(self, 'hwEditField'):
                self.set_val(self.hwEditField, data["hw"])
            if "tw" in data and hasattr(self, 'twEditField'):
                self.set_val(self.twEditField, data["tw"])
            if "bf" in data and hasattr(self, 'bfEditField'):
                self.set_val(self.bfEditField, data["bf"])
            if "tf" in data and hasattr(self, 'tfEditField'):
                self.set_val(self.tfEditField, data["tf"])
            if "required_z" in data and hasattr(self, 'requiredZEditField'):
                self.set_val(self.requiredZEditField, data["required_z"])
            if "required_hstf" in data and hasattr(self, 'requiredHstfEditField'):
                self.set_val(self.requiredHstfEditField, data["required_hstf"])
            if "required_tw" in data and hasattr(self, 'requiredTwEditField'):
                self.set_val(self.requiredTwEditField, data["required_tw"])

            # 2. 恢复现有设计校核
            if "check_basis_source" in data and hasattr(self, "check_source_seg"):
                src = data["check_basis_source"]
                if src in ("direct", "直接输入参数 (Direct)"):
                    self.check_source_seg.set("直接输入参数 (Direct)")
                else:
                    self.check_source_seg.set("由截面计算 (From Section)")
                self._on_source_seg_change(self.check_source_seg.get())
            if "check_profile" in data and hasattr(self, "check_profile_var"):
                self.check_profile_var.set(data["check_profile"])
                self.check_profile_changed()
            if "check_b" in data and hasattr(self, "checkB"):
                self.set_val(self.checkB, data["check_b"])
            if "check_tp" in data and hasattr(self, "checkTp"):
                self.set_val(self.checkTp, data["check_tp"])
            if "check_hw" in data and hasattr(self, "checkHw"):
                self.set_val(self.checkHw, data["check_hw"])
            if "check_tw" in data and hasattr(self, "checkTw"):
                self.set_val(self.checkTw, data["check_tw"])
            if "check_bf" in data and hasattr(self, "checkBf"):
                self.set_val(self.checkBf, data["check_bf"])
            if "check_tf" in data and hasattr(self, "checkTf"):
                self.set_val(self.checkTf, data["check_tf"])
            if "check_zreq" in data and hasattr(self, "checkZreq"):
                self.set_val(self.checkZreq, data["check_zreq"])
            if "check_hstf" in data and hasattr(self, "checkHstf"):
                self.set_val(self.checkHstf, data["check_hstf"])
            if "check_tw_basis" in data and hasattr(self, "checkTwBasis"):
                self.set_val(self.checkTwBasis, data["check_tw_basis"])
            if "check_location" in data and hasattr(self, "check_location_var"):
                self.check_location_var.set(data["check_location"])
            if "check_stiffener_reh" in data and hasattr(self, "check_stiffener_reh"):
                self.set_val(self.check_stiffener_reh, data["check_stiffener_reh"])
            if "check_bracket_reh" in data and hasattr(self, "check_bracket_reh"):
                self.set_val(self.check_bracket_reh, data["check_bracket_reh"])
            if "check_compression" in data and hasattr(self, "check_compression_var"):
                self.check_compression_var.set(bool(data["check_compression"]))
            if "check_smaller_to_primary" in data and hasattr(self, "check_smaller_to_primary_var"):
                self.check_smaller_to_primary_var.set(bool(data["check_smaller_to_primary"]))
            if "check_connection" in data and hasattr(self, "check_connection_selector"):
                self.check_connection_selector.set_connection_type(data["check_connection"])
            if "actual_tb" in data and hasattr(self, "checkActualTb"):
                self.set_val(self.checkActualTb, data["actual_tb"])
            if "actual_arm1" in data and hasattr(self, "checkActualSupportArm"):
                self.set_val(self.checkActualSupportArm, data["actual_arm1"])
            if "actual_arm2" in data and hasattr(self, "checkActualExtension"):
                self.set_val(self.checkActualExtension, data["actual_arm2"])
            if "actual_edge_mode" in data and hasattr(self, "check_edge_arrangement_var"):
                self.check_edge_arrangement_var.set(data["actual_edge_mode"])
                self.check_edge_mode_changed()
            if "check_edge_profile" in data and hasattr(self, "check_edge_profile_var"):
                self.check_edge_profile_var.set(data["check_edge_profile"])
                self.check_edge_profile_changed()
            if "check_edge_reh" in data and hasattr(self, "checkEdgeReh"):
                self.set_val(self.checkEdgeReh, data["check_edge_reh"])
            if "actual_edge_hw" in data and hasattr(self, "checkEdgeHw"):
                self.set_val(self.checkEdgeHw, data["actual_edge_hw"])
            if "actual_edge_tw" in data and hasattr(self, "checkEdgeTw"):
                self.set_val(self.checkEdgeTw, data["actual_edge_tw"])
            if "actual_edge_bf" in data and hasattr(self, "checkEdgeBf"):
                self.set_val(self.checkEdgeBf, data["actual_edge_bf"])
            if "actual_edge_tf" in data and hasattr(self, "checkEdgeTf"):
                self.set_val(self.checkEdgeTf, data["actual_edge_tf"])

            # 3. 恢复防倾肘板
            if "tripping_location" in data and hasattr(self, "trippingLocationCombo"):
                self.trippingLocationCombo.set(data["tripping_location"])
            if "tripping_flange" in data and hasattr(self, "trippingFlangeCombo"):
                self.trippingFlangeCombo.set(data["tripping_flange"])
            if "tripping_bf" in data and hasattr(self, "trippingFacePlateWidthEditField"):
                self.set_val(self.trippingFacePlateWidthEditField, data["tripping_bf"])
            if "tripping_h" in data and hasattr(self, "trippingBracketHeightEditField"):
                self.set_val(self.trippingBracketHeightEditField, data["tripping_h"])
            if "tripping_attached_plate_t" in data and hasattr(self, "trippingAttachedPlateThicknessEditField"):
                self.set_val(self.trippingAttachedPlateThicknessEditField, data["tripping_attached_plate_t"])
            if "tripping_tc" in data and hasattr(self, "trippingCorrosionAdditionEditField"):
                self.set_val(self.trippingCorrosionAdditionEditField, data["tripping_tc"])
            if "tripping_bf_out_bracket" in data and hasattr(self, "trippingBracketSideOutstandEditField"):
                self.set_val(self.trippingBracketSideOutstandEditField, data["tripping_bf_out_bracket"])
            if "tripping_bf_out_opposite" in data and hasattr(self, "trippingOppositeSideOutstandEditField"):
                self.set_val(self.trippingOppositeSideOutstandEditField, data["tripping_bf_out_opposite"])

            # 静默触发各子模块的计算更新
            # 端部肘板
            z_src = data.get("z_source", "actual")
            can_calc_end = False
            if z_src == "required":
                can_calc_end = (float(data.get("required_z", 0)) > 0 and float(data.get("required_hstf", 0)) > 0 and float(data.get("required_tw", 0)) > 0)
            else:
                can_calc_end = (float(data.get("b", 0)) > 0 and float(data.get("hw", 0)) > 0 and float(data.get("tw", 0)) > 0)

            if can_calc_end and hasattr(self, 'EndBracket_cal'):
                try:
                    self.EndBracket_cal(show_dialog=False)
                except Exception:
                    pass

            # 现有校核
            if float(data.get("actual_tb", 0)) > 0 and float(data.get("actual_arm1", 0)) > 0 and hasattr(self, "evaluate_compliance_check"):
                try:
                    self.evaluate_compliance_check(show_dialog=False)
                except Exception:
                    pass

            # 防倾肘板
            if float(data.get("tripping_bf", 0)) > 0 and float(data.get("tripping_h", 0)) > 0 and hasattr(self, "CalculateTrippingBracketButtonPushed"):
                try:
                    self.CalculateTrippingBracketButtonPushed(show_dialog=False)
                except Exception:
                    pass

        except Exception as e:
            print(f"[警告] 恢复肘板计算输入失败: {e}")


# ============================================================================
# 独立调试请从 Min_thickness_cal 根目录导入 Rule_Calculate.DNV.bracket_calc.bracket_ui
# ============================================================================
if __name__ == "__main__":
    if CTK_AVAILABLE:
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
    else:
        root = tk.Tk()

    root.title("【独立调试】肘板设计与校核系统 (Bracket Scantling & Compliance Check)")
    root.geometry("1200x820")
    root.minsize(1000, 680)

    # 顶栏导航与主题切换控制条
    if CTK_AVAILABLE:
        top_bar = ctk.CTkFrame(root, corner_radius=8)
        top_bar.pack(fill=tk.X, padx=12, pady=(10, 6))

        title_lbl = ctk.CTkLabel(
            top_bar,
            text="肘板设计与校核系统 (DNV-RU-SHIP)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
        )
        title_lbl.pack(side=tk.LEFT, padx=(14, 16), pady=8)

        tab_seg = ctk.CTkSegmentedButton(
            top_bar,
            values=[
                "端部肘板设计 (End Bracket)",
                "现有设计校核 (Scantling Check)",
                "防倾肘板 (Tripping Bracket)",
            ],
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            height=32,
            width=420,
        )
        tab_seg.set("端部肘板设计 (End Bracket)")
        tab_seg.pack(side=tk.LEFT, padx=8, pady=8)

        theme_menu = ctk.CTkOptionMenu(
            top_bar,
            values=["Dark", "Light", "System"],
            command=ctk.set_appearance_mode,
            width=100,
        )
        theme_menu.pack(side=tk.RIGHT, padx=14, pady=8)
        theme_menu.set("Dark")

    app_container = ctk.CTkFrame(root, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(root)
    app_container.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
    app_container.columnconfigure(0, weight=1)
    app_container.rowconfigure(0, weight=1)

    app = BracketCalculatorUI(app_container)
    app.pack(fill=tk.BOTH, expand=True)

    if CTK_AVAILABLE:
        def on_tab_switch(selected_value):
            if "端部肘板" in selected_value:
                app.select_tab(0)
            elif "现有设计" in selected_value:
                app.select_tab(1)
            elif "防倾肘板" in selected_value:
                app.select_tab(2)

        tab_seg.configure(command=on_tab_switch)

    root.mainloop()
