#!/usr/bin/env python3
"""
Build a complete 48x48 animated Windows cursor pack (.ani) + static fallbacks (.cur)
and preview assets from the extracted chibi sprites.

Palette matched to the character design:
  - Mint hair:     #CBEFE3 / #9EDBC8
  - Crimson dress: #DF3E3E / #B3242B
  - Lilac eyes:    #B88AD8
  - Warm ivory:    #FFFDFB
  - Ink outline:   #2A2128
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SPRITE_DIR = ROOT / "assets" / "sprites"
PACK_NAME = "ChibiMintCrimson_48px"
DIST_DIR = ROOT / "dist" / PACK_NAME
PREVIEW_DIR = ROOT / "assets" / "previews"

SIZE = 48
SS = 4  # 4x supersampling for razor-sharp anti-aliased vectors
SS_SIZE = SIZE * SS  # 192x192

# Theme Palette (RGBA)
INK = (42, 33, 40, 255)
INK_SOFT = (42, 33, 40, 220)
WHITE = (255, 253, 251, 255)
WHITE_HALO = (255, 255, 255, 190)
MINT_LIGHT = (218, 247, 237, 255)
MINT = (167, 226, 207, 255)
MINT_DEEP = (112, 191, 168, 255)
CRIMSON_LIGHT = (242, 92, 92, 255)
CRIMSON = (218, 56, 62, 255)
CRIMSON_DEEP = (163, 30, 42, 255)
LILAC = (188, 142, 222, 255)
GOLD = (255, 232, 148, 255)
SWEAT_BLUE = (132, 212, 255, 255)


# ---------------------------------------------------------------------------
# Windows .CUR and .ANI Binary Encoder + Verifier
# ---------------------------------------------------------------------------

def encode_cur_bytes(img: Image.Image, hot_x: int, hot_y: int) -> bytes:
    """Encode a 48x48 RGBA Pillow image into a native 32-bit BGRA Windows .CUR binary."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    assert w == SIZE and h == SIZE, f"Expected {SIZE}x{SIZE}, got {w}x{h}"
    assert 0 <= hot_x < w and 0 <= hot_y < h, f"Hotspot out of range: {(hot_x, hot_y)}"

    px = rgba.load()

    # XOR bitmap: bottom-up 32-bit BGRA
    xor_rows = bytearray()
    # AND mask: bottom-up 1-bit monochrome, padded to 4-byte boundary per scanline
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
                # For 32-bit alpha cursors, AND bit = 0 for visible pixels
        and_rows.extend(and_row)

    dib_image = bytes(xor_rows) + bytes(and_rows)
    # BITMAPINFOHEADER (40 bytes): biHeight is 2*h for XOR + AND masks
    bmp_header = struct.pack(
        "<IiiHHIIiiII",
        40,              # biSize
        w,               # biWidth
        h * 2,           # biHeight (XOR + AND)
        1,               # biPlanes
        32,              # biBitCount
        0,               # biCompression = BI_RGB
        len(dib_image),  # biSizeImage
        0,               # biXPelsPerMeter
        0,               # biYPelsPerMeter
        0,               # biClrUsed
        0,               # biClrImportant
    )
    dib_data = bmp_header + dib_image

    # ICONDIR (6 bytes) + ICONDIRENTRY (16 bytes)
    icondir = struct.pack("<HHH", 0, 2, 1)  # type=2 (CUR), count=1
    entry = struct.pack(
        "<BBBBHHII",
        w if w < 256 else 0,
        h if h < 256 else 0,
        0,              # bColorCount
        0,              # bReserved
        hot_x,          # xHotspot
        hot_y,          # yHotspot
        len(dib_data),  # dwBytesInRes
        22,             # dwImageOffset (6 + 16)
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
    rates: list[int] | None = None,
    title: str = "Chibi Cursor",
    author: str = "wutonglight",
) -> bytes:
    """Encode a list of 48x48 RGBA images into a native Windows RIFF ACON .ANI binary."""
    assert len(frames) >= 1
    n_frames = len(frames)
    cur_blobs = [encode_cur_bytes(f, hot_x, hot_y) for f in frames]

    # INFO LIST chunk
    inam = _riff_chunk(b"INAM", title.encode("ascii", "replace") + b"\x00")
    iart = _riff_chunk(b"IART", author.encode("ascii", "replace") + b"\x00")
    info_list = _riff_chunk(b"LIST", b"INFO" + inam + iart)

    # anih chunk (36 bytes): AF_ICON = 0x1
    anih_payload = struct.pack(
        "<9I",
        36,        # cbSizeOf
        n_frames,  # nFrames
        n_frames,  # nSteps
        0,         # iWidth (0 = use CUR frame headers)
        0,         # iHeight
        0,         # iBitCount
        0,         # nPlanes
        jiffies,   # iDispRate (1 jiffy = 1/60s)
        1,         # bfAttributes = AF_ICON
    )
    anih_chunk = _riff_chunk(b"anih", anih_payload)

    rate_chunk = b""
    if rates is not None:
        assert len(rates) == n_frames
        rate_chunk = _riff_chunk(b"rate", struct.pack(f"<{n_frames}I", *rates))

    # fram LIST chunk
    icon_chunks = b"".join(_riff_chunk(b"icon", blob) for blob in cur_blobs)
    fram_list = _riff_chunk(b"LIST", b"fram" + icon_chunks)

    body = b"ACON" + info_list + anih_chunk + rate_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(body)) + body


def verify_ani_bytes(data: bytes, expected_frames: int, expected_hot: tuple[int, int]):
    """Parse back an encoded .ANI file to guarantee Windows binary compliance."""
    assert data[:4] == b"RIFF", "Missing RIFF header"
    riff_size = struct.unpack("<I", data[4:8])[0]
    assert riff_size == len(data) - 8, f"RIFF size mismatch: {riff_size} != {len(data) - 8}"
    assert data[8:12] == b"ACON", "Missing ACON signature"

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
    assert found_anih, "Missing anih chunk"
    assert icon_count == expected_frames, f"Expected {expected_frames} frames, found {icon_count}"


