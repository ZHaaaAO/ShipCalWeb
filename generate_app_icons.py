# -*- coding: utf-8 -*-
"""
船舶规范计算工具箱 - 10 大独立计算板块简约扁平线条风 PNG 图标生成器
========================================================================
参考企业门户标准简约图标规范（浅冰蓝圆角方形底 + 钢蓝粗描边 + 深藏青与工程橙配色），
使用纯 Python (Pillow + NumPy) 通过 2x 超采样平滑圆角线条绘制 10 枚无文字高清 PNG 图标。

特性:
    - 默认透明背景 (--bg transparent)，亦支持纯白背景 (--bg white)
    - 统一浅冰蓝圆角方框 + 中心柔白高光圆 + 钢蓝粗边框
    - 圆头圆角平滑线条 (模拟 SVG round cap / round join)，小尺寸依然清晰锐利
    - 纯图形表达，不含任何文字

依赖:
    pip install pillow numpy

用法:
    python generate_app_icons.py --preview
    python generate_app_icons.py --out app_icons_minimal --bg white --size 1024 --preview
"""

import argparse
import math
import os
from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter

# ==============================================================================
# 统一企业门户简约色板 (严格对齐参考图配色)
# ==============================================================================
BORDER_BLUE = (43, 88, 128, 255)      # 外框钢蓝 (#2B5880)
NAVY_DARK = (27, 50, 76, 255)         # 主体深藏青 (#1B324C)
ORANGE_ACCENT = (222, 132, 38, 255)   # 工程橙高亮 (#DE8426)
STEEL_FILL = (54, 104, 148, 255)      # 次要钢蓝填充 (#366894)
SKY_LIGHT = (212, 230, 246, 255)      # 浅天蓝填充 (#D4E6F6)
CARD_BG = (237, 243, 249, 255)        # 圆角框浅冰蓝底 (#EDF3F9)
CARD_DISC = (248, 251, 254, 255)      # 框内中心柔白圆 (#F8FBFE)
WHITE = (255, 255, 255, 255)
SHADOW_COL = (24, 48, 74, 28)

# 2x 超采样画布尺寸
W = 2048
H = 2048
STROKE = 42  # 统一粗线条宽度 (1024px 下为 21px，与参考图比例一致)


# ==============================================================================
# 平滑圆头/圆角矢量绘制工具 (模拟 SVG stroke-linecap/linejoin = round)
# ==============================================================================
def cubic_bezier(p0, p1, p2, p3, steps: int = 48) -> List[Tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u**3) * p0[0] + 3 * (u**2) * t * p1[0] + 3 * u * (t**2) * p2[0] + (t**3) * p3[0]
        y = (u**3) * p0[1] + 3 * (u**2) * t * p1[1] + 3 * u * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def quad_bezier(p0, p1, p2, steps: int = 40) -> List[Tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u**2) * p0[0] + 2 * u * t * p1[0] + (t**2) * p2[0]
        y = (u**2) * p0[1] + 2 * u * t * p1[1] + (t**2) * p2[1]
        pts.append((x, y))
    return pts


def ellipse_pts(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    start_deg: float = 0.0,
    end_deg: float = 360.0,
    rot_deg: float = 0.0,
    steps: int = 72,
) -> List[Tuple[float, float]]:
    rad = math.radians(rot_deg)
    cr, sr = math.cos(rad), math.sin(rad)
    pts = []
    for i in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * (i / steps))
        lx, ly = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + lx * cr - ly * sr, cy + lx * sr + ly * cr))
    return pts


def _dot(draw: ImageDraw.ImageDraw, pt: Tuple[float, float], r: float, color):
    draw.ellipse([pt[0] - r, pt[1] - r, pt[0] + r, pt[1] + r], fill=color)


def draw_round_line(
    draw: ImageDraw.ImageDraw,
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    color: Tuple[int, int, int, int],
    width: int = STROKE,
):
    draw.line([p0, p1], fill=color, width=width)
    r = width / 2.0
    _dot(draw, p0, r, color)
    _dot(draw, p1, r, color)


