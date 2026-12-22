#!/usr/bin/env python3
"""
Build a complete 128x128 HD bust-up animated Windows cursor pack (.ani)
and preview assets from the extracted chibi bust sprites.

Why 128x128 + Bust-Up Framing?
  - Keeps 100% of the character's expressive face, eyes, braids, chest ribbon,
    and pose props (notepad, pastry, red flag, raised hands) at ultra-crisp HD.
  - Stays razor-sharp on Windows 10/11 2K/4K high-DPI displays AND keeps facial
    expressions super readable even when Windows scales pointers down to 48px/32px.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BUST_DIR = ROOT / "assets" / "sprites_bust"
PACK_NAME = "ChibiMintCrimson_128px_HD"
DIST_DIR = ROOT / "dist" / PACK_NAME
PREVIEW_DIR = ROOT / "assets" / "previews"

SIZE = 128
SS = 2  # 2x supersampling = 256x256 vector canvas -> silky anti-aliased 128x128
SS_SIZE = SIZE * SS

# Theme Palette (RGBA)
INK = (42, 33, 40, 255)
WHITE = (255, 253, 251, 255)
MINT_LIGHT = (218, 247, 237, 255)
MINT = (162, 224, 204, 255)
MINT_DEEP = (106, 186, 162, 255)
CRIMSON_LIGHT = (244, 96, 98, 255)
CRIMSON = (218, 56, 62, 255)
LILAC = (188, 142, 222, 255)
GOLD = (255, 232, 148, 255)
SWEAT_BLUE = (128, 212, 255, 255)


# ---------------------------------------------------------------------------
# Windows .CUR and .ANI Binary Encoder + Verifier (128x128 32-bit BGRA DIB)
# ---------------------------------------------------------------------------

def encode_cur_bytes(img: Image.Image, hot_x: int, hot_y: int) -> bytes:
    """Encode a 128x128 RGBA image into a native 32-bit BGRA Windows .CUR binary."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    assert w == SIZE and h == SIZE, f"Expected {SIZE}x{SIZE}, got {w}x{h}"
    assert 0 <= hot_x < w and 0 <= hot_y < h, f"Hotspot out of range: {(hot_x, hot_y)}"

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
        "<IiiHHIIiiII",
        40,              # biSize
        w,               # biWidth
        h * 2,           # biHeight (XOR + AND)
        1,               # biPlanes
        32,              # biBitCount
        0,               # biCompression = BI_RGB
        len(dib_image),  # biSizeImage
        0, 0, 0, 0,
    )
    dib_data = bmp_header + dib_image
    icondir = struct.pack("<HHH", 0, 2, 1)  # type=2 (CUR), count=1
    entry = struct.pack(
        "<BBBBHHII",
        w if w < 256 else 0,
        h if h < 256 else 0,
        0, 0,
        hot_x, hot_y,
        len(dib_data),
        22,
    )
    return icondir + entry + dib_data


def _riff_chunk(fourcc: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if (len(payload) & 1) else b""
    return fourcc + struct.pack("<I", len(payload)) + payload + pad


def encode_ani_bytes(
    frames: list[Image.Image],
    hot_x: int,
    hot_y: int,
    jiffies: int = 5,
    title: str = "Chibi HD Cursor",
    author: str = "wutonglight",
) -> bytes:
    """Encode a list of 128x128 RGBA images into a native Windows RIFF ACON .ANI binary."""
    n_frames = len(frames)
    cur_blobs = [encode_cur_bytes(f, hot_x, hot_y) for f in frames]

    inam = _riff_chunk(b"INAM", title.encode("ascii", "replace") + b"\x00")
    iart = _riff_chunk(b"IART", author.encode("ascii", "replace") + b"\x00")
    info_list = _riff_chunk(b"LIST", b"INFO" + inam + iart)

    anih_payload = struct.pack("<9I", 36, n_frames, n_frames, 0, 0, 0, 0, jiffies, 1)
    anih_chunk = _riff_chunk(b"anih", anih_payload)

    icon_chunks = b"".join(_riff_chunk(b"icon", blob) for blob in cur_blobs)
    fram_list = _riff_chunk(b"LIST", b"fram" + icon_chunks)

    body = b"ACON" + info_list + anih_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(body)) + body


def verify_ani_bytes(data: bytes, expected_frames: int, expected_hot: tuple[int, int]):
    """Parse back an encoded .ANI file to guarantee Windows binary compliance."""
    assert data[:4] == b"RIFF"
    riff_size = struct.unpack("<I", data[4:8])[0]
    assert riff_size == len(data) - 8
    assert data[8:12] == b"ACON"

    pos = 12
    found_anih = False
    icon_count = 0
    while pos < len(data):
        fourcc = data[pos : pos + 4]
        size = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        payload = data[pos + 8 : pos + 8 + size]
        pos += 8 + size + (size & 1)
        if fourcc == b"anih":
            fields = struct.unpack("<9I", payload)
            assert fields[0] == 36 and fields[1] == expected_frames and (fields[8] & 1) == 1
            found_anih = True
        elif fourcc == b"LIST" and payload[:4] == b"fram":
            fpos = 4
            while fpos < len(payload):
                ic_cc = payload[fpos : fpos + 4]
                ic_sz = struct.unpack("<I", payload[fpos + 4 : fpos + 8])[0]
                ic_data = payload[fpos + 8 : fpos + 8 + ic_sz]
                fpos += 8 + ic_sz + (ic_sz & 1)
                if ic_cc == b"icon":
                    res, typ, cnt = struct.unpack("<HHH", ic_data[:6])
                    w, h, _, _, hx, hy, bres, off = struct.unpack("<BBBBHHII", ic_data[6:22])
                    assert res == 0 and typ == 2 and cnt == 1
                    assert (w, h) == (SIZE, SIZE)
                    assert (hx, hy) == expected_hot
                    assert off == 22 and bres == len(ic_data) - 22
                    bi_sz, bi_w, bi_h, bi_p, bi_bpp = struct.unpack("<IiiHH", ic_data[22:38])
                    assert (bi_sz, bi_w, bi_h, bi_p, bi_bpp) == (40, SIZE, SIZE * 2, 1, 32)
                    icon_count += 1
    assert found_anih and icon_count == expected_frames


