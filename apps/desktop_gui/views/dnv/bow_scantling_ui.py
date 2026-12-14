"""
艏部抨击构件尺寸与应力校核模块 (Bow Impact Scantling & Stress Assessment Frame)
=============================================================================
规范依据: DNV 规范及 thickness.docx 特殊要求构件校核规程
架构设计:
  1. 继承 ctk.CTkFrame (支持作为主程序子页面挂载，支持独立运行调试)
  2. 采用选项卡式架构 (Tabs):
     - 板格尺寸校核 (外板 / 舷墙板)
     - 骨材与舷墙撑板校核 (普通骨材 / 舷墙撑板)
     - 主要支撑构件 PSM 校核 (腹板厚度 / 模数 / 剪切面积 / 应力 / 局部屈曲)
  3. 内置规范图表弹窗帮助 (Table 1, Figure 3, Figure 18, Figure 5)
  4. 导出与复制详细计算书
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

# 导入计算核心算法
try:
    from core.rules.dnv.special_scantling_rules import (
        PlatingScantlingResult,
        StiffenerScantlingResult,
        PSMScantlingResult,
        calculate_plating_scantling,
        calculate_stiffener_scantling,
        calculate_bulwark_stay_scantling,
        calculate_psm_scantling,
        calculate_psm_local_buckling_stress,
        calculate_effective_plastic_section_modulus,
        convert_bulb_to_equivalent_angle,
        get_table1_factors,
    )
except ImportError:
    # 兼容独立运行
    from core.rules.dnv.special_scantling_rules import (
        PlatingScantlingResult,
        StiffenerScantlingResult,
        PSMScantlingResult,
        calculate_plating_scantling,
        calculate_stiffener_scantling,
        calculate_bulwark_stay_scantling,
        calculate_psm_scantling,
        calculate_psm_local_buckling_stress,
        calculate_effective_plastic_section_modulus,
        convert_bulb_to_equivalent_angle,
        get_table1_factors,
    )


# 骨材端部约束形式选项 (DNV 规范 Ch.1 Sec.1: f_pl = 8 * (1 + ns / 2))
STIFF_FIXATION_OPTIONS = [
    "两端连续或两端固支 (Both ends fixed / Continuous) [ns=2 -> fpl=16]",
    "一端固支，一端简支 (One fixed, one simply supported) [ns=1 -> fpl=12]",
    "两端简支 (Both ends simply supported) [ns=0 -> fpl=8]",
    "自定义端部参数 (Custom)..."
]

# PSM 弯矩系数 Table 1 参考模型选项 (DNV-Part3-Chp3-Sec6 Table 1 & Ch.1 Sec.1)
PSM_TABLE1_OPTIONS = [
    "模型 A: 均布载荷 - 两端固定 [支撑端 1/3: fbdg=12.0]",
    "模型 A: 均布载荷 - 两端固定 [跨中区 2: fbdg=24.0]",
    "模型 B: 均布载荷 - 左简右固 [简支端 1: fbdg=10.0* (查表10.0)]",
    "模型 B: 均布载荷 - 左简右固 [跨中区 2: fbdg=14.2]",
    "模型 B: 均布载荷 - 左简右固 [固定端 3: fbdg=10.0* (查表8.0)]",
    "模型 C: 均布载荷 - 两端简支 [跨中区 2: fbdg=10.0* (查表8.0)]",
    "模型 C: 均布载荷 - 两端简支 [简支端 1/3: fbdg=10.0* (查表10.0)]",
    "模型 D: 三角载荷 - 两端固定 [弱载端 1: fbdg=12.0* (查表15.0)]",
    "模型 D: 三角载荷 - 两端固定 [跨中区 2: fbdg=23.3]",
    "模型 D: 三角载荷 - 两端固定 [强载端 3: fbdg=10.0]",
    "模型 E: 三角载荷 - 左简右固 [简支端 1: fbdg=10.0* (查表10.0)]",
    "模型 E: 三角载荷 - 左简右固 [跨中区 2: fbdg=16.8]",
    "模型 E: 三角载荷 - 左简右固 [固定端 3: fbdg=10.0* (查表7.5)]",
    "模型 F: 均布载荷 - 悬臂构件 [固定端 3: fbdg=10.0* (查表2.0)]",
    "自定义数值 (Custom / 用户自填)..."
]


from core.assets import dnv_resource_path


def find_asset_file(filename: str) -> Optional[str]:
    """寻找资源图片路径"""
    cur_dir = Path(__file__).resolve().parent
    candidates = [
        cur_dir / filename,
        cur_dir.parent / filename,
    ]
    for p in candidates:
        if p.is_file():
            return str(p)
    bundled = dnv_resource_path("Special_requirements", filename)
    return str(bundled) if bundled.is_file() else None


# ============================================================================
# 辅助弹窗类: 规范图表与变量解释
# ============================================================================

class RuleAssetHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示规范附图 (Table 1 两幅完整高清图, Fig 3, Fig 18, Fig 5) 及详细工程解释"""
    def __init__(self, master=None, asset_filename="", title="", desc_text="", image_list=None):
        super().__init__(master)
        self.title(title or "规范参考说明与示意图")
        self.geometry("920x820")
        self.minsize(800, 650)

        # 置顶短时处理
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._ctk_imgs = []  # 保持图像引用，防止被垃圾回收

        # 文本说明
        text_frame = ctk.CTkFrame(self, corner_radius=8)
        text_frame.grid(row=0, column=0, sticky="ew", padx=15, pady=(15, 8))
        
        title_lbl = ctk.CTkLabel(
            text_frame,
            text=f"【{title}】",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        title_lbl.pack(anchor="w", padx=12, pady=(8, 4))

        info_lbl = ctk.CTkLabel(
            text_frame,
            text=desc_text,
            justify="left",
            font=ctk.CTkFont(size=12),
            wraplength=860
        )
        info_lbl.pack(anchor="w", padx=12, pady=(0, 8))

        # 图片展示容器
        content_frame = ctk.CTkFrame(self, corner_radius=8)
        content_frame.grid(row=1, column=0, sticky="nsew", padx=15, pady=5)
        content_frame.columnconfigure(0, weight=1)
        content_frame.rowconfigure(0, weight=1)

        imgs = image_list if image_list else ([(title, asset_filename)] if asset_filename else [])

        if len(imgs) > 1:
            tabview = ctk.CTkTabview(content_frame, corner_radius=8)
            tabview.pack(fill="both", expand=True, padx=4, pady=4)
            for tab_name, fname in imgs:
                t = tabview.add(tab_name)
                self._render_image_scrollable(t, fname)
        elif len(imgs) == 1:
            self._render_image_scrollable(content_frame, imgs[0][1])
        else:
            ctk.CTkLabel(content_frame, text="暂无示意图").pack(pady=30)

        close_btn = ctk.CTkButton(self, text="关闭说明 (Close)", width=130, height=32, command=self.destroy)
        close_btn.grid(row=2, column=0, pady=10)

    def _render_image_scrollable(self, parent_frame, filename: str):
        """在可滚动容器中以原始/高清晰度渲染规范图"""
        scroll = ctk.CTkScrollableFrame(parent_frame, corner_radius=6)
        scroll.pack(fill="both", expand=True, padx=4, pady=4)
        scroll.columnconfigure(0, weight=1)

        fig_path = find_asset_file(filename)
        if fig_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(fig_path)
                orig_w, orig_h = pil_img.size
                # 适度缩放以适应屏幕容器宽度 (最大 840px)，保留超高清晰度
                target_w = min(orig_w, 840)
                scale = target_w / orig_w
                disp_w = int(orig_w * scale)
                disp_h = int(orig_h * scale)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(disp_w, disp_h))
                self._ctk_imgs.append(ctk_img)
                lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                lbl.pack(pady=8, anchor="center")
            except Exception as e:
                err_lbl = ctk.CTkLabel(scroll, text=f"图片加载失败: {e}", text_color="red")
                err_lbl.pack(pady=20)
        else:
            no_img_lbl = ctk.CTkLabel(
                scroll,
                text=f"未找到示意图文件 [{filename}]\n请确保该图片位于程序根目录或 Special_requirements 目录下。",
                font=ctk.CTkFont(size=12)
            )
            no_img_lbl.pack(pady=30)


# ============================================================================
# 主 UI 面板类: BowScantlingFrame
# ============================================================================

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


class BowScantlingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    艏部抨击构件尺寸与应力校核界面。
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持独立运行。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # 缓存计算结果
        self.last_plating_res: Optional[PlatingScantlingResult] = None
        self.last_stiff_res: Optional[StiffenerScantlingResult] = None
        self.last_psm_res: Optional[PSMScantlingResult] = None

        self._build_header_card()
        self._build_tabs()

    # ========================================================================
    # 顶部全局基础参数卡片
    # ========================================================================
    def _build_header_card(self):
        header = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        header.columnconfigure(7, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text="🛡️ 特殊规范要求 - 艏部抨击构件尺寸与应力校核 (Scantling & Stress Assessment)",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        title_lbl.grid(row=0, column=0, columnspan=7, sticky="w", padx=12, pady=(8, 6))

        btn_calc_top = ctk.CTkButton(
            header,
            text="⚡ 执行计算",
            width=115,
            height=34,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.calculate
        )
        btn_calc_top.grid(row=0, column=7, sticky="e", padx=12, pady=(8, 6))

        # 1. 基础抨击压力 P_FB
        lbl_pfb = ctk.CTkLabel(header, text="设计冲击压力 P_FB (kN/m²):", font=ctk.CTkFont(size=13, weight="bold"))
        lbl_pfb.grid(row=1, column=0, sticky="w", padx=(12, 4), pady=4)

        self.entry_p_fb = ctk.CTkEntry(header, width=95, height=32, font=ctk.CTkFont(size=13))
        self.entry_p_fb.insert(0, "350.0")
        self.entry_p_fb.grid(row=1, column=1, sticky="w", padx=4, pady=4)

        btn_sync = ctk.CTkButton(
            header, text="🔄 从艏部压力模块同步", width=145, height=32,
            font=ctk.CTkFont(size=12),
            command=self._sync_pfb_from_pressure_module
        )
        btn_sync.grid(row=1, column=2, sticky="w", padx=(4, 15), pady=4)

        # 2. 钢材级别与屈服极限 ReH
        lbl_mat = ctk.CTkLabel(header, text="材料钢级:", font=ctk.CTkFont(size=13, weight="bold"))
        lbl_mat.grid(row=1, column=3, sticky="w", padx=(10, 4), pady=4)

        self.combo_mat = ctk.CTkComboBox(
            header,
            values=[
                "Q235B / NV-A (235 N/mm²)",
                "A32 / D32 (315 N/mm²)",
                "A36 / D36 (355 N/mm²)",
                "A40 / D40 (390 N/mm²)",
                "自定义 (Custom)"
            ],
            width=185,
            height=32,
            font=ctk.CTkFont(size=13),
            command=self._on_mat_selected
        )
        self.combo_mat.set("Q235B / NV-A (235 N/mm²)")
        self.combo_mat.grid(row=1, column=4, sticky="w", padx=4, pady=4)

        self.entry_reh = ctk.CTkEntry(header, width=70, height=32, font=ctk.CTkFont(size=13))
        self.entry_reh.insert(0, "235")
        self.entry_reh.grid(row=1, column=5, sticky="w", padx=(4, 15), pady=4)

        # 3. 腐蚀裕量 tc (mm)
        lbl_tc = ctk.CTkLabel(header, text="腐蚀裕量 tc (mm):", font=ctk.CTkFont(size=13))
        lbl_tc.grid(row=1, column=6, sticky="w", padx=(10, 4), pady=4)

        self.entry_tc = ctk.CTkEntry(header, width=65, height=32, font=ctk.CTkFont(size=13))
        self.entry_tc.insert(0, "1.5")
        self.entry_tc.grid(row=1, column=7, sticky="w", padx=(4, 15), pady=4)

    def _on_mat_selected(self, choice: str):
        if "235" in choice:
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "235")
        elif "315" in choice:
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "315")
        elif "355" in choice:
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "355")
        elif "390" in choice:
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "390")

    def set_material_by_k(self, k: float):
        """根据规范材料系数 k 自动匹配钢材级别与屈服极限 ReH"""
        try:
            k = float(k)
        except (ValueError, TypeError):
            return
        if k <= 0.69:
            self.combo_mat.set("A40 / D40 (390 N/mm²)")
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "390")
        elif k <= 0.75:
            self.combo_mat.set("A36 / D36 (355 N/mm²)")
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "355")
        elif k <= 0.85:
            self.combo_mat.set("A32 / D32 (315 N/mm²)")
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "315")
        else:
            self.combo_mat.set("Q235B / NV-A (235 N/mm²)")
            self.entry_reh.delete(0, tk.END)
            self.entry_reh.insert(0, "235")

    def _sync_pfb_from_pressure_module(self):
        """尝试从父级主程序的 bow_impact 模块中获取最新计算的 P_FB 及全局船型参数"""
        found_val = None
        sync_notes = []
        root = self.winfo_toplevel()

        # 1. 尝试从艏部冲击压力计算模块提取
        impact_ui = getattr(root, "bow_impact_ui", None)
        if impact_ui is None:
            # 兼容可能的嵌入层级
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "bow_impact_ui"):
                    impact_ui = getattr(child, "bow_impact_ui")
                    break

        if impact_ui is not None:
            res = getattr(impact_ui, "last_result", None)
            # 若模块尚未计算，自动触发计算
            if not res and hasattr(impact_ui, "calculate"):
                try:
                    impact_ui.calculate()
                    res = getattr(impact_ui, "last_result", None)
                except Exception as e:
                    print(f"[调试] 自动触发艏部压力模块计算异常: {e}")

            # 解析计算结果对象或字典
            if isinstance(res, dict):
                found_val = res.get("P_FB") or res.get("Pfb")
            elif res is not None:
                found_val = getattr(res, "P_FB", getattr(res, "Pfb", None))

            # 备用方案: 从 UI 结果显示变量中正则提取数字
            if found_val is None and hasattr(impact_ui, "var_res_Pfb"):
                raw_txt = impact_ui.var_res_Pfb.get()
                import re
                m = re.search(r"([0-9]+(?:\.[0-9]+)?)", raw_txt)
                if m:
                    try:
                        found_val = float(m.group(1))
                    except ValueError:
                        pass

        # 2. 检查是否成功获取 P_FB
        if found_val is not None and found_val > 0:
            self.entry_p_fb.delete(0, tk.END)
            self.entry_p_fb.insert(0, f"{found_val:.2f}")
            sync_notes.append(f"设计冲击压力 P_FB = {found_val:.2f} kN/m²")

            # 3. 联动同步主界面全局船型材料系数 k
            k_val = None
            if hasattr(root, "k_var"):
                try:
                    k_val = float(root.k_var.get())
                except Exception:
                    pass
            elif hasattr(root, "profile_manager"):
                try:
                    p = root.profile_manager.get_current_profile()
                    k_val = float(p.get("k", 1.0))
                except Exception:
                    pass

            if k_val is not None:
                self.set_material_by_k(k_val)
                sync_notes.append(f"材料钢级已联动同步: {self.combo_mat.get()} (k={k_val:.2f}, ReH={self.entry_reh.get()} N/mm²)")

            detail_str = "\n- ".join(sync_notes)
            messagebox.showinfo("同步成功", f"已成功完成板块间参数传递与数据同步：\n\n- {detail_str}")
        else:
            # 给出明确提示并提供兜底方案
            ans = messagebox.askyesno(
                "提示",
                "未能自动获取到艏部冲击压力计算结果。\n"
                "可能原因：『艏部压力计算』页面中的输入参数存在缺失或尚未执行。\n\n"
                "是否直接载入规范典型冲击压力 P_FB = 368.5 kN/m² 并同步全局材料？"
            )
            if ans:
                self.entry_p_fb.delete(0, tk.END)
                self.entry_p_fb.insert(0, "368.5")
                if hasattr(root, "k_var"):
                    try:
                        self.set_material_by_k(float(root.k_var.get()))
                    except Exception:
                        pass

    # ========================================================================
    # 选项卡区域 (Tabs): 板格 / 骨材与撑板 / PSM与局部屈曲
    # ========================================================================
    def _build_tabs(self):
        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=12, pady=(4, 10))

        tab_plating = self.tabview.add(" 1. 板格厚度校核 (Plating) ")
        tab_stiff = self.tabview.add(" 2. 骨材与舷墙撑板校核 (Stiffeners & Stays) ")
        tab_psm = self.tabview.add(" 3. 主要支撑构件 PSM 与局部屈曲 (PSM & Buckling) ")

        self._build_tab_plating(tab_plating)
        self._build_tab_stiffener(tab_stiff)
        self._build_tab_psm(tab_psm)

    # ------------------------------------------------------------------------
    # Tab 1: 外板与舷墙板格 (Plating)
    # ------------------------------------------------------------------------
    def _build_tab_plating(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        # 左侧输入卡片
        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="板格几何与材料输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 构件类别
        ctk.CTkLabel(in_frame, text="构件类别:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.plat_combo_type = ctk.CTkComboBox(
            in_frame,
            values=["舷侧外板 (P_pl = P_FB)", "舷墙板 (P_pl = 0.5*P_FB)"],
            width=260
        )
        self.plat_combo_type.set("舷侧外板 (P_pl = P_FB)")
        self.plat_combo_type.grid(row=0, column=1, sticky="ew", padx=8, pady=6)

        # 板格短边 b (mm)
        ctk.CTkLabel(in_frame, text="板格短边跨距 b (mm):").grid(row=1, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_b = ctk.CTkEntry(in_frame)
        self.plat_entry_b.insert(0, "600")
        self.plat_entry_b.grid(row=1, column=1, sticky="ew", padx=8, pady=6)

        # 板格长边 a (mm)
        ctk.CTkLabel(in_frame, text="板格长边跨距 a (mm):").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_a = ctk.CTkEntry(in_frame)
        self.plat_entry_a.insert(0, "2400")
        self.plat_entry_a.grid(row=2, column=1, sticky="ew", padx=8, pady=6)

        # 板格曲率形式
        ctk.CTkLabel(in_frame, text="板格形态:").grid(row=3, column=0, sticky="w", padx=8, pady=6)
        self.plat_curv_var = tk.StringVar(value="flat")
        curv_subframe = ctk.CTkFrame(in_frame, fg_color="transparent")
        curv_subframe.grid(row=3, column=1, sticky="w", padx=8, pady=6)
        ctk.CTkRadioButton(curv_subframe, text="平板 (Flat)", variable=self.plat_curv_var, value="flat").pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(curv_subframe, text="曲板 (Curved)", variable=self.plat_curv_var, value="curved").pack(side="left")

        # 曲率半径 R (mm)
        ctk.CTkLabel(in_frame, text="曲率半径 R (mm) [曲板专用]:").grid(row=4, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_r = ctk.CTkEntry(in_frame)
        self.plat_entry_r.insert(0, "3000")
        self.plat_entry_r.grid(row=4, column=1, sticky="ew", padx=8, pady=6)

        # 容许载荷系数 Cd
        ctk.CTkLabel(in_frame, text="载荷系数 Cd (规范默认 1.5):").grid(row=5, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_cd = ctk.CTkEntry(in_frame)
        self.plat_entry_cd.insert(0, "1.5")
        self.plat_entry_cd.grid(row=5, column=1, sticky="ew", padx=8, pady=6)

        # 实际毛板厚 tact (mm)
        ctk.CTkLabel(in_frame, text="实际毛板厚 t_act (mm) [供校核]:", font=ctk.CTkFont(weight="bold")).grid(row=6, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_tact = ctk.CTkEntry(in_frame)
        self.plat_entry_tact.insert(0, "15.0")
        self.plat_entry_tact.grid(row=6, column=1, sticky="ew", padx=8, pady=6)

        # 参数解释说明卡片
        info_card = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        info_card.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        info_txt = (
            "💡 规范公式要点 (Sec.3.1.1):\n"
            "• t = 0.0158 · ka · b · √(P_pl / (Cd · ReH))\n"
            "• 外板 P_pl = P_FB；舷墙板 P_pl = 0.5 · P_FB\n"
            "• 平板 ka1 = 1.1；曲板 ka1 = clamp(1.95(b/(1000R))^0.25, 1.1, 1.16)\n"
            "• ka2 = clamp(b/a, 0.4, 1.0)，ka = (ka1 - 0.25·ka2)²\n"
            "• 要求毛厚度 = t_net + tc"
        )
        ctk.CTkLabel(info_card, text=info_txt, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=8, pady=6)

        # 右侧结果卡片
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程 (Results)")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        # 核心结果指示徽章
        self.plat_badge = ctk.CTkLabel(
            out_frame, text="等待计算...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.plat_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        # 结果文本展示
        self.plat_txt_res = ctk.CTkTextbox(out_frame, height=360, font=ctk.CTkFont(family="Consolas", size=14))
        self.plat_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

        # 复制板格结果按钮
        btn_copy = ctk.CTkButton(
            out_frame, text="📋 复制板格校核结果", width=140,
            command=lambda: self._copy_to_clipboard(self.plat_txt_res.get("1.0", tk.END))
        )
        btn_copy.grid(row=2, column=0, pady=8)

    def _calc_plating(self):
        try:
            p_fb = float(self.entry_p_fb.get())
            reh = float(self.entry_reh.get())
            tc = float(self.entry_tc.get())
            b = float(self.plat_entry_b.get())
            a = float(self.plat_entry_a.get())
            cd = float(self.plat_entry_cd.get())
            curv = self.plat_curv_var.get()
            r_val = float(self.plat_entry_r.get()) if curv == "curved" else None
            tact_str = self.plat_entry_tact.get().strip()
            tact = float(tact_str) if tact_str else None

            is_bulwark = "舷墙" in self.plat_combo_type.get()
            mem_type = "bulwark" if is_bulwark else "side_shell"

            res = calculate_plating_scantling(
                P_FB=p_fb, b=b, a=a, member_type=mem_type,
                curvature_type=curv, R=r_val, R_eH=reh,
                C_d=cd, t_corr=tc, t_provided_gross=tact
            )
            self.last_plating_res = res

            # 更新徽章与文本
            if res.is_compliant is True:
                self.plat_badge.configure(text=f"✅ 校核合格 (COMPLIANT) - 裕量比: {res.ratio:.2f}", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif res.is_compliant is False:
                self.plat_badge.configure(text=f"❌ 板厚不足 (DEFICIENT) - 裕量比: {res.ratio:.2f}", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.plat_badge.configure(text=f"ℹ️ 计算完成: 净板厚 t={res.t_net:.2f} mm", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 船舶结构板格抨击最小板厚计算报告 (Plating Assessment)\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"构件类型: {'舷墙板' if is_bulwark else '舷侧外板'}\n"
                f"基础冲击压力 P_FB: {res.P_FB:.2f} kN/m²\n"
                f"计算设计压力 P_pl: {res.P_pl:.2f} kN/m²\n"
                f"板格尺寸: 短边 b={res.b:.1f} mm, 长边 a={res.a:.1f} mm (长宽比 b/a={res.b/res.a:.3f})\n"
                f"板面形态: {'曲板 (Curved, R=' + str(res.R_curve) + ' mm)' if res.curvature_type=='curved' else '平板 (Flat)'}\n"
                f"材料强度 ReH: {res.R_eH:.1f} N/mm², 容许系数 Cd: {res.C_d:.2f}\n"
                f"腐蚀裕量 tc: {res.t_corr:.2f} mm\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【中间修正系数】\n"
                f"• ka1 = {res.k_a1:.4f}\n"
                f"• ka2 = {res.k_a2:.4f}\n"
                f"• 综合修正系数 ka = (ka1 - 0.25*ka2)² = {res.k_a:.4f}\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【厚度需求与校核结论】\n"
                f"• 规范最小净板厚要求 t_net     : {res.t_net:.3f} mm\n"
                f"• 规范最小毛板厚要求 t_gross   : {res.t_gross_req:.3f} mm (含 tc={res.t_corr} mm)\n"
            )
            if res.t_provided_gross is not None:
                report += (
                    f"• 实际提供毛板厚 t_act         : {res.t_provided_gross:.2f} mm\n"
                    f"• 实际净板厚 (t_act - tc)      : {res.t_provided_net:.2f} mm\n"
                    f"• 厚度富裕度比值 (t_net_act/req): {res.ratio:.3f}\n"
                    f"• 最终评定结论                 : {'✅ 合格 (PASS)' if res.is_compliant else '❌ 不合格 (FAIL)'}\n"
                )
            report += f"═══════════════════════════════════════════════════════════════\n"

            self.plat_txt_res.delete("1.0", tk.END)
            self.plat_txt_res.insert("1.0", report)

        except Exception as err:
            self.plat_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.plat_txt_res.delete("1.0", tk.END)
            self.plat_txt_res.insert("1.0", f"⚠️ 板格计算异常: {err}")

    # ------------------------------------------------------------------------
    # Tab 2: 骨材与舷墙撑板 (Stiffeners & Bulwark Stays)
    # ------------------------------------------------------------------------
    def _build_tab_stiffener(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        # 左侧输入卡片
        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="骨材/撑板几何与参数输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 子构件选择: 普通骨材 vs 舷墙撑板
        ctk.CTkLabel(in_frame, text="构件类型:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.stiff_type_var = tk.StringVar(value="stiffener")
        type_sub = ctk.CTkFrame(in_frame, fg_color="transparent")
        type_sub.grid(row=0, column=1, sticky="w", padx=8, pady=6)
        ctk.CTkRadioButton(type_sub, text="普通外板骨材", variable=self.stiff_type_var, value="stiffener", command=self._toggle_stiff_fields).pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(type_sub, text="舷墙撑板 (Stay)", variable=self.stiff_type_var, value="stay", command=self._toggle_stiff_fields).pack(side="left")

        # 骨材/撑板间距 s (m)
        ctk.CTkLabel(in_frame, text="间距 s (m):").grid(row=1, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_s = ctk.CTkEntry(in_frame)
        self.stiff_entry_s.insert(0, "0.6")
        self.stiff_entry_s.grid(row=1, column=1, sticky="ew", padx=8, pady=5)

        # 弯曲跨长 l_bdg (m) / 撑板高度 l_st (m)
        self.lbl_lbdg = ctk.CTkLabel(in_frame, text="有效弯曲跨长 l_bdg (m):")
        self.lbl_lbdg.grid(row=2, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lbdg = ctk.CTkEntry(in_frame)
        self.stiff_entry_lbdg.insert(0, "2.4")
        self.stiff_entry_lbdg.grid(row=2, column=1, sticky="ew", padx=8, pady=5)

        # 剪切跨长 l_shr (m)
        self.lbl_lshr = ctk.CTkLabel(in_frame, text="有效剪切跨长 l_shr (m):")
        self.lbl_lshr.grid(row=3, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_lshr.insert(0, "2.0")
        self.stiff_entry_lshr.grid(row=3, column=1, sticky="ew", padx=8, pady=5)

        # 腹板剪切高度 d_shr (mm)
        self.lbl_dshr = ctk.CTkLabel(in_frame, text="腹板剪切高度 d_shr (mm):")
        self.lbl_dshr.grid(row=4, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_dshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_dshr.insert(0, "200.0")
        self.stiff_entry_dshr.grid(row=4, column=1, sticky="ew", padx=8, pady=5)

        # 型材类别 (球扁钢 HP / 扁钢 FB / T型钢 / 角钢 L)
        self.lbl_profile = ctk.CTkLabel(in_frame, text="型材类型 (Profile Type):")
        self.lbl_profile.grid(row=5, column=0, sticky="w", padx=8, pady=5)
        self.stiff_combo_profile = ctk.CTkComboBox(
            in_frame,
            values=["球扁钢 (HP Bulb)", "焊接T型钢 (Welded T)", "扁钢 (Flat Bar)", "角钢 (Angle/L)"],
            width=280,
            command=self._on_profile_type_changed
        )
        self.stiff_combo_profile.set("球扁钢 (HP Bulb)")
        self.stiff_combo_profile.grid(row=5, column=1, sticky="ew", padx=8, pady=5)

        # 面板尺寸 (bf, tf) —— 专用于 T 型钢与角钢
        self.lbl_bf = ctk.CTkLabel(in_frame, text="面板宽度 bf (mm):")
        self.stiff_entry_bf = ctk.CTkEntry(in_frame)
        self.stiff_entry_bf.insert(0, "100.0")

        self.lbl_tf = ctk.CTkLabel(in_frame, text="面板净厚度 tf (mm):")
        self.stiff_entry_tf = ctk.CTkEntry(in_frame)
        self.stiff_entry_tf.insert(0, "10.0")

        # 腹板高度 hw (mm) 与 带板厚度 tp (mm)
        self.lbl_hw = ctk.CTkLabel(in_frame, text="腹板/球扁高度 hw (mm):")
        self.lbl_hw.grid(row=6, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_hw = ctk.CTkEntry(in_frame)
        self.stiff_entry_hw.insert(0, "200.0")
        self.stiff_entry_hw.grid(row=6, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_tp = ctk.CTkLabel(in_frame, text="附连带板净厚度 tp (mm):")
        self.lbl_tp.grid(row=7, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_tp = ctk.CTkEntry(in_frame)
        self.stiff_entry_tp.insert(0, "12.0")
        self.stiff_entry_tp.grid(row=7, column=1, sticky="ew", padx=8, pady=5)

        # 端部固支形式与弯矩系数 (f_pl = 8 * (1 + ns/2))
        self.lbl_fixation = ctk.CTkLabel(in_frame, text="端部约束形式 (Fixation):", font=ctk.CTkFont(weight="bold"))
        self.lbl_fixation.grid(row=8, column=0, sticky="w", padx=8, pady=5)

        self.stiff_combo_fixation = ctk.CTkComboBox(
            in_frame,
            values=STIFF_FIXATION_OPTIONS,
            command=self._on_fixation_changed,
            width=280
        )
        self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[0])
        self.stiff_combo_fixation.grid(row=8, column=1, sticky="ew", padx=8, pady=5)

        # ns 与 f_pl 参数与联动公式容器
        self.ns_fpl_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        self.ns_fpl_frame.grid(row=9, column=0, columnspan=2, sticky="ew", padx=8, pady=3)
        self.ns_fpl_frame.columnconfigure(1, weight=1)
        self.ns_fpl_frame.columnconfigure(3, weight=1)

        self.lbl_ns = ctk.CTkLabel(self.ns_fpl_frame, text="端部系数 ns:")
        self.lbl_ns.grid(row=0, column=0, sticky="w", padx=(0, 4))
        self.stiff_entry_ns = ctk.CTkEntry(self.ns_fpl_frame, width=65)
        self.stiff_entry_ns.insert(0, "2.0")
        self.stiff_entry_ns.grid(row=0, column=1, sticky="w", padx=(0, 10))
        self.stiff_entry_ns.bind("<KeyRelease>", self._on_ns_entry_changed)

        self.lbl_fpl = ctk.CTkLabel(self.ns_fpl_frame, text="弯矩系数 f_pl:")
        self.lbl_fpl.grid(row=0, column=2, sticky="w", padx=(0, 4))
        self.stiff_entry_fpl = ctk.CTkEntry(self.ns_fpl_frame, width=65, state="readonly")
        self._set_fpl_display(16.0)
        self.stiff_entry_fpl.grid(row=0, column=3, sticky="w", padx=(0, 10))

        self.lbl_fpl_formula = ctk.CTkLabel(
            self.ns_fpl_frame,
            text="[公式: f_pl = 8·(1 + ns/2)]",
            font=ctk.CTkFont(size=12),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_fpl_formula.grid(row=0, column=4, sticky="w", padx=(2, 0))

        # 剪力系数 f_shr
        self.lbl_fshr = ctk.CTkLabel(in_frame, text="剪力系数 f_shr (规范默认 0.7):")
        self.lbl_fshr.grid(row=10, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_fshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_fshr.insert(0, "0.7")
        self.stiff_entry_fshr.grid(row=10, column=1, sticky="ew", padx=8, pady=5)

        # 腹板与带板夹角 phi_w (deg)
        self.lbl_phiw = ctk.CTkLabel(in_frame, text="腹板夹角 phi_w (deg):", font=ctk.CTkFont(weight="bold"))
        self.lbl_phiw.grid(row=11, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_phiw = ctk.CTkEntry(in_frame)
        self.stiff_entry_phiw.insert(0, "90.0")
        self.stiff_entry_phiw.grid(row=11, column=1, sticky="ew", padx=8, pady=5)

        # 实际构件尺寸 (供校核)
        self.lbl_twa = ctk.CTkLabel(in_frame, text="实际腹板净厚度 tw_act (mm):", font=ctk.CTkFont(weight="bold"))
        self.lbl_twa.grid(row=12, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_twa = ctk.CTkEntry(in_frame)
        self.stiff_entry_twa.insert(0, "9.0")
        self.stiff_entry_twa.grid(row=12, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="实际塑性模数 Z_act (cm³):", font=ctk.CTkFont(weight="bold")).grid(row=13, column=0, sticky="w", padx=8, pady=5)
        zact_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        zact_frame.grid(row=13, column=1, sticky="ew", padx=8, pady=5)
        zact_frame.columnconfigure(0, weight=1)

        self.stiff_entry_zact = ctk.CTkEntry(zact_frame, placeholder_text="选填(留空则由截面自动推导)")
        self.stiff_entry_zact.insert(0, "")
        self.stiff_entry_zact.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        btn_calc_z = ctk.CTkButton(
            zact_frame,
            text="⚡截面推导",
            width=78,
            font=ctk.CTkFont(size=12),
            command=self._on_click_derive_zact
        )
        btn_calc_z.grid(row=0, column=1, sticky="e")

        # 右侧结果卡片
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程 (Results)")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        self.stiff_badge = ctk.CTkLabel(
            out_frame, text="等待骨材校核...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.stiff_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        self.stiff_txt_res = ctk.CTkTextbox(out_frame, height=360, font=ctk.CTkFont(family="Consolas", size=13))
        self.stiff_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

        btn_copy = ctk.CTkButton(
            out_frame, text="📋 复制骨材校核结果", width=145, height=32, font=ctk.CTkFont(size=12),
            command=lambda: self._copy_to_clipboard(self.stiff_txt_res.get("1.0", tk.END))
        )
        btn_copy.grid(row=2, column=0, pady=8)

    def _set_fpl_display(self, val: float):
        """更新只读的 f_pl 显示框，确保 f_pl 由 ns 公式严格算得而非用户手输"""
        self.stiff_entry_fpl.configure(state="normal")
        self.stiff_entry_fpl.delete(0, tk.END)
        self.stiff_entry_fpl.insert(0, f"{val:.1f}" if val.is_integer() else f"{val:.2f}")
        self.stiff_entry_fpl.configure(state="readonly")

    def _on_fixation_changed(self, choice: Optional[str] = None):
        """当用户在下拉框中选择不同的端部约束形式时，自动联动更新 ns 并重新推导 f_pl"""
        sel = self.stiff_combo_fixation.get()
        if "ns=2" in sel:
            self.stiff_entry_ns.delete(0, tk.END)
            self.stiff_entry_ns.insert(0, "2.0")
            self._set_fpl_display(16.0)
        elif "ns=1" in sel:
            self.stiff_entry_ns.delete(0, tk.END)
            self.stiff_entry_ns.insert(0, "1.0")
            self._set_fpl_display(12.0)
        elif "ns=0" in sel:
            self.stiff_entry_ns.delete(0, tk.END)
            self.stiff_entry_ns.insert(0, "0.0")
            self._set_fpl_display(8.0)

    def _on_ns_entry_changed(self, event=None):
        """当用户在 ns 输入框中手动修改数值时，自动按规范公式 f_pl = 8 * (1 + ns / 2) 计算 f_pl"""
        try:
            val_str = self.stiff_entry_ns.get().strip()
            if not val_str:
                return
            ns_val = float(val_str)
            fpl_val = 8.0 * (1.0 + ns_val / 2.0)
            self._set_fpl_display(fpl_val)

            # 联动下拉框档位展示
            if ns_val == 2.0:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[0])
            elif ns_val == 1.0:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[1])
            elif ns_val == 0.0:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[2])
            else:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[3])
        except Exception:
            pass

    def _on_profile_type_changed(self, choice: str = None):
        """型材选择切换时，动态显隐面板尺寸 (bf, tf) 输入控件"""
        if self.stiff_type_var.get() == "stay":
            return
        sel = (choice or self.stiff_combo_profile.get()).lower()
        needs_flange = any(k in sel for k in ["t", "角钢", "angle"])
        if needs_flange:
            self.lbl_bf.grid(row=6, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_bf.grid(row=6, column=1, sticky="ew", padx=8, pady=5)
            self.lbl_tf.grid(row=7, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_tf.grid(row=7, column=1, sticky="ew", padx=8, pady=5)
            # 顺移下方控件行号保持整洁
            self.lbl_hw.grid(row=8, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_hw.grid(row=8, column=1, sticky="ew", padx=8, pady=5)
            self.lbl_tp.grid(row=9, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_tp.grid(row=9, column=1, sticky="ew", padx=8, pady=5)
        else:
            self.lbl_bf.grid_remove()
            self.stiff_entry_bf.grid_remove()
            self.lbl_tf.grid_remove()
            self.stiff_entry_tf.grid_remove()
            self.lbl_hw.grid(row=6, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_hw.grid(row=6, column=1, sticky="ew", padx=8, pady=5)
            self.lbl_tp.grid(row=7, column=0, sticky="w", padx=8, pady=5)
            self.stiff_entry_tp.grid(row=7, column=1, sticky="ew", padx=8, pady=5)

    def _toggle_stiff_fields(self):
        """在普通骨材与舷墙撑板之间切换时隐藏/恢复无关输入"""
        is_stay = (self.stiff_type_var.get() == "stay")
        if is_stay:
            self.lbl_lbdg.configure(text="撑板高度/跨距 l_st (m):")
            self.lbl_lshr.grid_remove()
            self.stiff_entry_lshr.grid_remove()
            self.lbl_dshr.grid_remove()
            self.stiff_entry_dshr.grid_remove()
            self.lbl_profile.grid_remove()
            self.stiff_combo_profile.grid_remove()
            self.lbl_bf.grid_remove()
            self.stiff_entry_bf.grid_remove()
            self.lbl_tf.grid_remove()
            self.stiff_entry_tf.grid_remove()
            self.lbl_hw.grid_remove()
            self.stiff_entry_hw.grid_remove()
            self.lbl_tp.grid_remove()
            self.stiff_entry_tp.grid_remove()
            self.lbl_fixation.grid_remove()
            self.stiff_combo_fixation.grid_remove()
            self.ns_fpl_frame.grid_remove()
            self.lbl_fshr.grid_remove()
            self.stiff_entry_fshr.grid_remove()
            self.lbl_phiw.grid_remove()
            self.stiff_entry_phiw.grid_remove()
            self.lbl_twa.grid_remove()
            self.stiff_entry_twa.grid_remove()
        else:
            self.lbl_lbdg.configure(text="有效弯曲跨长 l_bdg (m):")
            self.lbl_lshr.grid()
            self.stiff_entry_lshr.grid()
            self.lbl_dshr.grid()
            self.stiff_entry_dshr.grid()
            self.lbl_profile.grid()
            self.stiff_combo_profile.grid()
            self._on_profile_type_changed()
            self.lbl_fixation.grid()
            self.stiff_combo_fixation.grid()
            self.ns_fpl_frame.grid()
            self.lbl_fshr.grid()
            self.stiff_entry_fshr.grid()
            self.lbl_phiw.grid()
            self.stiff_entry_phiw.grid()
            self.lbl_twa.grid()
            self.stiff_entry_twa.grid()

    def _on_click_derive_zact(self):
        """根据当前填入的截面几何参数与型材类型，按 DNV Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5] 计算 Z_pl 并填入输入框"""
        try:
            hw = float(self.stiff_entry_hw.get())
            tp = float(self.stiff_entry_tp.get())
            l_bdg = float(self.stiff_entry_lbdg.get())
            twa_str = self.stiff_entry_twa.get().strip()
            tw = float(twa_str) if twa_str else 9.0
            phiw_str = self.stiff_entry_phiw.get().strip()
            phiw = float(phiw_str) if phiw_str else 90.0
            sel_prof = self.stiff_combo_profile.get().strip()
            sel_lower = sel_prof.lower()

            bf_val = None
            tf_val = None
            if "球扁" in sel_prof or "bulb" in sel_lower or "hp" in sel_lower:
                p_type = "bulb"
            elif "扁钢" in sel_prof or "flat" in sel_lower:
                p_type = "flat_bar"
            elif "t型" in sel_prof or "welded t" in sel_lower or "t-bar" in sel_lower or sel_lower == "t":
                p_type = "T"
                bf_val = float(self.stiff_entry_bf.get()) if self.stiff_entry_bf.get().strip() else 100.0
                tf_val = float(self.stiff_entry_tf.get()) if self.stiff_entry_tf.get().strip() else 10.0
            elif "角钢" in sel_prof or "angle" in sel_lower or "/l" in sel_lower or sel_lower == "l":
                p_type = "angle"
                bf_val = float(self.stiff_entry_bf.get()) if self.stiff_entry_bf.get().strip() else 100.0
                tf_val = float(self.stiff_entry_tf.get()) if self.stiff_entry_tf.get().strip() else 10.0
            else:
                p_type = "bulb"

            z_val, _ = calculate_effective_plastic_section_modulus(
                h_w=hw, t_w=tw, t_p=tp, l_bdg=l_bdg, profile_type=p_type,
                b_f=bf_val, t_f=tf_val, phi_w_deg=phiw
            )
            self.stiff_entry_zact.delete(0, tk.END)
            self.stiff_entry_zact.insert(0, f"{z_val:.2f}")
        except Exception:
            pass

    def _calc_stiffener(self):
        try:
            p_fb = float(self.entry_p_fb.get())
            reh = float(self.entry_reh.get())
            s = float(self.stiff_entry_s.get())
            is_stay = (self.stiff_type_var.get() == "stay")

            zact_str = self.stiff_entry_zact.get().strip()
            zact = float(zact_str) if zact_str else None

            if is_stay:
                l_st = float(self.stiff_entry_lbdg.get())
                res = calculate_bulwark_stay_scantling(P_FB=p_fb, s=s, l_st=l_st, R_eH=reh, Z_act=zact)
            else:
                l_bdg = float(self.stiff_entry_lbdg.get())
                l_shr = float(self.stiff_entry_lshr.get())
                d_shr = float(self.stiff_entry_dshr.get())
                h_w = float(self.stiff_entry_hw.get())
                t_p = float(self.stiff_entry_tp.get())
                n_s = float(self.stiff_entry_ns.get())
                f_pl_str = self.stiff_entry_fpl.get().strip()
                f_pl = float(f_pl_str) if f_pl_str else (8.0 * (1.0 + n_s / 2.0))
                f_shr = float(self.stiff_entry_fshr.get())
                twa_str = self.stiff_entry_twa.get().strip()
                twa = float(twa_str) if twa_str else None
                phiw_str = self.stiff_entry_phiw.get().strip()
                phiw = float(phiw_str) if phiw_str else 90.0

                sel_prof = self.stiff_combo_profile.get().strip()
                sel_lower = sel_prof.lower()
                bf_val = None
                tf_val = None
                if "球扁" in sel_prof or "bulb" in sel_lower or "hp" in sel_lower:
                    p_type = "bulb"
                elif "扁钢" in sel_prof or "flat" in sel_lower:
                    p_type = "flat_bar"
                elif "t型" in sel_prof or "welded t" in sel_lower or "t-bar" in sel_lower or sel_lower == "t":
                    p_type = "T"
                    bf_val = float(self.stiff_entry_bf.get()) if self.stiff_entry_bf.get().strip() else 100.0
                    tf_val = float(self.stiff_entry_tf.get()) if self.stiff_entry_tf.get().strip() else 10.0
                elif "角钢" in sel_prof or "angle" in sel_lower or "/l" in sel_lower or sel_lower == "l":
                    p_type = "angle"
                    bf_val = float(self.stiff_entry_bf.get()) if self.stiff_entry_bf.get().strip() else 100.0
                    tf_val = float(self.stiff_entry_tf.get()) if self.stiff_entry_tf.get().strip() else 10.0
                else:
                    p_type = "bulb"

                res = calculate_stiffener_scantling(
                    P_FB=p_fb, s=s, l_bdg=l_bdg, l_shr=l_shr,
                    d_shr=d_shr, h_w=h_w, t_p=t_p, R_eH=reh,
                    f_pl=f_pl, f_shr=f_shr, n_s=n_s, t_wa=twa, Z_pl_act=zact,
                    profile_type=p_type, b_f=bf_val, t_f=tf_val, phi_w_deg=phiw
                )

                # 若用户原先未填写 Z_act，则在输入框中呈现自动推导的实际模数
                if zact is None and res.Z_act is not None:
                    self.stiff_entry_zact.delete(0, tk.END)
                    self.stiff_entry_zact.insert(0, f"{res.Z_act:.2f}")

            self.last_stiff_res = res

            # 更新徽章
            if res.is_stay:
                if res.Z_compliant is True:
                    self.stiff_badge.configure(text=f"✅ 撑板模数合格 - 裕量比: {res.ratio_Z:.2f}", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
                elif res.Z_compliant is False:
                    self.stiff_badge.configure(text=f"❌ 撑板模数不足 - 裕量比: {res.ratio_Z:.2f}", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
                else:
                    self.stiff_badge.configure(text=f"ℹ️ 要求模数 Z={res.Z_stay_req:.1f} cm³", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")
            else:
                all_ok = (res.t_w_compliant is not False) and (res.Z_compliant is not False)
                if res.t_w_compliant is True and res.Z_compliant is True:
                    self.stiff_badge.configure(text=f"✅ 骨材厚度与模数全合格 (PASS)", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
                elif res.t_w_compliant is False or res.Z_compliant is False:
                    self.stiff_badge.configure(text=f"❌ 骨材存在不合格项 (FAIL)", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
                else:
                    self.stiff_badge.configure(text=f"ℹ️ tw={res.t_w_req:.2f}mm, Zpl={res.Z_pl_req:.1f}cm³", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            # 编写报告
            if res.is_stay:
                report = (
                    f"═══════════════════════════════════════════════════════════════\n"
                    f" 舷墙撑板 (Bulwark Stay) 剖面模数校核报告\n"
                    f"═══════════════════════════════════════════════════════════════\n"
                    f"基础冲击压力 P_FB: {res.P_FB:.2f} kN/m²\n"
                    f"设计抨击压力 P_st: {res.P_st:.2f} kN/m² (0.5 · P_FB)\n"
                    f"撑板间距 s       : {res.s:.2f} m\n"
                    f"撑板高度/跨距 lst: {res.l_bdg:.2f} m\n"
                    f"材料屈服极限 ReH : {res.R_eH:.1f} N/mm²\n"
                    f"───────────────────────────────────────────────────────────────\n"
                    f"【要求剖面模数】\n"
                    f"• 根部要求模数 Z_req = (1000·P_st·s·lst²) / (6·ReH) = {res.Z_stay_req:.2f} cm³\n"
                )
                if res.Z_act is not None:
                    report += (
                        f"• 实际提供模数 Z_act : {res.Z_act:.2f} cm³\n"
                        f"• 裕量比 (Z_act/req) : {res.ratio_Z:.3f}\n"
                        f"• 校核评定           : {'✅ 合格 (PASS)' if res.Z_compliant else '❌ 不合格 (FAIL)'}\n"
                    )
            else:
                fixation_desc = self.stiff_combo_fixation.get().split("[")[0].strip()
                report = (
                    f"═══════════════════════════════════════════════════════════════\n"
                    f" 普通外板骨材 (Shell Stiffener) 尺寸与塑性模数报告\n"
                    f"═══════════════════════════════════════════════════════════════\n"
                    f"基础冲击压力 P_FB: {res.P_FB:.2f} kN/m²\n"
                    f"骨材设计载荷 P_st: {res.P_st:.2f} kN/m² (0.5 · P_FB)\n"
                    f"骨材间距 s: {res.s:.2f} m, 弯曲跨长 l_bdg: {res.l_bdg:.2f} m, 剪切跨长 l_shr: {res.l_shr:.2f} m\n"
                    f"剪切屈服极限 tau_eH: {res.tau_eH:.2f} N/mm² (ReH / √3)\n"
                    f"剪切高度 d_shr: {getattr(res, 'd_shr', 0.0):.1f} mm, 腹板高 hw: {getattr(res, 'h_w', 0.0):.1f} mm, 带板厚 tp: {getattr(res, 't_p', 0.0):.1f} mm\n"
                    f"───────────────────────────────────────────────────────────────\n"
                    f"【端部约束形式与系数计算 (Ch.1 Sec.1)】\n"
                    f"• 支撑条件: {fixation_desc}\n"
                    f"• 端部固支系数 ns: {res.n_s:.1f}\n"
                    f"• 塑性弯矩系数: f_pl = 8 · (1 + ns / 2) = 8 · (1 + {res.n_s:.1f}/2) = {res.f_pl:.1f}\n"
                    f"• 剪力分布系数 f_shr: {res.f_shr:.2f}\n"
                    f"───────────────────────────────────────────────────────────────\n"
                    f"【腹板厚度校核】\n"
                    f"• 腹板最小净厚度要求 tw_req: {res.t_w_req:.3f} mm\n"
                )
                if res.t_w_act is not None:
                    report += (
                        f"• 实际腹板净厚度 tw_act    : {res.t_w_act:.2f} mm\n"
                        f"• 腹板厚度裕量比           : {res.ratio_tw:.3f} ({'✅合格' if res.t_w_compliant else '❌不合格'})\n"
                    )
                report += (
                    f"───────────────────────────────────────────────────────────────\n"
                    f"【塑性剖面模数校核 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])】\n"
                    f"• 弯矩项贡献 Z_pl_bend     : {res.Z_pl_bend:.2f} cm³\n"
                    f"• 剪力折减附加项 Z_shear   : {res.Z_pl_shear_add:.2f} cm³\n"
                    f"• 要求塑性模数总计 Z_pl_req: {res.Z_pl_req:.2f} cm³\n"
                )
                if res.profile_type:
                    angle_desc = "正交/大角度 >=75° 采用标准公式" if res.phi_w_deg >= 75.0 else "倾斜夹角 <75° 采用倾斜与偏心折减公式"
                    report += (
                        f"• 选定型材规格类型         : {res.profile_type}\n"
                        f"• 腹板夹角 phi_w           : {res.phi_w_deg:.1f}° ({angle_desc})\n"
                    )
                    if "bulb" in res.profile_type.lower() or "hp" in res.profile_type.lower():
                        report += f"  - [1.4.1]等效角钢映射    : hw'={res.h_w_eq:.1f} mm, bf={res.b_f_eq:.1f} mm, tf={res.t_f_eq:.1f} mm\n"
                    report += (
                        f"  - 侧扭屈曲折减系数       : beta={res.beta:.4f}, gamma={res.gamma:.4f}\n"
                        f"  - 截面有效净塑性模数 Z_pl: {res.Z_pl_calc:.2f} cm³\n"
                    )
                if res.Z_act is not None:
                    report += (
                        f"• 实际采用模数 Z_pl_act    : {res.Z_act:.2f} cm³\n"
                        f"• 模数裕量比               : {res.ratio_Z:.3f} ({'✅合格' if res.Z_compliant else '❌不合格'})\n"
                    )
            report += f"═══════════════════════════════════════════════════════════════\n"

            self.stiff_txt_res.delete("1.0", tk.END)
            self.stiff_txt_res.insert("1.0", report)

        except Exception as err:
            self.stiff_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.stiff_txt_res.delete("1.0", tk.END)
            self.stiff_txt_res.insert("1.0", f"⚠️ 骨材计算异常: {err}")

    # ------------------------------------------------------------------------
    # Tab 3: 主要支撑构件 PSM 与局部屈曲 (PSM & Buckling)
    # ------------------------------------------------------------------------
    def _build_tab_psm(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1080)

        # 左侧输入卡片
        in_frame = ctk.CTkScrollableFrame(h_scroll, width=520, corner_radius=8, label_text="主要支撑构件 PSM 参数输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 1. 跨距与间距 S
        ctk.CTkLabel(in_frame, text="PSM 跨长 l_bdg (m):").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lbdg = ctk.CTkEntry(in_frame)
        self.psm_entry_lbdg.insert(0, "3.6")
        self.psm_entry_lbdg.grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(in_frame, text="剪切跨长 l_shr (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lshr = ctk.CTkEntry(in_frame)
        self.psm_entry_lshr.insert(0, "3.2")
        self.psm_entry_lshr.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 相邻跨距 l1, l2 -> S
        s_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        s_box.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        s_box.columnconfigure(1, weight=1)
        s_box.columnconfigure(3, weight=1)

        ctk.CTkLabel(s_box, text="相邻跨距 l1 (m):").grid(row=0, column=0, sticky="w")
        self.psm_entry_l1 = ctk.CTkEntry(s_box, width=70)
        self.psm_entry_l1.insert(0, "2.4")
        self.psm_entry_l1.grid(row=0, column=1, sticky="ew", padx=(4, 10))

        ctk.CTkLabel(s_box, text="l2 (m):").grid(row=0, column=2, sticky="w")
        self.psm_entry_l2 = ctk.CTkEntry(s_box, width=70)
        self.psm_entry_l2.insert(0, "2.4")
        self.psm_entry_l2.grid(row=0, column=3, sticky="ew", padx=4)

        btn_fig3 = ctk.CTkButton(
            s_box, text="❓ 图3定义", width=75, height=24,
            command=lambda: RuleAssetHelpDialog(
                self, "fig3_psm_spacing.png", "Figure 3 构件间距 S 定义",
                "支撑构件间距 S 定义为两个相邻构件跨度的一半之和: S = (l1 + l2) / 2。"
            )
        )
        btn_fig3.grid(row=0, column=4, padx=(8, 0))

        # 腹板未加强板格宽度 b (mm)
        ctk.CTkLabel(in_frame, text="腹板未加强宽度 b (mm):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_bpanel = ctk.CTkEntry(in_frame)
        self.psm_entry_bpanel.insert(0, "800.0")
        self.psm_entry_bpanel.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        # 4. 弯矩分布系数 f_bdg (≥10) 与规范图说明
        ctk.CTkLabel(in_frame, text="弯矩分布系数 f_bdg (≥10):").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        fbdg_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        fbdg_box.grid(row=4, column=1, sticky="ew", padx=8, pady=4)
        fbdg_box.columnconfigure(0, weight=1)

        self.psm_entry_fbdg = ctk.CTkEntry(fbdg_box)
        self.psm_entry_fbdg.insert(0, "12.0")
        self.psm_entry_fbdg.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        btn_tab1 = ctk.CTkButton(
            fbdg_box, text="❓ 查看Table 1规范图及说明", width=180, height=28,
            command=self._show_table1_dialog
        )
        btn_tab1.grid(row=0, column=1, sticky="e")

        # 5. 剪力分布系数 f_shr (基准0.7)
        ctk.CTkLabel(in_frame, text="剪力分布系数 f_shr (基准0.7):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        fshr_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        fshr_box.grid(row=5, column=1, sticky="ew", padx=8, pady=4)
        fshr_box.columnconfigure(0, weight=1)

        self.psm_entry_fshr = ctk.CTkEntry(fshr_box)
        self.psm_entry_fshr.insert(0, "0.7")
        self.psm_entry_fshr.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkLabel(
            fshr_box, text="(规范基准建议取 0.7)",
            font=ctk.CTkFont(size=11), text_color=("#64748b", "#94a3b8")
        ).grid(row=0, column=1, sticky="w")

        # 6. 实际构件截面参数 (供校核)
        # 6. 实际构件截面参数 (供应力与剪切面积校核)
        sec_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        sec_box.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        sec_box.columnconfigure(1, weight=1)

        ctk.CTkLabel(sec_box, text="【实际构件尺寸 - 供应力与厚度校核】", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=4)

        ctk.CTkLabel(sec_box, text="实际净剖面模数 Z_off (cm³):").grid(row=1, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_zoff = ctk.CTkEntry(sec_box)
        self.psm_entry_zoff.insert(0, "2200.0")
        self.psm_entry_zoff.grid(row=1, column=1, sticky="ew", padx=6, pady=3)

        # 构件截面尺寸: hw (mm), tw (mm), tf (mm), tp (mm)
        dim_frame = ctk.CTkFrame(sec_box, fg_color="transparent")
        dim_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=3)
        dim_frame.columnconfigure(1, weight=1)
        dim_frame.columnconfigure(3, weight=1)
        dim_frame.columnconfigure(5, weight=1)
        dim_frame.columnconfigure(7, weight=1)

        ctk.CTkLabel(dim_frame, text="hw:").grid(row=0, column=0, sticky="w")
        self.psm_entry_hw = ctk.CTkEntry(dim_frame, width=55)
        self.psm_entry_hw.insert(0, "100.0")
        self.psm_entry_hw.grid(row=0, column=1, sticky="ew", padx=(2, 6))
        self.psm_entry_hw.bind("<KeyRelease>", self._on_psm_dims_changed)

        ctk.CTkLabel(dim_frame, text="tw:").grid(row=0, column=2, sticky="w")
        self.psm_entry_twact = ctk.CTkEntry(dim_frame, width=55)
        self.psm_entry_twact.insert(0, "12.0")
        self.psm_entry_twact.grid(row=0, column=3, sticky="ew", padx=(2, 6))
        self.psm_entry_twact.bind("<KeyRelease>", self._on_psm_dims_changed)

        ctk.CTkLabel(dim_frame, text="tf:").grid(row=0, column=4, sticky="w")
        self.psm_entry_tf = ctk.CTkEntry(dim_frame, width=55)
        self.psm_entry_tf.insert(0, "15.0")
        self.psm_entry_tf.grid(row=0, column=5, sticky="ew", padx=(2, 6))
        self.psm_entry_tf.bind("<KeyRelease>", self._on_psm_dims_changed)

        ctk.CTkLabel(dim_frame, text="tp:").grid(row=0, column=6, sticky="w")
        self.psm_entry_tp = ctk.CTkEntry(dim_frame, width=55)
        self.psm_entry_tp.insert(0, "16.0")
        self.psm_entry_tp.grid(row=0, column=7, sticky="ew", padx=(2, 0))
        self.psm_entry_tp.bind("<KeyRelease>", self._on_psm_dims_changed)

        # 剪切面积: 基准 Ashr-0 与有效 Ashr_off
        ashr_frame = ctk.CTkFrame(sec_box, fg_color="transparent")
        ashr_frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=6, pady=3)
        ashr_frame.columnconfigure(1, weight=1)
        ashr_frame.columnconfigure(3, weight=1)

        ctk.CTkLabel(ashr_frame, text="基准 Ashr-0 (cm²):").grid(row=0, column=0, sticky="w")
        self.psm_entry_ashr0 = ctk.CTkEntry(ashr_frame, width=65, state="readonly")
        self.psm_entry_ashr0.grid(row=0, column=1, sticky="ew", padx=(2, 6))

        ctk.CTkLabel(ashr_frame, text="有效 Ashr_off (cm²):").grid(row=0, column=2, sticky="w")
        self.psm_entry_ashr_off = ctk.CTkEntry(ashr_frame, width=65)
        self.psm_entry_ashr_off.insert(0, "123.72")
        self.psm_entry_ashr_off.grid(row=0, column=3, sticky="ew", padx=(2, 0))

        # 规范公式说明与图18/Sec 7说明按钮
        foot_frame = ctk.CTkFrame(sec_box, fg_color="transparent")
        foot_frame.grid(row=4, column=0, columnspan=2, sticky="ew", padx=6, pady=(1, 4))
        foot_frame.columnconfigure(0, weight=1)

        self.lbl_ashr_formula = ctk.CTkLabel(
            foot_frame,
            text="[规范: Ashr-0 = (hw + tf + tp)·tw·10⁻² | φw<75°时 Ashr-off = Ashr-0·sinφw (注:ESP船取净厚度)]",
            font=ctk.CTkFont(size=12),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_ashr_formula.grid(row=0, column=0, sticky="w")

        btn_sec7 = ctk.CTkButton(
            foot_frame, text="❓ Sec 7/图18说明", width=120, height=24, font=ctk.CTkFont(size=12),
            command=self._show_sec7_dialog
        )
        btn_sec7.grid(row=0, column=1, sticky="e", padx=(4, 0))
        self._set_ashr0_display(123.72)

        # 7. 腹板局部屈曲应力参数 (Buckling)
        buckle_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        buckle_box.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        buckle_box.columnconfigure(1, weight=1)

        b_title_frame = ctk.CTkFrame(buckle_box, fg_color="transparent")
        b_title_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        ctk.CTkLabel(b_title_frame, text="【腹板板格局部屈曲应力参数 (Sec.3.3.4)】", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        
        btn_fig5 = ctk.CTkButton(
            b_title_frame, text="❓ 图5说明", width=75, height=24, font=ctk.CTkFont(size=12),
            command=lambda: RuleAssetHelpDialog(
                self, "fig5_deck_bhd.png", "Figure 5 甲板/横舱壁支撑与开孔定义",
                "h 为构件全高，hp 为骨材穿过处的开孔/折减高度。折减系数 fp = (h - hp) / h。\n"
                "φs 为舷侧外板与水平面的夹角 (外倾角)。"
            )
        )
        btn_fig5.pack(side="right", padx=2)

        btn_fig18 = ctk.CTkButton(
            b_title_frame, text="❓ 图18说明", width=75, height=24, font=ctk.CTkFont(size=12),
            command=self._show_sec7_dialog
        )
        btn_fig18.pack(side="right", padx=2)

        # h 与 hp
        ctk.CTkLabel(buckle_box, text="强构件全高 h (mm) / 开孔 hp (mm):").grid(row=1, column=0, sticky="w", padx=6, pady=3)
        h_sub = ctk.CTkFrame(buckle_box, fg_color="transparent")
        h_sub.grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        self.psm_entry_h = ctk.CTkEntry(h_sub, width=70)
        self.psm_entry_h.insert(0, "100.0")
        self.psm_entry_h.pack(side="left", padx=(0, 6))
        self.psm_entry_hp = ctk.CTkEntry(h_sub, width=70)
        self.psm_entry_hp.insert(0, "0.0")
        self.psm_entry_hp.pack(side="left")

        # 角度 φs 与 φw
        ctk.CTkLabel(buckle_box, text="外板外倾角 φs (deg) / 夹角 φw (deg):").grid(row=2, column=0, sticky="w", padx=6, pady=3)
        ang_sub = ctk.CTkFrame(buckle_box, fg_color="transparent")
        ang_sub.grid(row=2, column=1, sticky="ew", padx=6, pady=3)
        self.psm_entry_phis = ctk.CTkEntry(ang_sub, width=70)
        self.psm_entry_phis.insert(0, "45.0")
        self.psm_entry_phis.pack(side="left", padx=(0, 6))
        self.psm_entry_phiw = ctk.CTkEntry(ang_sub, width=70)
        self.psm_entry_phiw.insert(0, "90.0")
        self.psm_entry_phiw.pack(side="left")
        self.psm_entry_phiw.bind("<KeyRelease>", self._on_psm_dims_changed)

        # 骨材间距 Sb (m)
        ctk.CTkLabel(buckle_box, text="外板载荷宽度 Sb (m):").grid(row=3, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_sb = ctk.CTkEntry(buckle_box)
        self.psm_entry_sb.insert(0, "0.6")
        self.psm_entry_sb.grid(row=3, column=1, sticky="ew", padx=6, pady=3)

        # 板格长边 a (mm) 与 短边 b (mm)
        ctk.CTkLabel(buckle_box, text="板格长边 a (mm) / 短边 b (mm):").grid(row=4, column=0, sticky="w", padx=6, pady=3)
        pan_sub = ctk.CTkFrame(buckle_box, fg_color="transparent")
        pan_sub.grid(row=4, column=1, sticky="ew", padx=6, pady=3)
        self.psm_entry_pan_a = ctk.CTkEntry(pan_sub, width=70)
        self.psm_entry_pan_a.insert(0, "1200.0")
        self.psm_entry_pan_a.pack(side="left", padx=(0, 6))
        self.psm_entry_pan_b = ctk.CTkEntry(pan_sub, width=70)
        self.psm_entry_pan_b.insert(0, "800.0")
        self.psm_entry_pan_b.pack(side="left")

        # 加强筋截面 Ans_x, Ans_y (mm^2)
        ctk.CTkLabel(buckle_box, text="防屈曲筋面积 Ans_x / Ans_y (mm²):").grid(row=5, column=0, sticky="w", padx=6, pady=3)
        ans_sub = ctk.CTkFrame(buckle_box, fg_color="transparent")
        ans_sub.grid(row=5, column=1, sticky="ew", padx=6, pady=3)
        self.psm_entry_ansx = ctk.CTkEntry(ans_sub, width=70)
        self.psm_entry_ansx.insert(0, "0.0")
        self.psm_entry_ansx.pack(side="left", padx=(0, 6))
        self.psm_entry_ansy = ctk.CTkEntry(ans_sub, width=70)
        self.psm_entry_ansy.insert(0, "0.0")
        self.psm_entry_ansy.pack(side="left")

        # 右侧结果卡片
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        self.psm_badge = ctk.CTkLabel(
            out_frame, text="等待 PSM 校核...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.psm_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        self.psm_txt_res = ctk.CTkTextbox(out_frame, height=400, font=ctk.CTkFont(family="Consolas", size=13))
        self.psm_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

        btn_copy = ctk.CTkButton(
            out_frame, text="📋 复制 PSM 校核结果", width=145, height=32, font=ctk.CTkFont(size=12),
            command=lambda: self._copy_to_clipboard(self.psm_txt_res.get("1.0", tk.END))
        )
    def _set_ashr0_display(self, val: float):
        """更新只读的 Ashr-0 基础剪切面积显示"""
        self.psm_entry_ashr0.configure(state="normal")
        self.psm_entry_ashr0.delete(0, tk.END)
        self.psm_entry_ashr0.insert(0, f"{val:.2f}")
        self.psm_entry_ashr0.configure(state="readonly")

    def _on_psm_dims_changed(self, event=None):
        """根据构件几何尺寸自动按规范 DNV Ch.3 Sec.7 [1.4.6] 计算 Ashr-0 并联动推导 Ashr_off"""
        try:
            hw_str = self.psm_entry_hw.get().strip()
            tw_str = self.psm_entry_twact.get().strip()
            tf_str = self.psm_entry_tf.get().strip()
            tp_str = self.psm_entry_tp.get().strip()
            if not (hw_str and tw_str and tf_str and tp_str):
                return
            hw = float(hw_str)
            tw = float(tw_str)
            tf = float(tf_str)
            tp = float(tp_str)

            # Ashr-0 = (hw + tf + tp) * tw * 10^-2 (cm^2)
            ashr0 = (hw + tf + tp) * tw * 0.01
            self._set_ashr0_display(ashr0)

            # 与屈曲模块中的全高 h 保持同步
            if hasattr(self, "psm_entry_h"):
                cur_h = self.psm_entry_h.get().strip()
                if cur_h != hw_str:
                    self.psm_entry_h.delete(0, tk.END)
                    self.psm_entry_h.insert(0, hw_str)

            # 考虑夹角 φw: 当 φw < 75° 时乘以 sin(φw)，否则等于 Ashr-0
            phiw = 90.0
            if hasattr(self, "psm_entry_phiw"):
                phiw_str = self.psm_entry_phiw.get().strip()
                if phiw_str:
                    phiw = float(phiw_str)
            if phiw < 75.0:
                ashr_off = ashr0 * math.sin(math.radians(phiw))
            else:
                ashr_off = ashr0

            self.psm_entry_ashr_off.delete(0, tk.END)
            self.psm_entry_ashr_off.insert(0, f"{ashr_off:.2f}")
        except Exception:
            pass

    def _on_psm_table1_changed(self, choice: Optional[str] = None):
        """当用户在 Table 1 下拉框中选择不同载荷与边界模型时，自动填入推荐的 f_bdg"""
        if not hasattr(self, "psm_combo_table1"):
            return
        sel = self.psm_combo_table1.get()
        mapping = {
            "模型 A: 均布载荷 - 两端固定 [支撑端 1/3": "12.0",
            "模型 A: 均布载荷 - 两端固定 [跨中区 2": "24.0",
            "模型 B: 均布载荷 - 左简右固 [简支端 1": "10.0",
            "模型 B: 均布载荷 - 左简右固 [跨中区 2": "14.2",
            "模型 B: 均布载荷 - 左简右固 [固定端 3": "10.0",
            "模型 C: 均布载荷 - 两端简支 [跨中区 2": "10.0",
            "模型 C: 均布载荷 - 两端简支 [简支端 1/3": "10.0",
            "模型 D: 三角载荷 - 两端固定 [弱载端 1": "12.0",
            "模型 D: 三角载荷 - 两端固定 [跨中区 2": "23.3",
            "模型 D: 三角载荷 - 两端固定 [强载端 3": "10.0",
            "模型 E: 三角载荷 - 左简右固 [简支端 1": "10.0",
            "模型 E: 三角载荷 - 左简右固 [跨中区 2": "16.8",
            "模型 E: 三角载荷 - 左简右固 [固定端 3": "10.0",
            "模型 F: 均布载荷 - 悬臂构件 [固定端 3": "10.0",
        }
        for prefix, fbdg_val in mapping.items():
            if prefix in sel:
                self.psm_entry_fbdg.delete(0, tk.END)
                self.psm_entry_fbdg.insert(0, fbdg_val)
                break

    def _show_table1_dialog(self):
        """展示 DNV-Part3-Chp3-Sec6 Table 1 完整单张拼接规范图及详细附注解释"""
        desc = (
            "【DNV 规范 DNV-Part3-Chp3-Sec6 Table 1 弯矩与剪力分布系数 及 艏部冲击校核应用规则】\n"
            "1. ★ 剪力分布系数 f_shr 规范固定值与自定义说明 (出处: Ch.1 Sec.1 PSM Scantlings):\n"
            "   • 在 DNV 规范艏部冲击强支撑构件 (PSM) 剪切面积与腹板剪应力校核中，规范明确规定基准剪力系数固定取为:\n"
            "     f_shr = 0.7  (shear force distribution factor taken as: f_shr = 0.7)；\n"
            "   • 本程序界面中 f_shr 默认预设为 0.7，同时开放允许用户根据具体工程模型或特殊受力工况自由自定义输入。\n"
            "2. ★ 弯矩分布系数 f_bdg 查表应用准则 (由用户根据下表自行选取或填入):\n"
            "   • 支撑端弯矩系数 f_bdg1 / f_bdg3 (距端部 0.2·l_bdg 范围内): 规范强制上限不得大于 12.0 (如模型 D 查表15.0强制取12.0)；\n"
            "   • 跨中区域弯矩系数 f_bdg2: 取 f_bdg = 24.0，或取表格中较小值 (如模型 B 取 14.2，模型 C 取 8.0 等)；\n"
            "   • ⚠️ 艏部冲击专门规定: f_bdg 强制下限要求不得小于 10.0！若表格查得值小于 10.0，计算时系统将自动以 10.0 计入。\n"
            "3. 规范完整表内容架构 (已拼接为单张完整连续长图，向下平滑滚动即可查阅全图):\n"
            "   • 上部: 模型 A (两端固支)、模型 B (左简右固)、模型 C (两端简支)、模型 D (三角两端固支)；\n"
            "   • 下部: 模型 E (三角左简右固)、模型 F (悬臂梁) 以及 Note 1、Note 2、Note 3 全套应用附注说明。"
        )
        RuleAssetHelpDialog(
            self,
            asset_filename="table1_fbdg.png",
            title="DNV 规范 Table 1 弯矩与剪力分布系数规范图 (完整拼接图)",
            desc_text=desc
        )

    def _show_sec7_dialog(self):
        """展示 DNV Ch.3 Sec.7 [1.4.6] 强构件有效截面性质计算规则及 Figure 18 腹板倾角说明 (拼接长图)"""
        desc = (
            "【DNV 规范 Ch.3 Sec.7 [1.4.6] 强构件截面性质计算准则 & Figure 18 腹板倾角说明】\n\n"
            "1. ★ Ashr-0 与 Ashr-off 的关系 (两者本质为同一构件剪切面积，仅倾斜时有角度折减):\n"
            "   • Ashr-0: 假定强构件垂直于附连板时的基准剪切面积 (cm²):\n"
            "       Ashr-0 = (h_w + t_f + t_p) · t_w · 10⁻²\n"
            "   • Ashr-off: 计入腹板倾斜角 φ_w 后的实际有效剪切面积 (cm²):\n"
            "       - 当 75° ≤ φ_w ≤ 90° 时:  Ashr-off = Ashr-0 (无角度折减)\n"
            "       - 当 φ_w < 75° 时:        Ashr-off = Ashr-0 · sin(φ_w)\n"
            "   • 剖面模数同理: 当 φ_w < 75° 时 Z = Z_0 · sin(φ_w)；当 75° ≤ φ_w ≤ 90° 时 Z = Z_0。\n\n"
            "2. ⚠️ 极其重要提醒: 各构件尺寸参数默认为总厚度，但【切要注意船级符号 ESP】:\n"
            "   • 规范在 1.4.6 中明确规定各参数项 (h_w, t_w, t_f, t_p, Z_0) 的厚度定义区分两类船舶:\n"
            "     ① 普通船舶 (Other ships):\n"
            "        - 各参数项采用总厚度 / 毛厚度 (Gross thickness: t_w-gr, t_f-gr, t_p-gr, Z_perp-gr)；\n"
            "     ② 带有船级附加标志【ESP】的船舶 (Enhanced Survey Programme，如油船、散货船、化学品船等):\n"
            "        - 规范强制要求必须采用扣除半腐蚀裕量 (0.5·tc) 后的净厚度 (Net thickness: t_w-n50, t_f-n50, t_p-n50, Z_perp-n50)！\n"
            "   • 本程序各参数输入框默认按工程总厚度 (Gross) 填写。如果您的船舶带有【ESP】船级符号，计算前请务必确认输入的是扣除半腐蚀裕量后的净厚度！\n\n"
            "3. 腹板倾角 φ_w 示意 (详见下方拼接图中 Figure 18):\n"
            "   • φ_w 为强构件腹板与附连外板之间的实际夹角 (°)，通常直立构件为 90°。"
        )
        RuleAssetHelpDialog(
            self,
            asset_filename="fig18_phi_w.png",
            title="DNV 规范 Sec 7 [1.4.6] 强构件截面性质 & Figure 18 倾角 (完整拼接图)",
            desc_text=desc
        )

    def _calc_psm(self):
        try:
            p_fb = float(self.entry_p_fb.get())
            reh = float(self.entry_reh.get())
            l_bdg = float(self.psm_entry_lbdg.get())
            l_shr = float(self.psm_entry_lshr.get())
            l1 = float(self.psm_entry_l1.get())
            l2 = float(self.psm_entry_l2.get())
            b_pan = float(self.psm_entry_bpanel.get())
            f_bdg = float(self.psm_entry_fbdg.get())
            f_shr = float(self.psm_entry_fshr.get())

            zoff_str = self.psm_entry_zoff.get().strip()
            zoff = float(zoff_str) if zoff_str else None

            ashr_str = self.psm_entry_ashr_off.get().strip()
            ashr = float(ashr_str) if ashr_str else None

            tw_act_str = self.psm_entry_twact.get().strip()
            tw_act = float(tw_act_str) if tw_act_str else None

            hw_str = self.psm_entry_hw.get().strip() if hasattr(self, "psm_entry_hw") else ""
            hw = float(hw_str) if hw_str else None

            tf_str = self.psm_entry_tf.get().strip() if hasattr(self, "psm_entry_tf") else ""
            tf = float(tf_str) if tf_str else None

            tp_str = self.psm_entry_tp.get().strip() if hasattr(self, "psm_entry_tp") else ""
            tp = float(tp_str) if tp_str else None

            # 屈曲参数
            h = float(self.psm_entry_h.get())
            hp = float(self.psm_entry_hp.get())
            phis = float(self.psm_entry_phis.get())
            phiw = float(self.psm_entry_phiw.get())
            sb = float(self.psm_entry_sb.get())
            pan_a = float(self.psm_entry_pan_a.get())
            pan_b = float(self.psm_entry_pan_b.get())
            ansx = float(self.psm_entry_ansx.get())
            ansy = float(self.psm_entry_ansy.get())

            # 核心计算 1: 尺寸与正/剪应力 (包含 Ashr-0 与 Ashr_off 计算)
            res = calculate_psm_scantling(
                P_FB=p_fb, l_1=l1, l_2=l2, l_bdg=l_bdg, l_shr=l_shr,
                b_panel=b_pan, f_bdg=f_bdg, f_shr=f_shr, R_eH=reh,
                Z_off=zoff, A_shr_off=ashr, t_w_act=tw_act,
                h_w=hw, t_f=tf, t_p=tp, phi_w_deg=phiw
            )

            # 核心计算 2: 局部屈曲正应力
            t_for_buckle = tw_act if (tw_act is not None and tw_act > 0) else res.t_w_min
            sig_x, sig_y, fp_val = calculate_psm_local_buckling_stress(
                P_PSM=res.P_PSM, S_b=sb, h=h, h_p=hp,
                phi_s_deg=phis, phi_w_deg=phiw, t_web=t_for_buckle,
                a_panel=pan_a, b_panel=pan_b, A_ns_x=ansx, A_ns_y=ansy
            )
            res.buckling_stress_x = sig_x
            res.buckling_stress_y = sig_y

            self.last_psm_res = res

            # 更新徽章
            is_ok = True
            if res.stress_compliant is False or res.tw_compliant is False:
                is_ok = False

            if res.stress_compliant is True and res.tw_compliant is True:
                self.psm_badge.configure(text="✅ PSM 构件厚度与应力全合格 (PASS)", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif not is_ok:
                self.psm_badge.configure(text="❌ PSM 存在超限或厚度不足 (FAIL)", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.psm_badge.configure(text=f"ℹ️ tw_min={res.t_w_min:.2f}mm, Z_req={res.Z_req:.1f}cm³", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            # 编写报告
            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 主要支撑构件 (PSM) 尺寸、应力与局部屈曲校核报告\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"基础冲击压力 P_FB: {res.P_FB:.2f} kN/m²\n"
                f"PSM 设计载荷 P_PSM: {res.P_PSM:.2f} kN/m² (0.4 · P_FB)\n"
                f"跨距与间距       : l1={res.l_1:.2f} m, l2={res.l_2:.2f} m => S={res.S:.2f} m\n"
                f"有效跨长         : 弯曲 l_bdg={res.l_bdg:.2f} m, 剪切 l_shr={res.l_shr:.2f} m\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【规范 Table 1 边界工况与系数 (DNV-Part3-Chp10-Sec1)】\n"
                f"• 弯矩分布系数   : f_bdg = {res.f_bdg:.1f} (满足艏部抨击下限要求 f_bdg ≥ 10.0)\n"
                f"• 剪力分布系数   : f_shr = {res.f_shr:.2f} (端部 0.2·l 范围取适用的 f_shr 与 0.5 较大者)\n"
                f"• 材料强度参数   : ReH={res.R_eH:.1f} N/mm², 剪切屈服极限 tau_eH={res.tau_eH:.2f} N/mm²\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【构件尺寸要求】\n"
                f"• 腹板最小净厚度 tw_min     : {res.t_w_min:.3f} mm (b={res.b_panel:.0f} mm)\n"
                f"• 要求的有效剖面模数 Z_req  : {res.Z_req:.2f} cm³\n"
                f"• 要求的有效剪切面积 Ashr_req: {res.A_shr_req:.2f} cm²\n"
            )
            if res.t_w_act is not None:
                report += f"• 实际腹板厚度 tw_act       : {res.t_w_act:.2f} mm ({'✅合格' if res.tw_compliant else '❌不足'})\n"

            if res.sigma_act is not None or res.tau_act is not None or res.A_shr_0 is not None:
                report += f"───────────────────────────────────────────────────────────────\n【构件实际截面、剪切面积与应力校核】\n"
                if res.A_shr_0 is not None:
                    report += (
                        f"• 垂直基准剪切面积 Ashr-0 : {res.A_shr_0:.2f} cm² [= (hw + tf + tp)·tw·10⁻²]\n"
                        f"  (计算尺寸: hw={res.h_w:.1f}mm, tw={res.t_w_act:.1f}mm, tf={res.t_f:.1f}mm, tp={res.t_p:.1f}mm)\n"
                    )
                if res.A_shr_off is not None:
                    ashr_ok = (res.A_shr_off >= res.A_shr_req)
                    report += (
                        f"• 实际有效剪切面积 Ashr_off: {res.A_shr_off:.2f} cm² (要求 Ashr_req={res.A_shr_req:.2f} cm²)"
                        f" [{'✅满足要求' if ashr_ok else '❌小于要求'}]\n"
                    )
                if res.sigma_act is not None:
                    report += (
                        f"• 面板处腹板压应力 σ : {res.sigma_act:.2f} N/mm² (许用: {res.sigma_perm:.1f} N/mm²)"
                        f" [{'✅合格' if res.sigma_act <= res.sigma_perm else '❌超限'}]\n"
                    )
                if res.tau_act is not None:
                    report += (
                        f"• 腹板剪应力 τ       : {res.tau_act:.2f} N/mm² [= 10·fshr·PPSM·S·l_shr / Ashr_off]\n"
                        f"  (许用剪应力: {res.tau_perm:.1f} N/mm²) [{'✅合格' if res.tau_act <= res.tau_perm else '❌超限'}]\n"
                    )

            report += (
                f"───────────────────────────────────────────────────────────────\n"
                f"【腹板板格局部屈曲正应力 (Sec.3.3.4)】\n"
                f"• 开孔折减系数 fp = (h - hp) / h = {fp_val:.4f} (h={h:.0f}, hp={hp:.0f} mm)\n"
                f"• 角度参数: 外板倾角 φs={phis:.1f}°, 腹板夹角 φw={phiw:.1f}°\n"
                f"• 屈曲正应力 σx: {sig_x:.3f} N/mm²\n"
                f"• 屈曲正应力 σy: {sig_y:.3f} N/mm²\n"
                f"═══════════════════════════════════════════════════════════════\n"
            )

            self.psm_txt_res.delete("1.0", tk.END)
            self.psm_txt_res.insert("1.0", report)

        except Exception as err:
            self.psm_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.psm_txt_res.delete("1.0", tk.END)
            self.psm_txt_res.insert("1.0", f"⚠️ PSM 计算异常: {err}")

    # ========================================================================
    # 剪贴板复制辅助函数
    # ========================================================================
    def _copy_to_clipboard(self, text: str):
        try:
            self.clipboard_clear()
            self.clipboard_append(text.strip())
            messagebox.showinfo("复制成功", "校核计算书已复制到剪贴板！")
        except Exception as e:
            messagebox.showwarning("提示", f"复制失败: {e}")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前艏部构件校核界面的所有输入参数"""
        return {
            # 顶部全局
            "p_fb": self.entry_p_fb.get(),
            "combo_mat": self.combo_mat.get(),
            "reh": self.entry_reh.get(),
            "tc": self.entry_tc.get(),
            # 板格 Tab
            "plat_type": self.plat_combo_type.get(),
            "plat_b": self.plat_entry_b.get(),
            "plat_a": self.plat_entry_a.get(),
            "plat_curv": self.plat_curv_var.get(),
            "plat_r": self.plat_entry_r.get(),
            "plat_cd": self.plat_entry_cd.get(),
            "plat_tact": self.plat_entry_tact.get(),
            # 骨材 Tab
            "stiff_type": self.stiff_type_var.get(),
            "stiff_fixation": self.stiff_combo_fixation.get(),
            "stiff_s": self.stiff_entry_s.get(),
            "stiff_lbdg": self.stiff_entry_lbdg.get(),
            "stiff_lshr": self.stiff_entry_lshr.get(),
            "stiff_dshr": self.stiff_entry_dshr.get(),
            "stiff_hw": self.stiff_entry_hw.get(),
            "stiff_tp": self.stiff_entry_tp.get(),
            "stiff_fpl": self.stiff_entry_fpl.get(),
            "stiff_fshr": self.stiff_entry_fshr.get(),
            "stiff_ns": self.stiff_entry_ns.get(),
            "stiff_twa": self.stiff_entry_twa.get(),
            "stiff_zact": self.stiff_entry_zact.get(),
            # PSM Tab
            "psm_lbdg": self.psm_entry_lbdg.get(),
            "psm_lshr": self.psm_entry_lshr.get(),
            "psm_l1": self.psm_entry_l1.get(),
            "psm_l2": self.psm_entry_l2.get(),
            "psm_bpanel": self.psm_entry_bpanel.get(),
            "psm_fbdg": self.psm_entry_fbdg.get(),
            "psm_fshr": self.psm_entry_fshr.get(),
            "psm_zoff": self.psm_entry_zoff.get(),
            "psm_hw": self.psm_entry_hw.get(),
            "psm_tf": self.psm_entry_tf.get(),
            "psm_tp": self.psm_entry_tp.get(),
            "psm_ashr_off": self.psm_entry_ashr_off.get(),
            "psm_twact": self.psm_entry_twact.get(),
            "psm_h": self.psm_entry_h.get(),
            "psm_hp": self.psm_entry_hp.get(),
            "psm_phis": self.psm_entry_phis.get(),
            "psm_phiw": self.psm_entry_phiw.get(),
            "psm_sb": self.psm_entry_sb.get(),
            "psm_pan_a": self.psm_entry_pan_a.get(),
            "psm_pan_b": self.psm_entry_pan_b.get(),
            "psm_ansx": self.psm_entry_ansx.get(),
            "psm_ansy": self.psm_entry_ansy.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复艏部构件校核面板的所有输入参数，并自动重新校核"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))

        # 顶部
        if "p_fb" in data: _set_entry(self.entry_p_fb, data["p_fb"])
        if "combo_mat" in data: self.combo_mat.set(str(data["combo_mat"]))
        if "reh" in data: _set_entry(self.entry_reh, data["reh"])
        if "tc" in data: _set_entry(self.entry_tc, data["tc"])

        # 板格
        if "plat_type" in data: self.plat_combo_type.set(str(data["plat_type"]))
        if "plat_b" in data: _set_entry(self.plat_entry_b, data["plat_b"])
        if "plat_a" in data: _set_entry(self.plat_entry_a, data["plat_a"])
        if "plat_curv" in data: self.plat_curv_var.set(str(data["plat_curv"]))
        if "plat_r" in data: _set_entry(self.plat_entry_r, data["plat_r"])
        if "plat_cd" in data: _set_entry(self.plat_entry_cd, data["plat_cd"])
        if "plat_tact" in data: _set_entry(self.plat_entry_tact, data["plat_tact"])

        # 骨材
        if "stiff_type" in data:
            self.stiff_type_var.set(str(data["stiff_type"]))
            self._toggle_stiff_fields()
        if "stiff_fixation" in data:
            self.stiff_combo_fixation.set(str(data["stiff_fixation"]))
            self._on_fixation_changed()
        elif "stiff_ns" in data:
            val = str(data["stiff_ns"]).strip()
            if val in ["2", "2.0"]:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[0])
            elif val in ["1", "1.0"]:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[1])
            elif val in ["0", "0.0"]:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[2])
            else:
                self.stiff_combo_fixation.set(STIFF_FIXATION_OPTIONS[3])
        if "stiff_s" in data: _set_entry(self.stiff_entry_s, data["stiff_s"])
        if "stiff_lbdg" in data: _set_entry(self.stiff_entry_lbdg, data["stiff_lbdg"])
        if "stiff_lshr" in data: _set_entry(self.stiff_entry_lshr, data["stiff_lshr"])
        if "stiff_dshr" in data: _set_entry(self.stiff_entry_dshr, data["stiff_dshr"])
        if "stiff_hw" in data: _set_entry(self.stiff_entry_hw, data["stiff_hw"])
        if "stiff_tp" in data: _set_entry(self.stiff_entry_tp, data["stiff_tp"])
        if "stiff_ns" in data: _set_entry(self.stiff_entry_ns, data["stiff_ns"])
        if "stiff_fpl" in data: _set_entry(self.stiff_entry_fpl, data["stiff_fpl"])
        if "stiff_fshr" in data: _set_entry(self.stiff_entry_fshr, data["stiff_fshr"])
        if "stiff_twa" in data: _set_entry(self.stiff_entry_twa, data["stiff_twa"])
        if "stiff_zact" in data: _set_entry(self.stiff_entry_zact, data["stiff_zact"])

        # PSM
        if "psm_table1_choice" in data and hasattr(self, "psm_combo_table1"):
            self.psm_combo_table1.set(str(data["psm_table1_choice"]))
        if "psm_lbdg" in data: _set_entry(self.psm_entry_lbdg, data["psm_lbdg"])
        if "psm_lshr" in data: _set_entry(self.psm_entry_lshr, data["psm_lshr"])
        if "psm_l1" in data: _set_entry(self.psm_entry_l1, data["psm_l1"])
        if "psm_l2" in data: _set_entry(self.psm_entry_l2, data["psm_l2"])
        if "psm_bpanel" in data: _set_entry(self.psm_entry_bpanel, data["psm_bpanel"])
        if "psm_fbdg" in data: _set_entry(self.psm_entry_fbdg, data["psm_fbdg"])
        if "psm_fshr" in data: _set_entry(self.psm_entry_fshr, data["psm_fshr"])
        if "psm_zoff" in data: _set_entry(self.psm_entry_zoff, data["psm_zoff"])
        if "psm_hw" in data: _set_entry(self.psm_entry_hw, data["psm_hw"])
        if "psm_tf" in data: _set_entry(self.psm_entry_tf, data["psm_tf"])
        if "psm_tp" in data: _set_entry(self.psm_entry_tp, data["psm_tp"])
        if "psm_ashr_off" in data: _set_entry(self.psm_entry_ashr_off, data["psm_ashr_off"])
        if "psm_twact" in data: _set_entry(self.psm_entry_twact, data["psm_twact"])
        if "psm_h" in data: _set_entry(self.psm_entry_h, data["psm_h"])
        if "psm_hp" in data: _set_entry(self.psm_entry_hp, data["psm_hp"])
        if "psm_phis" in data: _set_entry(self.psm_entry_phis, data["psm_phis"])
        if "psm_phiw" in data: _set_entry(self.psm_entry_phiw, data["psm_phiw"])
        if "psm_sb" in data: _set_entry(self.psm_entry_sb, data["psm_sb"])
        if "psm_pan_a" in data: _set_entry(self.psm_entry_pan_a, data["psm_pan_a"])
        if "psm_pan_b" in data: _set_entry(self.psm_entry_pan_b, data["psm_pan_b"])
        if "psm_ansx" in data: _set_entry(self.psm_entry_ansx, data["psm_ansx"])
        if "psm_ansy" in data: _set_entry(self.psm_entry_ansy, data["psm_ansy"])

        try:
            self.calculate()
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局材料系数 k 并重新执行校核"""
        if not isinstance(params, dict):
            return
        if "k" in params and params.get("k") is not None:
            self.set_material_by_k(params.get("k"))
        self.calculate()

    def calculate(self):
        """统一计算入口，执行板格、骨材与 PSM 全部校核"""
        self._calc_plating()
        self._calc_stiffener()
        self._calc_psm()


# ============================================================================
# 独立调试运行入口 (Standalone Debugging Entry)
# ============================================================================
if __name__ == "__main__":
    if CTK_AVAILABLE:
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
    else:
        root = tk.Tk()

    root.title("艏部抨击构件尺寸与应力校核 (独立测试)")
    root.geometry("1100x780")
    root.minsize(900, 600)

    app_frame = BowScantlingFrame(root)
    app_frame.pack(fill="both", expand=True)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("\n[信息] 检测到终端中断信号 (Ctrl+C)，程序已安全退出。")

