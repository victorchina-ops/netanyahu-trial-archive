"""Download and optimize 21 freely-licensed Wikimedia portraits of key trial figures into 360x450 WebP."""

import os
import sys
import time
import urllib.error
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import requests
except ImportError:
    requests = None

SCRATCH_RAW_DIR = r"C:\Users\User\.gemini\antigravity\brain\521ce218-b9f7-4f2e-99cf-0f8243206b77\scratch\people_raw"
CONTACT_SHEET_PATH = r"C:\Users\User\.gemini\antigravity\brain\521ce218-b9f7-4f2e-99cf-0f8243206b77\scratch\people_contact_sheet.jpg"
OUT_DIR = r"d:\netanyahu_trails\site\assets\images\people"
USER_AGENT = "NetanyahuTrialArchive/1.0 (https://github.com; educational legal archive) Python/3"
TARGET_SIZE = (360, 450)

PEOPLE = [
    ("judge-friedman-feldman.webp", "https://upload.wikimedia.org/wikipedia/commons/7/72/RIVKA_FRIEDMAN-FELDMAN.jpg", (0.5, 0.20)),
    ("judge-bar-am.webp", "https://upload.wikimedia.org/wikipedia/commons/8/8f/MOSHE_BAR-AM.jpg", (0.5, 0.20)),
    ("judge-shaham.webp", "https://upload.wikimedia.org/wikipedia/commons/e/e6/ODED_SHAHAM.jpg", (0.5, 0.20)),
    ("defendant-mozes.webp", "https://upload.wikimedia.org/wikipedia/commons/f/f9/Arnon_%28Noni%29_Mozes.jpg", (0.5, 0.20)),
    ("counsel-amit-hadad.webp", "https://upload.wikimedia.org/wikipedia/commons/8/89/Amit_Hadad_%28cropped%29.jpg", (0.5, 0.20)),
    ("ag-mandelblit.webp", "https://upload.wikimedia.org/wikipedia/commons/c/ce/Avichai_Mandelblit.jpg", (0.5, 0.20)),
    ("ag-baharav-miara.webp", "https://upload.wikimedia.org/wikipedia/commons/8/8c/Gali_Baharav-Miara.jpg", (0.5, 0.20)),
    ("pros-shai-nitzan.webp", "https://upload.wikimedia.org/wikipedia/commons/7/7d/%D7%A2%D7%95%22%D7%93_%D7%A9%D7%99_%D7%A0%D7%99%D7%A6%D7%9F_%28cropped%29.jpg", (0.5, 0.20)),
    ("pros-amit-aisman.webp", "https://upload.wikimedia.org/wikipedia/commons/c/c9/%D7%A2%D7%9E%D7%99%D7%AA_%D7%90%D7%99%D7%99%D7%A1%D7%9E%D7%9F.jpg", (0.5, 0.20)),
    ("enf-roni-alsheich.webp", "https://upload.wikimedia.org/wikipedia/commons/e/ee/Israeli-Police-Facebook--Roni-Alsheikh-002.jpg", (0.5, 0.20)),
    ("wit-shlomo-filber.webp", "https://upload.wikimedia.org/wikipedia/commons/1/1e/Shlomo_Filber.jpg", (0.5, 0.20)),
    ("wit-nir-hefetz.webp", "https://upload.wikimedia.org/wikipedia/he/5/5a/Nirhafetz.jpg", (0.5, 0.20)),
    ("wit-ari-harow.webp", "https://upload.wikimedia.org/wikipedia/commons/8/8c/Ari_Harow_%2818756448163%29_%28cropped%29.jpg", (0.5, 0.20)),
    ("wit-arnon-milchan.webp", "https://upload.wikimedia.org/wikipedia/commons/f/f7/Arnon_Milchan_%28990040376210205171%29.jpg", (0.5, 0.20)),
    ("wit-hadas-klein.webp", "https://upload.wikimedia.org/wikipedia/commons/b/b8/Hadas_Klein.jpg", (0.5, 0.20)),
    ("wit-yair-lapid.webp", "https://upload.wikimedia.org/wikipedia/commons/d/dd/Yair_Lapid_%28D1237-011%29.jpg", (0.5, 0.20)),
    ("wit-yariv-levin.webp", "https://upload.wikimedia.org/wikipedia/commons/c/c1/Yariv_Levin_1_%28cropped%29.jpg", (0.5, 0.20)),
    ("wit-gilad-erdan.webp", "https://upload.wikimedia.org/wikipedia/commons/e/ed/Michael_Regan_met_with_Gilad_Erdan_at_EPA_HQ_2021_%28cropped%29.jpg", (0.5, 0.20)),
    ("wit-eitan-cabel.webp", "https://upload.wikimedia.org/wikipedia/commons/6/60/Eitan_Cabel_%2800350077%29.jpg", (0.5, 0.20)),
    ("wit-yinon-magal.webp", "https://upload.wikimedia.org/wikipedia/commons/8/86/Yinon_Magal_%28cropped2%29.jpg", (0.5, 0.20)),
    ("wit-dan-shapiro.webp", "https://upload.wikimedia.org/wikipedia/commons/f/fb/Dan-Shapiro_2023.jpeg", (0.5, 0.20)),
]