# ---------------------------------------------------------------------------
# Sprite Helpers & High-Craft Supersampled Vector Indicators
# ---------------------------------------------------------------------------

def load_sprites() -> dict[str, Image.Image]:
    names = [
        "wave", "question", "question_body", "fist",
        "panic", "panic_body", "write", "smug", "curious", "eat", "flag",
    ]
    out = {}
    for n in names:
        im = Image.open(SPRITE_DIR / f"{n}.png").convert("RGBA")
        out[n] = im
    return out


def add_sticker_halo(img: Image.Image, alpha_scale: float = 0.42) -> Image.Image:
    """Add a crisp, haze-free 1px bright contrast contour behind a 48x48 element."""
    alpha = img.getchannel("A")
    # Crisp 1px dilation without wide blur so dark mode stays sharp and clean
    dilated = alpha.filter(ImageFilter.MaxFilter(3))
    halo = Image.new("RGBA", img.size, (255, 255, 255, 0))
    h_alpha = dilated.point(lambda p: int(min(255, p * alpha_scale)))
    halo.putalpha(h_alpha)
    return Image.alpha_composite(halo, img)


def transform_sprite_onto(
    canvas_48: Image.Image,
    sprite_src: Image.Image,
    target_h: float,
    anchor_x: float,
    anchor_bottom_y: float,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    angle_deg: float = 0.0,
    dx: float = 0.0,
    dy: float = 0.0,
    halo: bool = True,
):
    """
    Scale, squash/stretch, rotate around the character's bottom-center pivot,
    sharpen slightly for 48x48 crispness, and composite onto a 48x48 canvas.
    """
    S = 2
    layer = Image.new("RGBA", (SIZE * S, SIZE * S), (0, 0, 0, 0))

    aspect = sprite_src.width / sprite_src.height
    w_s = max(2, int(round(target_h * aspect * scale_x * S)))
    h_s = max(2, int(round(target_h * scale_y * S)))
    resized = sprite_src.resize((w_s, h_s), Image.Resampling.LANCZOS)

    # Gentle unsharp boost so eyes & crimson ribbon remain crisp at 48px
    r_rgb = resized.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.9, percent=70, threshold=3))
    r_rgb = ImageEnhance.Color(r_rgb).enhance(1.1)
    resized = Image.merge("RGBA", (*r_rgb.split(), resized.getchannel("A")))

    if abs(angle_deg) > 0.05:
        pad = max(w_s, h_s)
        tmp = Image.new("RGBA", (w_s + pad * 2, h_s + pad * 2), (0, 0, 0, 0))
        tmp.alpha_composite(resized, (pad, pad))
        pivot = (pad + w_s / 2.0, pad + h_s * 0.85)
        rot = tmp.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=pivot)
        px = int(round((anchor_x + dx) * S - (pad + w_s / 2.0)))
        py = int(round((anchor_bottom_y + dy) * S - (pad + h_s)))
        layer.alpha_composite(rot, (px, py))
    else:
        px = int(round((anchor_x + dx) * S - w_s / 2.0))
        py = int(round((anchor_bottom_y + dy) * S - h_s))
        layer.alpha_composite(resized, (px, py))

    down = layer.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    if halo:
        down = add_sticker_halo(down, alpha_scale=0.38)
    canvas_48.alpha_composite(down)


def new_ss() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (SS_SIZE, SS_SIZE), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def flush_ss(canvas_48: Image.Image, ss_im: Image.Image, add_rim: bool = False):
    down = ss_im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    if add_rim:
        down = add_sticker_halo(down, alpha_scale=0.72)
    canvas_48.alpha_composite(down)


def draw_themed_arrow(
    draw: ImageDraw.ImageDraw,
    tip_x: float = 2.0,
    tip_y: float = 2.0,
    scale: float = 1.12,
    variant: str = "standard",
):
    """
    Draw a razor-sharp jewel-like anime pointer arrow matching Mint + Crimson palette.
    Uses clean ink outline at 4x SS; outer contrast rim is applied cleanly via flush_ss(add_rim=True)
    so the pointer tip stays needle-sharp.
    """
    tx, ty = tip_x * SS, tip_y * SS
    sc = scale * SS

    pts_1x = [
        (0.0, 0.0),      # needle-sharp tip
        (0.0, 15.8),     # left wing bottom
        (4.2, 12.2),     # inner notch left
        (6.7, 17.6),     # tail bottom-left
        (9.3, 16.3),     # tail bottom-right
        (6.8, 11.0),     # inner notch right
        (11.9, 10.7),    # right wing tip
    ]
    pts = [(tx + x * sc, ty + y * sc) for x, y in pts_1x]

    if variant == "link":
        fill_col = (248, 108, 112, 255)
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

    # Main arrow fill
    draw.polygon(pts, fill=fill_col)

    # Jewel inner right facet
    facet_1x = [
        (0.8, 1.5),
        (10.8, 10.1),
        (6.0, 10.4),
        (4.2, 11.3),
    ]
    facet = [(tx + x * sc, ty + y * sc) for x, y in facet_1x]
    draw.polygon(facet, fill=facet_col)

    # Signature crimson/white diamond gem
    gem_cx, gem_cy = tx + 4.1 * sc, ty + 8.5 * sc
    gr = 1.9 * sc
    gem = [
        (gem_cx, gem_cy - gr),
        (gem_cx + gr * 0.85, gem_cy),
        (gem_cx, gem_cy + gr),
        (gem_cx - gr * 0.85, gem_cy),
    ]
    draw.polygon(gem, fill=accent_col, outline=INK, width=max(1, int(0.55 * SS)))

    # Crisp dark anime ink border (1.1px at 1x)
    draw.line(pts + [pts[0]], fill=INK, width=int(1.15 * SS), joint="curve")


