"""
船舶结构计算统一中央注册表 (Unified Central Registry)
=============================================================================
三端统一 Single Source of Truth (SSOT):
  1. Web UI 端: 动态生成单模块与批量下拉菜单 (<select> / <optgroup>)、表单字段元数据 (MODULE_DEFAULTS)、API 路由元数据；
  2. Batch / Engine 端: 驱动 BatchProcessor 的支持模块列表 PRIMARY_MODULES、计算函数绑定与多行标准 Excel 模板数据；
  3. Agent / MCP 端: 自动生成大模型 Function Calling JSON Schema (DeepSeek / OpenAI) 与标准 MCP (JSON-RPC) Tools 规范，
     支持从母型船档案 ShipContext 黑板自动省参注入 (L, B, D, T_sc, Cb, V, fr 等)。
"""

import os
import sys
import math
import inspect
import logging
import re
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Callable, Union, get_type_hints, get_origin, get_args

logger = logging.getLogger("ShipCalcRegistry")

AUTO_INJECT_KEYS = {"L", "B", "D", "T_sc", "T_SC", "T_lc", "T_bal", "T_F", "Cb", "V", "fr", "k", "ReH"}
MAIN_DIM_KEYS = {"L", "B", "D", "T_sc", "T_SC", "T_lc", "T_bal", "T_F", "Cb", "V"}


@dataclass
class NavNodeSpec:
    """导航树节点声明式元数据（统一管理分类父节点与功能叶子节点）"""
    iid: str
    text: str
    parent_iid: str = ""
    open_by_default: bool = True
    app_attr: Optional[str] = None


@dataclass
class ModuleMeta:
    id: str
    title: str
    category: str = "通用规范计算"
    calc_func_name: str = ""
    endpoint: str = ""
    rule_ref: str = ""
    description: str = ""
    fields: List[Dict[str, Any]] = field(default_factory=list)
    agent_extra_fields: List[Dict[str, Any]] = field(default_factory=list) # Agent 一体化工具专属扩展字段 (Web/Batch表单不展示)
    sample_data: List[Dict[str, Any]] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)
    # === Agent / MCP 专属元数据 ===
    agent_tool_name: Optional[str] = None          # 暴露给 Agent/MCP 的标准工具名，如 "calculate_bottom_slamming"
    agent_category: Optional[str] = None           # 供 ToolRouter 目录树分类展示
    keywords: List[str] = field(default_factory=list) # 供 ToolRouter 检索打分
    auto_inject: List[str] = field(default_factory=list) # 允许从 ShipContext 黑板自动注入的主尺度列表
    expose_to_agent: bool = True                   # 控制该模块是否直接作为独立工具暴露给 Agent/MCP
    agent_calc_func_name: Optional[str] = None     # Agent 增强版计算方法名

    # === 【统一 SSOT 架构】桌面 GUI 导航与视图元数据 ===
    parent_nav: Optional[str] = None                         # 导航树父节点 iid (如 "bow_parent")
    ui_class: Optional[Any] = None                           # 定制 UI 控件类 (如 BowImpactFrame)
    module_class: Optional[Any] = None                       # 兼容旧版命名
    attr_name: Optional[str] = None                          # 挂载在主窗口上的属性名 (如 "bow_impact_ui")
    sync_func: Optional[Callable[[Any, Dict[str, Any]], None]] = None # 船型参数同步适配器
    is_compound: bool = False                                # 是否为多选项卡复合模块 (如 min_thickness_cal)
    child_keys: List[str] = field(default_factory=list)      # 复合模块内部子页面
    select_child_func: Optional[Callable[[Any, str], None]] = None # 切换子选项卡回调
    factory: Optional[Callable[[Any, Any], Any]] = None      # 宿主感知型页面工厂
    calc_func: Optional[Callable[..., Any]] = None           # 纯算法函数直接引用
    society: Optional[str] = None                           # 归属船级社 (DNV, ABS, CCS 等)
    requires: List[str] = field(default_factory=list)        # 依赖的上游计算数据管道 (如 ["bow_impact.P_FB"])

    def __post_init__(self):
        if not self.calc_func_name:
            self.calc_func_name = f"calc_{self.id}"
        if not self.endpoint:
            self.endpoint = f"/api/v1/dnv/{self.id}"
        if not self.attr_name:
            self.attr_name = f"{self.id}_ui"
        if self.ui_class is None and self.module_class is not None:
            self.ui_class = self.module_class
        elif self.module_class is None and self.ui_class is not None:
            self.module_class = self.ui_class

    @property
    def key(self) -> str:
        """兼容旧版 ModuleMetadata.key 属性"""
        return self.id

    @key.setter
    def key(self, val: str):
        self.id = val

    def get_web_fields(self) -> List[Dict[str, Any]]:
        """获取供 Web UI / 单步路由 / 批量处理器使用的基础表单字段（过滤掉 agent_only 标记）"""
        return [f for f in self.fields if not f.get("agent_only", False)]

    def get_agent_fields(self) -> List[Dict[str, Any]]:
        """获取供 Agent/MCP 一体化工具使用的全量字段 (基础 fields + agent_extra_fields)"""
        res = list(self.fields)
        if self.agent_extra_fields:
            res.extend(self.agent_extra_fields)
        return res

    def get_module_class(self) -> Any:
        """
        获取页面类或工厂：
          1. 若指定定制 UI 类或延迟加载 loader，按需实例化；
          2. 若存在 factory 则直接使用 factory；
          3. 若未手写 UI，自动采用 DynamicFormPage 通用动态表单工厂 (方案 A)
        """
        cls_obj = self.ui_class if self.ui_class is not None else self.module_class
        if callable(cls_obj) and not isinstance(cls_obj, type):
            try:
                cls_obj = cls_obj()
                self.ui_class = cls_obj
                self.module_class = cls_obj
                return cls_obj
            except Exception as e:
                logger.warning(f"模块 {self.id} 延迟加载失败: {e}")
                return None
        if cls_obj is not None:
            return cls_obj
        if self.factory is not None:
            return self.factory

        # 方案 A: 自动生成通用表单页面工厂
        try:
            try:
                from apps.desktop_gui.dynamic_form import DynamicFormPage
            except ImportError:
                from dynamic_form_page import DynamicFormPage
            def _dynamic_form_factory(parent, app=None):
                eng = getattr(app, "engine", None) if app else None
                return DynamicFormPage(parent, meta=self, engine=eng)
            self.factory = _dynamic_form_factory
            return self.factory
        except Exception as e:
            logger.warning(f"自动创建 DynamicFormPage 工厂失败: {e}")
            return None


