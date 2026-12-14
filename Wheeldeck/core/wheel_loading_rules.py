# -*- coding: utf-8 -*-
"""
DNV-RU-SHIP Pt.3 Ch.10 Sec.5 车辆与车轮载荷甲板规范计算与骨材寻优算法
Wheel Loading and Vehicle Deck Scantling Optimization Rules
"""
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Any, Optional, Callable
import numpy as np


# ============================================================================
# 1. 标准标准球扁钢 (HP Bulb Flats) 规格库
# ============================================================================
STANDARD_HP_BULBS = np.array([
    [100, 6], [100, 7], [100, 8],
    [120, 6], [120, 7], [120, 8],
    [140, 7], [140, 8], [140, 9],
    [160, 7], [160, 8], [160, 9],
    [180, 8], [180, 9], [180, 10],
    [200, 9], [200, 10], [200, 11.5],
    [220, 10], [220, 11.5],
    [240, 10], [240, 11], [240, 12],
    [260, 10], [260, 11], [260, 12],
    [280, 11], [280, 12],
    [300, 11], [300, 12], [300, 13],
    [320, 12], [320, 13]
], dtype=float)


def round_quarter(x):
    """向上/四舍五入取整至 0.5 mm 规范板厚档位"""
    return np.round(np.asarray(x, dtype=float) * 2.0) / 2.0


def calc_mass(t: float, A_stiff: float, b: float, D: float) -> float:
    """
    计算单位船长甲板纵向构件总质量 (kg/m)
    参数:
        t: 甲板板厚 (mm)
        A_stiff: 单根骨材截面积 (mm²)
        b: 骨材间距 (mm)
        D: 甲板计算宽度 (m)
    """
    num = np.floor(D * 1000.0 / b)
    mass = (A_stiff * 7850.0 * 1e-6 * num) + (D * 1000.0 * t * 7850.0 * 1e-6)
    return float(mass)


def calc_hp_equivalent_angle(bhw: float, btw: float) -> Tuple[float, float, float, float]:
    """
    根据 DNV-RU-SHIP Pt.3 Ch.3 Sec.1 [3.2.3] 将标准球扁钢(HP Bulb Flats)等效为角钢 (Angle)
    返回毛尺寸:
        hw: 等效腹板高度 (mm)
        tw: 等效腹板厚度 (mm)
        bf: 等效面板宽度 (mm)
        tf: 等效面板厚度 (mm)
    """
    if bhw <= 0.0 or btw <= 0.0:
        return 0.0, 0.0, 0.0, 0.0
    hw = bhw - bhw / 9.2 + 2.0
    alpha = 1.1 + (120.0 - bhw) ** 2 / 3000.0 if bhw <= 120.0 else 1.0
    bf = alpha * (btw + bhw / 6.7 - 2.0)
    tf = bhw / 9.2 - 2.0
    tw = btw
    return float(hw), float(tw), float(bf), float(tf)


def calc_hp_area(bhw: float, btw: float) -> float:
    """
    计算标准球扁钢(HP Bulb Flats)等效角钢后的公称截面积 A_stiff (mm²)
    """
    hw, tw, bf, tf = calc_hp_equivalent_angle(bhw, btw)
    return float(hw * tw + bf * tf)


