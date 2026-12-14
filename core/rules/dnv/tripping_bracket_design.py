"""Independent tripping-bracket workflow.

This module may reuse the same low-level edge-proportion formulas as the end
bracket, but it never reads end-bracket inputs or results.
"""

import math

from .bracket_models import (
    TrippingBracketResult,
    TrippingEdgeStiffenerResult,
)
from .dnv_bracket_rules import (
    edge_flange_thickness,
    edge_web_height,
    edge_web_thickness,
    required_gross_thickness,
)


TRIPPING_SPACING_TABLE = {
    ("Deck and bottom", "Symmetrical flange"): (0.020, 6.0),
    ("Deck and bottom", "Unsymmetrical flange"): (0.025, 6.0),
    ("Bulkheads and side", "Symmetrical flange"): (0.015, 5.0),
    ("Bulkheads and side", "Unsymmetrical flange"): (0.020, 5.0),
}


def calculate_allowable_spacing(
    location,
    flange_symmetry,
    face_plate_width,
):
    """Return (C, Sb-max, C*bf, allowable Sb) for DNV Table 4."""
    if face_plate_width <= 0:
        raise ValueError(
            "Primary supporting member face-plate width bf must be positive."
        )
    try:
        coefficient, sb_max = TRIPPING_SPACING_TABLE[
            (location, flange_symmetry)
        ]
    except KeyError as error:
        raise ValueError(
            "Select a valid primary supporting member location and "
            "flange arrangement."
        ) from error

    raw_spacing = coefficient * face_plate_width
    allowable_spacing = min(max(raw_spacing, 3.0), sb_max)
    return coefficient, sb_max, raw_spacing, allowable_spacing


def calculate_minimum_arm(bracket_height):
    """Return the DNV minimum tripping-bracket arm d = 0.38h in mm."""
    if bracket_height <= 0:
        raise ValueError("Tripping-bracket height h must be positive.")
    return 0.38 * bracket_height


def calculate_minimum_net_thickness(
    rule_length,
    attached_plating_required_net_thickness,
):
    """Return the two Ch.6 Sec.3 [2.1] candidates and governing net tb."""
    if rule_length <= 0:
        raise ValueError("Rule length L must be positive.")
    if attached_plating_required_net_thickness <= 0:
        raise ValueError(
            "Attached plating required net thickness must be positive."
        )
    length_l1 = min(rule_length, 250.0)
    table_minimum = 4.5 + 0.01 * length_l1
    plating_fraction_minimum = (
        0.4 * attached_plating_required_net_thickness
    )
    return (
        length_l1,
        table_minimum,
        plating_fraction_minimum,
        max(table_minimum, plating_fraction_minimum),
    )


def calculate_required_gross_thickness(
    minimum_net_thickness,
    total_corrosion_addition,
):
    """Return unrounded and 0.5 mm rounded DNV gross requirements."""
    return required_gross_thickness(
        minimum_net_thickness,
        total_corrosion_addition,
    )


def determine_backing_bracket_requirement(
    flange_symmetry,
    face_plate_width,
):
    """Apply Ch.3 Sec.6 [4.3.3]."""
    return (
        flange_symmetry == "Symmetrical flange"
        and face_plate_width > 400.0
    )


def determine_flange_connection_requirements(
    bracket_side_outstand,
    opposite_side_outstand,
):
    """Apply Ch.3 Sec.6 [4.3.4] to both sides of the PSM web."""
    if bracket_side_outstand < 0 or opposite_side_outstand < 0:
        raise ValueError("Flange outstand widths cannot be negative.")
    return (
        bracket_side_outstand > 180.0,
        opposite_side_outstand > 180.0,
    )