# ---------------------------------------------------------------------------
# Sprite Helpers & High-Craft 256x256 Supersampled Vector Indicators
# ---------------------------------------------------------------------------

def load_bust_sprites() -> dict[str, Image.Image]:
    names = [
        "wave", "question_body", "fist", "panic_body",
        "write", "smug", "curious", "eat", "flag",
    ]
    return {n: Image.open(BUST_DIR / f"{n}.png").convert("RGBA") for n in names}


def add_crisp_rim(img: Image.Image, radius_px: int = 2, alpha_scale: float = 0.65, soft_bottom_preserve: bool = False) -> Image.Image:
    """
    Add a clean bright contrast rim so dark anime lineart and pointers stay crisp
    on both dark-mode IDEs and white browser pages.
    When soft_bottom_preserve=True, softly tapers the rim on semi-transparent bottom
    fade pixels so the bust fade remains silky with zero grey fringe.
    """
    alpha = img.getchannel("A")
    if soft_bottom_preserve:
        # Only rim solid contour pixels (avoid haloing the dreamy bottom alpha fade)
        solid = alpha.point(lambda p: p if p >= 150 else int(p * 0.25))
        dilated = solid.filter(ImageFilter.MaxFilter(radius_px * 2 + 1))
        dilated = dilated.filter(ImageFilter.GaussianBlur(radius=0.6))
    else:
        dilated = alpha.filter(ImageFilter.MaxFilter(radius_px * 2 + 1))
        dilated = dilated.filter(ImageFilter.GaussianBlur(radius=0.5))

    halo = Image.new("RGBA", img.size, (255, 255, 255, 0))
    h_alpha = dilated.point(lambda p: int(min(255, p * alpha_scale)))
    halo.putalpha(h_alpha)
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
    rim_alpha: float = 0.45,
):
    """
    Composite a bust-up chibi onto the 128x128 canvas with sub-pixel precision,
    gentle unsharp enhancement, and clean dark-mode contour rim.
    """
    aspect = sprite_src.width / sprite_src.height
    w_t = max(2, int(round(target_h * aspect * scale_x)))
    h_t = max(2, int(round(target_h * scale_y)))
    resized = sprite_src.resize((w_t, h_t), Image.Resampling.LANCZOS)

    # Subtle clarity & vibrancy boost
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


def flush_ss(canvas: Image.Image, ss_im: Image.Image, add_rim: bool = False, rim_alpha: float = 0.80):
    down = ss_im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    if add_rim:
        down = add_crisp_rim(down, radius_px=2, alpha_scale=rim_alpha, soft_bottom_preserve=False)
    canvas.alpha_composite(down)


def draw_themed_arrow(
    draw: ImageDraw.ImageDraw,
    tip_x: float = 4.0,
    tip_y: float = 4.0,
    scale: float = 1.0,
    variant: str = "standard",
):
    """
    Razor-sharp jewel-like anime pointer arrow sized cleanly for 128x128
    (remains bold and unmistakable even when scaled down to 48px/32px!).
    """
    tx, ty = tip_x * SS, tip_y * SS
    sc = scale * SS

    # Sleek ~44px tall anime arrow relative to tip
    pts_1x = [
        (0.0,  0.0),     # razor-sharp tip
        (0.0,  40.0),    # left wing bottom
        (10.8, 31.2),    # inner notch left
        (17.5, 45.2),    # tail bottom-left
        (24.0, 42.0),    # tail bottom-right
        (17.6, 28.4),    # inner notch right
        (30.6, 27.6),    # right wing tip
    ]
    pts = [(tx + x * sc, ty + y * sc) for x, y in pts_1x]

    if variant == "link":
        fill_col = (250, 114, 118, 255)
        facet_col = CRIMSON
        accent_col = WHITE
    elif variant == "mint":
        fill_col = MINT_LIGHT
        facet_col = MINT
        accent_col = CRIMSON_LIGHT
    else:
        fill_col = WHITE
        facet_col = MINT_LIGHT
        accent_col = CRIMSON_LIGHT

    draw.polygon(pts, fill=fill_col)

    # Right jewel facet
    facet_1x = [
        (2.0,  3.8),
        (28.0, 26.2),
        (15.6, 27.0),
        (10.8, 29.2),
    ]
    facet = [(tx + x * sc, ty + y * sc) for x, y in facet_1x]
    draw.polygon(facet, fill=facet_col)

    # Signature crimson/white diamond gem
    gem_cx, gem_cy = tx + 10.6 * sc, ty + 21.8 * sc
    gr = 4.9 * sc
    gem = [
        (gem_cx, gem_cy - gr),
        (gem_cx + gr * 0.82, gem_cy),
        (gem_cx, gem_cy + gr),
        (gem_cx - gr * 0.82, gem_cy),
    ]
    draw.polygon(gem, fill=accent_col, outline=INK, width=max(1, int(1.5 * SS)))

    # Crisp dark anime ink outline (2.8px at 128 -> ~1px at 48)
    draw.line(pts + [pts[0]], fill=INK, width=int(2.9 * SS), joint="curve")


