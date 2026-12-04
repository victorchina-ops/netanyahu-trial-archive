"""Aggregate extracted evidence from analysis/batches/batch_*.json by track and witness."""

import glob
import json
import os
import sys

ROOT = r"d:\netanyahu_trails"
BATCHES_DIR = os.path.join(ROOT, "analysis", "batches")
AGG_DIR = os.path.join(ROOT, "analysis", "aggregated")

TRACKS = ("preliminary", "4000", "1000", "2000", "judicial")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(AGG_DIR, exist_ok=True)

    batch_files = sorted(glob.glob(os.path.join(BATCHES_DIR, "batch_*.json")))
    all_docs = []
    for bf in batch_files:
        with open(bf, encoding="utf-8") as f:
            b = json.load(f)
        for d in b.get("documents") or []:
            all_docs.append(d)

    # Sort chronologically by date then doc_id
    all_docs.sort(key=lambda x: (x.get("date") or "0000", x.get("doc_id") or ""))

    witness_index = {}
    judicial_log = []
    track_docs = {"preliminary": [], "4000": [], "1000": [], "2000": []}

    for d in all_docs:
        tags = set(d.get("case_tags") or [])
        did = d.get("doc_id", "")
        dt = d.get("date", "")
        for w in d.get("witnesses") or []:
            witness_index.setdefault(w, []).append({"doc_id": did, "date": dt, "proto_page_range": d.get("proto_page_range", "")})

        if d.get("judicial_remarks_and_decisions"):
            judicial_log.append({
                "doc_id": did,
                "date": dt,
                "proto_page_range": d.get("proto_page_range", ""),
                "remarks": d["judicial_remarks_and_decisions"],
                "quotes": [q for q in (d.get("verbatim_quotes") or []) if q.get("side") == "court"],
            })

        if tags & {"preliminary", "section17", "abuse_of_process", "pegasus", "section74"}:
            track_docs["preliminary"].append(d)
        if "4000" in tags or (not tags and d.get("prosecution_points")):
            track_docs["4000"].append(d)
        if "1000" in tags:
            track_docs["1000"].append(d)
        if "2000" in tags:
            track_docs["2000"].append(d)

    for tr, items in track_docs.items():
        out_p = os.path.join(AGG_DIR, f"track_{tr}.md")
        lines = [f"# סיכום ראיות מצטבר — מסלול {tr} ({len(items)} רשומות מסמכים)", ""]
        for d in items:
            lines.append(f"## {d.get('date','')} | `{d.get('doc_id','')}` (עמ' פרוטוקול: {d.get('proto_page_range','')})")
            if d.get("witnesses"):
                lines.append(f"- **עדים:** {', '.join(d['witnesses'])}")
            lines.append(f"- **תמצית:** {d.get('summary_he','')}")
            if d.get("prosecution_points"):
                lines.append("- **נקודות ותימוכין לתביעה:**")
                for p in d["prosecution_points"]:
                    lines.append(f"  - {p}")
            if d.get("defense_points"):
                lines.append("- **הפרכות, חקירה נגדית וטענות הגנה (נאשם 1):**")
                for p in d["defense_points"]:
                    lines.append(f"  - {p}")
            if d.get("judicial_remarks_and_decisions"):
                lines.append("- **החלטות והערות בית המשפט:**")
                for p in d["judicial_remarks_and_decisions"]:
                    lines.append(f"  - {p}")
            if d.get("verbatim_quotes"):
                lines.append("- **ציטוטים מילוליים נבחרים:**")
                for q in d["verbatim_quotes"]:
                    lines.append(f"  - [{q.get('side','?')}] **{q.get('speaker','?')}** ({q.get('page_ref','')}): «{q.get('quote_he','')}»")
            lines.append("")
        with open(out_p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # Write judicial remarks compendium
    j_path = os.path.join(AGG_DIR, "judicial_remarks_all.md")
    j_lines = [f"# ריכוז החלטות והערות ההרכב ({len(judicial_log)} ישיבות/מסמכים)", ""]
    for item in judicial_log:
        j_lines.append(f"### {item['date']} | `{item['doc_id']}` ({item['proto_page_range']})")
        for r in item["remarks"]:
            j_lines.append(f"- {r}")
        for q in item["quotes"]:
            j_lines.append(f"- **ציטוט שיפוטי — {q.get('speaker','')}** ({q.get('page_ref','')}): «{q.get('quote_he','')}»")
        j_lines.append("")
    with open(j_path, "w", encoding="utf-8") as f:
        f.write("\n".join(j_lines))

    # Write witness index
    w_path = os.path.join(AGG_DIR, "witness_index.json")
    with open(w_path, "w", encoding="utf-8") as f:
        json.dump(witness_index, f, ensure_ascii=False, indent=2)

    print(
        f"Aggregated {len(all_docs)} document records from {len(batch_files)} batches. "
        f"Tracks: prelim={len(track_docs['preliminary'])}, 4000={len(track_docs['4000'])}, "
        f"1000={len(track_docs['1000'])}, 2000={len(track_docs['2000'])}, judicial={len(judicial_log)}"
    )


if __name__ == "__main__":
    main()
