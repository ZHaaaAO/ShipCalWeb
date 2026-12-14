"""
DNV 最小构件厚度与屈曲强度校核子引擎 (DNV Minimum Scantling & Buckling Engine Mixin)
=============================================================================
涵盖：外壳/舱壁板格最小厚度、PSM最小厚度、骨材最小厚度、PSM与骨材受压屈曲及腹板加强筋选型
"""

import math
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("DnvMinScantlingEngine")

try:
    from core.rules.dnv.min_thickness_calc import (
        calc_profile_properties,
        THICKNESS_DATA,
        PSM_DATA,
        STIFFENER_MIN_DATA,
    )
    from core.rules.dnv.stiffener_database import STIFFENER_DATA
except ImportError:
    calc_profile_properties = None
    THICKNESS_DATA = []
    PSM_DATA = []
    STIFFENER_MIN_DATA = []
    STIFFENER_DATA = {}


class DnvMinScantlingMixin:
    """DNV 最小构件尺寸与屈曲校核领域方法混入类"""

    def calc_min_thickness_plating(
        self,
        element: str = "Shell",
        location: str = "Keel",
        L: Optional[float] = None,
        k: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        根据 DNV 规范表格公式计算板格最小板厚 t_min = a + b * L2 * sqrt(k) (DNV Pt.3 Ch.6 Sec.3)
        其中 L2 = min(L, 300.0), 常数 a 不乘以 sqrt(k)
        """
        cur_L = self.L if L is None else float(L)
        cur_k = self.k if k is None else float(k)
        L2 = min(cur_L, 300.0)

        a_coef, b_coef = 4.5, 0.02
        found = False
        for row in THICKNESS_DATA:
            if row.get("Element") == element and (location in row.get("Location", "") or row.get("Location") == location):
                a_coef = row.get("a", 4.5)
                b_coef = row.get("b", 0.02)
                found = True
                break

        t_min = a_coef + b_coef * L2 * math.sqrt(cur_k)
        return {
            "element": element,
            "location": location,
            "L": cur_L,
            "L2": L2,
            "k": cur_k,
            "a": a_coef,
            "b": b_coef,
            "t_min": round(t_min, 3),
            "formula": f"t_min = {a_coef} + {b_coef} * {L2} * sqrt({cur_k}) = {round(t_min, 3)} mm",
            "matched_table": found,
        }

    def calc_min_thickness_psm(
        self,
        element_desc: str = "Floors in general",
        L: Optional[float] = None,
        k: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算主要支撑构件 (PSM) 最小板厚 t_min = a + b * L2 * sqrt(k) (DNV Pt.3 Ch.6 Sec.4 [3.1])
        其中 L2 = min(L, 300.0), 常数 a 不乘以 sqrt(k)
        """
        cur_L = self.L if L is None else float(L)
        cur_k = self.k if k is None else float(k)
        L2 = min(cur_L, 300.0)
        target_desc = kwargs.get("location", kwargs.get("element", element_desc))

        a_coef, b_coef = 4.5, 0.01
        found = False
        for row in PSM_DATA:
            if target_desc in row.get("Element", ""):
                a_coef = row.get("a", 4.5)
                b_coef = row.get("b", 0.01)
                found = True
                break

        t_min = a_coef + b_coef * L2 * math.sqrt(cur_k)
        return {
            "element": target_desc,
            "L": cur_L,
            "L2": L2,
            "k": cur_k,
            "a": a_coef,
            "b": b_coef,
            "t_min": round(t_min, 3),
            "formula": f"t_min = {a_coef} + {b_coef} * {L2} * sqrt({cur_k}) = {round(t_min, 3)} mm",
            "matched_table": found,
        }

    def calc_min_thickness_stiffener(
        self,
        location: str = "Other structure",
        L: Optional[float] = None,
        k: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        计算骨材及端部肘板最小板厚 t_min = a + b * L1 (DNV Pt.3 Ch.6 Sec.3)
        其中 L1 = min(L, 250.0)
        """
        cur_L = self.L if L is None else float(L)
        cur_k = self.k if k is None else float(k)
        L1 = min(cur_L, 250.0)

        a_coef, b_coef = 4.0, 0.01
        found = False
        for row in STIFFENER_MIN_DATA:
            if location in row.get("Location", "") or location in row.get("Element", ""):
                a_coef = row.get("a", 4.0)
                b_coef = row.get("b", 0.01)
                found = True
                break

        t_min = a_coef + b_coef * L1
        return {
            "location": location,
            "L": cur_L,
            "L1": L1,
            "k": cur_k,
            "a": a_coef,
            "b": b_coef,
            "t_min": round(t_min, 3),
            "formula": f"t_min = {a_coef} + {b_coef} * {L1} = {round(t_min, 3)} mm",
            "matched_table": found,
        }

    def calc_psm_buckling(
        self,
        sw: float = 850.0,
        ReH: float = 355.0,
        Cw: float = 100.0,
        ptype: str = "Angle, L2 and L3 bars",
        bf: float = 90.0,
        tf_act: Optional[float] = None,
        cf_cond: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算主要支撑构件 (PSM) 腹板与面板屈曲最小净厚度要求
        支持旧别名兼容: s_m (m -> mm), flange_type, b_f, t_f
        """
        sw_raw = kwargs.get("s_m", sw)
        cur_sw = float(sw_raw) * 1000.0 if float(sw_raw) <= 10.0 else float(sw_raw)
        cur_reh = float(kwargs.get("reh", ReH))
        cur_cw = 125.0 if "125" in str(Cw) else 100.0

        tw_req = (cur_sw / cur_cw) * math.sqrt(cur_reh / 235.0) if cur_cw > 0 and cur_reh > 0 else 0.0

        p_str = str(kwargs.get("flange_type", ptype))
        Cf = (22.0 if cf_cond else 12.0) if ("Angle" in p_str or "T-bar" in p_str or "角钢" in p_str or "T型钢" in p_str) else None

        cur_bf = float(kwargs.get("b_f", bf))
        tf_req = (cur_bf / Cf) * math.sqrt(cur_reh / 235.0) if (Cf is not None and cur_reh > 0) else 0.0

        tf_act_raw = tf_act if tf_act is not None else kwargs.get("t_f")
        tf_act_val = float(tf_act_raw) if tf_act_raw is not None else None
        tf_compliant = (tf_act_val >= tf_req) if (tf_act_val is not None and tf_req > 0) else None

        tw_act_raw = kwargs.get("t_mm", kwargs.get("tw_act"))
        tw_act_val = float(tw_act_raw) if tw_act_raw is not None else None
        tw_compliant = (tw_act_val >= tw_req) if (tw_act_val is not None and tw_req > 0) else None

        return {
            "tw_req": round(tw_req, 2),
            "tf_req": round(tf_req, 2) if Cf is not None else None,
            "Cw": cur_cw,
            "Cf": Cf,
            "tw_compliant": tw_compliant,
            "tf_compliant": tf_compliant,
            "has_flange_buckling": Cf is not None,
        }

    def calc_stiffener_buckling(
        self,
        hw: float = 220.0,
        ReH: float = 355.0,
        ptype: str = "Angle, L2 and L3 bars",
        bf: float = 90.0,
        tf_act: Optional[float] = None,
        cf_cond: bool = False,
        cw_cond: str = "Default (Cw=22)",
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算加强筋腹板与面板屈曲最小板厚要求
        支持旧别名兼容: h_w, profile_type, b_f, t_f, t_w
        """
        cur_hw = float(kwargs.get("h_w", hw))
        cur_reh = float(kwargs.get("reh", ReH))
        p_str = str(kwargs.get("profile_type", ptype))

        if "Flat" in p_str or "扁钢" in p_str:
            Cw = 26.0 if "26" in str(cw_cond) else (30.0 if "30" in str(cw_cond) else 22.0)
        elif "Bulb" in p_str or "球扁钢" in p_str:
            Cw = 45.0
        elif "Angle" in p_str or "角钢" in p_str or "T-bar" in p_str or "T型钢" in p_str:
            Cw = 75.0
        else:
            Cw = 75.0

        tw_req = (cur_hw / Cw) * math.sqrt(cur_reh / 235.0) if Cw > 0 and cur_reh > 0 else 0.0

        Cf = (22.0 if cf_cond else 12.0) if ("Angle" in p_str or "T-bar" in p_str or "角钢" in p_str or "T型钢" in p_str) else None
        cur_bf = float(kwargs.get("b_f", bf))
        tf_req = (cur_bf / Cf) * math.sqrt(cur_reh / 235.0) if (Cf is not None and cur_reh > 0) else 0.0

        tf_act_raw = tf_act if tf_act is not None else kwargs.get("t_f")
        tf_act_val = float(tf_act_raw) if tf_act_raw is not None else None
        tf_compliant = (tf_act_val >= tf_req) if (tf_act_val is not None and tf_req > 0) else None

        tw_act_raw = kwargs.get("t_w", kwargs.get("tw_act"))
        tw_act_val = float(tw_act_raw) if tw_act_raw is not None else None
        tw_compliant = (tw_act_val >= tw_req) if (tw_act_val is not None and tw_req > 0) else None

        return {
            "tw_req": round(tw_req, 2),
            "tf_req": round(tf_req, 2) if Cf is not None else None,
            "Cw": Cw,
            "Cf": Cf,
            "tw_compliant": tw_compliant,
            "tf_compliant": tf_compliant,
            "has_flange_buckling": Cf is not None,
        }

    def calc_stiffener_psm_web(
        self,
        arr: str = "A: 平行于PSM跨距 (Fitted along PSM span)",
        ReH: float = 355.0,
        l: float = 2.4,
        c: float = 0.72,
        s: float = 800.0,
        tw: float = 12.0,
        iter_ptype: str = "球扁钢 (HP Bulb)",
        iter_cf: bool = False,
        iter_cw: str = "Default (Cw=22)",
        manual_check: bool = False,
        manual_hw: float = 160.0,
        manual_tw: float = 8.0,
        manual_bf: float = 0.0,
        manual_tf: float = 0.0,
        **kwargs
    ) -> Dict[str, Any]:
        """
        计算 PSM 腹板加强筋要求惯性矩 Ist，并从标准型材库推荐最优型材规格或校核自定义规格
        支持旧别名兼容: web_stiffener_spacing_m, h_web_mm, t_web_mm, stiffener_type
        """
        if calc_profile_properties is None:
            raise RuntimeError("min_thickness_calc 模块未能成功载入")

        l_raw = kwargs.get("h_web_mm", l)
        cur_l = float(l_raw) / 1000.0 if float(l_raw) > 50.0 else float(l_raw)

        s_raw = kwargs.get("web_stiffener_spacing_m", s)
        cur_s = float(s_raw) * 1000.0 if float(s_raw) <= 10.0 else float(s_raw)

        cur_tw = float(kwargs.get("t_web_mm", tw))
        cur_reh = float(kwargs.get("reh", ReH))
        cur_c = float(c)

        ptype = str(kwargs.get("stiffener_type", iter_ptype))
        Cw, Cf = 75.0, None
        if "HP Bulb" in ptype or "球扁钢" in ptype:
            Cw, lib_key = 45.0, "HP"
        elif "Welded T" in ptype or "T型钢" in ptype:
            Cw, Cf, lib_key = 75.0, (22.0 if iter_cf else 12.0), "Welded T"
        else:
            Cw, lib_key = (26.0 if "26" in iter_cw else (30.0 if "30" in iter_cw else 22.0)), "FB"

        is_arr_A = str(arr).strip().startswith("A") or "平行" in str(arr)

        if manual_check:
            h_in, t_in = float(manual_hw), float(manual_tw)
            bf_in = 0.0 if lib_key in ["FB", "HP"] else float(manual_bf)
            tf_in = 0.0 if lib_key in ["FB", "HP"] else float(manual_tf)

            tw_req = (h_in / Cw) * math.sqrt(cur_reh / 235.0)
            tw_ok = (t_in >= tw_req)

            tf_ok = True
            tf_req = None
            if Cf is not None and bf_in > 0:
                bf_out = (bf_in - t_in) / 2.0
                tf_req = (bf_out / Cf) * math.sqrt(cur_reh / 235.0)
                tf_ok = (tf_in >= tf_req)

            _, Area_full, _, Iy_full, _, _, _, _, _ = calc_profile_properties(ptype, h_in, t_in, bf_in, tf_in, cur_s, cur_tw)
            Ist_act = Iy_full / 1e4
            Aeff = Area_full / 100.0

            if is_arr_A:
                Ist_req = cur_c * (cur_l ** 2) * Aeff * (cur_reh / 235.0)
            else:
                Ist_req = 1.14 * cur_l * (cur_s ** 2) * cur_tw * ((2.5 * 1000.0 * cur_l / cur_s) - (2.0 * cur_s / (1000.0 * cur_l))) * (cur_reh / 235.0) * 1e-5

            ist_ok = (Ist_act >= Ist_req)
            all_ok = tw_ok and tf_ok and ist_ok

            return {
                "manual_check": True,
                "is_compliant": all_ok,
                "Ist_act": round(Ist_act, 2),
                "Ist_req": round(Ist_req, 2),
                "tw_act": round(t_in, 2),
                "tw_req": round(tw_req, 2),
                "tw_compliant": tw_ok,
                "tf_compliant": tf_ok,
                "Ist_compliant": ist_ok,
            }

        # 迭代搜索最优型材
        profiles = sorted(
            STIFFENER_DATA.get(lib_key, []),
            key=lambda x: calc_profile_properties(ptype, x.get("hw", x.get("h", 0)), x.get("tw", 0), x.get("bf", 0), x.get("tf", 0), 0, 0)[0]
        )
        best_profile, best_Ist, best_Ist_req = None, 0.0, 0.0
        for prof in profiles:
            h = prof.get("hw") or prof.get("h", 0)
            t = prof.get("tw", 0)
            cur_bf = prof.get("bf", 0)
            cur_tf = prof.get("tf", 0)
            hw_for_calc = prof.get("hw", h - cur_tf) if "Welded T" in lib_key else h
            if t < (hw_for_calc / Cw) * math.sqrt(cur_reh / 235.0):
                continue
            if Cf is not None and cur_bf > 0 and cur_tf < (((cur_bf - t) / 2.0) / Cf) * math.sqrt(cur_reh / 235.0):
                continue
            _, Area_full, _, Iy_full, _, _, _, _, _ = calc_profile_properties(ptype, hw_for_calc, t, cur_bf, cur_tf, cur_s, cur_tw)
            if Area_full == 0:
                continue
            Ist_search = Iy_full / 1e4
            Aeff_search = Area_full / 100.0
            if is_arr_A:
                Ist_req_search = cur_c * (cur_l ** 2) * Aeff_search * (cur_reh / 235.0)
            else:
                Ist_req_search = 1.14 * cur_l * (cur_s ** 2) * cur_tw * ((2.5 * 1000.0 * cur_l / cur_s) - (2.0 * cur_s / (1000.0 * cur_l))) * (cur_reh / 235.0) * 1e-5
            if Ist_search >= Ist_req_search:
                best_profile, best_Ist, best_Ist_req = prof, Ist_search, Ist_req_search
                break

        rec_str = ""
        if best_profile:
            hw_p = best_profile.get("hw", best_profile.get("h", 0))
            tw_p = best_profile.get("tw", 0)
            bf_p = best_profile.get("bf", 0)
            tf_p = best_profile.get("tf", 0)
            rec_str = f"{ptype} {hw_p}x{tw_p}" + (f" x {bf_p}x{tf_p}" if bf_p > 0 else "")

        return {
            "manual_check": False,
            "recommended_profile": rec_str,
            "best_profile_dict": best_profile,
            "Ist_act": round(best_Ist, 2),
            "Ist_req": round(best_Ist_req, 2),
            "found_solution": best_profile is not None,
        }
