"""
船舶运动与加速度规范计算核心算法模块 (Ship Motions & Accelerations Rules)
=============================================================================
规范依据: DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions and accelerations)
          DNV-RU-SHIP Pt.3 Ch.4 Sec.4 (Dynamic load cases)
对应 MATLAB 代码: acceleration.m

核心功能:
1. 船舶固有运动响应计算 (Ship motions):
   - 横摇周期 T_theta 与横摇角 theta (Sec. 2.1.1)
   - 纵摇周期 T_phi 与纵摇角 phi, 波长 lambda_phi (Sec. 2.1.2)
2. 重心处加速度计算 (Ship accelerations at centre of gravity):
   - 方形系数 C_B 与基准加速度 a_0 (Sec. 3.2.1)
   - 纵荡加速度 a_surge (Sec. 3.2.2)
   - 横荡加速度 a_sway (Sec. 3.2.3)
   - 垂荡加速度 a_heave (Sec. 3.2.4)
   - 横摇角加速度 a_roll (Sec. 3.2.5)
   - 纵摇角加速度 a_pitch (Sec. 3.2.6)
3. 22 种动态载荷工况下任意空间位置点加速度 (Accelerations for dynamic load cases):
   - 相关系数矩阵 C_table1 (迎浪 HSM/HSA/FSM), C_table2 (横浪 BSR/BSP), C_table3 (斜浪 OST/OSA)
   - 航向修正系数 f_beta
   - 三向加速度 a_X, a_Y, a_Z (Sec. 3.3 / Sec. 4)
4. 包络加速度计算 (Envelope accelerations):
   - 纵向包络加速度 a_x_env (Sec. 3.3.2)
   - 横向包络加速度 a_y_env (Sec. 3.3.3)
   - 垂向包络加速度 a_z_env, a_z_env_pitch, a_z_env_roll (Sec. 3.3.4)
   - 6 种包络载荷组合 (DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1)
"""

import math
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple


# ============================================================================
# 规范默认值估算辅助函数 (DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1.1], Page 28)
# ============================================================================

def estimate_default_kr(B: float, vessel_type: str = "general") -> float:
    """
    依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1.1] 估算横摇回转半径 kr (m):
      - 一般船舶 (in general): kr = 0.39 * B
      - 压载油船 (tankers in ballast): kr = 0.35 * B
    """
    if B <= 0:
        raise ValueError("型宽 B 必须大于 0！")
    vt = (vessel_type or "general").strip().lower()
    if vt in ("tanker_ballast", "ballast_tanker"):
        return 0.35 * B
    return 0.39 * B


def estimate_default_gm(B: float, vessel_type: str = "general") -> float:
    """
    依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [2.1.1] 估算初稳性高 GM (m, 最小不小于 0.05*B):
      - 一般船舶 (in general): GM = 0.07 * B
      - 油船 (tankers): GM = 0.12 * B
      - 集装箱船 (container ship):
          B <= 32.2 m: GM = 0.05 * B
          B >= 40.0 m: GM = 0.11 * B
          32.2 m < B < 40.0 m: 线性插值
    """
    if B <= 0:
        raise ValueError("型宽 B 必须大于 0！")
    vt = (vessel_type or "general").strip().lower()
    if vt == "tanker":
        gm = 0.12 * B
    elif vt in ("container", "container_ship"):
        if B <= 32.2:
            coef = 0.05
        elif B >= 40.0:
            coef = 0.11
        else:
            coef = 0.05 + (0.11 - 0.05) * (B - 32.2) / (40.0 - 32.2)
        gm = coef * B
    else:
        gm = 0.07 * B
    return max(gm, 0.05 * B)


# ============================================================================
# 数据模型定义 (Data Structures)
# ============================================================================

@dataclass
class ShipAccelerationInputs:
    """船舶运动与加速度计算输入参数"""
    L: float = 123.5             # 规范船长 L (m)
    B: float = 21.8              # 型宽 B (m)
    D: float = 11.7              # 型深 D (m)
    T_SC: float = 8.7            # 结构吃水 T_SC (m)
    T_LC: float = 8.7            # 评估工况吃水 T_LC (m)
    Delta: float = 18246.52479   # 排水量 Delta (t)
    x: float = 62.0              # 计算点纵向坐标 x (m，距艉垂线 AP)
    y: float = 4.3               # 计算点横向坐标 y (m，距中纵剖面 CL)
    z: float = 6.8               # 计算点垂向坐标 z (m，距基线 BL)
    kr: float = 0.39 * 21.8      # 横摇回转半径 kr (m，一般船舶默认 0.39*B；压载油船 0.35*B)
    GM: float = 0.07 * 21.8      # 初稳性高 GM (m，一般船舶默认 0.07*B；油船 0.12*B；最小 0.05*B)
    f_ps: float = 1.0            # 强度评估工况系数 (默认 1.0)
    f_BK: float = 1.0            # 舭龙骨系数 (1.0=设有舭龙骨, 1.2=未设)
    g: float = 9.807             # 重力加速度 (m/s²)
    rou_sea: float = 1.025       # 海水密度 (t/m³)
    is_fatigue: bool = False     # 是否为疲劳评估工况 (默认 False)