def determine_tripping_edge_requirement(
    effective_edge_length,
    net_web_thickness,
):
    """Return whether the current DNV 75tb free-edge limit is exceeded.

    The function is intentionally independent and is not yet called by the
    current Tripping Bracket page, which does not collect the required actual
    edge geometry and net thickness.
    """
    if effective_edge_length <= 0:
        raise ValueError("Effective tripping-bracket edge length must be positive.")
    if net_web_thickness <= 0:
        raise ValueError("Tripping-bracket net web thickness must be positive.")
    return effective_edge_length > 75.0 * net_web_thickness


def calculate_tripping_edge_stiffener(
    reference_length,
    edge_reh,
    cw,
    cf=0.0,
    flange_outstand=0.0,
):
    """Calculate a tripping-bracket edge stiffener from independent inputs.

    `reference_length` must be established from the tripping-bracket geometry.
    It must never be supplied from an end-bracket `lbkt`.
    """
    if reference_length <= 0:
        raise ValueError(
            "Tripping-bracket edge reference length must be positive."
        )
    if edge_reh <= 0:
        raise ValueError(
            "Tripping-bracket edge-stiffener ReH must be positive."
        )
    if cw <= 0:
        raise ValueError("Tripping-bracket edge-stiffener Cw must be positive.")
    if cf > 0 and flange_outstand <= 0:
        raise ValueError(
            "Flange outstand must be positive when Cf is specified."
        )

    web_height = edge_web_height(
        reference_length=reference_length,
        edge_reh=edge_reh,
        bracket_kind="tripping",
    )
    web_thickness = edge_web_thickness(web_height, cw, edge_reh)
    flange_thickness = edge_flange_thickness(
        flange_outstand,
        cf,
        edge_reh,
    )
    return TrippingEdgeStiffenerResult(
        web_height=web_height,
        web_thickness=web_thickness,
        flange_thickness=flange_thickness,
    )


def calculate_tripping_bracket(
    location,
    flange_symmetry,
    face_plate_width,
    bracket_height,
    rule_length,
    attached_plating_required_net_thickness,
    total_corrosion_addition,
    bracket_side_flange_outstand,
    opposite_side_flange_outstand,
):
    """Calculate independent tripping-bracket minimum requirements."""
    (
        coefficient,
        sb_max,
        raw_spacing,
        allowable_spacing,
    ) = calculate_allowable_spacing(
        location,
        flange_symmetry,
        face_plate_width,
    )
    minimum_arm_length = calculate_minimum_arm(bracket_height)
    (
        length_l1,
        table_minimum,
        plating_fraction_minimum,
        minimum_net_thickness,
    ) = calculate_minimum_net_thickness(
        rule_length,
        attached_plating_required_net_thickness,
    )
    (
        gross_before_rounding,
        required_gross_thickness,
    ) = calculate_required_gross_thickness(
        minimum_net_thickness,
        total_corrosion_addition,
    )
    backing_bracket_required = determine_backing_bracket_requirement(
        flange_symmetry,
        face_plate_width,
    )
    (
        bracket_side_connection_required,
        opposite_side_connection_required,
    ) = determine_flange_connection_requirements(
        bracket_side_flange_outstand,
        opposite_side_flange_outstand,
    )

    return TrippingBracketResult(
        location=location,
        flange_symmetry=flange_symmetry,
        face_plate_width=face_plate_width,
        bracket_height=bracket_height,
        spacing_coefficient=coefficient,
        maximum_table_spacing=sb_max,
        raw_spacing=raw_spacing,
        allowable_spacing=allowable_spacing,
        minimum_arm_length=minimum_arm_length,
        rule_length_l1=length_l1,
        table_minimum_net_thickness=table_minimum,
        plating_fraction_minimum_thickness=plating_fraction_minimum,
        minimum_net_thickness=minimum_net_thickness,
        gross_thickness_before_rounding=gross_before_rounding,
        required_gross_thickness=required_gross_thickness,
        backing_bracket_required=backing_bracket_required,
        bracket_side_flange_connection_required=(
            bracket_side_connection_required
        ),
        opposite_side_flange_connection_required=(
            opposite_side_connection_required
        ),
    )
