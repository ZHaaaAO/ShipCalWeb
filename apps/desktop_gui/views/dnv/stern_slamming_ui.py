"""
艉部砰击压力与构件尺寸应力校核 UI 模块 (Stern Slamming UI Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.2], [3] 及 stern_slamming.docx
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - SternSlamPressureFrame: 艉部砰击压力计算 (Level 3 子页面 1)
     - SternSlamScantlingFrame: 构件尺寸与应力校核 (Level 3 子页面 2)
     - SternSlammingFrame: 包含压力与构件两者的综合选项卡容器 (支持单独运行调试)
  2. 规范适用范围判断:
     - 船长 L > 150 m 自动判断与提示 (L <= 150m 自动提示此船型不需要砰击校核)
  3. 支持独立运行调试入口 if __name__ == '__main__':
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

# 导入计算算法
try:
    from core.rules.dnv.stern_slamming_rules import (
        SternSlammingPressureResult,
        SternPlatingScantlingResult,
        SternStiffenerScantlingResult,
        SternPSMScantlingResult,
        calculate_stern_slamming_pressure,
        calculate_stern_plating_scantling,
        calculate_stern_stiffener_scantling,
        calculate_stern_psm_scantling,
        calculate_effective_plastic_section_modulus,
    )
except ImportError:
    from core.rules.dnv.stern_slamming_rules import (
        SternSlammingPressureResult,
        SternPlatingScantlingResult,
        SternStiffenerScantlingResult,
        SternPSMScantlingResult,
        calculate_stern_slamming_pressure,
        calculate_stern_plating_scantling,
        calculate_stern_stiffener_scantling,
        calculate_stern_psm_scantling,
        calculate_effective_plastic_section_modulus,
    )


from core.assets import dnv_resource_path


def find_stern_slam_asset(filename: str = "Figure_stern_slam.png") -> Optional[str]:
    """寻找示意图路径"""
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
# 弹窗辅助类: 规范公式与变量定义弹窗
# ============================================================================

class SternSlamHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV 规范艉部砰击公式与变量定义"""
    def __init__(self, master=None):
        super().__init__(master)
        self.title("DNV 规范艉部砰击设计压力定义与公式说明")
        self.geometry("740, 680")
        self.minsize(620, 500)

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # 文本说明
        text_frame = ctk.CTkFrame(self, corner_radius=8)
        text_frame.grid(row=0, column=0, sticky="ew", padx=15, pady=(15, 10))

        title_lbl = ctk.CTkLabel(
            text_frame,
            text="【DNV 规范 Sec.5 [2.2] 艉部砰击压力 P_SS 公式与变量定义】",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        title_lbl.pack(anchor="w", padx=10, pady=(8, 4))

        desc_text = (
            "1. 适用范围 (Application):\n"
            "   • 仅适用于船长 L > 150 m 的船舶。若 L ≤ 150 m，规范不强制要求进行艉部砰击校核。\n\n"
            "2. 设计艉部砰击压力公式:\n"
            "   • P_SS = 2.2 · C · L · [ 0.6 + 1.65 · a₀ · (0.55L - X) · sin³α / (C_B · L) ]²  (kN/m²)\n"
            "   • 上限约束: P_SS 不得大于 2.2 · C · L · [ 0.6 + 1.65 · a₀ · sin³α / (2 · C_B) ]²\n\n"
            "3. 核心变量解释:\n"
            "   • C = 0.18 · (C_W - 2 · hₒ), clamp[0, 1.0]。当 hₒ 较深时 C=0，不发生砰击。\n"
            "   • a₀ = (3 · C_W / L) + 0.16 (纵向加速度参数)。\n"
            "   • hₒ (m): 从设计最小压载吃水 T_BA 水线到所考虑外板位置的垂向距离 (向下为正)。\n"
            "   • X (m): 所考虑横剖面距艉端 A.E. 的纵向距离 (艉部影响区为 0 ≤ X ≤ 0.55 L)。\n"
            "   • α (deg): 外板外飘角 (切平面与垂线夹角)。"
        )
        info_lbl = ctk.CTkLabel(
            text_frame,
            text=desc_text,
            justify="left",
            font=ctk.CTkFont(size=12),
            wraplength=700
        )
        info_lbl.pack(anchor="w", padx=10, pady=(0, 8))

        # 图片展示
        img_frame = ctk.CTkFrame(self, corner_radius=8)
        img_frame.grid(row=1, column=0, sticky="nsew", padx=15, pady=5)
        img_frame.columnconfigure(0, weight=1)
        img_frame.rowconfigure(0, weight=1)

        fig_path = find_stern_slam_asset("Figure_stern_slam.png")
        if fig_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(fig_path)
                orig_w, orig_h = pil_img.size
                scale = min(680 / orig_w, 320 / orig_h, 1.0)
                disp_w = int(orig_w * scale)
                disp_h = int(orig_h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                self.ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(img_frame, image=self.ctk_img, text="")
                img_lbl.grid(row=0, column=0, padx=10, pady=10)
            except Exception as e:
                err_lbl = ctk.CTkLabel(img_frame, text=f"图片加载失败: {e}", text_color="red")
                err_lbl.grid(row=0, column=0, padx=10, pady=20)
        else:
            no_img_lbl = ctk.CTkLabel(
                img_frame,
                text="未找到示意图文件 Figure_stern_slam.png",
                font=ctk.CTkFont(size=12)
            )
            no_img_lbl.grid(row=0, column=0, padx=10, pady=30)

        close_btn = ctk.CTkButton(self, text="关闭说明 (Close)", width=120, command=self.destroy)
        close_btn.grid(row=2, column=0, pady=10)


# ============================================================================
# 页面 1: 艉部砰击压力计算 (SternSlamPressureFrame)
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


class SternSlamPressureFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    艉部砰击设计压力计算界面 (Design Stern Slamming Pressure PSS)
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持单独运行。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[SternSlammingPressureResult] = None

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
            text="🚢 艉部砰击载荷计算 (Design Stern Slamming Pressure)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [3.2]  |  公式: P_SS = 2.2·C·L · [0.6 + 1.65·a₀·(0.55L - X)·sin³α / (C_B·L)]²",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        ).pack(anchor="w")

        btn_calc_top = ctk.CTkButton(
            header_frame,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self._calc_pressure,
            fg_color="#2FA572",
            hover_color="#207a52",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        btn_calc_top.grid(row=0, column=1, sticky="e", padx=15, pady=8)

        # 底部横向水平滚动容器 (固定卡片尺寸，杜绝随窗口拉伸变形)
        self.h_scroll = ctk.CTkScrollableFrame(self, orientation="horizontal", fg_color="transparent")
        self.h_scroll.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
        _make_hscroll_responsive(self.h_scroll, min_width=1040)

        self._build_input_card(self.h_scroll)
        self._build_result_card(self.h_scroll)

    # ------------------------------------------------------------------------
    # 左侧输入卡片
    # ------------------------------------------------------------------------
    def _build_input_card(self, parent=None):
        parent = parent or self
        self.in_frame = ctk.CTkScrollableFrame(parent, width=480, corner_radius=10, label_text="🚢 艉部砰击参数输入 (Inputs & Geometry)")
        self.in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.in_frame.columnconfigure(1, weight=1)
        in_frame = self.in_frame

        # 1. 船长 L (m)
        lbl_l = ctk.CTkLabel(in_frame, text="船长 L (m):", font=ctk.CTkFont(weight="bold"))
        lbl_l.grid(row=0, column=0, sticky="w", padx=8, pady=5)

        l_sub = ctk.CTkFrame(in_frame, fg_color="transparent")
        l_sub.grid(row=0, column=1, sticky="ew", padx=8, pady=5)
        l_sub.columnconfigure(0, weight=1)

        self.entry_l = ctk.CTkEntry(l_sub)
        self.entry_l.insert(0, "200.0")
        self.entry_l.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        # 2. 方形系数 CB
        ctk.CTkLabel(in_frame, text="方形系数 CB (Block Coeff):", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, sticky="w", padx=8, pady=5)
        self.entry_cb = ctk.CTkEntry(in_frame)
        self.entry_cb.insert(0, "0.80")
        self.entry_cb.grid(row=1, column=1, sticky="ew", padx=8, pady=5)

        # 3. 距艉端 A.E. 距离 X (m)
        ctk.CTkLabel(in_frame, text="距艉端距离 X (m) [0 ~ 0.55L]:", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, sticky="w", padx=8, pady=5)
        self.entry_x = ctk.CTkEntry(in_frame)
        self.entry_x.insert(0, "20.0")
        self.entry_x.grid(row=2, column=1, sticky="ew", padx=8, pady=5)

        # 4. 垂向距离 ho (m)
        ho_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        ho_frame.grid(row=3, column=0, sticky="w", padx=8, pady=5)
        ctk.CTkLabel(ho_frame, text="垂向距离 ho (m):", font=ctk.CTkFont(weight="bold")).pack(side="left")

        btn_help = ctk.CTkButton(ho_frame, text="❓ 规范说明", width=70, height=22, command=lambda: SternSlamHelpDialog(self))
        btn_help.pack(side="left", padx=6)

        self.entry_ho = ctk.CTkEntry(in_frame)
        self.entry_ho.insert(0, "2.0")
        self.entry_ho.grid(row=3, column=1, sticky="ew", padx=8, pady=5)

        # 5. 外板外飘角 alpha (deg)
        ctk.CTkLabel(in_frame, text="外板外飘角 α (deg):", font=ctk.CTkFont(weight="bold")).grid(row=5, column=0, sticky="w", padx=8, pady=5)
        self.entry_alpha = ctk.CTkEntry(in_frame)
        self.entry_alpha.insert(0, "40.0")
        self.entry_alpha.grid(row=5, column=1, sticky="ew", padx=8, pady=5)

        # 6. A.E. 处设计最小压载吃水 TBA (m) (参考项)
        ctk.CTkLabel(in_frame, text="A.E. 最小压载吃水 TBA (m) [参考]:").grid(row=6, column=0, sticky="w", padx=8, pady=5)
        self.entry_tba = ctk.CTkEntry(in_frame)
        self.entry_tba.insert(0, "6.0")
        self.entry_tba.grid(row=6, column=1, sticky="ew", padx=8, pady=5)

        # 规范要点提示卡片
        info_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        info_box.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        info_txt = (
            "💡 规范核心逻辑提示:\n"
            "• 适用范围: L > 150 m (若 L ≤ 150m，自动提示不需砰击校核)\n"
            "• P_SS = 2.2·C·L · [0.6 + 1.65·a₀·(0.55L - X)·sin³α / (CB·L)]²\n"
            "• 上限: P_SS ≤ 2.2·C·L · [0.6 + 1.65·a₀·sin³α / (2·CB)]²\n"
            "• C = 0.18·(CW - 2·ho), clamp[0, 1.0]\n"
            "• a₀ = (3·CW / L) + 0.16 (纵向加速度参数)"
        )
        ctk.CTkLabel(info_box, text=info_txt, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=8, pady=6)

    # ------------------------------------------------------------------------
    # 右侧结果卡片
    # ------------------------------------------------------------------------
    def _build_result_card(self, parent=None):
        parent = parent or self
        self.out_frame = ctk.CTkScrollableFrame(parent, width=540, corner_radius=10, label_text="📊 艉部砰击压力计算结论 (Results & Breakdown)")
        self.out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.out_frame.columnconfigure(0, weight=1)
        out_frame = self.out_frame

        if hasattr(self, "h_scroll") and hasattr(self, "in_frame"):
            _enable_shift_hscroll(self.h_scroll, self.in_frame, self.out_frame)

        # 核心压力徽章
        self.badge_pss = ctk.CTkLabel(
            out_frame,
            text="等待计算...",
            corner_radius=8,
            fg_color="gray",
            text_color="white",
            font=ctk.CTkFont(size=15, weight="bold"),
            height=42
        )
        self.badge_pss.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))

        # 参数明细表
        self.param_table = ctk.CTkTextbox(out_frame, height=390, font=ctk.CTkFont(family="Consolas", size=13))
        self.param_table.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)

        # 复制计算书按钮
        btn_copy = ctk.CTkButton(
            out_frame,
            text="📋 复制艉部砰击压力计算书",
            width=180,
            command=self._copy_results
        )
        btn_copy.grid(row=2, column=0, pady=10)

    def calculate(self, show_dialog: bool = False):
        """统一计算入口，供外部模块联动及配置导入调用"""
        self._calc_pressure(show_dialog=show_dialog)

    def _calc_pressure(self, show_dialog: bool = True):
        try:
            L = float(self.entry_l.get())
            C_B = float(self.entry_cb.get())
            X = float(self.entry_x.get())
            h_o = float(self.entry_ho.get())
            alpha = float(self.entry_alpha.get())
            tba_str = self.entry_tba.get().strip()
            tba = float(tba_str) if tba_str else None

            res = calculate_stern_slamming_pressure(
                L=L, C_B=C_B, h_o=h_o, X=X, alpha_deg=alpha, T_BA=tba
            )
            self.last_result = res

            # 仅在用户主动点击按钮计算时弹窗提示，避免在启动或联动时阻塞界面
            if show_dialog:
                if not res.L_applies:
                    try:
                        messagebox.showinfo(
                            "规范适用范围提示",
                            f"【船长不满足强校核适用范围】\n\n"
                            f"当前船长 L = {res.L:.1f} m ≤ 150 m。\n"
                            f"根据 DNV 规范规定，船长 L ≤ 150 m 的常规船型不需进行艉部砰击校核！\n"
                            f"(下方已根据规范公式计算出理论设计值，供参考参考。)"
                        )
                    except Exception:
                        pass
                elif res.warnings:
                    safe_warnings = [w.replace("•", "-") for w in res.warnings]
                    try:
                        messagebox.showwarning("规范计算提示", "\n\n".join(f"- {w}" for w in safe_warnings))
                    except Exception:
                        pass

            # 更新结果徽章
            if not res.L_applies:
                self.badge_pss.configure(
                    text=f"ℹ️ 设计艉部砰击压力 P_SS = {res.P_SS:.2f} kN/m² (L ≤ 150m，规范不要求)",
                    fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"
                )
            elif res.P_SS == 0:
                self.badge_pss.configure(
                    text=f"ℹ️ 设计艉部砰击压力 P_SS = 0.0 kN/m² (超出砰击区或深度过深)",
                    fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"
                )
            else:
                self.badge_pss.configure(
                    text=f"🌊 设计艉部砰击压力 P_SS = {res.P_SS:.2f} kN/m²",
                    fg_color=("#16a34a", "#15803d"), text_color="#ffffff"
                )

            # 编写计算报告
            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 船舶艉部砰击设计载荷计算书 (Stern Slamming Assessment)\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.3 [2.1]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"【主尺度与输入条件】\n"
                f"• 船长 L                    : {res.L:.2f} m\n"
                f"• 适用范围判定              : {'✅ L > 150 m (适用条件)' if res.L_applies else 'ℹ️ L ≤ 150 m (规范不强制要求)'}\n"
                f"• 方形系数 C_B              : {res.C_B:.3f}\n"
                f"• 距艉端 A.E. 距离 X        : {res.X:.2f} m (0.55·L 区域边界={0.55*res.L:.2f} m)\n"
                f"• 垂向距离 ho               : {res.h_o:.2f} m (向下为正)\n"
                f"• 外板外飘角 α              : {res.alpha_deg:.1f}°\n"
            )
            if res.T_BA is not None:
                report += f"• A.E. 处设计最小压载吃水 TBA: {res.T_BA:.2f} m\n"
            report += (
                f"───────────────────────────────────────────────────────────────\n"
                f"【规范中间参数】\n"
                f"• 波浪系数 C_W              : {res.C_W:.3f}\n"
                f"• 加速度参数 a₀             : {res.a_0:.4f} [(3·CW/L) + 0.16]\n"
                f"• 垂向影响系数 C            : {res.C:.4f} [0.18·(CW - 2·ho), clamp[0, 1.0]]\n"
                f"• 括号项计算值              : {res.bracket_term:.4f}\n"
                f"• 基础计算压力 P_SS_raw     : {res.P_SS_raw:.2f} kN/m²\n"
                f"• 规范允许最大上限 P_SS_max : {res.P_SS_max:.2f} kN/m²\n"
                f"• 是否触及上限削峰          : {'是 (Capped)' if res.is_capped else '否 (No)'}\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"【最终结论】\n"
                f"🌟 设计艉部砰击压力 P_SS    : {res.P_SS:.2f} kN/m²\n"
                f"═══════════════════════════════════════════════════════════════\n"
            )
            if res.warnings:
                report += "\n【规范约束与告警记录】\n" + "\n".join(f"• {w}" for w in res.warnings) + "\n"

            self.param_table.delete("1.0", tk.END)
            self.param_table.insert("1.0", report)

        except Exception as err:
            if show_dialog:
                try:
                    messagebox.showerror("输入或计算错误", f"计算艉部砰击压力出现错误: {err}")
                except Exception:
                    pass

    def _copy_results(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.param_table.get("1.0", tk.END).strip())
            messagebox.showinfo("复制成功", "艉部砰击压力计算书已复制到剪贴板！")
        except Exception as e:
            messagebox.showwarning("提示", f"复制失败: {e}")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前艉部砰击压力界面的输入参数"""
        return {
            "L": self.entry_l.get(),
            "CB": self.entry_cb.get(),
            "x": self.entry_x.get(),
            "ho": self.entry_ho.get(),
            "alpha": self.entry_alpha.get(),
            "tba": self.entry_tba.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复艉部砰击压力界面的输入参数，并自动触发计算"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "L" in data: _set_entry(self.entry_l, data["L"])
        if "CB" in data: _set_entry(self.entry_cb, data["CB"])
        if "x" in data: _set_entry(self.entry_x, data["x"])
        if "ho" in data: _set_entry(self.entry_ho, data["ho"])
        if "alpha" in data: _set_entry(self.entry_alpha, data["alpha"])
        if "tba" in data: _set_entry(self.entry_tba, data["tba"])
        try:
            self.calculate(show_dialog=False)
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局船长 L 与方形系数 Cb 并重算"""
        if not isinstance(params, dict):
            return
        from apps.desktop_gui.data_bus import safe_set_entry
        if "L" in params and hasattr(self, "entry_l"):
            safe_set_entry(self.entry_l, params.get("L"), readonly=True)
        if "Cb" in params and hasattr(self, "entry_cb"):
            safe_set_entry(self.entry_cb, params.get("Cb"), readonly=True)
        self.calculate(show_dialog=False)


