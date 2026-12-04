"""Convert flat-white editorial spot icons into exterior-floodfill transparent RGBA 160x160 WebP assets."""

from collections import deque
import os
import sys
import numpy as np
from PIL import Image

BRAIN_DIR = r"C:\Users\User\.gemini\antigravity\brain\521ce218-b9f7-4f2e-99cf-0f8243206b77"
OUT_DIR = r"d:\netanyahu_trails\site\assets\images\icons"

ICON_SPECS = [
    ("spot_scales_1796370436378.jpg", "icon-scales-seal.webp"),
    ("spot_gavel_1796370445286.jpg", "icon-gavel.webp"),
    ("spot_hourglass_1796370453294.jpg", "icon-hourglass.webp"),
    ("spot_prism_1796370463216.jpg", "icon-prism.webp"),
    ("spot_dossiers_1796370608353.jpg", "icon-dossiers.webp"),
    ("spot_chart_1796370616805.jpg", "icon-chart.webp"),
]


def exterior_floodfill_rgba(im: Image.Image) -> Image.Image:
    """Remove only exterior near-white background via border BFS and preserve enclosed bright regions."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
    h, w, _ = rgb.shape
    dist = np.linalg.norm(255.0 - rgb, axis=2)

    is_white_cand = dist < 32.0
    bg_mask = np.zeros((h, w), dtype=bool)
    queue = deque()

    def seed(y: int, x: int) -> None:
        if is_white_cand[y, x] and not bg_mask[y, x]:
            bg_mask[y, x] = True
            queue.append((y, x))

    for x in range(w):
        seed(0, x)
        seed(h - 1, x)
    for y in range(h):
        seed(y, 0)
        seed(y, w - 1)

    while queue:
        y, x = queue.popleft()
        if y > 0:
            seed(y - 1, x)
        if y + 1 < h:
            seed(y + 1, x)
        if x > 0:
            seed(y, x - 1)
        if x + 1 < w:
            seed(y, x + 1)

    # Dilate bg_mask by 2px so JPEG edge anti-aliasing around the silhouette gets smooth alpha
    ring = bg_mask.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            if dy == 0 and dx == 0:
                continue
            shifted = np.zeros((h, w), dtype=bool)
            y_src_start = max(0, -dy)
            y_src_end = min(h, h - dy)
            x_src_start = max(0, -dx)
            x_src_end = min(w, w - dx)
            y_dst_start = max(0, dy)
            y_dst_end = min(h, h + dy)
            x_dst_start = max(0, dx)
            x_dst_end = min(w, w + dx)
            shifted[y_dst_start:y_dst_end, x_dst_start:x_dst_end] = bg_mask[y_src_start:y_src_end, x_src_start:x_src_end]
            ring |= shifted

    alpha_f = np.ones((h, w), dtype=np.float32)
    alpha_f[bg_mask] = 0.0

    trans = ring & (dist >= 14.0) & (dist < 55.0)
    alpha_f[trans] = np.clip((dist[trans] - 14.0) / (55.0 - 14.0), 0.0, 1.0)

    # Decontaminate white matte halo along boundary transition pixels
    decontam = rgb.copy()
    mask_decontam = (alpha_f > 0.02) & (alpha_f < 0.999)
    a_safe = np.maximum(alpha_f[mask_decontam], 0.08)[:, None]
    decontam[mask_decontam] = np.clip(
        (rgb[mask_decontam] - (1.0 - alpha_f[mask_decontam])[:, None] * 255.0) / a_safe,
        0.0,
        255.0,
    )
    decontam[alpha_f <= 0.02] = 0.0

    rgba = np.dstack([
        np.clip(np.rint(decontam), 0, 255).astype(np.uint8),
        np.clip(np.rint(alpha_f * 255.0), 0, 255).astype(np.uint8),
    ])
    return Image.fromarray(rgba, mode="RGBA")


def center_and_resize(rgba_im: Image.Image, canvas_size: int = 160, target_box: int = 138) -> Image.Image:
    """Crop tight alpha bounding box and center cleanly inside a 160x160 transparent RGBA canvas."""
    arr = np.asarray(rgba_im)
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(ys) == 0:
        raise ValueError("Empty foreground after matting")
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = rgba_im.crop((x0, y0, x1, y1))

    cw, ch = cropped.size
    scale = target_box / float(max(cw, ch))
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))
    resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    paste_x = (canvas_size - new_w) // 2
    paste_y = (canvas_size - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y), resized)
    return canvas


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.makedirs(OUT_DIR, exist_ok=True)
    for src_name, dst_name in ICON_SPECS:
        src_path = os.path.join(BRAIN_DIR, src_name)
        dst_path = os.path.join(OUT_DIR, dst_name)
        if not os.path.exists(src_path):
            raise FileNotFoundError(f"Source icon missing: {src_path}")
        with Image.open(src_path) as im:
            matted = exterior_floodfill_rgba(im)
            final_im = center_and_resize(matted, canvas_size=160, target_box=138)
            final_im.save(dst_path, "WEBP", lossless=True, method=6)

        with Image.open(dst_path) as chk:
            assert chk.mode == "RGBA", f"{dst_name} not RGBA"
            c_arr = np.asarray(chk)
            corner_a = int(c_arr[0, 0, 3])
            assert corner_a == 0, f"{dst_name} corner alpha={corner_a}"
            ys, xs = np.where(c_arr[:, :, 3] > 20)
            cx = (float(xs.min()) + float(xs.max())) / 2.0
            cy = (float(ys.min()) + float(ys.max())) / 2.0
            kb = os.path.getsize(dst_path) / 1024
            print(f"Wrote {dst_name:22s} RGBA {chk.size} center=({cx:.1f},{cy:.1f}) cornerA={corner_a} -> {kb:.1f} KB")


if __name__ == "__main__":
    main()
