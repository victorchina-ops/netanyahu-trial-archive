"""Local exact-phrase and regex search tool over extracted official case texts."""

import argparse
import glob
import json
import os
import re
import sys

EXTRACTED_DIR = r"d:\netanyahu_trails\extracted_text"
CATALOG_JSON = r"d:\netanyahu_trails\catalog\catalog.json"


def load_catalog_meta():
    if not os.path.exists(CATALOG_JSON):
        return {}
    with open(CATALOG_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "documents" in data:
        items = data["documents"]
    elif isinstance(data, list):
        items = data
    else:
        return {}
    return {item.get("doc_id"): item for item in items if item.get("doc_id")}


def search_files(pattern, regex=False, case_sensitive=False, doc_filter=None, max_hits=100, context_lines=2):
    flags = 0 if case_sensitive else re.IGNORECASE
    rx = re.compile(pattern if regex else re.escape(pattern), flags)
    meta_map = load_catalog_meta()

    files = sorted(glob.glob(os.path.join(EXTRACTED_DIR, "*.txt")))
    hits = []
    for fp in files:
        doc_id = os.path.splitext(os.path.basename(fp))[0]
        if doc_filter and doc_filter.lower() not in doc_id.lower():
            continue
        with open(fp, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()

        current_page = "?"
        current_proto = "?"
        for idx, line in enumerate(lines):
            m_page = re.match(r"^===\s*PDF_PAGE=(\d+)(?:\s+PROTO_PAGE=(\d+))?", line)
            if m_page:
                current_page = m_page.group(1)
                current_proto = m_page.group(2) or current_proto or "?"
                continue
            if rx.search(line):
                start = max(0, idx - context_lines)
                end = min(len(lines), idx + context_lines + 1)
                snippet = "\n".join(lines[start:end])
                meta = meta_map.get(doc_id, {})
                hits.append({
                    "doc_id": doc_id,
                    "date": meta.get("date", ""),
                    "title": meta.get("title_he", ""),
                    "pdf_page": current_page,
                    "proto_page": current_proto,
                    "line_no": idx + 1,
                    "snippet": snippet,
                })
                if len(hits) >= max_hits:
                    return hits
    return hits


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Search extracted Netanyahu trial corpus.")
    parser.add_argument("pattern", help="Search query string or regex pattern")
    parser.add_argument("--regex", action="store_true", help="Treat pattern as regex")
    parser.add_argument("--case", action="store_true", help="Case-sensitive match")
    parser.add_argument("--doc", default=None, help="Substring filter on doc_id")
    parser.add_argument("--max", type=int, default=40, help="Maximum hits to print")
    parser.add_argument("--ctx", type=int, default=1, help="Context lines before/after hit")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    hits = search_files(
        args.pattern,
        regex=args.regex,
        case_sensitive=args.case,
        doc_filter=args.doc,
        max_hits=args.max,
        context_lines=args.ctx,
    )
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return
    print(f"Found {len(hits)} hits (cap={args.max}):")
    for h in hits:
        print(
            f"\n[{h['doc_id']} | date={h['date']} | pdf_p={h['pdf_page']} | proto_p={h['proto_page']} | line={h['line_no']}]"
        )
        if h["title"]:
            print(f"Title: {h['title']}")
        print(h["snippet"])


if __name__ == "__main__":
    main()
