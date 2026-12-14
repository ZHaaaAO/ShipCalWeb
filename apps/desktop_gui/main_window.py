import sys
import importlib
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Any, Optional

# 尝试导入 customtkinter，若未安装则提供友好的图形化提示与指导
try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False


if CTK_AVAILABLE:
    # 所有页面共享同一个 CTkFont 类型，因此在创建字体时统一增加 2pt，
    # 避免逐个子模块维护字体尺寸并保证文本框/报告中的字体也同步放大。
    if not getattr(ctk.CTkFont, "_ship_calc_font_scaled", False):
        _ctk_font_init = ctk.CTkFont.__init__

        def _init_larger_ctk_font(self, family=None, size=None, weight=None,
                                  slant="roman", underline=False, overstrike=False):
            if size is not None:
                size += 1
            _ctk_font_init(self, family, size, weight, slant, underline, overstrike)

        ctk.CTkFont.__init__ = _init_larger_ctk_font
        ctk.CTkFont._ship_calc_font_scaled = True

    # CTkTextbox 接受原生字体元组而非 CTkFont 对象；单独处理该参数，确保计算结果/报告字号也增加 2pt。
    if not getattr(ctk.CTkTextbox, "_ship_calc_font_scaled", False):
        _ctk_textbox_init = ctk.CTkTextbox.__init__

        def _init_larger_ctk_textbox(self, *args, **kwargs):
            font = kwargs.get("font")
            if isinstance(font, tuple) and len(font) > 1 and isinstance(font[1], (int, float)):
                kwargs["font"] = (font[0], font[1] + 1, *font[2:])
            _ctk_textbox_init(self, *args, **kwargs)

        ctk.CTkTextbox.__init__ = _init_larger_ctk_textbox
        ctk.CTkTextbox._ship_calc_font_scaled = True


from apps.desktop_gui.views.dnv.ctk_widgets import CTkSplitter
from apps.desktop_gui.profile_manager import ShipProfileManager, ShipProfileEditDialog
from apps.desktop_gui.workspaces import WorkspaceRegistry, create_default_workspace_registry
from apps.desktop_gui.data_bus import (
    ModuleRegistry,
    ShipDataBus,
    init_default_registry,
    safe_float,
)


# 全局主题自适应调色板配置 (Theme Palettes)
# ============================================================================
THEME_PALETTES = {
    "dark": {
        "bg_col": "#242424",
        "card_bg": "#2b2b2b",
        "fg_col": "#f1f5f9",
        "entry_bg": "#343638",
        "border_col": "#475569",
        "readonly_bg": "#1e293b",
        "combobox_bg": "#1e293b",
        "combobox_fg": "#ffffff",
        "check_ind_bg": "#18181b",
        "primary": "#64b5f6",
        "btn_active": "#144870",
        "tree_bg": "#21252b",
        "tree_select_bg": "#1f538d",
        "tree_select_fg": "#ffffff",
    },
    "light": {
        "bg_col": "#ffffff",
        "card_bg": "#ffffff",
        "fg_col": "#0f172a",
        "entry_bg": "#ffffff",
        "border_col": "#cbd5e1",
        "readonly_bg": "#f8fafc",
        "combobox_bg": "#ffffff",
        "combobox_fg": "#0f172a",
        "check_ind_bg": "#ffffff",
        "primary": "#0284c7",
        "btn_active": "#144870",
        "tree_bg": "#ffffff",
        "tree_select_bg": "#e0f2fe",
        "tree_select_fg": "#0369a1",
    }
}


if CTK_AVAILABLE:
    # 设置初始外观与主题
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    ctk.ThemeManager.theme["CTkFont"]["family"] = "Microsoft YaHei UI"
    ctk.ThemeManager.theme["CTkFont"]["size"] = 15

    # 对齐肘板模块使用的蓝色强调色、浅蓝底色和干净的白色卡片基调。
    _ctk_theme = ctk.ThemeManager.theme
    _ctk_theme["CTkButton"].update(
        fg_color=["#0284c7", "#1f6aa5"],
        hover_color=["#0369a1", "#144870"],
    )
    _ctk_theme["CTkCheckBox"].update(
        fg_color=["#0284c7", "#1f6aa5"],
        hover_color=["#0369a1", "#144870"],
    )
    _ctk_theme["CTkEntry"].update(
        fg_color=["#ffffff", "#343638"],
        border_color=["#cbd5e1", "#565b5e"],
        text_color=["#0f172a", "#dce4ee"],
    )
    _ctk_theme["CTkComboBox"].update(
        fg_color=["#ffffff", "#343638"],
        border_color=["#cbd5e1", "#565b5e"],
        button_color=["#0284c7", "#1f6aa5"],
        button_hover_color=["#0369a1", "#144870"],
        text_color=["#0f172a", "#dce4ee"],
    )
    _ctk_theme["CTkLabel"]["text_color"] = ["#1e3a5f", "#dce4ee"]
    _ctk_theme["CTkFrame"]["fg_color"] = ["#ffffff", "#242424"]
    _ctk_theme["CTkTextbox"].update(
        fg_color=["#ffffff", "#1d1e1e"],
        border_color=["#cbd5e1", "#565b5e"],
        text_color=["#1e3a5f", "#dce4ee"],
    )