def draw_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, alpha_mul: float = 1.0):
    """Draw a crisp 4-point anime star sparkle at 4x SS coordinates."""
    if r <= 0.3 or alpha_mul <= 0.05:
        return
    cx_s, cy_s, r_s = cx * SS, cy * SS, r * SS
    ir = r_s * 0.32
    pts = [
        (cx_s, cy_s - r_s),
        (cx_s + ir, cy_s - ir),
        (cx_s + r_s, cy_s),
        (cx_s + ir, cy_s + ir),
        (cx_s, cy_s + r_s),
        (cx_s - ir, cy_s + ir),
        (cx_s - r_s, cy_s),
        (cx_s - ir, cy_s - ir),
    ]
    a = int(max(0, min(255, color[3] * alpha_mul)))
    col = (color[0], color[1], color[2], a)
    ink_a = (INK[0], INK[1], INK[2], int(a * 0.85))
    draw.polygon(pts, fill=col, outline=ink_a, width=max(1, int(0.55 * SS)))


def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color=CRIMSON_LIGHT, alpha_mul: float = 1.0):
    """Draw a cute anime mini heart."""
    if r <= 0.4 or alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, color[3] * alpha_mul)))
    col = (color[0], color[1], color[2], a)
    wh = (255, 255, 255, int(a * 0.9))
    ik = (INK[0], INK[1], INK[2], int(a * 0.9))
    pts = []
    for k in range(28):
        t = (k / 28.0) * 2 * math.pi
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx * SS + hx * (r * SS / 16.0), cy * SS + hy * (r * SS / 16.0)))
    draw.polygon(pts, fill=wh, outline=wh, width=max(1, int(1.3 * SS)))
    draw.polygon(pts, fill=col, outline=ik, width=max(1, int(0.75 * SS)))


def draw_question_mark(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float = 1.0):
    """Draw a crisp bold anime '?' with white contrast rim + ink outline + crimson fill."""
    x, y, s = cx * SS, cy * SS, scale * SS
    # Hook arc + stem + dot
    box = [x - 3.6 * s, y - 5.4 * s, x + 3.6 * s, y + 0.6 * s]
    # White outer halo
    draw.arc(box, start=190, end=55, fill=WHITE, width=int(4.2 * s))
    draw.line([(x + 0.2 * s, y - 0.1 * s), (x, y + 2.3 * s)], fill=WHITE, width=int(4.2 * s))
    draw.ellipse([x - 2.3 * s, y + 3.5 * s, x + 2.3 * s, y + 8.1 * s], fill=WHITE)
    # Ink outline
    draw.arc(box, start=190, end=55, fill=INK, width=int(3.0 * s))
    draw.line([(x + 0.2 * s, y - 0.1 * s), (x, y + 2.2 * s)], fill=INK, width=int(3.0 * s))
    draw.ellipse([x - 1.7 * s, y + 4.1 * s, x + 1.7 * s, y + 7.5 * s], fill=INK)
    # Crimson inner core
    draw.arc(box, start=195, end=50, fill=CRIMSON_LIGHT, width=int(1.6 * s))
    draw.line([(x + 0.2 * s, y - 0.1 * s), (x, y + 2.0 * s)], fill=CRIMSON_LIGHT, width=int(1.5 * s))
    draw.ellipse([x - 1.0 * s, y + 4.8 * s, x + 1.0 * s, y + 6.8 * s], fill=CRIMSON_LIGHT)


def draw_sweat_drop(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, alpha_mul: float = 1.0):
    if alpha_mul <= 0.05:
        return
    a = int(max(0, min(255, 255 * alpha_mul)))
    x, y, s = cx * SS, cy * SS, r * SS
    pts = [
        (x, y - 2.2 * s),
        (x + 1.3 * s, y + 0.2 * s),
        (x + 1.1 * s, y + 1.5 * s),
        (x, y + 2.0 * s),
        (x - 1.1 * s, y + 1.5 * s),
        (x - 1.3 * s, y + 0.2 * s),
    ]
    draw.polygon(pts, fill=(255, 255, 255, a), outline=(255, 255, 255, a), width=max(1, int(1.0 * SS)))
    draw.polygon(pts, fill=(SWEAT_BLUE[0], SWEAT_BLUE[1], SWEAT_BLUE[2], a), outline=(INK[0], INK[1], INK[2], a), width=max(1, int(0.6 * SS)))


def draw_loading_ring(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    angle_deg: float,
    thickness: float = 2.4,
    dots_mode: bool = False,
):
    """Draw a smooth spinning Mint + Crimson anime loading ring."""
    x, y, r = cx * SS, cy * SS, radius * SS
    w = int(thickness * SS)
    box = [x - r, y - r, x + r, y + r]

    if dots_mode:
        # 8 orbiting beads with smooth tail fade
        n = 8
        for i in range(n):
            ang = math.radians(angle_deg + i * (360.0 / n))
            bx = x + math.cos(ang) * r
            by = y + math.sin(ang) * r
            t = (i + 1) / n
            br = (0.75 + 0.95 * t) * SS
            col = CRIMSON_LIGHT if i >= n - 2 else (MINT if i >= n - 5 else MINT_LIGHT)
            a = int(75 + 180 * t)
            draw.ellipse([bx - br - 0.6*SS, by - br - 0.6*SS, bx + br + 0.6*SS, by + br + 0.6*SS], fill=(255, 255, 255, int(a * 0.9)))
            draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(col[0], col[1], col[2], a), outline=(INK[0], INK[1], INK[2], a), width=max(1, int(0.45 * SS)))
    else:
        # Subtle full track
        draw.ellipse(box, outline=(255, 255, 255, 110), width=w + int(1.6 * SS))
        draw.ellipse(box, outline=(42, 33, 40, 80), width=w + int(0.5 * SS))
        # Mint arc
        draw.arc(box, start=angle_deg, end=angle_deg + 160, fill=MINT, width=w)
        # Crimson arc opposite
        draw.arc(box, start=angle_deg + 180, end=angle_deg + 310, fill=CRIMSON_LIGHT, width=w)
        # Leading sparkle dot on crimson head
        head_ang = math.radians(angle_deg + 310)
        hx = x + math.cos(head_ang) * r
        hy = y + math.sin(head_ang) * r
        dr = 1.9 * SS
        draw.ellipse([hx - dr, hy - dr, hx + dr, hy + dr], fill=WHITE, outline=INK, width=max(1, int(0.5 * SS)))


