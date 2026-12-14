"""
标准化船舶结构计算数据接口与总线 (Ship Data Interface & DataBus)
=============================================================================
该模块定义了系统的核心数据契约，解决跨模块参数同步、数据传递、方案持久化与
延迟加载模块间数据共享的问题。

核心架构:
  1. GlobalShipParameters: 强类型的全局船型主尺度与材料特性数据模型
  2. IShipCalcModule: 统一的子模块协议 (规范接口约束)
  3. ModuleRegistry: 模块元数据注册表 (消除主程序的硬编码逻辑)
  4. ShipDataBus: 中央数据通信总线 (统一调度参数同步、结果共享与跨模块调用)
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, Optional, Callable, List, Tuple
import tkinter as tk


def safe_float(val: Any, default: float = 0.0) -> float:
    """安全转换为浮点数，若失败则返回默认值"""
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def safe_int(val: Any, default: int = 0) -> int:
    """安全转换为整数，若失败则返回默认值"""
    if val is None or val == "":
        return default
    try:
        return int(round(float(val)))
    except (ValueError, TypeError):
        return default


# 全局统一：从船型参数同步的不可编辑控件配色规范 (便于后续删除与辨识)
SYNCED_WIDGET_STYLE = {
    "state": "readonly",
    "fg_color": ("#e2e8f0", "#181f2a"),      # 浅色模式为清爽淡灰蓝，深色模式为内敛深灰
    "text_color": ("#334155", "#94a3b8"),    # 清晰易读的灰色文字
    "border_color": ("#cbd5e1", "#334155"),  # 柔和的边框色
}


def apply_synced_style(widget: Any, readonly: bool = True, is_synced: Optional[bool] = None, **kwargs) -> None:
    """统一应用或解除‘从船型参数同步’的不可编辑专属样式"""
    if widget is None:
        return
    if is_synced is not None:
        readonly = is_synced
    try:
        if readonly:
            if hasattr(widget, "configure"):
                widget.configure(
                    state="readonly",
                    fg_color=SYNCED_WIDGET_STYLE["fg_color"],
                    text_color=SYNCED_WIDGET_STYLE["text_color"],
                    border_color=SYNCED_WIDGET_STYLE["border_color"]
                )
            elif hasattr(widget, "config"):
                widget.config(state="readonly")
        else:
            if hasattr(widget, "configure"):
                widget.configure(
                    state="normal",
                    fg_color=("#f8fafc", "#2b2b2b"),
                    text_color=("#0f172a", "#f8fafc"),
                    border_color=("#94a3b8", "#565b6e")
                )
            elif hasattr(widget, "config"):
                widget.config(state="normal")
    except Exception:
        pass


def safe_set_entry(entry_widget: Any, value: Any, readonly: bool = False) -> None:
    """安全地向 Entry / CTkEntry 输入框设置新值，支持锁定为只读状态并赋予专属同步背景色"""
    if entry_widget is None:
        return
    try:
        # 1. 临时解锁为 normal 以便写入
        if hasattr(entry_widget, "configure"):
            entry_widget.configure(state="normal")
        elif hasattr(entry_widget, "config"):
            entry_widget.config(state="normal")

        # 2. 清空并写入新值
        if hasattr(entry_widget, "delete") and hasattr(entry_widget, "insert"):
            entry_widget.delete(0, tk.END)
            entry_widget.insert(0, str(value))

        # 3. 如果标记为 readonly，应用专属不可编辑样式，否则保持普通可编辑状态
        apply_synced_style(entry_widget, readonly=readonly)
    except Exception as e:
        print(f"[数据接口警告] 无法向输入框 {entry_widget} 写入值 {value}: {e}")


def safe_set_var(tk_var: Any, value: Any) -> None:
    """安全地向 Tkinter 变量 (StringVar/DoubleVar) 写入值"""
    if tk_var is None:
        return
    try:
        if hasattr(tk_var, "set"):
            tk_var.set(str(value) if isinstance(tk_var, tk.StringVar) else value)
    except Exception as e:
        print(f"[数据接口警告] 无法向变量 {tk_var} 写入值 {value}: {e}")


@dataclass
class GlobalShipParameters:
    """全局船体主尺度与材料特性数据模型 (强类型)"""
    name: str = "默认船型方案"
    description: str = ""
    L: float = 200.0          # 规范船长 (m)
    k: float = 1.0            # 材料系数 (1.0 = Q235, 0.78 = A32, 0.72 = A36, 0.68 = A40)
    B: float = 32.2           # 型宽 (m)
    D: float = 18.0           # 型深 (m)
    T_sc: float = 11.5        # 结构吃水 (m)
    T_lc: float = 11.5        # 最大吃水 (m)
    T_bal: float = 6.0        # 压载吃水 (m)
    Cb: float = 0.8           # 方形系数
    V: float = 14.5           # 服务航速 (kn)
    fR: float = 1.0           # 航区系数 (1.0 = 无减免)
    submodule_inputs: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GlobalShipParameters":
        """从字典安全构建对象"""
        if not isinstance(data, dict):
            return cls()
        return cls(
            name=str(data.get("name", "默认船型方案")),
            description=str(data.get("description", "")),
            L=safe_float(data.get("L"), 200.0),
            k=safe_float(data.get("k"), 1.0),
            B=safe_float(data.get("B"), 32.2),
            D=safe_float(data.get("D"), 18.0),
            T_sc=safe_float(data.get("T_sc"), 11.5),
            T_lc=safe_float(data.get("T_lc"), 11.5),
            T_bal=safe_float(data.get("T_bal"), 6.0),
            Cb=safe_float(data.get("Cb"), 0.8),
            V=safe_float(data.get("V"), 14.5),
            fR=safe_float(data.get("fR"), 1.0),
            submodule_inputs=data.get("submodule_inputs", {}) or {}
        )

    def to_dict(self) -> Dict[str, Any]:
        """导出为普通字典"""
        return asdict(self)


class IShipCalcModule:
    """
    船舶计算子模块标准接口规范 (协议契约)
    任何现有的或未来新开发的计算子页面均推荐遵循此接口。
    """

    def sync_global_params(self, params: Dict[str, Any]) -> None:
        """
        从项目上下文或顶栏接收最新的全局船体参数(L, k, B, D等)并更新自身界面。
        :param params: 全局参数字典，至少包含 L, k, B, D, T_sc, Cb 等
        """
        pass

    def calculate(self) -> Any:
        """
        执行当前模块的核心计算逻辑。
        """
        pass

    def get_last_result(self) -> Dict[str, Any]:
        """
        获取当前模块最近一次计算的结构化结果字典。
        供下游构件校核模块（如 bow_scantling 读取 bow_impact 的 P_FB）无缝联动。
        """
        return {}

    def export_inputs(self) -> Dict[str, Any]:
        """
        导出当前界面所有的用户输入数据为字典 (用于持久化保存至船型方案 JSON)。
        """
        return {}

    def import_inputs(self, data: Dict[str, Any]) -> None:
        """
        从字典导入并恢复界面的所有输入，并自动刷新计算。
        :param data: 由 export_inputs 导出的字典
        """
        pass


from core.registry import (
    REGISTRY,
    ModuleMeta,
    NavNodeSpec,
    register_calc_module,
)


def ModuleMetadata(
    key: str,
    attr_name: str,
    title: str,
    category: str,
    module_class: Optional[Any] = None,
    parent_nav: Optional[str] = None,
    sync_func: Optional[Callable[[Any, Dict[str, Any]], None]] = None,
    is_compound: bool = False,
    child_keys: Optional[List[str]] = None,
    select_child_func: Optional[Callable[[Any, str], None]] = None,
    society: Optional[str] = None,
    factory: Optional[Callable[[Any, Any], Any]] = None,
    **kwargs
) -> ModuleMeta:
    """
    统一模块元数据工厂 (兼容旧版 ModuleMetadata 调用规范)
    将调用统一包装并注册至中央事实源 ModuleMeta。
    """
    return ModuleMeta(
        id=key,
        attr_name=attr_name,
        title=title,
        category=category,
        module_class=module_class,
        ui_class=module_class,
        parent_nav=parent_nav,
        sync_func=sync_func,
        is_compound=is_compound,
        child_keys=child_keys or [],
        select_child_func=select_child_func,
        society=society,
        factory=factory,
        **kwargs
    )


# ============================================================================
# 响应式事件枚举与声明式老页面控件适配器
# ============================================================================
from collections import defaultdict


class EventType:
    """系统事件总线标准事件枚举"""
    GLOBAL_PARAMS_CHANGED = "global_params_changed"  # 母型船尺度变更广播
    MODULE_CALCULATED = "module_calculated"          # 任意模块计算完成广播 (含输出结果)
    DIRTY_STATE_CHANGED = "dirty_state_changed"      # 脏标记状态变更


class LegacyWidgetMapper:
    """声明式老页面控件数据映射适配器 (标准化旧模块与母型船参数双向联动)"""
    def __init__(
        self,
        entry_map: Optional[Dict[str, str]] = None,
        var_map: Optional[Dict[str, str]] = None,
        custom_hook: Optional[Callable[[Any, Dict[str, Any]], None]] = None,
        auto_calc: bool = True
    ):
        self.entry_map = entry_map or {}
        self.var_map = var_map or {}
        self.custom_hook = custom_hook
        self.auto_calc = auto_calc

    def __call__(self, inst: Any, p: Dict[str, Any]) -> None:
        if inst is None or not isinstance(p, dict):
            return
        # 1. 优先调用标准规范接口
        if hasattr(inst, "sync_global_params"):
            try:
                inst.sync_global_params(p)
                return
            except Exception:
                pass

        # 2. 映射 Entry 输入框并置灰只读
        for k, attr in self.entry_map.items():
            if k in p and hasattr(inst, attr):
                safe_set_entry(getattr(inst, attr), p[k], readonly=True)

        # 3. 映射 Tkinter StringVar/DoubleVar 变量
        for k, attr in self.var_map.items():
            if k in p and hasattr(inst, attr):
                safe_set_var(getattr(inst, attr), p[k])

        # 4. 材料系数联动
        if "k" in p and hasattr(inst, "set_material_by_k"):
            inst.set_material_by_k(p.get("k"))

        # 5. 执行定制钩子 (如尺寸联动回调)
        if self.custom_hook:
            self.custom_hook(inst, p)

        # 6. 按需执行计算
        if self.auto_calc and hasattr(inst, "calculate"):
            try:
                inst.calculate()
            except Exception:
                pass


def _adapt_min_thickness(inst: Any, p: Dict[str, Any]) -> None:
    cur_l = safe_float(p.get("L"), 200.0)
    cur_k = safe_float(p.get("k"), 1.0)
    if hasattr(inst, "update_global_params"):
        inst.update_global_params(cur_l, cur_k)


def _hook_bow_impact(inst: Any, p: Dict[str, Any]) -> None:
    if hasattr(inst, "_on_dimension_change"):
        inst._on_dimension_change()
    if hasattr(inst, "set_ship_params_readonly"):
        inst.set_ship_params_readonly(True)

_adapt_bow_impact = LegacyWidgetMapper(
    var_map={"L": "var_L", "B": "var_B", "T_sc": "var_T_sc", "T_lc": "var_T_lc", "V": "var_V"},
    custom_hook=_hook_bow_impact
)

_adapt_bow_scantling = LegacyWidgetMapper()

_adapt_bottom_slam_pressure = LegacyWidgetMapper(
    entry_map={"L": "entry_l", "Cb": "entry_cb"}
)

_adapt_bottom_slam_scantling = LegacyWidgetMapper(
    entry_map={"L": "psm_entry_l"}
)

_adapt_stern_slam_pressure = LegacyWidgetMapper(
    entry_map={"L": "entry_l", "Cb": "entry_cb"}
)

_adapt_stern_slam_scantling = LegacyWidgetMapper()


def _hook_slosh_gm(inst: Any, p: Dict[str, Any]) -> None:
    b_val = safe_float(p.get("B"), 32.0)
    gm_val = p.get("GM")
    if gm_val is not None and hasattr(inst, "entry_gm"):
        safe_set_entry(inst.entry_gm, gm_val)
    elif hasattr(inst, "entry_gm") and b_val > 0:
        calc_gm = max(0.05 * b_val, 0.07 * b_val)
        safe_set_entry(inst.entry_gm, f"{calc_gm:.2f}")

_adapt_sloshing_pressure = LegacyWidgetMapper(
    entry_map={"L": "entry_l", "B": "entry_b"},
    custom_hook=_hook_slosh_gm
)


def _hook_large_tank(inst: Any, p: Dict[str, Any]) -> None:
    if hasattr(inst, "set_ship_profile_data"):
        inst.set_ship_profile_data(p)
    if hasattr(inst, "_on_b_changed"):
        inst._on_b_changed()

_adapt_large_tank_impact = LegacyWidgetMapper(
    entry_map={"L": "entry_l", "B": "entry_b", "D": "entry_d"},
    custom_hook=_hook_large_tank
)

_adapt_sloshing_scantling = LegacyWidgetMapper()

_adapt_wheel_loading = LegacyWidgetMapper(
    entry_map={"B": "entry_d"}
)

def _adapt_bracket_calc(inst: Any, p: Dict[str, Any]) -> None:
    pass


def _hook_acc(inst: Any, p: Dict[str, Any]) -> None:
    if hasattr(inst, "_on_ship_dim_change"):
        inst._on_ship_dim_change()
    if hasattr(inst, "set_ship_params_readonly"):
        inst.set_ship_params_readonly(True)

_adapt_acceleration = LegacyWidgetMapper(
    var_map={"L": "var_L", "B": "var_B", "D": "var_D", "T_sc": "var_T_sc", "T_lc": "var_T_lc", "Cb": "var_cb"},
    custom_hook=_hook_acc
)

_adapt_special_hull_structures = LegacyWidgetMapper()

_adapt_welding = LegacyWidgetMapper()


def _lazy_loader(module_path: str, class_name: str):
    """延迟加载工厂：仅在首次使用模块时动态导入对应的 Python 类"""
    def _load():
        import importlib
        mod = importlib.import_module(module_path)
        return getattr(mod, class_name)
    return _load


# ============================================================================
# 模块中央注册表 (ModuleRegistry) 统一单例代理：直通全局 SSOT 注册表 REGISTRY
# ============================================================================
ModuleRegistry = REGISTRY


# 预注册现有所有模块 (完全延迟动态加载，彻底消除冷启动顶层导入耗时)
def init_default_registry():
    """Register built-in modules without blocking external rule extensions.

    Defaults may coexist with modules registered by an application/plugin
    before initialization; repeated calls remain safe because nav nodes are
    de-duplicated by ID and built-in module keys are stable.
    """

    # 1. 最小板厚与屈曲计算 (复合模块)
    min_thick_children = [
        "plating", "psm_min", "psm_buckling",
        "stiff_min", "stiff_buckling", "stiff_psm_web", "section"
    ]
    ModuleRegistry.register(ModuleMetadata(
        key="min_thickness_cal",
        attr_name="min_thick_ui",
        title="最小板厚计算 (Min thickness Calculation)",
        category="min_thickness",
        module_class=_lazy_loader("apps.desktop_gui.views.dnv.min_thickness_cal", "min_thickness_cal"),
        parent_nav="node_calc",
        sync_func=_adapt_min_thickness,
        is_compound=True,
        child_keys=min_thick_children,
        select_child_func=lambda inst, k: inst.select_page(k) if hasattr(inst, "select_page") else None
    ))

    # 2. 肘板设计与校核 (复合模块)
    bracket_tab_map = {"bracket_end": 0, "bracket_check": 1, "bracket_trip": 2}
    ModuleRegistry.register(ModuleMetadata(
        key="bracket",
        attr_name="bracket_ui",
        title="肘板设计与校核 (Bracket Design)",
        category="bracket",
        module_class=_lazy_loader("apps.desktop_gui.views.dnv.bracket_ui", "BracketCalculatorUI"),
        parent_nav="node_bracket",
        sync_func=_adapt_bracket_calc,
        is_compound=True,
        child_keys=["bracket_end", "bracket_check", "bracket_trip"],
        select_child_func=lambda inst, k: inst.select_tab(bracket_tab_map.get(k, 0)) if hasattr(inst, "select_tab") else None
    ))

    # 3. 专项船体结构综合校核 (复合模块)
    special_hull_children = [
        "special_stem_breasthook", "special_propeller_post", "special_sea_chest",
        "special_thruster_tunnel", "special_machinery_foundation", "special_box_cooler",
        "special_berthing_impact", "special_wave_breaker"
    ]
    ModuleRegistry.register(ModuleMetadata(
        key="special_hull_structures",
        attr_name="special_hull_ui",
        title="专项船体结构 (Special Hull Structures)",
        category="special",
        module_class=_lazy_loader("apps.desktop_gui.views.dnv.special_hull_structures_ui", "SpecialHullStructuresFrame"),
        parent_nav="special_hull_parent",
        sync_func=_adapt_special_hull_structures,
        is_compound=True,
        child_keys=special_hull_children,
        select_child_func=lambda inst, k: inst.select_tab(k) if hasattr(inst, "select_tab") else None
    ))

    # 4. 船体结构焊接规范 (复合模块)
    welding_children = [
        "dnv_weld_general", "dnv_weld_stiffener_psm", "dnv_weld_direct_calc",
        "dnv_weld_special_details", "dnv_weld_joint_decision"
    ]
    ModuleRegistry.register(ModuleMetadata(
        key="dnv_welding",
        attr_name="welding_ui",
        title="船体结构焊接规范 (Welding DNV Pt.3 Ch.13)",
        category="welding",
        module_class=_lazy_loader("apps.desktop_gui.views.dnv.welding_ui", "WeldingUI"),
        parent_nav="weld_parent",
        sync_func=_adapt_welding,
        is_compound=True,
        child_keys=welding_children,
        select_child_func=lambda inst, k: inst.select_tab(k) if hasattr(inst, "select_tab") else None
    ))

    # 5. 特殊规范要求各独立专业模块
    special_list = [
        ModuleMetadata("bow_impact", "bow_impact_ui", "艏部压力计算 (Bow Pressure)", "special", _lazy_loader("apps.desktop_gui.views.dnv.bow_impact_ui", "BowImpactFrame"), "bow_parent", _adapt_bow_impact),
        ModuleMetadata("bow_scantling", "bow_scantling_ui", "构件尺寸与应力校核 (Scantling & Stress)", "special", _lazy_loader("apps.desktop_gui.views.dnv.bow_scantling_ui", "BowScantlingFrame"), "bow_parent", _adapt_bow_scantling),
        ModuleMetadata("bottom_slam_pressure", "bottom_slam_pressure_ui", "底部压力计算 (Bottom Pressure)", "special", _lazy_loader("apps.desktop_gui.views.dnv.bottom_slamming_ui", "BottomSlamPressureFrame"), "bottom_parent", _adapt_bottom_slam_pressure),
        ModuleMetadata("bottom_slam_scantling", "bottom_slam_scantling_ui", "构件尺寸与应力校核 (Scantling & Stress)", "special", _lazy_loader("apps.desktop_gui.views.dnv.bottom_slamming_ui", "BottomSlamScantlingFrame"), "bottom_parent", _adapt_bottom_slam_scantling),
        ModuleMetadata("stern_slam_pressure", "stern_slam_pressure_ui", "艉部压力计算 (Stern Pressure)", "special", _lazy_loader("apps.desktop_gui.views.dnv.stern_slamming_ui", "SternSlamPressureFrame"), "stern_parent", _adapt_stern_slam_pressure),
        ModuleMetadata("stern_slam_scantling", "stern_slam_scantling_ui", "构件尺寸与应力校核 (Scantling & Stress)", "special", _lazy_loader("apps.desktop_gui.views.dnv.stern_slamming_ui", "SternSlamScantlingFrame"), "stern_parent", _adapt_stern_slam_scantling),
        ModuleMetadata("sloshing_pressure", "sloshing_pressure_ui", "晃荡压力计算 (Sloshing Pressure)", "special", _lazy_loader("apps.desktop_gui.views.dnv.sloshing_pressure_ui", "SloshingPressureFrame"), "slosh_parent", _adapt_sloshing_pressure),
        ModuleMetadata("large_tank_impact", "large_tank_impact_ui", "大型液舱冲击压力 (Liquid Impact)", "special", _lazy_loader("apps.desktop_gui.views.dnv.large_tank_impact_ui", "LargeTankImpactFrame"), "slosh_parent", _adapt_large_tank_impact),
        ModuleMetadata("sloshing_scantling", "sloshing_scantling_ui", "构件尺寸与校核 (Scantling & Stress)", "special", _lazy_loader("apps.desktop_gui.views.dnv.sloshing_scantling_ui", "SloshingScantlingFrame"), "slosh_parent", _adapt_sloshing_scantling),
        ModuleMetadata("wheel_loading", "wheel_loading_ui", "车轮载荷与构件寻优 (Wheel Deck Opt)", "special", _lazy_loader("apps.desktop_gui.views.dnv.wheel_loading_ui", "WheelLoadingFrame"), "wheel_parent", _adapt_wheel_loading),
        ModuleMetadata("acceleration", "acceleration_ui", "船舶运动与加速度 (Acceleration)", "special", _lazy_loader("apps.desktop_gui.views.dnv.acceleration_ui", "AccelerationFrame"), "acc_parent", _adapt_acceleration),
    ]

    for m in special_list:
        ModuleRegistry.register(m)

    # 6. Declaration-driven navigation for the DNV workspace only. Society
    # selection itself is owned by the application Menu, not this page tree.
    ModuleRegistry.register_nav_nodes([
        NavNodeSpec("cat_calc", " 最小板厚计算 (Min thickness Calculation)", "", True, "node_calc"),
        NavNodeSpec("plating", "  外壳及舱壁板厚 (Plating)", "cat_calc"),
        NavNodeSpec("psm_parent", "  主要支撑构件 (Primary Supporting Members)", "cat_calc", True, "node_psm"),
        NavNodeSpec("psm_min", "    最小板厚要求 (Min Thickness of PSM)", "psm_parent"),
        NavNodeSpec("psm_buckling", "    屈曲板厚要求 (Buckling of PSM)", "psm_parent"),
        NavNodeSpec("stiff_parent", "  骨材和防倾肘板 (Stiffeners & Tripping Brackets)", "cat_calc", True, "node_stiff"),
        NavNodeSpec("stiff_min", "    最小板厚要求 (Min Thickness of Stiffeners)", "stiff_parent"),
        NavNodeSpec("stiff_buckling", "    加强筋屈曲板厚要求 (Buckling of Stiffeners)", "stiff_parent"),
        NavNodeSpec("stiff_psm_web", "    PSM腹板加强筋刚度 (Web Stiffeners of PSM)", "stiff_parent"),
        NavNodeSpec("cat_bracket", " 肘板设计与校核 (Bracket Design & Scantling Assessment)", "", True, "node_bracket"),
        NavNodeSpec("bracket_end", "  端部肘板设计 (End Bracket Design for Non-Continuous Stiffeners)", "cat_bracket"),
        NavNodeSpec("bracket_check", "  现有设计校核 (Existing Scantling Compliance Check)", "cat_bracket"),
        NavNodeSpec("bracket_trip", "  防倾肘板 (Tripping Brackets)", "cat_bracket"),
        NavNodeSpec("cat_prop", " 剖面分析工具 (Section Properties)", "", True, "node_prop"),
        NavNodeSpec("section", "  剖面属性计算 (Z-Modulus)", "cat_prop"),
        NavNodeSpec("cat_special", " 特殊规范要求 (Special Requirements)", "", True, "node_special"),
        NavNodeSpec("bow_parent", "  艏部冲击 (Bow Impact)", "cat_special", True, "node_bow"),
        NavNodeSpec("bow_impact", "    艏部压力计算 (Bow Pressure)", "bow_parent"),
        NavNodeSpec("bow_scantling", "    构件尺寸与应力校核 (Scantling & Stress)", "bow_parent"),
        NavNodeSpec("bottom_parent", "  底部砰击 (Bottom Slamming)", "cat_special", True, "node_bottom"),
        NavNodeSpec("bottom_slam_pressure", "    底部压力计算 (Bottom Pressure)", "bottom_parent"),
        NavNodeSpec("bottom_slam_scantling", "    构件尺寸与应力校核 (Scantling & Stress)", "bottom_parent"),
        NavNodeSpec("stern_parent", "  艉部砰击 (Stern Slamming)", "cat_special", True, "node_stern"),
        NavNodeSpec("stern_slam_pressure", "    艉部压力计算 (Stern Pressure)", "stern_parent"),
        NavNodeSpec("stern_slam_scantling", "    构件尺寸与应力校核 (Scantling & Stress)", "stern_parent"),
        NavNodeSpec("slosh_parent", "  晃荡载荷 (Sloshing Load)", "cat_special", True, "node_slosh"),
        NavNodeSpec("sloshing_pressure", "    晃荡压力计算 (Sloshing Pressure)", "slosh_parent"),
        NavNodeSpec("large_tank_impact", "    大型液舱冲击压力 (Liquid Impact)", "slosh_parent"),
        NavNodeSpec("sloshing_scantling", "    构件尺寸与校核 (Scantling & Stress)", "slosh_parent"),
        NavNodeSpec("wheel_parent", "  车辆甲板 (Vehicle & Wheel)", "cat_special", True, "node_wheel"),
        NavNodeSpec("wheel_loading", "    车轮载荷与构件寻优 (Wheel Deck Opt)", "wheel_parent"),
        NavNodeSpec("acc_parent", "  船舶运动与加速度 (Motions & Acc)", "cat_special", True, "node_acc"),
        NavNodeSpec("acceleration", "    运动响应与工况加速度 (Acceleration)", "acc_parent"),
        NavNodeSpec("special_hull_parent", "  专项船体结构 (Special Hull Structures)", "cat_special", True, "node_special_hull"),
        NavNodeSpec("special_stem_breasthook", "    首柱与制荡隔板 (Stem & Breasthook)", "special_hull_parent"),
        NavNodeSpec("special_propeller_post", "    螺旋桨柱与轴包 (Propeller Post)", "special_hull_parent"),
        NavNodeSpec("special_sea_chest", "    海底门箱 (Sea Chest)", "special_hull_parent"),
        NavNodeSpec("special_thruster_tunnel", "    侧推器筒体 (Thruster Tunnel)", "special_hull_parent"),
        NavNodeSpec("special_machinery_foundation", "    机械基座 (Machinery Foundation)", "special_hull_parent"),
        NavNodeSpec("special_box_cooler", "    箱式冷却器 (Box Cooler)", "special_hull_parent"),
        NavNodeSpec("special_berthing_impact", "    靠泊撞击加强 (Berthing Impact)", "special_hull_parent"),
        NavNodeSpec("special_wave_breaker", "    破浪板 (Wave Breakers)", "special_hull_parent"),
        NavNodeSpec("cat_welding", " 船体结构焊接规范 (Welding Pt.3 Ch.13)", "", True, "node_welding"),
        NavNodeSpec("weld_parent", "  焊接综合校核 (Welding Design & Check)", "cat_welding", True, "node_weld_main"),
        NavNodeSpec("dnv_weld_general", "    常规角焊缝 (General Fillet)", "weld_parent"),
        NavNodeSpec("dnv_weld_stiffener_psm", "    PSM相交连接 (Stiffener-PSM)", "weld_parent"),
        NavNodeSpec("dnv_weld_direct_calc", "    焊缝应力直接计算 (Direct Calc)", "weld_parent"),
        NavNodeSpec("dnv_weld_special_details", "    专项构件构造 (Special Details)", "weld_parent"),
        NavNodeSpec("dnv_weld_joint_decision", "    焊缝形式计算 (Joint Type)", "weld_parent"),
    ])


# ============================================================================
# 中央响应式数据通信总线 (ShipDataBus 2.0)
# ============================================================================
class ShipDataBus:
    """
    中央响应式数据总线 (ShipDataBus 2.0):
      1. 负责主界面与所有子模块的双向数据传递与母型船参数广播
      2. 提供基于发布-订阅模式的事件总线 (Pub/Sub EventBus: subscribe / publish)
      3. 提供计算结果缓存池 (_results_cache) 与跨模块数据流管道 (get_pipeline_data)
      4. 解耦 UI 依赖：当上游数据未就绪时，支持通过纯算法引擎静默求值，绝不抛 None 异常！
    """

    def __init__(self, app: Any = None):
        self.app = app
        self._current_params: GlobalShipParameters = GlobalShipParameters()
        self._results_cache: Dict[str, Dict[str, Any]] = {}
        self._subscribers: Dict[str, List[Callable[[Any], None]]] = defaultdict(list)

    # === 1. 事件发布-订阅机制 (Pub/Sub EventBus) ===
    def subscribe(self, event_name: str, handler: Callable[[Any], None]) -> None:
        """订阅事件"""
        if handler not in self._subscribers[event_name]:
            self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: Callable[[Any], None]) -> None:
        """取消订阅事件"""
        if handler in self._subscribers[event_name]:
            self._subscribers[event_name].remove(handler)

    def publish(self, event_name: str, data: Any = None) -> None:
        """广播发布事件，通知所有订阅者"""
        for handler in list(self._subscribers.get(event_name, [])):
            try:
                handler(data)
            except Exception as e:
                print(f"[事件总线错误] 执行事件 {event_name} 处理器异常: {e}")

    # === 2. 全局参数管理 ===
    def set_global_params(self, params: Dict[str, Any]):
        """更新总线持有的全局船体参数，并向全系统广播 GLOBAL_PARAMS_CHANGED 事件"""
        self._current_params = GlobalShipParameters.from_dict(params)
        self.publish(EventType.GLOBAL_PARAMS_CHANGED, params)

    def get_global_params(self) -> GlobalShipParameters:
        """获取当前全局船型参数"""
        return self._current_params

    # === 3. 计算结果缓存与跨模块管道 (Dataflow Pipeline) ===
    def store_result(self, module_key: str, result: Dict[str, Any]) -> None:
        """存储模块的最新计算结果，并广播 MODULE_CALCULATED 事件"""
        if isinstance(result, dict):
            self._results_cache[module_key] = dict(result)
            self.publish(EventType.MODULE_CALCULATED, {"module_key": module_key, "result": result})

    def get_pipeline_data(self, pipeline_path: str, default: Any = None) -> Any:
        """
        根据管道路径跨模块获取上游计算数据 (格式: 'module_key.field_name' 或 'module_key')
        如果上游尚未计算，则自动按需触发静默求值并缓存！
        示例:
            bus.get_pipeline_data('bow_impact.P_FB')
            bus.get_pipeline_data('bottom_slam_pressure.P_SL')
        """
        if not pipeline_path:
            return default

        parts = pipeline_path.split(".", 1)
        mod_key = parts[0]
        field_key = parts[1] if len(parts) > 1 else None

        # 1. 优先查缓存
        if mod_key in self._results_cache:
            mod_res = self._results_cache[mod_key]
            if field_key is None:
                return mod_res
            if field_key in mod_res:
                return mod_res[field_key]

        # 2. 缓存未命中，触发按需静默求值
        res = self.get_module_result(mod_key, auto_compute=True)
        if isinstance(res, dict):
            self._results_cache[mod_key] = res
            if field_key is None:
                return res
            return res.get(field_key, default)

        return default

    # === 4. 模块参数同步与结果获取 ===
    def sync_module(self, module_instance: Any, page_key: str, params: Dict[str, Any]) -> None:
        """
        统一同步单个模块的全局参数：
          - 优先调用模块自身的 sync_global_params 接口 (标准化 IShipCalcModule 协议)
          - 若未实现，则调用注册表对应的兼容适配器 (支持复合模块与独立模块)
        """
        if module_instance is None:
            return

        # 1. 优先调用标准规范接口
        if hasattr(module_instance, "sync_global_params"):
            try:
                module_instance.sync_global_params(params)
                return
            except Exception as e:
                print(f"[数据总线错误] 模块 {page_key} 自身 sync_global_params 异常: {e}")

        # 2. 回退到注册表兼容适配器 (支持按 child_key 解析)
        meta = ModuleRegistry.get_by_child_key(page_key) or ModuleRegistry.get(page_key)
        if meta and meta.sync_func:
            try:
                meta.sync_func(module_instance, params)
            except Exception as e:
                print(f"[数据总线错误] 适配器同步模块 {page_key} 参数异常: {e}")

    def get_module_result(self, module_key: str, auto_compute: bool = True) -> Any:
        """
        获取指定模块的计算结果 (核心特性: 自动解决延迟加载依赖)
        优先从 UI 获取，若 UI 未渲染则支持纯算法引擎静默计算，绝不抛 None 异常！
        """
        # 1. 优先检查已实例化的 UI 页面
        inst = getattr(self.app, "ensure_module_instance", lambda k: None)(module_key) if self.app else None
        if inst is None and self.app:
            meta = ModuleRegistry.get_by_child_key(module_key) or ModuleRegistry.get(module_key)
            if meta and meta.attr_name:
                inst = getattr(self.app, meta.attr_name, None)

        if inst is not None:
            res = getattr(inst, "last_result", None)
            if (res is None or not res) and hasattr(inst, "get_last_result"):
                res = inst.get_last_result()
            if (res is None or not res) and auto_compute and hasattr(inst, "calculate"):
                try:
                    inst.calculate()
                    res = getattr(inst, "last_result", None) or getattr(inst, "_last_result", None)
                except Exception as e:
                    print(f"[数据总线警告] 自动触发 UI 模块 {module_key} 计算失败: {e}")
            if res:
                self.store_result(module_key, res)
                return res

        # 2. 如果尚未实例化 UI 或处于纯计算环境，直接由算法引擎静默求值
        if auto_compute:
            try:
                from core import ShipCalcEngine
                eng = ShipCalcEngine(**self._current_params.to_dict())
                res = eng.calculate(module_key)
                if res:
                    self.store_result(module_key, res)
                    return res
            except Exception:
                pass

        return self._results_cache.get(module_key)