def draw_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, alpha_mul: float = 1.0):
    if r <= 0.6 or alpha_mul <= 0.05:
        return
    cx_s, cy_s, r_s = cx * SS, cy * SS, r * SS
    ir = r_s * 0.30
    pts = [
        (cx_s, cy_s - r_s), (cx_s + ir, cy_s - ir),
        (cx_s + r_s, cy_s), (cx_s + ir, cy_s + ir),
        (cx_s, cy_s + r_s), (cx_s - ir, cy_s + ir),
        (cx_s - r_s, cy_s), (cx_s - ir, cy_s - ir),
    ]
    a = int(max(0, min(255, color[3] * alpha_mul)))
    draw.polygon(pts, fill=(color[0], color[1], color[2], a), outline=(INK[0], INK[1], INK[2], int(a * 0.9)), width=max(1, int(1.3 * SS)))


def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color=CRIMSON_LIGHT, alpha_mul: float = 1.0):
    if r <= 0.8 or alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, color[3] * alpha_mul)))
    col = (color[0], color[1], color[2], a)
    wh = (255, 255, 255, int(a * 0.92))
    ik = (INK[0], INK[1], INK[2], int(a * 0.95))
    pts = []
    for k in range(36):
        t = (k / 36.0) * 2 * math.pi
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx * SS + hx * (r * SS / 16.0), cy * SS + hy * (r * SS / 16.0)))
    draw.polygon(pts, fill=wh, outline=wh, width=max(1, int(3.2 * SS)))
    draw.polygon(pts, fill=col, outline=ik, width=max(1, int(1.9 * SS)))
    # Cute glossy highlight dot on upper-left lobe
    hlx, hly = (cx - r * 0.34) * SS, (cy - r * 0.25) * SS
    hr = r * 0.16 * SS
    draw.ellipse([hlx - hr, hly - hr, hlx + hr, hly + hr], fill=(255, 255, 255, int(a * 0.85)))


def draw_question_mark(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float = 1.0):
    x, y, s = cx * SS, cy * SS, scale * SS
    box = [x - 9.2 * s, y - 14.0 * s, x + 9.2 * s, y + 1.8 * s]
    # White contrast halo
    draw.arc(box, start=190, end=55, fill=WHITE, width=int(10.5 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 6.2 * s)], fill=WHITE, width=int(10.5 * s))
    draw.ellipse([x - 5.8 * s, y + 9.5 * s, x + 5.8 * s, y + 21.1 * s], fill=WHITE)
    # Ink border
    draw.arc(box, start=190, end=55, fill=INK, width=int(7.4 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 6.0 * s)], fill=INK, width=int(7.4 * s))
    draw.ellipse([x - 4.3 * s, y + 11.0 * s, x + 4.3 * s, y + 19.6 * s], fill=INK)
    # Crimson inner core
    draw.arc(box, start=194, end=52, fill=CRIMSON_LIGHT, width=int(4.2 * s))
    draw.line([(x + 0.5 * s, y - 0.2 * s), (x, y + 5.6 * s)], fill=CRIMSON_LIGHT, width=int(4.0 * s))
    draw.ellipse([x - 2.6 * s, y + 12.7 * s, x + 2.6 * s, y + 17.9 * s], fill=CRIMSON_LIGHT)


def draw_sweat_drop(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, alpha_mul: float = 1.0):
    if alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, 255 * alpha_mul)))
    x, y, s = cx * SS, cy * SS, r * SS
    pts = [
        (x, y - 2.3 * s),
        (x + 1.35 * s, y + 0.25 * s),
        (x + 1.15 * s, y + 1.55 * s),
        (x, y + 2.05 * s),
        (x - 1.15 * s, y + 1.55 * s),
        (x - 1.35 * s, y + 0.25 * s),
    ]
    draw.polygon(pts, fill=(255, 255, 255, a), outline=(255, 255, 255, a), width=max(1, int(2.4 * SS)))
    draw.polygon(pts, fill=(SWEAT_BLUE[0], SWEAT_BLUE[1], SWEAT_BLUE[2], a), outline=(INK[0], INK[1], INK[2], a), width=max(1, int(1.5 * SS)))
    # Glossy dot
    draw.ellipse([x - 0.45*s, y + 0.35*s, x - 0.05*s, y + 0.95*s], fill=(255, 255, 255, a))


