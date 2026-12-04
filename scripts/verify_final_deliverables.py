"""Final verification gate over catalog, CSV BOM, corpus read coverage, and verdict citations."""

import glob
import json
import os
import re
import sys

ROOT = r"d:\netanyahu_trails"
REQUIRED_FILES = [
    r"d:\netanyahu_trails\catalog\catalog.json",
    r"d:\netanyahu_trails\catalog\catalog.csv",
    r"d:\netanyahu_trails\catalog\CATALOG.md",
    r"d:\netanyahu_trails\catalog\MISSING_REPORT.md",
    r"d:\netanyahu_trails\analysis\preliminary\synthesis.md",
    r"d:\netanyahu_trails\analysis\case_4000\synthesis.md",
    r"d:\netanyahu_trails\analysis\case_1000\synthesis.md",
    r"d:\netanyahu_trails\analysis\case_2000\synthesis.md",
    r"d:\netanyahu_trails\verdict\HAKRAAT_DIN.md",
    r"d:\netanyahu_trails\verdict\GEZER_DIN.md",
    r"d:\netanyahu_trails\verdict\PSAK_DIN_COMPLETE.md",
]

FORBIDDEN_PATTERNS = [
    r"canva\.site",
    r"protocol-hangasha",
    r"ynet\.co\.il",
    r"haaretz\.co\.il",
    r"israelhayom\.co\.il",
    r"walla\.co\.il",
    r"mako\.co\.il",
    r"kan\.org\.il",
    r"maariv\.co\.il",
    r"globes\.co\.il",
    r"themarker\.com",
    r"timesofisrael\.com",
    r"jpost\.com",
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    errors = []

    # 1. Check required files exist & non-empty
    for fp in REQUIRED_FILES:
        if not os.path.exists(fp) or os.path.getsize(fp) < 200:
            errors.append(f"Missing or empty deliverable: {fp}")

    # 2. Check UTF-8 BOM on catalog.csv
    csv_path = r"d:\netanyahu_trails\catalog\catalog.csv"
    if os.path.exists(csv_path):
        with open(csv_path, "rb") as f:
            bom = f.read(3)
        if bom != b"\xef\xbb\xbf":
            errors.append(f"catalog.csv lacks UTF-8 BOM (got {bom!r})")

    # 3. Check 100% read coverage of extracted_text/*.txt
    expected_docs = {
        os.path.splitext(os.path.basename(fp))[0]
        for fp in glob.glob(os.path.join(ROOT, "extracted_text", "*.txt"))
    }
    covered_docs = set()
    for bf in glob.glob(os.path.join(ROOT, "analysis", "batches", "batch_*.json")):
        with open(bf, encoding="utf-8") as f:
            b = json.load(f)
        covered_docs.update(b.get("doc_ids_read") or [])
        for d in b.get("documents") or []:
            if d.get("doc_id"):
                covered_docs.add(d["doc_id"])
    missing_reads = expected_docs - covered_docs
    if missing_reads:
        errors.append(f"Incomplete corpus reading coverage: {len(missing_reads)} doc_ids unread")

    # 4. Load catalog for citation/link validation
    with open(r"d:\netanyahu_trails\catalog\catalog.json", encoding="utf-8") as f:
        cat = json.load(f)
    valid_doc_ids = {d["doc_id"] for d in cat.get("documents", [])}

    # 5. Inspect all synthesis & verdict markdown files for forbidden refs & broken file:/// links
    md_files = [
        p for p in REQUIRED_FILES if p.endswith(".md") and ("synthesis" in p or "verdict" in p)
    ]
    forbidden_rx = re.compile("|".join(FORBIDDEN_PATTERNS), re.I)
    file_link_rx = re.compile(r"file:///([dD]:/netanyahu_trails/[^\s\)\]#\"']+)")
    doc_id_rx = re.compile(r"\b(20\d{2}-\d{2}-\d{2}__(?:plead|dist_dec|sup_dec|proto_sum|proto_verb|exhibit)__[A-Za-z0-9_]+)\b")

    checked_links = 0
    checked_doc_ids = 0
    for mp in md_files:
        if not os.path.exists(mp):
            continue
        with open(mp, encoding="utf-8") as f:
            txt = f.read()
        fm = forbidden_rx.findall(txt)
        if fm:
            errors.append(f"Forbidden commentary/site reference in {mp}: {fm[:5]}")
        for m in file_link_rx.finditer(txt):
            checked_links += 1
            win_path = m.group(1).replace("/", "\\")
            if not os.path.exists(win_path):
                errors.append(f"Broken file link in {mp}: {m.group(0)}")
        for m in doc_id_rx.finditer(txt):
            checked_doc_ids += 1
            if m.group(1) not in valid_doc_ids:
                errors.append(f"Unknown cited doc_id in {mp}: {m.group(1)}")

    print(f"Deliverables checked: {len(REQUIRED_FILES)}")
    print(f"Extracted docs read coverage: {len(expected_docs & covered_docs)}/{len(expected_docs)}")
    print(f"Verified file:/// links: {checked_links} | Verified cited doc_ids: {checked_doc_ids}")
    if errors:
        print(f"FAILED WITH {len(errors)} ERRORS:")
        for e in errors[:30]:
            print("  ERROR:", e)
        sys.exit(1)
    else:
        print("ALL FINAL DELIVERABLE VERIFICATION GATES PASSED.")


if __name__ == "__main__":
    main()
