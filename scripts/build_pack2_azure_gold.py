#!/usr/bin/env python3
"""
Build Pack 2: Chibi Azure & Gold HD (128x128 Bust-Up Animated Windows Cursor Pack).

Custom theme palette matched to the sunhat blonde chibi design:
  - Deep Navy Outline:  #253152
  - Pearl Ivory White:  #FFFEFC
  - Sky Azure Ribbon:   #6AB2F5 / #BFE2FF
  - Radiant Gold Cross: #FAD258 / #FFF0A8
  - Lilac Eye Glow:     #B38CE0
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "assets" / "pack2_azure_gold"
BUST_DIR = BASE / "sprites_bust"
PREVIEW_DIR = BASE / "previews"
PACK_NAME = "ChibiAzureGold_128px_HD"
DIST_DIR = ROOT / "dist" / PACK_NAME

SIZE = 128
SS = 2  # 256x256 supersampling
SS_SIZE = SIZE * SS

# Azure-Gold Palette (RGBA)
NAVY = (37, 49, 82, 255)
WHITE = (255, 254, 252, 255)
AZURE_PALE = (212, 236, 255, 255)
AZURE_LIGHT = (132, 194, 252, 255)
AZURE = (78, 152, 236, 255)
AZURE_DEEP = (46, 108, 196, 255)
GOLD_LIGHT = (255, 240, 168, 255)
GOLD = (250, 206, 82, 255)
GOLD_DEEP = (216, 156, 36, 255)
LILAC = (182, 144, 228, 255)
CORAL_RED = (232, 76, 86, 255)
ROSE_PINK = (248, 128, 156, 255)
SWEAT_BLUE = (136, 218, 255, 255)


# ---------------------------------------------------------------------------
# Windows .CUR / .ANI Encoder + Binary Verifier
# ---------------------------------------------------------------------------

def encode_cur_bytes(img: Image.Image, hot_x: int, hot_y: int) -> bytes:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    assert (w, h) == (SIZE, SIZE)
    assert 0 <= hot_x < w and 0 <= hot_y < h
    px = rgba.load()
    xor_rows = bytearray()
    and_stride = ((w + 31) // 32) * 4
    and_rows = bytearray()
    for y in range(h - 1, -1, -1):
        and_row = bytearray(and_stride)
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                xor_rows.extend((0, 0, 0, 0))
                and_row[x >> 3] |= 0x80 >> (x & 7)
            else:
                xor_rows.extend((b, g, r, a))
        and_rows.extend(and_row)

    dib_image = bytes(xor_rows) + bytes(and_rows)
    bmp_header = struct.pack(
        "<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(dib_image), 0, 0, 0, 0
    )
    dib_data = bmp_header + dib_image
    icondir = struct.pack("<HHH", 0, 2, 1)
    entry = struct.pack("<BBBBHHII", w if w < 256 else 0, h if h < 256 else 0, 0, 0, hot_x, hot_y, len(dib_data), 22)
    return icondir + entry + dib_data


def _riff_chunk(fourcc: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if (len(payload) & 1) else b""
    return fourcc + struct.pack("<I", len(payload)) + payload + pad


def encode_ani_bytes(frames: list[Image.Image], hot_x: int, hot_y: int, jiffies: int, title: str) -> bytes:
    n_frames = len(frames)
    cur_blobs = [encode_cur_bytes(f, hot_x, hot_y) for f in frames]
    inam = _riff_chunk(b"INAM", title.encode("ascii", "replace") + b"\x00")
    iart = _riff_chunk(b"IART", b"wutonglight\x00")
    info_list = _riff_chunk(b"LIST", b"INFO" + inam + iart)
    anih_chunk = _riff_chunk(b"anih", struct.pack("<9I", 36, n_frames, n_frames, 0, 0, 0, 0, jiffies, 1))
    fram_list = _riff_chunk(b"LIST", b"fram" + b"".join(_riff_chunk(b"icon", b) for b in cur_blobs))
    body = b"ACON" + info_list + anih_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(body)) + body


def verify_ani_bytes(data: bytes, expected_frames: int, expected_hot: tuple[int, int]):
    assert data[:4] == b"RIFF" and data[8:12] == b"ACON"
    assert struct.unpack("<I", data[4:8])[0] == len(data) - 8
    pos = 12
    found_anih, icon_count = False, 0
    while pos < len(data):
        cc = data[pos : pos + 4]
        sz = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        pl = data[pos + 8 : pos + 8 + sz]
        pos += 8 + sz + (sz & 1)
        if cc == b"anih":
            f = struct.unpack("<9I", pl)
            assert f[0] == 36 and f[1] == expected_frames and (f[8] & 1) == 1
            found_anih = True
        elif cc == b"LIST" and pl[:4] == b"fram":
            fp = 4
            while fp < len(pl):
                ic_cc = pl[fp : fp + 4]
                ic_sz = struct.unpack("<I", pl[fp + 4 : fp + 8])[0]
                ic = pl[fp + 8 : fp + 8 + ic_sz]
                fp += 8 + ic_sz + (ic_sz & 1)
                if ic_cc == b"icon":
                    res, typ, cnt = struct.unpack("<HHH", ic[:6])
                    w, h, _, _, hx, hy, bres, off = struct.unpack("<BBBBHHII", ic[6:22])
                    assert (res, typ, cnt, w, h, hx, hy, off) == (0, 2, 1, SIZE, SIZE, expected_hot[0], expected_hot[1], 22)
                    assert bres == len(ic) - 22
                    assert struct.unpack("<IiiHH", ic[22:38]) == (40, SIZE, SIZE * 2, 1, 32)
                    icon_count += 1
    assert found_anih and icon_count == expected_frames


# ---------------------------------------------------------------------------
# Sprite Helpers & Azure-Gold Celestial Vector Indicators
# ---------------------------------------------------------------------------

def load_busts() -> dict[str, Image.Image]:
    names = ["wave", "question", "fist", "panic", "write", "smug", "curious", "eat", "flag"]
    return {n: Image.open(BUST_DIR / f"{n}.png").convert("RGBA") for n in names}


def add_crisp_rim(img: Image.Image, radius_px: int = 2, alpha_scale: float = 0.65, soft_bottom_preserve: bool = False) -> Image.Image:
    alpha = img.getchannel("A")
    if soft_bottom_preserve:
        solid = alpha.point(lambda p: p if p >= 150 else int(p * 0.25))
        dilated = solid.filter(ImageFilter.MaxFilter(radius_px * 2 + 1)).filter(ImageFilter.GaussianBlur(radius=0.6))
    else:
        dilated = alpha.filter(ImageFilter.MaxFilter(radius_px * 2 + 1)).filter(ImageFilter.GaussianBlur(radius=0.5))
    halo = Image.new("RGBA", img.size, (255, 255, 255, 0))
    halo.putalpha(dilated.point(lambda p: int(min(255, p * alpha_scale))))
    return Image.alpha_composite(halo, img)


def transform_bust_onto(
    canvas: Image.Image,
    sprite_src: Image.Image,
    target_h: float,
    anchor_x: float,
    anchor_bottom_y: float,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    angle_deg: float = 0.0,
    dx: float = 0.0,
    dy: float = 0.0,
    rim_alpha: float = 0.44,
):
    aspect = sprite_src.width / sprite_src.height
    w_t = max(2, int(round(target_h * aspect * scale_x)))
    h_t = max(2, int(round(target_h * scale_y)))
    resized = sprite_src.resize((w_t, h_t), Image.Resampling.LANCZOS)

    rgb = resized.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.9, percent=55, threshold=3))
    rgb = ImageEnhance.Color(rgb).enhance(1.07)
    resized = Image.merge("RGBA", (*rgb.split(), resized.getchannel("A")))

    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    if abs(angle_deg) > 0.05:
        pad = max(w_t, h_t)
        tmp = Image.new("RGBA", (w_t + pad * 2, h_t + pad * 2), (0, 0, 0, 0))
        tmp.alpha_composite(resized, (pad, pad))
        pivot = (pad + w_t / 2.0, pad + h_t * 0.88)
        rot = tmp.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=pivot)
        px = int(round((anchor_x + dx) - (pad + w_t / 2.0)))
        py = int(round((anchor_bottom_y + dy) - (pad + h_t)))
        layer.alpha_composite(rot, (px, py))
    else:
        px = int(round((anchor_x + dx) - w_t / 2.0))
        py = int(round((anchor_bottom_y + dy) - h_t))
        layer.alpha_composite(resized, (px, py))

    if rim_alpha > 0:
        layer = add_crisp_rim(layer, radius_px=2, alpha_scale=rim_alpha, soft_bottom_preserve=True)
    canvas.alpha_composite(layer)


def new_ss() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (SS_SIZE, SS_SIZE), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def flush_ss(canvas: Image.Image, ss_im: Image.Image, add_rim: bool = False, rim_alpha: float = 0.82):
    down = ss_im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    if add_rim:
        down = add_crisp_rim(down, radius_px=2, alpha_scale=rim_alpha, soft_bottom_preserve=False)
    canvas.alpha_composite(down)


def draw_gold_cross_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill=GOLD, outline=NAVY):
    """Signature golden 4-point star-cross matching her collar brooch!"""
    x, y, s = cx * SS, cy * SS, r * SS
    ir = s * 0.34
    pts = [
        (x, y - s), (x + ir, y - ir),
        (x + s, y), (x + ir, y + ir),
        (x, y + s), (x - ir, y + ir),
        (x - s, y), (x - ir, y - ir),
    ]
    draw.polygon(pts, fill=fill, outline=outline, width=max(1, int(1.3 * SS)))


def draw_azure_arrow(draw: ImageDraw.ImageDraw, tip_x: float = 4.0, tip_y: float = 4.0, scale: float = 1.0, variant: str = "standard"):
    """Pearl-White × Sky-Azure jewel pointer arrow with Radiant Gold starlight emblem."""
    tx, ty = tip_x * SS, tip_y * SS
    sc = scale * SS

    pts_1x = [
        (0.0,  0.0),
        (0.0,  39.0),
        (10.5, 30.5),
        (17.0, 44.2),
        (23.5, 41.0),
        (17.2, 27.6),
        (30.0, 26.8),
    ]
    pts = [(tx + x * sc, ty + y * sc) for x, y in pts_1x]

    if variant == "link":
        fill_col = AZURE_LIGHT
        facet_col = AZURE
        star_col = GOLD_LIGHT
    elif variant == "gold":
        fill_col = GOLD_LIGHT
        facet_col = GOLD
        star_col = AZURE
    else:
        fill_col = WHITE
        facet_col = AZURE_PALE
        star_col = GOLD

    draw.polygon(pts, fill=fill_col)

    facet_1x = [(2.0, 3.8), (27.4, 25.5), (15.2, 26.4), (10.5, 28.5)]
    draw.polygon([(tx + x * sc, ty + y * sc) for x, y in facet_1x], fill=facet_col)

    # Golden 4-point celestial cross gem
    draw_gold_cross_star(draw, tip_x + 10.6 * scale, tip_y + 21.0 * scale, 5.4 * scale, fill=star_col, outline=NAVY)
    draw.line(pts + [pts[0]], fill=NAVY, width=int(2.9 * SS), joint="curve")


def draw_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, alpha_mul: float = 1.0):
    if r <= 0.6 or alpha_mul <= 0.05:
        return
    cx_s, cy_s, r_s = cx * SS, cy * SS, r * SS
    ir = r_s * 0.28
    pts = [
        (cx_s, cy_s - r_s), (cx_s + ir, cy_s - ir),
        (cx_s + r_s, cy_s), (cx_s + ir, cy_s + ir),
        (cx_s, cy_s + r_s), (cx_s - ir, cy_s + ir),
        (cx_s - r_s, cy_s), (cx_s - ir, cy_s - ir),
    ]
    a = int(max(0, min(255, color[3] * alpha_mul)))
    draw.polygon(pts, fill=(color[0], color[1], color[2], a), outline=(NAVY[0], NAVY[1], NAVY[2], int(a * 0.9)), width=max(1, int(1.2 * SS)))


def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color=AZURE_LIGHT, alpha_mul: float = 1.0):
    if r <= 0.8 or alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, color[3] * alpha_mul)))
    col = (color[0], color[1], color[2], a)
    wh = (255, 255, 255, int(a * 0.92))
    ik = (NAVY[0], NAVY[1], NAVY[2], int(a * 0.95))
    pts = []
    for k in range(36):
        t = (k / 36.0) * 2 * math.pi
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx * SS + hx * (r * SS / 16.0), cy * SS + hy * (r * SS / 16.0)))
    draw.polygon(pts, fill=wh, outline=wh, width=max(1, int(3.2 * SS)))
    draw.polygon(pts, fill=col, outline=ik, width=max(1, int(1.9 * SS)))
    hlx, hly = (cx - r * 0.34) * SS, (cy - r * 0.25) * SS
    hr = r * 0.16 * SS
    draw.ellipse([hlx - hr, hly - hr, hlx + hr, hly + hr], fill=(255, 255, 255, int(a * 0.85)))


def draw_question_mark(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float = 1.0):
    x, y, s = cx * SS, cy * SS, scale * SS
    box = [x - 9.2 * s, y - 14.0 * s, x + 9.2 * s, y + 1.8 * s]
    draw.arc(box, start=190, end=55, fill=WHITE, width=int(10.5 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 6.2 * s)], fill=WHITE, width=int(10.5 * s))
    draw.ellipse([x - 5.8 * s, y + 9.5 * s, x + 5.8 * s, y + 21.1 * s], fill=WHITE)
    draw.arc(box, start=190, end=55, fill=NAVY, width=int(7.4 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 6.0 * s)], fill=NAVY, width=int(7.4 * s))
    draw.ellipse([x - 4.3 * s, y + 11.0 * s, x + 4.3 * s, y + 19.6 * s], fill=NAVY)
    draw.arc(box, start=194, end=52, fill=AZURE_LIGHT, width=int(4.2 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 5.6 * s)], fill=AZURE_LIGHT, width=int(4.0 * s))
    draw.ellipse([x - 2.6 * s, y + 12.7 * s, x + 2.6 * s, y + 17.9 * s], fill=GOLD)


def draw_sweat_drop(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, alpha_mul: float = 1.0):
    if alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, 255 * alpha_mul)))
    x, y, s = cx * SS, cy * SS, r * SS
    pts = [
        (x, y - 2.3 * s), (x + 1.35 * s, y + 0.25 * s), (x + 1.15 * s, y + 1.55 * s),
        (x, y + 2.05 * s), (x - 1.15 * s, y + 1.55 * s), (x - 1.35 * s, y + 0.25 * s),
    ]
    draw.polygon(pts, fill=(255, 255, 255, a), outline=(255, 255, 255, a), width=max(1, int(2.4 * SS)))
    draw.polygon(pts, fill=(SWEAT_BLUE[0], SWEAT_BLUE[1], SWEAT_BLUE[2], a), outline=(NAVY[0], NAVY[1], NAVY[2], a), width=max(1, int(1.5 * SS)))
    draw.ellipse([x - 0.45*s, y + 0.35*s, x - 0.05*s, y + 0.95*s], fill=(255, 255, 255, a))


def draw_loading_ring(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, angle_deg: float, thickness: float = 5.8, dots_mode: bool = False):
    x, y, r = cx * SS, cy * SS, radius * SS
    w = int(thickness * SS)
    box = [x - r, y - r, x + r, y + r]

    if dots_mode:
        n = 8
        for i in range(n):
            ang = math.radians(angle_deg + i * (360.0 / n))
            bx = x + math.cos(ang) * r
            by = y + math.sin(ang) * r
            t = (i + 1) / n
            br = (2.0 + 2.6 * t) * SS
            col = GOLD if i >= n - 2 else (AZURE_LIGHT if i >= n - 5 else AZURE_PALE)
            a = int(85 + 170 * t)
            draw.ellipse([bx - br - 1.6*SS, by - br - 1.6*SS, bx + br + 1.6*SS, by + br + 1.6*SS], fill=(255, 255, 255, int(a * 0.92)))
            draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(col[0], col[1], col[2], a), outline=(NAVY[0], NAVY[1], NAVY[2], a), width=max(1, int(1.2 * SS)))
    else:
        draw.ellipse(box, outline=(255, 255, 255, 130), width=w + int(4.0 * SS))
        draw.ellipse(box, outline=(37, 49, 82, 95), width=w + int(1.4 * SS))
        draw.arc(box, start=angle_deg, end=angle_deg + 162, fill=AZURE_LIGHT, width=w)
        draw.arc(box, start=angle_deg + 180, end=angle_deg + 312, fill=GOLD, width=w)
        head_ang = math.radians(angle_deg + 312)
        hx = x + math.cos(head_ang) * r
        hy = y + math.sin(head_ang) * r
        dr = 5.0 * SS
        draw.ellipse([hx - dr, hy - dr, hx + dr, hy + dr], fill=WHITE, outline=NAVY, width=max(1, int(1.5 * SS)))


def draw_double_arrow(draw: ImageDraw.ImageDraw, angle_deg: float, spread: float = 44.0, cx: float = 64.0, cy: float = 64.0):
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot(px: float, py: float) -> tuple[float, float]:
        return ((cx + px * ca - py * sa) * SS, (cy + px * sa + py * ca) * SS)

    head, tip, shaft_half, wing_half = 17.0, spread, 5.8, 16.0
    pts = [
        rot(-tip, 0), rot(-tip + head, -wing_half), rot(-tip + head, -shaft_half),
        rot(tip - head, -shaft_half), rot(tip - head, -wing_half), rot(tip, 0),
        rot(tip - head, wing_half), rot(tip - head, shaft_half),
        rot(-tip + head, shaft_half), rot(-tip + head, wing_half),
    ]
    draw.polygon(pts, fill=AZURE_PALE)
    facet = [rot(-tip + 4, 0), rot(-tip + head, -wing_half + 3), rot(tip - head, -shaft_half + 1), rot(tip - 4, 0)]
    draw.polygon(facet, fill=WHITE)
    draw.line(pts + [pts[0]], fill=NAVY, width=int(3.0 * SS), joint="curve")

    # Signature golden 4-point star-cross center gem
    draw_gold_cross_star(draw, cx, cy, 11.5, fill=GOLD, outline=NAVY)


def draw_up_arrow(draw: ImageDraw.ImageDraw, tip_x: float = 24.0, tip_y: float = 4.0):
    tx, ty = tip_x * SS, tip_y * SS
    pts_1x = [(0, 0), (17.5, 22), (7.2, 22), (7.2, 44), (-7.2, 44), (-7.2, 22), (-17.5, 22)]
    pts = [(tx + x * SS, ty + y * SS) for x, y in pts_1x]
    draw.polygon(pts, fill=AZURE_PALE)
    draw.line(pts + [pts[0]], fill=NAVY, width=int(2.8 * SS), joint="curve")
    draw_gold_cross_star(draw, tip_x, tip_y + 21.5, 6.2, fill=GOLD, outline=NAVY)


def draw_crosshair(draw: ImageDraw.ImageDraw, cx: float, cy: float, pulse: float = 0.0):
    x, y = cx * SS, cy * SS
    r_in = (7.0 + pulse * 1.4) * SS
    r_out = (24.5 + pulse * 2.2) * SS
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p1, p2 = (x + dx * r_in, y + dy * r_in), (x + dx * r_out, y + dy * r_out)
        draw.line([p1, p2], fill=NAVY, width=int(6.2 * SS))
        draw.line([p1, p2], fill=AZURE_LIGHT, width=int(2.8 * SS))
    dr = 3.8 * SS
    draw.ellipse([x - dr, y - dr, x + dr, y + dr], fill=GOLD, outline=NAVY, width=int(1.4 * SS))


def draw_ibeam(draw: ImageDraw.ImageDraw, cx: float = 18.0, cy: float = 48.0):
    x, y = cx * SS, cy * SS
    half_h, serif = 34.0 * SS, 10.5 * SS
    draw.line([(x, y - half_h), (x, y + half_h)], fill=NAVY, width=int(6.8 * SS))
    draw.line([(x - serif, y - half_h), (x + serif, y - half_h)], fill=NAVY, width=int(6.0 * SS))
    draw.line([(x - serif, y + half_h), (x + serif, y + half_h)], fill=NAVY, width=int(6.0 * SS))
    draw.line([(x, y - half_h + 1*SS), (x, y + half_h - 1*SS)], fill=AZURE_PALE, width=int(3.0 * SS))
    draw.line([(x - serif + 1*SS, y - half_h), (x + serif - 1*SS, y - half_h)], fill=AZURE_PALE, width=int(2.4 * SS))
    draw.line([(x - serif + 1*SS, y + half_h), (x + serif - 1*SS, y + half_h)], fill=AZURE_PALE, width=int(2.4 * SS))
    draw_gold_cross_star(draw, cx, cy, 5.8, fill=GOLD, outline=NAVY)


def draw_pen_nib(draw: ImageDraw.ImageDraw, tip_x: float = 4.0, tip_y: float = 4.0, tilt: float = 0.0):
    rad = math.radians(tilt)
    ca, sa = math.cos(rad), math.sin(rad)

    def pt(ux: float, uy: float) -> tuple[float, float]:
        return ((tip_x + ux * ca - uy * sa) * SS, (tip_y + ux * sa + uy * ca) * SS)

    body = [pt(0, 0), pt(16.5, 5.5), pt(42.0, 31.0), pt(31.0, 42.0), pt(5.5, 16.5)]
    draw.polygon(body, fill=AZURE)
    nib = [pt(0, 0), pt(15.5, 6.2), pt(6.2, 15.5)]
    draw.polygon(nib, fill=WHITE, outline=NAVY, width=int(2.2 * SS))
    band = [pt(15.5, 6.2), pt(21.5, 12.2), pt(12.2, 21.5), pt(6.2, 15.5)]
    draw.polygon(band, fill=GOLD, outline=NAVY, width=int(2.0 * SS))
    draw.line(body + [body[0]], fill=NAVY, width=int(2.8 * SS), joint="curve")


def draw_no_badge(draw: ImageDraw.ImageDraw, cx: float = 25.0, cy: float = 25.0, pulse: float = 0.0):
    x, y = cx * SS, cy * SS
    r = (19.2 + pulse * 1.1) * SS
    box = [x - r, y - r, x + r, y + r]
    draw.ellipse(box, fill=(255, 242, 244, 240), outline=NAVY, width=int(3.0 * SS))
    draw.ellipse(box, outline=CORAL_RED, width=int(6.6 * SS))
    draw.ellipse(box, outline=NAVY, width=int(2.0 * SS))
    d = r * 0.64
    draw.line([(x - d, y - d), (x + d, y + d)], fill=NAVY, width=int(8.0 * SS))
    draw.line([(x - d, y - d), (x + d, y + d)], fill=CORAL_RED, width=int(4.8 * SS))


def draw_move_arrows(draw: ImageDraw.ImageDraw, cx: float = 64.0, cy: float = 64.0, offset: float = 45.0):
    for ang_deg in (0, 90, 180, 270):
        rad = math.radians(ang_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def rot(ux: float, uy: float) -> tuple[float, float]:
            return ((cx + ux * ca - uy * sa) * SS, (cy + ux * sa + uy * ca) * SS)

        pts = [rot(offset + 14.0, 0), rot(offset - 2.5, -13.0), rot(offset + 2.0, 0), rot(offset - 2.5, 13.0)]
        draw.polygon(pts, fill=GOLD if ang_deg in (90, 270) else AZURE_LIGHT)
        draw.line(pts + [pts[0]], fill=NAVY, width=int(2.6 * SS), joint="curve")


def draw_pin_badge(draw: ImageDraw.ImageDraw, tip_x: float = 24.0, tip_y: float = 46.0):
    x, y = tip_x * SS, tip_y * SS
    r = 16.0 * SS
    cy_p = y - 27.0 * SS
    pts = [(x, y)]
    for k in range(32):
        ang = math.radians(155 + k * (230 / 31.0))
        pts.append((x + math.cos(ang) * r, cy_p + math.sin(ang) * r))
    draw.polygon(pts, fill=AZURE)
    draw.line(pts + [pts[0]], fill=NAVY, width=int(2.8 * SS), joint="curve")
    ir = 6.6 * SS
    draw.ellipse([x - ir, cy_p - ir, x + ir, cy_p + ir], fill=GOLD_LIGHT, outline=NAVY, width=int(2.0 * SS))


def draw_person_badge(draw: ImageDraw.ImageDraw, cx: float = 23.0, cy: float = 80.0):
    x, y = cx * SS, cy * SS
    draw.ellipse([x - 7.0*SS, y - 15.0*SS, x + 7.0*SS, y - 1.0*SS], fill=LILAC, outline=NAVY, width=int(2.4 * SS))
    draw.pieslice([x - 13.5*SS, y + 1.5*SS, x + 13.5*SS, y + 24.0*SS], 180, 360, fill=AZURE_LIGHT, outline=NAVY, width=int(2.4 * SS))


# ---------------------------------------------------------------------------
# Build All 17 Azure-Gold HD 128x128 Cursors
# ---------------------------------------------------------------------------

def build_all_cursors(sprites: dict[str, Image.Image]) -> list[dict]:
    N = 12
    specs: list[dict] = []

    def add_spec(stem, reg_key, cn_name, en_name, pose_label, hot, jiffies, frames):
        specs.append({
            "file": f"{stem}.ani",
            "stem": stem,
            "reg_key": reg_key,
            "cn_name": cn_name,
            "en_name": en_name,
            "pose_label": pose_label,
            "hotspot": hot,
            "jiffies": jiffies,
            "frames": frames,
        })

    # Note: Sunhat brim is wider (~182x186), so target_h=91..95 fits cleanly inside x=28..126 with zero clipping!

    # 1. Normal Select — smug (闭眼抱臂得意) + Pearl-Azure-Gold pointer + golden starlights
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = math.sin(phase) * 2.5
        sway = math.sin(phase) * 2.8
        sy = 1.0 + 0.022 * math.cos(phase)
        sx = 1.0 - 0.014 * math.cos(phase)
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["smug"], target_h=93.0, anchor_x=80.0, anchor_bottom_y=126.0, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-bob)
        ss_a, da = new_ss()
        draw_azure_arrow(da, 4.0, 4.0, scale=1.0, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        sp1 = max(0.0, math.sin(phase))
        sp2 = max(0.0, math.sin(phase + math.pi))
        draw_sparkle(d, 116.0, 22.0 - sp1 * 3.5, 6.4 * (0.4 + 0.6 * sp1), GOLD, alpha_mul=sp1)
        draw_sparkle(d, 44.0, 24.0 - sp2 * 2.5, 5.0 * (0.4 + 0.6 * sp2), AZURE_LIGHT, alpha_mul=sp2)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("01_Normal", "Arrow", "正常选择", "Normal Select", "闭眼抱臂得意 + 星芒", (4, 4), 5, frames)

    # 2. Help Select — question (托腮疑惑) + animated sky-azure/gold '?'
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 3.8
        bob = math.sin(phase) * 2.0
        q_y = 20.0 - math.sin(phase + 0.6) * 4.8
        q_sc = 0.88 + 0.12 * math.sin(phase + 0.6)
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["question"], target_h=91.0, anchor_x=76.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss_a, da = new_ss()
        draw_azure_arrow(da, 4.0, 4.0, scale=0.98, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        draw_question_mark(d, 113.0, q_y, scale=q_sc)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("02_Help", "Help", "帮助选择", "Help Select", "托腮疑惑 + 浮动蓝金问号", (4, 4), 5, frames)

    # 3. Working in Background — curious (歪头戳脸) + orbiting azure/gold beads
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 3.5
        bob = abs(math.sin(phase)) * 2.5
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["curious"], target_h=89.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_loading_ring(d, 24.0, 84.0, radius=17.5, angle_deg=t * 360.0, dots_mode=True)
        flush_ss(c, ss)
        ss_a, da = new_ss()
        draw_azure_arrow(da, 4.0, 4.0, scale=0.98, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        frames.append(c)
    add_spec("03_Working", "AppStarting", "后台运行", "Working in Background", "歪头戳脸 + 蓝金加载珠", (4, 4), 4, frames)

    # 4. Busy — eat (幸福眯眼啃面包) centered inside glowing Azure & Gold celestial ring!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        chomp = math.sin(phase * 2.0)
        sy = 1.0 - 0.052 * max(0.0, chomp) + 0.024 * max(0.0, -chomp)
        sx = 1.0 + 0.048 * max(0.0, chomp) - 0.020 * max(0.0, -chomp)
        sway = math.sin(phase) * 2.2
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss_bg, dbg = new_ss()
        draw_loading_ring(dbg, 64.0, 64.0, radius=57.5, angle_deg=t * 360.0, thickness=5.8, dots_mode=False)
        flush_ss(c, ss_bg)
        transform_bust_onto(c, sprites["eat"], target_h=86.0, anchor_x=64.0, anchor_bottom_y=108.0, scale_x=sx, scale_y=sy, angle_deg=sway)
        ss_fg, dfg = new_ss()
        sp = max(0.0, math.sin(phase * 2.0 + 0.8))
        draw_sparkle(dfg, 102.0, 27.0 - sp * 3.0, 6.0 * (0.4 + 0.6 * sp), GOLD, alpha_mul=sp)
        flush_ss(c, ss_fg)
        frames.append(c)
    add_spec("04_Busy", "Wait", "忙碌 / 加载中", "Busy", "眯眼啃面包 + 蓝金光环", (64, 64), 4, frames)

    # 5. Precision Select — Azure-Gold crosshair + flag (举小红旗)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.0
        bob = abs(math.sin(phase)) * 2.4
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=84.0, anchor_x=78.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_crosshair(d, 27.0, 27.0, pulse=math.sin(phase))
        flush_ss(c, ss, add_rim=True, rim_alpha=0.85)
        frames.append(c)
    add_spec("05_Precision", "Crosshair", "精准选择", "Precision Select", "蓝金准星 + 举小红旗", (27, 27), 5, frames)

    # 6. Text Select — Azure-Gold I-beam + write (翻书本记笔记)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        write_bob = abs(math.sin(phase * 2.0)) * 2.6
        sway = math.sin(phase) * 2.2
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["write"], target_h=92.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-write_bob)
        ss, d = new_ss()
        draw_ibeam(d, 17.0, 48.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.85)
        frames.append(c)
    add_spec("06_Text", "IBeam", "文本选择", "Text Select", "蓝金光标线 + 翻本记笔记", (17, 48), 5, frames)

    # 7. Handwriting — Azure-Gold pen nib + write
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        tilt = math.sin(phase * 2.0) * 5.0
        bob = abs(math.sin(phase * 2.0)) * 2.6
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["write"], target_h=89.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 2.2, dy=-bob)
        ss, d = new_ss()
        draw_pen_nib(d, 4.0, 4.0, tilt=tilt)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("07_Handwriting", "NWPen", "手写", "Handwriting", "蓝金钢笔 + 翻本记笔记", (4, 4), 4, frames)

    # 8. Unavailable — crimson-navy ⊘ badge + gloomy panic shivering + extra sweat drop!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        jitter_x = (3.0 if i % 2 == 0 else -3.0) * (0.7 + 0.3 * math.sin(phase))
        hop = abs(math.sin(phase * 2.0)) * 2.6
        drop_prog = (t * 2.0) % 1.0
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["panic"], target_h=90.0, anchor_x=79.0, anchor_bottom_y=126.0, dx=jitter_x, dy=-hop)
        ss_no, d_no = new_ss()
        draw_no_badge(d_no, 25.0, 25.0, pulse=math.sin(phase * 2.0))
        flush_ss(c, ss_no, add_rim=True, rim_alpha=0.85)
        ss, d = new_ss()
        draw_sweat_drop(d, 117.0, 22.0 + drop_prog * 14.0, 4.4, alpha_mul=1.0 - drop_prog * 0.7)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("08_Unavailable", "No", "不可用 / 禁止", "Unavailable", "禁止标 + 黑脸惊慌发抖", (25, 25), 4, frames)

    # 9-12. Resize Cursors (NS, EW, NWSE, NESW) — Pearl-Azure double arrows + Golden Star-Cross gem
    resize_defs = [
        ("09_ResizeNS",   "SizeNS",   "垂直调整大小",   "Vertical Resize",    90.0),
        ("10_ResizeEW",   "SizeWE",   "水平调整大小",   "Horizontal Resize",   0.0),
        ("11_ResizeNWSE", "SizeNWSE", "沿对角线调整 1", "Diagonal Resize 1",  45.0),
        ("12_ResizeNESW", "SizeNESW", "沿对角线调整 2", "Diagonal Resize 2", 135.0),
    ]
    for stem, reg, cn, en, ang in resize_defs:
        frames = []
        for i in range(N):
            t = i / N
            phase = t * 2 * math.pi
            spread = 43.0 + math.sin(phase) * 5.8
            c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            ss_a, da = new_ss()
            draw_double_arrow(da, angle_deg=ang, spread=spread)
            flush_ss(c, ss_a, add_rim=True, rim_alpha=0.82)
            ss, d = new_ss()
            sp = max(0.0, math.sin(phase))
            rad_perp = math.radians(ang + 90)
            draw_sparkle(d, 64.0 + math.cos(rad_perp) * 24.0, 64.0 + math.sin(rad_perp) * 24.0, 5.4 * sp, GOLD, alpha_mul=sp)
            flush_ss(c, ss)
            frames.append(c)
        add_spec(stem, reg, cn, en, "天蓝白+金十字星双箭头", (64, 64), 5, frames)

    # 13. Move — fist (元气握拳笑) bust centered + pulsing 4-way Azure & Gold arrowheads
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bounce = abs(math.sin(phase)) * 4.0
        sy = 1.0 + 0.036 * math.sin(phase * 2.0)
        sx = 1.0 - 0.026 * math.sin(phase * 2.0)
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss_a, da = new_ss()
        draw_move_arrows(da, 64.0, 64.0, offset=45.0 + math.sin(phase) * 3.0)
        flush_ss(c, ss_a, add_rim=True, rim_alpha=0.85)
        transform_bust_onto(c, sprites["fist"], target_h=76.0, anchor_x=64.0, anchor_bottom_y=103.0, scale_x=sx, scale_y=sy, dy=-bounce)
        frames.append(c)
    add_spec("13_Move", "SizeAll", "移动", "Move", "蓝金四向箭头 + 元气握拳", (64, 64), 5, frames)

    # 14. Alternate Select — Azure-Gold upward arrow + flag
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.2
        bob = abs(math.sin(phase)) * 2.6
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=87.0, anchor_x=80.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_up_arrow(d, 24.0, 4.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("14_Alternate", "UpArrow", "候选 / 向上选择", "Alternate Select", "蓝金向上箭头 + 举小红旗", (24, 4), 5, frames)

    # 15. Link Select — Glowing Azure arrow + wave (左举手招手笑) + floating rose-pink heart & gold star!
    # Positioned slightly right-down so her raised left waving hand sits clearly below the arrow tail!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        hop = abs(math.sin(phase)) * 4.5
        sway = math.sin(phase) * 3.5
        sy = 1.0 + 0.032 * math.sin(phase * 2.0)
        sx = 1.0 - 0.022 * math.sin(phase * 2.0)
        heart_t = (t + 0.15) % 1.0
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["wave"], target_h=89.0, anchor_x=82.0, anchor_bottom_y=126.0, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-hop)
        ss_a, da = new_ss()
        draw_azure_arrow(da, 4.0, 4.0, scale=0.98, variant="link")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        h_alpha = math.sin(heart_t * math.pi)
        draw_heart(d, 113.0 + math.sin(heart_t * 6.28) * 3.0, 34.0 - heart_t * 19.0, 7.6 + 1.8 * h_alpha, ROSE_PINK, alpha_mul=h_alpha)
        sp = max(0.0, math.sin(phase + 1.2))
        draw_sparkle(d, 44.0, 36.0 - sp * 2.5, 4.8 * (0.4 + 0.6 * sp), GOLD, alpha_mul=sp)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("15_Link", "Hand", "链接选择", "Link Select", "天蓝箭头 + 招手 + 爱心星芒", (4, 4), 4, frames)

    # 16. Location Select (Win11) — Azure-Gold map pin locked at (24, 46) + flag
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 3.0
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=85.0, anchor_x=80.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 3.2, dy=-bob)
        ss, d = new_ss()
        draw_pin_badge(d, 24.0, 46.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("16_Location", "Pin", "位置选择 (Win11)", "Location Select", "蓝金定位针 + 举小红旗", (24, 46), 5, frames)

    # 17. Person Select (Win11) — Gold arrow + Lilac/Azure person badge + wave
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 3.0
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["wave"], target_h=86.0, anchor_x=83.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 2.8, dy=-bob)
        ss, d = new_ss()
        draw_person_badge(d, 22.0, 82.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        ss_a, da = new_ss()
        draw_azure_arrow(da, 4.0, 4.0, scale=0.96, variant="gold")
        flush_ss(c, ss_a, add_rim=True)
        frames.append(c)
    add_spec("17_Person", "Person", "人物选择 (Win11)", "Person Select", "星金箭头 + 人物标 + 招手", (4, 4), 5, frames)

    return specs


def save_outputs(specs: list[dict]):
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    manifest = []
    atlas = Image.new("RGBA", (SIZE * 12, SIZE * len(specs)), (0, 0, 0, 0))

    for row_idx, s in enumerate(specs):
        ani_bytes = encode_ani_bytes(
            s["frames"],
            hot_x=s["hotspot"][0],
            hot_y=s["hotspot"][1],
            jiffies=s["jiffies"],
            title=f"Chibi AzureGold {s['en_name']}",
        )
        verify_ani_bytes(ani_bytes, len(s["frames"]), s["hotspot"])
        (DIST_DIR / s["file"]).write_bytes(ani_bytes)

        for col_idx, fr in enumerate(s["frames"]):
            atlas.alpha_composite(fr, (col_idx * SIZE, row_idx * SIZE))

        duration_ms = int(round(s["jiffies"] * (1000.0 / 60.0)))
        s["frames"][0].save(
            PREVIEW_DIR / f"{s['stem']}.gif",
            save_all=True,
            append_images=s["frames"][1:],
            duration=duration_ms,
            loop=0,
            disposal=2,
        )

        manifest.append({
            "stem": s["stem"],
            "file": s["file"],
            "reg_key": s["reg_key"],
            "cn_name": s["cn_name"],
            "en_name": s["en_name"],
            "pose_label": s["pose_label"],
            "size": SIZE,
            "hotspot": list(s["hotspot"]),
            "frames": len(s["frames"]),
            "jiffies": s["jiffies"],
            "fps": round(60.0 / s["jiffies"], 1),
            "bytes": len(ani_bytes),
        })

    (PREVIEW_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    atlas.save(PREVIEW_DIR / "atlas_128.webp", format="WEBP", quality=85, method=4)
    print(f"Saved Pack 2 HD atlas: {PREVIEW_DIR / 'atlas_128.webp'} ({(PREVIEW_DIR / 'atlas_128.webp').stat().st_size / 1024:.1f} KB)")

    # Dual-theme 128x128 HD verification sheet + simulated 48px downscale strip
    cols = 6
    rows = math.ceil(len(specs) / cols)
    tile_w, tile_h = 156, 168
    sheet_w = cols * tile_w
    small_strip_h = 96
    sheet_h = rows * tile_h * 2 + 56 + small_strip_h

    verify = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 36))
    vd = ImageDraw.Draw(verify)

    for theme_idx, (bg_col, txt_col, sub_col, y_off, label) in enumerate([
        ((24, 29, 44), (242, 245, 252), (165, 178, 204), 0, "PACK 2 AZURE-GOLD HD 128x128 DARK THEME (1:1 Native + Hotspot Cross)"),
        ((244, 247, 252), (28, 34, 48), (105, 116, 138), rows * tile_h + 26, "PACK 2 AZURE-GOLD HD 128x128 LIGHT THEME (1:1 Native, Frame 3)"),
    ]):
        vd.rectangle([0, y_off, sheet_w, y_off + rows * tile_h + 26], fill=bg_col)
        vd.text((12, y_off + 7), label, fill=txt_col)
        for idx, s in enumerate(specs):
            r, c = divmod(idx, cols)
            x0, y0 = c * tile_w, y_off + 26 + r * tile_h
            border_c = (44, 54, 78) if theme_idx == 0 else (218, 224, 236)
            vd.rectangle([x0 + 4, y0 + 4, x0 + tile_w - 4, y0 + tile_h - 4], outline=border_c)
            fr = s["frames"][0 if theme_idx == 0 else 3]
            zx, zy = x0 + (tile_w - SIZE) // 2, y0 + 8
            verify.paste(fr, (zx, zy), fr)
            if theme_idx == 0:
                hx, hy = zx + s["hotspot"][0], zy + s["hotspot"][1]
                vd.line([(hx - 7, hy), (hx + 7, hy)], fill=(255, 70, 200), width=1)
                vd.line([(hx, hy - 7), (hx, hy + 7)], fill=(255, 70, 200), width=1)
            vd.text((x0 + 10, y0 + 139), s["stem"], fill=txt_col)
            vd.text((x0 + 10, y0 + 152), f"hot={s['hotspot']} {s['jiffies']}j", fill=sub_col)

    sy_off = rows * tile_h * 2 + 52
    vd.rectangle([0, sy_off, sheet_w, sheet_h], fill=(30, 36, 52))
    vd.text((12, sy_off + 6), "SIMULATED WINDOWS 48px DOWNSCALE CLARITY CHECK (01..15)", fill=(235, 242, 252))
    for i, s in enumerate(specs[:15]):
        small = s["frames"][0].resize((48, 48), Image.Resampling.LANCZOS)
        verify.paste(small, (12 + i * 60, sy_off + 30), small)

    verify.save(PREVIEW_DIR / "_verify_all_cursors.png")
    print(f"Successfully built & binary-verified {len(specs)} Pack 2 HD .ani cursors in {DIST_DIR}")


def main():
    sprites = load_busts()
    specs = build_all_cursors(sprites)
    save_outputs(specs)


if __name__ == "__main__":
    main()
