#!/usr/bin/env python3
"""Extract the 9 Azure-Gold chibi sprites and HD bust-up crops from Pack 2's 3x3 sheet."""

from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "assets" / "pack2_azure_gold"
SOURCE = BASE / "source" / "sheet.jpg"
SPRITE_DIR = BASE / "sprites"
BUST_DIR = BASE / "sprites_bust"


def is_bg_white(r: int, g: int, b: int, thresh: int = 236, max_chroma: int = 16) -> bool:
    return min(r, g, b) >= thresh and (max(r, g, b) - min(r, g, b)) <= max_chroma


def flood_fill_bg(img: Image.Image) -> list[list[bool]]:
    w, h = img.size
    px = img.load()
    visited = [[False] * w for _ in range(h)]
    q = deque()

    def seed(x: int, y: int):
        if 0 <= x < w and 0 <= y < h and not visited[y][x]:
            r, g, b = px[x, y]
            if is_bg_white(r, g, b):
                visited[y][x] = True
                q.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)

    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b = px[nx, ny]
                if is_bg_white(r, g, b, thresh=234, max_chroma=18):
                    visited[ny][nx] = True
                    q.append((nx, ny))
    return visited


def remove_bg_with_defringe(img: Image.Image, bg: list[list[bool]]) -> Image.Image:
    w, h = img.size
    px = img.load()
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opx = out.load()

    for y in range(h):
        for x in range(w):
            if bg[y][x]:
                opx[x, y] = (0, 0, 0, 0)
                continue
            r, g, b = px[x, y]
            adj_bg = False
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and bg[ny][nx]:
                        adj_bg = True
                        break
                if adj_bg:
                    break
            if adj_bg:
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                chroma = max(r, g, b) - min(r, g, b)
                if luma > 180 and chroma < 28:
                    alpha_f = max(0.0, min(1.0, (246.0 - luma) / 92.0))
                    a = int(round(alpha_f * 255))
                    if a <= 12:
                        opx[x, y] = (0, 0, 0, 0)
                    else:
                        nr = max(0, min(255, int((r - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        ng = max(0, min(255, int((g - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        nb = max(0, min(255, int((b - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        opx[x, y] = (nr, ng, nb, a)
                else:
                    opx[x, y] = (r, g, b, 255)
            else:
                opx[x, y] = (r, g, b, 255)
    return out


def trim_rgba(img: Image.Image, pad: int = 4) -> Image.Image:
    bb = img.getbbox()
    if not bb:
        return img
    return img.crop((
        max(0, bb[0] - pad),
        max(0, bb[1] - pad),
        min(img.width, bb[2] + pad),
        min(img.height, bb[3] + pad),
    ))


def split_row_by_components(row_rgba: Image.Image, expected_count: int = 3) -> list[Image.Image]:
    """
    Split a row of sprites using 8-connected foreground components so horizontally
    overlapping elements (like eat's hat brim above flag's red flag) never clip!
    """
    w, h = row_rgba.size
    px = row_rgba.load()
    seen = [[False] * w for _ in range(h)]
    comps = []

    for y in range(h):
        for x in range(w):
            if px[x, y][3] > 20 and not seen[y][x]:
                q = deque([(x, y)])
                seen[y][x] = True
                pts = []
                sx = 0
                while q:
                    cx, cy = q.popleft()
                    pts.append((cx, cy))
                    sx += cx
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and px[nx, ny][3] > 20:
                                seen[ny][nx] = True
                                q.append((nx, ny))
                comps.append({"pts": pts, "count": len(pts), "cx": sx / len(pts)})

    # Keep the largest expected_count main bodies, sorted left-to-right
    comps.sort(key=lambda c: -c["count"])
    mains = sorted(comps[:expected_count], key=lambda c: c["cx"])
    extras = comps[expected_count:]

    # Assign any small disconnected accessories (if any) to nearest main body
    buckets = [list(m["pts"]) for m in mains]
    for ex in extras:
        if ex["count"] < 5:
            continue
        best_i = min(range(expected_count), key=lambda i: abs(ex["cx"] - mains[i]["cx"]))
        buckets[best_i].extend(ex["pts"])

    results = []
    for pts in buckets:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ipx = im.load()
        for x, y in pts:
            ipx[x, y] = px[x, y]
        results.append(trim_rgba(im, pad=4))
    return results


def make_bust(im: Image.Image, keep_ratio: float) -> Image.Image:
    w, h = im.size
    cut_y = int(round(h * keep_ratio))
    crop = im.crop((0, 0, w, cut_y)).copy()
    px = crop.load()
    fade_h = max(14, int(round(cut_y * 0.14)))
    for y in range(cut_y - fade_h, cut_y):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            dx_norm = abs((x - w / 2.0) / (w / 2.0))
            edge_lift = (dx_norm ** 2) * (fade_h * 0.25)
            dist = (cut_y - 1 - y) - edge_lift
            t = max(0.0, min(1.0, dist / fade_h))
            smooth = t * t * (3.0 - 2.0 * t)
            px[x, y] = (r, g, b, int(round(a * smooth)))
    return crop


def main():
    SPRITE_DIR.mkdir(parents=True, exist_ok=True)
    BUST_DIR.mkdir(parents=True, exist_ok=True)
    sheet = Image.open(SOURCE).convert("RGB")
    w, _ = sheet.size

    row_defs = [
        ((0, 55,  w, 340), ["wave", "question", "fist"]),
        ((0, 380, w, 665), ["panic", "write", "smug"]),
        ((0, 705, w, 995), ["curious", "eat", "flag"]),
    ]

    keep_ratio = {
        "wave":     0.74,
        "question": 0.74,
        "fist":     0.74,
        "panic":    0.74,
        "write":    0.76,  # preserve full open book
        "smug":     0.74,
        "curious":  0.74,
        "eat":      0.74,
        "flag":     0.74,
    }

    busts = {}
    for box, names in row_defs:
        row_crop = sheet.crop(box)
        bg = flood_fill_bg(row_crop)
        row_rgba = remove_bg_with_defringe(row_crop, bg)
        pieces = split_row_by_components(row_rgba, expected_count=3)
        for name, sp in zip(names, pieces):
            sp.save(SPRITE_DIR / f"{name}.png")
            bust = make_bust(sp, keep_ratio[name])
            bust.save(BUST_DIR / f"{name}.png")
            busts[name] = bust
            print(f"{name:10s}: full={sp.size}, bust={bust.size}")

    # Visual verification sheet on dark checkerboard
    cw, ch = 215, 225
    verify = Image.new("RGBA", (cw * 3, ch * 3), (32, 36, 48, 255))
    d = ImageDraw.Draw(verify)
    for y in range(0, verify.height, 16):
        for x in range(0, verify.width, 16):
            if ((x // 16) + (y // 16)) % 2 == 0:
                d.rectangle([x, y, x + 15, y + 15], fill=(46, 52, 68, 255))

    order = ["wave", "question", "fist", "panic", "write", "smug", "curious", "eat", "flag"]
    for idx, n in enumerate(order):
        r, c = divmod(idx, 3)
        sp = busts[n]
        ox = c * cw + (cw - sp.width) // 2
        oy = r * ch + (ch - sp.height) // 2 + 8
        verify.alpha_composite(sp, (ox, oy))
        d.text((c * cw + 8, r * ch + 4), f"{n} ({sp.width}x{sp.height})", fill=(245, 248, 255, 255))

    verify.convert("RGB").save(BUST_DIR / "_verify_busts.png")
    print("Saved bust verification:", BUST_DIR / "_verify_busts.png")


if __name__ == "__main__":
    main()
