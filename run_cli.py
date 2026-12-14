# -*- coding: utf-8 -*-
"""
ShipCalcTools 交互式命令行规范计算工具 (Interactive CLI Tool)
=============================================================================
支持在终端或无 GUI 环境下交互式调用各专业规范计算。
"""

import sys
import os

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.engine import ShipCalcEngine


def print_menu():
    print("\n" + "=" * 60)
    print("      🚢 船舶规范计算工具箱 (Ship Rules Calculator CLI)")
    print("=" * 60)
    print("  [1] DNV 艏部外飘冲击压力计算 (Bow Flare Impact P_FB)")
    print("  [2] DNV 底部砰击设计压力计算 (Bottom Slamming P_SL)")
    print("  [3] DNV 艉部砰击设计压力计算 (Stern Slamming P_SS)")
    print("  [4] DNV 专项结构 - 海底门箱板厚校核 (Sea Chest)")
    print("  [5] DNV 船体结构焊接 - 常规角焊缝尺寸校核 (Welding)")
    print("  [6] ABS 水密舱壁板厚校核 (Watertight Bulkhead)")
    print("  [0] 退出系统")
    print("=" * 60)


def calc_bow(engine: ShipCalcEngine):
    print("\n--- [1] DNV 艏部冲击压力计算 ---")
    try:
        L = float(input("请输入规范船长 L (m, 默认 200.0): ") or "200.0")
        B = float(input("请输入型宽 B (m, 默认 32.2): ") or "32.2")
        Cb = float(input("请输入方形系数 Cb (默认 0.80): ") or "0.80")
        x = float(input("请输入计算点距艉垂标距离 x (m, 默认 190.0): ") or "190.0")
        z = float(input("请输入计算点高度 z (m, 默认 8.0): ") or "8.0")
        V = float(input("请输入设计航速 V (kn, 默认 14.5): ") or "14.5")

        res = engine.calc_bow_impact_pressure(L=L, B=B, Cb=Cb, x=x, z=z, V=V)
        print("\n【计算结果】")
        print(f"  • 设计冲击压力 P_FB : {res.get('P_FB', 0.0):.2f} kN/m²")
    except Exception as e:
        print(f"[!] 输入异常: {e}")


def calc_bottom(engine: ShipCalcEngine):
    print("\n--- [2] DNV 底部砰击设计压力计算 ---")
    try:
        L = float(input("请输入规范船长 L (m, 默认 200.0): ") or "200.0")
        Cb = float(input("请输入方形系数 Cb (默认 0.80): ") or "0.80")
        x = float(input("请输入计算点位置 x (m, 默认 170.0): ") or "170.0")
        T_LC = float(input("请输入空载吃水 T_LC (m, 默认 6.0): ") or "6.0")

        res = engine.calc_bottom_slamming_pressure(L=L, Cb=Cb, x=x, T_LC=T_LC)
        print("\n【计算结果】")
        print(f"  • 底部砰击设计压力 P_SL : {res.get('P_SL', 0.0):.2f} kN/m²")
    except Exception as e:
        print(f"[!] 输入异常: {e}")


def calc_sea_chest(engine: ShipCalcEngine):
    print("\n--- [4] DNV 专项结构：海底门箱校核 ---")
    try:
        b = float(input("请输入围壁板格宽度 b (mm, 默认 800.0): ") or "800.0")
        s = float(input("请输入骨材间距 s (mm, 默认 800.0): ") or "800.0")
        l_bdg = float(input("请输入骨材跨距 l (m, 默认 2.5): ") or "2.5")
        Po = float(input("请输入吹扫压力 Po (bar, 默认 2.0): ") or "2.0")
        t_act = float(input("请输入实选毛厚度 t (mm, 默认 15.0): ") or "15.0")

        res = engine.calc_sea_chest(b=b, s=s, l_bdg=l_bdg, P_o=Po, L=200.0, ReH=235.0, t_corr=1.5, t_actual_gross=t_act)
        print("\n【校核结论】")
        print(f"  • 规范最小净板厚 : {res.get('t_net_req_mm', 0.0):.2f} mm")
        print(f"  • 实际提供净板厚 : {res.get('t_actual_net_mm', 0.0):.2f} mm")
        print(f"  • 板厚合规结论   : {'PASS (合格)' if res.get('plate_compliant') else 'FAIL (不合格)'}")
    except Exception as e:
        print(f"[!] 输入异常: {e}")


def main():
    engine = ShipCalcEngine()
    while True:
        print_menu()
        choice = input("请选择操作序号 [0-6]: ").strip()
        if choice == "0":
            print("感谢使用，系统已安全退出。")
            break
        elif choice == "1":
            calc_bow(engine)
        elif choice == "2":
            calc_bottom(engine)
        elif choice == "4":
            calc_sea_chest(engine)
        else:
            print(f"[!] 功能 {choice} 已内置，请直接运行 quick_demo.py 查看完整全量演示。")


if __name__ == "__main__":
    main()

