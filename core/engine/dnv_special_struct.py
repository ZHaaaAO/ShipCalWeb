"""
DNV Pt.3 Ch.10 Sec.6 专项船体结构校核子引擎 (DNV Special Hull Structures Engine Mixin)
=============================================================================
涵盖：首柱/首尖舱制荡隔板、螺旋桨柱、海底门箱、侧推器筒、机械基座、箱式冷却器、靠泊撞击、首部防浪墙
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvSpecialStructEngine")

try:
    from core.rules.dnv.special_hull_structures_rules import (
        calculate_material_factor_k,
        calculate_stem_and_breasthook,
        calculate_propeller_post,
        calculate_sea_chest,
        calculate_thruster_tunnel,
        calculate_machinery_foundation,
        calculate_box_cooler_and_equipment,
        calculate_berthing_impact,
        calculate_wave_breaker,
    )
except ImportError:
    calculate_material_factor_k = None
    calculate_stem_and_breasthook = None
    calculate_propeller_post = None
    calculate_sea_chest = None
    calculate_thruster_tunnel = None
    calculate_machinery_foundation = None
    calculate_box_cooler_and_equipment = None
    calculate_berthing_impact = None
    calculate_wave_breaker = None


class DnvSpecialStructMixin:
    """DNV 专项船体结构校核领域方法混入类"""

    def _resolve_k_and_reh(self, ReH: Optional[float], k_kwarg: Optional[float]) -> Tuple[float, float]:
        """统一解析材料屈服强度 ReH 与材料系数 k (依据 DNV Table 2 优先)"""
        if k_kwarg is not None:
            cur_k = float(k_kwarg)
            cur_ReH = float(ReH if ReH is not None else 235.0)
        elif ReH is not None:
            cur_ReH = float(ReH)
            cur_k = float(calculate_material_factor_k(cur_ReH)) if calculate_material_factor_k else 1.0
        else:
            cur_k = float(getattr(self, 'k', 1.0))
            cur_ReH = 235.0
        return cur_k, cur_ReH

    def calc_stem_and_breasthook(
        self,
        L: Optional[float] = None,
        S_B: float = 1.8,
        s: float = 800.0,
        ReH: Optional[float] = None,
        stem_type: str = "plate",
        t_plate_stem_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        A_b_actual: Optional[float] = None,
        t_w_actual_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """首柱、首导板与隔板厚度及截面校核 (DNV Pt.3 Ch.10 Sec.6 [1])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_stem_and_breasthook(
            L=cur_L,
            S_B=float(S_B),
            s=float(s),
            ReH=cur_ReH,
            stem_type=stem_type,
            t_plate_stem_actual_gross=t_plate_stem_actual_gross,
            t_corr=float(t_corr),
            A_b_actual=A_b_actual,
            t_w_actual_gross=t_w_actual_gross,
            k=cur_k
        )
        return asdict(res)

    def calc_propeller_post(
        self,
        L: Optional[float] = None,
        post_type: str = "welded",
        d_p: Optional[float] = None,
        t_boss_actual_gross: Optional[float] = None,
        has_sole_piece: bool = True,
        Zx_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """螺旋桨柱毛尺寸与截面模数及轴包板校核 (DNV Pt.3 Ch.10 Sec.6 [2])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        res = calculate_propeller_post(
            L=cur_L,
            post_type=post_type,
            d_p=d_p,
            t_boss_actual_gross=t_boss_actual_gross,
            has_sole_piece=bool(has_sole_piece),
            Zx_actual=Zx_actual
        )
        return asdict(res)

    def calc_sea_chest(
        self,
        b: float = 800.0,
        s: float = 800.0,
        l_bdg: float = 2.5,
        P_o: float = 2.0,
        L: Optional[float] = None,
        ReH: Optional[float] = None,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        Z_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """海底门围壁板净厚度与骨材截面模数校核 (DNV Pt.3 Ch.10 Sec.6 [3])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_sea_chest(
            b=float(b),
            s=float(s),
            l_bdg=float(l_bdg),
            P_o=float(P_o),
            L=cur_L,
            ReH=cur_ReH,
            t_actual_gross=t_actual_gross,
            t_corr=float(t_corr),
            Z_actual=Z_actual,
            k=cur_k
        )
        return asdict(res)

    def calc_thruster_tunnel(
        self,
        d: float = 1200.0,
        L: Optional[float] = None,
        t_s_gr: float = 20.0,
        alpha_W: float = 45.0,
        ReH: Optional[float] = None,
        t_side_shell_net: float = 12.0,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        R_actual: Optional[float] = None,
        n_rpm: Optional[float] = None,
        z_blades: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """侧推器筒壁厚与齿轮箱支架打磨圆角计算 (DNV Pt.3 Ch.10 Sec.6 [4])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_thruster_tunnel(
            d=float(d),
            L=cur_L,
            t_s_gr=float(t_s_gr),
            alpha_W=float(alpha_W),
            ReH=cur_ReH,
            t_side_shell_net=float(t_side_shell_net),
            t_actual_gross=t_actual_gross,
            t_corr=float(t_corr),
            R_actual=R_actual,
            n_rpm=n_rpm,
            z_blades=z_blades,
            k=cur_k
        )
        return asdict(res)

    def calc_machinery_foundation(
        self,
        L: Optional[float] = None,
        P_S: float = 3000.0,
        ReH: Optional[float] = None,
        t_ib_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        t_seat_actual_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """机械及推力轴承基座内底加倍与座板推荐厚度校核 (DNV Pt.3 Ch.10 Sec.6 [5])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_machinery_foundation(
            L=cur_L,
            P_S=float(P_S),
            ReH=cur_ReH,
            t_ib_actual_gross=t_ib_actual_gross,
            t_corr=float(t_corr),
            t_seat_actual_gross=t_seat_actual_gross,
            k=cur_k
        )
        return asdict(res)

    def calc_box_cooler_and_equipment(
        self,
        s: float = 600.0,
        d_opening: float = 800.0,
        ReH: Optional[float] = None,
        t_divider_actual_gross: Optional[float] = None,
        t_base_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        **kwargs
    ) -> Dict[str, Any]:
        """箱式冷却器底板/分隔板与水下设备隔离舱许用应力校核 (DNV Pt.3 Ch.10 Sec.6 [6] & [7])"""
        from dataclasses import asdict
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_box_cooler_and_equipment(
            s=float(s),
            d_opening=float(d_opening),
            ReH=cur_ReH,
            t_divider_actual_gross=t_divider_actual_gross,
            t_base_actual_gross=t_base_actual_gross,
            t_corr=float(t_corr),
            k=cur_k
        )
        return asdict(res)

    def calc_berthing_impact(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_SC: Optional[float] = None,
        b: float = 800.0,
        ReH: Optional[float] = None,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        T_bal: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """靠泊撞击舷侧加强净板厚校核 (DNV Pt.3 Ch.10 Sec.6 [8])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_T_sc = float(T_SC if T_SC is not None else self.T_sc)
        cur_T_bal = float(T_bal if T_bal is not None else 6.0)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))
        res = calculate_berthing_impact(
            L=cur_L,
            B=cur_B,
            T_SC=cur_T_sc,
            b=float(b),
            ReH=cur_ReH,
            t_actual_gross=t_actual_gross,
            t_corr=float(t_corr),
            T_bal=cur_T_bal,
            k=cur_k
        )
        return asdict(res)

    def calc_wave_breaker(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_SC: Optional[float] = None,
        x: Optional[float] = None,
        z: Optional[float] = None,
        z_b: Optional[float] = None,
        Cb: Optional[float] = None,
        alpha_W: float = 60.0,
        b: float = 800.0,
        s: float = 800.0,
        l_bdg: float = 2.5,
        ReH: Optional[float] = None,
        is_container_ship: bool = True,
        P_D: Optional[float] = None,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        Z_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """防浪墙与鲸背甲板波浪冲击载荷、高度与构件尺寸校核 (DNV Pt.3 Ch.10 Sec.6 [9])"""
        from dataclasses import asdict
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_T_sc = float(T_SC if T_SC is not None else self.T_sc)
        cur_Cb = float(Cb if Cb is not None else self.Cb)
        cur_x = float(x if x is not None else 0.85 * cur_L)
        cur_zb = float(z_b if z_b is not None else cur_T_sc + 3.0)
        cur_z = float(z if z is not None else cur_zb + 2.0)
        cur_k, cur_ReH = self._resolve_k_and_reh(ReH, kwargs.get('k'))

        res = calculate_wave_breaker(
            L=cur_L,
            B=cur_B,
            T_SC=cur_T_sc,
            x=cur_x,
            z=cur_z,
            z_b=cur_zb,
            Cb=cur_Cb,
            alpha_W=float(alpha_W),
            b=float(b),
            s=float(s),
            l_bdg=float(l_bdg),
            ReH=cur_ReH,
            is_container_ship=bool(is_container_ship),
            P_D=P_D,
            t_actual_gross=t_actual_gross,
            t_corr=float(t_corr),
            Z_actual=Z_actual,
            k=cur_k
        )
        return asdict(res)

    def calc_stem_and_breasthook_integrated(
        self,
        L: Optional[float] = None,
        S_B: float = 1.8,
        s: float = 800.0,
        ReH: float = 235.0,
        stem_type: str = "plate",
        t_plate_stem_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        A_b_actual: Optional[float] = None,
        t_w_actual_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """首柱、首导板与隔板厚度及截面校核 (DNV Pt.3 Ch.10 Sec.6 [1])"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_stem_and_breasthook(
            L=cur_L, S_B=float(S_B), s=float(s), ReH=float(ReH), stem_type=stem_type,
            t_plate_stem_actual_gross=t_plate_stem_actual_gross, t_corr=float(t_corr),
            A_b_actual=A_b_actual, t_w_actual_gross=t_w_actual_gross, **kwargs
        )
        return {
            "module": "首柱与首尖舱制荡隔板校核 (DNV Pt.3 Ch.10 Sec.6 [1])",
            "inputs": {"L": cur_L, "S_B": S_B, "s": s, "ReH": ReH, "stem_type": stem_type},
            "plate_stem_results": {
                "t_net_req_mm": res.get("t_plate_stem_req_mm"),
                "t_max_limit_mm": res.get("t_plate_stem_max_limit_mm"),
                "t_actual_net_mm": res.get("t_plate_stem_actual_net_mm"),
                "status": "合格" if res.get("plate_stem_compliant") else ("不合格" if res.get("plate_stem_compliant") is False else "待输入实选值")
            },
            "bar_stem_results": {
                "A_b_req_cm2": res.get("A_b_req_cm2"),
                "A_b_upper_min_cm2": res.get("A_b_upper_min_cm2"),
                "A_b_actual_cm2": res.get("A_b_actual_cm2"),
                "status": "合格" if res.get("bar_stem_compliant") else ("不合格" if res.get("bar_stem_compliant") is False else "待输入实选值")
            },
            "breasthook_results": {
                "t_w_net_req_mm": res.get("t_w_breasthook_req_mm"),
                "t_w_actual_net_mm": res.get("t_w_actual_net_mm"),
                "status": "合格" if res.get("breasthook_compliant") else ("不合格" if res.get("breasthook_compliant") is False else "待输入实选值")
            },
            "transition_guidance": res.get("transition_guidance", {}),
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t_plate_stem": "t = (0.6 + 0.4*S_B)*(0.08*L + 2.7)*sqrt(k), 上限截断 t_max = 22*sqrt(k) - 1",
                "A_b": "A_b = 1.25 * L (cm²)",
                "t_w": "t_w = (s / 70) * sqrt(ReH / 235)"
            }
        }

    def calc_propeller_post_integrated(
        self,
        L: Optional[float] = None,
        post_type: str = "welded",
        d_p: Optional[float] = None,
        t_boss_actual_gross: Optional[float] = None,
        has_sole_piece: bool = True,
        Zx_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """螺旋桨柱毛尺寸与截面模数及轴包板校核 (DNV Pt.3 Ch.10 Sec.6 [2])"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_propeller_post(
            L=cur_L, post_type=post_type, d_p=d_p, t_boss_actual_gross=t_boss_actual_gross,
            has_sole_piece=bool(has_sole_piece), Zx_actual=Zx_actual, **kwargs
        )
        return {
            "module": "螺旋桨柱毛尺寸与截面模数校核 (DNV Pt.3 Ch.10 Sec.6 [2])",
            "inputs": {"L": cur_L, "post_type": post_type, "d_p": d_p, "has_sole_piece": has_sole_piece},
            "propeller_post_scantlings": {
                "a_length_mm": res.get("a_mm"),
                "b_width_mm": res.get("b_mm"),
                "t1_thickness_mm": res.get("t1_mm"),
                "t2_thickness_mm": res.get("t2_mm"),
                "td_rib_thickness_mm": res.get("td_mm"),
                "R_corner_mm": res.get("R_corner_mm"),
                "Zx_req_cm3": res.get("Zx_req_cm3"),
                "Zx_reduced_allowable_cm3": res.get("Zx_reduced_allowable_cm3")
            },
            "shaft_bossing_results": {
                "d_p_mm": res.get("d_p_mm"),
                "t_boss_gross_req_mm": res.get("t_boss_gross_req_mm"),
                "t_boss_actual_gross_mm": res.get("t_boss_actual_gross_mm"),
                "status": "合格" if res.get("boss_compliant") else ("不合格" if res.get("boss_compliant") is False else "待输入实选值")
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "Zx_welded": "Z_x = 1.35 * L^1.5 (cm³)",
                "Zx_cast": "Z_x = 1.30 * L^1.5 (cm³)",
                "t_boss": "t_boss = 5 * sqrt(d_p - 60) (mm)"
            }
        }

    def calc_sea_chest_integrated(
        self,
        b: float = 800.0,
        s: float = 800.0,
        l_bdg: float = 2.5,
        P_o: float = 2.0,
        L: Optional[float] = None,
        ReH: float = 235.0,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        Z_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """海底门围壁板净厚度与骨材截面模数校核 (DNV Pt.3 Ch.10 Sec.6 [3])"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_sea_chest(
            b=float(b), s=float(s), l_bdg=float(l_bdg), P_o=float(P_o),
            L=cur_L, ReH=float(ReH), t_actual_gross=t_actual_gross,
            t_corr=float(t_corr), Z_actual=Z_actual, **kwargs
        )
        return {
            "module": "海底门结构强度校核 (DNV Pt.3 Ch.10 Sec.6 [3])",
            "inputs": {"b": b, "s": s, "l_bdg": l_bdg, "P_o_bar": res.get("P_o_bar"), "L": cur_L, "ReH": ReH},
            "plating_results": {
                "t_net_req_mm": res.get("t_net_req_mm"),
                "t_min_side_shell_mm": res.get("t_min_side_shell_mm"),
                "t_actual_net_mm": res.get("t_actual_net_mm"),
                "status": "合格" if res.get("plate_compliant") else ("不合格" if res.get("plate_compliant") is False else "待输入实选值")
            },
            "stiffener_results": {
                "Z_net_req_cm3": res.get("Z_net_req_cm3"),
                "Z_actual_cm3": res.get("Z_actual_cm3"),
                "status": "合格" if res.get("stiffener_compliant") else ("不合格" if res.get("stiffener_compliant") is False else "待输入实选值")
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t_net": "t = 0.012 * b * sqrt(P_o * k) (P_o 单位为 bar)",
                "Z_net": "Z = 0.048 * s * l_bdg^2 * P_o * k (cm³)"
            }
        }

    def calc_thruster_tunnel_integrated(
        self,
        d: float = 1200.0,
        L: Optional[float] = None,
        t_s_gr: float = 20.0,
        alpha_W: float = 45.0,
        ReH: float = 235.0,
        t_side_shell_net: float = 12.0,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        R_actual: Optional[float] = None,
        n_rpm: Optional[float] = None,
        z_blades: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """侧推器筒壁厚与齿轮箱支架打磨圆角计算 (DNV Pt.3 Ch.10 Sec.6 [4])"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_thruster_tunnel(
            d=float(d), L=cur_L, t_s_gr=float(t_s_gr), alpha_W=float(alpha_W),
            ReH=float(ReH), t_side_shell_net=float(t_side_shell_net),
            t_actual_gross=t_actual_gross, t_corr=float(t_corr),
            R_actual=R_actual, n_rpm=n_rpm, z_blades=z_blades, **kwargs
        )
        return {
            "module": "侧推器筒壁厚与支架圆角校核 (DNV Pt.3 Ch.10 Sec.6 [4])",
            "inputs": {"d_inside_mm": res.get("d_inside_mm"), "L": cur_L, "t_s_gr": t_s_gr, "alpha_W": alpha_W},
            "tunnel_scantlings": {
                "t1_empirical_net_mm": res.get("t1_empirical_net_mm"),
                "t2_length_net_mm": res.get("t2_length_net_mm"),
                "t_side_shell_net_mm": res.get("t_side_shell_net_mm"),
                "t_design_req_net_mm": res.get("t_net_design_req_mm"),
                "t_actual_net_mm": res.get("t_actual_net_mm"),
                "status": "合格" if res.get("tunnel_compliant") else ("不合格" if res.get("tunnel_compliant") is False else "待输入实选值")
            },
            "gear_bracket_transition": {
                "R_corner_req_mm": res.get("R_corner_req_mm"),
                "R_actual_mm": res.get("R_actual_mm"),
                "status": "合格" if res.get("corner_compliant") else ("不合格" if res.get("corner_compliant") is False else "待输入实选值")
            },
            "vibration_analysis": res.get("vibration_guidance", {}),
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t1": "t_1 = 0.008*d + 1.8 (mm)",
                "t2": "t_2 = sqrt(min(L, 200)*k) + 2.5 (mm)",
                "R": "R = 3 + 0.7 * t_s_gr * cos(alpha_W - 45°)"
            }
        }

    def calc_machinery_foundation_integrated(
        self,
        L: Optional[float] = None,
        P_S: float = 3000.0,
        ReH: float = 235.0,
        t_ib_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        t_seat_actual_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """机械及推力轴承基座内底加倍与座板推荐厚度校核 (DNV Pt.3 Ch.10 Sec.6 [5])"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_machinery_foundation(
            L=cur_L, P_S=float(P_S), ReH=float(ReH),
            t_ib_actual_gross=t_ib_actual_gross, t_corr=float(t_corr),
            t_seat_actual_gross=t_seat_actual_gross, **kwargs
        )
        return {
            "module": "机械基座内底加倍与座板校核 (DNV Pt.3 Ch.10 Sec.6 [5])",
            "inputs": {"L": cur_L, "P_S_kW": res.get("P_S_kw"), "ReH": ReH},
            "inner_bottom_bolting": {
                "t_min_ib_standard_mm": res.get("t_min_ib_standard_mm"),
                "t_net_bolting_req_mm": res.get("t_net_bolting_req_mm"),
                "t_actual_net_mm": res.get("t_ib_actual_net_mm"),
                "status": "合格" if res.get("ib_compliant") else ("不合格" if res.get("ib_compliant") is False else "待输入实选值")
            },
            "engine_seating_plate": {
                "t_seat_recommended_gross_mm": res.get("t_seat_recommended_gross_mm"),
                "t_seat_actual_gross_mm": res.get("t_seat_actual_gross_mm"),
                "status": "合格" if res.get("seat_compliant") else ("不合格" if res.get("seat_compliant") is False else "待输入实选值")
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t_ib_bolting": "t_net,ib >= 2.0 * t_min,ib (Ch.6 Sec.3 Table 1)",
                "t_seat_rec": "依据功率 P_S 分级推荐座板毛厚度 (25 ~ 45 mm)"
            }
        }

    def calc_box_cooler_and_equipment_integrated(
        self,
        s: float = 600.0,
        d_opening: float = 800.0,
        ReH: float = 235.0,
        t_divider_actual_gross: Optional[float] = None,
        t_base_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        **kwargs
    ) -> Dict[str, Any]:
        """箱式冷却器底板/分隔板与水下设备隔离舱许用应力校核 (DNV Pt.3 Ch.10 Sec.6 [6] & [7])"""
        res = self.calc_box_cooler_and_equipment(
            s=float(s), d_opening=float(d_opening), ReH=float(ReH),
            t_divider_actual_gross=t_divider_actual_gross,
            t_base_actual_gross=t_base_actual_gross, t_corr=float(t_corr), **kwargs
        )
        return {
            "module": "箱式冷却器与水下伸缩设备隔离舱校核 (DNV Pt.3 Ch.10 Sec.6 [6] & [7])",
            "inputs": {"s": s, "d_opening": d_opening, "ReH": ReH},
            "box_cooler_scantlings": {
                "t_net_divider_req_mm": res.get("t_net_divider_req_mm"),
                "t_net_bottom_plate_req_mm": res.get("t_net_bottom_plate_req_mm"),
                "t_divider_actual_net_mm": res.get("t_divider_actual_net_mm"),
                "divider_status": "合格" if res.get("divider_compliant") else ("不合格" if res.get("divider_compliant") is False else "待输入实选值"),
                "t_base_actual_net_mm": res.get("t_base_actual_net_mm"),
                "base_status": "合格" if res.get("base_compliant") else ("不合格" if res.get("base_compliant") is False else "待输入实选值")
            },
            "allowable_stresses": {
                "sigma_allowable_N_mm2": res.get("sigma_allowable_n_mm2"),
                "tau_allowable_N_mm2": res.get("tau_allowable_n_mm2")
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t_divider": "t = 0.018 * s (mm)",
                "t_base": "t = 9 + sqrt(d) (mm)",
                "sigma_allow": "sigma <= 0.67 * ReH, tau <= 0.67 * tau_eH"
            }
        }

    def calc_berthing_impact_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_SC: Optional[float] = None,
        b: float = 800.0,
        ReH: float = 235.0,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        T_bal: float = 6.0,
        **kwargs
    ) -> Dict[str, Any]:
        """靠泊撞击舷侧加强净板厚校核 (DNV Pt.3 Ch.10 Sec.6 [8])"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_T_sc = float(T_SC if T_SC is not None else self.T_sc)
        res = self.calc_berthing_impact(
            L=cur_L, B=cur_B, T_SC=cur_T_sc, b=float(b),
            ReH=float(ReH), t_actual_gross=t_actual_gross,
            t_corr=float(t_corr), T_bal=float(T_bal), **kwargs
        )
        return {
            "module": "靠泊撞击舷侧加强净板厚校核 (DNV Pt.3 Ch.10 Sec.6 [8])",
            "inputs": {"L": cur_L, "B": cur_B, "T_sc": cur_T_sc, "b": b, "ReH": ReH},
            "applicability": {
                "is_applicable": res.get("is_applicable"),
                "reason": res.get("applicability_reason"),
                "vertical_lower": res.get("vertical_extent_lower_m"),
                "vertical_upper": res.get("vertical_extent_upper_m")
            },
            "scantling_results": {
                "t_net_req_mm": res.get("t_net_req_mm"),
                "t_gross_req_mm": res.get("t_gross_req_mm"),
                "t_actual_net_mm": res.get("t_actual_net_mm"),
                "status": "合格" if res.get("compliant") else ("不合格" if res.get("compliant") is False else ("无需加强" if not res.get("is_applicable") else "待输入实选值"))
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "t_net": "t = 26 * (b/1000 + 0.7) * (B * T_sc / ReH^2)^0.25 (mm)"
            }
        }

    def calc_wave_breaker_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_SC: Optional[float] = None,
        x: Optional[float] = None,
        z: Optional[float] = None,
        z_b: Optional[float] = None,
        Cb: Optional[float] = None,
        alpha_W: float = 60.0,
        b: float = 800.0,
        s: float = 800.0,
        l_bdg: float = 2.5,
        ReH: float = 235.0,
        is_container_ship: bool = True,
        P_D: Optional[float] = None,
        t_actual_gross: Optional[float] = None,
        t_corr: float = 1.5,
        Z_actual: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """防浪墙与鲸背甲板波浪冲击载荷、高度与构件尺寸校核 (DNV Pt.3 Ch.10 Sec.6 [9])"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_T_sc = float(T_SC if T_SC is not None else self.T_sc)
        cur_Cb = float(Cb if Cb is not None else self.Cb)
        res = self.calc_wave_breaker(
            L=cur_L, B=cur_B, T_SC=cur_T_sc, x=x, z=z, z_b=z_b,
            Cb=cur_Cb, alpha_W=float(alpha_W), b=float(b), s=float(s),
            l_bdg=float(l_bdg), ReH=float(ReH), is_container_ship=bool(is_container_ship),
            P_D=P_D, t_actual_gross=t_actual_gross, t_corr=float(t_corr),
            Z_actual=Z_actual, **kwargs
        )
        return {
            "module": "防浪墙与鲸背甲板校核 (DNV Pt.3 Ch.10 Sec.6 [9])",
            "inputs": {"L": cur_L, "B": cur_B, "T_sc": cur_T_sc, "alpha_W": alpha_W, "is_container_ship": is_container_ship},
            "intermediate_coefficients": {
                "b_d": res.get("b_d"),
                "C_w": res.get("Cw"),
                "n_factor": res.get("n_factor")
            },
            "wave_loads": {
                "P_BW_calc_kPa": res.get("P_BW_calc_kpa"),
                "P_BW_min_limit_kPa": res.get("P_BW_min_limit_kpa"),
                "P_BW_design_kPa": res.get("P_BW_design_kpa")
            },
            "geometry_limits": {
                "h_W_min_m": res.get("h_W_min_m"),
                "h_W_rec_m": res.get("h_W_rec_m"),
                "width_requirement": res.get("width_cargo_limit")
            },
            "scantling_results": {
                "t_net_req_mm": res.get("t_net_req_mm"),
                "t_actual_net_mm": res.get("t_actual_net_mm"),
                "plate_status": "合格" if res.get("plate_compliant") else ("不合格" if res.get("plate_compliant") is False else "待输入实选值"),
                "Z_net_req_cm3": res.get("Z_net_req_cm3"),
                "Z_actual_cm3": res.get("Z_actual_cm3"),
                "stiffener_status": "合格" if res.get("stiffener_compliant") else ("不合格" if res.get("stiffener_compliant") is False else "待输入实选值")
            },
            "mandatory_checklist": res.get("mandatory_checklist", []),
            "dnv_formulas": {
                "P_BW": "P_BW = k_b * C_w * (1.0 - z_b / (1.5 * T_sc)) (kPa)",
                "t_net": "t = 0.0158 * b * sqrt(P_BW / (C_d * ReH)) (mm)",
                "Z_net": "Z = 0.125 * s * l_bdg^2 * P_BW / (sigma_allow) (cm³)"
            }
        }
