"""Small, auditable DNV rule functions used by the bracket solver."""

import math

from .bracket_models import BracketGeometry


EDGE_PROFILE_COEFFICIENTS = {
    "Angle, L2, L3 bars": (75.0, 12.0),
    "T-bars": (75.0, 12.0),
    "Bulb bars": (45.0, 0.0),
    "Flat bars": (22.0, 0.0),
}


def bracket_geometry(lbkt, hstf, extension_factor):
    """Build the Figure 4(c)/(d) effective straight-edge triangle.

    `lbkt` is the full rule arm measured from the supporting plating. The
    triangular free edge starts at the stiffener toe, so both effective legs
    are based on `lbkt - hstf`. `extension_factor` is the effective long/short
    leg ratio q.
    """
    if extension_factor < 1.0:
        raise ValueError(
            "The effective long/short leg ratio q must be at least 1.0."
        )
    if lbkt <= hstf:
        raise ValueError("lbkt must be greater than hstf.")

    support_arm = lbkt - hstf
    stiffener_extension = extension_factor * support_arm
    free_edge = math.hypot(support_arm, stiffener_extension)
    depth = support_arm * stiffener_extension / free_edge
    return BracketGeometry(
        lb=free_edge,
        db=depth,
        support_arm=support_arm,
        stiffener_extension=stiffener_extension,
    )


def bracket_coefficients(geometry, has_edge_reinforcement):
    """Return (cbkt, C) for the selected bracket free-edge state."""
    if has_edge_reinforcement:
        return 65.0, 70.0

    ratio = geometry.db / geometry.lb if geometry.lb else 0.0
    if not 0.25 <= ratio <= 1.0:
        raise ValueError(
            "The generated geometry does not satisfy "
            "0.25 <= db/lb <= 1.0."
        )
    return 70.0, 20.0 * ratio**2 + 16.0


def minimum_connection_arm(hstf, connection_type, smaller_to_primary=False):
    """Return the Figure 4 connection minimum arm length in mm."""
    factor = 1.8 if connection_type == "c" else 2.2
    if smaller_to_primary:
        factor = max(factor, 2.0)
    return factor * hstf


def minimum_location_thickness(rule_length, location):
    """Return Ch.6 Sec.3 Table 2 minimum net thickness in mm."""
    if rule_length <= 0:
        raise ValueError("Rule length L must be positive.")
    length_l1 = min(rule_length, 250.0)
    if "Tank/cargo" in location or "液舱" in location:
        return 4.5 + 0.01 * length_l1
    if "Specified deckhouse" in location or "上层建筑" in location:
        return 4.0
    return 4.5 + 0.005 * length_l1


def bracket_buckling_thickness(db, coefficient_c, bracket_reh):
    """Return the compression-buckling net thickness candidate in mm."""
    return db / coefficient_c * math.sqrt(bracket_reh / 235.0)


def formula_arm_length(cbkt, section_modulus, net_thickness):
    """Return lbkt,Z in mm."""
    return cbkt * math.sqrt(section_modulus / net_thickness)


def edge_web_height(reference_length, edge_reh, bracket_kind="end"):
    """Return Ch.8 Sec.2 [5.3.1] edge-length web height in mm."""
    if reference_length <= 0:
        raise ValueError("The effective bracket free-edge length must be positive.")
    if edge_reh <= 0:
        raise ValueError("Edge-stiffener ReH must be positive.")
    coefficient = 75.0 if bracket_kind == "end" else 50.0
    return max(
        50.0,
        coefficient
        * reference_length
        * math.sqrt(edge_reh / 235.0)
        * 1e-3,
    )


def end_bracket_edge_web_height_from_z(section_modulus):
    """Return Ch.3 Sec.6 [3.2.7] end-edge web height in mm."""
    if section_modulus <= 0:
        raise ValueError(
            "The design section modulus Z must be positive for the "
            "end-bracket edge-stiffener calculation."
        )
    return max(50.0, 45.0 * (1.0 + section_modulus / 2000.0))


def end_bracket_edge_web_height(
    section_modulus,
    free_edge_length,
    edge_reh,
):
    """Return the governing end-bracket edge-stiffener web height."""
    height_from_z = end_bracket_edge_web_height_from_z(section_modulus)
    height_from_free_edge = edge_web_height(
        reference_length=free_edge_length,
        edge_reh=edge_reh,
        bracket_kind="end",
    )
    return max(height_from_z, height_from_free_edge)


def edge_web_thickness(web_height, cw, edge_reh):
    """Return the edge-stiffener web net-thickness requirement in mm."""
    if cw <= 0:
        return 0.0
    return web_height / cw * math.sqrt(edge_reh / 235.0)


def edge_flange_thickness(flange_outstand, cf, edge_reh):
    """Return the edge-stiffener flange net-thickness requirement in mm."""
    if cf <= 0:
        return 0.0
    return flange_outstand / cf * math.sqrt(edge_reh / 235.0)


def round_up(value, increment):
    """Round a positive engineering dimension upward to an increment."""
    if increment <= 0:
        raise ValueError("Every rounding increment must be positive.")
    if value < 0:
        raise ValueError("A dimension to be rounded cannot be negative.")
    return math.ceil(value / increment - 1e-12) * increment


def required_gross_thickness(net_required, total_corrosion_addition):
    """Return DNV rule gross thickness before and after 0.5 mm rounding.

    DNV-RU-SHIP Pt.3 Ch.3 Sec.2 [1.2.1] defines:
        tgr,raw = min(t + tc, 1.25 t)
    Sec.2 [1.3.1] then rounds the rule requirement to the nearest 0.5 mm.
    Voluntary additions are intentionally excluded from both returned values.
    """
    if net_required <= 0:
        raise ValueError("Net required thickness must be positive.")
    if total_corrosion_addition < 0:
        raise ValueError("Total corrosion addition cannot be negative.")
    raw = min(
        net_required + total_corrosion_addition,
        1.25 * net_required,
    )
    rounded = math.floor(raw * 2.0 + 0.5 + 1e-12) / 2.0
    return raw, rounded