@dataclass
class ShipMotionsResult:
    """船舶固有运动响应结果 (Roll & Pitch motions)"""
    L1: float                    # min(L, 250) (m)
    L0: float                    # max(L, 110) (m)
    f_T: float                   # 吃水比 T_LC / T_SC
    f_p: float                   # 载荷工况系数 f_p (常规强度为 f_ps，疲劳时为 f_p_roll)
    T_theta: float               # 横摇周期 T_theta (s)
    theta_deg: float             # 横摇角 theta (deg, 当前评估工况)
    theta_rad: float             # 横摇角 theta (rad, 当前评估工况)
    lambda_phi: float            # 纵摇波长 lambda_phi (m)
    T_phi: float                 # 纵摇周期 T_phi (s)
    phi_deg: float               # 纵摇角 phi (deg, 当前评估工况)
    phi_rad: float               # 纵摇角 phi (rad, 当前评估工况)
    # 扩展属性 (带默认值，保持完全向后兼容)
    theta_deg_fp1: float = 0.0   # 基础横摇角 (deg, 使用 f_p = 1.0)
    phi_deg_fp1: float = 0.0     # 基础纵摇角 (deg, 使用 f_p = 1.0)
    f_p_roll: float = 1.0        # 横摇运动工况系数 f_p(roll) (Sec. 2.1.1)
    f_p_pitch: float = 1.0       # 纵摇运动工况系数 f_p(pitch) (Sec. 2.1.2)
    f_ps: float = 1.0            # 评估工况系数输入值
    is_fatigue: bool = False     # 是否为疲劳评估工况


@dataclass
class ShipCGAccelerationsResult:
    """船舶重心处加速度计算结果 (DNV Pt.3 Ch.4 Sec.3 [2.2] / Sec.3 [3.2])"""
    C_B: float                   # 方形系数 C_B
    a_0: float                   # 基准加速度 a_0 (无量纲/加速度特征数)
    mu: float                    # 航速过渡参数 v (kt) (对应规范 [2.2.3])
    a_surge: float               # 纵荡加速度 a_surge (m/s²)
    a_sway: float                # 横荡加速度 a_sway (m/s²)
    a_heave: float               # 垂荡加速度 a_heave (m/s²)
    a_roll: float                # 横摇角加速度 a_roll (rad/s²)
    a_pitch: float               # 纵摇角加速度 a_pitch (rad/s²)
    # 各自由度加速度对应的工况系数 f_p
    fp_surge: float = 1.0        # 纵荡工况系数 f_p(surge) (Sec. 2.2.1)
    fp_sway: float = 1.0         # 横荡工况系数 f_p(sway) (Sec. 2.2.2)
    fp_heave: float = 1.0        # 垂荡工况系数 f_p(heave) (Sec. 2.2.3)
    fp_roll: float = 1.0         # 横摇角加速度工况系数 f_p(roll) (Sec. 2.2.4)
    fp_pitch: float = 1.0        # 纵摇角加速度工况系数 f_p(pitch) (Sec. 2.2.5)


@dataclass
class DynamicLoadCaseAcceleration:
    """单个动态载荷工况下的点加速度与相关系数"""
    index: int                   # 工况序号 1 ~ 22
    code: str                    # 工况代号，如 "HSM-1", "BSR-1P", "OSA-2S"
    name_cn: str                 # 中文名称描述
    sea_state: str               # 海况类型: 迎浪 / 横浪 / 斜浪
    f_beta: float                # 浪向系数 (1.0 或 0.8)
    C_XS: float                  # 纵荡相关系数
    C_XP: float                  # 纵摇对纵向加速度相关系数
    C_XG: float                  # 纵向重力分量相关系数
    C_YS: float                  # 横荡相关系数
    C_YR: float                  # 横摇对横向加速度相关系数
    C_YG: float                  # 横向重力分量相关系数
    C_ZH: float                  # 垂荡相关系数
    C_ZR: float                  # 横摇对垂向加速度相关系数
    C_ZP: float                  # 纵摇对垂向加速度相关系数
    a_X: float                   # 纵向动态加速度 a_X (m/s²)
    a_Y: float                   # 横向动态加速度 a_Y (m/s²)
    a_Z: float                   # 垂向动态加速度 a_Z (m/s²)


@dataclass
class EnvelopeAccelerationsResult:
    """包络加速度与包络载荷组合计算结果"""
    R: float                     # 横摇转动中心高度 R = min(D/4 + T_LC/2, D/2) (m)
    f_L: float                   # 船长系数 f_L
    a_x_env: float               # 纵向包络加速度 a_x_env (m/s²)
    a_y_env: float               # 横向包络加速度 a_y_env (m/s²)
    a_z_env: float               # 垂向综合包络加速度 a_z_env (m/s²)
    a_z_env_pitch: float         # 垂向包络纵摇分量 a_z_env(pitch) (m/s²)
    a_z_env_roll: float          # 垂向包络横摇分量 a_z_env(roll) (m/s²)
    env_table: List[Dict[str, Any]] # 6 种包络组合矩阵


@dataclass
class ShipAccelerationFullResult:
    """船舶运动与加速度完整计算结果汇总"""
    inputs: ShipAccelerationInputs
    motions: ShipMotionsResult
    cg_acc: ShipCGAccelerationsResult
    dynamic_cases: List[DynamicLoadCaseAcceleration]
    envelope: EnvelopeAccelerationsResult
    # 极值统计
    max_abs_aX: float            # 22 工况中纵向加速度最大绝对值 (m/s²)
    max_abs_aY: float            # 22 工况中横向加速度最大绝对值 (m/s²)
    max_abs_aZ: float            # 22 工况中垂向加速度最大绝对值 (m/s²)
    critical_case_X: str         # 对应最大纵向工况代号
    critical_case_Y: str         # 对应最大横向工况代号
    critical_case_Z: str         # 对应最大垂向工况代号


