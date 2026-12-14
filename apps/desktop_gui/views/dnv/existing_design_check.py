"""
Existing end-bracket compliance-check page and calculation workflow.
现有设计校核模块 (Existing Scantling Compliance Check) - 现代化 CustomTkinter 适配版
"""

import math
import tkinter as tk
from tkinter import messagebox, ttk

from core.rules.dnv.bracket_models import StiffenerInput
from .connection_selector import CONNECTION_LABELS, EndBracketConnectionSelector
from core.rules.dnv.dnv_bracket_rules import (
    EDGE_PROFILE_COEFFICIENTS,
    bracket_buckling_thickness,
    edge_flange_thickness,
    edge_web_height,
    edge_web_thickness,
    end_bracket_edge_web_height_from_z,
    formula_arm_length,
    minimum_connection_arm,
    minimum_location_thickness,
)
from core.rules.dnv.section_utils import calculate_net_section_properties as calculate_section_properties, stiffener_height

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
    )
except ImportError:
    CTK_AVAILABLE = False


CHECK_PROFILE_TYPES = {
    "球扁钢 (Bulb bars)": 3,
    "T型钢 (T-bars)": 2,
    "角钢 (Angle, L2, L3 bars)": 1,
    "扁钢 (Flat bars)": 4,
    "Bulb bars": 3,
    "T-bars": 2,
    "Angle, L2, L3 bars": 1,
    "Flat bars": 4,
}

CHECK_LOCATION_MAP = {
    "其他结构 (Other structure)": "Other structure",
    "液舱/货舱边界、强力甲板或外板 (Tank/cargo boundary, strength deck or shell)": "Tank/cargo boundary, strength deck or shell",
    "指定上层建筑/甲板室 (Specified deckhouse/superstructure)": "Specified deckhouse/superstructure",
    "Other structure": "Other structure",
    "Tank/cargo boundary, strength deck or shell": "Tank/cargo boundary, strength deck or shell",
    "Specified deckhouse/superstructure": "Specified deckhouse/superstructure",
}

CHECK_EDGE_MODE_MAP = {
    "未加强自由边 (Unstiffened edge)": "Unstiffened edge",
    "焊接边缘加强筋 (Welded edge stiffener)": "Welded edge stiffener",
    "折边/翻边面板 (Flanged / bent edge)": "Flanged / bent edge",
    "Unstiffened edge": "Unstiffened edge",
    "Welded edge stiffener": "Welded edge stiffener",
    "Flanged / bent edge": "Flanged / bent edge",
}

CHECK_EDGE_PROFILE_MAP = {
    "扁钢 (Flat bars)": "Flat bars",
    "球扁钢 (Bulb bars)": "Bulb bars",
    "角钢 (Angle, L2, L3 bars)": "Angle, L2, L3 bars",
    "T型钢 (T-bars)": "T-bars",
    "Flat bars": "Flat bars",
    "Bulb bars": "Bulb bars",
    "Angle, L2, L3 bars": "Angle, L2, L3 bars",
    "T-bars": "T-bars",
}


