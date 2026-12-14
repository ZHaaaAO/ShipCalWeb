"""
DNV Pt.3 Ch.13 船体结构焊接规范校核子引擎 (DNV Welding Rules Engine Mixin)
=============================================================================
涵盖：角焊缝通用尺寸/焊喉校核、扶强材与PSM连接相交焊缝、角焊缝直接应力验算、专项构造焊缝、坡口与熔透决策看门狗
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvWeldingEngine")

try:
    from core.rules.dnv.welding_rules import (
        calculate_weld_general,
        calculate_weld_stiffener_psm,
        calculate_weld_direct_calc,
        calculate_weld_special_details,
        calculate_weld_joint_decision,
    )
except ImportError:
    calculate_weld_general = None
    calculate_weld_stiffener_psm = None
    calculate_weld_direct_calc = None
    calculate_weld_special_details = None
    calculate_weld_joint_decision = None


class DnvWeldingMixin:
    """DNV 船体焊接规范校核领域方法混入类"""

    def calc_dnv_weld_general(
        self,
        member_type: str = "general_strength_member",
        location_desc: str = "",
        t_as_built: float = 12.0,
        tank_type: str = "elsewhere",
        weld_type: str = "double_continuous",
        bevelling_type: str = "none",
        f_root_face: float = 3.0,
        intermittent_pitch: float = 150.0,
        intermittent_length: float = 75.0,
        stiffener_spacing: float = 800.0,
        cutout_web_length: float = 650.0,
        k: Optional[float] = None,
        ReH_weld: float = 0.0,
        f_weld: float = 0.0,
        is_deep_penetration: bool = False,
        throat_increase_pct: float = 0.0,
        has_wps_prod_test: bool = False,
        is_longitudinal_strength_member_over_25mm: bool = False,
        t_leg_actual: Optional[float] = None,
    ) -> Dict[str, Any]:
        """常规角焊缝焊脚与焊喉尺寸计算 (DNV Pt.3 Ch.13 Sec.1 [2.5])"""
        if calculate_weld_general is None:
            raise ImportError("welding_rules 模块未正确导入。")
        cur_k = float(k if k is not None else 1.0)
        res = calculate_weld_general(
            member_type=str(member_type),
            location_desc=str(location_desc),
            t_as_built=float(t_as_built),
            tank_type=str(tank_type),
            weld_type=str(weld_type),
            bevelling_type=str(bevelling_type),
            f_root_face=float(f_root_face),
            intermittent_pitch=float(intermittent_pitch),
            intermittent_length=float(intermittent_length),
            stiffener_spacing=float(stiffener_spacing),
            cutout_web_length=float(cutout_web_length),
            k=cur_k,
            ReH_weld=float(ReH_weld),
            f_weld=float(f_weld),
            is_deep_penetration=bool(is_deep_penetration),
            throat_increase_pct=float(throat_increase_pct),
            has_wps_prod_test=bool(has_wps_prod_test),
            is_longitudinal_strength_member_over_25mm=bool(is_longitudinal_strength_member_over_25mm),
            t_leg_actual=float(t_leg_actual) if t_leg_actual is not None else None,
        )
        return {
            "module": "常规角焊缝尺寸校核 (DNV Pt.3 Ch.13 Sec.1 [2.5])",
            "inputs": {
                "member_type": member_type,
                "t_as_built": t_as_built,
                "tank_type": tank_type,
                "weld_type": weld_type,
                "k": cur_k,
                "ReH_weld": res.ReH_weld,
                "f_weld": res.f_weld,
            },
            "intermediate_factors": {
                "f_c": res.f_c,
                "f_yd": res.f_yd,
                "f_1": res.f_1,
                "f_2": res.f_2,
                "f_3": res.f_3,
                "f_0": res.f_0,
                "t_gap_mm": res.t_gap,
                "t_w_mm": res.t_w,
            },
            "results": {
                "t_leg1_mm": res.t_leg1,
                "t_leg2_mm": res.t_leg2,
                "t_leg_min_mm": res.t_leg_min,
                "t_leg_raw_mm": res.t_leg_raw,
                "t_leg_reduced_mm": res.t_leg_reduced,
                "reduction_pct": res.reduction_pct,
                "is_deep_penetration": res.is_deep_penetration,
                "t_leg_req_mm": res.t_leg_req,
                "t_throat_req_mm": res.t_throat_req,
                "t_leg_actual_mm": res.t_leg_actual,
                "is_compliant": res.is_compliant,
            },
            "is_compliant": res.is_compliant,
            "mandatory_checklist": res.mandatory_checklist,
            "guidance": res.guidance,
            "dnv_formulas": {
                "t_leg": "t_leg = max(f_c * f_1 * f_2 * t_w, f_yd * f_c * f_weld * f_2 * f_3 * t_w + t_gap, t_leg,min)",
                "t_throat": "t_throat = t_leg / sqrt(2)",
                "f_yd": "f_yd = (1/k)^0.5 * (235 / ReH_weld)^0.75",
            },
        }

    def calc_dnv_weld_stiffener_psm(
        self,
        P_1: float = 50.0,
        P_2: float = 50.0,
        S_1: float = 2.4,
        S_2: float = 2.4,
        s_1: float = 800.0,
        s_2: float = 800.0,
        phi_w1_deg: float = 90.0,
        phi_w2_deg: float = 90.0,
        connection_type: str = "direct_plus_collar",
        l_d: float = 120.0,
        t_w_psm: float = 12.0,
        l_c: float = 150.0,
        t_c: float = 10.0,
        stiffener_symmetry: str = "symmetrical",
        cutout_w: float = 100.0,
        has_web_stiffener: bool = True,
        A_w: float = 20.0,
        A_wc: float = 16.0,
        ReH: float = 235.0,
        acceptance_criteria: str = "AC-I",
        weld_type_psm_stiffener: str = "double_continuous",
        shear_connection_side: str = "double_sided",
        has_soft_heel: bool = False,
        is_pressure_on_plate_side: bool = False,
        W_1_input: float = 0.0,
        W_2_input: float = 0.0,
        l_s_weld: float = 0.0,
        d_wc: float = 150.0,
        t_s: float = 10.0,
        tank_type: str = "elsewhere",
        k: Optional[float] = None,
        ReH_weld: float = 0.0,
        L: Optional[float] = None,
        is_single_deck_ship: bool = False,
        is_within_04L: bool = False,
        t_leg_s_actual: Optional[float] = None,
        t_leg_w_actual: Optional[float] = None,
    ) -> Dict[str, Any]:
        """扶强材与主支撑构件 (PSM) 相交连接载荷推导与焊脚尺寸计算 (Pt.3 Ch.6 Sec.7 [1.2] & Ch.13 Sec.1 [2.5.6])"""
        if calculate_weld_stiffener_psm is None:
            raise ImportError("welding_rules 模块未正确导入。")
        cur_L = float(L if L is not None else self.L)
        cur_k = float(k if k is not None else 1.0)
        res = calculate_weld_stiffener_psm(
            P_1=float(P_1),
            P_2=float(P_2),
            S_1=float(S_1),
            S_2=float(S_2),
            s_1=float(s_1),
            s_2=float(s_2),
            phi_w1_deg=float(phi_w1_deg),
            phi_w2_deg=float(phi_w2_deg),
            connection_type=str(connection_type),
            l_d=float(l_d),
            t_w_psm=float(t_w_psm),
            l_c=float(l_c),
            t_c=float(t_c),
            stiffener_symmetry=str(stiffener_symmetry),
            cutout_w=float(cutout_w),
            has_web_stiffener=bool(has_web_stiffener),
            A_w=float(A_w),
            A_wc=float(A_wc),
            ReH=float(ReH),
            acceptance_criteria=str(acceptance_criteria),
            weld_type_psm_stiffener=str(weld_type_psm_stiffener),
            shear_connection_side=str(shear_connection_side),
            has_soft_heel=bool(has_soft_heel),
            is_pressure_on_plate_side=bool(is_pressure_on_plate_side),
            W_1_input=float(W_1_input),
            W_2_input=float(W_2_input),
            l_s_weld=float(l_s_weld),
            d_wc=float(d_wc),
            t_s=float(t_s),
            tank_type=str(tank_type),
            k=cur_k,
            ReH_weld=float(ReH_weld),
            L=cur_L,
            is_single_deck_ship=bool(is_single_deck_ship),
            is_within_04L=bool(is_within_04L),
            t_leg_s_actual=float(t_leg_s_actual) if t_leg_s_actual is not None else None,
            t_leg_w_actual=float(t_leg_w_actual) if t_leg_w_actual is not None else None,
        )
        return {
            "module": "扶强材与PSM相交连接焊缝及载荷推导 (DNV Pt.3 Ch.6 Sec.7 [1.2] & Ch.13 Sec.1 [2.5.6])",
            "inputs": {
                "P_1": P_1, "P_2": P_2, "S_1": S_1, "S_2": S_2, "s_1": s_1, "s_2": s_2,
                "phi_w1_deg": phi_w1_deg, "phi_w2_deg": phi_w2_deg,
                "connection_type": connection_type, "has_web_stiffener": has_web_stiffener,
                "l_d": l_d, "l_c": l_c, "t_c": t_c, "t_w_psm": t_w_psm,
                "d_wc": d_wc, "t_s": t_s,
                "ReH": ReH, "acceptance_criteria": acceptance_criteria,
            },
            "load_distribution": {
                "W_total_kN": res.W,
                "alpha_a": res.alpha_a,
                "A_1_cm2": res.A_1,
                "A_1d_cm2": res.A_1d,
                "A_1c_cm2": res.A_1c,
                "f_c_collar": res.f_c_collar,
                "W_1_shear_kN": res.W_1,
                "W_2_direct_kN": res.W_2,
            },
            "stress_check": {
                "tau_w_MPa": res.tau_w,
                "tau_perm_MPa": res.tau_perm,
                "sigma_w_MPa": res.sigma_w,
                "sigma_wc_MPa": res.sigma_wc,
                "sigma_perm_MPa": res.sigma_perm,
                "stress_compliant": res.stress_compliant,
            },
            "weld_scantlings": {
                "t_leg_s_req_mm": res.t_leg_s_req,
                "t_leg_s_raw_mm": res.t_leg_s_raw,
                "t_leg_s_max_mm": res.t_leg_s_max,
                "t_leg_w_req_mm": res.t_leg_w_req,
                "t_leg_w_raw_mm": res.t_leg_w_raw,
                "t_leg_w_max_mm": res.t_leg_w_max,
                "l_s_weld_eff_mm": res.l_s_weld_eff,
                "d_wc_mm": float(d_wc),
                "t_s_mm": float(t_s),
                "t_w_psm_mm": float(t_w_psm),
                "f_yd": res.f_yd,
                "f_c_env": res.f_c_env,
                "t_gap_mm": res.t_gap,
                "t_leg_min_table2_mm": res.t_leg_min_table2,
                "t_leg_min_252_mm": res.t_leg_min_252,
                "t_leg_min_256_mm": res.t_leg_min_256,
                "f_weld_simplified": res.f_weld_simplified,
                "t_leg_simplified_req_mm": res.t_leg_simplified_req,
                "t_leg_s_actual_mm": res.t_leg_s_actual,
                "t_leg_w_actual_mm": res.t_leg_w_actual,
                "is_compliant": res.is_compliant,
            },
            "is_compliant": res.is_compliant,
            "mandatory_checklist": res.mandatory_checklist,
            "guidance": res.guidance,
            "dnv_formulas": {
                "W": "W = [P1*s1*(S1 - s1/2000) + P2*s2*(S2 - s2/2000)] / [2 * sin(phi_w1) * sin(phi_w2)] * 10^-3 (kN)",
                "W_1": "W_1 = W * [alpha_a + A_1 / (4 * f_c * A_w + A_1)] (kN)",
                "W_2": "W_2 = W * [1 - alpha_a - A_1 / (4 * f_c * A_w + A_1)] (kN)",
                "t_leg_s": "t_leg-s = sqrt(2) * f_yd * f_c * 1000*W_1 / (2 * l_s * tau_perm) + t_gap; max. sqrt(2)/2 * f_yd * f_c * t_s + t_gap; >= Table 2 & [2.5.2](f_weld=0.25) (mm)",
                "t_leg_w": "t_leg-w = sqrt(2) * f_yd * f_c * 1000*W_2 / (2 * d_wc * sigma_perm) + t_gap; max. sqrt(2)/2 * f_yd * f_c * t_w + t_gap; >= Table 2 & [2.5.2](f_weld=0.25) (mm)",
            },
        }

    def calc_dnv_weld_direct_calc(
        self,
        t_as_built: float = 14.0,
        t_throat_actual: float = 6.0,
        sigma: float = 50.0,
        tau: float = 30.0,
        sigma_b: float = 40.0,
        bending_mode: str = "elastic",
        steel_grade: str = "NV_36",
        acceptance_criteria: str = "AC-II",
        ReH: float = 0.0,
        Rm: float = 0.0,
    ) -> Dict[str, Any]:
        """焊缝应力直接计算与等效应力验算 (DNV Pt.3 Ch.13 Sec.1 [2.6])"""
        if calculate_weld_direct_calc is None:
            raise ImportError("welding_rules 模块未正确导入。")
        res = calculate_weld_direct_calc(
            t_as_built=float(t_as_built),
            t_throat_actual=float(t_throat_actual),
            sigma=float(sigma),
            tau=float(tau),
            sigma_b=float(sigma_b),
            bending_mode=str(bending_mode),
            steel_grade=str(steel_grade),
            acceptance_criteria=str(acceptance_criteria),
            ReH=float(ReH),
            Rm=float(Rm),
        )
        return {
            "module": "角焊缝应力直接计算与等效应力验算 (DNV Pt.3 Ch.13 Sec.1 [2.6])",
            "inputs": {
                "t_as_built": t_as_built, "t_throat_actual": t_throat_actual,
                "sigma": sigma, "tau": tau, "sigma_b": sigma_b,
                "bending_mode": bending_mode, "steel_grade": steel_grade,
                "acceptance_criteria": acceptance_criteria,
            },
            "throat_stresses": {
                "M_p_Nmm_per_mm": res.M_p,
                "sigma_perp_MPa": res.sigma_perp,
                "tau_perp_MPa": res.tau_perp,
                "tau_parallel_MPa": res.tau_parallel,
                "sigma_eq_MPa": res.sigma_eq,
            },
            "permissible_limits": {
                "sigma_perp_perm_MPa": res.sigma_perp_perm,
                "sigma_eq_perm_MPa": res.sigma_eq_perm,
            },
            "is_compliant": res.is_compliant,
            "mandatory_checklist": res.mandatory_checklist,
            "guidance": res.guidance,
            "dnv_formulas": {
                "sigma_perp": "sigma_perp = tau_perp = M_p / [(sqrt(2)*a - t_gap)*(t + sqrt(2)/2*a - 0.5*t_gap)] + sigma*t / [2*(sqrt(2)*a - t_gap)]",
                "tau_parallel": "tau_parallel = tau * t / (2*a - sqrt(2)*t_gap)",
                "sigma_eq": "sigma_eq = sqrt(sigma_perp^2 + 3 * (tau_perp^2 + tau_parallel^2)) <= Rm / beta_w * eta_0w",
            },
        }

    def calc_dnv_weld_special_details(
        self,
        t_thick: float = 16.0,
        t_thin: float = 10.0,
        actual_taper_length: Optional[float] = None,
        overlap_width: float = 60.0,
        t_1: float = 10.0,
        t_2: float = 10.0,
        t_leg1_actual: Optional[float] = None,
        t_leg2_actual: Optional[float] = None,
        is_lug_slot: bool = False,
        l_slot: float = 80.0,
        w_slot: float = 30.0,
        s_slot: float = 120.0,
        t_backing: float = 10.0,
        t_web_gross: float = 12.0,
        is_strength_deck_or_shell_06L: bool = False,
        t_ground_bar: float = 14.0,
        t_bilge_web: float = 12.0,
        is_end_zone_B: bool = False,
        actual_leg_ground: Optional[float] = None,
        actual_leg_web: Optional[float] = None,
        F_tension_kN: float = 0.0,
        l_dep_mm: float = 200.0,
        acceptance_criteria: str = "AC-I",
        k: Optional[float] = None,
        ReH_weld: float = 0.0,
        actual_leg_pillar: Optional[float] = None,
        d_c_rudder_stock: float = 300.0,
        sigma_trunk_mpa: float = 50.0,
        k_trunk: float = 1.0,
        actual_trunk_radius: Optional[float] = None,
    ) -> Dict[str, Any]:
        """专项构件与节点构造焊缝几何与力学校核 (Pt.3 Ch.13 Sec.1 [3.2], [4.1], [4.2], [5.1]-[5.6])"""
        if calculate_weld_special_details is None:
            raise ImportError("welding_rules 模块未正确导入。")
        cur_k = float(k if k is not None else 1.0)
        res = calculate_weld_special_details(
            t_thick=float(t_thick),
            t_thin=float(t_thin),
            actual_taper_length=float(actual_taper_length) if actual_taper_length is not None else None,
            overlap_width=float(overlap_width),
            t_1=float(t_1),
            t_2=float(t_2),
            t_leg1_actual=float(t_leg1_actual) if t_leg1_actual is not None else None,
            t_leg2_actual=float(t_leg2_actual) if t_leg2_actual is not None else None,
            is_lug_slot=bool(is_lug_slot),
            l_slot=float(l_slot),
            w_slot=float(w_slot),
            s_slot=float(s_slot),
            t_backing=float(t_backing),
            t_web_gross=float(t_web_gross),
            is_strength_deck_or_shell_06L=bool(is_strength_deck_or_shell_06L),
            t_ground_bar=float(t_ground_bar),
            t_bilge_web=float(t_bilge_web),
            is_end_zone_B=bool(is_end_zone_B),
            actual_leg_ground=float(actual_leg_ground) if actual_leg_ground is not None else None,
            actual_leg_web=float(actual_leg_web) if actual_leg_web is not None else None,
            F_tension_kN=float(F_tension_kN),
            l_dep_mm=float(l_dep_mm),
            acceptance_criteria=str(acceptance_criteria),
            k=cur_k,
            ReH_weld=float(ReH_weld),
            actual_leg_pillar=float(actual_leg_pillar) if actual_leg_pillar is not None else None,
            d_c_rudder_stock=float(d_c_rudder_stock),
            sigma_trunk_mpa=float(sigma_trunk_mpa),
            k_trunk=float(k_trunk),
            actual_trunk_radius=float(actual_trunk_radius) if actual_trunk_radius is not None else None,
        )
        return {
            "module": "专项构件与节点构造焊缝 (DNV Pt.3 Ch.13 Sec.1 [3.2], [4.1], [4.2], [5.1]-[5.6])",
            "butt_taper": {
                "delta_t_mm": res.delta_t,
                "taper_required": res.taper_required,
                "min_taper_length_mm": res.min_taper_length,
                "taper_compliant": res.taper_compliant,
            },
            "lapped_joint": {
                "overlap_width_min_mm": res.overlap_width_min,
                "overlap_width_max_mm": res.overlap_width_max,
                "overlap_width_compliant": res.overlap_width_compliant,
                "min_leg_sum_mm": res.min_leg_sum,
                "leg_sum_compliant": res.leg_sum_compliant,
            },
            "slot_weld": {
                "slot_geometry_compliant": res.slot_geometry_compliant,
                "is_slot_prohibited": res.is_slot_prohibited,
            },
            "bilge_keel": {
                "t_leg_ground_req_mm": res.t_leg_ground_req,
                "t_leg_web_req_mm": res.t_leg_web_req,
                "bilge_crack_hole_min_dia_mm": res.bilge_crack_hole_min_dia,
                "bilge_compliant": res.bilge_compliant,
            },
            "tension_pillar": {
                "t_leg_pillar_req_mm": res.t_leg_pillar_req,
                "pillar_compliant": res.pillar_compliant,
            },
            "rudder_trunk_shoulder": {
                "r_trunk_req_mm": res.r_trunk_req,
                "r_trunk_compliant": res.r_trunk_compliant,
            },
            "mandatory_checklist": res.mandatory_checklist,
            "guidance": res.guidance,
            "dnv_formulas": {
                "taper_length": "L_taper >= 3 * Delta_t (Delta_t > 4mm)",
                "lapped_legs": "t_leg1 + t_leg2 >= 1.5 * (t1 + t2)/2",
                "pillar_leg": "t_leg = 19.8 * f_yd * sqrt(k) / (Cp * l_dep) * F",
                "rudder_shoulder": "r = 0.1 * d_c / k >= 60mm (or 30mm if sigma < 40/k)",
            },
        }

    def calc_dnv_weld_joint_decision(
        self,
        structural_category: str = "longitudinal_strength",
        joint_detail: str = "",
        t_as_built: float = 20.0,
        f_root_face_actual: Optional[float] = None,
    ) -> Dict[str, Any]:
        """焊缝形式决策与坡口/熔透等级看门狗 (DNV Pt.3 Ch.13 Sec.1 [2.4] & Table 1)"""
        if calculate_weld_joint_decision is None:
            raise ImportError("welding_rules 模块未正确导入。")
        res = calculate_weld_joint_decision(
            structural_category=str(structural_category),
            joint_detail=str(joint_detail or ""),
            t_as_built=float(t_as_built),
            f_root_face_actual=float(f_root_face_actual) if f_root_face_actual is not None else None,
        )
        return {
            "module": "焊缝形式与熔透等级决策 (DNV Pt.3 Ch.13 Sec.1 [2.4] & Table 1)",
            "inputs": {
                "structural_category": structural_category,
                "joint_detail": res.joint_detail,
                "t_as_built": t_as_built,
                "f_root_face_actual": f_root_face_actual,
            },
            "decision": {
                "recommended_weld_type": res.recommended_weld_type,
                "recommended_weld_type_cn": res.weld_type_cn,
                "resolved_joint_detail": res.joint_detail,
                "joint_desc": res.joint_desc,
                "technical_note": res.technical_note,
                "rule_clause": res.rule_clause,
                "f_root_face_min_mm": res.f_root_face_min,
                "f_root_face_max_mm": res.f_root_face_max,
                "root_face_compliant": res.root_face_compliant,
            },
            "mandatory_checklist": res.mandatory_checklist,
            "guidance": res.guidance,
            "dnv_formulas": {
                "root_face_range": "3.0 mm <= f <= t_as_built / 3.0 (mm)",
            },
        }