class ModernPlatingApp(ctk.CTk if CTK_AVAILABLE else tk.Tk):
    def __init__(self):
        if not CTK_AVAILABLE:
            raise RuntimeError(
                "无法启动 ModernPlatingApp: 缺少 customtkinter 依赖。\n"
                "请在终端运行: pip install customtkinter 或激活项目专用环境: conda activate ship_gui"
            )
        super().__init__()

        self.title("船舶工程计算工具箱")
        self.geometry("1240x860")
        self.minsize(1020, 700)
        self.configure(fg_color=("#ffffff", "#1e1e1e"))

        # 0. 初始化船型工程参数管理器 (每次启动自动读取与恢复上次保存方案)
        self.profile_manager = ShipProfileManager()
        cur_profile = self.profile_manager.get_current_profile()

        # Application-level Menu workspaces are independent from the DNV
        # calculation navigation tree.
        self.workspace_registry: WorkspaceRegistry = create_default_workspace_registry()
        self.workspace_widgets = {}
        self.active_workspace_key = None

        # 初始化标准化模块注册表与中央数据总线 (DataBus)
        init_default_registry()
        self.data_bus = ShipDataBus(self)
        self.data_bus.set_global_params(cur_profile)

        # 全局船体参数变量 (由当前船型方案初始化)
        self.l_var = tk.DoubleVar(value=cur_profile.get("L", 200.0))
        self.k_var = tk.DoubleVar(value=cur_profile.get("k", 1.0))

        self.current_page_key = None
        self._is_navigating = False  # 导航重入守卫 (防止选中事件自激)
        self._sigint_close_requested = False

        self._setup_treeview_styles()
        # 精简版仅保留 DNV 单一模块体系，移除顶部原生菜单栏
        self._build_top_bar()
        self._build_main_layout()
        self._build_sidebar()
        self._build_pages()
        self._build_status_bar()

        # 默认选中第一页（内部会自动完成按需实例化、恢复历史输入与同步当前船型参数）
        self.profile_menu.configure(values=self.profile_manager.get_profile_names())
        self.profile_menu.set(cur_profile.get("name", self.profile_manager.current_profile_name))
        self.show_workspace("rules_dnv")
        self._update_top_ship_dims()
        self.show_page("plating")

        # 监听全局参数修改，联动未保存状态指示
        self.l_var.trace_add("write", lambda *_: self._set_modified_state(True))
        self.k_var.trace_add("write", lambda *_: self._set_modified_state(True))

        # 快捷键支持 (智能识别输入焦点，避免劫持搜索框或子模块输入框)
        self.bind("<Return>", self._on_window_return)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # 确保窗口主动弹出至系统前台，平滑且无频闪
        self.after(100, self._bring_to_front)

    def _on_window_return(self, event=None):
        """窗口全局回车事件拦截：防止误劫持搜索框或子模块输入框"""
        focused = self.focus_get()
        # 焦点在搜索框时交由搜索框专用回车事件处理
        if hasattr(self, 'search_entry') and focused == self.search_entry:
            return
        # 焦点在子模块内部输入框时尊重子模块，不触发全局重新计算
        if isinstance(focused, (ttk.Entry, tk.Entry, tk.Text)):
            return
        self.calculate()

    def _bring_to_front(self):
        """平滑将窗口置顶并获得焦点，避免强制切换系统级 Topmost 状态引起二次频闪"""
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _on_close(self):
        """先通知已加载模块停止后台任务，再销毁主窗口并退出事件循环。"""
        for meta in ModuleRegistry.get_all().values():
            if meta.attr_name not in self.__dict__:
                continue
            module = self.__dict__.get(meta.attr_name)
            shutdown = getattr(module, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception as err:
                    print(f"[关闭提示] 停止模块 {meta.key} 后台任务失败: {err}")
        for widget in getattr(self, "workspace_widgets", {}).values():
            close_fn = getattr(widget, "close", None) or getattr(widget, "shutdown", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass
        try:
            self.quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def _poll_sigint_close(self):
        """在 Tk 主事件循环中处理 Ctrl+C 请求，避免 KeyboardInterrupt 被回调包装器吞掉。"""
        if self._sigint_close_requested:
            self._on_close()
            return
        try:
            if self.winfo_exists():
                self.after(100, self._poll_sigint_close)
        except tk.TclError:
            pass

    # ========================================================================
    # 全局样式与深色/浅色主题自适应 (Theme Integration)
    # ========================================================================
    def _setup_treeview_styles(self):
        self.style = ttk.Style(self)
        self._update_ttk_styles(ctk.get_appearance_mode())

    def _update_ttk_styles(self, mode: str):
        is_dark = "dark" in mode.lower()
        palette = THEME_PALETTES["dark" if is_dark else "light"]

        bg_col = palette["bg_col"]
        card_bg = palette["card_bg"]
        fg_col = palette["fg_col"]
        entry_bg = palette["entry_bg"]
        border_col = palette["border_col"]
        readonly_bg = palette["readonly_bg"]
        combobox_bg = palette["combobox_bg"]
        combobox_fg = palette["combobox_fg"]
        check_ind_bg = palette["check_ind_bg"]
        primary_col = palette["primary"]
        btn_active = palette["btn_active"]
        tree_bg = palette["tree_bg"]
        tree_select_bg = palette["tree_select_bg"]
        tree_select_fg = palette["tree_select_fg"]

        self.style.theme_use("clam")

        # 1. 深度配置 ttk 全局组件，使嵌入的“肘板设计与校核”等原生组件完全融入当前主题
        self.style.configure("TFrame", background=bg_col)
        self.style.configure("TLabelframe", background=card_bg, bordercolor=border_col, lightcolor=card_bg, darkcolor=card_bg)
        self.style.configure(
            "TLabelframe.Label",
            background=card_bg,
            foreground=primary_col,
            font=("Microsoft YaHei UI", 11, "bold")
        )
        self.style.configure("TLabel", background=card_bg, foreground=fg_col, font=("Microsoft YaHei UI", 10))

        # Checkbutton 配置与状态映射
        self.style.configure(
            "TCheckbutton",
            background=card_bg,
            foreground=fg_col,
            font=("Microsoft YaHei UI", 10),
            indicatorbackground=check_ind_bg,
            indicatorforeground=primary_col
        )
        self.style.map(
            "TCheckbutton",
            background=[("active", card_bg), ("!disabled", card_bg)],
            foreground=[("active", fg_col), ("!disabled", fg_col)],
            indicatorbackground=[("selected", "#1f538d"), ("!selected", check_ind_bg)],
            indicatorforeground=[("selected", "#ffffff")]
        )

        # Entry 配置与只读状态映射
        self.style.configure(
            "TEntry",
            fieldbackground=entry_bg,
            foreground=fg_col,
            insertcolor=fg_col,
            bordercolor=border_col,
            font=("Microsoft YaHei UI", 10),
            padding=5
        )
        self.style.map(
            "TEntry",
            fieldbackground=[("readonly", readonly_bg), ("disabled", bg_col), ("!disabled", entry_bg)],
            foreground=[("readonly", fg_col), ("disabled", "#64748b"), ("!disabled", fg_col)],
            bordercolor=[("focus", "#1f538d"), ("!focus", border_col)]
        )

        # Combobox 配置与只读状态映射
        self.style.configure(
            "TCombobox",
            fieldbackground=combobox_bg,
            background=combobox_bg,
            foreground=combobox_fg,
            arrowcolor=fg_col,
            bordercolor=border_col,
            lightcolor=card_bg,
            darkcolor=card_bg,
            font=("Microsoft YaHei UI", 10),
            padding=5
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", combobox_bg), ("disabled", bg_col), ("!disabled", combobox_bg)],
            foreground=[("readonly", combobox_fg), ("disabled", "#64748b"), ("!disabled", combobox_fg)],
            background=[("readonly", card_bg), ("!disabled", card_bg)],
            bordercolor=[("focus", "#1f538d"), ("!focus", border_col)],
            arrowcolor=[("readonly", fg_col), ("!disabled", fg_col)]
        )

        # 配置 Combobox 弹出下拉选项菜单的颜色
        self.option_add("*TCombobox*Listbox.background", card_bg)
        self.option_add("*TCombobox*Listbox.foreground", fg_col)
        self.option_add("*TCombobox*Listbox.selectBackground", "#1f538d")
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        # 按钮样式
        self.style.configure("TButton", background="#1f538d", foreground="#ffffff", font=("Microsoft YaHei UI", 10), padding=5)
        self.style.map("TButton", background=[("active", btn_active)])

        # 2. 导航树样式 (Nav.Treeview 支持层级折叠展开)
        self.style.layout("Nav.Treeview", [('Treeview.treearea', {'sticky': 'nswe'})])
        self.style.configure(
            "Nav.Treeview",
            background=tree_bg,
            foreground=fg_col,
            fieldbackground=tree_bg,
            rowheight=36,
            font=("Microsoft YaHei UI", 11),
            borderwidth=0,
            highlightthickness=0,
            indent=20,
        )
        self.style.map(
            "Nav.Treeview",
            background=[("selected", tree_select_bg)],
            foreground=[("selected", tree_select_fg)]
        )

        # 3. 通用数据表格样式 (解决晃荡载荷与车轮载荷等表格在深色模式下的自适应换肤)
        for tv_name in ("Treeview", "Custom.Treeview"):
            self.style.configure(
                tv_name,
                background=tree_bg,
                foreground=fg_col,
                fieldbackground=tree_bg,
                bordercolor=border_col,
                lightcolor=tree_bg,
                darkcolor=tree_bg,
                borderwidth=0,
                rowheight=32,
                font=("Microsoft YaHei UI", 11),
            )
            self.style.map(
                tv_name,
                background=[("selected", tree_select_bg)],
                foreground=[("selected", tree_select_fg)]
            )
            self.style.configure(
                f"{tv_name}.Heading",
                background=entry_bg,
                foreground=fg_col,
                bordercolor=border_col,
                lightcolor=entry_bg,
                darkcolor=entry_bg,
                font=("Microsoft YaHei UI", 11, "bold"),
                relief="flat",
                padding=6,
            )
            self.style.map(
                f"{tv_name}.Heading",
                background=[("active", btn_active), ("pressed", primary_col)],
                foreground=[("active", "#ffffff")]
            )

        # 4. TNotebook 选项卡与内页背景样式
        self.style.configure("TNotebook", background=bg_col, borderwidth=0, tabmargins=[2, 4, 2, 0])
        self.style.configure(
            "TNotebook.Tab",
            background=card_bg,
            foreground=fg_col,
            padding=[14, 6],
            font=("Microsoft YaHei UI", 10, "bold"),
            borderwidth=1,
            bordercolor=border_col,
            lightcolor=card_bg,
            darkcolor=card_bg
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", primary_col if is_dark else "#0284c7"), ("active", btn_active if is_dark else "#e0f2fe")],
            foreground=[("selected", "#ffffff"), ("active", "#ffffff" if is_dark else fg_col)],
            bordercolor=[("selected", primary_col if is_dark else "#0284c7"), ("!selected", border_col)]
        )

    # ========================================================================
    # 应用级菜单与工作区切换 (top-level workspaces)
    # ========================================================================
    def _build_menu_bar(self):
        """精简版单一规范模式：已精简为单一 DNV 规范模块，不再创建和附加原生顶部菜单栏。"""
        pass

    def _workspace_global_params(self) -> dict:
        params = self.profile_manager.get_current_profile().copy()
        params["L"] = float(self.l_var.get())
        params["k"] = float(self.k_var.get())
        return params

    def _ensure_workspace_instantiated(self, workspace_key: str):
        if workspace_key in self.workspace_widgets:
            return self.workspace_widgets[workspace_key]
        spec = self.workspace_registry.get(workspace_key)
        if spec is None:
            return None
        if spec.existing_widget_attr:
            return getattr(self, spec.existing_widget_attr, None)

        if spec.module_path and spec.class_name:
            module = importlib.import_module(spec.module_path)
            widget_class = getattr(module, spec.class_name)
            widget = widget_class(
                self.workspace_host,
                status_callback=lambda message: self._update_status_bar(message),
            )
        else:
            widget = ctk.CTkFrame(self.workspace_host, corner_radius=10, fg_color=("#f8fafc", "#242424"))
            widget.grid_columnconfigure(0, weight=1)
            widget.grid_rowconfigure(0, weight=1)
            card = ctk.CTkFrame(widget, corner_radius=12)
            card.grid(row=0, column=0, padx=48, pady=48, sticky="nsew")
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card,
                text=spec.title,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=24, weight="bold"),
            ).grid(row=0, column=0, padx=28, pady=(32, 10))
            ctk.CTkLabel(
                card,
                text=spec.placeholder_text or "该工作区尚未接入计算模块。",
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=15),
                text_color=("gray40", "gray70"),
                wraplength=720,
            ).grid(row=1, column=0, padx=28, pady=(0, 32))

        self.workspace_widgets[workspace_key] = widget
        if spec.app_attr:
            setattr(self, spec.app_attr, widget)
        if spec.persistence_key and hasattr(widget, "import_inputs"):
            saved = self.virtual_inputs_cache.get(spec.persistence_key)
            if isinstance(saved, dict):
                widget.import_inputs(saved)
        if hasattr(widget, "sync_global_params"):
            self.data_bus.sync_module(widget, spec.persistence_key or workspace_key, self._workspace_global_params())
        return widget

    def show_workspace(self, workspace_key: str):
        """Switch the main view while retaining the shared ship profile shell."""
        spec = self.workspace_registry.get(workspace_key)
        widget = self._ensure_workspace_instantiated(workspace_key)
        if spec is None or widget is None:
            return
        previous = self.workspace_widgets.get(self.active_workspace_key)
        if previous is not None and previous is not widget:
            previous.grid_remove()
        widget.grid(row=0, column=0, sticky="nsew")
        widget.lift()
        self.active_workspace_key = workspace_key
        self._set_modified_state(getattr(self, "_is_modified", False))
        self._update_top_ship_dims()
        self._update_status_bar(f"工作区: {spec.title}")
        self._update_rule_society(workspace_key)

    # ========================================================================
    # 顶部全局参数面板 (Global Top Bar)
    # ========================================================================
    def _build_top_bar(self):
        self.top_frame = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748")
        )
        self.top_frame.pack(fill=tk.X, padx=12, pady=(10, 6))

        # 顶栏行 0：标题与船型方案快速选择与管理栏
        header_row = ctk.CTkFrame(self.top_frame, fg_color="transparent")
        header_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(10, 5))
        self.top_frame.columnconfigure(0, weight=1)
        header_row.columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_row, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w")

        self.title_label = ctk.CTkLabel(
            title_box,
            text="船舶工程计算工具箱",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold")
        )
        self.title_label.pack(side=tk.LEFT)

        # 船型方案管理组件框
        profile_box = ctk.CTkFrame(header_row, fg_color="transparent")
        profile_box.grid(row=0, column=1, sticky="e")

        lbl_prof = ctk.CTkLabel(
            profile_box,
            text="当前船型工程:",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            text_color=("#1f538d", "#60a5fa")
        )
        lbl_prof.pack(side=tk.LEFT, padx=(0, 4))

        self.profile_menu = ctk.CTkOptionMenu(
            profile_box,
            values=self.profile_manager.get_profile_names(),
            command=self._on_profile_selected,
            width=200,
            height=32,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        self.profile_menu.set(self.profile_manager.current_profile_name)
        self.profile_menu.pack(side=tk.LEFT, padx=(0, 6))

        btn_new_prof = ctk.CTkButton(
            profile_box,
            text="+ 新建船型",
            width=90,
            height=32,
            command=self._open_new_profile_dialog,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        btn_new_prof.pack(side=tk.LEFT, padx=(0, 4))

        btn_save_prof = ctk.CTkButton(
            profile_box,
            text="保存参数",
            width=80,
            height=32,
            fg_color=("#2e7d32", "#1b5e20"),
            hover_color=("#1b5e20", "#2e7d32"),
            command=self._save_current_profile,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        btn_save_prof.pack(side=tk.LEFT, padx=(0, 4))

        btn_manage_prof = ctk.CTkButton(
            profile_box,
            text="详细管理...",
            width=90,
            height=32,
            fg_color=("#f1f5f9", "#334155"),
            hover_color=("#e2e8f0", "#475569"),
            text_color=("#334155", "#e2e8f0"),
            command=self._open_manage_profile_dialog,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        btn_manage_prof.pack(side=tk.LEFT)

        # 顶栏行 1：独立一行展示全部核心船型参数（规范船长 L、材料系数 k、型宽 B、型深 D 等）与主题切换
        dims_row = ctk.CTkFrame(self.top_frame, fg_color="transparent")
        dims_row.grid(row=1, column=0, sticky="ew", padx=16, pady=(3, 10))
        dims_row.columnconfigure(0, weight=1)

        # 核心船型参数展示胶囊卡片
        dims_card = ctk.CTkFrame(
            dims_row,
            corner_radius=8,
            fg_color=("#ffffff", "#1e293b"),
            border_width=1,
            border_color=("#e2e8f0", "#334155")
        )
        dims_card.grid(row=0, column=0, sticky="ew", padx=(0, 12))

        self.lbl_ship_dims = ctk.CTkLabel(
            dims_card,
            text="",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            text_color=("#0f172a", "#f8fafc"),
            anchor="w",
            justify="left"
        )
        self.lbl_ship_dims.pack(side=tk.LEFT, padx=12, pady=6)

        # 点击参数栏也可快速打开参数修改弹窗
        dims_card.bind("<Button-1>", lambda e: self._open_manage_profile_dialog())
        self.lbl_ship_dims.bind("<Button-1>", lambda e: self._open_manage_profile_dialog())

        # 主题切换
        theme_box = ctk.CTkFrame(dims_row, fg_color="transparent")
        theme_box.grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(
            theme_box,
            text="主题:",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray40", "gray60")
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.theme_menu = ctk.CTkOptionMenu(
            theme_box,
            values=["System", "Dark", "Light"],
            command=self._change_appearance_mode,
            width=95,
            height=32,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12)
        )
        self.theme_menu.pack(side=tk.LEFT)

    def _set_modified_state(self, is_mod: bool):
        self._is_modified = is_mod
        pname = self.profile_manager.current_profile_name
        if hasattr(self, "title_label"):
            spec = self.workspace_registry.get(self.active_workspace_key) if self.active_workspace_key else None
            workspace_title = spec.title if spec else ""
            title = f"船舶工程计算工具箱 — {workspace_title}" if workspace_title else "船舶工程计算工具箱"
            self.title_label.configure(text=f"{title}{' (已修改*)' if is_mod else ''}")
        if hasattr(self, "profile_menu"):
            if is_mod:
                self.profile_menu.set(f"{pname} *")
            else:
                self.profile_menu.set(pname)

    def _update_top_ship_dims(self):
        if not hasattr(self, "lbl_ship_dims"):
            return
        cur_p = self.profile_manager.get_current_profile()
        l_val = safe_float(cur_p.get("L"), 200.0)
        k_val = safe_float(cur_p.get("k"), 1.0)
        b_val = safe_float(cur_p.get("B"), 32.2)
        d_val = safe_float(cur_p.get("D"), 18.0)
        tsc_val = safe_float(cur_p.get("T_sc"), 11.5)
        cb_val = safe_float(cur_p.get("Cb"), 0.8)
        v_val = safe_float(cur_p.get("V"), 14.5)

        k_desc = ""
        if abs(k_val - 1.0) < 1e-4:
            k_desc = " (NV-NS)"
        elif abs(k_val - 0.78) < 1e-4:
            k_desc = " (NV-32)"
        elif abs(k_val - 0.72) < 1e-4:
            k_desc = " (NV-36)"
        elif abs(k_val - 0.68) < 1e-4:
            k_desc = " (NV-40)"

        common_dims = (
            f"船长 L = {l_val:g} m   |   "
            f"型宽 B = {b_val:g} m   |   "
            f"型深 D = {d_val:g} m   |   "
            f"设计吃水 T_sc = {tsc_val:g} m   |   "
            f"方形系数 Cb = {cb_val:g}   |   "
            f"设计航速 V = {v_val:g} kn"
        )
        if self.active_workspace_key == "rules_dnv":
            dims_text = f"{common_dims}   |   DNV 材料系数 k = {k_val:g}{k_desc}"
        else:
            dims_text = common_dims
        self.lbl_ship_dims.configure(text=dims_text)

    def _change_appearance_mode(self, mode: str):
        ctk.set_appearance_mode(mode)
        self._update_ttk_styles(mode)
        for widget in self.workspace_widgets.values():
            if hasattr(widget, "update_theme"):
                try:
                    widget.update_theme(mode)
                except Exception as e:
                    print(f"Error updating theme for workspace widget: {e}")

    # ========================================================================
    # 船型工程方案联动与持久化调度
    # ========================================================================
    def _on_profile_selected(self, profile_name: str):
        """当用户在顶部下拉列表中选择船型工程方案时触发"""
        self.profile_manager.set_current_profile(profile_name)
        p = self.profile_manager.get_current_profile()
        self._apply_profile(p)

    

    def _sync_single_page(self, page_key: str, p: dict):
        """仅对当前指定的单个已渲染模块通过标准化数据总线同步船型参数并执行计算"""
        meta = ModuleRegistry.get_by_child_key(page_key) or ModuleRegistry.get(page_key)
        if meta and meta.attr_name in self.__dict__:
            page_widget = getattr(self, meta.attr_name, None)
            if page_widget is not None:
                self.data_bus.sync_module(page_widget, page_key, p)
            if meta.is_compound:
                for ck in meta.child_keys:
                    self.dirty_pages.discard(ck)
            else:
                self.dirty_pages.discard(page_key)
        else:
            self.dirty_pages.discard(page_key)

    def calculate(self):
        """点击【重新计算】或按回车时：标记所有已加载页面为 dirty，仅立即重算当前正在看的这一页！"""
        if self.active_workspace_key != "rules_dnv":
            workspace = self.workspace_widgets.get(self.active_workspace_key)
            if workspace is not None and hasattr(workspace, "calculate"):
                try:
                    workspace.calculate()
                    self._update_status_bar("当前工作区重新计算完成")
                except Exception as exc:
                    messagebox.showerror("计算异常", f"重新计算时发生错误: {exc}")
            return

        try:
            L2 = self.l_var.get()
            k = self.k_var.get()
        except (ValueError, tk.TclError):
            messagebox.showerror("输入错误", "请输入有效的数值！(主尺度或材料系数不能包含非法字符或为空)")
            return

        if L2 <= 0:
            messagebox.showerror("参数错误", "规范船长 L 必须大于 0！")
            return
        if k <= 0:
            messagebox.showerror("参数错误", "材料系数 k 必须大于 0！")
            return

        try:
            # 1. 将所有已渲染的页面打上“待重算”脏标记
            self.dirty_pages.update(self.pages.keys())

            # 2. 仅立即同步并计算当前正在显示的页面（耗时 <10ms，彻底告别卡顿）
            if self.current_page_key:
                cur_p = self.profile_manager.get_current_profile().copy()
                cur_p["L"] = L2
                cur_p["k"] = k
                self.data_bus.set_global_params(cur_p)
                self._sync_single_page(self.current_page_key, cur_p)

            # 3. 联动状态栏与未保存指示
            self._set_modified_state(True)
            self._update_status_bar(f"重新计算完成 (L={L2:g}m, k={k:g})")

        except Exception as e:
            messagebox.showerror("计算异常", f"重新计算时发生错误: {e}")

    def _apply_profile(self, p: dict):
        """切换船型方案时：更新内存缓存，并仅对当前显示的页面立即应用"""
        try:
            new_l = float(p.get("L", 200.0))
            new_k = float(p.get("k", 1.0))
            self.l_var.set(new_l)
            self.k_var.set(new_k)

            # 同步更新中央数据总线持有的全局船型参数
            self.data_bus.set_global_params(p)

            self.profile_menu.configure(values=self.profile_manager.get_profile_names())
            self.profile_menu.set(p.get("name", self.profile_manager.current_profile_name))
            self._set_modified_state(False)
            self._update_top_ship_dims()

            # 1. 更新内存字典缓存，供尚未点开的虚拟页面后续读取
            sub_inputs = p.get("submodule_inputs", {})
            self.virtual_inputs_cache = sub_inputs.copy() if isinstance(sub_inputs, dict) else {}

            # 2. 对【已经真正实例化过】的页面恢复历史输入，并打上 dirty 标记
            if self.virtual_inputs_cache:
                self._restore_all_inputs(self.virtual_inputs_cache)
            self.dirty_pages.update(self.pages.keys())

            # 3. Refresh the visible workspace with the shared ship profile.
            if self.active_workspace_key == "rules_abs":
                spec = self.workspace_registry.get(self.active_workspace_key)
                workspace = self.workspace_widgets.get(self.active_workspace_key)
                if workspace is not None:
                    self.data_bus.sync_module(workspace, spec.persistence_key or spec.key, p)
            elif self.active_workspace_key == "rules_dnv" and self.current_page_key:
                self._sync_single_page(self.current_page_key, p)
            else:
                spec = self.workspace_registry.get(self.active_workspace_key)
                workspace = self.workspace_widgets.get(self.active_workspace_key)
                if spec is not None and workspace is not None and hasattr(workspace, "sync_global_params"):
                    self.data_bus.sync_module(workspace, spec.persistence_key or spec.key, p)

            self._update_status_bar(f"已切换船型方案: {p.get('name')}")
        except Exception as e:
            print(f"[错误] 应用船型参数失败: {e}")

    def _collect_all_inputs(self) -> dict:
        """合并未渲染页面的内存数据与已渲染页面的最新 UI 输入"""
        # 1. 先拿到所有未点开页面的原始存档数据（绝不丢失未渲染模块的数据）
        data = self.virtual_inputs_cache.copy() if hasattr(self, "virtual_inputs_cache") else {}

        # 2. 仅遍历当前【真正已经实例化】的模块，提取它们在界面上被修改过的最新值
        # 注意：使用 meta.attr_name in self.__dict__，绝不使用 hasattr() 避免触发 __getattr__ 意外强制实例化！
        processed_attrs = set()
        for key, meta in ModuleRegistry.get_all().items():
            if meta.attr_name in processed_attrs:
                continue
            if meta.attr_name in self.__dict__:
                mod = getattr(self, meta.attr_name, None)
                if mod is not None and hasattr(mod, "export_inputs"):
                    data[key] = mod.export_inputs()
                    processed_attrs.add(meta.attr_name)

        # Workspace pages (e.g. ABS) are persisted separately from DNV's
        # internal calculation-page registry while retaining stable profile keys.
        for spec in self.workspace_registry.workspaces():
            if not spec.persistence_key or spec.key not in self.workspace_widgets:
                continue
            widget = self.workspace_widgets[spec.key]
            if hasattr(widget, "export_inputs"):
                data[spec.persistence_key] = widget.export_inputs()

        # 更新内存缓存
        self.virtual_inputs_cache = data.copy()
        return data

    def _restore_all_inputs(self, submodule_inputs: dict):
        """将保存的全部详细输入项恢复至已渲染界面控件，并自动刷新计算结果"""
        if not isinstance(submodule_inputs, dict):
            return

        processed_attrs = set()
        for key, meta in ModuleRegistry.get_all().items():
            if meta.attr_name in processed_attrs:
                continue
            # 仅恢复【真正已实例化】的模块，未实例化的模块等点开时从 virtual_inputs_cache 自动恢复
            if meta.attr_name in self.__dict__:
                mod = getattr(self, meta.attr_name, None)
                if mod is not None and hasattr(mod, "import_inputs"):
                    try:
                        target_data = submodule_inputs.get(key, submodule_inputs) if key == "min_thickness_cal" else submodule_inputs.get(key)
                        if target_data is not None:
                            mod.import_inputs(target_data)
                    except Exception as e:
                        print(f"[警告] 恢复模块 {key} 输入失败: {e}")
                    processed_attrs.add(meta.attr_name)

        for spec in self.workspace_registry.workspaces():
            if not spec.persistence_key or spec.key not in self.workspace_widgets:
                continue
            payload = submodule_inputs.get(spec.persistence_key)
            widget = self.workspace_widgets[spec.key]
            if payload is not None and hasattr(widget, "import_inputs"):
                try:
                    widget.import_inputs(payload)
                except Exception as exc:
                    print(f"[警告] 恢复工作区 {spec.key} 输入失败: {exc}")

    def _save_current_profile(self):
        """将主界面及所有专业子模块当前修改后的全部输入项完整保存回当前方案 JSON 中"""
        try:
            cur_p = self.profile_manager.get_current_profile().copy()
            cur_p["L"] = float(self.l_var.get())
            cur_p["k"] = float(self.k_var.get())
            cur_p["submodule_inputs"] = self._collect_all_inputs()
            if self.profile_manager.add_or_update_profile(cur_p):
                self._set_modified_state(False)
                self._update_status_bar(f"方案【{cur_p['name']}】保存成功")
                messagebox.showinfo("成功", f"当前船型方案【{cur_p['name']}】已成功保存！")
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def _open_new_profile_dialog(self):
        """打开新建船型参数弹窗"""
        draft = self.profile_manager.get_current_profile().copy()
        draft["name"] = f"新船型方案_{len(self.profile_manager.profiles) + 1}"
        draft["description"] = "新建船舶工程计算方案"
        try:
            draft["L"] = float(self.l_var.get())
            draft["k"] = float(self.k_var.get())
            draft["submodule_inputs"] = self._collect_all_inputs()
        except Exception:
            pass

        ShipProfileEditDialog(
            self,
            manager=self.profile_manager,
            initial_profile=draft,
            on_applied=self._apply_profile
        )

    def _open_manage_profile_dialog(self):
        """打开船型详细参数与方案管理弹窗"""
        cur = self.profile_manager.get_current_profile().copy()
        cur["submodule_inputs"] = self._collect_all_inputs()
        ShipProfileEditDialog(
            self,
            manager=self.profile_manager,
            initial_profile=cur,
            on_applied=self._apply_profile,
            allow_delete=True,
        )

    # ========================================================================
    # 主体布局容器
    # ========================================================================
    def _build_main_layout(self):
        self.workspace_host = ctk.CTkFrame(self, fg_color="transparent")
        self.workspace_host.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
        self.workspace_host.grid_rowconfigure(0, weight=1)
        self.workspace_host.grid_columnconfigure(0, weight=1)

        self.main_container = ctk.CTkFrame(self.workspace_host, fg_color="transparent")
        self.main_container.grid(row=0, column=0, sticky="nsew")
        self.workspace_widgets["rules_dnv"] = self.main_container
        self.main_container.columnconfigure(0, weight=0, minsize=320)
        self.main_container.columnconfigure(1, weight=0)
        self.main_container.columnconfigure(2, weight=1)
        self.main_container.rowconfigure(0, weight=1)

    # ========================================================================
    # 左侧现代化导航侧边栏 (支持真正的多层级折叠/展开树结构)
    # ========================================================================
    def _build_sidebar(self):
        self.sidebar_card = ctk.CTkFrame(
            self.main_container,
            width=320,
            corner_radius=10,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#2d3748")
        )
        self.sidebar_card.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.sidebar_card.grid_propagate(False)
        self.sidebar_card.columnconfigure(0, weight=1)
        self.sidebar_card.rowconfigure(2, weight=1)

        # 顶栏：标题 + 一键展开/折叠按钮
        header_frame = ctk.CTkFrame(self.sidebar_card, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        header_frame.columnconfigure(0, weight=1)

        lbl_title = ctk.CTkLabel(
            header_frame,
            text="导航目录",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold")
        )
        lbl_title.grid(row=0, column=0, sticky="w")

        btn_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        btn_box.grid(row=0, column=1, sticky="e")

        btn_expand = ctk.CTkButton(
            btn_box,
            text="全部展开",
            width=75,
            height=30,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            command=self.expand_all_nav
        )
        btn_expand.pack(side=tk.LEFT, padx=(0, 4))

        btn_collapse = ctk.CTkButton(
            btn_box,
            text="全部折叠",
            width=75,
            height=30,
            fg_color=("#f1f5f9", "#334155"),
            hover_color=("#e2e8f0", "#475569"),
            text_color=("#334155", "#e2e8f0"),
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            command=self.collapse_all_nav
        )
        btn_collapse.pack(side=tk.LEFT)

        # 搜索过滤框 (Search & Filter)
        self.search_var = tk.StringVar()
        self.search_entry = ctk.CTkEntry(
            self.sidebar_card,
            textvariable=self.search_var,
            placeholder_text="🔍 快速搜索构件 / 规范...",
            height=32,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=13)
        )
        self.search_entry.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))
        self.search_var.trace_add("write", self._on_search_tree)
        self.search_entry.bind("<Return>", self._on_search_enter)

        # 导航树容器
        tree_container = ctk.CTkFrame(
            self.sidebar_card,
            corner_radius=8,
            fg_color=("#ffffff", "#21252b"),
            border_width=1,
            border_color=("#e2e8f0", "#334155")
        )
        tree_container.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))
        tree_container.columnconfigure(0, weight=1)
        tree_container.rowconfigure(0, weight=1)

        self.nav_tree = ttk.Treeview(
            tree_container,
            show="tree",
            style="Nav.Treeview",
            selectmode="browse"
        )

        sb_y = ctk.CTkScrollbar(tree_container, orientation="vertical", command=self.nav_tree.yview)
        sb_x = ctk.CTkScrollbar(tree_container, orientation="horizontal", command=self.nav_tree.xview)
        self.nav_tree.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)

        self.nav_tree.grid(row=0, column=0, sticky="nsew", padx=(4, 2), pady=(4, 2))
        sb_y.grid(row=0, column=1, sticky="ns", padx=(0, 2), pady=2)
        sb_x.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 2))

        self.nav_tree.bind("<Shift-MouseWheel>", lambda e: self.nav_tree.xview_scroll(int(-1 * (e.delta / 120)), "units"))
        self.nav_tree.column("#0", width=380, minwidth=260, stretch=True)

        self._populate_nav_tree()
        self.nav_tree.bind("<<TreeviewSelect>>", self.on_nav_tree_select)
        # 在 Treeview 类绑定之前拦截父节点点击，避免默认 selection 先触发页面跳转。
        self.nav_tree.bind("<Button-1>", self._on_nav_tree_click)

        # 可拖拽分割条 (Draggable Splitter)
        self.splitter = CTkSplitter(
            self.main_container,
            target_widget=self.sidebar_card,
            min_width=250,
            max_width=600
        )
        self.splitter.grid(row=0, column=1, sticky="ns", padx=(4, 6), pady=0)

    def _populate_nav_tree(self):
        """由中央注册表 ModuleRegistry 自动构建导航目录树（一处注册，全局生效）"""
        ModuleRegistry.populate_treeview(self.nav_tree, self)

    def expand_all_nav(self):
        def _expand(item):
            self.nav_tree.item(item, open=True)
            for child in self.nav_tree.get_children(item):
                _expand(child)
        for root in self.nav_tree.get_children(""):
            _expand(root)

    def collapse_all_nav(self):
        def _collapse(item):
            self.nav_tree.item(item, open=False)
            for child in self.nav_tree.get_children(item):
                _collapse(child)
        for root in self.nav_tree.get_children(""):
            _collapse(root)

    def _on_search_tree(self, *args):
        query = self.search_var.get().strip().lower()
        if not query:
            return

        def _search_node(node):
            node_text = self.nav_tree.item(node, "text").lower()
            child_matches = False
            for child in self.nav_tree.get_children(node):
                if _search_node(child):
                    child_matches = True
            matched = (query in node_text) or child_matches
            if matched:
                self.nav_tree.item(node, open=True)
            return matched

        for root in self.nav_tree.get_children(""):
            _search_node(root)

        first_match = self._find_first_matching_leaf(query)
        if first_match:
            self.nav_tree.see(first_match)

    def _find_first_matching_leaf(self, query: str) -> Optional[str]:
        """按关键字搜索首个匹配的叶子功能节点"""
        def _match_subtree(node):
            node_text = self.nav_tree.item(node, "text").lower()
            children = self.nav_tree.get_children(node)
            if not children:
                if query in node_text:
                    return node
                return None
            for child in children:
                found = _match_subtree(child)
                if found:
                    return found
            return None

        for root in self.nav_tree.get_children(""):
            res = _match_subtree(root)
            if res:
                return res
        return None

    def _on_search_enter(self, event=None):
        query = self.search_var.get().strip().lower()
        if not query:
            return
        match_id = self._find_first_matching_leaf(query)
        if match_id:
            self._navigate_to_item(match_id)

    def _get_first_leaf_id(self, node_id: str) -> str:
        """递归获取指定节点下的第一个叶子功能节点 ID"""
        if not hasattr(self, 'nav_tree') or not self.nav_tree.exists(node_id):
            return node_id
        children = self.nav_tree.get_children(node_id)
        if not children:
            return node_id
        return self._get_first_leaf_id(children[0])

    def _expand_ancestors(self, node_id: str):
        """确保目标节点的所有父级祖先节点全部处于展开状态，保证节点可见"""
        if not hasattr(self, 'nav_tree') or not self.nav_tree.exists(node_id):
            return
        parent = self.nav_tree.parent(node_id)
        while parent:
            self.nav_tree.item(parent, open=True)
            parent = self.nav_tree.parent(parent)

    def _navigate_to_item(self, node_id: str, from_click: bool = False):
        """
        统一导航跳转中枢：
        1. 若目标是分类父节点，自动展开该分支并智能路由到其首个叶子功能页面
        2. 若目标是叶子节点，确保祖先展开、树选中同步，并平滑切换右侧计算页面
        """
        if getattr(self, '_is_navigating', False):
            return
        if not hasattr(self, 'nav_tree') or not self.nav_tree.exists(node_id):
            return

        has_children = bool(self.nav_tree.get_children(node_id))
        if has_children:
            # 展开该父节点
            self.nav_tree.item(node_id, open=True)
            # 解析首个功能叶子节点
            target_leaf = self._get_first_leaf_id(node_id)
        else:
            target_leaf = node_id

        self._is_navigating = True
        try:
            # 展开并确保叶子节点可见与高亮
            self._expand_ancestors(target_leaf)
            # 【关键】仅当选中项确实发生变化时才调用 selection_set：
            # Tk 的 Treeview 即使选中项未变化也会派发 <<TreeviewSelect>>，
            # 而无条件调用会导致「导航 -> 选中事件 -> 导航」自激死循环，界面卡死。
            if self.nav_tree.selection() != (target_leaf,):
                self.nav_tree.selection_set(target_leaf)
            self.nav_tree.see(target_leaf)
            # 切换展示页面
            self.show_page(target_leaf)
        finally:
            self._is_navigating = False

    def on_nav_tree_select(self, event=None):
        """Treeview 选中项变更监听 (处理键盘上下键切换等)"""
        if getattr(self, '_is_navigating', False):
            return
        selection = self.nav_tree.selection()
        if not selection:
            return
        node_id = selection[0]
        # 分类节点只负责展开/折叠，不对应右侧计算页面。
        if self.nav_tree.get_children(node_id):
            return
        self._navigate_to_item(node_id)

    def _on_nav_tree_click(self, event):
        """
        父节点点击只切换展开状态，并阻止 Tk 的默认选中行为。
        功能叶子节点则交给 Treeview 默认选择事件统一导航，避免按下/释放事件重复导航。
        """
        row_id = self.nav_tree.identify_row(event.y)
        if not row_id:
            return

        if self.nav_tree.get_children(row_id):
            is_open = bool(self.nav_tree.item(row_id, "open"))
            self.nav_tree.item(row_id, open=not is_open)
            # 防止默认 Treeview 绑定选中父节点并产生 <<TreeviewSelect>>。
            return "break"

        # 非功能行（空白、滚动条边缘等）不应改变当前页面。
        if self.nav_tree.identify_region(event.x, event.y) != "tree":
            return "break"

    # ========================================================================
    # 切换展示页面
    # ========================================================================
    def _ensure_page_instantiated(self, page_key: str):
        """确保目标页面已被渲染：若尚未实例化，则立即动态创建并注入数据"""
        if page_key in self.pages:
            return self.pages[page_key]

        meta = ModuleRegistry.get_by_child_key(page_key) or ModuleRegistry.get(page_key)
        if meta is None:
            return None

        # 如果复合模块已经创建过主实例，直接建立子键映射并复用
        if meta.is_compound and meta.attr_name in self.__dict__:
            inst = getattr(self, meta.attr_name)
            for ck in meta.child_keys:
                self.pages[ck] = inst
            return inst

        # 动态获取模块类 (延迟按需导入类，消除冷启动耗时)
        try:
            mod_cls = meta.get_module_class()
        except Exception as e:
            print(f"[错误] 模块 {page_key} 类加载异常: {e}")
            messagebox.showerror("模块加载失败", f"无法加载计算模块 [{page_key}]:\n{e}")
            return None

        if mod_cls is None:
            print(f"[错误] 模块 {page_key} 对应类为 None")
            messagebox.showerror("模块加载失败", f"无法加载计算模块 [{page_key}]，未找到对应的视图组件或依赖缺失。")
            return None

        # 实例化组件 (优先支持注册表 factory 回调，消除硬编码特判)
        try:
            factory = getattr(meta, "factory", None)
            if callable(factory):
                inst = factory(self.content_container, self)
            elif meta.key == "min_thickness_cal":
                inst = mod_cls(
                    self.content_container,
                    l_val=self.l_var.get(),
                    k_val=self.k_var.get()
                )
            else:
                inst = mod_cls(self.content_container)
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("界面初始化失败", f"初始化计算模块 [{page_key}] 失败:\n{e}")
            return None

        setattr(self, meta.attr_name, inst)

        # 恢复历史存档输入
        if self.virtual_inputs_cache:
            if meta.key == "min_thickness_cal":
                target_data = self.virtual_inputs_cache.get("min_thickness_cal", self.virtual_inputs_cache)
                if hasattr(inst, "import_inputs"):
                    inst.import_inputs(target_data)
            elif meta.key in self.virtual_inputs_cache and hasattr(inst, "import_inputs"):
                try:
                    inst.import_inputs(self.virtual_inputs_cache[meta.key])
                except Exception as e:
                    print(f"[警告] 恢复模块 {meta.key} 输入失败: {e}")
            elif meta.is_compound:
                for ck in meta.child_keys:
                    if ck in self.virtual_inputs_cache and hasattr(inst, "import_inputs"):
                        inst.import_inputs(self.virtual_inputs_cache[ck])
                        break

        # 登记到页面缓存池
        if meta.is_compound:
            for ck in meta.child_keys:
                self.pages[ck] = inst
        else:
            self.pages[page_key] = inst

        # 确保新渲染的页面立即同步当前最新的全局船型主参数 (覆盖任何可能陈旧的缓存主尺度并保证可编辑)
        try:
            cur_p = self.profile_manager.get_current_profile().copy()
            cur_p["L"] = float(self.l_var.get())
            cur_p["k"] = float(self.k_var.get())
            self.data_bus.sync_module(inst, page_key, cur_p)
        except Exception as e:
            print(f"[警告] 页面 {page_key} 初始参数同步失败: {e}")

        return inst

    # ========================================================================
    # 切换展示页面 (虚拟按需加载 + Dirty Flag 延迟同步)
    # ========================================================================
    def show_page(self, page_key: str):
        # 1. 先按需获取目标页面实例（未渲染则自动实例化）
        page_widget = self._ensure_page_instantiated(page_key)
        if not page_widget:
            return

        # 2. 只有当【上一个页面的控件实例】与【目标页面控件实例】不同时，才隐藏上一个并显示新的
        old_widget = self.pages.get(self.current_page_key) if self.current_page_key else None
        if old_widget is not None and old_widget is not page_widget:
            old_widget.grid_remove()

        # 更新当前页面键名
        self.current_page_key = page_key

        if page_widget:
            if old_widget is not page_widget:
                page_widget.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
            page_widget.lift()

        # 3. 联动左侧导航树选中高亮状态
        if hasattr(self, 'nav_tree') and self.nav_tree.exists(page_key):
            if self.nav_tree.selection() != (page_key,):
                # 保存并恢复外层导航标志，避免把 _navigate_to_item 的守卫提前清掉
                prev_nav = getattr(self, "_is_navigating", False)
                self._is_navigating = True
                try:
                    self.nav_tree.selection_set(page_key)
                finally:
                    self._is_navigating = prev_nav
            self.nav_tree.see(page_key)

        # 4. 如果该页面标记了“参数已过期(dirty)”，此时才把最新船型参数同步给它并重算！
        if page_key in self.dirty_pages:
            cur_p = self.profile_manager.get_current_profile().copy()
            cur_p["L"] = float(self.l_var.get())
            cur_p["k"] = float(self.k_var.get())
            self._sync_single_page(page_key, cur_p)

        # 5. 联动复合模块内部的子页面 / 选项卡切换
        meta = ModuleRegistry.get_by_child_key(page_key) or ModuleRegistry.get(page_key)
        if meta and meta.select_child_func:
            meta.select_child_func(page_widget, page_key)

        # 6. 更新状态栏并给予即时功能切换反馈
        page_title = None
        if hasattr(self, 'nav_tree') and self.nav_tree.exists(page_key):
            page_title = self.nav_tree.item(page_key, "text").strip()
        elif meta:
            page_title = meta.title

        status_text = f"就绪: 【{page_title}】" if page_title else "状态: 系统就绪"
        self._update_status_bar(status_text)
        self._update_rule_society(self.active_workspace_key)

    def _update_rule_society(self, workspace_key: str):
        """Show the active top-level workspace rather than an internal page."""
        if not hasattr(self, "lbl_status_info"):
            return
        spec = self.workspace_registry.get(workspace_key) if workspace_key else None
        if spec and spec.society:
            text = f"规范: {spec.society}"
        elif spec:
            text = f"功能: {spec.title}"
        else:
            text = "功能: 船舶工程计算工具箱"
        self.lbl_status_info.configure(text=text)

    # ========================================================================
    # 页面构建调度 (全部模块化挂载)
    # ========================================================================
    def _build_pages(self):
        self.content_container = ctk.CTkFrame(self.main_container, corner_radius=10, fg_color=("#ffffff", "#242424"))
        self.content_container.grid(row=0, column=2, sticky="nsew", padx=0, pady=0)
        self.content_container.columnconfigure(0, weight=1)
        self.content_container.rowconfigure(0, weight=1)

        # 【虚拟化核心 1】已实例化的页面缓存池 (起初为空，点到谁才造谁)
        self.pages = {}
        # 【虚拟化核心 2】未实例化页面的内存数据池 (保存各模块输入与待同步的全局参数)
        cur_p = self.profile_manager.get_current_profile()
        sub_in = cur_p.get("submodule_inputs")
        self.virtual_inputs_cache = sub_in.copy() if isinstance(sub_in, dict) else {}
        self.dirty_pages = set()  # 记录哪些已渲染页面需要重新同步全局参数

    def _build_status_bar(self):
        """构建底部现代化状态指示栏"""
        self.status_bar = ctk.CTkFrame(self, height=26, corner_radius=0, fg_color=("#ffffff", "#181a1f"), border_width=1, border_color=("#e2e8f0", "#2d3748"))
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_bar.columnconfigure(0, weight=1)
        self.status_bar.columnconfigure(1, weight=1)
        self.status_bar.columnconfigure(2, weight=1)

        self.lbl_status_prof = ctk.CTkLabel(
            self.status_bar,
            text="方案: 初始化...",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray30", "gray70")
        )
        self.lbl_status_prof.grid(row=0, column=0, sticky="w", padx=16, pady=2)

        self.lbl_status_msg = ctk.CTkLabel(
            self.status_bar,
            text="状态: 系统就绪",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            text_color=("#1f538d", "#60a5fa")
        )
        self.lbl_status_msg.grid(row=0, column=1, padx=8, pady=2)

        self.lbl_status_info = ctk.CTkLabel(
            self.status_bar,
            text="规范: DNV-RU-SHIP Pt.3",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=12),
            text_color=("gray30", "gray70")
        )
        self.lbl_status_info.grid(row=0, column=2, sticky="e", padx=16, pady=2)

    def _update_status_bar(self, status_msg: Optional[str] = None):
        if not hasattr(self, "status_bar"):
            return
        cur_p = self.profile_manager.get_current_profile()
        pname = cur_p.get("name", self.profile_manager.current_profile_name)
        if self.active_workspace_key == "rules_dnv":
            k_val = self.k_var.get()
            reh = 390 if k_val <= 0.69 else (355 if k_val <= 0.75 else (315 if k_val <= 0.85 else 235))
            profile_text = f"当前方案: {pname} (DNV k={k_val:g}, ReH={reh}MPa)"
        else:
            profile_text = f"当前方案: {pname}"
        self.lbl_status_prof.configure(text=profile_text)
        if status_msg:
            self.lbl_status_msg.configure(text=status_msg)
        else:
            self.lbl_status_msg.configure(text="状态: 系统就绪")

    # ========================================================================
    # 标准数据接口与跨模块依赖按需解析
    # ========================================================================
    def ensure_module_instance(self, module_key_or_attr: str):
        """
        根据模块键名或属性名确保模块已实例化。
        解决下游模块跨板块提取上游压力结果时的延迟加载依赖！
        """
        meta = ModuleRegistry.get_by_attr(module_key_or_attr)
        page_key = meta.key if meta else module_key_or_attr
        if meta:
            return self._ensure_page_instantiated(page_key)
        for spec in self.workspace_registry.workspaces():
            if module_key_or_attr in (spec.key, spec.persistence_key, spec.app_attr):
                return self._ensure_workspace_instantiated(spec.key)
        return self._ensure_page_instantiated(page_key)

    def get_calculation_result(self, module_key_or_attr: str, auto_compute: bool = True) -> Any:
        """标准公共 API: 获取任意模块的最新计算结果 (自动处理跨模块与懒加载依赖)"""
        return self.data_bus.get_module_result(module_key_or_attr, auto_compute=auto_compute)

    def __getattr__(self, name: str):
        """
        动态属性查找拦截:
        当子模块执行 getattr(root, "bow_impact_ui") 时，若该模块尚未被用户点击打开，
        自动触发按需实例化与数据绑定，彻底消除由于懒加载造成的 AttributeError / None 错误！
        """
        # 1. 忽略私有与内部属性 (规避调试器 debugpy 探测与 Tk 内部机制干扰)
        if name.startswith("_") or name in (
            "pages", "content_container", "_ensure_page_instantiated",
            "data_bus", "dirty_pages", "profile_manager"
        ):
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

        # 2. 防止递归重入
        if getattr(self, "_in_getattr_guard", False):
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

        try:
            self._in_getattr_guard = True
            meta = ModuleRegistry.get_by_attr(name)
            if meta is not None and hasattr(self, "content_container"):
                inst = self._ensure_page_instantiated(meta.key)
                if inst is not None:
                    return inst
            if "workspace_registry" in self.__dict__:
                for spec in self.workspace_registry.workspaces():
                    if spec.app_attr == name:
                        inst = self._ensure_workspace_instantiated(spec.key)
                        if inst is not None:
                            return inst
        except Exception:
            pass
        finally:
            self._in_getattr_guard = False

        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")


