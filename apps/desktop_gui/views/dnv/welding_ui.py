"""
DNV-RU-SHIP Pt.3 Ch.13 船体结构焊接规范交互面板 (Welding UI)
=============================================================================
规范依据:
  DNV-RU-SHIP Pt.3 Ch.13:
    [1.1], [2.2], [2.3], [2.5] 常规角焊缝尺寸校核与深熔折减 (General Fillet Weld)
    [2.5.6], [2.5.7] & Ch.3 Sec.7 [1.2] 扶强材与 PSM 相交连接焊缝及载荷推导 (Stiffener & PSM Connection)
    [2.6] 角焊缝应力直接计算与等效应力验算 (Direct Calculation of Weld Connections)
    [3.2], [4], [5] 专项构件与节点构造焊缝 (Special Details: Taper, Lapped, Slot, Bilge Keels, Pillars, Rudder)
    [2.4] 焊缝形式与熔透等级决策看门狗 (Weld Joint Type & Penetration Decision)

架构特性:
  1. 继承 ctk.CTkFrame，100% 遵循 IShipCalcModule 规范契约；
  2. 支持 5 个专业子模块 Tab 切换；
  3. 支持全局主尺度参数 (L, k, ReH) 自动同步只读高亮；
  4. 支持 export_inputs / import_inputs 方案保存与读取；
  5. 嵌入 mandatory_checklist 与 guidance 规范解读。
"""

import math
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, Dict, Any, List

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False

from core.rules.dnv.welding_rules import (
    calculate_weld_general,
    calculate_weld_stiffener_psm,
    calculate_weld_direct_calc,
    calculate_weld_special_details,
    calculate_weld_joint_decision,
)

# 导入通用数据辅助函数
try:
    from apps.desktop_gui.data_bus import safe_float, safe_set_entry, safe_set_var, apply_synced_style
except Exception:
    def safe_float(val: Any, default: float = 0.0) -> float:
        try:
            return float(val) if val is not None else default
        except (ValueError, TypeError):
            return default

    def safe_set_entry(entry_widget: Any, value: Any, readonly: bool = False) -> None:
        if entry_widget is None:
            return
        try:
            if hasattr(entry_widget, "configure"):
                entry_widget.configure(state="normal")
            entry_widget.delete(0, tk.END)
            entry_widget.insert(0, str(value))
            if readonly and hasattr(entry_widget, "configure"):
                entry_widget.configure(state="readonly")
        except Exception:
            pass

    def safe_set_var(var: Any, value: Any) -> None:
        if var is not None and hasattr(var, "set"):
            var.set(value)

    def apply_synced_style(widget: Any, is_synced: bool = True) -> None:
        if widget and hasattr(widget, "configure"):
            color = "#1f3a52" if is_synced else "#2b2b2b"
            try:
                widget.configure(fg_color=color)
            except Exception:
                pass


