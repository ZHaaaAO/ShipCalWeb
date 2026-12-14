# -*- coding: utf-8 -*-
"""
DNV-RU-SHIP Pt.3 Ch.10 Sec.5 车辆与车轮载荷甲板计算器与骨材寻优界面 (CustomTkinter)
Wheel Loading & Vehicle Deck Scantling Optimization UI
"""
import math
import multiprocessing as mp
import queue
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False

from core.rules.dnv.wheel_loading_rules import (
    STANDARD_HP_BULBS,
    get_deck_reqs,
    calc_actual_section_modulus,
    stiffener_search,
    run_ga_unified,
    evaluate_candidate_details,
    calc_mass,
    calc_hp_equivalent_angle,
)


def _wheel_optimization_worker(progress_queue, bounds, step, table_data, par_base,
                               state_var, g_val, az, pop_size, gen_max):
    """独立进程中的 GA 计算入口；只通过队列回传数据，不访问任何 Tk 控件。"""
    try:
        from core.rules.dnv.wheel_loading_rules import fitness_multi_deck

        pop = np.zeros((pop_size, 4))
        pop[:, 0] = np.random.choice(
            np.arange(bounds[0, 0], bounds[0, 1] + step[0], step[0]), pop_size
        )
        pop[:, 1] = np.random.choice(
            np.arange(bounds[1, 0], bounds[1, 1] + step[1], step[1]), pop_size
        )

        for i in range(pop_size):
            sec_mass, fit_val = fitness_multi_deck(
                pop[i, 0:2], table_data, par_base, state_var, g_val, az
            )
            pop[i, 2:4] = [sec_mass, fit_val]
            progress_queue.put(("initializing", i + 1, pop_size, None))

        def _progress(gen, total_gens, best_mass):
            progress_queue.put(("progress", gen, total_gens, best_mass))

        hof, history = run_ga_unified(
            bounds=bounds,
            table_data=table_data,
            par_base=par_base,
            state_var=state_var,
            g_val=g_val,
            az=az,
            initpop=pop,
            gen_max=gen_max,
            step=step,
            progress_callback=_progress,
        )
        progress_queue.put(("result", hof.tolist(), history))
    except BaseException as err:
        progress_queue.put(("error", f"{type(err).__name__}: {err}"))


def _enable_shift_hscroll(h_scroll_frame, *widgets):
    """为横向滚动容器及其内部子组件绑定 Shift+鼠标滚轮水平平移"""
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


def _make_hscroll_responsive(h_scroll_frame, min_width=1080):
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


class WheelLoadingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    车辆与车轮载荷甲板计算与骨材尺寸寻优模块 (DNV-RU-SHIP Pt.3 Ch.10 Sec.5)
    包含:
      1. 遗传算法多甲板全局寻优 (GA Optimization)
      2. 最小满足骨材与板厚规格推荐
      3. 单甲板 / 自定义截面规范校核
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)

        # 缓存当前优化结果
        self.last_hof = None
        self.last_history = None
        self.last_table_data = None
        self.last_par_base = None
        self._is_optimizing = False
        self._optimization_process = None
        self._optimization_queue = None
        self._optimization_poll_job = None
        self._optimization_inputs = None
        self._optimization_result_payload = None
        self._optimization_error = None
        self._worker_exit_polls = 0

        self._build_ui()

    def _on_top_calc_clicked(self):
        cur_tab = self.tabview.get() if hasattr(self, "tabview") else ""
        if "寻优" in cur_tab or "Optimization" in cur_tab:
            self._start_optimization_process()
        else:
            self._calc_manual_check()

    def _build_ui(self):
        header_frame = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        header_frame.columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=15, pady=8)

        ctk.CTkLabel(
            title_box,
            text="🚗 车辆甲板车轮载荷与构件寻优 (Vehicle Deck Wheel Loading & Optimization)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5  |  含遗传算法多甲板全局寻优与自定义截面规范校核",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        ).pack(anchor="w")

        self.btn_run_opt = ctk.CTkButton(
            header_frame,
            text="⚡ 执行计算",
            width=115,
            height=34,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._on_top_calc_clicked
        )
        self.btn_run_opt.grid(row=0, column=1, sticky="e", padx=15, pady=8)

        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=8, pady=(2, 8))

        tab_opt = self.tabview.add(" 🧬 车轮载荷甲板全局寻优 (GA Optimization) ")
        tab_man = self.tabview.add(" 🔍 自定义截面规范校核 (Manual Check) ")

        self._build_tab_optimization(tab_opt)
        self._build_tab_manual_check(tab_man)
        self._sync_manual_deck_options()

    # ========================================================================
    # Tab 1: 全局寻优界面 (GA Optimization)
    # ========================================================================
    def _build_tab_optimization(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，杜绝随窗口拉伸变形)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1080)

        # --------------------------------------------------------------------
        # 左侧: 参数输入与载荷列表卡片 (固定宽度 500px)
        # --------------------------------------------------------------------
        left_frame = ctk.CTkScrollableFrame(h_scroll, width=500, corner_radius=8, label_text="车辆甲板参数与车轮载荷输入 (Inputs)")
        left_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        left_frame.columnconfigure(1, weight=1)

        row_idx = 0

        # 1. 工况与总体参数
        ctk.CTkLabel(left_frame, text="【1. 总体尺度与设计工况】", font=ctk.CTkFont(weight="bold")).grid(row=row_idx, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 2))
        row_idx += 1

        ctk.CTkLabel(left_frame, text="甲板计算宽度 D (m):").grid(row=row_idx, column=0, sticky="w", padx=8, pady=3)
        self.entry_d = ctk.CTkEntry(left_frame)
        self.entry_d.insert(0, "30.0")
        self.entry_d.grid(row=row_idx, column=1, sticky="ew", padx=8, pady=3)
        row_idx += 1

        ctk.CTkLabel(left_frame, text="设计工况 (Load Case):").grid(row=row_idx, column=0, sticky="w", padx=8, pady=3)
        self.combo_state = ctk.CTkOptionMenu(
            left_frame,
            values=["港内工况 (At Harbour, AC-I)", "海上工况 (At Seas, AC-II)"],
            command=self._on_state_change
        )
        self.combo_state.set("港内工况 (At Harbour, AC-I)")
        self.combo_state.grid(row=row_idx, column=1, sticky="ew", padx=8, pady=3)
        row_idx += 1

        ctk.CTkLabel(left_frame, text="板腐蚀余量 tc_plate (mm):").grid(row=row_idx, column=0, sticky="w", padx=8, pady=3)
        self.entry_tc_plate = ctk.CTkEntry(left_frame)
        self.entry_tc_plate.insert(0, "1.5")
        self.entry_tc_plate.grid(row=row_idx, column=1, sticky="ew", padx=8, pady=3)
        row_idx += 1

        ctk.CTkLabel(left_frame, text="骨材腐蚀余量 tc_stiff (mm):").grid(row=row_idx, column=0, sticky="w", padx=8, pady=3)
        self.entry_tc_stiff = ctk.CTkEntry(left_frame)
        self.entry_tc_stiff.insert(0, "1.0")
        self.entry_tc_stiff.grid(row=row_idx, column=1, sticky="ew", padx=8, pady=3)
        row_idx += 1

        # 2. 搜索范围与步长
        ctk.CTkLabel(left_frame, text="【2. 构件布局搜索空间 (mm)】", font=ctk.CTkFont(weight="bold")).grid(row=row_idx, column=0, columnspan=2, sticky="w", padx=6, pady=(10, 2))
        row_idx += 1

        # 跨距 l 范围
        l_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        l_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        l_box.columnconfigure(1, weight=1)
        l_box.columnconfigure(3, weight=1)
        l_box.columnconfigure(5, weight=1)
        ctk.CTkLabel(l_box, text="跨距 l 范围:").grid(row=0, column=0, sticky="w")
        self.entry_l_min = ctk.CTkEntry(l_box, width=65)
        self.entry_l_min.insert(0, "2000.0")
        self.entry_l_min.grid(row=0, column=1, sticky="ew", padx=2)
        ctk.CTkLabel(l_box, text="~").grid(row=0, column=2)
        self.entry_l_max = ctk.CTkEntry(l_box, width=65)
        self.entry_l_max.insert(0, "3500.0")
        self.entry_l_max.grid(row=0, column=3, sticky="ew", padx=2)
        ctk.CTkLabel(l_box, text="步长:").grid(row=0, column=4, padx=(4, 0))
        self.entry_l_step = ctk.CTkEntry(l_box, width=50)
        self.entry_l_step.insert(0, "10.0")
        self.entry_l_step.grid(row=0, column=5, sticky="ew", padx=2)
        row_idx += 1

        # 间距 b 范围
        b_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        b_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        b_box.columnconfigure(1, weight=1)
        b_box.columnconfigure(3, weight=1)
        b_box.columnconfigure(5, weight=1)
        ctk.CTkLabel(b_box, text="间距 b 范围:").grid(row=0, column=0, sticky="w")
        self.entry_b_min = ctk.CTkEntry(b_box, width=65)
        self.entry_b_min.insert(0, "400.0")
        self.entry_b_min.grid(row=0, column=1, sticky="ew", padx=2)
        ctk.CTkLabel(b_box, text="~").grid(row=0, column=2)
        self.entry_b_max = ctk.CTkEntry(b_box, width=65)
        self.entry_b_max.insert(0, "800.0")
        self.entry_b_max.grid(row=0, column=3, sticky="ew", padx=2)
        ctk.CTkLabel(b_box, text="步长:").grid(row=0, column=4, padx=(4, 0))
        self.entry_b_step = ctk.CTkEntry(b_box, width=50)
        self.entry_b_step.insert(0, "5.0")
        self.entry_b_step.grid(row=0, column=5, sticky="ew", padx=2)
        row_idx += 1

        # 3. 规范强度与应力系数 (模板与全局默认)
        sec3_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        sec3_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=(10, 2))
        sec3_box.columnconfigure(0, weight=1)
        ctk.CTkLabel(sec3_box, text="【3. 规范强度与应力参数】", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            sec3_box,
            text="📋 同步至表格所有行",
            width=135,
            height=26,
            font=ctk.CTkFont(size=12),
            fg_color=("#3b82f6", "#2563eb"),
            hover_color=("#2563eb", "#1d4ed8"),
            command=self._sync_global_to_all_rows
        ).grid(row=0, column=1, sticky="e")
        row_idx += 1

        # ReH 与 船体梁应力 sigma_hg
        mat_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        mat_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        mat_box.columnconfigure(1, weight=1)
        mat_box.columnconfigure(3, weight=1)
        ctk.CTkLabel(mat_box, text="屈服极限 ReH:").grid(row=0, column=0, sticky="w")
        self.combo_reh = ctk.CTkOptionMenu(mat_box, values=["235.0", "315.0", "355.0", "390.0"], width=90)
        self.combo_reh.set("235.0")
        self.combo_reh.grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkLabel(mat_box, text="梁正应力 σhg:").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.entry_sigmahg = ctk.CTkEntry(mat_box, width=70)
        self.entry_sigmahg.insert(0, "80.0")
        self.entry_sigmahg.grid(row=0, column=3, sticky="ew", padx=4)
        row_idx += 1

        # 骨材与板许用应力系数
        coef_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        coef_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        coef_box.columnconfigure(1, weight=1)
        coef_box.columnconfigure(3, weight=1)
        coef_box.columnconfigure(5, weight=1)
        ctk.CTkLabel(coef_box, text="骨材 αs/βs/Cs:").grid(row=0, column=0, sticky="w")
        self.combo_alphas = ctk.CTkOptionMenu(coef_box, values=["0.0", "1.0"], width=55)
        self.combo_alphas.set("1.0")
        self.combo_alphas.grid(row=0, column=1, sticky="ew", padx=2)
        self.combo_betas = ctk.CTkOptionMenu(coef_box, values=["0.85", "0.95", "1.00", "1.10", "1.15", "1.20"], width=65)
        self.combo_betas.set("0.95")
        self.combo_betas.grid(row=0, column=2, sticky="ew", padx=2)
        self.combo_cs_max = ctk.CTkOptionMenu(coef_box, values=["0.85", "0.95", "1.00", "1.15"], width=60)
        self.combo_cs_max.set("0.85")
        self.combo_cs_max.grid(row=0, column=3, sticky="ew", padx=2)
        row_idx += 1

        coef_box2 = ctk.CTkFrame(left_frame, fg_color="transparent")
        coef_box2.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        coef_box2.columnconfigure(1, weight=1)
        coef_box2.columnconfigure(3, weight=1)
        coef_box2.columnconfigure(5, weight=1)
        ctk.CTkLabel(coef_box2, text="甲板 αa/βa/Ca:").grid(row=0, column=0, sticky="w")
        self.combo_alphaa = ctk.CTkOptionMenu(coef_box2, values=["0.0", "0.5", "1.0"], width=55)
        self.combo_alphaa.set("1.0")
        self.combo_alphaa.grid(row=0, column=1, sticky="ew", padx=2)
        self.combo_betaa = ctk.CTkOptionMenu(coef_box2, values=["1.80", "1.90", "2.00", "2.10"], width=65)
        self.combo_betaa.set("1.90")
        self.combo_betaa.grid(row=0, column=2, sticky="ew", padx=2)
        self.combo_ca_max = ctk.CTkOptionMenu(coef_box2, values=["1.80", "2.00"], width=60)
        self.combo_ca_max.set("1.80")
        self.combo_ca_max.grid(row=0, column=3, sticky="ew", padx=2)
        row_idx += 1

        # 加速度 az 与 g
        acc_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        acc_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        acc_box.columnconfigure(1, weight=1)
        acc_box.columnconfigure(3, weight=1)
        ctk.CTkLabel(acc_box, text="重力 g (m/s²):").grid(row=0, column=0, sticky="w")
        self.entry_g = ctk.CTkEntry(acc_box, width=70)
        self.entry_g.insert(0, "9.81")
        self.entry_g.grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkLabel(acc_box, text="波浪垂向 az:").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.entry_az = ctk.CTkEntry(acc_box, width=70)
        self.entry_az.insert(0, "4.5")
        self.entry_az.grid(row=0, column=3, sticky="ew", padx=4)
        row_idx += 1

        # 4. 遗传算法参数
        ctk.CTkLabel(left_frame, text="【4. 算法迭代参数】", font=ctk.CTkFont(weight="bold")).grid(row=row_idx, column=0, columnspan=2, sticky="w", padx=6, pady=(10, 2))
        row_idx += 1

        ga_box = ctk.CTkFrame(left_frame, fg_color="transparent")
        ga_box.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        ga_box.columnconfigure(1, weight=1)
        ga_box.columnconfigure(3, weight=1)
        ctk.CTkLabel(ga_box, text="种群数量:").grid(row=0, column=0, sticky="w")
        self.entry_pop = ctk.CTkEntry(ga_box, width=65)
        self.entry_pop.insert(0, "80")
        self.entry_pop.grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkLabel(ga_box, text="最大代数:").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.entry_gen = ctk.CTkEntry(ga_box, width=65)
        self.entry_gen.insert(0, "25")
        self.entry_gen.grid(row=0, column=3, sticky="ew", padx=4)
        row_idx += 1

        # 5. 各甲板车轮载荷列表 (表格)
        ctk.CTkLabel(left_frame, text="【5. 各甲板车轮载荷定义 (支持单甲板多工况与层专属参数)】", font=ctk.CTkFont(weight="bold")).grid(row=row_idx, column=0, columnspan=2, sticky="w", padx=6, pady=(12, 2))
        row_idx += 1

        # Treeview 表格展示甲板载荷
        table_container = ctk.CTkFrame(left_frame, corner_radius=6)
        table_container.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        table_container.columnconfigure(0, weight=1)
        table_container.rowconfigure(0, weight=1)
        row_idx += 1

        cols = ("deck", "Q", "n0", "a1", "b1", "reh", "sigmahg", "az", "stiff_coef", "plate_coef")
        self.tree_loads = ttk.Treeview(table_container, columns=cols, show="headings", height=5, style="Custom.Treeview")
        self.tree_loads.heading("deck", text="甲板层")
        self.tree_loads.heading("Q", text="轴重 Q (t)")
        self.tree_loads.heading("n0", text="车轮数 n0")
        self.tree_loads.heading("a1", text="长 a1 (mm)")
        self.tree_loads.heading("b1", text="宽 b1 (mm)")
        self.tree_loads.heading("reh", text="屈服 ReH")
        self.tree_loads.heading("sigmahg", text="梁应力 σhg")
        self.tree_loads.heading("az", text="垂向 az")
        self.tree_loads.heading("stiff_coef", text="骨材 αs/βs/Cs")
        self.tree_loads.heading("plate_coef", text="甲板 αa/βa/Ca")

        self.tree_loads.column("deck", width=75, anchor="center")
        self.tree_loads.column("Q", width=70, anchor="center")
        self.tree_loads.column("n0", width=65, anchor="center")
        self.tree_loads.column("a1", width=75, anchor="center")
        self.tree_loads.column("b1", width=75, anchor="center")
        self.tree_loads.column("reh", width=80, anchor="center")
        self.tree_loads.column("sigmahg", width=85, anchor="center")
        self.tree_loads.column("az", width=70, anchor="center")
        self.tree_loads.column("stiff_coef", width=95, anchor="center")
        self.tree_loads.column("plate_coef", width=95, anchor="center")

        scroll_loads_y = ctk.CTkScrollbar(table_container, orientation="vertical", command=self.tree_loads.yview)
        scroll_loads_x = ctk.CTkScrollbar(table_container, orientation="horizontal", command=self.tree_loads.xview)
        self.tree_loads.configure(yscrollcommand=scroll_loads_y.set, xscrollcommand=scroll_loads_x.set)

        self.tree_loads.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        scroll_loads_y.grid(row=0, column=1, sticky="ns")
        scroll_loads_x.grid(row=1, column=0, sticky="ew")

        # 双击任意行快捷打开编辑对话框
        self.tree_loads.bind("<Double-1>", lambda event: self._edit_selected_load())

        # 预置默认载荷数据
        self._preset_default_loads()

        # 表格操作按钮
        btn_row = ctk.CTkFrame(left_frame, fg_color="transparent")
        btn_row.grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        row_idx += 1
        ctk.CTkButton(btn_row, text="➕ 新增载荷/工况", width=95, height=30, font=ctk.CTkFont(size=12), command=self._add_load_dialog).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="✏️ 编辑选中", width=85, height=30, font=ctk.CTkFont(size=12), command=self._edit_selected_load).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="➖ 删除选中", width=85, height=30, font=ctk.CTkFont(size=12), fg_color="#c62828", hover_color="#b71c1c", command=self._delete_selected_load).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="🔄 重置示例", width=80, height=30, font=ctk.CTkFont(size=12), fg_color="gray", command=self._preset_default_loads).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="📁 导入Excel", width=85, height=30, font=ctk.CTkFont(size=12), command=self._import_loads_file).pack(side="right", padx=2)

        # --------------------------------------------------------------------
        # 右侧: 优化结果、最小骨材推荐与方案详情 (固定宽度 560px)
        # --------------------------------------------------------------------
        right_frame = ctk.CTkScrollableFrame(h_scroll, width=560, corner_radius=8, label_text="遗传算法寻优结果与推荐选型 (Results)")
        right_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        right_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, left_frame, right_frame)

        # 1. 状态徽章
        self.opt_badge = ctk.CTkLabel(
            right_frame, text="等待优化计算...", corner_radius=8,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.opt_badge.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 6))

        # 2. 方案选择与汇总信息栏
        top_bar = ctk.CTkFrame(right_frame, corner_radius=8, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        top_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        top_bar.columnconfigure(1, weight=1)

        ctk.CTkLabel(top_bar, text="方案切换 (Top 10):", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.combo_candidate = ctk.CTkOptionMenu(
            top_bar, values=["暂无候选方案"], command=self._on_candidate_selected, height=32, font=ctk.CTkFont(size=13)
        )
        self.combo_candidate.grid(row=0, column=1, sticky="ew", padx=6, pady=6)

        self.btn_export_res = ctk.CTkButton(top_bar, text="💾 导出Excel", width=95, height=32, font=ctk.CTkFont(size=13), command=self._export_results_excel)
        self.btn_export_res.grid(row=0, column=2, padx=6, pady=6)

        # 3. 推荐最小骨材规格卡片 (重点高亮显示)
        self.card_recommend = ctk.CTkFrame(right_frame, corner_radius=8, fg_color=("#e3f2fd", "#102a43"), border_width=1, border_color=("#90caf9", "#1e3a5f"))
        self.card_recommend.grid(row=2, column=0, sticky="ew", padx=8, pady=6)
        self.card_recommend.columnconfigure(0, weight=1)

        self.lbl_rec_title = ctk.CTkLabel(
            self.card_recommend, text="🌟 【推荐满足的最小骨材与板厚规格】",
            font=ctk.CTkFont(size=15, weight="bold"), text_color=("#0d47a1", "#90caf9")
        )
        self.lbl_rec_title.grid(row=0, column=0, sticky="w", padx=10, pady=(8, 4))

        self.lbl_rec_content = ctk.CTkLabel(
            self.card_recommend,
            text="运行寻优算法后，将在此处直接呈现各甲板推荐满足的最小球扁钢规格(HP)与最小板厚，无需图形渲染即可直观查看选型结论。",
            justify="left", font=ctk.CTkFont(size=13), text_color=("#1565c0", "#bbdefb")
        )
        self.lbl_rec_content.grid(row=1, column=0, sticky="w", padx=10, pady=(2, 8))

        # 4. 结果展示容器 (含最终包络选型表、各工况详细尺寸表与规范校核书)
        res_tabs = ctk.CTkTabview(right_frame, corner_radius=6, height=380)
        res_tabs.grid(row=3, column=0, sticky="nsew", padx=8, pady=(4, 8))
        tab_envelope = res_tabs.add(" 🏆 各甲板最终包络选型 (Envelopes) ")
        tab_table = res_tabs.add(" 📋 各工况详细计算尺寸表 (All Cases) ")
        tab_report = res_tabs.add(" 📝 规范校核书 (Report) ")

        # 4.1 各甲板最终包络选型表 (合并同一甲板多工况的综合控制尺寸与构件)
        tab_envelope.columnconfigure(0, weight=1)
        tab_envelope.rowconfigure(0, weight=1)

        env_cols = ("deck", "cases", "req_Z", "act_Z", "t_gross", "t_net", "stiff_safe", "weight", "t_pe", "t_pa")
        self.tree_envelope = ttk.Treeview(tab_envelope, columns=env_cols, show="headings", style="Custom.Treeview")
        self.tree_envelope.heading("deck", text="甲板层")
        self.tree_envelope.heading("cases", text="包含工况数")
        self.tree_envelope.heading("req_Z", text="包络要求Z(cm³)")
        self.tree_envelope.heading("act_Z", text="提供净Z(cm³)")
        self.tree_envelope.heading("t_gross", text="推荐毛板厚(mm)")
        self.tree_envelope.heading("t_net", text="对应净板厚(mm)")
        self.tree_envelope.heading("stiff_safe", text="推荐球扁钢规格")
        self.tree_envelope.heading("weight", text="单甲板毛重(kg/m)")
        self.tree_envelope.heading("t_pe", text="垂直毛厚")
        self.tree_envelope.heading("t_pa", text="平行毛厚")

        self.tree_envelope.column("deck", width=70, anchor="center")
        self.tree_envelope.column("cases", width=80, anchor="center")
        self.tree_envelope.column("req_Z", width=85, anchor="center")
        self.tree_envelope.column("act_Z", width=85, anchor="center")
        self.tree_envelope.column("t_gross", width=95, anchor="center")
        self.tree_envelope.column("t_net", width=85, anchor="center")
        self.tree_envelope.column("stiff_safe", width=105, anchor="center")
        self.tree_envelope.column("weight", width=95, anchor="center")
        self.tree_envelope.column("t_pe", width=70, anchor="center")
        self.tree_envelope.column("t_pa", width=70, anchor="center")

        scroll_env_y = ctk.CTkScrollbar(tab_envelope, orientation="vertical", command=self.tree_envelope.yview)
        scroll_env_x = ctk.CTkScrollbar(tab_envelope, orientation="horizontal", command=self.tree_envelope.xview)
        self.tree_envelope.configure(yscrollcommand=scroll_env_y.set, xscrollcommand=scroll_env_x.set)

        self.tree_envelope.grid(row=0, column=0, sticky="nsew")
        scroll_env_y.grid(row=0, column=1, sticky="ns")
        scroll_env_x.grid(row=1, column=0, sticky="ew")

        # 4.2 各工况详细计算尺寸表 (所有载荷工况独立计算清单)
        tab_table.columnconfigure(0, weight=1)
        tab_table.rowconfigure(0, weight=1)

        detail_cols = ("case_no", "deck", "Q", "req_Z", "act_Z", "t_safe", "stiff_safe", "weight_safe", "t_pe", "stiff_pe", "t_pa", "stiff_pa")
        self.tree_details = ttk.Treeview(tab_table, columns=detail_cols, show="headings", style="Custom.Treeview")
        self.tree_details.heading("case_no", text="序号")
        self.tree_details.heading("deck", text="甲板工况")
        self.tree_details.heading("Q", text="轴重(t)")
        self.tree_details.heading("req_Z", text="要求Z(cm³)")
        self.tree_details.heading("act_Z", text="提供Z(cm³)")
        self.tree_details.heading("t_safe", text="工况毛厚(mm)")
        self.tree_details.heading("stiff_safe", text="工况推荐骨材")
        self.tree_details.heading("weight_safe", text="工况单重(kg/m)")
        self.tree_details.heading("t_pe", text="垂直板厚")
        self.tree_details.heading("stiff_pe", text="垂直骨材")
        self.tree_details.heading("t_pa", text="平行板厚")
        self.tree_details.heading("stiff_pa", text="平行骨材")

        self.tree_details.column("case_no", width=45, anchor="center")
        self.tree_details.column("deck", width=95, anchor="center")
        self.tree_details.column("Q", width=60, anchor="center")
        self.tree_details.column("req_Z", width=75, anchor="center")
        self.tree_details.column("act_Z", width=75, anchor="center")
        self.tree_details.column("t_safe", width=85, anchor="center")
        self.tree_details.column("stiff_safe", width=95, anchor="center")
        self.tree_details.column("weight_safe", width=85, anchor="center")
        self.tree_details.column("t_pe", width=65, anchor="center")
        self.tree_details.column("stiff_pe", width=80, anchor="center")
        self.tree_details.column("t_pa", width=65, anchor="center")
        self.tree_details.column("stiff_pa", width=80, anchor="center")

        scroll_y = ctk.CTkScrollbar(tab_table, orientation="vertical", command=self.tree_details.yview)
        scroll_x = ctk.CTkScrollbar(tab_table, orientation="horizontal", command=self.tree_details.xview)
        self.tree_details.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        self.tree_details.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        # 4.3 计算书页面
        tab_report.columnconfigure(0, weight=1)
        tab_report.rowconfigure(0, weight=1)
        self.txt_report = ctk.CTkTextbox(tab_report, font=ctk.CTkFont(family="Consolas", size=13))
        self.txt_report.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

    # ========================================================================
    # Tab 2: 单甲板 / 自定义截面规范校核 (Manual Check)
    # ========================================================================
    def _build_tab_manual_check(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，杜绝随窗口拉伸变形)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1080)

        # 左侧: 手工输入 (固定宽度 480px)
        m_left = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="构件尺寸与校核输入 (Manual Inputs)")
        m_left.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        m_left.columnconfigure(1, weight=1)

        ctk.CTkLabel(m_left, text="【甲板跨长与骨材间距】", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 2))

        ctk.CTkLabel(m_left, text="骨材跨长 l (mm):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_l = ctk.CTkEntry(m_left)
        self.man_entry_l.insert(0, "2400.0")
        self.man_entry_l.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="骨材间距 b (mm):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_b = ctk.CTkEntry(m_left)
        self.man_entry_b.insert(0, "600.0")
        self.man_entry_b.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="【选用甲板车轮载荷】", font=ctk.CTkFont(weight="bold")).grid(row=3, column=0, columnspan=2, sticky="w", padx=6, pady=(12, 2))

        ctk.CTkLabel(m_left, text="对应甲板层:").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.man_combo_deck = ctk.CTkOptionMenu(m_left, values=["Deck 1", "Deck 2"], height=32, font=ctk.CTkFont(size=13))
        self.man_combo_deck.grid(row=4, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="【实际构件尺寸 - 供应力校核】", font=ctk.CTkFont(weight="bold")).grid(row=5, column=0, columnspan=2, sticky="w", padx=6, pady=(12, 2))

        ctk.CTkLabel(m_left, text="甲板毛板厚 t_act (mm):").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_t = ctk.CTkEntry(m_left)
        self.man_entry_t.insert(0, "16.0")
        self.man_entry_t.grid(row=6, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="球扁钢高度 bhw (mm):").grid(row=7, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_bhw = ctk.CTkEntry(m_left)
        self.man_entry_bhw.insert(0, "200.0")
        self.man_entry_bhw.grid(row=7, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="球扁钢厚度 btw (mm):").grid(row=8, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_btw = ctk.CTkEntry(m_left)
        self.man_entry_btw.insert(0, "10.0")
        self.man_entry_btw.grid(row=8, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="板腐蚀余量 tc_plate (mm):").grid(row=9, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_tc_plate = ctk.CTkEntry(m_left)
        self.man_entry_tc_plate.insert(0, "1.5")
        self.man_entry_tc_plate.grid(row=9, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(m_left, text="骨材腐蚀余量 tc_stiff (mm):").grid(row=10, column=0, sticky="w", padx=8, pady=4)
        self.man_entry_tc_stiff = ctk.CTkEntry(m_left)
        self.man_entry_tc_stiff.insert(0, "1.0")
        self.man_entry_tc_stiff.grid(row=10, column=1, sticky="ew", padx=8, pady=4)

        # 右侧: 校核结果展示 (固定宽度 540px)
        m_right = ctk.CTkScrollableFrame(h_scroll, width=700, corner_radius=8, label_text="自定义截面校核结论 (Manual Results)")
        m_right.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        m_right.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, m_left, m_right)

        self.man_badge = ctk.CTkLabel(
            m_right, text="等待校核...", corner_radius=8,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.man_badge.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 6))

        # 结果对比表格
        man_table_frame = ctk.CTkFrame(m_right, corner_radius=6)
        man_table_frame.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        man_table_frame.columnconfigure(0, weight=1)

        m_cols = ("cond", "req_Z", "act_Z", "z_res", "req_t", "act_t", "t_res")
        self.tree_man = ttk.Treeview(man_table_frame, columns=m_cols, show="headings", height=4, style="Custom.Treeview")
        self.tree_man.heading("cond", text="校核方向/工况")
        self.tree_man.heading("req_Z", text="要求Z(cm³)")
        self.tree_man.heading("act_Z", text="提供Z(cm³)")
        self.tree_man.heading("z_res", text="模数判定")
        self.tree_man.heading("req_t", text="要求板厚(mm)")
        self.tree_man.heading("act_t", text="提供板厚(mm)")
        self.tree_man.heading("t_res", text="板厚判定")

        for c in m_cols:
            self.tree_man.column(c, width=70, anchor="center")
        self.tree_man.column("cond", width=90)
        self.tree_man.grid(row=0, column=0, sticky="ew", padx=2, pady=2)

        # 详细计算书输出
        self.man_txt_res = ctk.CTkTextbox(m_right, height=280, font=ctk.CTkFont(family="Consolas", size=13))
        self.man_txt_res.grid(row=2, column=0, sticky="ew", padx=8, pady=6)

    # ========================================================================
    # 业务逻辑与事件驱动
    # ========================================================================
    def _on_state_change(self, choice):
        # 港内工况与海上工况自动推荐 betas 与 betaa
        if "港内" in choice:
            self.combo_betas.set("0.95")
            self.combo_betaa.set("1.90")
        else:
            self.combo_betas.set("1.10")
            self.combo_betaa.set("2.00")

    def _preset_default_loads(self):
        """恢复/加载默认演示车轮载荷 (包含同甲板多工况)"""
        for item in self.tree_loads.get_children():
            self.tree_loads.delete(item)
        defaults = [
            ("Deck 1", "30.0", "2", "300.0", "150.0", "355.0", "80.0", "4.50", "1.0/0.95/0.85", "1.0/1.90/1.80"),
            ("Deck 1", "45.0", "4", "350.0", "200.0", "355.0", "80.0", "4.50", "1.0/0.95/0.85", "1.0/1.90/1.80"),
            ("Deck 2", "15.0", "2", "200.0", "150.0", "235.0", "60.0", "4.50", "1.0/0.95/0.85", "1.0/1.90/1.80")
        ]
        for row in defaults:
            self.tree_loads.insert("", tk.END, values=row)
        self._sync_manual_deck_options()

    def _sync_manual_deck_options(self):
        if not hasattr(self, 'man_combo_deck'):
            return
        opts = []
        for idx, child in enumerate(self.tree_loads.get_children(), start=1):
            v = self.tree_loads.item(child, "values")
            if v:
                opts.append(f"工况{idx}: {v[0]} (Q={v[1]}t, a1={v[3]}, b1={v[4]})")
        if not opts:
            opts = ["暂无甲板载荷"]
        self.man_combo_deck.configure(values=opts)
        self.man_combo_deck.set(opts[0])

    def _sync_global_to_all_rows(self):
        """将 Section 3 的当前全局模板参数一键同步至 Section 5 表格所有行"""
        reh = self.combo_reh.get()
        sig = self.entry_sigmahg.get()
        az = self.entry_az.get()
        stiff_s = f"{self.combo_alphas.get()}/{self.combo_betas.get()}/{self.combo_cs_max.get()}"
        plate_s = f"{self.combo_alphaa.get()}/{self.combo_betaa.get()}/{self.combo_ca_max.get()}"

        children = self.tree_loads.get_children()
        if not children:
            messagebox.showinfo("提示", "当前载荷表格为空，无需同步。")
            return

        for child in children:
            v = list(self.tree_loads.item(child, "values"))
            while len(v) < 10:
                v.append("")
            v[5] = f"{float(reh):.1f}"
            v[6] = f"{float(sig):.1f}"
            v[7] = f"{float(az):.2f}"
            v[8] = stiff_s
            v[9] = plate_s
            self.tree_loads.item(child, values=tuple(v))
        messagebox.showinfo("同步成功", f"已成功将规范强度与应力参数同步至全部 {len(children)} 行甲板载荷。")

    def _add_load_dialog(self):
        """弹出新增甲板车轮载荷/工况对话框"""
        self._open_load_dialog(edit_item=None)

    def _edit_selected_load(self):
        """弹出编辑当前选中甲板载荷/工况对话框"""
        sel = self.tree_loads.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在表格中点击选中需要编辑的甲板载荷行。")
            return
        self._open_load_dialog(edit_item=sel[0])

    def _open_load_dialog(self, edit_item=None):
        dialog = ctk.CTkToplevel(self)
        is_edit = edit_item is not None
        dialog.title("编辑甲板车轮载荷/工况" if is_edit else "新增甲板车轮载荷/工况")
        dialog.geometry("450, 560")
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()

        cur_vals = self.tree_loads.item(edit_item, "values") if is_edit else None

        # 收集已有甲板名称以供下拉复选 (同一甲板增加多个载荷工况)
        existing_decks = []
        for child in self.tree_loads.get_children():
            v = self.tree_loads.item(child, "values")
            if v and v[0] not in existing_decks:
                existing_decks.append(v[0])
        next_dname = f"Deck {len(existing_decks) + 1}"
        combo_deck_options = existing_decks + ([next_dname] if next_dname not in existing_decks else [])
        if not combo_deck_options:
            combo_deck_options = ["Deck 1"]

        scroll_dlg = ctk.CTkScrollableFrame(dialog, corner_radius=6)
        scroll_dlg.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        scroll_dlg.columnconfigure(1, weight=1)

        row_d = 0
        ctk.CTkLabel(scroll_dlg, text="【1. 归属甲板层】", font=ctk.CTkFont(weight="bold")).grid(row=row_d, column=0, columnspan=2, sticky="w", pady=(2, 4))
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="甲板层 (可选择已有或直接输入):").grid(row=row_d, column=0, sticky="w", pady=3)
        c_deck = ctk.CTkComboBox(scroll_dlg, values=combo_deck_options)
        if is_edit and cur_vals:
            c_deck.set(str(cur_vals[0]))
        else:
            c_deck.set(combo_deck_options[0] if combo_deck_options else "Deck 1")
        c_deck.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="【2. 车轮载荷参数】", font=ctk.CTkFont(weight="bold")).grid(row=row_d, column=0, columnspan=2, sticky="w", pady=(10, 4))
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="轴重/车轮重 Q (t):").grid(row=row_d, column=0, sticky="w", pady=3)
        e_q = ctk.CTkEntry(scroll_dlg)
        e_q.insert(0, str(cur_vals[1]) if is_edit and cur_vals else "25.0")
        e_q.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="印痕车轮数 n0:").grid(row=row_d, column=0, sticky="w", pady=3)
        e_n = ctk.CTkEntry(scroll_dlg)
        e_n.insert(0, str(cur_vals[2]) if is_edit and cur_vals else "2")
        e_n.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="印痕长边 a1 (mm):").grid(row=row_d, column=0, sticky="w", pady=3)
        e_a = ctk.CTkEntry(scroll_dlg)
        e_a.insert(0, str(cur_vals[3]) if is_edit and cur_vals else "250.0")
        e_a.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="印痕短边 b1 (mm):").grid(row=row_d, column=0, sticky="w", pady=3)
        e_b = ctk.CTkEntry(scroll_dlg)
        e_b.insert(0, str(cur_vals[4]) if is_edit and cur_vals else "150.0")
        e_b.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="【3. 该层独立规范强度与应力参数】", font=ctk.CTkFont(weight="bold")).grid(row=row_d, column=0, columnspan=2, sticky="w", pady=(10, 4))
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="屈服极限 ReH (N/mm²):").grid(row=row_d, column=0, sticky="w", pady=3)
        c_reh = ctk.CTkOptionMenu(scroll_dlg, values=["235.0", "315.0", "355.0", "390.0"])
        c_reh.set(str(cur_vals[5]) if (is_edit and cur_vals and len(cur_vals) > 5) else self.combo_reh.get())
        c_reh.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="梁正应力 σhg (N/mm²):").grid(row=row_d, column=0, sticky="w", pady=3)
        e_sig = ctk.CTkEntry(scroll_dlg)
        e_sig.insert(0, str(cur_vals[6]) if (is_edit and cur_vals and len(cur_vals) > 6) else self.entry_sigmahg.get())
        e_sig.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        ctk.CTkLabel(scroll_dlg, text="波浪垂向加速度 az (m/s²):").grid(row=row_d, column=0, sticky="w", pady=3)
        e_az = ctk.CTkEntry(scroll_dlg)
        e_az.insert(0, str(cur_vals[7]) if (is_edit and cur_vals and len(cur_vals) > 7) else self.entry_az.get())
        e_az.grid(row=row_d, column=1, sticky="ew", pady=3)
        row_d += 1

        # 骨材参数
        stiff_box = ctk.CTkFrame(scroll_dlg, fg_color="transparent")
        stiff_box.grid(row=row_d, column=0, columnspan=2, sticky="ew", pady=3)
        stiff_box.columnconfigure(1, weight=1)
        stiff_box.columnconfigure(2, weight=1)
        stiff_box.columnconfigure(3, weight=1)
        ctk.CTkLabel(stiff_box, text="骨材 αs/βs/Cs:").grid(row=0, column=0, sticky="w")
        c_alphas = ctk.CTkOptionMenu(stiff_box, values=["0.0", "1.0"], width=65)
        c_betas = ctk.CTkOptionMenu(stiff_box, values=["0.85", "0.95", "1.00", "1.10", "1.15", "1.20"], width=75)
        c_cs_max = ctk.CTkOptionMenu(stiff_box, values=["0.85", "0.95", "1.00", "1.15"], width=70)

        cur_stiff_s = cur_vals[8] if (is_edit and cur_vals and len(cur_vals) > 8 and "/" in str(cur_vals[8])) else None
        if cur_stiff_s:
            s_parts = cur_stiff_s.split("/")
            c_alphas.set(s_parts[0])
            c_betas.set(s_parts[1])
            c_cs_max.set(s_parts[2])
        else:
            c_alphas.set(self.combo_alphas.get())
            c_betas.set(self.combo_betas.get())
            c_cs_max.set(self.combo_cs_max.get())

        c_alphas.grid(row=0, column=1, sticky="ew", padx=2)
        c_betas.grid(row=0, column=2, sticky="ew", padx=2)
        c_cs_max.grid(row=0, column=3, sticky="ew", padx=2)
        row_d += 1

        # 甲板参数
        plate_box = ctk.CTkFrame(scroll_dlg, fg_color="transparent")
        plate_box.grid(row=row_d, column=0, columnspan=2, sticky="ew", pady=3)
        plate_box.columnconfigure(1, weight=1)
        plate_box.columnconfigure(2, weight=1)
        plate_box.columnconfigure(3, weight=1)
        ctk.CTkLabel(plate_box, text="甲板 αa/βa/Ca:").grid(row=0, column=0, sticky="w")
        c_alphaa = ctk.CTkOptionMenu(plate_box, values=["0.0", "0.5", "1.0"], width=65)
        c_betaa = ctk.CTkOptionMenu(plate_box, values=["1.80", "1.90", "2.00", "2.10"], width=75)
        c_ca_max = ctk.CTkOptionMenu(plate_box, values=["1.80", "2.00"], width=70)

        cur_plate_s = cur_vals[9] if (is_edit and cur_vals and len(cur_vals) > 9 and "/" in str(cur_vals[9])) else None
        if cur_plate_s:
            p_parts = cur_plate_s.split("/")
            c_alphaa.set(p_parts[0])
            c_betaa.set(p_parts[1])
            c_ca_max.set(p_parts[2])
        else:
            c_alphaa.set(self.combo_alphaa.get())
            c_betaa.set(self.combo_betaa.get())
            c_ca_max.set(self.combo_ca_max.get())

        c_alphaa.grid(row=0, column=1, sticky="ew", padx=2)
        c_betaa.grid(row=0, column=2, sticky="ew", padx=2)
        c_ca_max.grid(row=0, column=3, sticky="ew", padx=2)
        row_d += 1

        def _save():
            try:
                dname = c_deck.get().strip()
                if not dname:
                    messagebox.showerror("错误", "甲板层名称不能为空。")
                    return
                q_val = float(e_q.get())
                n_val = int(float(e_n.get()))
                a_val = float(e_a.get())
                b_val = float(e_b.get())
                reh_val = float(c_reh.get())
                sig_val = float(e_sig.get())
                az_val = float(e_az.get())
                stiff_s = f"{c_alphas.get()}/{c_betas.get()}/{c_cs_max.get()}"
                plate_s = f"{c_alphaa.get()}/{c_betaa.get()}/{c_ca_max.get()}"

                new_row = (
                    dname, f"{q_val:.1f}", str(n_val), f"{a_val:.1f}", f"{b_val:.1f}",
                    f"{reh_val:.1f}", f"{sig_val:.1f}", f"{az_val:.2f}",
                    stiff_s, plate_s
                )
                if is_edit:
                    self.tree_loads.item(edit_item, values=new_row)
                else:
                    self.tree_loads.insert("", tk.END, values=new_row)
                self._sync_manual_deck_options()
                dialog.destroy()
            except Exception as err:
                messagebox.showerror("输入有误", f"数值输入格式错误: {err}")

        btn_box = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_box.pack(fill="x", padx=16, pady=(4, 10))
        ctk.CTkButton(btn_box, text="确认保存" if is_edit else "确认添加", width=120, command=_save).pack(side="right", padx=6)
        ctk.CTkButton(btn_box, text="取消", width=80, fg_color="gray", command=dialog.destroy).pack(side="right", padx=6)

    def _delete_selected_load(self):
        sel = self.tree_loads.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在表格中点击选中需要删除的甲板行。")
            return
        for item in sel:
            self.tree_loads.delete(item)
        self._sync_manual_deck_options()

    def _import_loads_file(self):
        path = filedialog.askopenfilename(filetypes=[("Excel Files", "*.xlsx;*.xls"), ("CSV Files", "*.csv")])
        if not path:
            return
        try:
            df = pd.read_csv(path) if path.endswith('.csv') else pd.read_excel(path)
            df = df.dropna(how='all')
            if df.empty:
                messagebox.showwarning("提示", "导入的文件内容为空。")
                return

            def_reh = self.combo_reh.get()
            def_sig = self.entry_sigmahg.get()
            def_az = self.entry_az.get()
            def_stiff = f"{self.combo_alphas.get()}/{self.combo_betas.get()}/{self.combo_cs_max.get()}"
            def_plate = f"{self.combo_alphaa.get()}/{self.combo_betaa.get()}/{self.combo_ca_max.get()}"

            for item in self.tree_loads.get_children():
                self.tree_loads.delete(item)

            for idx, r in df.iterrows():
                vals = list(r.values)
                first_val = str(vals[0]).strip()
                if not first_val.replace('.', '', 1).isdigit() and len(vals) >= 5:
                    dname = first_val
                    q_val = float(vals[1])
                    n_val = int(float(vals[2]))
                    a_val = float(vals[3])
                    b_val = float(vals[4])
                    rem = vals[5:]
                else:
                    dname = f"Deck {idx + 1}"
                    q_val = float(vals[0])
                    n_val = int(float(vals[1]))
                    a_val = float(vals[2])
                    b_val = float(vals[3])
                    rem = vals[4:]

                reh_val = str(rem[0]) if len(rem) > 0 and pd.notna(rem[0]) else def_reh
                sig_val = str(rem[1]) if len(rem) > 1 and pd.notna(rem[1]) else def_sig
                az_val = str(rem[2]) if len(rem) > 2 and pd.notna(rem[2]) else def_az
                stiff_s = str(rem[3]) if len(rem) > 3 and pd.notna(rem[3]) else def_stiff
                plate_s = str(rem[4]) if len(rem) > 4 and pd.notna(rem[4]) else def_plate

                row = (
                    dname, f"{q_val:.1f}", str(n_val), f"{a_val:.1f}", f"{b_val:.1f}",
                    f"{float(reh_val):.1f}", f"{float(sig_val):.1f}", f"{float(az_val):.2f}",
                    stiff_s, plate_s
                )
                self.tree_loads.insert("", tk.END, values=row)

            self._sync_manual_deck_options()
            messagebox.showinfo("导入成功", f"已成功从文件导入 {len(df)} 组甲板车轮载荷。")
        except Exception as e:
            messagebox.showerror("导入失败", f"读取文件异常: {e}")

    # ========================================================================
    # 遗传算法异步运行与结果刷新
    # ========================================================================
    def _start_optimization_process(self):
        if self._is_optimizing:
            messagebox.showwarning("提示", "优化计算正在进行中，请耐心等待完成。")
            return

        table_rows = []
        deck_names = []
        unique_deck_names = []
        deck_name_to_id = {}

        for child in self.tree_loads.get_children():
            v = self.tree_loads.item(child, "values")
            if not v or len(v) < 5:
                continue
            dname = str(v[0]).strip()
            deck_names.append(dname)
            if dname not in deck_name_to_id:
                deck_name_to_id[dname] = len(unique_deck_names)
                unique_deck_names.append(dname)
            did = float(deck_name_to_id[dname])

            # 载荷参数
            q_val = float(v[1])
            n_val = float(v[2])
            a_val = float(v[3])
            b_val = float(v[4])

            # 规范材质与应力参数 (支持单行专属定义，若无则回退至全局设置)
            reh_val = float(v[5]) if len(v) > 5 and v[5] else float(self.combo_reh.get())
            sig_val = float(v[6]) if len(v) > 6 and v[6] else float(self.entry_sigmahg.get())
            az_val = float(v[7]) if len(v) > 7 and v[7] else float(self.entry_az.get())

            if len(v) > 8 and "/" in str(v[8]):
                s_parts = str(v[8]).split("/")
                alphas = float(s_parts[0])
                betas = float(s_parts[1])
                cs_max = float(s_parts[2])
            else:
                alphas = float(self.combo_alphas.get())
                betas = float(self.combo_betas.get())
                cs_max = float(self.combo_cs_max.get())

            if len(v) > 9 and "/" in str(v[9]):
                p_parts = str(v[9]).split("/")
                alphaa = float(p_parts[0])
                betaa = float(p_parts[1])
                ca_max = float(p_parts[2])
            else:
                alphaa = float(self.combo_alphaa.get())
                betaa = float(self.combo_betaa.get())
                ca_max = float(self.combo_ca_max.get())

            table_rows.append([
                q_val, n_val, a_val, b_val,
                reh_val, sig_val,
                alphas, betas, cs_max,
                alphaa, betaa, ca_max,
                az_val,
                did
            ])

        if not table_rows:
            messagebox.showerror("错误", "当前未添加任何有效的甲板车轮载荷，请先新增载荷数据。")
            return

        try:
            D_val = float(self.entry_d.get())
            tc_plate = float(self.entry_tc_plate.get()) if (hasattr(self, 'entry_tc_plate') and self.entry_tc_plate.get().strip()) else 1.5
            tc_stiff = float(self.entry_tc_stiff.get()) if (hasattr(self, 'entry_tc_stiff') and self.entry_tc_stiff.get().strip()) else 1.0
            l_min = float(self.entry_l_min.get())
            l_max = float(self.entry_l_max.get())
            l_step = float(self.entry_l_step.get())
            b_min = float(self.entry_b_min.get())
            b_max = float(self.entry_b_max.get())
            b_step = float(self.entry_b_step.get())
            pop_size = int(self.entry_pop.get())
            gen_max = int(self.entry_gen.get())

            alphaa = float(self.combo_alphaa.get())
            betaa = float(self.combo_betaa.get())
            ca_max = float(self.combo_ca_max.get())
            alphas = float(self.combo_alphas.get())
            betas = float(self.combo_betas.get())
            cs_max = float(self.combo_cs_max.get())
            sigmahg = float(self.entry_sigmahg.get())
            reh = float(self.combo_reh.get())
            g_val = float(self.entry_g.get())
            az = float(self.entry_az.get())
            state_var = 1 if "港内" in self.combo_state.get() else 2
        except Exception as err:
            messagebox.showerror("参数错误", f"输入参数格式有误: {err}")
            return

        par_base = {
            'alphaa': alphaa, 'betaa': betaa, 'Ca_max': ca_max,
            'alphas': alphas, 'betas': betas, 'Cs_max': cs_max,
            'sigmahg': sigmahg, 'ReH': reh, 'D': D_val,
            'tc_plate': tc_plate,
            'tc_stiff': tc_stiff,
            't_corr': tc_plate
        }
        bounds = np.array([[l_min, l_max], [b_min, b_max]])
        step = (l_step, b_step)
        table_data = np.array(table_rows, dtype=float)

        self._is_optimizing = True
        self._optimization_inputs = (table_data, par_base, state_var, g_val, az, deck_names)
        self._optimization_result_payload = None
        self._optimization_error = None
        self._worker_exit_polls = 0
        self.btn_run_opt.configure(state="disabled", text="⏳ 正在寻优...")
        self.opt_badge.configure(text="⏳ 种群初始化中...", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

        try:
            # GA 是 CPU 密集型纯 Python 计算，放到独立进程避免 GIL 抢占 Tk 主线程。
            context = mp.get_context("spawn")
            self._optimization_queue = context.Queue()
            self._optimization_process = context.Process(
                target=_wheel_optimization_worker,
                args=(
                    self._optimization_queue, bounds, step, table_data, par_base,
                    state_var, g_val, az, pop_size, gen_max,
                ),
                daemon=True,
            )
            self._optimization_process.start()
            self._schedule_optimization_poll()
        except Exception as err:
            self._release_optimization_process(terminate=True)
            self._on_optimization_error(f"无法启动独立寻优进程：{err}")

    def _schedule_optimization_poll(self, delay=50):
        if self._optimization_poll_job is None and self.winfo_exists():
            self._optimization_poll_job = self.after(delay, self._poll_optimization_queue)

    def _poll_optimization_queue(self):
        self._optimization_poll_job = None
        progress_update = None
        result_received = False
        error_received = False
        progress_queue = self._optimization_queue

        if progress_queue is not None:
            while True:
                try:
                    message = progress_queue.get_nowait()
                except queue.Empty:
                    break
                except (EOFError, OSError, ValueError) as err:
                    self._optimization_error = f"读取寻优进程消息失败：{err}"
                    error_received = True
                    break

                kind = message[0]
                if kind in ("initializing", "progress"):
                    progress_update = message
                elif kind == "result":
                    self._optimization_result_payload = message[1:]
                    result_received = True
                elif kind == "error":
                    self._optimization_error = message[1]
                    error_received = True

        # 每次轮询只重绘一次，队列消息积压时直接显示最新进度。
        if progress_update is not None:
            if progress_update[0] == "initializing":
                _, done, total, _ = progress_update
                self.opt_badge.configure(
                    text=f"⏳ 初始种群评估: {done}/{total}",
                    fg_color=("#1d4ed8", "#1e40af"),
                    text_color="#ffffff",
                )
            else:
                _, gen, total, best_mass = progress_update
                msg = f"⏳ GA迭代中: 第 {gen}/{total} 代 | 当前最优总重: {best_mass:.1f} kg/m"
                self.opt_badge.configure(text=msg, fg_color="#e65100", text_color="#ffffff")

        process = self._optimization_process
        process_finished = process is None or not process.is_alive()
        if process_finished:
            if process is not None:
                process.join(timeout=0)

            if result_received or self._optimization_result_payload is not None:
                payload = self._optimization_result_payload
                inputs = self._optimization_inputs
                self._release_optimization_process()
                self._optimization_inputs = None
                self._optimization_result_payload = None
                hof, history = payload
                table_data, par_base, state_var, g_val, az, deck_names = inputs
                self._on_optimization_finished(
                    np.asarray(hof, dtype=float).reshape((-1, 4)) if hof else np.empty((0, 4)),
                    history,
                    table_data,
                    par_base,
                    state_var,
                    g_val,
                    az,
                    deck_names,
                )
                return

            if error_received or self._optimization_error:
                error = self._optimization_error or "寻优进程异常退出。"
                self._release_optimization_process()
                self._optimization_inputs = None
                self._on_optimization_error(error)
                return

            # multiprocessing.Queue 的 feeder 可能比子进程退出稍晚送达末尾消息。
            self._worker_exit_polls += 1
            if self._worker_exit_polls >= 20:
                self._release_optimization_process()
                self._optimization_inputs = None
                self._on_optimization_error("寻优进程已退出，但没有返回结果。")
                return

        self._schedule_optimization_poll()

    def _release_optimization_process(self, terminate=False):
        process = self._optimization_process
        progress_queue = self._optimization_queue
        if process is not None:
            try:
                if terminate and process.is_alive():
                    process.terminate()
                    process.join(timeout=0.5)
                    if process.is_alive() and hasattr(process, "kill"):
                        process.kill()
                        process.join(timeout=0.2)
                elif not process.is_alive():
                    process.join(timeout=0)
                if not process.is_alive():
                    process.close()
            except (OSError, ValueError):
                pass
        if progress_queue is not None:
            try:
                progress_queue.cancel_join_thread()
                progress_queue.close()
            except (OSError, ValueError):
                pass
        self._optimization_process = None
        self._optimization_queue = None

    def shutdown(self):
        """窗口关闭时取消轮询并终止正在运行的子进程，避免退出等待遗传算法。"""
        if self._optimization_poll_job is not None:
            try:
                self.after_cancel(self._optimization_poll_job)
            except (tk.TclError, ValueError):
                pass
            self._optimization_poll_job = None
        self._release_optimization_process(terminate=True)
        self._is_optimizing = False

    def _on_optimization_finished(self, hof, history, table_data, par_base, state_var, g_val, az, deck_names=None):
        self._is_optimizing = False
        self.btn_run_opt.configure(state="normal", text="⚡ 执行计算")

        if len(hof) == 0:
            self.opt_badge.configure(text="❌ 未找到满足规范要求的可行解 (建议放宽跨长或间距范围)", fg_color="#c62828")
            messagebox.showwarning("寻优提示", "所有跨距/间距组合均无法满足规范模数或板厚要求，请适当放宽搜索范围或调整载荷。")
            return

        # 确保各方案总重量与详细评估完全一致
        updated_hof = []
        for i, row in enumerate(hof):
            cand_l, cand_b = row[0], row[1]
            _, _, tot_u_gross, _, _, _ = evaluate_candidate_details(
                cand_l, cand_b, table_data, par_base, state_var, g_val, az, deck_names=deck_names
            )
            new_row = list(row)
            new_row[2] = tot_u_gross
            updated_hof.append(new_row)
        hof = np.array(updated_hof, dtype=float)

        self.last_hof = hof
        self.last_history = history
        self.last_table_data = table_data
        self.last_par_base = par_base
        self.last_state_var = state_var
        self.last_g = g_val
        self.last_az = az
        self.last_deck_names = deck_names

        self.opt_badge.configure(
            text=f"✅ 寻优成功: 已捕获 Top {len(hof)} 组最优布局方案 | 最优总重(毛重): {hof[0][2]:.2f} kg/m",
            fg_color="#2e7d32"
        )

        cand_labels = []
        for i, row in enumerate(hof):
            cand_labels.append(f"Rank {i+1}: 跨距 l={row[0]:.0f}mm, 间距 b={row[1]:.0f}mm (总重={row[2]:.2f} kg/m)")
        self.combo_candidate.configure(values=cand_labels)
        self.combo_candidate.set(cand_labels[0])

        self._display_candidate(0)

    def _on_optimization_error(self, err):
        self._is_optimizing = False
        self.btn_run_opt.configure(state="normal", text="⚡ 执行计算")
        self.opt_badge.configure(text=f"❌ 计算异常: {err}", fg_color="#c62828")
        messagebox.showerror("算法异常", f"优化计算过程出错:\n{err}")

    def _on_candidate_selected(self, choice):
        if self.last_hof is None or len(self.last_hof) == 0:
            return
        vals = self.combo_candidate.cget("values")
        if choice in vals:
            idx = vals.index(choice)
            self._display_candidate(idx)

    def _display_candidate(self, rank_idx: int):
        if self.last_hof is None or rank_idx >= len(self.last_hof):
            return
        cand = self.last_hof[rank_idx]
        sel_l, sel_b = cand[0], cand[1]

        deck_data, envelope_data, tot_u, tot_pe, tot_pa, rule_mins = evaluate_candidate_details(
            sel_l, sel_b, self.last_table_data, self.last_par_base,
            self.last_state_var, self.last_g, self.last_az,
            deck_names=self.last_deck_names
        )

        tc_plate_val = float(self.last_par_base.get('tc_plate', 1.5))
        tc_stiff_val = float(self.last_par_base.get('tc_stiff', 1.0))

        # 1. 刷新重点推荐规格卡片
        summary_lines = []
        for env in envelope_data:
            summary_lines.append(
                f"• 【{env['Deck']}】 (共整合 {env['Cases Count']} 组车轮载荷工况): "
                f"推荐最小骨材规格 【{env['Safe Stiffener']}】 | "
                f"推荐毛板厚 【{env['Safe Gross Thickness (mm)']} mm】 (对应净板厚 {env['Safe Net Thickness (mm)']} mm, 板tc={tc_plate_val:.1f}mm, 骨材tc={tc_stiff_val:.1f}mm | 包络要求净模数 {env['Req Z_env (cm³)']:.1f} cm³ -> 实际提供净模数 {env['Act Z (cm³)']:.1f} cm³ | 该甲板毛重: {env['Safe Weight (kg/m)']} kg/m)"
            )
        summary_lines.append(
            f"⚡ 布局方案总结: 最佳骨材跨距 l = {sel_l:.0f} mm, 间距 b = {sel_b:.0f} mm | 全船甲板综合最小总重(毛重): {tot_u:.2f} kg/m (垂直={tot_pe:.2f}, 平行={tot_pa:.2f})"
        )
        self.lbl_rec_content.configure(text="\n".join(summary_lines))

        # 2. 刷新各甲板最终包络选型表
        for item in self.tree_envelope.get_children():
            self.tree_envelope.delete(item)

        for env in envelope_data:
            self.tree_envelope.insert("", tk.END, values=(
                env['Deck'],
                f"{env['Cases Count']} 组工况",
                f"{env['Req Z_env (cm³)']:.1f}",
                f"{env['Act Z (cm³)']:.1f}",
                env['Safe Gross Thickness (mm)'],
                env['Safe Net Thickness (mm)'],
                env['Safe Stiffener'],
                f"{env['Safe Weight (kg/m)']}",
                env['Perp Thickness (mm)'],
                env['Para Thickness (mm)'],
            ))

        # 3. 刷新各工况详细尺寸计算表
        for item in self.tree_details.get_children():
            self.tree_details.delete(item)

        for d in deck_data:
            self.tree_details.insert("", tk.END, values=(
                str(d['Case No']),
                d['Deck level'],
                f"{d['Q (t)']:.1f}",
                f"{d['Req Z (cm³)']:.1f}",
                f"{d['Act Z (cm³)']:.1f}",
                d['Safe Thickness (mm)'],
                d['Safe Stiffener'],
                f"{d['Safe Weight (kg/m)']}",
                d['Perp Thickness (mm)'],
                d['Perp Stiffener'],
                d['Para Thickness (mm)'],
                d['Para Stiffener'],
            ))

        # 4. 编写详细规范校核书
        report_lines = [
            "=" * 70,
            " 车辆与车轮载荷甲板结构尺寸优化计算书",
            " 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 (Vehicle Decks) / Pt.3 Ch.3 Sec.1",
            "=" * 70,
            f"最优布局配置: 骨材跨距 l = {sel_l:.1f} mm, 间距 b = {sel_b:.1f} mm",
            f"甲板计算宽度 D: {self.last_par_base['D']:.1f} m",
            f"腐蚀余量设定: 甲板板厚 tc_plate = {tc_plate_val:.1f} mm, 骨材型钢 tc_stiff = {tc_stiff_val:.1f} mm",
            f"设计工况: {'港内工况 (AC-I)' if self.last_state_var==1 else '海上工况 (AC-II)'}",
            f"全甲板截面综合重量指标(实际构件毛重): 包络控制总重 = {tot_u:.2f} kg/m (垂直={tot_pe:.2f}, 平行={tot_pa:.2f})",
            "-" * 70,
            "【一、各甲板最终包络选型结论 (各层物理构件汇总)】\n"
        ]

        for env in envelope_data:
            report_lines.extend([
                f"► 甲板层 【{env['Deck']}】 (共包含 {env['Cases Count']} 组设计工况，概览: {env['Cases Summary']}):",
                f"   • 包络要求最小净板厚: t_net_env = {env['Req t_net_env (mm)']} mm",
                f"   • 包络要求净剖面模数: Z_req_env = {env['Req Z_env (cm³)']:.2f} cm³",
                f"   • 推荐选用的最小球扁钢规格: 【{env['Safe Stiffener']}】 (扣除骨材腐蚀余量 {tc_stiff_val:.1f} mm 计算)",
                f"   • 实际提供扣除腐蚀后净剖面模数: Z_act = {env['Act Z (cm³)']:.2f} cm³ (满足 Z_act ≥ Z_req_env)",
                f"   • 推荐甲板实际毛板厚: 【{env['Safe Gross Thickness (mm)']} mm】 (净板厚 {env['Safe Net Thickness (mm)']} mm + 板腐蚀余量 {tc_plate_val:.1f} mm)",
                f"   • 单甲板单位长度结构毛重: {env['Safe Weight (kg/m)']} kg/m (共布置骨材 {env['n_stiff']} 根)",
                ""
            ])

        report_lines.extend([
            "-" * 70,
            "【二、各载荷工况独立单算明细对照】\n"
        ])

        for i, d in enumerate(deck_data):
            rm = rule_mins[i]
            net_t = d.get('Safe Net Thickness (mm)', d['Safe Thickness (mm)'])
            report_lines.extend([
                f"► 工况 {d['Case No']} - 所属甲板: {d['Deck Name']} (车轮载荷 Q = {d['Q (t)']} t, 印痕数 n0 = {d['n0']}, 印痕尺寸 {d['a1 (mm)']}×{d['b1 (mm)']} mm, ReH = {d.get('ReH', 235.0)} N/mm², σhg = {d.get('sigmahg', 80.0)} N/mm²):",
                f"   • 规范最小净板厚: 垂直 t_min = {rm['t_min_pe']} mm, 平行 t_min = {rm['t_min_pa']} mm => 要求净厚度 t_net_req = {rm['t_min_u']} mm",
                f"   • 骨材剖面模数要求: Z_req = {d['Req Z (cm³)']:.2f} cm³",
                f"   • 单算满足规格: 毛板厚 {d['Safe Thickness (mm)']} mm (净厚 {net_t} mm), 骨材 【{d['Safe Stiffener']}】, 提供净Z = {d['Act Z (cm³)']:.2f} cm³, 单重 = {d['Safe Weight (kg/m)']} kg/m",
                ""
            ])

        report_lines.extend([
            "=" * 70,
            "计算结论: 所推荐的各甲板球扁钢与板厚规格均完全满足 DNV 规范关于垂直与平行双向载荷包络下的截面模数与防凹板厚要求。"
        ])

        self.txt_report.delete("1.0", tk.END)
        self.txt_report.insert("1.0", "\n".join(report_lines))

    def _export_results_excel(self):
        if self.last_hof is None or len(self.last_hof) == 0:
            messagebox.showinfo("提示", "当前暂无优化结果，请先执行寻优计算。")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel Files", "*.xlsx")])
        if not path:
            return
        try:
            writer = pd.ExcelWriter(path, engine='openpyxl')
            all_envelopes = []
            all_cases = []

            for i, row in enumerate(self.last_hof):
                cand_l, cand_b = row[0], row[1]
                deck_data, envelope_data, tot_u, tot_pe, tot_pa, _ = evaluate_candidate_details(
                    cand_l, cand_b, self.last_table_data, self.last_par_base,
                    self.last_state_var, self.last_g, self.last_az,
                    deck_names=self.last_deck_names
                )
                for env in envelope_data:
                    all_envelopes.append({
                        '方案排名 (Rank)': i + 1,
                        '最佳跨距 l (mm)': cand_l,
                        '最佳间距 b (mm)': cand_b,
                        '甲板层 (Deck)': env['Deck'],
                        '包含工况数': env['Cases Count'],
                        '工况概览': env['Cases Summary'],
                        '包络要求净模数 Req Z_env (cm³)': env['Req Z_env (cm³)'],
                        '实际提供净模数 Act Z (cm³)': env['Act Z (cm³)'],
                        '推荐毛板厚 (mm)': env['Safe Gross Thickness (mm)'],
                        '对应净板厚 (mm)': env['Safe Net Thickness (mm)'],
                        '推荐球扁钢规格': env['Safe Stiffener'],
                        '单甲板毛重 (kg/m)': env['Safe Weight (kg/m)'],
                        '垂直包络毛厚 (mm)': env['Perp Thickness (mm)'],
                        '垂直骨材规格': env['Perp Stiffener'],
                        '平行包络毛厚 (mm)': env['Para Thickness (mm)'],
                        '平行骨材规格': env['Para Stiffener'],
                        '全船甲板综合最小总重 (kg/m)': round(tot_u, 2)
                    })

                for d in deck_data:
                    all_cases.append({
                        '方案排名 (Rank)': i + 1,
                        '跨距 l (mm)': cand_l,
                        '间距 b (mm)': cand_b,
                        '工况序号': d['Case No'],
                        '所属甲板': d['Deck Name'],
                        '甲板工况标识': d['Deck level'],
                        '轴重 Q (t)': d['Q (t)'],
                        '车轮数 n0': d['n0'],
                        '印痕长 a1 (mm)': d['a1 (mm)'],
                        '印痕宽 b1 (mm)': d['b1 (mm)'],
                        '材料屈服 ReH (N/mm²)': d.get('ReH', 235.0),
                        '梁正应力 σhg (N/mm²)': d.get('sigmahg', 80.0),
                        '垂向加速度 az (m/s²)': d.get('az', 4.5),
                        '要求净模数 Req Z (cm³)': d['Req Z (cm³)'],
                        '要求净板厚 Req t_net (mm)': d['Req t_net (mm)'],
                        '实际提供净模数 Act Z (cm³)': d['Act Z (cm³)'],
                        '工况单算推荐毛厚 (mm)': d['Safe Thickness (mm)'],
                        '工况单算净板厚 (mm)': d.get('Safe Net Thickness (mm)', d['Safe Thickness (mm)']),
                        '工况单算推荐骨材': d['Safe Stiffener'],
                        '工况单算重量 (kg/m)': d['Safe Weight (kg/m)']
                    })

            pd.DataFrame(all_envelopes).to_excel(writer, sheet_name='各甲板最终包络选型', index=False)
            pd.DataFrame(all_cases).to_excel(writer, sheet_name='各工况详细尺寸计算', index=False)
            writer.close()
            messagebox.showinfo("导出成功", f"优化结果(含包络汇总与各工况明细)已成功保存至:\n{path}")
        except Exception as e:
            messagebox.showerror("导出失败", f"写入 Excel 异常: {e}")

    # ========================================================================
    # 手工与单截面校核逻辑
    # ========================================================================
    def _calc_manual_check(self):
        try:
            l = float(self.man_entry_l.get())
            b = float(self.man_entry_b.get())
            t_act = float(self.man_entry_t.get())
            bhw = float(self.man_entry_bhw.get())
            btw = float(self.man_entry_btw.get())
            tc_plate = float(self.man_entry_tc_plate.get()) if (hasattr(self, 'man_entry_tc_plate') and self.man_entry_tc_plate.get().strip()) else 1.5
            tc_stiff = float(self.man_entry_tc_stiff.get()) if (hasattr(self, 'man_entry_tc_stiff') and self.man_entry_tc_stiff.get().strip()) else 1.0

            # 解析当前选择的甲板载荷行
            sel_text = self.man_combo_deck.get()
            target_row = None
            for idx, child in enumerate(self.tree_loads.get_children(), start=1):
                v = self.tree_loads.item(child, "values")
                if not v:
                    continue
                tag = f"工况{idx}:"
                if (tag in sel_text) or (v[0] in sel_text):
                    q_val = float(v[1])
                    n_val = float(v[2])
                    a_val = float(v[3])
                    b_val = float(v[4])
                    reh_val = float(v[5]) if len(v) > 5 and v[5] else float(self.combo_reh.get())
                    sig_val = float(v[6]) if len(v) > 6 and v[6] else float(self.entry_sigmahg.get())
                    az_val = float(v[7]) if len(v) > 7 and v[7] else float(self.entry_az.get())

                    if len(v) > 8 and "/" in str(v[8]):
                        s_parts = str(v[8]).split("/")
                        alphas = float(s_parts[0])
                        betas = float(s_parts[1])
                        cs_max = float(s_parts[2])
                    else:
                        alphas = float(self.combo_alphas.get())
                        betas = float(self.combo_betas.get())
                        cs_max = float(self.combo_cs_max.get())

                    if len(v) > 9 and "/" in str(v[9]):
                        p_parts = str(v[9]).split("/")
                        alphaa = float(p_parts[0])
                        betaa = float(p_parts[1])
                        ca_max = float(p_parts[2])
                    else:
                        alphaa = float(self.combo_alphaa.get())
                        betaa = float(self.combo_betaa.get())
                        ca_max = float(self.combo_ca_max.get())

                    target_row = [
                        q_val, n_val, a_val, b_val,
                        reh_val, sig_val,
                        alphas, betas, cs_max,
                        alphaa, betaa, ca_max,
                        az_val
                    ]
                    break

            if not target_row:
                target_row = [30.0, 2, 300.0, 150.0]

            par_base = {
                'alphaa': float(self.combo_alphaa.get()),
                'betaa': float(self.combo_betaa.get()),
                'Ca_max': float(self.combo_ca_max.get()),
                'alphas': float(self.combo_alphas.get()),
                'betas': float(self.combo_betas.get()),
                'Cs_max': float(self.combo_cs_max.get()),
                'sigmahg': float(self.entry_sigmahg.get()),
                'ReH': float(self.combo_reh.get()),
                'D': float(self.entry_d.get()),
                'tc_plate': tc_plate,
                'tc_stiff': tc_stiff
            }
            state_var = 1 if "港内" in self.combo_state.get() else 2
            g_val = float(self.entry_g.get())
            az = float(self.entry_az.get())

            req_pe, req_pa, req_u = get_deck_reqs(l, b, target_row, par_base, state_var, g_val, az)
            # 扣除各自腐蚀余量计算净尺寸与实际净剖面模数
            actual_z = calc_actual_section_modulus(t_act, bhw, btw, b, tc_plate=tc_plate, tc_stiff=tc_stiff)
            t_net = max(0.0, t_act - tc_plate)

            hw, tw, bf, tf = calc_hp_equivalent_angle(bhw, btw)
            tw_net = max(0.0, tw - tc_stiff)
            tf_net = max(0.0, tf - tc_stiff)

            # 更新表格
            for item in self.tree_man.get_children():
                self.tree_man.delete(item)

            def pf(act, req):
                return "✅ 合格" if act >= req else "❌ 不足"

            rows = [
                ("垂直方向 (Perp)", f"{req_pe[0]:.2f}", f"{actual_z:.2f}", pf(actual_z, req_pe[0]), f"{req_pe[1]:.2f}", f"{t_net:.1f} (毛{t_act:.1f})", pf(t_net, req_pe[1])),
                ("平行方向 (Para)", f"{req_pa[0]:.2f}", f"{actual_z:.2f}", pf(actual_z, req_pa[0]), f"{req_pa[1]:.2f}", f"{t_net:.1f} (毛{t_act:.1f})", pf(t_net, req_pa[1])),
                ("包络要求 (Gross)", f"{req_u[0]:.2f}", f"{actual_z:.2f}", pf(actual_z, req_u[0]), f"{req_u[1]:.2f}", f"{t_net:.1f} (毛{t_act:.1f})", pf(t_net, req_u[1]))
            ]
            for r in rows:
                self.tree_man.insert("", tk.END, values=r)

            all_pass = (actual_z >= req_u[0]) and (t_net >= req_u[1])
            if all_pass:
                self.man_badge.configure(text=f"✅ 截面全合格: 净模数 Zact={actual_z:.1f} ≥ {req_u[0]:.1f} cm³ | 净板厚 tnet={t_net:.1f} ≥ {req_u[1]:.1f} mm (毛板厚 {t_act:.1f} mm)", fg_color="#2e7d32")
            else:
                fail_msgs = []
                if actual_z < req_u[0]:
                    fail_msgs.append(f"净模数不足: {actual_z:.1f} < 要求 {req_u[0]:.1f} cm³")
                if t_net < req_u[1]:
                    fail_msgs.append(f"净板厚不足: {t_net:.1f} < 要求 {req_u[1]:.1f} mm (毛板厚 {t_act:.1f} mm)")
                self.man_badge.configure(text=f"❌ 截面不满足规范: {'; '.join(fail_msgs)}", fg_color="#c62828")

            # 报告输出
            rep = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 自定义截面车轮载荷强度规范校核报告\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.5 / Ch.3 Sec.1\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"【输入构件毛尺寸与腐蚀余量】\n"
                f"• 骨材布局: 跨长 l = {l:.0f} mm, 间距 b = {b:.0f} mm\n"
                f"• 选用球扁钢: HP {bhw:.0f}×{btw:g} => 等效角钢毛尺寸: {hw:.1f}×{tw:g} + {bf:.1f}×{tf:.1f} mm\n"
                f"• 甲板毛板厚: t_act = {t_act:.1f} mm\n"
                f"• 腐蚀余量设置: 板厚 tc_plate = {tc_plate:.1f} mm, 骨材 tc_stiff = {tc_stiff:.1f} mm\n"
                f"• 扣除腐蚀后净尺寸: 板厚 t_net = {t_net:.1f} mm, 角钢腹板 tw_net = {tw_net:.1f} mm, 面板 tf_net = {tf_net:.1f} mm\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【截面模数与净板厚规范校核结论】\n"
                f"• 实际扣除腐蚀后净剖面模数: Z_act = {actual_z:.2f} cm³\n"
                f"• 规范最小剖面模数要求:     Z_req = {req_u[0]:.2f} cm³ ({pf(actual_z, req_u[0])})\n"
                f"• 规范最小净板厚要求:       t_net_req = {req_u[1]:.2f} mm (实际净厚 {t_net:.1f} mm, {pf(t_net, req_u[1])})\n"
                f"• 垂直载荷方向: 要求 Z={req_pe[0]:.2f} cm³ ({pf(actual_z, req_pe[0])}), 要求 t_net={req_pe[1]:.2f} mm ({pf(t_net, req_pe[1])})\n"
                f"• 平行载荷方向: 要求 Z={req_pa[0]:.2f} cm³ ({pf(actual_z, req_pa[0])}), 要求 t_net={req_pa[1]:.2f} mm ({pf(t_net, req_pa[1])})\n"
                f"• 综合包络工况: 要求 Z={req_u[0]:.2f} cm³ ({pf(actual_z, req_u[0])}), 要求 t_net={req_u[1]:.2f} mm ({pf(t_net, req_u[1])})\n"
                f"═══════════════════════════════════════════════════════════════\n"
            )
            self.man_txt_res.delete("1.0", tk.END)
            self.man_txt_res.insert("1.0", rep)
        except Exception as e:
            self.man_badge.configure(text=f"❌ 计算异常: 请检查输入", fg_color="#c62828")
            self.man_txt_res.delete("1.0", tk.END)
            self.man_txt_res.insert("1.0", f"⚠️ 校核计算异常: {e}")

    # ========================================================================
    # 标准化输入导出与导入接口 (用于 ship_profiles.json 持久化)
    # ========================================================================
    def export_inputs(self) -> Dict[str, Any]:
        """导出当前车辆载荷甲板的所有输入参数"""
        loads = []
        for child in self.tree_loads.get_children():
            v = self.tree_loads.item(child, "values")
            if v and len(v) >= 5:
                loads.append(list(v))
        return {
            "D": self.entry_d.get(),
            "tc_plate": self.entry_tc_plate.get() if hasattr(self, 'entry_tc_plate') else "1.5",
            "tc_stiff": self.entry_tc_stiff.get() if hasattr(self, 'entry_tc_stiff') else "1.0",
            "t_corr": self.entry_tc_plate.get() if hasattr(self, 'entry_tc_plate') else "1.5",
            "state": self.combo_state.get(),
            "l_min": self.entry_l_min.get(),
            "l_max": self.entry_l_max.get(),
            "l_step": self.entry_l_step.get(),
            "b_min": self.entry_b_min.get(),
            "b_max": self.entry_b_max.get(),
            "b_step": self.entry_b_step.get(),
            "reh": self.combo_reh.get(),
            "sigmahg": self.entry_sigmahg.get(),
            "alphas": self.combo_alphas.get(),
            "betas": self.combo_betas.get(),
            "cs_max": self.combo_cs_max.get(),
            "alphaa": self.combo_alphaa.get(),
            "betaa": self.combo_betaa.get(),
            "ca_max": self.combo_ca_max.get(),
            "g": self.entry_g.get(),
            "az": self.entry_az.get(),
            "pop": self.entry_pop.get(),
            "gen": self.entry_gen.get(),
            "loads": loads,
            "man_l": self.man_entry_l.get(),
            "man_b": self.man_entry_b.get(),
            "man_t": self.man_entry_t.get(),
            "man_bhw": self.man_entry_bhw.get(),
            "man_btw": self.man_entry_btw.get(),
            "man_tc_plate": self.man_entry_tc_plate.get() if hasattr(self, 'man_entry_tc_plate') else "1.5",
            "man_tc_stiff": self.man_entry_tc_stiff.get() if hasattr(self, 'man_entry_tc_stiff') else "1.0",
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复参数"""
        if not data or not isinstance(data, dict):
            return

        def _set_e(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))

        def _set_c(combo, val):
            if val is not None:
                combo.set(str(val))

        if "D" in data: _set_e(self.entry_d, data["D"])
        if "tc_plate" in data:
            _set_e(self.entry_tc_plate, data["tc_plate"])
        elif "t_corr" in data and hasattr(self, 'entry_tc_plate'):
            _set_e(self.entry_tc_plate, data["t_corr"])
        elif hasattr(self, 'entry_tc_plate') and not self.entry_tc_plate.get():
            _set_e(self.entry_tc_plate, "1.5")

        if "tc_stiff" in data:
            _set_e(self.entry_tc_stiff, data["tc_stiff"])
        elif hasattr(self, 'entry_tc_stiff') and not self.entry_tc_stiff.get():
            _set_e(self.entry_tc_stiff, "1.0")

        if "state" in data: _set_c(self.combo_state, data["state"])
        if "l_min" in data: _set_e(self.entry_l_min, data["l_min"])
        if "l_max" in data: _set_e(self.entry_l_max, data["l_max"])
        if "l_step" in data: _set_e(self.entry_l_step, data["l_step"])
        if "b_min" in data: _set_e(self.entry_b_min, data["b_min"])
        if "b_max" in data: _set_e(self.entry_b_max, data["b_max"])
        if "b_step" in data: _set_e(self.entry_b_step, data["b_step"])
        if "reh" in data: _set_c(self.combo_reh, data["reh"])
        if "sigmahg" in data: _set_e(self.entry_sigmahg, data["sigmahg"])
        if "alphas" in data: _set_c(self.combo_alphas, data["alphas"])
        if "betas" in data: _set_c(self.combo_betas, data["betas"])
        if "cs_max" in data: _set_c(self.combo_cs_max, data["cs_max"])
        if "alphaa" in data: _set_c(self.combo_alphaa, data["alphaa"])
        if "betaa" in data: _set_c(self.combo_betaa, data["betaa"])
        if "ca_max" in data: _set_c(self.combo_ca_max, data["ca_max"])
        if "g" in data: _set_e(self.entry_g, data["g"])
        if "az" in data: _set_e(self.entry_az, data["az"])
        if "pop" in data: _set_e(self.entry_pop, data["pop"])
        if "gen" in data: _set_e(self.entry_gen, data["gen"])

        if "man_l" in data: _set_e(self.man_entry_l, data["man_l"])
        if "man_b" in data: _set_e(self.man_entry_b, data["man_b"])
        if "man_t" in data: _set_e(self.man_entry_t, data["man_t"])
        if "man_bhw" in data: _set_e(self.man_entry_bhw, data["man_bhw"])
        if "man_btw" in data: _set_e(self.man_entry_btw, data["man_btw"])
        if "man_tc_plate" in data and hasattr(self, 'man_entry_tc_plate'):
            _set_e(self.man_entry_tc_plate, data["man_tc_plate"])
        elif "tc_plate" in data and hasattr(self, 'man_entry_tc_plate'):
            _set_e(self.man_entry_tc_plate, data["tc_plate"])
        if "man_tc_stiff" in data and hasattr(self, 'man_entry_tc_stiff'):
            _set_e(self.man_entry_tc_stiff, data["man_tc_stiff"])
        elif "tc_stiff" in data and hasattr(self, 'man_entry_tc_stiff'):
            _set_e(self.man_entry_tc_stiff, data["tc_stiff"])

        if "loads" in data and isinstance(data["loads"], list) and len(data["loads"]) > 0:
            for item in self.tree_loads.get_children():
                self.tree_loads.delete(item)
            def_reh = self.combo_reh.get()
            def_sig = self.entry_sigmahg.get()
            def_az = self.entry_az.get()
            def_stiff = f"{self.combo_alphas.get()}/{self.combo_betas.get()}/{self.combo_cs_max.get()}"
            def_plate = f"{self.combo_alphaa.get()}/{self.combo_betaa.get()}/{self.combo_ca_max.get()}"
            for r in data["loads"]:
                if len(r) >= 5:
                    row_list = list(r)
                    while len(row_list) < 10:
                        if len(row_list) == 5: row_list.append(def_reh)
                        elif len(row_list) == 6: row_list.append(def_sig)
                        elif len(row_list) == 7: row_list.append(def_az)
                        elif len(row_list) == 8: row_list.append(def_stiff)
                        elif len(row_list) == 9: row_list.append(def_plate)
                    self.tree_loads.insert("", tk.END, values=tuple(row_list))
            self._sync_manual_deck_options()

        try:
            self._calc_manual_check()
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局型宽 B 与材料系数 k 并刷新校核"""
        if not isinstance(params, dict):
            return
        from apps.desktop_gui.data_bus import safe_set_entry
        if "B" in params and params.get("B") and hasattr(self, "entry_d"):
            safe_set_entry(self.entry_d, params.get("B"), readonly=True)
        if "tc_plate" in params and params.get("tc_plate") is not None and hasattr(self, "entry_tc_plate"):
            safe_set_entry(self.entry_tc_plate, params.get("tc_plate"), readonly=False)
        elif "t_corr" in params and params.get("t_corr") is not None and hasattr(self, "entry_tc_plate"):
            safe_set_entry(self.entry_tc_plate, params.get("t_corr"), readonly=False)
        if "tc_stiff" in params and params.get("tc_stiff") is not None and hasattr(self, "entry_tc_stiff"):
            safe_set_entry(self.entry_tc_stiff, params.get("tc_stiff"), readonly=False)
        if "k" in params and params.get("k") is not None:
            self.set_material_by_k(params.get("k"))
        self.calculate()

    def calculate(self):
        """统一计算入口，刷新自定义截面规范校核结果"""
        self._calc_manual_check()

    def set_material_by_k(self, k: float):
        """根据全局材料系数 k 自动联动屈服极限 ReH"""
        try:
            k = float(k)
        except (ValueError, TypeError):
            return
        if k <= 0.69:
            self.combo_reh.set("390.0")
        elif k <= 0.75:
            self.combo_reh.set("355.0")
        elif k <= 0.85:
            self.combo_reh.set("315.0")
        else:
            self.combo_reh.set("235.0")