def calc_actual_section_modulus(
    t_deck: float,
    bhw: float,
    btw: float,
    b: float,
    tc_plate: float = 0.0,
    tc_stiff: float = 0.0
) -> float:
    """
    计算球扁钢(等效为角钢)与附连带板组合截面的实际弹性剖面模数 Wy (cm³)。
    若传入腐蚀余量 tc_plate 与 tc_stiff，则将板厚和等效角钢厚度扣除各自腐蚀余量后计算净剖面模数。
    参数:
        t_deck: 甲板带板毛厚度 (mm)
        bhw: 球扁钢公称高度 (mm)
        btw: 球扁钢腹板公称厚度 (mm)
        b: 附连带板计算宽度 (mm)
        tc_plate: 板厚腐蚀余量 (mm)
        tc_stiff: 骨材腐蚀余量 (mm)
    返回:
        Wy: 扣除腐蚀后的净截面抵抗矩 (cm³)
    """
    hw, tw, bf, tf = calc_hp_equivalent_angle(bhw, btw)
    if hw <= 0.0 or tw <= 0.0:
        return 0.0

    t_deck_net = t_deck - tc_plate
    tw_net = tw - tc_stiff
    tf_net = tf - tc_stiff

    if t_deck_net <= 0.0 or tw_net <= 0.0 or tf_net <= 0.0:
        return 0.0

    A_stiff_net = hw * tw_net + bf * tf_net
    Area_net = A_stiff_net + b * t_deck_net

    if Area_net <= 0.0:
        return 0.0

    z = (t_deck_net ** 2 / 2.0 * b + tw_net * hw * (hw / 2.0 + t_deck_net) + bf * tf_net * (tf_net / 2.0 + hw + t_deck_net)) / Area_net
    Iy = (
        (b * t_deck_net ** 3 / 12.0 + b * t_deck_net * (z - t_deck_net / 2.0) ** 2)
        + (tw_net / 12.0 * hw ** 3 + hw * tw_net * (hw / 2.0 + t_deck_net - z) ** 2)
        + (bf * tf_net ** 3 / 12.0 + bf * tf_net * (tf_net / 2.0 + hw + t_deck_net - z) ** 2)
    )

    y_bottom = z
    y_top = hw + t_deck_net + tf_net - z
    y_max = max(y_bottom, y_top)

    Wy = (Iy / y_max) * 1e-3 if y_max != 0 else 0.0
    return float(Wy)


