from .bracket_models import SectionProperties, StiffenerInput
import math

def empty_section_properties():
    return SectionProperties(
        hw=0.0,
        tw=0.0,
        bf=0.0,
        tf=0.0,
        area=0.0,
        neutral_axis=0.0,
        inertia=0.0,
        section_modulus=0.0,
    )

def stiffener_height(stiffener: StiffenerInput):
    return stiffener.hw_input

def convert_profile_dimensions(stiffener: StiffenerInput):
    if stiffener.profile_type in (1, 2):  # Angle, L2, L3 bars, T-bars
        return (
            stiffener.hw_input,
            stiffener.tw_input,
            stiffener.bf_input,
            stiffener.tf_input,
        )
    elif stiffener.profile_type == 3:  # Bulb bars
        if stiffener.hw_input == 0 or stiffener.tw_input == 0:
            return 0.0, 0.0, 0.0, 0.0
        bhw = stiffener.hw_input
        btw = stiffener.tw_input
        hw = bhw - bhw / 9.2 + 2
        alpha = (
            1.1 + (120 - bhw) ** 2 / 3000
            if bhw <= 120
            else 1.0
        )
        bf = alpha * (btw + bhw / 6.7 - 2)
        tf = bhw / 9.2 - 2
        return hw, btw, bf, tf
    else:  # Flat bars
        return stiffener.hw_input, stiffener.tw_input, 0.0, 0.0

def calculate_net_section_properties(data: StiffenerInput):
    hw, tw, bf, tf = convert_profile_dimensions(data)
    b = data.b
    t_deck = data.tp
    
    A_stiff = hw * tw + bf * tf
    Area = A_stiff + b * t_deck
    
    if Area == 0:
        return empty_section_properties()
        
    z = (t_deck**2/2*b + tw*hw*(hw/2+t_deck) + bf*tf*(tf/2+hw+t_deck)) / Area
    Iy = (b*t_deck**3/12 + b*t_deck*(z-t_deck/2)**2) + (tw/12*hw**3 + hw*tw*(hw/2+t_deck-z)**2) + (bf*tf**3/12 + bf*tf*(tf/2+hw+t_deck-z)**2)
    
    y_bottom = z
    y_top = hw + t_deck + tf - z
    y_max = max(y_bottom, y_top)
    
    Wy = Iy / y_max * 1e-3 if y_max != 0 else 0
    
    return SectionProperties(
        hw=hw,
        tw=tw,
        bf=bf,
        tf=tf,
        area=Area,
        neutral_axis=z,
        inertia=Iy,
        section_modulus=Wy
    )