class WeldingUI(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """DNV 船体结构焊接规范综合计算主面板"""

    def __init__(self, parent: Any, *args, **kwargs):
        kwargs.setdefault("fg_color", ("#ffffff", "#242424"))
        super().__init__(parent, *args, **kwargs)
        self.global_params: Dict[str, Any] = {}
        self._entries: Dict[str, Any] = {}
        self._vars: Dict[str, Any] = {}
        self._result_labels: Dict[str, Any] = {}

        self._build_ui()

    def _build_ui(self):
        # 顶部标题栏
        title_frame = ctk.CTkFrame(self, fg_color="transparent")
        title_frame.pack(fill="x", padx=16, pady=(12, 6))

        title_lbl = ctk.CTkLabel(
            title_frame,
            text="DNV-RU-SHIP Pt.3 Ch.13 船体结构焊接计算与合规审查",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=16, weight="bold"),
            text_color=("#0f172a", "#f1f5f9"),
            anchor="w"
        )
        title_lbl.pack(side="left")

        # 核心视图容器 (完全摒弃选项卡，改由左侧三级导航树直接驱动子视图)
        self.view_container = ctk.CTkFrame(self, fg_color="transparent")
        self.view_container.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

        # 5 个独立滚动子页面 (纯白无外边框)
        self.tab_general = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_psm = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_direct = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_special = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_decision = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)

        self.subpages = {
            "dnv_weld_general": self.tab_general,
            "dnv_weld_stiffener_psm": self.tab_psm,
            "dnv_weld_direct_calc": self.tab_direct,
            "dnv_weld_special_details": self.tab_special,
            "dnv_weld_joint_decision": self.tab_decision,
        }
        self.current_subpage = None

        self._build_tab_general()
        self._build_tab_psm()
        self._build_tab_direct()
        self._build_tab_special()
        self._build_tab_decision()

        # 默认展示常规角焊缝
        self.select_subpage("dnv_weld_general")

    # -------------------------------------------------------------------------
    # 复合模块三级导航子视图平滑切换
    # -------------------------------------------------------------------------
    _TAB_MAP = {
        "dnv_weld_general": "dnv_weld_general",
        "dnv_weld_stiffener_psm": "dnv_weld_stiffener_psm",
        "dnv_weld_direct_calc": "dnv_weld_direct_calc",
        "dnv_weld_special_details": "dnv_weld_special_details",
        "dnv_weld_joint_decision": "dnv_weld_joint_decision",
        "1.常规角焊缝": "dnv_weld_general",
        "2.PSM相交连接": "dnv_weld_stiffener_psm",
        "3.焊缝应力直接计算": "dnv_weld_direct_calc",
        "4.专项构件构造": "dnv_weld_special_details",
        "5.焊缝形式计算": "dnv_weld_joint_decision",
        "5.焊缝形式看门狗": "dnv_weld_joint_decision",
    }
    _REVERSE_TAB_MAP = _TAB_MAP

    def select_tab(self, target: Any) -> None:
        """根据模块 key 或选项卡名称激活对应子视图（兼容旧接口）"""
        self.select_subpage(target)

    def select_subpage(self, target: Any) -> None:
        """根据三级功能节点 key 平滑切换右侧子页面"""
        key = self._TAB_MAP.get(target, target)
        if key not in self.subpages:
            key = "dnv_weld_general"
        target_subpage = self.subpages[key]
        if self.current_subpage is target_subpage:
            return
        if self.current_subpage is not None:
            self.current_subpage.grid_remove()
        self.current_subpage = target_subpage
        target_subpage.grid(row=0, column=0, sticky="nsew")

    # =========================================================================
    # Tab 1: 常规角焊缝尺寸校核
    # =========================================================================
    def _build_tab_general(self):
        tab = self.tab_general
        ctk.CTkLabel(
            tab,
            text="【常规角焊缝尺寸与合规校核 (DNV Pt.3 Ch.13 Sec.1 [2.5])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        # 参数输入区
        in_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        in_grp.pack(fill="x", padx=10, pady=5)

        # 构件类型
        ctk.CTkLabel(in_grp, text="构件类型:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=8, pady=6, sticky="e")
        self._vars["gen_member_type"] = ctk.StringVar(value="general_strength_member")
        ctk.CTkComboBox(
            in_grp,
            variable=self._vars["gen_member_type"],
            values=[
                "general_strength_member", "general_light_member", "bottom_shell_girder",
                "bottom_shell_floor", "side_shell_web_frame", "side_shell_longitudinal",
                "watertight_boundary", "tank_boundary", "machinery_bedplate_girder", "rudder_internal_web"
            ],
            width=220,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        ).grid(row=1, column=1, padx=8, pady=6, sticky="w")

        # 建造厚度
        ctk.CTkLabel(in_grp, text="建造厚度 t (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=8, pady=6, sticky="e")
        self._entries["gen_t_as_built"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["gen_t_as_built"].insert(0, "12.0")
        self._entries["gen_t_as_built"].grid(row=1, column=3, padx=8, pady=6, sticky="w")

        # 介质类型
        ctk.CTkLabel(in_grp, text="舱室介质类型:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, padx=8, pady=6, sticky="e")
        self._vars["gen_tank_type"] = ctk.StringVar(value="elsewhere")
        ctk.CTkComboBox(
            in_grp,
            variable=self._vars["gen_tank_type"],
            values=["elsewhere", "liquid_cargo_tank", "ballast_tank", "dry_bulk_hold", "bilge_well", "membrane_tank_boundary"],
            width=220,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        ).grid(row=2, column=1, padx=8, pady=6, sticky="w")

        # 焊接形式
        ctk.CTkLabel(in_grp, text="角焊类型:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=2, padx=8, pady=6, sticky="e")
        self._vars["gen_weld_type"] = ctk.StringVar(value="double_continuous")
        ctk.CTkComboBox(
            in_grp,
            variable=self._vars["gen_weld_type"],
            values=["double_continuous", "intermittent", "single_continuous"],
            width=180,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        ).grid(row=2, column=3, padx=8, pady=6, sticky="w")

        # 坡口形式
        ctk.CTkLabel(in_grp, text="边缘坡口:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=0, padx=8, pady=6, sticky="e")
        self._vars["gen_bevelling_type"] = ctk.StringVar(value="none")
        ctk.CTkComboBox(
            in_grp,
            variable=self._vars["gen_bevelling_type"],
            values=["none", "partial_penetration"],
            width=220,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        ).grid(row=3, column=1, padx=8, pady=6, sticky="w")

        # 钝边尺寸
        ctk.CTkLabel(in_grp, text="钝边 f (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=2, padx=8, pady=6, sticky="e")
        self._entries["gen_f_root_face"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["gen_f_root_face"].insert(0, "3.0")
        self._entries["gen_f_root_face"].grid(row=3, column=3, padx=8, pady=6, sticky="w")

        # 材料系数 k
        ctk.CTkLabel(in_grp, text="材料系数 k:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=4, column=0, padx=8, pady=6, sticky="e")
        self._entries["gen_k"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["gen_k"].insert(0, "1.0")
        self._entries["gen_k"].grid(row=4, column=1, padx=8, pady=6, sticky="w")

        # 焊材屈服强度
        ctk.CTkLabel(in_grp, text="焊材 ReH_weld (MPa):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=4, column=2, padx=8, pady=6, sticky="e")
        self._entries["gen_ReH_weld"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["gen_ReH_weld"].insert(0, "0.0")
        self._entries["gen_ReH_weld"].grid(row=4, column=3, padx=8, pady=6, sticky="w")

        # 实选焊脚
        ctk.CTkLabel(in_grp, text="实选焊脚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=5, column=0, padx=8, pady=6, sticky="e")
        self._entries["gen_t_leg_actual"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["gen_t_leg_actual"].insert(0, "5.0")
        self._entries["gen_t_leg_actual"].grid(row=5, column=1, padx=8, pady=6, sticky="w")

        # 计算按钮
        btn_calc = ctk.CTkButton(in_grp, text="⚡ 开始常规角焊缝校核", command=self._on_calc_general, width=180, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        btn_calc.grid(row=5, column=2, columnspan=2, padx=8, pady=10, sticky="w")

        # 输出结果区
        out_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        out_grp.pack(fill="x", padx=10, pady=(6, 12))
        self._result_labels["gen_summary"] = ctk.CTkLabel(
            out_grp,
            text="等待执行计算...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            justify="left",
            anchor="w"
        )
        self._result_labels["gen_summary"].pack(fill="x", padx=14, pady=12)

    def _on_calc_general(self):
        try:
            res = calculate_weld_general(
                member_type=self._vars["gen_member_type"].get(),
                t_as_built=safe_float(self._entries["gen_t_as_built"].get(), 12.0),
                tank_type=self._vars["gen_tank_type"].get(),
                weld_type=self._vars["gen_weld_type"].get(),
                bevelling_type=self._vars["gen_bevelling_type"].get(),
                f_root_face=safe_float(self._entries["gen_f_root_face"].get(), 3.0),
                k=safe_float(self._entries["gen_k"].get(), 1.0),
                ReH_weld=safe_float(self._entries["gen_ReH_weld"].get(), 0.0),
                t_leg_actual=safe_float(self._entries["gen_t_leg_actual"].get(), 0.0),
            )
            status_text = "✅ 合格 (COMPLIANT)" if res.is_compliant else ("❌ 不合格 (NON_COMPLIANT)" if res.is_compliant is False else "待验算")
            txt = (
                f"【常规角焊缝计算结果】\n"
                f"• 环境系数 fc: {res.f_c:.2f} | 强度系数 f_yd: {res.f_yd:.4f} | 间隙裕量 t_gap: {res.t_gap:.2f} mm\n"
                f"• 计算焊脚尺寸 t_leg,req : {res.t_leg_req:.2f} mm (焊喉要求: {res.t_throat_req:.2f} mm)\n"
                f"• Table 2 最小焊脚限制 : {res.t_leg_min:.2f} mm\n"
                f"• 实选焊脚校核状态    : {status_text} (实选: {res.t_leg_actual} mm)\n"
            )
            if res.mandatory_checklist:
                txt += "\n【强制性条款 Checklist】:\n"
                for chk in res.mandatory_checklist:
                    txt += f"  [{chk.get('status')}] {chk.get('clause')}: {chk.get('detail')}\n"
            self._result_labels["gen_summary"].configure(text=txt)
        except Exception as e:
            messagebox.showerror("计算异常", str(e))

    # =========================================================================
    # Tab 2: 扶强材与主支撑构件 (PSM) 相交连接
    # =========================================================================
    def _build_tab_psm(self):
        tab = self.tab_psm
        ctk.CTkLabel(
            tab,
            text="【扶强材与主要支撑构件(PSM)相交连接 (DNV Pt.3 Ch.3 Sec.7 [1.2] & Ch.13 [2.5.6])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        in_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        in_grp.pack(fill="x", padx=10, pady=5)

        # P1, P2
        ctk.CTkLabel(in_grp, text="侧压力 P1 (kN/m²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=8, pady=6, sticky="e")
        self._entries["psm_P1"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_P1"].insert(0, "50.0")
        self._entries["psm_P1"].grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="侧压力 P2 (kN/m²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=8, pady=6, sticky="e")
        self._entries["psm_P2"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_P2"].insert(0, "50.0")
        self._entries["psm_P2"].grid(row=1, column=3, padx=8, pady=6, sticky="w")

        # S1, S2
        ctk.CTkLabel(in_grp, text="PSM 跨距 S1 (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, padx=8, pady=6, sticky="e")
        self._entries["psm_S1"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_S1"].insert(0, "2.4")
        self._entries["psm_S1"].grid(row=2, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="PSM 跨距 S2 (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=2, padx=8, pady=6, sticky="e")
        self._entries["psm_S2"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_S2"].insert(0, "2.4")
        self._entries["psm_S2"].grid(row=2, column=3, padx=8, pady=6, sticky="w")

        # s1, s2
        ctk.CTkLabel(in_grp, text="骨材间距 s1 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=0, padx=8, pady=6, sticky="e")
        self._entries["psm_s1"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_s1"].insert(0, "800.0")
        self._entries["psm_s1"].grid(row=3, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="骨材间距 s2 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=2, padx=8, pady=6, sticky="e")
        self._entries["psm_s2"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_s2"].insert(0, "800.0")
        self._entries["psm_s2"].grid(row=3, column=3, padx=8, pady=6, sticky="w")

        # 腹板净厚度与截面积
        ctk.CTkLabel(in_grp, text="PSM 腹板净厚 tw (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=4, column=0, padx=8, pady=6, sticky="e")
        self._entries["psm_tw"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_tw"].insert(0, "12.0")
        self._entries["psm_tw"].grid(row=4, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="防倾筋截面 Aw (cm²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=4, column=2, padx=8, pady=6, sticky="e")
        self._entries["psm_Aw"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_Aw"].insert(0, "20.0")
        self._entries["psm_Aw"].grid(row=4, column=3, padx=8, pady=6, sticky="w")

        # 实选剪切焊脚与防倾筋焊脚
        ctk.CTkLabel(in_grp, text="实选剪切焊脚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=5, column=0, padx=8, pady=6, sticky="e")
        self._entries["psm_leg_s_act"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_leg_s_act"].insert(0, "5.0")
        self._entries["psm_leg_s_act"].grid(row=5, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="实选防倾筋焊脚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=5, column=2, padx=8, pady=6, sticky="e")
        self._entries["psm_leg_w_act"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["psm_leg_w_act"].insert(0, "5.0")
        self._entries["psm_leg_w_act"].grid(row=5, column=3, padx=8, pady=6, sticky="w")

        btn_calc_psm = ctk.CTkButton(in_grp, text="⚡ 开始相交连接计算", command=self._on_calc_psm, width=180, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        btn_calc_psm.grid(row=6, column=1, columnspan=2, padx=8, pady=10)

        out_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        out_grp.pack(fill="x", padx=10, pady=(6, 12))
        self._result_labels["psm_summary"] = ctk.CTkLabel(
            out_grp,
            text="等待执行计算...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            justify="left",
            anchor="w"
        )
        self._result_labels["psm_summary"].pack(fill="x", padx=14, pady=12)

    def _on_calc_psm(self):
        try:
            res = calculate_weld_stiffener_psm(
                P_1=safe_float(self._entries["psm_P1"].get(), 50.0),
                P_2=safe_float(self._entries["psm_P2"].get(), 50.0),
                S_1=safe_float(self._entries["psm_S1"].get(), 2.4),
                S_2=safe_float(self._entries["psm_S2"].get(), 2.4),
                s_1=safe_float(self._entries["psm_s1"].get(), 800.0),
                s_2=safe_float(self._entries["psm_s2"].get(), 800.0),
                t_w_psm=safe_float(self._entries["psm_tw"].get(), 12.0),
                A_w=safe_float(self._entries["psm_Aw"].get(), 20.0),
                t_leg_s_actual=safe_float(self._entries["psm_leg_s_act"].get(), 0.0),
                t_leg_w_actual=safe_float(self._entries["psm_leg_w_act"].get(), 0.0),
            )
            txt = (
                f"【扶强材与PSM相交连接载荷与焊脚解析】\n"
                f"• 总传递载荷 W : {res.W:.2f} kN | 骨架比 alpha_a: {res.alpha_a:.4f}\n"
                f"• 剪力分配项 W1: {res.W_1:.2f} kN | 正应力分配项 W2: {res.W_2:.2f} kN\n"
                f"• 剪应力 tau_w  : {res.tau_w:.2f} MPa (许用: {res.tau_perm:.2f} MPa)\n"
                f"• 防倾筋应力 sigma_w : {res.sigma_w:.2f} MPa (许用: {res.sigma_perm:.2f} MPa)\n"
                f"• 剪切连接焊脚要求 t_leg-s : {res.t_leg_s_req:.2f} mm (上限: {res.t_leg_s_max:.2f} mm)\n"
                f"• 防倾筋连接焊脚要求 t_leg-w : {res.t_leg_w_req:.2f} mm (上限: {res.t_leg_w_max:.2f} mm)\n"
                f"• 全系统合规判定: {'✅ COMPLIANT' if res.is_compliant else '❌ NON_COMPLIANT'}\n"
            )
            if res.mandatory_checklist:
                txt += "\n【强制性条款 Checklist】:\n"
                for chk in res.mandatory_checklist:
                    txt += f"  [{chk.get('status')}] {chk.get('clause')}: {chk.get('detail')}\n"
            self._result_labels["psm_summary"].configure(text=txt)
        except Exception as e:
            messagebox.showerror("计算异常", str(e))

    # =========================================================================
    # Tab 3: 焊缝应力直接计算
    # =========================================================================
    def _build_tab_direct(self):
        tab = self.tab_direct
        ctk.CTkLabel(
            tab,
            text="【角焊缝焊喉截面应力直接验算 (DNV Pt.3 Ch.13 Sec.1 [2.6])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        in_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        in_grp.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(in_grp, text="板件建造厚度 t (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=8, pady=6, sticky="e")
        self._entries["dir_t"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dir_t"].insert(0, "14.0")
        self._entries["dir_t"].grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="实选焊喉厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=8, pady=6, sticky="e")
        self._entries["dir_throat"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dir_throat"].insert(0, "6.0")
        self._entries["dir_throat"].grid(row=1, column=3, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="轴向名义正应力 (MPa):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, padx=8, pady=6, sticky="e")
        self._entries["dir_sigma"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dir_sigma"].insert(0, "50.0")
        self._entries["dir_sigma"].grid(row=2, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="板内名义剪应力 (MPa):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=2, padx=8, pady=6, sticky="e")
        self._entries["dir_tau"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dir_tau"].insert(0, "30.0")
        self._entries["dir_tau"].grid(row=2, column=3, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="弯曲应力 sigma_b (MPa):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=0, padx=8, pady=6, sticky="e")
        self._entries["dir_sigma_b"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dir_sigma_b"].insert(0, "40.0")
        self._entries["dir_sigma_b"].grid(row=3, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="钢级:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=2, padx=8, pady=6, sticky="e")
        self._vars["dir_grade"] = ctk.StringVar(value="NV_36")
        ctk.CTkComboBox(in_grp, variable=self._vars["dir_grade"], values=["NV_NS", "NV_27S", "NV_32", "NV_36", "NV_40"], width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=3, column=3, padx=8, pady=6, sticky="w")

        btn_calc_dir = ctk.CTkButton(in_grp, text="⚡ 开始应力直接计算", command=self._on_calc_direct, width=180, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        btn_calc_dir.grid(row=4, column=1, columnspan=2, padx=8, pady=10)

        out_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        out_grp.pack(fill="x", padx=10, pady=(6, 12))
        self._result_labels["dir_summary"] = ctk.CTkLabel(
            out_grp,
            text="等待执行计算...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            justify="left",
            anchor="w"
        )
        self._result_labels["dir_summary"].pack(fill="x", padx=14, pady=12)

    def _on_calc_direct(self):
        try:
            res = calculate_weld_direct_calc(
                t_as_built=safe_float(self._entries["dir_t"].get(), 14.0),
                t_throat_actual=safe_float(self._entries["dir_throat"].get(), 6.0),
                sigma=safe_float(self._entries["dir_sigma"].get(), 50.0),
                tau=safe_float(self._entries["dir_tau"].get(), 30.0),
                sigma_b=safe_float(self._entries["dir_sigma_b"].get(), 40.0),
                steel_grade=self._vars["dir_grade"].get(),
            )
            txt = (
                f"【角焊缝应力直接计算结果 (Figure 9)】\n"
                f"• 焊边弯矩 Mp : {res.M_p:.2f} N·mm/mm\n"
                f"• 焊喉垂直正应力 sigma_perp : {res.sigma_perp:.2f} MPa (许用: {res.sigma_perp_perm:.2f} MPa)\n"
                f"• 焊喉平行剪应力 tau_parallel: {res.tau_parallel:.2f} MPa\n"
                f"• 焊喉等效应力 sigma_eq     : {res.sigma_eq:.2f} MPa (许用: {res.sigma_eq_perm:.2f} MPa)\n"
                f"• 强度校核判定             : {'✅ COMPLIANT' if res.is_compliant else '❌ NON_COMPLIANT'}\n"
            )
            self._result_labels["dir_summary"].configure(text=txt)
        except Exception as e:
            messagebox.showerror("计算异常", str(e))

    # =========================================================================
    # Tab 4: 专项构件构造
    # =========================================================================
    def _build_tab_special(self):
        tab = self.tab_special
        ctk.CTkLabel(
            tab,
            text="【专项构件与节点构造焊缝 (DNV Pt.3 Ch.13 Sec.1 [3.2], [4], [5])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        in_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        in_grp.pack(fill="x", padx=10, pady=5)

        # 削斜对接
        ctk.CTkLabel(in_grp, text="厚板厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=8, pady=6, sticky="e")
        self._entries["spec_t_thick"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["spec_t_thick"].insert(0, "16.0")
        self._entries["spec_t_thick"].grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="薄板厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=8, pady=6, sticky="e")
        self._entries["spec_t_thin"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["spec_t_thin"].insert(0, "10.0")
        self._entries["spec_t_thin"].grid(row=1, column=3, padx=8, pady=6, sticky="w")

        # 舭龙骨
        ctk.CTkLabel(in_grp, text="舭龙骨垫板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, padx=8, pady=6, sticky="e")
        self._entries["spec_t_ground"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["spec_t_ground"].insert(0, "14.0")
        self._entries["spec_t_ground"].grid(row=2, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="舭龙骨腹板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=2, padx=8, pady=6, sticky="e")
        self._entries["spec_t_bilge_web"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["spec_t_bilge_web"].insert(0, "12.0")
        self._entries["spec_t_bilge_web"].grid(row=2, column=3, padx=8, pady=6, sticky="w")

        btn_calc_spec = ctk.CTkButton(in_grp, text="⚡ 开始专项构造验算", command=self._on_calc_special, width=180, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        btn_calc_spec.grid(row=3, column=1, columnspan=2, padx=8, pady=10)

        out_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        out_grp.pack(fill="x", padx=10, pady=(6, 12))
        self._result_labels["spec_summary"] = ctk.CTkLabel(
            out_grp,
            text="等待执行计算...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            justify="left",
            anchor="w"
        )
        self._result_labels["spec_summary"].pack(fill="x", padx=14, pady=12)

    def _on_calc_special(self):
        try:
            res = calculate_weld_special_details(
                t_thick=safe_float(self._entries["spec_t_thick"].get(), 16.0),
                t_thin=safe_float(self._entries["spec_t_thin"].get(), 10.0),
                t_ground_bar=safe_float(self._entries["spec_t_ground"].get(), 14.0),
                t_bilge_web=safe_float(self._entries["spec_t_bilge_web"].get(), 12.0),
            )
            txt = (
                f"【专项构件与节点构造校核结果】\n"
                f"• 对接厚度差 Delta_t: {res.delta_t:.1f} mm -> 需做削斜: {res.taper_required} (最小削斜长: {res.min_taper_length:.1f} mm)\n"
                f"• 舭龙骨垫板要求焊脚 : {res.t_leg_ground_req:.1f} mm | 腹板要求焊脚: {res.t_leg_web_req:.1f} mm\n"
                f"• 舭龙骨对接止裂孔径 : >= {res.bilge_crack_hole_min_dia:.1f} mm\n"
                f"• 舵套筒肩部推荐圆角 : r >= {res.r_trunk_req:.1f} mm\n"
            )
            self._result_labels["spec_summary"].configure(text=txt)
        except Exception as e:
            messagebox.showerror("计算异常", str(e))

    # =========================================================================
    # Tab 5: 焊缝形式与熔透看门狗
    # =========================================================================
    def _build_tab_decision(self):
        tab = self.tab_decision
        ctk.CTkLabel(
            tab,
            text="【焊缝形式与熔透等级决策 (DNV Pt.3 Ch.13 Sec.1 [2.4])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        in_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        in_grp.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(in_grp, text="接头结构位置:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=8, pady=6, sticky="e")
        self._vars["dec_detail"] = ctk.StringVar(value="long_strength_general")
        ctk.CTkComboBox(
            in_grp,
            variable=self._vars["dec_detail"],
            values=[
                "long_strength_general", "deck_bottom_opening_06L",
                "outer_shell_abutting_panels",
                "inner_side_hopper_to_inner_bottom", "floor_to_margin_girder", "floor_hopper_to_curved_corner",
                "stool_to_inner_bottom_girder", "db_below_corrugated_stool", "corrugated_bhd_no_stool", "corrugated_bhd_to_stool_top",
                "crane_pedestals_deck", "propeller_shaft_brackets"
            ],
            width=260,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        ).grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="建造厚度 t (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=8, pady=6, sticky="e")
        self._entries["dec_t"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dec_t"].insert(0, "20.0")
        self._entries["dec_t"].grid(row=1, column=3, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(in_grp, text="实测坡口钝边 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, padx=8, pady=6, sticky="e")
        self._entries["dec_f"] = ctk.CTkEntry(in_grp, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self._entries["dec_f"].insert(0, "4.0")
        self._entries["dec_f"].grid(row=2, column=1, padx=8, pady=6, sticky="w")

        btn_calc_dec = ctk.CTkButton(in_grp, text="🛡️ 执行形式决策审查", command=self._on_calc_decision, width=180, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        btn_calc_dec.grid(row=2, column=2, columnspan=2, padx=8, pady=10)

        out_grp = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        out_grp.pack(fill="x", padx=10, pady=(6, 12))
        self._result_labels["dec_summary"] = ctk.CTkLabel(
            out_grp,
            text="等待执行决策...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            justify="left",
            anchor="w"
        )
        self._result_labels["dec_summary"].pack(fill="x", padx=14, pady=12)

    def _on_calc_decision(self):
        try:
            res = calculate_weld_joint_decision(
                joint_detail=self._vars["dec_detail"].get(),
                t_as_built=safe_float(self._entries["dec_t"].get(), 20.0),
                f_root_face_actual=safe_float(self._entries["dec_f"].get(), 4.0),
            )
            txt = (
                f"【焊缝形式与熔透等级审查判定】\n"
                f"• 规范推荐接头形式: 【{res.recommended_weld_type.upper()}】\n"
                f"• 依据规范条款    : {res.rule_clause}\n"
                f"• 坡口钝边允许区间: [{res.f_root_face_min:.1f}, {res.f_root_face_max:.1f}] mm\n"
                f"• 钝边合规判定    : {'✅ COMPLIANT' if res.root_face_compliant else '❌ NON_COMPLIANT'}\n"
            )
            if res.mandatory_checklist:
                txt += "\n【审查与无损检测要求 Checklist】:\n"
                for chk in res.mandatory_checklist:
                    txt += f"  [{chk.get('status')}] {chk.get('item')}: {chk.get('detail')}\n"
            self._result_labels["dec_summary"].configure(text=txt)
        except Exception as e:
            messagebox.showerror("计算异常", str(e))

    # =========================================================================
    # IShipCalcModule 规范契约接口实现
    # =========================================================================
    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """主尺度与母型船参数自动同步契约"""
        self.global_params = dict(params)
        if "k" in params and "gen_k" in self._entries:
            safe_set_entry(self._entries["gen_k"], params["k"], readonly=False)
            apply_synced_style(self._entries["gen_k"], readonly=True)

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前界面输入字典"""
        res = {}
        for k, entry in self._entries.items():
            try:
                res[k] = entry.get()
            except Exception:
                pass
        for k, var in self._vars.items():
            try:
                res[k] = var.get()
            except Exception:
                pass
        return res

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从方案字典导入输入"""
        for k, val in data.items():
            if k in self._entries:
                safe_set_entry(self._entries[k], val)
            if k in self._vars:
                safe_set_var(self._vars[k], val)
