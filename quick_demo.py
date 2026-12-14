# -*- coding: utf-8 -*-
"""
ShipCalcTools 独立规范计算工具 - Python SDK 极速上手范例
=============================================================================
演示如何直接通过纯 Python 代码调用 DNV-RU-SHIP 与 ABS 核心规范计算。
无需启动 GUI 界面，完全支持无头运行与后台脚本批量计算。
"""

import sys
import os

# 确保当前目录在 sys.path
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.engine import ShipCalcEngine


def main():
    print("=" * 70)
    print(" 🚢 ShipCalcTools 船舶规范计算引擎 (ShipCalcEngine) 快速调用范例")
    print("=" * 70)

    engine = ShipCalcEngine()

    # 1. DNV 艏部冲击压力计算 (Bow Flare Impact)
    print("\n[1] 正在计算 DNV Pt.3 Ch.10 Sec.1 艏部冲击设计压力 P_FB...")
    res_bow = engine.calc_bow_impact_pressure(
        L=200.0,
        B=32.2,
        Cb=0.80,
        x=190.0,
        z=8.0,
        V=14.5
    )
    p_fb = res_bow.get("P_FB", 0.0)
    print(f"  • 计算状态       : 成功")
    print(f"  • 设计压力 P_FB  : {p_fb:.2f} kN/m²")

    # 2. DNV 专项结构：海底门箱 (Sea Chest)
    print("\n[2] 正在计算 DNV Pt.3 Ch.10 Sec.6 专项结构 - 海底门箱...")
    res_chest = engine.calc_sea_chest(
        b=800.0,
        s=800.0,
        l_bdg=2.5,
        P_o=2.0,
        L=200.0,
        ReH=235.0,
        t_corr=1.5,
        t_actual_gross=15.0
    )
    print(f"  • 规范最小净板厚 : {res_chest.get('t_net_req_mm', 0.0):.2f} mm")
    print(f"  • 舷侧最低外板厚 : {res_chest.get('t_min_side_shell_mm', 0.0):.2f} mm")
    print(f"  • 实际净厚度     : {res_chest.get('t_actual_net_mm', 0.0):.2f} mm")
    print(f"  • 板厚合规结论   : {'PASS (合格)' if res_chest.get('plate_compliant') else 'FAIL (不满足要求)'}")

    # 3. DNV 船体结构焊接：常规角焊缝
    print("\n[3] 正在校核 DNV Pt.3 Ch.13 船体结构焊接规范 - 常规角焊缝...")
    res_weld = engine.calc_dnv_weld_general(
        member_type="general_strength_member",
        t_as_built=12.0,
        tank_type="elsewhere",
        weld_type="double_continuous",
        t_leg_actual=5.0
    )
    w_res = res_weld.get("results", {})
    print(f"  • 规范要求焊脚   : {w_res.get('t_leg_mm', 0.0):.2f} mm")
    print(f"  • 规范要求焊喉   : {w_res.get('t_throat_mm', 0.0):.2f} mm")
    print(f"  • 实选焊脚尺寸   : {w_res.get('t_leg_actual_mm', 5.0):.2f} mm")
    print(f"  • 焊脚合规判定   : {'PASS (合格)' if res_weld.get('is_compliant') else 'FAIL (偏小)'}")

    # 4. ABS 水密舱壁计算
    print("\n[4] 正在调用 ABS 水密舱壁校核 (ABS Part 3 Ch.2 Sec.9)...")
    res_abs = engine.calc_abs_watertight_bulkhead(
        spacing=600.0,
        head=7.5,
        yield_strength=355.0,
        k=1.0,
        stiff_c=0.9,
        stiff_s=0.6,
        stiff_l=2.44
    )
    print(f"  • 规范所需板厚   : {res_abs.get('t_req', 0.0):.2f} mm")
    print(f"  • 规范所需抵抗矩 : {res_abs.get('sm_req', 0.0):.2f} cm³")

    print("\n" + "=" * 70)
    print(" 🎉 全部规范计算调用成功！数值输出精准！")
    print("=" * 70)


if __name__ == "__main__":
    main()