def get_deck_reqs(l: float, b: float, row: List[float], par_base: dict, state_var: int, g_val: float, az: float):
    """
    按照 DNV-RU-SHIP-Pt3-Ch10-Sec5 计算单层甲板车轮载荷下的规范需求:
    参数:
        l: 骨材跨距 (mm)
        b: 骨材间距 (mm)
        row: [Q (t), n0_val (个), a10 (mm), b10 (mm)]
        par_base: 规范应力折减与材料参数字典
        state_var: 1=At Harbour(港内工况), 2=At Seas(海上工况)
        g_val: 重力加速度 (m/s²)
        az: 海浪垂向加速度 (m/s²)
    返回:
        (Z_pe, t_pe): 垂直布置要求的模数(cm³)与最小板厚(mm)
        (Z_pa, t_pa): 平行布置要求的模数(cm³)与最小板厚(mm)
        (Z_u, t_u): 包络控制需求 max(Z), max(t)
    """
    Q, n0_val, a10, b10 = float(row[0]), float(row[1]), float(row[2]), float(row[3])
    if Q <= 0 or n0_val <= 0 or a10 <= 0 or b10 <= 0 or l <= 0 or b <= 0:
        return (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)

    # 提取单行专用强度与应力参数，若无则回退至 par_base
    if len(row) >= 13:
        ReH = float(row[4])
        sigmahg = float(row[5])
        alphas = float(row[6])
        betas = float(row[7])
        Cs_max = float(row[8])
        alphaa = float(row[9])
        betaa = float(row[10])
        Ca_max = float(row[11])
        cur_az = float(row[12])
    else:
        ReH = float(par_base['ReH'])
        sigmahg = float(par_base['sigmahg'])
        alphas = float(par_base['alphas'])
        betas = float(par_base['betas'])
        Cs_max = float(par_base['Cs_max'])
        alphaa = float(par_base['alphaa'])
        betaa = float(par_base['betaa'])
        Ca_max = float(par_base['Ca_max'])
        cur_az = float(az)

    # 1. 设计轮印载荷压强 P (N/m² 或 Pa)
    if state_var == 1:
        P = (Q / n0_val / a10 / b10 * (g_val + 3.0 / np.sqrt(Q)) * 1e6)
    else:
        P = (Q / n0_val / a10 / b10 * (g_val + cur_az) * 1e6)

    def calc_req(a1_val: float, b1_val: float):
        kZ = 1.0
        ratio_b = b1_val / b
        if 0.6 < ratio_b <= 1.0:
            kZ = (1.15 - 0.25 * ratio_b)
        elif 1.0 < ratio_b < 3.4:
            kZ = (1.15 - 0.25 * ratio_b) * ratio_b

        c_val = b if b1_val > b else b1_val
        d_val = a1_val if a1_val < l else l

        ratio = a1_val / l
        if ratio <= 1.0:
            m = 38.0 / (ratio ** 2 - 4.7 * ratio + 6.5)
        elif 1.0 < ratio <= 1.2:
            m1 = 38.0 / (1.0 ** 2 - 4.7 * 1.0 + 6.5)
            m12 = 87.0 / (1.2 ** 2 * (1.2 ** 2 - 6.3 * 1.2 + 10.9))
            k1 = (m12 - m1) / 0.2
            k2 = m1 - k1 * 1.0
            m = k1 * ratio + k2
        elif 1.2 < ratio <= 2.5:
            m = 87.0 / (ratio ** 2 * (ratio ** 2 - 6.3 * ratio + 10.9))
        elif 2.5 < ratio <= 3.5:
            m1 = 87.0 / (2.5 ** 2 * (2.5 ** 2 - 6.3 * 2.5 + 10.9))
            k1 = (12.0 - m1) / 1.0
            k2 = 12.0 - k1 * 3.5
            m = k1 * ratio + k2
        else:
            m = 12.0

        Cs = betas - alphas * (abs(sigmahg) / ReH)
        Cs = np.clip(Cs, 1e-5, Cs_max)

        Z_val = P * kZ * c_val * d_val * l / m / Cs / ReH * 1e-6

        alphap = min(1.0, 1.2 - b / (2.1 * l))
        kw = 1.0 if a1_val >= 1.94 * b else (1.3 - 4.2 / ((a1_val / b + 1.8) ** 2))
        m_t = 13.57 if b1_val > b else (38.0 / ((b1_val / b) ** 2 - 4.7 * (b1_val / b) + 6.5))

        Ca = betaa - alphaa * abs(sigmahg) / ReH
        Ca = np.clip(Ca, 1e-5, Ca_max)

        t_min_val = round_quarter(
            77.4 * alphap * np.sqrt(kw * c_val * b * P) / np.sqrt(m_t * Ca * ReH) * 1e-3
        )
        return float(Z_val), float(t_min_val)

    Z_pe, t_pe = calc_req(a10, b10)
    Z_pa, t_pa = calc_req(b10, a10)

    return (Z_pe, t_pe), (Z_pa, t_pa), (max(Z_pe, Z_pa), max(t_pe, t_pa))