def draw_loading_ring(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    angle_deg: float,
    thickness: float = 6.0,
    dots_mode: bool = False,
):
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
            col = CRIMSON_LIGHT if i >= n - 2 else (MINT if i >= n - 5 else MINT_LIGHT)
            a = int(85 + 170 * t)
            draw.ellipse([bx - br - 1.6*SS, by - br - 1.6*SS, bx + br + 1.6*SS, by + br + 1.6*SS], fill=(255, 255, 255, int(a * 0.92)))
            draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(col[0], col[1], col[2], a), outline=(INK[0], INK[1], INK[2], a), width=max(1, int(1.2 * SS)))
    else:
        draw.ellipse(box, outline=(255, 255, 255, 130), width=w + int(4.0 * SS))
        draw.ellipse(box, outline=(42, 33, 40, 95), width=w + int(1.4 * SS))
        draw.arc(box, start=angle_deg, end=angle_deg + 162, fill=MINT, width=w)
        draw.arc(box, start=angle_deg + 180, end=angle_deg + 312, fill=CRIMSON_LIGHT, width=w)
        head_ang = math.radians(angle_deg + 312)
        hx = x + math.cos(head_ang) * r
        hy = y + math.sin(head_ang) * r
        dr = 5.0 * SS
        draw.ellipse([hx - dr, hy - dr, hx + dr, hy + dr], fill=WHITE, outline=INK, width=max(1, int(1.5 * SS)))


def draw_double_arrow(draw: ImageDraw.ImageDraw, angle_deg: float, spread: float = 44.0, cx: float = 64.0, cy: float = 64.0):
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot(px: float, py: float) -> tuple[float, float]:
        return ((cx + px * ca - py * sa) * SS, (cy + px * sa + py * ca) * SS)

    head = 17.0
    tip = spread
    shaft_half = 5.8
    wing_half = 16.0
    pts = [
        rot(-tip, 0),
        rot(-tip + head, -wing_half),
        rot(-tip + head, -shaft_half),
        rot(tip - head, -shaft_half),
        rot(tip - head, -wing_half),
        rot(tip, 0),
        rot(tip - head, wing_half),
        rot(tip - head, shaft_half),
        rot(-tip + head, shaft_half),
        rot(-tip + head, wing_half),
    ]
    draw.polygon(pts, fill=MINT_LIGHT)
    # Subtle white upper facet
    facet = [rot(-tip + 4, 0), rot(-tip + head, -wing_half + 3), rot(tip - head, -shaft_half + 1), rot(tip - 4, 0)]
    draw.polygon(facet, fill=(238, 252, 247, 255))
    draw.line(pts + [pts[0]], fill=INK, width=int(3.0 * SS), joint="curve")

    # Crimson ribbon center diamond gem
    gr = 9.8
    gem = [rot(0, -gr), rot(gr, 0), rot(0, gr), rot(-gr, 0)]
    draw.polygon(gem, fill=CRIMSON_LIGHT, outline=INK, width=int(2.2 * SS))
    hr = 3.5
    hl = [rot(0, -hr), rot(hr, 0), rot(0, hr), rot(-hr, 0)]
    draw.polygon(hl, fill=WHITE)


def draw_up_arrow(draw: ImageDraw.ImageDraw, tip_x: float = 24.0, tip_y: float = 4.0):
    tx, ty = tip_x * SS, tip_y * SS
    pts_1x = [
        (0.0, 0.0), (17.5, 22.0), (7.2, 22.0), (7.2, 44.0),
        (-7.2, 44.0), (-7.2, 22.0), (-17.5, 22.0),
    ]
    pts = [(tx + x * SS, ty + y * SS) for x, y in pts_1x]
    draw.polygon(pts, fill=MINT_LIGHT)
    draw.line(pts + [pts[0]], fill=INK, width=int(2.8 * SS), joint="curve")
    gem = [(tx, ty + 16*SS), (tx + 5.2*SS, ty + 21.5*SS), (tx, ty + 27*SS), (tx - 5.2*SS, ty + 21.5*SS)]
    draw.polygon(gem, fill=CRIMSON_LIGHT, outline=INK, width=int(1.7 * SS))


def draw_crosshair(draw: ImageDraw.ImageDraw, cx: float, cy: float, pulse: float = 0.0):
    x, y = cx * SS, cy * SS
    r_in = (7.0 + pulse * 1.4) * SS
    r_out = (24.5 + pulse * 2.2) * SS
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p1 = (x + dx * r_in, y + dy * r_in)
        p2 = (x + dx * r_out, y + dy * r_out)
        draw.line([p1, p2], fill=INK, width=int(6.2 * SS))
        draw.line([p1, p2], fill=MINT_LIGHT, width=int(2.8 * SS))
    dr = 3.6 * SS
    draw.ellipse([x - dr, y - dr, x + dr, y + dr], fill=CRIMSON_LIGHT, outline=INK, width=int(1.4 * SS))


def draw_ibeam(draw: ImageDraw.ImageDraw, cx: float = 18.0, cy: float = 46.0):
    x, y = cx * SS, cy * SS
    half_h = 34.0 * SS
    serif = 10.5 * SS
    draw.line([(x, y - half_h), (x, y + half_h)], fill=INK, width=int(6.8 * SS))
    draw.line([(x - serif, y - half_h), (x + serif, y - half_h)], fill=INK, width=int(6.0 * SS))
    draw.line([(x - serif, y + half_h), (x + serif, y + half_h)], fill=INK, width=int(6.0 * SS))
    draw.line([(x, y - half_h + 1*SS), (x, y + half_h - 1*SS)], fill=MINT_LIGHT, width=int(3.0 * SS))
    draw.line([(x - serif + 1*SS, y - half_h), (x + serif - 1*SS, y - half_h)], fill=MINT_LIGHT, width=int(2.4 * SS))
    draw.line([(x - serif + 1*SS, y + half_h), (x + serif - 1*SS, y + half_h)], fill=MINT_LIGHT, width=int(2.4 * SS))
    gr = 4.8 * SS
    draw.polygon([(x, y - gr), (x + gr, y), (x, y + gr), (x - gr, y)], fill=CRIMSON_LIGHT, outline=INK, width=int(1.4 * SS))


