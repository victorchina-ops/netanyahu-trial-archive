# -*- coding: utf-8 -*-
"""Inspect cached Stage A prior rulings (case_A, case_F, case_J) and case_J pre-cutoff docs without touching sealed_ground_truth."""

import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HIST_CACHE = os.path.join(_BASE_DIR, ".raw_judge_history_cache")
PRE_CACHE = os.path.join(_BASE_DIR, ".raw_pre_verdict_cache")
MANIFEST_PATH = os.path.join(HIST_CACHE, "judge_history_stage_a_manifest.json")


def summarize_verdict(txt):
    """Extract subject summary, dispositive result keywords, and doctrinal excerpts from a ruling."""
    head = " ".join(ln.strip() for ln in txt[:1200].splitlines() if ln.strip())[:380]
    tail = " ".join(ln.strip() for ln in txt[-2200:].splitlines() if ln.strip())
    # Look for conclusion section near end
    disp = tail[-1200:]
    # Search doctrinal keywords
    hits = {}
    for label, kws in [
        ("מחדל_חקירה", ["מחדל חקיר", "מחדלי חקיר", "אי הצגת", "אי זימון", "אובדן"]),
        ("מהימנות_ופלגינן", ["גרעין מוצק", "פלגינן דיבורא", "גרסה כבושה", "סעיף 54", "שקרי הנאשם", "עדות יחידה"]),
        ("הגנה_מן_הצדק", ["הגנה מן הצדק", "בורוביץ", "אכיפה בררנית", "פולדי פרץ", "ביטול כתב האישום", "סעיף 149"]),
        ("צוותא_חבלה_שוטר", ["בצוותא", "חבלה של ממש", "תקיפה סתם", "סעיף 184", "382(", "287(", "379", "380", "תקיפת שוטר", "הפרעה לשוטר"]),
        ("זכויות_פסילה", ["יששכרוב", "זכות ההיוועצות", "שתיקה", "162"]),
    ]:
        snips = []
        for kw in kws:
            m = re.search(r".{0,90}" + re.escape(kw) + r".{0,160}", txt)
            if m:
                snips.append(m.group(0).replace("\n", " ").strip())
                break
        if snips:
            hits[label] = snips[0]
    return head, disp, hits


def summarize_sentence(txt):
    tail = " ".join(ln.strip() for ln in txt[-2000:].splitlines() if ln.strip())
    # Capture כתב (non-conviction), מתחם, and final sentence
    m_range = re.search(r".{0,80}מתחם.{0,220}", txt)
    m_ktav = re.search(r".{0,80}(?:ביטול ההרשעה|אי[- ]הרשעה|הלכת כתב|תמר כתב).{0,200}", txt)
    return {
        "head": " ".join(ln.strip() for ln in txt[:900].splitlines() if ln.strip())[:320],
        "range": m_range.group(0).replace("\n", " ").strip() if m_range else "",
        "ktav": m_ktav.group(0).replace("\n", " ").strip() if m_ktav else "",
        "tail": tail[-1100:],
    }


def main():
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    for ck in ("case_A", "case_F", "case_J"):
        if ck not in manifest:
            continue
        data = manifest[ck]
        lines = [
            f"================ {ck} ({data['judge']} <= {data['max_date']}) ================",
            f"Verdicts: {len(data['verdicts'])} | Sentences: {len(data['sentences'])}",
            "",
        ]
        for idx, v in enumerate(data["verdicts"], 1):
            with open(v["path"], "r", encoding="utf-8") as f:
                txt = f.read()
            head, disp, hits = summarize_verdict(txt)
            lines.append(f"--- [V#{idx}] {v['case_number']} | {v['internal_date']} | {v['source']} | {v['chars']} ch | {v['matter']} ---")
            lines.append(f"  HEAD: {head}")
            lines.append(f"  DISP: {disp}")
            for kl, sn in hits.items():
                lines.append(f"  [{kl}]: {sn}")
            lines.append("")

        for idx, s in enumerate(data["sentences"], 1):
            with open(s["path"], "r", encoding="utf-8") as f:
                txt = f.read()
            info = summarize_sentence(txt)
            lines.append(f"--- [S#{idx}] {s['case_number']} | {s['internal_date']} | {s['chars']} ch | {s['matter']} ---")
            lines.append(f"  HEAD: {info['head']}")
            if info["range"]:
                lines.append(f"  RANGE: {info['range']}")
            if info["ktav"]:
                lines.append(f"  KTAV: {info['ktav']}")
            lines.append(f"  TAIL: {info['tail']}")
            lines.append("")

        out_txt = "\n".join(lines).replace("\u2014", "-")
        out_p = os.path.join(HIST_CACHE, f"digest_{ck}.txt")
        with open(out_p, "w", encoding="utf-8") as f:
            f.write(out_txt)
        print(f"Wrote {out_p} ({len(lines)} lines)", flush=True)


if __name__ == "__main__":
    main()
