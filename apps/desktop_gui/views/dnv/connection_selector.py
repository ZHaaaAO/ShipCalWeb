"""Reusable selector for DNV end-bracket connection arrangements."""

from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk
from core.assets import dnv_resource_path


CONNECTION_LABELS = {
    "a": "(a) 偏置搭接 (Offset overlap)",
    "b": "(b) 偏置连接 (Offset connection)",
    "c": "(c) 对中连接 (Aligned connection)",
    "d": "(d) 偏置连接 (Offset connection)",
    "e": "(e) 倾斜对中 (Inclined aligned)",
    "f": "(f) 倾斜对中 (Inclined aligned)",
}


CONNECTION_DESCRIPTIONS = {
    "a": (
        "The stiffener is offset from the supporting member and overlaps the "
        "bracket. Minimum bracket arm: \u2113bkt \u2265 2.2 hstf."
    ),
    "b": (
        "The stiffener is offset and its end is not supported in line with its "
        "web. Minimum bracket arm: \u2113bkt \u2265 2.2 hstf."
    ),
    "c": (
        "The stiffener web is aligned with the supporting member and its end is "
        "supported. Minimum bracket arm: \u2113bkt \u2265 1.8 hstf."
    ),
    "d": (
        "The smaller stiffener is connected to a primary supporting member or "
        "bulkhead in an offset arrangement. Minimum bracket arm: \u2113bkt \u2265 2.2 hstf."
    ),
    "e": (
        "An inclined bracket is arranged in line with the supported stiffener "
        "web. Minimum bracket arm: \u2113bkt \u2265 1.8 hstf."
    ),
    "f": (
        "An inclined, aligned bracket is fitted with the alternative end "
        "arrangement shown. Minimum bracket arm: \u2113bkt \u2265 1.8 hstf."
    ),
}


try:
    import customtkinter as ctk
    from .ctk_widgets import CTK_AVAILABLE, CTkComboBoxAdapter, CTkLabelAdapter
except ImportError:
    CTK_AVAILABLE = False


class EndBracketConnectionSelector(ctk.CTkFrame if CTK_AVAILABLE else ttk.LabelFrame):
    """Six connection choices with an image that follows the selection."""

    def __init__(
        self,
        parent,
        image_directory=None,
        default="c",
        image_size=(165, 105),
        allowed_codes=None,
        **kwargs,
    ):
        kwargs.pop("text", None)
        kwargs.pop("padding", None)
        if CTK_AVAILABLE:
            super().__init__(parent, fg_color="transparent", **kwargs)
        else:
            super().__init__(parent, text="End bracket connection", padding=8, **kwargs)

        self.image_directory = (
            Path(image_directory)
            if image_directory is not None
            else dnv_resource_path("bracket_calc", "End_bracket_connection")
        )
        self.image_size = image_size
        self._source_image = None
        self.allowed_codes = tuple(allowed_codes or CONNECTION_LABELS.keys())
        if default not in self.allowed_codes:
            default = self.allowed_codes[0]
        self.connection_var = tk.StringVar(value=default)
        self._photo = None

        self.connection_display_var = tk.StringVar(
            value=CONNECTION_LABELS[default]
        )
        if CTK_AVAILABLE:
            self.connection_combo = CTkComboBoxAdapter(
                self,
                textvariable=self.connection_display_var,
                values=tuple(
                    CONNECTION_LABELS[code] for code in self.allowed_codes
                ),
                width=220,
            )
        else:
            self.connection_combo = ttk.Combobox(
                self,
                textvariable=self.connection_display_var,
                values=tuple(
                    CONNECTION_LABELS[code] for code in self.allowed_codes
                ),
                state="readonly",
                width=24,
            )
        self.connection_combo.grid(
            row=0,
            column=0,
            sticky="ew",
            pady=(0, 4),
        )
        self.connection_combo.bind(
            "<<ComboboxSelected>>", self._selection_changed
        )

        if CTK_AVAILABLE:
            self.help_label = ctk.CTkLabel(
                self,
                text="?",
                font=ctk.CTkFont(family="Microsoft YaHei", size=12, weight="bold"),
                text_color="#1f538d",
                cursor="hand2"
            )
        else:
            style = ttk.Style()
            style.configure("HelpIcon.TLabel", foreground="blue", font=('Microsoft YaHei', 10, 'bold'))
            self.help_label = ttk.Label(self, text="?", style="HelpIcon.TLabel", cursor="hand2")

        self.help_label.grid(row=0, column=1, padx=(6, 0), pady=(0, 4))
        self.help_label.bind("<Enter>", self._show_tooltip)
        self.help_label.bind("<Leave>", self._hide_tooltip)

        self.columnconfigure(0, weight=1)
        self._tooltip_window = None
        self._photo = None

    def get_connection_type(self):
        """Return one of: 'a', 'b', 'c', 'd', 'e', 'f'."""
        return self.connection_var.get()

    def set_connection_type(self, code):
        """Set connection arrangement code and update display."""
        if code in CONNECTION_LABELS:
            self.connection_var.set(code)
            self.connection_display_var.set(CONNECTION_LABELS[code])

    def _selection_changed(self, event=None):
        selected_label = self.connection_display_var.get()
        for code in self.allowed_codes:
            if CONNECTION_LABELS[code] == selected_label:
                self.connection_var.set(code)
                break

    def _show_tooltip(self, event):
        if self._tooltip_window is not None:
            return

        x = event.x_root + 15
        y = event.y_root + 10

        self._tooltip_window = tk.Toplevel(self)
        self._tooltip_window.wm_overrideredirect(True)
        self._tooltip_window.wm_geometry(f"+{x}+{y}")
        self._tooltip_window.attributes("-topmost", True)

        connection_type = self.get_connection_type()
        image_path = self.image_directory / f"{connection_type}.png"

        frame = tk.Frame(self._tooltip_window, background="#ffffe0", relief="solid", borderwidth=1)
        frame.pack(fill="both", expand=True)

        try:
            source_image = Image.open(image_path).copy()
            source_image.thumbnail((250, 200), Image.Resampling.LANCZOS)
            self._photo = ImageTk.PhotoImage(source_image, master=self._tooltip_window)
            img_label = tk.Label(frame, image=self._photo, background="#ffffe0")
            img_label.grid(row=0, column=0, padx=5, pady=5)
        except OSError:
            self._photo = None

        desc = CONNECTION_DESCRIPTIONS.get(connection_type, "")
        desc_label = tk.Label(
            frame, 
            text=desc, 
            wraplength=200, 
            justify="left", 
            background="#ffffe0",
            font=('Microsoft YaHei', 9)
        )
        desc_label.grid(row=0, column=1, padx=5, pady=5)

    def _hide_tooltip(self, event):
        if self._tooltip_window:
            self._tooltip_window.destroy()
            self._tooltip_window = None
            self._photo = None

    def configure(self, **kwargs):
        kwargs.pop("text", None)
        kwargs.pop("padding", None)
        if kwargs:
            super().configure(**kwargs)

    config = configure
