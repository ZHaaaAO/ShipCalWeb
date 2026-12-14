"""
船舶运动与加速度计算 UI 模块 (Ship Motions & Accelerations UI Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4
对应 MATLAB 代码: acceleration.m
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - AccelerationFrame (别名 ShipAccelerationFrame):
       包含:
         - 船舶主尺度与浮性参数 (L, B, D, T_SC, T_LC, Delta, C_B, g, rou_sea)
         - 空间计算点坐标与运动控制参数 (x, y, z, kr, GM, f_ps, f_BK)
         - 船舶固有运动响应结果 (T_theta, theta, T_phi, phi, lambda_phi, f_T)
         - 重心处三向加速度与摇荡角加速度 (a_surge, a_sway, a_heave, a_roll, a_pitch, a_0, mu)
         - 空间任意点包络加速度 (a_x_env, a_y_env, a_z_env, a_z_env_pitch, a_z_env_roll, R, f_L)
         - 6 种包络载荷组合表格 (Treeview)
         - 22 种动态载荷工况瞬时加速度全工况明细表 (Treeview) 与极值统计
  2. 标准数据总线兼容接口:
     - export_inputs / import_inputs: 支持方案保存与持久化
     - sync_global_params: 自动与主界面船型方案 (L, B, D, T_SC, T_LC, C_B) 联动
     - get_last_result: 供下游模块读取全部运动响应与加速度结果
  3. 支持独立运行调试入口 if __name__ == '__main__':
"""

import math
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, Dict, Any, List, Tuple

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False

from core.rules.dnv.acceleration_rules import (
    ShipAccelerationInputs,
    ShipMotionsResult,
    ShipCGAccelerationsResult,
    DynamicLoadCaseAcceleration,
    EnvelopeAccelerationsResult,
    ShipAccelerationFullResult,
    calculate_ship_accelerations,
    estimate_default_kr,
    estimate_default_gm,
)


def _enable_shift_hscroll(h_scroll_frame, *widgets):
    """为指定控件及其子容器绑定 Shift + 鼠标滚轮水平横向平移"""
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
    使 CTkScrollableFrame(orientation='horizontal') 具备全宽自适应与弹性拉伸能力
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


class AccelerationFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    船舶运动与加速度计算交互面板 (Ship Motions & Accelerations Calculator)
    """

    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[Dict[str, Any]] = None
        self._full_calc_result: Optional[ShipAccelerationFullResult] = None
        self._updating_cb_delta = False

        self._init_variables()
        self._build_ui()
        self.calculate()

    # ========================================================================
    # 变量初始化
    # ========================================================================
    def _init_variables(self):
        """初始化 UI 数据绑定变量"""
        # 1. 船舶主尺度与浮性参数
        self.var_L = tk.StringVar(value="123.5")
        self.var_B = tk.StringVar(value="21.8")
        self.var_D = tk.StringVar(value="11.7")
        self.var_T_sc = tk.StringVar(value="8.7")
        self.var_T_lc = tk.StringVar(value="8.7")
        self.var_delta = tk.StringVar(value="18246.52")
        self.var_cb = tk.StringVar(value="0.7600")
        self.var_rou_sea = tk.StringVar(value="1.025")
        self.var_g = tk.StringVar(value="9.807")

        # 2. 空间计算点坐标
        self.var_x = tk.StringVar(value="62.0")
        self.var_y = tk.StringVar(value="4.3")
        self.var_z = tk.StringVar(value="6.8")

        # 3. 运动控制参数 (依据 DNV Pt.3 Ch.4 Sec.3 [2.1.1] Page 28)
        self.var_kr_mode = tk.StringVar(value="一般船舶默认 (0.39 B)")
        self.var_kr_val = tk.StringVar(value=f"{0.39 * 21.8:.3f}")
        self.var_gm_mode = tk.StringVar(value="一般船舶默认 (0.07 B)")
        self.var_gm_val = tk.StringVar(value=f"{0.07 * 21.8:.3f}")
        self.var_fps_mode = tk.StringVar(value="极值海况 (f_ps = 1.0)")
        self.var_fps_val = tk.StringVar(value="1.0")
        self.var_fbk_mode = tk.StringVar(value="设有舭龙骨 (f_BK = 1.0)")

        # 4. 计算结论展示变量
        self.var_res_T_theta = tk.StringVar(value="-- s")
        self.var_res_theta = tk.StringVar(value="--°")
        self.var_res_T_phi = tk.StringVar(value="-- s")
        self.var_res_phi = tk.StringVar(value="--°")
        self.var_res_lambda_phi = tk.StringVar(value="-- m")
        self.var_res_f_T = tk.StringVar(value="--")

        self.var_res_a_0 = tk.StringVar(value="--")
        self.var_res_a_surge = tk.StringVar(value="-- m/s²")
        self.var_res_a_sway = tk.StringVar(value="-- m/s²")
        self.var_res_a_heave = tk.StringVar(value="-- m/s²")
        self.var_res_a_roll = tk.StringVar(value="-- rad/s²")
        self.var_res_a_pitch = tk.StringVar(value="-- rad/s²")
        self.var_res_mu = tk.StringVar(value="--")
        self.var_res_R = tk.StringVar(value="-- m")

        self.var_res_a_x_env = tk.StringVar(value="-- m/s²")
        self.var_res_a_y_env = tk.StringVar(value="-- m/s²")
        self.var_res_a_z_env = tk.StringVar(value="-- m/s²")
        self.var_res_a_z_env_pitch = tk.StringVar(value="-- m/s²")
        self.var_res_a_z_env_roll = tk.StringVar(value="-- m/s²")
        self.var_res_f_L = tk.StringVar(value="--")

        self.var_max_abs_ax = tk.StringVar(value="-- m/s²")
        self.var_max_abs_ay = tk.StringVar(value="-- m/s²")
        self.var_max_abs_az = tk.StringVar(value="-- m/s²")
        self.var_crit_x = tk.StringVar(value="--")
        self.var_crit_y = tk.StringVar(value="--")
        self.var_crit_z = tk.StringVar(value="--")

        self.var_status_msg = tk.StringVar(value="就绪: 请核对输入参数后点击【执行计算】")

    # ========================================================================
    # 界面构建
    # ========================================================================
    def _build_ui(self):
        """构建主界面控件布局"""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # ----------------- 顶部导航与操作工具栏 -----------------
        header_frame = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        header_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        header_frame.columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=15, pady=8)

        lbl_title = ctk.CTkLabel(
            title_box,
            text="🚀 船舶运动与加速度计算 (Ship Motions & Accelerations)",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        lbl_title.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4  |  含重心加速度、22种动态载荷工况点加速度与包络加速度",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        )
        lbl_sub.pack(anchor="w")

        btn_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        btn_box.grid(row=0, column=1, sticky="e", padx=15, pady=8)

        btn_report = ctk.CTkButton(
            btn_box,
            text="复制计算报告",
            width=115,
            height=32,
            command=self.copy_summary_report,
            fg_color="#1f538d",
            hover_color="#163e69",
            font=ctk.CTkFont(size=13),
        )
        btn_report.pack(side="left", padx=4)

        btn_calc = ctk.CTkButton(
            btn_box,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self.calculate,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        btn_calc.pack(side="left", padx=4)

        # ----------------- 中间可滚动主要内容区 -----------------
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        _make_hscroll_responsive(self.h_scroll, min_width=1120)

        # 左列卡片容器 (宽度 460px)
        self.left_col = ctk.CTkScrollableFrame(
            self.h_scroll,
            width=460,
            corner_radius=8,
            label_text="🚢 输入参数 (Ship Inputs & Coordinates)",
        )
        self.left_col.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.left_col.columnconfigure(0, weight=1)

        # 右列卡片容器 (开启 expand=True 吸收全宽)
        self.right_col = ctk.CTkScrollableFrame(
            self.h_scroll,
            width=640,
            corner_radius=8,
            label_text="📊 运动响应与加速度计算结论 (Motions & Accelerations)",
        )
        self.right_col.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.right_col.columnconfigure(0, weight=1)

        _enable_shift_hscroll(self.h_scroll, self.left_col, self.right_col)

        # 左列卡片 1: 船舶主尺度与浮性参数
        self._build_particulars_card(parent=self.left_col)

        # 左列卡片 2: 空间计算点坐标与运动控制参数
        self._build_coordinates_card(parent=self.left_col)

        # 右列卡片 3: 船舶固有运动与重心加速度
        self._build_motions_card(parent=self.right_col)

        # 右列卡片 4: 包络加速度与包络组合矩阵
        self._build_envelope_card(parent=self.right_col)

        # 右列卡片 5: 22 种动态载荷工况点加速度表格
        self._build_dynamic_cases_card(parent=self.right_col)

    # ------------------------------------------------------------------------
    # 卡片 1: 船舶主尺度与浮性参数
    # ------------------------------------------------------------------------
    def _build_particulars_card(self, parent):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="1. 船舶主尺度 ",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 8))

        items = [
            ("规范船长 L (m):", self.var_L, self._on_ship_dim_change),
            ("型宽 B (m):", self.var_B, self._on_ship_dim_change),
            ("型深 D (m):", self.var_D, None),
            ("结构吃水 T_SC (m):", self.var_T_sc, self._on_ship_dim_change),
            ("工况吃水 T_LC (m):", self.var_T_lc, None),
            ("排水量 Δ (t):", self.var_delta, self._on_delta_change),
            ("方形系数 C_B:", self.var_cb, self._on_cb_change),
            ("海水密度 ρ_sea (t/m³):", self.var_rou_sea, self._on_ship_dim_change),
            ("重力加速度 g (m/s²):", self.var_g, None),
        ]

        self.ship_param_entries = {}
        for r, (label_text, var, cb) in enumerate(items, start=1):
            lbl = ctk.CTkLabel(card, text=label_text, anchor="w", font=ctk.CTkFont(size=13))
            lbl.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
            entry = ctk.CTkEntry(card, textvariable=var, width=150, height=32, font=ctk.CTkFont(size=13))
            entry.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
            self.ship_param_entries[label_text] = entry
            if cb:
                entry.bind("<FocusOut>", lambda e, c=cb: c())
                entry.bind("<Return>", lambda e, c=cb: c())

        self.set_ship_params_readonly(True)

    # ------------------------------------------------------------------------
    # 卡片 2: 空间计算点坐标与控制参数
    # ------------------------------------------------------------------------
    def _build_coordinates_card(self, parent):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="2. 空间计算点与运动控制参数 (Location & Control)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 8))

        r = 1
        # 空间坐标 x, y, z
        coord_items = [
            ("纵向坐标 x (距艉垂线 AP, m):", self.var_x),
            ("横向坐标 y (距中纵剖面 CL, m):", self.var_y),
            ("垂向坐标 z (距基线 BL, m):", self.var_z),
        ]
        for label_text, var in coord_items:
            lbl = ctk.CTkLabel(card, text=label_text, anchor="w", font=ctk.CTkFont(size=13))
            lbl.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
            entry = ctk.CTkEntry(card, textvariable=var, width=150, height=32, font=ctk.CTkFont(size=13))
            entry.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
            r += 1

        # 分割线
        sep = ctk.CTkFrame(card, height=1, fg_color=("#e2e8f0", "#334155"))
        sep.grid(row=r, column=0, columnspan=2, sticky="ew", padx=12, pady=8)
        r += 1

        # 横摇回转半径 kr
        lbl_kr = ctk.CTkLabel(card, text="回转半径 kr (m):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_kr.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
        kr_box = ctk.CTkFrame(card, fg_color="transparent")
        kr_box.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
        kr_box.columnconfigure(0, weight=1)

        self.cmb_kr = ctk.CTkComboBox(
            kr_box,
            values=[
                "一般船舶默认 (0.39 B)",
                "压载油船 (0.35 B)",
                "自定义输入",
            ],
            variable=self.var_kr_mode,
            height=30,
            state="readonly",
            command=self._on_kr_mode_selected,
        )
        self.cmb_kr.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.entry_kr = ctk.CTkEntry(kr_box, textvariable=self.var_kr_val, width=75, height=30)
        self.entry_kr.pack(side="left")
        r += 1

        # 初稳性高 GM (最小 0.05 B)
        lbl_gm = ctk.CTkLabel(card, text="初稳性高 GM (m, ≥0.05B):", anchor="w", font=ctk.CTkFont(size=13))
        lbl_gm.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
        gm_box = ctk.CTkFrame(card, fg_color="transparent")
        gm_box.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
        gm_box.columnconfigure(0, weight=1)

        self.cmb_gm = ctk.CTkComboBox(
            gm_box,
            values=[
                "一般船舶默认 (0.07 B)",
                "油船 (0.12 B)",
                "集装箱船 (按型宽插值 0.05~0.11 B)",
                "自定义输入",
            ],
            variable=self.var_gm_mode,
            height=30,
            state="readonly",
            command=self._on_gm_mode_selected,
        )
        self.cmb_gm.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.entry_gm = ctk.CTkEntry(gm_box, textvariable=self.var_gm_val, width=75, height=30)
        self.entry_gm.pack(side="left")
        r += 1

        # 强度评估工况系数 f_ps
        lbl_fps = ctk.CTkLabel(card, text="评估工况系数 f_ps:", anchor="w", font=ctk.CTkFont(size=13))
        lbl_fps.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=4)
        fps_box = ctk.CTkFrame(card, fg_color="transparent")
        fps_box.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=4)
        fps_box.columnconfigure(0, weight=1)

        self.cmb_fps = ctk.CTkComboBox(
            fps_box,
            values=[
                "极值海况 (f_ps = 1.0)",
                "压载水更换 (f_ps = 0.8)",
                "疲劳工况 (f_ps = 0.75)",
                "自定义输入",
            ],
            variable=self.var_fps_mode,
            height=30,
            state="readonly",
            command=self._on_fps_mode_selected,
        )
        self.cmb_fps.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.entry_fps = ctk.CTkEntry(fps_box, textvariable=self.var_fps_val, width=75, height=30)
        self.entry_fps.pack(side="left")
        r += 1

        # 舭龙骨系数 f_BK
        lbl_fbk = ctk.CTkLabel(card, text="舭龙骨设置 f_BK:", anchor="w", font=ctk.CTkFont(size=13))
        lbl_fbk.grid(row=r, column=0, sticky="w", padx=(12, 6), pady=(4, 12))
        self.cmb_fbk = ctk.CTkComboBox(
            card,
            values=[
                "设有舭龙骨 (f_BK = 1.0)",
                "未设舭龙骨 (f_BK = 1.2)",
            ],
            variable=self.var_fbk_mode,
            height=32,
            state="readonly",
        )
        self.cmb_fbk.grid(row=r, column=1, sticky="ew", padx=(6, 12), pady=(4, 12))

    # ------------------------------------------------------------------------
    # 卡片 3: 船舶固有运动响应与重心加速度
    # ------------------------------------------------------------------------
    def _build_motions_card(self, parent):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(0, weight=1)
        card.columnconfigure(1, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="3. 船舶固有运动响应与重心加速度 (Motions & CG Accelerations)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 8))

        # 左分栏: 横摇与纵摇运动响应
        box_left = ctk.CTkFrame(card, corner_radius=8, fg_color=("#f8fafc", "#1e2227"))
        box_left.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=(0, 10))
        box_left.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            box_left,
            text="🌊 摇荡运动固有响应 (Motions)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#1f538d", "#60a5fa"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 4))

        motion_rows = [
            ("横摇周期 T_θ (s):", self.var_res_T_theta),
            ("横摇角 θ (°):", self.var_res_theta),
            ("纵摇周期 T_φ (s):", self.var_res_T_phi),
            ("纵摇角 φ (°):", self.var_res_phi),
            ("纵摇波长 λ_φ (m):", self.var_res_lambda_phi),
            ("吃水系数 f_T:", self.var_res_f_T),
        ]
        for idx, (label_txt, var) in enumerate(motion_rows, start=1):
            ctk.CTkLabel(box_left, text=label_txt, font=ctk.CTkFont(size=14)).grid(
                row=idx, column=0, sticky="w", padx=(10, 4), pady=2
            )
            ctk.CTkLabel(
                box_left,
                textvariable=var,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=("#0f172a", "#f1f5f9"),
            ).grid(row=idx, column=1, sticky="e", padx=(4, 10), pady=2)

        # 右分栏: 重心处平动与转动加速度
        box_right = ctk.CTkFrame(card, corner_radius=8, fg_color=("#f8fafc", "#1e2227"))
        box_right.grid(row=1, column=1, sticky="nsew", padx=(6, 12), pady=(0, 10))
        box_right.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            box_right,
            text="⚡ 重心加速度与特征数 (CG Accelerations)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#1f538d", "#60a5fa"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 4))

        cg_rows = [
            ("纵荡加速度 a_surge (m/s²):", self.var_res_a_surge),
            ("横荡加速度 a_sway (m/s²):", self.var_res_a_sway),
            ("垂荡加速度 a_heave (m/s²):", self.var_res_a_heave),
            ("横摇角加速度 a_roll (rad/s²):", self.var_res_a_roll),
            ("纵摇角加速度 a_pitch (rad/s²):", self.var_res_a_pitch),
            ("基准加速度特征数 a_0:", self.var_res_a_0),
            ("横摇转动中心 R (m):", self.var_res_R),
        ]
        for idx, (label_txt, var) in enumerate(cg_rows, start=1):
            ctk.CTkLabel(box_right, text=label_txt, font=ctk.CTkFont(size=14)).grid(
                row=idx, column=0, sticky="w", padx=(10, 4), pady=2
            )
            ctk.CTkLabel(
                box_right,
                textvariable=var,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=("#0f172a", "#f1f5f9"),
            ).grid(row=idx, column=1, sticky="e", padx=(4, 10), pady=2)

    # ------------------------------------------------------------------------
    # 卡片 4: 空间任意点包络加速度与组合矩阵
    # ------------------------------------------------------------------------
    def _build_envelope_card(self, parent):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(0, weight=1)

        lbl_sec = ctk.CTkLabel(
            card,
            text="4. 空间点包络加速度与包络载荷组合 (Envelope Accelerations)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec.grid(row=0, column=0, sticky="w", padx=12, pady=(10, 6))

        # 顶部 3 列度量卡片
        badges_frame = ctk.CTkFrame(card, fg_color="transparent")
        badges_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
        for col_idx in range(3):
            badges_frame.columnconfigure(col_idx, weight=1)

        badges_data = [
            ("纵向包络 a_x-env", self.var_res_a_x_env, "#2563eb", 0),
            ("横向包络 a_y-env", self.var_res_a_y_env, "#059669", 1),
            ("垂向包络 a_z-env", self.var_res_a_z_env, "#d97706", 2),
        ]
        for title, var, col_hex, c_idx in badges_data:
            box = ctk.CTkFrame(badges_frame, corner_radius=8, fg_color=("#f1f5f9", "#1e2227"))
            box.grid(row=0, column=c_idx, sticky="ew", padx=3, pady=2)
            ctk.CTkLabel(box, text=title, font=ctk.CTkFont(size=14), text_color=("gray40", "gray70")).pack(pady=(4, 1))
            ctk.CTkLabel(
                box,
                textvariable=var,
                font=ctk.CTkFont(size=15, weight="bold"),
                text_color=col_hex,
            ).pack(pady=(0, 4))

        # 次级说明: 纵摇分量与横摇分量
        sub_info_frame = ctk.CTkFrame(card, fg_color="transparent")
        sub_info_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 6))
        sub_info_frame.columnconfigure(0, weight=1)
        sub_info_frame.columnconfigure(1, weight=1)
        sub_info_frame.columnconfigure(2, weight=1)

        ctk.CTkLabel(
            sub_info_frame,
            text="垂向纵摇分量 a_z-env(pitch):",
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            sub_info_frame,
            textvariable=self.var_res_a_z_env_pitch,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="e", padx=(0, 16))

        ctk.CTkLabel(
            sub_info_frame,
            text="垂向横摇分量 a_z-env(roll):",
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            sub_info_frame,
            textvariable=self.var_res_a_z_env_roll,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=1, sticky="e", padx=(0, 16))

        ctk.CTkLabel(
            sub_info_frame,
            text="船长影响系数 f_L:",
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=2, sticky="w")
        ctk.CTkLabel(
            sub_info_frame,
            textvariable=self.var_res_f_L,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=2, sticky="e", padx=(0, 4))

        # 6 种包络组合表格 (Treeview)
        table_container = ctk.CTkFrame(card, corner_radius=6)
        table_container.grid(row=3, column=0, sticky="nsew", padx=12, pady=(4, 12))
        table_container.columnconfigure(0, weight=1)
        table_container.rowconfigure(0, weight=1)

        cols = ("comb_id", "desc", "a_x", "a_y", "a_z")
        self.tree_env = ttk.Treeview(
            table_container,
            columns=cols,
            show="headings",
            height=6,
            selectmode="browse",
            style="Custom.Treeview",
        )
        self.tree_env.heading("comb_id", text="组合")
        self.tree_env.heading("desc", text="规范包络载荷组合说明")
        self.tree_env.heading("a_x", text="a_X (m/s²)")
        self.tree_env.heading("a_y", text="a_Y (m/s²)")
        self.tree_env.heading("a_z", text="a_Z (m/s²)")

        self.tree_env.column("comb_id", width=55, anchor="center")
        self.tree_env.column("desc", width=250, anchor="w")
        self.tree_env.column("a_x", width=100, anchor="e")
        self.tree_env.column("a_y", width=100, anchor="e")
        self.tree_env.column("a_z", width=100, anchor="e")

        self.tree_env.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

    # ------------------------------------------------------------------------
    # 卡片 5: 22 种动态载荷工况点加速度表格
    # ------------------------------------------------------------------------
    def _build_dynamic_cases_card(self, parent):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748"),
        )
        card.pack(fill="x", expand=True, padx=4, pady=6)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(2, weight=1)

        # 标题栏 + 极值统计横幅
        top_bar = ctk.CTkFrame(card, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        top_bar.columnconfigure(0, weight=1)

        lbl_sec = ctk.CTkLabel(
            top_bar,
            text="5. 22 种动态载荷工况瞬时加速度 (Dynamic Load Cases Accelerations)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec.grid(row=0, column=0, sticky="w")

        # 极值统计横幅
        banner = ctk.CTkFrame(card, corner_radius=8, fg_color=("#eff6ff", "#172554"))
        banner.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        banner.columnconfigure(0, weight=1)
        banner.columnconfigure(1, weight=1)
        banner.columnconfigure(2, weight=1)

        # 极值项
        box_x = ctk.CTkFrame(banner, fg_color="transparent")
        box_x.grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        ctk.CTkLabel(box_x, text="纵向极值 Max |a_X|:", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkLabel(
            box_x,
            textvariable=self.var_max_abs_ax,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#2563eb",
        ).pack(side="left", padx=4)
        ctk.CTkLabel(box_x, textvariable=self.var_crit_x, font=ctk.CTkFont(size=13), text_color="gray50").pack(side="left")

        box_y = ctk.CTkFrame(banner, fg_color="transparent")
        box_y.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        ctk.CTkLabel(box_y, text="横向极值 Max |a_Y|:", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkLabel(
            box_y,
            textvariable=self.var_max_abs_ay,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#059669",
        ).pack(side="left", padx=4)
        ctk.CTkLabel(box_y, textvariable=self.var_crit_y, font=ctk.CTkFont(size=13), text_color="gray50").pack(side="left")

        box_z = ctk.CTkFrame(banner, fg_color="transparent")
        box_z.grid(row=0, column=2, sticky="ew", padx=8, pady=4)
        ctk.CTkLabel(box_z, text="垂向极值 Max |a_Z|:", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkLabel(
            box_z,
            textvariable=self.var_max_abs_az,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#d97706",
        ).pack(side="left", padx=4)
        ctk.CTkLabel(box_z, textvariable=self.var_crit_z, font=ctk.CTkFont(size=13), text_color="gray50").pack(side="left")

        # 22 工况表格容器
        tree_container = ctk.CTkFrame(card, corner_radius=6)
        tree_container.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        tree_container.columnconfigure(0, weight=1)
        tree_container.rowconfigure(0, weight=1)

        dyn_cols = ("idx", "code", "name_cn", "sea", "f_beta", "a_X", "a_Y", "a_Z")
        self.tree_dyn = ttk.Treeview(
            tree_container,
            columns=dyn_cols,
            show="headings",
            height=8,
            selectmode="browse",
            style="Custom.Treeview",
        )

        self.tree_dyn.heading("idx", text="序号")
        self.tree_dyn.heading("code", text="工况代号")
        self.tree_dyn.heading("name_cn", text="载荷工况描述")
        self.tree_dyn.heading("sea", text="海况类型")
        self.tree_dyn.heading("f_beta", text="f_β")
        self.tree_dyn.heading("a_X", text="a_X (m/s²)")
        self.tree_dyn.heading("a_Y", text="a_Y (m/s²)")
        self.tree_dyn.heading("a_Z", text="a_Z (m/s²)")

        self.tree_dyn.column("idx", width=45, anchor="center")
        self.tree_dyn.column("code", width=80, anchor="center")
        self.tree_dyn.column("name_cn", width=220, anchor="w")
        self.tree_dyn.column("sea", width=110, anchor="center")
        self.tree_dyn.column("f_beta", width=55, anchor="center")
        self.tree_dyn.column("a_X", width=95, anchor="e")
        self.tree_dyn.column("a_Y", width=95, anchor="e")
        self.tree_dyn.column("a_Z", width=95, anchor="e")

        sb_y = ctk.CTkScrollbar(tree_container, orientation="vertical", command=self.tree_dyn.yview)
        sb_x = ctk.CTkScrollbar(tree_container, orientation="horizontal", command=self.tree_dyn.xview)
        self.tree_dyn.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)

        self.tree_dyn.grid(row=0, column=0, sticky="nsew", padx=(2, 0), pady=(2, 0))
        sb_y.grid(row=0, column=1, sticky="ns", padx=(0, 2), pady=(2, 0))
        sb_x.grid(row=1, column=0, sticky="ew", padx=(2, 0), pady=(0, 2))

    # ========================================================================
    # 交互事件与参数双向联动
    # ========================================================================
    def _on_ship_dim_change(self):
        """当主尺度 L, B, T_SC 发生修改时，联动更新默认 kr, GM 与 C_B"""
        try:
            b_val = float(self.var_B.get())
        except (ValueError, TypeError):
            b_val = 0.0

        if b_val > 0:
            # 联动更新 kr (依据 DNV Pt.3 Ch.4 Sec.3 [2.1.1])
            kr_mode = self.var_kr_mode.get()
            if "0.39" in kr_mode:
                self.var_kr_val.set(f"{estimate_default_kr(b_val, 'general'):.3f}")
            elif "0.35" in kr_mode:
                self.var_kr_val.set(f"{estimate_default_kr(b_val, 'tanker_ballast'):.3f}")

            # 联动更新 GM (依据 DNV Pt.3 Ch.4 Sec.3 [2.1.1], 最小 0.05 B)
            gm_mode = self.var_gm_mode.get()
            if "0.07" in gm_mode:
                self.var_gm_val.set(f"{estimate_default_gm(b_val, 'general'):.3f}")
            elif "0.12" in gm_mode:
                self.var_gm_val.set(f"{estimate_default_gm(b_val, 'tanker'):.3f}")
            elif "集装箱" in gm_mode:
                self.var_gm_val.set(f"{estimate_default_gm(b_val, 'container'):.3f}")

        # 联动更新 C_B
        self._on_delta_change()

    def _on_delta_change(self):
        """修改排水量 Delta 时，自动重新计算方形系数 C_B"""
        if self._updating_cb_delta:
            return
        try:
            l = float(self.var_L.get())
            b = float(self.var_B.get())
            tsc = float(self.var_T_sc.get())
            delta = float(self.var_delta.get())
            rou = float(self.var_rou_sea.get())
            if l > 0 and b > 0 and tsc > 0 and rou > 0:
                cb = delta / (rou * l * b * tsc)
                self._updating_cb_delta = True
                self.var_cb.set(f"{cb:.4f}")
                self._updating_cb_delta = False
        except Exception:
            pass

    def _on_cb_change(self):
        """修改方形系数 C_B 时，自动反推排水量 Delta"""
        if self._updating_cb_delta:
            return
        try:
            l = float(self.var_L.get())
            b = float(self.var_B.get())
            tsc = float(self.var_T_sc.get())
            cb = float(self.var_cb.get())
            rou = float(self.var_rou_sea.get())
            if l > 0 and b > 0 and tsc > 0 and rou > 0:
                delta = cb * rou * l * b * tsc
                self._updating_cb_delta = True
                self.var_delta.set(f"{delta:.2f}")
                self._updating_cb_delta = False
        except Exception:
            pass

    def _on_kr_mode_selected(self, choice: str):
        try:
            b_val = float(self.var_B.get())
        except Exception:
            b_val = 21.8

        if b_val <= 0:
            return
        if "0.39" in choice:
            self.var_kr_val.set(f"{estimate_default_kr(b_val, 'general'):.3f}")
        elif "0.35" in choice:
            self.var_kr_val.set(f"{estimate_default_kr(b_val, 'tanker_ballast'):.3f}")

    def _on_gm_mode_selected(self, choice: str):
        try:
            b_val = float(self.var_B.get())
        except Exception:
            b_val = 21.8

        if b_val <= 0:
            return
        if "0.07" in choice:
            self.var_gm_val.set(f"{estimate_default_gm(b_val, 'general'):.3f}")
        elif "0.12" in choice:
            self.var_gm_val.set(f"{estimate_default_gm(b_val, 'tanker'):.3f}")
        elif "集装箱" in choice:
            self.var_gm_val.set(f"{estimate_default_gm(b_val, 'container'):.3f}")

    def _on_fps_mode_selected(self, choice: str):
        if "1.0" in choice:
            self.var_fps_val.set("1.0")
        elif "0.8" in choice:
            self.var_fps_val.set("0.8")
        elif "0.75" in choice:
            self.var_fps_val.set("0.75")

    # ========================================================================
    # 核心计算调度
    # ========================================================================
    def calculate(self):
        """执行船舶运动与加速度计算，刷新所有图表与数据"""
        try:
            l = float(self.var_L.get())
            b = float(self.var_B.get())
            d = float(self.var_D.get())
            t_sc = float(self.var_T_sc.get())
            t_lc = float(self.var_T_lc.get())
            delta = float(self.var_delta.get())
            x = float(self.var_x.get())
            y = float(self.var_y.get())
            z = float(self.var_z.get())
            kr = float(self.var_kr_val.get())
            gm = float(self.var_gm_val.get())
            fps = float(self.var_fps_val.get())
            rou = float(self.var_rou_sea.get())
            g = float(self.var_g.get())
        except ValueError:
            messagebox.showerror("输入错误", "请输入有效的数字！输入框不能为空或含有非法字符。")
            return

        fbk = 1.0 if "1.0" in self.var_fbk_mode.get() else 1.2
        is_fatigue = ("疲劳" in self.var_fps_mode.get())

        if l <= 0 or b <= 0 or d <= 0 or t_sc <= 0 or t_lc <= 0 or delta <= 0 or gm <= 0 or kr <= 0:
            messagebox.showerror("参数错误", "主尺度(L, B, D, T_SC, T_LC)、排水量与稳性参数(GM, kr)必须大于0！")
            return

        inputs = ShipAccelerationInputs(
            L=l,
            B=b,
            D=d,
            T_SC=t_sc,
            T_LC=t_lc,
            Delta=delta,
            x=x,
            y=y,
            z=z,
            kr=kr,
            GM=gm,
            f_ps=fps,
            f_BK=fbk,
            g=g,
            rou_sea=rou,
            is_fatigue=is_fatigue,
        )

        try:
            res = calculate_ship_accelerations(inputs)
            self._full_calc_result = res
        except Exception as e:
            messagebox.showerror("计算异常", f"执行加速度计算时发生错误: {e}")
            return

        # 1. 刷新卡片 3: 运动响应与重心加速度
        self.var_res_T_theta.set(f"{res.motions.T_theta:.3f} s")
        self.var_res_theta.set(f"{res.motions.theta_deg:.2f}°")
        self.var_res_T_phi.set(f"{res.motions.T_phi:.3f} s")
        self.var_res_phi.set(f"{res.motions.phi_deg:.2f}°")
        self.var_res_lambda_phi.set(f"{res.motions.lambda_phi:.1f} m")
        self.var_res_f_T.set(f"{res.motions.f_T:.3f}")

        self.var_res_a_0.set(f"{res.cg_acc.a_0:.4f}")
        self.var_res_a_surge.set(f"{res.cg_acc.a_surge:.3f} m/s²")
        self.var_res_a_sway.set(f"{res.cg_acc.a_sway:.3f} m/s²")
        self.var_res_a_heave.set(f"{res.cg_acc.a_heave:.3f} m/s²")
        self.var_res_a_roll.set(f"{res.cg_acc.a_roll:.4f} rad/s²")
        self.var_res_a_pitch.set(f"{res.cg_acc.a_pitch:.4f} rad/s²")
        self.var_res_mu.set(f"{res.cg_acc.mu:.2f}")
        self.var_res_R.set(f"{res.envelope.R:.3f} m")

        # 2. 刷新卡片 4: 包络加速度与包络组合
        self.var_res_a_x_env.set(f"{res.envelope.a_x_env:.3f} m/s²")
        self.var_res_a_y_env.set(f"{res.envelope.a_y_env:.3f} m/s²")
        self.var_res_a_z_env.set(f"{res.envelope.a_z_env:.3f} m/s²")
        self.var_res_a_z_env_pitch.set(f"{res.envelope.a_z_env_pitch:.3f} m/s²")
        self.var_res_a_z_env_roll.set(f"{res.envelope.a_z_env_roll:.3f} m/s²")
        self.var_res_f_L.set(f"{res.envelope.f_L:.3f}")

        # 填充包络组合表格
        for item in self.tree_env.get_children():
            self.tree_env.delete(item)
        for row in res.envelope.env_table:
            self.tree_env.insert(
                "",
                tk.END,
                values=(
                    f"LC-{row['comb_id']}",
                    row["desc"],
                    f"{row['a_x']:.3f}",
                    f"{row['a_y']:.3f}",
                    f"{row['a_z']:.3f}",
                ),
            )

        # 3. 刷新卡片 5: 22 动态工况表格与极值统计
        self.var_max_abs_ax.set(f"{res.max_abs_aX:.3f} m/s²")
        self.var_max_abs_ay.set(f"{res.max_abs_aY:.3f} m/s²")
        self.var_max_abs_az.set(f"{res.max_abs_aZ:.3f} m/s²")
        self.var_crit_x.set(f"({res.critical_case_X})")
        self.var_crit_y.set(f"({res.critical_case_Y})")
        self.var_crit_z.set(f"({res.critical_case_Z})")

        for item in self.tree_dyn.get_children():
            self.tree_dyn.delete(item)
        for c in res.dynamic_cases:
            self.tree_dyn.insert(
                "",
                tk.END,
                values=(
                    c.index,
                    c.code,
                    c.name_cn,
                    c.sea_state,
                    f"{c.f_beta:.1f}",
                    f"{c.a_X:.3f}",
                    f"{c.a_Y:.3f}",
                    f"{c.a_Z:.3f}",
                ),
            )

        # 4. 保存结构化结果供总线及跨模块调用
        self.last_result = {
            "L": l,
            "B": b,
            "D": d,
            "T_SC": t_sc,
            "T_LC": t_lc,
            "Delta": delta,
            "C_B": res.cg_acc.C_B,
            "x": x,
            "y": y,
            "z": z,
            "kr": kr,
            "GM": gm,
            "f_ps": fps,
            "f_BK": fbk,
            # Motions
            "T_theta": res.motions.T_theta,
            "theta_deg": res.motions.theta_deg,
            "T_phi": res.motions.T_phi,
            "phi_deg": res.motions.phi_deg,
            # CG Acc
            "a_surge": res.cg_acc.a_surge,
            "a_sway": res.cg_acc.a_sway,
            "a_heave": res.cg_acc.a_heave,
            "a_roll": res.cg_acc.a_roll,
            "a_pitch": res.cg_acc.a_pitch,
            # Envelope
            "a_x_env": res.envelope.a_x_env,
            "a_y_env": res.envelope.a_y_env,
            "a_z_env": res.envelope.a_z_env,
            "a_z_env_pitch": res.envelope.a_z_env_pitch,
            "a_z_env_roll": res.envelope.a_z_env_roll,
            # Extremes
            "max_abs_aX": res.max_abs_aX,
            "max_abs_aY": res.max_abs_aY,
            "max_abs_aZ": res.max_abs_aZ,
            "critical_case_X": res.critical_case_X,
            "critical_case_Y": res.critical_case_Y,
            "critical_case_Z": res.critical_case_Z,
        }

        self.var_status_msg.set(f"✅ 计算完成 (L={l:g}m, 计算点: x={x:g}, y={y:g}, z={z:g})")

    # ========================================================================
    # 标准外部接口 (Standard Data Interface)
    # ========================================================================
    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """从中央数据总线接收全局船型方案参数并自动同步"""
        if not params or not isinstance(params, dict):
            return

        if "L" in params:
            self.var_L.set(str(params["L"]))
        if "B" in params:
            self.var_B.set(str(params["B"]))
        if "D" in params:
            self.var_D.set(str(params["D"]))
        if "T_sc" in params:
            self.var_T_sc.set(str(params["T_sc"]))
        if "T_lc" in params:
            self.var_T_lc.set(str(params["T_lc"]))
        elif "T_sc" in params:
            self.var_T_lc.set(str(params["T_sc"]))

        # 浮性参数
        if "Cb" in params:
            self.var_cb.set(str(params["Cb"]))
            self._on_cb_change()
        elif "Delta" in params or "delta" in params:
            self.var_delta.set(str(params.get("Delta") or params.get("delta")))
            self._on_delta_change()
        else:
            self._on_ship_dim_change()

        # 自动触发计算
        try:
            self.calculate()
        except Exception:
            pass

    def get_last_result(self) -> Dict[str, Any]:
        """获取最新计算结论字典"""
        if self.last_result is None:
            self.calculate()
        return self.last_result or {}

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前界面所有输入参数 (用于持久化保存至船型方案 JSON)"""
        return {
            "L": self.var_L.get(),
            "B": self.var_B.get(),
            "D": self.var_D.get(),
            "T_sc": self.var_T_sc.get(),
            "T_lc": self.var_T_lc.get(),
            "delta": self.var_delta.get(),
            "cb": self.var_cb.get(),
            "rou_sea": self.var_rou_sea.get(),
            "g": self.var_g.get(),
            "x": self.var_x.get(),
            "y": self.var_y.get(),
            "z": self.var_z.get(),
            "kr_mode": self.var_kr_mode.get(),
            "kr_val": self.var_kr_val.get(),
            "gm_mode": self.var_gm_mode.get(),
            "gm_val": self.var_gm_val.get(),
            "fps_mode": self.var_fps_mode.get(),
            "fps_val": self.var_fps_val.get(),
            "fbk_mode": self.var_fbk_mode.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复界面的输入参数，自动重新计算"""
        if not data or not isinstance(data, dict):
            return
        if "L" in data: self.var_L.set(str(data["L"]))
        if "B" in data: self.var_B.set(str(data["B"]))
        if "D" in data: self.var_D.set(str(data["D"]))
        if "T_sc" in data: self.var_T_sc.set(str(data["T_sc"]))
        if "T_lc" in data: self.var_T_lc.set(str(data["T_lc"]))
        if "delta" in data: self.var_delta.set(str(data["delta"]))
        if "cb" in data: self.var_cb.set(str(data["cb"]))
        if "rou_sea" in data: self.var_rou_sea.set(str(data["rou_sea"]))
        if "g" in data: self.var_g.set(str(data["g"]))
        if "x" in data: self.var_x.set(str(data["x"]))
        if "y" in data: self.var_y.set(str(data["y"]))
        if "z" in data: self.var_z.set(str(data["z"]))
        if "kr_mode" in data:
            legacy_kr_map = {
                "一般船舶默认 (0.35 B)": "压载油船 (0.35 B)",
                "油船/散货船 (0.39 B)": "一般船舶默认 (0.39 B)",
                "集装箱船 (0.40 B)": "自定义输入",
            }
            km = str(data["kr_mode"])
            self.var_kr_mode.set(legacy_kr_map.get(km, km))
        if "kr_val" in data: self.var_kr_val.set(str(data["kr_val"]))
        if "gm_mode" in data:
            legacy_gm_map = {
                "散货/普通船舶 (0.12 B)": "油船 (0.12 B)",
                "一般估算 (0.07 B)": "一般船舶默认 (0.07 B)",
                "最低推荐 (0.05 B)": "自定义输入",
            }
            gm_m = str(data["gm_mode"])
            self.var_gm_mode.set(legacy_gm_map.get(gm_m, gm_m))
        if "gm_val" in data: self.var_gm_val.set(str(data["gm_val"]))
        if "fps_mode" in data: self.var_fps_mode.set(str(data["fps_mode"]))
        if "fps_val" in data: self.var_fps_val.set(str(data["fps_val"]))
        if "fbk_mode" in data: self.var_fbk_mode.set(str(data["fbk_mode"]))

        try:
            self.calculate()
        except Exception:
            pass

    def set_ship_params_readonly(self, readonly=True):
        st = "readonly" if readonly else "normal"
        bg_col = ("#e2e8f0", "#181f2a") if readonly else ("#f8fafc", "#2b2b2b")
        txt_col = ("#334155", "#94a3b8") if readonly else ("#0f172a", "#f8fafc")
        border_col = ("#cbd5e1", "#334155") if readonly else ("#94a3b8", "#565b6e")
        for entry in getattr(self, "ship_param_entries", {}).values():
            try:
                entry.configure(state=st, fg_color=bg_col, text_color=txt_col, border_color=border_col)
            except Exception:
                pass

    # ========================================================================
    # 标准数据同步与报告生成
    # ========================================================================
    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局船型参数并重算运动与加速度"""
        if not isinstance(params, dict):
            return
        for key, var_attr in [("L", "var_L"), ("B", "var_B"), ("D", "var_D"), ("T_sc", "var_T_sc"), ("T_lc", "var_T_lc")]:
            if key in params and params.get(key) is not None and hasattr(self, var_attr):
                getattr(self, var_attr).set(str(params.get(key)))
        if "Cb" in params and params.get("Cb") is not None and hasattr(self, "var_cb"):
            self.var_cb.set(str(params.get("Cb")))
        self._on_ship_dim_change()
        self.set_ship_params_readonly(True)
        self.calculate()

    def copy_summary_report(self):
        """将完整计算结果整理为文本报告并复制至剪贴板"""
        res = self._full_calc_result
        if not res:
            self.calculate()
            res = self._full_calc_result
        if not res:
            return

        report = (
            "======================================================================\n"
            "   DNV 船舶运动响应与加速度规范计算报告 (Ship Motions & Accelerations)\n"
            "   依据规范: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4\n"
            "======================================================================\n"
            f"1. 船舶主尺度与浮性:\n"
            f"   - 船长 L: {res.inputs.L:g} m, 型宽 B: {res.inputs.B:g} m, 型深 D: {res.inputs.D:g} m\n"
            f"   - 吃水 T_SC: {res.inputs.T_SC:g} m, 工况吃水 T_LC: {res.inputs.T_LC:g} m\n"
            f"   - 排水量 Δ: {res.inputs.Delta:.2f} t, 方形系数 C_B: {res.cg_acc.C_B:.4f}\n"
            f"   - 稳性参数: GM = {res.inputs.GM:.3f} m, kr = {res.inputs.kr:.3f} m\n"
            f"   - 控制系数: f_ps = {res.inputs.f_ps:g}, f_BK = {res.inputs.f_BK:g}, 评估类型: {'疲劳评估 (Fatigue)' if res.inputs.is_fatigue else '强度评估 (Strength)'}\n"
            f"   - 加速度工况系数 f_p: [surge: {res.cg_acc.fp_surge:.4f}, sway: {res.cg_acc.fp_sway:.4f}, heave: {res.cg_acc.fp_heave:.4f}, roll: {res.cg_acc.fp_roll:.4f}, pitch: {res.cg_acc.fp_pitch:.4f}]\n\n"
            f"2. 计算点位置坐标:\n"
            f"   - x = {res.inputs.x:g} m (距AP), y = {res.inputs.y:g} m (距CL), z = {res.inputs.z:g} m (距BL)\n\n"
            f"3. 船舶固有运动响应:\n"
            f"   - 横摇周期 T_θ = {res.motions.T_theta:.3f} s, 横摇角 θ = {res.motions.theta_deg:.2f}°\n"
            f"   - 纵摇周期 T_φ = {res.motions.T_phi:.3f} s, 纵摇角 φ = {res.motions.phi_deg:.2f}°\n"
            f"   - 纵摇波长 λ_φ = {res.motions.lambda_phi:.2f} m, 吃水比 f_T = {res.motions.f_T:.3f}\n\n"
            f"4. 船舶重心处加速度:\n"
            f"   - 纵荡 a_surge = {res.cg_acc.a_surge:.3f} m/s²\n"
            f"   - 横荡 a_sway  = {res.cg_acc.a_sway:.3f} m/s²\n"
            f"   - 垂荡 a_heave = {res.cg_acc.a_heave:.3f} m/s²\n"
            f"   - 横摇角加速度 a_roll  = {res.cg_acc.a_roll:.4f} rad/s²\n"
            f"   - 纵摇角加速度 a_pitch = {res.cg_acc.a_pitch:.4f} rad/s²\n"
            f"   - 基准加速度特征数 a_0 = {res.cg_acc.a_0:.4f}, 横摇转动中心 R = {res.envelope.R:.3f} m\n\n"
            f"5. 空间计算点处包络加速度:\n"
            f"   - 纵向包络 a_x-env = {res.envelope.a_x_env:.3f} m/s²\n"
            f"   - 横向包络 a_y-env = {res.envelope.a_y_env:.3f} m/s²\n"
            f"   - 垂向综合 a_z-env = {res.envelope.a_z_env:.3f} m/s² (纵摇分量: {res.envelope.a_z_env_pitch:.3f}, 横摇分量: {res.envelope.a_z_env_roll:.3f})\n\n"
            f"6. 22 种动态载荷工况点加速度极值摘要:\n"
            f"   ★ 最大纵向加速度 Max |a_X| = {res.max_abs_aX:.3f} m/s² ({res.critical_case_X})\n"
            f"   ★ 最大横向加速度 Max |a_Y| = {res.max_abs_aY:.3f} m/s² ({res.critical_case_Y})\n"
            f"   ★ 最大垂向加速度 Max |a_Z| = {res.max_abs_aZ:.3f} m/s² ({res.critical_case_Z})\n"
            "======================================================================\n"
        )
        self.clipboard_clear()
        self.clipboard_append(report)
        messagebox.showinfo("复制成功", "完整的船舶运动与加速度计算报告已成功复制至剪贴板！")


# 别名兼容
ShipAccelerationFrame = AccelerationFrame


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

    root.title("船舶特殊规范要求 - 船舶运动与加速度计算 (独立调试)")
    root.geometry("1180, 860")
    root.minsize(980, 680)

    app = AccelerationFrame(root)
    app.pack(fill="both", expand=True, padx=10, pady=10)

    root.mainloop()
