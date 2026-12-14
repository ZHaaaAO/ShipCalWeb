"""
DNV 载荷与冲击校核子引擎 (DNV Slamming & Bow Impact Engine Mixin)
=============================================================================
涵盖：底部砰击、艉部砰击、艏部冲击载荷计算及构件尺寸校核与一体化分析
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvImpactEngine")

try:
    from core.rules.dnv.bottom_slamming_rules import (
        calculate_bottom_slamming_pressure,
        calculate_bottom_plating_scantling,
        calculate_bottom_stiffener_scantling,
        calculate_bottom_psm_scantling,
    )
except ImportError:
    calculate_bottom_slamming_pressure = None

try:
    from core.rules.dnv.stern_slamming_rules import (
        calculate_stern_slamming_pressure,
        calculate_stern_plating_scantling,
        calculate_stern_stiffener_scantling,
        calculate_stern_psm_scantling,
    )
except ImportError:
    calculate_stern_slamming_pressure = None

try:
    from core.rules.dnv.special_scantling_rules import (
        calculate_plating_scantling as calc_bow_plating_scantling_rule,
        calculate_stiffener_scantling as calc_bow_stiffener_scantling_rule,
        calculate_bulwark_stay_scantling,
        calculate_psm_scantling as calc_bow_psm_scantling_rule,
        calculate_psm_local_buckling_stress,
    )
except ImportError:
    calc_bow_plating_scantling_rule = None
    calc_bow_stiffener_scantling_rule = None
    calculate_bulwark_stay_scantling = None
    calc_bow_psm_scantling_rule = None
    calculate_psm_local_buckling_stress = None


class DnvImpactMixin:
    """DNV 冲击与砰击载荷校核领域方法混入类"""

    def calc_bottom_slamming_pressure(
        self,
        x: float,
        T_F: float,
        B_B: Optional[float] = None,
        B: Optional[float] = None,
        L: Optional[float] = None,
        Cb: Optional[float] = None,
        condition: str = "normal_ballast",
        has_ballast_reduction: bool = False,
        h_ballast: float = 0.0,
    ) -> Dict[str, Any]:
        """
        计算底部砰击设计压力 PSL (kN/m²)
        :param x: 距艏端 F.E. 距离 (m)
        :param T_F: 艏端设计底部砰击吃水 (m)
        :param B_B: 基线上方 0.15 TF 高度处船底宽度 (m)，若留空则自动估算为 0.35 * B
        :param condition: "normal_ballast" 或 "empty_ballast"
        :param has_ballast_reduction: 是否扣减压载水压力
        :param h_ballast: 压载舱水头高度 (m)
        """
        if calculate_bottom_slamming_pressure is None:
            raise RuntimeError("bottom_slamming_rules 模块未能成功载入")

        cur_L = self.L if L is None else float(L)
        cur_Cb = self.Cb if Cb is None else float(Cb)
        cur_B = self.B if B is None else float(B)
        cur_B_B = float(B_B) if (B_B is not None and float(B_B) > 0) else (0.35 * cur_B)

        if isinstance(has_ballast_reduction, str):
            has_ballast_reduction = has_ballast_reduction.strip().lower() in ("true", "1", "yes", "是")
        elif isinstance(has_ballast_reduction, (int, float)):
            has_ballast_reduction = bool(has_ballast_reduction)

        res = calculate_bottom_slamming_pressure(
            L=cur_L,
            T_F=float(T_F),
            B_B=cur_B_B,
            x=float(x),
            C_B=cur_Cb,
            condition=condition,
            has_ballast_reduction=has_ballast_reduction,
            h_ballast=float(h_ballast),
        )
        return {
            "P_SL": res.P_SL,
            "P_SL_raw": res.P_SL_raw,
            "in_slamming_region": res.in_slamming_region,
            "L": res.L,
            "T_F_input": res.T_F_input,
            "T_F_applied": res.T_F_applied,
            "condition": res.condition,
            "C_B": res.C_B,
            "B_B_input": res.B_B_input,
            "B_B_limit": res.B_B_limit,
            "B_B_applied": res.B_B_applied,
            "x_input": res.x_input,
            "x_1": res.x_1,
            "x_applied": res.x_applied,
            "x_aft_limit": res.x_aft_limit,
            "c_1": res.c_1,
            "c_2": res.c_2,
            "geo_factor": res.geo_factor,
            "has_ballast_reduction": res.has_ballast_reduction,
            "h_ballast": res.h_ballast,
            "P_reduction": res.P_reduction,
            "warnings": res.warnings,
            "notes": res.notes,
        }

    def calc_bottom_plating_scantling(
        self,
        P_SL: float,
        b: float,
        a: float,
        ReH: float = 235.0,
        Cd: float = 1.5,
        t_corr: float = 1.5,
        t_provided_gross: Optional[float] = None,
        curvature_type: str = "Flat plate",
        R_curve: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """计算外底板格最小净板厚与毛板厚"""
        if calculate_bottom_plating_scantling is None:
            raise RuntimeError("bottom_slamming_rules 模块未能成功载入")

        cur_t_prov = t_provided_gross if t_provided_gross is not None else kwargs.get("t_act")

        res = calculate_bottom_plating_scantling(
            P_SL=float(P_SL),
            b=float(b),
            a=float(a),
            R_eH=float(ReH),
            C_d=float(Cd),
            t_corr=float(t_corr),
            t_provided_gross=t_provided_gross,
        )
        return {
            "P_pl": res.P_pl,
            "t_net": res.t_net,
            "t_gross_req": res.t_gross_req,
            "k_a": res.k_a,
            "k_a1": res.k_a1,
            "k_a2": res.k_a2,
            "R_curve": getattr(res, "R_curve", None),
            "ratio": res.ratio,
            "is_compliant": res.is_compliant,
            "notes": res.notes,
        }

    def calc_bottom_stiffener_scantling(
        self,
        P_SL: float,
        s: float,
        l_bdg: Optional[float] = None,
        l_shr: Optional[float] = None,
        d_shr: Optional[float] = None,
        h_w: Optional[float] = None,
        t_p: Optional[float] = None,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        profile_type: str = "bulb",
        b_f: float = 0.0,
        t_f: float = 0.0,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        t_corr: float = 1.5,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算底部骨材腹板厚度要求与塑性模数要求
        支持 l / span / hw 别名，自动防呆自适应 mm 与 m 单位
        """
        if calculate_bottom_stiffener_scantling is None:
            raise RuntimeError("bottom_slamming_rules 模块未能成功载入")

        cur_s = float(s)
        if cur_s > 10.0:  # 传入 mm (如 800 mm)，转换为规范公式米 (m)
            cur_s = cur_s / 1000.0

        span_val = kwargs.get("l", kwargs.get("span", 2.4))
        cur_l_bdg = float(l_bdg if l_bdg is not None else span_val)
        if cur_l_bdg > 50.0:  # 传入 mm (如 2400 mm)，转换为米 (m)
            cur_l_bdg = cur_l_bdg / 1000.0

        cur_l_shr = float(l_shr if l_shr is not None else cur_l_bdg)
        if cur_l_shr > 50.0:
            cur_l_shr = cur_l_shr / 1000.0

        cur_hw = float(h_w if h_w is not None else kwargs.get("hw", 240.0))
        cur_d_shr = float(d_shr if d_shr is not None else kwargs.get("d_shr", cur_hw))
        cur_tp = float(t_p if t_p is not None else kwargs.get("t_plate", 14.0))
        cur_reh = float(kwargs.get("reh", kwargs.get("yield_strength", ReH)))

        n_s_val = float(kwargs.get("n_s", kwargs.get("ns", n_s)))
        f_pl_raw = f_pl if f_pl is not None else kwargs.get("f_pl", kwargs.get("fpl"))
        f_pl_val = float(f_pl_raw) if f_pl_raw is not None else (8.0 * (1.0 + n_s_val / 2.0))
        f_shr_val = float(kwargs.get("f_shr", kwargs.get("fshr", f_shr)))

        cur_p_type = str(kwargs.get("profile_type", kwargs.get("stiff_type", profile_type)))
        cur_bf = kwargs.get("b_f", kwargs.get("bf", b_f if (b_f is not None and b_f > 0) else None))
        cur_tf = kwargs.get("t_f", kwargs.get("tf", t_f if (t_f is not None and t_f > 0) else None))
        cur_phiw = float(kwargs.get("phi_w_deg", kwargs.get("phi_w", phi_w_deg)))
        cur_has_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = calculate_bottom_stiffener_scantling(
            P_SL=float(P_SL),
            s=cur_s,
            l_bdg=cur_l_bdg,
            l_shr=cur_l_shr,
            d_shr=cur_d_shr,
            h_w=cur_hw,
            t_p=cur_tp,
            R_eH=cur_reh,
            f_pl=f_pl_val,
            f_shr=f_shr_val,
            n_s=n_s_val,
            t_wa=t_wa,
            Z_pl_act=Z_pl_act,
            profile_type=cur_p_type,
            b_f=cur_bf,
            t_f=cur_tf,
            phi_w_deg=cur_phiw,
            has_tripping_bracket=cur_has_trip
        )
        return {
            "P_st": res.P_st,
            "t_w_req": round(res.t_w_req, 3),
            "Z_pl_bend": round(res.Z_pl_bend, 3),
            "Z_pl_shear_add": round(res.Z_pl_shear_add, 3),
            "Z_pl_req": round(res.Z_pl_req, 3),
            "Z_pl_calc": res.Z_pl_calc,
            "Z_pl_act": res.Z_pl_act,
            "profile_type": res.profile_type,
            "f_pl": f_pl_val,
            "f_shr": f_shr_val,
            "n_s": n_s_val,
            "gamma": res.gamma,
            "beta": res.beta,
            "h_w_eq": res.h_w_eq,
            "b_f_eq": res.b_f_eq,
            "t_f_eq": res.t_f_eq,
            "A_f_eq": res.A_f_eq,
            "phi_w_deg": res.phi_w_deg,
            "t_w_compliant": res.t_w_compliant,
            "Z_compliant": res.Z_compliant,
            "ratio_tw": res.ratio_tw,
            "ratio_Z": res.ratio_Z,
            "notes": res.notes,
        }

    def calc_bottom_psm_scantling(
        self,
        P_SL: float,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        s_w: float = 800.0,
        L: Optional[float] = None,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        h_w: Optional[float] = None,
        t_f: Optional[float] = None,
        t_p: Optional[float] = None,
        phi_w_deg: float = 90.0,
        **kwargs
    ) -> Dict[str, Any]:
        """计算底部双层底主要支撑构件 (PSM: 实肋板 / 纵桁) 尺寸要求与截面剪切面积"""
        if calculate_bottom_psm_scantling is None:
            raise RuntimeError("bottom_slamming_rules 模块未能成功载入")

        cur_L = self.L if L is None else float(L)

        cur_sw = float(s_w)
        if cur_sw <= 10.0:  # 若传入米 (如 0.8m 或 2.4m)，转换为毫米 (mm)
            cur_sw = cur_sw * 1000.0

        cur_l1 = float(l_1) / 1000.0 if float(l_1) > 50.0 else float(l_1)
        cur_l2 = float(l_2) / 1000.0 if float(l_2) > 50.0 else float(l_2)
        cur_lbdg = float(l_bdg) / 1000.0 if float(l_bdg) > 50.0 else float(l_bdg)
        cur_lshr = float(l_shr) / 1000.0 if float(l_shr) > 50.0 else float(l_shr)

        cur_hw = kwargs.get("hw", h_w)
        cur_tf = kwargs.get("tf", t_f)
        cur_tp = kwargs.get("tp", t_p)
        cur_bf = kwargs.get("bf", kwargs.get("b_f", None))
        cur_bp = kwargs.get("bp", kwargs.get("b_p", None))
        cur_phiw = float(kwargs.get("phi_w", phi_w_deg))

        res = calculate_bottom_psm_scantling(
            L=cur_L,
            P_SL=float(P_SL),
            l_1=cur_l1,
            l_2=cur_l2,
            l_bdg=cur_lbdg,
            l_shr=cur_lshr,
            s_w=cur_sw,
            f_bdg=float(f_bdg),
            f_shr=float(f_shr),
            R_eH=float(ReH),
            t_w_act=t_w_act,
            A_shr_off=A_shr_off,
            Z_off=Z_off,
            h_w=float(cur_hw) if cur_hw is not None else None,
            t_f=float(cur_tf) if cur_tf is not None else None,
            t_p=float(cur_tp) if cur_tp is not None else None,
            b_f=float(cur_bf) if cur_bf is not None else None,
            b_p=float(cur_bp) if cur_bp is not None else None,
            phi_w_deg=cur_phiw,
        )

        tw_req = getattr(res, "t_w_min", getattr(res, "t_w_req", 0.0))
        ashr_comp = (res.A_shr_off >= res.A_shr_req) if (res.A_shr_off is not None and res.A_shr_req is not None) else None
        return {
            "P_SL": res.P_SL,
            "P_PSM": res.P_PSM,
            "l_1": cur_l1,
            "l_2": cur_l2,
            "S": res.S,
            "l_bdg": res.l_bdg,
            "l_shr": res.l_shr,
            "s_w": res.s_w,
            "f_bdg": res.f_bdg,
            "f_shr": res.f_shr,
            "R_eH": res.R_eH,
            "tau_eH": res.tau_eH,
            "t_w_req": round(tw_req, 3),
            "t_w_min": round(tw_req, 3),
            "A_shr_req": round(res.A_shr_req, 3),
            "Z_req": round(res.Z_req, 3),
            "Z_off": res.Z_off,
            "A_shr_off": res.A_shr_off,
            "A_shr_0": res.A_shr_0,
            "h_w": res.h_w,
            "t_f": res.t_f,
            "t_p": res.t_p,
            "b_f": getattr(res, "b_f", None),
            "b_p": getattr(res, "b_p", None),
            "Z_off_calc": getattr(res, "Z_off_calc", None),
            "z_NA": getattr(res, "z_NA", None),
            "Iy_cm4": getattr(res, "Iy_cm4", None),
            "phi_w_deg": res.phi_w_deg,
            "t_w_act": res.t_w_act,
            "sigma_act": res.sigma_act,
            "sigma_perm": res.sigma_perm,
            "tau_act": res.tau_act,
            "tau_perm": res.tau_perm,
            "t_w_compliant": res.tw_compliant,
            "tw_compliant": res.tw_compliant,
            "A_shr_compliant": ashr_comp,
            "Ashr_compliant": ashr_comp,
            "Z_compliant": res.stress_compliant,
            "stress_compliant": res.stress_compliant,
            "L_applies": res.L_applies,
            "notes": res.notes,
            "warnings": res.notes,
        }

    def calc_stern_slamming_pressure(
        self,
        h_o: float = 0.0,
        X: float = 10.0,
        alpha_deg: float = 30.0,
        L: Optional[float] = None,
        Cb: Optional[float] = None,
        T_BA: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算艉部砰击设计压力 PSS (kN/m²)
        :param h_o: 最小压载吃水水线到所考虑外板位置的垂向距离 (向下为正，m)
        :param X: 距艉端 A.E. 纵向距离 (m)
        :param alpha_deg: 外板外飘角 (deg)
        """
        if calculate_stern_slamming_pressure is None:
            raise RuntimeError("stern_slamming_rules 模块未能成功载入")

        cur_L = self.L if L is None else float(L)
        cur_Cb = self.Cb if Cb is None else float(Cb)
        cur_X = float(kwargs.get("x_AP", kwargs.get("x", X)))
        cur_ho = float(kwargs.get("ho", h_o))
        cur_alpha = float(kwargs.get("alpha", alpha_deg))

        res = calculate_stern_slamming_pressure(
            L=cur_L,
            C_B=cur_Cb,
            h_o=cur_ho,
            X=cur_X,
            alpha_deg=cur_alpha,
            T_BA=T_BA,
        )
        return {
            "P_SS": res.P_SS,
            "P_SS_raw": res.P_SS_raw,
            "P_SS_max": res.P_SS_max,
            "is_capped": res.is_capped,
            "L_applies": res.L_applies,
            "C_W": res.C_W,
            "warnings": res.warnings,
        }

    def calc_stern_plating_scantling(
        self,
        P_SS: float,
        b: float,
        a: float,
        ReH: float = 235.0,
        Cd: float = 1.5,
        t_corr: float = 1.5,
        t_provided_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艉部板格最小净板厚与毛板厚"""
        if calculate_stern_plating_scantling is None:
            raise RuntimeError("stern_slamming_rules 模块未能成功载入")

        cur_reh = float(kwargs.get("reh", kwargs.get("yield_strength", ReH)))
        res = calculate_stern_plating_scantling(
            P_SS=float(P_SS),
            b=float(b),
            a=float(a),
            R_eH=cur_reh,
            C_d=float(Cd),
            t_corr=float(t_corr),
            t_provided_gross=t_provided_gross,
        )
        return {
            "P_pl": res.P_pl,
            "t_net": res.t_net,
            "t_gross_req": res.t_gross_req,
            "k_a": res.k_a,
            "k_a1": res.k_a1,
            "k_a2": res.k_a2,
            "R_curve": getattr(res, "R_curve", None),
            "ratio": res.ratio,
            "is_compliant": res.is_compliant,
            "notes": res.notes,
        }

    def calc_stern_stiffener_scantling(
        self,
        P_SS: float,
        s: float,
        l_bdg: Optional[float] = None,
        l_shr: Optional[float] = None,
        d_shr: Optional[float] = None,
        h_w: Optional[float] = None,
        t_p: Optional[float] = None,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        profile_type: str = "bulb",
        b_f: float = 0.0,
        t_f: float = 0.0,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        t_corr: float = 1.5,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艉部纵骨尺寸与应力要求，自适应 mm 与 m 单位"""
        if calculate_stern_stiffener_scantling is None:
            raise RuntimeError("stern_slamming_rules 模块未能成功载入")

        cur_s = float(s)
        if cur_s > 10.0:
            cur_s = cur_s / 1000.0

        span_val = kwargs.get("l", kwargs.get("span", 2.4))
        cur_l_bdg = float(l_bdg if l_bdg is not None else span_val)
        if cur_l_bdg > 50.0:
            cur_l_bdg = cur_l_bdg / 1000.0

        cur_l_shr = float(l_shr if l_shr is not None else cur_l_bdg)
        if cur_l_shr > 50.0:
            cur_l_shr = cur_l_shr / 1000.0

        cur_hw = float(h_w if h_w is not None else kwargs.get("hw", 240.0))
        cur_d_shr = float(d_shr if d_shr is not None else kwargs.get("d_shr", cur_hw))
        cur_tp = float(t_p if t_p is not None else kwargs.get("t_plate", 14.0))
        cur_reh = float(kwargs.get("reh", kwargs.get("yield_strength", ReH)))

        n_s_val = float(kwargs.get("n_s", kwargs.get("ns", n_s)))
        f_pl_raw = f_pl if f_pl is not None else kwargs.get("f_pl", kwargs.get("fpl"))
        f_pl_val = float(f_pl_raw) if f_pl_raw is not None else (8.0 * (1.0 + n_s_val / 2.0))
        f_shr_val = float(kwargs.get("f_shr", kwargs.get("fshr", f_shr)))

        cur_p_type = str(kwargs.get("profile_type", kwargs.get("stiff_type", profile_type)))
        cur_bf = kwargs.get("b_f", kwargs.get("bf", b_f if (b_f is not None and b_f > 0) else None))
        cur_tf = kwargs.get("t_f", kwargs.get("tf", t_f if (t_f is not None and t_f > 0) else None))
        cur_phiw = float(kwargs.get("phi_w_deg", kwargs.get("phi_w", phi_w_deg)))
        cur_has_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = calculate_stern_stiffener_scantling(
            P_SS=float(P_SS),
            s=cur_s,
            l_bdg=cur_l_bdg,
            l_shr=cur_l_shr,
            d_shr=cur_d_shr,
            h_w=cur_hw,
            t_p=cur_tp,
            R_eH=cur_reh,
            f_pl=f_pl_val,
            f_shr=f_shr_val,
            n_s=n_s_val,
            t_wa=t_wa,
            Z_pl_act=Z_pl_act,
            profile_type=cur_p_type,
            b_f=cur_bf,
            t_f=cur_tf,
            phi_w_deg=cur_phiw,
            has_tripping_bracket=cur_has_trip
        )
        return {
            "P_st": res.P_st,
            "t_w_req": round(res.t_w_req, 3),
            "Z_pl_bend": round(res.Z_pl_bend, 3),
            "Z_pl_shear_add": round(res.Z_pl_shear_add, 3),
            "Z_pl_req": round(res.Z_pl_req, 3),
            "Z_pl_calc": res.Z_pl_calc,
            "Z_pl_act": res.Z_pl_act,
            "profile_type": res.profile_type,
            "f_pl": f_pl_val,
            "f_shr": f_shr_val,
            "n_s": n_s_val,
            "gamma": res.gamma,
            "beta": res.beta,
            "h_w_eq": res.h_w_eq,
            "b_f_eq": res.b_f_eq,
            "t_f_eq": res.t_f_eq,
            "A_f_eq": res.A_f_eq,
            "phi_w_deg": res.phi_w_deg,
            "t_w_compliant": res.t_w_compliant,
            "Z_compliant": res.Z_compliant,
            "ratio_tw": res.ratio_tw,
            "ratio_Z": res.ratio_Z,
            "notes": res.notes,
        }

    def calc_stern_psm_scantling(
        self,
        P_SS: float,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        b_panel: float = 800.0,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        h_w: Optional[float] = None,
        t_f: Optional[float] = None,
        t_p: Optional[float] = None,
        phi_w_deg: float = 90.0,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艉部主要支撑构件 (PSM: 强肋骨 / 纵桁) 尺寸要求与截面剪切面积"""
        if calculate_stern_psm_scantling is None:
            raise RuntimeError("stern_slamming_rules 模块未能成功载入")

        cur_b_panel = float(b_panel)
        if cur_b_panel <= 10.0:
            cur_b_panel = cur_b_panel * 1000.0

        cur_l1 = float(l_1) / 1000.0 if float(l_1) > 50.0 else float(l_1)
        cur_l2 = float(l_2) / 1000.0 if float(l_2) > 50.0 else float(l_2)
        cur_lbdg = float(l_bdg) / 1000.0 if float(l_bdg) > 50.0 else float(l_bdg)
        cur_lshr = float(l_shr) / 1000.0 if float(l_shr) > 50.0 else float(l_shr)

        cur_hw = kwargs.get("hw", h_w)
        cur_tf = kwargs.get("tf", t_f)
        cur_tp = kwargs.get("tp", t_p)
        cur_bf = kwargs.get("bf", kwargs.get("b_f", None))
        cur_bp = kwargs.get("bp", kwargs.get("b_p", None))
        cur_phiw = float(kwargs.get("phi_w", phi_w_deg))

        res = calculate_stern_psm_scantling(
            P_SS=float(P_SS),
            l_1=cur_l1,
            l_2=cur_l2,
            l_bdg=cur_lbdg,
            l_shr=cur_lshr,
            b_panel=cur_b_panel,
            f_bdg=float(f_bdg),
            f_shr=float(f_shr),
            R_eH=float(ReH),
            t_w_act=t_w_act,
            A_shr_off=A_shr_off,
            Z_off=Z_off,
            h_w=float(cur_hw) if cur_hw is not None else None,
            t_f=float(cur_tf) if cur_tf is not None else None,
            t_p=float(cur_tp) if cur_tp is not None else None,
            b_f=float(cur_bf) if cur_bf is not None else None,
            b_p=float(cur_bp) if cur_bp is not None else None,
            phi_w_deg=cur_phiw,
        )

        tw_req = getattr(res, "t_w_min", getattr(res, "t_w_req", 0.0))
        ashr_comp = (res.A_shr_off >= res.A_shr_req) if (res.A_shr_off is not None and res.A_shr_req is not None) else None
        return {
            "P_SS": res.P_SS,
            "P_PSM": res.P_PSM,
            "l_1": cur_l1,
            "l_2": cur_l2,
            "S": res.S,
            "l_bdg": res.l_bdg,
            "l_shr": res.l_shr,
            "b_panel": res.b_panel,
            "f_bdg": res.f_bdg,
            "f_shr": res.f_shr,
            "R_eH": res.R_eH,
            "tau_eH": res.tau_eH,
            "t_w_req": round(tw_req, 3),
            "t_w_min": round(tw_req, 3),
            "A_shr_req": round(res.A_shr_req, 3),
            "Z_req": round(res.Z_req, 3),
            "Z_off": res.Z_off,
            "A_shr_off": res.A_shr_off,
            "A_shr_0": res.A_shr_0,
            "h_w": res.h_w,
            "t_f": res.t_f,
            "t_p": res.t_p,
            "b_f": getattr(res, "b_f", None),
            "b_p": getattr(res, "b_p", None),
            "Z_off_calc": getattr(res, "Z_off_calc", None),
            "z_NA": getattr(res, "z_NA", None),
            "Iy_cm4": getattr(res, "Iy_cm4", None),
            "phi_w_deg": res.phi_w_deg,
            "t_w_act": res.t_w_act,
            "sigma_act": res.sigma_act,
            "sigma_perm": res.sigma_perm,
            "tau_act": res.tau_act,
            "tau_perm": res.tau_perm,
            "t_w_compliant": getattr(res, "tw_compliant", getattr(res, "t_w_compliant", None)),
            "tw_compliant": getattr(res, "tw_compliant", getattr(res, "t_w_compliant", None)),
            "A_shr_compliant": ashr_comp,
            "Ashr_compliant": ashr_comp,
            "Z_compliant": getattr(res, "stress_compliant", getattr(res, "Z_compliant", None)),
            "stress_compliant": getattr(res, "stress_compliant", getattr(res, "Z_compliant", None)),
            "notes": res.notes,
            "warnings": getattr(res, "notes", getattr(res, "warnings", "")),
        }

    def calc_bow_impact_pressure(
        self,
        ho: float = 0.0,
        alpha: float = 35.0,
        beta: float = 35.0,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_sc: Optional[float] = None,
        T_lc: Optional[float] = None,
        V: Optional[float] = None,
        GM: Optional[float] = None,
        kr: Optional[float] = None,
        fr: Optional[float] = None,
        fp_type: str = "extreme",  # "extreme", "ballast", "fatigue"
        fbk: float = 1.0,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算艏部冲击压力 P_FB (kN/m²)
        :param ho: 垂向距离 (m)
        :param alpha: 外飘角 (deg)
        :param beta: 水线夹角 (deg)
        :param fp_type: "extreme" (极值), "ballast" (压载水), "fatigue" (疲劳)
        """
        cur_L = self.L if L is None else float(L)
        cur_B = self.B if B is None else float(B)
        cur_T_sc = self.T_sc if T_sc is None else float(T_sc)
        cur_T_lc = self.T_lc if T_lc is None else float(T_lc)
        cur_V = self.V if V is None else float(V)

        # 解析 fr 航区系数 (支持纯数字或 'R0: 1.0 (No reduction)' 等字符串)
        fr_raw = kwargs.get("fr_notation", fr)
        if fr_raw is not None:
            if isinstance(fr_raw, str):
                import re
                m = re.search(r"([0-9]+\.?[0-9]*)", fr_raw)
                cur_fr = float(m.group(1)) if m else self.fR
            else:
                cur_fr = float(fr_raw)
        else:
            cur_fr = self.fR

        # 解析 fbk 舭龙骨配置 (支持 1.0 / 1.2 或 '设有舭龙骨 (fBK = 1.0)' 字符串)
        fbk_raw = kwargs.get("f_BK", kwargs.get("fbk_type", fbk))
        if isinstance(fbk_raw, str):
            cur_fbk = 1.0 if ("设有" in fbk_raw or "1.0" in fbk_raw) else 1.2
        else:
            cur_fbk = float(fbk_raw) if fbk_raw is not None else 1.0

        # 解析 GM 及估算模式
        gm_mode = str(kwargs.get("gm_mode", ""))
        if GM is not None and not (isinstance(GM, float) and math.isnan(GM)) and float(GM) > 0:
            cur_GM = float(GM)
        elif "0.12" in gm_mode or "油船" in gm_mode:
            cur_GM = 0.12 * cur_B
        elif "0.05" in gm_mode:
            cur_GM = 0.05 * cur_B
        elif "0.11" in gm_mode:
            cur_GM = 0.11 * cur_B
        else:
            cur_GM = 0.07 * cur_B

        # 解析 kr 及估算模式
        kr_mode = str(kwargs.get("kr_mode", ""))
        if kr is not None and not (isinstance(kr, float) and math.isnan(kr)) and float(kr) > 0:
            cur_kr = float(kr)
        elif "0.35" in kr_mode or "压载" in kr_mode:
            cur_kr = 0.35 * cur_B
        else:
            cur_kr = 0.39 * cur_B

        cur_ho = float(kwargs.get("h_o", kwargs.get("z", ho)))
        cur_alpha = float(kwargs.get("alpha_deg", alpha))
        cur_beta = float(kwargs.get("beta_deg", beta))

        fT = max(0.5, min(1.0, cur_T_lc / cur_T_sc))

        # 解析 fp 评估系数 (载荷概率系数 fps 或 疲劳工况)
        # 支持三种输入模式：
        # 1. 规范工况文本: "极值海况 (fps = 1.0)", "压载水更换工况 (fps = 0.8)", "疲劳评估", "extreme", "ballast", "fatigue"
        # 2. 直接数值输入: 0.8, 1.0, 0.72 等 (有效物理区间 0 < fps <= 1.0)
        # 3. 折减公式文本: "0.8*fr", "0.8·fr", "fps = fr" 等
        fp_raw = kwargs.get("f_ps", kwargs.get("fps", kwargs.get("fp", kwargs.get("fp_type", fp_type))))
        fp = None
        fp_roll = None
        fp_pitch = None
        fp_desc = ""

        # 检查是否为疲劳工况 (疲劳按规范处方公式计算，文字驱动)
        if isinstance(fp_raw, str) and ("fatigue" in fp_raw.lower() or "疲劳" in fp_raw):
            f_R = 0.76  # 规范 Ch.4 Sec.4 [4.3] 规定处方载荷计算中操作系数固定为 0.76
            # 横摇角计算系数 (Ch.4 Sec.3 [2.1.1]):
            fp_roll = f_R * (0.23 - 4.0 * fT * cur_B * 1e-4)
            # 纵摇角计算系数 (Ch.4 Sec.3 [2.1.2]):
            fp_pitch = f_R * ((0.27 - 0.02 * fT) - (13.0 - 5.0 * fT) * cur_L * 1e-5)
            fp = fp_roll
            fp_desc = f"疲劳评估 (f_R=0.76, fp_roll={fp_roll:.4f}, fp_pitch={fp_pitch:.4f})"
        else:
            # 1. 尝试直接纯数值解析 (float / int 或可解析为浮点数的字符串)
            is_numeric = False
            num_val = None
            if isinstance(fp_raw, (int, float)):
                is_numeric = True
                num_val = float(fp_raw)
            elif isinstance(fp_raw, str):
                import re
                m_num = re.match(r"^\s*([0-9]+(?:\.[0-9]*)?)\s*$", fp_raw)
                if m_num:
                    is_numeric = True
                    num_val = float(m_num.group(1))

            if is_numeric and num_val is not None:
                if 0.0 < num_val <= 1.0:
                    fp = num_val
                    fp_desc = f"直接数值指定 (fps = {fp:.3f})"
                elif num_val <= 0.0:
                    fp = 0.001
                    fp_desc = f"数值越下限截断 (fps = {fp:.3f})"
                else:  # > 1.0
                    fp = 1.0
                    fp_desc = f"数值越上限截断 (fps = {fp:.3f})"
                fp_roll = fp
                fp_pitch = fp
            else:
                fp_str = str(fp_raw).lower()
                # 2. 检查含 fr 的公式字符串，例如 "0.8*fr", "0.8·fr", "fr"
                if "fr" in fp_str:
                    import re
                    m_factor = re.search(r"([0-9]+\.?[0-9]*)\s*[\*·x×]?\s*fr", fp_str)
                    if m_factor:
                        factor = float(m_factor.group(1))
                        fp = max(0.001, min(1.0, factor * cur_fr))
                        fp_desc = f"航区折扣公式 (fps = {factor}·fr = {fp:.3f})"
                    elif "fps = fr" in fp_str or fp_str.strip() == "fr":
                        fp = max(0.001, min(1.0, cur_fr))
                        fp_desc = f"航区折扣极值 (fps = fr = {fp:.3f})"
                    elif "0.8" in fp_str or "压载" in fp_str or "ballast" in fp_str:
                        fp = max(0.001, min(1.0, 0.8 * cur_fr))
                        fp_desc = f"限制航区压载 (fps = 0.8·fr = {fp:.3f})"
                    else:
                        fp = max(0.001, min(1.0, cur_fr))
                        fp_desc = f"航区限制极值 (fps = fr = {fp:.3f})"
                    fp_roll = fp
                    fp_pitch = fp
                # 3. 关键字匹配
                elif "ballast" in fp_str or "压载" in fp_str:
                    if "限制" in fp_str or "restricted" in fp_str:
                        fp = max(0.001, min(1.0, 0.8 * cur_fr))
                        fp_desc = f"限制航区压载 (fps = 0.8·fr = {fp:.3f})"
                    else:
                        fp = 0.8
                        fp_desc = "无限航区压载 (fps = 0.8)"
                    fp_roll = fp
                    fp_pitch = fp
                elif "extreme" in fp_str or "极值" in fp_str or "1.0" in fp_str:
                    if "限制" in fp_str or "restricted" in fp_str:
                        fp = max(0.001, min(1.0, cur_fr))
                        fp_desc = f"限制航区极值 (fps = fr = {fp:.3f})"
                    else:
                        fp = 1.0
                        fp_desc = "无限航区极值 (fps = 1.0)"
                    fp_roll = fp
                    fp_pitch = fp
                else:
                    # 默认回退 1.0
                    fp = 1.0
                    fp_desc = f"默认工况 (fps = {fp:.3f})"
                    fp_roll = fp
                    fp_pitch = fp

        gm_min = 0.05 * cur_B
        if cur_GM < gm_min:
            cur_GM = gm_min

        # C_W 波浪系数
        if cur_L < 90.0:
            Cw = 0.0856 * cur_L
        elif 90.0 <= cur_L <= 300.0:
            Cw = 10.75 - math.pow((300.0 - cur_L) / 100.0, 1.5)
        elif 300.0 < cur_L <= 350.0:
            Cw = 10.75
        elif 350.0 < cur_L <= 500.0:
            Cw = 10.75 - math.pow((cur_L - 350.0) / 150.0, 1.5)
        else:
            Cw = 10.75 - math.pow((500.0 - 350.0) / 150.0, 1.5)

        C_raw = 0.18 * (cur_fr * Cw - 0.5 * cur_ho)
        C = max(0.0, min(1.0, C_raw))

        g = 9.81
        T_theta = (2.3 * math.pi * cur_kr) / math.sqrt(g * cur_GM)
        theta_raw = (9000.0 * (1.4 - 0.035 * T_theta) * fp_roll * cur_fbk) / ((1.15 * cur_B + 55.0) * math.pi)
        theta = max(0.0, theta_raw)
        theta_r = theta * math.pi / 180.0

        lambda_phi = 0.6 * (1.0 + fT) * cur_L
        T_phi = math.sqrt((2.0 * math.pi * lambda_phi) / g)
        phi_term = 1.0 + math.pow(2.57 / math.sqrt(g * cur_L), 1.2)
        phi_raw = 920.0 * fp_pitch * math.pow(cur_L, -0.84) * phi_term
        phi_limit = 20.0 * cur_fr
        phi = min(phi_limit, phi_raw)
        phi_r = phi * math.pi / 180.0

        beta_r = cur_beta * math.pi / 180.0
        gamma = 0.4 * (theta_r * math.cos(beta_r) + phi_r * math.sin(beta_r)) * 180.0 / math.pi
        alpha_eff_deg = cur_alpha + gamma

        if alpha_eff_deg >= 89.9:
            Cf = 10.0
        elif alpha_eff_deg <= -89.9:
            Cf = 0.0
        else:
            Cf_raw = 1.5 * math.tan(alpha_eff_deg * math.pi / 180.0)
            Cf = max(0.0, min(10.0, Cf_raw))

        Vterm = math.pow(0.4 * cur_V * math.sin(beta_r) + 0.6 * math.sqrt(cur_L), 2.0)
        P_FB = C * (2.2 + Cf) * Vterm

        return {
            "P_FB": round(P_FB, 2),
            "Cw": round(Cw, 3),
            "C": round(C, 3),
            "C_raw": round(C_raw, 3),
            "Cf": round(Cf, 3),
            "gamma": round(gamma, 2),
            "theta": round(theta, 2),
            "phi": round(phi, 2),
            "T_theta": round(T_theta, 2),
            "T_phi": round(T_phi, 2),
            "Vterm": round(Vterm, 2),
            "alpha_eff_deg": round(alpha_eff_deg, 2),
            "alpha_eff": round(alpha_eff_deg, 2),
            "GM": round(cur_GM, 2),
            "kr": round(cur_kr, 2),
            "fr": round(cur_fr, 2),
            "fbk": round(cur_fbk, 2),
            "fp": round(fp, 3),
            "fp_desc": fp_desc,
        }

    def calc_bow_plating_scantling(
        self,
        P_FB: float,
        b: float,
        a: float,
        member_type: str = "side_shell",
        curvature_type: str = "flat",
        R_curve: Optional[float] = None,
        ReH: float = 235.0,
        Cd: float = 1.5,
        t_corr: float = 1.5,
        t_provided_gross: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艏部板格最小净厚度与毛厚度"""
        if calc_bow_plating_scantling_rule is None:
            raise RuntimeError("special_scantling_rules 模块未能成功载入")

        m_str = str(kwargs.get("member_type", member_type)).lower()
        eff_member_type = "bulwark" if ("舷墙" in m_str or "bulwark" in m_str) else "side_shell"

        c_str = str(kwargs.get("curvature_type", curvature_type)).lower()
        eff_curvature_type = "curved" if ("曲" in c_str or "curv" in c_str) else "flat"

        cur_reh = float(kwargs.get("reh", kwargs.get("yield_strength", ReH)))
        cur_R = R_curve if R_curve is not None else kwargs.get("R", kwargs.get("plat_r"))

        cur_t_act = t_provided_gross if t_provided_gross is not None else kwargs.get("t_act", kwargs.get("plat_tact"))

        res = calc_bow_plating_scantling_rule(
            member_type=eff_member_type,
            P_FB=float(P_FB),
            b=float(b),
            a=float(a),
            curvature_type=eff_curvature_type,
            R=cur_R,
            C_d=float(Cd),
            R_eH=cur_reh,
            t_corr=float(t_corr),
            t_provided_gross=cur_t_act,
        )
        return {
            "P_pl": res.P_pl,
            "t_net": res.t_net,
            "t_gross_req": res.t_gross_req,
            "k_a": res.k_a,
            "k_a1": res.k_a1,
            "k_a2": res.k_a2,
            "R_curve": getattr(res, "R_curve", None),
            "ratio": res.ratio,
            "is_compliant": res.is_compliant,
            "notes": res.notes,
        }

    def calc_bow_stiffener_scantling(
        self,
        P_FB: float,
        s: float,
        l_bdg: Optional[float] = None,
        l_shr: Optional[float] = None,
        d_shr: Optional[float] = None,
        h_w: Optional[float] = None,
        t_p: Optional[float] = None,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_corr: float = 1.5,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        is_bulwark_stiffener: bool = False,
        profile_type: str = "bulb",
        b_f: float = 0.0,
        t_f: float = 0.0,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艏部冲击纵骨尺寸与应力要求，自适应 mm 与 m 单位"""
        cur_s = float(s)
        if cur_s > 10.0:
            cur_s = cur_s / 1000.0

        span_val = kwargs.get("l", kwargs.get("span", 2.4))
        cur_l_bdg = float(l_bdg if l_bdg is not None else span_val)
        if cur_l_bdg > 50.0:
            cur_l_bdg = cur_l_bdg / 1000.0

        cur_l_shr = float(l_shr if l_shr is not None else cur_l_bdg)
        if cur_l_shr > 50.0:
            cur_l_shr = cur_l_shr / 1000.0

        cur_hw = float(h_w if h_w is not None else kwargs.get("hw", 240.0))
        cur_d_shr = float(d_shr if d_shr is not None else kwargs.get("d_shr", cur_hw))
        cur_tp = float(t_p if t_p is not None else kwargs.get("t_plate", 14.0))
        cur_reh = float(kwargs.get("reh", kwargs.get("yield_strength", ReH)))
        cur_twa = t_wa if t_wa is not None else kwargs.get("t_w_act", kwargs.get("stiff_twa"))
        cur_zact = Z_pl_act if Z_pl_act is not None else kwargs.get("Z_act", kwargs.get("zact", kwargs.get("stiff_zact")))

        stay_val = is_bulwark_stiffener
        if isinstance(stay_val, str):
            stay_val = stay_val.strip().lower() in ("true", "1", "yes", "stay", "撑板", "舷墙撑板")
        elif isinstance(stay_val, (int, float)):
            stay_val = bool(stay_val)
        is_stay = bool(stay_val) or ("stay" in str(kwargs.get("stiff_type", "")).lower()) or ("撑板" in str(kwargs.get("stiff_type", "")))
        if is_stay and calculate_bulwark_stay_scantling is not None:
            res_stay = calculate_bulwark_stay_scantling(
                P_FB=float(P_FB),
                s=cur_s,
                l_st=cur_l_bdg,
                R_eH=cur_reh,
                Z_act=cur_zact,
            )
            return {
                "is_stay": True,
                "P_st": res_stay.P_st,
                "Z_stay_req": round(res_stay.Z_stay_req, 3),
                "Z_pl_req": round(res_stay.Z_stay_req, 3),
                "Z_compliant": res_stay.Z_compliant,
                "ratio_Z": round(res_stay.ratio_Z, 3) if getattr(res_stay, "ratio_Z", None) is not None else None,
                "notes": res_stay.notes,
            }

        if calc_bow_stiffener_scantling_rule is None:
            raise RuntimeError("special_scantling_rules 模块未能成功载入")

        n_s_val = float(kwargs.get("n_s", kwargs.get("ns", n_s)))
        f_pl_raw = f_pl if f_pl is not None else kwargs.get("f_pl", kwargs.get("fpl"))
        f_pl_val = float(f_pl_raw) if f_pl_raw is not None else (8.0 * (1.0 + n_s_val / 2.0))
        f_shr_val = float(kwargs.get("f_shr", kwargs.get("fshr", f_shr)))

        cur_p_type = str(kwargs.get("profile_type", kwargs.get("stiff_type", profile_type)))
        cur_bf = kwargs.get("b_f", kwargs.get("bf", b_f if (b_f is not None and b_f > 0) else None))
        cur_tf = kwargs.get("t_f", kwargs.get("tf", t_f if (t_f is not None and t_f > 0) else None))
        cur_phiw = float(kwargs.get("phi_w_deg", kwargs.get("phi_w", phi_w_deg)))
        cur_has_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = calc_bow_stiffener_scantling_rule(
            P_FB=float(P_FB),
            s=cur_s,
            l_bdg=cur_l_bdg,
            l_shr=cur_l_shr,
            d_shr=cur_d_shr,
            h_w=cur_hw,
            t_p=cur_tp,
            R_eH=cur_reh,
            f_pl=f_pl_val,
            f_shr=f_shr_val,
            n_s=n_s_val,
            t_wa=cur_twa,
            Z_pl_act=cur_zact,
            is_bulwark_stiffener=False,
            profile_type=cur_p_type,
            b_f=cur_bf,
            t_f=cur_tf,
            phi_w_deg=cur_phiw,
            has_tripping_bracket=cur_has_trip
        )
        return {
            "is_stay": False,
            "t_w_req": round(res.t_w_req, 3),
            "Z_pl_req": round(res.Z_pl_req, 3),
            "Z_pl_calc": res.Z_pl_calc,
            "Z_pl_act": res.Z_act,
            "profile_type": res.profile_type,
            "f_pl": f_pl_val,
            "f_shr": f_shr_val,
            "n_s": n_s_val,
            "gamma": res.gamma,
            "beta": res.beta,
            "h_w_eq": res.h_w_eq,
            "b_f_eq": res.b_f_eq,
            "t_f_eq": res.t_f_eq,
            "A_f_eq": getattr(res, "A_f_eq", None),
            "phi_w_deg": getattr(res, "phi_w_deg", 90.0),
            "t_w_compliant": res.t_w_compliant,
            "Z_compliant": res.Z_compliant,
            "ratio_tw": res.ratio_tw,
            "ratio_Z": res.ratio_Z,
            "notes": res.notes,
        }

    def calc_bow_psm_scantling(
        self,
        P_FB: float,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        b_panel: float = 800.0,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        h_w: Optional[float] = None,
        t_f: Optional[float] = None,
        t_p: Optional[float] = None,
        phi_w_deg: float = 90.0,
        h: Optional[float] = None,
        h_p: Optional[float] = None,
        phi_s_deg: Optional[float] = None,
        S_b: Optional[float] = None,
        a_panel: Optional[float] = None,
        A_ns_x: Optional[float] = None,
        A_ns_y: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """计算艏部主要支撑构件 (PSM: 强肋骨 / 纵桁) 尺寸要求"""
        if calc_bow_psm_scantling_rule is None:
            raise RuntimeError("special_scantling_rules 模块未能成功载入")

        cur_b_panel = float(b_panel)
        if cur_b_panel <= 10.0:
            cur_b_panel = cur_b_panel * 1000.0

        cur_l1 = float(l_1) / 1000.0 if float(l_1) > 50.0 else float(l_1)
        cur_l2 = float(l_2) / 1000.0 if float(l_2) > 50.0 else float(l_2)
        cur_lbdg = float(l_bdg) / 1000.0 if float(l_bdg) > 50.0 else float(l_bdg)
        cur_lshr = float(l_shr) / 1000.0 if float(l_shr) > 50.0 else float(l_shr)

        cur_bf = kwargs.get("bf", kwargs.get("b_f", None))
        cur_bp = kwargs.get("bp", kwargs.get("b_p", None))

        res = calc_bow_psm_scantling_rule(
            P_FB=float(P_FB),
            l_1=cur_l1,
            l_2=cur_l2,
            l_bdg=cur_lbdg,
            l_shr=cur_lshr,
            b_panel=cur_b_panel,
            f_bdg=float(f_bdg),
            f_shr=float(f_shr),
            R_eH=float(ReH),
            t_w_act=t_w_act,
            A_shr_off=A_shr_off,
            Z_off=Z_off,
            h_w=h_w,
            t_f=t_f,
            t_p=t_p,
            b_f=float(cur_bf) if cur_bf is not None else None,
            b_p=float(cur_bp) if cur_bp is not None else None,
            phi_w_deg=float(phi_w_deg),
        )

        tw_req = getattr(res, "t_w_min", getattr(res, "t_w_req", 0.0))

        # 腹板局部板格屈曲应力计算 (Sec.3.3.4)
        sig_x, sig_y, fp_buckle = None, None, None
        h_buckle = float(h if h is not None else kwargs.get("h", h_w if h_w is not None and float(h_w) > 0 else 800.0))
        hp_buckle = float(h_p if h_p is not None else kwargs.get("h_p", kwargs.get("hp", 0.0)))
        phis_deg = float(phi_s_deg if phi_s_deg is not None else kwargs.get("phi_s_deg", kwargs.get("phis", 45.0)))
        phiw_deg = float(phi_w_deg if phi_w_deg is not None else kwargs.get("phiw", 90.0))
        sb_val = float(S_b if S_b is not None else kwargs.get("S_b", kwargs.get("sb", 0.6)))
        apan_val = float(a_panel if a_panel is not None else kwargs.get("a_panel", kwargs.get("pan_a", 1200.0)))
        bpan_val = cur_b_panel
        ansx_val = float(A_ns_x if A_ns_x is not None else kwargs.get("A_ns_x", kwargs.get("ans_x", 0.0)))
        ansy_val = float(A_ns_y if A_ns_y is not None else kwargs.get("A_ns_y", kwargs.get("ans_y", 0.0)))

        if calculate_psm_local_buckling_stress is not None and h_buckle > 0:
            try:
                t_for_buckle = float(t_w_act) if (t_w_act is not None and float(t_w_act) > 0) else tw_req
                sig_x, sig_y, fp_buckle = calculate_psm_local_buckling_stress(
                    P_PSM=res.P_PSM,
                    S_b=sb_val,
                    h=h_buckle,
                    h_p=hp_buckle,
                    phi_s_deg=phis_deg,
                    phi_w_deg=phiw_deg,
                    t_web=t_for_buckle,
                    a_panel=apan_val,
                    b_panel=bpan_val,
                    A_ns_x=ansx_val,
                    A_ns_y=ansy_val,
                )
            except Exception:
                sig_x, sig_y, fp_buckle = None, None, None

        ashr_comp = (res.A_shr_off >= res.A_shr_req) if (res.A_shr_off is not None and res.A_shr_req is not None) else None
        return {
            "P_FB": res.P_FB,
            "P_PSM": res.P_PSM,
            "l_1": cur_l1,
            "l_2": cur_l2,
            "S": res.S,
            "l_bdg": res.l_bdg,
            "l_shr": res.l_shr,
            "b_panel": res.b_panel,
            "f_bdg": res.f_bdg,
            "f_shr": res.f_shr,
            "R_eH": res.R_eH,
            "tau_eH": res.tau_eH,
            "t_w_req": round(tw_req, 3),
            "t_w_min": round(tw_req, 3),
            "A_shr_req": round(res.A_shr_req, 3),
            "Z_req": round(res.Z_req, 3),
            "Z_off": res.Z_off,
            "A_shr_off": res.A_shr_off,
            "A_shr_0": res.A_shr_0,
            "h_w": res.h_w,
            "t_f": res.t_f,
            "t_p": res.t_p,
            "b_f": getattr(res, "b_f", None),
            "b_p": getattr(res, "b_p", None),
            "Z_off_calc": getattr(res, "Z_off_calc", None),
            "z_NA": getattr(res, "z_NA", None),
            "Iy_cm4": getattr(res, "Iy_cm4", None),
            "phi_w_deg": phiw_deg,
            "t_w_act": res.t_w_act,
            "sigma_act": res.sigma_act,
            "sigma_perm": res.sigma_perm,
            "tau_act": res.tau_act,
            "tau_perm": res.tau_perm,
            "buckling_stress_x": sig_x,
            "buckling_stress_y": sig_y,
            "fp_buckling": fp_buckle,
            "h_buckling": h_buckle,
            "hp_buckling": hp_buckle,
            "phi_s_deg": phis_deg,
            "S_b": sb_val,
            "a_panel": apan_val,
            "A_ns_x": ansx_val,
            "A_ns_y": ansy_val,
            "t_w_compliant": res.tw_compliant,
            "tw_compliant": res.tw_compliant,
            "A_shr_compliant": ashr_comp,
            "Ashr_compliant": ashr_comp,
            "Z_compliant": res.stress_compliant,
            "stress_compliant": res.stress_compliant,
            "notes": res.notes,
            "warnings": res.notes,
        }

    def calc_bottom_slamming_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        D: Optional[float] = None,
        T_F: Optional[float] = None,
        x: Optional[float] = None,
        B_B: Optional[float] = None,
        Cb: Optional[float] = None,
        b: float = 800.0,
        a: float = 2500.0,
        ReH: float = 235.0,
        t_corr: float = 1.5,
        condition: str = "normal_ballast",
        has_ballast_reduction: bool = False,
        h_ballast: float = 0.0,
        **kwargs
    ) -> Dict[str, Any]:
        """底部砰击压力与外底板格厚度一体化白盒校核"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_D = float(D if D is not None else self.D)
        cur_TF = float(T_F if T_F is not None else (kwargs.get("T_bal") or 4.8))
        cur_x = float(x if x is not None else 0.1 * cur_L)
        cur_Cb = float(Cb if Cb is not None else self.Cb)
        b_b_applied = float(B_B) if B_B is not None and float(B_B) > 0 else round(0.35 * cur_B, 2)

        press_res = self.calc_bottom_slamming_pressure(
            L=cur_L, Cb=cur_Cb, T_F=cur_TF, B_B=b_b_applied, x=cur_x,
            condition=condition, has_ballast_reduction=bool(has_ballast_reduction), h_ballast=float(h_ballast)
        )
        p_sl = press_res.get("P_SL", 0.0)
        plate_res = self.calc_bottom_plating_scantling(
            P_SL=p_sl, b=float(b), a=float(a), ReH=float(ReH), t_corr=float(t_corr)
        )
        return {
            "module": "底部砰击压力与外底板校核 (DNV Pt.3 Ch.4 Sec.5 [2.1])",
            "inputs": {
                "L": cur_L, "B": cur_B, "D": cur_D, "T_F": cur_TF, "x": cur_x, "B_B": b_b_applied, "Cb": cur_Cb,
                "b": b, "a": a, "ReH": ReH, "condition": condition,
                "has_ballast_reduction": has_ballast_reduction, "h_ballast": h_ballast
            },
            "intermediate_parameters": {
                "in_slamming_region": "是" if press_res.get("in_slamming_region") else "否",
                "x1_limit_m": round(press_res.get("x_1", 0.0), 2),
                "x_aft_limit_m": round(press_res.get("x_aft_limit", 0.0), 2),
                "c_1": round(press_res.get("c_1", 0.0), 4),
                "c_2": round(press_res.get("c_2", 0.0), 4),
                "P_SL_raw_kPa": round(press_res.get("P_SL_raw", 0.0), 2),
                "warnings": press_res.get("warnings", "")
            },
            "pressure_results": {
                "P_SL_kPa": round(p_sl, 2),
                "design_condition": condition
            },
            "plating_results": {
                "t_net_mm": round(plate_res.get("t_net", 0.0), 3),
                "t_gross_req_mm": round(plate_res.get("t_gross_req", 0.0), 3),
                "status": "合格" if plate_res.get("is_compliant", True) else "需复核"
            },
            "dnv_formulas": {
                "P_SL": "P_SL = c_1 * c_2 * (0.11 * (0.85 * C_w) - 0.15 * T_F) / (0.15 * T_F) * (1.0 - x / x_1) [Pt.3 Ch.4 Sec.5 [2.1]]",
                "t_net": "t_net = 0.0158 * alpha_p * b * sqrt(P_SL / (C_d * R_eH)) [Pt.3 Ch.6 Sec.3]"
            }
        }

    def calc_bottom_stiffener_integrated(
        self,
        P_SL: float,
        s: float = 800.0,
        l_bdg: float = 2400.0,
        l_shr: Optional[float] = None,
        hw: float = 240.0,
        d_shr: Optional[float] = None,
        t_p: float = 14.0,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        profile_type: str = "bulb",
        b_f: Optional[float] = None,
        t_f: Optional[float] = None,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """底部纵骨尺寸校核"""
        cur_hw = float(kwargs.get("h_w", hw))
        cur_p_type = kwargs.get("profile_type", profile_type)
        cur_bf = kwargs.get("b_f", b_f)
        cur_tf = kwargs.get("t_f", t_f)
        cur_phi = float(kwargs.get("phi_w_deg", phi_w_deg))
        cur_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = self.calc_bottom_stiffener_scantling(
            P_SL=float(P_SL), s=float(s), l_bdg=float(l_bdg), l_shr=l_shr,
            h_w=cur_hw, d_shr=d_shr, t_p=float(t_p), ReH=float(ReH),
            f_pl=f_pl, f_shr=float(f_shr), n_s=float(n_s),
            t_wa=t_wa, Z_pl_act=Z_pl_act,
            profile_type=cur_p_type, b_f=cur_bf, t_f=cur_tf,
            phi_w_deg=cur_phi, has_tripping_bracket=cur_trip
        )
        return {
            "module": "底部纵骨尺寸校核",
            "P_SL_applied_kPa": P_SL,
            "profile_type": res.get("profile_type"),
            "phi_w_deg": res.get("phi_w_deg"),
            "t_w_req_mm": res.get("t_w_req"),
            "Z_pl_req_cm3": res.get("Z_pl_req"),
            "Z_pl_calc_cm3": res.get("Z_pl_calc"),
            "Z_pl_act_cm3": res.get("Z_pl_act"),
            "t_w_compliant": "合格" if res.get("t_w_compliant") else "不合格",
            "Z_compliant": "合格" if res.get("Z_compliant") else "不合格",
            "notes": res.get("notes")
        }

    def calc_bottom_psm_integrated(
        self,
        P_SL: float,
        L: Optional[float] = None,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        s_w: float = 800.0,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """底部主要支撑构件 (PSM / 实肋板 / 纵桁) 尺寸校核"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_bottom_psm_scantling(
            P_SL=float(P_SL), L=cur_L, l_1=float(l_1), l_2=float(l_2),
            l_bdg=float(l_bdg), l_shr=float(l_shr), s_w=float(s_w),
            f_bdg=float(f_bdg), f_shr=float(f_shr), ReH=float(ReH),
            t_w_act=t_w_act, A_shr_off=A_shr_off, Z_off=Z_off,
            **kwargs
        )
        return {
            "module": "底部主要支撑构件 (PSM) 校核",
            "P_SL_applied_kPa": P_SL,
            "t_w_req_mm": res.get("t_w_req"),
            "A_shr_req_cm2": res.get("A_shr_req"),
            "Z_req_cm3": res.get("Z_req"),
            "status": "合格" if res.get("t_w_compliant", True) else "需复核"
        }

    def calc_stern_slamming_integrated(
        self,
        L: Optional[float] = None,
        X: Optional[float] = None,
        Cb: Optional[float] = None,
        h_o: float = 0.0,
        alpha_deg: float = 30.0,
        b: float = 800.0,
        a: float = 2500.0,
        ReH: float = 235.0,
        t_corr: float = 1.5,
        T_BA: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """艉部砰击压力与外板厚度一体化白盒校核"""
        cur_L = float(L if L is not None else self.L)
        cur_X = float(X if X is not None else 10.0)
        cur_Cb = float(Cb if Cb is not None else self.Cb)

        press_res = self.calc_stern_slamming_pressure(
            L=cur_L, Cb=cur_Cb, h_o=float(h_o), X=cur_X, alpha_deg=float(alpha_deg), T_BA=T_BA
        )
        p_ss = press_res.get("P_SS", 0.0)
        plate_res = self.calc_stern_plating_scantling(
            P_SS=p_ss, b=float(b), a=float(a), ReH=float(ReH), t_corr=float(t_corr)
        )
        return {
            "module": "艉部砰击压力与外板校核 (DNV Pt.3 Ch.4 Sec.5 [2.2])",
            "inputs": {"L": cur_L, "X": cur_X, "Cb": cur_Cb, "h_o": h_o, "alpha_deg": alpha_deg, "b": b, "a": a, "ReH": ReH, "T_BA": T_BA},
            "intermediate_parameters": {
                "C_W": round(press_res.get("C_W", 0.0), 3),
                "P_SS_raw_kPa": round(press_res.get("P_SS_raw", 0.0), 2),
                "P_SS_max_limit_kPa": round(press_res.get("P_SS_max", 0.0), 2),
                "is_capped": "是" if press_res.get("is_capped") else "否",
                "warnings": press_res.get("warnings", "")
            },
            "pressure_results": {
                "P_SS_kPa": round(p_ss, 2),
                "is_capped": "是" if press_res.get("is_capped") else "否"
            },
            "plating_results": {
                "t_net_mm": round(plate_res.get("t_net", 0.0), 3),
                "t_gross_req_mm": round(plate_res.get("t_gross_req", 0.0), 3),
                "status": "合格" if plate_res.get("is_compliant", True) else "需复核"
            },
            "dnv_formulas": {
                "P_SS": "P_SS = c_s * (1.3 * C_w - h_o) * (1.0 - X / (0.1 * L)) [Pt.3 Ch.4 Sec.5 [2.2]]",
                "t_net": "t_net = 0.0158 * alpha_p * b * sqrt(P_SS / (C_d * R_eH)) [Pt.3 Ch.6 Sec.3]"
            }
        }

    def calc_stern_stiffener_integrated(
        self,
        P_SS: float,
        s: float = 800.0,
        l_bdg: float = 2400.0,
        l_shr: Optional[float] = None,
        hw: float = 240.0,
        d_shr: Optional[float] = None,
        t_p: float = 14.0,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        profile_type: str = "bulb",
        b_f: Optional[float] = None,
        t_f: Optional[float] = None,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """艉部纵骨/骨材尺寸校核"""
        cur_hw = float(kwargs.get("h_w", hw))
        cur_p_type = kwargs.get("profile_type", profile_type)
        cur_bf = kwargs.get("b_f", b_f)
        cur_tf = kwargs.get("t_f", t_f)
        cur_phi = float(kwargs.get("phi_w_deg", phi_w_deg))
        cur_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = self.calc_stern_stiffener_scantling(
            P_SS=float(P_SS), s=float(s), l_bdg=float(l_bdg), l_shr=l_shr,
            h_w=cur_hw, d_shr=d_shr, t_p=float(t_p), ReH=float(ReH),
            f_pl=f_pl, f_shr=float(f_shr), n_s=float(n_s),
            t_wa=t_wa, Z_pl_act=Z_pl_act,
            profile_type=cur_p_type, b_f=cur_bf, t_f=cur_tf,
            phi_w_deg=cur_phi, has_tripping_bracket=cur_trip
        )
        return {
            "module": "艉部骨材尺寸校核",
            "P_SS_applied_kPa": P_SS,
            "profile_type": res.get("profile_type"),
            "phi_w_deg": res.get("phi_w_deg"),
            "t_w_req_mm": res.get("t_w_req"),
            "Z_pl_req_cm3": res.get("Z_pl_req"),
            "Z_pl_calc_cm3": res.get("Z_pl_calc"),
            "Z_pl_act_cm3": res.get("Z_pl_act"),
            "t_w_compliant": "合格" if res.get("t_w_compliant") else "不合格",
            "Z_compliant": "合格" if res.get("Z_compliant") else "不合格",
            "notes": res.get("notes")
        }

    def calc_stern_psm_integrated(
        self,
        P_SS: float,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        b_panel: float = 800.0,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """艉部主要支撑构件 (PSM / 强肋骨 / 纵桁) 尺寸校核"""
        res = self.calc_stern_psm_scantling(
            P_SS=float(P_SS), l_1=float(l_1), l_2=float(l_2),
            l_bdg=float(l_bdg), l_shr=float(l_shr), b_panel=float(b_panel),
            f_bdg=float(f_bdg), f_shr=float(f_shr), ReH=float(ReH),
            t_w_act=t_w_act, A_shr_off=A_shr_off, Z_off=Z_off,
            **kwargs
        )
        return {
            "module": "艉部主要支撑构件 (PSM) 校核",
            "P_SS_applied_kPa": P_SS,
            "t_w_req_mm": res.get("t_w_req"),
            "A_shr_req_cm2": res.get("A_shr_req"),
            "Z_req_cm3": res.get("Z_req"),
            "status": "合格" if res.get("t_w_compliant", True) else "需复核"
        }

    def calc_bow_impact_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        T_sc: Optional[float] = None,
        T_lc: Optional[float] = None,
        h_o: float = 2.0,
        alpha: float = 35.0,
        beta: float = 35.0,
        V: Optional[float] = None,
        GM: Optional[float] = None,
        kr: Optional[float] = None,
        fr: float = 1.0,
        fp_type: str = "extreme",
        fbk: float = 1.0,
        b: float = 800.0,
        a: float = 2500.0,
        ReH: float = 235.0,
        t_corr: float = 1.5,
        member_type: str = "side_shell",
        curvature_type: str = "flat",
        R_curve: Optional[float] = None,
        Cd: float = 1.5,
        t_provided_gross: Optional[float] = None,
        combo_mat: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """艏部冲击压力与外板厚度一体化白盒校核 (支持平板/曲板与实选板厚)"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_T_sc = float(T_sc if T_sc is not None else self.T_sc)
        cur_T_lc = float(T_lc if T_lc is not None else (self.T_lc or cur_T_sc))
        cur_V = float(V if V is not None else self.V)

        press_res = self.calc_bow_impact_pressure(
            L=cur_L, B=cur_B, T_sc=cur_T_sc, T_lc=cur_T_lc, ho=float(h_o),
            alpha=float(alpha), beta=float(beta), V=cur_V, GM=GM, kr=kr,
            fr=float(fr), fp_type=fp_type, fbk=float(fbk)
        )
        p_fb = press_res.get("P_FB", 0.0)

        plate_res = self.calc_bow_plating_scantling(
            P_FB=p_fb,
            b=float(b),
            a=float(a),
            member_type=member_type,
            curvature_type=curvature_type,
            R_curve=float(R_curve) if R_curve is not None else None,
            ReH=float(ReH),
            Cd=float(Cd),
            t_corr=float(t_corr),
            t_provided_gross=float(t_provided_gross) if t_provided_gross is not None else None
        )
        applied_gm = round((0.07 * cur_B) if GM is None else float(GM), 2)
        applied_kr = round((0.39 * cur_B) if kr is None else float(kr), 2)

        return {
            "module": "艏部冲击压力与外板校核 (DNV Pt.3 Ch.4 Sec.5 [3] & Sec.3)",
            "inputs": {
                "L": cur_L, "B": cur_B, "T_sc": cur_T_sc, "T_lc": cur_T_lc, "h_o": h_o, "alpha": alpha,
                "beta": beta, "V": cur_V, "fp_type": fp_type, "b": b, "a": a, "ReH": ReH,
                "member_type": member_type, "curvature_type": curvature_type, "R_curve_mm": R_curve,
                "Cd": Cd, "t_provided_gross_mm": t_provided_gross,
                "GM_m": applied_gm, "kr_m": applied_kr
            },
            "ship_motions": {
                "T_theta_roll_period_s": round(press_res.get("T_theta", 0.0), 2),
                "theta_roll_angle_deg": round(press_res.get("theta", 0.0), 2),
                "T_phi_pitch_period_s": round(press_res.get("T_phi", 0.0), 2),
                "phi_pitch_angle_deg": round(press_res.get("phi", 0.0), 2),
                "gamma_motion_coupling_deg": round(press_res.get("gamma", 0.0), 2)
            },
            "intermediate_coefficients": {
                "C_W_wave_coeff": round(press_res.get("Cw", 0.0), 3),
                "C_vertical_reduction": round(press_res.get("C", 0.0), 3),
                "C_f_flare_coeff": round(press_res.get("Cf", 0.0), 3),
                "V_term": round(press_res.get("Vterm", 0.0), 2),
                "k_a_plate_aspect_ratio_correction": round(plate_res.get("k_a", 1.0), 4)
            },
            "pressure_results": {
                "P_FB_design_kPa": round(p_fb, 2),
                "P_FB_design_kN_per_m2": round(p_fb, 2)
            },
            "plating_results": {
                "member_type": "舷侧外板" if member_type == "side_shell" else "底部外板",
                "plate_form": "曲板 (Curved)" if curvature_type == "curved" else "平板 (Flat)",
                "R_curve_mm": R_curve,
                "t_net_mm": round(plate_res.get("t_net", 0.0), 3),
                "t_gross_req_mm": round(plate_res.get("t_gross_req", 0.0), 3),
                "t_provided_gross_mm": t_provided_gross,
                "thickness_ratio": round(plate_res.get("ratio", 1.0), 2) if plate_res.get("ratio") is not None else None,
                "compliance_status": "板厚满足 (ADEQUATE)" if plate_res.get("is_compliant", True) else "板厚不足 (DEFICIENT)",
                "status": "合格" if plate_res.get("is_compliant", True) else "板厚不足 (需复核)"
            },
            "dnv_standard_formulas": {
                "T_theta_roll_period": "T_theta = (2.3 * pi * kr) / sqrt(g * GM) [注意规范系数是 2.3*pi 而非物理简谐振动 2*pi, DNV Pt.3 Ch.4 Sec.3 [2.1.1]]",
                "theta_roll_angle": "theta = 9000 * (1.4 - 0.035 * T_theta) * fp * f_BK / ((1.15 * B + 55) * pi) [DNV Pt.3 Ch.4 Sec.3 [2.1.1]]",
                "T_phi_pitch_period": "T_phi = sqrt(2 * pi * lambda_phi / g), lambda_phi = 0.6 * (1.0 + fT) * L [DNV Pt.3 Ch.4 Sec.3 [2.1.2]]",
                "P_FB_bow_pressure": "P_FB = C * (2.2 + Cf) * (0.4 * V * sin(beta) + 0.6 * sqrt(L))^2 [DNV Pt.3 Ch.4 Sec.5 [3.1]]",
                "t_net_plating": "t_net = 0.0158 * ka * b * sqrt(P_pl / (Cd * ReH)), 曲板 ka = ka1 * ka2 [DNV Pt.3 Ch.6 Sec.3 [1.1]]"
            }
        }

    def calc_bow_stiffener_integrated(
        self,
        P_FB: float,
        s: float = 800.0,
        l_bdg: float = 2400.0,
        l_shr: Optional[float] = None,
        hw: float = 240.0,
        d_shr: Optional[float] = None,
        t_p: float = 14.0,
        ReH: float = 235.0,
        f_pl: Optional[float] = None,
        f_shr: float = 0.7,
        n_s: float = 2.0,
        t_corr: float = 1.5,
        is_bulwark_stiffener: bool = False,
        t_wa: Optional[float] = None,
        Z_pl_act: Optional[float] = None,
        profile_type: str = "bulb",
        b_f: Optional[float] = None,
        t_f: Optional[float] = None,
        phi_w_deg: float = 90.0,
        has_tripping_bracket: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """艏部纵骨/骨材尺寸校核"""
        cur_hw = float(kwargs.get("h_w", hw))
        cur_p_type = kwargs.get("profile_type", profile_type)
        cur_bf = kwargs.get("b_f", b_f)
        cur_tf = kwargs.get("t_f", t_f)
        cur_phi = float(kwargs.get("phi_w_deg", phi_w_deg))
        cur_trip = bool(kwargs.get("has_tripping_bracket", has_tripping_bracket))

        res = self.calc_bow_stiffener_scantling(
            P_FB=float(P_FB), s=float(s), l_bdg=float(l_bdg), l_shr=l_shr,
            h_w=cur_hw, d_shr=d_shr, t_p=float(t_p), ReH=float(ReH),
            f_pl=f_pl, f_shr=float(f_shr), n_s=float(n_s), t_corr=float(t_corr),
            is_bulwark_stiffener=bool(is_bulwark_stiffener), t_wa=t_wa, Z_pl_act=Z_pl_act,
            profile_type=cur_p_type, b_f=cur_bf, t_f=cur_tf,
            phi_w_deg=cur_phi, has_tripping_bracket=cur_trip
        )
        return {
            "module": "艏部冲击骨材尺寸校核",
            "P_FB_applied_kPa": P_FB,
            "profile_type": res.get("profile_type"),
            "phi_w_deg": res.get("phi_w_deg"),
            "t_w_req_mm": res.get("t_w_req"),
            "Z_pl_req_cm3": res.get("Z_pl_req"),
            "Z_pl_calc_cm3": res.get("Z_pl_calc"),
            "Z_pl_act_cm3": res.get("Z_pl_act"),
            "t_w_compliant": "合格" if res.get("t_w_compliant") else "不合格",
            "Z_compliant": "合格" if res.get("Z_compliant") else "不合格",
            "notes": res.get("notes")
        }

    def calc_bow_psm_integrated(
        self,
        P_FB: float,
        l_1: float = 3.0,
        l_2: float = 3.0,
        l_bdg: float = 3.0,
        l_shr: float = 3.0,
        b_panel: float = 800.0,
        f_bdg: float = 12.0,
        f_shr: float = 0.5,
        ReH: float = 235.0,
        h_w: Optional[float] = None,
        t_f: Optional[float] = None,
        t_p: Optional[float] = None,
        phi_w_deg: float = 90.0,
        t_w_act: Optional[float] = None,
        A_shr_off: Optional[float] = None,
        Z_off: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """艏部主要支撑构件 (PSM / 强肋骨 / 纵桁) 尺寸校核"""
        res = self.calc_bow_psm_scantling(
            P_FB=float(P_FB), l_1=float(l_1), l_2=float(l_2),
            l_bdg=float(l_bdg), l_shr=float(l_shr), b_panel=float(b_panel),
            f_bdg=float(f_bdg), f_shr=float(f_shr), ReH=float(ReH),
            h_w=h_w, t_f=t_f, t_p=t_p, phi_w_deg=float(phi_w_deg),
            t_w_act=t_w_act, A_shr_off=A_shr_off, Z_off=Z_off,
            **kwargs
        )
        return {
            "module": "艏部主要支撑构件 (PSM) 校核",
            "P_FB_applied_kPa": P_FB,
            "t_w_req_mm": res.get("t_w_req"),
            "A_shr_req_cm2": res.get("A_shr_req"),
            "Z_req_cm3": res.get("Z_req"),
            "status": "合格" if res.get("t_w_compliant", True) else "需复核"
        }
