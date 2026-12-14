"""End-bracket solving, free-edge selection and edge-stiffener design."""

import math

from core.rules.dnv.bracket_models import BracketResult, EdgeStiffenerResult
from core.rules.dnv.dnv_bracket_rules import (
    bracket_buckling_thickness,
    end_bracket_edge_web_height,
    end_bracket_edge_web_height_from_z,
    edge_flange_thickness,
    edge_web_height,
    edge_web_thickness,
    formula_arm_length,
    required_gross_thickness,
)


class EndBracketDesignMixin:
    @staticmethod
    def validate_final_end_bracket_size(
        final_tb,
        thickness_candidates,
        final_lbkt,
        formula_lbkt,
        minimum_size_lbkt,
        tolerance=1e-9,
    ):
        """Validate final thickness and arm requirements independently."""
        failures = []

        if not math.isfinite(final_tb) or final_tb <= 0:
            failures.append(
                "Final required net bracket thickness tb is not positive "
                "and finite."
            )
        for name, required_thickness in thickness_candidates.items():
            if (
                not math.isfinite(required_thickness)
                or required_thickness <= 0
            ):
                failures.append(
                    f"Thickness candidate '{name}' is not positive and finite."
                )
            elif final_tb + tolerance < required_thickness:
                failures.append(
                    f"Final tb = {final_tb:.6f} mm is less than the "
                    f"'{name}' requirement = {required_thickness:.6f} mm."
                )

        required_lbkt = max(formula_lbkt, minimum_size_lbkt)
        if not math.isfinite(final_lbkt) or final_lbkt <= 0:
            failures.append(
                "Final required bracket arm lbkt is not positive and finite."
            )
        elif final_lbkt + tolerance < required_lbkt:
            failures.append(
                f"Final lbkt = {final_lbkt:.6f} mm is less than the "
                f"governing arm requirement = {required_lbkt:.6f} mm."
            )

        if failures:
            raise ValueError(
                "Final end-bracket size validation failed:\n- "
                + "\n- ".join(failures)
            )

        return {
            "thickness": True,
            "arm": True,
            "required_lbkt": required_lbkt,
        }

    def solve_end_bracket(
        self,
        data,
        section,
        material,
        has_edge_reinforcement,
    ):
        """Solve one complete bracket design for a fixed free-edge state."""
        design_section_modulus = self.section_modulus_for_bracket(section)

        minimum_size_lbkt = self.minimum_end_bracket_arm(data, section)
        minimum_location_tb = (
            self.minimum_end_bracket_location_thickness()
        )
        connection_type = self.end_connection_selector.get_connection_type()

        def values_at(lbkt):
            geometry = self.get_bracket_geometry(data, section, lbkt)
            cbkt, coefficient_c = self.select_bracket_coefficients(
                geometry,
                has_edge_reinforcement,
            )
            buckling_tb = bracket_buckling_thickness(
                geometry.db,
                coefficient_c,
                material.bracket_reh,
            )

            thickness_candidates = {
                "ship length / structural location": minimum_location_tb,
            }
            if self.apply_compression_buckling_var.get():
                thickness_candidates[
                    "compression buckling / bracket geometry"
                ] = buckling_tb
            # Fig. 4(d) is covered by the non-welded-web minimum tb >= tw.
            if connection_type == "d":
                thickness_candidates["stiffener web thickness tw"] = (
                    self.design_stiffener_web_thickness(section)
                )
            tb = max(thickness_candidates.values())
            governing_thickness = ", ".join(
                name
                for name, value in thickness_candidates.items()
                if abs(value - tb) <= 1e-6
            )
            if tb <= 0:
                raise ValueError("The calculated bracket thickness is not positive.")

            formula_lbkt = formula_arm_length(
                cbkt,
                design_section_modulus,
                tb,
            )
            return (
                geometry,
                cbkt,
                coefficient_c,
                tb,
                formula_lbkt,
                governing_thickness,
                thickness_candidates,
            )

        # If the connection minimum already satisfies the Z formula, it is
        # the solution. Otherwise solve the coupled geometry/thickness/arm
        # equation with a stable bisection search.
        low = minimum_size_lbkt
        low_values = values_at(low)
        if low_values[4] <= low:
            lbkt = low
        else:
            high = max(low * 1.5, low + 100.0)
            for _ in range(60):
                high_values = values_at(high)
                if high >= max(high_values[4], minimum_size_lbkt):
                    break
                high *= 1.5
            else:
                raise ValueError("Unable to bracket a converged lbkt solution.")

            for _ in range(80):
                middle = (low + high) / 2
                middle_values = values_at(middle)
                residual = middle - max(
                    middle_values[4],
                    minimum_size_lbkt,
                )
                if residual < 0:
                    low = middle
                else:
                    high = middle
                if high - low < 0.001:
                    break

            # Keep the compliant side of the final bracket. The lower bound
            # is known to be insufficient and the upper bound is known to
            # satisfy L >= max(lbkt,Z(L), lbkt,min).
            lbkt = high

        # Re-evaluate the selected value and enforce the final rule
        # inequality explicitly. This protects the result against numerical
        # tolerance and any future piecewise changes in the thickness logic.
        for _ in range(20):
            final_values = values_at(lbkt)
            final_required_lbkt = max(
                final_values[4],
                minimum_size_lbkt,
            )
            if lbkt + 1e-9 >= final_required_lbkt:
                break
            lbkt = max(
                final_required_lbkt,
                math.nextafter(lbkt, math.inf),
            )
        else:
            raise ValueError(
                "The converged lbkt does not satisfy the final requirement."
            )

        (
            geometry,
            cbkt,
            coefficient_c,
            tb,
            formula_lbkt,
            governing_thickness,
            thickness_candidates,
        ) = values_at(lbkt)

        # Bisection convergence primarily closes the arm equation. Perform
        # a separate final check so every applicable thickness candidate and
        # the governing arm requirement must both pass before results appear.
        self.validate_final_end_bracket_size(
            final_tb=tb,
            thickness_candidates=thickness_candidates,
            final_lbkt=lbkt,
            formula_lbkt=formula_lbkt,
            minimum_size_lbkt=minimum_size_lbkt,
        )

        _, rule_gross_thickness = required_gross_thickness(
            tb,
            max(0.0, self.get_val(self.corrosionAdditionEditField)),
        )

        bracket = BracketResult(
            tb=tb,
            lbkt=lbkt,
            cbkt=cbkt,
            slenderness_coefficient=coefficient_c,
            initial_lbkt=minimum_size_lbkt,
            formula_lbkt=formula_lbkt,
            minimum_size_lbkt=minimum_size_lbkt,
            minimum_location_thickness=minimum_location_tb,
            thickness_governing=governing_thickness,
            gross_thickness=rule_gross_thickness,
            has_edge_reinforcement=has_edge_reinforcement,
            edge_selection_reason="",
        )
        return bracket, geometry

    def select_end_bracket_free_edge(self, data, section, material):
        """Select the free-edge arrangement and return the final solution."""
        edge_mode = (
            self.get_canonical_bracket_edge()
            if hasattr(self, "get_canonical_bracket_edge")
            else self.bracket_edge_var.get()
        )
        connection_type = self.end_connection_selector.get_connection_type()
        if (
            connection_type == "d"
            and material.bracket_reh < material.stiffener_reh
        ):
            raise ValueError(
                "For connection (d), bracket ReH shall not be less than "
                "stiffener ReH."
            )

        if edge_mode == "Auto-select minimum arrangement":
            bracket, geometry = self.solve_end_bracket(
                data,
                section,
                material,
                has_edge_reinforcement=False,
            )
            if geometry.lb <= 75.0 * bracket.tb:
                bracket.edge_selection_reason = (
                    "Automatic selection: unstiffened edge satisfies "
                    "lb <= 75 tb."
                )
                return bracket, geometry

            bracket, geometry = self.solve_end_bracket(
                data,
                section,
                material,
                has_edge_reinforcement=True,
            )
            if material.edge_reh < material.bracket_reh:
                raise ValueError(
                    "Edge-stiffener ReH shall not be less than bracket ReH."
                )
            bracket.edge_selection_reason = (
                "Automatic selection: edge reinforcement adopted because "
                "the unstiffened solution had lb > 75 tb."
            )
            return bracket, geometry

        if edge_mode == "Unstiffened edge":
            bracket, geometry = self.solve_end_bracket(
                data,
                section,
                material,
                has_edge_reinforcement=False,
            )
            if geometry.lb > 75.0 * bracket.tb:
                raise ValueError(
                    "The unstiffened free edge does not satisfy "
                    "lb <= 75 tb. Select an edge stiffener/flanged edge "
                    "or use automatic selection."
                )
            bracket.edge_selection_reason = (
                "User-selected unstiffened edge satisfies lb <= 75 tb."
            )
            return bracket, geometry

        bracket, geometry = self.solve_end_bracket(
            data,
            section,
            material,
            has_edge_reinforcement=True,
        )
        if (
            edge_mode == "Welded edge stiffener"
            and material.edge_reh < material.bracket_reh
        ):
            raise ValueError(
                "Edge-stiffener ReH shall not be less than bracket ReH."
            )
        bracket.edge_selection_reason = (
            "Edge reinforcement explicitly selected by the user."
        )
        return bracket, geometry

    # ========================================================================
    # End-bracket welded edge-stiffener minimum dimensions
    # ========================================================================

    def calculate_end_edge_stiffener(
        self,
        bracket,
        geometry,
        section,
        material,
    ):
        edge_mode = (
            self.get_canonical_bracket_edge()
            if hasattr(self, "get_canonical_bracket_edge")
            else self.bracket_edge_var.get()
        )
        uses_welded_edge_stiffener = (
            bracket.has_edge_reinforcement
            and edge_mode != "Flanged / bent edge"
        )
        if not uses_welded_edge_stiffener:
            return EdgeStiffenerResult(
                hw_end=0.0,
                hw_from_z=0.0,
                hw_from_free_edge=0.0,
                hw_governing="not applicable",
                tw_end=0.0,
                tf_end=0.0,
                needs_edge_stiffener=False,
            )

        design_section_modulus = self.section_modulus_for_bracket(section)
        hw_from_z = end_bracket_edge_web_height_from_z(
            design_section_modulus
        )
        hw_from_free_edge = edge_web_height(
            reference_length=geometry.lb,
            edge_reh=material.edge_reh,
            bracket_kind="end",
        )
        hw_end = end_bracket_edge_web_height(
            section_modulus=design_section_modulus,
            free_edge_length=geometry.lb,
            edge_reh=material.edge_reh,
        )
        if hw_from_z > hw_from_free_edge + 1e-9:
            hw_governing = "section modulus Z (Ch.3 Sec.6 [3.2.7])"
        elif hw_from_free_edge > hw_from_z + 1e-9:
            hw_governing = "effective free-edge length lb (Ch.8 Sec.2 [5.3.1])"
        else:
            hw_governing = "both edge-web-height requirements"

        cw = self.get_val(self.CwEditField)
        cf = self.get_val(self.CfEditField)
        tw_edge = edge_web_thickness(hw_end, cw, material.edge_reh)

        bf_out = self.get_val(self.edgeBfOutEditField)
        if cf > 0 and bf_out <= 0:
            raise ValueError(
                "Edge flange outstand bf,out must be positive for an "
                "angle or T-bar edge stiffener."
            )
        tf_edge = edge_flange_thickness(
            bf_out,
            cf,
            material.edge_reh,
        )

        return EdgeStiffenerResult(
            hw_end=hw_end,
            hw_from_z=hw_from_z,
            hw_from_free_edge=hw_from_free_edge,
            hw_governing=hw_governing,
            tw_end=tw_edge,
            tf_end=tf_edge,
            needs_edge_stiffener=True,
        )
