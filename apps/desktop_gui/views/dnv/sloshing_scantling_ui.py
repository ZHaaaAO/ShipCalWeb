"""
晃荡与液体冲击构件尺寸与校核 UI 模块 (Sloshing & Liquid Impact Scantling UI Module)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3], Pt.3 Ch.10 Sec.1 及 sloshing_and_liquid_impact_part3.docx
架构设计:
  1. 插件式继承 ctk.CTkFrame:
     - SloshingScantlingFrame: 构件尺寸计算与校核 (Level 3 子页面 3)
       包含:
         - 数据交叉同步: 一键从 Part 1 (晃荡载荷) 与 Part 2 (大液舱冲击) 调取最新压力与长宽数据
         - Part A 晃荡载荷构件尺寸: 板格厚度 (3.1.1)、骨材模数 (3.1.2)、主构件防倾肘板 (3.1.3 及图 9)
         - Part B 液体冲击构件尺寸: 冲击板厚 (3.2.2)、冲击骨材 (3.2.3)、焊缝 (3.2.4)、局部支撑桁材 (3.2.5)
         - 控制工况自动判别: 晃荡载荷 vs 液体冲击载荷包络对比
         - 图 9 防倾肘板有效尺寸弹窗说明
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
    from core.rules.dnv.sloshing_scantling_rules import (
        SloshingScantlingSummaryResult,
        SloshingPlateResult,
        SloshingStiffenerResult,
        TrippingBracketResult,
        ImpactGirderResult,
        calculate_sloshing_plating_scantling,
        calculate_sloshing_stiffener_scantling,
        calculate_sloshing_tripping_bracket_scantling,
        calculate_impact_girder_scantling,
        calculate_stiffener_fillet_weld,
        evaluate_full_sloshing_scantling,
        calculate_ca_by_rule,
        get_ca_table1_coefficients,
        calculate_cs_by_rule,
        get_cs_table4_coefficients,
        get_fu_coefficient,
        get_fbdg_and_fm_table5,
    )
except ImportError:
    from core.rules.dnv.sloshing_scantling_rules import (
        SloshingScantlingSummaryResult,
        SloshingPlateResult,
        SloshingStiffenerResult,
        TrippingBracketResult,
        ImpactGirderResult,
        calculate_sloshing_plating_scantling,
        calculate_sloshing_stiffener_scantling,
        calculate_sloshing_tripping_bracket_scantling,
        calculate_impact_girder_scantling,
        calculate_stiffener_fillet_weld,
        evaluate_full_sloshing_scantling,
        calculate_ca_by_rule,
        get_ca_table1_coefficients,
        calculate_cs_by_rule,
        get_cs_table4_coefficients,
        get_fu_coefficient,
        get_fbdg_and_fm_table5,
    )


from core.assets import dnv_resource_path


def find_scantling_asset(filename: str = "Figure_slosh_fig9.png") -> Optional[str]:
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


class CaHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3.1.1] 及 Table 1 关于 Ca 的规范定义与计算说明"""
    def __init__(self, master=None, beta_a: float = 0.90, alpha_a: float = 0.50,
                 Ca_max: float = 0.80, sigma_hg: float = 0.0, R_eH: float = 235.0,
                 on_apply_callback=None):
        super().__init__(master)
        self.title("DNV 规范板格许用弯曲应力系数 Ca 与 Table 1 构件分类说明")
        self.geometry("950, 900")
        self.minsize(800, 580)

        self.beta_a = beta_a
        self.alpha_a = alpha_a
        self.Ca_max = Ca_max
        self.sigma_hg = sigma_hg
        self.R_eH = R_eH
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
            text="【DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3.1.1] 许用弯曲应力系数 Ca】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        # 规范原图 1: 公式
        img_formula_path = find_scantling_asset("ca_formula_definition.png")
        if img_formula_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_formula_path)
                w, h = pil_img.size
                scale = min(740 / w, 200 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="w", padx=8, pady=(0, 6))
            except Exception:
                pass

        # 规范原图 2: Table 1
        img_table_path = find_scantling_asset("ca_table1_definition.png")
        if img_table_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_table_path)
                w, h = pil_img.size
                scale = min(740 / w, 180 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="w", padx=8, pady=(0, 10))
            except Exception:
                pass

        # 交互式快捷选择与填入卡片
        card_sel = ctk.CTkFrame(scroll, corner_radius=8)
        card_sel.pack(fill="x", padx=8, pady=6)
        card_sel.columnconfigure(1, weight=1)

        ctk.CTkLabel(card_sel, text="【4. 快捷选取构件类别或一键应用】", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 4))

        btn_grid = ctk.CTkFrame(card_sel, fg_color="transparent")
        btn_grid.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=4)

        btn_t1 = ctk.CTkButton(
            btn_grid, text="填入 ① 纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)",
            command=lambda: self._select_type("longitudinal_long_stiffened", 0.90, 0.50, 0.80),
            fg_color="#1f538d", hover_color="#163e69"
        )
        btn_t1.pack(fill="x", padx=4, pady=3)

        btn_t2 = ctk.CTkButton(
            btn_grid, text="填入 ② 纵向构件-横骨架式 (β=0.90, α=1.00, Ca-max=0.80)",
            command=lambda: self._select_type("longitudinal_trans_stiffened", 0.90, 1.00, 0.80),
            fg_color="#1f538d", hover_color="#163e69"
        )
        btn_t2.pack(fill="x", padx=4, pady=3)

        btn_t3 = ctk.CTkButton(
            btn_grid, text="填入 ③ 其他构件/横舱壁 (β=0.80, α=0.00, Ca-max=0.80)",
            command=lambda: self._select_type("other_members", 0.80, 0.00, 0.80),
            fg_color="#2FA572", hover_color="#207a52"
        )
        btn_t3.pack(fill="x", padx=4, pady=3)

        btn_close = ctk.CTkButton(scroll, text="关闭说明 (Close)", width=90, command=self.destroy)
        btn_close.pack(anchor="e", padx=8, pady=(6, 10))

    def _select_type(self, type_key, beta, alpha, camax):
        if self.on_apply_callback:
            self.on_apply_callback(type_key, beta, alpha, camax)
        self.destroy()


class CsStiffenerHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV Pt.3 Ch.4 Sec.6 [3.1.2] 加强筋剖面模数、Cs系数(Table 3/4)、fu截面系数与弯矩系数(Table 5)规范图文说明"""
    def __init__(self, master=None, on_apply_callback=None):
        super().__init__(master)
        self.title("DNV 规范加强筋剖面模数、Cs (Table 3/4)、fu 与弯矩系数 (Table 5) 详解")
        self.geometry("920, 880")
        self.minsize(780, 600)

        self.on_apply_callback = on_apply_callback

        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, corner_radius=10)
        scroll.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        scroll.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            scroll,
            text="【DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3.1.2] 骨材模数计算参数规范说明】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        def _show_img(filename, max_h=240):
            img_p = find_scantling_asset(filename)
            if img_p and PIL_AVAILABLE:
                try:
                    pil_img = Image.open(img_p)
                    w, h = pil_img.size
                    scale = min(820 / w, max_h / h, 1.0)
                    disp_w = int(w * scale)
                    disp_h = int(h * scale)
                    resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                    ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                    lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                    lbl.image = ctk_img
                    lbl.pack(anchor="center", padx=8, pady=4)
                except Exception:
                    pass

        # 1. Table 3: Cs 定义
        ctk.CTkLabel(scroll, text="1. 规范 Table 3: 骨材许用弯曲应力系数 Cs 计算规则", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("cs_table3_definition.png", max_h=240)

        # 2. Table 4: beta_s, alpha_s, Cs-max
        ctk.CTkLabel(scroll, text="2. 规范 Table 4: 骨材系数 βs, αs 与 Cs-max (准则 AC-I)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("cs_table4_definition.png", max_h=180)

        # 3. fu 系数定义
        ctk.CTkLabel(scroll, text="3. 规范 fu: 非对称截面系数 (T型=1.00, 球扁钢=1.03, 角钢=1.15)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("fu_definition.png", max_h=120)

        # 4. Table 5: f_bdg 与 f_m
        ctk.CTkLabel(scroll, text="4. 规范 Table 5: 弯矩系数 f_bdg 与修正系数 fm (准则 AC-I)", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("table5_fbdg_fm_definition.png", max_h=180)

        # 规则文本解析卡片
        card_desc = ctk.CTkFrame(scroll, corner_radius=8)
        card_desc.pack(fill="x", padx=8, pady=8)
        desc_text = (
            "【5. 加强筋剖面模数核心计算公式 (Sec. 3.1.2)】\n"
            "  Z = (1000 · f_u · P_slh · s · l_bdg²) / (f_bdg · C_s · R_eH)  (cm³)\n\n"
            "【6. 符号与参数取值规定 (验收准则 AC-I)】\n"
            "  • f_u  : 扁钢与对称T型截面取 1.00；球扁钢 (Bulb) 取 1.03；角钢及不对称L截面取 1.15。\n"
            "  • f_bdg: 弯矩系数。两端固定(水平及垂直上端)取 12.0；垂直下端取 10.0；一端固定或两端简支取 8.0。\n"
            "  • f_m  : 修正系数。两端固定水平取 2.00；垂直下端取 2.33；一端固定取 1.77。\n"
            "  • C_s  : 许用应力系数，依据 Table 3 & Table 4:\n"
            "           纵向构件: βs = 0.95, αs = 1.00, Cs-max = 0.85;\n"
            "           其他构件: βs = 0.85, αs = 0.00, Cs-max = 0.85 (Cs 恒为 0.85)。\n"
            "  • 注: 本程序默认采用 AC-I 准则计算，同时完全支持用户在界面中直接自定义输入以上任意系数。"
        )
        lbl_info = ctk.CTkLabel(card_desc, text=desc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl_info.pack(anchor="w", padx=10, pady=10)

        btn_close = ctk.CTkButton(scroll, text="关闭说明 (Close)", width=90, command=self.destroy)
        btn_close.pack(anchor="e", padx=8, pady=(6, 10))


class TrippingBracketHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV Pt.3 Ch.4 Sec.6 [3.1.3] 图9: PSM防倾肘板高度 h 与有效长度 d 规范示意图与计算说明"""
    def __init__(self, master=None):
        super().__init__(master)
        self.title("DNV 规范防倾肘板高度 h 与有效长度 d 示意图 (Figure 9)")
        self.geometry("820, 680")
        self.minsize(720, 500)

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
            text="【DNV Pt.3 Ch.10 Sec.4 [3.1.3] 防倾肘板高度 h 与有效长度 d 示意图 (Figure 9)】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        # 规范原图: Figure 9
        img_path = find_scantling_asset("Figure_slosh_fig9.png")
        if img_path and PIL_AVAILABLE:
            try:
                pil_img = Image.open(img_path)
                w, h = pil_img.size
                scale = min(740 / w, 380 / h, 1.0)
                disp_w = int(w * scale)
                disp_h = int(h * scale)
                resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                img_lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                img_lbl.image = ctk_img
                img_lbl.pack(anchor="center", padx=8, pady=(0, 10))
            except Exception as e:
                ctk.CTkLabel(scroll, text=f"图片加载失败: {e}", text_color="red").pack(pady=10)
        else:
            ctk.CTkLabel(scroll, text="未找到图片文件 Figure_slosh_fig9.png", text_color="gray").pack(pady=10)

        # 规范原条文与计算要求解析卡片
        card_desc = ctk.CTkFrame(scroll, corner_radius=8)
        card_desc.pack(fill="x", padx=8, pady=6)
        desc_text = (
            "【1. 规范规定 (DNV Pt.3 Ch.4 Sec.6 [3.1.3])】\n"
            "  PSM的防倾肘板应满足以下尺寸与强度要求:\n\n"
            "【2. 根部有效长度 d 范围内的净剖面模数 (Section Modulus)】\n"
            "  • Z = (1000 · P_slh · s_trip · h²) / (2 · C_s · R_eH)  (cm³)\n"
            "  • 关键参数取值:\n"
            "    - P_slh : 防倾肘板处晃荡设计压力，取四大晃荡压力包络值:\n"
            "              P_slh = max( P_slh-l ; P_slh-t ; P_slh-wf ; P_slh-grd ; P_slh-min )；\n"
            "    - s_trip: 防倾肘板间距 (m)；\n"
            "    - h     : 防倾肘板高度 (m)；\n"
            "    - C_s   : 许用弯曲应力系数，取 0.75；\n"
            "    - R_eH  : 材料标称屈服强度 (N/mm²)。\n"
            "  • 规范规定: 计算防倾肘板截面模数时，主构件附连带板的有效宽度取为 h/3。\n\n"
            "【3. 扣除开孔后的净剪切面积 (Shear Area)】\n"
            "  • A_shr = (10 · P_slh · s_trip · h) / (C_t · τ_eH)  (cm²)\n"
            "  • 关键参数取值:\n"
            "    - C_t   : 许用剪应力系数，取 0.75；\n"
            "    - τ_eH  : 材料剪切屈服强度 = R_eH / √3 (N/mm²)。"
        )
        lbl_info = ctk.CTkLabel(card_desc, text=desc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl_info.pack(anchor="w", padx=10, pady=10)

        btn_close = ctk.CTkButton(scroll, text="关闭说明 (Close)", width=90, command=self.destroy)
        btn_close.pack(anchor="e", padx=8, pady=(6, 10))


class PartBImpactPSMHelpDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """展示 DNV Pt.3 Ch.4 Sec.6 [3.2.5] 支撑桁材(PSM)剖面模数Z、受载长度lp、晃荡参考尺度l's与剪切面积Ashr规范原图与条文说明"""
    def __init__(self, master=None):
        super().__init__(master)
        self.title("DNV 规范液舱冲击主支撑构件 (PSM) 尺寸计算说明 (Sec. 3.2.5)")
        self.geometry("920, 840")
        self.minsize(760, 580)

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
            text="【DNV-RU-SHIP Pt.3 Ch.4 Sec.6 [3.2.5] 支撑桁材 (PSM) 冲击尺寸要求规范说明】",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=8, pady=(6, 8))

        def _show_img(filename, max_h=260):
            img_p = find_scantling_asset(filename)
            if img_p and PIL_AVAILABLE:
                try:
                    pil_img = Image.open(img_p)
                    w, h = pil_img.size
                    scale = min(820 / w, max_h / h, 1.0)
                    disp_w = int(w * scale)
                    disp_h = int(h * scale)
                    resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                    ctk_img = ctk.CTkImage(light_image=resized, dark_image=resized, size=(disp_w, disp_h))
                    lbl = ctk.CTkLabel(scroll, image=ctk_img, text="")
                    lbl.image = ctk_img
                    lbl.pack(anchor="center", padx=8, pady=4)
                except Exception:
                    pass

        # 1. 规范公式原图: 3.2.5 弯矩与剖面模数 Z
        ctk.CTkLabel(scroll, text="1. 规范 3.2.5: 承受冲击压力的主支撑构件 (PSM) 剖面模数 Z 计算公式", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("psm_impact_sec325_formula.png", max_h=180)

        # 2. 规范参数定义原图: lp, kp, l's, Ashr, fshr, tleg
        ctk.CTkLabel(scroll, text="2. 规范 3.2.5: 参数符号定义、受载长度 ℓp、面积折减系数 kp 与剪切面积 Ashr", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#0284c7", "#38bdf8")).pack(anchor="w", padx=8, pady=(8, 2))
        _show_img("psm_impact_sec325_params.png", max_h=340)

        # 规则文本解析卡片
        card_desc = ctk.CTkFrame(scroll, corner_radius=8)
        card_desc.pack(fill="x", padx=8, pady=8)
        desc_text = (
            "【3. 规范核心公式解析 (DNV Pt.3 Ch.10 Sec.6 [3.2.5])】\n"
            "  • 剖面模数: Z = (1000 · P_i · S · k_p · ℓ_p · ℓ_bdg) / (f_bdg · R_eH)  (cm³)\n"
            "  • 腹板剪切面积: A_shr = (10 · f_shr · P_i · S · ℓ_shr · k_p) / τ_eH  (cm²)\n"
            "        其中 f_shr = 0.63, τ_eH = R_eH / √3\n"
            "  • 腹板连续角焊缝焊脚: t_leg = 1.2 · s · P_i · 10⁻⁵  (mm) (s 为构件间距 mm)\n\n"
            "【4. 关键参数 ℓ_p 与 ℓ'_s 取值及内部自动校核规则】\n"
            "  • ℓ_p (受载长度 loaded length of girder, m):\n"
            "        由用户输入实际构件受载长度，物理上限为跨度 ℓ_bdg (maximum ℓ_bdg)；\n"
            "        规范约束: 'need not be taken greater than 0.1 ℓ_slh or 0.1 b_slh respectively';\n"
            "        当输入的 ℓ_p 超过 0.1 ℓ'_s 时，自动按照 0.1 ℓ'_s 计算。\n"
            "  • ℓ'_s (参考晃荡尺度 sloshing reference length, m):\n"
            "        纵向冲击压力 (水平桁): ℓ'_s = ℓ_slh (有效晃荡长度);\n"
            "        横向冲击压力 (垂直强肋骨): ℓ'_s = b_slh (有效晃荡宽度);\n"
            "  • k_p (冲击压力面积折减系数 area reduction factor):\n"
            "        水平桁 (horizontals): k_p = 1.1 - 10 · (b / ℓ'_s), 下限 0.25 (b 为影响宽度/带板宽度);\n"
            "        垂直构件 (verticals):   k_p = 1.1 - 10 · (ℓ_p / ℓ'_s), 下限 0.25 (ℓ_p 采用内部校核有效值)。\n"
        )
        lbl_info = ctk.CTkLabel(card_desc, text=desc_text, justify="left", font=ctk.CTkFont(family="Consolas", size=13))
        lbl_info.pack(anchor="w", padx=10, pady=10)

        btn_close = ctk.CTkButton(scroll, text="关闭说明 (Close)", width=90, command=self.destroy)
        btn_close.pack(anchor="e", padx=8, pady=(6, 10))


# 保持兼容别名
SloshingScantlingHelpDialog = TrippingBracketHelpDialog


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
# 主界面: 构件尺寸与校核 (SloshingScantlingFrame)
# ============================================================================

class SloshingScantlingFrame(ctk.CTkFrame if CTK_AVAILABLE else tk.Frame):
    """
    晃荡与液体冲击构件尺寸计算与校核界面 (Sloshing & Impact Scantling Frame)
    插件式继承 ctk.CTkFrame，支持嵌入主程序，也支持单独运行。
    """
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)

        self.last_result: Optional[SloshingScantlingSummaryResult] = None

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
            text="🛡️ 晃荡与冲击载荷构件尺寸校核 (Sloshing & Impact Scantling Assessment)",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="规范依据: DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [3.1 & 3.2]  |  含板厚、骨材、防倾肘板与局部桁材校核",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70")
        ).pack(anchor="w")

        btn_calc_top = ctk.CTkButton(
            header_frame,
            text="⚡ 执行计算",
            width=115,
            height=34,
            command=self._calculate_scantlings,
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
        self._update_ca_preview()
        self._update_cs_preview()
        self._update_psm_preview()

    # ------------------------------------------------------------------------
    # 1. 左侧输入区域
    # ------------------------------------------------------------------------
    def _build_input_card(self, parent=None):
        parent = parent or self
        self.in_frame = ctk.CTkScrollableFrame(parent, width=520, corner_radius=10, label_text="📏 构件参数与多源压力输入 (Scantling Inputs)")
        self.in_frame.pack(side="left", fill="both", expand=False, padx=(4, 6), pady=4)
        self.in_frame.columnconfigure(0, weight=1)
        in_frame = self.in_frame

        # ----------------- 数据同步工具条 -----------------
        sync_card = ctk.CTkFrame(in_frame, corner_radius=8, fg_color=("#e1f5fe", "#01579b"))
        sync_card.pack(fill=tk.X, expand=True, padx=6, pady=(4, 6))
        sync_card.columnconfigure(0, weight=1)

        sync_top = ctk.CTkFrame(sync_card, fg_color="transparent")
        sync_top.pack(fill=tk.X, padx=8, pady=(6, 2))
        ctk.CTkLabel(
            sync_top,
            text="🔄 压力数据交叉传递中心 (Data Linkage)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold")
        ).pack(side="left")

        btn_sync_all = ctk.CTkButton(
            sync_top,
            text="⚡ 从Part1与Part2同步压力",
            width=170,
            height=30,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            fg_color="#0288d1",
            hover_color="#0277bd",
            command=self._sync_pressures_from_previous_parts
        )
        btn_sync_all.pack(side="right")

        self.lbl_sync_status = ctk.CTkLabel(
            sync_card,
            text="当前状态: 预设工程参数 (点击右上方按钮可一键提取已计算的最大包络压力)",
            font=ctk.CTkFont(size=12),
            justify="left"
        )
        self.lbl_sync_status.pack(anchor="w", padx=8, pady=(0, 6))

        # ----------------- 卡片 1: Part A 晃荡载荷构件参数 -----------------
        c1 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c1.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c1.columnconfigure(1, weight=1)

        ctk.CTkLabel(c1, text="【Part A: 晃荡载荷构件设计参数 (Sec. 3.1)】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        # 晃荡设计压力 P_slh
        ctk.CTkLabel(c1, text="板/骨材晃荡压力 P_slh (kPa) [max(Pl,Pt,Pmin)]:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_p_slh = ctk.CTkEntry(c1)
        self.entry_p_slh.insert(0, "55.16")
        self.entry_p_slh.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        # 防倾肘板晃荡压力 P_trip
        ctk.CTkLabel(c1, text="肘板晃荡压力 P_trip (kPa) [max(Pl,Pt,Pwf,Pgrd)]:").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_p_trip = ctk.CTkEntry(c1)
        self.entry_p_trip.insert(0, "55.16")
        self.entry_p_trip.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        # 屈服强度与腐蚀裕量
        ctk.CTkLabel(c1, text="材料屈服极限 ReH (N/mm²) / 腐蚀裕量 (mm):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        sub_mat = ctk.CTkFrame(c1, fg_color="transparent")
        sub_mat.grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        sub_mat.columnconfigure(0, weight=1)
        sub_mat.columnconfigure(1, weight=1)
        self.entry_reh = ctk.CTkEntry(sub_mat)
        self.entry_reh.insert(0, "235.0")
        self.entry_reh.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_tcorr = ctk.CTkEntry(sub_mat)
        self.entry_tcorr.insert(0, "2.0")
        self.entry_tcorr.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # --- 新增: Ca 规范计算规则与系数选择 (Table 1) ---
        # 构件类别选择与 Ca 规范帮助
        lbl_ca_t1 = ctk.CTkFrame(c1, fg_color="transparent")
        lbl_ca_t1.grid(row=4, column=0, sticky="w", padx=8, pady=3)
        ctk.CTkLabel(lbl_ca_t1, text="构件分类准则 (Table 1):").pack(side="left")
        btn_ca_help = ctk.CTkButton(
            lbl_ca_t1, text="❓", width=26, height=24,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#0288d1", hover_color="#0277bd",
            command=self._show_ca_help
        )
        btn_ca_help.pack(side="left", padx=(4, 0))
        SimpleTooltip(btn_ca_help, "查看 DNV Pt.3 Ch.4 Sec.6 [3.1.1] 许用应力系数 Ca 公式图及 Table 1 构件分类，支持一键选取预设")

        self.combo_ca_type = ctk.CTkComboBox(
            c1,
            values=[
                "纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)",
                "纵向构件-横骨架式 (β=0.90, α=1.00, Ca-max=0.80)",
                "其他构件/横舱壁 (β=0.80, α=0.00, Ca-max=0.80)",
                "自定义参数 (Custom)"
            ],
            command=self._on_ca_type_changed,
            state="readonly"
        )
        self.combo_ca_type.set("纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)")
        self.combo_ca_type.grid(row=4, column=1, sticky="ew", padx=8, pady=3)

        # 系数 βa / αa / Ca_max
        ctk.CTkLabel(c1, text="构件系数 βa / αa / Ca_max:").grid(row=5, column=0, sticky="w", padx=8, pady=3)
        sub_ca_params = ctk.CTkFrame(c1, fg_color="transparent")
        sub_ca_params.grid(row=5, column=1, sticky="ew", padx=8, pady=3)
        sub_ca_params.columnconfigure(0, weight=1)
        sub_ca_params.columnconfigure(1, weight=1)
        sub_ca_params.columnconfigure(2, weight=1)

        self.entry_beta_a = ctk.CTkEntry(sub_ca_params)
        self.entry_beta_a.insert(0, "0.90")
        self.entry_beta_a.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.entry_alpha_a = ctk.CTkEntry(sub_ca_params)
        self.entry_alpha_a.insert(0, "0.50")
        self.entry_alpha_a.grid(row=0, column=1, sticky="ew", padx=(3, 3))

        self.entry_camax = ctk.CTkEntry(sub_ca_params)
        self.entry_camax.insert(0, "0.80")
        self.entry_camax.grid(row=0, column=2, sticky="ew", padx=(3, 0))

        # 船体梁正应力 σhg (N/mm²)
        ctk.CTkLabel(c1, text="船体梁正应力 σhg (N/mm²):").grid(row=6, column=0, sticky="w", padx=8, pady=3)
        self.entry_sigma_hg = ctk.CTkEntry(c1)
        self.entry_sigma_hg.insert(0, "0.0")
        self.entry_sigma_hg.grid(row=6, column=1, sticky="ew", padx=8, pady=3)

        # 动态实时计算预览标签
        self.lbl_ca_preview = ctk.CTkLabel(
            c1,
            text="💡 Ca 计算状态: min(0.80, 0.90 - 0.50×|0.0|/235.0) = 0.8000",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#1565c0", "#64b5f6"),
            anchor="w",
            justify="left"
        )
        self.lbl_ca_preview.grid(row=7, column=0, columnspan=2, sticky="w", padx=10, pady=(2, 6))

        # 绑定实时更新
        self.entry_reh.bind("<KeyRelease>", self._update_ca_preview)
        self.entry_beta_a.bind("<KeyRelease>", self._on_ca_param_edited)
        self.entry_alpha_a.bind("<KeyRelease>", self._on_ca_param_edited)
        self.entry_camax.bind("<KeyRelease>", self._on_ca_param_edited)
        self.entry_sigma_hg.bind("<KeyRelease>", self._update_ca_preview)

        # 板格长宽
        ctk.CTkLabel(c1, text="板格短边 b (mm) / 长边 a (mm):").grid(row=8, column=0, sticky="w", padx=8, pady=4)
        sub_pan = ctk.CTkFrame(c1, fg_color="transparent")
        sub_pan.grid(row=8, column=1, sticky="ew", padx=8, pady=4)
        sub_pan.columnconfigure(0, weight=1)
        sub_pan.columnconfigure(1, weight=1)
        self.entry_b_panel = ctk.CTkEntry(sub_pan)
        self.entry_b_panel.insert(0, "800.0")
        self.entry_b_panel.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_a_panel = ctk.CTkEntry(sub_pan)
        self.entry_a_panel.insert(0, "2400.0")
        self.entry_a_panel.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # 骨材跨度与间距
        ctk.CTkLabel(c1, text="骨材间距 s (m) / 弯曲跨度 l_bdg (m):").grid(row=9, column=0, sticky="w", padx=8, pady=4)
        sub_stiff = ctk.CTkFrame(c1, fg_color="transparent")
        sub_stiff.grid(row=9, column=1, sticky="ew", padx=8, pady=4)
        sub_stiff.columnconfigure(0, weight=1)
        sub_stiff.columnconfigure(1, weight=1)
        self.entry_s_stiff = ctk.CTkEntry(sub_stiff)
        self.entry_s_stiff.insert(0, "0.8")
        self.entry_s_stiff.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_lbdg_stiff = ctk.CTkEntry(sub_stiff)
        self.entry_lbdg_stiff.insert(0, "2.5")
        self.entry_lbdg_stiff.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # 骨材非对称系数 fu (Table 3.1.2)
        lbl_fu_frame = ctk.CTkFrame(c1, fg_color="transparent")
        lbl_fu_frame.grid(row=10, column=0, sticky="w", padx=8, pady=3)
        ctk.CTkLabel(lbl_fu_frame, text="型材截面与 fu (Table 3.1.2):").pack(side="left")
        btn_cs_help = ctk.CTkButton(
            lbl_fu_frame, text="❓", width=26, height=24,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#0288d1", hover_color="#0277bd",
            command=self._show_cs_help
        )
        btn_cs_help.pack(side="left", padx=(4, 0))
        SimpleTooltip(btn_cs_help, "查看 DNV Pt.3 Ch.4 Sec.6 [3.1.2] 骨材模数、Cs系数(Table 3/4)、fu截面系数及弯矩系数(Table 5)规范原图与条文说明")

        sub_fu = ctk.CTkFrame(c1, fg_color="transparent")
        sub_fu.grid(row=10, column=1, sticky="ew", padx=8, pady=3)
        sub_fu.columnconfigure(0, weight=3)
        sub_fu.columnconfigure(1, weight=1)

        self.combo_fu_type = ctk.CTkComboBox(
            sub_fu,
            values=[
                "扁钢/T型截面 (fu = 1.00)",
                "球扁钢 Bulb (fu = 1.03)",
                "角钢/不对称 (fu = 1.15)",
                "自定义截面系数 (Custom)"
            ],
            command=self._on_fu_type_changed,
            state="readonly"
        )
        self.combo_fu_type.set("扁钢/T型截面 (fu = 1.00)")
        self.combo_fu_type.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.entry_fu = ctk.CTkEntry(sub_fu, width=65)
        self.entry_fu.insert(0, "1.00")
        self.entry_fu.grid(row=0, column=1, sticky="ew")

        # 骨材支承条件与弯矩系数 f_bdg / fm (Table 5)
        ctk.CTkLabel(c1, text="支承条件 (Table 5) / f_bdg / fm:").grid(row=11, column=0, sticky="w", padx=8, pady=3)
        sub_supp = ctk.CTkFrame(c1, fg_color="transparent")
        sub_supp.grid(row=11, column=1, sticky="ew", padx=8, pady=3)
        sub_supp.columnconfigure(0, weight=3)
        sub_supp.columnconfigure(1, weight=1)
        sub_supp.columnconfigure(2, weight=1)

        self.combo_support_type = ctk.CTkComboBox(
            sub_supp,
            values=[
                "两端固定-水平/上端 (f_bdg=12, fm=2.00)",
                "两端固定-垂直下端 (f_bdg=10, fm=2.33)",
                "一端固定一端简支 (f_bdg=8, fm=1.77)",
                "两端简支 (f_bdg=8, 简支)",
                "自定义支承条件 (Custom)"
            ],
            command=self._on_support_type_changed,
            state="readonly"
        )
        self.combo_support_type.set("两端固定-水平/上端 (f_bdg=12, fm=2.00)")
        self.combo_support_type.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.entry_fbdg_stiff = ctk.CTkEntry(sub_supp, width=55)
        self.entry_fbdg_stiff.insert(0, "12.0")
        self.entry_fbdg_stiff.grid(row=0, column=1, sticky="ew", padx=(3, 3))

        self.entry_fm_stiff = ctk.CTkEntry(sub_supp, width=55)
        self.entry_fm_stiff.insert(0, "2.00")
        self.entry_fm_stiff.grid(row=0, column=2, sticky="ew", padx=(3, 0))

        # 骨材准则与系数 βs / αs / Cs_max (Table 4 & 3)
        ctk.CTkLabel(c1, text="骨材准则 (Table 4) / βs / αs / Cs_max:").grid(row=12, column=0, sticky="w", padx=8, pady=3)
        sub_cs_params = ctk.CTkFrame(c1, fg_color="transparent")
        sub_cs_params.grid(row=12, column=1, sticky="ew", padx=8, pady=3)
        sub_cs_params.columnconfigure(0, weight=1)
        sub_cs_params.columnconfigure(1, weight=1)
        sub_cs_params.columnconfigure(2, weight=1)

        self.entry_beta_s = ctk.CTkEntry(sub_cs_params)
        self.entry_beta_s.insert(0, "0.95")
        self.entry_beta_s.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.entry_alpha_s = ctk.CTkEntry(sub_cs_params)
        self.entry_alpha_s.insert(0, "1.00")
        self.entry_alpha_s.grid(row=0, column=1, sticky="ew", padx=(3, 3))

        self.entry_csmax = ctk.CTkEntry(sub_cs_params)
        self.entry_csmax.insert(0, "0.85")
        self.entry_csmax.grid(row=0, column=2, sticky="ew", padx=(3, 0))

        # 骨材工况选择与采用的 Cs 输入框
        ctk.CTkLabel(c1, text="骨材工况选择 / 采用的系数 Cs:").grid(row=13, column=0, sticky="w", padx=8, pady=3)
        sub_cs_pick = ctk.CTkFrame(c1, fg_color="transparent")
        sub_cs_pick.grid(row=13, column=1, sticky="ew", padx=8, pady=3)
        sub_cs_pick.columnconfigure(0, weight=3)
        sub_cs_pick.columnconfigure(1, weight=1)

        self.combo_cs_type = ctk.CTkComboBox(
            sub_cs_pick,
            values=[
                "固定端-控制包络 (Cs = min(Cs_max, βs-αs·σ/R))",
                "固定端-带板拉/骨材压 [乘fm] (fm×[βs-αs·σ/R])",
                "其他构件/横向构件 (βs=0.85, αs=0.00)",
                "简支端-拉应力骨材侧工况 (Cs = Cs_max)",
                "自定义参数 (Custom)"
            ],
            command=self._on_cs_type_changed,
            state="readonly"
        )
        self.combo_cs_type.set("固定端-控制包络 (Cs = min(Cs_max, βs-αs·σ/R))")
        self.combo_cs_type.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.entry_cs_stiff = ctk.CTkEntry(sub_cs_pick, width=65)
        self.entry_cs_stiff.insert(0, "0.8500")
        self.entry_cs_stiff.grid(row=0, column=1, sticky="ew")

        # 动态实时计算预览标签
        self.lbl_cs_preview = ctk.CTkLabel(
            c1,
            text="💡 Cs 计算状态: min(0.85, 0.95 - 1.00×|0.0|/235.0) = 0.8500",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#1565c0", "#64b5f6"),
            anchor="w",
            justify="left"
        )
        self.lbl_cs_preview.grid(row=14, column=0, columnspan=2, sticky="w", padx=10, pady=(2, 6))

        # 绑定实时更新
        self.entry_fu.bind("<KeyRelease>", self._on_fu_edited)
        self.entry_fbdg_stiff.bind("<KeyRelease>", self._on_support_edited)
        self.entry_fm_stiff.bind("<KeyRelease>", self._on_support_edited)
        self.entry_beta_s.bind("<KeyRelease>", self._on_cs_param_edited)
        self.entry_alpha_s.bind("<KeyRelease>", self._on_cs_param_edited)
        self.entry_csmax.bind("<KeyRelease>", self._on_cs_param_edited)
        self.entry_cs_stiff.bind("<KeyRelease>", self._on_cs_entry_edited)

        # 防倾肘板间距与高度 (带 ❓ 规范图9注释按钮)
        lbl_trip_frame = ctk.CTkFrame(c1, fg_color="transparent")
        lbl_trip_frame.grid(row=15, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_trip_frame, text="防倾肘板间距 s_trip / 高度 h (m):").pack(side="left")
        btn_trip_help = ctk.CTkButton(
            lbl_trip_frame, text="❓", width=26, height=24,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#0288d1", hover_color="#0277bd",
            command=self._show_tripping_help
        )
        btn_trip_help.pack(side="left", padx=(4, 0))
        SimpleTooltip(btn_trip_help, "查看 DNV Pt.3 Ch.10 Sec.4 [3.1.3] 图9: PSM防倾肘板高度 h 与有效长度 d 规范示意图")

        sub_trip = ctk.CTkFrame(c1, fg_color="transparent")
        sub_trip.grid(row=15, column=1, sticky="ew", padx=8, pady=(4, 8))
        sub_trip.columnconfigure(0, weight=1)
        sub_trip.columnconfigure(1, weight=1)
        self.entry_strip = ctk.CTkEntry(sub_trip)
        self.entry_strip.insert(0, "1.5")
        self.entry_strip.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_htrip = ctk.CTkEntry(sub_trip)
        self.entry_htrip.insert(0, "1.0")
        self.entry_htrip.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # ----------------- 卡片 2: Part B 液体冲击载荷构件参数 (Sec. 3.2) -----------------
        c2 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c2.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c2.columnconfigure(1, weight=1)

        # 标题及帮助按钮 (PartBImpactPSMHelpDialog)
        title_b_frame = ctk.CTkFrame(c2, fg_color="transparent")
        title_b_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(
            title_b_frame,
            text="【Part B: 液体冲击载荷构件参数 (Sec. 3.2)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")
        ).pack(side="left")
        btn_psm_help = ctk.CTkButton(
            title_b_frame, text="❓ PSM规范释义", width=110, height=26,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            fg_color="#00897b", hover_color="#00796b",
            command=self._show_psm_help
        )
        btn_psm_help.pack(side="right")
        SimpleTooltip(btn_psm_help, "查看 Part B 液体冲击下支撑桁材 (PSM) 有效载荷长度 lp、有效跨度 l's 与剪力折减系数 kp 规范详细解读")

        ctk.CTkLabel(c2, text="冲击设计压力 P_i (kN/m²):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_p_i = ctk.CTkEntry(c2)
        self.entry_p_i.insert(0, "400.0")
        self.entry_p_i.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c2, text="骨材剪切有效跨长 l_shr / 有效剪切深度 d_shr (m):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        sub_shr = ctk.CTkFrame(c2, fg_color="transparent")
        sub_shr.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        sub_shr.columnconfigure(0, weight=1)
        sub_shr.columnconfigure(1, weight=1)
        self.entry_lshr_stiff = ctk.CTkEntry(sub_shr)
        self.entry_lshr_stiff.insert(0, "2.4")
        self.entry_lshr_stiff.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_dshr = ctk.CTkEntry(sub_shr)
        self.entry_dshr.insert(0, "0.35")
        self.entry_dshr.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        ctk.CTkLabel(c2, text="支撑桁材形式 (PSM Girder Orientation):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.cb_girder_type = ctk.CTkComboBox(
            c2,
            values=["水平桁材 (Horizontal Girder / Stringer)", "垂直强框/强肋骨 (Vertical Web Frame)"],
            command=self._on_girder_type_changed,
            state="readonly"
        )
        self.cb_girder_type.set("水平桁材 (Horizontal Girder / Stringer)")
        self.cb_girder_type.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c2, text="PSM 跨距 l_bdg / 间距 S_girder (m):").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        sub_girder_span = ctk.CTkFrame(c2, fg_color="transparent")
        sub_girder_span.grid(row=4, column=1, sticky="ew", padx=8, pady=4)
        sub_girder_span.columnconfigure(0, weight=1)
        sub_girder_span.columnconfigure(1, weight=1)
        self.entry_lbdg_girder = ctk.CTkEntry(sub_girder_span)
        self.entry_lbdg_girder.insert(0, "3.0")
        self.entry_lbdg_girder.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_s_girder = ctk.CTkEntry(sub_girder_span)
        self.entry_s_girder.insert(0, "2.4")
        self.entry_s_girder.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        ctk.CTkLabel(c2, text="载荷有效长度 lp (m) / 桁材有效承载宽 b (m):").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        sub_girder_lp = ctk.CTkFrame(c2, fg_color="transparent")
        sub_girder_lp.grid(row=5, column=1, sticky="ew", padx=8, pady=4)
        sub_girder_lp.columnconfigure(0, weight=1)
        sub_girder_lp.columnconfigure(1, weight=1)
        self.entry_lp_girder = ctk.CTkEntry(sub_girder_lp)
        self.entry_lp_girder.insert(0, "4.0")
        self.entry_lp_girder.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_bwidth_girder = ctk.CTkEntry(sub_girder_lp)
        self.entry_bwidth_girder.insert(0, "2.4")
        self.entry_bwidth_girder.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # 液舱长宽与 l_s' 联动行
        lbl_ls_frame = ctk.CTkFrame(c2, fg_color="transparent")
        lbl_ls_frame.grid(row=6, column=0, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(lbl_ls_frame, text="舱长 l_slh / 宽 b_slh / 采用 l'_s (m):").pack(side="left")
        btn_sync_ls = ctk.CTkButton(
            lbl_ls_frame, text="🔄", width=26, height=24,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            fg_color="#00897b", hover_color="#00796b",
            command=self._sync_lslh_from_previous_parts
        )
        btn_sync_ls.pack(side="left", padx=(4, 0))
        SimpleTooltip(btn_sync_ls, "一键从 Part 1 (晃荡压力) 或 Part 2 (大液舱冲击) 联动同步最新的 l_slh 与 b_slh")

        sub_ls = ctk.CTkFrame(c2, fg_color="transparent")
        sub_ls.grid(row=6, column=1, sticky="ew", padx=8, pady=(4, 4))
        sub_ls.columnconfigure(0, weight=1)
        sub_ls.columnconfigure(1, weight=1)
        sub_ls.columnconfigure(2, weight=1)

        self.entry_lslh_partb = ctk.CTkEntry(sub_ls)
        self.entry_lslh_partb.insert(0, "28.0")
        self.entry_lslh_partb.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.entry_bslh_partb = ctk.CTkEntry(sub_ls)
        self.entry_bslh_partb.insert(0, "20.0")
        self.entry_bslh_partb.grid(row=0, column=1, sticky="ew", padx=(3, 3))

        self.entry_ls_ref = ctk.CTkEntry(sub_ls)
        self.entry_ls_ref.insert(0, "28.0")
        self.entry_ls_ref.grid(row=0, column=2, sticky="ew", padx=(3, 0))

        # 动态实时校核预览标签
        self.lbl_psm_preview = ctk.CTkLabel(
            c2,
            text="💡 PSM 参数状态: l's = 28.00m | lp输入 = 4.00m (规范限值 0.1·l's = 2.80m, 采用 lp = 2.80m) | kp = 0.386",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            text_color=("#0d9488", "#5eead4"),
            anchor="w",
            justify="left"
        )
        self.lbl_psm_preview.grid(row=7, column=0, columnspan=2, sticky="w", padx=10, pady=(2, 8))

        # 绑定实时更新
        self.entry_s_girder.bind("<KeyRelease>", self._update_psm_preview)
        self.entry_lbdg_girder.bind("<KeyRelease>", self._update_psm_preview)
        self.entry_lp_girder.bind("<KeyRelease>", self._update_psm_preview)
        self.entry_bwidth_girder.bind("<KeyRelease>", self._update_psm_preview)
        self.entry_lslh_partb.bind("<KeyRelease>", self._on_lslh_bslh_edited)
        self.entry_bslh_partb.bind("<KeyRelease>", self._on_lslh_bslh_edited)
        self.entry_ls_ref.bind("<KeyRelease>", self._update_psm_preview)

        # ----------------- 卡片 3: 现有构件尺寸 (用于校核) -----------------
        c3 = ctk.CTkFrame(in_frame, corner_radius=10, fg_color=("#ffffff", "#21252b"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        c3.pack(fill=tk.X, expand=True, padx=6, pady=6)
        c3.columnconfigure(1, weight=1)

        ctk.CTkLabel(c3, text="【现有设计尺寸校核 (Optional Compliance Check)】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))

        ctk.CTkLabel(c3, text="现有毛板厚 t_act (mm):").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.entry_act_tplate = ctk.CTkEntry(c3)
        self.entry_act_tplate.insert(0, "16.0")
        self.entry_act_tplate.grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c3, text="现有骨材模数 Z_act (cm³):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        self.entry_act_zstiff = ctk.CTkEntry(c3)
        self.entry_act_zstiff.insert(0, "320.0")
        self.entry_act_zstiff.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c3, text="现有防倾肘板模数 Z_act (cm³):").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self.entry_act_ztrip = ctk.CTkEntry(c3)
        self.entry_act_ztrip.insert(0, "240.0")
        self.entry_act_ztrip.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        ctk.CTkLabel(c3, text="现有局部桁材模数 Z_act (cm³):").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        self.entry_act_zgirder = ctk.CTkEntry(c3)
        self.entry_act_zgirder.insert(0, "1500.0")
        self.entry_act_zgirder.grid(row=4, column=1, sticky="ew", padx=8, pady=(4, 8))

    # ------------------------------------------------------------------------
    def _build_result_card(self, parent=None):
        parent = parent or self
        self.out_frame = ctk.CTkScrollableFrame(parent, width=700, corner_radius=10, label_text="📊 构件尺寸与强度校核结论 (Scantling Results)")
        self.out_frame.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
        self.out_frame.columnconfigure(0, weight=1)
        out_frame = self.out_frame

        if hasattr(self, "h_scroll") and hasattr(self, "in_frame"):
            _enable_shift_hscroll(self.h_scroll, self.in_frame, self.out_frame)

        # 控制工况徽章
        self.badge_gov = ctk.CTkLabel(
            out_frame,
            text="控制工况: 等待计算...",
            corner_radius=10,
            fg_color=("#f1f5f9", "#27272a"),
            text_color=("#475569", "#a1a1aa"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            height=46
        )
        self.badge_gov.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 8))

        # ----------------- Part A 结果卡片 -----------------
        card_res_a = ctk.CTkFrame(
            out_frame,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#bae6fd", "#1e3a5f")
        )
        card_res_a.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)
        card_res_a.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_res_a,
            text="【Part A: 晃荡载荷构件尺寸要求 (Sec. 3.1)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=16, weight="bold"),
            text_color=("#0369a1", "#60a5fa")
        ).pack(anchor="w", padx=14, pady=(10, 4))

        self.lbl_slosh_plate_out = ctk.CTkLabel(
            card_res_a,
            text="• 晃荡板厚: 净厚度 t_net = -- mm | 毛厚度 t_gross = -- mm",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        )
        self.lbl_slosh_plate_out.pack(anchor="w", padx=16, pady=4)

        self.lbl_slosh_stiff_out = ctk.CTkLabel(
            card_res_a,
            text="• 晃荡骨材: 净剖面模数 Z_req = -- cm³",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        )
        self.lbl_slosh_stiff_out.pack(anchor="w", padx=16, pady=4)

        self.lbl_slosh_trip_out = ctk.CTkLabel(
            card_res_a,
            text="• PSM防倾肘板: 剖面模数 Z_req = -- cm³ | 净剪切面积 Ashr = -- cm² (带板 b=h/3)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#0284c7", "#38bdf8")
        )
        self.lbl_slosh_trip_out.pack(anchor="w", padx=16, pady=(4, 10))

        # ----------------- Part B 结果卡片 -----------------
        card_res_b = ctk.CTkFrame(
            out_frame,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#fecdd3", "#4c0519")
        )
        card_res_b.grid(row=2, column=0, sticky="nsew", padx=10, pady=6)
        card_res_b.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_res_b,
            text="【Part B: 液体冲击载荷构件尺寸要求 (Sec. 3.2)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=16, weight="bold"),
            text_color=("#be123c", "#fb7185")
        ).pack(anchor="w", padx=14, pady=(10, 4))

        self.lbl_impact_plate_out = ctk.CTkLabel(
            card_res_b,
            text="• 冲击板厚 (Ppl = Pi): 净厚度 t_net = -- mm | 毛厚度 t_gross = -- mm",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#be123c", "#f472b6")
        )
        self.lbl_impact_plate_out.pack(anchor="w", padx=16, pady=4)

        self.lbl_impact_stiff_out = ctk.CTkLabel(
            card_res_b,
            text="• 冲击骨材 (Pst = 0.5Pi): 腹板净厚 tw_req = -- mm | 塑性模数 Z_pl = -- cm³",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#be123c", "#f472b6")
        )
        self.lbl_impact_stiff_out.pack(anchor="w", padx=16, pady=4)

        self.lbl_weld_out = ctk.CTkLabel(
            card_res_b,
            text="• 连续角焊缝焊脚: 骨材 t_leg = -- mm | 桁材腹板 t_leg = -- mm",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#be123c", "#f472b6")
        )
        self.lbl_weld_out.pack(anchor="w", padx=16, pady=4)

        self.lbl_girder_out = ctk.CTkLabel(
            card_res_b,
            text="• 支撑桁材 (PSM): 剖面模数 Z_req = -- cm³ | 剪切面积 Ashr = -- cm² (kp=--, lp=--m)",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color=("#be123c", "#f472b6")
        )
        self.lbl_girder_out.pack(anchor="w", padx=16, pady=(4, 10))

        # ----------------- 完整计算书 -----------------
        ctk.CTkLabel(
            out_frame,
            text="【构件强度与尺寸校核计算书 (Calculation Report)】",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
            text_color=("#0f172a", "#f8fafc")
        ).grid(row=3, column=0, sticky="w", padx=10, pady=(12, 4))

        self.report_box = ctk.CTkTextbox(out_frame, height=270, font=ctk.CTkFont(family="Consolas", size=13))
        self.report_box.grid(row=4, column=0, sticky="nsew", padx=10, pady=4)

        btn_copy = ctk.CTkButton(
            out_frame,
            text="📋 复制构件校核计算书",
            width=200,
            height=34,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            command=self._copy_results
        )
        btn_copy.grid(row=5, column=0, pady=10)

    # ------------------------------------------------------------------------
    # 辅助功能: Ca 交互处理与计算
    def _on_ca_type_changed(self, choice=None):
        """当用户在下拉框切换 Table 1 预设时自动填入 beta_a, alpha_a, Ca_max"""
        choice = choice or self.combo_ca_type.get()
        if "纵骨架式" in choice:
            self._fill_ca_entries(0.90, 0.50, 0.80)
        elif "横骨架式" in choice:
            self._fill_ca_entries(0.90, 1.00, 0.80)
        elif "其他构件" in choice or "横舱壁" in choice:
            self._fill_ca_entries(0.80, 0.00, 0.80)
        self._update_ca_preview()

    def _fill_ca_entries(self, beta: float, alpha: float, camax: float):
        self.entry_beta_a.delete(0, tk.END)
        self.entry_beta_a.insert(0, f"{beta:.2f}")
        self.entry_alpha_a.delete(0, tk.END)
        self.entry_alpha_a.insert(0, f"{alpha:.2f}")
        self.entry_camax.delete(0, tk.END)
        self.entry_camax.insert(0, f"{camax:.2f}")

    def _on_ca_param_edited(self, event=None):
        """当用户手动编辑 beta_a, alpha_a, Ca_max 时将下拉框标识为自定义"""
        if hasattr(self, 'combo_ca_type'):
            cur = self.combo_ca_type.get()
            if not cur.startswith("自定义"):
                self.combo_ca_type.set("自定义参数 (Custom)")
        self._update_ca_preview()

    def _update_ca_preview(self, event=None):
        """动态计算并刷新当前 Ca 实时状态标签"""
        try:
            beta = float(self.entry_beta_a.get())
            alpha = float(self.entry_alpha_a.get())
            camax = float(self.entry_camax.get())
            sigma = float(self.entry_sigma_hg.get())
            reh = float(self.entry_reh.get())

            ca_eff, ca_raw = calculate_ca_by_rule(
                beta_a=beta, alpha_a=alpha, sigma_hg=sigma, R_eH=reh, Ca_max=camax
            )
            sign_note = f"min({camax:.2f}, {beta:.2f} - {alpha:.2f}×|{sigma:.1f}|/{reh:.0f}) = {ca_eff:.4f}"
            if ca_raw > camax:
                txt = f"💡 Ca 计算: {sign_note} (受 Ca_max={camax:.2f} 封顶)"
            else:
                txt = f"💡 Ca 计算: {sign_note}"
            if hasattr(self, 'lbl_ca_preview'):
                self.lbl_ca_preview.configure(text=txt)
        except Exception:
            if hasattr(self, 'lbl_ca_preview'):
                self.lbl_ca_preview.configure(text="💡 Ca 计算: 等待有效参数输入...")
        if hasattr(self, '_update_cs_preview'):
            self._update_cs_preview()

    def _show_ca_help(self):
        """弹出 Ca 规范与 Table 1 详解弹窗"""
        try:
            beta = float(self.entry_beta_a.get())
            alpha = float(self.entry_alpha_a.get())
            camax = float(self.entry_camax.get())
            sigma = float(self.entry_sigma_hg.get())
            reh = float(self.entry_reh.get())
        except Exception:
            beta, alpha, camax, sigma, reh = 0.90, 0.50, 0.80, 0.0, 235.0

        CaHelpDialog(
            master=self,
            beta_a=beta,
            alpha_a=alpha,
            Ca_max=camax,
            sigma_hg=sigma,
            R_eH=reh,
            on_apply_callback=self._apply_ca_from_dialog
        )

    def _apply_ca_from_dialog(self, type_key, beta, alpha, camax):
        """从说明弹窗一键套用预设参数到界面"""
        if "trans" in type_key:
            self.combo_ca_type.set("纵向构件-横骨架式 (β=0.90, α=1.00, Ca-max=0.80)")
        elif "other" in type_key:
            self.combo_ca_type.set("其他构件/横舱壁 (β=0.80, α=0.00, Ca-max=0.80)")
        else:
            self.combo_ca_type.set("纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)")
        self._fill_ca_entries(beta, alpha, camax)
        self._update_ca_preview()

    def _show_tripping_help(self):
        """弹出防倾肘板规范图 9 示意图与计算说明"""
        TrippingBracketHelpDialog(self)

    # ------------------------------------------------------------------------
    # 辅助功能: 骨材 fu / fm / Cs 交互处理与计算
    def _on_fu_type_changed(self, choice=None):
        """当用户在下拉框切换型材截面时自动填入 fu"""
        choice = choice or self.combo_fu_type.get()
        fu_val = get_fu_coefficient(choice)
        self.entry_fu.delete(0, tk.END)
        self.entry_fu.insert(0, f"{fu_val:.2f}")

    def _on_fu_edited(self, event=None):
        """当用户手动编辑 fu 输入框时标记为自定义"""
        if hasattr(self, 'combo_fu_type'):
            cur = self.combo_fu_type.get()
            if not cur.startswith("自定义"):
                self.combo_fu_type.set("自定义截面系数 (Custom)")

    def _on_support_type_changed(self, choice=None):
        """当用户在下拉框切换支承条件时自动填入 f_bdg 和 fm (Table 5 AC-I)"""
        choice = choice or self.combo_support_type.get()
        f_bdg, f_m = get_fbdg_and_fm_table5(choice)
        self.entry_fbdg_stiff.delete(0, tk.END)
        self.entry_fbdg_stiff.insert(0, f"{f_bdg:.1f}")
        self.entry_fm_stiff.delete(0, tk.END)
        self.entry_fm_stiff.insert(0, f"{f_m:.2f}")
        self._update_cs_preview()

    def _on_support_edited(self, event=None):
        """当用户手动编辑 f_bdg 或 fm 时标记为自定义"""
        if hasattr(self, 'combo_support_type'):
            cur = self.combo_support_type.get()
            if not cur.startswith("自定义"):
                self.combo_support_type.set("自定义支承条件 (Custom)")
        self._update_cs_preview()

    def _on_cs_type_changed(self, choice=None):
        """当用户在下拉框切换 Table 3/4 骨材工况时填入 βs, αs, Cs_max 并更新 Cs"""
        choice = choice or self.combo_cs_type.get()
        if "其他构件" in choice:
            self._fill_cs_entries(0.85, 0.00, 0.85)
        elif "简支端" in choice:
            self._fill_cs_entries(0.95, 1.00, 0.85)
        elif "固定端" in choice:
            self._fill_cs_entries(0.95, 1.00, 0.85)
        self._update_cs_preview()

    def _fill_cs_entries(self, beta: float, alpha: float, csmax: float):
        self.entry_beta_s.delete(0, tk.END)
        self.entry_beta_s.insert(0, f"{beta:.2f}")
        self.entry_alpha_s.delete(0, tk.END)
        self.entry_alpha_s.insert(0, f"{alpha:.2f}")
        self.entry_csmax.delete(0, tk.END)
        self.entry_csmax.insert(0, f"{csmax:.2f}")

    def _on_cs_param_edited(self, event=None):
        """当用户手动编辑 βs, αs, Cs_max 时标记为自定义"""
        if hasattr(self, 'combo_cs_type'):
            cur = self.combo_cs_type.get()
            if not cur.startswith("自定义"):
                self.combo_cs_type.set("自定义参数 (Custom)")
        self._update_cs_preview()

    def _on_cs_entry_edited(self, event=None):
        """当用户直接手填采用的 Cs 输入框时"""
        if hasattr(self, 'combo_cs_type'):
            cur = self.combo_cs_type.get()
            if not cur.startswith("自定义"):
                self.combo_cs_type.set("自定义参数 (Custom)")
        try:
            val = float(self.entry_cs_stiff.get())
            if hasattr(self, 'lbl_cs_preview'):
                self.lbl_cs_preview.configure(text=f"💡 Cs 计算状态: 用户自定义指定 Cs = {val:.4f}")
        except Exception:
            pass

    def _update_cs_preview(self, event=None):
        """动态计算并刷新当前 Cs 实时状态标签及 entry_cs_stiff"""
        try:
            beta = float(self.entry_beta_s.get())
            alpha = float(self.entry_alpha_s.get())
            csmax = float(self.entry_csmax.get())
            sigma = float(self.entry_sigma_hg.get())
            reh = float(self.entry_reh.get())
            fm = float(self.entry_fm_stiff.get()) if hasattr(self, 'entry_fm_stiff') else 2.00
            choice = self.combo_cs_type.get() if hasattr(self, 'combo_cs_type') else ""

            use_fm = ("乘fm" in choice or "带板拉" in choice)
            is_simply_supported = ("简支端" in choice)

            cs_eff, cs_raw = calculate_cs_by_rule(
                beta_s=beta,
                alpha_s=alpha,
                sigma_hg=sigma,
                R_eH=reh,
                Cs_max=csmax,
                f_m=fm,
                use_fm=use_fm,
                is_simply_supported_cs_max=is_simply_supported
            )

            # 如果当前不是纯手填自定义状态，则自动同步更新 entry_cs_stiff
            if hasattr(self, 'combo_cs_type') and not self.combo_cs_type.get().startswith("自定义"):
                self.entry_cs_stiff.delete(0, tk.END)
                self.entry_cs_stiff.insert(0, f"{cs_eff:.4f}")

            if hasattr(self, 'combo_cs_type') and self.combo_cs_type.get().startswith("自定义"):
                try:
                    c_val = float(self.entry_cs_stiff.get())
                    txt = f"💡 Cs 计算状态: 用户自定义指定 Cs = {c_val:.4f}"
                except Exception:
                    txt = f"💡 Cs 计算状态: 用户自定义指定 Cs"
            elif is_simply_supported:
                txt = f"💡 Cs 计算状态: 简支端规范规定 Cs = Cs_max = {cs_eff:.4f}"
            elif use_fm:
                txt = f"💡 Cs 计算状态: min({csmax:.2f}, {fm:.2f}×[{beta:.2f} - {alpha:.2f}×|{sigma:.1f}|/{reh:.0f}]) = {cs_eff:.4f}"
            else:
                if cs_raw > csmax:
                    txt = f"💡 Cs 计算状态: min({csmax:.2f}, {beta:.2f} - {alpha:.2f}×|{sigma:.1f}|/{reh:.0f}) = {cs_eff:.4f} (受Cs_max封顶)"
                else:
                    txt = f"💡 Cs 计算状态: min({csmax:.2f}, {beta:.2f} - {alpha:.2f}×|{sigma:.1f}|/{reh:.0f}) = {cs_eff:.4f}"

            if hasattr(self, 'lbl_cs_preview'):
                self.lbl_cs_preview.configure(text=txt)
        except Exception:
            if hasattr(self, 'lbl_cs_preview'):
                self.lbl_cs_preview.configure(text="💡 Cs 计算状态: 等待有效参数输入...")

    def _show_cs_help(self):
        """弹出 Cs, fu, f_bdg, fm 规范说明弹窗"""
        CsStiffenerHelpDialog(self)

    # ------------------------------------------------------------------------
    # 辅助功能: PSM 支撑桁材 lp / l'_s / kp 交互处理与计算
    def _show_psm_help(self):
        """弹出 Part B 液舱冲击支撑桁材 (PSM) 规范说明弹窗"""
        PartBImpactPSMHelpDialog(self)

    def _on_girder_type_changed(self, choice=None):
        """当用户在下拉框切换水平桁/垂直强肋骨时，联动建议的 l_s'"""
        choice = choice or self.cb_girder_type.get()
        try:
            if "水平" in choice or "Horizontal" in choice:
                val = self.entry_lslh_partb.get()
            else:
                val = self.entry_bslh_partb.get()
            self.entry_ls_ref.delete(0, tk.END)
            self.entry_ls_ref.insert(0, val)
        except Exception:
            pass
        self._update_psm_preview()

    def _on_lslh_bslh_edited(self, event=None):
        """当用户手动编辑 l_slh 或 b_slh 时，自动更新对应的 l_s'"""
        choice = self.cb_girder_type.get()
        try:
            if "水平" in choice or "Horizontal" in choice:
                val = self.entry_lslh_partb.get()
            else:
                val = self.entry_bslh_partb.get()
            self.entry_ls_ref.delete(0, tk.END)
            self.entry_ls_ref.insert(0, val)
        except Exception:
            pass
        self._update_psm_preview()

    def _update_psm_preview(self, event=None):
        """动态计算并刷新当前 PSM 支撑桁材参数与 lp 规范自动校核状态"""
        try:
            l_bdg = float(self.entry_lbdg_girder.get())
            b_width = float(self.entry_bwidth_girder.get())
            l_p_in = float(self.entry_lp_girder.get())
            l_s = float(self.entry_ls_ref.get())
            is_horiz = ("水平" in self.cb_girder_type.get() or "Horizontal" in self.cb_girder_type.get())

            # 规范内部自动校核
            # 1. 物理上限: 最大 l_bdg
            l_p_capped = min(l_p_in, l_bdg)
            # 2. 规范优惠上限: need not be taken greater than 0.1 l's
            l_p_limit = 0.1 * l_s if l_s > 0 else l_bdg
            # 3. 有效受载长度
            l_p_eff = min(l_p_capped, l_p_limit)

            # 4. 面积折减系数 kp
            if is_horiz:
                term = 10.0 * (b_width / l_s) if l_s > 0 else 0.0
                kp_raw = 1.1 - term
                formula_kp = f"1.1 - 10×({b_width:.2f}/{l_s:.1f})"
            else:
                term = 10.0 * (l_p_eff / l_s) if l_s > 0 else 0.0
                kp_raw = 1.1 - term
                formula_kp = f"1.1 - 10×({l_p_eff:.2f}/{l_s:.1f})"
            k_p = max(0.25, min(1.0, kp_raw))

            txt = (
                f"💡 PSM 参数状态: l's = {l_s:.2f}m | lp输入 = {l_p_in:.2f}m "
                f"(规范限值 0.1·l's = {l_p_limit:.2f}m, 采用 lp = {l_p_eff:.2f}m) | "
                f"kp = {k_p:.3f} [{formula_kp}]"
            )
            if hasattr(self, 'lbl_psm_preview'):
                self.lbl_psm_preview.configure(text=txt)
        except Exception:
            if hasattr(self, 'lbl_psm_preview'):
                self.lbl_psm_preview.configure(text="💡 PSM 参数状态: 等待有效参数输入...")

    def _sync_lslh_from_previous_parts(self, notify: bool = True) -> bool:
        """专门从 Part 1 或 Part 2 同步最新的 l_slh 与 b_slh 并联动更新 l_s'"""
        root = self.winfo_toplevel()
        found_l_slh = None
        found_b_slh = None
        source_name = ""

        # 1. 尝试从 Part 2 (大液舱冲击) 提取
        lp = getattr(root, "large_tank_impact_ui", None)
        if lp is None:
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "large_tank_impact_ui"):
                    lp = getattr(child, "large_tank_impact_ui")
                    break

        if lp is not None and getattr(lp, "last_result", None):
            found_l_slh = lp.last_result.l_slh
            found_b_slh = lp.last_result.b_slh
            source_name = "Part 2 (大液舱冲击)"
        else:
            # 2. 尝试从 Part 1 (晃荡压力) 提取
            sp = getattr(root, "sloshing_pressure_ui", None)
            if sp is None:
                for child in getattr(root, "winfo_children", lambda: [])():
                    if hasattr(child, "sloshing_pressure_ui"):
                        sp = getattr(child, "sloshing_pressure_ui")
                        break
            if sp is not None and getattr(sp, "last_result", None):
                r1 = sp.last_result
                if r1.profile_points:
                    found_l_slh = r1.profile_points[0].l_slh
                    found_b_slh = r1.profile_points[0].b_slh
                    source_name = "Part 1 (晃荡压力)"

        if found_l_slh is not None and found_b_slh is not None:
            self.entry_lslh_partb.delete(0, tk.END)
            self.entry_lslh_partb.insert(0, f"{found_l_slh:.2f}")
            self.entry_bslh_partb.delete(0, tk.END)
            self.entry_bslh_partb.insert(0, f"{found_b_slh:.2f}")

            # 联动更新 l_s'
            choice = self.cb_girder_type.get()
            target_val = found_l_slh if ("水平" in choice or "Horizontal" in choice) else found_b_slh
            self.entry_ls_ref.delete(0, tk.END)
            self.entry_ls_ref.insert(0, f"{target_val:.2f}")
            self._update_psm_preview()

            if notify:
                messagebox.showinfo("同步成功", f"已成功从 {source_name} 同步晃荡尺度：\n• l_slh = {found_l_slh:.2f} m\n• b_slh = {found_b_slh:.2f} m\n• 采用 l_s' = {target_val:.2f} m")
            return True
        else:
            if notify:
                messagebox.showinfo("提示", "未在前序 Part 1 或 Part 2 中找到已计算的 l_slh 与 b_slh，请先在相应子树中执行计算。")
            return False

    # ------------------------------------------------------------------------
    # 辅助功能: 数据交叉传递与同步
    def set_material_by_k(self, k: float):
        """根据规范材料系数 k 自动设定材料屈服极限 ReH"""
        try:
            k = float(k)
        except (ValueError, TypeError):
            return
        if k <= 0.69:
            reh = "390.0"
        elif k <= 0.75:
            reh = "355.0"
        elif k <= 0.85:
            reh = "315.0"
        else:
            reh = "235.0"
        self.entry_reh.delete(0, tk.END)
        self.entry_reh.insert(0, reh)
        self._update_ca_preview()
        if hasattr(self, '_update_cs_preview'):
            self._update_cs_preview()
        if hasattr(self, '_update_psm_preview'):
            self._update_psm_preview()

    # ------------------------------------------------------------------------
    def _sync_pressures_from_previous_parts(self, notify: bool = True):
        """一键从 Part 1 和 Part 2 提取最新计算压力与长宽数据，并联动全局材料"""
        root = self.winfo_toplevel()
        synced_sources = []

        # 1. 尝试从 Part 1 (晃荡压力) 提取
        sp = getattr(root, "sloshing_pressure_ui", None)
        if sp is None:
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "sloshing_pressure_ui"):
                    sp = getattr(child, "sloshing_pressure_ui")
                    break

        if sp is not None:
            if not getattr(sp, "last_result", None) and hasattr(sp, "calculate"):
                try:
                    sp.calculate()
                except Exception as e:
                    print(f"[调试] 自动触发晃荡压力模块计算异常: {e}")

            if getattr(sp, "last_result", None):
                r1 = sp.last_result
                P_l = r1.P_slh_l_max
                P_t = r1.P_slh_t_max
                P_wf = r1.P_slh_wf or 0.0
                P_grd = r1.P_slh_grd or 0.0
                P_min = r1.P_slh_min

                # 自动计算两个关键最大值
                p_slh_val = max(P_l, P_t, P_min)
                p_trip_val = max(P_l, P_t, P_wf, P_grd, P_min)

                self.entry_p_slh.delete(0, tk.END)
                self.entry_p_slh.insert(0, f"{p_slh_val:.2f}")

                self.entry_p_trip.delete(0, tk.END)
                self.entry_p_trip.insert(0, f"{p_trip_val:.2f}")

                synced_sources.append(f"Part1晃荡压力 (Pl={P_l:.1f}, Pt={P_t:.1f}, Pwf={P_wf:.1f}, Pgrd={P_grd:.1f} kPa)")

        # 2. 尝试从 Part 2 (大液舱冲击) 提取
        lp = getattr(root, "large_tank_impact_ui", None)
        if lp is None:
            for child in getattr(root, "winfo_children", lambda: [])():
                if hasattr(child, "large_tank_impact_ui"):
                    lp = getattr(child, "large_tank_impact_ui")
                    break

        if lp is not None:
            if not getattr(lp, "last_result", None) and hasattr(lp, "calculate"):
                try:
                    lp.calculate()
                except Exception as e:
                    print(f"[调试] 自动触发大液舱冲击模块计算异常: {e}")

            if getattr(lp, "last_result", None):
                r2 = lp.last_result
                p_up = r2.upper_impact.P_i_corner
                p_low = r2.lower_impact.P_i_corner
                p_i_max = max(p_up, p_low)

                self.entry_p_i.delete(0, tk.END)
                self.entry_p_i.insert(0, f"{p_i_max:.2f}")

                synced_sources.append(f"Part2大液舱冲击 (上部={p_up:.1f}, 下部={p_low:.1f} kPa)")

        # 3. 同步晃荡尺度 l_slh / b_slh 并联动 l_s'
        if self._sync_lslh_from_previous_parts(notify=False):
            synced_sources.append(f"晃荡尺度联动 (l_slh={self.entry_lslh_partb.get()}m, b_slh={self.entry_bslh_partb.get()}m, l_s'={self.entry_ls_ref.get()}m)")

        # 4. 联动全局材料系数 k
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
            synced_sources.append(f"材料屈服极限已联动 (k={k_val:.2f}, ReH={self.entry_reh.get()} N/mm²)")

        if synced_sources:
            status_txt = "✅ 同步成功！已接入数据:\n- " + "\n- ".join(synced_sources)
            self.lbl_sync_status.configure(text=status_txt)
            if notify:
                messagebox.showinfo("同步成功", "已成功从前序子树及全局船型同步最新包络设计压力、材料与晃荡尺度！\n\n- " + "\n- ".join(synced_sources))
        else:
            if notify:
                messagebox.showinfo("提示", "未检测到已完成的 Part 1 或 Part 2 计算结果，请先在相应子树中执行计算。")


    # ------------------------------------------------------------------------
    # 3. 核心计算调度
    # ------------------------------------------------------------------------
    def calculate(self):
        """统一计算入口，供主界面与配置导入调用"""
        self._calculate_scantlings()

    def _calculate_scantlings(self):
        try:
            P_slh = float(self.entry_p_slh.get())
            P_trip = float(self.entry_p_trip.get())
            R_eH = float(self.entry_reh.get())
            t_corr = float(self.entry_tcorr.get())

            # Ca 参数读取与规范计算
            beta_a = float(self.entry_beta_a.get())
            alpha_a = float(self.entry_alpha_a.get())
            ca_max = float(self.entry_camax.get())
            sigma_hg = float(self.entry_sigma_hg.get())
            ca_type_str = self.combo_ca_type.get()
            ca_eff, ca_raw = calculate_ca_by_rule(beta_a, alpha_a, sigma_hg, R_eH, ca_max)

            b_panel = float(self.entry_b_panel.get())
            a_panel = float(self.entry_a_panel.get())
            s_stiff = float(self.entry_s_stiff.get())
            lbdg_stiff = float(self.entry_lbdg_stiff.get())

            # 骨材参数: fu, f_bdg, fm, beta_s, alpha_s, Cs_max, Cs
            fu = float(self.entry_fu.get())
            fbdg_stiff = float(self.entry_fbdg_stiff.get())
            fm_stiff = float(self.entry_fm_stiff.get())
            beta_s = float(self.entry_beta_s.get())
            alpha_s = float(self.entry_alpha_s.get())
            cs_max = float(self.entry_csmax.get())
            cs_stiff = float(self.entry_cs_stiff.get())
            cs_type_choice = self.combo_cs_type.get()
            use_fm_stiff = ("乘fm" in cs_type_choice or "带板拉" in cs_type_choice)
            is_simply_supported_cs_max = ("简支端" in cs_type_choice)
            support_desc = self.combo_support_type.get()

            s_trip = float(self.entry_strip.get())
            h_trip = float(self.entry_htrip.get())

            P_i = float(self.entry_p_i.get())
            lshr_stiff = float(self.entry_lshr_stiff.get())
            d_shr = float(self.entry_dshr.get())

            girder_type = "horizontal" if "水平" in self.cb_girder_type.get() else "vertical"
            S_girder = float(self.entry_s_girder.get())
            lbdg_girder = float(self.entry_lbdg_girder.get())
            lp_girder = float(self.entry_lp_girder.get())
            lslh_partb = float(self.entry_lslh_partb.get())
            bslh_partb = float(self.entry_bslh_partb.get())
            ls_ref = float(self.entry_ls_ref.get())
            b_width_girder = float(self.entry_bwidth_girder.get())

            # 现有尺寸可选填
            actuals = {}
            if self.entry_act_tplate.get().strip():
                actuals["t_plate_gross"] = float(self.entry_act_tplate.get())
            if self.entry_act_zstiff.get().strip():
                actuals["Z_stiff"] = float(self.entry_act_zstiff.get())
            if self.entry_act_ztrip.get().strip():
                actuals["Z_tripping"] = float(self.entry_act_ztrip.get())
            if self.entry_act_zgirder.get().strip():
                actuals["Z_girder"] = float(self.entry_act_zgirder.get())

            p_min_eff = min(20.0, P_slh) if P_slh > 0 else 20.0
            tp_net_est = max(6.0, actuals["t_plate_gross"] - t_corr) if "t_plate_gross" in actuals else 12.0
            res = evaluate_full_sloshing_scantling(
                P_slh_l=P_slh,
                P_slh_t=P_slh,
                P_slh_wf=P_trip,
                P_slh_grd=P_trip,
                P_slh_min=p_min_eff,
                P_i_selected=P_i,
                R_eH=R_eH,
                t_corr=t_corr,
                b_panel_mm=b_panel,
                a_panel_mm=a_panel,
                C_a=ca_eff,
                beta_a=beta_a,
                alpha_a=alpha_a,
                Ca_max=ca_max,
                sigma_hg=sigma_hg,
                member_type_ca=ca_type_str,
                s_stiff_m=s_stiff,
                l_bdg_stiff_m=lbdg_stiff,
                f_u=fu,
                f_bdg_stiff=fbdg_stiff,
                f_m_stiff=fm_stiff,
                C_s_stiff=cs_stiff,
                beta_s=beta_s,
                alpha_s=alpha_s,
                Cs_max=cs_max,
                use_fm_stiff=use_fm_stiff,
                is_simply_supported_cs_max=is_simply_supported_cs_max,
                support_desc_stiff=support_desc,
                s_trip_m=s_trip,
                h_trip_m=h_trip,
                l_shr_stiff_m=lshr_stiff,
                d_shr_mm=d_shr,
                h_w_mm=d_shr,
                t_p_mm=tp_net_est,
                S_girder_m=S_girder,
                l_bdg_girder_m=lbdg_girder,
                l_shr_girder_m=lbdg_girder,
                l_p_girder_m=lp_girder,
                l_s_ref=ls_ref,
                l_slh_partb=lslh_partb,
                b_slh_partb=bslh_partb,
                girder_type=girder_type,
                b_width_girder_m=b_width_girder,
                actual_scantlings=actuals
            )
            self.last_result = res
            self._display_results(res)

        except Exception as e:
            if hasattr(self, 'badge_gov'):
                self.badge_gov.configure(text="❌ 计算异常: 请检查输入", fg_color="#c62828")
            if hasattr(self, 'report_box'):
                self.report_box.delete("1.0", tk.END)
                self.report_box.insert("1.0", f"⚠️ 晃荡与液体冲击构件计算异常: {e}\n请检查参数是否填写完整。")

    def _display_results(self, res: SloshingScantlingSummaryResult):
        sp = res.slosh_plate
        ss = res.slosh_stiffener
        st = res.slosh_tripping
        ip = res.impact_plate
        ist = res.impact_stiffener
        ig = res.impact_girder

        # 1. 控制工况徽章
        gov_is_impact = (ip.t_gross_req > sp.t_gross)
        if gov_is_impact:
            self.badge_gov.configure(
                text=f"💥 液体冲击载荷控制板厚要求: 冲击毛厚度 {ip.t_gross_req:.2f} mm > 晃荡毛厚度 {sp.t_gross:.2f} mm",
                fg_color=("#be123c", "#9f1239"),
                text_color="#ffffff"
            )
        else:
            self.badge_gov.configure(
                text=f"🌊 晃荡载荷控制板厚要求: 晃荡毛厚度 {sp.t_gross:.2f} mm ≥ 冲击毛厚度 {ip.t_gross_req:.2f} mm",
                fg_color=("#1d4ed8", "#1e40af"),
                text_color="#ffffff"
            )

        # 2. Part A 结果 (含现有尺寸校核结论与 Ca / Cs 取值)
        sp_chk = f" [{'✅合格' if sp.is_compliant else '❌不足'} (实取 {sp.t_actual:.1f}mm)]" if sp.t_actual is not None else ""
        ss_chk = f" [{'✅合格' if ss.is_compliant else '❌不足'} (实取 {ss.Z_actual:.1f}cm³)]" if ss.Z_actual is not None else ""
        st_chk = f" [{'✅合格' if st.is_compliant else '❌不足'} (实取 {st.Z_actual:.1f}cm³)]" if st.Z_actual is not None else ""

        self.lbl_slosh_plate_out.configure(
            text=f"• 晃荡板厚 (Sec.3.1.1, Ca={sp.C_a:.4f}): 净厚 {sp.t_net:.2f} mm | 毛厚 {sp.t_gross:.2f} mm{sp_chk}"
        )
        self.lbl_slosh_stiff_out.configure(
            text=f"• 晃荡骨材 (Sec.3.1.2, Cs={ss.C_s:.4f}, fu={ss.f_u:.2f}): 要求净模数 Z_req = {ss.Z_net_req:.2f} cm³{ss_chk}"
        )
        self.lbl_slosh_trip_out.configure(
            text=f"• 防倾肘板 (Sec.3.1.3): 要求模数 Z_req = {st.Z_req:.2f} cm³ | 剪切面积 Ashr = {st.A_shr_req:.2f} cm²{st_chk}"
        )

        # 3. Part B 结果 (含现有尺寸校核结论)
        ip_chk = f" [{'✅合格' if ip.is_compliant else '❌不足'} (实取 {ip.t_provided_gross:.1f}mm)]" if ip.t_provided_gross is not None else ""
        ist_chk = f" [{'✅合格' if ist.Z_compliant else '❌不足'} (实取 {ist.Z_act:.1f}cm³)]" if ist.Z_act is not None else ""
        ig_chk = f" [{'✅合格' if ig.is_compliant else '❌不足'} (实取 {ig.Z_actual:.1f}cm³)]" if ig.Z_actual is not None else ""

        self.lbl_impact_plate_out.configure(
            text=f"• 冲击板厚 (Sec.3.2.2, Ppl=Pi): 净厚 {ip.t_net:.2f} mm | 毛厚 {ip.t_gross_req:.2f} mm{ip_chk}"
        )
        self.lbl_impact_stiff_out.configure(
            text=f"• 冲击骨材 (Sec.3.2.3, Pst=0.5Pi): 腹板 tw_req = {ist.t_w_req:.2f} mm | 塑性模数 Z_pl = {ist.Z_pl_req:.2f} cm³{ist_chk}"
        )
        self.lbl_weld_out.configure(
            text=f"• 连续角焊缝焊脚 (Sec.3.2.4): 骨材角焊缝 t_leg = {res.t_leg_stiffener:.2f} mm | 桁材腹板 t_leg = {ig.t_leg_weld:.2f} mm"
        )
        self.lbl_girder_out.configure(
            text=f"• 支撑桁材 (PSM, 有效lp={ig.l_p:.2f}m, kp={ig.k_p:.3f}): 要求模数 Z_req = {ig.Z_req:.2f} cm³ | 剪切面积 Ashr = {ig.A_shr_req:.2f} cm²{ig_chk}"
        )

        # 4. 生成计算书
        report_lines = [
            "=" * 70,
            "       DNV 规范晃荡与液体冲击构件尺寸校核计算书 (Scantling Report)",
            "=" * 70,
            "【1. 设计压力与材料参数】",
            f"  • 材料屈服极限 ReH: {sp.R_eH:.1f} N/mm², 腐蚀裕量 t_corr: {sp.t_corr:.1f} mm",
            f"  • Part A 晃荡设计压力 P_slh: {sp.P_slh_applied:.2f} kPa, 防倾肘板 P_trip: {st.P_slh_applied:.2f} kPa",
            f"  • Part B 设计冲击压力 P_i: {ip.P_pl:.2f} kPa (骨材设计压力 P_st = {ist.P_st:.2f} kPa)",
            "",
            "【2. Part A 晃荡载荷构件尺寸要求】",
            f"  • 许用弯曲应力系数 Ca (板格) :",
            f"        Ca = {sp.C_a:.4f}  [{sp.member_type_desc}]",
            f"  • 许用弯曲应力系数 Cs (骨材) :",
            f"        Cs = {ss.C_s:.4f}  [βs={ss.beta_s:.2f}, αs={ss.alpha_s:.2f}, Cs_max={ss.Cs_max:.2f}, fm={ss.f_m:.2f}]",
            f"        支承条件: {ss.support_desc}",
            f"  • 3.1.1 板格最小板厚: t_net = {sp.t_net:.2f} mm, t_gross = {sp.t_gross:.2f} mm (alpha_p={sp.alpha_p:.3f}, b={sp.b_panel:.0f} mm)",
            f"        [计算公式: t = 0.0158 · αp · b · √( Pslh / (Ca · ReH) )]",
            f"  • 3.1.2 加强筋最小剖面模数: Z_net = {ss.Z_net_req:.2f} cm³ (fu={ss.f_u:.2f}, f_bdg={ss.f_bdg:.2f}, fm={ss.f_m:.2f}, Cs={ss.C_s:.4f})",
            f"        [计算公式: Z = 1000 · fu · Pslh · s · l_bdg² / (f_bdg · Cs · ReH)]",
            f"  • 3.1.3 PSM防倾肘板剖面最小要求: 剖面模数 Z = {st.Z_req:.2f} cm³, 剪切面积 Ashr = {st.A_shr_req:.2f} cm²",
            f"        (Cs=0.75, Ct=0.75, 肘板高度 h={st.h_bracket:.2f} m, 有效带板宽 b_eff={st.b_eff_plate:.2f} m)",
            "",
            "【3. Part B 液舱冲击构件尺寸最小要求】",
            f"  • 3.2.2 冲击板格板厚: t_net = {ip.t_net:.2f} mm, t_gross = {ip.t_gross_req:.2f} mm (ka={ip.k_a:.4f})",
            f"  • 3.2.3 冲击骨材尺寸: 腹板净厚 tw = {ist.t_w_req:.2f} mm, 塑性剖面模数 Z_pl = {ist.Z_pl_req:.2f} cm³",
            f"  • 3.2.4 骨材角焊缝焊脚: t_leg = {res.t_leg_stiffener:.2f} mm (t_leg = 1.2·s·Pi·10⁻⁵)",
            f"  • 3.2.5 支撑桁材 (PSM): 剖面模数 Z = {ig.Z_req:.2f} cm³, 剪切面积 Ashr = {ig.A_shr_req:.2f} cm²",
            f"        (构件类型: {ig.member_type}, 参考尺度 l's = {ig.l_s_ref:.2f} m [l_slh={ig.l_slh:.2f} m, b_slh={ig.b_slh:.2f} m, 冲击方向: {ig.impact_direction}])",
            f"        [受载长度: 用户输入 lp = {ig.l_p_input:.2f} m, 规范优惠上限 0.1·l's = {ig.l_p_limit:.2f} m => 内部校核采用有效 lp = {ig.l_p:.2f} m]",
            f"        [面积折减系数: kp = {ig.k_p:.3f}, 腹板角焊缝焊脚 t_leg = {ig.t_leg_weld:.2f} mm, f_bdg = {ig.f_bdg:.1f}, f_shr = {ig.f_shr}]",
            f"        [计算公式: Z = 1000·Pi·S·kp·lp·l_bdg / (f_bdg·ReH), Ashr = 10·f_shr·Pi·S·l_shr·kp / tau_eH]",
            "",
            "【4. 规范包络控制工况结论】",
        ]
        if sp.t_actual is not None or ss.Z_actual is not None or st.Z_actual is not None or ig.Z_actual is not None:
            report_lines.append("【4. 现有设计尺寸合规性校核】")
            if sp.t_actual is not None:
                t_req_env = max(sp.t_gross, ip.t_gross_req)
                report_lines.append(f"  • 现有毛板厚 t_act = {sp.t_actual:.2f} mm vs 包络要求 {t_req_env:.2f} mm -> {'✅ 合格' if sp.t_actual >= t_req_env else '❌ 不足'}")
            if ss.Z_actual is not None:
                z_req_env = max(ss.Z_net_req, ist.Z_pl_req)
                report_lines.append(f"  • 现有骨材模数 Z_act = {ss.Z_actual:.2f} cm³ vs 包络要求 {z_req_env:.2f} cm³ -> {'✅ 合格' if ss.Z_actual >= z_req_env else '❌ 不足'}")
            if st.Z_actual is not None:
                report_lines.append(f"  • 现有防倾肘板模数 Z_act = {st.Z_actual:.2f} cm³ vs 要求 {st.Z_req:.2f} cm³ -> {'✅ 合格' if st.is_compliant else '❌ 不足'}")
            if ig.Z_actual is not None:
                report_lines.append(f"  • 现有支撑桁材模数 Z_act = {ig.Z_actual:.2f} cm³ vs 要求 {ig.Z_req:.2f} cm³ -> {'✅ 合格' if ig.is_compliant else '❌ 不足'}")
            report_lines.append("")
            report_lines.append("【5. 规范包络控制工况结论】")
        for w in res.warnings:
            report_lines.append(f"  • {w}")

        report_lines.extend([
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
        messagebox.showinfo("复制成功", "构件尺寸校核计算书已复制到系统剪贴板！")

    def export_inputs(self) -> Dict[str, Any]:
        """导出当前晃荡构件校核面板的所有输入参数"""
        res = {
            "p_slh": self.entry_p_slh.get(),
            "p_trip": self.entry_p_trip.get(),
            "reh": self.entry_reh.get(),
            "tcorr": self.entry_tcorr.get(),
            "ca_type": self.combo_ca_type.get(),
            "beta_a": self.entry_beta_a.get(),
            "alpha_a": self.entry_alpha_a.get(),
            "ca_max": self.entry_camax.get(),
            "sigma_hg": self.entry_sigma_hg.get(),
            "b_panel": self.entry_b_panel.get(),
            "a_panel": self.entry_a_panel.get(),
            "s_stiff": self.entry_s_stiff.get(),
            "lbdg_stiff": self.entry_lbdg_stiff.get(),
            "fu_type": self.combo_fu_type.get(),
            "fu": self.entry_fu.get(),
            "support_type": self.combo_support_type.get(),
            "fbdg_stiff": self.entry_fbdg_stiff.get(),
            "fm_stiff": self.entry_fm_stiff.get(),
            "cs_type": self.combo_cs_type.get(),
            "beta_s": self.entry_beta_s.get(),
            "alpha_s": self.entry_alpha_s.get(),
            "cs_max": self.entry_csmax.get(),
            "cs_stiff": self.entry_cs_stiff.get(),
            "strip": self.entry_strip.get(),
            "htrip": self.entry_htrip.get(),
            "p_i": self.entry_p_i.get(),
            "lshr_stiff": self.entry_lshr_stiff.get(),
            "dshr": self.entry_dshr.get(),
            "girder_type": self.cb_girder_type.get(),
            "s_girder": self.entry_s_girder.get(),
            "lbdg_girder": self.entry_lbdg_girder.get(),
            "lp_girder": self.entry_lp_girder.get(),
            "lslh_partb": self.entry_lslh_partb.get(),
            "bslh_partb": self.entry_bslh_partb.get(),
            "ls_ref": self.entry_ls_ref.get(),
            "bwidth_girder": self.entry_bwidth_girder.get(),
            "act_tplate": self.entry_act_tplate.get(),
            "act_zstiff": self.entry_act_zstiff.get(),
            "act_ztrip": self.entry_act_ztrip.get(),
            "act_zgirder": self.entry_act_zgirder.get(),
        }
        return res

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """从字典导入并恢复晃荡构件校核面板的输入参数，并自动重新校核"""
        if not data or not isinstance(data, dict):
            return
        def _set_entry(entry, val):
            if val is not None:
                entry.delete(0, tk.END)
                entry.insert(0, str(val))
        if "p_slh" in data: _set_entry(self.entry_p_slh, data["p_slh"])
        if "p_trip" in data: _set_entry(self.entry_p_trip, data["p_trip"])
        if "reh" in data: _set_entry(self.entry_reh, data["reh"])
        if "tcorr" in data: _set_entry(self.entry_tcorr, data["tcorr"])
        if "ca_type" in data: self.combo_ca_type.set(str(data["ca_type"]))
        if "beta_a" in data: _set_entry(self.entry_beta_a, data["beta_a"])
        if "alpha_a" in data: _set_entry(self.entry_alpha_a, data["alpha_a"])
        if "ca_max" in data: _set_entry(self.entry_camax, data["ca_max"])
        if "sigma_hg" in data: _set_entry(self.entry_sigma_hg, data["sigma_hg"])
        if "b_panel" in data: _set_entry(self.entry_b_panel, data["b_panel"])
        if "a_panel" in data: _set_entry(self.entry_a_panel, data["a_panel"])
        if "s_stiff" in data: _set_entry(self.entry_s_stiff, data["s_stiff"])
        if "lbdg_stiff" in data: _set_entry(self.entry_lbdg_stiff, data["lbdg_stiff"])
        if "fu_type" in data: self.combo_fu_type.set(str(data["fu_type"]))
        if "fu" in data: _set_entry(self.entry_fu, data["fu"])
        if "support_type" in data: self.combo_support_type.set(str(data["support_type"]))
        if "fbdg_stiff" in data: _set_entry(self.entry_fbdg_stiff, data["fbdg_stiff"])
        if "fm_stiff" in data: _set_entry(self.entry_fm_stiff, data["fm_stiff"])
        if "cs_type" in data: self.combo_cs_type.set(str(data["cs_type"]))
        if "beta_s" in data: _set_entry(self.entry_beta_s, data["beta_s"])
        if "alpha_s" in data: _set_entry(self.entry_alpha_s, data["alpha_s"])
        if "cs_max" in data: _set_entry(self.entry_csmax, data["cs_max"])
        if "cs_stiff" in data: _set_entry(self.entry_cs_stiff, data["cs_stiff"])
        if "strip" in data: _set_entry(self.entry_strip, data["strip"])
        if "htrip" in data: _set_entry(self.entry_htrip, data["htrip"])
        if "p_i" in data: _set_entry(self.entry_p_i, data["p_i"])
        if "lshr_stiff" in data: _set_entry(self.entry_lshr_stiff, data["lshr_stiff"])
        if "dshr" in data: _set_entry(self.entry_dshr, data["dshr"])
        if "girder_type" in data: self.cb_girder_type.set(str(data["girder_type"]))
        if "s_girder" in data: _set_entry(self.entry_s_girder, data["s_girder"])
        if "lbdg_girder" in data: _set_entry(self.entry_lbdg_girder, data["lbdg_girder"])
        if "lp_girder" in data: _set_entry(self.entry_lp_girder, data["lp_girder"])
        if "lslh_partb" in data: _set_entry(self.entry_lslh_partb, data["lslh_partb"])
        if "bslh_partb" in data: _set_entry(self.entry_bslh_partb, data["bslh_partb"])
        if "ls_ref" in data: _set_entry(self.entry_ls_ref, data["ls_ref"])
        if "bwidth_girder" in data: _set_entry(self.entry_bwidth_girder, data["bwidth_girder"])
        if "act_tplate" in data: _set_entry(self.entry_act_tplate, data["act_tplate"])
        if "act_zstiff" in data: _set_entry(self.entry_act_zstiff, data["act_zstiff"])
        if "act_ztrip" in data: _set_entry(self.entry_act_ztrip, data["act_ztrip"])
        if "act_zgirder" in data: _set_entry(self.entry_act_zgirder, data["act_zgirder"])
        self._update_ca_preview()
        self._update_cs_preview()
        if hasattr(self, '_update_psm_preview'):
            self._update_psm_preview()
        try:
            self._calculate_scantlings()
        except Exception:
            pass

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """标准 IShipCalcModule 接口：同步全局材料系数 k 并重新校核"""
        if not isinstance(params, dict):
            return
        if "k" in params and params.get("k") is not None and hasattr(self, "set_material_by_k"):
            self.set_material_by_k(params.get("k"))
        self.calculate()


# ============================================================================
# 独立调试运行入口 (Standalone Debug Runner)
# ============================================================================
if __name__ == '__main__':
    root = ctk.CTk() if CTK_AVAILABLE else tk.Tk()
    root.title("晃荡与液体冲击构件校核模块调试 (Sloshing Scantling Standalone Test)")
    root.geometry("1180, 840")

    frame = SloshingScantlingFrame(root)
    frame.pack(fill=tk.BOTH, expand=True)

    root.mainloop()