def draw_pen_nib(draw: ImageDraw.ImageDraw, tip_x: float = 4.0, tip_y: float = 4.0, tilt: float = 0.0):
    rad = math.radians(tilt)
    ca, sa = math.cos(rad), math.sin(rad)

    def pt(ux: float, uy: float) -> tuple[float, float]:
        return ((tip_x + ux * ca - uy * sa) * SS, (tip_y + ux * sa + uy * ca) * SS)

    body = [pt(0, 0), pt(16.5, 5.5), pt(42.0, 31.0), pt(31.0, 42.0), pt(5.5, 16.5)]
    draw.polygon(body, fill=CRIMSON_LIGHT)
    nib = [pt(0, 0), pt(15.5, 6.2), pt(6.2, 15.5)]
    draw.polygon(nib, fill=MINT_LIGHT, outline=INK, width=int(2.2 * SS))
    band = [pt(15.5, 6.2), pt(21.5, 12.2), pt(12.2, 21.5), pt(6.2, 15.5)]
    draw.polygon(band, fill=GOLD, outline=INK, width=int(2.0 * SS))
    draw.line(body + [body[0]], fill=INK, width=int(2.8 * SS), joint="curve")


def draw_no_badge(draw: ImageDraw.ImageDraw, cx: float = 25.0, cy: float = 25.0, pulse: float = 0.0):
    x, y = cx * SS, cy * SS
    r = (19.5 + pulse * 1.1) * SS
    box = [x - r, y - r, x + r, y + r]
    draw.ellipse(box, fill=(255, 242, 242, 240), outline=INK, width=int(3.0 * SS))
    draw.ellipse(box, outline=CRIMSON, width=int(6.8 * SS))
    draw.ellipse(box, outline=INK, width=int(2.0 * SS))
    d = r * 0.64
    draw.line([(x - d, y - d), (x + d, y + d)], fill=INK, width=int(8.2 * SS))
    draw.line([(x - d, y - d), (x + d, y + d)], fill=CRIMSON, width=int(5.0 * SS))