# ============================================================================
# 动态工况名称与描述元数据定义
# ============================================================================

LOAD_CASE_INFO = [
    # Table 1: 迎浪 / 顺浪 (Head / Following seas, f_beta = 1.0)
    {"code": "HSM-1", "name_cn": "迎浪中拱工况 1 (HSM-1)", "sea": "迎浪 (Head sea)"},
    {"code": "HSM-2", "name_cn": "迎浪中垂工况 2 (HSM-2)", "sea": "迎浪 (Head sea)"},
    {"code": "HSA-1", "name_cn": "迎浪加速度正向工况 1 (HSA-1)", "sea": "迎浪 (Head sea)"},
    {"code": "HSA-2", "name_cn": "迎浪加速度负向工况 2 (HSA-2)", "sea": "迎浪 (Head sea)"},
    {"code": "FSM-1", "name_cn": "顺浪中拱工况 1 (FSM-1)", "sea": "顺浪 (Following sea)"},
    {"code": "FSM-2", "name_cn": "顺浪中垂工况 2 (FSM-2)", "sea": "顺浪 (Following sea)"},

    # Table 2: 横浪 (Beam seas, f_beta = 0.8)
    {"code": "BSR-1P", "name_cn": "横浪横摇左舷正向 1 (BSR-1P)", "sea": "横浪 (Beam sea)"},
    {"code": "BSR-2P", "name_cn": "横浪横摇左舷负向 2 (BSR-2P)", "sea": "横浪 (Beam sea)"},
    {"code": "BSR-1S", "name_cn": "横浪横摇右舷正向 1 (BSR-1S)", "sea": "横浪 (Beam sea)"},
    {"code": "BSR-2S", "name_cn": "横浪横摇右舷负向 2 (BSR-2S)", "sea": "横浪 (Beam sea)"},
    {"code": "BSP-1P", "name_cn": "横浪动压力左舷正向 1 (BSP-1P)", "sea": "横浪 (Beam sea)"},
    {"code": "BSP-2P", "name_cn": "横浪动压力左舷负向 2 (BSP-2P)", "sea": "横浪 (Beam sea)"},
    {"code": "BSP-1S", "name_cn": "横浪动压力右舷正向 1 (BSP-1S)", "sea": "横浪 (Beam sea)"},
    {"code": "BSP-2S", "name_cn": "横浪动压力右舷负向 2 (BSP-2S)", "sea": "横浪 (Beam sea)"},

    # Table 3: 斜浪 (Oblique seas, f_beta = 1.0)
    {"code": "OST-1P", "name_cn": "斜浪扭矩左舷正向 1 (OST-1P)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OST-2P", "name_cn": "斜浪扭矩左舷负向 2 (OST-2P)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OST-1S", "name_cn": "斜浪扭矩右舷正向 1 (OST-1S)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OST-2S", "name_cn": "斜浪扭矩右舷负向 2 (OST-2S)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OSA-1P", "name_cn": "斜浪复合加速度左舷正向 1 (OSA-1P)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OSA-2P", "name_cn": "斜浪复合加速度左舷负向 2 (OSA-2P)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OSA-1S", "name_cn": "斜浪复合加速度右舷正向 1 (OSA-1S)", "sea": "斜浪 (Oblique sea)"},
    {"code": "OSA-2S", "name_cn": "斜浪复合加速度右舷负向 2 (OSA-2S)", "sea": "斜浪 (Oblique sea)"},
]

F_BETA_LIST = [
    1.0, 1.0, 1.0, 1.0, 1.0, 1.0,     # HSM, HSA, FSM (6个)
    0.8, 0.8, 0.8, 0.8, 0.8, 0.8, 0.8, 0.8, # BSR, BSP (8个)
    1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0  # OST, OSA (8个)
]


# ============================================================================
# 核心算法计算函数 (Pure Python Calculation Functions)
# ============================================================================