# ============================================================================
# 页面 2: 艉部砰击构件尺寸与应力校核 (SternSlamScantlingFrame)
# ============================================================================

class SternSlamScantlingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    艉部砰击构件尺寸与应力校核界面 (Scantling & Stress Assessment for Stern Slamming)
    包含:
      Tab 1: 艉部外板 (Stern Plating)
      Tab 2: 艉部骨材 (Stern Stiffeners)
      Tab 3: 艉部主要支撑构件 (Stern PSM)
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._build_header_card()
        self._build_tabs()

    # ------------------------------------------------------------------------
    # 顶部全局基础参数卡片
    # ------------------------------------------------------------------------
    def _build_header_card(self):
        header = ctk.CTkFrame(self, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        header.columnconfigure(7, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text="🛡️ 特殊规范要求 - 艉部砰击构件尺寸与应力校核 (Stern Slamming Scantlings)",
            font=ctk.CTkFont(size=15, weight="bold")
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

        # 1. 基础砰击压力 P_SS
        lbl_pss = ctk.CTkLabel(header, text="艉部设计压力 P_SS (kN/m²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        lbl_pss.grid(row=1, column=0, sticky="w", padx=(12, 4), pady=4)

        self.entry_p_ss = ctk.CTkEntry(header, width=90)
        self.entry_p_ss.insert(0, "200.0")
        self.entry_p_ss.grid(row=1, column=1, sticky="w", padx=4, pady=4)

        btn_sync = ctk.CTkButton(
            header, text="🔄 从艉部压力模块同步", width=155, height=32,
            font=ctk.CTkFont(size=12),
            command=self._sync_pss_from_pressure_module
        )
        btn_sync.grid(row=1, column=2, sticky="w", padx=(4, 15), pady=4)

        # 2. 钢级与屈服极限
        lbl_mat = ctk.CTkLabel(header, text="材料钢级:", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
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

        # 3. 腐蚀裕量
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

    def _sync_pss_from_pressure_module(self):
        found_val = None
        sync_notes = []
        root = self.winfo_toplevel()
        sp = getattr(root, "stern_slam_pressure_ui", None)
        if sp is None:
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "stern_slam_pressure_ui"):
                    sp = getattr(child, "stern_slam_pressure_ui")
                    break
                if hasattr(child, "pressure_ui"):
                    sp = getattr(child, "pressure_ui")
                    break

        if sp is not None:
            res = getattr(sp, "last_result", None)
            if not res and hasattr(sp, "calculate"):
                try:
                    sp.calculate()
                    res = getattr(sp, "last_result", None)
                except Exception as e:
                    print(f"[调试] 自动触发艉部压力模块计算异常: {e}")

            if res and getattr(res, "P_SS", None) is not None:
                found_val = res.P_SS

        if found_val is not None and found_val > 0:
            self.entry_p_ss.delete(0, tk.END)
            self.entry_p_ss.insert(0, f"{found_val:.2f}")
            sync_notes.append(f"设计艉部砰击压力 P_SS = {found_val:.2f} kN/m²")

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
                sync_notes.append(f"材料钢级已联动同步: {self.combo_mat.get()} (k={k_val:.2f})")

            detail_str = "\n- ".join(sync_notes)
            messagebox.showinfo("同步成功", f"已成功完成板块间参数传递与数据同步：\n\n- {detail_str}")
        else:
            ans = messagebox.askyesno(
                "提示",
                "未能自动获取到有效的艉部砰击压力计算结果 (P_SS ≤ 0 或未在砰击区)。\n"
                "是否直接填入规范常用典型压力 P_SS = 240.0 kN/m² 并同步全局材料？"
            )
            if ans:
                self.entry_p_ss.delete(0, tk.END)
                self.entry_p_ss.insert(0, "240.0")
                if hasattr(root, "k_var"):
                    try:
                        self.set_material_by_k(float(root.k_var.get()))
                    except Exception:
                        pass

    # ------------------------------------------------------------------------
    # 选项卡区域 (Tabs)
    # ------------------------------------------------------------------------
    def _build_tabs(self):
        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=12, pady=(4, 10))

        tab_plat = self.tabview.add(" 1. 艉部外板厚度校核 (Plating) ")
        tab_stiff = self.tabview.add(" 2. 艉部骨材校核 (Stiffeners) ")
        tab_psm = self.tabview.add(" 3. 艉部主要支撑构件校核 (Stern PSM) ")

        self._build_tab_plat(tab_plat)
        self._build_tab_stiff(tab_stiff)
        self._build_tab_psm(tab_psm)

    # ------------------------------------------------------------------------
    # Tab 1: 艉部外板 (Stern Plating)
    # ------------------------------------------------------------------------
    def _build_tab_plat(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="艉部外板输入")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(in_frame, text="板格短边跨距 b (mm):").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_b = ctk.CTkEntry(in_frame)
        self.plat_entry_b.insert(0, "600")
        self.plat_entry_b.grid(row=0, column=1, sticky="ew", padx=8, pady=6)

        ctk.CTkLabel(in_frame, text="板格长边跨距 a (mm):").grid(row=1, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_a = ctk.CTkEntry(in_frame)
        self.plat_entry_a.insert(0, "2400")
        self.plat_entry_a.grid(row=1, column=1, sticky="ew", padx=8, pady=6)

        ctk.CTkLabel(in_frame, text="容许载荷系数 Cd:").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_cd = ctk.CTkEntry(in_frame)
        self.plat_entry_cd.insert(0, "1.5")
        self.plat_entry_cd.grid(row=2, column=1, sticky="ew", padx=8, pady=6)

        ctk.CTkLabel(in_frame, text="实际毛板厚 t_act (mm) [供校核]:", font=ctk.CTkFont(weight="bold")).grid(row=3, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_tact = ctk.CTkEntry(in_frame)
        self.plat_entry_tact.insert(0, "12.0")
        self.plat_entry_tact.grid(row=3, column=1, sticky="ew", padx=8, pady=6)

        note_card = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        note_card.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        note_txt = (
            "💡 艉部外板规范公式 (Sec. 3.1):\n"
            "• P_pl = P_SS\n"
            "• ka1 = 1.1，ka2 = clamp(b/a, 0.4, 1.0)\n"
            "• t = 0.0158 · ka · b · √(P_pl / (Cd · ReH))\n"
            "• 要求毛厚度 = t_net + tc"
        )
        ctk.CTkLabel(note_card, text=note_txt, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=8, pady=6)

        # 右侧结果
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        self.plat_badge = ctk.CTkLabel(
            out_frame, text="等待计算...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"), height=42
        )
        self.plat_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        self.plat_txt_res = ctk.CTkTextbox(out_frame, height=360, font=ctk.CTkFont(family="Consolas", size=13))
        self.plat_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

    def _calc_plat(self):
        try:
            pss = float(self.entry_p_ss.get())
            reh = float(self.entry_reh.get())
            tc = float(self.entry_tc.get())
            b = float(self.plat_entry_b.get())
            a = float(self.plat_entry_a.get())
            cd = float(self.plat_entry_cd.get())
            tact_str = self.plat_entry_tact.get().strip()
            tact = float(tact_str) if tact_str else None

            res = calculate_stern_plating_scantling(
                P_SS=pss, b=b, a=a, R_eH=reh, C_d=cd, t_corr=tc, t_provided_gross=tact
            )

            if res.is_compliant is True:
                self.plat_badge.configure(text=f"✅ 校核合格 (COMPLIANT) - 裕量比: {res.ratio:.2f}", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif res.is_compliant is False:
                self.plat_badge.configure(text=f"❌ 板厚不足 (DEFICIENT) - 裕量比: {res.ratio:.2f}", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.plat_badge.configure(text=f"ℹ️ 净板厚要求 t={res.t_net:.2f} mm", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 艉部外板砰击最小厚度计算报告 (Stern Plating Assessment)\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [3.1]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"设计艉部砰击压力 P_SS : {res.P_SS:.2f} kN/m²\n"
                f"板格设计压力 P_pl     : {res.P_pl:.2f} kN/m² (P_pl = P_SS)\n"
                f"板格尺寸: 短边 b={res.b:.0f} mm, 长边 a={res.a:.0f} mm (长宽比 b/a={res.b/res.a:.3f})\n"
                f"材料屈服强度 ReH      : {res.R_eH:.0f} N/mm², 容许系数 Cd: {res.C_d:.2f}\n"
                f"腐蚀裕量 tc           : {res.t_corr:.2f} mm\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【中间修正系数】\n"
                f"• ka1 = {res.k_a1:.4f}, ka2 = {res.k_a2:.4f}\n"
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
                    f"• 厚度富裕度比值               : {res.ratio:.3f}\n"
                    f"• 评定结论                     : {'✅ 合格 (PASS)' if res.is_compliant else '❌ 不合格 (FAIL)'}\n"
                )
            report += f"═══════════════════════════════════════════════════════════════\n"

            self.plat_txt_res.delete("1.0", tk.END)
            self.plat_txt_res.insert("1.0", report)

        except Exception as err:
            self.plat_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.plat_txt_res.delete("1.0", tk.END)
            self.plat_txt_res.insert("1.0", f"⚠️ 艉部外板计算异常: {err}")

    # ------------------------------------------------------------------------
    # Tab 2: 艉部骨材 (Stern Stiffeners)
    # ------------------------------------------------------------------------
    def _build_tab_stiff(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="艉部骨材输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 型材类别 (球扁钢 HP / 扁钢 FB / T型钢 / 角钢 L)
        self.lbl_profile = ctk.CTkLabel(in_frame, text="型材类型 (Profile Type):")
        self.lbl_profile.grid(row=0, column=0, sticky="w", padx=8, pady=5)
        self.stiff_combo_profile = ctk.CTkComboBox(
            in_frame,
            values=["球扁钢 (HP Bulb)", "焊接T型钢 (Welded T)", "扁钢 (Flat Bar)", "角钢 (Angle/L)"],
            width=280,
            command=self._on_profile_type_changed
        )
        self.stiff_combo_profile.set("球扁钢 (HP Bulb)")
        self.stiff_combo_profile.grid(row=0, column=1, sticky="ew", padx=8, pady=5)

        # 面板尺寸 (bf, tf) 与 防倾肘板 —— 专用于 T 型钢与角钢 (独立容器，避免行冲突)
        self.flange_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        self.flange_frame.columnconfigure(1, weight=1)

        self.lbl_bf = ctk.CTkLabel(self.flange_frame, text="面板宽度 bf (mm):")
        self.lbl_bf.grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.stiff_entry_bf = ctk.CTkEntry(self.flange_frame)
        self.stiff_entry_bf.insert(0, "100.0")
        self.stiff_entry_bf.grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        self.lbl_tf = ctk.CTkLabel(self.flange_frame, text="面板净厚度 tf (mm):")
        self.lbl_tf.grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.stiff_entry_tf = ctk.CTkEntry(self.flange_frame)
        self.stiff_entry_tf.insert(0, "10.0")
        self.stiff_entry_tf.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        self.lbl_tripping = ctk.CTkLabel(self.flange_frame, text="是否设置防倾肘板:")
        self.lbl_tripping.grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.stiff_combo_tripping = ctk.CTkComboBox(
            self.flange_frame,
            values=["否 (未设防倾肘板)", "是 (设有防倾肘板)"],
            width=280
        )
        self.stiff_combo_tripping.set("否 (未设防倾肘板)")
        self.stiff_combo_tripping.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        # 默认球扁钢，隐藏面板尺寸容器
        self.flange_frame.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=2)
        self.flange_frame.grid_remove()

        ctk.CTkLabel(in_frame, text="骨材间距 s (m):").grid(row=2, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_s = ctk.CTkEntry(in_frame)
        self.stiff_entry_s.insert(0, "0.6")
        self.stiff_entry_s.grid(row=2, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="有效弯曲跨长 l_bdg (m):").grid(row=3, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lbdg = ctk.CTkEntry(in_frame)
        self.stiff_entry_lbdg.insert(0, "2.4")
        self.stiff_entry_lbdg.grid(row=3, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="有效剪切跨长 l_shr (m):").grid(row=4, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_lshr.insert(0, "2.0")
        self.stiff_entry_lshr.grid(row=4, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="腹板剪切高度 d_shr (mm):").grid(row=5, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_dshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_dshr.insert(0, "200.0")
        self.stiff_entry_dshr.grid(row=5, column=1, sticky="ew", padx=8, pady=5)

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

        # 腹板夹角 phi_w (deg)
        self.lbl_phiw = ctk.CTkLabel(in_frame, text="腹板夹角 phi_w (deg):", font=ctk.CTkFont(weight="bold"))
        self.lbl_phiw.grid(row=8, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_phiw = ctk.CTkEntry(in_frame)
        self.stiff_entry_phiw.insert(0, "90.0")
        self.stiff_entry_phiw.grid(row=8, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_twa = ctk.CTkLabel(in_frame, text="实际腹板净厚度 tw_act (mm):", font=ctk.CTkFont(weight="bold"))
        self.lbl_twa.grid(row=9, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_twa = ctk.CTkEntry(in_frame)
        self.stiff_entry_twa.insert(0, "8.0")
        self.stiff_entry_twa.grid(row=9, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_fpl = ctk.CTkLabel(in_frame, text="弯矩系数 f_pl:")
        self.lbl_fpl.grid(row=10, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_fpl = ctk.CTkEntry(in_frame)
        self.stiff_entry_fpl.insert(0, "16.0")
        self.stiff_entry_fpl.grid(row=10, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_fshr = ctk.CTkLabel(in_frame, text="剪力系数 f_shr:")
        self.lbl_fshr.grid(row=11, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_fshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_fshr.insert(0, "0.70")
        self.stiff_entry_fshr.grid(row=11, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="实际塑性模数 Z_act (cm³):", font=ctk.CTkFont(weight="bold")).grid(row=12, column=0, sticky="w", padx=8, pady=5)
        zact_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        zact_frame.grid(row=12, column=1, sticky="ew", padx=8, pady=5)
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

        # 右侧结果
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程 (Results)")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        self.stiff_badge = ctk.CTkLabel(
            out_frame, text="等待计算...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"), height=40
        )
        self.stiff_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        self.stiff_txt_res = ctk.CTkTextbox(out_frame, height=360, font=ctk.CTkFont(family="Consolas", size=13))
        self.stiff_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

    def _on_profile_type_changed(self, choice: str = None):
        """型材选择切换时，动态显隐面板尺寸 (bf, tf) 及防倾肘板输入控件"""
        sel_raw = choice or self.stiff_combo_profile.get()
        sel = sel_raw.lower()
        if "扁钢" in sel_raw or "flat" in sel or "球扁" in sel_raw or "bulb" in sel or "hp" in sel:
            needs_flange = False
        elif any(k in sel for k in ["t", "角钢", "angle", "l"]):
            needs_flange = True
        else:
            needs_flange = False

        if needs_flange:
            self.flange_frame.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=2)
        else:
            self.flange_frame.grid_remove()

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
            has_trip = False
            if hasattr(self, "stiff_combo_tripping") and self.stiff_combo_tripping.get():
                has_trip = "是" in self.stiff_combo_tripping.get()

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
                b_f=bf_val, t_f=tf_val, phi_w_deg=phiw, has_tripping_bracket=has_trip
            )
            self.stiff_entry_zact.delete(0, tk.END)
            self.stiff_entry_zact.insert(0, f"{z_val:.2f}")
        except Exception:
            pass

    def _calc_stiff(self):
        try:
            pss = float(self.entry_p_ss.get())
            reh = float(self.entry_reh.get())
            s = float(self.stiff_entry_s.get())
            l_bdg = float(self.stiff_entry_lbdg.get())
            l_shr = float(self.stiff_entry_lshr.get())
            d_shr = float(self.stiff_entry_dshr.get())
            h_w = float(self.stiff_entry_hw.get())
            t_p = float(self.stiff_entry_tp.get())
            phiw_str = self.stiff_entry_phiw.get().strip()
            phiw = float(phiw_str) if phiw_str else 90.0

            twa_str = self.stiff_entry_twa.get().strip()
            twa = float(twa_str) if twa_str else None
            zact_str = self.stiff_entry_zact.get().strip()
            zact = float(zact_str) if zact_str else None

            sel_prof = self.stiff_combo_profile.get().strip()
            sel_lower = sel_prof.lower()
            bf_val = None
            tf_val = None
            has_trip = False
            if hasattr(self, "stiff_combo_tripping") and self.stiff_combo_tripping.get():
                has_trip = "是" in self.stiff_combo_tripping.get()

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

            f_pl = float(self.stiff_entry_fpl.get()) if hasattr(self, "stiff_entry_fpl") and self.stiff_entry_fpl.get().strip() else 16.0
            f_shr = float(self.stiff_entry_fshr.get()) if hasattr(self, "stiff_entry_fshr") and self.stiff_entry_fshr.get().strip() else 0.70

            res = calculate_stern_stiffener_scantling(
                P_SS=pss, s=s, l_bdg=l_bdg, l_shr=l_shr,
                d_shr=d_shr, h_w=h_w, t_p=t_p, R_eH=reh,
                f_pl=f_pl, f_shr=f_shr,
                t_wa=twa, Z_pl_act=zact,
                profile_type=p_type, b_f=bf_val, t_f=tf_val, phi_w_deg=phiw,
                has_tripping_bracket=has_trip
            )

            # 若用户留空，则将公式自动推导的实际塑性模数回显
            if zact is None and res.Z_pl_act is not None:
                self.stiff_entry_zact.delete(0, tk.END)
                self.stiff_entry_zact.insert(0, f"{res.Z_pl_act:.2f}")

            if res.t_w_compliant is True and res.Z_compliant is True:
                self.stiff_badge.configure(text=f"✅ 骨材厚度与模数全合格 (PASS)", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif res.t_w_compliant is False or res.Z_compliant is False:
                self.stiff_badge.configure(text=f"❌ 骨材存在不合格项 (FAIL)", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.stiff_badge.configure(text=f"ℹ️ 要求 tw={res.t_w_req:.2f}mm, Zpl={res.Z_pl_req:.1f}cm³", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 艉部骨材 (Stern Stiffener) 尺寸与模数校核报告\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [3.2]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"设计艉部砰击压力 P_SS : {res.P_SS:.2f} kN/m²\n"
                f"骨材设计压力 P_st     : {res.P_st:.2f} kN/m² (P_st = 0.5 · P_SS)\n"
                f"间距 s: {res.s:.2f} m, 弯曲跨长 l_bdg: {res.l_bdg:.2f} m, 剪切跨长 l_shr: {res.l_shr:.2f} m\n"
                f"剪切屈服极限 tau_eH   : {res.tau_eH:.2f} N/mm² (ReH / √3)\n"
                f"腹板高 hw={res.h_w:.0f} mm, 剪切高 d_shr={res.d_shr:.0f} mm, 带板厚 tp={res.t_p:.1f} mm\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【腹板厚度校核 (剪力要求)】\n"
                f"• 腹板最小净厚度要求 tw_req: {res.t_w_req:.3f} mm (剪力系数 f_shr={f_shr:.2f})\n"
            )
            if res.t_wa is not None:
                report += f"• 实际腹板净厚度 tw_act    : {res.t_wa:.2f} mm (裕量比={res.ratio_tw:.3f}) [{'✅合格' if res.t_w_compliant else '❌不足'}]\n"

            report += (
                f"───────────────────────────────────────────────────────────────\n"
                f"【塑性截面模数校核 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])】\n"
                f"• 弯矩贡献项 Z_pl_bend     : {res.Z_pl_bend:.2f} cm³ (弯矩系数 f_pl={f_pl:.1f})\n"
                f"• 剪力折减附加项 Z_shear   : {res.Z_pl_shear_add:.2f} cm³\n"
                f"• 要求塑性模数总计 Z_pl_req: {res.Z_pl_req:.2f} cm³\n"
                f"• 选定型材规格类型         : {res.profile_type}\n"
                f"• 腹板夹角 phi_w           : {res.phi_w_deg:.1f}° ({'正交/大角度 >=75° 采用标准公式' if res.phi_w_deg >= 75.0 else '倾斜 <75° 计入投影与面板偏心项'})\n"
                f"  - 侧扭屈曲折减系数       : beta={res.beta:.4f}, gamma={res.gamma:.4f}\n"
                f"  - 截面有效净塑性模数 Z_pl: {res.Z_pl_calc:.2f} cm³\n"
            )
            if res.Z_pl_act is not None:
                report += f"• 实际采用模数 Z_pl_act    : {res.Z_pl_act:.2f} cm³ (裕量比={res.ratio_Z:.3f}) [{'✅合格' if res.Z_compliant else '❌不足'}]\n"
            report += f"═══════════════════════════════════════════════════════════════\n"

            self.stiff_txt_res.delete("1.0", tk.END)
            self.stiff_txt_res.insert("1.0", report)

        except Exception as err:
            self.stiff_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.stiff_txt_res.delete("1.0", tk.END)
            self.stiff_txt_res.insert("1.0", f"⚠️ 骨材计算异常: {err}")

    # ------------------------------------------------------------------------
    # Tab 3: 艉部主要支撑构件 PSM (纵桁 Girders / 强肋骨 Web Frames)
    # ------------------------------------------------------------------------
    def _build_tab_psm(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="艉部纵桁/强肋骨输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 跨长 l_bdg 与 l_shr
        ctk.CTkLabel(in_frame, text="有效弯曲跨长 l_bdg (m):").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lbdg = ctk.CTkEntry(in_frame)
        self.psm_entry_lbdg.insert(0, "3.6")
        self.psm_entry_lbdg.grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(in_frame, text="有效剪切跨长 l_shr (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lshr = ctk.CTkEntry(in_frame)
        self.psm_entry_lshr.insert(0, "3.2")
        self.psm_entry_lshr.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 间距 l1, l2 -> S
        s_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        s_box.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        s_box.columnconfigure(1, weight=1)
        s_box.columnconfigure(3, weight=1)

        ctk.CTkLabel(s_box, text="相邻跨距 l1 (m):").grid(row=0, column=0, sticky="w")
        self.psm_entry_l1 = ctk.CTkEntry(s_box, width=65)
        self.psm_entry_l1.insert(0, "2.4")
        self.psm_entry_l1.grid(row=0, column=1, sticky="ew", padx=(4, 8))

        ctk.CTkLabel(s_box, text="l2 (m):").grid(row=0, column=2, sticky="w")
        self.psm_entry_l2 = ctk.CTkEntry(s_box, width=65)
        self.psm_entry_l2.insert(0, "2.4")
        self.psm_entry_l2.grid(row=0, column=3, sticky="ew", padx=4)

        # 腹板未加强板格宽度 b (mm)
        ctk.CTkLabel(in_frame, text="腹板未加强宽度 b (mm):", font=ctk.CTkFont(weight="bold")).grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_bpanel = ctk.CTkEntry(in_frame)
        self.psm_entry_bpanel.insert(0, "800.0")
        self.psm_entry_bpanel.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        # 弯矩与剪力系数
        f_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        f_box.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        f_box.columnconfigure(1, weight=1)
        f_box.columnconfigure(3, weight=1)

        ctk.CTkLabel(f_box, text="弯矩系数 f_bdg (≥10):").grid(row=0, column=0, sticky="w")
        self.psm_entry_fbdg = ctk.CTkEntry(f_box, width=65)
        self.psm_entry_fbdg.insert(0, "12.0")
        self.psm_entry_fbdg.grid(row=0, column=1, sticky="ew", padx=(4, 8))

        ctk.CTkLabel(f_box, text="剪力系数 f_shr:").grid(row=0, column=2, sticky="w")
        self.psm_entry_fshr = ctk.CTkEntry(f_box, width=65)
        self.psm_entry_fshr.insert(0, "0.5")
        self.psm_entry_fshr.grid(row=0, column=3, sticky="ew", padx=4)

        # 实际构件属性输入
        sec_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        sec_box.grid(row=5, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        sec_box.columnconfigure(1, weight=1)

        ctk.CTkLabel(sec_box, text="【实际构件尺寸 - 供应力与厚度校核】", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=4)

        ctk.CTkLabel(sec_box, text="实际腹板净厚度 tw_act (mm):").grid(row=1, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_twact = ctk.CTkEntry(sec_box)
        self.psm_entry_twact.insert(0, "12.0")
        self.psm_entry_twact.grid(row=1, column=1, sticky="ew", padx=6, pady=3)

        ctk.CTkLabel(sec_box, text="实际剪切面积 Ashr_off (cm²):").grid(row=2, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_ashr_off = ctk.CTkEntry(sec_box)
        self.psm_entry_ashr_off.insert(0, "50.0")
        self.psm_entry_ashr_off.grid(row=2, column=1, sticky="ew", padx=6, pady=3)

        ctk.CTkLabel(sec_box, text="实际净剖面模数 Z_off (cm³):").grid(row=3, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_zoff = ctk.CTkEntry(sec_box)
        self.psm_entry_zoff.insert(0, "2000.0")
        self.psm_entry_zoff.grid(row=3, column=1, sticky="ew", padx=6, pady=3)

        # 右侧结果
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程 (Results)")
        out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        out_frame.columnconfigure(0, weight=1)

        _enable_shift_hscroll(h_scroll, in_frame, out_frame)

        self.psm_badge = ctk.CTkLabel(
            out_frame, text="等待计算...", corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"), text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"), height=40
        )
        self.psm_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 12))

        self.psm_txt_res = ctk.CTkTextbox(out_frame, height=390, font=ctk.CTkFont(family="Consolas", size=13))
        self.psm_txt_res.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

    def _calc_psm(self):
        try:
            pss = float(self.entry_p_ss.get())
            reh = float(self.entry_reh.get())
            l_bdg = float(self.psm_entry_lbdg.get())
            l_shr = float(self.psm_entry_lshr.get())
            l1 = float(self.psm_entry_l1.get())
            l2 = float(self.psm_entry_l2.get())
            b_pan = float(self.psm_entry_bpanel.get())
            fbdg = float(self.psm_entry_fbdg.get())
            fshr = float(self.psm_entry_fshr.get())

            tw_act_str = self.psm_entry_twact.get().strip()
            tw_act = float(tw_act_str) if tw_act_str else None
            ashr_str = self.psm_entry_ashr_off.get().strip()
            ashr_off = float(ashr_str) if ashr_str else None
            zoff_str = self.psm_entry_zoff.get().strip()
            zoff = float(zoff_str) if zoff_str else None

            res = calculate_stern_psm_scantling(
                P_SS=pss, l_1=l1, l_2=l2, l_bdg=l_bdg, l_shr=l_shr,
                b_panel=b_pan, f_bdg=fbdg, f_shr=fshr, R_eH=reh,
                t_w_act=tw_act, A_shr_off=ashr_off, Z_off=zoff
            )

            is_ok = True
            if res.tw_compliant is False or res.Ashr_compliant is False or res.stress_compliant is False:
                is_ok = False

            if res.tw_compliant is True and res.Ashr_compliant is True and (res.stress_compliant in (True, None)):
                self.psm_badge.configure(text="✅ 艉部构件尺寸与应力全合格 (PASS)", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif not is_ok:
                self.psm_badge.configure(text="❌ 艉部构件存在不满足项 (FAIL)", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.psm_badge.configure(text=f"ℹ️ 要求 tw={res.t_w_min:.2f}mm, Ashr={res.A_shr_req:.1f}cm²", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 艉部主要支撑构件尺寸与应力报告\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.3 [3.3]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"设计艉部抨击压力 : P_SS = {res.P_SS:.2f} kN/m²\n"
                f"PSM 作用设计压力 : P_PSM = {res.P_PSM:.2f} kN/m² (P_PSM = 0.4 · P_SS)\n"
                f"构件间距 S       : {res.S:.2f} m [S = (l1+l2)/2, l1={res.l_1:.2f}, l2={res.l_2:.2f}]\n"
                f"跨长             : 弯曲 l_bdg={res.l_bdg:.2f} m, 剪切 l_shr={res.l_shr:.2f} m\n"
                f"腹板未加强板格宽 : b = {res.b_panel:.0f} mm\n"
                f"系数             : f_bdg={res.f_bdg:.1f} (≥10), f_shr={res.f_shr:.2f}\n"
                f"材料强度         : ReH={res.R_eH:.0f} N/mm², 剪切屈服极限 tau_eH={res.tau_eH:.2f} N/mm²\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【构件尺寸要求】\n"
                f"• 腹板最小净厚度要求 tw_min : {res.t_w_min:.3f} mm [tw = (b/75)·√(ReH/235)]\n"
                f"• 有效剪切面积要求 Ashr_req : {res.A_shr_req:.2f} cm² [Ashr = 10·fshr·PPSM·S·l_shr / tau_eH]\n"
                f"• 有效剖面模数要求 Z_req    : {res.Z_req:.2f} cm³ [Z = 1000·PPSM·S·l_bdg² / (fbdg·ReH)]\n"
            )
            if res.t_w_act is not None:
                report += f"• 实际腹板净厚度 tw_act     : {res.t_w_act:.2f} mm [{'✅合格' if res.tw_compliant else '❌不足'}]\n"
            if res.A_shr_off is not None:
                report += f"• 实际有效剪切面积 Ashr_off : {res.A_shr_off:.2f} cm² [{'✅合格' if res.Ashr_compliant else '❌不足'}]\n"

            if res.sigma_act is not None or res.tau_act is not None:
                report += f"───────────────────────────────────────────────────────────────\n【实际构件应力校核】\n"
                if res.sigma_act is not None:
                    report += f"• 正应力 σ : {res.sigma_act:.2f} N/mm² (许用: {res.sigma_perm:.1f} N/mm²) [{'✅合格' if res.sigma_act <= res.sigma_perm else '❌超限'}]\n"
                if res.tau_act is not None:
                    report += f"• 剪应力 τ : {res.tau_act:.2f} N/mm² (许用: {res.tau_perm:.1f} N/mm²) [{'✅合格' if res.tau_act <= res.tau_perm else '❌超限'}]\n"

            report += f"═══════════════════════════════════════════════════════════════\n"

            self.psm_txt_res.delete("1.0", tk.END)
            self.psm_txt_res.insert("1.0", report)

        except Exception as err:
            self.psm_badge.configure(text="❌ 计算异常: 请检查输入", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            self.psm_txt_res.delete("1.0", tk.END)
            self.psm_txt_res.insert("1.0", f"⚠️ PSM 计算异常: {err}")

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步材料系数 k 并重新执行校核"""
        if not isinstance(params, dict):
            return
        if "k" in params and params.get("k") is not None:
            self.set_material_by_k(params.get("k"))
        self.calculate()

    def calculate(self):
        """统一计算入口，执行艉部外板、骨材与 PSM 全部校核"""
        self._calc_plat()
        self._calc_stiff()
        self._calc_psm()

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前艉部砰击构件校核界面的所有输入参数"""
        return {
            "p_ss": self.entry_p_ss.get(),
            "combo_mat": self.combo_mat.get(),
            "reh": self.entry_reh.get(),
            "tc": self.entry_tc.get(),
            "plat_b": self.plat_entry_b.get(),
            "plat_a": self.plat_entry_a.get(),
            "plat_cd": self.plat_entry_cd.get(),
            "plat_tact": self.plat_entry_tact.get(),
            "stiff_s": self.stiff_entry_s.get(),
            "stiff_profile": self.stiff_combo_profile.get(),
            "stiff_bf": self.stiff_entry_bf.get(),
            "stiff_tf": self.stiff_entry_tf.get(),
            "stiff_tripping": self.stiff_combo_tripping.get() if hasattr(self, "stiff_combo_tripping") else "",
            "stiff_lbdg": self.stiff_entry_lbdg.get(),
            "stiff_lshr": self.stiff_entry_lshr.get(),
            "stiff_dshr": self.stiff_entry_dshr.get(),
            "stiff_hw": self.stiff_entry_hw.get(),
            "stiff_tp": self.stiff_entry_tp.get(),
            "stiff_phiw": self.stiff_entry_phiw.get(),
            "stiff_twa": self.stiff_entry_twa.get(),
            "stiff_fpl": self.stiff_entry_fpl.get() if hasattr(self, "stiff_entry_fpl") else "16.0",
            "stiff_fshr": self.stiff_entry_fshr.get() if hasattr(self, "stiff_entry_fshr") else "0.70",
            "stiff_zact": self.stiff_entry_zact.get(),
            "psm_lbdg": self.psm_entry_lbdg.get(),
            "psm_lshr": self.psm_entry_lshr.get(),
            "psm_l1": self.psm_entry_l1.get(),
            "psm_l2": self.psm_entry_l2.get(),
            "psm_bpanel": self.psm_entry_bpanel.get(),
            "psm_fbdg": self.psm_entry_fbdg.get(),
            "psm_fshr": self.psm_entry_fshr.get(),
            "psm_twact": self.psm_entry_twact.get(),
            "psm_ashr_off": self.psm_entry_ashr_off.get(),
            "psm_zoff": self.psm_entry_zoff.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复艉部砰击构件校核界面的输入参数，并自动重新校核"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "p_ss" in data: _set_entry(self.entry_p_ss, data["p_ss"])
        if "combo_mat" in data: self.combo_mat.set(str(data["combo_mat"]))
        if "reh" in data: _set_entry(self.entry_reh, data["reh"])
        if "tc" in data: _set_entry(self.entry_tc, data["tc"])
        if "plat_b" in data: _set_entry(self.plat_entry_b, data["plat_b"])
        if "plat_a" in data: _set_entry(self.plat_entry_a, data["plat_a"])
        if "plat_cd" in data: _set_entry(self.plat_entry_cd, data["plat_cd"])
        if "plat_tact" in data: _set_entry(self.plat_entry_tact, data["plat_tact"])
        if "stiff_s" in data: _set_entry(self.stiff_entry_s, data["stiff_s"])
        if "stiff_profile" in data:
            self.stiff_combo_profile.set(str(data["stiff_profile"]))
            self._on_profile_type_changed(str(data["stiff_profile"]))
        if "stiff_bf" in data: _set_entry(self.stiff_entry_bf, data["stiff_bf"])
        if "stiff_tf" in data: _set_entry(self.stiff_entry_tf, data["stiff_tf"])
        if "stiff_tripping" in data and hasattr(self, "stiff_combo_tripping"):
            self.stiff_combo_tripping.set(str(data["stiff_tripping"]))
        if "stiff_lbdg" in data: _set_entry(self.stiff_entry_lbdg, data["stiff_lbdg"])
        if "stiff_lshr" in data: _set_entry(self.stiff_entry_lshr, data["stiff_lshr"])
        if "stiff_dshr" in data: _set_entry(self.stiff_entry_dshr, data["stiff_dshr"])
        if "stiff_hw" in data: _set_entry(self.stiff_entry_hw, data["stiff_hw"])
        if "stiff_tp" in data: _set_entry(self.stiff_entry_tp, data["stiff_tp"])
        if "stiff_phiw" in data: _set_entry(self.stiff_entry_phiw, data["stiff_phiw"])
        if "stiff_twa" in data: _set_entry(self.stiff_entry_twa, data["stiff_twa"])
        if "stiff_fpl" in data and hasattr(self, "stiff_entry_fpl"): _set_entry(self.stiff_entry_fpl, data["stiff_fpl"])
        if "stiff_fshr" in data and hasattr(self, "stiff_entry_fshr"): _set_entry(self.stiff_entry_fshr, data["stiff_fshr"])
        if "stiff_zact" in data: _set_entry(self.stiff_entry_zact, data["stiff_zact"])
        if "psm_lbdg" in data: _set_entry(self.psm_entry_lbdg, data["psm_lbdg"])
        if "psm_lshr" in data: _set_entry(self.psm_entry_lshr, data["psm_lshr"])
        if "psm_l1" in data: _set_entry(self.psm_entry_l1, data["psm_l1"])
        if "psm_l2" in data: _set_entry(self.psm_entry_l2, data["psm_l2"])
        if "psm_bpanel" in data: _set_entry(self.psm_entry_bpanel, data["psm_bpanel"])
        if "psm_fbdg" in data: _set_entry(self.psm_entry_fbdg, data["psm_fbdg"])
        if "psm_fshr" in data: _set_entry(self.psm_entry_fshr, data["psm_fshr"])
        if "psm_twact" in data: _set_entry(self.psm_entry_twact, data["psm_twact"])
        if "psm_ashr_off" in data: _set_entry(self.psm_entry_ashr_off, data["psm_ashr_off"])
        if "psm_zoff" in data: _set_entry(self.psm_entry_zoff, data["psm_zoff"])
        try:
            self._calc_plat()
            self._calc_stiff()
            self._calc_psm()
        except Exception:
            pass


# ============================================================================
# 综合容器类: SternSlammingFrame (包含压力与构件尺寸校核两个子页面)
# ============================================================================

class SternSlammingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    艉部砰击综合计算器容器 (包含压力计算与构件尺寸校核)。
    用于独立调试运行时同时展示两个板块。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        tab_pres = self.tabview.add(" 🌊 艉部砰击压力计算 (Stern Pressure) ")
        tab_scant = self.tabview.add(" 🛡️ 构件尺寸与应力校核 (Scantling & Stress) ")

        tab_pres.columnconfigure(0, weight=1)
        tab_pres.rowconfigure(0, weight=1)
        self.pressure_ui = SternSlamPressureFrame(tab_pres)
        self.pressure_ui.grid(row=0, column=0, sticky="nsew")

        tab_scant.columnconfigure(0, weight=1)
        tab_scant.rowconfigure(0, weight=1)
        self.scantling_ui = SternSlamScantlingFrame(tab_scant)
        self.scantling_ui.grid(row=0, column=0, sticky="nsew")
        self.stern_slam_pressure_ui = self.pressure_ui
        self.stern_slam_scantling_ui = self.scantling_ui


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

    root.title("艉部砰击载荷与构件尺寸校核系统 (独立测试)")
    root.geometry("1180, 800")
    root.minsize(980, 640)

    app_frame = SternSlammingFrame(root)
    app_frame.pack(fill="both", expand=True)

    root.mainloop()