def draw_double_arrow(
    draw: ImageDraw.ImageDraw,
    angle_deg: float,
    spread: float = 15.5,
    cx: float = 24.0,
    cy: float = 24.0,
):
    """Draw a double-headed Mint+Crimson ribbon resize arrow rotated by angle_deg."""
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot(px: float, py: float) -> tuple[float, float]:
        rx = px * ca - py * sa
        ry = px * sa + py * ca
        return ((cx + rx) * SS, (cy + ry) * SS)

    # Double arrow polygon along local X axis
    head = 6.2
    tip = spread
    shaft_half = 2.2
    wing_half = 5.9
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
    # White visibility rim
    draw.polygon(pts, fill=WHITE, outline=WHITE, width=int(2.4 * SS))
    # Mint fill + dark ink outline
    draw.polygon(pts, fill=MINT_LIGHT, outline=INK, width=int(1.3 * SS))
    draw.line(pts + [pts[0]], fill=INK, width=int(1.25 * SS), joint="curve")

    # Center crimson ribbon diamond gem
    gr = 3.5
    gem = [rot(0, -gr), rot(gr, 0), rot(0, gr), rot(-gr, 0)]
    draw.polygon(gem, fill=CRIMSON_LIGHT, outline=INK, width=int(0.8 * SS))
    # Tiny inner highlight
    hr = 1.2
    hl = [rot(0, -hr), rot(hr, 0), rot(0, hr), rot(-hr, 0)]
    draw.polygon(hl, fill=WHITE)


def draw_up_arrow(draw: ImageDraw.ImageDraw, tip_x: float = 10.0, tip_y: float = 2.0):
    tx, ty = tip_x * SS, tip_y * SS
    pts_1x = [
        (0.0, 0.0),
        (7.0, 8.8),
        (2.8, 8.8),
        (2.8, 17.5),
        (-2.8, 17.5),
        (-2.8, 8.8),
        (-7.0, 8.8),
    ]
    pts = [(tx + x * SS, ty + y * SS) for x, y in pts_1x]
    draw.polygon(pts, fill=WHITE, outline=WHITE, width=int(2.4 * SS))
    draw.polygon(pts, fill=MINT_LIGHT, outline=INK, width=int(1.35 * SS))
    draw.line(pts + [pts[0]], fill=INK, width=int(1.25 * SS), joint="curve")
    # Crimson gem
    gem = [(tx, ty + 6.5*SS), (tx + 2.0*SS, ty + 8.5*SS), (tx, ty + 10.5*SS), (tx - 2.0*SS, ty + 8.5*SS)]
    draw.polygon(gem, fill=CRIMSON_LIGHT, outline=INK, width=int(0.65 * SS))


def draw_crosshair(draw: ImageDraw.ImageDraw, cx: float, cy: float, pulse: float = 0.0):
    x, y = cx * SS, cy * SS
    r_in = (2.8 + pulse * 0.6) * SS
    r_out = (9.5 + pulse * 0.9) * SS
    # White contrast arms
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p1 = (x + dx * r_in, y + dy * r_in)
        p2 = (x + dx * r_out, y + dy * r_out)
        draw.line([p1, p2], fill=WHITE, width=int(3.6 * SS))
        draw.line([p1, p2], fill=INK, width=int(2.2 * SS))
        draw.line([p1, p2], fill=MINT_LIGHT, width=int(1.0 * SS))
    # Subtle center target dot
    dr = 1.4 * SS
    draw.ellipse([x - dr - 0.6*SS, y - dr - 0.6*SS, x + dr + 0.6*SS, y + dr + 0.6*SS], fill=WHITE)
    draw.ellipse([x - dr, y - dr, x + dr, y + dr], fill=CRIMSON_LIGHT, outline=INK, width=max(1, int(0.45 * SS)))


def draw_ibeam(draw: ImageDraw.ImageDraw, cx: float = 8.0, cy: float = 20.0):
    """Crisp readable I-beam text selection cursor matching Mint+Crimson theme."""
    x, y = cx * SS, cy * SS
    half_h = 13.5 * SS
    serif = 4.2 * SS
    # White outer halo
    draw.line([(x, y - half_h), (x, y + half_h)], fill=WHITE, width=int(4.2 * SS))
    draw.line([(x - serif, y - half_h), (x + serif, y - half_h)], fill=WHITE, width=int(3.8 * SS))
    draw.line([(x - serif, y + half_h), (x + serif, y + half_h)], fill=WHITE, width=int(3.8 * SS))
    # Ink outline
    draw.line([(x, y - half_h), (x, y + half_h)], fill=INK, width=int(2.7 * SS))
    draw.line([(x - serif, y - half_h), (x + serif, y - half_h)], fill=INK, width=int(2.4 * SS))
    draw.line([(x - serif, y + half_h), (x + serif, y + half_h)], fill=INK, width=int(2.4 * SS))
    # Mint inner core
    draw.line([(x, y - half_h + 0.4*SS), (x, y + half_h - 0.4*SS)], fill=MINT_LIGHT, width=int(1.2 * SS))
    # Tiny crimson center diamond
    gr = 1.9 * SS
    draw.polygon([(x, y - gr), (x + gr, y), (x, y + gr), (x - gr, y)], fill=CRIMSON_LIGHT, outline=INK, width=max(1, int(0.5 * SS)))