def calculate_ship_motions(
    L: float,
    B: float,
    T_SC: float,
    T_LC: float,
    kr: float,
    GM: float,
    f_ps: float = 1.0,
    f_BK: float = 1.0,
    g: float = 9.807,
    is_fatigue: bool = False,
    f_R: float = 0.76,
) -> ShipMotionsResult:
    """
    计算船舶固有横摇与纵摇运动响应参数 (DNV Pt.3 Ch.4 Sec.3 [2.1])
    - 横摇周期 T_theta 与横摇角 theta (Sec. 2.1.1)
    - 纵摇周期 T_phi 与纵摇角 phi, 波长 lambda_phi (Sec. 2.1.2)
    - 强度评估 (Strength): f_p_roll = f_p_pitch = f_ps
    - 疲劳评估 (Fatigue):
        f_R = 0.76 (Ch.4 Sec.4 [4.3])
        f_p_roll = f_R * (0.23 - 4.0 * f_T * B * 10^-4) (Sec. 2.1.1)
        f_p_pitch = f_R * [(0.27 - 0.02 * f_T) - (13 - 5 * f_T) * L * 10^-5] (Sec. 2.1.2)
    """
    if L <= 0 or B <= 0 or T_SC <= 0 or GM <= 0:
        raise ValueError("L, B, T_SC 和 GM 必须大于 0！")

    L1 = L if L <= 250.0 else 250.0
    L0 = L if L >= 110.0 else 110.0
    f_T = T_LC / T_SC

    if is_fatigue:
        f_p_roll = f_R * (0.23 - 4.0 * f_T * B * 1e-4)
        f_p_pitch = f_R * ((0.27 - 0.02 * f_T) - (13.0 - 5.0 * f_T) * L * 1e-5)
        f_p = f_p_roll
    else:
        f_p_roll = f_ps
        f_p_pitch = f_ps
        f_p = f_ps

    # 1. 横摇周期与横摇角 (Sec. 2.1.1, GM 最小取 0.05*B)
    GM_eff = max(float(GM), 0.05 * B)
    T_theta = 2.3 * math.pi * kr / math.sqrt(g * GM_eff)
    # 基准横摇角 theta_deg_fp1 (使用 f_p = 1.0 计算，规范 Sec. 2.2.4 计算 a_roll 时要求以 f_p = 1.0 的角度为基准)
    theta_deg_fp1 = 9000.0 * (1.4 - 0.035 * T_theta) * 1.0 * f_BK / (1.15 * B + 55.0) / math.pi
    theta_deg = theta_deg_fp1 * f_p_roll
    theta_rad = math.radians(theta_deg)

    # 2. 纵摇周期与纵摇角 (Sec. 2.1.2)
    lambda_phi = 0.6 * (1.0 + f_T) * L
    T_phi = math.sqrt(2.0 * math.pi * lambda_phi / g)
    # 基准纵摇角 phi_deg_fp1 (使用 f_p = 1.0 计算，规范 Sec. 2.2.5 计算 a_pitch 时要求以 f_p = 1.0 的角度为基准)
    phi_deg_fp1 = 920.0 * 1.0 * (L ** (-0.84)) * (1.0 + (2.57 / math.sqrt(g * L)) ** 1.2)
    phi_deg = phi_deg_fp1 * f_p_pitch
    phi_rad = math.radians(phi_deg)

    return ShipMotionsResult(
        L1=L1,
        L0=L0,
        f_T=f_T,
        f_p=f_p,
        T_theta=T_theta,
        theta_deg=theta_deg,
        theta_rad=theta_rad,
        lambda_phi=lambda_phi,
        T_phi=T_phi,
        phi_deg=phi_deg,
        phi_rad=phi_rad,
        theta_deg_fp1=theta_deg_fp1,
        phi_deg_fp1=phi_deg_fp1,
        f_p_roll=f_p_roll,
        f_p_pitch=f_p_pitch,
        f_ps=f_ps,
        is_fatigue=is_fatigue,
    )