# 别名兼容
PlatingThicknessApp = ModernPlatingApp


def main():
    import multiprocessing
    multiprocessing.freeze_support()

    if not CTK_AVAILABLE:
        err_msg = (
            "[错误] 未检测到 customtkinter 依赖库！\n"
            "当前运行环境缺少 customtkinter，请在终端执行:\n"
            "    pip install customtkinter\n"
            "或激活项目专用虚拟环境:\n"
            "    conda activate ship_gui\n"
        )
        print(err_msg, file=sys.stderr, flush=True)
        try:
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            messagebox.showerror(
                "缺少 CustomTkinter 依赖",
                "运行新版本需要 customtkinter 库。\n\n"
                "检测到当前 Python 环境尚未安装 customtkinter。\n\n"
                "【解决方案 1】切换为项目 Conda 环境:\n"
                "    conda activate ship_gui\n\n"
                "【解决方案 2】在终端执行安装命令:\n"
                "    pip install customtkinter",
                parent=root
            )
            root.destroy()
        except Exception:
            pass
        sys.exit(1)
    else:
        import signal

        print("=" * 66, flush=True)
        print(">>> 正在启动【船舶结构最小厚度与肘板设计校核系统 (CustomTkinter 版)】...", flush=True)
        print(">>> 正在加载界面组件、计算模型与规范数据库...", flush=True)
        app = ModernPlatingApp()
        previous_sigint_handler = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, lambda _signum, _frame: setattr(app, "_sigint_close_requested", True))
        app.after(100, app._poll_sigint_close)
        print(">>> [成功] 界面初始化完毕，程序窗口已激活并弹出至前台！", flush=True)
        print(">>> 提示：若窗口在全屏 IDE / 编辑器背后，请按 Alt + Tab 或点击任务栏查看。", flush=True)
        print("=" * 66, flush=True)
        try:
            app.mainloop()
        except KeyboardInterrupt:
            app._on_close()
        finally:
            signal.signal(signal.SIGINT, previous_sigint_handler)


if __name__ == "__main__":
    main()
