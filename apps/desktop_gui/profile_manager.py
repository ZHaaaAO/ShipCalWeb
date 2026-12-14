"""
船舶工程船型参数管理器 (Ship Profile Manager)
=============================================================================
支持船型参数的创建、持久化保存（JSON 格式）、切换、导入与导出。
支持在每次打开程序时自动调用与恢复上次使用的船型工程数据。
=============================================================================
"""

import os
import sys
import json
import time
from typing import Dict, List, Optional, Any
import tkinter as tk
from tkinter import messagebox, filedialog

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False


# 默认预置典型船型模板
DEFAULT_PROFILES: Dict[str, Dict[str, Any]] = {
    "默认演示船型 (Default Demo - 200m)": {
        "name": "默认演示船型 (Default Demo - 200m)",
        "description": "系统初始默认演示参数 (规范船长 200m)",
        "L": 200.0,
        "k": 1.0,
        "B": 32.2,
        "D": 18.0,
        "T_sc": 11.5,
        "T_lc": 11.5,
        "T_bal": 6.0,
        "Cb": 0.80,
        "V": 14.5,
        "fR": 1.0,
        "date_modified": "2026-10-13 12:00:00"
    }
}

K_PRESETS = [
    ("1.00 (NV-NS)", 1.0),
    ("0.78 (NV-32)", 0.78),
    ("0.72 (NV-36)", 0.72),
    ("0.68 (NV-40)", 0.68),
]

# 保持与艏部冲击模块的航区系数选择项及数值完全一致。
FR_PRESETS = [
    ("R0: 1.0 (No reduction)", 1.0),
    ("R1: 0.9 (10% reduction)", 0.9),
    ("R2: 0.8 (20% reduction)", 0.8),
    ("R3: 0.7 (30% reduction)", 0.7),
    ("R4: 0.6 (40% reduction)", 0.6),
    ("RE: 0.5 (50% reduction)", 0.5),
]


