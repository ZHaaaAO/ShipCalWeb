"""
DNV 船舶运动加速度、构件力学与车轮载荷子引擎 (DNV Motions, Mechanics & Wheel Loading Engine Mixin)
=============================================================================
涵盖：三维空间加速度场与极值工况、骨材截面几何力学特性、端部与防倾肘板设计、车轮载荷甲板校核
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvBracketMotionEngine")

try:
    from core.rules.dnv.acceleration_rules import (
        ShipAccelerationInputs,
        calculate_ship_accelerations,
    )
except ImportError:
    calculate_ship_accelerations = None

try:
    from core.rules.dnv.dnv_bracket_rules import (
        formula_arm_length,
        required_gross_thickness,
        bracket_buckling_thickness,
        minimum_location_thickness,
        bracket_geometry,
        bracket_coefficients,
    )
except ImportError:
    formula_arm_length = None

try:
    from core.rules.dnv.min_thickness_calc import (
        calc_profile_properties,
    )
except ImportError:
    calc_profile_properties = None

try:
    from core.rules.dnv.wheel_loading_rules import (
        calc_mass,
        calc_actual_section_modulus,
        get_deck_reqs,
        STANDARD_HP_BULBS,
    )
except ImportError:
    calc_mass = None
    calc_actual_section_modulus = None
    get_deck_reqs = None
    STANDARD_HP_BULBS = None


class DnvBracketMotionMixin:
    """DNV 船舶运动加速度、截面力学与车轮载荷领域方法混入类"""

    def calc_acceleration(
        self,
        x: float,
        y: float,
        z: float,
        L: Optional[float] = None,
        B: Optional[float] = None,
        D: Optional[float] = None,
        T_sc: Optional[float] = None,
        T_lc: Optional[float] = None,
        Delta: Optional[float] = None,
        GM: Optional[float] = None,
        kr: Optional[float] = None,
        f_ps: float = 1.0,
        f_BK: float = 1.0,
        is_fatigue: bool = False,
    ) -> Dict[str, Any]:
        """
        计算空间任意位置点 (x, y, z) 处的船舶运动、动态加速度及包络加速度
        :param x: 距艉垂线 AP 纵向距离 (m)
        :param y: 距中纵剖面 CL 横向距离 (m)
        :param z: 距基线 BL 垂向距离 (m)
        """
        if calculate_ship_accelerations is None:
            raise RuntimeError("acceleration_rules 模块未能成功载入")

        cur_L = self.L if L is None else float(L)
        cur_B = self.B if B is None else float(B)
        cur_D = self.D if D is None else float(D)
        cur_T_sc = self.T_sc if T_sc is None else float(T_sc)
        cur_T_lc = self.T_lc if T_lc is None else float(T_lc)

        # 依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1.1] Page 28:
        # 一般船舶默认 GM = 0.07*B (最小 0.05*B)，kr = 0.39*B
        cur_GM = (0.07 * cur_B) if (GM is None or (isinstance(GM, (int, float)) and (math.isnan(GM) or float(GM) <= 0))) else float(GM)
        cur_GM = max(cur_GM, 0.05 * cur_B)
        cur_kr = (0.39 * cur_B) if (kr is None or (isinstance(kr, (int, float)) and (math.isnan(kr) or float(kr) <= 0))) else float(kr)
        cur_Delta = (cur_L * cur_B * cur_T_sc * self.Cb * 1.025) if Delta is None else float(Delta)

        inputs = ShipAccelerationInputs(
            L=cur_L,
            B=cur_B,
            D=cur_D,
            T_SC=cur_T_sc,
            T_LC=cur_T_lc,
            Delta=cur_Delta,
            x=float(x),
            y=float(y),
            z=float(z),
            kr=cur_kr,
            GM=cur_GM,
            f_ps=float(f_ps),
            f_BK=float(f_BK),
            is_fatigue=bool(is_fatigue),
        )
        res = calculate_ship_accelerations(inputs)

        # 整理输出纯字典
        return {
            "motions": {
                "T_theta": round(res.motions.T_theta, 3),
                "theta_deg": round(res.motions.theta_deg, 3),
                "T_phi": round(res.motions.T_phi, 3),
                "phi_deg": round(res.motions.phi_deg, 3),
            },
            "cg_accelerations": {
                "a_0": round(res.cg_acc.a_0, 4),
                "a_surge": round(res.cg_acc.a_surge, 3),
                "a_sway": round(res.cg_acc.a_sway, 3),
                "a_heave": round(res.cg_acc.a_heave, 3),
                "a_roll": round(res.cg_acc.a_roll, 4),
                "a_pitch": round(res.cg_acc.a_pitch, 4),
            },
            "envelope": {
                "a_x_env": round(res.envelope.a_x_env, 3),
                "a_y_env": round(res.envelope.a_y_env, 3),
                "a_z_env": round(res.envelope.a_z_env, 3),
                "a_z_env_pitch": round(res.envelope.a_z_env_pitch, 3),
                "a_z_env_roll": round(res.envelope.a_z_env_roll, 3),
                "env_table": res.envelope.env_table,
            },
            "dynamic_cases_count": len(res.dynamic_cases),
        }

    def calc_section_properties(
        self,
        ptype: str,
        hw: float,
        tw: float,
        bf: float = 0.0,
        tf: float = 0.0,
        b_attached: float = 800.0,
        t_deck: float = 12.0,
    ) -> Dict[str, Any]:
        """
        计算骨材与附连带板组合截面的力学属性 (A, Iy, Wy 等)
        :param ptype: 型材类别，如 'HP Bulb' / '球扁钢', 'T-bar' / 'T型钢', 'Flat Bar' / '扁钢', 'Angle' / '角钢'
        :param hw: 腹板公称高度 (mm)
        :param tw: 腹板厚度 (mm)
        :param bf: 翼板宽度 (mm，球扁钢/扁钢自动忽略)
        :param tf: 翼板厚度 (mm，球扁钢/扁钢自动忽略)
        :param b_attached: 附连带板有效宽度 (mm)
        :param t_deck: 附连带板厚度 (mm)
        """
        if calc_profile_properties is None:
            raise RuntimeError("min_thickness_calc 模块未能成功载入")

        A_stiff, Area, z, Iy, Wy, hw_act, tw_act, bf_act, tf_act = calc_profile_properties(
            ptype=ptype,
            hw_in=float(hw),
            tw_in=float(tw),
            bf_in=float(bf),
            tf_in=float(tf),
            b=float(b_attached),
            t_deck=float(t_deck),
        )
        return {
            "ptype": ptype,
            "A_stiff_mm2": round(A_stiff, 2),
            "Area_total_mm2": round(Area, 2),
            "neutral_axis_z_mm": round(z, 2),
            "Iy_cm4": round(Iy * 1e-4, 2),
            "Wy_cm3": round(Wy, 2),
            "equivalent_profile": {
                "hw": round(hw_act, 1),
                "tw": round(tw_act, 1),
                "bf": round(bf_act, 1),
                "tf": round(tf_act, 1),
            },
        }

    def calc_bracket_arm_and_thickness(
        self,
        hstf: float = 240.0,
        section_modulus: float = 380.0,
        corrosion_margin: float = 1.5,
        connection_type: str = "c",
        bracket_reh: float = 235.0,
        location: str = "General",
        L: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算端部肘板净板厚、毛板厚及推荐臂长
        :param hstf: 骨材腹板高度 (mm)
        :param section_modulus: 骨材实际剖面模数 (cm³)
        :param corrosion_margin: 腐蚀裕量 (mm)
        :param connection_type: 连接形式 ('c' 或 'd')
        """
        cur_L = self.L if L is None else float(L)
        cur_hstf = float(kwargs.get("hw", kwargs.get("h_stiff", hstf)))
        cur_w = float(kwargs.get("W", kwargs.get("Wy", kwargs.get("sm", section_modulus))))

        # 1. 最小位置净厚度
        t_loc_min = minimum_location_thickness(cur_L, location) if minimum_location_thickness else (4.5 + 0.005 * cur_L)

        # 2. 预设臂长与几何
        min_arm = (1.8 if connection_type == "c" else 2.2) * cur_hstf
        lbkt = max(min_arm, 1.5 * cur_hstf + 50.0)

        geom = bracket_geometry(lbkt, cur_hstf, 1.0)
        cbkt, C_val = bracket_coefficients(geom, False)

        # 3. 屈曲厚度
        tb_buckling = bracket_buckling_thickness(geom.db, C_val, bracket_reh)

        # 4. 综合净厚度
        tb_net = max(t_loc_min, tb_buckling)

        # 5. 公式臂长
        formula_arm = formula_arm_length(cbkt, cur_w, tb_net)
        final_arm = max(min_arm, formula_arm)

        tb_gross_raw, tb_gross_rounded = required_gross_thickness(tb_net, corrosion_margin)

        return {
            "hstf": cur_hstf,
            "section_modulus": cur_w,
            "t_net": round(tb_net, 2),
            "t_gross": round(tb_gross_rounded, 2),
            "t_gross_raw": round(tb_gross_raw, 2),
            "t_buckling": round(tb_buckling, 2),
            "t_location_min": round(t_loc_min, 2),
            "min_connection_arm": round(min_arm, 1),
            "formula_arm": round(formula_arm, 1),
            "final_arm_lbkt": round(final_arm, 1),
        }

    def calc_wheel_loading(
        self,
        l: float = 2400.0,
        b_stiff: float = 800.0,
        Q: float = 30.0,
        n0: int = 2,
        a: float = 300.0,
        b: float = 150.0,
        ReH: float = 355.0,
        D: Optional[float] = None,
        state_cond: int = 2,
        az: float = 4.5,
        t_act: Optional[float] = None,
        bhw: Optional[float] = None,
        btw: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算车辆甲板车轮载荷下的规范需求模数与板厚，及自定义截面校核
        支持旧别名兼容: l_bdg_m, s_m / b_att_mm, P_wheel_kN, t_deck_mm, hw, tw
        """
        if get_deck_reqs is None or calc_actual_section_modulus is None:
            raise RuntimeError("wheel_loading_rules 模块未能成功载入")

        cur_D = self.D if D is None else float(D)

        # 兼容 l_bdg_m (m -> mm) 或直接传入 l (mm 或 m)
        l_raw = kwargs.get("l_bdg_m", l)
        cur_l = float(l_raw) * 1000.0 if float(l_raw) <= 50.0 else float(l_raw)

        # 兼容 s_m (m -> mm) / b_att_mm / spacing_b
        b_raw = kwargs.get("spacing_b", kwargs.get("s_m", kwargs.get("b_att_mm", b_stiff)))
        cur_b = float(b_raw) * 1000.0 if float(b_raw) <= 10.0 else float(b_raw)

        # 兼容 P_wheel_kN (kN -> t, 或直接对应轴荷 Q)
        q_raw = kwargs.get("P_wheel_kN", Q)
        cur_Q = float(q_raw)

        cur_t_act = t_act if t_act is not None else kwargs.get("t_deck_mm")
        cur_bhw = bhw if bhw is not None else kwargs.get("hw")
        cur_btw = btw if btw is not None else kwargs.get("tw")

        row = [cur_Q, int(n0), float(a), float(b)]

        par_base = {
            "alphaa": float(kwargs.get("alphaa", 1.0)),
            "betaa": float(kwargs.get("betaa", 1.0)),
            "Ca_max": float(kwargs.get("Ca_max", kwargs.get("ca_max", 0.8))),
            "alphas": float(kwargs.get("alphas", 1.0)),
            "betas": float(kwargs.get("betas", 1.0)),
            "Cs_max": float(kwargs.get("Cs_max", kwargs.get("cs_max", 0.85))),
            "sigmahg": float(kwargs.get("sigmahg", 0.0)),
            "ReH": float(ReH),
            "D": cur_D,
        }

        s_var = 1 if (str(state_cond) == "1" or "港内" in str(state_cond)) else 2
        g_val = 9.81
        req_pe, req_pa, req_u = get_deck_reqs(cur_l, cur_b, row, par_base, s_var, g_val, float(az))

        act_z = None
        is_compliant = None
        if cur_t_act is not None and cur_bhw is not None and cur_btw is not None and float(cur_bhw) > 0 and float(cur_btw) > 0:
            tc_plate = float(kwargs.get("tc_plate", kwargs.get("t_corr_plate", kwargs.get("t_corr", 0.0))))
            tc_stiff = float(kwargs.get("tc_stiff", kwargs.get("t_corr_stiff", 0.0)))
            act_z = calc_actual_section_modulus(float(cur_t_act), float(cur_bhw), float(cur_btw), cur_b, tc_plate=tc_plate, tc_stiff=tc_stiff)
            t_net = float(cur_t_act) - tc_plate
            is_compliant = (act_z >= req_u[0]) and (t_net >= req_u[1])

        return {
            "req_perp": {"Z": round(req_pe[0], 2), "t": round(req_pe[1], 2)},
            "req_para": {"Z": round(req_pa[0], 2), "t": round(req_pa[1], 2)},
            "req_gross": {"Z": round(req_u[0], 2), "t": round(req_u[1], 2)},
            "actual_section": {
                "t_act": cur_t_act,
                "bhw": cur_bhw,
                "btw": cur_btw,
                "tc_plate": float(kwargs.get("tc_plate", kwargs.get("t_corr", 0.0))),
                "tc_stiff": float(kwargs.get("tc_stiff", 0.0)),
                "Z_act": round(act_z, 2) if act_z is not None else None,
                "is_compliant": is_compliant,
            } if act_z is not None else None,
        }

    def calc_ship_acceleration_integrated(
        self,
        L: Optional[float] = None,
        B: Optional[float] = None,
        D: Optional[float] = None,
        T_sc: Optional[float] = None,
        x: float = 50.0,
        y: float = 5.0,
        z: float = 8.0,
        T_lc: Optional[float] = None,
        Delta: Optional[float] = None,
        Cb: Optional[float] = None,
        GM: Optional[float] = None,
        kr: Optional[float] = None,
        f_ps: float = 1.0,
        f_BK: float = 1.0,
        is_fatigue: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """计算空间任意坐标点 (x, y, z) 处的运动周期与包络加速度白盒结果"""
        cur_L = float(L if L is not None else self.L)
        cur_B = float(B if B is not None else self.B)
        cur_D = float(D if D is not None else self.D)
        cur_T_sc = float(T_sc if T_sc is not None else self.T_sc)
        cur_T_lc = float(T_lc if T_lc is not None else (self.T_lc or cur_T_sc))
        cur_Cb = float(Cb if Cb is not None else self.Cb)

        engine_temp = ShipCalcEngine(L=cur_L, B=cur_B, D=cur_D, T_sc=cur_T_sc, T_lc=cur_T_lc, Cb=cur_Cb)
        res = engine_temp.calc_acceleration(
            x=float(x), y=float(y), z=float(z), Delta=Delta,
            GM=GM, kr=kr, f_ps=float(f_ps), f_BK=float(f_BK), is_fatigue=bool(is_fatigue)
        )
        applied_gm = round(max((0.07 * cur_B) if (GM is None or float(GM) <= 0) else float(GM), 0.05 * cur_B), 3)
        applied_kr = round((0.39 * cur_B) if (kr is None or float(kr) <= 0) else float(kr), 3)

        return {
            "module": "全船空间点动态加速度校核 (DNV Pt.3 Ch.4 Sec.3)",
            "coordinates": {"x_m": x, "y_m": y, "z_m": z},
            "applied_parameters": {
                "GM_m": applied_gm,
                "kr_m": applied_kr,
                "f_BK": f_BK,
                "f_ps": f_ps
            },
            "motions": res.get("motions", {}),
            "cg_accelerations": res.get("cg_accelerations", {}),
            "envelope_accelerations": res.get("envelope", {}),
            "dnv_standard_formulas": {
                "T_theta_roll_period": "T_theta = (2.3 * pi * kr) / sqrt(g * GM) [规范经验系数 2.3*pi, Pt.3 Ch.4 Sec.3 [2.1.1]]",
                "theta_roll_angle": "theta = 9000 * (1.4 - 0.035 * T_theta) * fp * f_BK / ((1.15 * B + 55) * pi) [Pt.3 Ch.4 Sec.3 [2.1.1]]",
                "T_phi_pitch_period": "T_phi = sqrt(2 * pi * lambda_phi / g), lambda_phi = 0.6 * (1.0 + fT) * L [Pt.3 Ch.4 Sec.3 [2.1.2]]"
            }
        }

    def calc_bracket_design_integrated(
        self,
        hstf: float = 240.0,
        section_modulus: float = 380.0,
        corrosion_margin: float = 1.5,
        bracket_reh: float = 235.0,
        L: Optional[float] = None,
        connection_type: str = "c",
        location: str = "General",
        **kwargs
    ) -> Dict[str, Any]:
        """骨材端部支撑肘板推荐臂长与尺寸校核"""
        cur_L = float(L if L is not None else self.L)
        res = self.calc_bracket_arm_and_thickness(
            hstf=float(hstf), section_modulus=float(section_modulus),
            corrosion_margin=float(corrosion_margin), bracket_reh=float(bracket_reh),
            L=cur_L, connection_type=connection_type, location=location
        )
        return {
            "module": "骨材端部支撑肘板设计",
            "recommended_arm_length_mm": res.get("final_arm_lbkt"),
            "formula_arm_mm": res.get("formula_arm"),
            "t_net_mm": res.get("t_net"),
            "t_gross_req_mm": res.get("t_gross"),
            "t_buckling_req_mm": res.get("t_buckling"),
            "t_location_min_mm": res.get("t_location_min")
        }