class UnifiedRegistry:
    """船舶计算核心统一注册表 (Single Source of Truth, SSOT)"""

    def __init__(self):
        self._modules: Dict[str, ModuleMeta] = {}
        self._alias_map: Dict[str, str] = {}
        self._categories: List[str] = []
        self._nav_nodes: List[NavNodeSpec] = []
        self._child_map: Dict[str, str] = {}
        self._attr_map: Dict[str, str] = {}

    def register(self, meta: ModuleMeta) -> ModuleMeta:
        """注册计算模块 (支持无缝合并与丰富已有元数据)"""
        existing = self.get_module(meta.id)
        if existing and existing is not meta:
            # 丰富已有模块的 GUI / 算法元数据，不覆盖已有非空配置
            for attr in [
                "parent_nav", "ui_class", "module_class", "attr_name",
                "sync_func", "is_compound", "child_keys", "select_child_func",
                "factory", "calc_func", "title", "rule_ref", "description"
            ]:
                new_v = getattr(meta, attr, None)
                if new_v is not None and getattr(existing, attr, None) is None:
                    setattr(existing, attr, new_v)
            if meta.is_compound and meta.child_keys:
                existing.is_compound = True
                existing.child_keys = list(set(existing.child_keys + meta.child_keys))
                for ck in existing.child_keys:
                    self._child_map[ck] = existing.id
            if meta.attr_name:
                self._attr_map[meta.attr_name] = existing.id
                if not existing.attr_name:
                    existing.attr_name = meta.attr_name
            return existing

        self._modules[meta.id] = meta
        if meta.category and meta.category not in self._categories:
            self._categories.append(meta.category)

        # 映射子选项卡键与挂载属性名
        if meta.is_compound and meta.child_keys:
            for ck in meta.child_keys:
                self._child_map[ck] = meta.id
        if meta.attr_name:
            self._attr_map[meta.attr_name] = meta.id

        # 注册别名映射 (支持小写容错与 calc_ / calculate_ 前缀)
        clean_id = meta.id.lower()
        self._alias_map[clean_id] = meta.id
        self._alias_map[f"calc_{clean_id}"] = meta.id
        self._alias_map[f"calculate_{clean_id}"] = meta.id
        for alias in meta.aliases:
            clean_alias = alias.lower()
            self._alias_map[clean_alias] = meta.id
            self._alias_map[f"calc_{clean_alias}"] = meta.id
            self._alias_map[f"calculate_{clean_alias}"] = meta.id

        # 若存在 agent_tool_name，也映射其别名到 meta.id
        if meta.agent_tool_name:
            clean_agent_name = meta.agent_tool_name.lower()
            self._alias_map[clean_agent_name] = meta.id
            if clean_agent_name.startswith("calculate_"):
                self._alias_map[clean_agent_name[10:]] = meta.id
                self._alias_map[f"calc_{clean_agent_name[10:]}"] = meta.id
            elif clean_agent_name.startswith("calc_"):
                self._alias_map[clean_agent_name[5:]] = meta.id
                self._alias_map[f"calculate_{clean_agent_name[5:]}"] = meta.id

        return meta

    def register_nav_nodes(self, nodes: List[NavNodeSpec]):
        """注册导航树拓扑结构节点"""
        existing_iids = {n.iid for n in self._nav_nodes}
        for node in nodes:
            if node.iid not in existing_iids:
                self._nav_nodes.append(node)
                existing_iids.add(node.iid)

    def populate_treeview(self, nav_tree: Any, app: Any = None) -> None:
        """根据声明式元数据自动填充 Tkinter / ttk Treeview"""
        import tkinter as tk
        inserted = set()
        pending = list(self._nav_nodes)
        while pending:
            deferred = []
            inserted_this_pass = False
            for node in pending:
                if node.parent_iid and node.parent_iid not in inserted:
                    deferred.append(node)
                    continue
                node_id = nav_tree.insert(
                    node.parent_iid,
                    tk.END,
                    iid=node.iid,
                    text=node.text,
                    open=node.open_by_default,
                )
                inserted.add(node.iid)
                inserted_this_pass = True
                if app is not None and node.app_attr:
                    setattr(app, node.app_attr, node_id)
            if not inserted_this_pass:
                for node in deferred:
                    node_id = nav_tree.insert("", tk.END, iid=node.iid, text=node.text, open=node.open_by_default)
                    inserted.add(node.iid)
                    if app is not None and node.app_attr:
                        setattr(app, node.app_attr, node_id)
                break
            pending = deferred

        # 收集所有已挂载至导航树的模块真实 ID 及别名，彻底避免因别名/主键不同导致的重复插入
        inserted_module_ids = set()
        for iid in inserted:
            inserted_module_ids.add(iid)
            m = self.get_module(iid)
            if m:
                inserted_module_ids.add(m.id)
                for a in getattr(m, "aliases", []):
                    inserted_module_ids.add(a)

        # 自动挂载声明了 parent_nav 且尚未出现在导航树中的独立模块
        for key, meta in self._modules.items():
            already_inserted = (
                key in inserted
                or key in inserted_module_ids
                or meta.id in inserted_module_ids
                or any(a in inserted_module_ids for a in getattr(meta, "aliases", []))
            )
            if not meta.is_compound and not already_inserted and meta.parent_nav:
                parent = meta.parent_nav if meta.parent_nav in inserted else ""
                indent = "    " if parent else "  "
                clean_title = re.sub(r"^[^\w\(\)\[\]]+", "", meta.title).strip()
                nav_tree.insert(parent, tk.END, iid=key, text=f"{indent}{clean_title}")
                inserted.add(key)
                inserted_module_ids.add(key)
                inserted_module_ids.add(meta.id)

    def get(self, key: str) -> Optional[ModuleMeta]:
        """根据 ID、别名或 child_key 获取模块元数据 (兼容 ModuleRegistry.get)"""
        meta = self.get_module(key)
        if meta:
            return meta
        parent_id = self._child_map.get(key)
        if parent_id:
            return self.get_module(parent_id)
        return None

    def get_by_child_key(self, child_key: str) -> Optional[ModuleMeta]:
        """根据子选项卡键获取其归属的复合模块元数据"""
        parent_id = self._child_map.get(child_key)
        if parent_id:
            return self.get_module(parent_id)
        return None

    def get_by_attr(self, attr_name: str) -> Optional[ModuleMeta]:
        """根据主窗口属性名获取模块元数据"""
        mod_id = self._attr_map.get(attr_name)
        if mod_id:
            return self.get_module(mod_id)
        for meta in self._modules.values():
            if meta.attr_name == attr_name:
                return meta
        return None

    def get_all(self) -> Dict[str, ModuleMeta]:
        """获取所有模块字典 (兼容 ModuleRegistry.get_all)"""
        return self._modules

    def get_module(self, id_or_alias: str) -> Optional[ModuleMeta]:
        """根据模块 ID 或别名获取模块元数据"""
        if not id_or_alias:
            return None
        cleaned = str(id_or_alias).strip().lower()
        real_id = self._alias_map.get(cleaned, cleaned)
        return self._modules.get(real_id)

    def get_all_modules(self) -> List[ModuleMeta]:
        """获取所有已注册的模块列表"""
        return list(self._modules.values())

    def get_agent_modules(self) -> List[ModuleMeta]:
        """获取所有暴露给 Agent/MCP 的模块 (去重后正好 32 个)"""
        return [m for m in self._modules.values() if m.expose_to_agent]

    def get_primary_modules(self) -> List[str]:
        """获取所有规范主模块 ID 列表 (供 BatchProcessor.PRIMARY_MODULES 使用)"""
        return list(self._modules.keys())

    def get_categories(self) -> List[Dict[str, Any]]:
        """按规范章节组织模块树形结构"""
        grouped: Dict[str, List[ModuleMeta]] = {c: [] for c in self._categories}
        for m in self._modules.values():
            if m.category in grouped:
                grouped[m.category].append(m)
            else:
                grouped.setdefault(m.category, []).append(m)

        return [
            {
                "category": cat_name,
                "modules": [
                    {
                        "id": m.id,
                        "title": m.title,
                        "endpoint": m.endpoint,
                        "rule_ref": m.rule_ref
                    }
                    for m in mods
                ]
            }
            for cat_name, mods in grouped.items()
        ]

    def to_web_module_defaults(self) -> Dict[str, Any]:
        """生成供 Web UI 前端直接使用的 MODULE_DEFAULTS 字典"""
        defaults = {}
        for m in self._modules.values():
            defaults[m.id] = {
                "endpoint": m.endpoint,
                "fields": m.get_web_fields()
            }
        return defaults

    def render_select_options_html(self, selected_id: Optional[str] = None) -> str:
        """
        生成适用于 Web UI 的 <select> 内部 <optgroup> 与 <option> HTML 代码
        确保单工况与多工况下拉框选项 100% 自动对齐
        """
        html_parts = []
        grouped = self.get_categories()
        for cat in grouped:
            html_parts.append(f'              <optgroup label="{cat["category"]}">')
            for m in cat["modules"]:
                is_selected = ' selected' if (selected_id and m["id"] == selected_id) else ''
                html_parts.append(f'                <option value="{m["id"]}"{is_selected}>{m["title"]}</option>')
            html_parts.append('              </optgroup>')
        return "\n".join(html_parts)

    def get_calc_func(self, engine: Any, module_name: str, use_agent_func: bool = False) -> Callable:
        """从计算引擎实例解析并绑定模块对应的计算方法"""
        meta = self.get_module(module_name)
        if not meta:
            available = ", ".join(self.get_primary_modules())
            raise ValueError(f"未知的规范模块 '{module_name}'，当前注册的可用模块包括: {available}")

        func_name = meta.agent_calc_func_name if (use_agent_func and meta.agent_calc_func_name) else meta.calc_func_name
        if not hasattr(engine, func_name):
            # 降级尝试基础 calc_func_name
            if hasattr(engine, meta.calc_func_name):
                func_name = meta.calc_func_name
            else:
                raise AttributeError(f"引擎 {engine.__class__.__name__} 未实现计算方法: {func_name}")

        return getattr(engine, func_name)

    def get_sample_template_data(self, module_name: str) -> List[Dict[str, Any]]:
        """获取用于导出 Excel/CSV 空白模板与示例数据的样本行列表"""
        meta = self.get_module(module_name)
        if not meta:
            return []
        if meta.sample_data:
            return meta.sample_data

        # 若未提供显式 sample_data，则从 fields 自动合成 2 行基准测试样本
        row1 = {}
        row2 = {}
        for f in meta.get_web_fields():
            if "sectionHeader" in f or "key" not in f:
                continue
            k = f["key"]
            val = f.get("val")
            row1[k] = val
            if isinstance(val, (int, float)):
                row2[k] = round(val * 1.1, 2) if val != 0 else 1.0
            else:
                row2[k] = val
        return [row1, row2]

    def get_agent_tools_schema(self) -> List[Dict[str, Any]]:
        """生成供大模型 (DeepSeek / OpenAI) 调用的 Function Calling Schemas (去重后正好 32 个)"""
        from core.engine import ShipCalcEngine
        schemas = []
        for m in self.get_agent_modules():
            properties = {}
            required = []

            tool_name = m.agent_tool_name or f"calculate_{m.id}"
            calc_fn_name = m.agent_calc_func_name or m.calc_func_name
            engine_fn = getattr(ShipCalcEngine, calc_fn_name, getattr(ShipCalcEngine, m.calc_func_name, None))
            sig_params = inspect.signature(engine_fn).parameters if engine_fn else {}

            for f in m.get_agent_fields():
                if "sectionHeader" in f or "key" not in f:
                    continue
                k = f["key"]
                label = f.get("label", k)
                val = f.get("val")
                ftype = f.get("type", "number")

                if ftype == "number":
                    json_type = "number"
                elif ftype == "select":
                    json_type = "string"
                elif ftype == "boolean":
                    json_type = "boolean"
                else:
                    json_type = "string"

                prop_def: Dict[str, Any] = {
                    "type": json_type,
                    "description": label
                }

                # 判定必填项
                is_sig_req = (k in sig_params and sig_params[k].default == inspect.Parameter.empty)
                is_optional_actual = (
                    "actual" in k.lower()
                    or "act" in k.lower()
                    or "off" in k.lower()
                    or "provided" in k.lower()
                    or "manual_" in k.lower()
                    or "可选" in label
                    or "选填" in label
                    or "留空" in label
                )
                is_core_input = k in {
                    "P_FB", "P_SL", "P_SS", "P_slh_l", "P_slh_t", "Q", "P_S", "P_o",
                    "x", "y", "z", "X", "s", "b", "a", "sw", "hw", "tw", "d", "d_opening",
                    "hstf", "section_modulus", "spacing", "head", "l_slh", "b_slh", "H_tk",
                    "profile_type", "phi_w_deg"
                }
                is_field_req = (
                    bool(f.get("required", False))
                    or bool(f.get("must_confirm", False))
                    or is_sig_req
                    or (is_core_input and not is_optional_actual)
                )

                if is_field_req:
                    if k not in required:
                        required.append(k)
                elif k in MAIN_DIM_KEYS:
                    # 主尺度避免在 Schema 里输出类似 "default": 200.0，以防诱导大模型未确认船长就直接计算
                    pass
                elif val is not None:
                    prop_def["default"] = val
                else:
                    inject_list = m.auto_inject if m.auto_inject else AUTO_INJECT_KEYS
                    if k not in inject_list and k not in required:
                        required.append(k)

                properties[k] = prop_def

            desc = f"{m.description or m.title} ({m.rule_ref})。{m.description or m.title}" if m.rule_ref else (m.description or m.title)
            schemas.append({
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": desc,
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": required
                    }
                }
            })
        return schemas

    def get_mcp_tools(self) -> List[Dict[str, Any]]:
        """生成符合 Model Context Protocol (MCP) 标准的工具列表"""
        mcp_tools = []
        for s in self.get_agent_tools_schema():
            fn = s["function"]
            mcp_tools.append({
                "name": fn["name"],
                "description": fn["description"],
                "inputSchema": fn["parameters"]
            })
        return mcp_tools

    def audit_module_integrity(self, engine: Any = None) -> List[Dict[str, Any]]:
        """
        全量模块注册完整性与双向对齐审计自检工具。
        检查项：
          1. calc_func_name / agent_calc_func_name 在 ShipCalcEngine 中是否存在；
          2. 引擎方法签名中的核心参数，是否在 ModuleMeta.fields 中显式注册；
          3. 是否存在必须向工程师确认的关键设计量 (如 profile_type, phi_w_deg) 漏项。
        """
        if engine is None:
            from core.engine import ShipCalcEngine
            engine = ShipCalcEngine()

        issues = []
        for mod_id, meta in self._modules.items():
            func_name = meta.agent_calc_func_name or meta.calc_func_name
            engine_fn = getattr(engine, func_name, None)
            if not engine_fn:
                issues.append({"level": "ERROR", "module": mod_id, "message": f"未在引擎中找到计算方法: {func_name}"})
                continue

            try:
                sig = inspect.signature(engine_fn)
                registered_keys = {f["key"].lower() for f in meta.fields if "key" in f}
                if meta.agent_extra_fields:
                    registered_keys.update(f["key"].lower() for f in meta.agent_extra_fields if "key" in f)

                for p_name, param in sig.parameters.items():
                    if p_name in ("self", "kwargs", "args", "context"):
                        continue
                    if param.default == inspect.Parameter.empty and p_name.lower() not in registered_keys:
                        issues.append({
                            "level": "WARNING",
                            "module": mod_id,
                            "message": f"核心必填参数 '{p_name}' 未在 fields 中显式注册"
                        })
            except Exception as e:
                issues.append({"level": "WARNING", "module": mod_id, "message": f"反射签名检查失败: {e}"})

        return issues

    def execute_tool(
        self,
        engine: Any = None,
        tool_name: str = "",
        arguments: Dict[str, Any] = None,
        context: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        统一执行入口，支持母型船黑板 (ShipContext) 自动注入主尺度与容错清洗
        """
        if engine is None:
            from core.engine import ShipCalcEngine
            engine = ShipCalcEngine()

        cleaned_name = str(tool_name).strip()
        mod_id = cleaned_name
        if mod_id.startswith("calculate_"):
            mod_id = mod_id[10:]
        elif mod_id.startswith("calc_"):
            mod_id = mod_id[5:]

        meta = self.get_module(mod_id) or self.get_module(cleaned_name)
        if not meta:
            return {"status": "error", "message": f"未注册的计算工具: {tool_name}"}

        # 判断是否为 Agent/MCP 调用或要求综合白盒输出
        is_agent_call = (
            cleaned_name.startswith("calculate_")
            or cleaned_name == meta.agent_tool_name
            or context is not None
        )
        calc_func = self.get_calc_func(engine, meta.id, use_agent_func=is_agent_call)
        sig = inspect.signature(calc_func)
        func_params = sig.parameters
        has_var_keyword = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in func_params.values())

        args = dict(arguments or {})

        # 0. 常见跨端参数别名双向对齐
        alias_pairs = [
            ("l", "l_bdg"),
            ("hw", "h_w"),
            ("ho", "h_o"),
            ("t_provided_gross", "t_actual_gross"),
            ("L", "L_ship"),
            ("B", "B_ship"),
            ("D", "D_ship"),
            ("T_sc", "T_SC"),
            ("b", "b_panel"),
            ("a", "a_panel"),
        ]
        for a1, a2 in alias_pairs:
            if a1 in args and a2 in func_params and a2 not in args:
                args[a2] = args[a1]
            elif a2 in args and a1 in func_params and a1 not in args:
                args[a1] = args[a2]

        # 1. 主尺度省参自动从黑板注入
        inject_keys = set(meta.auto_inject) if meta.auto_inject else AUTO_INJECT_KEYS
        if context:
            for p_name in inject_keys:
                target_fp = None
                if p_name in func_params:
                    target_fp = p_name
                else:
                    for fp in func_params:
                        if fp.lower() == p_name.lower():
                            target_fp = fp
                            break
                if target_fp or has_var_keyword:
                    target_key = target_fp or p_name
                    if target_key not in args or args[target_key] is None or args[target_key] == "":
                        if hasattr(context, "get_dim"):
                            dim_val = context.get_dim(p_name)
                            if dim_val is None:
                                dim_val = context.get_dim(target_key)
                            if dim_val is not None:
                                args[target_key] = dim_val
                                logger.info(f"[{meta.id}] 从 ShipContext 自动注入母型船参数 {target_key}={dim_val}")

        # 2. 严格按函数签名过滤冗余参数，杜绝 TypeError
        if not has_var_keyword:
            filtered_args = {}
            for k, v in args.items():
                if k in func_params:
                    filtered_args[k] = v
                else:
                    matched = None
                    for fp in func_params:
                        if fp.lower() == k.lower():
                            matched = fp
                            break
                    if matched:
                        filtered_args[matched] = v
            args = filtered_args

        # 3. 如果传入了新的核心主尺度，同步更新黑板
        if context:
            core_keys = {"L", "B", "D", "T_sc", "T_lc", "T_bal", "Cb", "V", "k"}
            updates = {k: args[k] for k in core_keys if k in args and args[k] is not None}
            if updates and hasattr(context, "update_dims"):
                context.update_dims(updates)

        try:
            res = calc_func(**args)
            # 5. 自动提取核心中间量写入黑板缓存 (供后续步骤自动复用)
            if context and isinstance(res, dict) and hasattr(context, "cache_val"):
                if "pressure_results" in res and isinstance(res["pressure_results"], dict):
                    for pk, pv in res["pressure_results"].items():
                        context.cache_val(pk, pv)
                        if pk.endswith("_kPa"):
                            context.cache_val(pk[:-4], pv)
                if "ship_motions" in res and isinstance(res["ship_motions"], dict):
                    for mk, mv in res["ship_motions"].items():
                        context.cache_val(mk, mv)
            return res
        except TypeError as te:
            return {"status": "error", "message": f"规范计算参数错误: {te}", "arguments": args}
        except Exception as e:
            return {"status": "error", "message": f"规范计算执行失败: {str(e)}", "arguments": args}


# 全局单例注册表
REGISTRY = UnifiedRegistry()


def register_calc_module(
    id: str,
    title: str,
    category: str,
    calc_func_name: str = "",
    endpoint: str = "",
    rule_ref: str = "",
    description: str = "",
    fields: Optional[List[Dict[str, Any]]] = None,
    agent_extra_fields: Optional[List[Dict[str, Any]]] = None,
    sample_data: Optional[List[Dict[str, Any]]] = None,
    aliases: Optional[List[str]] = None,
    agent_tool_name: Optional[str] = None,
    agent_category: Optional[str] = None,
    keywords: Optional[List[str]] = None,
    auto_inject: Optional[List[str]] = None,
    expose_to_agent: bool = True,
    agent_calc_func_name: Optional[str] = None,
    # === GUI 扩展参数 ===
    parent_nav: Optional[str] = None,
    ui_class: Optional[Any] = None,
    module_class: Optional[Any] = None,
    attr_name: Optional[str] = None,
    sync_func: Optional[Callable[[Any, Dict[str, Any]], None]] = None,
    is_compound: bool = False,
    child_keys: Optional[List[str]] = None,
    select_child_func: Optional[Callable[[Any, str], None]] = None,
    factory: Optional[Callable[[Any, Any], Any]] = None,
    calc_func: Optional[Callable[..., Any]] = None,
    requires: Optional[List[str]] = None,
) -> ModuleMeta:
    """供新旧模块一键注册的统一函数与装饰器入口 (全端统一 SSOT)"""
    if not calc_func_name:
        calc_func_name = f"calc_{id}"
    if not endpoint:
        endpoint = f"/api/v1/dnv/{id}"
    if not attr_name:
        attr_name = f"{id}_ui"

    meta = ModuleMeta(
        id=id,
        title=title,
        category=category,
        calc_func_name=calc_func_name,
        endpoint=endpoint,
        rule_ref=rule_ref,
        description=description,
        fields=fields or [],
        agent_extra_fields=agent_extra_fields or [],
        sample_data=sample_data or [],
        aliases=aliases or [],
        agent_tool_name=agent_tool_name,
        agent_category=agent_category,
        keywords=keywords or [],
        auto_inject=auto_inject or [],
        expose_to_agent=expose_to_agent,
        agent_calc_func_name=agent_calc_func_name,
        parent_nav=parent_nav,
        ui_class=ui_class or module_class,
        module_class=module_class or ui_class,
        attr_name=attr_name,
        sync_func=sync_func,
        is_compound=is_compound,
        child_keys=child_keys or [],
        select_child_func=select_child_func,
        factory=factory,
        calc_func=calc_func,
        requires=requires or [],
    )
    return REGISTRY.register(meta)


def _extract_doc_params(doc: Optional[str]) -> Dict[str, Dict[str, str]]:
    """
    从函数 docstring 中提取参数说明、中文名与单位
    支持 Google 风格 (Args:)、Sphinx 风格 (:param x: ...) 与标准工程标注
    例如:
        :param wave_height: 设计浪高 (m)
        :param plate_loc: 安装层甲板 [A-Deck, B-Deck]
    """
    if not doc:
        return {}
    params_info = {}
    lines = doc.splitlines()
    for line in lines:
        line = line.strip()
        # 匹配 :param name: 或 - name: 或 name:
        match = re.search(r'(?::param\s+(\w+):|^\s*(\w+)\s*:\s*)(.+)$', line)
        if match:
            p_name = match.group(1) or match.group(2)
            desc_text = match.group(3).strip()
            # 提取单位，如 (m), [mm], (kN/m²)
            unit = ""
            u_match = re.search(r'[\(\[]([a-zA-Z0-9/°²³_%·\s-]+)[\)\]]', desc_text)
            if u_match:
                unit = u_match.group(1).strip()
            params_info[p_name] = {
                "label": desc_text,
                "unit": unit
            }
    return params_info


def auto_calc_module(
    func: Optional[Callable] = None,
    *,
    id: Optional[str] = None,
    title: Optional[str] = None,
    category: str = "通用规范计算",
    parent_nav: Optional[str] = None,
    rule_ref: str = "",
    description: str = "",
    society: Optional[str] = "DNV",
    agent_tool_name: Optional[str] = None,
    agent_category: Optional[str] = None,
    keywords: Optional[List[str]] = None,
    requires: Optional[List[str]] = None,
    **extra_kwargs
) -> Union[Callable, Any]:
    """
    零 Schema (Zero-Schema) 算法函数自动反射注册装饰器
    =============================================================================
    自动通过 inspect 反射提取函数形参、类型注解 (Type Hints)、默认值与 Docstring，
    全自动生成 fields 列表、识别母型船主尺度 (auto_inject)、生成 UI 控件并注册！
    
    使用示例:
    @auto_calc_module(title="上层建筑防浪壁校核", parent_nav="cat_special")
    def calculate_superstructure(L: float, wave_h: float = 3.5, deck: Literal["A", "B"] = "A"):
        '''
        :param wave_h: 设计波浪高度 (m)
        :param deck: 安装甲板位置
        '''
        return {"status": "PASS", "t_req": 8.0 + 0.4 * wave_h}
    """
    def _decorator(target_func: Callable) -> Callable:
        nonlocal id, title, description, agent_tool_name

        fn_name = target_func.__name__
        computed_id = id
        if not computed_id:
            computed_id = fn_name
            if computed_id.startswith("calculate_"):
                computed_id = computed_id[10:]
            elif computed_id.startswith("calc_"):
                computed_id = computed_id[5:]

        doc = target_func.__doc__ or ""
        doc_summary = doc.strip().splitlines()[0].strip() if doc.strip() else ""
        computed_title = title or (doc_summary or computed_id.replace("_", " ").title())
        computed_desc = description or doc_summary

        doc_params = _extract_doc_params(doc)

        sig = inspect.signature(target_func)
        fields = []
        auto_inject_list = []

        try:
            type_hints = get_type_hints(target_func)
        except Exception:
            type_hints = {}

        # 常用母型船尺度标准默认值映射
        GLOBAL_DEFAULTS = {
            "L": 200.0, "B": 32.2, "D": 18.0, "T_sc": 11.5, "T_lc": 11.5,
            "T_bal": 6.0, "T_F": 4.8, "Cb": 0.80, "V": 14.5, "fr": 1.0,
            "fR": 1.0, "k": 1.0, "ReH": 235.0
        }

        for p_name, param in sig.parameters.items():
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue

            # 1. 检查是否为母型船尺度自动注入字段
            is_global = p_name in AUTO_INJECT_KEYS
            if is_global:
                auto_inject_list.append(p_name)

            # 2. 确定默认值与必填项
            has_default = param.default is not inspect.Parameter.empty
            default_val = param.default if has_default else (GLOBAL_DEFAULTS.get(p_name, 0.0) if is_global else 0.0)
            required = not has_default and not is_global

            # 3. 确定类型与下拉选项
            ann = type_hints.get(p_name, param.annotation)
            origin = get_origin(ann)
            ftype = "number"
            options = None

            if origin is not None and str(origin).endswith("Literal"):
                ftype = "select"
                raw_args = get_args(ann)
                options = [{"label": str(a), "value": a} for a in raw_args]
                if not has_default and raw_args:
                    default_val = raw_args[0]
            elif isinstance(ann, type) and issubclass(ann, bool):
                ftype = "select"
                options = [{"label": "是 (True)", "value": True}, {"label": "否 (False)", "value": False}]
                if not has_default:
                    default_val = False
            elif isinstance(ann, type) and issubclass(ann, int):
                ftype = "integer"
            elif isinstance(ann, type) and issubclass(ann, str):
                ftype = "text"
                if not has_default:
                    default_val = ""
            elif isinstance(default_val, bool):
                ftype = "select"
                options = [{"label": "是 (True)", "value": True}, {"label": "否 (False)", "value": False}]
            elif isinstance(default_val, int):
                ftype = "integer"
            elif isinstance(default_val, str):
                ftype = "text"

            # 4. 提取标签与单位
            p_info = doc_params.get(p_name, {})
            label = p_info.get("label", p_name)
            unit = p_info.get("unit", "")

            field_def = {
                "key": p_name,
                "label": label,
                "val": default_val,
                "type": ftype,
                "required": required,
            }
            if unit:
                field_def["unit"] = unit
            if options:
                field_def["options"] = options

            fields.append(field_def)

        meta = register_calc_module(
            id=computed_id,
            title=computed_title,
            category=category,
            parent_nav=parent_nav,
            rule_ref=rule_ref,
            description=computed_desc,
            fields=fields,
            calc_func=target_func,
            auto_inject=auto_inject_list,
            agent_tool_name=agent_tool_name or f"calculate_{computed_id}",
            agent_category=agent_category,
            keywords=keywords or [computed_id, computed_title],
            requires=requires or [],
            **extra_kwargs
        )
        target_func._module_meta = meta
        return target_func

    if func is not None and callable(func):
        return _decorator(func)
    return _decorator


# =============================================================================
# 全量 36 大规范模块内置集中注册 (包含三端 SSOT 元数据)
# =============================================================================

_m = ModuleMeta(**{'id': 'bow_impact_pressure', 'title': '🏹 艏部外飘冲击压力 P_FB (bow_impact_pressure)', 'category': '🏹 艏部冲击载荷与构件校核 (Bow Impact)', 'calc_func_name': 'calc_bow_impact_pressure', 'endpoint': '/api/v1/dnv/bow_impact/pressure', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [3.1]', 'description': '', 'fields': [{'sectionHeader': '1. 船型主尺度与航行工况'}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'T_sc', 'label': '结构吃水 T_sc (m)', 'val': 11.5, 'required': True}, {'key': 'T_lc', 'label': '营运吃水 T_lc (m)', 'val': 11.5}, {'key': 'V', 'label': '服务航速 V (kn)', 'val': 14.5}, {'key': 'fr', 'label': '航区折减系数 f_R', 'val': '1.0', 'type': 'select', 'options': [{'label': 'R0: 1.0 (无航区折减 / 全球航区)', 'value': '1.0'}, {'label': 'R1: 0.90 (中等折减)', 'value': '0.9'}, {'label': 'R2: 0.80 (近海航区)', 'value': '0.8'}, {'label': 'R3: 0.70 (沿海航区)', 'value': '0.7'}, {'label': 'R4: 0.60 (遮蔽航区)', 'value': '0.6'}, {'label': 'RE: 0.50 (港湾/遮蔽航区)', 'value': '0.5'}]}, {'key': 'fp_type', 'label': '载荷工况评估系数 f_p / f_ps (支持下拉预设或直接输入有效数值如 0.8/1.0)', 'val': '极值海况 (fps = 1.0)', 'type': 'select', 'options': [{'label': '极值海况 (fps = 1.0)', 'value': '极值海况 (fps = 1.0)'}, {'label': '极值海况 & 有航区限制 (fps = fr)', 'value': '极值海况 & 有航区限制 (fps = fr)'}, {'label': '压载水更换工况 (fps = 0.8)', 'value': '压载水更换工况 (fps = 0.8)'}, {'label': '压载水更换工况 & 有航区限制 (fps = 0.8·fr)', 'value': '压载水更换工况 & 有航区限制 (fps = 0.8·fr)'}, {'label': '疲劳评估', 'value': '疲劳评估'}]}, {'sectionHeader': '2. 艏部冲击位置与线型几何'}, {'key': 'ho', 'label': '垂向计算距离 ho (m)', 'val': 2.0}, {'key': 'alpha', 'label': '外板外飘角 α (deg)', 'val': 35.0}, {'key': 'beta', 'label': '水线进入夹角 β (deg)', 'val': 30.0}, {'sectionHeader': '3. 船舶运动与防横摇设置'}, {'key': 'fbk', 'label': '舭龙骨配置 f_BK', 'val': '1.0', 'type': 'select', 'options': [{'label': '设有舭龙骨 (f_BK = 1.0)', 'value': '1.0'}, {'label': '未设舭龙骨 (f_BK = 1.2)', 'value': '1.2'}]}, {'key': 'GM', 'label': '初稳性高 GM (m, 留空或0自动估算 0.07*B)', 'val': 0.0}, {'key': 'kr', 'label': '横摇回转半径 kr (m, 留空或0自动估算 0.39*B)', 'val': 0.0}], 'agent_extra_fields': [{'sectionHeader': '4. 艏部外板板格与材料校核', 'agent_only': True}, {'key': 'member_type', 'label': '构件类型', 'val': 'side_shell', 'type': 'select', 'options': [{'label': '舷侧外板 / 船底 (Side shell)', 'value': 'side_shell'}, {'label': '舷墙板格 (Bulwark)', 'value': 'bulwark'}], 'agent_only': True}, {'key': 'curvature_type', 'label': '曲率形态', 'val': 'Flat plate', 'type': 'select', 'options': [{'label': '平板格 (Flat plate)', 'value': 'Flat plate'}, {'label': '曲面板格 (Curved plate)', 'value': 'Curved plate (r <= 2500mm)'}], 'agent_only': True}, {'key': 'R_curve', 'label': '曲率半径 R (mm)', 'val': 2500.0, 'agent_only': True}, {'key': 'b', 'label': '板格短边/肋距 b (mm)', 'val': 800.0, 'agent_only': True}, {'key': 'a', 'label': '板格长边/肋跨 a (mm)', 'val': 2500.0, 'agent_only': True}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0, 'agent_only': True}, {'key': 'Cd', 'label': '设计许用应力系数 Cd', 'val': 1.5, 'agent_only': True}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5, 'agent_only': True}, {'key': 't_provided_gross', 'label': '实际提供设计毛厚度 (mm)', 'val': 16.0, 'agent_only': True}], 'sample_data': [{'L': 200.0, 'B': 32.2, 'T_sc': 11.5, 'T_lc': 11.5, 'V': 14.5, 'fr': 1.0, 'fp_type': '极值海况 (fps = 1.0)', 'ho': 2.0, 'alpha': 35.0, 'beta': 30.0, 'fbk': 1.0, 'GM': 0.0, 'kr': 0.0}, {'L': 200.0, 'B': 32.2, 'T_sc': 11.5, 'T_lc': 11.5, 'V': 15.0, 'fr': 1.0, 'fp_type': 0.8, 'ho': 2.5, 'alpha': 38.0, 'beta': 32.0, 'fbk': 1.0, 'GM': 2.25, 'kr': 12.55}], 'aliases': ['bow_pressure'], 'agent_tool_name': 'calculate_bow_impact', 'agent_category': '艏部冲击系列 (Bow Impact)', 'keywords': ['艏部冲击', 'bow impact', 'P_FB', '首部冲击', '外飘冲击', '冲击压力', '外飘角', '进流角', '曲板'], 'auto_inject': ['L', 'B', 'T_sc', 'V', 'fr'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bow_impact_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bow_plating_scantling', 'title': '🏹 艏部外板厚度校核 (bow_plating_scantling)', 'category': '🏹 艏部冲击载荷与构件校核 (Bow Impact)', 'calc_func_name': 'calc_bow_plating_scantling', 'endpoint': '/api/v1/dnv/bow_impact/plating', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [3.2]', 'description': '', 'fields': [{'sectionHeader': '1. 艏部载荷与构件类型'}, {'key': 'P_FB', 'label': '艏部设计冲击压力 P_FB (kN/m²)', 'val': 220.0}, {'key': 'member_type', 'label': '构件类型', 'val': 'side_shell', 'type': 'select', 'options': [{'label': '舷侧外板 / 船底 (Side shell, P_pl = P_FB)', 'value': 'side_shell'}, {'label': '舷墙板格 (Bulwark, P_pl = 0.5·P_FB)', 'value': 'bulwark'}]}, {'key': 'curvature_type', 'label': '曲率形态', 'val': 'Flat plate', 'type': 'select', 'options': [{'label': '平板格 (Flat plate, cr=1.0)', 'value': 'Flat plate'}, {'label': '曲面板格 (Curved plate, r <= 2500mm)', 'value': 'Curved plate (r <= 2500mm)'}]}, {'key': 'R_curve', 'label': '曲率半径 R (mm，曲面板生效)', 'val': 2500.0}, {'sectionHeader': '2. 板格几何尺寸与材料'}, {'key': 'b', 'label': '板格短边/肋距 b (mm)', 'val': 700.0}, {'key': 'a', 'label': '板格长边/肋跨 a (mm)', 'val': 2400.0}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 'Cd', 'label': '设计许用应力系数 Cd', 'val': 1.5}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_provided_gross', 'label': '实际提供设计毛厚度 (mm，用于判定合格)', 'val': 16.0}], 'sample_data': [{'P_FB': 220.0, 'member_type': 'side_shell', 'curvature_type': 'Flat plate', 'R_curve': 2500.0, 'b': 700.0, 'a': 2400.0, 'ReH': 235.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 16.0}, {'P_FB': 260.0, 'member_type': 'bulwark', 'curvature_type': 'Curved plate (r <= 2500mm)', 'R_curve': 2200.0, 'b': 750.0, 'a': 2400.0, 'ReH': 315.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 17.5}], 'aliases': ['bow_scantling'], 'agent_tool_name': None, 'agent_category': None, 'keywords': [], 'auto_inject': [], 'expose_to_agent': False, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bow_stiffener_scantling', 'title': '🏹 艏部纵骨与舷墙撑板尺寸 (bow_stiffener_scantling)', 'category': '🏹 艏部冲击载荷与构件校核 (Bow Impact)', 'calc_func_name': 'calc_bow_stiffener_scantling', 'endpoint': '/api/v1/dnv/bow_impact/stiffener', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [3.3]', 'description': '', 'fields': [{'sectionHeader': '1. 冲击载荷与骨材类型'}, {'key': 'P_FB', 'label': '艏部设计冲击压力 P_FB (kN/m²)', 'val': 220.0}, {'key': 'is_bulwark_stiffener', 'label': '骨材类别', 'val': 'false', 'type': 'select', 'options': [{'label': '常规纵骨/肋骨 (Conventional Stiffener)', 'value': 'false'}, {'label': '舷墙撑板 (Bulwark Stay)', 'value': 'true'}]}, {'sectionHeader': '2. 几何跨距与型材截面'}, {'key': 'profile_type', 'label': '型材截面类型', 'val': 'bulb', 'type': 'select', 'options': [{'label': '球扁钢 (HP Bulb)', 'value': 'bulb'}, {'label': '焊接T型钢 (Welded T)', 'value': 't'}, {'label': '角钢 (Angle/L)', 'value': 'angle'}, {'label': '扁钢 (Flat Bar)', 'value': 'flat_bar'}]}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 650.0}, {'key': 'l_bdg', 'label': '骨材弯曲有效跨距 l_bdg (mm)', 'val': 2400.0}, {'key': 'l_shr', 'label': '骨材剪切有效跨距 l_shr (mm)', 'val': 2400.0}, {'key': 'h_w', 'label': '腹板预设高度 h_w (mm)', 'val': 240.0}, {'key': 'b_f', 'label': '面板宽度 b_f (mm，T型与角钢生效)', 'val': 100.0}, {'key': 't_f', 'label': '面板净厚度 t_f (mm，T型与角钢生效)', 'val': 10.0}, {'key': 'd_shr', 'label': '有效剪切深度 d_shr (mm)', 'val': 240.0}, {'key': 't_p', 'label': '附连带板净厚度 t_p (mm)', 'val': 14.0}, {'key': 'has_tripping_bracket', 'label': '是否设置防倾肘板', 'val': False, 'type': 'select', 'options': [{'label': '否 (无防倾肘板，按跨长计算屈曲折减)', 'value': False}, {'label': '是 (设有防倾肘板，gamma=1.0)', 'value': True}]}, {'sectionHeader': '3. 支撑边界与固定度系数'}, {'key': 'f_pl', 'label': '塑性弯矩系数 f_pl (两端连续/固支取 16.0，简支取 8.0)', 'val': 16.0}, {'key': 'f_shr', 'label': '剪切分布系数 f_shr (连续骨材取 0.7，简支取 0.5)', 'val': 0.7}, {'key': 'n_s', 'label': '端部支撑系数 n_s (两端连续取 2.0，简支取 1.0)', 'val': 2.0}, {'sectionHeader': '4. 材料强度与校核输入'}, {'key': 'ReH', 'label': '屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 'phi_w_deg', 'label': '腹板与外板安装夹角 phi_w (deg，垂直安装默认90°，倾斜骨材按sin折减)', 'val': 90.0}, {'key': 't_wa', 'label': '实际提供腹板净厚 (mm，用于判定)', 'val': 10.0}, {'key': 'Z_pl_act', 'label': '实际提供塑性模数 (cm³，用于判定)', 'val': 380.0}], 'sample_data': [{'P_FB': 220.0, 'is_bulwark_stiffener': False, 'profile_type': 'bulb', 's': 650.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 240.0, 'b_f': 100.0, 't_f': 10.0, 'd_shr': 240.0, 't_p': 14.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'ReH': 235.0, 'phi_w_deg': 90.0, 't_wa': 10.0, 'Z_pl_act': 380.0}, {'P_FB': 260.0, 'is_bulwark_stiffener': False, 'profile_type': 't', 's': 700.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 260.0, 'b_f': 120.0, 't_f': 12.0, 'd_shr': 260.0, 't_p': 15.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'ReH': 315.0, 'phi_w_deg': 90.0, 't_wa': 11.0, 'Z_pl_act': 420.0}], 'aliases': ['bow_stiffener'], 'agent_tool_name': 'calculate_bow_stiffener', 'agent_category': '艏部冲击系列 (Bow Impact)', 'keywords': ['艏部骨材', 'bow stiffener', '首部纵骨'], 'auto_inject': ['L', 'B', 'T_sc'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bow_stiffener_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bow_psm_scantling', 'title': '🏹 艏部强框架/纵桁 PSM 尺寸 (bow_psm_scantling)', 'category': '🏹 艏部冲击载荷与构件校核 (Bow Impact)', 'calc_func_name': 'calc_bow_psm_scantling', 'endpoint': '/api/v1/dnv/bow_impact/psm', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [3.4]', 'description': '', 'fields': [{'sectionHeader': '1. 冲击载荷与框架跨距'}, {'key': 'P_FB', 'label': '艏部冲击压力 P_FB (kN/m²)', 'val': 220.0}, {'key': 'l_1', 'label': '相邻主支撑跨距 l1 (m)', 'val': 3.0}, {'key': 'l_2', 'label': '相邻主支撑跨距 l2 (m)', 'val': 3.0}, {'key': 'l_bdg', 'label': '有效弯曲跨长 l_bdg (m)', 'val': 3.0}, {'key': 'l_shr', 'label': '有效剪切跨长 l_shr (m)', 'val': 3.0}, {'key': 'b_panel', 'label': '腹板无屈曲支撑宽度 b_panel (mm)', 'val': 800.0}, {'sectionHeader': '2. 支撑边界与材料'}, {'key': 'f_bdg', 'label': '弯矩弯曲系数 f_bdg (两端连续取 12.0，简支取 8.0)', 'val': 12.0}, {'key': 'f_shr', 'label': '剪力系数 f_shr (通常取 0.5)', 'val': 0.5}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0}, {'sectionHeader': '3. 构件截面细节与实际设计尺寸 (选填校核)'}, {'key': 'h_w', 'label': 'PSM 腹板高度 h_w (mm, 选填)', 'val': 800.0}, {'key': 't_f', 'label': '面板净厚度 t_f (mm, 选填)', 'val': 16.0}, {'key': 't_p', 'label': '附连带板净厚度 t_p (mm, 选填)', 'val': 14.0}, {'key': 'phi_w_deg', 'label': '腹板倾角 phi_w (deg)', 'val': 90.0}, {'key': 't_w_act', 'label': '实际提供腹板净厚 (mm)', 'val': 12.0}, {'key': 'A_shr_off', 'label': '实际提供剪切有效面积 (cm²)', 'val': 60.0}, {'key': 'Z_off', 'label': '实际提供截面剖面模数 (cm³)', 'val': 1800.0}], 'sample_data': [{'P_FB': 220.0, 'l_1': 3.0, 'l_2': 3.0, 'l_bdg': 3.0, 'l_shr': 3.0, 'b_panel': 800.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 235.0, 'h_w': 800.0, 't_f': 16.0, 't_p': 14.0, 'phi_w_deg': 90.0, 't_w_act': 12.0, 'A_shr_off': 60.0, 'Z_off': 1800.0}, {'P_FB': 260.0, 'l_1': 3.2, 'l_2': 3.2, 'l_bdg': 3.2, 'l_shr': 3.2, 'b_panel': 850.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 315.0, 'h_w': 850.0, 't_f': 18.0, 't_p': 15.0, 'phi_w_deg': 90.0, 't_w_act': 13.0, 'A_shr_off': 65.0, 'Z_off': 2000.0}], 'aliases': ['bow_psm'], 'agent_tool_name': 'calculate_bow_psm', 'agent_category': '艏部冲击系列 (Bow Impact)', 'keywords': ['艏部主要支撑构件', 'bow psm', '首侧纵桁', '首部强肋骨'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bow_psm_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bottom_slamming_pressure', 'title': '🌊 底部砰击设计压力 P_SL (bottom_slamming_pressure)', 'category': '🌊 船底砰击载荷与构件校核 (Bottom Slamming)', 'calc_func_name': 'calc_bottom_slamming_pressure', 'endpoint': '/api/v1/dnv/bottom_slamming/pressure', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [1.1]', 'description': '', 'fields': [{'sectionHeader': '1. 船型尺度与计算位置'}, {'key': 'x', 'label': '距艏端 F.E. 纵向距离 (m)', 'val': 20.0, 'required': True}, {'key': 'T_F', 'label': '艏端设计吃水 TF (m)', 'val': 4.8, 'required': True}, {'key': 'B_B', 'label': '船底宽度 BB (m)', 'val': 11.5}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'Cb', 'label': '方形系数 Cb', 'val': 0.8}, {'sectionHeader': '2. 压载工况与扣减设置'}, {'key': 'condition', 'label': '压载工况类别', 'val': 'normal_ballast', 'type': 'select', 'options': [{'label': '正常压载工况 (Normal Ballast)', 'value': 'normal_ballast'}, {'label': '重压载工况 (Heavy Ballast)', 'value': 'heavy_ballast'}]}, {'key': 'has_ballast_reduction', 'label': '是否扣减内部压载水内压力', 'val': False, 'type': 'select', 'options': [{'label': '否 (不扣减压载水压力)', 'value': False}, {'label': '是 (扣减底部压载水内压力)', 'value': True}]}, {'key': 'h_ballast', 'label': '压载水头高度 h_ballast (m)', 'val': 0.0}], 'agent_extra_fields': [{'key': 'D', 'label': '型深 D (m)', 'val': 18.0, 'required': True, 'agent_only': True}, {'sectionHeader': '3. 外底板格尺寸与材料', 'agent_only': True}, {'key': 'b', 'label': '板格短边/肋距 b (mm)', 'val': 800.0, 'agent_only': True}, {'key': 'a', 'label': '板格长边/肋跨 a (mm)', 'val': 2500.0, 'agent_only': True}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0, 'agent_only': True}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5, 'agent_only': True}], 'sample_data': [{'x': 20.0, 'T_F': 4.8, 'B_B': 11.5, 'B': 32.2, 'L': 200.0, 'Cb': 0.8, 'condition': 'normal_ballast', 'has_ballast_reduction': False, 'h_ballast': 0.0}, {'x': 25.0, 'T_F': 4.8, 'B_B': 12.0, 'B': 32.2, 'L': 200.0, 'Cb': 0.8, 'condition': 'heavy_ballast', 'has_ballast_reduction': True, 'h_ballast': 3.5}, {'x': 35.0, 'T_F': 5.0, 'B_B': 14.5, 'B': 32.2, 'L': 200.0, 'Cb': 0.8, 'condition': 'normal_ballast', 'has_ballast_reduction': False, 'h_ballast': 0.0}], 'aliases': ['bottom_slam_pressure', 'bottom_pressure'], 'agent_tool_name': 'calculate_bottom_slamming', 'agent_category': '底部砰击系列 (Bottom Slamming)', 'keywords': ['底部砰击', 'bottom slamming', 'P_SL', '外底板', '底板厚度', '首底砰击'], 'auto_inject': ['L', 'B', 'D', 'Cb'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bottom_slamming_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bottom_plating_scantling', 'title': '🌊 底部外板厚度校核 (bottom_plating_scantling)', 'category': '🌊 船底砰击载荷与构件校核 (Bottom Slamming)', 'calc_func_name': 'calc_bottom_plating_scantling', 'endpoint': '/api/v1/dnv/bottom_slamming/plating', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [1.2]', 'description': '', 'fields': [{'sectionHeader': '1. 底部载荷与板格尺寸'}, {'key': 'P_SL', 'label': '底部设计压力 P_SL (kN/m²)', 'val': 250.0}, {'key': 'b', 'label': '板格短边/肋距 b (mm)', 'val': 700.0}, {'key': 'a', 'label': '板格长边/肋跨 a (mm)', 'val': 2400.0}, {'key': 'curvature_type', 'label': '曲率形态', 'val': 'Flat plate', 'type': 'select', 'options': [{'label': '平底板格 (Flat plate, cr=1.0)', 'value': 'Flat plate'}, {'label': '曲面/舭部板格 (Curved plate)', 'value': 'Curved plate'}]}, {'key': 'R_curve', 'label': '曲率半径 R (mm，曲面生效)', 'val': 2500.0}, {'sectionHeader': '2. 材料与设计厚度'}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 'Cd', 'label': '设计许用应力系数 Cd', 'val': 1.5}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_provided_gross', 'label': '实际提供设计毛厚度 (mm)', 'val': 14.0}], 'sample_data': [{'P_SL': 250.0, 'b': 700.0, 'a': 2400.0, 'curvature_type': 'Flat plate', 'R_curve': 2500.0, 'ReH': 235.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 14.0}, {'P_SL': 280.0, 'b': 650.0, 'a': 2500.0, 'curvature_type': 'Curved plate', 'R_curve': 2200.0, 'ReH': 315.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 15.0}, {'P_SL': 320.0, 'b': 700.0, 'a': 2600.0, 'curvature_type': 'Flat plate', 'R_curve': 2500.0, 'ReH': 355.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 16.0}], 'aliases': ['bottom_slam_plating', 'bottom_slam_scantling'], 'agent_tool_name': None, 'agent_category': None, 'keywords': [], 'auto_inject': [], 'expose_to_agent': False, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bottom_stiffener_scantling', 'title': '📐 底部纵骨腹板与塑性模数 (bottom_stiffener_scantling)', 'category': '🌊 船底砰击载荷与构件校核 (Bottom Slamming)', 'calc_func_name': 'calc_bottom_stiffener_scantling', 'endpoint': '/api/v1/dnv/bottom_slamming/stiffener', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [1.3]', 'description': '', 'fields': [{'sectionHeader': '1. 载荷与骨材几何跨距'}, {'key': 'P_SL', 'label': '底部设计压力 P_SL (kN/m²)', 'val': 250.0}, {'key': 'profile_type', 'label': '型材截面类型', 'val': 'bulb', 'type': 'select', 'options': [{'label': '球扁钢 (HP Bulb)', 'value': 'bulb'}, {'label': '焊接T型钢 (Welded T)', 'value': 't'}, {'label': '角钢 (Angle/L)', 'value': 'angle'}, {'label': '扁钢 (Flat Bar)', 'value': 'flat_bar'}]}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 700.0}, {'key': 'l_bdg', 'label': '骨材弯曲有效跨距 l_bdg (mm)', 'val': 2400.0}, {'key': 'l_shr', 'label': '骨材剪切有效跨距 l_shr (mm)', 'val': 2400.0}, {'key': 'h_w', 'label': '腹板预设高度 h_w (mm)', 'val': 240.0}, {'key': 'b_f', 'label': '面板宽度 b_f (mm，T型与角钢生效)', 'val': 100.0}, {'key': 't_f', 'label': '面板净厚度 t_f (mm，T型与角钢生效)', 'val': 10.0}, {'key': 'd_shr', 'label': '有效剪切深度 d_shr (mm)', 'val': 240.0}, {'key': 't_p', 'label': '附连带板净厚度 t_p (mm)', 'val': 14.0}, {'key': 'has_tripping_bracket', 'label': '是否设置防倾肘板', 'val': False, 'type': 'select', 'options': [{'label': '否 (无防倾肘板，按跨长计算屈曲折减)', 'value': False}, {'label': '是 (设有防倾肘板，gamma=1.0)', 'value': True}]}, {'sectionHeader': '2. 材料与端部支撑'}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 'f_pl', 'label': '塑性弯矩系数 f_pl (两端连续/固支取 16.0，简支取 8.0)', 'val': 16.0}, {'key': 'f_shr', 'label': '剪力系数 f_shr', 'val': 0.7}, {'key': 'n_s', 'label': '连续支撑系数 n_s (两端连续取 2.0)', 'val': 2.0}, {'sectionHeader': '3. 实际设计尺寸校核'}, {'key': 'phi_w_deg', 'label': '腹板与外板安装夹角 phi_w (deg，垂直安装默认90°，倾斜骨材按sin折减)', 'val': 90.0}, {'key': 't_wa', 'label': '实际腹板净厚 (mm)', 'val': 11.0}, {'key': 'Z_pl_act', 'label': '实际提供塑性模数 (cm³)', 'val': 380.0}], 'sample_data': [{'P_SL': 250.0, 'profile_type': 'bulb', 's': 700.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 240.0, 'b_f': 100.0, 't_f': 10.0, 'd_shr': 240.0, 't_p': 14.0, 'ReH': 235.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'phi_w_deg': 90.0, 't_wa': 11.0, 'Z_pl_act': 380.0}, {'P_SL': 280.0, 'profile_type': 't', 's': 700.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 260.0, 'b_f': 120.0, 't_f': 12.0, 'd_shr': 260.0, 't_p': 14.0, 'ReH': 315.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'phi_w_deg': 90.0, 't_wa': 12.0, 'Z_pl_act': 420.0}], 'aliases': ['bottom_slam_stiffener', 'bottom_stiffener'], 'agent_tool_name': 'calculate_bottom_stiffener', 'agent_category': '底部砰击系列 (Bottom Slamming)', 'keywords': ['底部骨材', '外底纵骨', 'bottom stiffener', '截面模数', '底部腹板厚度'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bottom_stiffener_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bottom_psm_scantling', 'title': '🏗️ 双层底主要支撑构件 PSM (bottom_psm_scantling)', 'category': '🌊 船底砰击载荷与构件校核 (Bottom Slamming)', 'calc_func_name': 'calc_bottom_psm_scantling', 'endpoint': '/api/v1/dnv/bottom_slamming/psm', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [1.4]', 'description': '', 'fields': [{'sectionHeader': '1. 底部载荷与主桁跨距'}, {'key': 'P_SL', 'label': '底部设计压力 P_SL (kN/m²)', 'val': 250.0}, {'key': 'l_1', 'label': '跨长 l1 (m)', 'val': 3.0}, {'key': 'l_2', 'label': '跨长 l2 (m)', 'val': 3.0}, {'key': 'l_bdg', 'label': '弯曲有效跨长 l_bdg (m)', 'val': 3.0}, {'key': 'l_shr', 'label': '剪切有效跨长 l_shr (m)', 'val': 3.0}, {'key': 's_w', 'label': '肋板/主支撑间距 sw (m)', 'val': 2.4}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0}, {'sectionHeader': '2. 支撑系数、材料与校核输入'}, {'key': 'f_bdg', 'label': '弯矩系数 f_bdg (默认 12.0)', 'val': 12.0}, {'key': 'f_shr', 'label': '剪力系数 f_shr (默认 0.5)', 'val': 0.5}, {'key': 'ReH', 'label': '屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_w_act', 'label': '实际腹板净厚 (mm)', 'val': 12.0}, {'key': 'A_shr_off', 'label': '实际剪切面积 (cm²)', 'val': 70.0}, {'key': 'Z_off', 'label': '实际剖面抵抗矩 (cm³)', 'val': 2200.0}], 'sample_data': [{'P_SL': 250.0, 'l_1': 3.0, 'l_2': 3.0, 'l_bdg': 3.0, 'l_shr': 3.0, 's_w': 2.4, 'L': 200.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 235.0, 't_w_act': 12.0, 'A_shr_off': 70.0, 'Z_off': 2200.0}, {'P_SL': 300.0, 'l_1': 3.2, 'l_2': 3.2, 'l_bdg': 3.2, 'l_shr': 3.2, 's_w': 2.4, 'L': 200.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 315.0, 't_w_act': 13.0, 'A_shr_off': 75.0, 'Z_off': 2400.0}], 'aliases': ['bottom_psm'], 'agent_tool_name': 'calculate_bottom_psm', 'agent_category': '底部砰击系列 (Bottom Slamming)', 'keywords': ['底部主要支撑构件', 'PSM', '实肋板', '纵桁', '底部强构件'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bottom_psm_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stern_slamming_pressure', 'title': '⚓ 艉部砰击设计压力 P_SS (stern_slamming_pressure)', 'category': '⚓ 船艉砰击载荷与构件校核 (Stern Slamming)', 'calc_func_name': 'calc_stern_slamming_pressure', 'endpoint': '/api/v1/dnv/stern_slamming/pressure', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [2.1]', 'description': '', 'fields': [{'sectionHeader': '1. 船型与艉部位置'}, {'key': 'X', 'label': '距艉端 A.E. 纵向距离 (m)', 'val': 10.0, 'required': True}, {'key': 'h_o', 'label': '垂向位置水头 ho (m)', 'val': 0.0}, {'key': 'alpha_deg', 'label': '艉部外板外飘角 α (deg)', 'val': 30.0}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'Cb', 'label': '方形系数 Cb', 'val': 0.8}, {'key': 'T_BA', 'label': '艉部最小压载设计吃水 T_BA (m, 选填)', 'val': 6.0}], 'agent_extra_fields': [{'sectionHeader': '2. 艉部外板板格与材料', 'agent_only': True}, {'key': 'b', 'label': '板格短边/肋距 b (mm)', 'val': 800.0, 'agent_only': True}, {'key': 'a', 'label': '板格长边/肋跨 a (mm)', 'val': 2500.0, 'agent_only': True}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 235.0, 'agent_only': True}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5, 'agent_only': True}], 'sample_data': [{'X': 10.0, 'h_o': 0.0, 'alpha_deg': 30.0, 'L': 200.0, 'Cb': 0.8, 'T_BA': 6.0}, {'X': 12.0, 'h_o': 0.5, 'alpha_deg': 30.0, 'L': 200.0, 'Cb': 0.8, 'T_BA': 6.0}, {'X': 16.0, 'h_o': 1.0, 'alpha_deg': 35.0, 'L': 200.0, 'Cb': 0.8, 'T_BA': 6.5}], 'aliases': ['stern_slam_pressure'], 'agent_tool_name': 'calculate_stern_slamming', 'agent_category': '艉部砰击系列 (Stern Slamming)', 'keywords': ['艉部砰击', 'stern slamming', 'P_SS', '艉部外板', '尾部砰击'], 'auto_inject': ['L', 'Cb'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_stern_slamming_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stern_plating_scantling', 'title': '⚓ 艉部外板厚度校核 (stern_plating_scantling)', 'category': '⚓ 船艉砰击载荷与构件校核 (Stern Slamming)', 'calc_func_name': 'calc_stern_plating_scantling', 'endpoint': '/api/v1/dnv/stern_slamming/plating', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [2.2]', 'description': '', 'fields': [{'sectionHeader': '1. 艉部砰击压力与板格'}, {'key': 'P_SS', 'label': '艉部设计砰击压力 P_SS (kN/m²)', 'val': 150.0}, {'key': 'b', 'label': '板格短边 b (mm)', 'val': 700.0}, {'key': 'a', 'label': '板格长边 a (mm)', 'val': 2400.0}, {'sectionHeader': '2. 材料与厚度'}, {'key': 'ReH', 'label': '钢材屈服强度 (N/mm²)', 'val': 235.0}, {'key': 'Cd', 'label': '许用系数 Cd', 'val': 1.5}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_provided_gross', 'label': '实际提供毛厚 (mm)', 'val': 14.0}], 'sample_data': [{'P_SS': 150.0, 'b': 700.0, 'a': 2400.0, 'ReH': 235.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 14.0}, {'P_SS': 180.0, 'b': 700.0, 'a': 2400.0, 'ReH': 315.0, 'Cd': 1.5, 't_corr': 1.5, 't_provided_gross': 15.0}], 'aliases': ['stern_slam_plating'], 'agent_tool_name': None, 'agent_category': None, 'keywords': [], 'auto_inject': [], 'expose_to_agent': False, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stern_stiffener_scantling', 'title': '⚓ 艉部纵骨尺寸与应力 (stern_stiffener_scantling)', 'category': '⚓ 船艉砰击载荷与构件校核 (Stern Slamming)', 'calc_func_name': 'calc_stern_stiffener_scantling', 'endpoint': '/api/v1/dnv/stern_slamming/stiffener', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [2.3]', 'description': '', 'fields': [{'sectionHeader': '1. 载荷与骨材跨距'}, {'key': 'P_SS', 'label': '艉部砰击压力 P_SS (kN/m²)', 'val': 160.0}, {'key': 'profile_type', 'label': '型材截面类型', 'val': 'bulb', 'type': 'select', 'options': [{'label': '球扁钢 (HP Bulb)', 'value': 'bulb'}, {'label': '焊接T型钢 (Welded T)', 'value': 't'}, {'label': '角钢 (Angle/L)', 'value': 'angle'}, {'label': '扁钢 (Flat Bar)', 'value': 'flat_bar'}]}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 650.0}, {'key': 'l_bdg', 'label': '骨材弯曲有效跨距 l_bdg (mm)', 'val': 2400.0}, {'key': 'l_shr', 'label': '骨材剪切有效跨距 l_shr (mm)', 'val': 2400.0}, {'key': 'h_w', 'label': '腹板高度 h_w (mm)', 'val': 220.0}, {'key': 'b_f', 'label': '面板宽度 b_f (mm，T型与角钢生效)', 'val': 100.0}, {'key': 't_f', 'label': '面板净厚度 t_f (mm，T型与角钢生效)', 'val': 10.0}, {'key': 'd_shr', 'label': '有效剪切深度 d_shr (mm)', 'val': 220.0}, {'key': 't_p', 'label': '附连带板净厚 t_p (mm)', 'val': 14.0}, {'key': 'has_tripping_bracket', 'label': '是否设置防倾肘板', 'val': False, 'type': 'select', 'options': [{'label': '否 (无防倾肘板，按跨长计算屈曲折减)', 'value': False}, {'label': '是 (设有防倾肘板，gamma=1.0)', 'value': True}]}, {'sectionHeader': '2. 支撑系数、材料与校核输入'}, {'key': 'f_pl', 'label': '塑性弯矩系数 f_pl', 'val': 16.0}, {'key': 'f_shr', 'label': '剪力系数 f_shr', 'val': 0.7}, {'key': 'n_s', 'label': '端部支撑系数 n_s', 'val': 2.0}, {'key': 'ReH', 'label': '屈服极限 (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 'phi_w_deg', 'label': '腹板与外板安装夹角 phi_w (deg，垂直安装默认90°，倾斜骨材按sin折减)', 'val': 90.0}, {'key': 't_wa', 'label': '实际腹板净厚 (mm)', 'val': 10.0}, {'key': 'Z_pl_act', 'label': '实际塑性模数 (cm³)', 'val': 320.0}], 'sample_data': [{'P_SS': 160.0, 'profile_type': 'bulb', 's': 650.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 220.0, 'b_f': 100.0, 't_f': 10.0, 'd_shr': 220.0, 't_p': 14.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'ReH': 235.0, 'phi_w_deg': 90.0, 't_wa': 10.0, 'Z_pl_act': 320.0}, {'P_SS': 200.0, 'profile_type': 't', 's': 700.0, 'l_bdg': 2400.0, 'l_shr': 2400.0, 'h_w': 240.0, 'b_f': 120.0, 't_f': 12.0, 'd_shr': 240.0, 't_p': 14.0, 'f_pl': 16.0, 'f_shr': 0.7, 'n_s': 2.0, 'ReH': 315.0, 'phi_w_deg': 90.0, 't_wa': 11.0, 'Z_pl_act': 360.0}], 'aliases': ['stern_slam_stiffener', 'stern_stiffener'], 'agent_tool_name': 'calculate_stern_stiffener', 'agent_category': '艉部砰击系列 (Stern Slamming)', 'keywords': ['艉部骨材', 'stern stiffener', '尾部纵骨'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_stern_stiffener_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stern_psm_scantling', 'title': '⚓ 艉部主要支撑构件 PSM (stern_psm_scantling)', 'category': '⚓ 船艉砰击载荷与构件校核 (Stern Slamming)', 'calc_func_name': 'calc_stern_psm_scantling', 'endpoint': '/api/v1/dnv/stern_slamming/psm', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.1 [2.4]', 'description': '', 'fields': [{'sectionHeader': '1. 艉部载荷与框架跨距'}, {'key': 'P_SS', 'label': '艉部砰击压力 P_SS (kN/m²)', 'val': 160.0}, {'key': 'l_1', 'label': '相邻主支撑跨距 l1 (m)', 'val': 3.0}, {'key': 'l_2', 'label': '相邻主支撑跨距 l2 (m)', 'val': 3.0}, {'key': 'l_bdg', 'label': '弯曲有效跨长 l_bdg (m)', 'val': 3.0}, {'key': 'l_shr', 'label': '剪切有效跨长 l_shr (m)', 'val': 3.0}, {'key': 'b_panel', 'label': '腹板无屈曲支撑宽度 (mm)', 'val': 800.0}, {'sectionHeader': '2. 支撑系数与材料'}, {'key': 'f_bdg', 'label': '弯矩弯曲系数 (两端连续取 12.0)', 'val': 12.0}, {'key': 'f_shr', 'label': '剪力系数 (通常取 0.5)', 'val': 0.5}, {'key': 'ReH', 'label': '屈服极限 (N/mm²)', 'val': 235.0}, {'sectionHeader': '3. 实际设计尺寸校核'}, {'key': 't_w_act', 'label': '实际腹板净厚 (mm)', 'val': 11.0}, {'key': 'A_shr_off', 'label': '实际剪切面积 (cm²)', 'val': 50.0}, {'key': 'Z_off', 'label': '实际剖面抵抗矩 (cm³)', 'val': 1500.0}], 'sample_data': [{'P_SS': 160.0, 'l_1': 3.0, 'l_2': 3.0, 'l_bdg': 3.0, 'l_shr': 3.0, 'b_panel': 800.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 235.0, 't_w_act': 11.0, 'A_shr_off': 50.0, 'Z_off': 1500.0}, {'P_SS': 200.0, 'l_1': 3.2, 'l_2': 3.2, 'l_bdg': 3.2, 'l_shr': 3.2, 'b_panel': 850.0, 'f_bdg': 12.0, 'f_shr': 0.5, 'ReH': 315.0, 't_w_act': 12.0, 'A_shr_off': 55.0, 'Z_off': 1700.0}], 'aliases': ['stern_psm'], 'agent_tool_name': 'calculate_stern_psm', 'agent_category': '艉部砰击系列 (Stern Slamming)', 'keywords': ['艉部主要支撑构件', 'stern psm', '尾部强肋骨'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_stern_psm_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'sloshing_pressure', 'title': '🌊 常规液舱晃荡压力与共振 (sloshing_pressure)', 'category': '🛢️ 液舱晃荡载荷与构件校核 (Sloshing Loads & Scantling)', 'calc_func_name': 'calc_sloshing_pressure', 'endpoint': '/api/v1/dnv/sloshing/pressure', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.2 [1.1]', 'description': '', 'fields': [{'sectionHeader': '1. 船舶与液舱主尺度参数'}, {'key': 'h_tk', 'label': '液舱高度 h_tk (m)', 'val': 16.0}, {'key': 'V_tk', 'label': '液舱容积 V_tk (m³)', 'val': 12000.0}, {'key': 'tank_type', 'label': '液舱类别', 'val': 'conventional', 'type': 'select', 'options': [{'label': '常规大型液舱 (Conventional, Ltk > 0.1L)', 'value': 'conventional'}, {'label': '小型/深液舱 (Small Tank)', 'value': 'small'}, {'label': '多分隔格舱 (Cellular)', 'value': 'cellular'}]}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'GM', 'label': '初稳性高 GM (m)', 'val': 2.5}, {'key': 'rho_L', 'label': '液体设计密度 rho_L (t/m³)', 'val': 1.025}, {'key': 'is_high_density', 'label': '是否高密度部分装载校核', 'val': False, 'type': 'select', 'options': [{'label': '否 (常规装载密度)', 'value': False}, {'label': '是 (高密度液体部分装载)', 'value': True}]}, {'key': 'rho_part', 'label': '高密度货油密度 rho_part (t/m³)', 'val': 1.025}, {'key': 'f_cd', 'label': '联合概率折减系数 f_cd', 'val': 1.0}, {'sectionHeader': '2. 纵向晃荡防荡构件参数 (Table 1)'}, {'key': 'is_trans_wash', 'label': '横舱壁密闭性质', 'val': False, 'type': 'select', 'options': [{'label': '水密横舱壁 (Watertight Bulkhead)', 'value': False}, {'label': '防荡横舱壁 (Wash Bulkhead)', 'value': True}]}, {'key': 'n_WT', 'label': '防荡横舱壁数量 n_WT', 'val': 0}, {'key': 'alpha_WT', 'label': '横舱壁有效折减系数 α_WT (0~1)', 'val': 0.0}, {'key': 'n_wf', 'label': '强肋骨数量 n_wf', 'val': 0}, {'key': 'alpha_wf', 'label': '强肋骨有效折减系数 α_wf (0~1)', 'val': 0.0}, {'key': 's_wf', 'label': '强肋骨距横舱壁距离 s_wf (m)', 'val': 1.5}, {'sectionHeader': '3. 横向晃荡防荡构件参数 (Table 2)'}, {'key': 'is_long_wash', 'label': '纵舱壁密闭性质', 'val': False, 'type': 'select', 'options': [{'label': '水密纵舱壁 (Watertight Bulkhead)', 'value': False}, {'label': '防荡纵舱壁 (Wash Bulkhead)', 'value': True}]}, {'key': 'n_WL', 'label': '防荡纵舱壁数量 n_WL', 'val': 0}, {'key': 'alpha_WL', 'label': '纵舱壁有效折减系数 α_WL (0~1)', 'val': 0.0}, {'key': 'n_grd', 'label': '纵桁数量 n_grd', 'val': 0}, {'key': 'alpha_grd', 'label': '纵桁有效折减系数 α_grd (0~1)', 'val': 0.0}, {'key': 's_grd', 'label': '纵桁距纵舱壁距离 s_grd (m)', 'val': 1.5}], 'agent_extra_fields': [{'sectionHeader': '4. 舱壁板格与材料校核', 'agent_only': True}, {'key': 'b', 'label': '板格短边 b (mm)', 'val': 800.0, 'agent_only': True}, {'key': 'a', 'label': '板格长边 a (mm)', 'val': 2400.0, 'agent_only': True}, {'key': 'ReH', 'label': '屈服极限 ReH (N/mm²)', 'val': 235.0, 'agent_only': True}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 2.0, 'agent_only': True}], 'sample_data': [{'h_tk': 16.0, 'V_tk': 12000.0, 'tank_type': 'conventional', 'L': 200.0, 'B': 32.2, 'GM': 2.5, 'is_trans_wash': False, 'n_WT': 0, 'alpha_WT': 0.0, 'n_wf': 0, 'alpha_wf': 0.0, 's_wf': 1.5, 'is_long_wash': False, 'n_WL': 0, 'alpha_WL': 0.0, 'n_grd': 0, 'alpha_grd': 0.0, 's_grd': 1.5}, {'h_tk': 16.0, 'V_tk': 12000.0, 'tank_type': 'conventional', 'L': 200.0, 'B': 32.2, 'GM': 2.5, 'is_trans_wash': True, 'n_WT': 2, 'alpha_WT': 0.0, 'n_wf': 1, 'alpha_wf': 0.0, 's_wf': 2.0, 'is_long_wash': False, 'n_WL': 2, 'alpha_WL': 0.0, 'n_grd': 2, 'alpha_grd': 0.0, 's_grd': 1.5}], 'aliases': ['sloshing'], 'agent_tool_name': 'calculate_sloshing', 'agent_category': '液舱晃荡系列 (Sloshing)', 'keywords': ['液舱晃荡', 'sloshing', '横向晃荡', '纵向晃荡', '晃荡压力', '防荡舱壁', 'GM', '装载高度'], 'auto_inject': ['L', 'B'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_sloshing_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'sloshing_plating_scantling', 'title': '🌊 晃荡载荷舱壁板格校核 (sloshing_plating_scantling)', 'category': '🛢️ 液舱晃荡载荷与构件校核 (Sloshing Loads & Scantling)', 'calc_func_name': 'calc_sloshing_plating_scantling', 'endpoint': '/api/v1/dnv/sloshing/plating', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.2 [2.1]', 'description': '', 'fields': [{'sectionHeader': '1. 晃荡载荷与板格尺寸'}, {'key': 'P_slh_l', 'label': '纵向晃荡压力 P_slh_l (kN/m²)', 'val': 55.0}, {'key': 'P_slh_t', 'label': '横向晃荡压力 P_slh_t (kN/m²)', 'val': 20.0}, {'key': 'P_slh_min', 'label': '规范最小晃荡压力底线 P_slh_min (kN/m²)', 'val': 20.0}, {'key': 'b', 'label': '板格短边 b (mm)', 'val': 800.0}, {'key': 'a', 'label': '板格长边 a (mm)', 'val': 2400.0}, {'sectionHeader': '2. 材料与毛厚要求'}, {'key': 'ReH', 'label': '屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 2.0}, {'key': 'is_internal_member', 'label': '是否为液舱内部非边界构件', 'val': True, 'type': 'select', 'options': [{'label': '是 (内部构件)', 'value': True}, {'label': '否 (水密外边界舱壁)', 'value': False}]}, {'key': 't_actual_gross', 'label': '实际提供设计毛厚 t_actual_gross (mm)', 'val': 14.0}], 'sample_data': [{'P_slh_l': 55.0, 'P_slh_t': 20.0, 'P_slh_min': 20.0, 'b': 800.0, 'a': 2400.0, 'ReH': 235.0, 't_corr': 2.0, 'is_internal_member': True, 't_actual_gross': 14.0}, {'P_slh_l': 65.0, 'P_slh_t': 25.0, 'P_slh_min': 20.0, 'b': 850.0, 'a': 2500.0, 'ReH': 315.0, 't_corr': 2.0, 'is_internal_member': True, 't_actual_gross': 15.0}], 'aliases': ['sloshing_plating', 'sloshing_scantling'], 'agent_tool_name': None, 'agent_category': None, 'keywords': [], 'auto_inject': [], 'expose_to_agent': False, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'sloshing_stiffener_scantling', 'title': '🌊 晃荡载荷骨材截面模数 (sloshing_stiffener_scantling)', 'category': '🛢️ 液舱晃荡载荷与构件校核 (Sloshing Loads & Scantling)', 'calc_func_name': 'calc_sloshing_stiffener_scantling', 'endpoint': '/api/v1/dnv/sloshing/stiffener', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.2 [3.1]', 'description': '', 'fields': [{'sectionHeader': '1. 晃荡载荷与骨材几何'}, {'key': 'P_slh_l', 'label': '纵向晃荡压力 (kN/m²)', 'val': 55.0}, {'key': 'P_slh_t', 'label': '横向晃荡压力 (kN/m²)', 'val': 20.0}, {'key': 'P_slh_min', 'label': '规范最小晃荡压力底线 P_slh_min (kN/m²)', 'val': 20.0}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 800.0}, {'key': 'l', 'label': '骨材有效跨距 l (mm)', 'val': 2400.0}, {'sectionHeader': '2. 系数与材料'}, {'key': 'f_u', 'label': '非对称截面系数 f_u (T型钢取1.0，球扁钢取1.03，角钢取1.15)', 'val': 1.0}, {'key': 'f_bdg', 'label': '弯矩系数 f_bdg (两端固定取12.0，简支取8.0)', 'val': 12.0}, {'key': 'C_s', 'label': '骨材许用弯曲应力系数 C_s (默认自动查表)', 'val': 0.9}, {'key': 'is_internal_member', 'label': '是否为液舱内部构件', 'val': True, 'type': 'select', 'options': [{'label': '是 (内部构件)', 'value': True}, {'label': '否 (水密外边界)', 'value': False}]}, {'key': 'ReH', 'label': '钢材屈服极限 (N/mm²)', 'val': 235.0}, {'key': 'Z_actual', 'label': '实际提供剖面模数 (cm³, 选填校核)', 'val': 120.0}], 'sample_data': [{'P_slh_l': 55.0, 'P_slh_t': 20.0, 'P_slh_min': 20.0, 's': 800.0, 'l': 2400.0, 'f_u': 1.0, 'f_bdg': 12.0, 'C_s': 0.9, 'is_internal_member': True, 'ReH': 235.0, 'Z_actual': 120.0}, {'P_slh_l': 65.0, 'P_slh_t': 25.0, 'P_slh_min': 20.0, 's': 850.0, 'l': 2500.0, 'f_u': 1.0, 'f_bdg': 12.0, 'C_s': 0.9, 'is_internal_member': True, 'ReH': 315.0, 'Z_actual': 140.0}], 'aliases': ['sloshing_stiffener'], 'agent_tool_name': 'calculate_sloshing_stiffener_scantling', 'agent_category': '液舱晃荡系列 (Sloshing)', 'keywords': ['晃荡骨材', '晃荡截面模数', 'sloshing stiffener'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'large_tank_impact', 'title': '🛢️ 大型液舱冲击载荷与共振评估 (large_tank_impact)', 'category': '⚙️ 特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'calc_func_name': 'calc_large_tank_impact', 'endpoint': '/api/v1/dnv/special/large_tank_impact', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.2 [4.1]', 'description': '', 'fields': [{'sectionHeader': '1. 液舱几何尺度'}, {'key': 'l_slh', 'label': '液舱长度 l_slh (m)', 'val': 15.0}, {'key': 'b_slh', 'label': '液舱宽度 b_slh (m)', 'val': 8.0}, {'key': 'H_tk', 'label': '液舱高度 H_tk (m)', 'val': 10.0}, {'key': 'h_fill_upper', 'label': '上部计算装载高度 h_upper (m)', 'val': 8.5}, {'key': 'h_fill_lower', 'label': '下部计算装载高度 h_lower (m)', 'val': 3.5}, {'key': 'rho_liquid', 'label': '液体密度 ρ (t/m³)', 'val': 1.025}, {'sectionHeader': '2. 船型主尺度与初稳性'}, {'key': 'L_ship', 'label': '船长 L (m)', 'val': 200.0}, {'key': 'B_ship', 'label': '型宽 B (m)', 'val': 32.2}, {'key': 'D_ship', 'label': '型深 D (m)', 'val': 18.0}, {'key': 'GM', 'label': '初稳性高 GM (m)', 'val': 2.5}, {'sectionHeader': '3. 舱壁夹角、机械放大系数与形状'}, {'key': 'gamma_deg', 'label': '舱壁与甲板夹角 γ (deg)', 'val': 90.0}, {'key': 'delta_deg', 'label': '舱壁与船底夹角 δ (deg)', 'val': 90.0}, {'key': 'k_m_l', 'label': '纵向冲击放大系数 k_m-l', 'val': 1.0}, {'key': 'k_m_t', 'label': '横向冲击放大系数 k_m-t', 'val': 1.0}, {'key': 'is_smooth_tank', 'label': '舱壁结构形式', 'val': True, 'type': 'select', 'options': [{'label': '光滑壁舱 (Smooth Tank)', 'value': True}, {'label': '设有大型强肋骨 (Web Frame)', 'value': False}]}], 'sample_data': [{'l_slh': 15.0, 'b_slh': 8.0, 'H_tk': 10.0, 'h_fill_upper': 8.5, 'h_fill_lower': 3.5, 'rho_liquid': 1.025, 'L_ship': 200.0, 'B_ship': 32.2, 'D_ship': 18.0, 'GM': 2.5, 'gamma_deg': 90.0, 'delta_deg': 90.0, 'k_m_l': 1.0, 'k_m_t': 1.0, 'is_smooth_tank': True}, {'l_slh': 20.0, 'b_slh': 10.0, 'H_tk': 12.0, 'h_fill_upper': 10.0, 'h_fill_lower': 4.0, 'rho_liquid': 1.025, 'L_ship': 220.0, 'B_ship': 35.0, 'D_ship': 20.0, 'GM': 2.8, 'gamma_deg': 90.0, 'delta_deg': 90.0, 'k_m_l': 1.0, 'k_m_t': 1.0, 'is_smooth_tank': True}], 'aliases': ['large_tank'], 'agent_tool_name': 'calculate_large_tank_impact', 'agent_category': '特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'keywords': ['大型液舱', '冲击载荷', '大舱冲击', 'large tank impact'], 'auto_inject': ['L_ship', 'B_ship', 'D_ship', 'L', 'B', 'D'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'wheel_loading', 'title': '🚛 轮压载荷与甲板结构校核 (wheel_loading)', 'category': '⚙️ 特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'calc_func_name': 'calc_wheel_loading', 'endpoint': '/api/v1/dnv/special/wheel_loading', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.5', 'description': '', 'fields': [{'sectionHeader': '1. 车轮印迹与甲板骨材跨距'}, {'key': 'Q', 'label': '设计车轴载荷 Q (t)', 'val': 30.0}, {'key': 'n0', 'label': '车轴单侧并排车轮数 n0', 'val': 2}, {'key': 'a', 'label': '轮胎印迹长度 a (mm)', 'val': 300.0}, {'key': 'b', 'label': '轮胎印迹宽度 b (mm)', 'val': 150.0}, {'key': 'l', 'label': '甲板骨材跨距 l (mm)', 'val': 2400.0}, {'key': 'b_stiff', 'label': '甲板骨材间距 b_stiff (mm)', 'val': 800.0}, {'sectionHeader': '2. 船型参数与营运工况'}, {'key': 'D', 'label': '船体型深 D (m)', 'val': 18.0}, {'key': 'state_cond', 'label': '评估工况 (1: 港内装卸, 2: 海上航行)', 'val': 2}, {'key': 'az', 'label': '垂向加速度 az (m/s²)', 'val': 4.5}, {'key': 'ReH', 'label': '钢材屈服极限 ReH (N/mm²)', 'val': 355.0}, {'sectionHeader': '3. 实选甲板与骨材截面校核 (选填)'}, {'key': 't_act', 'label': '实选甲板净厚度 t_act (mm)', 'val': 12.0}, {'key': 'bhw', 'label': '实选球扁钢腹板高度 bhw (mm)', 'val': 200.0}, {'key': 'btw', 'label': '实选球扁钢腹板厚度 btw (mm)', 'val': 10.0}], 'sample_data': [{'l': 2400.0, 'b_stiff': 800.0, 'Q': 30.0, 'n0': 2, 'a': 300.0, 'b': 150.0, 'ReH': 355.0, 'D': 18.0, 'state_cond': 2, 'az': 4.5, 't_act': 12.0, 'bhw': 200.0, 'btw': 10.0}, {'l': 2500.0, 'b_stiff': 750.0, 'Q': 45.0, 'n0': 2, 'a': 320.0, 'b': 160.0, 'ReH': 355.0, 'D': 18.0, 'state_cond': 2, 'az': 4.8, 't_act': 14.0, 'bhw': 240.0, 'btw': 11.0}], 'aliases': ['wheel'], 'agent_tool_name': 'calculate_wheel_loading', 'agent_category': '特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'keywords': ['轮压', '车轮载荷', '车辆甲板', 'wheel loading', 'az'], 'auto_inject': ['D'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'psm_buckling', 'title': '🛡️ 主要支撑构件 PSM 腹板屈曲 (psm_buckling)', 'category': '⚙️ 特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'calc_func_name': 'calc_psm_buckling', 'endpoint': '/api/v1/dnv/special/psm_buckling', 'rule_ref': 'DNV Pt.3 Ch.8 Sec.2', 'description': '', 'fields': [{'sectionHeader': '1. PSM 腹板加筋间距与材料'}, {'key': 'sw', 'label': 'PSM 腹板加筋间距 sw (mm)', 'val': 850.0}, {'key': 'ReH', 'label': '材料屈服强度 ReH (N/mm²)', 'val': 355.0}, {'key': 'Cw', 'label': '腹板屈曲系数 Cw (100 或 125)', 'val': 100.0}, {'sectionHeader': '2. 翼板截面与防屈曲'}, {'key': 'ptype', 'label': '截面形式 ptype', 'val': 'Angle, L2 and L3 bars', 'type': 'select', 'options': [{'label': '不等边角钢 (Angle, L2 and L3 bars)', 'value': 'Angle, L2 and L3 bars'}, {'label': '对称 T型翼板 (Symmetric T-bar)', 'value': 'T-bar'}, {'label': '球扁钢 (HP Bulb)', 'value': 'HP Bulb'}, {'label': '扁钢 (Flat Bar)', 'value': 'Flat Bar'}]}, {'key': 'bf', 'label': '翼板宽度 bf (mm)', 'val': 90.0}, {'key': 'tf_act', 'label': '翼板实际净厚度 tf_act (mm)', 'val': 12.0}, {'key': 'cf_cond', 'label': '是否为对称翼板 (Cf=22)', 'val': False, 'type': 'select', 'options': [{'label': '否 (非对称 Cf=12)', 'value': False}, {'label': '是 (对称T型 Cf=22)', 'value': True}]}], 'sample_data': [{'sw': 850.0, 'ReH': 355.0, 'Cw': 100.0, 'ptype': 'Angle, L2 and L3 bars', 'bf': 90.0, 'tf_act': 12.0, 'cf_cond': False}, {'sw': 800.0, 'ReH': 315.0, 'Cw': 100.0, 'ptype': 'T-bar', 'bf': 150.0, 'tf_act': 14.0, 'cf_cond': True}], 'aliases': [], 'agent_tool_name': 'calculate_psm_buckling', 'agent_category': '特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'keywords': ['PSM屈曲', '主要支撑构件屈曲', 'psm buckling', '腹板屈曲'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stiffener_buckling', 'title': '🛡️ 骨材腹板/翼板受压屈曲校核 (stiffener_buckling)', 'category': '⚙️ 特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'calc_func_name': 'calc_stiffener_buckling', 'endpoint': '/api/v1/dnv/special/stiffener_buckling', 'rule_ref': 'DNV Pt.3 Ch.8 Sec.3', 'description': '', 'fields': [{'sectionHeader': '1. 型材截面与腹板高度'}, {'key': 'ptype', 'label': '型材类别 ptype', 'val': 'Angle, L2 and L3 bars', 'type': 'select', 'options': [{'label': '角钢 (Angle, L2 and L3 bars)', 'value': 'Angle, L2 and L3 bars'}, {'label': '球扁钢 (HP Bulb)', 'value': 'HP Bulb'}, {'label': 'T型钢 (T-bar)', 'value': 'T-bar'}, {'label': '扁钢 (Flat Bar)', 'value': 'Flat Bar'}]}, {'key': 'hw', 'label': '腹板高度 hw (mm)', 'val': 220.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 355.0}, {'sectionHeader': '2. 翼板尺寸与屈曲系数条件'}, {'key': 'bf', 'label': '翼板宽度 bf (mm)', 'val': 90.0}, {'key': 'tf_act', 'label': '翼板实际厚度 tf_act (mm)', 'val': 12.0}, {'key': 'cf_cond', 'label': '是否为对称翼板 (Cf=22)', 'val': False, 'type': 'select', 'options': [{'label': '否 (非对称 Cf=12)', 'value': False}, {'label': '是 (对称翼板 Cf=22)', 'value': True}]}, {'key': 'cw_cond', 'label': '扁钢腹板屈曲系数条件 cw_cond', 'val': 'Default (Cw=22)'}], 'sample_data': [{'hw': 220.0, 'ReH': 355.0, 'ptype': 'Angle, L2 and L3 bars', 'bf': 90.0, 'tf_act': 12.0, 'cf_cond': False, 'cw_cond': 'Default (Cw=22)'}, {'hw': 240.0, 'ReH': 315.0, 'ptype': 'HP Bulb', 'bf': 0.0, 'tf_act': 11.0, 'cf_cond': False, 'cw_cond': 'Default (Cw=22)'}], 'aliases': [], 'agent_tool_name': 'calculate_stiffener_buckling', 'agent_category': '特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'keywords': ['骨材屈曲', '纵骨屈曲', 'stiffener buckling'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'stiffener_psm_web', 'title': '🔩 PSM 腹板防屈折加强筋智能选型 (stiffener_psm_web)', 'category': '⚙️ 特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'calc_func_name': 'calc_stiffener_psm_web', 'endpoint': '/api/v1/dnv/special/stiffener_psm_web', 'rule_ref': 'DNV Pt.3 Ch.8 Sec.4', 'description': '', 'fields': [{'sectionHeader': '1. PSM 腹板布置与几何参数'}, {'key': 'arr', 'label': '加强筋布置方向 arr', 'val': 'A: 平行于PSM跨距 (Fitted along PSM span)', 'type': 'select', 'options': [{'label': 'A: 平行于PSM跨距 (Fitted along PSM span)', 'value': 'A: 平行于PSM跨距 (Fitted along PSM span)'}, {'label': 'B: 垂直于PSM跨距 (Perpendicular to PSM span)', 'value': 'B: 垂直于PSM跨距 (Perpendicular to PSM span)'}]}, {'key': 'l', 'label': '加强筋跨长 l (m)', 'val': 2.4}, {'key': 's', 'label': '加强筋间距 s (mm)', 'val': 800.0}, {'key': 'tw', 'label': 'PSM 腹板净厚度 tw (mm)', 'val': 12.0}, {'key': 'c', 'label': '刚度系数 c', 'val': 0.72}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 355.0}, {'sectionHeader': '2. 自动寻优与手动校核参数'}, {'key': 'iter_ptype', 'label': '加强筋型材类别 iter_ptype', 'val': '球扁钢 (HP Bulb)', 'type': 'select', 'options': [{'label': '球扁钢 (HP Bulb)', 'value': '球扁钢 (HP Bulb)'}, {'label': '不等边角钢 (Angle)', 'value': 'Angle'}, {'label': '焊接T型钢 (Welded T)', 'value': 'Welded T'}, {'label': '扁钢 (Flat Bar)', 'value': 'Flat Bar'}]}, {'key': 'iter_cf', 'label': '翼板对称条件 iter_cf', 'val': False, 'type': 'select', 'options': [{'label': '否 (Cf=12)', 'value': False}, {'label': '是 (对称 Cf=22)', 'value': True}]}, {'key': 'iter_cw', 'label': '扁钢 Cw 条件 iter_cw', 'val': 'Default (Cw=22)'}, {'key': 'manual_check', 'label': '是否启用手动尺寸校核 manual_check', 'val': False, 'type': 'select', 'options': [{'label': '否 (自动从型材库推荐最优规格)', 'value': False}, {'label': '是 (手动校核指定规格)', 'value': True}]}, {'key': 'manual_hw', 'label': '手动校核腹板高 manual_hw (mm)', 'val': 160.0}, {'key': 'manual_tw', 'label': '手动校核腹板厚 manual_tw (mm)', 'val': 8.0}, {'key': 'manual_bf', 'label': '手动校核翼板宽 manual_bf (mm)', 'val': 0.0}, {'key': 'manual_tf', 'label': '手动校核翼板厚 manual_tf (mm)', 'val': 0.0}], 'sample_data': [{'arr': 'A: 平行于PSM跨距 (Fitted along PSM span)', 'ReH': 355.0, 'l': 2.4, 'c': 0.72, 's': 800.0, 'tw': 12.0, 'iter_ptype': '球扁钢 (HP Bulb)', 'iter_cf': False, 'iter_cw': 'Default (Cw=22)', 'manual_check': False, 'manual_hw': 160.0, 'manual_tw': 8.0, 'manual_bf': 0.0, 'manual_tf': 0.0}, {'arr': 'B: 垂直于PSM跨距 (Perpendicular to PSM span)', 'ReH': 315.0, 'l': 2.2, 'c': 0.72, 's': 750.0, 'tw': 13.0, 'iter_ptype': '球扁钢 (HP Bulb)', 'iter_cf': False, 'iter_cw': 'Default (Cw=22)', 'manual_check': True, 'manual_hw': 180.0, 'manual_tw': 9.0, 'manual_bf': 0.0, 'manual_tf': 0.0}], 'aliases': [], 'agent_tool_name': 'calculate_stiffener_psm_web', 'agent_category': '特殊载荷与屈曲校核 (Special Requirements & Buckling)', 'keywords': ['PSM腹板加强筋', '防屈折加强筋', 'stiffener psm web'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'min_thickness_plating', 'title': '📏 规范表格板格最小净厚度 (min_thickness_plating)', 'category': '📏 规范最小构件厚度 (Minimum Scantling Thickness)', 'calc_func_name': 'calc_min_thickness_plating', 'endpoint': '/api/v1/dnv/min_thickness/plating', 'rule_ref': 'DNV Pt.3 Ch.6 Sec.3', 'description': '', 'fields': [{'sectionHeader': '1. 构件分类与位置'}, {'key': 'element', 'label': '构件大类', 'val': 'Shell', 'type': 'select', 'options': [{'label': '外板 (Shell Envelope)', 'value': 'Shell'}, {'label': '甲板 (Deck)', 'value': 'Deck'}, {'label': '内底板 (Inner bottom)', 'value': 'Inner bottom'}, {'label': '舱壁 (Bulkheads)', 'value': 'Bulkheads'}]}, {'key': 'location', 'label': '位置描述', 'val': 'Keel', 'type': 'select', 'options': [{'label': '平板龙骨 (Keel)', 'value': 'Keel'}, {'label': '船底、舭部及海底门板 (Bottom, bilge and sea chest boundaries)', 'value': 'Bottom, bilge and sea chest boundaries'}, {'label': '舷侧外板 (Side)', 'value': 'Side'}, {'label': '强力甲板与露天甲板 (Weather deck and strength deck)', 'value': 'Weather deck and strength deck'}, {'label': '其他甲板与平台 (Other decks)', 'value': 'Other decks'}, {'label': '散货船货舱内底 (Cargo holds of bulk carriers)', 'value': 'Cargo holds of bulk carriers'}, {'label': '其他舱室内底 (Other spaces)', 'value': 'Other spaces'}, {'label': '水密横舱壁与防荡舱壁 (Watertight bulkheads and wash bulkheads)', 'value': 'Watertight bulkheads and wash bulkheads'}, {'label': '液货舱舱壁 (Cargo tank bulkheads)', 'value': 'Cargo tank bulkheads'}]}, {'sectionHeader': '2. 船长与材料系数'}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'k', 'label': '材料系数 k (1.0 = Q235, 0.78 = A32, 0.72 = A36)', 'val': 1.0}], 'sample_data': [{'element': 'Shell', 'location': 'Keel', 'L': 180.0, 'k': 1.0}, {'element': 'Shell', 'location': 'Bottom, bilge and sea chest boundaries', 'L': 200.0, 'k': 0.78}, {'element': 'Deck', 'location': 'Weather deck and strength deck', 'L': 220.0, 'k': 0.72}, {'element': 'Inner bottom', 'location': 'Other spaces', 'L': 200.0, 'k': 1.0}], 'aliases': ['min_thickness'], 'agent_tool_name': 'calculate_min_thickness_plating', 'agent_category': '最低板厚系列 (Minimum Thickness)', 'keywords': ['最小板厚', 'min thickness', 't_min', '最低板厚', '板格厚度', '外板最小厚度', '甲板最小厚度'], 'auto_inject': ['L', 'k'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'min_thickness_psm', 'title': '🏗️ 主要支撑构件 PSM 最小板厚 (min_thickness_psm)', 'category': '📏 规范最小构件厚度 (Minimum Scantling Thickness)', 'calc_func_name': 'calc_min_thickness_psm', 'endpoint': '/api/v1/dnv/min_thickness/psm', 'rule_ref': 'DNV Pt.3 Ch.6 Sec.4', 'description': '', 'fields': [{'sectionHeader': '1. 主要支撑构件分类'}, {'key': 'element_desc', 'label': '构件类型描述', 'val': 'Floors in general', 'type': 'select', 'options': [{'label': '双层底普通肋板 (Floors in general)', 'value': 'Floors in general'}, {'label': '双层底纵桁 (Bottom and inner bottom girders)', 'value': 'Bottom and inner bottom girders'}, {'label': '货舱区横向强肋骨 (Transverse web frames in cargo holds)', 'value': 'Transverse web frames in cargo holds'}, {'label': '甲板强横梁与纵桁 (Deck transverses and deck girders)', 'value': 'Deck transverses and deck girders'}, {'label': '舱壁强桁与桁材 (Bulkhead web frames and vertical stringers)', 'value': 'Bulkhead web frames and vertical stringers'}]}, {'sectionHeader': '2. 船长与材料系数'}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'k', 'label': '材料系数 k', 'val': 1.0}], 'sample_data': [{'element_desc': 'Floors in general', 'L': 180.0, 'k': 1.0}, {'element_desc': 'Bottom and inner bottom girders', 'L': 200.0, 'k': 0.78}, {'element_desc': 'Transverse web frames in cargo holds', 'L': 220.0, 'k': 0.72}], 'aliases': [], 'agent_tool_name': 'calculate_min_thickness_psm', 'agent_category': '最低板厚系列 (Minimum Thickness)', 'keywords': ['主要支撑构件最低板厚', 'PSM最小板厚', '实肋板最低厚度'], 'auto_inject': ['L', 'k'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'min_thickness_stiffener', 'title': '🔩 骨材及肘板最小净板厚 (min_thickness_stiffener)', 'category': '📏 规范最小构件厚度 (Minimum Scantling Thickness)', 'calc_func_name': 'calc_min_thickness_stiffener', 'endpoint': '/api/v1/dnv/min_thickness/stiffener', 'rule_ref': 'DNV Pt.3 Ch.6 Sec.5', 'description': '', 'fields': [{'sectionHeader': '1. 骨材位置分类'}, {'key': 'location', 'label': '骨材位置', 'val': 'Other structure', 'type': 'select', 'options': [{'label': '常规普通骨材 (Other structure)', 'value': 'Other structure'}, {'label': '船底纵骨 (Bottom longitudinals)', 'value': 'Bottom longitudinals'}, {'label': '舷侧肋骨与纵骨 (Side frames and stiffeners)', 'value': 'Side frames and stiffeners'}, {'label': '内底纵骨 (Inner bottom stiffeners)', 'value': 'Inner bottom stiffeners'}, {'label': '舱壁边界骨材 (Tank boundaries)', 'value': 'Tank boundaries'}]}, {'sectionHeader': '2. 船长与材料系数'}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'k', 'label': '材料系数 k', 'val': 1.0}], 'sample_data': [{'location': 'Other structure', 'L': 180.0, 'k': 1.0}, {'location': 'Bottom longitudinals', 'L': 200.0, 'k': 0.78}, {'location': 'Side frames and stiffeners', 'L': 220.0, 'k': 0.72}], 'aliases': [], 'agent_tool_name': 'calculate_min_thickness_stiffener', 'agent_category': '最低板厚系列 (Minimum Thickness)', 'keywords': ['骨材最低板厚', 'stiffener min thickness', '纵骨腹板最低厚度'], 'auto_inject': ['L', 'k'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'section_properties', 'title': '📐 骨材与带板组合截面力学特性 (section_properties)', 'category': '📐 构件截面力学与节点 (Mechanics & Details)', 'calc_func_name': 'calc_section_properties', 'endpoint': '/api/v1/dnv/section_properties', 'rule_ref': 'DNV Pt.3 Ch.3 Sec.7', 'description': '', 'fields': [{'sectionHeader': '1. 型材截面形式与几何'}, {'key': 'ptype', 'label': '型材类别', 'val': 'HP Bulb', 'type': 'select', 'options': [{'label': '球扁钢 (HP Bulb)', 'value': 'HP Bulb'}, {'label': 'T型钢 (T-bar / Welded T)', 'value': 'T-bar'}, {'label': '角钢 (Angle / L-profile)', 'value': 'Angle'}, {'label': '扁钢 (Flat Bar)', 'value': 'Flat Bar'}]}, {'key': 'hw', 'label': '腹板高度 hw (mm)', 'val': 240.0}, {'key': 'tw', 'label': '腹板厚度 tw (mm)', 'val': 11.0}, {'key': 'bf', 'label': '翼板宽度 bf (mm，球扁钢/扁钢填0)', 'val': 0.0}, {'key': 'tf', 'label': '翼板厚度 tf (mm，球扁钢/扁钢填0)', 'val': 0.0}, {'sectionHeader': '2. 附连带板 (Attached Plating)'}, {'key': 'b_attached', 'label': '附连带板宽度 (mm)', 'val': 800.0}, {'key': 't_deck', 'label': '附连带板厚度 (mm)', 'val': 12.0}], 'sample_data': [{'ptype': 'HP Bulb', 'hw': 200, 'tw': 10, 'bf': 0, 'tf': 0, 'b_attached': 800, 't_deck': 12}, {'ptype': 'HP Bulb', 'hw': 240, 'tw': 11, 'bf': 0, 'tf': 0, 'b_attached': 800, 't_deck': 14}, {'ptype': 'T-bar', 'hw': 300, 'tw': 10, 'bf': 100, 'tf': 12, 'b_attached': 800, 't_deck': 12}, {'ptype': 'Flat Bar', 'hw': 150, 'tw': 12, 'bf': 0, 'tf': 0, 'b_attached': 800, 't_deck': 12}], 'aliases': ['section'], 'agent_tool_name': 'calculate_section_properties', 'agent_category': '构件截面与肘板设计 (Section & Bracket)', 'keywords': ['剖面模数', '惯性矩', '球扁钢', 'HP Bulb', '角钢', 'T型钢', '截面特性', '带板'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'bracket', 'title': '📐 端部肘板臂长与净/毛板厚校核 (bracket)', 'category': '📐 构件截面力学与节点 (Mechanics & Details)', 'calc_func_name': 'calc_bracket_arm_and_thickness', 'endpoint': '/api/v1/dnv/bracket', 'rule_ref': 'DNV Pt.3 Ch.3 Sec.6', 'description': '', 'fields': [{'sectionHeader': '1. 骨材与端部连接'}, {'key': 'hstf', 'label': '骨材腹板高度 hstf (mm)', 'val': 240.0}, {'key': 'section_modulus', 'label': '骨材截面模数 W (cm³)', 'val': 380.0}, {'key': 'corrosion_margin', 'label': '腐蚀裕量 (mm)', 'val': 1.5}, {'key': 'bracket_reh', 'label': '肘板材料屈服极限 bracket_reh (N/mm²)', 'val': 235.0}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0}, {'key': 'connection_type', 'label': '端部连接形式', 'val': 'c', 'type': 'select', 'options': [{'label': '形式 c (普通角接臂长 1.8h)', 'value': 'c'}, {'label': '形式 d (搭接/加强臂长 2.2h)', 'value': 'd'}]}, {'key': 'location', 'label': '构件所处位置描述', 'val': 'General'}], 'sample_data': [{'hstf': 200.0, 'section_modulus': 280.0, 'corrosion_margin': 1.5, 'bracket_reh': 235.0, 'L': 200.0, 'connection_type': 'c', 'location': 'General'}, {'hstf': 240.0, 'section_modulus': 380.0, 'corrosion_margin': 1.5, 'bracket_reh': 235.0, 'L': 200.0, 'connection_type': 'c', 'location': 'General'}, {'hstf': 300.0, 'section_modulus': 520.0, 'corrosion_margin': 1.5, 'bracket_reh': 315.0, 'L': 220.0, 'connection_type': 'd', 'location': 'General'}], 'aliases': ['bracket_design'], 'agent_tool_name': 'calculate_bracket_design', 'agent_category': '构件截面与肘板设计 (Section & Bracket)', 'keywords': ['肘板', 'bracket', '端部支撑肘板', '肘板臂长', '屈曲校核'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_bracket_design_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'abs_watertight', 'title': '💧 ABS 水密舱壁板厚与骨材计算 (abs_watertight)', 'category': '💧 ABS 船级社规范 (ABS Rules)', 'calc_func_name': 'calc_abs_watertight_bulkhead', 'endpoint': '/api/v1/abs/watertight', 'rule_ref': 'ABS Rules Part 3 Ch.2 Sec.9', 'description': '', 'fields': [{'key': 'spacing', 'label': '肋距 spacing (mm)', 'val': 600.0}, {'key': 'head', 'label': '水头高度 head (m)', 'val': 7.5}, {'key': 'yield_strength', 'label': '屈服极限 (N/mm²)', 'val': 355.0}, {'key': 'k', 'label': 'ABS 板材位置系数 k', 'val': 1.0}, {'key': 'stiff_c', 'label': '骨材边界系数 stiff_c', 'val': 0.9}, {'key': 'stiff_s', 'label': '骨材间距 stiff_s (m)', 'val': 0.6}, {'key': 'stiff_l', 'label': '骨材跨距 stiff_l (m)', 'val': 2.44}, {'key': 'description', 'label': '舱壁位置描述', 'val': 'WT BHD Frame 30'}], 'sample_data': [{'spacing': 600.0, 'head': 7.0, 'yield_strength': 235.0, 'k': 1.0, 'stiff_c': 0.9, 'stiff_s': 0.6, 'stiff_l': 2.44, 'description': 'WT BHD Frame 30'}, {'spacing': 650.0, 'head': 8.0, 'yield_strength': 315.0, 'k': 1.0, 'stiff_c': 0.9, 'stiff_s': 0.65, 'stiff_l': 2.5, 'description': 'WT BHD Frame 55'}, {'spacing': 700.0, 'head': 9.5, 'yield_strength': 355.0, 'k': 1.0, 'stiff_c': 0.9, 'stiff_s': 0.7, 'stiff_l': 2.6, 'description': 'WT BHD Frame 80'}], 'aliases': [], 'agent_tool_name': 'calculate_abs_watertight', 'agent_category': 'ABS 规范模块 (ABS Rules)', 'keywords': ['ABS水密舱壁', 'ABS watertight', '水密舱壁板厚'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'abs_tank_plating', 'title': '🛢️ ABS 深舱/油舱板厚计算 (abs_tank_plating)', 'category': '💧 ABS 船级社规范 (ABS Rules)', 'calc_func_name': 'calc_abs_tank_plating', 'endpoint': '/api/v1/abs/tank_plating', 'rule_ref': 'ABS Rules Part 3 Ch.2 Sec.2', 'description': '', 'fields': [{'key': 'tank', 'label': '液舱名称 tank', 'val': 'Deep Tank'}, {'key': 'spacing', 'label': '肋距 spacing (mm)', 'val': 500.0}, {'key': 'air_pipe', 'label': '透气管高度 air_pipe (m)', 'val': 12.5}, {'key': 'top', 'label': '舱顶高度 top (m)', 'val': 1.7}, {'key': 'bottom', 'label': '舱底高度 bottom (m)', 'val': 0.0}, {'key': 'deck', 'label': '甲板高度 deck (m)', 'val': 8.8}, {'key': 'draft', 'label': '吃水 draft (m)', 'val': 6.2}, {'key': 'density', 'label': '液体密度 density (t/m³)', 'val': 1.025}, {'key': 'yield_strength', 'label': '钢材屈服极限 (N/mm²)', 'val': 355.0}, {'key': 'k', 'label': '板厚系数 k', 'val': 1.0}], 'sample_data': [{'tank': 'Deep Tank', 'spacing': 500.0, 'air_pipe': 12.0, 'top': 1.5, 'bottom': 0.0, 'deck': 8.8, 'draft': 6.0, 'density': 1.025, 'yield_strength': 355.0, 'k': 1.0}, {'tank': 'Fuel Oil Tank', 'spacing': 550.0, 'air_pipe': 14.0, 'top': 2.0, 'bottom': 0.0, 'deck': 9.5, 'draft': 7.5, 'density': 1.025, 'yield_strength': 355.0, 'k': 1.0}], 'aliases': [], 'agent_tool_name': 'calculate_abs_tank_plating', 'agent_category': 'ABS 规范模块 (ABS Rules)', 'keywords': ['ABS深油舱', 'ABS tank', '油舱板厚'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': None})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'acceleration', 'title': '🚢 船舶运动与三维空间加速度场 (acceleration)', 'category': '🚢 船舶运动与加速度 (Ship Motions & Accelerations)', 'calc_func_name': 'calc_acceleration', 'endpoint': '/api/v1/dnv/acceleration', 'rule_ref': 'DNV Pt.3 Ch.4 Sec.3', 'description': '', 'fields': [{'sectionHeader': '1. 船型主尺度与吃水'}, {'key': 'L', 'label': '船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'D', 'label': '型深 D (m)', 'val': 18.0, 'required': True}, {'key': 'T_sc', 'label': '结构吃水 T_sc (m)', 'val': 11.5, 'required': True}, {'key': 'T_lc', 'label': '营运工况吃水 T_lc (m)', 'val': 11.5}, {'key': 'Delta', 'label': '排水量 Delta (t, 0或留空按Cb自动推算)', 'val': 59300.0}, {'sectionHeader': '2. 空间计算点坐标与稳性参数'}, {'key': 'x', 'label': '计算点距 AP 纵向距离 x (m)', 'val': 50.0}, {'key': 'y', 'label': '计算点距 CL 横向距离 y (m)', 'val': 5.0}, {'key': 'z', 'label': '计算点距 BL 垂向距离 z (m)', 'val': 8.0}, {'key': 'GM', 'label': '初稳性高 GM (m, 留空/0默认0.07*B, 最小0.05*B)', 'val': 2.25}, {'key': 'kr', 'label': '横摇回转半径 kr (m, 留空/0默认0.39*B)', 'val': 12.55}, {'key': 'f_ps', 'label': '载荷工况系数 f_ps', 'val': 1.0}, {'key': 'f_BK', 'label': '舭龙骨配置系数 f_BK (1.0=有, 1.2=无)', 'val': 1.0}, {'key': 'is_fatigue', 'label': '是否为疲劳评估工况', 'val': False, 'type': 'select', 'options': [{'label': '否 (极值强度评估)', 'value': False}, {'label': '是 (疲劳评估工况)', 'value': True}]}], 'agent_extra_fields': [{'key': 'Cb', 'label': '方形系数 Cb (0或留空推算Delta)', 'val': 0.8, 'agent_only': True}], 'sample_data': [{'L': 200.0, 'B': 32.2, 'D': 18.0, 'T_sc': 11.5, 'T_lc': 11.5, 'Delta': 59300.0, 'x': 50.0, 'y': 5.0, 'z': 8.0, 'GM': 2.25, 'kr': 12.55, 'f_ps': 1.0, 'f_BK': 1.0, 'is_fatigue': False}, {'L': 200.0, 'B': 32.2, 'D': 18.0, 'T_sc': 11.5, 'T_lc': 11.5, 'Delta': 59300.0, 'x': 100.0, 'y': 8.0, 'z': 10.0, 'GM': 2.5, 'kr': 12.8, 'f_ps': 1.0, 'f_BK': 1.0, 'is_fatigue': False}], 'aliases': ['ship_acceleration'], 'agent_tool_name': 'calculate_ship_acceleration', 'agent_category': '空间动态加速度 (Ship Accelerations)', 'keywords': ['加速度', 'acceleration', '横摇周期', '纵摇周期', '横摇角', 'ax', 'ay', 'az', '动态载荷'], 'auto_inject': ['L', 'B', 'D', 'T_sc', 'Cb'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_ship_acceleration_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_stem_breasthook', 'title': '⚓ 首柱与首尖舱制荡隔板校核 (special_stem_breasthook)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_stem_and_breasthook', 'endpoint': '/api/v1/dnv/special/stem_breasthook', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [1]', 'description': '', 'fields': [{'sectionHeader': '1. 首柱与隔板几何参数'}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'stem_type', 'label': '首柱类型', 'val': 'plate', 'type': 'select', 'options': [{'value': 'plate', 'label': '板首柱 (Plate stem)'}, {'value': 'bar', 'label': '棒首柱 (Bar stem)'}]}, {'key': 'S_B', 'label': '首尖舱肋距间距 S_B (m)', 'val': 1.8}, {'key': 's', 'label': '制荡隔板加筋间距 s (mm)', 'val': 800.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_plate_stem_actual_gross', 'label': '实选板首柱毛厚度 (mm, 可选)', 'val': 22.0}, {'key': 'A_b_actual', 'label': '实选棒首柱截面积 A_b (cm², 可选)', 'val': 260.0}, {'key': 't_w_actual_gross', 'label': '实选隔板毛厚度 (mm, 可选)', 'val': 14.0}], 'sample_data': [{'L': 200.0, 'stem_type': 'plate', 'S_B': 1.8, 's': 800.0, 'ReH': 235.0, 't_corr': 1.5, 't_plate_stem_actual_gross': 22.0, 'A_b_actual': 260.0, 't_w_actual_gross': 14.0}, {'L': 250.0, 'stem_type': 'bar', 'S_B': 2.0, 's': 750.0, 'ReH': 315.0, 't_corr': 1.5, 't_plate_stem_actual_gross': 25.0, 'A_b_actual': 320.0, 't_w_actual_gross': 15.0}], 'aliases': ['stem_breasthook', 'stem_and_breasthook'], 'agent_tool_name': 'calculate_stem_and_breasthook', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '首柱', '板首柱', '棒首柱', '首导板', '制荡隔板', 'breasthook', 'stem', 'Sec.6'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_stem_and_breasthook_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_propeller_post', 'title': '⚙️ 螺旋桨柱毛尺寸与轴包板厚度 (special_propeller_post)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_propeller_post', 'endpoint': '/api/v1/dnv/special/propeller_post', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [2]', 'description': '', 'fields': [{'sectionHeader': '1. 螺旋桨柱与轴包板参数'}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'post_type', 'label': '制造类型', 'val': 'welded', 'type': 'select', 'options': [{'value': 'welded', 'label': '焊接型 (Welded)'}, {'value': 'cast', 'label': '铸钢型 (Cast)'}]}, {'key': 'd_p', 'label': '螺旋桨轴径 dp (mm)', 'val': 320.0}, {'key': 'has_sole_piece', 'label': '底部是否设支掌 (Sole piece)', 'val': 'true', 'type': 'select', 'options': [{'value': 'true', 'label': '是 (设支掌, 无折减)'}, {'value': 'false', 'label': '否 (悬臂, 模数允许折减至85%)'}]}, {'key': 't_boss_actual_gross', 'label': '实选轴毂毛厚度 (mm, 可选)', 'val': 85.0}, {'key': 'Zx_actual', 'label': '实选螺旋桨柱截面模数 Zx (cm³, 可选)', 'val': 4200.0}], 'sample_data': [{'L': 200.0, 'post_type': 'welded', 'd_p': 450.0, 'has_sole_piece': True, 't_boss_actual_gross': 38.0, 'Zx_actual': 4200.0}, {'L': 220.0, 'post_type': 'cast', 'd_p': 500.0, 'has_sole_piece': False, 't_boss_actual_gross': 42.0, 'Zx_actual': 4800.0}], 'aliases': ['propeller_post'], 'agent_tool_name': 'calculate_propeller_post', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '螺旋桨柱', '艉框架', 'propeller post', 'stern frame', '轴包板', '轴毂', 'bossing', 'Sec.6'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_propeller_post_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_sea_chest', 'title': '🌊 海底门箱围壁板厚与骨材截面模数 (special_sea_chest)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_sea_chest', 'endpoint': '/api/v1/dnv/special/sea_chest', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [3]', 'description': '', 'fields': [{'sectionHeader': '1. 海底门围壁与骨材参数'}, {'key': 'b', 'label': '围壁板格宽度 b (mm)', 'val': 800.0}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 800.0}, {'key': 'l_bdg', 'label': '骨材跨距 l_bdg (m)', 'val': 2.5}, {'key': 'P_o', 'label': '吹扫设计压力 Po (bar, 规范要求>=2.0)', 'val': 2.0}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_actual_gross', 'label': '实选围壁毛厚度 (mm, 可选)', 'val': 14.0}, {'key': 'Z_actual', 'label': '实选骨材截面模数 (cm³, 可选)', 'val': 320.0}], 'sample_data': [{'L': 200.0, 'b': 800.0, 's': 800.0, 'l_bdg': 2.5, 'P_o': 2.0, 'ReH': 235.0, 't_corr': 1.5, 't_actual_gross': 15.0, 'Z_actual': 320.0}, {'L': 220.0, 'b': 750.0, 's': 750.0, 'l_bdg': 2.2, 'P_o': 2.5, 'ReH': 315.0, 't_corr': 1.5, 't_actual_gross': 16.0, 'Z_actual': 350.0}], 'aliases': ['sea_chest'], 'agent_tool_name': 'calculate_sea_chest', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '海底门', 'sea chest', '吹扫压力', 'P_o', '海底门骨材', '海水箱', 'Sec.6'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_sea_chest_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_thruster_tunnel', 'title': '🔄 侧推器筒壁厚与支架过渡圆角 (special_thruster_tunnel)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_thruster_tunnel', 'endpoint': '/api/v1/dnv/special/thruster_tunnel', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [4]', 'description': '', 'fields': [{'sectionHeader': '1. 侧推器筒体与支架参数'}, {'key': 'd', 'label': '筒体内径 d (mm)', 'val': 1200.0}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0}, {'key': 't_s_gr', 'label': '支架毛厚度 ts_gr (mm)', 'val': 20.0}, {'key': 'alpha_W', 'label': '相交夹角 alpha_W (°)', 'val': 45.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_side_shell_net', 'label': '相邻舷侧外板净板厚 (mm)', 'val': 12.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_actual_gross', 'label': '实选筒壁毛厚度 (mm, 可选)', 'val': 16.0}, {'key': 'R_actual', 'label': '实选打磨过渡圆角 R (mm, 可选)', 'val': 20.0}, {'key': 'n_rpm', 'label': '侧推最大转速 n_rpm (rpm, 可选)', 'val': 300.0}, {'key': 'z_blades', 'label': '螺旋桨叶片数 z_blades (可选)', 'val': 4}], 'sample_data': [{'L': 200.0, 'd': 1200.0, 't_s_gr': 20.0, 'alpha_W': 45.0, 't_side_shell_net': 12.0, 'ReH': 235.0, 't_corr': 1.5, 't_actual_gross': 22.0, 'R_actual': 20.0, 'n_rpm': 300.0, 'z_blades': 4}, {'L': 240.0, 'd': 1500.0, 't_s_gr': 22.0, 'alpha_W': 50.0, 't_side_shell_net': 14.0, 'ReH': 315.0, 't_corr': 1.5, 't_actual_gross': 24.0, 'R_actual': 25.0, 'n_rpm': 320.0, 'z_blades': 4}], 'aliases': ['thruster_tunnel'], 'agent_tool_name': 'calculate_thruster_tunnel', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '侧推', '侧推器筒体', 'thruster tunnel', '首侧推', '艉侧推', '齿轮箱支架', 'Sec.6'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_thruster_tunnel_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_machinery_foundation', 'title': '🏭 机械基座内底加倍与座板推荐厚度 (special_machinery_foundation)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_machinery_foundation', 'endpoint': '/api/v1/dnv/special/machinery_foundation', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [5]', 'description': '', 'fields': [{'sectionHeader': '1. 机械基座与功率参数'}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0}, {'key': 'P_S', 'label': '发动机最大额定功率 P_S (kW)', 'val': 4500.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_ib_actual_gross', 'label': '内底螺栓处实选毛厚度 (mm, 可选)', 'val': 25.0}, {'key': 't_seat_actual_gross', 'label': '基座面板实选毛厚度 (mm, 可选)', 'val': 45.0}], 'sample_data': [{'L': 200.0, 'P_S': 3000.0, 'ReH': 235.0, 't_corr': 1.5, 't_ib_actual_gross': 25.0, 't_seat_actual_gross': 40.0}, {'L': 250.0, 'P_S': 5000.0, 'ReH': 315.0, 't_corr': 1.5, 't_ib_actual_gross': 28.0, 't_seat_actual_gross': 45.0}], 'aliases': ['machinery_foundation'], 'agent_tool_name': 'calculate_machinery_foundation', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '主机基座', '机械基座', 'machinery foundation', '推力轴承基座', '内底加倍', '座板厚度', 'Sec.6'], 'auto_inject': ['L'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_machinery_foundation_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_box_cooler', 'title': '❄️ 箱式冷却器与水下伸缩设备隔离舱 (special_box_cooler)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_box_cooler_and_equipment', 'endpoint': '/api/v1/dnv/special/box_cooler_and_equipment', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [6] & [7]', 'description': '', 'fields': [{'sectionHeader': '1. 箱式冷却器与隔离舱参数'}, {'key': 's', 'label': '冷却器垂直加筋间距 s (mm)', 'val': 600.0}, {'key': 'd_opening', 'label': '船体外板开孔最大尺寸 d (mm)', 'val': 800.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_divider_actual_gross', 'label': '分隔板实选毛厚度 (mm, 可选)', 'val': 14.0}, {'key': 't_base_actual_gross', 'label': '冷却器底板实选毛厚度 (mm, 可选)', 'val': 40.0}], 'sample_data': [{'s': 600.0, 'd_opening': 800.0, 'ReH': 235.0, 't_corr': 1.5, 't_divider_actual_gross': 14.0, 't_base_actual_gross': 40.0}, {'s': 650.0, 'd_opening': 900.0, 'ReH': 315.0, 't_corr': 1.5, 't_divider_actual_gross': 15.0, 't_base_actual_gross': 42.0}], 'aliases': ['box_cooler', 'box_cooler_and_equipment'], 'agent_tool_name': 'calculate_box_cooler_and_equipment', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '箱式冷却器', 'box cooler', '水下伸缩设备', '声呐舱', '隔离舱', '许用应力', 'Sec.6'], 'auto_inject': [], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_box_cooler_and_equipment_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_berthing_impact', 'title': '🛳️ 靠泊撞击舷侧加强净板厚校核 (special_berthing_impact)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_berthing_impact', 'endpoint': '/api/v1/dnv/special/berthing_impact', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [8]', 'description': '', 'fields': [{'sectionHeader': '1. 靠泊撞击舷侧加强参数'}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'T_SC', 'label': '设计结构吃水 T_sc (m)', 'val': 11.5, 'required': True}, {'key': 'b', 'label': '舷侧肋骨间距 b (mm)', 'val': 800.0}, {'key': 'T_bal', 'label': '空载压载吃水 T_bal (m)', 'val': 6.0}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 't_actual_gross', 'label': '实选舷侧毛板厚 (mm, 可选)', 'val': 22.0}], 'sample_data': [{'L': 200.0, 'B': 32.2, 'T_SC': 11.5, 'b': 800.0, 'ReH': 235.0, 't_corr': 1.5, 'T_bal': 6.0, 't_actual_gross': 18.0}, {'L': 250.0, 'B': 44.0, 'T_SC': 14.5, 'b': 850.0, 'ReH': 315.0, 't_corr': 1.5, 'T_bal': 7.0, 't_actual_gross': 20.0}], 'aliases': ['berthing_impact'], 'agent_tool_name': 'calculate_berthing_impact', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '靠泊撞击', 'berthing impact', '拖轮靠泊', '舷侧防撞', '靠泊加强', 'Sec.6'], 'auto_inject': ['L', 'B', 'T_sc'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_berthing_impact_integrated'})
REGISTRY.register(_m)

_m = ModuleMeta(**{'id': 'special_wave_breaker', 'title': '🌊 首部破浪板冲击载荷与构件校核 (special_wave_breaker)', 'category': '🛠️ 专项船体结构校核 (DNV Pt.3 Ch.10 Sec.6)', 'calc_func_name': 'calc_wave_breaker', 'endpoint': '/api/v1/dnv/special/wave_breaker', 'rule_ref': 'DNV Pt.3 Ch.10 Sec.6 [9]', 'description': '', 'fields': [{'sectionHeader': '1. 首部防浪墙与鲸背甲板参数'}, {'key': 'L', 'label': '规范船长 L (m)', 'val': 200.0, 'required': True}, {'key': 'B', 'label': '型宽 B (m)', 'val': 32.2, 'required': True}, {'key': 'T_SC', 'label': '设计结构吃水 T_sc (m)', 'val': 11.5, 'required': True}, {'key': 'Cb', 'label': '方形系数 Cb', 'val': 0.8}, {'key': 'x', 'label': '计算位置距 AP 纵向距离 x (m)', 'val': 170.0}, {'key': 'z', 'label': '甲板计算点垂向高度 z (m)', 'val': 15.0}, {'key': 'z_b', 'label': '防浪墙底部高度 zb (m)', 'val': 14.5}, {'key': 'alpha_W', 'label': '防浪墙倾斜角 alpha_W (°)', 'val': 60.0}, {'key': 'P_D', 'label': '上层建筑甲板压力 P_D (kN/m², alpha_W<=20°生效)', 'val': 35.0}, {'key': 'b', 'label': '板格短边宽度 b (mm)', 'val': 800.0}, {'key': 's', 'label': '骨材间距 s (mm)', 'val': 800.0}, {'key': 'l_bdg', 'label': '骨材跨距 l_bdg (m)', 'val': 2.5}, {'key': 'ReH', 'label': '材料屈服极限 ReH (N/mm²)', 'val': 235.0}, {'key': 't_corr', 'label': '腐蚀裕量 t_corr (mm)', 'val': 1.5}, {'key': 'is_container_ship', 'label': '是否为集装箱船', 'val': 'true', 'type': 'select', 'options': [{'value': 'true', 'label': '是 (校验高度与宽度要求)'}, {'value': 'false', 'label': '否'}]}, {'key': 't_actual_gross', 'label': '实选防浪墙毛厚度 (mm, 可选)', 'val': 15.0}, {'key': 'Z_actual', 'label': '实选骨材截面模数 (cm³, 可选)', 'val': 280.0}], 'sample_data': [{'L': 200.0, 'B': 32.2, 'T_SC': 11.5, 'Cb': 0.8, 'x': 170.0, 'z': 15.0, 'z_b': 14.5, 'alpha_W': 60.0, 'P_D': 35.0, 'b': 800.0, 's': 800.0, 'l_bdg': 2.5, 'ReH': 235.0, 't_corr': 1.5, 'is_container_ship': True, 't_actual_gross': 15.0, 'Z_actual': 280.0}, {'L': 240.0, 'B': 36.0, 'T_SC': 12.5, 'Cb': 0.8, 'x': 204.0, 'z': 16.0, 'z_b': 15.5, 'alpha_W': 55.0, 'P_D': 40.0, 'b': 750.0, 's': 750.0, 'l_bdg': 2.4, 'ReH': 315.0, 't_corr': 1.5, 'is_container_ship': True, 't_actual_gross': 16.0, 'Z_actual': 300.0}], 'aliases': ['wave_breaker'], 'agent_tool_name': 'calculate_wave_breaker', 'agent_category': '特殊结构与专项构件 (DNV Pt.3 Ch.10 Sec.6)', 'keywords': ['特殊构件', '特殊结构', '专项结构', '专项构件', '防浪墙', 'wave breaker', '挡浪板', '鲸背甲板', '集装箱船防浪', 'P_BW', 'Sec.6'], 'auto_inject': ['L', 'B', 'T_sc', 'Cb'], 'expose_to_agent': True, 'agent_calc_func_name': 'calc_wave_breaker_integrated'})
REGISTRY.register(_m)

# =============================================================================
# DNV Pt.3 Ch.13 船体结构焊接规范 5 大核心计算与决策模块
# =============================================================================

_m = ModuleMeta(**{
    'id': 'dnv_weld_general',
    'title': '🔥 常规角焊缝尺寸与焊喉校核 (dnv_weld_general)',
    'category': '🔥 船体结构焊接规范 (DNV Pt.3 Ch.13)',
    'calc_func_name': 'calc_dnv_weld_general',
    'endpoint': '/api/v1/dnv/welding/general',
    'rule_ref': 'DNV Pt.3 Ch.13 Sec.1 [2.5]',
    'description': '计算常规角焊缝焊脚 t_leg、焊喉 t_throat，支持实选值合规校验、开孔折减与深熔焊折减',
    'fields': [
        {'sectionHeader': '1. 构件类别与建造厚度'},
        {'key': 'member_type', 'label': '构件类型', 'val': 'general_strength_member', 'type': 'select', 'options': [
            {'label': '强力主要构件 (General strength member, f_weld=0.25)', 'value': 'general_strength_member'},
            {'label': '次要轻型构件 (General light member, f_weld=0.15)', 'value': 'general_light_member'},
            {'label': '双层底纵桁 (Bottom shell girder, f_weld=0.20)', 'value': 'bottom_shell_girder'},
            {'label': '双层底普通肋板 (Bottom shell floor, f_weld=0.15)', 'value': 'bottom_shell_floor'},
            {'label': '舷侧强肋骨 (Side shell web frame, f_weld=0.20)', 'value': 'side_shell_web_frame'},
            {'label': '舷侧纵骨与骨材 (Side shell longitudinal, f_weld=0.15)', 'value': 'side_shell_longitudinal'},
            {'label': '水密舱壁边界 (Watertight boundary, f_weld=0.25)', 'value': 'watertight_boundary'},
            {'label': '液舱边界结构 (Tank boundary, f_weld=0.25)', 'value': 'tank_boundary'},
            {'label': '主机座纵桁 (Machinery bedplate girder, f_weld=0.35)', 'value': 'machinery_bedplate_girder'},
            {'label': '舵叶内部加强肋 (Rudder internal web, f_weld=0.40)', 'value': 'rudder_internal_web'},
        ]},
        {'key': 'location_desc', 'label': '具体位置描述', 'val': 'Cargo hold web frame'},
        {'key': 't_as_built', 'label': '建造厚度 t_as_built (mm)', 'val': 12.0, 'required': True},
        {'key': 'tank_type', 'label': '舱室介质类型 (决定环境系数 fc)', 'val': 'elsewhere', 'type': 'select', 'options': [
            {'label': '常规区域 / 非液舱 (fc = 1.0)', 'value': 'elsewhere'},
            {'label': '液体货舱 (Liquid cargo tank, fc = 1.1)', 'value': 'liquid_cargo_tank'},
            {'label': '压载水舱 (Water ballast tank, fc = 1.1)', 'value': 'ballast_tank'},
            {'label': '干散货舱 (Hold for dry bulk cargo, fc = 1.1)', 'value': 'dry_bulk_hold'},
            {'label': '污水井 (Bilge well, fc = 1.1)', 'value': 'bilge_well'},
            {'label': '薄膜舱边界 / 液化气舱 (Membrane / gas tank, fc = 1.1)', 'value': 'membrane_tank_boundary'},
        ]},
        {'key': 'weld_type', 'label': '焊接形式 (决定系数 f1)', 'val': 'double_continuous', 'type': 'select', 'options': [
            {'label': '双面连续角焊 (Double continuous, f1 = 0.30)', 'value': 'double_continuous'},
            {'label': '间歇焊 (Intermittent fillet, f1 = 0.38)', 'value': 'intermittent'},
            {'label': '单面连续角焊 (Single continuous fillet, f1 = 0.38)', 'value': 'single_continuous'},
        ]},
        {'sectionHeader': '2. 坡口、节距与开孔补偿'},
        {'key': 'bevelling_type', 'label': '边缘坡口形式', 'val': 'none', 'type': 'select', 'options': [
            {'label': '平口不开坡口 (Without bevelling, f2 = 1.0)', 'value': 'none'},
            {'label': '单边坡口部分熔透 (Partial penetration, f2 = min(f/t+0.35, 1.0))', 'value': 'partial_penetration'},
        ]},
        {'key': 'f_root_face', 'label': '坡口钝边尺寸 f (mm, 部分熔透时生效)', 'val': 3.0},
        {'key': 'intermittent_pitch', 'label': '间歇焊节距 s_ctr (mm, 间歇焊生效)', 'val': 150.0},
        {'key': 'intermittent_length', 'label': '间歇焊段长 l_weld (mm, 间歇焊生效)', 'val': 75.0},
        {'key': 'stiffener_spacing', 'label': '骨材间距 s (mm)', 'val': 800.0},
        {'key': 'cutout_web_length', 'label': '切口间腹板有效长度 lw (mm, 开孔>0.2s补偿)', 'val': 650.0},
        {'sectionHeader': '3. 材料参数与深熔焊折减'},
        {'key': 'k', 'label': '材料系数 k (NV-NS=1.0, NV32=0.78, NV36=0.72)', 'val': 1.0},
        {'key': 'ReH_weld', 'label': '焊材规定屈服强度 ReH_weld (N/mm², 0=自动匹配)', 'val': 0.0},
        {'key': 'f_weld', 'label': '焊缝系数 f_weld (0=依构件自动匹配 Table 3)', 'val': 0.0},
        {'key': 'is_deep_penetration', 'label': '是否采用深熔焊工艺', 'val': False, 'type': 'select', 'options': [
            {'label': '否 (常规角焊)', 'value': False},
            {'label': '是 (深熔焊折减，最大20%)', 'value': True},
        ]},
        {'key': 'throat_increase_pct', 'label': '深熔焊焊喉增量百分比 (0~100%)', 'val': 0.0},
        {'key': 'has_wps_prod_test', 'label': '是否具有持证WPS并经生产试板检验', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是 (额外折减 5%)', 'value': True},
        ]},
        {'key': 'is_longitudinal_strength_member_over_25mm', 'label': '是否为仅因总纵弯曲超25mm的强力纵向构件', 'val': False, 'type': 'select', 'options': [
            {'label': '否 (tw = t_as_built)', 'value': False},
            {'label': '是 (tw = 25 + 0.25*(t-25))', 'value': True},
        ]},
        {'key': 't_leg_actual', 'label': '实选焊脚尺寸 t_leg_actual (mm, 可选校核)', 'val': 5.0},
    ],
    'sample_data': [
        {'member_type': 'general_strength_member', 'location_desc': 'Cargo hold web frame', 't_as_built': 12.0, 'tank_type': 'elsewhere', 'weld_type': 'double_continuous', 'bevelling_type': 'none', 'f_root_face': 3.0, 'intermittent_pitch': 150.0, 'intermittent_length': 75.0, 'stiffener_spacing': 800.0, 'cutout_web_length': 650.0, 'k': 1.0, 'ReH_weld': 0.0, 'f_weld': 0.0, 'is_deep_penetration': False, 'throat_increase_pct': 0.0, 'has_wps_prod_test': False, 'is_longitudinal_strength_member_over_25mm': False, 't_leg_actual': 5.0},
        {'member_type': 'tank_boundary', 'location_desc': 'Ballast tank bulkhead', 't_as_built': 16.0, 'tank_type': 'ballast_tank', 'weld_type': 'double_continuous', 'bevelling_type': 'none', 'f_root_face': 3.0, 'intermittent_pitch': 150.0, 'intermittent_length': 75.0, 'stiffener_spacing': 800.0, 'cutout_web_length': 500.0, 'k': 0.78, 'ReH_weld': 375.0, 'f_weld': 0.25, 'is_deep_penetration': True, 'throat_increase_pct': 100.0, 'has_wps_prod_test': True, 'is_longitudinal_strength_member_over_25mm': False, 't_leg_actual': 6.0},
    ],
    'aliases': ['weld_general'],
    'agent_tool_name': 'calculate_weld_general',
    'agent_category': '船体结构焊接规范 (DNV Welding)',
    'keywords': ['焊接', '角焊缝', '焊脚尺寸', '焊喉', 'fillet weld', 't_leg', 't_throat', 'weld general'],
    'auto_inject': ['k'],
    'expose_to_agent': True,
    'agent_calc_func_name': None,
})
REGISTRY.register(_m)

_m = ModuleMeta(**{
    'id': 'dnv_weld_stiffener_psm',
    'title': '🔩 扶强材与主支撑构件(PSM)相交连接焊缝及载荷推导 (dnv_weld_stiffener_psm)',
    'category': '🔥 船体结构焊接规范 (DNV Pt.3 Ch.13)',
    'calc_func_name': 'calc_dnv_weld_stiffener_psm',
    'endpoint': '/api/v1/dnv/welding/stiffener_psm',
    'rule_ref': 'DNV Pt.3 Ch.3 Sec.7 [1.2] & Ch.13 Sec.1 [2.5.6]',
    'description': '扶强材与PSM相交连接载荷 W, W1, W2 解析推导、剪应力/正应力核算及剪切焊脚 t_leg-s 与防倾筋焊脚 t_leg-w 计算',
    'fields': [
        {'sectionHeader': '1. 侧压力载荷与跨距几何 (Ch.3 Sec.7 [1.2.3])'},
        {'key': 'P_1', 'label': '连接一侧设计侧压力 P1 (kN/m²)', 'val': 50.0, 'required': True},
        {'key': 'P_2', 'label': '连接另一侧设计侧压力 P2 (kN/m²)', 'val': 50.0, 'required': True},
        {'key': 'S_1', 'label': '连接一侧 PSM 间距 S1 (m)', 'val': 2.4, 'required': True},
        {'key': 'S_2', 'label': '连接另一侧 PSM 间距 S2 (m)', 'val': 2.4, 'required': True},
        {'key': 's_1', 'label': '连接一侧骨材间距 s1 (mm)', 'val': 800.0, 'required': True},
        {'key': 's_2', 'label': '连接另一侧骨材间距 s2 (mm)', 'val': 800.0, 'required': True},
        {'key': 'phi_w1_deg', 'label': 'PSM 腹板与附连板夹角 phi_w1 (deg, >=75°取90°)', 'val': 90.0},
        {'key': 'phi_w2_deg', 'label': '骨材腹板与附连板夹角 phi_w2 (deg, >=75°取90°)', 'val': 90.0},
        {'sectionHeader': '2. 相交连接形式与截面尺寸'},
        {'key': 'connection_type', 'label': '连接节点形式', 'val': 'direct_plus_collar', 'type': 'select', 'options': [
            {'label': '直接连接 + 单套板 (Direct + Collar)', 'value': 'direct_plus_collar'},
            {'label': '缝隙槽直接连接 (Slit type slot, A1=2*A1d)', 'value': 'slit_slot'},
            {'label': '双套板连接 (Double collar, A1=2*A1c)', 'value': 'double_collar'},
            {'label': '单套板连接 (Single collar, A1=A1c)', 'value': 'single_collar'},
            {'label': '单边直接连接 (Single sided direct, A1=A1d)', 'value': 'single_direct'},
        ]},
        {'key': 'l_d', 'label': '骨材与PSM直接连接长 ld (mm)', 'val': 120.0},
        {'key': 't_w_psm', 'label': 'PSM 腹板净厚度 tw (mm)', 'val': 12.0, 'required': True},
        {'key': 'l_c', 'label': '套板与PSM连接长 lc (mm)', 'val': 150.0},
        {'key': 't_c', 'label': '套板净厚度 tc (mm, 0.75tw <= tc <= tw)', 'val': 10.0},
        {'key': 'stiffener_symmetry', 'label': '骨材截面对称性', 'val': 'symmetrical', 'type': 'select', 'options': [
            {'label': '对称截面骨材 (如T型材, f1=1.0)', 'value': 'symmetrical'},
            {'label': '非对称截面骨材 (如角钢/球扁钢, f1=min(1, 140/w))', 'value': 'asymmetrical'},
        ]},
        {'key': 'cutout_w', 'label': '非对称骨材切口宽度 w (mm)', 'val': 100.0},
        {'key': 'has_web_stiffener', 'label': '是否连接 PSM 腹板防倾筋', 'val': True, 'type': 'select', 'options': [
            {'label': '是 (受荷分配 W1 与 W2)', 'value': True},
            {'label': '否 (W1=W, W2=0)', 'value': False},
        ]},
        {'key': 'A_w', 'label': '防倾筋有效截面积 Aw (cm²)', 'val': 20.0},
        {'key': 'A_wc', 'label': '防倾筋焊缝处截面积 Awc (cm²)', 'val': 16.0},
        {'sectionHeader': '3. 许用应力准则与直接载荷输入'},
        {'key': 'ReH', 'label': '母材屈服强度 ReH (N/mm²)', 'val': 235.0},
        {'key': 'acceptance_criteria', 'label': '验收准则', 'val': 'AC-I', 'type': 'select', 'options': [
            {'label': 'AC-I (静力工况)', 'value': 'AC-I'},
            {'label': 'AC-II (动载工况)', 'value': 'AC-II'},
            {'label': 'AC-III/IV (极端/事故工况)', 'value': 'AC-III'},
        ]},
        {'key': 'weld_type_psm_stiffener', 'label': '防倾筋与骨材连接焊缝形式', 'val': 'double_continuous', 'type': 'select', 'options': [
            {'label': '双面连续角焊 (Double continuous fillet)', 'value': 'double_continuous'},
            {'label': '部分熔透焊 (Partial penetration)', 'value': 'partial_penetration'},
            {'label': '搭接焊 (Lapped welding)', 'value': 'lapped'},
        ]},
        {'key': 'shear_connection_side', 'label': '剪切连接形式', 'val': 'double_sided', 'type': 'select', 'options': [
            {'label': '双面剪切连接 (Double sided)', 'value': 'double_sided'},
            {'label': '单面剪切连接 (Single sided)', 'value': 'single_sided'},
        ]},
        {'key': 'has_soft_heel', 'label': '防倾筋踵端是否设置软趾 soft heel', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是 (许用应力提高 5%)', 'value': True},
        ]},
        {'key': 'is_pressure_on_plate_side', 'label': '压力是否作用在附连板侧', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是 (AC-IV 许用应力提高)', 'value': True},
        ]},
        {'key': 'W_1_input', 'label': '直接指定剪切载荷 W1 (kN, 0=自动推导)', 'val': 0.0},
        {'key': 'W_2_input', 'label': '直接指定正应力载荷 W2 (kN, 0=自动推导)', 'val': 0.0},
        {'sectionHeader': '4. 焊脚计算参数 [2.5.6]'},
        {'key': 'l_s_weld', 'label': '剪切焊缝总长度 ls (mm, 0=依连接自动取)', 'val': 0.0},
        {'key': 'd_wc', 'label': '防倾筋连接焊缝长度 dwc (mm)', 'val': 150.0},
        {'key': 't_s', 'label': '剪切构件净厚度 ts (mm)', 'val': 10.0},
        {'key': 'tank_type', 'label': '舱室介质类型', 'val': 'elsewhere', 'type': 'select', 'options': [
            {'label': '常规区域 (fc = 1.0)', 'value': 'elsewhere'},
            {'label': '液舱 / 压载舱 (fc = 1.1)', 'value': 'ballast_tank'},
        ]},
        {'key': 'k', 'label': '材料系数 k', 'val': 1.0},
        {'key': 'ReH_weld', 'label': '焊材规定屈服强度 (N/mm², 0=自动)', 'val': 0.0},
        {'key': 'L', 'label': '船长 L (m, <90m启用简化查表)', 'val': 100.0},
        {'key': 'is_single_deck_ship', 'label': '是否为单甲板船', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是 (L>=150m 0.4L区禁用搭接焊)', 'value': True},
        ]},
        {'key': 'is_within_04L', 'label': '是否在船中部 0.4L 区域', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是', 'value': True},
        ]},
        {'key': 't_leg_s_actual', 'label': '实选剪切焊脚 t_leg-s (mm, 可选)', 'val': 5.0},
        {'key': 't_leg_w_actual', 'label': '实选防倾筋焊脚 t_leg-w (mm, 可选)', 'val': 5.0},
    ],
    'sample_data': [
        {'P_1': 50.0, 'P_2': 50.0, 'S_1': 2.4, 'S_2': 2.4, 's_1': 800.0, 's_2': 800.0, 'phi_w1_deg': 90.0, 'phi_w2_deg': 90.0, 'connection_type': 'direct_plus_collar', 'l_d': 120.0, 't_w_psm': 12.0, 'l_c': 150.0, 't_c': 10.0, 'stiffener_symmetry': 'symmetrical', 'cutout_w': 100.0, 'has_web_stiffener': True, 'A_w': 20.0, 'A_wc': 16.0, 'ReH': 235.0, 'acceptance_criteria': 'AC-I', 'weld_type_psm_stiffener': 'double_continuous', 'shear_connection_side': 'double_sided', 'has_soft_heel': False, 'is_pressure_on_plate_side': False, 'W_1_input': 0.0, 'W_2_input': 0.0, 'l_s_weld': 0.0, 'd_wc': 150.0, 't_s': 10.0, 'tank_type': 'elsewhere', 'k': 1.0, 'ReH_weld': 0.0, 'L': 100.0, 'is_single_deck_ship': False, 'is_within_04L': False, 't_leg_s_actual': 5.0, 't_leg_w_actual': 5.0},
        {'P_1': 80.0, 'P_2': 80.0, 'S_1': 3.0, 'S_2': 3.0, 's_1': 850.0, 's_2': 850.0, 'phi_w1_deg': 80.0, 'phi_w2_deg': 90.0, 'connection_type': 'double_collar', 'l_d': 0.0, 't_w_psm': 14.0, 'l_c': 180.0, 't_c': 12.0, 'stiffener_symmetry': 'asymmetrical', 'cutout_w': 120.0, 'has_web_stiffener': True, 'A_w': 25.0, 'A_wc': 20.0, 'ReH': 355.0, 'acceptance_criteria': 'AC-II', 'weld_type_psm_stiffener': 'partial_penetration', 'shear_connection_side': 'double_sided', 'has_soft_heel': True, 'is_pressure_on_plate_side': False, 'W_1_input': 0.0, 'W_2_input': 0.0, 'l_s_weld': 180.0, 'd_wc': 180.0, 't_s': 12.0, 'tank_type': 'ballast_tank', 'k': 0.72, 'ReH_weld': 375.0, 'L': 80.0, 'is_single_deck_ship': False, 'is_within_04L': False, 't_leg_s_actual': 6.0, 't_leg_w_actual': 6.0},
    ],
    'aliases': ['weld_stiffener_psm'],
    'agent_tool_name': 'calculate_weld_stiffener_psm',
    'agent_category': '船体结构焊接规范 (DNV Welding)',
    'keywords': ['PSM相交连接', 'W1', 'W2', '防倾筋焊缝', '剪切连接焊缝', 't_leg_s', 't_leg_w', 'collar plate', 'lug'],
    'auto_inject': ['L', 'k'],
    'expose_to_agent': True,
    'agent_calc_func_name': None,
})
REGISTRY.register(_m)

_m = ModuleMeta(**{
    'id': 'dnv_weld_direct_calc',
    'title': '📊 角焊缝应力直接计算与等效应力验算 (dnv_weld_direct_calc)',
    'category': '🔥 船体结构焊接规范 (DNV Pt.3 Ch.13)',
    'calc_func_name': 'calc_dnv_weld_direct_calc',
    'endpoint': '/api/v1/dnv/welding/direct_calc',
    'rule_ref': 'DNV Pt.3 Ch.13 Sec.1 [2.6]',
    'description': '输入板件弯矩、轴向拉应力与剪应力，直接求解焊喉垂直正应力、平行剪应力并校验等效应力准则',
    'fields': [
        {'sectionHeader': '1. 构件截面与实选焊喉'},
        {'key': 't_as_built', 'label': '板件建造厚度 t_as_built (mm)', 'val': 14.0, 'required': True},
        {'key': 't_throat_actual', 'label': '实选焊喉厚度 t_throat (mm)', 'val': 6.0, 'required': True},
        {'sectionHeader': '2. 板件受力状态'},
        {'key': 'sigma', 'label': '板截面名义轴向应力 sigma (N/mm²)', 'val': 50.0},
        {'key': 'tau', 'label': '板截面名义剪应力 tau (N/mm²)', 'val': 30.0},
        {'key': 'sigma_b', 'label': '板截面弯曲应力 sigma_b (N/mm²)', 'val': 40.0},
        {'key': 'bending_mode', 'label': '弯曲应力模式', 'val': 'elastic', 'type': 'select', 'options': [
            {'label': '弹性弯曲模式 (Elastic bending, Mp = sigma_b * t^2 / 6)', 'value': 'elastic'},
            {'label': '塑性铰模式 (Plastic hinge, Mp = ReH * t^2 / 4)', 'value': 'plastic'},
        ]},
        {'sectionHeader': '3. 钢级与验收准则 (Table 5 & 6)'},
        {'key': 'steel_grade', 'label': '钢级材料', 'val': 'NV_36', 'type': 'select', 'options': [
            {'label': 'NV NS (Rm=400, beta_w=0.83)', 'value': 'NV_NS'},
            {'label': 'NV 27S (Rm=400, beta_w=0.85)', 'value': 'NV_27S'},
            {'label': 'NV 32 (Rm=440, beta_w=0.87)', 'value': 'NV_32'},
            {'label': 'NV 36 (Rm=490, beta_w=0.90)', 'value': 'NV_36'},
            {'label': 'NV 40 (Rm=510, beta_w=0.95)', 'value': 'NV_40'},
        ]},
        {'key': 'acceptance_criteria', 'label': '验收准则', 'val': 'AC-II', 'type': 'select', 'options': [
            {'label': 'AC-I (静力工况, eta_0w = 0.62)', 'value': 'AC-I'},
            {'label': 'AC-II (动载工况, eta_0w = 0.67)', 'value': 'AC-II'},
            {'label': 'AC-III (事故工况, eta_0w = 0.70)', 'value': 'AC-III'},
        ]},
        {'key': 'ReH', 'label': '材料屈服强度 ReH (N/mm², 0=按钢级自动)', 'val': 0.0},
        {'key': 'Rm', 'label': '极限抗拉强度 Rm (N/mm², 0=按钢级自动)', 'val': 0.0},
    ],
    'sample_data': [
        {'t_as_built': 14.0, 't_throat_actual': 6.0, 'sigma': 50.0, 'tau': 30.0, 'sigma_b': 40.0, 'bending_mode': 'elastic', 'steel_grade': 'NV_36', 'acceptance_criteria': 'AC-II', 'ReH': 0.0, 'Rm': 0.0},
        {'t_as_built': 18.0, 't_throat_actual': 8.0, 'sigma': 70.0, 'tau': 45.0, 'sigma_b': 60.0, 'bending_mode': 'plastic', 'steel_grade': 'NV_40', 'acceptance_criteria': 'AC-I', 'ReH': 390.0, 'Rm': 510.0},
    ],
    'aliases': ['weld_direct_calc'],
    'agent_tool_name': 'calculate_weld_direct_calc',
    'agent_category': '船体结构焊接规范 (DNV Welding)',
    'keywords': ['焊缝直接计算', '等效应力', '焊喉应力', 'sigma_eq', 'sigma_perp', 'tau_parallel', 'direct calc'],
    'auto_inject': [],
    'expose_to_agent': True,
    'agent_calc_func_name': None,
})
REGISTRY.register(_m)

_m = ModuleMeta(**{
    'id': 'dnv_weld_special_details',
    'title': '🛠️ 专项构件与节点构造焊缝校核 (dnv_weld_special_details)',
    'category': '🔥 船体结构焊接规范 (DNV Pt.3 Ch.13)',
    'calc_func_name': 'calc_dnv_weld_special_details',
    'endpoint': '/api/v1/dnv/welding/special_details',
    'rule_ref': 'DNV Pt.3 Ch.13 Sec.1 [3.2], [4], [5]',
    'description': '对接板厚削斜过渡、搭接焊缝与重叠宽度、塞焊几何与衬板、舭龙骨、受拉立柱及舵套筒圆角',
    'fields': [
        {'sectionHeader': '1. 对接接头厚度削斜 (Taper) [3.2]'},
        {'key': 't_thick', 'label': '较厚板厚度 t_thick (mm)', 'val': 16.0},
        {'key': 't_thin', 'label': '较薄板厚度 t_thin (mm)', 'val': 10.0},
        {'key': 'actual_taper_length', 'label': '实测削斜长度 (mm, 可选)', 'val': 20.0},
        {'sectionHeader': '2. 搭接接头 (Lapped joints) [4.1]'},
        {'key': 'overlap_width', 'label': '搭接重叠宽度 w (mm, 50~100mm)', 'val': 60.0},
        {'key': 't_1', 'label': '搭接板1厚度 t1 (mm)', 'val': 10.0},
        {'key': 't_2', 'label': '搭接板2厚度 t2 (mm)', 'val': 10.0},
        {'key': 't_leg1_actual', 'label': '板1端焊脚尺寸 (mm, 可选)', 'val': 8.0},
        {'key': 't_leg2_actual', 'label': '板2端焊脚尺寸 (mm, 可选)', 'val': 8.0},
        {'key': 'is_lug_slot', 'label': '是否为纵骨穿孔套板搭接', 'val': False, 'type': 'select', 'options': [
            {'label': '否 (50 <= w <= 100 mm)', 'value': False},
            {'label': '是 (3t <= w <= 50 mm)', 'value': True},
        ]},
        {'sectionHeader': '3. 塞焊几何与衬板 [4.2]'},
        {'key': 'l_slot', 'label': '塞孔长度 l_slot (mm, >=75mm)', 'val': 80.0},
        {'key': 'w_slot', 'label': '塞孔宽度 w_slot (mm, >=2t)', 'val': 30.0},
        {'key': 's_slot', 'label': '塞孔间距 s_slot (mm, <=140mm)', 'val': 120.0},
        {'key': 't_backing', 'label': '衬板厚度 t_backing (mm, >=0.7t_web)', 'val': 10.0},
        {'key': 't_web_gross', 'label': '腹板建造厚度 t_web_gross (mm)', 'val': 12.0},
        {'key': 'is_strength_deck_or_shell_06L', 'label': '是否位于外板或强力甲板 0.6L 区域', 'val': False, 'type': 'select', 'options': [
            {'label': '否', 'value': False},
            {'label': '是 (该区域严禁使用塞焊)', 'value': True},
        ]},
        {'sectionHeader': '4. 舭龙骨与垫板 [5.1]'},
        {'key': 't_ground_bar', 'label': '垫板厚度 t_ground_bar (mm)', 'val': 14.0},
        {'key': 't_bilge_web', 'label': '舭龙骨腹板厚度 t_bilge_web (mm)', 'val': 12.0},
        {'key': 'is_end_zone_B', 'label': '是否位于端部 Zone B 区域', 'val': False, 'type': 'select', 'options': [
            {'label': '否 (中间区域)', 'value': False},
            {'label': '是 (端部 Zone B 区域)', 'value': True},
        ]},
        {'key': 'actual_leg_ground', 'label': '实选垫板外板焊脚 (mm, 可选)', 'val': 7.0},
        {'key': 'actual_leg_web', 'label': '实选舭龙骨腹板焊脚 (mm, 可选)', 'val': 5.0},
        {'sectionHeader': '5. 受拉支柱与横撑端头 [5.2]'},
        {'key': 'F_tension_kN', 'label': '最大设计拉力 F (kN)', 'val': 0.0},
        {'key': 'l_dep_mm', 'label': '熔敷焊缝有效总长度 l_dep (mm)', 'val': 200.0},
        {'key': 'acceptance_criteria', 'label': '验收准则', 'val': 'AC-I', 'type': 'select', 'options': [
            {'label': 'AC-I (Cp = 1.0)', 'value': 'AC-I'},
            {'label': 'AC-II / AC-III (Cp = 1.25)', 'value': 'AC-II'},
        ]},
        {'key': 'k', 'label': '材料系数 k', 'val': 1.0},
        {'key': 'ReH_weld', 'label': '焊材屈服强度 (N/mm², 0=自动)', 'val': 0.0},
        {'key': 'actual_leg_pillar', 'label': '实选支柱焊脚 (mm, 可选)', 'val': 6.0},
        {'sectionHeader': '6. 舵套筒肩部过渡圆角 [5.3]'},
        {'key': 'd_c_rudder_stock', 'label': '舵杆直径 dc (mm)', 'val': 300.0},
        {'key': 'sigma_trunk_mpa', 'label': '套筒根部弯曲应力 (MPa)', 'val': 50.0},
        {'key': 'k_trunk', 'label': '套筒材料系数 k', 'val': 1.0},
        {'key': 'actual_trunk_radius', 'label': '实选肩部圆角半径 r (mm, 可选)', 'val': 60.0},
    ],
    'sample_data': [
        {'t_thick': 16.0, 't_thin': 10.0, 'actual_taper_length': 20.0, 'overlap_width': 60.0, 't_1': 10.0, 't_2': 10.0, 't_leg1_actual': 8.0, 't_leg2_actual': 8.0, 'is_lug_slot': False, 'l_slot': 80.0, 'w_slot': 30.0, 's_slot': 120.0, 't_backing': 10.0, 't_web_gross': 12.0, 'is_strength_deck_or_shell_06L': False, 't_ground_bar': 14.0, 't_bilge_web': 12.0, 'is_end_zone_B': False, 'actual_leg_ground': 7.0, 'actual_leg_web': 5.0, 'F_tension_kN': 100.0, 'l_dep_mm': 250.0, 'acceptance_criteria': 'AC-I', 'k': 1.0, 'ReH_weld': 0.0, 'actual_leg_pillar': 6.0, 'd_c_rudder_stock': 300.0, 'sigma_trunk_mpa': 50.0, 'k_trunk': 1.0, 'actual_trunk_radius': 60.0},
        {'t_thick': 20.0, 't_thin': 12.0, 'actual_taper_length': 25.0, 'overlap_width': 75.0, 't_1': 12.0, 't_2': 12.0, 't_leg1_actual': 9.0, 't_leg2_actual': 9.0, 'is_lug_slot': False, 'l_slot': 90.0, 'w_slot': 35.0, 's_slot': 130.0, 't_backing': 12.0, 't_web_gross': 14.0, 'is_strength_deck_or_shell_06L': False, 't_ground_bar': 16.0, 't_bilge_web': 14.0, 'is_end_zone_B': True, 'actual_leg_ground': 10.0, 'actual_leg_web': 8.0, 'F_tension_kN': 150.0, 'l_dep_mm': 300.0, 'acceptance_criteria': 'AC-II', 'k': 0.78, 'ReH_weld': 375.0, 'actual_leg_pillar': 7.0, 'd_c_rudder_stock': 350.0, 'sigma_trunk_mpa': 30.0, 'k_trunk': 0.78, 'actual_trunk_radius': 50.0},
    ],
    'aliases': ['weld_special_details'],
    'agent_tool_name': 'calculate_weld_special_details',
    'agent_category': '船体结构焊接规范 (DNV Welding)',
    'keywords': ['削斜', 'taper', '搭接焊', '塞焊', '舭龙骨焊缝', '受拉支柱', '舵套筒肩部圆角', 'bilge keel weld'],
    'auto_inject': ['k'],
    'expose_to_agent': True,
    'agent_calc_func_name': None,
})
REGISTRY.register(_m)

_m = ModuleMeta(**{
    'id': 'dnv_weld_joint_decision',
    'title': '🛡️ 焊缝形式与熔透等级决策计算 (dnv_weld_joint_decision)',
    'category': '🔥 船体结构焊接规范 (DNV Pt.3 Ch.13)',
    'calc_func_name': 'calc_dnv_weld_joint_decision',
    'endpoint': '/api/v1/dnv/welding/joint_decision',
    'rule_ref': 'DNV Pt.3 Ch.13 Sec.1 [2.4]',
    'description': '依据船体结构部位与接头细节自动判定推荐焊缝形式（全熔透/部分熔透/角焊缝），校核坡口钝边与工艺合规要求',
    'fields': [
        {'sectionHeader': '1. 结构部位与接头细节分类'},
        {'key': 'structural_category', 'label': '结构大类', 'val': 'machinery_casing', 'type': 'select', 'options': [
            {'label': '机舱与动力基座 (Machinery foundation)', 'value': 'machinery_casing'},
            {'label': '舵系与挂舵臂 (Rudder & rudder horn)', 'value': 'rudder'},
            {'label': '甲板与甲板机械基座 (Deck & equipment foundation)', 'value': 'deck_equipment'},
            {'label': '船体水密舱壁与外板边界 (Watertight bulkhead to shell)', 'value': 'bulkhead_to_shell'},
            {'label': '常规外板与构件接头 (General shell & members)', 'value': 'general'},
        ]},
        {'key': 'joint_detail', 'label': '具体接头细节', 'val': 'engine_bedplate_to_girder', 'type': 'select', 'options': [
            {'label': '主机座板与纵桁 (Engine bedplate to girder - 全熔透)', 'value': 'engine_bedplate_to_girder'},
            {'label': '挂舵臂与外板 (Rudder horn to shell - 全熔透)', 'value': 'rudder_horn_to_shell'},
            {'label': '起重机基座与甲板 (Crane pedestal to deck - 全熔透)', 'value': 'crane_pedestal_to_deck'},
            {'label': '横舱壁水密边界与外板 (Transverse bulkhead to shell - 双面连续角焊)', 'value': 'transverse_bulkhead_to_shell'},
            {'label': '舭龙骨端部 Zone B 区域 (Bilge keel end zone - 连续角焊带过渡斜角)', 'value': 'bilge_keel_end'},
        ]},
        {'key': 't_as_built', 'label': '构件建造厚度 t_as_built (mm)', 'val': 20.0, 'required': True},
        {'key': 'f_root_face_actual', 'label': '实测钝边尺寸 f (mm, 坡口熔透焊时生效)', 'val': 4.0},
    ],
    'sample_data': [
        {'structural_category': 'machinery_casing', 'joint_detail': 'engine_bedplate_to_girder', 't_as_built': 20.0, 'f_root_face_actual': 4.0},
        {'structural_category': 'rudder', 'joint_detail': 'rudder_horn_to_shell', 't_as_built': 25.0, 'f_root_face_actual': 5.0},
        {'structural_category': 'bulkhead_to_shell', 'joint_detail': 'transverse_bulkhead_to_shell', 't_as_built': 14.0, 'f_root_face_actual': None},
    ],
    'aliases': ['weld_joint_decision'],
    'agent_tool_name': 'calculate_weld_joint_decision',
    'agent_category': '船体结构焊接规范 (DNV Welding)',
    'keywords': ['全熔透', '部分熔透', '钝边', 'root face', '熔透等级', '焊缝形式决策'],
    'auto_inject': [],
    'expose_to_agent': True,
    'agent_calc_func_name': None,
})
REGISTRY.register(_m)