def draw_pen_nib(draw: ImageDraw.ImageDraw, tip_x: float = 2.0, tip_y: float = 2.0, tilt: float = 0.0):
    """Draw a cute fountain pen / stylus icon pointing at (tip_x, tip_y)."""
    rad = math.radians(tilt)
    ca, sa = math.cos(rad), math.sin(rad)

    def pt(ux: float, uy: float) -> tuple[float, float]:
        rx = ux * ca - uy * sa
        ry = ux * sa + uy * ca
        return ((tip_x + rx) * SS, (tip_y + ry) * SS)

    # Diagonal pen body extending down-right from (0,0)
    body = [pt(0, 0), pt(6.5, 2.2), pt(16.5, 12.2), pt(12.2, 16.5), pt(2.2, 6.5)]
    draw.polygon(body, fill=WHITE, outline=WHITE, width=int(2.4 * SS))
    draw.polygon(body, fill=CRIMSON_LIGHT, outline=INK, width=int(1.3 * SS))
    # Mint nib tip
    nib = [pt(0, 0), pt(6.2, 2.4), pt(2.4, 6.2)]
    draw.polygon(nib, fill=MINT_LIGHT, outline=INK, width=int(1.0 * SS))
    # Gold band
    band = [pt(6.2, 2.4), pt(8.5, 4.7), pt(4.7, 8.5), pt(2.4, 6.2)]
    draw.polygon(band, fill=GOLD, outline=INK, width=int(0.8 * SS))
    draw.line(body + [body[0]], fill=INK, width=int(1.2 * SS), joint="curve")


def draw_no_badge(draw: ImageDraw.ImageDraw, cx: float = 11.0, cy: float = 11.0, pulse: float = 0.0):
    """Draw a bold crimson forbidden (⊘) icon at top-left."""
    x, y = cx * SS, cy * SS
    r = (7.6 + pulse * 0.4) * SS
    box = [x - r, y - r, x + r, y + r]
    # White outer rim
    draw.ellipse([x - r - 1.4*SS, y - r - 1.4*SS, x + r + 1.4*SS, y + r + 1.4*SS], fill=WHITE)
    # Crimson ring + dark outline
    draw.ellipse(box, fill=(255, 240, 240, 235), outline=INK, width=int(1.2 * SS))
    draw.ellipse(box, outline=CRIMSON, width=int(2.6 * SS))
    draw.ellipse(box, outline=INK, width=int(0.8 * SS))
    # Diagonal slash
    d = r * 0.65
    draw.line([(x - d, y - d), (x + d, y + d)], fill=INK, width=int(3.2 * SS))
    draw.line([(x - d, y - d), (x + d, y + d)], fill=CRIMSON, width=int(2.0 * SS))