def stiffener_search(
    Z: float,
    t_min: float,
    l: float,
    b: float,
    par_base: dict,
    stn: np.ndarray = STANDARD_HP_BULBS
):
    """
    遍历标准球扁钢型材库与可能毛板厚，寻找满足要求 Z_req 与 t_min 的最轻结构方案 (最小重量寻优)。
    计算逻辑:
        1. 将标准球扁钢规格等效为角钢 (Angle: hw, tw, bf, tf)
        2. 将候选毛板厚与等效角钢厚度扣除各自的腐蚀余量 (tc_plate, tc_stiff)
        3. 计算扣除腐蚀后的净剖面模数 Wy_net，与规范要求 Z 比较校核
        4. 同时校核净板厚 t_net >= t_min
        5. 满足校核前提下，以构件实际毛尺寸计算结构总重量 (calc_mass) 并寻优最小值
    返回:
        best_local_mass: 最佳方案单位总重量 (kg/m, 毛重)
        opt_t: 最佳推荐毛板厚 (mm)
        opt_height: 最佳球扁钢公称高度 bhw (mm)
        opt_thickness: 最佳球扁钢腹板公称厚度 btw (mm)
        opt_inertia: 是否成功匹配到合格规格 (1=成功, 0=无解)
    """
    best_local_mass = np.inf
    opt_height, opt_thickness = 0.0, 0.0
    opt_inertia = 0
    D = par_base['D']

    tc_plate = float(par_base.get('tc_plate', par_base.get('t_corr_plate', par_base.get('t_corr', 1.5))))
    tc_stiff = float(par_base.get('tc_stiff', par_base.get('t_corr_stiff', 1.0)))

    # 规范最小毛板厚: 净厚度 t_min 加上板腐蚀余量 tc_plate，圆整至 0.5 mm 档位
    t_gross_min = round_quarter(t_min + tc_plate)
    if t_gross_min - tc_plate < t_min - 1e-6:
        t_gross_min += 0.5
    opt_t = t_gross_min

    for t_gross in np.arange(t_gross_min, t_gross_min + 10.5, 0.5):
        t_net = t_gross - tc_plate
        if t_net < t_min - 1e-6:
            continue

        for i in range(stn.shape[0]):
            bhw, btw = stn[i, 0], stn[i, 1]
            hw, tw, bf, tf = calc_hp_equivalent_angle(bhw, btw)
            A_stiff_gross = hw * tw + bf * tf

            tw_net = tw - tc_stiff
            tf_net = tf - tc_stiff
            if tw_net <= 0.0 or tf_net <= 0.0:
                continue

            # 扣除腐蚀后的净截面几何与模数计算
            A_stiff_net = hw * tw_net + bf * tf_net
            A_net = A_stiff_net + b * t_net
            if A_net <= 0.0:
                continue

            z_net = (t_net ** 2 / 2.0 * b + tw_net * hw * (hw / 2.0 + t_net) + bf * tf_net * (tf_net / 2.0 + hw + t_net)) / A_net
            Iy_net = (
                (b * t_net ** 3 / 12.0 + b * t_net * (z_net - t_net / 2.0) ** 2)
                + (tw_net / 12.0 * hw ** 3 + hw * tw_net * (hw / 2.0 + t_net - z_net) ** 2)
                + (bf * tf_net ** 3 / 12.0 + bf * tf_net * (tf_net / 2.0 + hw + t_net - z_net) ** 2)
            )

            y_max = max(z_net, hw + t_net + tf_net - z_net)
            Wy_net = (Iy_net / y_max) * 1e-3 if y_max != 0 else 0.0

            if Wy_net >= Z:
                # 构件毛重 (实际采购与结构重量)
                current_mass = calc_mass(t_gross, A_stiff_gross, b, D)
                if current_mass < best_local_mass:
                    best_local_mass = current_mass
                    opt_t = t_gross
                    opt_height, opt_thickness = bhw, btw
                    opt_inertia = 1

    if opt_inertia == 0:
        return np.inf, t_gross_min, 0.0, 0.0, 0

    return float(best_local_mass), float(opt_t), float(opt_height), float(opt_thickness), opt_inertia


def fitness_multi_deck(
    sol: np.ndarray,
    table_data: np.ndarray,
    par_base: dict,
    state_var: int,
    g_val: float,
    az: float,
    stn: np.ndarray = STANDARD_HP_BULBS
):
    """评估某组 (l, b) 跨长与间距在所有甲板车轮载荷下的综合总重与适应度 (支持多工况同甲板包络)"""
    l, b = sol[0], sol[1]
    has_deck_id = (table_data.ndim == 2 and table_data.shape[1] >= 14)

    deck_groups = {}
    for idx, row in enumerate(table_data):
        gid = int(row[13]) if has_deck_id else idx
        _, _, req_u = get_deck_reqs(l, b, row, par_base, state_var, g_val, az)
        if gid not in deck_groups:
            deck_groups[gid] = {'Z_u': req_u[0], 't_u': req_u[1]}
        else:
            if req_u[0] > deck_groups[gid]['Z_u']:
                deck_groups[gid]['Z_u'] = req_u[0]
            if req_u[1] > deck_groups[gid]['t_u']:
                deck_groups[gid]['t_u'] = req_u[1]

    total_mass = 0.0
    valid = True

    for gid, req in deck_groups.items():
        mass, _, _, _, inertia = stiffener_search(req['Z_u'], req['t_u'], l, b, par_base, stn)
        if inertia == 0 or mass == np.inf:
            valid = False
            break
        total_mass += mass

    fit_val = 1.0 / total_mass if valid and total_mass > 0 else 0.0
    total_mass_out = total_mass if valid else np.inf
    return total_mass_out, fit_val


