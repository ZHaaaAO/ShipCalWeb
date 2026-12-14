import math 
import latexify

@latexify.function(use_math_symbols=True)
def calc_t_net(ka, b, a, P_pl, C_d, R_eH):
    return 0.0158 * ka * min(b, a) * math.sqrt(P_pl / (C_d * R_eH))

print(calc_t_net)