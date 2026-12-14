"""Data models shared by the bracket calculator modules."""

from dataclasses import dataclass


@dataclass
class StiffenerInput:
    profile_type: int
    tp: float
    b: float
    hw_input: float
    tw_input: float
    bf_input: float
    tf_input: float


@dataclass
class MaterialInput:
    stiffener_reh: float
    bracket_reh: float
    edge_reh: float


@dataclass
class SectionProperties:
    hw: float
    tw: float
    bf: float
    tf: float
    area: float
    neutral_axis: float
    inertia: float
    section_modulus: float


@dataclass
class BracketGeometry:
    lb: float
    db: float
    support_arm: float
    stiffener_extension: float


@dataclass
class BracketResult:
    tb: float
    lbkt: float
    cbkt: float
    slenderness_coefficient: float
    initial_lbkt: float
    formula_lbkt: float
    minimum_size_lbkt: float
    minimum_location_thickness: float
    thickness_governing: str
    gross_thickness: float
    has_edge_reinforcement: bool
    edge_selection_reason: str


@dataclass
class EdgeStiffenerResult:
    hw_end: float
    hw_from_z: float
    hw_from_free_edge: float
    hw_governing: str
    tw_end: float
    tf_end: float
    needs_edge_stiffener: bool


@dataclass
class TrippingBracketResult:
    location: str
    flange_symmetry: str
    face_plate_width: float
    bracket_height: float
    spacing_coefficient: float
    maximum_table_spacing: float
    raw_spacing: float
    allowable_spacing: float
    minimum_arm_length: float
    rule_length_l1: float
    table_minimum_net_thickness: float
    plating_fraction_minimum_thickness: float
    minimum_net_thickness: float
    gross_thickness_before_rounding: float
    required_gross_thickness: float
    backing_bracket_required: bool
    bracket_side_flange_connection_required: bool
    opposite_side_flange_connection_required: bool


@dataclass
class TrippingEdgeStiffenerResult:
    web_height: float
    web_thickness: float
    flange_thickness: float


@dataclass
class RoundedDesignResult:
    lbkt: float
    support_arm: float
    stiffener_extension: float
    lb: float
    db: float
    cbkt: float
    coefficient_c: float
    required_net_thickness: float
    adopted_net_thickness: float
    adopted_gross_thickness: float
    formula_lbkt: float
    minimum_lbkt: float
    edge_hw_net: float
    edge_tw_net: float
    edge_tf_net: float
    edge_hw_gross: float
    edge_tw_gross: float
    has_edge_reinforcement: bool
    iterations: int
    overall_pass: bool
    check_summary: str