def draw_move_arrows(draw: ImageDraw.ImageDraw, cx: float = 24.0, cy: float = 24.0, offset: float = 16.5):
    """Draw 4 crisp outward directional arrowheads around the center."""
    for ang_deg in (0, 90, 180, 270):
        rad = math.radians(ang_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def rot(ux: float, uy: float) -> tuple[float, float]:
            return ((cx + ux * ca - uy * sa) * SS, (cy + ux * sa + uy * ca) * SS)

        pts = [rot(offset + 5.8, 0), rot(offset - 1.2, -5.2), rot(offset + 0.6, 0), rot(offset - 1.2, 5.2)]
        draw.polygon(pts, fill=CRIMSON_LIGHT if ang_deg in (90, 270) else MINT_LIGHT)
        draw.line(pts + [pts[0]], fill=INK, width=int(1.1 * SS), joint="curve")


def draw_pin_badge(draw: ImageDraw.ImageDraw, tip_x: float = 10.0, tip_y: float = 18.0):
    """Draw a cute crimson map pin pointing down to (tip_x, tip_y)."""
    x, y = tip_x * SS, tip_y * SS
    r = 6.2 * SS
    cy_p = y - 10.5 * SS
    # Teardrop polygon
    pts = [(x, y)]
    for k in range(25):
        ang = math.radians(155 + k * (230 / 24.0))
        pts.append((x + math.cos(ang) * r, cy_p + math.sin(ang) * r))
    draw.polygon(pts, fill=WHITE, outline=WHITE, width=int(2.2 * SS))
    draw.polygon(pts, fill=CRIMSON_LIGHT, outline=INK, width=int(1.2 * SS))
    ir = 2.6 * SS
    draw.ellipse([x - ir, cy_p - ir, x + ir, cy_p + ir], fill=MINT_LIGHT, outline=INK, width=int(0.8 * SS))


def draw_person_badge(draw: ImageDraw.ImageDraw, cx: float = 14.0, cy: float = 22.0):
    """Small lilac/mint person silhouette badge for Win11 Person Select."""
    x, y = cx * SS, cy * SS
    # White halo
    draw.ellipse([x - 3.6*SS, y - 6.6*SS, x + 3.6*SS, y + 0.6*SS], fill=WHITE)
    draw.pieslice([x - 6.2*SS, y - 0.2*SS, x + 6.2*SS, y + 10.8*SS], 180, 360, fill=WHITE)
    # Head + shoulders
    draw.ellipse([x - 2.6*SS, y - 5.6*SS, x + 2.6*SS, y - 0.4*SS], fill=LILAC, outline=INK, width=int(0.9 * SS))
    draw.pieslice([x - 5.0*SS, y + 0.6*SS, x + 5.0*SS, y + 9.6*SS], 180, 360, fill=MINT, outline=INK, width=int(0.9 * SS))


# ---------------------------------------------------------------------------
# All 17 Cursor Generators (12 frames each for silky-smooth loops!)
# ---------------------------------------------------------------------------

def build_all_cursors(sprites: dict[str, Image.Image]) -> list[dict]:
    N = 12
    specs: list[dict] = []

    def add_spec(
        file_stem: str,
        reg_key: str,
        cn_name: str,
        en_name: str,
        pose_label: str,
        hot: tuple[int, int],
        jiffies: int,
        frames: list[Image.Image],
        rates: list[int] | None = None,
    ):
        specs.append({
            "file": f"{file_stem}.ani",
            "stem": file_stem,
            "reg_key": reg_key,
            "cn_name": cn_name,
            "en_name": en_name,
            "pose_label": pose_label,
            "hotspot": hot,
            "jiffies": jiffies,
            "rates": rates,
            "frames": frames,
        })

    # 1. Normal Select — USER CHOICE: smug (闭眼抱臂得意) + themed arrow
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = math.sin(phase) * 1.15
        sway = math.sin(phase) * 3.0
        sy = 1.0 + 0.025 * math.cos(phase)
        sx = 1.0 - 0.015 * math.cos(phase)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["smug"], target_h=37.5, anchor_x=32.8, anchor_bottom_y=46.8, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-bob)
        ss_arr, d_arr = new_ss()
        draw_themed_arrow(d_arr, 2.0, 2.0, scale=1.10, variant="standard")
        flush_ss(c, ss_arr, add_rim=True)
        ss, d = new_ss()
        sp1 = max(0.0, math.sin(phase))
        sp2 = max(0.0, math.sin(phase + math.pi))
        draw_sparkle(d, 43.2, 9.2 - sp1 * 1.2, 2.4 * (0.4 + 0.6 * sp1), GOLD, alpha_mul=sp1)
        draw_sparkle(d, 19.8, 10.2 - sp2 * 0.8, 1.9 * (0.4 + 0.6 * sp2), MINT_LIGHT, alpha_mul=sp2)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("01_Normal", "Arrow", "正常选择", "Normal Select", "闭眼抱臂得意", (2, 2), 5, frames)

    # 2. Help Select — question_body (托腮疑惑) + animated floating '?'
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.2
        bob = math.sin(phase) * 0.9
        q_y = 9.0 - math.sin(phase + 0.6) * 2.1
        q_scale = 0.88 + 0.14 * math.sin(phase + 0.6)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["question_body"], target_h=36.5, anchor_x=31.0, anchor_bottom_y=46.8, angle_deg=sway, dy=-bob)
        ss_arr, d_arr = new_ss()
        draw_themed_arrow(d_arr, 2.0, 2.0, scale=1.06, variant="standard")
        flush_ss(c, ss_arr, add_rim=True)
        ss, d = new_ss()
        draw_question_mark(d, 42.2, q_y, scale=q_scale)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("02_Help", "Help", "帮助选择", "Help Select", "托腮疑惑 + 浮动问号", (2, 2), 5, frames)

    # 3. Working in Background — curious (歪头戳脸) + spinning mint/crimson orbit dots
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 3.8
        bob = abs(math.sin(phase)) * 1.1

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["curious"], target_h=35.5, anchor_x=32.8, anchor_bottom_y=46.8, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_loading_ring(d, 12.5, 31.0, radius=7.5, angle_deg=t * 360.0, thickness=1.8, dots_mode=True)
        flush_ss(c, ss)
        ss_arr, d_arr = new_ss()
        draw_themed_arrow(d_arr, 2.0, 2.0, scale=1.06, variant="standard")
        flush_ss(c, ss_arr, add_rim=True)
        frames.append(c)
    add_spec("03_Working", "AppStarting", "后台运行", "Working in Background", "歪头戳脸 + 加载环", (2, 2), 4, frames)

    # 4. Busy — eat (啃面包干饭) centered cleanly inside orbiting ring + chomp squash-stretch!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        chomp = math.sin(phase * 2.0)
        sy = 1.0 - 0.055 * max(0.0, chomp) + 0.025 * max(0.0, -chomp)
        sx = 1.0 + 0.05 * max(0.0, chomp) - 0.02 * max(0.0, -chomp)
        sway = math.sin(phase) * 2.4

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss_bg, dbg = new_ss()
        draw_loading_ring(dbg, 24.0, 24.0, radius=21.2, angle_deg=t * 360.0, thickness=2.2, dots_mode=False)
        flush_ss(c, ss_bg)
        transform_sprite_onto(c, sprites["eat"], target_h=34.8, anchor_x=24.0, anchor_bottom_y=41.4, scale_x=sx, scale_y=sy, angle_deg=sway)
        ss_fg, dfg = new_ss()
        sp = max(0.0, math.sin(phase * 2.0 + 0.8))
        draw_sparkle(dfg, 36.5, 11.5 - sp * 1.2, 2.2 * (0.4 + 0.6 * sp), GOLD, alpha_mul=sp)
        flush_ss(c, ss_fg)
        frames.append(c)
    add_spec("04_Busy", "Wait", "忙碌 / 加载中", "Busy", "啃面包干饭 + 光环", (24, 24), 4, frames)

    # 5. Precision Select — crisp crosshair + flag (举小红旗)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.5
        bob = abs(math.sin(phase)) * 1.0

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["flag"], target_h=34.0, anchor_x=33.0, anchor_bottom_y=46.8, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_crosshair(d, 11.0, 11.0, pulse=math.sin(phase))
        flush_ss(c, ss)
        frames.append(c)
    add_spec("05_Precision", "Crosshair", "精准选择", "Precision Select", "准星 + 举小红旗", (11, 11), 5, frames)

    # 6. Text Select — crisp I-beam + write (拿小本本记笔记)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        write_bob = abs(math.sin(phase * 2.0)) * 1.15
        sway = math.sin(phase) * 2.5

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["write"], target_h=36.5, anchor_x=31.8, anchor_bottom_y=46.8, angle_deg=sway, dy=-write_bob)
        ss, d = new_ss()
        draw_ibeam(d, 8.0, 20.0)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("06_Text", "IBeam", "文本选择", "Text Select", "光标线 + 拿小本本写字", (8, 20), 5, frames)

    # 7. Handwriting — fountain pen tip + write (拿小本本记笔记)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        tilt = math.sin(phase * 2.0) * 5.0
        bob = abs(math.sin(phase * 2.0)) * 1.2

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["write"], target_h=35.5, anchor_x=32.5, anchor_bottom_y=46.8, angle_deg=math.sin(phase) * 2.5, dy=-bob)
        ss, d = new_ss()
        draw_pen_nib(d, 2.0, 2.0, tilt=tilt)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("07_Handwriting", "NWPen", "手写", "Handwriting", "手写笔 + 拿小本本写字", (2, 2), 4, frames)

    # 8. Unavailable — crimson ⊘ badge + panic_body (惊慌举手冒汗) shivering!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        jitter_x = (1.3 if i % 2 == 0 else -1.3) * (0.7 + 0.3 * math.sin(phase))
        hop = abs(math.sin(phase * 2.0)) * 1.2
        drop_prog = (t * 2.0) % 1.0

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["panic_body"], target_h=36.0, anchor_x=31.8, anchor_bottom_y=46.8, dx=jitter_x, dy=-hop)
        ss, d = new_ss()
        draw_no_badge(d, 10.5, 10.5, pulse=math.sin(phase * 2.0))
        draw_sweat_drop(d, 43.2, 8.0 + drop_prog * 5.5, 1.8, alpha_mul=1.0 - drop_prog * 0.7)
        draw_sweat_drop(d, 45.2, 13.0 + ((drop_prog + 0.5) % 1.0) * 4.5, 1.35, alpha_mul=1.0 - ((drop_prog + 0.5) % 1.0) * 0.7)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("08_Unavailable", "No", "不可用 / 禁止", "Unavailable", "禁止标 + 惊慌发抖冒汗", (10, 10), 4, frames)

    # 9-12. Resize Cursors (NS, EW, NWSE, NESW) — Clean matching Mint+Crimson ribbon arrows
    resize_defs = [
        ("09_ResizeNS",   "SizeNS",   "垂直调整大小", "Vertical Resize",    90.0),
        ("10_ResizeEW",   "SizeWE",   "水平调整大小", "Horizontal Resize",   0.0),
        ("11_ResizeNWSE", "SizeNWSE", "沿对角线调整 1", "Diagonal Resize 1", 45.0),
        ("12_ResizeNESW", "SizeNESW", "沿对角线调整 2", "Diagonal Resize 2", 135.0),
    ]
    for stem, reg, cn, en, ang in resize_defs:
        frames = []
        for i in range(N):
            t = i / N
            phase = t * 2 * math.pi
            spread = 16.0 + math.sin(phase) * 2.2
            c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            ss, d = new_ss()
            draw_double_arrow(d, angle_deg=ang, spread=spread)
            sp = max(0.0, math.sin(phase))
            rad_perp = math.radians(ang + 90)
            draw_sparkle(d, 24.0 + math.cos(rad_perp) * 8.5, 24.0 + math.sin(rad_perp) * 8.5, 2.0 * sp, GOLD, alpha_mul=sp)
            flush_ss(c, ss)
            frames.append(c)
        add_spec(stem, reg, cn, en, "薄荷绿+红蝴蝶结双箭头", (24, 24), 5, frames)

    # 13. Move — fist (握拳干劲满满) centered + bold pulsing 4-way arrows!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bounce = abs(math.sin(phase)) * 1.8
        sy = 1.0 + 0.04 * math.sin(phase * 2.0)
        sx = 1.0 - 0.03 * math.sin(phase * 2.0)

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ss, d = new_ss()
        draw_move_arrows(d, 24.0, 24.0, offset=16.2 + math.sin(phase) * 1.2)
        flush_ss(c, ss, add_rim=True)
        transform_sprite_onto(c, sprites["fist"], target_h=30.5, anchor_x=24.0, anchor_bottom_y=40.2, scale_x=sx, scale_y=sy, dy=-bounce)
        frames.append(c)
    add_spec("13_Move", "SizeAll", "移动", "Move", "四向箭头 + 元气握拳", (24, 24), 5, frames)

    # 14. Alternate Select — upward themed arrow + flag (举小红旗)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        sway = math.sin(phase) * 4.8
        bob = abs(math.sin(phase)) * 1.2

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["flag"], target_h=35.5, anchor_x=32.5, anchor_bottom_y=46.8, angle_deg=sway, dy=-bob)
        ss, d = new_ss()
        draw_up_arrow(d, 10.0, 2.0)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("14_Alternate", "UpArrow", "候选 / 向上选择", "Alternate Select", "向上箭头 + 举小红旗", (10, 2), 5, frames)

    # 15. Link Select — crimson link arrow + wave (开心招手笑) + floating mini heart!
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        hop = abs(math.sin(phase)) * 2.2
        sway = math.sin(phase) * 4.0
        sy = 1.0 + 0.035 * math.sin(phase * 2.0)
        sx = 1.0 - 0.025 * math.sin(phase * 2.0)
        heart_t = (t + 0.15) % 1.0

        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["wave"], target_h=36.5, anchor_x=32.8, anchor_bottom_y=46.8, scale_x=sx, scale_y=sy, angle_deg=sway, dy=-hop)
        ss_arr, d_arr = new_ss()
        draw_themed_arrow(d_arr, 2.0, 2.0, scale=1.10, variant="link")
        flush_ss(c, ss_arr, add_rim=True)
        ss, d = new_ss()
        h_alpha = math.sin(heart_t * math.pi)
        draw_heart(d, 41.5 + math.sin(heart_t * 6.28) * 1.2, 14.5 - heart_t * 8.5, 3.0 + 0.8 * h_alpha, CRIMSON_LIGHT, alpha_mul=h_alpha)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("15_Link", "Hand", "链接选择", "Link Select", "绯红箭头 + 开心招手 + 爱心", (2, 2), 4, frames)

    # 16. Location Select (Win11) — crimson map pin locked at (10, 18) + flag (举小红旗)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 1.5
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["flag"], target_h=34.5, anchor_x=32.5, anchor_bottom_y=46.8, angle_deg=math.sin(phase) * 3.5, dy=-bob)
        ss, d = new_ss()
        draw_pin_badge(d, 10.0, 18.0)
        flush_ss(c, ss)
        frames.append(c)
    add_spec("16_Location", "Pin", "位置选择 (Win11)", "Location Select", "定位图标 + 举小红旗", (10, 18), 5, frames)

    # 17. Person Select (Win11) — mint arrow + person badge + wave (开心招手)
    frames = []
    for i in range(N):
        t = i / N
        phase = t * 2 * math.pi
        bob = abs(math.sin(phase)) * 1.4
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        transform_sprite_onto(c, sprites["wave"], target_h=34.5, anchor_x=33.0, anchor_bottom_y=46.8, angle_deg=math.sin(phase) * 3.0, dy=-bob)
        ss, d = new_ss()
        draw_person_badge(d, 11.5, 33.0)
        flush_ss(c, ss)
        ss_arr, d_arr = new_ss()
        draw_themed_arrow(d_arr, 2.0, 2.0, scale=1.05, variant="mint")
        flush_ss(c, ss_arr, add_rim=True)
        frames.append(c)
    add_spec("17_Person", "Person", "人物选择 (Win11)", "Person Select", "人物图标 + 开心招手", (2, 2), 5, frames)

    return specs


