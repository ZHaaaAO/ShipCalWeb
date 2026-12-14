"""
全局船型主尺度与材料特性数据模型 (Global Ship Models)
=============================================================================
纯核心层定义，零 GUI 依赖。
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, Optional


def safe_float(val: Any, default: float = 0.0) -> float:
    """安全转换为浮点数，若失败则返回默认值"""
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


@dataclass
class GlobalShipParameters:
    """全局船体主尺度与材料特性数据模型 (强类型契约)"""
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


__all__ = ["GlobalShipParameters", "safe_float"]