class ShipProfileManager:
    """船型参数持久化管理器"""
    def __init__(self, config_filename: str = "ship_profiles.json"):
        if getattr(sys, "frozen", False):
            # 打包运行环境下，优先读取/保存于可执行文件同级目录，方便用户备份与管理方案
            exe_dir = os.path.dirname(sys.executable)
            exe_cfg = os.path.join(exe_dir, config_filename)
            internal_cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), config_filename)
            if os.path.exists(exe_cfg):
                self.config_filepath = exe_cfg
            elif os.path.exists(internal_cfg):
                try:
                    import shutil
                    shutil.copy2(internal_cfg, exe_cfg)
                    self.config_filepath = exe_cfg
                except Exception:
                    self.config_filepath = internal_cfg
            else:
                self.config_filepath = exe_cfg
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.config_filepath = os.path.join(base_dir, config_filename)
        self.profiles: Dict[str, Dict[str, Any]] = {}
        self.current_profile_name: str = "默认演示船型 (Default Demo - 200m)"
        self.load_profiles()

    def load_profiles(self) -> None:
        """从 JSON 文件加载方案，若不存在则初始化默认方案并持久化"""
        if os.path.exists(self.config_filepath):
            try:
                with open(self.config_filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.current_profile_name = data.get("current_profile", "默认演示船型 (Default Demo - 200m)")
                    self.profiles = data.get("profiles", {})
                    # 确保预置方案存在
                    for k, v in DEFAULT_PROFILES.items():
                        if k not in self.profiles:
                            self.profiles[k] = v.copy()
            except Exception as e:
                print(f"[警告] 读取船型配置文件失败 ({e})，正在重新初始化...")
                self.profiles = {k: v.copy() for k, v in DEFAULT_PROFILES.items()}
                self.current_profile_name = "默认演示船型 (Default Demo - 200m)"
                self.save_profiles()
        else:
            self.profiles = {k: v.copy() for k, v in DEFAULT_PROFILES.items()}
            self.current_profile_name = "默认演示船型 (Default Demo - 200m)"
            self.save_profiles()

        if self.current_profile_name not in self.profiles:
            if self.profiles:
                self.current_profile_name = list(self.profiles.keys())[0]

    def save_profiles(self) -> bool:
        """保存当前所有方案及活跃状态至 JSON 文件"""
        try:
            payload = {
                "current_profile": self.current_profile_name,
                "profiles": self.profiles
            }
            with open(self.config_filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=4)
            return True
        except Exception as e:
            print(f"[错误] 写入船型配置文件失败: {e}")
            return False

    def get_profile_names(self) -> List[str]:
        return list(self.profiles.keys())

    def get_current_profile(self) -> Dict[str, Any]:
        return self.profiles.get(self.current_profile_name, DEFAULT_PROFILES["默认演示船型 (Default Demo - 200m)"])

    def set_current_profile(self, name: str) -> bool:
        if name in self.profiles:
            self.current_profile_name = name
            self.save_profiles()
            return True
        return False

    def add_or_update_profile(self, profile: Dict[str, Any]) -> bool:
        name = profile.get("name", "").strip()
        if not name:
            return False
        profile["date_modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.profiles[name] = profile
        self.current_profile_name = name
        return self.save_profiles()

    def delete_profile(self, name: str) -> bool:
        if name in DEFAULT_PROFILES:
            return False  # 预置模板禁止删除
        if name in self.profiles:
            del self.profiles[name]
            if self.current_profile_name == name:
                self.current_profile_name = list(self.profiles.keys())[0]
            return self.save_profiles()
        return False

    def export_profile(self, name: str, filepath: str) -> bool:
        if name in self.profiles:
            try:
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(self.profiles[name], f, ensure_ascii=False, indent=4)
                return True
            except Exception:
                return False
        return False

    def import_profile(self, filepath: str) -> Optional[str]:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                name = data.get("name", "").strip()
                if not name:
                    name = os.path.splitext(os.path.basename(filepath))[0]
                    data["name"] = name
                # 补全必要字段
                data.setdefault("L", 200.0)
                data.setdefault("k", 1.0)
                data.setdefault("B", 32.2)
                data.setdefault("D", 18.0)
                data.setdefault("T_sc", 11.5)
                data.setdefault("T_lc", 11.5)
                data.setdefault("T_bal", 6.0)
                data.setdefault("Cb", 0.80)
                data.setdefault("V", 14.5)
                data.setdefault("fR", 1.0)
                data["date_modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
                self.profiles[name] = data
                self.current_profile_name = name
                self.save_profiles()
                return name
        except Exception as e:
            print(f"[错误] 导入船型 JSON 失败: {e}")
            return None


class ShipProfileEditDialog(ctk.CTkToplevel if CTK_AVAILABLE else tk.Toplevel):
    """船型参数新建/编辑/管理模态对话框"""
    def __init__(self, master, manager: ShipProfileManager, initial_profile: Optional[Dict[str, Any]] = None, on_applied=None, allow_delete=False):
        super().__init__(master)
        self.manager = manager
        self.on_applied = on_applied
        self.allow_delete = allow_delete

        self.title("新建 / 编辑船型工程参数 (Ship Project Profile)")
        self.geometry("740x660")
        self.minsize(680, 580)

        self.attributes("-topmost", True)
        self.after(150, lambda: self.attributes("-topmost", False))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        profile = initial_profile or self.manager.get_current_profile()
        self.initial_profile = profile.copy() if profile else {}
        self._managed_profile_name = str(self.initial_profile.get("name", ""))
        self._init_vars(profile)
        self._build_ui()

    def _init_vars(self, p: Dict[str, Any]):
        self.var_name = tk.StringVar(value=p.get("name", "新船型方案"))
        self.var_desc = tk.StringVar(value=p.get("description", "自定义船舶工程方案"))
        self.var_L = tk.StringVar(value=str(p.get("L", 200.0)))
        self.var_k = tk.StringVar(value=str(p.get("k", 1.0)))
        self.var_k_preset = tk.StringVar(value=self._preset_label(self.var_k.get(), K_PRESETS, "k"))
        self.var_B = tk.StringVar(value=str(p.get("B", 32.2)))
        self.var_D = tk.StringVar(value=str(p.get("D", 18.0)))
        self.var_T_sc = tk.StringVar(value=str(p.get("T_sc", 11.5)))
        self.var_T_lc = tk.StringVar(value=str(p.get("T_lc", 11.5)))
        self.var_T_bal = tk.StringVar(value=str(p.get("T_bal", 6.0)))
        self.var_Cb = tk.StringVar(value=str(p.get("Cb", 0.80)))
        self.var_V = tk.StringVar(value=str(p.get("V", 14.5)))
        self.var_fR = tk.StringVar(value=str(p.get("fR", 1.0)))
        self.var_fR_preset = tk.StringVar(value=self._preset_label(self.var_fR.get(), FR_PRESETS, "fR"))

    @staticmethod
    def _preset_label(value: Any, presets, parameter_name: str) -> str:
        """将数值映射到标准选项；旧方案中的非标准值以只读自定义项保留。"""
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = float(presets[0][1])
        for label, preset_value in presets:
            if abs(number - preset_value) < 1e-9:
                return label
        return f"自定义 ({parameter_name}={number:g})"

    @staticmethod
    def _preset_value(label: str, presets, parameter_name: str) -> float:
        for preset_label, value in presets:
            if label == preset_label:
                return float(value)
        marker = f"{parameter_name}="
        if marker in label:
            try:
                return float(label.split(marker, 1)[1].rstrip(") "))
            except ValueError:
                pass
        return float(presets[0][1])

    def _build_ui(self):
        # 顶部提示栏
        top_bar = ctk.CTkFrame(self, corner_radius=8, fg_color=("#1f538d", "#144870"))
        top_bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        lbl_head = ctk.CTkLabel(
            top_bar,
            text="⚓船舶主尺度与规范计算参数配置",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            text_color="#ffffff"
        )
        lbl_head.pack(padx=14, pady=8, anchor="w")

        # 中部滚动参数表单
        form_scroll = ctk.CTkScrollableFrame(self, corner_radius=8)
        form_scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=4)
        form_scroll.columnconfigure(1, weight=1)
        form_scroll.columnconfigure(3, weight=1)

        # 1. 基础方案信息
        card_info = ctk.CTkFrame(form_scroll, corner_radius=8)
        card_info.pack(fill=tk.X, padx=4, pady=6)
        card_info.columnconfigure(1, weight=1)

        ctk.CTkLabel(card_info, text="【工程方案信息】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#1f538d", "#60a5fa")).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))
        ctk.CTkLabel(card_info, text="船型方案名称:").grid(row=1, column=0, sticky="e", padx=(12, 6), pady=6)
        ctk.CTkEntry(card_info, textvariable=self.var_name, placeholder_text="例如: 散货船 Capesize 180k").grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_info, text="方案描述说明:").grid(row=2, column=0, sticky="e", padx=(12, 6), pady=6)
        ctk.CTkEntry(card_info, textvariable=self.var_desc, placeholder_text="例如: 典型180k好望角型散货船").grid(row=2, column=1, sticky="ew", padx=(0, 12), pady=6)

        # 2. 核心主尺度参数
        card_dim = ctk.CTkFrame(form_scroll, corner_radius=8)
        card_dim.pack(fill=tk.X, padx=4, pady=6)
        card_dim.columnconfigure(1, weight=1)
        card_dim.columnconfigure(3, weight=1)

        ctk.CTkLabel(card_dim, text="【船舶主要尺度与材料参数】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#1f538d", "#60a5fa")).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(8, 4))

        # Row 1: L & k
        ctk.CTkLabel(card_dim, text="规范船长 L (m):").grid(row=1, column=0, sticky="e", padx=(12, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_L).grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_dim, text="材料系数 k:").grid(row=1, column=2, sticky="e", padx=(8, 4), pady=6)
        self.cb_k = ctk.CTkOptionMenu(
            card_dim,
            variable=self.var_k_preset,
            values=self._k_preset_options(),
            width=190,
            command=self._on_k_preset,
        )
        self.cb_k.grid(row=1, column=3, sticky="ew", padx=(0, 12), pady=6)

        # Row 2: B & D
        ctk.CTkLabel(card_dim, text="型宽 B (m):").grid(row=2, column=0, sticky="e", padx=(12, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_B).grid(row=2, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_dim, text="型深 D (m):").grid(row=2, column=2, sticky="e", padx=(8, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_D).grid(row=2, column=3, sticky="ew", padx=(0, 12), pady=6)

        # Row 3: T_sc & T_lc
        ctk.CTkLabel(card_dim, text="结构吃水 T_sc (m):").grid(row=3, column=0, sticky="e", padx=(12, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_T_sc).grid(row=3, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_dim, text="营运吃水 T_lc (m):").grid(row=3, column=2, sticky="e", padx=(8, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_T_lc).grid(row=3, column=3, sticky="ew", padx=(0, 12), pady=6)

        # Row 4: T_bal & Cb
        ctk.CTkLabel(card_dim, text="压载吃水 T_bal (m):").grid(row=4, column=0, sticky="e", padx=(12, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_T_bal).grid(row=4, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_dim, text="方形系数 Cb [-]:").grid(row=4, column=2, sticky="e", padx=(8, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_Cb).grid(row=4, column=3, sticky="ew", padx=(0, 12), pady=6)

        # Row 5: V & fR
        ctk.CTkLabel(card_dim, text="设计航速 V (knots):").grid(row=5, column=0, sticky="e", padx=(12, 4), pady=6)
        ctk.CTkEntry(card_dim, textvariable=self.var_V).grid(row=5, column=1, sticky="ew", padx=(0, 12), pady=6)

        ctk.CTkLabel(card_dim, text="航区削减系数 fr:").grid(row=5, column=2, sticky="e", padx=(8, 4), pady=6)
        self.cb_fR = ctk.CTkOptionMenu(
            card_dim,
            variable=self.var_fR_preset,
            values=self._fr_preset_options(),
            width=220,
            command=self._on_fr_preset,
        )
        self.cb_fR.grid(row=5, column=3, sticky="ew", padx=(0, 12), pady=6)

        # 3. 模板快捷套用
        card_tpl = ctk.CTkFrame(form_scroll, corner_radius=8)
        card_tpl.pack(fill=tk.X, padx=4, pady=6)
        card_tpl.columnconfigure(1, weight=1)

        ctk.CTkLabel(card_tpl, text="【套用预设典型模板】", font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), text_color=("#1f538d", "#60a5fa")).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))
        ctk.CTkLabel(card_tpl, text="选择快速模板:").grid(row=1, column=0, sticky="e", padx=(12, 6), pady=(0, 10))
        cb_tpl = ctk.CTkOptionMenu(
            card_tpl,
            values=list(DEFAULT_PROFILES.keys()),
            command=self._apply_preset_template
        )
        cb_tpl.grid(row=1, column=1, sticky="w", padx=(0, 12), pady=(0, 10))

        # 底部操作按钮栏
        bot_bar = ctk.CTkFrame(self, corner_radius=8, fg_color="transparent")
        bot_bar.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 16))
        bot_bar.columnconfigure(0, weight=1)

        left_btn_box = ctk.CTkFrame(bot_bar, fg_color="transparent")
        left_btn_box.grid(row=0, column=0, sticky="w")

        # btn_import = ctk.CTkButton(
        #     left_btn_box,
        #     text="从 JSON 导入...",
        #     width=100,
        #     fg_color=("gray75", "gray30"),
        #     text_color=("gray10", "gray90"),
        #     command=self._action_import
        # )
        # btn_import.pack(side=tk.LEFT, padx=(0, 6))

        # btn_export = ctk.CTkButton(
        #     left_btn_box,
        #     text="导出为 JSON...",
        #     width=100,
        #     fg_color=("gray75", "gray30"),
        #     text_color=("gray10", "gray90"),
        #     command=self._action_export
        # )
        # btn_export.pack(side=tk.LEFT)

        right_btn_box = ctk.CTkFrame(bot_bar, fg_color="transparent")
        right_btn_box.grid(row=0, column=1, sticky="e")

        if self.allow_delete and self._managed_profile_name in self.manager.profiles:
            if self._managed_profile_name in DEFAULT_PROFILES:
                btn_delete = ctk.CTkButton(
                    right_btn_box,
                    text="默认方案不可删除",
                    width=125,
                    state="disabled",
                    fg_color=("gray80", "gray30"),
                    text_color=("gray45", "gray65"),
                )
            else:
                btn_delete = ctk.CTkButton(
                    right_btn_box,
                    text="删除方案",
                    width=90,
                    fg_color=("#dc2626", "#991b1b"),
                    hover_color=("#b91c1c", "#7f1d1d"),
                    command=self._action_delete,
                )
            btn_delete.pack(side=tk.LEFT, padx=(0, 8))

        btn_cancel = ctk.CTkButton(
            right_btn_box,
            text="取消",
            width=75,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray90"),
            command=self.destroy
        )
        btn_cancel.pack(side=tk.LEFT, padx=(0, 8))

        btn_save_as = ctk.CTkButton(
            right_btn_box,
            text="另存为新方案",
            width=110,
            fg_color=("#1f538d", "#144870"),
            command=self._action_save_as
        )
        btn_save_as.pack(side=tk.LEFT, padx=(0, 8))

        btn_save = ctk.CTkButton(
            right_btn_box,
            text="保存并应用",
            width=110,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            command=self._action_save_and_apply
        )
        btn_save.pack(side=tk.LEFT)

    def _action_delete(self):
        """在明确确认后永久删除当前管理的自定义船型方案。"""
        name = self._managed_profile_name
        if not self.allow_delete or not name:
            return
        if name in DEFAULT_PROFILES:
            messagebox.showwarning("无法删除", "系统预置船型方案不能删除。", parent=self)
            return
        if not messagebox.askyesno(
            "确认彻底删除",
            f"确定要彻底清除船型方案【{name}】吗？\n\n删除后该方案及其保存的全部子模块参数将无法恢复。",
            icon="warning",
            parent=self,
        ):
            return

        if not self.manager.delete_profile(name):
            messagebox.showerror("删除失败", f"船型方案【{name}】删除失败，请检查方案状态或配置文件权限。", parent=self)
            return

        replacement = self.manager.get_current_profile()
        if self.on_applied and replacement:
            self.on_applied(replacement)
        self.destroy()

    def _k_preset_options(self):
        options = [label for label, _ in K_PRESETS]
        current = self.var_k_preset.get()
        if current not in options:
            options.append(current)
        return options

    def _fr_preset_options(self):
        options = [label for label, _ in FR_PRESETS]
        current = self.var_fR_preset.get()
        if current not in options:
            options.append(current)
        return options

    def _on_k_preset(self, val: str):
        self.var_k.set(str(self._preset_value(val, K_PRESETS, "k")))

    def _on_fr_preset(self, val: str):
        self.var_fR.set(str(self._preset_value(val, FR_PRESETS, "fR")))

    def _set_k_value(self, value: Any):
        self.var_k.set(str(value))
        label = self._preset_label(value, K_PRESETS, "k")
        self.var_k_preset.set(label)
        if hasattr(self, "cb_k"):
            self.cb_k.configure(values=self._k_preset_options())

    def _set_fR_value(self, value: Any):
        self.var_fR.set(str(value))
        label = self._preset_label(value, FR_PRESETS, "fR")
        self.var_fR_preset.set(label)
        if hasattr(self, "cb_fR"):
            self.cb_fR.configure(values=self._fr_preset_options())

    def _apply_preset_template(self, tpl_name: str):
        if tpl_name in DEFAULT_PROFILES:
            tpl = DEFAULT_PROFILES[tpl_name]
            self.var_desc.set(tpl.get("description", ""))
            self.var_L.set(str(tpl.get("L", 200.0)))
            self._set_k_value(tpl.get("k", 1.0))
            self.var_B.set(str(tpl.get("B", 32.2)))
            self.var_D.set(str(tpl.get("D", 18.0)))
            self.var_T_sc.set(str(tpl.get("T_sc", 11.5)))
            self.var_T_lc.set(str(tpl.get("T_lc", 11.5)))
            self.var_T_bal.set(str(tpl.get("T_bal", 6.0)))
            self.var_Cb.set(str(tpl.get("Cb", 0.80)))
            self.var_V.set(str(tpl.get("V", 14.5)))
            self._set_fR_value(tpl.get("fR", 1.0))

    def _get_form_dict(self) -> Optional[Dict[str, Any]]:
        name = self.var_name.get().strip()
        if not name:
            messagebox.showwarning("提示", "请输入船型方案名称！")
            return None
        try:
            profile = {
                "name": name,
                "description": self.var_desc.get().strip(),
                "L": float(self.var_L.get()),
                "k": float(self.var_k.get()),
                "B": float(self.var_B.get()),
                "D": float(self.var_D.get()),
                "T_sc": float(self.var_T_sc.get()),
                "T_lc": float(self.var_T_lc.get()),
                "T_bal": float(self.var_T_bal.get()),
                "Cb": float(self.var_Cb.get()),
                "V": float(self.var_V.get()),
                "fR": float(self.var_fR.get()),
            }
            if hasattr(self, 'initial_profile') and isinstance(self.initial_profile, dict) and "submodule_inputs" in self.initial_profile:
                sub_inputs = self.initial_profile["submodule_inputs"].copy()
                # 联动同步更新可能包含船型主尺度的子模块输入项，彻底消除历史陈旧默认值干扰
                if "bow_impact" in sub_inputs and isinstance(sub_inputs["bow_impact"], dict):
                    sub_inputs["bow_impact"]["L"] = str(profile["L"])
                    sub_inputs["bow_impact"]["B"] = str(profile["B"])
                    sub_inputs["bow_impact"]["T_sc"] = str(profile["T_sc"])
                    sub_inputs["bow_impact"]["T_lc"] = str(profile["T_lc"])
                    sub_inputs["bow_impact"]["V"] = str(profile["V"])
                if "acceleration" in sub_inputs and isinstance(sub_inputs["acceleration"], dict):
                    sub_inputs["acceleration"]["L"] = str(profile["L"])
                    sub_inputs["acceleration"]["B"] = str(profile["B"])
                    sub_inputs["acceleration"]["D"] = str(profile["D"])
                    sub_inputs["acceleration"]["T_sc"] = str(profile["T_sc"])
                    sub_inputs["acceleration"]["T_lc"] = str(profile["T_lc"])
                profile["submodule_inputs"] = sub_inputs
            return profile
        except ValueError as e:
            messagebox.showerror("格式错误", f"参数输入必须为合法数值：\n{e}")
            return None

    def _action_save_and_apply(self):
        p = self._get_form_dict()
        if p:
            self.manager.add_or_update_profile(p)
            if self.on_applied:
                self.on_applied(p)
            self.destroy()

    def _action_save_as(self):
        p = self._get_form_dict()
        if p:
            new_name = p["name"]
            if new_name in self.manager.profiles:
                new_name = f"{new_name} (副本)"
                p["name"] = new_name
            self.manager.add_or_update_profile(p)
            if self.on_applied:
                self.on_applied(p)
            self.destroy()

    def _action_export(self):
        p = self._get_form_dict()
        if not p:
            return
        default_file = f"{p['name']}.json"
        fp = filedialog.asksaveasfilename(
            title="导出船型参数为 JSON 文件",
            defaultextension=".json",
            initialfile=default_file,
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")]
        )
        if fp:
            try:
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(p, f, ensure_ascii=False, indent=4)
                messagebox.showinfo("成功", f"船型参数已成功导出至：\n{fp}")
            except Exception as e:
                messagebox.showerror("导出失败", str(e))

    def _action_import(self):
        fp = filedialog.askopenfilename(
            title="从外部 JSON 文件导入船型参数",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")]
        )
        if fp:
            name = self.manager.import_profile(fp)
            if name:
                p = self.manager.get_profile_names()
                self._init_vars(self.manager.profiles[name])
                messagebox.showinfo("成功", f"成功导入船型方案：【{name}】")
                if self.on_applied:
                    self.on_applied(self.manager.profiles[name])
                self.destroy()
            else:
                messagebox.showerror("导入失败", "所选文件不是有效的船型参数 JSON！")
