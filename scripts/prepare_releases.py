"""Stage the 784 canonical PDFs into 6 GitHub Release directories using NTFS hardlinks."""

import json
import os
import shutil
import sys

ROOT = r"d:\netanyahu_trails"
CATALOG_PATH = os.path.join(ROOT, "catalog", "catalog.json")
STAGING_DIR = os.path.join(ROOT, "releases_staging")
SITE_MANIFEST_PATH = os.path.join(ROOT, "site", "data", "releases_manifest.json")

RELEASE_MAP = {
    "01_pleadings": ("pdfs-01-pleadings", "כתבי טענות ובקשות"),
    "02_district_decisions": ("pdfs-02-district-decisions", "החלטות בית המשפט המחוזי"),
    "03_supreme_decisions": ("pdfs-03-supreme-decisions", "החלטות בית המשפט העליון"),
    "04_protocols_summary": ("pdfs-04-protocols-summary", "פרוטוקולים מסכמים"),
    "05_protocols_verbatim": ("pdfs-05-protocols-verbatim", "תמלילי פרוטוקול מוקלט"),
    "06_official_exhibits": ("pdfs-06-official-exhibits", "מוצגים ונספחים רשמיים"),
}


def link_or_copy(src: str, dst: str) -> str:
    if os.path.exists(dst):
        if os.path.getsize(dst) == os.path.getsize(src):
            return "existing"
        os.remove(dst)
    try:
        os.link(src, dst)
        return "hardlink"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    with open(CATALOG_PATH, encoding="utf-8") as f:
        catalog = json.load(f)

    docs = catalog["documents"]
    os.makedirs(STAGING_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(SITE_MANIFEST_PATH), exist_ok=True)

    tag_stats = {}
    for cat_key, (tag, label_he) in RELEASE_MAP.items():
        os.makedirs(os.path.join(STAGING_DIR, tag), exist_ok=True)
        tag_stats[tag] = {
            "tag": tag,
            "category": cat_key,
            "title_he": f"{label_he} - קבצי PDF רשמיים",
            "label_he": label_he,
            "file_count": 0,
            "total_bytes": 0,
            "total_mb": 0.0,
            "max_file_bytes": 0,
            "max_file_mb": 0.0,
            "assets": [],
        }

    link_counts = {"hardlink": 0, "copy": 0, "existing": 0}
    missing = []

    for doc in docs:
        doc_id = doc["doc_id"]
        cat_key = doc.get("release_category", doc["category"])
        if cat_key not in RELEASE_MAP:
            raise ValueError(f"Unknown category {cat_key} for {doc_id}")

        tag, _ = RELEASE_MAP[cat_key]
        src_pdf = doc["pdf_path"]
        if not os.path.exists(src_pdf):
            missing.append(src_pdf)
            continue

        asset_name = f"{doc_id}.pdf"
        dst_pdf = os.path.join(STAGING_DIR, tag, asset_name)
        mode = link_or_copy(src_pdf, dst_pdf)
        link_counts[mode] += 1

        size_bytes = os.path.getsize(dst_pdf)
        entry = tag_stats[tag]
        entry["file_count"] += 1
        entry["total_bytes"] += size_bytes
        if size_bytes > entry["max_file_bytes"]:
            entry["max_file_bytes"] = size_bytes
        entry["assets"].append(
            {
                "doc_id": doc_id,
                "asset_name": asset_name,
                "size_bytes": size_bytes,
                "pages": doc.get("pages", 0),
                "date": doc.get("date", "0000-00-00"),
            }
        )

    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} canonical PDFs: {missing[:5]}")

    releases_list = []
    total_bytes_all = 0
    total_files_all = 0
    for tag, entry in tag_stats.items():
        entry["total_mb"] = round(entry["total_bytes"] / (1024 * 1024), 2)
        entry["max_file_mb"] = round(entry["max_file_bytes"] / (1024 * 1024), 2)
        total_bytes_all += entry["total_bytes"]
        total_files_all += entry["file_count"]
        releases_list.append(entry)

    manifest = {
        "case": catalog["summary"]["case"],
        "cutoff_date": catalog["summary"]["cutoff_date"],
        "total_files": total_files_all,
        "total_bytes": total_bytes_all,
        "total_mb": round(total_bytes_all / (1024 * 1024), 2),
        "total_gb": round(total_bytes_all / (1024**3), 3),
        "releases": releases_list,
    }

    manifest_path = os.path.join(STAGING_DIR, "releases_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # Lightweight site manifest (per-release summary without duplicating all 784 asset dicts)
    site_manifest = {
        "case": str(manifest["case"]).replace("\u2014", "-"),
        "cutoff_date": manifest["cutoff_date"],
        "total_files": manifest["total_files"],
        "total_bytes": manifest["total_bytes"],
        "total_mb": manifest["total_mb"],
        "total_gb": manifest["total_gb"],
        "releases": [
            {k: v for k, v in r.items() if k != "assets"} for r in releases_list
        ],
    }
    with open(SITE_MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(site_manifest, f, ensure_ascii=False, indent=2)

    print(
        f"Staged {total_files_all} PDFs ({manifest['total_mb']} MB) across {len(releases_list)} releases."
    )
    print(f"Link summary: {link_counts}")
    for r in releases_list:
        print(
            f"  {r['tag']:26s} | {r['file_count']:3d} files | {r['total_mb']:7.2f} MB | max {r['max_file_mb']:5.2f} MB"
        )


if __name__ == "__main__":
    main()