def calculate_cg_accelerations(
    L: float,
    B: float,
    T_SC: float,
    Delta: float,
    motions: ShipMotionsResult,
    g: float = 9.807,
    rou_sea: float = 1.025,
    f_ps: Optional[float] = None,
    is_fatigue: Optional[bool] = None,
    f_R: float = 0.76,
) -> ShipCGAccelerationsResult:
    """
    计算船舶重心处三向平动加速度与摇荡角加速度 (DNV Pt.3 Ch.4 Sec.3 [2.2] / Sec.3 [3.2])
    依据规范公式:
    - 2.2.1 纵荡加速度 a_surge:
        强度: f_p = f_ps
        疲劳: f_p = f_R * [0.27 - (15 + 4*f_T) * L * 10^-5]
        a_surge = 0.2 * (1.6 + 1.5 / sqrt(g*L)) * f_p * a_0 * g
    - 2.2.2 横荡加速度 a_sway:
        强度: f_p = f_ps
        疲劳: f_p = f_R * [0.24 - (6 - 2*f_T) * B * 10^-4]
        a_sway = 0.3 * (2.25 - 20 / sqrt(g*L)) * f_p * a_0 * g
    - 2.2.3 垂荡加速度 a_heave:
        强度: f_p = f_ps
        疲劳: f_p = f_R * [(0.27 + 0.02*f_T) - 17 * L * 10^-5]
        航速参数 v: 0 kt (L < 100), 5 kt (L >= 150), 线性插值 (100 <= L < 150)
    - 2.2.4 横摇角加速度 a_roll:
        a_roll = f_p * theta_fp1 * (pi/180) * (2*pi / T_theta)^2
        其中 theta_fp1 为使用 f_p = 1.0 计算的横摇角 (deg)
        强度: f_p = f_ps
        疲劳: f_p = f_R * [0.23 - 4*f_T * B * 10^-4]
    - 2.2.5 纵摇角加速度 a_pitch:
        a_pitch = K_pitch * f_p * phi_fp1 * (pi/180) * (2*pi / T_phi)^2
        其中 phi_fp1 为使用 f_p = 1.0 计算的纵摇角 (deg)
        强度: f_p = f_ps
        疲劳: f_p = f_R * [0.28 - (5 + 6*f_T) * L * 10^-5]
    """
    if is_fatigue is None:
        is_fatigue = getattr(motions, "is_fatigue", False)
    if f_ps is None:
        f_ps = getattr(motions, "f_ps", getattr(motions, "f_p", 1.0))

    f_T = motions.f_T
    T_theta = motions.T_theta
    T_phi = motions.T_phi

    # 1. 各自由度加速度对应的工况系数 f_p
    if is_fatigue:
        fp_surge = f_R * (0.27 - (15.0 + 4.0 * f_T) * L * 1e-5)
        fp_sway = f_R * (0.24 - (6.0 - 2.0 * f_T) * B * 1e-4)
        fp_heave = f_R * ((0.27 + 0.02 * f_T) - 17.0 * L * 1e-5)
        fp_roll = f_R * (0.23 - 4.0 * f_T * B * 1e-4)
        fp_pitch = f_R * (0.28 - (5.0 + 6.0 * f_T) * L * 1e-5)
    else:
        fp_surge = f_ps
        fp_sway = f_ps
        fp_heave = f_ps
        fp_roll = f_ps
        fp_pitch = f_ps

    # 2. 规范 Sec. 2.2.4 & 2.2.5 要求: theta 和 phi 须使用 f_p = 1.0 计算的角度
    if hasattr(motions, "theta_deg_fp1") and motions.theta_deg_fp1 > 0:
        theta_rad_fp1 = math.radians(motions.theta_deg_fp1)
    elif hasattr(motions, "f_p_roll") and motions.f_p_roll > 0:
        theta_rad_fp1 = motions.theta_rad / motions.f_p_roll
    else:
        theta_rad_fp1 = motions.theta_rad

    if hasattr(motions, "phi_deg_fp1") and motions.phi_deg_fp1 > 0:
        phi_rad_fp1 = math.radians(motions.phi_deg_fp1)
    elif hasattr(motions, "f_p_pitch") and motions.f_p_pitch > 0:
        phi_rad_fp1 = motions.phi_rad / motions.f_p_pitch
    else:
        phi_rad_fp1 = motions.phi_rad

    # 3. 方形系数 C_B 与基准加速度特征数 a_0
    C_B = Delta / rou_sea / L / B / T_SC
    a_0 = (1.58 - 0.47 * C_B) * (2.4 / math.sqrt(L) + 34.0 / L - 600.0 / (L ** 2))

    # 4. 纵荡加速度 a_surge (Sec. 2.2.1, m/s²)
    a_surge = 0.2 * (1.6 + 1.5 / math.sqrt(g * L)) * fp_surge * a_0 * g

    # 5. 横荡加速度 a_sway (Sec. 2.2.2, m/s²)
    a_sway = 0.3 * (2.25 - 20.0 / math.sqrt(g * L)) * fp_sway * a_0 * g

    # 6. 航速参数 v (kt) 与垂荡加速度 a_heave (Sec. 2.2.3, m/s²)
    # 规范: 0 kt (L < 100), 5 kt (L >= 150), 100<=L<150 线性插值
    if L < 100.0:
        v = 0.0
        k_heave = 0.8 * (1.0 + 0.03 * v) * (0.72 + 2.0 * L / 700.0) * (1.15 - 6.5 / math.sqrt(g * L))
        k_pitch = 0.8 * (1.0 + 0.05 * v) * (0.72 + 2.0 * L / 700.0) * (1.75 - 22.0 / math.sqrt(g * L))
    elif 100.0 <= L < 150.0:
        v = (L - 100.0) / 50.0 * 5.0
        k_heave = (0.4 + L / 250.0) * (1.0 + 0.03 * v * (3.0 - L / 50.0)) * (1.15 - 6.5 / math.sqrt(g * L))
        k_pitch = (0.4 + L / 250.0) * (1.0 + 0.05 * v * (3.0 - L / 50.0)) * (1.75 - 22.0 / math.sqrt(g * L))
    else:
        v = 5.0
        k_heave = 1.15 - 6.5 / math.sqrt(g * L)
        k_pitch = 1.75 - 22.0 / math.sqrt(g * L)

    a_heave = k_heave * fp_heave * a_0 * g

    # 7. 横摇角加速度 a_roll (Sec. 2.2.4, rad/s²)
    a_roll = fp_roll * theta_rad_fp1 * ((2.0 * math.pi / T_theta) ** 2)

    # 8. 纵摇角加速度 a_pitch (Sec. 2.2.5, rad/s²)
    a_pitch = k_pitch * fp_pitch * phi_rad_fp1 * ((2.0 * math.pi / T_phi) ** 2)

    return ShipCGAccelerationsResult(
        C_B=C_B,
        a_0=a_0,
        mu=v,  # 规范定义航速 v (kt)，保留变量名 mu 以兼容旧代码与 UI
        a_surge=a_surge,
        a_sway=a_sway,
        a_heave=a_heave,
        a_roll=a_roll,
        a_pitch=a_pitch,
        fp_surge=fp_surge,
        fp_sway=fp_sway,
        fp_heave=fp_heave,
        fp_roll=fp_roll,
        fp_pitch=fp_pitch,
    )


