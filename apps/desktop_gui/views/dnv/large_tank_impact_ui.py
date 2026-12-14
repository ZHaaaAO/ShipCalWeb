"""
大型液舱冲击压力计算 UI 模块 (Large Tank Impact Pressure UI Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [2.4] 及 sloshing_and_liquid_impact_part2.docx
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - LargeTankImpactFrame: 大型液舱冲击压力计算 (Level 3 子页面 2)
       包含:
         - 适用条件判断 (L > 100m, 0.13L < l_slh <= 0.16L, b_slh > 0.56B)
         - 液体自然晃荡固有周期 T_l, T_b 计算与船舶共振预警 (Sec. 2.4.2)
         - 载荷计算 1: 液舱上部水平/倾斜表面及相邻垂直壁面冲击压力 P_i-l, P_i-t, P_i-corner (Sec. 2.4.3)
         - 载荷计算 2: 无制荡构件液舱下部垂直与倾斜表面冲击压力 (Sec. 2.4.5 & 2.4.6)
         - 图 7 压力分布与图 8 舱顶甲板分区弹窗图解
  2. 支持独立运行调试入口 if __name__ == '__main__':
"""

import os
import math
import tkinter as tk
from tkinter import messagebox, ttk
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
    from core.rules.dnv.large_tank_impact_rules import (
        LargeTankImpactSummaryResult,
        LiquidResonanceResult,
        UpperImpactPressureResult,
        LowerSmoothImpactPressureResult,
        check_large_tank_application,
        calculate_liquid_natural_period,
        evaluate_liquid_resonance,
        calculate_upper_impact_pressure,
        calculate_lower_smooth_impact_pressure,
        evaluate_large_tank_impact,
        calculate_kr_by_rule,
        calculate_gm_by_rule,
        calculate_f_T,
        calculate_ship_roll_period,
        calculate_ship_pitch_period,
        calculate_upper_magnification_factors,
        calculate_lower_smooth_magnification_factors,
    )
except ImportError:
    from core.rules.dnv.large_tank_impact_rules import (
        LargeTankImpactSummaryResult,
        LiquidResonanceResult,
        UpperImpactPressureResult,
        LowerSmoothImpactPressureResult,
        check_large_tank_application,
        calculate_liquid_natural_period,
        evaluate_liquid_resonance,
        calculate_upper_impact_pressure,
        calculate_lower_smooth_impact_pressure,
        evaluate_large_tank_impact,
        calculate_kr_by_rule,
        calculate_gm_by_rule,
        calculate_f_T,
        calculate_ship_roll_period,
        calculate_ship_pitch_period,
        calculate_upper_magnification_factors,
        calculate_lower_smooth_magnification_factors,
    )


from core.assets import dnv_resource_path


def find_large_tank_asset(filename: str) -> Optional[str]:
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


class KmlKmtHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV Pt.3 Ch.10 Sec.4 [2.4.4] 液舱上部冲击压力放大系数 k_m-l 与 k_m-t 的规范定义与计算"""
    def __init__(self, master=None, L: float = 200.0, B: float = 32.0, GM: float = 2.24,
                 T_lc: float = 11.5, T_sc: float = 11.5, H_tk: float = 0.0, D: float = 19.0,
                 on_apply_callback=None):
        super().__init__(master)
        self.title("DNV 规范上部冲击压力放大系数 km-l 与 km-t 说明 (Sec. 2.4.4)")
        self.geometry("820, 720")
        self.minsize(700, 560)

        self.L = L
        self.B = B
        self.GM = GM
        self.T_lc = T_lc
        self.T_sc = T_sc
        self.H_tk = H_tk
        self.D = D
        self.on_apply_callback = on_apply_callback

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, corner_radius=10)
        scroll.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        scroll.columnconfigure(0, weight=1)

        # 标题
        ctk.CTkLabel(
            scroll,
            text="【DNV Pt.3 Ch.10 Sec.4 [2.4.4] 液舱上部冲击压力放大系数 k_m-l 与 k_m-t】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        # 规范原图展示
        img_path = find_large_tank_asset("kml_kmt_factor_definition.png")
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(740 / w, 240 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="w", padx=8, pady=(0, 10))
            except Exception:
                pass

        # 规范文本说明卡片
        card_desc = ctk.CTkFrame(scroll, corner_radius=8)
        card_desc.pack(fill="x", padx=8, pady=6)
        desc_text = (
            "【1. 规范条款规则 (Rule 2.4.4)】\n"
            "  对于液舱上部板格距基线垂直高度高于最低航海吃水线上方 L/20 的情况，[2.4.3] 所给冲击压力\n"
            "  应乘以以下放大系数 (magnification factors):\n\n"
            "  • 纵向冲击放大系数 (for longitudinal impact):\n"
            "      k_m-l = 1 + 18 · (z_e / L)\n\n"
            "  • 横向冲击放大系数 (for transverse impact):\n"
            "      k_m-t = 1 + 17.5 · [ (z_e · GM) / B² ]\n\n"
            "【2. 符号定义 (where)】\n"
            "  • z_e = max(0 ; z - T_S - L/20)  (m)\n"
            "  • T_S = T_LC (最低航海工况吃水，若未特殊指定取 0.50 T_SC)\n"
            "  • z   = 所考虑的上部板格距基线的垂直高度 (m)\n"
            "  • 注: 若板格高度未达到 T_S + L/20，则 z_e = 0，此时放大系数 k_m-l = 1.0, k_m-t = 1.0。"
        )
        lbl_info = ctk.CTkLabel(card_desc, text=desc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl_info.pack(anchor="w", padx=10, pady=10)

        # 辅助计算与一键填入卡片
        card_calc = ctk.CTkFrame(scroll, corner_radius=8)
        card_calc.pack(fill="x", padx=8, pady=6)
        card_calc.columnconfigure(1, weight=1)

        ctk.CTkLabel(card_calc, text="【3. 依据当前船舶主尺度快捷估算与填入】", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 4))

        T_S = self.T_lc if self.T_lc > 0 else 0.5 * self.T_sc
        thresh_base = T_S + (self.L / 20.0 if self.L > 0 else 0.0)

        ctk.CTkLabel(
            card_calc,
            text=f"当前参数: 船长 L={self.L:.1f}m, 船宽 B={self.B:.1f}m, GM={self.GM:.2f}m\n吃水资料: TS = {T_S:.2f}m, 门槛 L/20 = {self.L/20:.2f}m, 放大界限 (TS + L/20) = {thresh_base:.2f}m",
            font=ctk.CTkFont(size=12),
            text_color=("#1565c0", "#64b5f6"),
            justify="left"
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=2)

        ctk.CTkLabel(card_calc, text="所校核上部板距基线高度 z (m):").grid(row=2, column=0, sticky="w", padx=10, pady=6)
        self.entry_z = ctk.CTkEntry(card_calc, width=120)
        default_z = self.H_tk if self.H_tk > 0 else self.D
        self.entry_z.insert(0, f"{default_z:.2f}")
        self.entry_z.grid(row=2, column=1, sticky="w", padx=4, pady=6)
        self.entry_z.bind("<KeyRelease>", self._recalc_factors)

        self.lbl_calc_res = ctk.CTkLabel(card_calc, text="", font=ctk.CTkFont(family="Consolas", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8"), justify="left")
        self.lbl_calc_res.grid(row=3, column=0, columnspan=3, sticky="w", padx=10, pady=4)

        btn_box = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_box.pack(fill="x", padx=8, pady=(10, 6))

        btn_apply = ctk.CTkButton(
            btn_box, text="✅ 填入计算出的放大系数 (Apply)", fg_color="#1f538d", hover_color="#163e69",
            command=self._apply_calc
        )
        btn_apply.pack(side="left", padx=4)

        btn_reset = ctk.CTkButton(
            btn_box, text="🔄 设为默认标准值 1.0", fg_color="#2FA572", hover_color="#207a52",
            command=self._reset_10
        )
        btn_reset.pack(side="left", padx=4)

        btn_close = ctk.CTkButton(btn_box, text="关闭说明 (Close)", width=90, command=self.destroy)
        btn_close.pack(side="right", padx=4)

        self._recalc_factors()

    def _recalc_factors(self, event=None):
        try:
            z_val = float(self.entry_z.get())
        except Exception:
            self.lbl_calc_res.configure(text="请输入有效的数值高度 z (m)")
            return

        km_l, km_t, ze, thresh = calculate_upper_magnification_factors(
            L=self.L, B=self.B, GM=self.GM, z_panel=z_val, T_lc=self.T_lc, T_sc=self.T_sc
        )
        self.cur_km_l = km_l
        self.cur_km_t = km_t

        if ze > 0:
            status = f"• 板高 z={z_val:.2f}m > 门槛({thresh:.2f}m)，触发放大！\n  有效超高 ze = {ze:.2f} m => km-l = {km_l:.4f}, km-t = {km_t:.4f}"
        else:
            status = f"• 板高 z={z_val:.2f}m ≤ 门槛({thresh:.2f}m)，未超出门槛高度。\n  有效超高 ze = 0.00 m => km-l = 1.0000, km-t = 1.0000 (标准值)"
        self.lbl_calc_res.configure(text=status)

    def _apply_calc(self):
        if hasattr(self, "cur_km_l") and hasattr(self, "cur_km_t") and self.on_apply_callback:
            self.on_apply_callback(f"{self.cur_km_l:.4f}", f"{self.cur_km_t:.4f}")
        self.destroy()

    def _reset_10(self):
        if self.on_apply_callback:
            self.on_apply_callback("1.0", "1.0")
        self.destroy()


class KlKtHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV Pt.3 Ch.10 Sec.4 [2.4.6] 无制荡构件液舱下部冲击压力放大系数 kl 与 kt 的规范定义与计算"""
    def __init__(self, master=None, D: float = 19.0, z_panel: float = 2.0, l_slh: float = 28.0,
                 b_slh: float = 19.0, theta_deg: float = 20.0, phi_deg: float = 5.0):
        super().__init__(master)
        self.title("无制荡构件液舱下部压力放大系数 kl 与 kt 说明")
        self.geometry("820, 720")
        self.minsize(700, 560)

        self.D = D
        self.z_panel = z_panel
        self.l_slh = l_slh
        self.b_slh = b_slh
        self.theta_deg = theta_deg
        self.phi_deg = phi_deg

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, corner_radius=10)
        scroll.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        scroll.columnconfigure(0, weight=1)

        # 标题
        ctk.CTkLabel(
            scroll,
            text="【Pt.3 Ch.10 Sec.4 [2.4.6] 无制荡构件液舱下部冲击压力放大系数 kl 与 kt】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        # 规范原图展示
        img_path = find_large_tank_asset("kl_kt_factor_definition.png")
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(740 / w, 240 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="w", padx=8, pady=(0, 10))
            except Exception:
                pass

        # 规范说明卡片
        card_desc = ctk.CTkFrame(scroll, corner_radius=8)
        card_desc.pack(fill="x", padx=8, pady=6)
        desc_text = (
            "【1. 规范要求】\n"
            "  对于无内部制荡构件且液舱底部高于 D/2 的液舱，[2.4.5] 所给的低装载冲击压力\n"
            "  应乘以以下放大系数 (magnification factors):\n\n"
            "  • 纵向冲击放大系数 (in longitudinal direction):\n"
            "      k_l = [ 1 + (2 · z_i · φ_r) / l_slh ]²\n\n"
            "  • 横向冲击放大系数 (in transverse direction):\n"
            "      k_t = [ 1 + (2 · z_i · θ_r) / b_slh ]²\n\n"
            "【2. 符号定义】\n"
            "  • θ_r = π · θ / 180  (rad)\n"
            "  • φ_r = π · φ / 180  (rad)\n"
            "  • θ, φ = 按 Ch.4 Sec.3 [2.1.1] 及 [2.1.2] 计算或输入的船舶横摇角与纵摇角 (deg)\n"
            "  • z_i  = 校核位置至 D/2 的距离 (m) = max(0 ; z - D/2)\n"
            "  • 注: 若校核位置 z ≤ D/2，则 z_i = 0，此时放大系数 k_l = 1.0, k_t = 1.0。"
        )
        lbl_info = ctk.CTkLabel(card_desc, text=desc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl_info.pack(anchor="w", padx=10, pady=10)

        # 实时计算与参数展示卡片
        card_calc = ctk.CTkFrame(scroll, corner_radius=8)
        card_calc.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(card_calc, text="【3. 依据当前界面参数实时核算】", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))

        kl, kt, zi, thresh = calculate_lower_smooth_magnification_factors(
            D_ship=self.D, z_panel=self.z_panel, l_slh=self.l_slh, b_slh=self.b_slh,
            roll_theta_deg=self.theta_deg, pitch_phi_deg=self.phi_deg
        )
        phi_r = math.radians(self.phi_deg)
        theta_r = math.radians(self.theta_deg)

        calc_text = (
            f"• 船舶型深 D = {self.D:.2f} m => 基准门槛 D/2 = {thresh:.2f} m\n"
            f"• 当前板格垂向高度 z = {self.z_panel:.2f} m => 超高距离 z_i = max(0, z - D/2) = {zi:.2f} m\n"
            f"• 船舶运动姿态: 纵摇角 φ = {self.phi_deg:.1f}° (φ_r = {phi_r:.4f} rad), 横摇角 θ = {self.theta_deg:.1f}° (θ_r = {theta_r:.4f} rad)\n"
            f"• 液舱晃荡尺度: l_slh = {self.l_slh:.2f} m, b_slh = {self.b_slh:.2f} m\n"
            f"• 放大系数核算结果:\n"
            f"    - 纵向放大系数 k_l = {kl:.4f} {'(触发放大 > 1.0)' if kl > 1.0 else '(z ≤ D/2, 标准值 1.0)'}\n"
            f"    - 横向放大系数 k_t = {kt:.4f} {'(触发放大 > 1.0)' if kt > 1.0 else '(z ≤ D/2, 标准值 1.0)'}\n\n"
            f"提示: 当勾选“为双层底液舱且无制荡构件”时，主程序已自动按上述公式执行校核！"
        )
        lbl_calc = ctk.CTkLabel(card_calc, text=calc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13), text_color=("#0284c7", "#38bdf8"))
        lbl_calc.pack(anchor="w", padx=10, pady=(2, 10))

        btn_close = ctk.CTkButton(scroll, text="关闭说明 (Close)", width=100, command=self.destroy)
        btn_close.pack(anchor="e", padx=8, pady=(6, 10))


class LargeTankHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV 规范大型液舱冲击压力、液体周期与图 7/图 8 说明"""
    def __init__(self, master=None):
        super().__init__(master)
        self.title("DNV 规范大型液舱冲击压力 (Impact Pressure in Larger Tanks) 说明")
        self.geometry("900, 780")
        self.minsize(740, 600)

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        tabview = ctk.CTkTabview(self)
        tabview.grid(row=0, column=0, sticky="nsew", padx=12, pady=(10, 5))

        tab_fig7 = tabview.add("冲击与晃荡压力分布")
        tab_fig8 = tabview.add("舱顶甲板压力作用分区")

        self._build_image_tab(tab_fig7, "Figure_slosh_fig7.png", "大型液舱晃荡载荷与冲击压力分布")
        self._build_image_tab(tab_fig8, "Figure_slosh_fig8.png", "舱顶甲板上部冲击压力平面分布分区")

        close_btn = ctk.CTkButton(self, text="关闭说明", width=120, command=self.destroy)
        close_btn.grid(row=1, column=0, pady=8)

    def _build_formula_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

    def _build_image_tab(self, parent, filename: str, caption: str):
        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        ctk.CTkLabel(scroll, text=caption, font=ctk.CTkFont(size=13, weight="bold")).pack(pady=(8, 12))

        img_path = find_large_tank_asset(filename)
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(800 / w, 480 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(pady=5)
            except Exception as e:
                ctk.CTkLabel(scroll, text=f"图片加载失败: {e}", text_color="red").pack(pady=20)
        else:
            ctk.CTkLabel(scroll, text=f"未找到图片文件 {filename}", text_color="gray").pack(pady=20)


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
# 主界面: 大型液舱冲击压力计算 (LargeTankImpactFrame)
# ============================================================================

class LargeTankImpactFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    大型液舱冲击压力与液体晃荡周期计算界面 (Large Tank Impact Pressure Frame)
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持单独运行。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[LargeTankImpactSummaryResult] = None
        self.T_sc: float = 11.5
        self.T_lc: float = 11.5
        self._init_draughts_from_app()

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
            text="🌊 大型液舱冲击压力计算 (Large Tank Liquid Impact Pressure)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [5]  |  含液体晃荡周期、共振核查与上/下冲击区压力",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        ).pack(anchor="w")

        btn_calc_top = ctk.CTkButton(
            header_frame,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self._calculate_impact,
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
    # 1. 左侧输入区域
    # ------------------------------------------------------------------------
    def _build_input_card(self, parent=None):
        parent = parent or self
        self.in_frame = ctk.CTkScrollableFrame(parent, width=600, corner_radius=10, label_text="🌊 大型液舱冲击计算参数输入 (Inputs)")
        self.in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.in_frame.columnconfigure(0, weight=1)
        in_frame = self.in_frame

        # ----------------- 卡片 1: 船舶主尺度与晃荡特征长宽 -----------------
        c1 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c1.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c1.columnconfigure(1, weight=1)

        hl_box = ctk.CTkFrame(c1, fg_color="transparent")
        hl_box.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(hl_box, text="【1. 船舶主尺度与液舱尺度】", font=ctk.CTkFont(weight="bold")).pack(side="left")


        # 船长 L
        ctk.CTkLabel(c1, text="船长 L (m) [>=100m]:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        l_sub = ctk.CTkFrame(c1, fg_color="transparent")
        l_sub.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        l_sub.columnconfigure(0, weight=1)
        self.entry_l = ctk.CTkEntry(l_sub)
        self.entry_l.insert(0, "200.0")
        self.entry_l.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        btn_sync = ctk.CTkButton(l_sub, text="从主船长同步", width=95, height=26, command=self._sync_from_app)
        btn_sync.grid(row=0, column=1)

        # 型宽 B
        ctk.CTkLabel(c1, text="型宽 B (m):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_b = ctk.CTkEntry(c1)
        self.entry_b.insert(0, "32.0")
        self.entry_b.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        self.entry_b.bind("<KeyRelease>", self._on_b_changed)

        # 型深 D
        ctk.CTkLabel(c1, text="型深 D (m):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_d = ctk.CTkEntry(c1)
        self.entry_d.insert(0, "19.0")
        self.entry_d.grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        self.entry_d.bind("<KeyRelease>", self._update_kl_kt_preview)

        # 初稳性高 GM (支持选择规范情况或自定义，最低 0.05B)
        ctk.CTkLabel(c1, text="初稳性高 GM (m) [≥0.05B]:").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        gm_sub = ctk.CTkFrame(c1, fg_color="transparent")
        gm_sub.grid(row=4, column=1, sticky="ew", padx=8, pady=4)
        gm_sub.columnconfigure(1, weight=1)

        self.combo_gm_mode = ctk.CTkComboBox(
            gm_sub,
            values=["常规船舶 (0.07B)", "油船 (0.12B)", "集装箱船 (按B估算)", "自定义输入 (Custom)"],
            command=self._on_gm_mode_changed,
            width=155
        )
        self.combo_gm_mode.set("常规船舶 (0.07B)")
        self.combo_gm_mode.grid(row=0, column=0, sticky="w", padx=(0, 6))

        self.entry_gm = ctk.CTkEntry(gm_sub)
        self.entry_gm.insert(0, "0.0") 
        self.entry_gm.grid(row=0, column=1, sticky="ew")
        self.entry_gm.bind("<KeyRelease>", self._on_gm_entry_edited)

        # 液舱高度 H_tk
        ctk.CTkLabel(c1, text="液舱总高度 Htk (m):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        self.entry_htk = ctk.CTkEntry(c1)
        self.entry_htk.insert(0, "0.0")
        self.entry_htk.grid(row=5, column=1, sticky="ew", padx=8, pady=4)

        # 有效晃荡长度 l_slh
        ctk.CTkLabel(c1, text="有效晃荡长度 l_slh (m):").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        l_slh_sub = ctk.CTkFrame(c1, fg_color="transparent")
        l_slh_sub.grid(row=6, column=1, sticky="ew", padx=8, pady=4)
        l_slh_sub.columnconfigure(0, weight=1)
        self.entry_l_slh = ctk.CTkEntry(l_slh_sub)
        self.entry_l_slh.insert(0, "0.0")  
        self.entry_l_slh.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_l_slh.bind("<KeyRelease>", self._update_kl_kt_preview)
        btn_sync_slosh = ctk.CTkButton(l_slh_sub, text="同步晃荡压力", width=95, height=26, command=self._sync_from_sloshing_frame)
        btn_sync_slosh.grid(row=0, column=1)

        # 有效晃荡宽度 b_slh
        ctk.CTkLabel(c1, text="有效晃荡宽度 b_slh (m):").grid(row=7, column=0, sticky="w", padx=8, pady=4)
        self.entry_b_slh = ctk.CTkEntry(c1)
        self.entry_b_slh.insert(0, "0.0")
        self.entry_b_slh.grid(row=7, column=1, sticky="ew", padx=8, pady=4)
        self.entry_b_slh.bind("<KeyRelease>", self._update_kl_kt_preview)

        # 液体密度 rho
        ctk.CTkLabel(c1, text="液体密度 ρ (t/m³):").grid(row=8, column=0, sticky="w", padx=8, pady=4)
        self.entry_rho = ctk.CTkEntry(c1)
        self.entry_rho.insert(0, "1.025")
        self.entry_rho.grid(row=8, column=1, sticky="ew", padx=8, pady=(4, 8))

        # ----------------- 卡片 2: 液体自然周期与共振评估 -----------------
        c2 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c2.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c2.columnconfigure(1, weight=1)

        ctk.CTkLabel(c2, text="【2. 晃荡周期与共振校核】", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        # 评估装载高度 h
        ctk.CTkLabel(c2, text="装载高度 h (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_res_h = ctk.CTkEntry(c2)
        self.entry_res_h.insert(0, "0.0")
        self.entry_res_h.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 横摇回转半径 kr (规范选择或自定义)
        ctk.CTkLabel(c2, text="横摇回转半径 kr (m):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        kr_sub = ctk.CTkFrame(c2, fg_color="transparent")
        kr_sub.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        kr_sub.columnconfigure(1, weight=1)

        self.combo_kr_mode = ctk.CTkComboBox(
            kr_sub,
            values=["常规船舶 (0.39B)", "压载油船 (0.35B)", "自定义输入 (Custom)"],
            command=self._on_kr_mode_changed,
            width=155
        )
        self.combo_kr_mode.set("常规船舶 (0.39B)")
        self.combo_kr_mode.grid(row=0, column=0, sticky="w", padx=(0, 6))

        self.entry_kr = ctk.CTkEntry(kr_sub)
        self.entry_kr.insert(0, "0.0")
        self.entry_kr.grid(row=0, column=1, sticky="ew")
        self.entry_kr.bind("<KeyRelease>", self._on_kr_entry_edited)

        # 船舶横摇周期 T_roll (s)
        ctk.CTkLabel(c2, text="船舶横摇周期 T_roll (s):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        tr_sub = ctk.CTkFrame(c2, fg_color="transparent")
        tr_sub.grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        tr_sub.columnconfigure(0, weight=1)

        self.entry_troll = ctk.CTkEntry(tr_sub)
        self.entry_troll.insert(0, "")
        self.entry_troll.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_troll.bind("<KeyRelease>", self._update_period_preview)

        self.lbl_troll_auto = ctk.CTkLabel(tr_sub, text="[规范公式计算]", font=ctk.CTkFont(size=12), text_color=("gray40", "gray60"))
        self.lbl_troll_auto.grid(row=0, column=1, sticky="w")

        # 船舶纵摇周期 T_pitch (s)
        ctk.CTkLabel(c2, text="船舶纵摇周期 T_pitch (s):").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        tp_sub = ctk.CTkFrame(c2, fg_color="transparent")
        tp_sub.grid(row=4, column=1, sticky="ew", padx=8, pady=4)
        tp_sub.columnconfigure(0, weight=1)

        self.entry_tpitch = ctk.CTkEntry(tp_sub)
        self.entry_tpitch.insert(0, "")
        self.entry_tpitch.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_tpitch.bind("<KeyRelease>", self._update_period_preview)

        self.lbl_tpitch_auto = ctk.CTkLabel(tp_sub, text="[规范公式计算]", font=ctk.CTkFont(size=12), text_color=("gray40", "gray60"))
        self.lbl_tpitch_auto.grid(row=0, column=1, sticky="w")

        # 规范吃水与周期状态提示卡片
        self.lbl_period_preview = ctk.CTkLabel(
            c2,
            text="",
            justify="left",
            font=ctk.CTkFont(size=12),
            text_color=("#1565c0", "#64b5f6")
        )
        self.lbl_period_preview.grid(row=5, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 8))

        # 初始化时根据当前主尺度自动计算并预设一次
        self._on_b_changed()
        self._update_period_preview()

        # ----------------- 卡片 3: 上部构件冲击参数 (Sec. 2.4.3 & 2.4.4) -----------------
        c3 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c3.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c3.columnconfigure(1, weight=1)

        c3_header = ctk.CTkFrame(c3, fg_color="transparent")
        c3_header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(c3_header, text="【3. 载荷计算1: 液舱上部冲击压力参数】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")).pack(side="left")

        btn_help = ctk.CTkButton(
            c3_header, text="❓ 规范图例与公式", width=120, height=26,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            command=lambda: LargeTankHelpDialog(self)
        )
        btn_help.pack(side="right")

        ctk.CTkLabel(c3, text="板与垂直线夹角 γ (deg) [水平甲板=90°]:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_gamma = ctk.CTkEntry(c3)
        self.entry_gamma.insert(0, "90.0")
        self.entry_gamma.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 纵向放大系数 k_m-l
        lbl_kml_box = ctk.CTkFrame(c3, fg_color="transparent")
        lbl_kml_box.grid(row=2, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_kml_box, text="纵向放大系数 k_m-l [默认=1.0]:").pack(side="left")
        btn_kml_q = ctk.CTkButton(
            lbl_kml_box, text="❓", width=26, height=24,
            command=self._show_kml_kmt_help,
            fg_color=("gray75", "gray30"), hover_color=("gray65", "gray40"),
            font=ctk.CTkFont(size=13, weight="bold")
        )
        btn_kml_q.pack(side="left", padx=(4, 0))
        SimpleTooltip(
            btn_kml_q,
            "【DNV Pt.3 Ch.10 Sec.4 [2.4.4] 纵向冲击放大系数 km-l】\n"
            "• 当液舱上部构件高度 z > TS + L/20 时触发放大:\n"
            "  km-l = 1 + 18 · (ze / L)\n"
            "• 点击查看规范原图并一键计算填入"
        )

        self.entry_km_l = ctk.CTkEntry(c3)
        self.entry_km_l.insert(0, "1.0")
        self.entry_km_l.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        # 横向放大系数 k_m-t
        lbl_kmt_box = ctk.CTkFrame(c3, fg_color="transparent")
        lbl_kmt_box.grid(row=3, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_kmt_box, text="横向放大系数 k_m-t [默认=1.0]:").pack(side="left")
        btn_kmt_q = ctk.CTkButton(
            lbl_kmt_box, text="❓", width=26, height=24,
            command=self._show_kml_kmt_help,
            fg_color=("gray75", "gray30"), hover_color=("gray65", "gray40"),
            font=ctk.CTkFont(size=13, weight="bold")
        )
        btn_kmt_q.pack(side="left", padx=(4, 0))
        SimpleTooltip(
            btn_kmt_q,
            "【DNV Pt.3 Ch.10 Sec.4 [2.4.4] 横向冲击放大系数 km-t】\n"
            "• 当液舱上部构件高度 z > TS + L/20 时触发放大:\n"
            "  km-t = 1 + 17.5 · [ (ze · GM) / B² ]\n"
            "• 点击查看规范原图并一键计算填入"
        )

        self.entry_km_t = ctk.CTkEntry(c3)
        self.entry_km_t.insert(0, "1.0")
        self.entry_km_t.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        # 放大提示说明行
        self.lbl_km_hint = ctk.CTkLabel(
            c3,
            text="• 规范提示: 上部板高 z > TS + L/20 时触发放大，点击 ❓ 查看规范图并自动计算填入",
            font=ctk.CTkFont(size=12),
            text_color=("#1565c0", "#64b5f6")
        )
        self.lbl_km_hint.grid(row=4, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 8))

        # ----------------- 卡片 4: 无制荡液舱下部冲击参数 (Sec. 2.4.5 & 2.4.6) -----------------
        c4 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c4.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c4.columnconfigure(1, weight=1)

        c4_header = ctk.CTkFrame(c4, fg_color="transparent")
        c4_header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(c4_header, text="【4. 载荷计算2: 液舱下部冲击参数】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")).pack(side="left")

        self.var_is_smooth = tk.BooleanVar(value=True)
        self.chk_smooth = ctk.CTkCheckBox(c4, text="为双层底液舱且无制荡构件", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), variable=self.var_is_smooth, command=self._update_kl_kt_preview)
        self.chk_smooth.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=4)

        ctk.CTkLabel(c4, text="低装载高度 h (m) [2m < h < 0.2 l_slh/b_slh]:").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_h_low = ctk.CTkEntry(c4)
        self.entry_h_low.insert(0, "3.5")
        self.entry_h_low.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c4, text="边界板与水平夹角 δ (deg) [垂直舱壁=90°]:").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_delta = ctk.CTkEntry(c4)
        self.entry_delta.insert(0, "90.0")
        self.entry_delta.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        lbl_z_box = ctk.CTkFrame(c4, fg_color="transparent")
        lbl_z_box.grid(row=4, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_z_box, text="板距基线垂直高度 z (m) [> D/2]:").pack(side="left")
        btn_z_q = ctk.CTkButton(
            lbl_z_box, text="❓", width=26, height=24,
            command=self._show_kl_kt_help,
            fg_color=("gray75", "gray30"), hover_color=("gray65", "gray40"),
            font=ctk.CTkFont(size=13, weight="bold")
        )
        btn_z_q.pack(side="left", padx=(4, 0))
        SimpleTooltip(
            btn_z_q,
            "【DNV Pt.3 Ch.10 Sec.4 [2.4.6] 舱底高度与放大系数 kl, kt】\n"
            "• 当液舱底板垂向高度 z > D/2 时，冲击压力需乘以放大系数 kl 与 kt\n"
            "• kl = [ 1 + (2 · zi · φr) / l_slh ]²\n"
            "• kt = [ 1 + (2 · zi · θr) / b_slh ]²\n"
            "• zi = max(0, z - D/2)\n"
            "点击查看规范原图与当前参数核算"
        )

        self.entry_z_panel = ctk.CTkEntry(c4)
        self.entry_z_panel.insert(0, "2.0")
        self.entry_z_panel.grid(row=4, column=1, sticky="ew", padx=8, pady=4)
        self.entry_z_panel.bind("<KeyRelease>", self._update_kl_kt_preview)

        # 横摇角与纵摇角
        lbl_ang_box = ctk.CTkFrame(c4, fg_color="transparent")
        lbl_ang_box.grid(row=5, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_ang_box, text="横摇角 θ (deg) / 纵摇角 φ (deg):").pack(side="left")
        btn_ang_q = ctk.CTkButton(
            lbl_ang_box, text="❓", width=26, height=24,
            command=self._show_kl_kt_help,
            fg_color=("gray75", "gray30"), hover_color=("gray65", "gray40"),
            font=ctk.CTkFont(size=13, weight="bold")
        )
        btn_ang_q.pack(side="left", padx=(4, 0))
        SimpleTooltip(
            btn_ang_q,
            "【DNV Pt.3 Ch.10 Sec.4 [2.4.6] 横摇角 θ 与纵摇角 φ】\n"
            "• 取自 Pt.3 Ch.4 Sec.3 [2.1.1] 横摇角及 [2.1.2] 纵摇角\n"
            "• 公式中转化为弧度: θr = π·θ/180, φr = π·φ/180\n"
            "点击查看规范原图与核算说明"
        )

        ang_sub = ctk.CTkFrame(c4, fg_color="transparent")
        ang_sub.grid(row=5, column=1, sticky="ew", padx=8, pady=4)
        ang_sub.columnconfigure(0, weight=1)
        ang_sub.columnconfigure(1, weight=1)
        self.entry_theta = ctk.CTkEntry(ang_sub)
        self.entry_theta.insert(0, "20.0")
        self.entry_theta.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_theta.bind("<KeyRelease>", self._update_kl_kt_preview)

        self.entry_phi = ctk.CTkEntry(ang_sub)
        self.entry_phi.insert(0, "5.0")
        self.entry_phi.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.entry_phi.bind("<KeyRelease>", self._update_kl_kt_preview)

        # 实时放大系数预览提示行
        self.lbl_kl_kt_preview = ctk.CTkLabel(
            c4,
            text="",
            justify="left",
            font=ctk.CTkFont(size=12),
            text_color=("#1565c0", "#64b5f6")
        )
        self.lbl_kl_kt_preview.grid(row=6, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 8))
        self._update_kl_kt_preview()

    # ------------------------------------------------------------------------
    def _build_result_card(self, parent=None):
        parent = parent or self
        self.out_frame = ctk.CTkScrollableFrame(parent, width=680, corner_radius=10, label_text="📊 冲击载荷与共振校核结论 (Impact Results)")
        self.out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.out_frame.columnconfigure(0, weight=1)
        out_frame = self.out_frame

        if hasattr(self, "h_scroll") and hasattr(self, "in_frame"):
            _enable_shift_hscroll(self.h_scroll, self.in_frame, self.out_frame)

        # 适用性状态徽章
        self.badge_app = ctk.CTkLabel(
            out_frame,
            text="适用范围: 待核对",
            corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"),
            text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            height=42
        )
        self.badge_app.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 4))

        # 共振风险徽章
        self.badge_res = ctk.CTkLabel(
            out_frame,
            text="晃荡共振评估: 等待计算...",
            corner_radius=10,
            fg_color=("#f8fafc", "#21252b"),
            text_color=("#334155", "#cbd5e1"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        self.badge_res.grid(row=1, column=0, sticky="ew", padx=10, pady=4)

        # 结果卡片 1: 上部冲击压力
        card_upper_res = ctk.CTkFrame(out_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#bae6fd", "#1e3a5f"))
        card_upper_res.grid(row=2, column=0, sticky="nsew", padx=10, pady=6)
        card_upper_res.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_upper_res,
            text="【载荷计算 1: 液舱上部设计冲击压头 (Sec. 2.4.3)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 2))

        self.lbl_upper_detail = ctk.CTkLabel(
            card_upper_res,
            text="纵向 P_i-l: -- kPa | 横向 P_i-t: -- kPa | 拐角最大 P_i: -- kPa",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        )
        self.lbl_upper_detail.pack(anchor="w", padx=10, pady=4)

        self.lbl_upper_dist = ctk.CTkLabel(
            card_upper_res,
            text="• 纵向冲击区: 0.15 l_slh 内恒定，在 0.3 l_slh 处降为0；垂直反射至 0.2 l_slh 深度。\n• 横向冲击区: 0.15 b_slh 内恒定，在 0.3 b_slh 处降为0；垂直反射至 0.2 b_slh 深度。",
            justify="left",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("gray35", "gray70")
        )
        self.lbl_upper_dist.pack(anchor="w", padx=10, pady=(0, 6))

        # 结果卡片 2: 下部无制荡冲击压力
        card_lower_res = ctk.CTkFrame(out_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#bae6fd", "#1e3a5f"))
        card_lower_res.grid(row=3, column=0, sticky="nsew", padx=10, pady=6)
        card_lower_res.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_lower_res,
            text="【载荷计算 2: 液舱（无制荡构件）下部设计冲击压头】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#0f172a", "#f8fafc")
        ).pack(anchor="w", padx=8, pady=(6, 2))

        self.lbl_lower_detail = ctk.CTkLabel(
            card_lower_res,
            text="横舱壁 P_i-l: -- kPa | 纵舱壁 P_i-t: -- kPa | 拐角最外侧 P_i: -- kPa",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        )
        self.lbl_lower_detail.pack(anchor="w", padx=10, pady=4)

        self.lbl_lower_dist = ctk.CTkLabel(
            card_lower_res,
            text="• 横舱壁作用高度达 0.2 l_slh，在其上方 1.0 m 处降为0。\n• 纵舱壁作用高度达 0.2 b_slh，在其上方 1.0 m 处降为0。",
            justify="left",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("gray35", "gray70")
        )
        self.lbl_lower_dist.pack(anchor="w", padx=8, pady=(0, 6))

        # 完整计算书
        ctk.CTkLabel(
            out_frame,
            text="【大型液舱冲击载荷校核计算书 (Calculation Report)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")
        ).grid(row=4, column=0, sticky="w", padx=10, pady=(6, 2))

        self.report_box = ctk.CTkTextbox(out_frame, height=270, font=ctk.CTkFont(family="Consolas", size=13))
        self.report_box.grid(row=5, column=0, sticky="nsew", padx=10, pady=4)

        btn_copy = ctk.CTkButton(
            out_frame,
            text="📋 复制大型液舱冲击计算书",
            width=200,
            height=34,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            command=self._copy_results
        )
        btn_copy.grid(row=6, column=0, pady=8)

    # ------------------------------------------------------------------------
    # 辅助功能: 同步
    # ------------------------------------------------------------------------
    # ------------------------------------------------------------------------
    # 辅助功能: 吃水与船型参数初始化、联动驱动
    # ------------------------------------------------------------------------
    def _init_draughts_from_app(self):
        """尝试从当前船型方案初始化吃水资料 T_sc 与 T_lc"""
        try:
            from apps.desktop_gui.profile_manager import ShipProfileManager
            mgr = ShipProfileManager()
            prof = mgr.get_current_profile()
            self.T_sc = float(prof.get("T_sc", 11.5))
            self.T_lc = float(prof.get("T_lc", 11.5))
        except Exception:
            self.T_sc = 11.5
            self.T_lc = 11.5

    def set_ship_profile_data(self, p: Dict[str, Any]) -> None:
        """接收主程序下发的完整船型方案数据 (包括主尺度与结构吃水)"""
        if not isinstance(p, dict):
            return
        if "T_sc" in p and p["T_sc"] is not None:
            try: self.T_sc = float(p["T_sc"])
            except Exception: pass
        if "T_lc" in p and p["T_lc"] is not None:
            try: self.T_lc = float(p["T_lc"])
            except Exception: pass
        if "B" in p and hasattr(self, "entry_b"):
            try:
                b_val = float(p["B"])
                self.entry_b.delete(0, tk.END)
                self.entry_b.insert(0, f"{b_val:.1f}")
            except Exception: pass
        if "D" in p and hasattr(self, "entry_d"):
            try:
                d_val = float(p["D"])
                self.entry_d.delete(0, tk.END)
                self.entry_d.insert(0, f"{d_val:.1f}")
            except Exception: pass
        if "L" in p and hasattr(self, "entry_l"):
            try:
                l_val = float(p["L"])
                self.entry_l.delete(0, tk.END)
                self.entry_l.insert(0, f"{l_val:.1f}")
            except Exception: pass

        self._on_b_changed()

    def _on_b_changed(self, *args):
        """当船宽 B 发生变化时，如果 GM 或 kr 为规范模式，自动按公式更新"""
        try:
            B = float(self.entry_b.get())
        except Exception:
            return

        # 1. 联动刷新 GM (若不是自定义模式)
        if hasattr(self, "combo_gm_mode") and hasattr(self, "entry_gm"):
            gm_mode = self.combo_gm_mode.get()
            if "自定义" not in gm_mode:
                cond = "tanker" if "油船" in gm_mode else ("container" if "集装箱" in gm_mode else "general")
                gm_val = calculate_gm_by_rule(B, cond)
                self.entry_gm.delete(0, tk.END)
                self.entry_gm.insert(0, f"{gm_val:.2f}")

        # 2. 联动刷新 kr (若不是自定义模式)
        if hasattr(self, "combo_kr_mode") and hasattr(self, "entry_kr"):
            kr_mode = self.combo_kr_mode.get()
            if "自定义" not in kr_mode:
                cond = "tanker_ballast" if ("压载" in kr_mode or "油船" in kr_mode) else "general"
                kr_val = calculate_kr_by_rule(B, cond)
                self.entry_kr.delete(0, tk.END)
                self.entry_kr.insert(0, f"{kr_val:.2f}")

        self._update_period_preview()

    def _on_gm_mode_changed(self, choice=None):
        mode = self.combo_gm_mode.get()
        if "自定义" not in mode:
            try:
                B = float(self.entry_b.get())
            except Exception:
                B = 32.0
            cond = "tanker" if "油船" in mode else ("container" if "集装箱" in mode else "general")
            gm_val = calculate_gm_by_rule(B, cond)
            self.entry_gm.delete(0, tk.END)
            self.entry_gm.insert(0, f"{gm_val:.2f}")
        self._update_period_preview()

    def _on_gm_entry_edited(self, event=None):
        if hasattr(self, "combo_gm_mode") and self.combo_gm_mode.get() != "自定义输入 (Custom)":
            self.combo_gm_mode.set("自定义输入 (Custom)")
        self._update_period_preview()

    def _on_kr_mode_changed(self, choice=None):
        mode = self.combo_kr_mode.get()
        if "自定义" not in mode:
            try:
                B = float(self.entry_b.get())
            except Exception:
                B = 32.0
            cond = "tanker_ballast" if ("压载" in mode or "油船" in mode) else "general"
            kr_val = calculate_kr_by_rule(B, cond)
            self.entry_kr.delete(0, tk.END)
            self.entry_kr.insert(0, f"{kr_val:.2f}")
        self._update_period_preview()

    def _on_kr_entry_edited(self, event=None):
        if hasattr(self, "combo_kr_mode") and self.combo_kr_mode.get() != "自定义输入 (Custom)":
            self.combo_kr_mode.set("自定义输入 (Custom)")
        self._update_period_preview()

    def _update_period_preview(self, *args):
        if not hasattr(self, "lbl_period_preview"):
            return
        try:
            B = float(self.entry_b.get())
        except Exception:
            B = 32.0
        try:
            L = float(self.entry_l.get())
        except Exception:
            L = 200.0
        try:
            GM = float(self.entry_gm.get())
        except Exception:
            GM = 0.07 * B
        try:
            kr = float(self.entry_kr.get())
        except Exception:
            kr = 0.39 * B

        fT = calculate_f_T(self.T_lc, self.T_sc)
        t_roll = calculate_ship_roll_period(B, kr, GM)
        t_pitch, lambda_p = calculate_ship_pitch_period(L, fT)

        tr_custom = self.entry_troll.get().strip() if hasattr(self, "entry_troll") else ""
        tp_custom = self.entry_tpitch.get().strip() if hasattr(self, "entry_tpitch") else ""

        if hasattr(self, "lbl_troll_auto"):
            if not tr_custom:
                self.lbl_troll_auto.configure(text=f"[规范参考: {t_roll:.2f} s]")
            else:
                self.lbl_troll_auto.configure(text=f"[自定义: {tr_custom}s | 规范参考: {t_roll:.2f}s]")

        if hasattr(self, "lbl_tpitch_auto"):
            if not tp_custom:
                self.lbl_tpitch_auto.configure(text=f"[规范参考: {t_pitch:.2f} s]")
            else:
                self.lbl_tpitch_auto.configure(text=f"[自定义: {tp_custom}s | 规范参考: {t_pitch:.2f}s]")

        gm_min_str = f"下限≥0.05B({0.05*B:.2f}m)"
        self.lbl_period_preview.configure(
            text=(
                f"• 船型吃水资料: 结构吃水 T_SC = {self.T_sc:.2f} m, 工况吃水 T_LC = {self.T_lc:.2f} m => 吃水系数 f_T = {fT:.3f} (范围: 0.5~1.0)\n"
                f"• 规范理论运动周期 (Pt.3 Ch.4 Sec.3):\n"
                f"  - 横摇 T_roll = {t_roll:.2f} s (kr = {kr:.2f} m, GM = {GM:.2f} m [{gm_min_str}])\n"
                f"  - 纵摇 T_pitch = {t_pitch:.2f} s (波长 λ_phi = {lambda_p:.1f} m)"
            )
        )
        self._update_kl_kt_preview()

    def _update_kl_kt_preview(self, *args):
        """实时刷新卡片 4 中无制荡下部低装载放大系数 kl, kt 的核算状态标签"""
        if not hasattr(self, "lbl_kl_kt_preview"):
            return
        try:
            D = float(self.entry_d.get())
        except Exception:
            D = 19.0
        try:
            z = float(self.entry_z_panel.get())
        except Exception:
            z = 2.0
        try:
            l_slh = float(self.entry_l_slh.get())
        except Exception:
            l_slh = 0.0
        try:
            b_slh = float(self.entry_b_slh.get())
        except Exception:
            b_slh = 0.0
        try:
            theta = float(self.entry_theta.get())
        except Exception:
            theta = 20.0
        try:
            phi = float(self.entry_phi.get())
        except Exception:
            phi = 5.0

        is_smooth = self.var_is_smooth.get() if hasattr(self, "var_is_smooth") else True

        kl, kt, zi, thresh = calculate_lower_smooth_magnification_factors(
            D_ship=D, z_panel=z, l_slh=l_slh, b_slh=b_slh,
            roll_theta_deg=theta, pitch_phi_deg=phi
        )

        if not is_smooth:
            self.lbl_kl_kt_preview.configure(
                text="• 放大系数状态: 当前未勾选 [kl=1.000, kt=1.000]"
            )
        elif zi > 0 and (l_slh > 0 or b_slh > 0):
            self.lbl_kl_kt_preview.configure(
                text=f"• 放大系数状态 : 触发放大 [D/2={thresh:.2f}m, zi={zi:.2f}m => kl={kl:.3f}, kt={kt:.3f}]"
            )
        else:
            self.lbl_kl_kt_preview.configure(
                text=f"• 放大系数状态: 未触发放大 [D/2={thresh:.2f}m, 板高 z≤D/2 => kl=1.000, kt=1.000]"
            )

    def _show_kml_kmt_help(self):
        """弹出 DNV Pt.3 Ch.10 Sec.4 [2.4.4] 上部冲击放大系数规范原图与辅助计算窗口"""
        try:
            L = float(self.entry_l.get())
        except Exception:
            L = 200.0
        try:
            B = float(self.entry_b.get())
        except Exception:
            B = 32.0
        try:
            GM = float(self.entry_gm.get())
        except Exception:
            GM = 2.24
        try:
            H_tk = float(self.entry_htk.get())
        except Exception:
            H_tk = 0.0
        try:
            D = float(self.entry_d.get())
        except Exception:
            D = 19.0

        def _on_apply(km_l_str, km_t_str):
            self.entry_km_l.delete(0, tk.END)
            self.entry_km_l.insert(0, km_l_str)
            self.entry_km_t.delete(0, tk.END)
            self.entry_km_t.insert(0, km_t_str)

        KmlKmtHelpDialog(
            master=self,
            L=L,
            B=B,
            GM=GM,
            T_lc=self.T_lc,
            T_sc=self.T_sc,
            H_tk=H_tk,
            D=D,
            on_apply_callback=_on_apply
        )

    def _show_kl_kt_help(self):
        """弹出 DNV Pt.3 Ch.10 Sec.4 [2.4.6] 无制荡构件液舱下部冲击放大系数规范原图与校核窗口"""
        try:
            D = float(self.entry_d.get())
        except Exception:
            D = 19.0
        try:
            z = float(self.entry_z_panel.get())
        except Exception:
            z = 2.0
        try:
            l_slh = float(self.entry_l_slh.get())
        except Exception:
            l_slh = 0.0
        try:
            b_slh = float(self.entry_b_slh.get())
        except Exception:
            b_slh = 0.0
        try:
            theta = float(self.entry_theta.get())
        except Exception:
            theta = 20.0
        try:
            phi = float(self.entry_phi.get())
        except Exception:
            phi = 5.0

        KlKtHelpDialog(
            master=self,
            D=D,
            z_panel=z,
            l_slh=l_slh,
            b_slh=b_slh,
            theta_deg=theta,
            phi_deg=phi
        )

    # ------------------------------------------------------------------------
    # 辅助功能: 同步
    # ------------------------------------------------------------------------
    def _sync_from_app(self):
        root = self.winfo_toplevel()
        synced_items = []
        if hasattr(root, "l_var"):
            val_l = root.l_var.get()
            self.entry_l.delete(0, tk.END)
            self.entry_l.insert(0, f"{val_l:.1f}")
            synced_items.append(f"船长 L = {val_l:.1f} m")

        # 尝试从船型管理器中同步吃水与主尺度
        prof = None
        if hasattr(root, "profile_manager"):
            prof = root.profile_manager.get_current_profile()
        elif hasattr(root, "data_bus"):
            prof = root.data_bus.get_global_params().to_dict()

        if prof:
            if "B" in prof:
                b_val = float(prof["B"])
                self.entry_b.delete(0, tk.END)
                self.entry_b.insert(0, f"{b_val:.1f}")
                synced_items.append(f"船宽 B = {b_val:.1f} m")
            if "D" in prof:
                d_val = float(prof["D"])
                self.entry_d.delete(0, tk.END)
                self.entry_d.insert(0, f"{d_val:.1f}")
                synced_items.append(f"船深 D = {d_val:.1f} m")
            if "T_sc" in prof:
                self.T_sc = float(prof["T_sc"])
            if "T_lc" in prof:
                self.T_lc = float(prof["T_lc"])
            synced_items.append(f"吃水 T_SC = {self.T_sc:.2f} m, T_LC = {self.T_lc:.2f} m")

        self._on_b_changed()
        if synced_items:
            messagebox.showinfo("同步成功", "已成功从主程序全局参数同步:\n" + "\n".join(synced_items))
        else:
            messagebox.showinfo("提示", "当前运行模式为主程序外部或未检测到全局船型参数。")

    def _sync_from_sloshing_frame(self):
        root = self.winfo_toplevel()
        if hasattr(root, "sloshing_pressure_ui"):
            sp = root.sloshing_pressure_ui
            try:
                L = float(sp.entry_l.get())
                B = float(sp.entry_b.get())
                htk = float(sp.entry_htk.get())
                gm = float(sp.entry_gm.get())

                self.entry_l.delete(0, tk.END)
                self.entry_l.insert(0, f"{L:.1f}")
                self.entry_b.delete(0, tk.END)
                self.entry_b.insert(0, f"{B:.1f}")
                self.entry_htk.delete(0, tk.END)
                self.entry_htk.insert(0, f"{htk:.1f}")
                self.entry_gm.delete(0, tk.END)
                self.entry_gm.insert(0, f"{gm:.2f}")

                if not getattr(sp, "last_result", None) and hasattr(sp, "calculate"):
                    try:
                        sp.calculate()
                    except Exception:
                        pass
                if getattr(sp, "last_result", None):
                    crit_l_pts = [p.l_slh for p in sp.last_result.profile_points if p.ratio == sp.last_result.critical_ratio_l]
                    crit_b_pts = [p.b_slh for p in sp.last_result.profile_points if p.ratio == sp.last_result.critical_ratio_t]
                    l_val = crit_l_pts[0] if crit_l_pts else 0.14 * L
                    b_val = crit_b_pts[0] if crit_b_pts else 0.60 * B
                else:
                    l_val = float(sp.entry_quick_l.get())
                    b_val = float(sp.entry_quick_b.get())

                self.entry_l_slh.delete(0, tk.END)
                self.entry_l_slh.insert(0, f"{l_val:.2f}")
                self.entry_b_slh.delete(0, tk.END)
                self.entry_b_slh.insert(0, f"{b_val:.2f}")

                self._on_b_changed()
                messagebox.showinfo("同步成功", "已成功从晃荡压力计算模块同步主尺度与有效晃荡长宽！")
            except Exception as e:
                messagebox.showerror("同步失败", f"提取晃荡参数时发生异常: {e}")
        else:
            messagebox.showinfo("提示", "主程序中未找到晃荡计算子模块引用。")

    # ------------------------------------------------------------------------
    # 核心计算调度
    # ------------------------------------------------------------------------
    def calculate(self, show_dialog: bool = False):
        """统一计算入口，供外部模块联动及配置导入调用"""
        self._calculate_impact(show_dialog=show_dialog)

    def _calculate_impact(self, show_dialog: bool = True):
        try:
            L_ship = float(self.entry_l.get())
            B_ship = float(self.entry_b.get())
            D_ship = float(self.entry_d.get())
            GM = float(self.entry_gm.get())
            H_tk = float(self.entry_htk.get())
            l_slh = float(self.entry_l_slh.get())
            b_slh = float(self.entry_b_slh.get())
            rho = float(self.entry_rho.get())

            h_fill_upper = float(self.entry_res_h.get())
            tp_str = self.entry_tpitch.get().strip()
            tr_str = self.entry_troll.get().strip()
            T_pitch = float(tp_str) if tp_str else None
            T_roll = float(tr_str) if tr_str else None

            kr_str = self.entry_kr.get().strip() if hasattr(self, "entry_kr") else ""
            k_r = float(kr_str) if kr_str else None

            gamma_deg = float(self.entry_gamma.get())
            k_m_l = float(self.entry_km_l.get())
            k_m_t = float(self.entry_km_t.get())

            is_smooth = self.var_is_smooth.get()
            h_low = float(self.entry_h_low.get())
            delta_deg = float(self.entry_delta.get())
            z_str = self.entry_z_panel.get().strip()
            z_panel = float(z_str) if z_str else None
            theta_deg = float(self.entry_theta.get())
            phi_deg = float(self.entry_phi.get())

            res = evaluate_large_tank_impact(
                L_ship=L_ship,
                B_ship=B_ship,
                D_ship=D_ship,
                GM=GM,
                l_slh=l_slh,
                b_slh=b_slh,
                H_tk=H_tk,
                h_fill_upper=h_fill_upper,
                h_fill_lower=h_low,
                rho_liquid=rho,
                gamma_deg=gamma_deg,
                delta_deg=delta_deg,
                k_m_l=k_m_l,
                k_m_t=k_m_t,
                is_smooth_tank=is_smooth,
                z_panel_lower=z_panel,
                pitch_phi_deg=phi_deg,
                roll_theta_deg=theta_deg,
                T_pitch_input=T_pitch,
                T_roll_input=T_roll,
                k_r=k_r,
                T_sc=self.T_sc,
                T_lc=self.T_lc,
            )
            self.last_result = res
            self._display_results(res)

        except Exception as e:
            if show_dialog:
                try:
                    messagebox.showerror("计算失败", f"输入数值格式有误或计算异常:\n{e}")
                except Exception:
                    pass
                    pass

    def _display_results(self, res: LargeTankImpactSummaryResult):
        # 1. 适用性徽章
        if res.applies:
            reasons_txt = " | ".join(res.application_reasons)
            self.badge_app.configure(
                text=f"✅ 满足大型液舱强制校核条件 ({reasons_txt})",
                fg_color=("#16a34a", "#15803d"), text_color="#ffffff"  # 绿色
            )
        else:
            self.badge_app.configure(
                text=f"ℹ️ 当前不满足强制大液舱条件 (供参考评估): {' | '.join(res.application_reasons)}",
                fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"  # 蓝色
            )

        # 2. 液体晃荡周期与共振
        res_info = (
            f"液体晃荡固有周期: 纵向 T_l={res.resonance.T_liquid_long:.2f}s (船舶纵摇 T_pitch={res.resonance.T_ship_pitch:.2f}s) | "
            f"横向 T_b={res.resonance.T_liquid_trans:.2f}s (船舶横摇 T_roll={res.resonance.T_ship_roll:.2f}s)\n"
            f"共振评估结论: {res.resonance.warning_text}"
        )
        if res.resonance.pitch_resonance_risk or res.resonance.roll_resonance_risk:
            self.badge_res.configure(text=res_info, fg_color=("#ffccbc", "#bf360c"))  # 警告深橙
        else:
            self.badge_res.configure(text=res_info, fg_color=("#eff6ff", "#1e3a5f"), text_color=("#1e40af", "#93c5fd"))

        # 3. 载荷计算 1 结果
        up = res.upper_impact
        self.lbl_upper_detail.configure(
            text=f"纵向 P_i-l = {up.P_i_l:.2f} kPa | 横向 P_i-t = {up.P_i_t:.2f} kPa | 拐角最大 P_i = {up.P_i_corner:.2f} kPa"
        )
        self.lbl_upper_dist.configure(
            text=(
                f"• 纵向冲击区: 在 0.15 l_slh ({0.15*res.l_slh:.2f}m) 范围内为 {up.P_i_l:.2f} kPa，在 0.3 l_slh ({up.decay_len_l:.2f}m) 降为0；相邻垂直壁面反射深度 {up.refl_vert_depth_l:.2f}m。\n"
                f"• 横向冲击区: 在 0.15 b_slh ({0.15*res.b_slh:.2f}m) 范围内为 {up.P_i_t:.2f} kPa，在 0.3 b_slh ({up.decay_len_t:.2f}m) 降为0；相邻垂直壁面反射深度 {up.refl_vert_depth_t:.2f}m。"
            )
        )

        # 4. 载荷计算 2 结果
        low = res.lower_impact
        self.lbl_lower_detail.configure(
            text=f"横舱壁 P_i-l = {low.P_i_l:.2f} kPa | 纵舱壁 P_i-t = {low.P_i_t:.2f} kPa | 拐角最外侧 P_i = {low.P_i_corner:.2f} kPa"
        )
        self.lbl_lower_dist.configure(
            text=(
                f"• 横舱壁作用高度高达 0.2 l_slh ({low.height_limit_l:.2f}m)，在其上方 1.0 m ({low.height_limit_l+1.0:.2f}m) 降为0 (船长修正 k={low.k_ship_len}, 放大 kl={low.k_l})。\n"
                f"• 纵舱壁作用高度高达 0.2 b_slh ({low.height_limit_t:.2f}m)，在其上方 1.0 m ({low.height_limit_t+1.0:.2f}m) 降为0 (横向放大 kt={low.k_t})。"
            )
        )

        # 5. 生成完整规范计算书
        report_lines = [
            "=" * 70,
            "       DNV 规范大型液舱冲击压力评估计算书 (Large Tank Impact Report)",
            "=" * 70,
            "【1. 船舶与液舱特征尺度】",
            f"  • 船长 L: {res.L_ship:.2f} m, 船宽 B: {res.B_ship:.2f} m, 船深 D: {res.D_ship:.2f} m, GM: {res.GM:.2f} m",
            f"  • 液舱高度 H: {res.upper_impact.H_tk:.2f} m, 计算液体密度 ρ: {res.rho_liquid:.3f} t/m³",
            f"  • 有效晃荡长度 l_slh: {res.l_slh:.2f} m (比率 l_slh/L = {(res.l_slh/res.L_ship):.4f})",
            f"  • 有效晃荡宽度 b_slh: {res.b_slh:.2f} m (比率 b_slh/B = {(res.b_slh/res.B_ship):.4f})",
            "",
            "【2. 适用性与大液舱准则核对 (Sec. 2.4.1)】",
            f"  • 适用性结论: {'符合强制适用范围' if res.applies else '未达到强制适用门槛'}",
        ]
        for r in res.application_reasons:
            report_lines.append(f"  • {r}")

        r = res.resonance
        gm_limit_check = "≥0.05B (满足规范下限要求)" if res.GM >= (0.05 * res.B_ship - 1e-4) else f"< 0.05B (规范下限为 {0.05*res.B_ship:.2f}m)"

        report_lines.extend([
            "",
            "【3. 船舶运动响应与液体自然晃荡固有周期核查 】",
            f"  • 船型吃水资料: 结构吃水 T_SC = {self.T_sc:.2f} m, 实际工况吃水 T_LC = {self.T_lc:.2f} m",
            f"  • 吃水比率系数 f_T: f_T = T_LC / T_SC = {r.f_T:.3f} (规范限定区间: 0.500 ≤ f_T ≤ 1.000)",
            f"  • 船舶纵摇运动 (Pt.3 Ch.4 Sec.3 [2.1.2]):",
            f"    - 纵摇波长: λ_phi = 0.6 · (1 + f_T) · L = {r.lambda_pitch:.2f} m",
            f"    - 纵摇固有周期: T_pitch = √(2π · λ_phi / g) = {r.T_ship_pitch:.2f} s ({'用户自定义输入' if r.pitch_calc_mode == 'custom' else '规范公式自动计算'})",
            f"  • 船舶横摇运动 (Pt.3 Ch.4 Sec.3 [2.1.1]):",
            f"    - 横摇回转半径 k_r: {r.k_r:.3f} m (选用准则: {self.combo_kr_mode.get()})",
            f"    - 初稳性高 GM: {r.GM:.3f} m (选用准则: {self.combo_gm_mode.get()}, 规范强制下限 0.05B = {0.05*res.B_ship:.2f}m, [{gm_limit_check}])",
            f"    - 横摇固有周期: T_roll = (2.3π · k_r) / √(g · GM) = {r.T_ship_roll:.2f} s ({'用户自定义输入' if r.roll_calc_mode == 'custom' else '规范公式自动计算'})",
            f"  • 舱内液体自然晃荡固有周期 (Sec. 2.4.2):",
            f"    - 评估装载高度 h: {r.h_fill:.2f} m",
            f"    - 纵向液体固有周期 T_l: {r.T_liquid_long:.2f} s (双曲正切因子 f_l = {r.f_long:.4f})",
            f"    - 横向液体固有周期 T_b: {r.T_liquid_trans:.2f} s (双曲正切因子 f_b = {r.f_trans:.4f})",
            f"  • 周期匹配与共振风险诊断: {r.warning_text}",
            "",
            "【4. 载荷计算 1: 液舱上部冲击压力】",
            f"  • 高度影响因子 k_f: {up.k_f:.4f}, 构件夹角 γ: {up.gamma_deg:.1f}°",
            f"  • 上部冲击放大系数: 纵向 km-l = {up.k_m_l:.4f}, 横向 km-t = {up.k_m_t:.4f}",
            f"  • 纵向冲击压力 P_{{i-l}}: {up.P_i_l:.2f} kPa (作用范围 ≤ {0.15*res.l_slh:.2f} m, 衰减至 {up.decay_len_l:.2f} m 归零)",
            f"  • 横向冲击压力 P_{{i-t}}: {up.P_i_t:.2f} kPa (作用范围 ≤ {0.15*res.b_slh:.2f} m, 衰减至 {up.decay_len_t:.2f} m 归零)",
            f"  • 拐角最大冲击压力 P_i: {up.P_i_corner:.2f} kPa",
            f"  • 垂直壁面反射深度: 纵向 {up.refl_vert_depth_l:.2f} m, 横向 {up.refl_vert_depth_t:.2f} m",
            "",
            "【5. 载荷计算 2: 液舱下部冲击压力】",
            f"  • 低装载高度 h: {low.h_fill:.2f} m, 船长修正 k: {low.k_ship_len}",
            f"  • 内部无构件液舱载荷放大系数: 纵向 kl = {low.k_l:.4f}, 横向 kt = {low.k_t:.4f}",
            f"  • 横舱壁纵向冲击 P_{{i-l}}: {low.P_i_l:.2f} kPa (作用高度 ≤ {low.height_limit_l:.2f} m, {low.height_limit_l+1.0:.2f} m 归零)",
            f"  • 纵舱壁横向冲击 P_{{i-t}}: {low.P_i_t:.2f} kPa (作用高度 ≤ {low.height_limit_t:.2f} m, {low.height_limit_t+1.0:.2f} m 归零)",
            f"  • 横舱壁最外侧拐角冲击 P_i: {low.P_i_corner:.2f} kPa",
            "=" * 70,
            "报告生成完成。"
        ])

        self.report_box.delete("1.0", tk.END)
        self.report_box.insert(tk.END, "\n".join(report_lines))

    def _copy_results(self):
        text = self.report_box.get("1.0", tk.END).strip()
        if not text:
            messagebox.showinfo("提示", "当前暂无计算书内容，请先执行计算。")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("复制成功", "大型液舱冲击计算书已复制到系统剪贴板！")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前大型液舱冲击界面的所有输入参数"""
        return {
            "L_ship": self.entry_l.get(),
            "B_ship": self.entry_b.get(),
            "D_ship": self.entry_d.get(),
            "GM": self.entry_gm.get(),
            "gm_mode": self.combo_gm_mode.get() if hasattr(self, "combo_gm_mode") else "",
            "kr_mode": self.combo_kr_mode.get() if hasattr(self, "combo_kr_mode") else "",
            "kr_val": self.entry_kr.get() if hasattr(self, "entry_kr") else "",
            "T_sc": str(self.T_sc),
            "T_lc": str(self.T_lc),
            "H_tk": self.entry_htk.get(),
            "l_slh": self.entry_l_slh.get(),
            "b_slh": self.entry_b_slh.get(),
            "rho": self.entry_rho.get(),
            "res_h": self.entry_res_h.get(),
            "T_pitch": self.entry_tpitch.get(),
            "T_roll": self.entry_troll.get(),
            "gamma": self.entry_gamma.get(),
            "km_l": self.entry_km_l.get(),
            "km_t": self.entry_km_t.get(),
            "is_smooth": self.var_is_smooth.get(),
            "h_low": self.entry_h_low.get(),
            "delta": self.entry_delta.get(),
            "z_panel": self.entry_z_panel.get(),
            "theta": self.entry_theta.get(),
            "phi": self.entry_phi.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复大型液舱冲击界面的输入参数，并自动触发计算"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "L_ship" in data: _set_entry(self.entry_l, data["L_ship"])
        if "B_ship" in data: _set_entry(self.entry_b, data["B_ship"])
        if "D_ship" in data: _set_entry(self.entry_d, data["D_ship"])
        if "gm_mode" in data and hasattr(self, "combo_gm_mode"):
            self.combo_gm_mode.set(data["gm_mode"])
        if "GM" in data: _set_entry(self.entry_gm, data["GM"])
        if "kr_mode" in data and hasattr(self, "combo_kr_mode"):
            self.combo_kr_mode.set(data["kr_mode"])
        if "kr_val" in data and hasattr(self, "entry_kr"):
            _set_entry(self.entry_kr, data["kr_val"])
        if "T_sc" in data:
            try: self.T_sc = float(data["T_sc"])
            except Exception: pass
        if "T_lc" in data:
            try: self.T_lc = float(data["T_lc"])
            except Exception: pass

        if "H_tk" in data: _set_entry(self.entry_htk, data["H_tk"])
        if "l_slh" in data: _set_entry(self.entry_l_slh, data["l_slh"])
        if "b_slh" in data: _set_entry(self.entry_b_slh, data["b_slh"])
        if "rho" in data: _set_entry(self.entry_rho, data["rho"])
        if "res_h" in data: _set_entry(self.entry_res_h, data["res_h"])
        if "T_pitch" in data: _set_entry(self.entry_tpitch, data["T_pitch"])
        if "T_roll" in data: _set_entry(self.entry_troll, data["T_roll"])
        if "gamma" in data: _set_entry(self.entry_gamma, data["gamma"])
        if "km_l" in data: _set_entry(self.entry_km_l, data["km_l"])
        if "km_t" in data: _set_entry(self.entry_km_t, data["km_t"])
        if "is_smooth" in data: self.var_is_smooth.set(bool(data["is_smooth"]))
        if "h_low" in data: _set_entry(self.entry_h_low, data["h_low"])
        if "delta" in data: _set_entry(self.entry_delta, data["delta"])
        if "z_panel" in data: _set_entry(self.entry_z_panel, data["z_panel"])
        if "theta" in data: _set_entry(self.entry_theta, data["theta"])
        if "phi" in data: _set_entry(self.entry_phi, data["phi"])

        self._update_period_preview()
        try:
            self._calculate_impact()
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局 L、B、D、吃水并联动重算 GM、kr 与冲击压力"""
        if not isinstance(params, dict):
            return
        from apps.desktop_gui.data_bus import safe_set_entry
        if "L" in params and hasattr(self, "entry_l"):
            safe_set_entry(self.entry_l, params.get("L"), readonly=True)
        if "B" in params and hasattr(self, "entry_b"):
            safe_set_entry(self.entry_b, params.get("B"), readonly=True)
        if "D" in params and hasattr(self, "entry_d"):
            safe_set_entry(self.entry_d, params.get("D"), readonly=True)
        if hasattr(self, "set_ship_profile_data"):
            self.set_ship_profile_data(params)
        if hasattr(self, "_on_b_changed"):
            self._on_b_changed()
        self.calculate()


# ============================================================================
# 独立调试运行入口 (Standalone Debug Runner)
# ============================================================================
if __name__ == '__main__':
    root = ctk.CTk() if CTK_AVAILABLE else tk.Tk()
    root.title("大型液舱冲击压力计算模块调试 (Large Tank Impact Standalone Test)")
    root.geometry("1180, 840")

    frame = LargeTankImpactFrame(root)
    frame.pack(fill=tk.BOTH, expand=True)

    root.mainloop()
