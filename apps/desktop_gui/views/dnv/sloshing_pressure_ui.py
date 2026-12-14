"""
液舱晃荡设计载荷计算 UI 模块 (Sloshing Load UI Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [1], [2.1], [2.2], [2.3] 及 sloshing_and_liquid_impact_part1.docx
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - SloshingPressureFrame: 晃荡压力计算 (Level 3 子页面 1)
       包含:
         - 船舶与液舱主尺度参数输入 (船长、船宽、GM、htk、容积、货油密度等)
         - 纵向横舱壁与强肋骨防荡参数 (n_WT, alpha_WT, n_wf, alpha_wf, s_wf)
         - 横向纵舱壁与纵桁防荡参数 (n_WL, alpha_WL, n_grd, alpha_grd, s_grd)
         - 各装载高度几何尺寸表 (支持 0.05~0.95 htk 网格一键生成与自定义编辑)
         - 纵向与横向全工况包络压力计算 (P_slh-l, P_slh-t, P_slh-wf, P_slh-grd)
         - 免除判据 (l_slh < 0.03 L, b_slh < 0.32 B) 与附加液体冲击评估判据检查
     - 预留后续扩展 (Part 2: 液体冲击载荷 / Part 3: 构件尺寸与应力校核)
  2. 支持独立运行调试入口 if __name__ == '__main__':
"""

import os
import math
import tkinter as tk
from tkinter import messagebox, ttk, simpledialog
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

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

# 导入计算算法与数据模型
try:
    from core.rules.dnv.sloshing_rules import (
        SloshingSummaryResult,
        SloshingLevelPointResult,
        calculate_h_part,
        calculate_effective_sloshing_length,
        calculate_effective_sloshing_breadth,
        calculate_f_slh,
        calculate_longitudinal_sloshing_pressure,
        calculate_transverse_sloshing_pressure,
        calculate_web_frame_sloshing_pressure,
        calculate_girder_sloshing_pressure,
        evaluate_full_sloshing_load,
    )
except ImportError:
    from core.rules.dnv.sloshing_rules import (
        SloshingSummaryResult,
        SloshingLevelPointResult,
        calculate_h_part,
        calculate_effective_sloshing_length,
        calculate_effective_sloshing_breadth,
        calculate_f_slh,
        calculate_longitudinal_sloshing_pressure,
        calculate_transverse_sloshing_pressure,
        calculate_web_frame_sloshing_pressure,
        calculate_girder_sloshing_pressure,
        evaluate_full_sloshing_load,
    )


from core.assets import dnv_resource_path


def find_slosh_asset(filename: str) -> Optional[str]:
    """多级路径检索规范插图资源文件"""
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
# 弹窗辅助类: 规范公式与图例弹窗
# ============================================================================

class SimpleTooltip:
    """通用的简易悬浮提示框 (Tooltip)"""
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.tip_window = None
        self.widget.bind("<Enter>", self.show_tip)
        self.widget.bind("<Leave>", self.hide_tip)

    def show_tip(self, event=None):
        if self.tip_window or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 20
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
            self.tip_window = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.attributes("-topmost", True)
            is_dark = (ctk.get_appearance_mode().lower() == "dark") if CTK_AVAILABLE else False
            bg = "#2b2b2b" if is_dark else "#ffffe0"
            fg = "#ffffff" if is_dark else "#000000"
            label = tk.Label(
                tw, text=self.text, justify=tk.LEFT,
                background=bg, foreground=fg,
                relief=tk.SOLID, borderwidth=1,
                font=("Microsoft YaHei", 9), padx=6, pady=4
            )
            label.pack(ipadx=1)
        except Exception:
            pass

    def hide_tip(self, event=None):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


class FcdHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [1.2.1] 关于 f_CD 的规范定义与快捷选取"""
    def __init__(self, master=None, on_select_callback=None):
        super().__init__(master)
        self.title("DNV 规范联合概率系数 f_CD 定义与取值说明")
        self.geometry("740, 560")
        self.minsize(640, 460)

        self.on_select_callback = on_select_callback
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        scroll_frame = ctk.CTkScrollableFrame(self, corner_radius=10)
        scroll_frame.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        scroll_frame.columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            scroll_frame,
            text="【DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [1.2.1] 联合概率系数 f_CD】",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        title_lbl.pack(anchor="w", padx=12, pady=(10, 8))

        # 规范原图展示
        img_path = find_slosh_asset("fcd_definition.png")
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(680 / w, 150 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll_frame, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="w", padx=12, pady=(0, 10))
            except Exception:
                pass

        card_desc = ctk.CTkFrame(scroll_frame, corner_radius=8)
        card_desc.pack(fill="x", padx=12, pady=6)

        desc_text = (
            "【1. 符号定义 (Rule Definition)】\n"
            "  f_cd = factor for joint probability of occurrence of liquid cargo density\n"
            "         and maximum sea state in 25 years design life\n"
            "         (液货密度与25年设计寿命下最大海况同时出现的联合概率系数)\n\n"
            "【2. 规范具体取值规定 (To be taken as)】\n"
            "  • f_cd = 0.88:\n"
            "    for strength assessment with FE analysis of cargo tanks filled with\n"
            "    oil or oil products cargo with ρ_L ≤ 1.025 t/m³\n"
            "    (装载原油或成品油且标准密度 ρ_L ≤ 1.025 t/m³ 的货油舱进行有限元结构强度评估时)\n\n"
            "  • f_cd = 1.00:\n"
            "    for other cases\n"
            "    (其他所有情况，包含非货油舱、常规局部评估或未开展特定FE分析的情况)\n\n"
            "【3. 在局部高密度装载限制中的应用】\n"
            "  • 允许最大局部装载高度限制: h_part = (h_tk · ρ_L · f_CD) / ρ_part\n"
            "  • 当取 f_CD = 0.88 时，装载高度限值降低约 12%，校核更加严格；\n"
            "  • 只有装载高度 h ≤ h_part 的合规工况才纳入最大设计晃荡载荷的计算与校核。"
        )
        lbl_info = ctk.CTkLabel(
            card_desc,
            text=desc_text,
            justify="left",
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        lbl_info.pack(anchor="w", padx=12, pady=10)

        # 快捷填入选项行
        btn_box = ctk.CTkFrame(scroll_frame, fg_color="transparent")
        btn_box.pack(fill="x", padx=12, pady=(12, 8))

        ctk.CTkLabel(btn_box, text="快捷填入参数:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))

        btn_088 = ctk.CTkButton(
            btn_box,
            text="填入 0.88 (有限元分析/货油舱 ρL≤1.025)",
            command=lambda: self._select_val("0.88"),
            fg_color="#1f538d",
            hover_color="#163e69"
        )
        btn_088.pack(side="left", padx=4)

        btn_100 = ctk.CTkButton(
            btn_box,
            text="填入 1.00 (其他常规情况/默认)",
            command=lambda: self._select_val("1.0"),
            fg_color="#2FA572",
            hover_color="#207a52"
        )
        btn_100.pack(side="left", padx=4)

        btn_close = ctk.CTkButton(scroll_frame, text="关闭说明", width=90, command=self.destroy)
        btn_close.pack(anchor="e", padx=12, pady=(6, 10))

    def _select_val(self, val_str: str):
        if self.on_select_callback:
            self.on_select_callback(val_str)
        self.destroy()


class SloshingHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV 规范晃荡载荷公式、参数定义与规范图例"""
    def __init__(self, master=None):
        super().__init__(master)
        self.title("DNV 规范晃荡载荷 (Sloshing Load) 计算公式与图例说明")
        self.geometry("860, 720")
        self.minsize(700, 560)

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        tabview = ctk.CTkTabview(self)
        tabview.grid(row=0, column=0, sticky="nsew", padx=12, pady=(10, 5))

        tab_form = tabview.add("📐 公式与规则说明")
        tab_wash = tabview.add("📊 图3: 防荡舱壁折减系数 αWT")
        tab_dist = tabview.add("🖼️ 图5&6: 构件腹板压力分布")

        # Tab 1: 公式与规则说明
        self._build_formula_tab(tab_form)

        # Tab 2: 防荡舱壁图例
        self._build_image_tab(tab_wash, "Figure_slosh_wash.png", "图3: 防荡横舱壁有效折减系数 α_WT 与开口率/高度比关系曲线")

        # Tab 3: 构件压力分布图例
        self._build_multi_image_tab(tab_dist, [
            ("Figure_slosh_dist_l.png", "图5: 纵向晃荡下横向强肋骨及桁材腹板压力分布 (0 ≤ s_wf ≤ 0.25 l_slh)"),
            ("Figure_slosh_dist_t.png", "图6: 横向晃荡下纵桁及内部构件腹板压力分布 (0 ≤ s_grd ≤ 0.25 b_slh)"),
        ])

        close_btn = ctk.CTkButton(self, text="关闭说明 (Close)", width=120, command=self.destroy)
        close_btn.grid(row=1, column=0, pady=8)

    def _build_formula_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        txt = (
            "【1. 规范适用范围与筛选判据 (Application & Screening)】\n"
            "• 适用对象: 载运液体的液货舱、压载舱等边界结构及内部构件。\n"
            "• 纵向晃荡免除条件: l_slh < 0.03 L => 免除纵向晃荡压力 P_slh-l 计算。\n"
            "• 横向晃荡免除条件: b_slh < 0.32 B => 免除横向晃荡压力 P_slh-t 计算。\n"
            "• 最小晃荡设计压力下限:\n"
            "  - 小舱室 (V_tk < 100 m³) 或蜂窝状/双层壳结构: P_slh-min = 12 kN/m²\n"
            "  - 常规液货舱/压载舱: P_slh-min = 20 kN/m²\n"
            "• 附加液体冲击评估触发判据 (Sec. 1.1.5):\n"
            "  - 当 b_slh > 0.56 B，或 0.13 L < l_slh ≤ 0.16 L 时，需按后续规范执行大尺度液体冲击校核；\n"
            "  - 当 l_slh > 0.16 L 时，需进行专门分析考虑 (Special consideration)。\n\n"
            "【2. 装载高度范围与扫频 (Filling Heights, Sec. 1.2.1)】\n"
            "• 标准密度装载: 货物密度取 ρ_L，装载高度全范围无限制 (unrestricted filling height)；\n"
            "• 局部高密度装载: 仅允许装载至局部允许最大装载高度 h_part = (h_tk · ρ_L · f_CD) / ρ_part；\n"
            "  其中 f_CD 为25年寿命下液货密度与最大海况联合概率系数:\n"
            "    - f_CD = 0.88: 适用于装载原油或成品油且 ρ_L ≤ 1.025 t/m³ 的货油舱进行有限元结构强度评估\n"
            "    - f_CD = 1.00: 其他所有情况\n"
            "• 晃荡压力需在合规装载高度范围内逐点扫频计算；\n"
            "• 最终设计晃荡压力取所有扫频工况与最小压力下限中的最大包络值。\n\n"
            "【3. 纵向晃荡载荷公式 (Sec. 2.2)】\n"
            "• P_slh-l = ρ_slh · g · l_slh · f_slh · [ 0.4 - (0.39 - 1.7·l_slh / L) · (L / 350) ]  (kN/m²)\n"
            "• 形状系数: f_slh = 1 - 2 · (0.7 - h_fill / h_tk)²\n"
            "• 有效晃荡长度 l_slh (Table 1):\n"
            "  - 水密横舱壁: l_slh = [ (1 + n_WT·α_WT) · (1 + f_wf·α_wf) · l_tk_h ] / [ (1 + n_WT) · (1 + f_wf) ]\n"
            "  - 防荡横舱壁: l_slh = [ (1 + (n_WT-1)·α_WT) · (1 + f_wf·α_wf) · l_tk_h ] / [ (1 + n_WT) · (1 + f_wf) ]\n"
            "  - 其中 f_wf = n_wf / (1 + n_WT)\n"
            "• 横向强肋骨腹板压力: P_slh-wf = P_slh-l · (1 - s_wf / l_slh)²  (当 s_wf ≤ 0.25 l_slh)\n\n"
            "• 有效晃荡长度 l_slh (Table 1):\n"
            "  - 水密横舱壁: l_slh = [ (1 + n_WT·α_WT) · (1 + f_wf·α_wf) · l_tk_h ] / [ (1 + n_WT) · (1 + f_wf) ]\n"
            "  - 防荡横舱壁: l_slh = [ (1 + (n_WT-1)·α_WT) · (1 + f_wf·α_wf) · l_tk_h ] / [ (1 + n_WT) · (1 + f_wf) ]\n"
            "  - 其中 f_wf = n_wf / (1 + n_WT)\n"
            "• 横向强肋骨腹板压力: P_slh-wf = P_slh-l · (1 - s_wf / l_slh)²  (当 s_wf ≤ 0.25 l_slh)\n\n"
            "【4. 横向晃荡载荷公式 (Sec. 2.3)】\n"
            "• P_slh-t = 7 · ρ_slh · g · f_slh · (b_slh / B - 0.3) · GM^0.75  (kN/m²)\n"
            "• 有效晃荡宽度 b_slh (Table 2，强制下限 b_slh ≥ 0.3 B):\n"
            "  - 水密纵舱壁: b_slh = [ (1 + n_WL·α_WL) · (1 + f_grd·α_grd) · b_tk_h ] / [ (1 + n_WL) · (1 + f_grd) ]\n"
            "  - 防荡纵舱壁: b_slh = [ (1 + (n_WL-1)·α_WL) · (1 + f_grd·α_grd) · b_tk_h ] / [ (1 + n_WL) · (1 + f_grd) ]\n"
            "  - 其中 f_grd = n_grd / (1 + n_WL)\n"
            "• 纵桁腹板压力: P_slh-grd = P_slh-t · (1 - s_grd / b_slh)²  (当 s_grd ≤ 0.25 b_slh)"
        )
        lbl = ctk.CTkLabel(scroll, text=txt, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl.pack(anchor="w", padx=10, pady=10)

    def _build_image_tab(self, parent, filename: str, caption: str):
        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        ctk.CTkLabel(scroll, text=caption, font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(8, 12))

        img_path = find_slosh_asset(filename)
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(780 / w, 460 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img  # hold reference
                img_lbl.pack(pady=5)
            except Exception as e:
                ctk.CTkLabel(scroll, text=f"图片加载失败: {e}", text_color="red").pack(pady=20)
        else:
            ctk.CTkLabel(scroll, text=f"未找到图片文件 {filename}", text_color="gray").pack(pady=20)

    def _build_multi_image_tab(self, parent, img_list: List[Tuple[str, str]]):
        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        for filename, caption in img_list:
            card = ctk.CTkFrame(scroll, corner_radius=8)
            card.pack(fill=tk.X, expand=True, padx=8, pady=10)

            ctk.CTkLabel(card, text=caption, font=ctk.CTkFont(size=13, weight="bold")).pack(pady=(8, 6))
            img_path = find_slosh_asset(filename)
            if img_path and PIL_AVAILABLE:
                try:
                    pil_img = Image.open(img_path)
                    w, h = pil_img.size
                    scale = min(740 / w, 340 / h, 1.0)
                    disp_w = int(w * scale)
                    disp_h = int(h * scale)
                    resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                    ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                    lbl = ctk.CTkLabel(card, image=ctk_img, text="")
                    lbl.image = ctk_img
                    lbl.pack(pady=(0, 8))
                except Exception as e:
                    ctk.CTkLabel(card, text=f"图片加载失败: {e}", text_color="red").pack(pady=10)
            else:
                ctk.CTkLabel(card, text=f"未找到图片文件 {filename}", text_color="gray").pack(pady=10)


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


def _make_hscroll_responsive(h_scroll_frame, min_width=1100):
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


# ============================================================================
# 主界面: 晃荡压力计算 (SloshingPressureFrame)
# ============================================================================

class SloshingPressureFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    液舱晃荡设计载荷计算界面 (Sloshing Pressure Calculation UI)
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持单独运行调试。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[SloshingSummaryResult] = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)

        header_frame = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        header_frame.columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=15, pady=8)

        ctk.CTkLabel(
            title_box,
            text="🌊 液舱晃荡载荷计算 (Design Sloshing Pressure)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [4]  |  含纵向与横向液舱晃荡压力包络计算",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        ).pack(anchor="w")

        btn_calc_top = ctk.CTkButton(
            header_frame,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self._calculate_sloshing,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        btn_calc_top.grid(row=0, column=1, sticky="e", padx=15, pady=8)

        # 底部横向水平滚动容器 (固定卡片尺寸，杜绝随窗口拉伸变形)
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
        _make_hscroll_responsive(self.h_scroll, min_width=1100)

        self._build_input_card(self.h_scroll)
        self._build_result_card(self.h_scroll)

    # ------------------------------------------------------------------------
    # 1. 左侧输入区域 (参数与高度剖面表格)
    # ------------------------------------------------------------------------
    def _build_input_card(self, parent=None):
        parent = parent or self
        self.in_frame = ctk.CTkScrollableFrame(parent, width=480, corner_radius=10, label_text="🚢 液舱晃荡参数与高度几何 (Sloshing Inputs)")
        self.in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.in_frame.columnconfigure(0, weight=1)
        in_frame = self.in_frame

        # ----------------- 卡片 1: 船舶与液舱基本参数 -----------------
        card_basic = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card_basic.pack(fill=tk.X, expand=True, padx=6, pady=6)
        card_basic.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card_basic,
            text="【1. 船舶与液舱主尺度】",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        # 船长 L
        ctk.CTkLabel(card_basic, text="船长 L (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        l_sub = ctk.CTkFrame(card_basic, fg_color="transparent")
        l_sub.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        l_sub.columnconfigure(0, weight=1)
        self.entry_l = ctk.CTkEntry(l_sub)
        self.entry_l.insert(0, "200.0")
        self.entry_l.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        btn_sync = ctk.CTkButton(l_sub, text="从主船长同步", width=95, height=26, command=self._sync_l_from_app)
        btn_sync.grid(row=0, column=1)

        # 船宽 B
        ctk.CTkLabel(card_basic, text="船宽 B (m):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_b = ctk.CTkEntry(card_basic)
        self.entry_b.insert(0, "32.0")
        self.entry_b.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        # 初稳性高 GM
        ctk.CTkLabel(card_basic, text="初稳性高 GM (m):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_gm = ctk.CTkEntry(card_basic)
        self.entry_gm.insert(0, "2.50")
        self.entry_gm.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        # 液舱高度 htk
        ctk.CTkLabel(card_basic, text="液舱总高度 htk (m):").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.entry_htk = ctk.CTkEntry(card_basic)
        self.entry_htk.insert(0, "15.0")
        self.entry_htk.grid(row=4, column=1, sticky="ew", padx=8, pady=4)

        # 液舱容积 Vtk
        ctk.CTkLabel(card_basic, text="液舱容积 Vtk (m³):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        self.entry_vtk = ctk.CTkEntry(card_basic)
        self.entry_vtk.insert(0, "3500.0")
        self.entry_vtk.grid(row=5, column=1, sticky="ew", padx=8, pady=4)

        # 液舱类别 (常规 / 小型 / 蜂窝)
        ctk.CTkLabel(card_basic, text="液舱类型类别:").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        self.cb_tank_type = ctk.CTkComboBox(
            card_basic,
            values=["常规液舱 (Conventional, Pmin=20)", "小型液舱/双壳蜂窝舱 (V<100m³, Pmin=12)"],
            state="readonly"
        )
        self.cb_tank_type.set("常规液舱 (Conventional, Pmin=20)")
        self.cb_tank_type.grid(row=6, column=1, sticky="ew", padx=8, pady=4)

        # 密度与局部装载 (Sec. 1.2.1)
        ctk.CTkLabel(card_basic, text="标准货油/压载密度 ρL (t/m³):").grid(row=7, column=0, sticky="w", padx=8, pady=4)
        self.entry_rhol = ctk.CTkEntry(card_basic)
        self.entry_rhol.insert(0, "1.025")
        self.entry_rhol.grid(row=7, column=1, sticky="ew", padx=8, pady=4)

        # 局部高密度液货校核 Checkbox (Sec. 1.2.1)
        self.var_high_density = tk.BooleanVar(value=False)
        self.chk_high_density = ctk.CTkCheckBox(
            card_basic,
            text="进行局部高密度液货校核 (High density ρ_part, Sec. 1.2.1)",
            variable=self.var_high_density,
            command=self._on_high_density_toggle,
            font=ctk.CTkFont(size=13, weight="bold")
        )
        self.chk_high_density.grid(row=8, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        # 局部高密度专属输入容器 (未勾选时隐藏，勾选后显示)
        self.frame_high_density = ctk.CTkFrame(card_basic, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        self.frame_high_density.columnconfigure(1, weight=1)

        ctk.CTkLabel(self.frame_high_density, text="局部高密度液货 ρpart (t/m³):").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.entry_rhopart = ctk.CTkEntry(self.frame_high_density)
        self.entry_rhopart.insert(0, "1.25")
        self.entry_rhopart.grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        fcd_lbl_box = ctk.CTkFrame(self.frame_high_density, fg_color="transparent")
        fcd_lbl_box.grid(row=1, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(fcd_lbl_box, text="联合设计概率系数 f_CD:").pack(side="left")
        btn_fcd_help = ctk.CTkButton(
            fcd_lbl_box,
            text="❓",
            width=28,
            height=24,
            command=self._show_fcd_help,
            fg_color=("gray75", "gray30"),
            hover_color=("gray65", "gray40"),
            font=ctk.CTkFont(size=13, weight="bold")
        )
        btn_fcd_help.pack(side="left", padx=(4, 0))
        SimpleTooltip(
            btn_fcd_help,
            "【DNV Pt.3 Ch.4 Sec.6 1.2.1 联合概率系数 f_CD】\n"
            "• 0.88: 货油舱(ρL≤1.025 t/m³)有限元结构强度评估\n"
            "• 1.00: 其他所有情况\n"
            "点击查看规范原图与详细说明，并可快捷一键填入"
        )

        self.entry_fcd = ctk.CTkEntry(self.frame_high_density)
        self.entry_fcd.insert(0, "1.0")
        self.entry_fcd.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 实时监听高密度参数输入以刷新 h_part 限制提示
        self.entry_rhopart.bind("<KeyRelease>", self._update_hpart_hint)
        self.entry_fcd.bind("<KeyRelease>", self._update_hpart_hint)

        self.lbl_hpart_hint = ctk.CTkLabel(
            self.frame_high_density,
            text="• 规范允许最大局部装载高度限制: h_part = (htk · ρL · f_CD) / ρpart",
            font=ctk.CTkFont(size=12),
            text_color=("#1565c0", "#64b5f6")
        )
        self.lbl_hpart_hint.grid(row=2, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 6))

        # 初始默认折叠隐藏高密度输入区域
        self._on_high_density_toggle()

        # ----------------- 卡片 2: 纵向横舱壁与强肋骨参数 -----------------
        card_long = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card_long.pack(fill=tk.X, expand=True, padx=6, pady=6)
        card_long.columnconfigure(1, weight=1)

        hl_box = ctk.CTkFrame(card_long, fg_color="transparent")
        hl_box.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(
            hl_box,
            text="【2. 纵向晃荡防荡构件参数 (Table 1)】",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left")
        btn_help_l = ctk.CTkButton(
            hl_box, text="❓ 规范图例与公式", width=110, height=24,
            command=lambda: SloshingHelpDialog(self)
        )
        btn_help_l.pack(side="right")

        ctk.CTkLabel(card_long, text="横舱壁密闭性质:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.cb_trans_bhd_type = ctk.CTkComboBox(
            card_long,
            values=["水密横舱壁 (Transverse Watertight Bulkhead)", "防荡横舱壁 (Transverse Wash Bulkhead)"],
            state="readonly"
        )
        self.cb_trans_bhd_type.set("水密横舱壁 (Transverse Watertight Bulkhead)")
        self.cb_trans_bhd_type.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_long, text="防荡横舱壁数量 n_WT:").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_n_wt = ctk.CTkEntry(card_long)
        self.entry_n_wt.insert(0, "0")
        self.entry_n_wt.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_long, text="横舱壁有效折减系数 α_WT (0~1):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_alpha_wt = ctk.CTkEntry(card_long)
        self.entry_alpha_wt.insert(0, "0.0")
        self.entry_alpha_wt.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_long, text="强肋骨数量 n_wf:").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.entry_n_wf = ctk.CTkEntry(card_long)
        self.entry_n_wf.insert(0, "0")
        self.entry_n_wf.grid(row=4, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_long, text="强肋骨有效折减系数 α_wf (0~1):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        self.entry_alpha_wf = ctk.CTkEntry(card_long)
        self.entry_alpha_wf.insert(0, "0.0")
        self.entry_alpha_wf.grid(row=5, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_long, text="强肋骨距横舱壁距离 s_wf (m):").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        self.entry_s_wf = ctk.CTkEntry(card_long)
        self.entry_s_wf.insert(0, "1.5")
        self.entry_s_wf.grid(row=6, column=1, sticky="ew", padx=8, pady=(4, 8))

        # ----------------- 卡片 3: 横向纵舱壁与纵桁参数 -----------------
        card_trans = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card_trans.pack(fill=tk.X, expand=True, padx=6, pady=6)
        card_trans.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card_trans,
            text="【3. 横向晃荡防荡构件参数 (Table 2)】",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        ctk.CTkLabel(card_trans, text="纵舱壁密闭性质:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.cb_long_bhd_type = ctk.CTkComboBox(
            card_trans,
            values=["水密纵舱壁 (Longitudinal Watertight Bulkhead)", "防荡纵舱壁 (Longitudinal Wash Bulkhead)"],
            state="readonly"
        )
        self.cb_long_bhd_type.set("水密纵舱壁 (Longitudinal Watertight Bulkhead)")
        self.cb_long_bhd_type.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_trans, text="防荡纵舱壁数量 n_WL:").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_n_wl = ctk.CTkEntry(card_trans)
        self.entry_n_wl.insert(0, "0")
        self.entry_n_wl.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_trans, text="纵舱壁有效折减系数 α_WL (0~1):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_alpha_wl = ctk.CTkEntry(card_trans)
        self.entry_alpha_wl.insert(0, "0.0")
        self.entry_alpha_wl.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_trans, text="纵桁数量 n_grd:").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.entry_n_grd = ctk.CTkEntry(card_trans)
        self.entry_n_grd.insert(0, "0")
        self.entry_n_grd.grid(row=4, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_trans, text="纵桁有效折减系数 α_grd (0~1):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        self.entry_alpha_grd = ctk.CTkEntry(card_trans)
        self.entry_alpha_grd.insert(0, "0.0")
        self.entry_alpha_grd.grid(row=5, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(card_trans, text="纵桁距纵舱壁距离 s_grd (m):").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        self.entry_s_grd = ctk.CTkEntry(card_trans)
        self.entry_s_grd.insert(0, "1.5")
        self.entry_s_grd.grid(row=6, column=1, sticky="ew", padx=8, pady=(4, 8))

        # ----------------- 卡片 4: 高度剖面与几何离散表格 -----------------
        card_profile = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        card_profile.pack(fill=tk.X, expand=True, padx=6, pady=6)
        card_profile.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_profile,
            text="【4. 装载高度与舱室尺度剖面 (Filling Heights & Geometry)】",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))

        ctk.CTkLabel(
            card_profile,
            text="规范要求在 0.05 htk ~ 0.95 htk 范围内扫描不同装载高度，可快速生成或双击修改各高度尺寸:",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        ).grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))

        # 快速生成配置行
        gen_frame = ctk.CTkFrame(card_profile, fg_color="transparent")
        gen_frame.grid(row=2, column=0, sticky="ew", padx=8, pady=4)
        gen_frame.columnconfigure(1, weight=1)
        gen_frame.columnconfigure(3, weight=1)

        ctk.CTkLabel(gen_frame, text="参考长度 l_tk:").grid(row=0, column=0, padx=4)
        self.entry_quick_l = ctk.CTkEntry(gen_frame, width=65)
        self.entry_quick_l.insert(0, "20.0")
        self.entry_quick_l.grid(row=0, column=1, padx=4, sticky="ew")

        ctk.CTkLabel(gen_frame, text="参考宽度 b_tk:").grid(row=0, column=2, padx=4)
        self.entry_quick_b = ctk.CTkEntry(gen_frame, width=65)
        self.entry_quick_b.insert(0, "14.0")
        self.entry_quick_b.grid(row=0, column=3, padx=4, sticky="ew")

        btn_auto_grid = ctk.CTkButton(
            gen_frame,
            text="⚡ 自动生成网格 (0.05~0.95)",
            width=150,
            command=self._generate_standard_profile_grid
        )
        btn_auto_grid.grid(row=0, column=4, padx=6)

        # 表格展示区 (Treeview)
        tree_container = ctk.CTkFrame(card_profile)
        tree_container.grid(row=3, column=0, sticky="nsew", padx=8, pady=6)
        tree_container.columnconfigure(0, weight=1)
        tree_container.rowconfigure(0, weight=1)

        cols = ("ratio", "h_fill", "l_tk_h", "b_tk_h")
        self.geom_tree = ttk.Treeview(tree_container, columns=cols, show="headings", height=8, selectmode="browse")
        self.geom_tree.heading("ratio", text="高度比 h/htk")
        self.geom_tree.heading("h_fill", text="装载高度 h (m)")
        self.geom_tree.heading("l_tk_h", text="液舱长度 l_tk (m)")
        self.geom_tree.heading("b_tk_h", text="液舱宽度 b_tk (m)")

        self.geom_tree.column("ratio", width=95, anchor="center")
        self.geom_tree.column("h_fill", width=110, anchor="center")
        self.geom_tree.column("l_tk_h", width=120, anchor="center")
        self.geom_tree.column("b_tk_h", width=120, anchor="center")

        tree_sb = ctk.CTkScrollbar(tree_container, orientation="vertical", command=self.geom_tree.yview)
        self.geom_tree.configure(yscrollcommand=tree_sb.set)
        self.geom_tree.grid(row=0, column=0, sticky="nsew")
        tree_sb.grid(row=0, column=1, sticky="ns")

        self.geom_tree.bind("<Double-1>", self._on_tree_double_click)

        # 表格操作行
        tbl_ops = ctk.CTkFrame(card_profile, fg_color="transparent")
        tbl_ops.grid(row=4, column=0, sticky="ew", padx=8, pady=(4, 10))
        btn_add = ctk.CTkButton(tbl_ops, text="➕ 增加高度", width=80, height=26, command=self._add_profile_point)
        btn_add.pack(side="left", padx=4)
        btn_edit = ctk.CTkButton(tbl_ops, text="✏️ 修改选中行", width=90, height=26, command=self._edit_selected_point)
        btn_edit.pack(side="left", padx=4)
        btn_del = ctk.CTkButton(tbl_ops, text="➖ 删除选中", width=80, height=26, command=self._delete_profile_point)
        btn_del.pack(side="left", padx=4)
        btn_clear = ctk.CTkButton(tbl_ops, text="🔄 清空表格", width=75, height=26, command=self._clear_profile_grid)
        btn_clear.pack(side="right", padx=4)

        # 初始填入默认网格
        self._generate_standard_profile_grid()

    # ------------------------------------------------------------------------
    def _build_result_card(self, parent=None):
        parent = parent or self
        self.out_frame = ctk.CTkScrollableFrame(parent, width=800, corner_radius=10, label_text="📊 晃荡载荷计算结论 (Results & Envelope)")
        self.out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.out_frame.columnconfigure(0, weight=1)
        out_frame = self.out_frame

        if hasattr(self, "h_scroll") and hasattr(self, "in_frame"):
            _enable_shift_hscroll(self.h_scroll, self.in_frame, self.out_frame)

        # 核心包络结果徽章
        self.badge_long = ctk.CTkLabel(
            out_frame,
            text="纵向晃荡: 等待计算...",
            corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"),
            text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            height=42,
            wraplength=480
        )
        self.badge_long.pack(fill=tk.X, padx=10, pady=(6, 4))

        self.badge_trans = ctk.CTkLabel(
            out_frame,
            text="横向晃荡: 等待计算...",
            corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"),
            text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            height=42,
            wraplength=480
        )
        self.badge_trans.pack(fill=tk.X, padx=10, pady=4)

        # 判据警告信息条
        self.badge_status = ctk.CTkLabel(
            out_frame,
            text="规范状态: 待评估",
            corner_radius=10,
            fg_color=("#f8fafc", "#21252b"),
            text_color=("#334155", "#cbd5e1"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            wraplength=480
        )
        self.badge_status.pack(fill=tk.X, padx=10, pady=4)

        # 大型液舱特别提醒横幅与跳转按钮容器 (默认隐藏，只有需要时才显示，绝不留出多余空白)
        self.notice_frame = ctk.CTkFrame(out_frame, corner_radius=8, fg_color="transparent")
        self.banner_large_tank = ctk.CTkLabel(
            self.notice_frame,
            text="",
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            justify="center",
            wraplength=460
        )
        self.banner_large_tank.pack(fill=tk.X, pady=(2, 4))

        self.btn_jump_large_tank = ctk.CTkButton(
            self.notice_frame,
            text="👉 前往【大型液舱冲击压力计算】子树校核",
            height=34,
            fg_color="#e65100",
            hover_color="#bf360c",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._jump_to_large_tank_impact
        )
        self.btn_jump_large_tank.pack(pady=(0, 4))
        # 初始时不 pack self.notice_frame，完全不占用空间

        # 各高度计算扫频结果表 (Sweep Treeview)
        sweep_box = ctk.CTkFrame(out_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        sweep_box.pack(fill=tk.X, padx=10, pady=6)

        ctk.CTkLabel(
            sweep_box,
            text="【不同装载高度扫频明细表 (Sweep Results)】",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 4))

        tree_wrap = ctk.CTkFrame(sweep_box, fg_color="transparent")
        tree_wrap.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        tree_wrap.columnconfigure(0, weight=1)
        tree_wrap.rowconfigure(0, weight=1)

        res_cols = ("ratio", "h_fill", "f_slh", "l_slh", "P_l", "b_slh", "P_t")
        self.res_tree = ttk.Treeview(tree_wrap, columns=res_cols, show="headings", height=8, selectmode="browse")
        self.res_tree.heading("ratio", text="h/htk")
        self.res_tree.heading("h_fill", text="h (m)")
        self.res_tree.heading("f_slh", text="f_slh")
        self.res_tree.heading("l_slh", text="l_slh (m)")
        self.res_tree.heading("P_l", text="P_slh-l (kN/m²)")
        self.res_tree.heading("b_slh", text="b_slh (m)")
        self.res_tree.heading("P_t", text="P_slh-t (kN/m²)")

        self.res_tree.column("ratio", width=55, anchor="center")
        self.res_tree.column("h_fill", width=60, anchor="center")
        self.res_tree.column("f_slh", width=60, anchor="center")
        self.res_tree.column("l_slh", width=70, anchor="center")
        self.res_tree.column("P_l", width=105, anchor="center")
        self.res_tree.column("b_slh", width=70, anchor="center")
        self.res_tree.column("P_t", width=105, anchor="center")

        res_sb_y = ctk.CTkScrollbar(tree_wrap, orientation="vertical", command=self.res_tree.yview)
        res_sb_x = ctk.CTkScrollbar(tree_wrap, orientation="horizontal", command=self.res_tree.xview)
        self.res_tree.configure(yscrollcommand=res_sb_y.set, xscrollcommand=res_sb_x.set)

        self.res_tree.grid(row=0, column=0, sticky="nsew")
        res_sb_y.grid(row=0, column=1, sticky="ns")
        res_sb_x.grid(row=1, column=0, sticky="ew")

        # 详细计算书输出卡片
        self.lbl_report_title = ctk.CTkLabel(
            out_frame,
            text="【设计晃荡载荷评估计算书 (Calculation Report)】",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_report_title.pack(anchor="w", padx=10, pady=(8, 2))

        self.report_box = ctk.CTkTextbox(out_frame, height=240, font=ctk.CTkFont(family="Consolas", size=13))
        self.report_box.pack(fill=tk.X, padx=10, pady=4)

        btn_copy = ctk.CTkButton(
            out_frame,
            text="📋 复制晃荡计算书",
            width=160,
            command=self._copy_results
        )
        btn_copy.pack(pady=(4, 10))

    # ------------------------------------------------------------------------
    # 辅助功能: 表格操作与同步
    # ------------------------------------------------------------------------
    def _sync_l_from_app(self):
        root = self.winfo_toplevel()
        if hasattr(root, "l_var"):
            val = root.l_var.get()
            self.entry_l.delete(0, tk.END)
            self.entry_l.insert(0, f"{val:.1f}")
            messagebox.showinfo("同步成功", f"已从主程序全局参数同步船长 L = {val:.1f} m！")
        else:
            messagebox.showinfo("提示", "当前运行模式为主程序外部或未检测到全局船长参数。")

    def _on_high_density_toggle(self):
        """局部高密度液货校核复选框切换事件驱动 (Sec. 1.2.1)"""
        if hasattr(self, "var_high_density") and self.var_high_density.get():
            self.frame_high_density.grid(row=9, column=0, columnspan=2, sticky="ew", padx=8, pady=(2, 6))
            self._update_hpart_hint()
        else:
            if hasattr(self, "frame_high_density"):
                self.frame_high_density.grid_remove()

    def _update_hpart_hint(self, *args):
        """更新局部最大允许装载高度 h_part 的即时提示 (Sec. 1.2.1)"""
        if not hasattr(self, "lbl_hpart_hint"):
            return
        try:
            htk = float(self.entry_htk.get())
            rho_l = float(self.entry_rhol.get())
            rho_part = float(self.entry_rhopart.get())
            f_cd = float(self.entry_fcd.get())
            h_part = calculate_h_part(htk, rho_l, rho_part, f_cd)
            ratio = (h_part / htk * 100) if htk > 0 else 0
            self.lbl_hpart_hint.configure(
                text=f"• 规范允许最大局部装载高度限制: h_part = {h_part:.2f} m ({ratio:.1f}% htk)"
            )
        except Exception:
            self.lbl_hpart_hint.configure(
                text="• 规范允许最大局部装载高度限制: h_part = (htk · ρL · f_CD) / ρpart"
            )

    def _show_fcd_help(self):
        """展示 DNV 规范 Sec.6 [1.2.1] 关于 f_CD 的定义并支持快捷填入"""
        def _on_pick(val: str):
            self.entry_fcd.delete(0, tk.END)
            self.entry_fcd.insert(0, val)
            self._update_hpart_hint()

        FcdHelpDialog(self, on_select_callback=_on_pick)

    def _clear_profile_grid(self):
        for item in self.geom_tree.get_children():
            self.geom_tree.delete(item)

    def _generate_standard_profile_grid(self):
        """
        自动生成装载高度网格:
          - 若未勾选局部高密度: 按常规无限制装载生成 0.05 ~ 0.95 htk 全部 19 个高度点；
          - 若勾选局部高密度: 根据 Sec. 1.2.1 限制，生成 h <= h_part 范围内的网格点，并自动追加 h_part 边界点。
        """
        try:
            htk = float(self.entry_htk.get())
            l_val = float(self.entry_quick_l.get())
            b_val = float(self.entry_quick_b.get())
        except Exception:
            htk = 15.0
            l_val = 20.0
            b_val = 14.0

        is_high = self.var_high_density.get() if hasattr(self, "var_high_density") else False
        h_part = htk
        if is_high:
            try:
                rho_l = float(self.entry_rhol.get())
                rho_part = float(self.entry_rhopart.get())
                f_cd = float(self.entry_fcd.get())
                h_part = calculate_h_part(htk, rho_l, rho_part, f_cd)
            except Exception:
                h_part = htk

        self._clear_profile_grid()
        added_h = []
        for i in range(1, 20):
            ratio = round(i * 0.05, 2)
            h_fill = round(ratio * htk, 3)
            if is_high:
                if h_fill <= h_part + 1e-4:
                    self.geom_tree.insert("", "end", values=(f"{ratio:.2f}", f"{h_fill:.2f}", f"{l_val:.2f}", f"{b_val:.2f}"))
                    added_h.append(h_fill)
            else:
                self.geom_tree.insert("", "end", values=(f"{ratio:.2f}", f"{h_fill:.2f}", f"{l_val:.2f}", f"{b_val:.2f}"))
                added_h.append(h_fill)

        # 若为局部高密度且 h_part < 0.95 htk，追加 h_part 极值高度点
        if is_high and h_part < 0.95 * htk:
            if not any(abs(h - h_part) < 0.02 for h in added_h):
                r_part = h_part / htk if htk > 0 else 0
                self.geom_tree.insert("", "end", values=(f"{r_part:.2f}", f"{h_part:.2f}", f"{l_val:.2f}", f"{b_val:.2f}"))

    def _add_profile_point(self):
        try:
            htk = float(self.entry_htk.get())
        except Exception:
            htk = 15.0
        h_str = simpledialog.askstring("新增高度点", "请输入装载高度 h_fill (m):", parent=self)
        if not h_str:
            return
        try:
            h_val = float(h_str)
            ratio = h_val / htk
            l_val = float(self.entry_quick_l.get())
            b_val = float(self.entry_quick_b.get())
            self.geom_tree.insert("", "end", values=(f"{ratio:.2f}", f"{h_val:.2f}", f"{l_val:.2f}", f"{b_val:.2f}"))
        except Exception as e:
            messagebox.showerror("输入错误", f"输入数值格式有误: {e}")

    def _delete_profile_point(self):
        selected = self.geom_tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先在表格中选中要删除的行。")
            return
        for s in selected:
            self.geom_tree.delete(s)

    def _edit_selected_point(self):
        selected = self.geom_tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先在表格中选中要修改的行。")
            return
        item_id = selected[0]
        self._edit_row_popup(item_id)

    def _on_tree_double_click(self, event):
        item_id = self.geom_tree.identify_row(event.y)
        if item_id:
            self._edit_row_popup(item_id)

    def _edit_row_popup(self, item_id):
        vals = self.geom_tree.item(item_id, "values")
        if not vals:
            return
        ratio_str, h_str, l_str, b_str = vals

        top = ctk.CTkToplevel(self) if CTK_AVAILABLE else tk.Toplevel(self)
        top.title("修改高度处液舱尺寸")
        top.geometry("320, 240")
        top.attributes("-topmost", True)

        ctk.CTkLabel(top, text=f"装载高度: {h_str} m ({ratio_str} htk)", font=ctk.CTkFont(weight="bold")).pack(pady=10)

        f = ctk.CTkFrame(top, fg_color="transparent")
        f.pack(pady=5)
        ctk.CTkLabel(f, text="液舱长度 l_tk (m):").grid(row=0, column=0, padx=6, pady=6)
        e_l = ctk.CTkEntry(f, width=100)
        e_l.insert(0, l_str)
        e_l.grid(row=0, column=1, padx=6, pady=6)

        ctk.CTkLabel(f, text="液舱宽度 b_tk (m):").grid(row=1, column=0, padx=6, pady=6)
        e_b = ctk.CTkEntry(f, width=100)
        e_b.insert(0, b_str)
        e_b.grid(row=1, column=1, padx=6, pady=6)

        def _save():
            try:
                nl = float(e_l.get())
                nb = float(e_b.get())
                self.geom_tree.item(item_id, values=(ratio_str, h_str, f"{nl:.2f}", f"{nb:.2f}"))
                top.destroy()
            except Exception as ex:
                messagebox.showerror("格式错误", f"输入数值格式有误: {ex}", parent=top)

        ctk.CTkButton(top, text="保存修改", width=120, command=_save).pack(pady=15)

    def _extract_discrete_geometry(self) -> List[Tuple[float, float, float]]:
        points: List[Tuple[float, float, float]] = []
        for item in self.geom_tree.get_children():
            vals = self.geom_tree.item(item, "values")
            if vals and len(vals) >= 4:
                try:
                    h_val = float(vals[1])
                    l_val = float(vals[2])
                    b_val = float(vals[3])
                    points.append((h_val, l_val, b_val))
                except ValueError:
                    pass
        return points

    # ------------------------------------------------------------------------
    # 3. 核心计算调度
    # ------------------------------------------------------------------------
    def calculate(self, show_dialog: bool = False):
        """统一计算入口，供下游模块 (大液舱冲击、晃荡构件校核) 与配置导入自动调用"""
        self._calculate_sloshing(show_dialog=show_dialog)

    def _calculate_sloshing(self, show_dialog: bool = True):
        try:
            L_ship = float(self.entry_l.get())
            B_ship = float(self.entry_b.get())
            GM = float(self.entry_gm.get())
            h_tk = float(self.entry_htk.get())
            V_tk = float(self.entry_vtk.get())
            rho_L = float(self.entry_rhol.get())

            is_high_density = self.var_high_density.get() if hasattr(self, "var_high_density") else False
            if is_high_density:
                try:
                    rho_part = float(self.entry_rhopart.get())
                except Exception:
                    rho_part = 1.25
                try:
                    f_cd = float(self.entry_fcd.get())
                except Exception:
                    f_cd = 1.0
            else:
                rho_part = rho_L
                f_cd = 1.0

            tank_type_sel = self.cb_tank_type.get()
            tank_type = "small" if "小型" in tank_type_sel else "conventional"

            is_trans_wash = "防荡" in self.cb_trans_bhd_type.get()
            n_WT = int(float(self.entry_n_wt.get()))
            alpha_WT = float(self.entry_alpha_wt.get())
            n_wf = int(float(self.entry_n_wf.get()))
            alpha_wf = float(self.entry_alpha_wf.get())
            s_wf = float(self.entry_s_wf.get())

            is_long_wash = "防荡" in self.cb_long_bhd_type.get()
            n_WL = int(float(self.entry_n_wl.get()))
            alpha_WL = float(self.entry_alpha_wl.get())
            n_grd = int(float(self.entry_n_grd.get()))
            alpha_grd = float(self.entry_alpha_grd.get())
            s_grd = float(self.entry_s_grd.get())

            discrete_points = self._extract_discrete_geometry()
            if not discrete_points:
                self._generate_standard_profile_grid()
                discrete_points = self._extract_discrete_geometry()

            # 调用核心算法
            res = evaluate_full_sloshing_load(
                L_ship=L_ship,
                B_ship=B_ship,
                GM=GM,
                h_tk=h_tk,
                V_tk=V_tk,
                tank_type=tank_type,
                rho_L=rho_L,
                rho_part=rho_part,
                f_cd=f_cd,
                is_high_density=is_high_density,
                n_WT=n_WT,
                alpha_WT=alpha_WT,
                n_wf=n_wf,
                alpha_wf=alpha_wf,
                s_wf=s_wf,
                is_trans_wash=is_trans_wash,
                n_WL=n_WL,
                alpha_WL=alpha_WL,
                n_grd=n_grd,
                alpha_grd=alpha_grd,
                s_grd=s_grd,
                is_long_wash=is_long_wash,
                discrete_geometry=discrete_points
            )
            self.last_result = res

            # 更新 UI 结果
            self._display_results(res)

        except Exception as e:
            if show_dialog:
                try:
                    messagebox.showerror("计算失败", f"输入参数或计算过程中发生异常:\n{e}")
                except Exception:
                    pass

    def _display_results(self, res: SloshingSummaryResult):
        density_tag = f"高密度局部校核 ρpart={res.rho_slh:.3f}" if res.is_high_density else f"标准密度校核 ρL={res.rho_slh:.3f}"

        # 1. 纵向压力徽章
        if res.long_exempted:
            self.badge_long.configure(
                text=f"纵向晃荡 ({density_tag}): 免除计算 (l_slh < 0.03L) 取下限 P_slh-min = {res.P_slh_min:.1f} kN/m²",
                fg_color=("#16a34a", "#15803d"), text_color="#ffffff"  # 绿色免除
            )
        else:
            h_desc = f"限制高度 h={res.critical_hfill_l:.2f}m (<=h_part={res.h_part:.2f}m)" if res.is_high_density else f"危险高度 h={res.critical_hfill_l:.2f}m"
            self.badge_long.configure(
                text=f"纵向晃荡 ({density_tag}): 最大 P_slh-l = {res.P_slh_l_max:.2f} kN/m² ({h_desc}), 构件腹板 P_wf={res.P_slh_wf:.2f} kN/m²",
                fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"  # 蓝色
            )

        # 2. 横向压力徽章
        if res.trans_exempted:
            self.badge_trans.configure(
                text=f"横向晃荡 ({density_tag}): 免除计算 (b_slh < 0.32B) 取下限 P_slh-min = {res.P_slh_min:.1f} kN/m²",
                fg_color=("#16a34a", "#15803d"), text_color="#ffffff"  # 绿色免除
            )
        else:
            h_desc = f"限制高度 h={res.critical_hfill_t:.2f}m (<=h_part={res.h_part:.2f}m)" if res.is_high_density else f"危险高度 h={res.critical_hfill_t:.2f}m"
            self.badge_trans.configure(
                text=f"横向晃荡 ({density_tag}): 最大 P_slh-t = {res.P_slh_t_max:.2f} kN/m² ({h_desc}), 纵桁腹板 P_grd={res.P_slh_grd:.2f} kN/m²",
                fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"  # 蓝色
            )

        # 3. 规范判定状态徽章
        status_items = []
        if res.is_high_density:
            if getattr(res, "exceeded_h_part_points", None):
                status_items.append(f"⚠️【局部高密度超限提示】检测到表格存在超过规范最大允许装载高度 h_part = {res.h_part:.2f} m 的工况，规范禁止该高度装载高密度液货，设计包络载荷已按 h <= h_part 取值。")
            else:
                status_items.append(f"🔒【局部高密度装载合规】所有计算装载高度均在规范限制范围 h <= h_part = {res.h_part:.2f} m 内。")
        else:
            status_items.append("🌐【标准密度装载】按货物密度 ρL 计算，全装载高度无限制 (Unrestricted filling height)。")

        if res.long_exempted and res.trans_exempted:
            status_items.append("✅ 纵向与横向均符合免除准则 (按最小压力设计)")
        if res.liquid_impact_required:
            status_items.append("⚠️ 满足大尺度液舱判据 (0.13L < l_slh ≤ 0.16L 或 b_slh > 0.56B)！请按照大型液舱校核！")
            self.banner_large_tank.configure(
                text="⚠️【规范特别提示】本液舱满足大型液舱适用判据 (0.13 L < l_slh ≤ 0.16 L 或 b_slh > 0.56 B)！\n规范要求请按照大型液舱校核冲击压力与液体晃荡共振！",
                fg_color=("#ffccbc", "#bf360c"),
                text_color=("#b71c1c", "#ffffff")
            )
            self.notice_frame.pack(fill=tk.X, padx=10, pady=4, after=self.badge_status)
        else:
            self.notice_frame.pack_forget()

        if res.special_consideration:
            status_items.append("🚨 l_slh > 0.16L，需按专门分析考虑 (Special consideration)！")

        self.badge_status.configure(text="\n".join(status_items))

        # 4. 刷新扫频明细表格
        for item in self.res_tree.get_children():
            self.res_tree.delete(item)

        for pt in res.profile_points:
            p_l_text = f"{pt.P_slh_l_eff:.2f}"
            p_t_text = f"{pt.P_slh_t_eff:.2f}"
            if res.is_high_density and not getattr(pt, "is_permissible", True):
                p_l_text += " ⚠️超限"
                p_t_text += " ⚠️超限"
            self.res_tree.insert(
                "", "end",
                values=(
                    f"{pt.ratio:.2f}",
                    f"{pt.h_fill:.2f}",
                    f"{pt.f_slh:.3f}",
                    f"{pt.l_slh:.2f}",
                    p_l_text,
                    f"{pt.b_slh:.2f}",
                    p_t_text
                )
            )

        # 5. 组装详细计算书
        report_lines = [
            "=" * 70,
            "       DNV 规范液舱晃荡设计载荷评估计算书 (Sloshing Load Assessment)",
            "=" * 70,
            f"【1. 输入主要参数】",
            f"  • 船长 L: {res.L_ship:.2f} m, 船宽 B: {res.B_ship:.2f} m, 初稳性高 GM: {res.GM:.2f} m",
            f"  • 液舱高度 htk: {res.h_tk:.2f} m, 容积 Vtk: {res.V_tk:.1f} m³",
            f"  • 装载工况模式: {'局部高密度液货校核 (Partial filling with high liquid density ρpart)' if res.is_high_density else '标准货油/常规无限制装载 (Unrestricted filling height for ρL)'}",
            f"  • 计算采用液体密度 ρ_slh: {res.rho_slh:.3f} t/m³ (标准密度 ρL={res.rho_L:.3f} t/m³)",
            f"  • 最大允许局部装载高度 h_part: {res.h_part:.2f} m ({'受 Sec. 1.2.1 限制, 高密度液体仅允许装载至此高度' if res.is_high_density else '未启用局部高密度校核, 全高度无限制'})",
            f"  • 规范最小晃荡压力下限 P_slh-min: {res.P_slh_min:.1f} kN/m²",
            "",
            f"【2. 纵向晃荡载荷计算 (Longitudinal Sloshing)】",
            f"  • 危险装载高度: h_fill = {res.critical_hfill_l:.2f} m ({res.critical_ratio_l:.2f} htk)",
            f"  • 纵向免除判定 (Sec. 1.1.2): {'免除计算 (l_slh < 0.03 L)' if res.long_exempted else '不满足免除，必须校核'}",
            f"  • 舱壁设计最大纵向晃荡压力 P_slh-l: {res.P_slh_l_max:.2f} kN/m²",
            f"  • 邻近横舱壁强肋骨腹板压力 P_slh-wf (s_wf={res.s_wf:.2f}m): {res.P_slh_wf:.2f} kN/m²",
            "",
            f"【3. 横向晃荡载荷计算 (Transverse Sloshing)】",
            f"  • 危险装载高度: h_fill = {res.critical_hfill_t:.2f} m ({res.critical_ratio_t:.2f} htk)",
            f"  • 横向免除判定 (Sec. 1.1.2): {'免除计算 (b_slh < 0.32 B)' if res.trans_exempted else '不满足免除，必须校核'}",
            f"  • 纵壁设计最大横向晃荡压力 P_slh-t: {res.P_slh_t_max:.2f} kN/m²",
            f"  • 邻近纵舱壁纵桁腹板压力 P_slh-grd (s_grd={res.s_grd:.2f}m): {res.P_slh_grd:.2f} kN/m²",
            "",
            f"【4. 规范判据与预警提示】",
        ]
        if res.warnings:
            for w in res.warnings:
                report_lines.append(f"  • {w}")
        else:
            report_lines.append("  • 本液舱设计符合规范常规要求，无附加限制条件。")

        report_lines.extend([
            "=" * 70,
            "报告生成完成。"
        ])

        self.report_box.delete("1.0", tk.END)
        self.report_box.insert(tk.END, "\n".join(report_lines))
        self.report_box.see("1.0")

    def _copy_results(self):
        text = self.report_box.get("1.0", tk.END).strip()
        if not text:
            messagebox.showinfo("提示", "当前暂无计算书内容，请先执行计算。")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("复制成功", "晃荡载荷计算书已复制到系统剪贴板！")

    def _jump_to_large_tank_impact(self):
        root = self.winfo_toplevel()
        if hasattr(root, "show_page"):
            root.show_page("large_tank_impact")
        else:
            messagebox.showinfo("提示", "已检测到大液舱适用条件，请在主导航树中选择【大型液舱冲击压力】进行校核！")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前液舱晃荡压力计算面板的所有输入参数"""
        return {
            "L_ship": self.entry_l.get(),
            "B_ship": self.entry_b.get(),
            "GM": self.entry_gm.get(),
            "h_tk": self.entry_htk.get(),
            "V_tk": self.entry_vtk.get(),
            "rho_L": self.entry_rhol.get(),
            "is_high_density": self.var_high_density.get() if hasattr(self, "var_high_density") else False,
            "rho_part": self.entry_rhopart.get(),
            "f_cd": self.entry_fcd.get(),
            "tank_type": self.cb_tank_type.get(),
            "trans_bhd_type": self.cb_trans_bhd_type.get(),
            "n_wt": self.entry_n_wt.get(),
            "alpha_wt": self.entry_alpha_wt.get(),
            "n_wf": self.entry_n_wf.get(),
            "alpha_wf": self.entry_alpha_wf.get(),
            "s_wf": self.entry_s_wf.get(),
            "long_bhd_type": self.cb_long_bhd_type.get(),
            "n_wl": self.entry_n_wl.get(),
            "alpha_wl": self.entry_alpha_wl.get(),
            "n_grd": self.entry_n_grd.get(),
            "alpha_grd": self.entry_alpha_grd.get(),
            "s_grd": self.entry_s_grd.get(),
            "quick_l": self.entry_quick_l.get(),
            "quick_b": self.entry_quick_b.get(),
            "profile_grid": [
                list(self.geom_tree.item(item, "values"))
                for item in self.geom_tree.get_children()
                if self.geom_tree.item(item, "values")
            ],
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复液舱晃荡压力面板的输入参数，并自动触发计算"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "L_ship" in data: _set_entry(self.entry_l, data["L_ship"])
        if "B_ship" in data: _set_entry(self.entry_b, data["B_ship"])
        if "GM" in data: _set_entry(self.entry_gm, data["GM"])
        if "h_tk" in data: _set_entry(self.entry_htk, data["h_tk"])
        if "V_tk" in data: _set_entry(self.entry_vtk, data["V_tk"])
        if "rho_L" in data: _set_entry(self.entry_rhol, data["rho_L"])
        if "is_high_density" in data and hasattr(self, "var_high_density"):
            self.var_high_density.set(bool(data["is_high_density"]))
            self._on_high_density_toggle()
        if "rho_part" in data: _set_entry(self.entry_rhopart, data["rho_part"])
        if "f_cd" in data: _set_entry(self.entry_fcd, data["f_cd"])
        if "tank_type" in data: self.cb_tank_type.set(str(data["tank_type"]))
        if "trans_bhd_type" in data: self.cb_trans_bhd_type.set(str(data["trans_bhd_type"]))
        if "n_wt" in data: _set_entry(self.entry_n_wt, data["n_wt"])
        if "alpha_wt" in data: _set_entry(self.entry_alpha_wt, data["alpha_wt"])
        if "n_wf" in data: _set_entry(self.entry_n_wf, data["n_wf"])
        if "alpha_wf" in data: _set_entry(self.entry_alpha_wf, data["alpha_wf"])
        if "s_wf" in data: _set_entry(self.entry_s_wf, data["s_wf"])
        if "long_bhd_type" in data: self.cb_long_bhd_type.set(str(data["long_bhd_type"]))
        if "n_wl" in data: _set_entry(self.entry_n_wl, data["n_wl"])
        if "alpha_wl" in data: _set_entry(self.entry_alpha_wl, data["alpha_wl"])
        if "n_grd" in data: _set_entry(self.entry_n_grd, data["n_grd"])
        if "alpha_grd" in data: _set_entry(self.entry_alpha_grd, data["alpha_grd"])
        if "s_grd" in data: _set_entry(self.entry_s_grd, data["s_grd"])
        if "quick_l" in data: _set_entry(self.entry_quick_l, data["quick_l"])
        if "quick_b" in data: _set_entry(self.entry_quick_b, data["quick_b"])
        if "profile_grid" in data and isinstance(data["profile_grid"], list) and len(data["profile_grid"]) > 0:
            self._clear_profile_grid()
            for row in data["profile_grid"]:
                if len(row) >= 4:
                    self.geom_tree.insert("", "end", values=tuple(row[:4]))
        elif "h_tk" in data or "quick_l" in data or "quick_b" in data:
            self._generate_standard_profile_grid()
        try:
            self.calculate()
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局船长 L、船宽 B 与 GM 并重算"""
        if not isinstance(params, dict):
            return
        from apps.desktop_gui.data_bus import safe_set_entry, safe_float
        if "L" in params and hasattr(self, "entry_l"):
            safe_set_entry(self.entry_l, params.get("L"), readonly=True)
        if "B" in params and hasattr(self, "entry_b"):
            safe_set_entry(self.entry_b, params.get("B"), readonly=True)
            b_val = safe_float(params.get("B"), 32.0)
            gm_val = params.get("GM")
            if gm_val is not None:
                safe_set_entry(self.entry_gm, gm_val)
            elif hasattr(self, "entry_gm") and b_val > 0:
                calc_gm = max(0.05 * b_val, 0.07 * b_val)
                safe_set_entry(self.entry_gm, f"{calc_gm:.2f}")
        self.calculate()


# ============================================================================
# 独立调试运行入口 (Standalone Debug Runner)
# ============================================================================
if __name__ == '__main__':
    root = ctk.CTk() if CTK_AVAILABLE else tk.Tk()
    root.title("液舱晃荡载荷计算模块调试 (Sloshing Load Standalone Test)")
    root.geometry("1180, 820")

    frame = SloshingPressureFrame(root)
    frame.pack(fill=tk.BOTH, expand=True)

    root.mainloop()