def build_correlation_factors_matrix(L1: float, f_T: float) -> List[List[float]]:
    """
    构建 9行 x 22列 的载荷工况动态相关系数矩阵 C (完整严格对应 acceleration.m 中的 Table1, Table2, Table3)
    行索引:
      0: C_XS (Surge factor for ax)
      1: C_XP (Pitch factor for ax)
      2: C_XG (Pitch gravity factor for ax)
      3: C_YS (Sway factor for ay)
      4: C_YR (Roll factor for ay)
      5: C_YG (Roll gravity factor for ay)
      6: C_ZH (Heave factor for az)
      7: C_ZR (Roll factor for az)
      8: C_ZP (Pitch factor for az)
    """
    # C_table1 (6 columns: HSM-1, HSM-2, HSA-1, HSA-2, FSM-1, FSM-2)
    t1 = [
        [0.6 - 0.2*f_T,   0.2*f_T - 0.6,   0.2,            -0.2,            0.2 - 0.4*f_T,   0.4*f_T - 0.2],
        [-0.15 - L1/300,  0.15 + L1/300,   -1.0,            1.0,            0.15,           -0.15],
        [0.6,            -0.6,             0.4*f_T + 0.1,  -0.4*f_T - 0.1,  -0.2,            0.2],
        [0.0,             0.0,             0.0,             0.0,            0.0,             0.0],
        [0.0,             0.0,             0.0,             0.0,            0.0,             0.0],
        [0.0,             0.0,             0.0,             0.0,            0.0,             0.0],
        [0.5*f_T - 0.15,  0.15 - 0.5*f_T,  0.4,            -0.4,            0.0,             0.0],
        [0.0,             0.0,             0.0,             0.0,            0.0,             0.0],
        [-0.7,            0.7,             -1.0,            1.0,            0.15,           -0.15],
    ]

    # C_table2 (8 columns: BSR-1P, BSR-2P, BSR-1S, BSR-2S, BSP-1P, BSP-2P, BSP-1S, BSP-2S)
    t2 = [
        [0.0,             0.0,             0.0,             0.0,             0.0,             0.0,             0.0,             0.0],
        [0.0,             0.0,             0.0,             0.0,             0.1 - 0.3*f_T,   0.3*f_T - 0.1,   0.1 - 0.3*f_T,   0.3*f_T - 0.1],
        [0.0,             0.0,             0.0,             0.0,             0.3*f_T - 0.1,   0.1 - 0.3*f_T,   0.3*f_T - 0.1,   0.1 - 0.3*f_T],
        [0.2 - 0.2*f_T,   0.2*f_T - 0.2,   0.2*f_T - 0.2,   0.2 - 0.2*f_T,  -0.9,             0.9,             0.9,            -0.9],
        [1.0,            -1.0,            -1.0,             1.0,             0.3,            -0.3,            -0.3,             0.3],
        [-1.0,            1.0,             1.0,            -1.0,            -0.2,             0.2,             0.2,            -0.2],
        [0.7 - 0.4*f_T,   0.4*f_T - 0.7,   0.7 - 0.4*f_T,   0.4*f_T - 0.7,   1.0,            -1.0,             1.0,            -1.0],
        [1.0,            -1.0,            -1.0,             1.0,             0.3,            -0.3,            -0.3,             0.3],
        [0.0,             0.0,             0.0,             0.0,             0.1 - 0.3*f_T,   0.3*f_T - 0.1,   0.1 - 0.3*f_T,   0.3*f_T - 0.1],
    ]

    # C_table3 (8 columns: OST-1P, OST-2P, OST-1S, OST-2S, OSA-1P, OSA-2P, OSA-1S, OSA-2S)
    t3 = [
        [0.1*f_T - 0.15,  0.15 - 0.1*f_T,  0.1*f_T - 0.15,  0.15 - 0.1*f_T, -0.45,            0.45,           -0.45,            0.45],
        [0.7 - 0.3*f_T,   0.3*f_T - 0.7,   0.7 - 0.3*f_T,   0.3*f_T - 0.7,   0.5,            -0.5,             0.5,            -0.5],
        [0.2*f_T - 0.45,  0.45 - 0.2*f_T,  0.2*f_T - 0.45,  0.45 - 0.2*f_T, -0.8,             0.8,            -0.8,             0.8],
        [0.0,             0.0,             0.0,             0.0,            -0.2 - 0.1*f_T,   0.2 + 0.1*f_T,   0.2 + 0.1*f_T,  -0.2 - 0.1*f_T],
        [0.4*f_T - 0.25,  0.25 - 0.4*f_T,  0.25 - 0.4*f_T,  0.4*f_T - 0.25,  0.3 - 0.2*f_T,   0.2*f_T - 0.3,   0.2*f_T - 0.3,   0.3 - 0.2*f_T],
        [0.1 - 0.2*f_T,   0.2*f_T - 0.1,   0.2*f_T - 0.1,   0.1 - 0.2*f_T,   0.1*f_T - 0.2,   0.2 - 0.1*f_T,   0.2 - 0.1*f_T,   0.1*f_T - 0.2],
        [0.2*f_T - 0.05,  0.05 - 0.2*f_T,  0.2*f_T - 0.05,  0.05 - 0.2*f_T, -0.2*f_T,         0.2*f_T,        -0.2*f_T,         0.2*f_T],
        [0.4*f_T - 0.25,  0.25 - 0.4*f_T,  0.25 - 0.4*f_T,  0.4*f_T - 0.25,  0.3 - 0.2*f_T,   0.2*f_T - 0.3,   0.2*f_T - 0.3,   0.3 - 0.2*f_T],
        [0.7 - 0.3*f_T,   0.3*f_T - 0.7,   0.7 - 0.3*f_T,   0.3*f_T - 0.7,   1.0,            -1.0,             1.0,            -1.0],
    ]

    # 合并为 9 x 22 矩阵
    c_all = [t1[r] + t2[r] + t3[r] for r in range(9)]
    return c_all