def snap_to_step(val: float, step_val: float, min_val: float, max_val: float) -> float:
    val = np.round(val / step_val) * step_val
    return float(np.clip(val, min_val, max_val))


def update_hof(hof: np.ndarray, valid_pop: np.ndarray, max_cands: int = 10) -> np.ndarray:
    """维护优化名人堂 (Hall of Fame) 前 10 组最优唯一解"""
    combined = np.vstack((hof, valid_pop)) if len(hof) > 0 else valid_pop
    if len(combined) == 0:
        return combined

    combined = combined[np.argsort(combined[:, 3])[::-1]]

    unique_cands = []
    seen_keys = set()
    for row in combined:
        l, b = row[0], row[1]
        key = b if l >= 2.1 * b else (l, b)
        if key not in seen_keys:
            seen_keys.add(key)
            unique_cands.append(row)
        if len(unique_cands) >= max_cands:
            break
    return np.array(unique_cands) if unique_cands else np.empty((0, 4))


def run_ga_unified(
    bounds: np.ndarray,
    table_data: np.ndarray,
    par_base: dict,
    state_var: int,
    g_val: float,
    az: float,
    initpop: np.ndarray,
    gen_max: int,
    stn: np.ndarray = STANDARD_HP_BULBS,
    step: Tuple[float, float] = (10.0, 5.0),
    progress_callback: Optional[Callable[[int, int, float], None]] = None
):
    """
    遗传算法核心循环: 迭代寻优最优骨材跨距 l 与间距 b
    """
    pop_size = initpop.shape[0]
    startPop = initpop.copy()

    hof = np.empty((0, 4))
    history = {'gen': [], 'best_mass': [], 'avg_mass': []}

    for gen in range(1, gen_max + 1):
        valid_pop = startPop[startPop[:, 3] > 0]
        valid_pop = valid_pop[np.argsort(valid_pop[:, 3])[::-1]]

        hof = update_hof(hof, valid_pop)

        if len(valid_pop) > 0:
            history['gen'].append(gen)
            history['best_mass'].append(float(valid_pop[0, 2]))
            history['avg_mass'].append(float(np.mean(valid_pop[:, 2])))
        else:
            history['gen'].append(gen)
            history['best_mass'].append(0.0)
            history['avg_mass'].append(0.0)

        if progress_callback:
            best_m = history['best_mass'][-1] if history['best_mass'] else 0.0
            progress_callback(gen, gen_max, best_m)

        elite_num = max(1, int(pop_size * 0.05))
        endPop = np.zeros_like(startPop)
        endPop[:elite_num] = startPop[np.argsort(startPop[:, 3])[::-1]][:elite_num].copy()

        def tournament_selection():
            candidates = np.random.choice(pop_size, size=3, replace=False)
            best_cand = candidates[np.argmax(startPop[candidates, 3])]
            return startPop[best_cand].copy()

        for i in range(elite_num, pop_size):
            if np.random.rand() < 0.8:
                p1, p2 = tournament_selection(), tournament_selection()
                a = np.random.rand()
                child = p1.copy()
                child[0:2] = p1[0:2] * a + p2[0:2] * (1.0 - a)
            else:
                child = tournament_selection()

            if np.random.rand() < 0.15:
                mut_scale = 1.0 - (gen / gen_max) ** 1.5
                child[0] += np.random.uniform(
                    -(bounds[0, 1] - bounds[0, 0]) * 0.15 * mut_scale,
                    (bounds[0, 1] - bounds[0, 0]) * 0.15 * mut_scale
                )
                child[1] += np.random.uniform(
                    -(bounds[1, 1] - bounds[1, 0]) * 0.15 * mut_scale,
                    (bounds[1, 1] - bounds[1, 0]) * 0.15 * mut_scale
                )

            child[0] = snap_to_step(child[0], step[0], bounds[0, 0], bounds[0, 1])
            child[1] = snap_to_step(child[1], step[1], bounds[1, 0], bounds[1, 1])

            sec_mass, fit_val = fitness_multi_deck(child[0:2], table_data, par_base, state_var, g_val, az, stn)
            child[2], child[3] = sec_mass, fit_val
            endPop[i] = child

        startPop = endPop.copy()

    valid_pop = startPop[startPop[:, 3] > 0]
    hof = update_hof(hof, valid_pop)

    return hof, history