def draw_round_polyline(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Tuple[float, float]],
    color: Tuple[int, int, int, int],
    width: int = STROKE,
    closed: bool = False,
):
    if len(pts) < 2:
        return
    p = list(pts)
    if closed:
        p.append(p[0])
    r = width / 2.0
    for i in range(len(p) - 1):
        draw.line([p[i], p[i + 1]], fill=color, width=width)
        _dot(draw, p[i], r, color)
    _dot(draw, p[-1], r, color)


def draw_round_polygon(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Tuple[float, float]],
    fill=None,
    outline=NAVY_DARK,
    width: int = STROKE,
):
    if fill is not None:
        draw.polygon(pts, fill=fill)
    if outline is not None and width > 0:
        draw_round_polyline(draw, pts, outline, width=width, closed=True)


def draw_chevron_arrow(
    draw: ImageDraw.ImageDraw,
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    color: Tuple[int, int, int, int] = ORANGE_ACCENT,
    width: int = 44,
    head_len: float = 82.0,
    head_angle_deg: float = 34.0,
    double_ended: bool = False,
):
    """参考图同款圆润折线箭头 (V 字圆头箭头)。"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return
    base_ang = math.atan2(dy, dx)
    draw_round_line(draw, p0, p1, color, width=width)

    def _head(tip, ang):
        for s in (-1, 1):
            a = ang + math.pi + s * math.radians(head_angle_deg)
            wing = (tip[0] + math.cos(a) * head_len, tip[1] + math.sin(a) * head_len)
            draw_round_line(draw, tip, wing, color, width=width)

    _head(p1, base_ang)
    if double_ended:
        _head(p0, base_ang + math.pi)


# ==============================================================================
# 统一简约圆角方形卡片底座 (对齐参考图)
# ==============================================================================
class MinimalIconCanvas:
    def __init__(self, bg_mode: str = "transparent"):
        self.bg_mode = bg_mode
        bg_col = WHITE if bg_mode == "white" else (0, 0, 0, 0)
        self.img = Image.new("RGBA", (W, H), bg_col)
        self._draw_card_base()
        self.layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def _draw_card_base(self):
        pad = 148
        rad = 385
        # 1. 底部极柔和投影
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            [pad, pad + 26, W - pad, H - pad + 26], radius=rad, fill=SHADOW_COL
        )
        sh = sh.filter(ImageFilter.GaussianBlur(22))
        self.img.alpha_composite(sh)

        # 2. 浅冰蓝圆角方形底板
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle([pad, pad, W - pad, H - pad], radius=rad, fill=CARD_BG)

        # 3. 内部柔和白色圆形光晕底 (完全还原参考图中间浅白圆盘)
        disc_r = 655
        cd.ellipse(
            [W // 2 - disc_r, H // 2 - disc_r, W // 2 + disc_r, H // 2 + disc_r],
            fill=CARD_DISC,
        )
        self.img.alpha_composite(card)

    def render(self, out_size: int = 1024) -> Image.Image:
        pad = 148
        rad = 385
        # 将主体图形裁切在圆角方框内部
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle([pad + 22, pad + 22, W - pad - 22, H - pad - 22], radius=rad - 18, fill=255)
        clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        clipped.paste(self.layer, (0, 0), mask)
        self.img.alpha_composite(clipped)

        # 4. 顶层钢蓝粗圆角描边
        border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(border).rounded_rectangle(
            [pad, pad, W - pad, H - pad], radius=rad, outline=BORDER_BLUE, width=54
        )
        self.img.alpha_composite(border)

        if out_size != W:
            return self.img.resize((out_size, out_size), Image.Resampling.LANCZOS)
        return self.img


# ==============================================================================
# 10 大计算板块简约扁平线条绘制函数
# ==============================================================================

def draw_01_wheeldeck(c: MinimalIconCanvas):
    """01 车辆甲板车轮载荷与构件寻优 (Wheeldeck)"""
    d = c.d
    # 1. 钢质车辆甲板横板 + 下方 4 根球扁钢骨材
    deck = [(420, 1230), (1628, 1230), (1628, 1345), (420, 1345)]
    draw_round_polygon(d, deck, fill=SKY_LIGHT, outline=NAVY_DARK, width=38)

    for sx in [580, 875, 1173, 1468]:
        draw_round_line(d, (sx, 1345), (sx, 1545), NAVY_DARK, width=38)
        # 球扁钢底部小圆球头
        d.ellipse([sx - 30, 1515, sx + 54, 1585], fill=NAVY_DARK)

    # 甲板橙色受力接触区
    d.rounded_rectangle([740, 1230, 1308, 1285], radius=16, fill=ORANGE_ACCENT)
    draw_round_line(d, (420, 1230), (1628, 1230), NAVY_DARK, width=38)

    # 2. 简约重型车轮 (深藏青外胎 + 白色轮辋 + 橙色轮毂)
    cx, cy = 1024, 835
    d.ellipse([cx - 335, cy - 335, cx + 335, cy + 335], fill=NAVY_DARK)
    d.ellipse([cx - 185, cy - 185, cx + 185, cy + 185], fill=WHITE, outline=BORDER_BLUE, width=28)
    d.ellipse([cx - 82, cy - 82, cx + 82, cy + 82], fill=ORANGE_ACCENT, outline=NAVY_DARK, width=24)

    # 6 颗轮毂螺栓圆点
    for i in range(6):
        a = math.radians(i * 60 + 30)
        bx, by = cx + 132 * math.cos(a), cy + 132 * math.sin(a)
        _dot(d, (bx, by), 18, NAVY_DARK)

    # 3. 两侧向下车轮载荷箭头
    draw_chevron_arrow(d, (555, 760), (555, 1110), ORANGE_ACCENT, width=42, head_len=74)
    draw_chevron_arrow(d, (1493, 760), (1493, 1110), ORANGE_ACCENT, width=42, head_len=74)


def draw_02_bow_impact(c: MinimalIconCanvas):
    """02 艏部冲击载荷与构件校核系统 (BowImpact)"""
    d = c.d
    # 1. 船艏大外飘与球鼻艏剪影
    stem = cubic_bezier((690, 560), (850, 820), (960, 1080), (965, 1240), 36)
    bulb = cubic_bezier((965, 1240), (760, 1270), (775, 1440), (1055, 1440), 32)
    hull = [(690, 560), (1560, 560), (1560, 1440), (1055, 1440)] + list(reversed(bulb)) + list(reversed(stem))
    draw_round_polygon(d, hull, fill=NAVY_DARK, outline=NAVY_DARK, width=36)

    # 船艏水线橙色带 + 驾驶楼小轮廓
    water_band = [(955, 1240), (1560, 1240), (1560, 1345), (860, 1345)]
    d.polygon(water_band, fill=ORANGE_ACCENT)
    draw_round_polyline(d, stem + bulb[1:] + [(1560, 1440)], NAVY_DARK, width=36)

    # 船艏白色舷窗/甲板护栏简洁点缀
    draw_round_line(d, (1160, 740), (1440, 740), SKY_LIGHT, width=34)
    _dot(d, (1175, 920), 26, WHITE)
    _dot(d, (1325, 920), 26, WHITE)

    # 2. 三个指向艏部外飘的橙色冲击载荷箭头
    for p0, p1 in [
        ((420, 700), (695, 765)),
        ((430, 915), (785, 985)),
        ((460, 1125), (845, 1185)),
    ]:
        draw_chevron_arrow(d, p0, p1, ORANGE_ACCENT, width=40, head_len=68)

    # 3. 底部简洁海浪弧线
    w1 = cubic_bezier((390, 1520), (630, 1380), (820, 1600), (1060, 1490), 32) + cubic_bezier(
        (1060, 1490), (1280, 1390), (1440, 1570), (1650, 1470), 32
    )[1:]
    draw_round_polyline(d, w1, BORDER_BLUE, width=40)


def draw_03_bottom_slamming(c: MinimalIconCanvas):
    """03 船底砰击载荷与构件校核系统 (BottomSlamming)"""
    d = c.d
    # 1. 船体双层底横剖面 (简洁几何块)
    hull = [
        (440, 560), (440, 980),
    ] + quad_bezier((440, 980), (440, 1130), (600, 1130), 20) + [
        (1448, 1130),
    ] + quad_bezier((1448, 1130), (1608, 1130), (1608, 980), 20) + [
        (1608, 560),
    ]
    # 双层底内底区域
    db_fill = [
        (440, 845), (1608, 845), (1608, 980),
    ] + list(reversed(quad_bezier((1448, 1130), (1608, 1130), (1608, 980), 20))) + [
        (600, 1130),
    ] + list(reversed(quad_bezier((440, 980), (440, 1130), (600, 1130), 20)))

    d.polygon(db_fill, fill=NAVY_DARK)
    # 两侧货舱边舱小色块
    d.rectangle([440, 560, 560, 845], fill=SKY_LIGHT)
    d.rectangle([1488, 560, 1608, 845], fill=SKY_LIGHT)
    draw_round_polyline(d, hull, NAVY_DARK, width=40)
    draw_round_line(d, (440, 845), (1608, 845), NAVY_DARK, width=40)
    draw_round_line(d, (560, 560), (560, 845), NAVY_DARK, width=34)
    draw_round_line(d, (1488, 560), (1488, 845), NAVY_DARK, width=34)

    # 双层底 3 个标志性圆形减轻孔
    for hx in [730, 1024, 1318]:
        d.ellipse([hx - 74, 988 - 74, hx + 74, 988 + 74], fill=WHITE)

    # 平底橙色砰击受载条
    draw_round_line(d, (620, 1130), (1428, 1130), ORANGE_ACCENT, width=42)

    # 2. 三个向上砰击橙色箭头
    for ax, ay0 in [(730, 1465), (1024, 1525), (1318, 1465)]:
        draw_chevron_arrow(d, (ax, ay0), (ax, 1225), ORANGE_ACCENT, width=42, head_len=70)

    # 3. 底部海浪波峰弧线
    wave = cubic_bezier((390, 1580), (670, 1560), (800, 1390), (1024, 1390), 32) + cubic_bezier(
        (1024, 1390), (1248, 1390), (1378, 1560), (1658, 1580), 32
    )[1:]
    draw_round_polyline(d, wave, BORDER_BLUE, width=40)


def draw_04_stern_slamming(c: MinimalIconCanvas):
    """04 船艉砰击载荷与构件校核系统 (SternSlamming)"""
    d = c.d
    # 1. 方艉悬伸轮廓
    overhang = cubic_bezier((1590, 880), (1380, 915), (1120, 975), (960, 1110), 32)
    skeg = cubic_bezier((960, 1110), (850, 1220), (830, 1370), (720, 1410), 24)
    hull = [(450, 560), (1625, 560), (1590, 880)] + overhang[1:] + skeg[1:] + [(450, 1410)]
    draw_round_polygon(d, hull, fill=NAVY_DARK, outline=NAVY_DARK, width=36)

    # 舵叶
    rudder = [(1230, 965), (1385, 945), (1415, 1375), (1245, 1375)]
    draw_round_polygon(d, rudder, fill=SKY_LIGHT, outline=NAVY_DARK, width=36)

    # 螺旋桨 (橙色 3 叶简洁风格)
    px, py = 1045, 1225
    for ang in [25, 145, 265]:
        rad = math.radians(ang)
        bx, by = px + 80 * math.cos(rad), py + 80 * math.sin(rad)
        blade = ellipse_pts(bx, by, 86, 44, rot_deg=ang, steps=40)
        draw_round_polygon(d, blade, fill=ORANGE_ACCENT, outline=NAVY_DARK, width=28)
    d.ellipse([px - 42, py - 42, px + 42, py + 42], fill=NAVY_DARK)
    d.ellipse([px - 18, py - 18, px + 18, py + 18], fill=WHITE)

    # 船艉悬伸底部橙色高亮线 + 向上砰击箭头
    draw_round_polyline(d, overhang[:22], ORANGE_ACCENT, width=42)
    draw_chevron_arrow(d, (1535, 1345), (1535, 985), ORANGE_ACCENT, width=42, head_len=70)

    # 底部浪花波纹
    wave = cubic_bezier((410, 1510), (720, 1410), (960, 1590), (1250, 1465), 32) + cubic_bezier(
        (1250, 1465), (1430, 1390), (1540, 1520), (1660, 1450), 24
    )[1:]
    draw_round_polyline(d, wave, BORDER_BLUE, width=40)


def draw_05_sloshing_loads(c: MinimalIconCanvas):
    """05 液舱晃荡载荷与构件校核系统 (SloshingLoads)"""
    d = c.d
    # 1. 八边形带斜角货舱轮廓
    tank = [
        (650, 460), (1398, 460),
        (1588, 650), (1588, 1398),
        (1398, 1588), (650, 1588),
        (460, 1398), (460, 650),
    ]
    d.polygon(tank, fill=WHITE)

    # 2. 动态涌向右上角隅的钢蓝色液体
    surf = cubic_bezier((460, 1180), (800, 1215), (1090, 995), (1355, 765), 36) + cubic_bezier(
        (1355, 765), (1465, 675), (1525, 665), (1588, 720), 20
    )[1:]
    liq = surf + [(1588, 1398), (1398, 1588), (650, 1588), (460, 1398)]
    d.polygon(liq, fill=SKY_LIGHT)
    # 深一层液面波浪带
    surf2 = [(x, min(y + 135, 1550)) for (x, y) in surf]
    liq2 = surf2 + [(1588, 1398), (1398, 1588), (650, 1588), (460, 1398)]
    d.polygon(liq2, fill=STEEL_FILL)
    draw_round_polyline(d, surf, BORDER_BLUE, width=40)

    # 外框藏青粗线
    draw_round_polyline(d, tank, NAVY_DARK, width=44, closed=True)

    # 右上角隅橙色晃荡冲击高亮边 + 两个冲击箭头
    draw_round_line(d, (1398, 460), (1588, 650), ORANGE_ACCENT, width=50)
    draw_chevron_arrow(d, (1125, 815), (1420, 560), ORANGE_ACCENT, width=42, head_len=72)
    draw_chevron_arrow(d, (1245, 925), (1510, 710), ORANGE_ACCENT, width=38, head_len=64)


def draw_06_min_thickness(c: MinimalIconCanvas):
    """06 规范最小构件厚度与屈曲校核系统 (MinThickness)"""
    d = c.d
    # 1. T 型骨材 + 船体外板截面
    # T 型材立腹板与翼缘
    draw_round_polygon(d, [(915, 680), (1053, 680), (1053, 1110), (915, 1110)], fill=NAVY_DARK, outline=NAVY_DARK, width=28)
    draw_round_polygon(d, [(745, 580), (1223, 580), (1223, 685), (745, 685)], fill=STEEL_FILL, outline=NAVY_DARK, width=34)

    # 净板厚 (深藏青) + 顶部腐蚀余量层 (工程橙)
    draw_round_polygon(d, [(440, 1110), (1400, 1110), (1400, 1215), (440, 1215)], fill=ORANGE_ACCENT, outline=NAVY_DARK, width=36)
    draw_round_polygon(d, [(440, 1215), (1400, 1215), (1400, 1415), (440, 1415)], fill=NAVY_DARK, outline=NAVY_DARK, width=36)

    # 2. 参考图同款右侧双向板厚尺寸标注箭头 + 基准横杠
    draw_round_line(d, (1485, 1110), (1655, 1110), NAVY_DARK, width=38)
    draw_round_line(d, (1485, 1415), (1655, 1415), NAVY_DARK, width=38)
    draw_chevron_arrow(d, (1570, 1140), (1570, 1385), ORANGE_ACCENT, width=42, head_len=66, double_ended=True)

    # 3. 底部游标卡尺简洁刻度尺条
    draw_round_line(d, (460, 1555), (1380, 1555), BORDER_BLUE, width=36)
    for tx in range(520, 1340, 130):
        draw_round_line(d, (tx, 1500), (tx, 1555), BORDER_BLUE, width=28)


def draw_07_bracket_design(c: MinimalIconCanvas):
    """07 肘板设计与截面力学校核系统 (BracketDesign)"""
    d = c.d
    # 1. L 型垂直立柱 + 水平主梁
    vert = [(450, 460), (700, 460), (700, 1585), (450, 1585)]
    horz = [(700, 1335), (1585, 1335), (1585, 1585), (700, 1585)]
    draw_round_polygon(d, vert, fill=NAVY_DARK, outline=NAVY_DARK, width=36)
    draw_round_polygon(d, horz, fill=NAVY_DARK, outline=NAVY_DARK, width=36)

    # 2. 带光滑圆弧自由边与角落过焊孔的端部肘板
    curve = quad_bezier((700, 680), (925, 1120), (1365, 1335), 40)
    scallop = ellipse_pts(700, 1335, 95, 95, start_deg=270, end_deg=360, steps=20)
    bracket = [(700, 680)] + curve[1:] + [(1365, 1335), (795, 1335)] + list(reversed(scallop))
    draw_round_polygon(d, bracket, fill=SKY_LIGHT, outline=NAVY_DARK, width=38)

    # 自由边橙色加强折边 (Flange)
    draw_round_polyline(d, curve, ORANGE_ACCENT, width=54)
    # 内部防倾加筋线
    draw_round_line(d, (775, 1260), (1010, 1025), BORDER_BLUE, width=34)

    # 3. 顶部与右侧参考图同款臂长双向尺寸箭头
    draw_round_line(d, (700, 460), (700, 585), NAVY_DARK, width=36)
    draw_round_line(d, (1365, 460), (1365, 585), NAVY_DARK, width=36)
    draw_chevron_arrow(d, (730, 522), (1335, 522), ORANGE_ACCENT, width=40, head_len=64, double_ended=True)

    draw_round_line(d, (1450, 680), (1585, 680), NAVY_DARK, width=36)
    draw_round_line(d, (1450, 1335), (1585, 1335), NAVY_DARK, width=36)
    draw_chevron_arrow(d, (1518, 710), (1518, 1305), ORANGE_ACCENT, width=40, head_len=64, double_ended=True)


def draw_08_welding_check(c: MinimalIconCanvas):
    """08 船体结构焊接设计与校核系统 (WeldingCheck)"""
    d = c.d
    # 1. T 型接头厚钢板 (水平底板 + 垂直腹板)
    base = [(420, 1295), (1628, 1295), (1628, 1525), (420, 1525)]
    web = [(924, 520), (1124, 520), (1124, 1295), (924, 1295)]
    draw_round_polygon(d, base, fill=NAVY_DARK, outline=NAVY_DARK, width=36)
    draw_round_polygon(d, web, fill=SKY_LIGHT, outline=NAVY_DARK, width=40)

    # 2. 左右对称角焊缝截面 (左: 橙色熔池, 右: 钢蓝焊喉校核)
    weld_l = [(924, 1295), (924, 1045), (674, 1295)]
    weld_r = [(1124, 1295), (1124, 1045), (1374, 1295)]
    draw_round_polygon(d, weld_l, fill=ORANGE_ACCENT, outline=NAVY_DARK, width=36)
    draw_round_polygon(d, weld_r, fill=STEEL_FILL, outline=NAVY_DARK, width=36)
    # 右侧焊喉白色对角线 (Throat a)
    draw_round_line(d, (1124, 1295), (1245, 1175), WHITE, width=30)

    # 3. 左侧简约倾斜焊枪 + 橙色电弧火花放射线
    torch = [(480, 560), (605, 485), (795, 835), (695, 890)]
    draw_round_polygon(d, torch, fill=NAVY_DARK, outline=NAVY_DARK, width=32)
    draw_round_line(d, (745, 865), (815, 1005), ORANGE_ACCENT, width=40)

    # 简洁几何星芒火花
    ax, ay = 825, 1075
    for ang, r0, r1 in [(185, 85, 185), (145, 85, 175), (225, 85, 165), (30, 85, 155)]:
        rad = math.radians(ang)
        draw_round_line(
            d,
            (ax + math.cos(rad) * r0, ay + math.sin(rad) * r0),
            (ax + math.cos(rad) * r1, ay + math.sin(rad) * r1),
            ORANGE_ACCENT,
            width=34,
        )


def draw_09_special_hull(c: MinimalIconCanvas):
    """09 专项船体结构校核系统 (SpecialHull: 侧推器筒体 + 海底门栅格)"""
    d = c.d
    # 1. 船体艏部弯曲外板轮廓块
    curve = cubic_bezier((490, 480), (420, 960), (500, 1440), (880, 1565), 36)
    hull = curve + [(1565, 1565), (1565, 480), (490, 480)]
    draw_round_polygon(d, hull, fill=NAVY_DARK, outline=NAVY_DARK, width=36)

    # 2. 核心特征：大型圆形侧推器筒体 + 4 叶工程橙桨叶
    tx, ty, r = 1095, 1025, 315
    d.ellipse([tx - r, ty - r, tx + r, ty + r], fill=WHITE, outline=STEEL_FILL, width=48)

    for ang in [35, 125, 215, 305]:
        rad = math.radians(ang)
        bx, by = tx + 118 * math.cos(rad), ty + 118 * math.sin(rad)
        blade = ellipse_pts(bx, by, 108, 52, rot_deg=ang, steps=40)
        draw_round_polygon(d, blade, fill=ORANGE_ACCENT, outline=NAVY_DARK, width=26)
    d.ellipse([tx - 54, ty - 54, tx + 54, ty + 54], fill=NAVY_DARK)
    d.ellipse([tx - 20, ty - 20, tx + 20, ty + 20], fill=WHITE)

    # 3. 左侧嵌入式海底门格栅窗 (Sea Chest)
    sc = [(545, 915), (695, 915), (720, 1265), (585, 1265)]
    draw_round_polygon(d, sc, fill=SKY_LIGHT, outline=BORDER_BLUE, width=28)
    draw_round_line(d, (620, 930), (652, 1250), NAVY_DARK, width=28)
    draw_round_line(d, (568, 1090), (705, 1090), NAVY_DARK, width=28)


def draw_10_ship_motion(c: MinimalIconCanvas):
    """10 船舶运动与空间加速度场计算系统 (ShipMotion: 与参考图同源船形 + 运动矢角)"""
    d = c.d
    # 1. 与参考图同源的标志性简约船形 (略带 8° 纵摇运动姿态)
    cx, cy = 1024, 1040
    ang = math.radians(-8)
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(x, y):
        lx, ly = x - cx, y - cy
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)

    # 上层建筑 (白底藏青框 + 双圆舷窗 + 钢蓝烟囱)
    funnel = [rot(780, 695), rot(930, 695), rot(945, 795), rot(780, 795)]
    cabin = [rot(715, 795), rot(1015, 795), rot(1080, 995), rot(715, 995)]
    draw_round_polygon(d, funnel, fill=STEEL_FILL, outline=NAVY_DARK, width=36)
    draw_round_polygon(d, cabin, fill=WHITE, outline=NAVY_DARK, width=38)
    _dot(d, rot(815, 900), 26, NAVY_DARK)
    _dot(d, rot(925, 900), 26, NAVY_DARK)

    # 船体主壳体 (深藏青 + 底部橙色吃水带)
    hull = [rot(555, 995), rot(1500, 995), rot(1335, 1235), rot(685, 1235)]
    stripe = [rot(635, 1150), rot(1395, 1150), rot(1335, 1235), rot(685, 1235)]
    d.polygon(hull, fill=NAVY_DARK)
    d.polygon(stripe, fill=ORANGE_ACCENT)
    draw_round_polyline(d, hull, NAVY_DARK, width=38, closed=True)

    # 2. 船舶运动摇荡弧线箭头 (横摇/纵摇) + 垂向加速度双向箭头
    arc_top = ellipse_pts(980, 1024, 540, 470, start_deg=214, end_deg=312, steps=40)
    draw_round_polyline(d, arc_top, ORANGE_ACCENT, width=40)
    # 弧线两端箭头
    draw_chevron_arrow(d, arc_top[-4], arc_top[-1], ORANGE_ACCENT, width=40, head_len=64)
    draw_chevron_arrow(d, arc_top[3], arc_top[0], ORANGE_ACCENT, width=40, head_len=64)

    # 垂向空间加速度箭头 (右侧参考图风格，与上方弧线保持清晰间距)
    draw_chevron_arrow(d, (1560, 1345), (1560, 820), ORANGE_ACCENT, width=40, head_len=64, double_ended=True)

    # 3. 底部简约海浪线
    wave = cubic_bezier((410, 1495), (690, 1390), (890, 1585), (1180, 1465), 32) + cubic_bezier(
        (1180, 1465), (1380, 1385), (1510, 1545), (1655, 1470), 24
    )[1:]
    draw_round_polyline(d, wave, BORDER_BLUE, width=40)


# ==============================================================================
# 模块注册表与主入口
# ==============================================================================
MODULES = [
    ("01_Wheeldeck.png", "车辆甲板车轮载荷与构件寻优", draw_01_wheeldeck),
    ("02_BowImpact.png", "艏部冲击载荷与构件校核系统", draw_02_bow_impact),
    ("03_BottomSlamming.png", "船底砰击载荷与构件校核系统", draw_03_bottom_slamming),
    ("04_SternSlamming.png", "船艉砰击载荷与构件校核系统", draw_04_stern_slamming),
    ("05_SloshingLoads.png", "液舱晃荡载荷与构件校核系统", draw_05_sloshing_loads),
    ("06_MinThickness.png", "规范最小构件厚度与屈曲校核系统", draw_06_min_thickness),
    ("07_BracketDesign.png", "肘板设计与截面力学校核系统", draw_07_bracket_design),
    ("08_WeldingCheck.png", "船体结构焊接设计与校核系统", draw_08_welding_check),
    ("09_SpecialHull.png", "专项船体结构校核系统", draw_09_special_hull),
    ("10_ShipMotion.png", "船舶运动与空间加速度场计算系统", draw_10_ship_motion),
]


def main():
    parser = argparse.ArgumentParser(description="生成 10 大船舶计算板块简约企业门户风 PNG/ICO 图标")
    parser.add_argument("--out", default="app_icons_minimal", help="输出文件夹路径 (默认: app_icons_minimal)")
    parser.add_argument("--bg", choices=["transparent", "white"], default="transparent", help="外围背景模式 (默认: transparent)")
    parser.add_argument("--size", type=int, default=1024, help="输出 PNG 边长像素 (默认: 1024)")
    parser.add_argument("--preview", action="store_true", help="同时生成白底 2x5 总览预览图 _preview_grid.png")
    parser.add_argument("--ico", action="store_true", help="同时导出多分辨率 Windows .ico 图标至 <out>/ico/")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    ico_dir = os.path.join(args.out, "ico")
    if args.ico:
        os.makedirs(ico_dir, exist_ok=True)
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    rendered = []

    print(f"[*] 开始绘制 10 枚简约风图标 (背景: {args.bg}, 尺寸: {args.size}x{args.size})...")
    for filename, title, draw_fn in MODULES:
        canvas = MinimalIconCanvas(bg_mode=args.bg)
        draw_fn(canvas)
        img = canvas.render(out_size=args.size)
        out_path = os.path.join(args.out, filename)
        img.save(out_path, format="PNG")
        if args.ico:
            ico_name = os.path.splitext(filename)[0] + ".ico"
            ico_path = os.path.join(ico_dir, ico_name)
            img.save(ico_path, format="ICO", sizes=ico_sizes)
        rendered.append((filename, img))
        print(f"  [+] 已生成: {out_path}  ({title})")

    if args.preview:
        tile = 340
        pad = 28
        sheet = Image.new("RGBA", (5 * tile + 6 * pad, 2 * tile + 3 * pad), WHITE)
        for idx, (_, im) in enumerate(rendered):
            r, col = divmod(idx, 5)
            thumb = im.resize((tile, tile), Image.Resampling.LANCZOS)
            sheet.alpha_composite(thumb, (pad + col * (tile + pad), pad + r * (tile + pad)))
        preview_path = os.path.join(args.out, "_preview_grid.png")
        sheet.save(preview_path, format="PNG")
        print(f"[*] 已生成白底总览预览图: {preview_path}")

    print(f"[✓] 全部 10 枚 PNG 图标已保存至: {os.path.abspath(args.out)}")
    if args.ico:
        print(f"[✓] 全部 10 枚多分辨率 ICO 图标已保存至: {os.path.abspath(ico_dir)}")


if __name__ == "__main__":
    main()
