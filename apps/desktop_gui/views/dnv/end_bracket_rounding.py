"""Rounded adopted end-bracket dimensions and final verification."""

import math

from core.rules.dnv.bracket_models import BracketGeometry, RoundedDesignResult
from core.rules.dnv.dnv_bracket_rules import (
    bracket_buckling_thickness,
    edge_flange_thickness,
    edge_web_thickness,
    end_bracket_edge_web_height,
    formula_arm_length,
    required_gross_thickness,
    round_up,
)


class RoundedBracketDesignMixin:
    round_up_to_increment = staticmethod(round_up)

    def calculate_rounded_design(self, data, section, material, theoretical_bracket):
        """Generate rounded adopted dimensions and repeat all dependencies."""
        arm_inc = self.get_val(self.roundArmIncrementEntry)
        thick_inc = self.get_val(self.roundThicknessIncrementEntry)
        edge_h_inc = self.get_val(self.roundEdgeHeightIncrementEntry)
        edge_t_inc = self.get_val(self.roundEdgeThicknessIncrementEntry)

        for name, val in (
            ("Arm/dimension", arm_inc),
            ("Bracket thickness", thick_inc),
            ("Edge web-height", edge_h_inc),
            ("Edge thickness", edge_t_inc),
        ):
            if val <= 0:
                raise ValueError(f"{name} rounding increment must be positive.")

        design_z = self.section_modulus_for_bracket(section)
        minimum_lbkt = self.minimum_end_bracket_arm(data, section)
        minimum_location_tb = self.minimum_end_bracket_location_thickness()
        hstf = self.design_stiffener_height(data, section)
        connection_type = self.end_connection_selector.get_connection_type()
        extension_factor = self.get_val(self.stiffener_extension_factor_entry)
        if extension_factor < 1.0:
            raise ValueError("The effective long/short leg ratio q must be at least 1.0.")

        edge_mode = (
            self.get_canonical_bracket_edge()
            if hasattr(self, "get_canonical_bracket_edge")
            else self.bracket_edge_var.get()
        )
        has_edge_reinforcement = (
            False
            if edge_mode == "Auto-select minimum arrangement"
            else theoretical_bracket.has_edge_reinforcement
        )
        adopted_lbkt = round_up(theoretical_bracket.lbkt, arm_inc)
        previous_signature = None

        for iteration in range(1, 31):
            if adopted_lbkt <= hstf:
                raise ValueError("Rounded adopted lbkt must be greater than hstf.")

            support_arm = round_up(adopted_lbkt - hstf, arm_inc)
            adopted_lbkt = hstf + support_arm
            required_long_leg = extension_factor * support_arm
            stiffener_extension = round_up(required_long_leg, arm_inc)

            free_edge = math.hypot(support_arm, stiffener_extension)
            bracket_depth = support_arm * stiffener_extension / free_edge
            rounded_geometry = BracketGeometry(
                lb=free_edge,
                db=bracket_depth,
                support_arm=support_arm,
                stiffener_extension=stiffener_extension,
            )

            try:
                cbkt, coefficient_c = self.select_bracket_coefficients(
                    rounded_geometry, has_edge_reinforcement
                )
            except ValueError:
                if edge_mode == "Auto-select minimum arrangement" and not has_edge_reinforcement:
                    has_edge_reinforcement = True
                    previous_signature = None
                    continue
                raise

            # 复用 dnv_bracket_rules 标准函数计算各项厚度候选值
            thickness_candidates = {"location": minimum_location_tb}
            if self.apply_compression_buckling_var.get():
                thickness_candidates["buckling"] = bracket_buckling_thickness(
                    bracket_depth, coefficient_c, material.bracket_reh
                )
            if connection_type == "d":
                thickness_candidates["stiffener web"] = self.design_stiffener_web_thickness(section)

            required_net_tb = max(thickness_candidates.values())
            adopted_net_tb = round_up(required_net_tb, thick_inc)

            formula_lbkt = formula_arm_length(cbkt, design_z, adopted_net_tb)
            required_lbkt = max(formula_lbkt, minimum_lbkt)
            if adopted_lbkt + 1e-9 < required_lbkt:
                adopted_lbkt = round_up(required_lbkt, arm_inc)
                previous_signature = None
                continue

            if not has_edge_reinforcement and free_edge > 75.0 * adopted_net_tb:
                if edge_mode == "Auto-select minimum arrangement":
                    if material.edge_reh < material.bracket_reh:
                        raise ValueError("Edge-stiffener ReH shall not be less than bracket ReH.")
                    has_edge_reinforcement = True
                    previous_signature = None
                    continue
                raise ValueError("The rounded unstiffened free edge does not satisfy lb <= 75 tb.")

            _, rule_gross_tb = required_gross_thickness(
                adopted_net_tb, max(0.0, self.get_val(self.corrosionAdditionEditField))
            )
            voluntary_reserve = max(0.0, self.get_val(self.thicknessReserveEditField))
            adopted_gross_tb = round_up(rule_gross_tb + voluntary_reserve, thick_inc)

            uses_welded_edge = has_edge_reinforcement and edge_mode != "Flanged / bent edge"
            edge_hw_net = edge_tw_net = edge_tf_net = edge_hw_gross = edge_tw_gross = 0.0

            if uses_welded_edge:
                cw = self.get_val(self.CwEditField)
                if cw <= 0:
                    raise ValueError("Edge-stiffener coefficient Cw must be positive.")

                edge_hw_req = end_bracket_edge_web_height(design_z, free_edge, material.edge_reh)
                edge_hw_net = round_up(edge_hw_req, edge_h_inc)
                edge_tw_net = round_up(
                    edge_web_thickness(edge_hw_net, cw, material.edge_reh), edge_t_inc
                )

                cf = self.get_val(self.CfEditField)
                bf_out = self.get_val(self.edgeBfOutEditField)
                if cf > 0:
                    if bf_out <= 0:
                        raise ValueError(
                            "Edge flange outstand bf,out must be positive for an angle or T-bar edge stiffener."
                        )
                    edge_tf_net = round_up(
                        edge_flange_thickness(bf_out, cf, material.edge_reh), edge_t_inc
                    )

                edge_tc = max(0.0, self.get_val(self.edgeCorrosionAdditionEditField))
                edge_hw_gross = edge_hw_net
                edge_tw_gross = round_up(edge_tw_net + edge_tc, edge_t_inc)

            checks = {
                "arm": adopted_lbkt + 1e-9 >= required_lbkt,
                "extension": stiffener_extension + 1e-9 >= required_long_leg,
                "thickness": adopted_net_tb + 1e-9 >= required_net_tb,
                "free edge": has_edge_reinforcement or free_edge <= 75.0 * adopted_net_tb + 1e-9,
                "bracket material": connection_type != "d" or material.bracket_reh >= material.stiffener_reh,
                "edge material": not uses_welded_edge or material.edge_reh >= material.bracket_reh,
            }
            signature = (
                adopted_lbkt, stiffener_extension, adopted_net_tb, adopted_gross_tb,
                has_edge_reinforcement, edge_hw_net, edge_tw_net, edge_tf_net,
            )
            if signature != previous_signature:
                previous_signature = signature
                continue

            check_summary = "; ".join(f"{k}: {'PASS' if v else 'FAIL'}" for k, v in checks.items())
            overall_pass = all(checks.values())
            if not overall_pass:
                raise ValueError("Rounded adopted dimensions did not pass every check: " + check_summary)

            return RoundedDesignResult(
                lbkt=adopted_lbkt,
                support_arm=support_arm,
                stiffener_extension=stiffener_extension,
                lb=free_edge,
                db=bracket_depth,
                cbkt=cbkt,
                coefficient_c=coefficient_c,
                required_net_thickness=required_net_tb,
                adopted_net_thickness=adopted_net_tb,
                adopted_gross_thickness=adopted_gross_tb,
                formula_lbkt=formula_lbkt,
                minimum_lbkt=minimum_lbkt,
                edge_hw_net=edge_hw_net,
                edge_tw_net=edge_tw_net,
                edge_tf_net=edge_tf_net,
                edge_hw_gross=edge_hw_gross,
                edge_tw_gross=edge_tw_gross,
                has_edge_reinforcement=has_edge_reinforcement,
                iterations=iteration,
                overall_pass=overall_pass,
                check_summary=check_summary,
            )

        raise ValueError("Rounded adopted dimensions did not stabilize within 30 iterations.")