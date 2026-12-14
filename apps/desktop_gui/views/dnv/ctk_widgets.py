"""
CustomTkinter UI 适配组件库 (精简与防抖优化版)
"""

import tkinter as tk
from tkinter import ttk
from typing import List, Callable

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


def make_adaptive_diagram_image(source_pil_img, size=None):
    """自适应双模态图纸渲染器 (消除冗余像素映射)"""
    if not PIL_AVAILABLE or source_pil_img is None:
        return None
    if not CTK_AVAILABLE:
        img = source_pil_img.copy()
        if size:
            img.thumbnail(size, Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)

    img = source_pil_img.convert("RGBA")
    if size:
        img.thumbnail(size, Image.Resampling.LANCZOS)

    r, g, b, _ = img.split()
    # 仅计算一次透明通道掩码，浅色与深色模式共用
    alpha_mask = img.convert("L").point(
        lambda p: 255 if p < 180 else max(0, int((255 - p) * 255 / 75))
    )
    light_img = Image.merge("RGBA", (r, g, b, alpha_mask))
    white_plane = Image.new("L", img.size, 240)
    dark_img = Image.merge("RGBA", (white_plane, white_plane, white_plane, alpha_mask))

    return ctk.CTkImage(light_image=light_img, dark_image=dark_img, size=img.size)


