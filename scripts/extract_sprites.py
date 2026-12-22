#!/usr/bin/env python3
"""Extract the 9 chibi sprites from the 3x3 source sheet with crisp alpha transparency."""

from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "source" / "sheet.jpg"
OUT_DIR = ROOT / "assets" / "sprites"

# Exact per-row crop rectangles verified from whitespace gaps so floating props
# (question mark, sweat drops, red flag) are never clipped.
CELLS = {
    "wave":     (0,   40, 200, 355),   # R0 C0: happy waving
    "question": (200, 40, 384, 355),   # R0 C1: thinking + ?
    "fist":     (384, 40, 576, 355),   # R0 C2: pumped fists
    "panic":    (0,  360, 196, 685),   # R1 C0: panicked + sweat
    "write":    (196,360, 382, 685),   # R1 C1: pen & notepad
    "smug":     (382,360, 576, 685),   # R1 C2: closed-eyes confident
    "curious":  (0,  690, 197,1005),   # R2 C0: finger on cheek
    "eat":      (197,690, 367,1005),   # R2 C1: munching pastry
    "flag":     (367,690, 576,1005),   # R2 C2: waving red flag
}


def is_bg_white(r: int, g: int, b: int, thresh: int = 235, max_chroma: int = 18) -> bool:
    return min(r, g, b) >= thresh and (max(r, g, b) - min(r, g, b)) <= max_chroma


def flood_fill_bg(img: Image.Image) -> list[list[bool]]:
    """Flood-fill exterior white pixels starting from the image border."""
    w, h = img.size
    px = img.load()
    visited = [[False] * w for _ in range(h)]
    q = deque()

    def try_seed(x: int, y: int):
        if 0 <= x < w and 0 <= y < h and not visited[y][x]:
            r, g, b = px[x, y]
            if is_bg_white(r, g, b):
                visited[y][x] = True
                q.append((x, y))

    for x in range(w):
        try_seed(x, 0)
        try_seed(x, h - 1)
    for y in range(h):
        try_seed(0, y)
        try_seed(w - 1, y)

    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b = px[nx, ny]
                if is_bg_white(r, g, b, thresh=232, max_chroma=20):
                    visited[ny][nx] = True
                    q.append((nx, ny))
    return visited


def find_enclosed_white_gaps(img: Image.Image, bg: list[list[bool]]) -> list[dict]:
    """Find enclosed near-pure-white pockets (e.g. gaps between braids and arms) for inspection."""
    w, h = img.size
    px = img.load()
    seen = [[False] * w for _ in range(h)]
    regions = []
    for y in range(h):
        for x in range(w):
            if bg[y][x] or seen[y][x]:
                continue
            r, g, b = px[x, y]
            if min(r, g, b) >= 242 and (max(r, g, b) - min(r, g, b)) <= 12:
                q = deque([(x, y)])
                seen[y][x] = True
                pts = []
                while q:
                    cx, cy = q.popleft()
                    pts.append((cx, cy))
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h and not bg[ny][nx] and not seen[ny][nx]:
                            nr, ng, nb = px[nx, ny]
                            if min(nr, ng, nb) >= 236 and (max(nr, ng, nb) - min(nr, ng, nb)) <= 15:
                                seen[ny][nx] = True
                                q.append((nx, ny))
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                avg_luma = sum((px[p[0], p[1]][0] + px[p[0], p[1]][1] + px[p[0], p[1]][2]) / 3 for p in pts) / len(pts)
                regions.append({
                    "count": len(pts),
                    "bbox": (min(xs), min(ys), max(xs), max(ys)),
                    "avg_luma": round(avg_luma, 1),
                    "pts": pts,
                })
    return regions