def download_with_retry(url: str, dst: str, session=None) -> bool:
    """Return True if downloaded from network, False if reused from cache."""
    if os.path.exists(dst) and os.path.getsize(dst) > 2000:
        return False

    part_path = dst + ".part"
    backoff = [1.5, 3.0, 6.0]
    for attempt in range(len(backoff) + 1):
        try:
            if session is not None:
                resp = session.get(url, timeout=30)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise urllib.error.HTTPError(url, resp.status_code, resp.reason, resp.headers, None)
                resp.raise_for_status()
                with open(part_path, "wb") as f:
                    f.write(resp.content)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=30) as resp, open(part_path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
            os.replace(part_path, dst)
            return True
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < len(backoff):
                wait_s = backoff[attempt]
                print(f"HTTP {e.code} for {url}; retrying in {wait_s}s...", flush=True)
                time.sleep(wait_s)
                continue
            raise
        except Exception:
            if os.path.exists(part_path):
                try:
                    os.remove(part_path)
                except OSError:
                    pass
            if attempt < len(backoff):
                wait_s = backoff[attempt]
                time.sleep(wait_s)
                continue
            raise


def build_contact_sheet(webp_paths: list[tuple[int, str, str]]) -> None:
    cols, rows = 7, 3
    tile_w, tile_h = 180, 225
    sheet_w, sheet_h = 1400, 810
    pad_x = (sheet_w - cols * tile_w) // (cols + 1)
    pad_y = (sheet_h - rows * tile_h) // (rows + 1)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (242, 244, 248))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        font = ImageFont.load_default()

    for idx, slug, wpath in webp_paths:
        r = (idx - 1) // cols
        c = (idx - 1) % cols
        x = pad_x + c * (tile_w + pad_x)
        y = pad_y + r * (tile_h + pad_y)
        with Image.open(wpath) as im:
            thumb = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y))
        draw.rectangle([x, y, x + 38, y + 24], fill=(14, 23, 38))
        draw.text((x + 7, y + 3), str(idx), fill=(255, 224, 150), font=font)

    sheet.save(CONTACT_SHEET_PATH, "JPEG", quality=88)
    print(f"Contact sheet written: {CONTACT_SHEET_PATH}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.makedirs(SCRATCH_RAW_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    session = None
    if requests is not None:
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})

    outputs = []
    for idx, (out_name, url, centering) in enumerate(PEOPLE, start=1):
        ext = ".jpeg" if url.lower().endswith(".jpeg") else ".jpg"
        raw_path = os.path.join(SCRATCH_RAW_DIR, out_name.replace(".webp", ext))
        out_path = os.path.join(OUT_DIR, out_name)

        downloaded = download_with_retry(url, raw_path, session=session)
        with Image.open(raw_path) as im:
            im = ImageOps.exif_transpose(im)
            rgb = im.convert("RGB")
            fitted = ImageOps.fit(
                rgb,
                TARGET_SIZE,
                method=Image.Resampling.LANCZOS,
                centering=centering,
            )
            fitted.save(out_path, "WEBP", quality=85, method=6)

        kb = os.path.getsize(out_path) / 1024
        print(f"[{idx:02d}/21] {out_name:30s} -> {kb:5.1f} KB ({'downloaded' if downloaded else 'cached'})", flush=True)
        outputs.append((idx, out_name, out_path))
        if downloaded and idx < len(PEOPLE):
            time.sleep(0.35)

    build_contact_sheet(outputs)
    print("DONE_CONTACT_SHEET", flush=True)


if __name__ == "__main__":
    main()
