"""Prepare licensed photographic references for the illustrated Netanyahu portraits."""

import os
import sys
import urllib.request
from PIL import Image, ImageOps

SCRATCH_DIR = r"C:\Users\User\.gemini\antigravity\brain\521ce218-b9f7-4f2e-99cf-0f8243206b77\scratch"
OUT_DIR = os.path.join(SCRATCH_DIR, "netanyahu_photo_references")
USER_AGENT = "NetanyahuTrialArchive/1.0 (https://github.com; educational legal archive) Python/3"

SOURCES = [
    {
        "url": "https://upload.wikimedia.org/wikipedia/commons/b/bb/Binyamin_Netanyahu_in_court.jpg",
        "raw_name": "netanyahu_in_court_raw.jpg",
        "out_name": "netanyahu-courtroom.webp",
        "size": (1600, 900),
        "centering": (0.5, 0.25),
    },
    {
        "url": "https://upload.wikimedia.org/wikipedia/commons/f/f6/Benjamin_Netanyahu%2C_February_2023_%283x4_cropped%29.jpg",
        "raw_name": "netanyahu_portrait_2023_raw.jpg",
        "out_name": "netanyahu-portrait.webp",
        "size": (480, 640),
        "centering": (0.5, 0.25),
    },
]


def download_file(url: str, dst_path: str) -> None:
    if os.path.exists(dst_path) and os.path.getsize(dst_path) > 10_000:
        print(f"Using cached raw file: {dst_path}")
        return
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp, open(dst_path, "wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
    print(f"Downloaded {dst_path} ({os.path.getsize(dst_path) / 1024:.1f} KB)")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.makedirs(SCRATCH_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    for item in SOURCES:
        raw_path = os.path.join(SCRATCH_DIR, item["raw_name"])
        out_path = os.path.join(OUT_DIR, item["out_name"])
        download_file(item["url"], raw_path)

        with Image.open(raw_path) as im:
            im = ImageOps.exif_transpose(im)
            rgb = im.convert("RGB")
            fitted = ImageOps.fit(
                rgb,
                item["size"],
                method=Image.Resampling.LANCZOS,
                centering=item["centering"],
            )
            fitted.save(out_path, "WEBP", quality=86, method=6)

        kb = os.path.getsize(out_path) / 1024
        print(f"Wrote {item['out_name']} ({item['size'][0]}x{item['size'][1]}) -> {kb:.1f} KB")


if __name__ == "__main__":
    main()