def draw_move_arrows(draw: ImageDraw.ImageDraw, cx: float = 64.0, cy: float = 64.0, offset: float = 45.0):
    for ang_deg in (0, 90, 180, 270):
        rad = math.radians(ang_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def rot(ux: float, uy: float) -> tuple[float, float]:
            return ((cx + ux * ca - uy * sa) * SS, (cy + ux * sa + uy * ca) * SS)

        pts = [rot(offset + 14.5, 0), rot(offset - 2.5, -13.5), rot(offset + 2.0, 0), rot(offset - 2.5, 13.5)]
        draw.polygon(pts, fill=CRIMSON_LIGHT if ang_deg in (90, 270) else MINT_LIGHT)
        draw.line(pts + [pts[0]], fill=INK, width=int(2.6 * SS), joint="curve")


def draw_pin_badge(draw: ImageDraw.ImageDraw, tip_x: float = 24.0, tip_y: float = 46.0):
    x, y = tip_x * SS, tip_y * SS
    r = 16.0 * SS
    cy_p = y - 27.0 * SS
    pts = [(x, y)]
    for k in range(32):
        ang = math.radians(155 + k * (230 / 31.0))
        pts.append((x + math.cos(ang) * r, cy_p + math.sin(ang) * r))
    draw.polygon(pts, fill=CRIMSON_LIGHT)
    draw.line(pts + [pts[0]], fill=INK, width=int(2.8 * SS), joint="curve")
    ir = 6.6 * SS
    draw.ellipse([x - ir, cy_p - ir, x + ir, cy_p + ir], fill=MINT_LIGHT, outline=INK, width=int(2.0 * SS))


def draw_person_badge(draw: ImageDraw.ImageDraw, cx: float = 24.0, cy: float = 78.0):
    x, y = cx * SS, cy * SS
    draw.ellipse([x - 7.0*SS, y - 15.0*SS, x + 7.0*SS, y - 1.0*SS], fill=LILAC, outline=INK, width=int(2.4 * SS))
    draw.pieslice([x - 13.5*SS, y + 1.5*SS, x + 13.5*SS, y + 24.0*SS], 180, 360, fill=MINT, outline=INK, width=int(2.4 * SS))


# ---------------------------------------------------------------------------
# Build All 17 HD 128x128 Bust-Up Animated Cursors
# ---------------------------------------------------------------------------

def build_all_cursors(sprites: dict[str, Image.Image]) -> list[dict]:
    N = 12
    specs: list[dict] = []

    def add_spec(
        stem: str,
        reg_key: str,
        cn_name: str,
        en_name: str,
        pose_label: str,
        hot: tuple[int, int],
        jiffies: int,
        frames: list[Image.Image],
    ):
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

    # 1. Normal Select — USER CHOICE: smug (闭眼抱臂得意) bust-up + jewel pointer arrow
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = math.sin(phase) * 2.6
        sway = math.sin(phase) * 3.0
        sy = 1.0 + 0.022 * math.cos(phase)
        sx = 1.0 - 0.014 * math.cos(phase)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["smug"], target_h=99.0, anchor_x=80.0, anchor_bottom_y=126.0, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-bob)
        ss_a, da = new_ss()
        draw_themed_arrow(da, 4.0, 4.0, scale=1.0, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        sp1 = max(0.0, math.sin(phase))
        sp2 = max(0.0, math.sin(phase + math.pi))
        draw_sparkle(d, 114.0, 22.0 - sp1 * 3.5, 6.2 * (0.4 + 0.6 * sp1), GOLD, alpha_mul=sp1)
        draw_sparkle(d, 46.0, 26.0 - sp2 * 2.5, 4.8 * (0.4 + 0.6 * sp2), MINT_LIGHT, alpha_mul=sp2)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("01_Normal", "Arrow", "正常选择", "Normal Select", "闭眼抱臂得意（高清半身）", (4, 4), 5, frames)

    # 2. Help Select — question_body (托腮疑惑) bust-up + animated crimson '?'
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.0
        bob = math.sin(phase) * 2.2
        q_y = 22.0 - math.sin(phase + 0.6) * 5.0
        q_sc = 0.90 + 0.12 * math.sin(phase + 0.6)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["question_body"], target_h=96.0, anchor_x=76.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss_a, da = new_ss()
        draw_themed_arrow(da, 4.0, 4.0, scale=0.98, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        draw_question_mark(d, 112.0, q_y, scale=q_sc)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("02_Help", "Help", "帮助选择", "Help Select", "托腮疑惑 + 浮动问号", (4, 4), 5, frames)

    # 3. Working in Background — curious (歪头戳脸) bust-up + orbiting mint/crimson beads
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 3.8
        bob = abs(math.sin(phase)) * 2.6

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["curious"], target_h=94.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_loading_ring(d, 26.0, 82.0, radius=18.5, angle_deg=t * 360.0, dots_mode=True)
        flush_ss(c, ss)
        ss_a, da = new_ss()
        draw_themed_arrow(da, 4.0, 4.0, scale=0.98, variant="standard")
        flush_ss(c, ss_a, add_rim=True)
        frames.append(c)
    add_spec("03_Working", "AppStarting", "后台运行", "Working in Background", "歪头戳脸 + 加载珠环", (4, 4), 4, frames)

    # 4. Busy — eat (啃面包干饭) centered bust inside glowing loading ring + chomp squash-stretch!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        chomp = math.sin(phase * 2.0)
        sy = 1.0 - 0.052 * max(0.0, chomp) + 0.024 * max(0.0, -chomp)
        sx = 1.0 + 0.048 * max(0.0, chomp) - 0.020 * max(0.0, -chomp)
        sway = math.sin(phase) * 2.4

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss_bg, dbg = new_ss()
        draw_loading_ring(dbg, 64.0, 64.0, radius=57.0, angle_deg=t * 360.0, thickness=5.8, dots_mode=False)
        flush_ss(c, ss_bg)
        transform_bust_onto(c, sprites["eat"], target_h=93.0, anchor_x=64.0, anchor_bottom_y=112.0, scale_x=sx, scale_y=sy, angle_deg=sway)
        ss_fg, dfg = new_ss()
        sp = max(0.0, math.sin(phase * 2.0 + 0.8))
        draw_sparkle(dfg, 99.0, 29.0 - sp * 3.0, 5.8 * (0.4 + 0.6 * sp), GOLD, alpha_mul=sp)
        flush_ss(c, ss_fg)
        frames.append(c)
    add_spec("04_Busy", "Wait", "忙碌 / 加载中", "Busy", "啃面包干饭 + 旋转光环", (64, 64), 4, frames)

    # 5. Precision Select — crisp crosshair + flag (举小红旗) bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.2
        bob = abs(math.sin(phase)) * 2.4

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=90.0, anchor_x=79.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_crosshair(d, 28.0, 28.0, pulse=math.sin(phase))
        flush_ss(c, ss, add_rim=True, rim_alpha=0.85)
        frames.append(c)
    add_spec("05_Precision", "Crosshair", "精准选择", "Precision Select", "呼吸准星 + 举小红旗", (28, 28), 5, frames)

    # 6. Text Select — crisp I-beam + write (拿小本本记笔记) bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        write_bob = abs(math.sin(phase * 2.0)) * 2.8
        sway = math.sin(phase) * 2.4

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["write"], target_h=97.0, anchor_x=80.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-write_bob)
        ss, d = new_ss()
        draw_ibeam(d, 18.0, 48.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.85)
        frames.append(c)
    add_spec("06_Text", "IBeam", "文本选择", "Text Select", "定制光标线 + 拿小本本写字", (18, 48), 5, frames)

    # 7. Handwriting — fountain pen tip + write (拿小本本记笔记) bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        tilt = math.sin(phase * 2.0) * 5.0
        bob = abs(math.sin(phase * 2.0)) * 2.8

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["write"], target_h=94.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 2.4, dy=-bob)
        ss, d = new_ss()
        draw_pen_nib(d, 4.0, 4.0, tilt=tilt)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("07_Handwriting", "NWPen", "手写", "Handwriting", "钢笔尖 + 拿小本本写字", (4, 4), 4, frames)

    # 8. Unavailable — crimson ⊘ badge + panic_body (惊慌举手冒汗) shivering!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        jitter_x = (3.2 if i % 2 == 0 else -3.2) * (0.7 + 0.3 * math.sin(phase))
        hop = abs(math.sin(phase * 2.0)) * 2.8
        drop_prog = (t * 2.0) % 1.0

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["panic_body"], target_h=95.0, anchor_x=78.0, anchor_bottom_y=126.0, dx=jitter_x, dy=-hop)
        ss_no, d_no = new_ss()
        draw_no_badge(d_no, 26.0, 26.0, pulse=math.sin(phase * 2.0))
        flush_ss(c, ss_no, add_rim=True, rim_alpha=0.85)
        ss, d = new_ss()
        draw_sweat_drop(d, 114.0, 20.0 + drop_prog * 14.0, 4.6, alpha_mul=1.0 - drop_prog * 0.7)
        draw_sweat_drop(d, 120.0, 34.0 + ((drop_prog + 0.5) % 1.0) * 11.0, 3.4, alpha_mul=1.0 - ((drop_prog + 0.5) % 1.0) * 0.7)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("08_Unavailable", "No", "不可用 / 禁止", "Unavailable", "禁止标 + 惊慌发抖冒汗", (26, 26), 4, frames)

    # 9-12. Resize Cursors (NS, EW, NWSE, NESW) — Clean Mint+Crimson ribbon arrows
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
            flush_ss(c, ss_a, add_rim=True, rim_alpha=0.80)
            ss, d = new_ss()
            sp = max(0.0, math.sin(phase))
            rad_perp = math.radians(ang + 90)
            draw_sparkle(d, 64.0 + math.cos(rad_perp) * 23.0, 64.0 + math.sin(rad_perp) * 23.0, 5.2 * sp, GOLD, alpha_mul=sp)
            flush_ss(c, ss)
            frames.append(c)
        add_spec(stem, reg, cn, en, "薄荷绿+红蝴蝶结双箭头", (64, 64), 5, frames)

    # 13. Move — fist (握拳干劲满满) bust centered + bold pulsing 4-way arrows!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bounce = abs(math.sin(phase)) * 4.2
        sy = 1.0 + 0.036 * math.sin(phase * 2.0)
        sx = 1.0 - 0.026 * math.sin(phase * 2.0)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss_a, da = new_ss()
        draw_move_arrows(da, 64.0, 64.0, offset=44.0 + math.sin(phase) * 3.0)
        flush_ss(c, ss_a, add_rim=True, rim_alpha=0.85)
        transform_bust_onto(c, sprites["fist"], target_h=82.0, anchor_x=64.0, anchor_bottom_y=106.0, scale_x=sx, scale_y=sy, dy=-bounce)
        frames.append(c)
    add_spec("13_Move", "SizeAll", "移动", "Move", "四向箭头 + 元气握拳", (64, 64), 5, frames)

    # 14. Alternate Select — upward themed arrow + flag (举小红旗) bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.5
        bob = abs(math.sin(phase)) * 2.8

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=94.0, anchor_x=80.0, anchor_bottom_y=126.0, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_up_arrow(d, 24.0, 4.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("14_Alternate", "UpArrow", "候选 / 向上选择", "Alternate Select", "向上箭头 + 举小红旗", (24, 4), 5, frames)

    # 15. Link Select — crimson link arrow + wave (开心招手笑) bust-up + floating heart!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        hop = abs(math.sin(phase)) * 5.0
        sway = math.sin(phase) * 3.8
        sy = 1.0 + 0.032 * math.sin(phase * 2.0)
        sx = 1.0 - 0.022 * math.sin(phase * 2.0)
        heart_t = (t + 0.15) % 1.0

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["wave"], target_h=96.0, anchor_x=79.0, anchor_bottom_y=126.0, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-hop)
        ss_a, da = new_ss()
        draw_themed_arrow(da, 4.0, 4.0, scale=1.0, variant="link")
        flush_ss(c, ss_a, add_rim=True)
        ss, d = new_ss()
        h_alpha = math.sin(heart_t * math.pi)
        draw_heart(d, 111.0 + math.sin(heart_t * 6.28) * 3.0, 36.0 - heart_t * 21.0, 7.6 + 2.0 * h_alpha, CRIMSON_LIGHT, alpha_mul=h_alpha)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("15_Link", "Hand", "链接选择", "Link Select", "绯红箭头 + 开心招手 + 爱心", (4, 4), 4, frames)

    # 16. Location Select (Win11) — crimson map pin locked at (24, 46) + flag bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 3.2
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["flag"], target_h=92.0, anchor_x=80.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 3.5, dy=-bob)
        ss, d = new_ss()
        draw_pin_badge(d, 24.0, 46.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        frames.append(c)
    add_spec("16_Location", "Pin", "位置选择 (Win11)", "Location Select", "定位针 + 举小红旗", (24, 46), 5, frames)

    # 17. Person Select (Win11) — mint arrow + person badge + wave bust-up
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 3.2
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_bust_onto(c, sprites["wave"], target_h=92.0, anchor_x=81.0, anchor_bottom_y=126.0, angle_deg=math.sin(phase) * 3.0, dy=-bob)
        ss, d = new_ss()
        draw_person_badge(d, 24.0, 82.0)
        flush_ss(c, ss, add_rim=True, rim_alpha=0.82)
        ss_a, da = new_ss()
        draw_themed_arrow(da, 4.0, 4.0, scale=0.98, variant="mint")
        flush_ss(c, ss_a, add_rim=True)
        frames.append(c)
    add_spec("17_Person", "Person", "人物选择 (Win11)", "Person Select", "人物标 + 开心招手", (4, 4), 5, frames)

    return specs


def save_outputs(specs: list[dict]):
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    # Clean stale old preview strips/gifs before saving HD ones
    for old in PREVIEW_DIR.glob("*_strip.png"):
        old.unlink()
    for old in PREVIEW_DIR.glob("*.gif"):
        old.unlink()

    manifest = []
    # Build crisp HD 128x128 animated WebP atlas (12 cols x 17 rows = 1536 x 2176)
    atlas = Image.new("RGBA", (SIZE * 12, SIZE * len(specs)), (0, 0, 0, 0))

    for row_idx, s in enumerate(specs):
        ani_bytes = encode_ani_bytes(
            s["frames"],
            hot_x=s["hotspot"][0],
            hot_y=s["hotspot"][1],
            jiffies=s["jiffies"],
            title=f"Chibi HD {s['en_name']}",
            author="wutonglight",
        )
        verify_ani_bytes(ani_bytes, len(s["frames"]), s["hotspot"])
        (DIST_DIR / s["file"]).write_bytes(ani_bytes)

        for col_idx, fr in enumerate(s["frames"]):
            atlas.alpha_composite(fr, (col_idx * SIZE, row_idx * SIZE))

        # Save native 128x128 GIF for GitHub README preview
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

    # Save crisp WebP atlas for interactive preview (high quality, fast load!)
    atlas.save(PREVIEW_DIR / "atlas_128.webp", format="WEBP", quality=86, method=4)
    print(f"Saved HD atlas: {PREVIEW_DIR / 'atlas_128.webp'} ({(PREVIEW_DIR / 'atlas_128.webp').stat().st_size / 1024:.1f} KB)")

    # Build dual-theme 128x128 HD verification sheet + simulated 48x48 downscale strip!
    cols = 6
    rows = math.ceil(len(specs) / cols)
    tile_w, tile_h = 156, 168
    sheet_w = cols * tile_w
    small_strip_h = 96
    sheet_h = rows * tile_h * 2 + 56 + small_strip_h

    verify = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 36))
    vd = ImageDraw.Draw(verify)

    for theme_idx, (bg_col, txt_col, sub_col, y_off, label) in enumerate([
        ((26, 30, 40), (242, 245, 250), (165, 175, 195), 0, "HD 128x128 DARK THEME (1:1 Native + Hotspot Cross)"),
        ((244, 246, 250), (30, 34, 44), (105, 114, 132), rows * tile_h + 26, "HD 128x128 LIGHT THEME (1:1 Native, Frame 3)"),
    ]):
        vd.rectangle([0, y_off, sheet_w, y_off + rows * tile_h + 26], fill=bg_col)
        vd.text((12, y_off + 7), label, fill=txt_col)
        for idx, s in enumerate(specs):
            r, c = divmod(idx, cols)
            x0 = c * tile_w
            y0 = y_off + 26 + r * tile_h
            border_c = (46, 52, 68) if theme_idx == 0 else (220, 224, 232)
            vd.rectangle([x0 + 4, y0 + 4, x0 + tile_w - 4, y0 + tile_h - 4], outline=border_c)

            fr = s["frames"][0 if theme_idx == 0 else 3]
            zx = x0 + (tile_w - SIZE) // 2
            zy = y0 + 8
            verify.paste(fr, (zx, zy), fr)

            if theme_idx == 0:
                hx = zx + s["hotspot"][0]
                hy = zy + s["hotspot"][1]
                vd.line([(hx - 7, hy), (hx + 7, hy)], fill=(255, 70, 200), width=1)
                vd.line([(hx, hy - 7), (hx, hy + 7)], fill=(255, 70, 200), width=1)

            vd.text((x0 + 10, y0 + 139), s["stem"], fill=txt_col)
            vd.text((x0 + 10, y0 + 152), f"hot={s['hotspot']} {s['jiffies']}j", fill=sub_col)

    # Bottom strip: simulated Windows 48x48 downscale preview of key cursors
    sy_off = rows * tile_h * 2 + 52
    vd.rectangle([0, sy_off, sheet_w, sheet_h], fill=(32, 36, 48))
    vd.text((12, sy_off + 6), "SIMULATED WINDOWS 48px DOWNSCALE CLARITY CHECK (01..15)", fill=(235, 240, 248))
    for i, s in enumerate(specs[:15]):
        small = s["frames"][0].resize((48, 48), Image.Resampling.LANCZOS)
        verify.paste(small, (12 + i * 60, sy_off + 30), small)

    verify.save(PREVIEW_DIR / "_verify_all_cursors.png")
    print(f"Successfully built & binary-verified {len(specs)} HD 128x128 .ani cursors in {DIST_DIR}")


def main():
    sprites = load_bust_sprites()
    specs = build_all_cursors(sprites)
    save_outputs(specs)


if __name__ == "__main__":
    main()
