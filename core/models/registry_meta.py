"""
中央注册表与导航节点元数据定义 (Registry & Navigation Meta Models)
=============================================================================
纯核心层定义，三端统一单一事实源 (SSOT)。
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Callable

logger = logging.getLogger("RegistryMeta")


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
    """统一规范计算模块元数据 (三端 Single Source of Truth)"""
    id: str
    title: str
    category: str = "通用规范计算"
    calc_func_name: str = ""
    endpoint: str = ""
    rule_ref: str = ""
    description: str = ""
    fields: List[Dict[str, Any]] = field(default_factory=list)
    agent_extra_fields: List[Dict[str, Any]] = field(default_factory=list) # Agent 一体化工具专属扩展字段
    sample_data: List[Dict[str, Any]] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)
    # === Agent / MCP 专属元数据 ===
    agent_tool_name: Optional[str] = None          # 暴露给 Agent/MCP 的标准工具名
    agent_category: Optional[str] = None           # 供 ToolRouter 目录树分类展示
    keywords: List[str] = field(default_factory=list) # 供 ToolRouter 检索打分
    auto_inject: List[str] = field(default_factory=list) # 允许从母型船自动注入的主尺度列表
    expose_to_agent: bool = True                   # 控制该模块是否直接作为独立工具暴露给 Agent/MCP
    agent_calc_func_name: Optional[str] = None     # Agent 增强版计算方法名

    # === 【统一 SSOT 架构】桌面 GUI 导航与视图元数据 ===
    parent_nav: Optional[str] = None                         # 导航树父节点 iid
    ui_class: Optional[Any] = None                           # 定制 UI 控件类
    module_class: Optional[Any] = None                       # 兼容旧版命名
    attr_name: Optional[str] = None                          # 挂载在主窗口上的属性名
    sync_func: Optional[Callable[[Any, Dict[str, Any]], None]] = None # 船型参数同步适配器
    is_compound: bool = False                                # 是否为多选项卡复合模块
    child_keys: List[str] = field(default_factory=list)      # 复合模块内部子页面
    select_child_func: Optional[Callable[[Any, str], None]] = None # 切换子选项卡回调
    factory: Optional[Callable[[Any, Any], Any]] = None      # 宿主感知型页面工厂
    calc_func: Optional[Callable[..., Any]] = None           # 纯算法函数直接引用
    society: Optional[str] = None                           # 归属船级社 (DNV, ABS, CCS 等)
    requires: List[str] = field(default_factory=list)        # 依赖的上游计算数据管道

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
            logger.warning(f"模块 {self.id} 动态生成表单工厂失败: {e}")
            return None


__all__ = ["NavNodeSpec", "ModuleMeta"]