def calculate_dynamic_load_cases(
    inputs: ShipAccelerationInputs,
    motions: ShipMotionsResult,
    cg_acc: ShipCGAccelerationsResult,
    R: float,
) -> List[DynamicLoadCaseAcceleration]:
    """
    计算 22 种动态载荷工况下指定点 (x, y, z) 处的瞬时动态加速度
    公式:
      a_X = f_beta * ( -C_XG * g * sin(phi) + C_XS * a_surge + C_XP * a_pitch * (z - R) )
      a_Y = f_beta * (  C_YG * g * sin(theta) + C_YS * a_sway - C_YR * a_roll * (z - R) )
      a_Z = f_beta * (  C_ZH * a_heave + C_ZR * a_roll * y - C_ZP * a_pitch * (x - 0.45*L) )
    """
    L = inputs.L
    x = inputs.x
    y = inputs.y
    z = inputs.z
    g = inputs.g

    phi_rad = motions.phi_rad
    theta_rad = motions.theta_rad

    a_surge = cg_acc.a_surge
    a_sway = cg_acc.a_sway
    a_heave = cg_acc.a_heave
    a_roll = cg_acc.a_roll
    a_pitch = cg_acc.a_pitch

    c_mat = build_correlation_factors_matrix(motions.L1, motions.f_T)

    results = []
    for j in range(22):
        fb = F_BETA_LIST[j]
        c_xs = c_mat[0][j]
        c_xp = c_mat[1][j]
        c_xg = c_mat[2][j]
        c_ys = c_mat[3][j]
        c_yr = c_mat[4][j]
        c_yg = c_mat[5][j]
        c_zh = c_mat[6][j]
        c_zr = c_mat[7][j]
        c_zp = c_mat[8][j]

        # 纵向加速度 a_X
        ax = fb * ((-c_xg * g * math.sin(phi_rad)) + c_xs * a_surge + c_xp * a_pitch * (z - R))

        # 横向加速度 a_Y
        ay = fb * (c_yg * g * math.sin(theta_rad) + c_ys * a_sway - c_yr * a_roll * (z - R))

        # 垂向加速度 a_Z
        az = fb * (c_zh * a_heave + c_zr * a_roll * y - c_zp * a_pitch * (x - 0.45 * L))

        info = LOAD_CASE_INFO[j]
        item = DynamicLoadCaseAcceleration(
            index=j + 1,
            code=info["code"],
            name_cn=info["name_cn"],
            sea_state=info["sea"],
            f_beta=fb,
            C_XS=c_xs,
            C_XP=c_xp,
            C_XG=c_xg,
            C_YS=c_ys,
            C_YR=c_yr,
            C_YG=c_yg,
            C_ZH=c_zh,
            C_ZR=c_zr,
            C_ZP=c_zp,
            a_X=ax,
            a_Y=ay,
            a_Z=az,
        )
        results.append(item)

    return results