if CTK_AVAILABLE:
    class CTkCard(ctk.CTkFrame):
        """现代化圆角卡片容器"""
        def __init__(self, master=None, text="", corner_radius=10, fg_color=None, border_width=1, border_color=None, **kwargs):
            if fg_color is None:
                fg_color = ("#ffffff", "#21252b")
            if border_color is None:
                border_color = ("#e2e8f0", "#2d3748")
            super().__init__(
                master,
                corner_radius=corner_radius,
                fg_color=fg_color,
                border_width=border_width,
                border_color=border_color,
                **kwargs
            )
            if text:
                self.title_label = ctk.CTkLabel(
                    self,
                    text=f"【{text}】",
                    font=ctk.CTkFont(family="Microsoft YaHei UI", size=15, weight="bold"),
                    text_color=("#0284c7", "#38bdf8")
                )
                self.title_label.pack(anchor="w", padx=10, pady=(8, 4))

            self.body = ctk.CTkFrame(self, fg_color="transparent")
            self.body.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        def columnconfigure(self, *args, **kwargs):
            return self.body.columnconfigure(*args, **kwargs)

        def rowconfigure(self, *args, **kwargs):
            return self.body.rowconfigure(*args, **kwargs)


    class CTkEntryAdapter(ctk.CTkEntry):
        """适配 ttk.Entry 的圆角输入框，并用专属配色区分只读/禁用结果框。"""
        def __init__(self, master=None, width=10, textvariable=None, state="normal",
                     justify="center", height=32, corner_radius=6, **kwargs):
            self.value_var = textvariable if textvariable is not None else tk.StringVar()
            pixel_width = max(int(width * 9.5), 75) if width <= 40 else int(width)
            kwargs.pop("readonly", None)
            kwargs.setdefault("fg_color", self._state_colors(state)["fg_color"])
            kwargs.setdefault("text_color", self._state_colors(state)["text_color"])
            kwargs.setdefault("border_color", self._state_colors(state)["border_color"])
            super().__init__(
                master, width=pixel_width, height=height, textvariable=self.value_var,
                state=state, justify=justify, corner_radius=corner_radius,
                font=ctk.CTkFont(family="Microsoft YaHei UI", size=13), **kwargs
            )

        @staticmethod
        def _state_colors(state):
            if state in ("readonly", "disabled"):
                return {
                    "fg_color": ("#e2e8f0", "#1e293b"),
                    "text_color": ("#475569", "#94a3b8"),
                    "border_color": ("#cbd5e1", "#334155"),
                }
            return {
                "fg_color": ("#ffffff", "#2b2b2b"),
                "text_color": ("#0f172a", "#f8fafc"),
                "border_color": ("#94a3b8", "#565b6e"),
            }

        def configure(self, **kwargs):
            state = kwargs.get("state")
            if state is not None:
                for key, value in self._state_colors(state).items():
                    kwargs.setdefault(key, value)
            super().configure(**kwargs)

        config = configure


    class CTkComboBoxAdapter(ctk.CTkComboBox):
        """适配 ttk.Combobox 绑定与事件机制的现代下拉框"""
        def __init__(self, master=None, textvariable=None, values=(), state="readonly",
                     width=140, height=32, corner_radius=6, command=None, **kwargs):
            self.value_var = textvariable if textvariable is not None else tk.StringVar()
            self._handlers: List[Callable] = [command] if command else []
            kwargs.pop("state", None)
            pixel_width = max(int(width * 9), 120) if width <= 40 else int(width)

            super().__init__(
                master, values=list(values) if values else [], variable=self.value_var,
                command=self._on_item_select, width=pixel_width, height=height,
                corner_radius=corner_radius, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
                dropdown_font=ctk.CTkFont(family="Microsoft YaHei UI", size=13), **kwargs
            )

        def _on_item_select(self, choice):
            ev = tk.Event()
            ev.widget = self
            for h in self._handlers:
                try:
                    h(ev)
                except TypeError:
                    try:
                        h()
                    except TypeError:
                        h(choice)

        def bind(self, sequence=None, func=None, add=None):
            if sequence == "<<ComboboxSelected>>" and func:
                self._handlers.append(func)
                return
            return super().bind(sequence, func, add)

        def configure(self, **kwargs):
            if "values" in kwargs and kwargs["values"] is not None:
                kwargs["values"] = list(kwargs["values"])
            kwargs.pop("state", None)
            super().configure(**kwargs)

        config = configure


    class CTkCheckBoxAdapter(ctk.CTkCheckBox):
        def __init__(self, master=None, text="", variable=None, command=None,
                     onvalue=1, offvalue=0, **kwargs):
            super().__init__(
                master, text=text, variable=variable, command=command,
                onvalue=onvalue, offvalue=offvalue, font=ctk.CTkFont(family="Microsoft YaHei UI", size=13),
                corner_radius=4, checkbox_width=20, checkbox_height=20, **kwargs
            )
        config = ctk.CTkCheckBox.configure


    class CTkButtonAdapter(ctk.CTkButton):
        def __init__(self, master=None, text="", command=None, width=100,
                     height=32, corner_radius=6, font=None, **kwargs):
            kwargs.pop("ipadx", None)
            kwargs.pop("ipady", None)
            super().__init__(
                master, text=text, command=command, width=width, height=height,
                corner_radius=corner_radius, font=font or ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"), **kwargs
            )
        config = ctk.CTkButton.configure


    class CTkLabelAdapter(ctk.CTkLabel):
        def __init__(self, master=None, text="", **kwargs):
            if "foreground" in kwargs:
                kwargs["text_color"] = kwargs.pop("foreground")
            kwargs.setdefault("font", ctk.CTkFont(family="Microsoft YaHei UI", size=13))
            super().__init__(master, text=text, **kwargs)

        def configure(self, **kwargs):
            if "foreground" in kwargs:
                kwargs["text_color"] = kwargs.pop("foreground")
            super().configure(**kwargs)

        config = configure


    def _make_vscroll_responsive(v_scroll_frame, min_width=920):
        """
        使 CTkScrollableFrame(orientation='vertical') 具备全宽自适应与弹性拉伸能力：
        - 内部 Canvas 窗口宽度始终紧贴当前可用视口全宽，彻底消除右侧空白；
        - 当视口宽度小于 min_width 时，锁定最小宽度保护，防止内容变形挤压。
        """
        if not hasattr(v_scroll_frame, "_parent_canvas"):
            return
        canvas = v_scroll_frame._parent_canvas
        window_id = getattr(v_scroll_frame, "_create_window_id", None)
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


    class CTkScrollableFrame2D(ctk.CTkScrollableFrame):
        """
        向下兼容适配器：重构为原生 CTkScrollableFrame，
        彻底消除原生 tk.Canvas 导致的主题失配、白底与白边问题。
        """
        def __init__(self, master=None, orientation="vertical", fg_color="transparent", **kwargs):
            super().__init__(master, orientation=orientation, fg_color=fg_color, **kwargs)
            self.content_frame = self
            _make_vscroll_responsive(self, min_width=920)


    class CTkSplitter(ctk.CTkFrame):
        """可拖拽分栏分割条（带 ~60fps 节流防抖）"""
        def __init__(self, master, target_widget, min_width=220, max_width=650, **kwargs):
            super().__init__(master, width=6, corner_radius=3, cursor="size_we",
                             fg_color=("#cbd5e1", "#334155"), **kwargs)
            self.target_widget = target_widget
            self.min_width = min_width
            self.max_width = max_width
            self._start_x = 0
            self._start_w = 0
            self._dragging = False
            self._drag_job = None

            self.bind("<Enter>", lambda e: self.configure(fg_color=("#0284c7", "#38bdf8")))
            self.bind("<Leave>", lambda e: not self._dragging and self.configure(fg_color=("#cbd5e1", "#334155")))
            self.bind("<Button-1>", self._on_press)
            self.bind("<B1-Motion>", self._on_drag)
            self.bind("<ButtonRelease-1>", self._on_release)

        def _on_press(self, event):
            self._dragging = True
            self._start_x = event.x_root
            self._start_w = self.target_widget.winfo_width()
            self.configure(fg_color=("#0284c7", "#38bdf8"))

        def _on_drag(self, event):
            delta = event.x_root - self._start_x
            new_width = max(self.min_width, min(self.max_width, self._start_w + delta))
            if self._drag_job is not None:
                self.after_cancel(self._drag_job)
            self._drag_job = self.after(16, lambda w=new_width: self._apply_width(w))

        def _apply_width(self, new_width):
            self._drag_job = None
            self.target_widget.configure(width=new_width)
            if hasattr(self.master, "columnconfigure"):
                self.master.columnconfigure(0, minsize=new_width)

        def _on_release(self, event=None):
            self._dragging = False
            self.configure(fg_color=("#cbd5e1", "#334155"))

else:
    class CTkCard(ttk.LabelFrame):
        def __init__(self, master=None, text="", **kwargs):
            super().__init__(master, text=text, padding=8, **kwargs)
            self.body = self

    def _make_vscroll_responsive(v_scroll_frame, min_width=920):
        pass

    class CTkScrollableFrame2D(ttk.Frame):
        def __init__(self, master=None, **kwargs):
            super().__init__(master, **kwargs)
            self.content_frame = self

    class CTkSplitter(ttk.Frame):
        def __init__(self, master=None, **kwargs):
            super().__init__(master, width=5)

    CTkEntryAdapter = ttk.Entry
    CTkComboBoxAdapter = ttk.Combobox
    CTkCheckBoxAdapter = ttk.Checkbutton
    CTkButtonAdapter = ttk.Button
    CTkLabelAdapter = ttk.Label