def remove_bg_with_defringe(img: Image.Image, bg: list[list[bool]]) -> Image.Image:
    """Convert RGB image + bg mask into clean RGBA with anti-aliased edge defringing."""
    w, h = img.size
    px = img.load()
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opx = out.load()

    # Compute distance-1 and distance-2 fringe pixels bordering transparent background
    for y in range(h):
        for x in range(w):
            if bg[y][x]:
                opx[x, y] = (0, 0, 0, 0)
                continue
            r, g, b = px[x, y]
            # Check if adjacent (8-neighborhood) to bg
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
                # Estimate alpha from how far this border pixel is from pure white
                # Dark outline blended with white has low saturation and luma between 60..240
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                chroma = max(r, g, b) - min(r, g, b)
                if luma > 175 and chroma < 32:
                    # Smooth anti-aliased edge against white
                    alpha_f = max(0.0, min(1.0, (246.0 - luma) / 95.0))
                    a = int(round(alpha_f * 255))
                    if a <= 12:
                        opx[x, y] = (0, 0, 0, 0)
                    else:
                        # Unblend white matte assuming dark outline color
                        nr = max(0, min(255, int((r - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        ng = max(0, min(255, int((g - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        nb = max(0, min(255, int((b - (1.0 - alpha_f) * 255.0) / max(alpha_f, 0.2))))
                        opx[x, y] = (nr, ng, nb, a)
                else:
                    opx[x, y] = (r, g, b, 255)
            else:
                opx[x, y] = (r, g, b, 255)
    return out


def clear_hole(bg: list[list[bool]], pts: list[tuple[int, int]]):
    for x, y in pts:
        bg[y][x] = True


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sheet = Image.open(SOURCE).convert("RGB")

    # Save an inspection sheet showing raw cutouts and candidate enclosed white regions
    sprites = {}
    for name, box in CELLS.items():
        crop = sheet.crop(box)
        bg = flood_fill_bg(crop)
        holes = find_enclosed_white_gaps(crop, bg)
        # Filter candidate enclosed background pockets:
        # In this chibi design, eyes are in y ~ 70..130, dress bodice white band is center x ~ 65..125, y ~ 155..195.
        # Trapped background gaps occur between twin braids & body/arms (left/right sides y > 130) or small armpit gaps.
        print(f"=== {name} (crop size {crop.size}) ===")
        for i, reg in enumerate(sorted(holes, key=lambda d: -d["count"])):
            if reg["count"] >= 15:
                x0, y0, x1, y1 = reg["bbox"]
                print(f"  hole #{i}: count={reg['count']}, bbox=({x0},{y0})-({x1},{y1}), avg_luma={reg['avg_luma']}")

        # Automatically clear trapped pure-white background gaps between braids and body/arms/legs:
        # Specifically: pure white pockets (avg_luma >= 249) located BELOW the head (y0 >= 135)
        # AND either on the outer sides (braid-body gaps, center_x < 68 or center_x > 118) or between arms/skirt.
        # Keep the center bodice white band (x in 70..120, y in 150..195) and notepad (in 'write') untouched!
        w, h = crop.size
        for reg in holes:
            x0, y0, x1, y1 = reg["bbox"]
            cx = (x0 + x1) / 2
            cy = (y0 + y1) / 2
            if reg["count"] < 15:
                continue
            # Clear pure white background gaps outside the central torso/bodice/notepad
            if reg["avg_luma"] >= 249.5 and y0 >= 128:
                # Exclude notepad in 'write' (around x=65..110, y=160..225)
                if name == "write" and 55 <= cx <= 115 and 155 <= cy <= 230:
                    continue
                # Exclude white dress bodice center (cx near middle of character, y in 145..205)
                # Note: character horizontal center is roughly w/2 (around 92-100)
                if abs(cx - w / 2) < 28 and 145 <= cy <= 205:
                    continue
                clear_hole(bg, reg["pts"])

        rgba = remove_bg_with_defringe(crop, bg)
        # Trim transparent padding with a 4px margin
        bbox = rgba.getbbox()
        if bbox:
            pad = 4
            bx0 = max(0, bbox[0] - pad)
            by0 = max(0, bbox[1] - pad)
            bx1 = min(rgba.width, bbox[2] + pad)
            by1 = min(rgba.height, bbox[3] + pad)
            rgba = rgba.crop((bx0, by0, bx1, by1))

        rgba.save(OUT_DIR / f"{name}.png")
        sprites[name] = rgba

        # For question and panic, also save a clean body-only version (keeping only the largest
        # connected component) so we can render crisp animated '?' and sweat drops at 48x48!
        if name in ("question", "panic"):
            bw, bh = rgba.size
            bpx = rgba.load()
            comp_seen = [[False] * bw for _ in range(bh)]
            best_pts = []
            for cy in range(bh):
                for cx in range(bw):
                    if bpx[cx, cy][3] > 20 and not comp_seen[cy][cx]:
                        q = deque([(cx, cy)])
                        comp_seen[cy][cx] = True
                        pts = []
                        while q:
                            px0, py0 = q.popleft()
                            pts.append((px0, py0))
                            for nx, ny in ((px0-1,py0),(px0+1,py0),(px0,py0-1),(px0,py0+1)):
                                if 0 <= nx < bw and 0 <= ny < bh and not comp_seen[ny][nx] and bpx[nx, ny][3] > 20:
                                    comp_seen[ny][nx] = True
                                    q.append((nx, ny))
                        if len(pts) > len(best_pts):
                            best_pts = pts
            body_only = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            bopx = body_only.load()
            for px0, py0 in best_pts:
                bopx[px0, py0] = bpx[px0, py0]
            bb = body_only.getbbox()
            if bb:
                pad = 4
                body_only = body_only.crop((max(0, bb[0]-pad), max(0, bb[1]-pad), min(bw, bb[2]+pad), min(bh, bb[3]+pad)))
            body_only.save(OUT_DIR / f"{name}_body.png")

    # Build a dark checkerboard verification sheet so we can visually inspect every single cutout!
    cell_w, cell_h = 220, 290
    preview = Image.new("RGBA", (cell_w * 3, cell_h * 3), (38, 42, 54, 255))
    draw = ImageDraw.Draw(preview)
    for y in range(0, preview.height, 16):
        for x in range(0, preview.width, 16):
            if ((x // 16) + (y // 16)) % 2 == 0:
                draw.rectangle([x, y, x + 15, y + 15], fill=(52, 58, 74, 255))

    order = ["wave", "question", "fist", "panic", "write", "smug", "curious", "eat", "flag"]
    for idx, name in enumerate(order):
        r, c = divmod(idx, 3)
        sp = sprites[name]
        ox = c * cell_w + (cell_w - sp.width) // 2
        oy = r * cell_h + (cell_h - sp.height) // 2
        preview.alpha_composite(sp, (ox, oy))
        draw.text((c * cell_w + 8, r * cell_h + 6), f"{name} ({sp.width}x{sp.height})", fill=(255, 255, 255, 255))

    preview.save(OUT_DIR / "_verify_cutouts.png")
    print("Saved verification sheet to", OUT_DIR / "_verify_cutouts.png")

    # Export HD bust-up crops (top ~74-77%) with smooth arched alpha fade for crisp 128x128 cursors
    bust_dir = ROOT / "assets" / "sprites_bust"
    bust_dir.mkdir(parents=True, exist_ok=True)
    keep_ratio = {
        "wave": 0.74, "question_body": 0.74, "fist": 0.74, "panic_body": 0.74,
        "write": 0.77, "smug": 0.74, "curious": 0.74, "eat": 0.75, "flag": 0.74,
    }
    for bname, ratio in keep_ratio.items():
        im = Image.open(OUT_DIR / f"{bname}.png").convert("RGBA")
        bw, bh = im.size
        cut_y = int(round(bh * ratio))
        crop = im.crop((0, 0, bw, cut_y)).copy()
        cpx = crop.load()
        fade_h = max(14, int(round(cut_y * 0.14)))
        for y in range(cut_y - fade_h, cut_y):
            for x in range(bw):
                r, g, b, a = cpx[x, y]
                if a == 0:
                    continue
                dx_norm = abs((x - bw / 2.0) / (bw / 2.0))
                edge_lift = (dx_norm ** 2) * (fade_h * 0.28)
                dist = (cut_y - 1 - y) - edge_lift
                t = max(0.0, min(1.0, dist / fade_h))
                smooth = t * t * (3.0 - 2.0 * t)
                cpx[x, y] = (r, g, b, int(round(a * smooth)))
        crop.save(bust_dir / f"{bname}.png")
    print("Saved HD bust-up crops to", bust_dir)


if __name__ == "__main__":
    main()
