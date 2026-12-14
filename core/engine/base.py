"""
基础计算引擎基类与通用调度器 (Base Engine & Universal Dispatcher)
=============================================================================
功能：
  1. 统一管理母型船全局主尺度参数 (L, B, D, T_sc, T_lc, Cb, V, k, fR)；
  2. 提供通用计算分发器 calculate(module_id, **kwargs)，支持通过注册表动态调用；
  3. 提供统一工具执行器 execute_tool(tool_name, arguments, context)。
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("ShipCalcEngine")


class BaseEngine:
    """船舶规范计算基础引擎"""

    def __init__(
        self,
        L: float = 200.0,
        B: float = 32.2,
        D: float = 18.0,
        T_sc: float = 11.5,
        T_lc: Optional[float] = None,
        Cb: float = 0.80,
        V: float = 14.5,
        k: float = 1.0,
        fR: float = 1.0,
    ):
        """
        初始化全局船型默认参数
        :param L: 规范船长 (m)
        :param B: 型宽 (m)
        :param D: 型深 (m)
        :param T_sc: 结构吃水 (m)
        :param T_lc: 营运吃水 (m，默认为 T_sc)
        :param Cb: 方形系数
        :param V: 服务航速 (kn)
        :param k: 材料系数 (1.0 = Q235, 0.78 = A32, 0.72 = A36, 0.68 = A40)
        :param fR: 航区系数 (1.0 为无减免)
        """
        self.L = float(L)
        self.B = float(B)
        self.D = float(D)
        self.T_sc = float(T_sc)
        self.T_lc = float(T_lc) if T_lc is not None else float(T_sc)
        self.Cb = float(Cb)
        self.V = float(V)
        self.k = float(k)
        self.fR = float(fR)

    def set_global_ship_params(self, **kwargs) -> "BaseEngine":
        """批量更新全局船型参数"""
        for key in ["L", "B", "D", "T_sc", "T_lc", "Cb", "V", "k", "fR"]:
            if key in kwargs and kwargs[key] is not None:
                setattr(self, key, float(kwargs[key]))
        return self

    def get_global_ship_params(self) -> Dict[str, float]:
        """获取当前全局船型参数字典"""
        return {
            "L": self.L,
            "B": self.B,
            "D": self.D,
            "T_sc": self.T_sc,
            "T_lc": self.T_lc,
            "Cb": self.Cb,
            "V": self.V,
            "k": self.k,
            "fR": self.fR,
        }

    def calculate(self, module_id: str, **kwargs) -> Dict[str, Any]:
        """
        通用元数据驱动计算分发器 (Universal Dispatcher)
        =====================================================================
        根据模块 ID 或别名，自动从中央注册表解析字段定义、完成类型安全清洗并执行计算。
        未来新增模块只需通过 register_calc_module 声明，即可直接使用本方法调用，
        无需在引擎类中手写任何包装代码！
        """
        from core.registry import REGISTRY
        meta = REGISTRY.get_module(module_id) or REGISTRY.get(module_id)
        if not meta:
            raise ValueError(f"未知的规范计算模块: '{module_id}'")

        # 优先 1: 若当前子引擎有显式专门方法，优先调用
        func_name = meta.calc_func_name
        if hasattr(self, func_name) and callable(getattr(self, func_name)):
            calc_fn = getattr(self, func_name)
        # 优先 2: 若直接绑定了纯算法函数
        elif hasattr(meta, "calc_func") and callable(meta.calc_func):
            calc_fn = meta.calc_func
        else:
            calc_fn = REGISTRY.get_calc_func(self, meta.id)

        # 自动清洗与补全入参
        clean_args = dict(kwargs)
        # 补充母型船主尺度默认值
        global_dims = self.get_global_ship_params()
        for k_dim, v_dim in global_dims.items():
            if k_dim not in clean_args or clean_args[k_dim] is None:
                clean_args[k_dim] = v_dim

        # 依据目标签名安全过滤
        import inspect
        sig = inspect.signature(calc_fn)
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if not has_varkw:
            clean_args = {k: v for k, v in clean_args.items() if k in sig.parameters}

        return calc_fn(**clean_args)

    def execute_tool(
        self,
        tool_name: str = "",
        arguments: Dict[str, Any] = None,
        context: Optional[Any] = None
    ) -> Dict[str, Any]:
        """统一工具执行入口 (委托给注册表调度并注入当前引擎上下文)"""
        from core.registry import REGISTRY
        return REGISTRY.execute_tool(
            engine=self,
            tool_name=tool_name,
            arguments=arguments or {},
            context=context
        )