def calculate_envelope_accelerations(
    inputs: ShipAccelerationInputs,
    motions: ShipMotionsResult,
    cg_acc: ShipCGAccelerationsResult,
    R: float,
) -> EnvelopeAccelerationsResult:
    """
    计算包络加速度与 6 种标准包络载荷组合 (Sec. 3.3)
    """
    L = inputs.L
    B = inputs.B
    T_SC = inputs.T_SC
    GM = inputs.GM
    x = inputs.x
    y = inputs.y
    z = inputs.z
    g = inputs.g

    L0 = motions.L0
    phi_rad = motions.phi_rad
    theta_rad = motions.theta_rad

    a_surge = cg_acc.a_surge
    a_sway = cg_acc.a_sway
    a_heave = cg_acc.a_heave
    a_roll = cg_acc.a_roll
    a_pitch = cg_acc.a_pitch

    # 1. 船长系数 f_L
    if L < 90.0:
        f_L = 1.0
    elif 90.0 <= L < 150.0:
        f_L = 1.3 - L / 300.0
    else:
        f_L = 0.8

    # 2. 纵向包络加速度 a_x_env
    # a_x_env = 0.7 * f_L * (0.65 + 2*z / (7*T_SC)) * sqrt(a_surge^2 + L0/325 * (g*sin(phi) + a_pitch*(z-R))^2)
    bracket_term_x = (g * math.sin(phi_rad) + a_pitch * (z - R)) ** 2
    a_x_env = 0.7 * f_L * (0.65 + 2.0 * z / (7.0 * T_SC)) * math.sqrt(a_surge ** 2 + (L0 / 325.0) * bracket_term_x)

    # 3. 横向包络加速度 a_y_env (GM 最小取 0.05*B)
    # a_y_env = (1 - exp(-B*L / (215*GM))) * sqrt(a_sway^2 + (g*sin(theta) + a_roll*(z-R))^2)
    GM_eff = max(float(GM), 0.05 * B)
    bracket_term_y = (g * math.sin(theta_rad) + a_roll * (z - R)) ** 2
    a_y_env = (1.0 - math.exp(-B * L / (215.0 * GM_eff))) * math.sqrt(a_sway ** 2 + bracket_term_y)

    # 4. 垂向包络加速度 a_z_env 与分量
    # a_z_env = sqrt(a_heave^2 + ((0.95 + exp(-L/15)) * a_pitch * (1.08*x - 0.45*L))^2 + (1.2 * a_roll * y)^2)
    term_pitch = ((0.95 + math.exp(-L / 15.0)) * a_pitch * (1.08 * x - 0.45 * L)) ** 2
    term_roll = (1.2 * a_roll * y) ** 2
    a_z_env = math.sqrt(a_heave ** 2 + term_pitch + term_roll)
    a_z_env_pitch = math.sqrt(a_heave ** 2 + term_pitch)
    a_z_env_roll = math.sqrt(a_heave ** 2 + term_roll)

    # 5. 包络载荷组合矩阵 (DNV-RU-SHIP Pt.3 Ch.4 Sec.3 [3.3.4] Table 1)
    # 注 1): 组合 2/4/6 仅适用于上拔/起浮工况 (uplift conditions)
    # 注 2): 水平加速度应按产生最大结构响应的方向施加
    env_table = [
        {"comb_id": 1, "desc": "组合 1 - Head sea 1 (迎浪正向)",             "a_x": a_x_env, "a_y": 0.0, "a_z": a_z_env_pitch},
        {"comb_id": 2, "desc": "组合 2 - Head sea 2 (迎浪上拔工况¹⁾)",       "a_x": a_x_env, "a_y": 0.0, "a_z": -a_z_env_pitch},
        {"comb_id": 3, "desc": "组合 3 - Beam sea 1 (横浪正向)",             "a_x": 0.0, "a_y": a_y_env, "a_z": a_z_env_roll},
        {"comb_id": 4, "desc": "组合 4 - Beam sea 2 (横浪上拔工况¹⁾)",       "a_x": 0.0, "a_y": a_y_env, "a_z": -a_z_env_roll},
        {"comb_id": 5, "desc": "组合 5 - Oblique sea 1 (斜浪三向正向)",       "a_x": 0.6 * a_x_env, "a_y": 0.6 * a_y_env, "a_z": a_z_env},
        {"comb_id": 6, "desc": "组合 6 - Oblique sea 2 (斜浪三向上拔工况¹⁾)", "a_x": 0.6 * a_x_env, "a_y": 0.6 * a_y_env, "a_z": -a_z_env},
    ]

    return EnvelopeAccelerationsResult(
        R=R,
        f_L=f_L,
        a_x_env=a_x_env,
        a_y_env=a_y_env,
        a_z_env=a_z_env,
        a_z_env_pitch=a_z_env_pitch,
        a_z_env_roll=a_z_env_roll,
        env_table=env_table,
    )


def calculate_ship_accelerations(inputs: ShipAccelerationInputs) -> ShipAccelerationFullResult:
    """
    船舶运动与加速度计算统一主入口函数
    """
    # 1. 船舶固有运动响应
    motions = calculate_ship_motions(
        L=inputs.L,
        B=inputs.B,
        T_SC=inputs.T_SC,
        T_LC=inputs.T_LC,
        kr=inputs.kr,
        GM=inputs.GM,
        f_ps=inputs.f_ps,
        f_BK=inputs.f_BK,
        g=inputs.g,
        is_fatigue=inputs.is_fatigue,
    )

    # 2. 重心加速度
    cg_acc = calculate_cg_accelerations(
        L=inputs.L,
        B=inputs.B,
        T_SC=inputs.T_SC,
        Delta=inputs.Delta,
        motions=motions,
        g=inputs.g,
        rou_sea=inputs.rou_sea,
        f_ps=inputs.f_ps,
        is_fatigue=inputs.is_fatigue,
    )

    # 3. 横摇中心高度 R = min(D/4 + T_LC/2, D/2)
    R = min(inputs.D / 4.0 + inputs.T_LC / 2.0, inputs.D / 2.0)

    # 4. 22 种动态载荷工况点加速度
    dynamic_cases = calculate_dynamic_load_cases(
        inputs=inputs,
        motions=motions,
        cg_acc=cg_acc,
        R=R,
    )

    # 5. 包络加速度与 6 种组合
    envelope = calculate_envelope_accelerations(
        inputs=inputs,
        motions=motions,
        cg_acc=cg_acc,
        R=R,
    )

    # 6. 统计 22 工况中各向极值
    max_abs_ax = 0.0
    crit_x = ""
    max_abs_ay = 0.0
    crit_y = ""
    max_abs_az = 0.0
    crit_z = ""

    for c in dynamic_cases:
        if abs(c.a_X) > max_abs_ax:
            max_abs_ax = abs(c.a_X)
            crit_x = c.code
        if abs(c.a_Y) > max_abs_ay:
            max_abs_ay = abs(c.a_Y)
            crit_y = c.code
        if abs(c.a_Z) > max_abs_az:
            max_abs_az = abs(c.a_Z)
            crit_z = c.code

    return ShipAccelerationFullResult(
        inputs=inputs,
        motions=motions,
        cg_acc=cg_acc,
        dynamic_cases=dynamic_cases,
        envelope=envelope,
        max_abs_aX=max_abs_ax,
        max_abs_aY=max_abs_ay,
        max_abs_aZ=max_abs_az,
        critical_case_X=crit_x,
        critical_case_Y=crit_y,
        critical_case_Z=crit_z,
    )
