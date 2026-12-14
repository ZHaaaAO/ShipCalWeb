"""
DNV-RU-SHIP Pt.3 Ch.10 Sec.6 专项船体结构校核交互面板 (Special Hull Structures UI)
=============================================================================
规范依据:
  DNV-RU-SHIP Pt.3 Ch.10 Sec.6:
    [1] 首柱、首导板与制荡隔板 (Plate & Bar Stem, Breasthooks)
    [2] 艉框架、螺旋桨柱与轴包板 (Stern Frames & Propeller Bossing)
    [3] 海底门箱 (Sea Chests)
    [4] 侧推器筒体 (Thruster Tunnels)
    [5] 机械基座与推力轴承基座 (Machinery Foundations)
    [6] 箱式冷却器 (Box Coolers)
    [7] 水下设备与可伸缩设备隔离舱 (Recessed & Retractable Equipment)
    [8] 靠泊撞击舷侧加强 (Side Reinforcement against Berthing Impact)
    [9] 防浪墙与鲸背甲板 (Wave Breakers & Whaleback)

架构特性:
  1. 插件式继承 ctk.CTkFrame，遵循 IShipCalcModule 规范契约；
  2. 支持 8 个专项子模块 Tab 分页切换；
  3. 支持从全局船型方案 (L, B, T_sc, Cb, k) 自动同步并应用只读高亮样式；
  4. 支持 export_inputs / import_inputs 方案持久化与一键导出；
  5. 嵌入规范 mandatory_checklist，白盒呈现需人工确认/船级社审批事项。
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

from core.rules.dnv.special_hull_structures_rules import (
    calculate_stem_and_breasthook,
    calculate_propeller_post,
    calculate_sea_chest,
    calculate_thruster_tunnel,
    calculate_machinery_foundation,
    calculate_box_cooler_and_equipment,
    calculate_berthing_impact,
    calculate_wave_breaker,
)

# 尝试导入数据接口辅助函数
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
            elif hasattr(entry_widget, "config"):
                entry_widget.config(state="normal")
            if hasattr(entry_widget, "delete") and hasattr(entry_widget, "insert"):
                entry_widget.delete(0, tk.END)
                entry_widget.insert(0, str(value))
            if readonly:
                if hasattr(entry_widget, "configure"):
                    entry_widget.configure(state="readonly", fg_color=("#e2e8f0", "#181f2a"))
                elif hasattr(entry_widget, "config"):
                    entry_widget.config(state="readonly")
        except Exception:
            pass

    def safe_set_var(tk_var: Any, value: Any) -> None:
        if tk_var is not None and hasattr(tk_var, "set"):
            tk_var.set(str(value) if isinstance(tk_var, tk.StringVar) else value)

    def apply_synced_style(widget: Any, readonly: bool = True) -> None:
        pass


def _fmt_comp(val: Optional[bool]) -> str:
    if val is True:
        return "合格 (COMPLIANT)"
    elif val is False:
        return "不合格 (DEFICIENT)"
    return "待输入实选值核验"


def _safe_fmt(val: Optional[float], spec: str = ".2f", default: str = "--") -> str:
    if val is None:
        return default
    try:
        return f"{val:{spec}}"
    except Exception:
        return str(val)


class SpecialHullStructuresFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """专项船体结构 (DNV Pt.3 Ch.10 Sec.6) 综合校核工作台"""

    def __init__(self, master=None, **kwargs):
        kwargs.setdefault("fg_color", ("#ffffff", "#242424"))
        super().__init__(master, **kwargs)

        self.last_results: Dict[str, Any] = {}

        self._init_variables()
        self._build_ui()
        self.calculate_all()

    # =========================================================================
    # 变量初始化
    # =========================================================================
    def _init_variables(self):
        # 全局母型船主尺度
        self.var_L = tk.StringVar(value="200.0")
        self.var_B = tk.StringVar(value="32.2")
        self.var_T_sc = tk.StringVar(value="11.5")
        self.var_Cb = tk.StringVar(value="0.80")
        self.var_k = tk.StringVar(value="1.0")
        self.var_ReH = tk.StringVar(value="235.0")
        self.var_t_corr = tk.StringVar(value="1.5")

        # 1. 首柱与制荡隔板
        self.var_s1_stem_type = tk.StringVar(value="板首柱 (Plate stem)")
        self.var_s1_SB = tk.StringVar(value="1.8")
        self.var_s1_s = tk.StringVar(value="800.0")
        self.var_s1_t_plate_act = tk.StringVar(value="")
        self.var_s1_Ab_act = tk.StringVar(value="")
        self.var_s1_tw_act = tk.StringVar(value="")

        # 2. 螺旋桨柱与轴包板
        self.var_s2_post_type = tk.StringVar(value="焊接型 (Welded)")
        self.var_s2_dp = tk.StringVar(value="320.0")
        self.var_s2_t_boss_act = tk.StringVar(value="")
        self.var_s2_sole_piece = tk.BooleanVar(value=True)
        self.var_s2_Zx_act = tk.StringVar(value="")

        # 3. 海底门箱
        self.var_s3_b = tk.StringVar(value="800.0")
        self.var_s3_s = tk.StringVar(value="800.0")
        self.var_s3_l_bdg = tk.StringVar(value="2.5")
        self.var_s3_Po = tk.StringVar(value="2.0")
        self.var_s3_t_act = tk.StringVar(value="")
        self.var_s3_Z_act = tk.StringVar(value="")

        # 4. 侧推器筒体
        self.var_s4_d = tk.StringVar(value="1200.0")
        self.var_s4_ts_gr = tk.StringVar(value="20.0")
        self.var_s4_alpha_W = tk.StringVar(value="45.0")
        self.var_s4_t_side_net = tk.StringVar(value="12.0")
        self.var_s4_t_act = tk.StringVar(value="")
        self.var_s4_R_act = tk.StringVar(value="")
        self.var_s4_rpm = tk.StringVar(value="250.0")
        self.var_s4_blades = tk.StringVar(value="4")

        # 5. 机械基座
        self.var_s5_PS = tk.StringVar(value="4500.0")
        self.var_s5_tib_act = tk.StringVar(value="")
        self.var_s5_tseat_act = tk.StringVar(value="")

        # 6. 箱式冷却器与水下伸缩设备
        self.var_s6_s = tk.StringVar(value="600.0")
        self.var_s6_d_open = tk.StringVar(value="800.0")
        self.var_s6_t_div_act = tk.StringVar(value="")
        self.var_s6_t_base_act = tk.StringVar(value="")

        # 7. 靠泊撞击
        self.var_s7_b = tk.StringVar(value="800.0")
        self.var_s7_tbal = tk.StringVar(value="6.0")
        self.var_s7_t_act = tk.StringVar(value="")

        # 8. 防浪墙与鲸背甲板
        self.var_s8_x = tk.StringVar(value="170.0")
        self.var_s8_z = tk.StringVar(value="15.0")
        self.var_s8_zb = tk.StringVar(value="18.5")
        self.var_s8_alpha_W = tk.StringVar(value="60.0")
        self.var_s8_b = tk.StringVar(value="800.0")
        self.var_s8_s = tk.StringVar(value="800.0")
        self.var_s8_l_bdg = tk.StringVar(value="2.5")
        self.var_s8_is_container = tk.BooleanVar(value=True)
        self.var_s8_PD = tk.StringVar(value="")
        self.var_s8_t_act = tk.StringVar(value="")
        self.var_s8_Z_act = tk.StringVar(value="")

    # =========================================================================
    # UI 界面构建
    # =========================================================================
    def _build_ui(self):
        # 顶部标题栏
        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(10, 6))

        title_lbl = ctk.CTkLabel(
            top_bar,
            text="DNV-RU-SHIP Pt.3 Ch.10 Sec.6 专项船体结构综合校核 (Special Hull Structures)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=16, weight="bold"),
            text_color=("#0f172a", "#f1f5f9")
        )
        title_lbl.pack(side="left")

        btn_calc_all = ctk.CTkButton(
            top_bar,
            text="⚡ 全部子模块重新校核",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            width=160,
            command=self.calculate_all
        )
        btn_calc_all.pack(side="right", padx=5)

        # 提示栏 (优雅纯白微边框卡片)
        info_bar = ctk.CTkFrame(self, fg_color=("#ffffff", "#1e293b"), height=34, corner_radius=8, border_width=1, border_color=("#e2e8f0", "#334155"))
        info_bar.pack(fill="x", padx=15, pady=(0, 10))

        self.lbl_global_status = ctk.CTkLabel(
            info_bar,
            text="母型船联动状态: L = 200.0m, B = 32.2m, T_sc = 11.5m, Cb = 0.80, k = 1.0 (已由中央总线锁定)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("#475569", "#94a3b8")
        )
        self.lbl_global_status.pack(side="left", padx=12)

        # 核心视图容器 (完全摒弃选项卡，改由左侧三级导航树直接驱动子视图)
        self.view_container = ctk.CTkFrame(self, fg_color="transparent")
        self.view_container.pack(fill="both", expand=True, padx=15, pady=(0, 10))
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

        # 8 个独立子视图 (纯白无灰框滚动区域)
        self.tab_stem = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_prop = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_sea = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_th = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_mach = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_box = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_berth = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)
        self.tab_wave = ctk.CTkScrollableFrame(self.view_container, fg_color=("#ffffff", "#21252b"), corner_radius=0)

        self.subpages = {
            "special_stem_breasthook": self.tab_stem,
            "special_propeller_post": self.tab_prop,
            "special_sea_chest": self.tab_sea,
            "special_thruster_tunnel": self.tab_th,
            "special_machinery_foundation": self.tab_mach,
            "special_box_cooler": self.tab_box,
            "special_berthing_impact": self.tab_berth,
            "special_wave_breaker": self.tab_wave,
        }
        self.current_subpage = None

        # 逐个构建子视图
        self._build_tab_stem()
        self._build_tab_prop()
        self._build_tab_sea()
        self._build_tab_th()
        self._build_tab_mach()
        self._build_tab_box()
        self._build_tab_berth()
        self._build_tab_wave()

        # 默认激活首个子视图
        self.select_subpage("special_stem_breasthook")

    # -------------------------------------------------------------------------
    # 复合模块三级导航子视图平滑切换
    # -------------------------------------------------------------------------
    _TAB_MAP = {
        "special_stem_breasthook": "special_stem_breasthook",
        "special_propeller_post": "special_propeller_post",
        "special_sea_chest": "special_sea_chest",
        "special_thruster_tunnel": "special_thruster_tunnel",
        "special_machinery_foundation": "special_machinery_foundation",
        "special_box_cooler": "special_box_cooler",
        "special_berthing_impact": "special_berthing_impact",
        "special_wave_breaker": "special_wave_breaker",
        "1. 首柱与隔板": "special_stem_breasthook",
        "2. 螺旋桨柱与轴包": "special_propeller_post",
        "3. 海底门箱": "special_sea_chest",
        "4. 侧推器筒体": "special_thruster_tunnel",
        "5. 机械基座": "special_machinery_foundation",
        "6. 箱式冷却器": "special_box_cooler",
        "7. 靠泊撞击加强": "special_berthing_impact",
        "8. 破浪板": "special_wave_breaker",
        "8. 防浪墙与鲸背甲板": "special_wave_breaker",
    }
    _REVERSE_TAB_MAP = _TAB_MAP

    def select_tab(self, target: Any) -> None:
        """根据模块 key 或选项卡名称激活对应子视图（兼容旧接口）"""
        self.select_subpage(target)

    def select_subpage(self, target: Any) -> None:
        """根据三级功能节点 key 平滑切换右侧子页面"""
        key = self._TAB_MAP.get(target, target)
        if key not in self.subpages:
            key = "special_stem_breasthook"
        target_subpage = self.subpages[key]
        if self.current_subpage is target_subpage:
            return
        if self.current_subpage is not None:
            self.current_subpage.grid_remove()
        self.current_subpage = target_subpage
        target_subpage.grid(row=0, column=0, sticky="nsew")

    # -------------------------------------------------------------------------
    # 辅助构建工具
    # -------------------------------------------------------------------------
    def _create_checklist_box(self, parent, height=100) -> ctk.CTkTextbox:
        """创建现代化圆角卡片内的强制性 Checklist 文本框"""
        chk_card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748")
        )
        chk_card.pack(fill="x", padx=10, pady=(6, 12))

        lbl = ctk.CTkLabel(
            chk_card,
            text="📋 规范强制性要求与人工确认检查表 (Mandatory Checklist):",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            text_color=("#0f172a", "#f1f5f9")
        )
        lbl.pack(anchor="w", padx=12, pady=(10, 4))

        txt = ctk.CTkTextbox(
            chk_card,
            height=height,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            wrap="word",
            fg_color=("#ffffff", "#1d1e1e"),
            border_width=1,
            border_color=("#e2e8f0", "#334155")
        )
        txt.pack(fill="x", padx=12, pady=(0, 10))
        return txt

    def _update_checklist_text(self, txt_widget: ctk.CTkTextbox, checklist: List[Dict[str, Any]]):
        """刷新 Checklist 内容"""
        txt_widget.configure(state="normal")
        txt_widget.delete("1.0", tk.END)
        if not checklist:
            txt_widget.insert(tk.END, "无特殊条款检查项。\n")
        else:
            for i, item in enumerate(checklist, 1):
                icon = "✅" if item.get("status") in ("COMPLIANT", "MET", True) else ("⚠️" if item.get("status") == "MANUAL_CHECK" else "❌")
                clause = item.get("clause", "")
                text = item.get("item", item.get("description", ""))
                txt_widget.insert(tk.END, f"{icon} [{i}] [{clause}] {text}\n")
        txt_widget.configure(state="disabled")

    # -------------------------------------------------------------------------
    # Tab 1: 首柱与制荡隔板 [1]
    # -------------------------------------------------------------------------
    def _build_tab_stem(self):
        tab = self.tab_stem
        ctk.CTkLabel(
            tab,
            text="【首柱与制荡隔板校核 (DNV Pt.3 Ch.10 Sec.6 [1])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        # 参数网格
        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="首柱形式:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkOptionMenu(grid, variable=self.var_s1_stem_type, values=["板首柱 (Plate stem)", "棒首柱 (Bar stem)"], font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="首尖舱肋距 S_B (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s1_SB, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="隔板加筋间距 s (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s1_s, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="板首柱实选毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s1_t_plate_act, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="棒首柱实选截面积 (cm²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s1_Ab_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="隔板实选毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s1_tw_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=5, padx=5, pady=5, sticky="w")

        # 结果与公式卡片
        self.res_stem_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_stem_card.pack(fill="x", padx=10, pady=5)
        self.lbl_stem_res = ctk.CTkLabel(self.res_stem_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_stem_res.pack(anchor="w", padx=12, pady=10)

        # Checklist
        self.txt_stem_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 2: 螺旋桨柱与轴包板 [2]
    # -------------------------------------------------------------------------
    def _build_tab_prop(self):
        tab = self.tab_prop
        ctk.CTkLabel(
            tab,
            text="【螺旋桨柱与轴包板校核 (DNV Pt.3 Ch.10 Sec.6 [2])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="制造形式:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkOptionMenu(grid, variable=self.var_s2_post_type, values=["焊接型 (Welded)", "铸钢型 (Cast)"], font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="螺旋桨轴径 dp (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s2_dp, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkCheckBox(grid, text="底部设有支掌 (Sole piece)", variable=self.var_s2_sole_piece, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, columnspan=2, padx=10, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="轴毂实选毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s2_t_boss_act, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选截面模数 Zx (cm³):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s2_Zx_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        self.res_prop_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_prop_card.pack(fill="x", padx=10, pady=5)
        self.lbl_prop_res = ctk.CTkLabel(self.res_prop_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_prop_res.pack(anchor="w", padx=12, pady=10)

        self.txt_prop_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 3: 海底门箱 [3]
    # -------------------------------------------------------------------------
    def _build_tab_sea(self):
        tab = self.tab_sea
        ctk.CTkLabel(
            tab,
            text="【海底门箱结构校核 (DNV Pt.3 Ch.10 Sec.6 [3])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="围壁板格宽度 b (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_b, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="骨材间距 s (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_s, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="骨材跨距 l_bdg (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_l_bdg, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="吹扫压力 Po (bar >= 2.0):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_Po, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选围壁毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_t_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选骨材截面模数 (cm³):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s3_Z_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=5, padx=5, pady=5, sticky="w")

        self.res_sea_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_sea_card.pack(fill="x", padx=10, pady=5)
        self.lbl_sea_res = ctk.CTkLabel(self.res_sea_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_sea_res.pack(anchor="w", padx=12, pady=10)

        self.txt_sea_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 4: 侧推器筒体 [4]
    # -------------------------------------------------------------------------
    def _build_tab_th(self):
        tab = self.tab_th
        ctk.CTkLabel(
            tab,
            text="【侧推器筒体壁厚校核 (DNV Pt.3 Ch.10 Sec.6 [4])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="筒体内径 d (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_d, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="支架毛板厚 ts_gr (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_ts_gr, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="相交夹角 alpha_W (°):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_alpha_W, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="邻近舷外板净厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_t_side_net, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选筒壁毛板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_t_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选打磨圆角 R (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s4_R_act, width=90, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=5, padx=5, pady=5, sticky="w")

        self.res_th_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_th_card.pack(fill="x", padx=10, pady=5)
        self.lbl_th_res = ctk.CTkLabel(self.res_th_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_th_res.pack(anchor="w", padx=12, pady=10)

        self.txt_th_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 5: 机械基座 [5]
    # -------------------------------------------------------------------------
    def _build_tab_mach(self):
        tab = self.tab_mach
        ctk.CTkLabel(
            tab,
            text="【机械基座与内底板校核 (DNV Pt.3 Ch.10 Sec.6 [5])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="主机额定功率 P_S (kW):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s5_PS, width=120, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="内底螺栓处实选毛板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s5_tib_act, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="基座面板实选毛板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s5_tseat_act, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        self.res_mach_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_mach_card.pack(fill="x", padx=10, pady=5)
        self.lbl_mach_res = ctk.CTkLabel(self.res_mach_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_mach_res.pack(anchor="w", padx=12, pady=10)

        self.txt_mach_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 6: 箱式冷却器与水下伸缩设备 [6] & [7]
    # -------------------------------------------------------------------------
    def _build_tab_box(self):
        tab = self.tab_box
        ctk.CTkLabel(
            tab,
            text="【箱式冷却器与水下伸缩设备 (DNV Pt.3 Ch.10 Sec.6 [6] & [7])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="冷却器内部垂直加筋间距 s (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s6_s, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="外板开孔最大尺寸 d (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s6_d_open, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="分隔板实选毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s6_t_div_act, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="冷却器底板实选毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s6_t_base_act, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        self.res_box_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_box_card.pack(fill="x", padx=10, pady=5)
        self.lbl_box_res = ctk.CTkLabel(self.res_box_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_box_res.pack(anchor="w", padx=12, pady=10)

        self.txt_box_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 7: 靠泊撞击舷侧加强 [8]
    # -------------------------------------------------------------------------
    def _build_tab_berth(self):
        tab = self.tab_berth
        ctk.CTkLabel(
            tab,
            text="【靠泊撞击舷侧加强校核 (DNV Pt.3 Ch.10 Sec.6 [8])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="舷侧肋骨间距 b (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s7_b, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="空载压载吃水 T_bal (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s7_tbal, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选舷侧毛厚度 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s7_t_act, width=100, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        self.res_berth_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_berth_card.pack(fill="x", padx=10, pady=5)
        self.lbl_berth_res = ctk.CTkLabel(self.res_berth_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_berth_res.pack(anchor="w", padx=12, pady=10)

        self.txt_berth_check = self._create_checklist_box(tab, height=90)

    # -------------------------------------------------------------------------
    # Tab 8: 防浪墙与鲸背甲板 [9]
    # -------------------------------------------------------------------------
    def _build_tab_wave(self):
        tab = self.tab_wave
        ctk.CTkLabel(
            tab,
            text="【防浪墙与鲸背甲板校核 (DNV Pt.3 Ch.10 Sec.6 [9])】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        ).pack(anchor="w", padx=12, pady=(10, 4))

        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        input_card.pack(fill="x", padx=10, pady=5)

        grid = ctk.CTkFrame(input_card, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(grid, text="纵向位置 x (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_x, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="甲板高度 z (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_z, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="防浪墙顶高度 zb (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_zb, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=0, column=5, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="倾斜角 alpha_W (°):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=0, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_alpha_W, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="板格短边 b (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_b, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="骨材跨距 l_bdg (m):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_l_bdg, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=1, column=5, padx=5, pady=5, sticky="w")

        ctk.CTkCheckBox(grid, text="集装箱船 (强校验高度>=2.2m及宽度>=B-1m)", variable=self.var_s8_is_container, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=0, columnspan=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选毛板厚 (mm):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=2, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_t_act, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=3, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(grid, text="实选骨材模数 (cm³):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=4, padx=5, pady=5, sticky="e")
        ctk.CTkEntry(grid, textvariable=self.var_s8_Z_act, width=80, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)).grid(row=2, column=5, padx=5, pady=5, sticky="w")

        self.res_wave_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.res_wave_card.pack(fill="x", padx=10, pady=5)
        self.lbl_wave_res = ctk.CTkLabel(self.res_wave_card, text="", justify="left", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13))
        self.lbl_wave_res.pack(anchor="w", padx=12, pady=10)

        self.txt_wave_check = self._create_checklist_box(tab, height=90)

    # =========================================================================
    # 核心计算逻辑 (逐项调用底层规范纯函数)
    # =========================================================================
    def calculate_all(self):
        """执行全部 8 项专项结构的规范计算与合规审查"""
        L = safe_float(self.var_L.get(), 200.0)
        B = safe_float(self.var_B.get(), 32.2)
        T_sc = safe_float(self.var_T_sc.get(), 11.5)
        Cb = safe_float(self.var_Cb.get(), 0.80)
        ReH = safe_float(self.var_ReH.get(), 235.0)
        t_corr = safe_float(self.var_t_corr.get(), 1.5)

        # 1. 首柱与隔板
        stem_type = "plate" if "板" in self.var_s1_stem_type.get() else "bar"
        r1 = calculate_stem_and_breasthook(
            L=L, S_B=safe_float(self.var_s1_SB.get(), 1.8), s=safe_float(self.var_s1_s.get(), 800.0),
            ReH=ReH, stem_type=stem_type,
            t_plate_stem_actual_gross=safe_float(self.var_s1_t_plate_act.get(), None) if self.var_s1_t_plate_act.get().strip() else None,
            t_corr=t_corr,
            A_b_actual=safe_float(self.var_s1_Ab_act.get(), None) if self.var_s1_Ab_act.get().strip() else None,
            t_w_actual_gross=safe_float(self.var_s1_tw_act.get(), None) if self.var_s1_tw_act.get().strip() else None
        )
        self.last_results["stem"] = r1
        txt1 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [1]】\n"
            f"• 板首柱要求净厚度: {_safe_fmt(r1.t_plate_stem_req_mm)} mm (规范上限截断限值: {_safe_fmt(r1.t_plate_stem_max_limit_mm)} mm) | 状态: {_fmt_comp(r1.plate_stem_compliant)}\n"
            f"• 棒首柱基准截面积要求: {_safe_fmt(r1.A_b_req_cm2, '.1f')} cm² (吃水以上逐渐折减至不小于 {_safe_fmt(r1.A_b_upper_min_cm2, '.1f')} cm²) | 状态: {_fmt_comp(r1.bar_stem_compliant)}\n"
            f"• 制荡隔板要求净厚度: {_safe_fmt(r1.t_w_breasthook_req_mm)} mm | 状态: {_fmt_comp(r1.breasthook_compliant)}"
        )
        self.lbl_stem_res.configure(text=txt1)
        self._update_checklist_text(self.txt_stem_check, r1.mandatory_checklist)

        # 2. 螺旋桨柱
        post_type = "welded" if "焊" in self.var_s2_post_type.get() else "cast"
        r2 = calculate_propeller_post(
            L=L, post_type=post_type,
            d_p=safe_float(self.var_s2_dp.get(), 320.0),
            t_boss_actual_gross=safe_float(self.var_s2_t_boss_act.get(), None) if self.var_s2_t_boss_act.get().strip() else None,
            has_sole_piece=self.var_s2_sole_piece.get(),
            Zx_actual=safe_float(self.var_s2_Zx_act.get(), None) if self.var_s2_Zx_act.get().strip() else None
        )
        self.last_results["prop"] = r2
        txt2 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [2]】\n"
            f"• 螺旋桨柱毛尺寸: a={_safe_fmt(r2.a_mm, '.0f')}mm, b={_safe_fmt(r2.b_mm, '.0f')}mm, t1={_safe_fmt(r2.t1_mm, '.1f')}mm, t2={_safe_fmt(r2.t2_mm, '.1f')}mm | Zx要求: {_safe_fmt(r2.Zx_req_cm3, '.1f')} cm³"
            + (f" (悬臂无支掌允许折减至: {_safe_fmt(r2.Zx_reduced_allowable_cm3, '.1f')} cm³)" if not self.var_s2_sole_piece.get() and r2.Zx_reduced_allowable_cm3 is not None else "") + "\n"
            f"• 轴包板加工处毛厚度要求 (t = 5√(dp - 60)): {_safe_fmt(r2.t_boss_gross_req_mm)} mm | 状态: {_fmt_comp(r2.boss_compliant)}"
        )
        self.lbl_prop_res.configure(text=txt2)
        self._update_checklist_text(self.txt_prop_check, r2.mandatory_checklist)

        # 3. 海底门箱
        r3 = calculate_sea_chest(
            b=safe_float(self.var_s3_b.get(), 800.0), s=safe_float(self.var_s3_s.get(), 800.0),
            l_bdg=safe_float(self.var_s3_l_bdg.get(), 2.5), P_o=safe_float(self.var_s3_Po.get(), 2.0),
            L=L, ReH=ReH,
            t_actual_gross=safe_float(self.var_s3_t_act.get(), None) if self.var_s3_t_act.get().strip() else None,
            t_corr=t_corr,
            Z_actual=safe_float(self.var_s3_Z_act.get(), None) if self.var_s3_Z_act.get().strip() else None
        )
        self.last_results["sea"] = r3
        txt3 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [3]】 (吹扫压力 Po = {_safe_fmt(r3.P_o_bar, '.1f')} bar)\n"
            f"• 围壁板净厚度要求 (强度控制与最低板厚控制): {_safe_fmt(r3.t_net_req_mm)} mm (舷侧最低厚度控制: {_safe_fmt(r3.t_min_side_shell_mm)} mm) | 状态: {_fmt_comp(r3.plate_compliant)}\n"
            f"• 骨材净截面模数要求 (Z = 0.048 s l² Po k): {_safe_fmt(r3.Z_net_req_cm3, '.1f')} cm³ | 状态: {_fmt_comp(r3.stiffener_compliant)}"
        )
        self.lbl_sea_res.configure(text=txt3)
        self._update_checklist_text(self.txt_sea_check, r3.mandatory_checklist)

        # 4. 侧推器筒体
        r4 = calculate_thruster_tunnel(
            d=safe_float(self.var_s4_d.get(), 1200.0), L=L,
            t_s_gr=safe_float(self.var_s4_ts_gr.get(), 20.0),
            alpha_W=safe_float(self.var_s4_alpha_W.get(), 45.0),
            ReH=ReH, t_side_shell_net=safe_float(self.var_s4_t_side_net.get(), 12.0),
            t_actual_gross=safe_float(self.var_s4_t_act.get(), None) if self.var_s4_t_act.get().strip() else None,
            t_corr=t_corr,
            R_actual=safe_float(self.var_s4_R_act.get(), None) if self.var_s4_R_act.get().strip() else None
        )
        self.last_results["th"] = r4
        txt4 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [4]】\n"
            f"• 筒壁净厚度要求: {_safe_fmt(r4.t_net_design_req_mm)} mm (t1经验={_safe_fmt(r4.t1_empirical_net_mm)}mm, t2船长={_safe_fmt(r4.t2_length_net_mm)}mm, 舷侧={_safe_fmt(r4.t_side_shell_net_mm)}mm) | 状态: {_fmt_comp(r4.tunnel_compliant)}\n"
            f"• 支架相交打磨圆角半径要求 (R = 3 + 0.7*ts*cos(α-45°)): {_safe_fmt(r4.R_corner_req_mm, '.1f')} mm | 状态: {_fmt_comp(r4.corner_compliant)}"
        )
        self.lbl_th_res.configure(text=txt4)
        self._update_checklist_text(self.txt_th_check, r4.mandatory_checklist)

        # 5. 机械基座
        r5 = calculate_machinery_foundation(
            L=L, P_S=safe_float(self.var_s5_PS.get(), 4500.0), ReH=ReH,
            t_ib_actual_gross=safe_float(self.var_s5_tib_act.get(), None) if self.var_s5_tib_act.get().strip() else None,
            t_corr=t_corr,
            t_seat_actual_gross=safe_float(self.var_s5_tseat_act.get(), None) if self.var_s5_tseat_act.get().strip() else None
        )
        self.last_results["mach"] = r5
        txt5 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [5]】 (额定功率 PS = {_safe_fmt(r5.P_S_kw, '.0f')} kW)\n"
            f"• 内底紧固螺栓处加倍要求 (t_net >= 2.0*t_min): {_safe_fmt(r5.t_net_bolting_req_mm)} mm (标准内底最低: {_safe_fmt(r5.t_min_ib_standard_mm)} mm) | 状态: {_fmt_comp(r5.ib_compliant)}\n"
            f"• 基座面板推荐毛厚度 (依据功率分级): {_safe_fmt(r5.t_seat_recommended_gross_mm, '.1f')} mm | 状态: {_fmt_comp(r5.seat_compliant)}"
        )
        self.lbl_mach_res.configure(text=txt5)
        self._update_checklist_text(self.txt_mach_check, r5.mandatory_checklist)

        # 6. 箱式冷却器
        r6 = calculate_box_cooler_and_equipment(
            s=safe_float(self.var_s6_s.get(), 600.0),
            d_opening=safe_float(self.var_s6_d_open.get(), 800.0),
            ReH=ReH,
            t_divider_actual_gross=safe_float(self.var_s6_t_div_act.get(), None) if self.var_s6_t_div_act.get().strip() else None,
            t_base_actual_gross=safe_float(self.var_s6_t_base_act.get(), None) if self.var_s6_t_base_act.get().strip() else None,
            t_corr=t_corr
        )
        self.last_results["box"] = r6
        txt6 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [6] & [7]】\n"
            f"• 垂直加筋分隔板要求净厚度 (t = 0.018s): {_safe_fmt(r6.t_net_divider_req_mm)} mm | 状态: {_fmt_comp(r6.divider_compliant)}\n"
            f"• 冷却器底板要求净厚度 (t = 9 + √d): {_safe_fmt(r6.t_net_bottom_plate_req_mm)} mm | 状态: {_fmt_comp(r6.base_compliant)}\n"
            f"• 伸缩水下设备隔离舱许用应力准则: σ <= {_safe_fmt(r6.sigma_allowable_n_mm2, '.1f')} N/mm², τ <= {_safe_fmt(r6.tau_allowable_n_mm2, '.1f')} N/mm²"
        )
        self.lbl_box_res.configure(text=txt6)
        self._update_checklist_text(self.txt_box_check, r6.mandatory_checklist)

        # 7. 靠泊撞击
        r7 = calculate_berthing_impact(
            L=L, B=B, T_SC=T_sc, b=safe_float(self.var_s7_b.get(), 800.0),
            ReH=ReH,
            t_actual_gross=safe_float(self.var_s7_t_act.get(), None) if self.var_s7_t_act.get().strip() else None,
            t_corr=t_corr,
            T_bal=safe_float(self.var_s7_tbal.get(), 6.0)
        )
        self.last_results["berth"] = r7
        txt7 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [8]】\n"
            f"• 适用性判定: {r7.applicability_reason}\n"
            f"• 垂向加强区域范围: 压载吃水下 1.5m ({_safe_fmt(r7.vertical_extent_lower_m)}m) 至 满载吃水上 1.5m ({_safe_fmt(r7.vertical_extent_upper_m)}m)\n"
            f"• 舷侧外板要求净厚度: {_safe_fmt(r7.t_net_req_mm)} mm (要求毛厚度: {_safe_fmt(r7.t_gross_req_mm)} mm) | 状态: {_fmt_comp(r7.compliant) if r7.is_applicable else '无需加强 (NOT REQUIRED)'}"
        )
        self.lbl_berth_res.configure(text=txt7)
        self._update_checklist_text(self.txt_berth_check, r7.mandatory_checklist)

        # 8. 防浪墙
        r8 = calculate_wave_breaker(
            L=L, B=B, T_SC=T_sc,
            x=safe_float(self.var_s8_x.get(), 0.85 * L),
            z=safe_float(self.var_s8_z.get(), 1.3 * T_sc),
            z_b=safe_float(self.var_s8_zb.get(), 1.3 * T_sc + 3.0),
            Cb=Cb, alpha_W=safe_float(self.var_s8_alpha_W.get(), 60.0),
            b=safe_float(self.var_s8_b.get(), 800.0), s=safe_float(self.var_s8_s.get(), 800.0),
            l_bdg=safe_float(self.var_s8_l_bdg.get(), 2.5),
            ReH=ReH, is_container_ship=self.var_s8_is_container.get(),
            P_D=safe_float(self.var_s8_PD.get(), None) if self.var_s8_PD.get().strip() else None,
            t_actual_gross=safe_float(self.var_s8_t_act.get(), None) if self.var_s8_t_act.get().strip() else None,
            t_corr=t_corr,
            Z_actual=safe_float(self.var_s8_Z_act.get(), None) if self.var_s8_Z_act.get().strip() else None
        )
        self.last_results["wave"] = r8
        txt8 = (
            f"【规范校核结论 - DNV Pt.3 Ch.10 Sec.6 [9]】\n"
            f"• 设计波浪冲击压力 PBW: {_safe_fmt(r8.P_BW_design_kpa)} kPa (公式原始计算值: {_safe_fmt(r8.P_BW_calc_kpa)} kPa, Table 2 最低限值截断: {_safe_fmt(r8.P_BW_min_limit_kpa, '.1f')} kPa)\n"
            f"• 防浪墙板净厚度要求: {_safe_fmt(r8.t_net_req_mm)} mm | 骨材截面模数要求: {_safe_fmt(r8.Z_net_req_cm3, '.1f')} cm³ | 状态: 板厚 [{_fmt_comp(r8.plate_compliant)}], 骨材 [{_fmt_comp(r8.stiffener_compliant)}]\n"
            f"• 集装箱船几何约束审查: 最小高度要求: {_safe_fmt(r8.h_W_min_m)}m, 推荐高度: {_safe_fmt(r8.h_W_rec_m)}m"
        )
        self.lbl_wave_res.configure(text=txt8)
        self._update_checklist_text(self.txt_wave_check, r8.mandatory_checklist)

    # =========================================================================
    # IShipCalcModule 契约实现 (数据总线通信与方案持久化)
    # =========================================================================
    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """从中央数据总线接收最新主尺度并联动界面"""
        if not params:
            return
        if "L" in params:
            safe_set_var(self.var_L, params["L"])
        if "B" in params:
            safe_set_var(self.var_B, params["B"])
        if "T_sc" in params:
            safe_set_var(self.var_T_sc, params["T_sc"])
        if "Cb" in params:
            safe_set_var(self.var_Cb, params["Cb"])
        if "k" in params:
            k_val = safe_float(params["k"], 1.0)
            safe_set_var(self.var_k, k_val)
            # 自动推算 ReH
            reh_val = 235.0 / k_val if k_val > 0 else 235.0
            safe_set_var(self.var_ReH, round(reh_val, 1))

        # 更新状态显示
        self.lbl_global_status.configure(
            text=f"母型船联动状态: L = {self.var_L.get()}m, B = {self.var_B.get()}m, T_sc = {self.var_T_sc.get()}m, Cb = {self.var_Cb.get()}, k = {self.var_k.get()} (已由中央总线锁定)"
        )
        self.calculate_all()

    def calculate(self) -> Any:
        self.calculate_all()
        return self.last_results

    def get_last_result(self) -> Dict[str, Any]:
        return self.last_results

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前界面的全部实选值与配置"""
        return {
            "s1_stem_type": self.var_s1_stem_type.get(),
            "s1_SB": self.var_s1_SB.get(),
            "s1_s": self.var_s1_s.get(),
            "s1_t_plate_act": self.var_s1_t_plate_act.get(),
            "s1_Ab_act": self.var_s1_Ab_act.get(),
            "s1_tw_act": self.var_s1_tw_act.get(),
            "s2_post_type": self.var_s2_post_type.get(),
            "s2_dp": self.var_s2_dp.get(),
            "s2_sole_piece": self.var_s2_sole_piece.get(),
            "s2_t_boss_act": self.var_s2_t_boss_act.get(),
            "s2_Zx_act": self.var_s2_Zx_act.get(),
            "s3_b": self.var_s3_b.get(),
            "s3_s": self.var_s3_s.get(),
            "s3_l_bdg": self.var_s3_l_bdg.get(),
            "s3_Po": self.var_s3_Po.get(),
            "s3_t_act": self.var_s3_t_act.get(),
            "s3_Z_act": self.var_s3_Z_act.get(),
            "s4_d": self.var_s4_d.get(),
            "s4_ts_gr": self.var_s4_ts_gr.get(),
            "s4_alpha_W": self.var_s4_alpha_W.get(),
            "s4_t_side_net": self.var_s4_t_side_net.get(),
            "s4_t_act": self.var_s4_t_act.get(),
            "s4_R_act": self.var_s4_R_act.get(),
            "s5_PS": self.var_s5_PS.get(),
            "s5_tib_act": self.var_s5_tib_act.get(),
            "s5_tseat_act": self.var_s5_tseat_act.get(),
            "s6_s": self.var_s6_s.get(),
            "s6_d_open": self.var_s6_d_open.get(),
            "s6_t_div_act": self.var_s6_t_div_act.get(),
            "s6_t_base_act": self.var_s6_t_base_act.get(),
            "s7_b": self.var_s7_b.get(),
            "s7_tbal": self.var_s7_tbal.get(),
            "s7_t_act": self.var_s7_t_act.get(),
            "s8_x": self.var_s8_x.get(),
            "s8_z": self.var_s8_z.get(),
            "s8_zb": self.var_s8_zb.get(),
            "s8_alpha_W": self.var_s8_alpha_W.get(),
            "s8_b": self.var_s8_b.get(),
            "s8_s": self.var_s8_s.get(),
            "s8_l_bdg": self.var_s8_l_bdg.get(),
            "s8_is_container": self.var_s8_is_container.get(),
            "s8_PD": self.var_s8_PD.get(),
            "s8_t_act": self.var_s8_t_act.get(),
            "s8_Z_act": self.var_s8_Z_act.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复界面的全部输入"""
        if not isinstance(data, dict):
            return
        mapping = {
            "s1_stem_type": self.var_s1_stem_type,
            "s1_SB": self.var_s1_SB,
            "s1_s": self.var_s1_s,
            "s1_t_plate_act": self.var_s1_t_plate_act,
            "s1_Ab_act": self.var_s1_Ab_act,
            "s1_tw_act": self.var_s1_tw_act,
            "s2_post_type": self.var_s2_post_type,
            "s2_dp": self.var_s2_dp,
            "s2_sole_piece": self.var_s2_sole_piece,
            "s2_t_boss_act": self.var_s2_t_boss_act,
            "s2_Zx_act": self.var_s2_Zx_act,
            "s3_b": self.var_s3_b,
            "s3_s": self.var_s3_s,
            "s3_l_bdg": self.var_s3_l_bdg,
            "s3_Po": self.var_s3_Po,
            "s3_t_act": self.var_s3_t_act,
            "s3_Z_act": self.var_s3_Z_act,
            "s4_d": self.var_s4_d,
            "s4_ts_gr": self.var_s4_ts_gr,
            "s4_alpha_W": self.var_s4_alpha_W,
            "s4_t_side_net": self.var_s4_t_side_net,
            "s4_t_act": self.var_s4_t_act,
            "s4_R_act": self.var_s4_R_act,
            "s5_PS": self.var_s5_PS,
            "s5_tib_act": self.var_s5_tib_act,
            "s5_tseat_act": self.var_s5_tseat_act,
            "s6_s": self.var_s6_s,
            "s6_d_open": self.var_s6_d_open,
            "s6_t_div_act": self.var_s6_t_div_act,
            "s6_t_base_act": self.var_s6_t_base_act,
            "s7_b": self.var_s7_b,
            "s7_tbal": self.var_s7_tbal,
            "s7_t_act": self.var_s7_t_act,
            "s8_x": self.var_s8_x,
            "s8_z": self.var_s8_z,
            "s8_zb": self.var_s8_zb,
            "s8_alpha_W": self.var_s8_alpha_W,
            "s8_b": self.var_s8_b,
            "s8_s": self.var_s8_s,
            "s8_l_bdg": self.var_s8_l_bdg,
            "s8_is_container": self.var_s8_is_container,
            "s8_PD": self.var_s8_PD,
            "s8_t_act": self.var_s8_t_act,
            "s8_Z_act": self.var_s8_Z_act,
        }
        for k, var in mapping.items():
            if k in data:
                if isinstance(var, tk.BooleanVar):
                    var.set(bool(data[k]))
                else:
                    safe_set_var(var, data[k])
        self.calculate_all()


if __name__ == "__main__":
    # 独立调试运行
    if CTK_AVAILABLE:
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
    else:
        root = tk.Tk()
    root.title("DNV Pt.3 Ch.10 Sec.6 Special Hull Structures UI Debugger")
    root.geometry("1100x720")

    app = SpecialHullStructuresFrame(root)
    app.pack(fill="both", expand=True)

    root.mainloop()
