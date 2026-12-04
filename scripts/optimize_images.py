"""Optimize generated Nano Banana editorial illustrations into WebP assets for site/assets/images/."""

import os
import sys
from PIL import Image, ImageOps

BRAIN_DIR = r"C:\Users\User\.gemini\antigravity\brain\521ce218-b9f7-4f2e-99cf-0f8243206b77"
OUT_DIR = r"d:\netanyahu_trails\site\assets\images"

SPECS = [
    ("hero_courthouse_1796359868584.jpg", "hero-courthouse.webp", (1600, 900)),
    ("axis_preliminary_1796359877913.jpg", "axis-preliminary.webp", (960, 540)),
    ("axis_case_4000_1796359886237.jpg", "axis-case-4000.webp", (960, 540)),
    ("axis_case_2000_1796359895460.jpg", "axis-case-2000.webp", (960, 540)),
    ("luxury_cigars_rose_champagne_still_life_1796367337307.jpg", "axis-case-1000.webp", (960, 540)),
    ("verdict_bench_scales_1796362356871.jpg", "verdict-bench-scales.webp", (960, 540)),
    ("dual_lens_prism_1796362364460.jpg", "dual-lens-prism.webp", (960, 540)),
    ("archive_vault_dossiers_1796362371165.jpg", "archive-vault-dossiers.webp", (960, 540)),
    ("timeline_chronicle_1796362380695.jpg", "timeline-chronicle.webp", (960, 540)),
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.makedirs(OUT_DIR, exist_ok=True)
    for src_name, dst_name, size in SPECS:
        src_path = os.path.join(BRAIN_DIR, src_name)
        dst_path = os.path.join(OUT_DIR, dst_name)
        if not os.path.exists(src_path):
            raise FileNotFoundError(f"Source image missing: {src_path}")
        with Image.open(src_path) as im:
            rgb = im.convert("RGB")
            fitted = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS)
            fitted.save(dst_path, "WEBP", quality=86, method=6)
        kb = os.path.getsize(dst_path) / 1024
        print(f"Wrote {dst_name:24s} ({size[0]}x{size[1]}) -> {kb:.1f} KB")


if __name__ == "__main__":
    main()
