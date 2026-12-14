"""
底部砰击压力与构件尺寸应力校核 UI 模块 (Bottom Slamming UI Module)
=============================================================================
规范依据: DNV-RU-SHIP 及 bottom_slamming.docx
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - BottomSlamPressureFrame: 底部砰击压力计算 (Level 3 子页面 1)
     - BottomSlamScantlingFrame: 构件尺寸与应力校核 (Level 3 子页面 2)
     - BottomSlammingFrame: 包含压力与构件两者的综合选项卡容器 (支持单独运行测试)
  2. 包含规范图表与变量定义弹窗 (Figure 2: 0.15 TF, B_B, x1 示意图与解释)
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
    from core.rules.dnv.bottom_slamming_rules import (
        BottomSlammingPressureResult,
        BottomPlatingScantlingResult,
        BottomStiffenerScantlingResult,
        BottomPSMScantlingResult,
        calculate_bottom_slamming_pressure,
        calculate_bottom_plating_scantling,
        calculate_bottom_stiffener_scantling,
        calculate_bottom_psm_scantling,
        calculate_effective_plastic_section_modulus,
    )
except ImportError:
    from core.rules.dnv.bottom_slamming_rules import (
        BottomSlammingPressureResult,
        BottomPlatingScantlingResult,
        BottomStiffenerScantlingResult,
        BottomPSMScantlingResult,
        calculate_bottom_slamming_pressure,
        calculate_bottom_plating_scantling,
        calculate_bottom_stiffener_scantling,
        calculate_bottom_psm_scantling,
        calculate_effective_plastic_section_modulus,
    )


from core.assets import dnv_resource_path


def find_bottom_slam_asset(filename: str = "Figure_bottom_slam.png") -> Optional[str]:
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
# 弹窗辅助类: Figure 2 示意图与变量解释
# ============================================================================

class BottomSlamHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 Figure 2 船底宽度 B_B、吃水 0.15 TF、位置 x1 示意图与文字定义"""
    def __init__(self, master=None, topic: str = "fig2"):
        super().__init__(master)
        self.title("DNV 规范 Figure 2 底部砰击几何定义与示意图")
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
            text="【DNV 规范 Figure 2 底部砰击几何尺寸与压力分布定义】",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        title_lbl.pack(anchor="w", padx=10, pady=(8, 4))

        desc_text = (
            "1. 船底宽度 B_B (m):\n"
            "   • 定义为在所考虑横剖面处，位于基线 (Baseline) 上方 0.15 TF 高度处测得的船底宽度。\n"
            "   • 规范限值: B_B 不得大于 1.35 TF 与 0.55 √L 中的较小者。\n\n"
            "2. 纵向位置 x 与平台期界限 x₁ (m):\n"
            "   • x 为从艏端 F.E. (Forward End) 向量取至所考虑横剖面的纵向距离。\n"
            "   • 平台期界限 x₁ = [1.2 - C_B^(1/3) - L / 2500] · L。\n"
            "   • 规范规定: 计算中 x 无需取小于 x₁ (即在 F.E. 与 x₁ 之间，取 x = x₁ 计算包络极大值压力)。\n\n"
            "3. 砰击影响区尾界 x_aft (m):\n"
            "   • 当 (0.56 - L / 1250 - x / L) ≤ 0 时，即 x ≥ (0.56 - L / 1250) · L 时，超出砰击影响区，P_SL = 0。"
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

        fig_path = find_bottom_slam_asset("Figure_bottom_slam.png")
        if fig_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(fig_path)
                orig_w, orig_h = pil_img.size
                scale = min(680 / orig_w, 340 / orig_h, 1.0)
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
                text="未找到示意图文件 Figure_bottom_slam.png",
                font=ctk.CTkFont(size=12)
            )
            no_img_lbl.grid(row=0, column=0, padx=10, pady=30)

        close_btn = ctk.CTkButton(self, text="关闭说明 (Close)", width=120, command=self.destroy)
        close_btn.grid(row=2, column=0, pady=10)


# ============================================================================
# 页面 1: 底部砰击压力计算 (BottomSlamPressureFrame)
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


class BottomSlamPressureFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    底部砰击设计压力计算界面 (Design Bottom Slamming Pressure PSL)
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持单独运行。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[BottomSlammingPressureResult] = None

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
            text="🌊 底部砰击载荷计算 (Design Bottom Slamming Pressure)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [3.1]  |  公式: P_SL = (c1·c2 / T_F) · B_B · (0.56 - L/1250 - x/L)",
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
        self.in_frame = ctk.CTkScrollableFrame(parent, width=480, corner_radius=10, label_text="🌊 底部砰击参数输入 (Inputs & Conditions)")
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

        # 2. 工况选择 (Normal Ballast TF-f vs Empty Ballast TF-e)
        ctk.CTkLabel(in_frame, text="营运计算工况:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, sticky="w", padx=8, pady=5)
        self.combo_cond = ctk.CTkComboBox(
            in_frame,
            values=[
                "正常压载工况 (Normal Ballast, TF-f)",
                "艏部空舱营运工况 (Empty Ballast Tanks, TF-e)"
            ],
            width=260
        )

        self.combo_cond.set("正常压载工况 (Normal Ballast, TF-f)")
        self.combo_cond.grid(row=1, column=1, sticky="ew", padx=8, pady=5)

        # 3. 艏端吃水 TF (m)
        ctk.CTkLabel(in_frame, text="艏端吃水 TF (m):", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, sticky="w", padx=8, pady=5)
        self.entry_tf = ctk.CTkEntry(in_frame)
        self.entry_tf.insert(0, "5.0")
        self.entry_tf.grid(row=2, column=1, sticky="ew", padx=8, pady=5)

        # 4. 方形系数 CB
        ctk.CTkLabel(in_frame, text="方形系数 CB (Block Coeff):").grid(row=3, column=0, sticky="w", padx=8, pady=5)
        self.entry_cb = ctk.CTkEntry(in_frame)
        self.entry_cb.insert(0, "0.80")
        self.entry_cb.grid(row=3, column=1, sticky="ew", padx=8, pady=5)

        # 5. 底宽 B_B (m) (基线上方 0.15 TF 处)
        B_B_lbl_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        B_B_lbl_frame.grid(row=4, column=0, sticky="w", padx=8, pady=5)
        ctk.CTkLabel(B_B_lbl_frame, text="校核剖面底宽 B_B (m):", font=ctk.CTkFont(weight="bold")).pack(side="left")

        btn_B_B_help = ctk.CTkButton(B_B_lbl_frame, text="❓ 图2定义", width=70, height=22, command=lambda: BottomSlamHelpDialog(self, "fig2"))
        btn_B_B_help.pack(side="left", padx=6)

        self.entry_B_B = ctk.CTkEntry(in_frame)
        self.entry_B_B.insert(0, "6.0")
        self.entry_B_B.grid(row=4, column=1, sticky="ew", padx=8, pady=5)

        # 6. 纵向距离 x (m) (距艏端 F.E. 距离)
        x_lbl_frame = ctk.CTkFrame(in_frame, fg_color="transparent")
        x_lbl_frame.grid(row=5, column=0, sticky="w", padx=8, pady=5)
        ctk.CTkLabel(x_lbl_frame, text="距艏端距离 x (m):", font=ctk.CTkFont(weight="bold")).pack(side="left")

        btn_x_help = ctk.CTkButton(x_lbl_frame, text="❓ x1范围", width=65, height=22, command=lambda: BottomSlamHelpDialog(self, "x1"))
        btn_x_help.pack(side="left", padx=6)

        self.entry_x = ctk.CTkEntry(in_frame)
        self.entry_x.insert(0, "30.0")
        self.entry_x.grid(row=5, column=1, sticky="ew", padx=8, pady=5)

        # 7. 压载舱满载扣减选项 (Sec. 2.1.2)
        reduc_card = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        reduc_card.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        reduc_card.columnconfigure(1, weight=1)

        self.chk_reduc_var = tk.BooleanVar(value=False)
        self.chk_reduc = ctk.CTkCheckBox(
            reduc_card,
            text="考虑底部满载压载舱折减",
            variable=self.chk_reduc_var,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            command=self._on_toggle_reduction
        )
        
        self.chk_reduc.grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        ctk.CTkLabel(reduc_card, text="压载舱高度 h (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_h_ballast = ctk.CTkEntry(reduc_card)
        self.entry_h_ballast.insert(0, "1.8")
        self.entry_h_ballast.configure(state="disabled")
        self.entry_h_ballast.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(
            reduc_card,
            text="注:在进行双层底肋板与纵桁强度评估时，h 的取值不得大于双层底高度。",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 6))

        # 规范要点提示卡片
        info_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        info_box.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        info_txt = (
            "💡 计算逻辑提示:\n"
            "• P_SL = (c1·c2 / TF) · B_B · (0.56 - L/1250 - x/L)\n"
            "• c1: L≤150m 取 L^(1/3)；L>150m 取 (225-0.5L)^(1/3)\n"
            "• c2 = 1675·(1 - 20·TF/L)；当 TF ≥ 0.05L 时无底部砰击\n"
            "• B_B ≤ min(1.35·TF, 0.55·√L)；若超出将自动取上限\n"
            "• x 最小取 x1 = [1.2 - CB^(1/3) - L/2500]·L"
        )
        ctk.CTkLabel(info_box, text=info_txt, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=8, pady=6)

    def _on_toggle_reduction(self):
        if self.chk_reduc_var.get():
            self.entry_h_ballast.configure(state="normal")
        else:
            self.entry_h_ballast.configure(state="disabled")

    # ------------------------------------------------------------------------
    # 右侧结果卡片
    # ------------------------------------------------------------------------
    def _build_result_card(self, parent=None):
        parent = parent or self
        self.out_frame = ctk.CTkScrollableFrame(parent, width=540, corner_radius=10, label_text="📊 底部砰击压力计算结论 (Results & Breakdown)")
        self.out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.out_frame.columnconfigure(0, weight=1)
        out_frame = self.out_frame

        if hasattr(self, "h_scroll") and hasattr(self, "in_frame"):
            _enable_shift_hscroll(self.h_scroll, self.in_frame, self.out_frame)

        # 核心压力徽章
        self.badge_psl = ctk.CTkLabel(
            out_frame,
            text="等待计算...",
            corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"),
            text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            height=42
        )
        self.badge_psl.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))

        # 中间参数速览表
        self.param_table = ctk.CTkTextbox(out_frame, height=390, font=ctk.CTkFont(family="Consolas", size=13))
        self.param_table.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)

        # 复制计算书按钮
        btn_copy = ctk.CTkButton(
            out_frame,
            text="📋 复制底部砰击压力计算书",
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
            T_F = float(self.entry_tf.get())
            C_B = float(self.entry_cb.get())
            B_B = float(self.entry_B_B.get())
            x = float(self.entry_x.get())

            cond_str = "empty_ballast" if "空舱" in self.combo_cond.get() else "normal_ballast"
            has_reduc = self.chk_reduc_var.get()
            h_b = float(self.entry_h_ballast.get()) if has_reduc else 0.0

            res = calculate_bottom_slamming_pressure(
                L=L, T_F=T_F, B_B=B_B, x=x, C_B=C_B,
                condition=cond_str, has_ballast_reduction=has_reduc, h_ballast=h_b
            )
            self.last_result = res

            # 仅在用户手动点击计算按钮时若有告警才弹窗，避免在启动或联动时阻塞界面
            if res.warnings and show_dialog:
                safe_warnings = [w.replace("•", "-") for w in res.warnings]
                warn_msg = "【规范约束提示 / 异常说明】\n\n" + "\n\n".join(f"- {w}" for w in safe_warnings)
                try:
                    messagebox.showwarning("规范约束提示", warn_msg)
                except Exception:
                    pass

            # 更新结果徽章
            if not res.in_slamming_region or res.P_SL == 0:
                self.badge_psl.configure(
                    text=f"ℹ️ 设计底部砰击压力 P_SL = {res.P_SL:.1f} kN/m² (不在砰击区或吃水过深)",
                    fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff"
                )
            else:
                self.badge_psl.configure(
                    text=f"🌊 设计底部砰击压力 P_SL = {res.P_SL:.2f} kN/m²",
                    fg_color=("#16a34a", "#15803d"), text_color="#ffffff"
                )

            # 编写计算报告
            cond_desc = "正常压载工况 (Normal Ballast, TF-f)" if res.condition == "normal_ballast" else "空舱营运工况 (Empty Ballast, TF-e)"
            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 船舶底部砰击设计载荷计算书 (Bottom Slamming Assessment)\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.1]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"【主尺度与输入条件】\n"
                f"• 船长 L                    : {res.L:.2f} m\n"
                f"• 计算工况                  : {cond_desc}\n"
                f"• 输入吃水 TF_input         : {res.T_F_input:.3f} m\n"
                f"• 规范采用吃水 TF_applied   : {res.T_F_applied:.3f} m (CB={res.C_B:.3f})\n"
                f"• 输入底宽 B_B_input         : {res.B_B_input:.3f} m (0.15·TF 处)\n"
                f"• 底宽规范限值 B_B_limit     : {res.B_B_limit:.3f} m [min(1.35·TF, 0.55·√L)]\n"
                f"• 规范采用底宽 B_B_applied   : {res.B_B_applied:.3f} m\n"
                f"• 输入截面距艏端距离 x      : {res.x_input:.2f} m\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【纵向范围与位置参数】\n"
                f"• 平台期下界 x1             : {res.x_1:.3f} m\n"
                f"• 实际计算采用位置 x_eff    : {res.x_applied:.3f} m [max(x, x1)]\n"
                f"• 船底砰击影响区尾界 x_aft  : {res.x_aft_limit:.3f} m [(0.56 - L/1250)·L]\n"
                f"• 是否处于砰击影响区        : {'是 (Yes)' if res.in_slamming_region else '否 (No, x > x_aft)'}\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【计算中间系数】\n"
                f"• 船长系数 c1               : {res.c_1:.4f}\n"
                f"• 吃水深度系数 c2           : {res.c_2:.2f} [1675·(1 - 20·TF/L)]\n"
                f"• 几何衰减项 (0.56-L/1250-x/L): {res.geo_factor:.4f}\n"
                f"• 基础计算压力 P_SL_raw     : {res.P_SL_raw:.2f} kN/m²\n"
            )
            if res.has_ballast_reduction:
                report += (
                    f"───────────────────────────────────────────────────────────────\n"
                    f"【压载水压力扣减项 (Sec.2.1.2)】\n"
                    f"• 压载舱水头高度 h          : {res.h_ballast:.2f} m\n"
                    f"• 扣减压力 ΔP = 14 · h      : -{res.P_reduction:.2f} kN/m²\n"
                )
            report += (
                f"═══════════════════════════════════════════════════════════════\n"
                f"【最终结论】\n"
                f"🌟 设计底部砰击压力 P_SL    : {res.P_SL:.2f} kN/m²\n"
                f"═══════════════════════════════════════════════════════════════\n"
            )
            if res.warnings:
                report += "\n【规范约束与告警记录】\n" + "\n".join(f"• {w}" for w in res.warnings) + "\n"

            self.param_table.delete("1.0", tk.END)
            self.param_table.insert("1.0", report)

        except Exception as err:
            if show_dialog:
                try:
                    messagebox.showerror("输入或计算错误", f"计算底部砰击压力出现错误: {err}")
                except Exception:
                    pass

    def _copy_results(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.param_table.get("1.0", tk.END).strip())
            messagebox.showinfo("复制成功", "底部砰击压力计算书已复制到剪贴板！")
        except Exception as e:
            messagebox.showwarning("提示", f"复制失败: {e}")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前底部砰击压力界面的输入参数"""
        return {
            "L": self.entry_l.get(),
            "cond": self.combo_cond.get(),
            "TF": self.entry_tf.get(),
            "CB": self.entry_cb.get(),
            "B_B": self.entry_B_B.get(),
            "x": self.entry_x.get(),
            "has_reduc": self.chk_reduc_var.get(),
            "h_ballast": self.entry_h_ballast.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复底部砰击压力界面的输入参数，并自动触发计算"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "L" in data: _set_entry(self.entry_l, data["L"])
        if "cond" in data: self.combo_cond.set(str(data["cond"]))
        if "TF" in data: _set_entry(self.entry_tf, data["TF"])
        if "CB" in data: _set_entry(self.entry_cb, data["CB"])
        if "B_B" in data: _set_entry(self.entry_B_B, data["B_B"])
        if "x" in data: _set_entry(self.entry_x, data["x"])
        if "has_reduc" in data:
            self.chk_reduc_var.set(bool(data["has_reduc"]))
            self._on_toggle_reduction()
        if "h_ballast" in data: _set_entry(self.entry_h_ballast, data["h_ballast"])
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
# 页面 2: 底部砰击构件尺寸与应力校核 (BottomSlamScantlingFrame)
# ============================================================================

class BottomSlamScantlingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    底部砰击构件尺寸与应力校核界面 (Scantling & Stress Assessment for Bottom Slamming)
    包含:
      Tab 1: 外底板 (Bottom Plating)
      Tab 2: 底部长骨材 (Bottom Stiffeners)
      Tab 3: 双层底主要支撑构件 PSM (实肋板 Floors / 纵桁 Girders)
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
            text="🛡️ 特殊规范要求 - 底部砰击构件尺寸与应力校核 (Bottom Slamming Scantlings)",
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

        # 1. 基础砰击压力 P_SL
        lbl_psl = ctk.CTkLabel(header, text="底部设计压力 P_SL (kN/m²):", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"))
        lbl_psl.grid(row=1, column=0, sticky="w", padx=(12, 4), pady=4)

        self.entry_p_sl = ctk.CTkEntry(header, width=90)
        self.entry_p_sl.insert(0, "1000.0")
        self.entry_p_sl.grid(row=1, column=1, sticky="w", padx=4, pady=4)

        btn_sync = ctk.CTkButton(
            header, text="🔄 从底部压力模块同步", width=155, height=32,
            font=ctk.CTkFont(size=12),
            command=self._sync_psl_from_pressure_module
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

    def _sync_psl_from_pressure_module(self):
        found_val = None
        sync_notes = []
        root = self.winfo_toplevel()
        bp = getattr(root, "bottom_slam_pressure_ui", None)
        if bp is None:
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "bottom_slam_pressure_ui"):
                    bp = getattr(child, "bottom_slam_pressure_ui")
                    break
                if hasattr(child, "pressure_ui"):
                    bp = getattr(child, "pressure_ui")
                    break

        if bp is not None:
            res = getattr(bp, "last_result", None)
            if not res and hasattr(bp, "calculate"):
                try:
                    bp.calculate()
                    res = getattr(bp, "last_result", None)
                except Exception as e:
                    print(f"[调试] 自动触发底部压力模块计算异常: {e}")

            if res and getattr(res, "P_SL", None) is not None:
                found_val = res.P_SL

        if found_val is not None and found_val > 0:
            self.entry_p_sl.delete(0, tk.END)
            self.entry_p_sl.insert(0, f"{found_val:.2f}")
            sync_notes.append(f"设计底部砰击压力 P_SL = {found_val:.2f} kN/m²")
            if bp is not None and getattr(bp, "last_result", None) is not None:
                l_sync = getattr(bp.last_result, "L", None)
                if l_sync is not None and hasattr(self, "psm_entry_l"):
                    self.psm_entry_l.delete(0, tk.END)
                    self.psm_entry_l.insert(0, f"{float(l_sync):.1f}")
                    sync_notes.append(f"PSM 船长已同步: L = {float(l_sync):.1f} m")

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
                "未能自动获取到有效的底部砰击压力计算结果 (P_SL ≤ 0 或未在砰击区)。\n"
                "是否直接填入规范常用基准压力 P_SL = 280.0 kN/m² 并同步全局材料？"
            )
            if ans:
                self.entry_p_sl.delete(0, tk.END)
                self.entry_p_sl.insert(0, "280.0")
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

        tab_plat = self.tabview.add(" 1. 外底板厚度校核 (Plating) ")
        tab_stiff = self.tabview.add(" 2. 底部长骨材校核 (Stiffeners) ")
        tab_psm = self.tabview.add(" 3. 双层底实肋板与纵桁 (PSM Floors/Girders) ")

        self._build_tab_plat(tab_plat)
        self._build_tab_stiff(tab_stiff)
        self._build_tab_psm(tab_psm)

    # ------------------------------------------------------------------------
    # Tab 1: 外底板 (Bottom Plating)
    # ------------------------------------------------------------------------
    def _build_tab_plat(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="外底板输入")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(in_frame, text="板格短边跨距 b (mm):").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.plat_entry_b = ctk.CTkEntry(in_frame)
        self.plat_entry_b.insert(0, "650")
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
        self.plat_entry_tact.insert(0, "20.0")
        self.plat_entry_tact.grid(row=3, column=1, sticky="ew", padx=8, pady=6)

        note_card = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        note_card.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        note_txt = (
            "💡 外底板规范公式 (Sec. 3.1):\n"
            "• P_pl = P_SL\n"
            "• 外底板为平板，ka1 = 1.1，ka2 = clamp(b/a, 0.4, 1.0)\n"
            "• t = 0.0158 · ka · b · √(P_pl / (Cd · ReH))\n"
            "• 要求毛厚度 = t_net + tc"
        )
        ctk.CTkLabel(note_card, text=note_txt, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=8, pady=6)

        # 右侧结果
        out_frame = ctk.CTkScrollableFrame(h_scroll, width=540, corner_radius=8, label_text="校核结论与计算过程 (Results)")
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
            psl = float(self.entry_p_sl.get())
            reh = float(self.entry_reh.get())
            tc = float(self.entry_tc.get())
            b = float(self.plat_entry_b.get())
            a = float(self.plat_entry_a.get())
            cd = float(self.plat_entry_cd.get())
            tact_str = self.plat_entry_tact.get().strip()
            tact = float(tact_str) if tact_str else None

            res = calculate_bottom_plating_scantling(
                P_SL=psl, b=b, a=a, R_eH=reh, C_d=cd, t_corr=tc, t_provided_gross=tact
            )

            if res.is_compliant is True:
                self.plat_badge.configure(text=f"✅ 校核合格 (COMPLIANT) - 裕量比: {res.ratio:.2f}", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif res.is_compliant is False:
                self.plat_badge.configure(text=f"❌ 板厚不足 (DEFICIENT) - 裕量比: {res.ratio:.2f}", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.plat_badge.configure(text=f"ℹ️ 净板厚要求 t={res.t_net:.2f} mm", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" 外底板砰击最小厚度计算报告 (Bottom Plating Assessment)\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.1]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"设计底部砰击压力 P_SL : {res.P_SL:.2f} kN/m²\n"
                f"板格设计压力 P_pl     : {res.P_pl:.2f} kN/m² (P_pl = P_SL)\n"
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
            self.plat_txt_res.insert("1.0", f"⚠️ 外底板计算异常: {err}")

    # ------------------------------------------------------------------------
    # Tab 2: 底部骨材 (Bottom Stiffeners)
    # ------------------------------------------------------------------------
    def _build_tab_stiff(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="底部骨材输入")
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
        self.stiff_entry_s.insert(0, "0.65")
        self.stiff_entry_s.grid(row=2, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="有效弯曲跨距 l_bdg (m):").grid(row=3, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lbdg = ctk.CTkEntry(in_frame)
        self.stiff_entry_lbdg.insert(0, "2.4")
        self.stiff_entry_lbdg.grid(row=3, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="有效剪切跨距 l_shr (m):").grid(row=4, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_lshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_lshr.insert(0, "2.0")
        self.stiff_entry_lshr.grid(row=4, column=1, sticky="ew", padx=8, pady=5)

        ctk.CTkLabel(in_frame, text="腹板剪切高度 d_shr (mm):").grid(row=5, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_dshr = ctk.CTkEntry(in_frame)
        self.stiff_entry_dshr.insert(0, "250.0")
        self.stiff_entry_dshr.grid(row=5, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_hw = ctk.CTkLabel(in_frame, text="腹板/球扁高度 hw (mm):")
        self.lbl_hw.grid(row=6, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_hw = ctk.CTkEntry(in_frame)
        self.stiff_entry_hw.insert(0, "250.0")
        self.stiff_entry_hw.grid(row=6, column=1, sticky="ew", padx=8, pady=5)

        self.lbl_tp = ctk.CTkLabel(in_frame, text="带板净厚度 tp (mm):")
        self.lbl_tp.grid(row=7, column=0, sticky="w", padx=8, pady=5)
        self.stiff_entry_tp = ctk.CTkEntry(in_frame)
        self.stiff_entry_tp.insert(0, "16.0")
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
        self.stiff_entry_twa.insert(0, "15.0")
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
            tw = float(twa_str) if twa_str else 12.0
            phiw_str = self.stiff_entry_phiw.get().strip()
            phiw = float(phiw_str) if phiw_str else 90.0
            sel_prof = self.stiff_combo_profile.get().strip()
            sel_lower = sel_prof.lower()

            bf_val = None
            tf_val = None
            has_trip = False
            if hasattr(self, "stiff_combo_tripping") and self.stiff_combo_tripping.get():
                has_trip = "是" in self.stiff_combo_tripping.get()

            # 准确解析型材类型 (按优先级精确匹配，避免子串误判)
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
                b_f=bf_val, t_f=tf_val, phi_w_deg=phiw,
                has_tripping_bracket=has_trip
            )
            self.stiff_entry_zact.delete(0, tk.END)
            self.stiff_entry_zact.insert(0, f"{z_val:.2f}")
        except Exception as e:
            messagebox.showerror("截面推导异常", f"无法推导塑性截面模数，请检查截面尺寸输入是否正确:\n{e}")

    def _calc_stiff(self):
        try:
            psl = float(self.entry_p_sl.get())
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

            # 准确解析型材类型 (按优先级精确匹配，避免子串误判)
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

            res = calculate_bottom_stiffener_scantling(
                P_SL=psl, s=s, l_bdg=l_bdg, l_shr=l_shr,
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
                f" 船底骨材尺寸与模数校核报告\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.2]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"设计底部砰击压力 P_SL : {res.P_SL:.2f} kN/m²\n"
                f"骨材设计压力 P_st     : {res.P_st:.2f} kN/m² (P_st = 0.5 · P_SL)\n"
                f"间距 s: {res.s:.2f} m, 弯曲跨距 l_bdg: {res.l_bdg:.2f} m, 剪切跨距 l_shr: {res.l_shr:.2f} m\n"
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
    # Tab 3: 主要支撑构件 PSM 
    # ------------------------------------------------------------------------
    def _build_tab_psm(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        # 底部横向水平滚动容器 (固定卡片尺寸，保证各分辨率下统一美观)
        h_scroll = ctk.CTkScrollableFrame(tab, orientation="horizontal", fg_color="transparent")
        h_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        _make_hscroll_responsive(h_scroll, min_width=1040)

        in_frame = ctk.CTkScrollableFrame(h_scroll, width=480, corner_radius=8, label_text="双层底实肋板/纵桁输入 (Inputs)")
        in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        in_frame.columnconfigure(1, weight=1)

        # 船长 L (用于判断 L > 90m 适用范围)
        ctk.CTkLabel(in_frame, text="船长 L (m) [规范适用 L>90m]:").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_l = ctk.CTkEntry(in_frame)
        self.psm_entry_l.insert(0, "200.0")
        self.psm_entry_l.grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        # 跨距 l_bdg 与 l_shr
        ctk.CTkLabel(in_frame, text="有效弯曲跨距 l_bdg (m):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lbdg = ctk.CTkEntry(in_frame)
        self.psm_entry_lbdg.insert(0, "4.0")
        self.psm_entry_lbdg.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(in_frame, text="有效剪切跨距 l_shr (m):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_lshr = ctk.CTkEntry(in_frame)
        self.psm_entry_lshr.insert(0, "3.6")
        self.psm_entry_lshr.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        # 间距 l1, l2 -> S
        s_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        s_box.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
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

        # 腹板加强筋间距 sw (mm) (Sec. 3.3.3)
        ctk.CTkLabel(in_frame, text="腹板加强筋间距 sw (mm):", font=ctk.CTkFont(weight="bold")).grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.psm_entry_sw = ctk.CTkEntry(in_frame)
        self.psm_entry_sw.insert(0, "800.0")
        self.psm_entry_sw.grid(row=4, column=1, sticky="ew", padx=8, pady=4)

        # 弯矩与剪力系数
        f_box = ctk.CTkFrame(in_frame, fg_color="transparent")
        f_box.grid(row=5, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        f_box.columnconfigure(1, weight=1)
        f_box.columnconfigure(3, weight=1)

        ctk.CTkLabel(f_box, text="弯矩系数 f_bdg (≥10):").grid(row=0, column=0, sticky="w")
        self.psm_entry_fbdg = ctk.CTkEntry(f_box, width=65)
        self.psm_entry_fbdg.insert(0, "12.0")
        self.psm_entry_fbdg.grid(row=0, column=1, sticky="ew", padx=(4, 8))

        ctk.CTkLabel(f_box, text="剪力系数 f_shr (规范0.5):").grid(row=0, column=2, sticky="w")
        self.psm_entry_fshr = ctk.CTkEntry(f_box, width=65)
        self.psm_entry_fshr.insert(0, "0.5")
        self.psm_entry_fshr.grid(row=0, column=3, sticky="ew", padx=4)

        # 实际构件属性输入
        sec_box = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#f1f5f9", "#1a1f26"), border_width=1, border_color=("#cbd5e1", "#334155"))
        sec_box.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        sec_box.columnconfigure(1, weight=1)

        ctk.CTkLabel(sec_box, text="【实际构件尺寸 - 供应力与厚度校核】", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=4)

        ctk.CTkLabel(sec_box, text="实际腹板净厚度 tw_act (mm):").grid(row=1, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_twact = ctk.CTkEntry(sec_box)
        self.psm_entry_twact.insert(0, "14.0")
        self.psm_entry_twact.grid(row=1, column=1, sticky="ew", padx=6, pady=3)

        ctk.CTkLabel(sec_box, text="实际剪切面积 Ashr_off (cm²):").grid(row=2, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_ashr_off = ctk.CTkEntry(sec_box)
        self.psm_entry_ashr_off.insert(0, "150.0")
        self.psm_entry_ashr_off.grid(row=2, column=1, sticky="ew", padx=6, pady=3)

        ctk.CTkLabel(sec_box, text="实际净剖面模数 Z_off (cm³):").grid(row=3, column=0, sticky="w", padx=6, pady=3)
        self.psm_entry_zoff = ctk.CTkEntry(sec_box)
        self.psm_entry_zoff.insert(0, "6500.0")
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
            L = float(self.psm_entry_l.get())
            psl = float(self.entry_p_sl.get())
            reh = float(self.entry_reh.get())
            l_bdg = float(self.psm_entry_lbdg.get())
            l_shr = float(self.psm_entry_lshr.get())
            l1 = float(self.psm_entry_l1.get())
            l2 = float(self.psm_entry_l2.get())
            sw = float(self.psm_entry_sw.get())
            fbdg = float(self.psm_entry_fbdg.get())
            fshr = float(self.psm_entry_fshr.get())

            tw_act_str = self.psm_entry_twact.get().strip()
            tw_act = float(tw_act_str) if tw_act_str else None
            ashr_str = self.psm_entry_ashr_off.get().strip()
            ashr_off = float(ashr_str) if ashr_str else None
            zoff_str = self.psm_entry_zoff.get().strip()
            zoff = float(zoff_str) if zoff_str else None

            res = calculate_bottom_psm_scantling(
                L=L, P_SL=psl, l_1=l1, l_2=l2, l_bdg=l_bdg, l_shr=l_shr,
                s_w=sw, f_bdg=fbdg, f_shr=fshr, R_eH=reh,
                t_w_act=tw_act, A_shr_off=ashr_off, Z_off=zoff
            )

            is_ok = True
            if res.tw_compliant is False or res.Ashr_compliant is False or res.stress_compliant is False:
                is_ok = False

            if res.tw_compliant is True and res.Ashr_compliant is True and (res.stress_compliant in (True, None)):
                self.psm_badge.configure(text="✅ PSM 尺寸与应力全合格 (PASS)", fg_color=("#16a34a", "#15803d"), text_color="#ffffff")
            elif not is_ok:
                self.psm_badge.configure(text="❌ PSM 存在不满足项 (FAIL)", fg_color=("#be123c", "#9f1239"), text_color="#ffffff")
            else:
                self.psm_badge.configure(text=f"ℹ️ 要求 tw={res.t_w_min:.2f}mm, Ashr={res.A_shr_req:.1f}cm²", fg_color=("#1d4ed8", "#1e40af"), text_color="#ffffff")

            report = (
                f"═══════════════════════════════════════════════════════════════\n"
                f" PSM 尺寸与应力报告\n"
                f" 规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.2 [3.3]\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"适用性判定: 船长 L={res.L:.1f} m ({'适用 L>90m 规范要求' if res.L_applies else '注意: 规范适用于 L>90m 船舶'})\n"
                f"设计底部抨击压力: P_SL = {res.P_SL:.2f} kN/m²\n"
                f"PSM 作用设计压力: P_PSM = {res.P_PSM:.2f} kN/m² (P_PSM = 0.4 · P_SL)\n"
                f"构件间距 S: {res.S:.2f} m [S = (l1+l2)/2, l1={res.l_1:.2f}, l2={res.l_2:.2f}]\n"
                f"跨距: 弯曲 l_bdg={res.l_bdg:.2f} m, 剪切 l_shr={res.l_shr:.2f} m\n"
                f"腹板加强筋间距 sw: {res.s_w:.0f} mm\n"
                f"系数: f_bdg={res.f_bdg:.1f} (≥10), f_shr={res.f_shr:.2f} (规范取0.5)\n"
                f"材料强度: ReH={res.R_eH:.0f} N/mm², 剪切屈服极限 tau_eH={res.tau_eH:.2f} N/mm²\n"
                f"───────────────────────────────────────────────────────────────\n"
                f"【构件尺寸要求】\n"
                f"• 腹板最小净厚度要求 tw_min: {res.t_w_min:.3f} mm [tw = (sw/100)·√(ReH/235)]\n"
                f"• 有效剪切面积要求 Ashr_req: {res.A_shr_req:.2f} cm² [Ashr = 10·fshr·PPSM·S·l_shr / tau_eH]\n"
                f"• 有效剖面模数要求 Z_req: {res.Z_req:.2f} cm³ [Z = 1000·PPSM·S·l_bdg² / (fbdg·ReH)]\n"
            )
            if res.t_w_act is not None:
                report += f"• 实际腹板净厚度 tw_act: {res.t_w_act:.2f} mm [{'✅合格' if res.tw_compliant else '❌不足'}]\n"
            if res.A_shr_off is not None:
                report += f"• 实际有效剪切面积 Ashr_off: {res.A_shr_off:.2f} cm² [{'✅合格' if res.Ashr_compliant else '❌不足'}]\n"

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
        """标准 IShipCalcModule 接口：同步船长 L 与材料系数 k 并重新校核"""
        if not isinstance(params, dict):
            return
        from apps.desktop_gui.data_bus import safe_set_entry
        if "L" in params and hasattr(self, "psm_entry_l"):
            safe_set_entry(self.psm_entry_l, params.get("L"), readonly=True)
        if "k" in params and params.get("k") is not None:
            self.set_material_by_k(params.get("k"))
        self.calculate()

    def calculate(self):
        """统一计算入口，执行板格、骨材与 PSM 全部校核"""
        self._calc_plat()
        self._calc_stiff()
        self._calc_psm()

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前底部砰击构件校核界面的所有输入参数"""
        return {
            "p_sl": self.entry_p_sl.get(),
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
            "psm_l": self.psm_entry_l.get(),
            "psm_lbdg": self.psm_entry_lbdg.get(),
            "psm_lshr": self.psm_entry_lshr.get(),
            "psm_l1": self.psm_entry_l1.get(),
            "psm_l2": self.psm_entry_l2.get(),
            "psm_sw": self.psm_entry_sw.get(),
            "psm_fbdg": self.psm_entry_fbdg.get(),
            "psm_fshr": self.psm_entry_fshr.get(),
            "psm_twact": self.psm_entry_twact.get(),
            "psm_ashr_off": self.psm_entry_ashr_off.get(),
            "psm_zoff": self.psm_entry_zoff.get(),
        }

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复底部砰击构件校核界面的输入参数，并自动重新校核"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "p_sl" in data: _set_entry(self.entry_p_sl, data["p_sl"])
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
        if "psm_l" in data: _set_entry(self.psm_entry_l, data["psm_l"])
        if "psm_lbdg" in data: _set_entry(self.psm_entry_lbdg, data["psm_lbdg"])
        if "psm_lshr" in data: _set_entry(self.psm_entry_lshr, data["psm_lshr"])
        if "psm_l1" in data: _set_entry(self.psm_entry_l1, data["psm_l1"])
        if "psm_l2" in data: _set_entry(self.psm_entry_l2, data["psm_l2"])
        if "psm_sw" in data: _set_entry(self.psm_entry_sw, data["psm_sw"])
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
# 综合容器类: BottomSlammingFrame (包含压力与构件尺寸校核两个子页面)
# ============================================================================

class BottomSlammingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    底部砰击综合计算器容器 (包含压力计算与构件尺寸校核)。
    用于独立调试运行时同时展示两个板块。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        tab_pres = self.tabview.add(" 🌊 底部砰击压力计算 (Bottom Pressure) ")
        tab_scant = self.tabview.add(" 🛡️ 构件尺寸与应力校核 (Scantling & Stress) ")

        tab_pres.columnconfigure(0, weight=1)
        tab_pres.rowconfigure(0, weight=1)
        self.pressure_ui = BottomSlamPressureFrame(tab_pres)
        self.pressure_ui.grid(row=0, column=0, sticky="nsew")

        tab_scant.columnconfigure(0, weight=1)
        tab_scant.rowconfigure(0, weight=1)
        self.scantling_ui = BottomSlamScantlingFrame(tab_scant)
        self.scantling_ui.grid(row=0, column=0, sticky="nsew")
        self.bottom_slam_pressure_ui = self.pressure_ui
        self.bottom_slam_scantling_ui = self.scantling_ui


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

    root.title("底部砰击载荷与构件尺寸校核系统 (独立测试)")
    root.geometry("1180, 800")
    root.minsize(980, 640)

    app_frame = BottomSlammingFrame(root)
    app_frame.pack(fill="both", expand=True)

    root.mainloop()