def evaluate_candidate_details(
    l: float,
    b: float,
    table_data: np.ndarray,
    par_base: dict,
    state_var: int,
    g_val: float,
    az: float,
    stn: np.ndarray = STANDARD_HP_BULBS,
    tc_plate: Optional[float] = None,
    tc_stiff: Optional[float] = None,
    t_corr: Optional[float] = None,
    deck_names: Optional[List[str]] = None
):
    """
    评估指定 (l, b) 布局在各甲板上的详细构件尺寸与推荐的最小球扁钢规格。
    支持同一甲板多载荷工况的包络选型与全甲板物理结构最小综合总重输出。
    计算逻辑:
        1. 将球扁钢规格等效为角钢 (Angle)
        2. 扣除板厚与角钢的腐蚀余量 (tc_plate, tc_stiff)
        3. 计算扣除腐蚀后的净剖面模数并与规范要求校核
        4. 统计包含真实毛尺寸构件的总重量
    返回:
        deck_data: 各工况详细构件尺寸与校核详情列表
        envelope_data: 各甲板最终包络选型结果列表
        tot_u: 综合包络总重 (kg/m, 毛重, 仅按物理甲板累计)
        tot_pe: 垂直方向总重 (kg/m, 毛重)
        tot_pa: 平行方向总重 (kg/m, 毛重)
        rule_mins: 规范最小厚度列表
    """
    deck_data = []
    rule_mins = []
    case_reqs = []

    tc_plate_val = float(tc_plate if tc_plate is not None else (t_corr if t_corr is not None else par_base.get('tc_plate', par_base.get('t_corr_plate', par_base.get('t_corr', 1.5)))))
    tc_stiff_val = float(tc_stiff if tc_stiff is not None else par_base.get('tc_stiff', par_base.get('t_corr_stiff', 1.0)))

    # 同步至 par_base
    par_base['tc_plate'] = tc_plate_val
    par_base['tc_stiff'] = tc_stiff_val

    D_val = float(par_base['D'])
    stiff_n = int(np.floor(D_val * 1000.0 / b))

    for idx, row in enumerate(table_data):
        dname = str(deck_names[idx]) if (deck_names and idx < len(deck_names)) else f"Deck {idx + 1}"
        req_pe, req_pa, req_u = get_deck_reqs(l, b, row, par_base, state_var, g_val, az)
        case_reqs.append((dname, req_pe, req_pa, req_u))

        rule_mins.append({
            'Deck': dname,
            'Case': idx + 1,
            't_min_pe': req_pe[1],
            't_min_pa': req_pa[1],
            't_min_u': req_u[1],
            'Z_req_u': req_u[0]
        })

        m_u, t_u_gross, h_u, ts_u, _ = stiffener_search(req_u[0], req_u[1], l, b, par_base, stn)
        m_pe, t_pe_gross, h_pe, ts_pe, _ = stiffener_search(req_pe[0], req_pe[1], l, b, par_base, stn)
        m_pa, t_pa_gross, h_pa, ts_pa, _ = stiffener_search(req_pa[0], req_pa[1], l, b, par_base, stn)

        t_u_net = max(0.0, t_u_gross - tc_plate_val) if m_u != np.inf else 0.0
        t_pe_net = max(0.0, t_pe_gross - tc_plate_val) if m_pe != np.inf else 0.0
        t_pa_net = max(0.0, t_pa_gross - tc_plate_val) if m_pa != np.inf else 0.0

        stiff_str = f"HP {int(h_u)}×{ts_u:g}" if (m_u != np.inf and h_u > 0) else "无满足规格"
        stiff_pe_str = f"HP {int(h_pe)}×{ts_pe:g}" if (m_pe != np.inf and h_pe > 0) else "无满足规格"
        stiff_pa_str = f"HP {int(h_pa)}×{ts_pa:g}" if (m_pa != np.inf and h_pa > 0) else "无满足规格"

        # 实际提供的扣除腐蚀后净剖面模数
        z_act_u = calc_actual_section_modulus(t_u_gross, h_u, ts_u, b, tc_plate=tc_plate_val, tc_stiff=tc_stiff_val) if (m_u != np.inf and h_u > 0) else 0.0

        reh_val = float(row[4]) if len(row) >= 13 else float(par_base.get('ReH', 235.0))
        sig_val = float(row[5]) if len(row) >= 13 else float(par_base.get('sigmahg', 80.0))
        az_val = float(row[12]) if len(row) >= 13 else float(az)

        deck_data.append({
            'Case No': idx + 1,
            'Deck Name': dname,
            'Deck level': dname,
            'Q (t)': row[0],
            'n0': int(row[1]),
            'a1 (mm)': row[2],
            'b1 (mm)': row[3],
            'ReH': reh_val,
            'sigmahg': sig_val,
            'az': az_val,
            'n_stiff': stiff_n,

            'Req Z (cm³)': round(req_u[0], 2),
            'Req t_net (mm)': round(req_u[1], 2),
            'Act Z (cm³)': round(z_act_u, 2),
            'Safe Gross Thickness (mm)': f"{t_u_gross:.1f}" if m_u != np.inf else "N/A",
            'Safe Thickness (mm)': f"{t_u_gross:.1f}" if m_u != np.inf else "N/A",
            'Safe Net Thickness (mm)': f"{t_u_net:.1f}" if m_u != np.inf else "N/A",
            'tc_plate (mm)': f"{tc_plate_val:.1f}",
            'tc_stiff (mm)': f"{tc_stiff_val:.1f}",
            'Corrosion Margin (mm)': f"{tc_plate_val:.1f}",
            'Safe Stiffener': stiff_str,
            'Safe Weight (kg/m)': round(m_u, 2) if m_u != np.inf else "N/A",

            'Perp Thickness (mm)': f"{t_pe_gross:.1f}" if m_pe != np.inf else "N/A",
            'Perp Net Thickness (mm)': f"{t_pe_net:.1f}" if m_pe != np.inf else "N/A",
            'Perp Stiffener': stiff_pe_str,
            'Perp Mass (kg/m)': round(m_pe, 2) if m_pe != np.inf else "N/A",

            'Para Thickness (mm)': f"{t_pa_gross:.1f}" if m_pa != np.inf else "N/A",
            'Para Net Thickness (mm)': f"{t_pa_net:.1f}" if m_pa != np.inf else "N/A",
            'Para Stiffener': stiff_pa_str,
            'Para Mass (kg/m)': round(m_pa, 2) if m_pa != np.inf else "N/A"
        })

    # 统计独立甲板及其包络选型
    distinct_decks = []
    deck_to_indices = {}
    for idx, item in enumerate(case_reqs):
        dname = item[0]
        if dname not in deck_to_indices:
            distinct_decks.append(dname)
            deck_to_indices[dname] = []
        deck_to_indices[dname].append(idx)

    # 若同甲板存在多个工况，在详细表中标记工况编号以方便工程师对照
    for dname in distinct_decks:
        idxs = deck_to_indices[dname]
        if len(idxs) > 1:
            for sub_idx, i in enumerate(idxs, start=1):
                deck_data[i]['Deck level'] = f"{dname} (工况{sub_idx})"

    envelope_data = []
    tot_u, tot_pe, tot_pa = 0.0, 0.0, 0.0

    for dname in distinct_decks:
        idxs = deck_to_indices[dname]
        z_pe_env = max(case_reqs[i][1][0] for i in idxs)
        t_pe_env = max(case_reqs[i][1][1] for i in idxs)
        z_pa_env = max(case_reqs[i][2][0] for i in idxs)
        t_pa_env = max(case_reqs[i][2][1] for i in idxs)
        z_u_env = max(case_reqs[i][3][0] for i in idxs)
        t_u_env = max(case_reqs[i][3][1] for i in idxs)

        m_env, t_env_gross, h_env, ts_env, _ = stiffener_search(z_u_env, t_u_env, l, b, par_base, stn)
        m_pe_env, t_pe_gross, h_pe, ts_pe, _ = stiffener_search(z_pe_env, t_pe_env, l, b, par_base, stn)
        m_pa_env, t_pa_gross, h_pa, ts_pa, _ = stiffener_search(z_pa_env, t_pa_env, l, b, par_base, stn)

        tot_u += m_env if m_env != np.inf else 0.0
        tot_pe += m_pe_env if m_pe_env != np.inf else 0.0
        tot_pa += m_pa_env if m_pa_env != np.inf else 0.0

        t_env_net = max(0.0, t_env_gross - tc_plate_val) if m_env != np.inf else 0.0
        t_pe_net = max(0.0, t_pe_gross - tc_plate_val) if m_pe_env != np.inf else 0.0
        t_pa_net = max(0.0, t_pa_gross - tc_plate_val) if m_pa_env != np.inf else 0.0

        stiff_env_str = f"HP {int(h_env)}×{ts_env:g}" if (m_env != np.inf and h_env > 0) else "无满足规格"
        stiff_pe_str = f"HP {int(h_pe)}×{ts_pe:g}" if (m_pe_env != np.inf and h_pe > 0) else "无满足规格"
        stiff_pa_str = f"HP {int(h_pa)}×{ts_pa:g}" if (m_pa_env != np.inf and h_pa > 0) else "无满足规格"

        z_act_env = calc_actual_section_modulus(t_env_gross, h_env, ts_env, b, tc_plate=tc_plate_val, tc_stiff=tc_stiff_val) if (m_env != np.inf and h_env > 0) else 0.0

        case_descs = [f"工况{i+1}(Q={float(table_data[i][0]):.1f}t)" for i in idxs]

        envelope_data.append({
            'Deck': dname,
            'Cases Count': len(idxs),
            'Cases Summary': ", ".join(case_descs),
            'Req Z_env (cm³)': round(z_u_env, 2),
            'Req t_net_env (mm)': round(t_u_env, 2),
            'Act Z (cm³)': round(z_act_env, 2),
            'Safe Gross Thickness (mm)': f"{t_env_gross:.1f}" if m_env != np.inf else "N/A",
            'Safe Thickness (mm)': f"{t_env_gross:.1f}" if m_env != np.inf else "N/A",
            'Safe Net Thickness (mm)': f"{t_env_net:.1f}" if m_env != np.inf else "N/A",
            'Safe Stiffener': stiff_env_str,
            'Safe Weight (kg/m)': round(m_env, 2) if m_env != np.inf else "N/A",
            'Perp Thickness (mm)': f"{t_pe_gross:.1f}" if m_pe_env != np.inf else "N/A",
            'Perp Net Thickness (mm)': f"{t_pe_net:.1f}" if m_pe_env != np.inf else "N/A",
            'Perp Stiffener': stiff_pe_str,
            'Perp Mass (kg/m)': round(m_pe_env, 2) if m_pe_env != np.inf else "N/A",
            'Para Thickness (mm)': f"{t_pa_gross:.1f}" if m_pa_env != np.inf else "N/A",
            'Para Net Thickness (mm)': f"{t_pa_net:.1f}" if m_pa_env != np.inf else "N/A",
            'Para Stiffener': stiff_pa_str,
            'Para Mass (kg/m)': round(m_pa_env, 2) if m_pa_env != np.inf else "N/A",
            'tc_plate (mm)': f"{tc_plate_val:.1f}",
            'tc_stiff (mm)': f"{tc_stiff_val:.1f}",
            'n_stiff': stiff_n
        })

    return deck_data, envelope_data, tot_u, tot_pe, tot_pa, rule_mins
