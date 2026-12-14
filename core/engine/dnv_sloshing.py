"""
DNV 液舱晃荡与大型液舱冲击子引擎 (DNV Sloshing & Large Tank Impact Engine Mixin)
=============================================================================
涵盖：常规液舱晃荡载荷与共振评估、舱壁与骨材校核、大型液舱冲击载荷
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvSloshingEngine")

try:
    from core.rules.dnv.sloshing_rules import (
        evaluate_full_sloshing_load,
    )
except ImportError:
    evaluate_full_sloshing_load = None

try:
    from core.rules.dnv.sloshing_scantling_rules import (
        calculate_sloshing_plating_scantling,
        calculate_sloshing_stiffener_scantling,
        calculate_sloshing_tripping_bracket_scantling,
        calculate_impact_girder_scantling,
    )
except ImportError:
    calculate_sloshing_plating_scantling = None
    calculate_sloshing_stiffener_scantling = None
    calculate_sloshing_tripping_bracket_scantling = None
    calculate_impact_girder_scantling = None

try:
    from core.rules.dnv.large_tank_impact_rules import (
        evaluate_large_tank_impact,
        evaluate_liquid_resonance,
        calculate_upper_impact_pressure,
        calculate_lower_smooth_impact_pressure,
    )
except ImportError:
    evaluate_large_tank_impact = None
    evaluate_liquid_resonance = None
    calculate_upper_impact_pressure = None
    calculate_lower_smooth_impact_pressure = None


class DnvSloshingMixin:
    """DNV 液舱晃荡校核领域方法混入类"""

    def calc_sloshing_pressure(
        self,
        h_tk: float = 16.0,
        V_tk: float = 12000.0,
        tank_type: str = "conventional",
        L: Optional[float] = None,
        B: Optional[float] = None,
        GM: Optional[float] = None,
        rho_L: float = 1.025,
        rho_part: float = 1.025,
        f_cd: float = 1.0,
        is_high_density: bool = False,
        # Table 1: 纵向晃荡防荡构件参数
        is_trans_wash: bool = False,
        n_WT: int = 0,
        alpha_WT: float = 0.0,
        n_wf: int = 0,
        alpha_wf: float = 0.0,
        s_wf: float = 1.5,
        # Table 2: 横向晃荡防荡构件参数
        is_long_wash: bool = False,
        n_WL: int = 0,
        alpha_WL: float = 0.0,
        n_grd: int = 0,
        alpha_grd: float = 0.0,
        s_grd: float = 1.5,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算液舱纵向与横向晃荡设计压力 (DNV-RU-SHIP Pt.3 Ch.4 Sec.6)
        :param h_tk: 液舱高度 (m)
        :param V_tk: 液舱容积 (m³)
        :param tank_type: 液舱类型 ("conventional", "small", "cellular")
        :param is_trans_wash: 横舱壁密闭性质 (True 为防荡横舱壁, False 为水密横舱壁)
        :param n_WT: 防荡横舱壁数量
        :param alpha_WT: 横舱壁有效折减系数 (0~1)
        :param n_wf: 强肋骨数量
        :param alpha_wf: 强肋骨有效折减系数 (0~1)
        :param s_wf: 强肋骨距横舱壁距离 (m)
        :param is_long_wash: 纵舱壁密闭性质 (True 为防荡纵舱壁, False 为水密纵舱壁)
        :param n_WL: 防荡纵舱壁数量
        :param alpha_WL: 纵舱壁有效折减系数 (0~1)
        :param n_grd: 纵桁数量
        :param alpha_grd: 纵桁有效折减系数 (0~1)
        :param s_grd: 纵桁距纵舱壁距离 (m)
        """
        if evaluate_full_sloshing_load is None:
            raise RuntimeError("sloshing_rules 模块未能成功载入")

        cur_L = self.L if L is None else float(L)
        cur_B = self.B if B is None else float(B)
        cur_GM = (0.07 * cur_B) if (GM is None or (isinstance(GM, (int, float)) and (math.isnan(GM) or float(GM) <= 0))) else float(GM)

        # 兼容性转换：支持布尔或下拉框字符串
        def _to_bool(val: Any, wash_keyword: str) -> bool:
            if isinstance(val, bool):
                return val
            if isinstance(val, (int, float)):
                return bool(val)
            if isinstance(val, str):
                return (wash_keyword in val) or (val.strip().lower() in ("true", "1", "yes", "是"))
            return False

        cur_trans_wash = _to_bool(kwargs.get("is_trans_wash", is_trans_wash), "防荡")
        cur_long_wash = _to_bool(kwargs.get("is_long_wash", is_long_wash), "防荡")

        cur_n_WT = int(kwargs.get("n_WT", kwargs.get("n_wt", n_WT)))
        cur_alpha_WT = float(kwargs.get("alpha_WT", kwargs.get("alpha_wt", alpha_WT)))
        cur_n_wf = int(kwargs.get("n_wf", n_wf))
        cur_alpha_wf = float(kwargs.get("alpha_wf", alpha_wf))
        cur_s_wf = float(kwargs.get("s_wf", s_wf))

        cur_n_WL = int(kwargs.get("n_WL", kwargs.get("n_wl", n_WL)))
        cur_alpha_WL = float(kwargs.get("alpha_WL", kwargs.get("alpha_wl", alpha_WL)))
        cur_n_grd = int(kwargs.get("n_grd", n_grd))
        cur_alpha_grd = float(kwargs.get("alpha_grd", alpha_grd))
        cur_s_grd = float(kwargs.get("s_grd", s_grd))

        discrete_geom = kwargs.get("discrete_geometry", kwargs.get("discrete_geom"))

        tank_str = str(kwargs.get("tank_type", tank_type)).lower()
        cur_tank_type = "small" if ("小型" in tank_str or "small" in tank_str or "cellular" in tank_str) else "conventional"

        res = evaluate_full_sloshing_load(
            L_ship=cur_L,
            B_ship=cur_B,
            GM=cur_GM,
            h_tk=float(h_tk),
            V_tk=float(V_tk),
            tank_type=cur_tank_type,
            rho_L=float(rho_L),
            rho_part=float(rho_part),
            f_cd=float(f_cd),
            is_high_density=is_high_density,
            n_WT=cur_n_WT,
            alpha_WT=cur_alpha_WT,
            n_wf=cur_n_wf,
            alpha_wf=cur_alpha_wf,
            s_wf=cur_s_wf,
            is_trans_wash=cur_trans_wash,
            n_WL=cur_n_WL,
            alpha_WL=cur_alpha_WL,
            n_grd=cur_n_grd,
            alpha_grd=cur_alpha_grd,
            s_grd=cur_s_grd,
            is_long_wash=cur_long_wash,
            discrete_geometry=discrete_geom,
        )

        sweep_list = [
            {
                "h_fill_m": pt.h_fill,
                "ratio_htk": pt.ratio,
                "P_slh_l": pt.P_slh_l_eff,
                "P_slh_t": pt.P_slh_t_eff,
                "is_permissible": pt.is_permissible,
            }
            for pt in getattr(res, "profile_points", [])
        ]

        envelope_summary = (
            f"已自动扫描 0.05~0.95 htk 范围各装载高度(共 {len(sweep_list)} 个工况)，"
            f"包络提取最危险工况：纵向在 h={res.critical_hfill_l:.2f}m ({res.critical_ratio_l:.0%} htk) 取得最大压力 {res.P_slh_l_max:.2f} kN/m²；"
            f"横向在 h={res.critical_hfill_t:.2f}m ({res.critical_ratio_t:.0%} htk) 取得最大压力 {res.P_slh_t_max:.2f} kN/m²。"
        )

        return {
            "P_slh_l_max": round(res.P_slh_l_max, 2),
            "critical_hfill_l": round(res.critical_hfill_l, 2),
            "critical_ratio_l": round(res.critical_ratio_l, 3),
            "P_slh_t_max": round(res.P_slh_t_max, 2),
            "critical_hfill_t": round(res.critical_hfill_t, 2),
            "critical_ratio_t": round(res.critical_ratio_t, 3),
            "P_slh_min": round(res.P_slh_min, 2),
            "most_dangerous_envelope_summary": envelope_summary,
            "long_exempted": res.long_exempted,
            "trans_exempted": res.trans_exempted,
            "P_slh_wf": round(res.P_slh_wf, 2) if res.P_slh_wf else None,
            "P_slh_grd": round(res.P_slh_grd, 2) if res.P_slh_grd else None,
            "liquid_impact_required": res.liquid_impact_required,
            "h_part": round(res.h_part, 2),
            "sweep_profile_count": len(sweep_list),
            "sweep_points": sweep_list,
            "notes": res.notes,
        }

    def calc_sloshing_plating_scantling(
        self,
        P_slh_l: float = 55.0,
        P_slh_t: float = 20.0,
        b: float = 800.0,
        a: float = 2400.0,
        ReH: float = 235.0,
        t_corr: float = 2.0,
        P_slh_min: float = 20.0,
        t_actual_gross: Optional[float] = None,
        is_internal_member: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算晃荡载荷下的舱壁板格最小净厚度与毛厚度 (DNV Pt.3 Ch.4 Sec.6 [3.1])
        """
        if calculate_sloshing_plating_scantling is None:
            raise RuntimeError("sloshing_scantling_rules 模块未能成功载入")

        cur_b = float(kwargs.get("b_panel", b))
        cur_a = float(kwargs.get("a_panel", a))
        cur_reh = float(kwargs.get("R_eH", ReH))
        cur_t_actual = t_actual_gross if t_actual_gross is not None else kwargs.get("t_provided_gross")

        res = calculate_sloshing_plating_scantling(
            P_slh_l=float(P_slh_l),
            P_slh_t=float(P_slh_t),
            P_slh_min=float(P_slh_min),
            b_mm=cur_b,
            a_mm=cur_a,
            R_eH=cur_reh,
            t_corr=float(t_corr),
            t_actual_gross=cur_t_actual,
            is_internal_member=is_internal_member,
        )
        return {
            "P_slh_applied": round(res.P_slh_applied, 2),
            "t_net": round(res.t_net, 3),
            "t_gross_req": round(res.t_gross, 3),
            "is_compliant": res.is_compliant,
            "alpha_p": round(res.alpha_p, 3),
            "C_a": round(res.C_a, 3),
            "notes": res.notes,
        }

    def calc_sloshing_stiffener_scantling(
        self,
        P_slh_l: float = 55.0,
        P_slh_t: float = 20.0,
        s: float = 800.0,
        l: float = 2400.0,
        ReH: float = 235.0,
        f_u: float = 1.0,
        f_bdg: float = 12.0,
        C_s: Optional[float] = None,
        P_slh_min: float = 20.0,
        Z_actual: Optional[float] = None,
        is_internal_member: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算晃荡载荷下的骨材剖面模数 Z 要求与校核 (DNV Pt.3 Ch.4 Sec.6 [3.1.2])
        """
        if calculate_sloshing_stiffener_scantling is None:
            raise RuntimeError("sloshing_scantling_rules 模块未能成功载入")

        cur_s = float(kwargs.get("s_m", s))
        if cur_s > 10.0:
            cur_s = cur_s / 1000.0

        span_val = kwargs.get("l_bdg_m", kwargs.get("l_bdg", l))
        cur_l = float(span_val)
        if cur_l > 50.0:
            cur_l = cur_l / 1000.0

        cur_reh = float(kwargs.get("R_eH", ReH))
        cur_z_act = Z_actual if Z_actual is not None else kwargs.get("Z_act", kwargs.get("Z_provided"))

        res = calculate_sloshing_stiffener_scantling(
            P_slh_l=float(P_slh_l),
            P_slh_t=float(P_slh_t),
            P_slh_min=float(P_slh_min),
            s_m=cur_s,
            l_bdg_m=cur_l,
            f_u=float(f_u),
            f_bdg=float(f_bdg),
            C_s=C_s,
            R_eH=cur_reh,
            Z_actual=cur_z_act,
            is_internal_member=is_internal_member,
            sigma_hg=float(kwargs.get("sigma_hg", 0.0)),
        )

        z_req = getattr(res, "Z_net_req", getattr(res, "Z_req", 0.0))
        return {
            "P_slh_applied": round(res.P_slh_applied, 2),
            "Z_req": round(z_req, 2),
            "Z_net_req": round(z_req, 2),
            "Z_actual": res.Z_actual,
            "is_compliant": res.is_compliant,
            "C_s": round(res.C_s, 4),
            "f_bdg": res.f_bdg,
            "f_u": res.f_u,
            "notes": res.notes,
        }

    def calc_large_tank_impact(
        self,
        L_ship: Optional[float] = None,
        B_ship: Optional[float] = None,
        D_ship: Optional[float] = None,
        GM: Optional[float] = None,
        H_tk: float = 15.0,
        l_slh: float = 28.0,
        b_slh: float = 19.0,
        h_fill_upper: float = 9.0,
        h_fill_lower: float = 3.5,
        rho_liquid: float = 1.025,
        gamma_deg: float = 90.0,
        delta_deg: float = 90.0,
        k_m_l: float = 1.0,
        k_m_t: float = 1.0,
        is_smooth_tank: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算大型液舱上部及下部冲击压力与共振评估 (DNV Pt.3 Ch.4 Sec.6 [2.4])
        """
        if evaluate_large_tank_impact is None:
            raise RuntimeError("large_tank_impact_rules 模块未能成功载入")

        cur_L = self.L if L_ship is None else float(L_ship)
        cur_B = self.B if B_ship is None else float(B_ship)
        cur_D = self.D if D_ship is None else float(D_ship)
        cur_GM = (0.07 * cur_B) if (GM is None or (isinstance(GM, (int, float)) and (math.isnan(GM) or float(GM) <= 0))) else float(GM)

        upper_h = float(kwargs.get("res_h", h_fill_upper))
        lower_h = float(kwargs.get("h_low", h_fill_lower))
        density = float(kwargs.get("rho", rho_liquid))

        smooth_val = is_smooth_tank
        if isinstance(smooth_val, str):
            smooth_val = smooth_val.strip().lower() in ("true", "1", "yes", "光滑壁舱", "smooth")
        elif isinstance(smooth_val, (int, float)):
            smooth_val = bool(smooth_val)

        res = evaluate_large_tank_impact(
            L_ship=cur_L,
            B_ship=cur_B,
            D_ship=cur_D,
            GM=cur_GM,
            l_slh=float(l_slh),
            b_slh=float(b_slh),
            H_tk=float(H_tk),
            h_fill_upper=upper_h,
            h_fill_lower=lower_h,
            rho_liquid=density,
            gamma_deg=float(gamma_deg),
            delta_deg=float(delta_deg),
            k_m_l=float(k_m_l),
            k_m_t=float(k_m_t),
            is_smooth_tank=bool(smooth_val),
            pitch_phi_deg=float(kwargs.get("phi", kwargs.get("pitch_phi_deg", 5.0))),
            roll_theta_deg=float(kwargs.get("theta", kwargs.get("roll_theta_deg", 20.0))),
            T_pitch_input=kwargs.get("T_pitch"),
            T_roll_input=kwargs.get("T_roll"),
            T_sc=self.T_sc,
            T_lc=self.T_lc,
        )

        upper_res = res.upper_impact
        lower_res = res.lower_impact
        reso_res = res.resonance

        return {
            "applies": res.applies,
            "application_reasons": res.application_reasons,
            "resonance": {
                "T_liquid_long": round(reso_res.T_liquid_long, 2),
                "T_liquid_trans": round(reso_res.T_liquid_trans, 2),
                "T_ship_pitch": round(reso_res.T_ship_pitch, 2),
                "T_ship_roll": round(reso_res.T_ship_roll, 2),
                "pitch_resonance_risk": reso_res.pitch_resonance_risk,
                "roll_resonance_risk": reso_res.roll_resonance_risk,
                "warning_text": reso_res.warning_text,
            },
            "upper_impact": {
                "P_i_l": round(upper_res.P_i_l, 2) if upper_res else None,
                "P_i_t": round(upper_res.P_i_t, 2) if upper_res else None,
                "P_i_corner": round(upper_res.P_i_corner, 2) if upper_res else None,
                "k_f": round(upper_res.k_f, 3) if upper_res else None,
            } if upper_res else None,
            "lower_impact": {
                "P_i_l": round(lower_res.P_i_l, 2) if lower_res else None,
                "P_i_t": round(lower_res.P_i_t, 2) if lower_res else None,
                "P_i_corner": round(lower_res.P_i_corner, 2) if lower_res else None,
                "k_l": round(lower_res.k_l, 3) if lower_res else None,
                "k_t": round(lower_res.k_t, 3) if lower_res else None,
            } if lower_res else None,
            "notes": res.notes,
        }

    def calc_sloshing_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        GM: Optional[float] = None,
        h_tk: float = 16.0,
        V_tk: float = 12000.0,
        tank_type: str = "conventional",
        rho_L: float = 1.025,
        is_high_density: bool = False,
        rho_part: float = 1.25,
        f_cd: float = 1.0,
        is_trans_wash: bool = False,
        n_WT: int = 0,
        alpha_WT: float = 0.0,
        n_wf: int = 0,
        alpha_wf: float = 0.0,
        s_wf: float = 1.5,
        is_long_wash: bool = False,
        n_WL: int = 0,
        alpha_WL: float = 0.0,
        n_grd: int = 0,
        alpha_grd: float = 0.0,
        s_grd: float = 1.5,
        b: float = 800.0,
        a: float = 2400.0,
        ReH: float = 235.0,
        t_corr: float = 2.0,
        profile_grid: Optional[List[Any]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """液舱纵向/横向晃荡载荷与舱壁板厚一体化白盒校核"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        applied_gm = float(GM) if GM is not None and float(GM) > 0 else round(0.07 * cur_B, 3)
        gm_source = "用户明确指定" if GM is not None and float(GM) > 0 else f"根据船宽 B={cur_B}m 规范经验初估 (0.07*B={applied_gm:.2f}m)"

        discrete_list = []
        if profile_grid:
            for row in profile_grid:
                try:
                    if isinstance(row, (list, tuple)):
                        if len(row) >= 4:
                            discrete_list.append((float(row[1]), float(row[2]), float(row[3])))
                        elif len(row) == 3:
                            discrete_list.append((float(row[0]), float(row[1]), float(row[2])))
                    elif isinstance(row, dict):
                        h = float(row.get("h", row.get("h_fill", 0.0)))
                        l = float(row.get("l", row.get("l_tk", row.get("l_slh", 0.0))))
                        b_dim = float(row.get("b", row.get("b_tk", row.get("b_slh", 0.0))))
                        discrete_list.append((h, l, b_dim))
                except (ValueError, TypeError):
                    continue

        engine_temp = ShipCalcEngine(L=cur_L, B=cur_B)
        press_res = engine_temp.calc_sloshing_pressure(
            h_tk=float(h_tk),
            V_tk=float(V_tk),
            tank_type=tank_type,
            L=cur_L,
            B=cur_B,
            GM=applied_gm,
            rho_L=float(rho_L),
            rho_part=float(rho_part),
            f_cd=float(f_cd),
            is_high_density=bool(is_high_density),
            is_trans_wash=bool(is_trans_wash),
            n_WT=int(n_WT),
            alpha_WT=float(alpha_WT),
            n_wf=int(n_wf),
            alpha_wf=float(alpha_wf),
            s_wf=float(s_wf),
            is_long_wash=bool(is_long_wash),
            n_WL=int(n_WL),
            alpha_WL=float(alpha_WL),
            n_grd=int(n_grd),
            alpha_grd=float(alpha_grd),
            s_grd=float(s_grd),
            discrete_geometry=discrete_list if discrete_list else None
        )

        p_long = press_res.get("P_slh_l_max", 55.0)
        p_trans = press_res.get("P_slh_t_max", 20.0)

        plate_res = engine_temp.calc_sloshing_plating_scantling(
            P_slh_l=p_long,
            P_slh_t=p_trans,
            b=float(b),
            a=float(a),
            ReH=float(ReH),
            t_corr=float(t_corr)
        )

        return {
            "module": "液舱晃荡载荷与舱壁板厚综合校核 (DNV Pt.3 Ch.4 Sec.6)",
            "inputs_summary": {
                "船长_L_m": cur_L, "船宽_B_m": cur_B,
                "初稳性高_GM_m": applied_gm,
                "GM来源说明": gm_source,
                "液舱高度_h_tk_m": h_tk, "液舱容积_V_tk_m3": V_tk,
                "液舱类型": tank_type,
                "液体密度_rho_t_m3": rho_part if is_high_density else rho_L,
                "防荡构件配置": {
                    "横舱壁性质": "防荡横舱壁 (Wash)" if is_trans_wash else "水密横舱壁 (Watertight)",
                    "防荡横舱壁数量_n_WT": n_WT, "横舱壁折减_alpha_WT": alpha_WT,
                    "强肋骨数量_n_wf": n_wf, "强肋骨折减_alpha_wf": alpha_wf, "强肋骨间距_s_wf_m": s_wf,
                    "纵舱壁性质": "防荡纵舱壁 (Wash)" if is_long_wash else "水密纵舱壁 (Watertight)",
                    "防荡纵舱壁数量_n_WL": n_WL, "纵舱壁折减_alpha_WL": alpha_WL,
                    "纵桁数量_n_grd": n_grd, "纵桁折减_alpha_grd": alpha_grd, "纵桁间距_s_grd_m": s_grd
                }
            },
            "sloshing_pressures_kPa": {
                "最大纵向晃荡压力_P_slh_l_max": p_long,
                "纵向最危险装载高度_m": press_res.get("critical_hfill_l"),
                "纵向装载比": f"{press_res.get('critical_ratio_l', 0.7):.1%}",
                "最大横向晃荡压力_P_slh_t_max": p_trans,
                "横向最危险装载高度_m": press_res.get("critical_hfill_t"),
                "横向装载比": f"{press_res.get('critical_ratio_t', 0.7):.1%}",
                "规范最小晃荡压力下限_P_slh_min": press_res.get("P_slh_min", 20.0),
                "包络工况结论": press_res.get("most_dangerous_envelope_summary", ""),
                "纵向是否规范免除": "是 (l_slh < 0.03L)" if press_res.get("long_exempted") else "否",
                "横向是否规范免除": "是 (b_slh < 0.32B)" if press_res.get("trans_exempted") else "否",
                "是否需附加液体冲击校核": "是" if press_res.get("liquid_impact_required") else "否"
            },
            "scantling_results": {
                "实际控制设计载荷_P_applied_kPa": plate_res.get("P_slh_applied"),
                "舱壁要求最小净厚度_t_net_mm": plate_res.get("t_net"),
                "考虑腐蚀后要求毛厚度_t_gross_req_mm": plate_res.get("t_gross_req"),
                "板材长宽比折减系数_Ca": plate_res.get("C_a"),
                "合规状态": "合格" if plate_res.get("is_compliant", True) else "需复核"
            },
            "dnv_standard_formulas": {
                "P_slh_t_transverse": "P_slh_t = 7 * rho_slh * g * f_slh * (b_slh / B - 0.3) * GM^0.75 [DNV Pt.3 Ch.4 Sec.6 [1.3.2]]",
                "P_slh_l_longitudinal": "P_slh_l = rho_slh * g * f_slh * (0.4 - 0.35 * f_fill) * l_slh * (1.0 + a_X / (g * f_cd)) [DNV Pt.3 Ch.4 Sec.6 [1.3.1]]",
                "t_net": "t_net = 0.0158 * alpha_p * b * sqrt(P_slh / (C_d * R_eH)) [DNV Pt.3 Ch.6 Sec.3]"
            }
        }