class ExistingDesignCheckMixin:
    """Build and evaluate the independent Existing Design Check workflow."""

    def _check_entry(self, parent, row, column, width=11, readonly=False):
        variable = tk.StringVar()
        state = "readonly" if readonly else "normal"
        if CTK_AVAILABLE:
            entry = CTkEntryAdapter(
                parent,
                textvariable=variable,
                width=width,
                justify="center",
                state=state,
            )
        else:
            entry = ttk.Entry(
                parent,
                textvariable=variable,
                width=width,
                justify="center",
                state=state,
            )
        entry.value_var = variable
        entry.grid(row=row, column=column, padx=4, pady=3, sticky="ew")
        return entry

    def _check_field(
        self, parent, label, row, column=0, readonly=False, width=11
    ):
        if CTK_AVAILABLE:
            lbl = CTkLabelAdapter(parent, text=label, anchor="e")
        else:
            lbl = ttk.Label(parent, text=label)
        lbl.grid(row=row, column=column, padx=(6, 2), pady=3, sticky="e")
        return self._check_entry(
            parent, row, column + 1, width=width, readonly=readonly
        )

    def create_compliance_check_page(self):
        page = self.compliance_check_tab
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1)

        container = getattr(page, "content_frame", page)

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

        # ====================================================================
        # 左栏 卡片 1: 设计基准输入 (Design Basis)
        # ====================================================================
        basis_card = CTkCard(left, text="1. 设计基准输入 (Design Basis)") if CTK_AVAILABLE else ttk.LabelFrame(left, text="1. 设计基准输入 (Design Basis)", padding=8)
        basis_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        basis = basis_card.body if CTK_AVAILABLE else basis_card
        basis.columnconfigure(0, weight=1)

        self.check_basis_source_var = tk.StringVar(value="direct")
        source = ctk.CTkFrame(basis, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(basis)
        source.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        source.columnconfigure(0, weight=1)

        source_btn_box = ctk.CTkFrame(source, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(source)
        source_btn_box.pack(fill=tk.X, expand=True)

        if CTK_AVAILABLE:
            self.check_source_seg = ctk.CTkSegmentedButton(
                source_btn_box,
                values=["直接输入参数 (Direct)", "由截面计算 (From Section)"],
                command=lambda val: self._on_source_seg_change(val),
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
                height=32
            )
            self.check_source_seg.pack(side=tk.LEFT, padx=(0, 6))
            self.check_source_seg.set("直接输入参数 (Direct)")

            btn_load = CTkButtonAdapter(
                source_btn_box,
                text="从端部肘板模块载入基准",
                command=self.load_check_basis_from_minimum_design,
                fg_color=("#1f538d", "#144870"),
                width=160
            )
            btn_load.pack(side=tk.RIGHT)
        else:
            ttk.Radiobutton(
                source_btn_box,
                text="直接输入规范参数",
                value="direct",
                variable=self.check_basis_source_var,
                command=self.check_basis_source_changed,
            ).pack(side=tk.LEFT, padx=4)
            ttk.Radiobutton(
                source_btn_box,
                text="由骨材组合截面计算",
                value="section",
                variable=self.check_basis_source_var,
                command=self.check_basis_source_changed,
            ).pack(side=tk.LEFT, padx=8)
            ttk.Button(
                source_btn_box,
                text="从端部肘板设计载入基准",
                command=self.load_check_basis_from_minimum_design,
            ).pack(side=tk.RIGHT)

        # 1.1 直接输入子面板
        self.check_direct_basis_frame = ctk.CTkFrame(basis, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(basis)
        self.check_direct_basis_frame.grid(row=1, column=0, sticky="ew", pady=2)
        for c in (1, 3):
            self.check_direct_basis_frame.columnconfigure(c, weight=1)
        self.checkZreq = self._check_field(
            self.check_direct_basis_frame, "所需剖面模数 Zreq [cm³] =", 0, 0
        )
        self.checkHstf = self._check_field(
            self.check_direct_basis_frame, "骨材高度 hstf [mm] =", 0, 2
        )
        self.checkTwBasis = self._check_field(
            self.check_direct_basis_frame, "骨材腹板净厚 tw [mm] =", 1, 0
        )

        # 1.2 截面计算子面板
        self.check_section_basis_frame = ctk.CTkFrame(basis, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(basis)
        self.check_section_basis_frame.grid(row=2, column=0, sticky="ew", pady=2)
        for c in (1, 3):
            self.check_section_basis_frame.columnconfigure(c, weight=1)
        self.check_profile_var = tk.StringVar(value="球扁钢 (Bulb bars)")

        lbl_stf = CTkLabelAdapter(self.check_section_basis_frame, text="骨材截面类型 =") if CTK_AVAILABLE else ttk.Label(self.check_section_basis_frame, text="骨材截面类型 =")
        lbl_stf.grid(row=0, column=0, padx=4, pady=3, sticky="e")

        combo_values = list(CHECK_PROFILE_TYPES.keys())[:4]
        if CTK_AVAILABLE:
            combo = CTkComboBoxAdapter(
                self.check_section_basis_frame,
                textvariable=self.check_profile_var,
                values=combo_values,
                width=160
            )
        else:
            combo = ttk.Combobox(
                self.check_section_basis_frame,
                textvariable=self.check_profile_var,
                values=combo_values,
                state="readonly",
            )
        combo.grid(row=0, column=1, columnspan=3, sticky="ew", padx=4, pady=3)
        combo.bind("<<ComboboxSelected>>", self.check_profile_changed)

        self.checkB = self._check_field(
            self.check_section_basis_frame, "带板宽 b [mm] =", 1, 0
        )
        self.checkTp = self._check_field(
            self.check_section_basis_frame, "带板厚 tp [mm] =", 1, 2
        )
        self.checkHw = self._check_field(
            self.check_section_basis_frame, "腹板高 hw [mm] =", 2, 0
        )
        self.checkTw = self._check_field(
            self.check_section_basis_frame, "腹板厚 tw [mm] =", 2, 2
        )
        self.checkBf = self._check_field(
            self.check_section_basis_frame, "面板宽 bf [mm] =", 3, 0
        )
        self.checkTf = self._check_field(
            self.check_section_basis_frame, "面板厚 tf [mm] =", 3, 2
        )
        self.checkCalculatedZ = self._check_field(
            self.check_section_basis_frame,
            "计算剖面模数 Z [cm³] =",
            4,
            0,
            readonly=True,
        )
        self.checkCalculatedHstf = self._check_field(
            self.check_section_basis_frame,
            "计算高度 hstf [mm] =",
            4,
            2,
            readonly=True,
        )

        # ====================================================================
        # 左栏 卡片 2: 规范环境与材料 (Rule & Materials)
        # ====================================================================
        rule_card = CTkCard(left, text="2. 规范环境与材料 (Rule & Materials)") if CTK_AVAILABLE else ttk.LabelFrame(left, text="2. 规范环境与材料 (Rule & Materials)", padding=8)
        rule_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        common = rule_card.body if CTK_AVAILABLE else rule_card
        common.columnconfigure(1, weight=1)
        common.columnconfigure(3, weight=1)

        self.checkRuleLength = self._check_field(
            common, "规范船长 L [m] =", 0, 0, readonly=True
        )
        if hasattr(self.winfo_toplevel(), 'l_var'):
            self.checkRuleLength.value_var = self.winfo_toplevel().l_var
            self.checkRuleLength.configure(textvariable=self.checkRuleLength.value_var)
        else:
            self.set_val(self.checkRuleLength, 200.0)

        lbl_loc = CTkLabelAdapter(common, text="肘板结构位置 =") if CTK_AVAILABLE else ttk.Label(common, text="肘板结构位置 =")
        lbl_loc.grid(row=0, column=2, padx=(6, 2), pady=3, sticky="e")
        self.check_location_var = tk.StringVar(value="其他结构 (Other structure)")

        loc_values = [
            "其他结构 (Other structure)",
            "液舱/货舱边界、强力甲板或外板 (Tank/cargo boundary, strength deck or shell)",
            "指定上层建筑/甲板室 (Specified deckhouse/superstructure)"
        ]
        if CTK_AVAILABLE:
            loc_combo = CTkComboBoxAdapter(
                common,
                textvariable=self.check_location_var,
                values=loc_values,
                width=180
            )
        else:
            loc_combo = ttk.Combobox(
                common,
                textvariable=self.check_location_var,
                values=loc_values,
                state="readonly",
            )
        loc_combo.grid(row=0, column=3, sticky="ew", padx=4, pady=3)

        self.check_stiffener_reh = self._check_field(
            common, "骨材屈服极限 ReH [N/mm²] =", 1, 0
        )
        self.check_bracket_reh = self._check_field(
            common, "肘板屈服极限 ReH [N/mm²] =", 1, 2
        )
        self.set_val(self.check_stiffener_reh, 235)
        self.set_val(self.check_bracket_reh, 235)

        self.check_compression_var = tk.BooleanVar(value=True)
        if CTK_AVAILABLE:
            chk_comp = CTkCheckBoxAdapter(
                common,
                text="计入受压屈曲校核要求 (DNV 肘板防屈曲准则)",
                variable=self.check_compression_var
            )
        else:
            chk_comp = ttk.Checkbutton(
                common,
                text="计入受压屈曲校核要求 (DNV 肘板防屈曲准则)",
                variable=self.check_compression_var
            )
        chk_comp.grid(row=2, column=0, columnspan=4, padx=8, pady=4, sticky="w")

        # ====================================================================
        # 左栏 卡片 3: 实际肘板几何尺寸输入 (Actual Bracket Dimensions)
        # ====================================================================
        geom_card = CTkCard(left, text="3. 实际肘板几何尺寸 (Actual Bracket Dimensions)") if CTK_AVAILABLE else ttk.LabelFrame(left, text="3. 实际肘板几何尺寸 (Actual Bracket Dimensions)", padding=8)
        geom_card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        actual = geom_card.body if CTK_AVAILABLE else geom_card
        actual.columnconfigure(1, weight=1)
        actual.columnconfigure(3, weight=1)

        self.checkActualTb = self._check_field(
            actual, "实际肘板净厚 tb [mm] =", 0, 0
        )
        self.checkActualLb = self._check_field(
            actual,
            "计算直边长 lb [mm] =",
            0,
            2,
            readonly=True,
        )
        self.checkActualSupportArm = self._check_field(
            actual, "有效短臂 x [mm] =", 1, 0
        )
        self.checkActualDb = self._check_field(
            actual,
            "计算直边高 db [mm] =",
            1,
            2,
            readonly=True,
        )
        self.checkActualExtension = self._check_field(
            actual, "有效长臂 y [mm] =", 2, 0
        )

        lbl_edge = CTkLabelAdapter(actual, text="自由边形式 =") if CTK_AVAILABLE else ttk.Label(actual, text="自由边形式 =")
        lbl_edge.grid(row=2, column=2, padx=(6, 2), pady=3, sticky="e")
        self.check_edge_arrangement_var = tk.StringVar(
            value="未加强自由边 (Unstiffened edge)"
        )
        edge_values = [
            "未加强自由边 (Unstiffened edge)",
            "焊接边缘加强筋 (Welded edge stiffener)",
            "折边/翻边面板 (Flanged / bent edge)",
        ]
        if CTK_AVAILABLE:
            edge_combo = CTkComboBoxAdapter(
                actual,
                textvariable=self.check_edge_arrangement_var,
                values=edge_values,
                width=160
            )
        else:
            edge_combo = ttk.Combobox(
                actual,
                textvariable=self.check_edge_arrangement_var,
                values=edge_values,
                state="readonly",
            )
        edge_combo.grid(row=2, column=3, sticky="ew", padx=4, pady=3)
        edge_combo.bind("<<ComboboxSelected>>", self.check_edge_mode_changed)

        self.check_unequal_arm_var = tk.BooleanVar(value=False)
        if CTK_AVAILABLE:
            chk_unequal = CTkCheckBoxAdapter(
                actual,
                text="同时执行 DNV [3.2.5] 不等臂肘板几何尺寸校核",
                variable=self.check_unequal_arm_var
            )
        else:
            chk_unequal = ttk.Checkbutton(
                actual,
                text="同时执行 DNV [3.2.5] 不等臂肘板几何尺寸校核",
                variable=self.check_unequal_arm_var
            )
        chk_unequal.grid(row=3, column=0, columnspan=4, padx=8, pady=(4, 2), sticky="w")

        # ====================================================================
        # 左栏 卡片 4: 焊接边缘加强筋规格 (Welded Edge Stiffener)
        # ====================================================================
        self.check_edge_card = CTkCard(left, text="4. 焊接边缘加强筋实际尺寸 (Edge Stiffener)") if CTK_AVAILABLE else ttk.LabelFrame(left, text="4. 焊接边缘加强筋实际尺寸 (Edge Stiffener)", padding=8)
        self.check_edge_card.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.check_edge_frame = self.check_edge_card.body if CTK_AVAILABLE else self.check_edge_card
        for c in (1, 3):
            self.check_edge_frame.columnconfigure(c, weight=1)

        self.check_edge_profile_var = tk.StringVar(value="扁钢 (Flat bars)")
        lbl_ep = CTkLabelAdapter(self.check_edge_frame, text="加强筋截面 =") if CTK_AVAILABLE else ttk.Label(self.check_edge_frame, text="加强筋截面 =")
        lbl_ep.grid(row=0, column=0, padx=4, pady=3, sticky="e")

        ep_values = list(CHECK_EDGE_PROFILE_MAP.keys())[:4]
        if CTK_AVAILABLE:
            edge_profile = CTkComboBoxAdapter(
                self.check_edge_frame,
                textvariable=self.check_edge_profile_var,
                values=ep_values,
                width=160
            )
        else:
            edge_profile = ttk.Combobox(
                self.check_edge_frame,
                textvariable=self.check_edge_profile_var,
                values=ep_values,
                state="readonly",
            )
        edge_profile.grid(row=0, column=1, sticky="ew", padx=4, pady=3)
        edge_profile.bind("<<ComboboxSelected>>", self.check_edge_profile_changed)

        self.checkEdgeReh = self._check_field(
            self.check_edge_frame, "加强筋 ReH [N/mm²] =", 0, 2
        )
        self.set_val(self.checkEdgeReh, 235)

        self.checkEdgeHw = self._check_field(
            self.check_edge_frame, "腹板净高 hw [mm] =", 1, 0
        )
        self.checkEdgeTw = self._check_field(
            self.check_edge_frame, "腹板净厚 tw [mm] =", 1, 2
        )
        self.checkEdgeBfOut = self._check_field(
            self.check_edge_frame, "面板自由伸出 bf,out [mm] =", 2, 0
        )
        self.checkEdgeTf = self._check_field(
            self.check_edge_frame, "面板净厚 tf [mm] =", 2, 2
        )

        # ====================================================================
        # 右栏 卡片 5: 连接形式与构造简图 (Connection Type & Diagram)
        # ====================================================================
        conn_card = CTkCard(right, text="5. 连接形式与构造简图 (Connection Type)") if CTK_AVAILABLE else ttk.LabelFrame(right, text="5. 连接形式与构造简图 (Connection Type)", padding=8)
        conn_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        conn_body = conn_card.body if CTK_AVAILABLE else conn_card
        conn_body.columnconfigure(0, weight=1)

        self.check_connection_selector = EndBracketConnectionSelector(
            conn_body,
            allowed_codes=("c", "d"),
            default="c",
            image_size=(210, 145),
        )
        self.check_connection_selector.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        self.check_smaller_to_primary_var = tk.BooleanVar(value=False)
        if CTK_AVAILABLE:
            chk_small = CTkCheckBoxAdapter(
                conn_body,
                text="较小骨材连接至主要支撑构件或水密舱壁",
                variable=self.check_smaller_to_primary_var
            )
        else:
            chk_small = ttk.Checkbutton(
                conn_body,
                text="较小骨材连接至主要支撑构件或水密舱壁",
                variable=self.check_smaller_to_primary_var
            )
        chk_small.grid(row=1, column=0, padx=4, pady=4, sticky="w")

        # 提示标签
        tip_text = "注：本页面仅校核实际净厚度 (Net Scantlings)。腐蚀裕量与工程选用毛厚度请在端部肘板设计模块查阅。"
        if CTK_AVAILABLE:
            lbl_tip = ctk.CTkLabel(
                conn_body,
                text=tip_text,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
                text_color=("gray45", "gray65"),
                wraplength=440,
                justify="left"
            )
        else:
            lbl_tip = ttk.Label(conn_body, text=tip_text, foreground="#666666", wraplength=440)
        lbl_tip.grid(row=2, column=0, padx=4, pady=(2, 4), sticky="w")

        # ====================================================================
        # 右栏 卡片 6: 现有设计合规校核结果 (Compliance Verification)
        # ====================================================================
        res_card = CTkCard(right, text="6. 现有设计合规校核结果 (Compliance Verification)") if CTK_AVAILABLE else ttk.LabelFrame(right, text="6. 现有设计合规校核结果 (Compliance Verification)", padding=8)
        res_card.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        res_body = res_card.body if CTK_AVAILABLE else res_card
        res_body.columnconfigure(0, weight=1)

        self.check_overall_var = tk.StringVar(
            value="请输入设计基准与实际肘板几何尺寸，然后点击右上方【执行计算】按钮进行校核。"
        )
        if CTK_AVAILABLE:
            self.check_overall_label = ctk.CTkLabel(
                res_body,
                textvariable=self.check_overall_var,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
                text_color=("#1e40af", "#60a5fa"),
                wraplength=450,
                justify="left"
            )
        else:
            self.check_overall_label = ttk.Label(
                res_body,
                textvariable=self.check_overall_var,
                font=("TkDefaultFont", 11, "bold"),
            )
        self.check_overall_label.pack(anchor="w", padx=6, pady=(0, 6))

        self.check_cards = ctk.CTkFrame(res_body, fg_color="transparent") if CTK_AVAILABLE else ttk.Frame(res_body)
        self.check_cards.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self.check_cards.columnconfigure(0, weight=1)

        # 初始视图状态同步
        self.check_basis_source_changed()
        self.check_profile_changed()
        self.check_edge_mode_changed()
        self.check_edge_profile_changed()

    def _on_source_seg_change(self, val):
        if "截面" in val:
            self.check_basis_source_var.set("section")
        else:
            self.check_basis_source_var.set("direct")
        self.check_basis_source_changed()

    def check_basis_source_changed(self):
        is_sec = self.check_basis_source_var.get() == "section"
        if is_sec:
            self.check_direct_basis_frame.grid_remove()
            self.check_section_basis_frame.grid(row=2, column=0, sticky="ew", pady=2)
        else:
            self.check_section_basis_frame.grid_remove()
            self.check_direct_basis_frame.grid(row=1, column=0, sticky="ew", pady=2)

    def check_profile_changed(self, _event=None):
        prof = self.check_profile_var.get()
        enabled = any(k in prof for k in ["Angle", "角钢", "T-bars", "T型钢"])
        for widget in (self.checkBf, self.checkTf):
            widget.configure(state="normal" if enabled else "disabled")

    def check_edge_mode_changed(self, _event=None):
        mode = self.check_edge_arrangement_var.get()
        if "焊接" in mode or "Welded" in mode:
            self.check_edge_card.grid()
        else:
            self.check_edge_card.grid_remove()

    def check_edge_profile_changed(self, _event=None):
        ep = self.check_edge_profile_var.get()
        has_flange = any(k in ep for k in ["Angle", "角钢", "T-bars", "T型钢"])
        for widget in (self.checkEdgeBfOut, self.checkEdgeTf):
            widget.configure(state="normal" if has_flange else "disabled")

    def _read_check_basis(self):
        if self.check_basis_source_var.get() == "direct":
            zreq = self.get_val(self.checkZreq)
            hstf = self.get_val(self.checkHstf)
            tw = self.get_val(self.checkTwBasis)
        else:
            profile = self.check_profile_var.get()
            ptype_id = CHECK_PROFILE_TYPES.get(profile, 3)
            data = StiffenerInput(
                profile_type=ptype_id,
                b=self.get_val(self.checkB),
                tp=self.get_val(self.checkTp),
                hw_input=self.get_val(self.checkHw),
                tw_input=self.get_val(self.checkTw),
                bf_input=self.get_val(self.checkBf),
                tf_input=self.get_val(self.checkTf),
            )
            if min(data.b, data.tp, data.hw_input, data.tw_input) <= 0:
                raise ValueError("带板尺寸与骨材主要尺寸必须为正数！")
            if data.profile_type in (1, 2) and min(data.bf_input, data.tf_input) <= 0:
                raise ValueError("对于角钢或T型钢，面板宽度 bf 与面板厚度 tf 必须大于 0！")
            section = calculate_section_properties(data)
            zreq = section.section_modulus
            hstf = stiffener_height(data)
            tw = section.tw
            self.set_val(self.checkCalculatedZ, zreq)
            self.set_val(self.checkCalculatedHstf, hstf)
        if min(zreq, hstf, tw) <= 0:
            raise ValueError("所需剖面模数 Zreq、骨材高度 hstf 及腹板厚度 tw 必须大于 0！")
        return zreq, hstf, tw

    def load_check_basis_from_minimum_design(self):
        try:
            data = self.read_stiffener_input()
            section = self.calculate_section_properties(data)
            zreq = self.section_modulus_for_bracket(section)
            hstf = self.design_stiffener_height(data, section)
            tw = self.design_stiffener_web_thickness(section)
            if min(zreq, hstf, tw) <= 0:
                raise ValueError("请先在【端部肘板设计】模块完成骨材参数输入与计算！")
            self.check_basis_source_var.set("direct")
            if hasattr(self, 'check_source_seg'):
                self.check_source_seg.set("直接输入参数 (Direct)")
            self.check_basis_source_changed()
            self.set_val(self.checkZreq, zreq)
            self.set_val(self.checkHstf, hstf)
            self.set_val(self.checkTwBasis, tw)
            self.set_val(
                self.checkRuleLength, self.get_val(self.ruleLengthEditField)
            )
            self.check_location_var.set(self.end_bracket_location_var.get())
            material = self.read_material_input()
            self.set_val(self.check_stiffener_reh, material.stiffener_reh)
            self.set_val(self.check_bracket_reh, material.bracket_reh)
            self.set_val(self.checkEdgeReh, material.edge_reh)
            code = self.end_connection_selector.get_connection_type()
            self.check_connection_selector.connection_var.set(code)
            self.check_connection_selector.connection_display_var.set(
                CONNECTION_LABELS.get(code, code)
            )
            self.check_connection_selector._selection_changed()
            self.check_smaller_to_primary_var.set(
                self.smaller_stiffener_to_primary_var.get()
            )
            self.check_compression_var.set(
                self.apply_compression_buckling_var.get()
            )
            messagebox.showinfo(
                "基准载入成功",
                "已成功从【端部肘板设计】模块载入设计基准参数！\n请输入实际肘板尺寸后点击校核按钮。",
            )
        except (AttributeError, ValueError) as exc:
            messagebox.showerror("载入失败", str(exc))

    @staticmethod
    def _check_row(group, item, requirement, actual, passed, note=""):
        return {
            "group": group,
            "item": item,
            "requirement": requirement,
            "actual": actual,
            "passed": bool(passed),
            "note": note,
        }

    def check_existing_design(self, show_dialog=True):
        try:
            zreq, hstf, stiffener_tw = self._read_check_basis()
            rule_length = self.get_val(self.checkRuleLength)
            stiffener_reh = self.get_val(self.check_stiffener_reh)
            bracket_reh = self.get_val(self.check_bracket_reh)
            tb = self.get_val(self.checkActualTb)
            support_arm = self.get_val(self.checkActualSupportArm)
            extension = self.get_val(self.checkActualExtension)
            lb = math.hypot(support_arm, extension)
            db = support_arm * extension / lb if lb > 0 else 0.0
            self.set_val(self.checkActualLb, lb)
            self.set_val(self.checkActualDb, db)
            if min(
                rule_length,
                stiffener_reh,
                bracket_reh,
                tb,
                support_arm,
                extension,
            ) <= 0:
                raise ValueError("规范船长、材料屈服极限及实际肘板尺寸（厚度 tb、短臂 x、长臂 y）均必须大于 0！")

            connection = self.check_connection_selector.get_connection_type()
            raw_edge = self.check_edge_arrangement_var.get()
            edge_mode = CHECK_EDGE_MODE_MAP.get(raw_edge, raw_edge)
            has_edge = edge_mode != "Unstiffened edge"
            ratio = db / lb
            ratio_valid = 0.25 <= ratio <= 1.0
            coefficient_c = 70.0 if has_edge else (
                20.0 * ratio**2 + 16.0 if ratio_valid else 0.0
            )
            cbkt = 65.0 if has_edge else 70.0

            loc_val = CHECK_LOCATION_MAP.get(self.check_location_var.get(), self.check_location_var.get())
            location_tb = minimum_location_thickness(
                rule_length, loc_val
            )
            thickness_candidates = [("位置最小净板厚 (Location min)", location_tb)]
            if self.check_compression_var.get() and coefficient_c > 0:
                thickness_candidates.append(
                    (
                        "受压屈曲板厚 (Compression buckling)",
                        bracket_buckling_thickness(
                            db, coefficient_c, bracket_reh
                        ),
                    )
                )
            if connection == "d":
                thickness_candidates.append(
                    ("间断骨材腹板厚度 (Stiffener web tw)", stiffener_tw)
                )
            thickness_source, required_tb = max(
                thickness_candidates, key=lambda item: item[1]
            )

            formula_lbkt = formula_arm_length(cbkt, zreq, tb)
            connection_lbkt = minimum_connection_arm(
                hstf,
                connection,
                self.check_smaller_to_primary_var.get(),
            )
            required_lbkt = max(formula_lbkt, connection_lbkt)
            required_effective_leg = max(0.0, required_lbkt - hstf)
            support_direction_arm = hstf + support_arm
            stiffener_direction_arm = hstf + extension

            rows = [
                self._check_row(
                    "肘板净厚度要求 (Bracket Thickness)",
                    "肘板净厚度 tb",
                    f"≥ {required_tb:.2f} mm",
                    f"{tb:.2f} mm",
                    tb + 1e-9 >= required_tb,
                    f"控制准则: {thickness_source}",
                ),
                self._check_row(
                    "肘板有效臂长尺寸 (Bracket Size)",
                    "有效支撑臂长 x",
                    f"≥ {required_effective_leg:.2f} mm",
                    f"{support_arm:.2f} mm",
                    support_arm + 1e-9 >= required_effective_leg,
                    f"公式要求臂长 lbkt = {formula_lbkt:.2f} mm; 连接最小要求 = {connection_lbkt:.2f} mm (x_req = lbkt - hstf)",
                ),
                self._check_row(
                    "肘板有效臂长尺寸 (Bracket Size)",
                    "有效骨材延伸臂长 y",
                    f"≥ {required_effective_leg:.2f} mm",
                    f"{extension:.2f} mm",
                    extension + 1e-9 >= required_effective_leg,
                    "依据 DNV 图 4(c)/(d): y ≥ lbkt - hstf",
                ),
                self._check_row(
                    "肘板有效臂长尺寸 (Bracket Size)",
                    "长短臂有效比例 y / x",
                    "y / x ≥ 1.0",
                    f"{extension / support_arm:.3f}",
                    extension + 1e-9 >= support_arm,
                    "规范定向肘板要求长臂 y 不得小于短臂 x",
                ),
                self._check_row(
                    "自由边比例与防屈曲 (Free Edge)",
                    "肘板高长比 db / lb",
                    "0.25 ~ 1.00",
                    f"{ratio:.3f}",
                    ratio_valid,
                    "db / lb 应在 0.25 至 1.00 规范范围内",
                ),
                self._check_row(
                    "自由边比例与防屈曲 (Free Edge)",
                    "自由边加强配置要求",
                    "lb ≤ 75 tb 或配置加强筋",
                    f"lb = {lb:.2f} mm; 75tb = {75 * tb:.2f} mm; {raw_edge}",
                    has_edge or lb <= 75.0 * tb + 1e-9,
                    "当直边长 lb > 75tb 时必须设置折边或焊接边缘加强筋",
                ),
            ]

            if self.check_unequal_arm_var.get():
                rows.extend(
                    [
                        self._check_row(
                            "不等臂尺寸要求 (Unequal Arms)",
                            "全臂长之和 (hstf+x) + (hstf+y)",
                            f"> {2.0 * required_lbkt:.2f} mm",
                            f"{support_direction_arm + stiffener_direction_arm:.2f} mm",
                            support_direction_arm + stiffener_direction_arm
                            > 2.0 * required_lbkt + 1e-9,
                            "DNV [3.2.5] 严格要求不等臂全长之和大于 2 * lbkt",
                        ),
                        self._check_row(
                            "不等臂尺寸要求 (Unequal Arms)",
                            "支撑方向全臂长 hstf + x",
                            f"≥ {0.8 * required_lbkt:.2f} mm",
                            f"{support_direction_arm:.2f} mm",
                            support_direction_arm + 1e-9
                            >= 0.8 * required_lbkt,
                            "单臂下限不得小于 0.8 * lbkt",
                        ),
                        self._check_row(
                            "不等臂尺寸要求 (Unequal Arms)",
                            "骨材方向全臂长 hstf + y",
                            f"≥ {0.8 * required_lbkt:.2f} mm",
                            f"{stiffener_direction_arm:.2f} mm",
                            stiffener_direction_arm + 1e-9
                            >= 0.8 * required_lbkt,
                            "单臂下限不得小于 0.8 * lbkt",
                        ),
                    ]
                )

            if connection == "d":
                rows.append(
                    self._check_row(
                        "材料屈服极限匹配 (Materials)",
                        "肘板材料屈服极限 ReH",
                        f"≥ 骨材 ReH {stiffener_reh:.0f} N/mm²",
                        f"{bracket_reh:.0f} N/mm²",
                        bracket_reh + 1e-9 >= stiffener_reh,
                        "错位搭接构造中，肘板强度不得低于被连接骨材强度",
                    )
                )

            if edge_mode == "Welded edge stiffener":
                edge_reh = self.get_val(self.checkEdgeReh)
                actual_hw = self.get_val(self.checkEdgeHw)
                actual_tw = self.get_val(self.checkEdgeTw)
                if min(edge_reh, actual_hw, actual_tw) <= 0:
                    raise ValueError(
                        "请完整输入焊接边缘加强筋的 ReH、实际腹板高 hw 与净厚 tw！"
                    )
                height_from_z = end_bracket_edge_web_height_from_z(zreq)
                height_from_lb = edge_web_height(lb, edge_reh, "end")
                required_hw = max(height_from_z, height_from_lb)
                ep_raw = self.check_edge_profile_var.get()
                ep_canon = CHECK_EDGE_PROFILE_MAP.get(ep_raw, ep_raw)
                cw, cf = EDGE_PROFILE_COEFFICIENTS[ep_canon]
                required_edge_tw = edge_web_thickness(
                    actual_hw, cw, edge_reh
                )
                rows.extend(
                    [
                        self._check_row(
                            "边缘加强筋校核 (Edge Stiffener)",
                            "加强筋腹板净高 hw",
                            f"≥ {required_hw:.2f} mm",
                            f"{actual_hw:.2f} mm",
                            actual_hw + 1e-9 >= required_hw,
                            f"基于模数要求 = {height_from_z:.2f} mm; 基于长宽比 = {height_from_lb:.2f} mm",
                        ),
                        self._check_row(
                            "边缘加强筋校核 (Edge Stiffener)",
                            "加强筋腹板净厚 tw",
                            f"≥ {required_edge_tw:.2f} mm",
                            f"{actual_tw:.2f} mm",
                            actual_tw + 1e-9 >= required_edge_tw,
                            f"腹板细长比系数 Cw = {cw:g}",
                        ),
                        self._check_row(
                            "材料屈服极限匹配 (Materials)",
                            "边缘加强筋材料屈服极限",
                            f"≥ 肘板 ReH {bracket_reh:.0f} N/mm²",
                            f"{edge_reh:.0f} N/mm²",
                            edge_reh + 1e-9 >= bracket_reh,
                            "加强筋材料等级不应低于肘板基体",
                        ),
                    ]
                )
                if cf > 0:
                    bf_out = self.get_val(self.checkEdgeBfOut)
                    actual_tf = self.get_val(self.checkEdgeTf)
                    if min(bf_out, actual_tf) <= 0:
                        raise ValueError(
                            "对于角钢或T型钢边缘加强筋，请提供 bf,out 与面板净厚 tf！"
                        )
                    required_tf = edge_flange_thickness(
                        bf_out, cf, edge_reh
                    )
                    rows.append(
                        self._check_row(
                            "边缘加强筋校核 (Edge Stiffener)",
                            "加强筋面板净厚 tf",
                            f"≥ {required_tf:.2f} mm",
                            f"{actual_tf:.2f} mm",
                            actual_tf + 1e-9 >= required_tf,
                            f"面板细长比系数 Cf = {cf:g}; bf,out = {bf_out:.2f} mm",
                        )
                    )
            elif edge_mode == "Flanged / bent edge":
                rows.append(
                    self._check_row(
                        "自由边与防屈曲 (Free Edge)",
                        "折边/翻边面板构造",
                        "满足 DNV 工艺要求",
                        "已设置为折边自由边",
                        True,
                        "折边可视为连续支撑，具体翻边宽度与折角应符合造船工艺标准",
                    )
                )

            self.render_check_results(rows, coefficient_c, cbkt)
        except ValueError as exc:
            if show_dialog:
                try:
                    messagebox.showerror("校核异常", str(exc))
                except Exception:
                    pass

    def render_check_results(self, rows, coefficient_c, cbkt):
        for child in self.check_cards.winfo_children():
            child.destroy()
        failures = sum(not row["passed"] for row in rows)
        overall = failures == 0
        if overall:
            self.check_overall_var.set(
                f"✅【全部合格 PASS】所有规范校核项均满足要求！ (系数 C = {coefficient_c:.2f}, cbkt = {cbkt:.0f})"
            )
            if CTK_AVAILABLE and hasattr(self, 'check_overall_label'):
                self.check_overall_label.configure(text_color=("#15803d", "#4ade80"))
        else:
            self.check_overall_var.set(
                f"❌【未满足要求 FAIL】存在 {failures} 项指标不满足规范要求！ (系数 C = {coefficient_c:.2f}, cbkt = {cbkt:.0f})"
            )
            if CTK_AVAILABLE and hasattr(self, 'check_overall_label'):
                self.check_overall_label.configure(text_color=("#b91c1c", "#f87171"))

        groups = []
        for row in rows:
            if row["group"] not in groups:
                groups.append(row["group"])

        for group_index, group_name in enumerate(groups):
            if CTK_AVAILABLE:
                card = ctk.CTkFrame(
                    self.check_cards,
                    corner_radius=10,
                    fg_color=("#ffffff", "#21252b"),
                    border_width=1,
                    border_color=("#e2e8f0", "#2d3748")
                )
                card.grid(row=group_index, column=0, sticky="ew", padx=2, pady=4)
                card.columnconfigure(1, weight=1)

                lbl_grp = ctk.CTkLabel(
                    card, text=f"■ {group_name}",
                    font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
                    text_color=("#0284c7", "#38bdf8")
                )
                lbl_grp.grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 4))
            else:
                card = ttk.LabelFrame(self.check_cards, text=group_name, padding=(10, 6))
                card.grid(row=group_index, column=0, sticky="ew", pady=4)
                card.columnconfigure(1, weight=1)

            group_rows = [row for row in rows if row["group"] == group_name]
            for row_index, result in enumerate(group_rows):
                base_r = row_index * 2 + (1 if CTK_AVAILABLE else 0)
                is_ok = result["passed"]
                if CTK_AVAILABLE:
                    badge = ctk.CTkLabel(
                        card,
                        text=" 合格 PASS " if is_ok else " 不合格 FAIL ",
                        font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
                        fg_color=("#dcfce7", "#14532d") if is_ok else ("#fee2e2", "#7f1d1d"),
                        text_color=("#15803d", "#86efac") if is_ok else ("#b91c1c", "#fca5a5"),
                        corner_radius=4,
                        width=85,
                        height=26
                    )
                    badge.grid(row=base_r, column=0, padx=(10, 8), pady=3, sticky="w")

                    ctk.CTkLabel(
                        card,
                        text=result["item"],
                        font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
                        anchor="w"
                    ).grid(row=base_r, column=1, sticky="w")

                    ctk.CTkLabel(
                        card,
                        text=f"规范要求: {result['requirement']}   实际值: {result['actual']}",
                        font=ctk.CTkFont(family="Consolas", size=13),
                        text_color=("#1f2937", "#e2e8f0"),
                        anchor="e"
                    ).grid(row=base_r, column=2, padx=10, sticky="e")

                    if result["note"]:
                        ctk.CTkLabel(
                            card,
                            text=f"↳ 说明: {result['note']}",
                            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
                            text_color=("#64748b", "#94a3b8"),
                            wraplength=450,
                            anchor="w",
                            justify="left"
                        ).grid(row=base_r + 1, column=1, columnspan=2, sticky="w", padx=(0, 10), pady=(0, 6))
                else:
                    status = "PASS" if is_ok else "FAIL"
                    color = "#157f3b" if is_ok else "#b42318"
                    ttk.Label(
                        card, text=status, foreground=color,
                        font=("TkDefaultFont", 10, "bold"),
                    ).grid(row=base_r, column=0, padx=(0, 10), sticky="w")
                    ttk.Label(
                        card, text=result["item"],
                        font=("TkDefaultFont", 10, "bold"),
                    ).grid(row=base_r, column=1, sticky="w")
                    ttk.Label(
                        card,
                        text=f"要求: {result['requirement']}    实际: {result['actual']}",
                    ).grid(row=base_r, column=2, padx=10, sticky="e")
                    if result["note"]:
                        ttk.Label(
                            card, text=result["note"], foreground="#555555",
                            wraplength=850,
                        ).grid(
                            row=base_r + 1,
                            column=1,
                            columnspan=2,
                            sticky="w",
                            pady=(0, 4),
                        )

    evaluate_compliance_check = check_existing_design
    CheckExistingDesignButtonPushed = check_existing_design