def save_outputs(specs: list[dict]):
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    manifest = []
    for s in specs:
        ani_bytes = encode_ani_bytes(
            s["frames"],
            hot_x=s["hotspot"][0],
            hot_y=s["hotspot"][1],
            jiffies=s["jiffies"],
            rates=s["rates"],
            title=f"Chibi {s['en_name']}",
            author="wutonglight",
        )
        verify_ani_bytes(ani_bytes, len(s["frames"]), s["hotspot"])
        out_path = DIST_DIR / s["file"]
        out_path.write_bytes(ani_bytes)

        # Also save a crisp animated GIF preview + horizontal sprite strip PNG (for zero-dependency HTML canvas preview!)
        strip = Image.new("RGBA", (SIZE * len(s["frames"]), SIZE), (0, 0, 0, 0))
        for idx, fr in enumerate(s["frames"]):
            strip.alpha_composite(fr, (idx * SIZE, 0))
        strip.save(PREVIEW_DIR / f"{s['stem']}_strip.png")

        # Save looping GIF at 2x scale (96x96) for README / GitHub preview
        gif_frames = [fr.resize((SIZE * 2, SIZE * 2), Image.Resampling.NEAREST) for fr in s["frames"]]
        duration_ms = int(round(s["jiffies"] * (1000.0 / 60.0)))
        gif_frames[0].save(
            PREVIEW_DIR / f"{s['stem']}.gif",
            save_all=True,
            append_images=gif_frames[1:],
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
            "hotspot": list(s["hotspot"]),
            "frames": len(s["frames"]),
            "jiffies": s["jiffies"],
            "fps": round(60.0 / s["jiffies"], 1),
            "bytes": len(ani_bytes),
        })

    (PREVIEW_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build a dual-theme visual verification sheet (dark desktop + light desktop, zoomed 2x = 96px tiles!)
    cols = 6
    rows = math.ceil(len(specs) / cols)
    tile_w, tile_h = 148, 146
    sheet_w = cols * tile_w
    sheet_h = rows * tile_h * 2 + 44

    verify = Image.new("RGBA", (sheet_w, sheet_h), (24, 27, 36, 255))
    vd = ImageDraw.Draw(verify)

    for theme_idx, (bg_col, txt_col, sub_col, y_off, label) in enumerate([
        ((26, 30, 40, 255), (242, 245, 250, 255), (165, 175, 195, 255), 0, "DARK THEME PREVIEW (2x Zoom, Frame 0 + Hotspot Cross)"),
        ((244, 246, 250, 255), (30, 34, 44, 255), (105, 114, 132, 255), rows * tile_h + 22, "LIGHT THEME PREVIEW (2x Zoom, Frame 3)"),
    ]):
        vd.rectangle([0, y_off, sheet_w, y_off + rows * tile_h + 22], fill=bg_col)
        vd.text((12, y_off + 5), label, fill=txt_col)
        for idx, s in enumerate(specs):
            r, c = divmod(idx, cols)
            x0 = c * tile_w
            y0 = y_off + 22 + r * tile_h
            # Subtle tile border
            border_c = (44, 50, 66, 255) if theme_idx == 0 else (220, 224, 232, 255)
            vd.rectangle([x0 + 4, y0 + 4, x0 + tile_w - 4, y0 + tile_h - 4], outline=border_c)

            fr = s["frames"][0 if theme_idx == 0 else 3]
            zoom = fr.resize((SIZE * 2, SIZE * 2), Image.Resampling.NEAREST)
            zx = x0 + (tile_w - SIZE * 2) // 2
            zy = y0 + 10
            verify.alpha_composite(zoom, (zx, zy))

            # Draw subtle magenta hotspot marker on dark theme row to verify exact click pixel!
            if theme_idx == 0:
                hx = zx + s["hotspot"][0] * 2 + 1
                hy = zy + s["hotspot"][1] * 2 + 1
                vd.line([(hx - 5, hy), (hx + 5, hy)], fill=(255, 70, 200, 190), width=1)
                vd.line([(hx, hy - 5), (hx, hy + 5)], fill=(255, 70, 200, 190), width=1)

            vd.text((x0 + 10, y0 + 112), s["stem"], fill=txt_col)
            vd.text((x0 + 10, y0 + 126), f"hot={s['hotspot']} {s['jiffies']}j", fill=sub_col)

    verify.save(PREVIEW_DIR / "_verify_all_cursors.png")
    print(f"Successfully generated and binary-verified {len(specs)} animated .ani cursors in {DIST_DIR}")
    print(f"Verification sheet: {PREVIEW_DIR / '_verify_all_cursors.png'}")


def main():
    sprites = load_sprites()
    specs = build_all_cursors(sprites)
    save_outputs(specs)


if __name__ == "__main__":
    main()
