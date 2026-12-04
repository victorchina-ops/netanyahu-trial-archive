"""Verify 100.0% of extracted_text/*.txt doc_ids appear in analysis/batches/batch_*.json."""

import glob
import json
import os
import sys

ROOT = r"d:\netanyahu_trails"
EXTRACTED_DIR = os.path.join(ROOT, "extracted_text")
BATCHES_DIR = os.path.join(ROOT, "analysis", "batches")
MANIFEST_PATH = os.path.join(ROOT, "analysis", "reading_batches_manifest.json")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    expected_docs = {
        os.path.splitext(os.path.basename(fp))[0]
        for fp in glob.glob(os.path.join(EXTRACTED_DIR, "*.txt"))
    }
    covered_docs = set()
    batch_files = sorted(glob.glob(os.path.join(BATCHES_DIR, "batch_*.json")))
    for bf in batch_files:
        with open(bf, encoding="utf-8") as f:
            data = json.load(f)
        for did in data.get("doc_ids_read") or []:
            covered_docs.add(did)
        for d in data.get("documents") or []:
            if d.get("doc_id"):
                covered_docs.add(d["doc_id"])

    missing = sorted(expected_docs - covered_docs)
    extra = sorted(covered_docs - expected_docs)
    pct = 100.0 * len(expected_docs & covered_docs) / max(1, len(expected_docs))

    print(f"Expected extracted_text docs: {len(expected_docs)}")
    print(f"Batch JSON files found: {len(batch_files)}")
    print(f"Covered unique doc_ids: {len(expected_docs & covered_docs)} ({pct:.2f}%)")
    print(f"Missing doc_ids: {len(missing)}")
    if missing:
        for m in missing[:30]:
            print(f"  MISSING: {m}")
    if extra:
        print(f"Extra IDs noted: {len(extra)}")

    if missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
