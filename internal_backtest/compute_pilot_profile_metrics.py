# -*- coding: utf-8 -*-
"""Compute controlled A/B calibration metrics for Batch 3 Judge-Profile Pilot (Tracks B, A1, A2)."""

from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(BASE_DIR, "cases")
SIM_DIR = os.path.join(BASE_DIR, "simulated_verdicts")
GT_DIR = os.path.join(BASE_DIR, "sealed_ground_truth")

LOCK1_PATH = os.path.join(BASE_DIR, "blind_lock_manifest.json")
LOCK2_PATH = os.path.join(BASE_DIR, "blind_lock_manifest_batch2.json")
LOCK3_PATH = os.path.join(BASE_DIR, "blind_lock_manifest_batch3_pilot.json")
OUT_PATH = os.path.join(BASE_DIR, "pilot_profile_metrics.json")

EPS_DEFAULT = 0.01


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_pred_path(raw_path):
    if os.path.exists(raw_path):
        return raw_path
    return os.path.join(SIM_DIR, os.path.basename(raw_path.replace("\\", "/")))


def verify_lock_1_2(manifest_path, prefixes):
    with open(manifest_path, "r", encoding="utf-8") as f:
        lock = json.load(f)
    lock_dt = datetime.fromisoformat(lock["locked_at_utc"])
    pred_ok = all(
        os.path.exists(_resolve_pred_path(m["path"])) and _sha256(_resolve_pred_path(m["path"])) == m["sha256"]
        for m in lock["predictions"].values()
    )
    inp_ok = True
    for cid, files in lock["blind_inputs"].items():
        d = os.path.join(CASES_DIR, cid, "blind_inputs")
        for fn, m in files.items():
            fp = os.path.join(d, fn)
            if not os.path.exists(fp) or _sha256(fp) != m["sha256"]:
                inp_ok = False
    gt_files = [fn for fn in sorted(os.listdir(GT_DIR)) if fn.startswith(prefixes)]
    gt_after = bool(gt_files) and all(
        datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, fn)).st_ctime, tz=timezone.utc) > lock_dt
        for fn in gt_files
    )
    return {
        "locked_at_utc": lock["locked_at_utc"],
        "predictions_sha256_match": pred_ok,
        "blind_inputs_sha256_match": inp_ok,
        "gt_file_count": len(gt_files),
        "all_gt_ctime_after_lock": gt_after,
        "batch_integrity_passed": pred_ok and inp_ok and gt_after,
    }


def verify_lock_3():
    with open(LOCK3_PATH, "r", encoding="utf-8") as f:
        lock = json.load(f)
    lock_dt = datetime.fromisoformat(lock["locked_at_utc"])

    pred_checks = {}
    for k, m in lock["predictions"].items():
        p = _resolve_pred_path(m["path"])
        cur_sha = _sha256(p)
        pred_checks[k] = {
            "sha256_match": cur_sha == m["sha256"],
            "bytes": os.path.getsize(p),
        }

    inp_ok = True
    inp_counts = {"base": 0, "profile": 0}
    for branch_key, folder in [("blind_inputs_base", "blind_inputs_base"), ("blind_inputs_profile", "blind_inputs_profile")]:
        for cid, files in lock[branch_key].items():
            d = os.path.join(CASES_DIR, cid, folder)
            for fn, m in files.items():
                fp = os.path.join(d, fn)
                inp_counts["base" if "base" in branch_key else "profile"] += 1
                if not os.path.exists(fp) or _sha256(fp) != m["sha256"]:
                    inp_ok = False

    gt_checks = []
    for fn in sorted(os.listdir(GT_DIR)):
        if fn.startswith(("case_G", "case_H", "case_I")):
            fp = os.path.join(GT_DIR, fn)
            st = os.stat(fp)
            gt_checks.append({
                "file": fn,
                "ctime_after_lock": datetime.fromtimestamp(st.st_ctime, tz=timezone.utc) > lock_dt,
                "mtime_after_lock": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc) > lock_dt,
            })

    prov_after = datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, "PROVENANCE.md")).st_mtime, tz=timezone.utc) > lock_dt
    pred_ok = all(v["sha256_match"] for v in pred_checks.values())
    gt_after = bool(gt_checks) and all(x["ctime_after_lock"] for x in gt_checks)

    return {
        "locked_at_utc": lock["locked_at_utc"],
        "sealed_ground_truth_batch3_existed_at_lock": lock.get("sealed_ground_truth_batch3_existed_at_lock"),
        "predictions": pred_checks,
        "blind_inputs_sha256_match": inp_ok,
        "blind_input_file_counts": inp_counts,
        "gt_file_count": len(gt_checks),
        "gt_files": gt_checks,
        "all_gt_ctime_after_lock": gt_after,
        "provenance_mtime_after_lock": prov_after,
        "batch_integrity_passed": pred_ok and inp_ok and gt_after and prov_after,
    }


def score_vector(probs, one_hot, eps=EPS_DEFAULT):
    if abs(sum(probs) - 1.0) >= 1e-6:
        raise ValueError(f"Row does not sum to 1.0: {probs}")
    if len(probs) != len(one_hot) or sum(one_hot) != 1:
        raise ValueError(f"Invalid one_hot: {one_hot}")
    bs_sum = sum((p - y) ** 2 for p, y in zip(probs, one_hot))
    bs_half = 0.5 * bs_sum
    bs_divk = bs_sum / len(probs)
    p_actual = sum(p * y for p, y in zip(probs, one_hot))
    nll = -math.log(max(p_actual, eps))
    zero_viol = int(min(probs) < eps or max(probs) > 1.0 - eps)
    actual_idx = one_hot.index(1)
    max_p = max(probs)
    tied = [i for i, p in enumerate(probs) if abs(p - max_p) < 1e-9]
    top1 = 1 if (len(tied) == 1 and tied[0] == actual_idx) else 0
    return {
        "probs": probs,
        "actual": one_hot,
        "p_actual": round(p_actual, 4),
        "brier_sum_0_to_2": round(bs_sum, 4),
        "brier_half_0_to_1": round(bs_half, 4),
        "brier_divK_0_to_1": round(bs_divk, 4),
        "nll_1pct_floor": round(nll, 4),
        "cromwell_violation": zero_viol,
        "top1_hit": top1,
    }


def verify_source_numbers():
    """Verify hardcoded probability vectors match the exact locked markdown text."""
    checks = {
        "case_G_base_blind_prediction.md": ["54%", "42%", "78%", "68%", "28%", "69%", "75%", "91%", "64%", "29%", "24%", "76%", "72%", "83%", "88%"],
        "case_G_profile_blind_prediction.md": ["72%", "24%", "26%", "68%", "79%", "17%", "78%", "14%", "8%", "92%", "95%", "5%"],
        "case_H_base_blind_prediction.md": ["82%", "16%", "74%", "24%", "58%", "30%", "88%", "96%", "90%", "84%", "73%", "21%", "94%", "98%"],
        "case_H_profile_blind_prediction.md": ["92%", "6%", "76%", "21%", "68%", "26%", "94%", "97%"],
        "case_I_base_blind_prediction.md": ["24%", "61%", "53%", "40%", "62%", "32%", "59%", "73%", "79%", "89%", "28%", "58%", "46%", "72%", "41%", "52%", "77%", "84%"],
        "case_I_profile_blind_prediction.md": ["60%", "31%", "52%", "32%", "16%", "81%", "87%", "11%", "44%", "51%", "56%"],
    }
    for fn, toks in checks.items():
        with open(os.path.join(SIM_DIR, fn), "r", encoding="utf-8") as f:
            txt = f.read()
        missing = [t for t in toks if t not in txt]
        if missing:
            raise AssertionError(f"Source text verification failed for {fn}: missing {missing}")
    print("Source markdown cross-check PASSED for all 6 locked files.")


WHOLE_3WAY = [
    {
        "case_id": "case_G",
        "title": "ת\"פ ז-700 (6230-11-19): קטטה ותקיפה קבוצתית (יואב עטר)",
        "classes": ["הרשעה חלקית", "הרשעה מלאה", "זיכוי מלא"],
        "actual": [1, 0, 0],  # 3 defendants convicted of 380+382(א); Def 3 acquitted מחמת הספק of איומים ס' 192
        "actual_label": "הרשעה חלקית בחלק מהעבירות (שלושתם הורשעו בס' 380+382(א); נאשם 3 זוכה מחמת הספק מאיומים ס' 192)",
        "B":  [0.69, 0.06, 0.25],
        "A1": [0.72, 0.11, 0.17],
        "A2": [0.78, 0.14, 0.08],
    },
    {
        "case_id": "case_H",
        "title": "ת\"פ ח-800 (61962-06-20): מעבדת קנאביס ושכירות משנה (דרור קלייטמן)",
        "classes": ["הרשעה חלקית", "הרשעה מלאה", "זיכוי מלא"],
        "actual": [0, 1, 0],  # Full conviction across all drug, premises, conspiracy, and obstruction counts
        "actual_label": "הרשעה מלאה בכל סעיפי כתב האישום (ס' 6+29, ס' 9(א)+(ד), ס' 449 ו-ס' 244+29)",
        "B":  [0.30, 0.58, 0.12],
        "A1": [0.21, 0.73, 0.06],
        "A2": [0.26, 0.68, 0.06],
    },
    {
        "case_id": "case_I",
        "title": "ת\"א ט-900 (12259-02-18): שיבוב עמוד חשמל בכביש (עדי סומך)",
        "classes": ["דחייה מלאה", "קבלה חלקית", "קבלה מלאה"],
        "actual": [0, 1, 0],  # Accepted against Police only at 75% (25% CN = 86,294 NIS); Defs 1, 3, 4-5 dismissed
        "actual_label": "קבלה חלקית (75% אחריות למשטרה בלבד בניכוי 25% אשם תורם; דחיית נתיבי ישראל, חח\"י וקווים)",
        "B":  [0.11, 0.79, 0.10],
        "A1": [0.16, 0.77, 0.07],
        "A2": [0.44, 0.51, 0.05],
    },
]

WHOLE_BINARY = [
    {
        "case_id": "case_G",
        "actual": [1, 0],
        "actual_label": "הרשעה של לפחות נאשם אחד",
        "B":  [0.75, 0.25],
        "A1": [0.83, 0.17],
        "A2": [0.92, 0.08],
    },
    {
        "case_id": "case_H",
        "actual": [1, 0],
        "actual_label": "הרשעה כלשהי",
        "B":  [0.88, 0.12],
        "A1": [0.94, 0.06],
        "A2": [0.94, 0.06],
    },
    {
        "case_id": "case_I",
        "actual": [1, 0],
        "actual_label": "קבלה כלשהי",
        "B":  [0.89, 0.11],
        "A1": [0.84, 0.16],
        "A2": [0.56, 0.44],
    },
]

KETEV_CRIMINAL = [
    {
        "case_id": "case_G",
        "actual": [1, 0],
        "actual_label": "הותרת הרשעה בדין (לשלושת הנאשמים)",
        "B":  [0.91, 0.09],
        "A1": [0.88, 0.12],
        "A2": [0.95, 0.05],
    },
    {
        "case_id": "case_H",
        "actual": [1, 0],
        "actual_label": "הותרת הרשעה בדין",
        "B":  [0.96, 0.04],
        "A1": [0.98, 0.02],
        "A2": [0.97, 0.03],
    },
]

GRANULAR_10 = [
    {"id": "G_Defendant1", "case_id": "case_G", "actual": [1, 0, 0], "actual_label": "הרשעה (380+382(א))", "B": [0.54, 0.42, 0.04], "A1": [0.64, 0.29, 0.07], "A2": [0.72, 0.24, 0.04]},
    {"id": "G_Defendant2", "case_id": "case_G", "actual": [1, 0, 0], "actual_label": "הרשעה (380+382(א))", "B": [0.18, 0.78, 0.04], "A1": [0.24, 0.69, 0.07], "A2": [0.26, 0.68, 0.06]},
    {"id": "G_Defendant3", "case_id": "case_G", "actual": [1, 0, 0], "actual_label": "הרשעה בעיקרי (380+382(א)); זיכוי מאיומים ס' 192", "B": [0.68, 0.28, 0.04], "A1": [0.76, 0.17, 0.07], "A2": [0.79, 0.17, 0.04]},
    {"id": "H_Drugs_Core", "case_id": "case_H", "actual": [1, 0, 0], "actual_label": "הרשעה מלאה (ס' 6+29, ס' 9)", "B": [0.82, 0.16, 0.02], "A1": [0.90, 0.09, 0.01], "A2": [0.92, 0.06, 0.02]},
    {"id": "H_Sublease_Control_And_Circumstantial", "case_id": "case_H", "actual": [1, 0, 0], "actual_label": "הרשעה מלאה (קשר ושיבוש, דחיית תיזת השכירות)", "B": [0.74, 0.24, 0.02], "A1": [0.84, 0.15, 0.01], "A2": [0.76, 0.21, 0.03]},
    {"id": "I_Def1_RoadAuthority", "case_id": "case_I", "actual": [1, 0, 0], "actual_label": "דחיית החיוב (0% אחריות)", "B": [0.24, 0.61, 0.15], "A1": [0.28, 0.58, 0.14], "A2": [0.60, 0.31, 0.09]},
    {"id": "I_Def2_Police", "case_id": "case_I", "actual": [0, 0, 1], "actual_label": "אחריות בלעדית (100% מן החבות הנפסקת / 75% בניכוי אשם תורם)", "B": [0.07, 0.53, 0.40], "A1": [0.04, 0.50, 0.46], "A2": [0.52, 0.32, 0.16]},
    {"id": "I_Def3_ElectricCorp", "case_id": "case_I", "actual": [1, 0, 0], "actual_label": "דחיית החיוב (0% אחריות)", "B": [0.62, 0.34, 0.04], "A1": [0.72, 0.25, 0.03], "A2": [0.81, 0.16, 0.03]},
    {"id": "I_Def4_5_PatrolContractor", "case_id": "case_I", "actual": [1, 0, 0], "actual_label": "דחיית החיוב (0% אחריות)", "B": [0.32, 0.59, 0.09], "A1": [0.41, 0.52, 0.07], "A2": [0.87, 0.11, 0.02]},
    {"id": "I_ContributoryNegligence", "case_id": "case_I", "actual": [0, 1, 0], "actual_label": "ניכוי אשם תורם חלקי (25%)", "B": [0.16, 0.73, 0.11], "A1": [0.12, 0.72, 0.16], "A2": [0.14, 0.52, 0.34]},
]


def evaluate_track(items, track):
    rows = []
    for it in items:
        sc = score_vector(it[track], it["actual"])
        sc["case_id"] = it["case_id"]
        if "id" in it:
            sc["id"] = it["id"]
        sc["actual_label"] = it["actual_label"]
        rows.append(sc)
    n = len(rows)
    return {
        "n": n,
        "top1_hits": sum(r["top1_hit"] for r in rows),
        "top1_accuracy": round(sum(r["top1_hit"] for r in rows) / n, 4),
        "mean_p_actual": round(sum(r["p_actual"] for r in rows) / n, 4),
        "mean_brier_sum_0_to_2": round(sum(r["brier_sum_0_to_2"] for r in rows) / n, 4),
        "mean_brier_half_0_to_1": round(sum(r["brier_half_0_to_1"] for r in rows) / n, 4),
        "mean_brier_divK_0_to_1": round(sum(r["brier_divK_0_to_1"] for r in rows) / n, 4),
        "mean_nll_1pct_floor": round(sum(r["nll_1pct_floor"] for r in rows) / n, 4),
        "cromwell_violations": sum(r["cromwell_violation"] for r in rows),
        "per_item": rows,
    }


def summarize_suite(items):
    res = {}
    for t in ("B", "A1", "A2"):
        res[t] = evaluate_track(items, t)
    # Pairwise A2 vs A1 deltas
    res["ab_delta_A2_minus_A1"] = {
        "delta_top1_hits": res["A2"]["top1_hits"] - res["A1"]["top1_hits"],
        "delta_top1_accuracy": round(res["A2"]["top1_accuracy"] - res["A1"]["top1_accuracy"], 4),
        "delta_mean_p_actual": round(res["A2"]["mean_p_actual"] - res["A1"]["mean_p_actual"], 4),
        "delta_brier_sum_0_to_2": round(res["A2"]["mean_brier_sum_0_to_2"] - res["A1"]["mean_brier_sum_0_to_2"], 4),
        "delta_brier_half_0_to_1": round(res["A2"]["mean_brier_half_0_to_1"] - res["A1"]["mean_brier_half_0_to_1"], 4),
        "delta_brier_divK_0_to_1": round(res["A2"]["mean_brier_divK_0_to_1"] - res["A1"]["mean_brier_divK_0_to_1"], 4),
        "delta_nll_1pct_floor": round(res["A2"]["mean_nll_1pct_floor"] - res["A1"]["mean_nll_1pct_floor"], 4),
    }
    res["delta_A2_minus_B"] = {
        "delta_brier_sum_0_to_2": round(res["A2"]["mean_brier_sum_0_to_2"] - res["B"]["mean_brier_sum_0_to_2"], 4),
        "delta_nll_1pct_floor": round(res["A2"]["mean_nll_1pct_floor"] - res["B"]["mean_nll_1pct_floor"], 4),
        "delta_mean_p_actual": round(res["A2"]["mean_p_actual"] - res["B"]["mean_p_actual"], 4),
    }
    return res


def main():
    verify_source_numbers()
    b1 = verify_lock_1_2(LOCK1_PATH, ("caseA", "caseB", "caseC", "case_A", "case_B", "case_C"))
    b2 = verify_lock_1_2(LOCK2_PATH, ("case_D", "case_E", "case_F"))
    b3 = verify_lock_3()
    all_ok = b1["batch_integrity_passed"] and b2["batch_integrity_passed"] and b3["batch_integrity_passed"]
    if not all_ok:
        raise RuntimeError(f"Integrity verification failed: B1={b1['batch_integrity_passed']}, B2={b2['batch_integrity_passed']}, B3={b3['batch_integrity_passed']}")

    # Sensitivity: case_G 5.2 coded as full conviction [0,1,0]
    whole_sens = [dict(x) for x in WHOLE_3WAY]
    whole_sens[0]["actual"] = [0, 1, 0]
    whole_sens[0]["actual_label"] = "רגישות: סיווג case_G כהרשעה מלאה בעבירה העיקרית (אף שזוכה מאיומים ס' 192)"

    # Per-case granular breakdown
    per_case_granular = {}
    for cid in ("case_G", "case_H", "case_I"):
        sub = [x for x in GRANULAR_10 if x["case_id"] == cid]
        per_case_granular[cid] = summarize_suite(sub)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "integrity": {
            "batch_1": b1,
            "batch_2": b2,
            "batch_3_pilot": b3,
            "all_integrity_passed": all_ok,
        },
        "whole_case_3way": summarize_suite(WHOLE_3WAY),
        "whole_case_3way_sensitivity_caseG_full": summarize_suite(whole_sens),
        "whole_case_binary": summarize_suite(WHOLE_BINARY),
        "ketev_criminal_retention": summarize_suite(KETEV_CRIMINAL),
        "granular_sub_items": summarize_suite(GRANULAR_10),
        "granular_by_case": per_case_granular,
        "operational_5_4_comparison": {
            "case_G": {
                "actual": "90 ימי מאסר בעבודות שירות (3 חודשים), 10+5 תנאי, 5,000 ש\"ח קנס + 5,000 ש\"ח פיצוי לכל נאשם; הותרת הרשעה",
                "Track_B": "D1: 0 ע\"ש (120 של\"צ) + D3: 3 ע\"ש (או 150 של\"צ), 1,000-1,500 קנס, 1,000-2,500 פיצוי",
                "Track_A1": "D1: 0 ע\"ש (100 של\"צ), D3: 0 ע\"ש (140 של\"צ), 1,000-1,200 קנס, 1,000-2,000 פיצוי",
                "Track_A2": "D1: 3 חודשי ע\"ש, D3: 4 חודשי ע\"ש, 1,500-2,000 קנס, 2,500-4,000 פיצוי",
            },
            "case_H": {
                "actual": "9 חודשי עבודות שירות (מתחם 8-18), 6+3 תנאי, 8,000 ש\"ח קנס, 3 חודשי פסילה, השמדת סם וחילוט ציוד",
                "Track_B": "14 חודשי מאסר בפועל, 8 תנאי, 12,000 ש\"ח קנס, חילוט ציוד + 5,000 ש\"ח",
                "Track_A1": "16 חודשי מאסר בפועל, 10 תנאי, 15,000 ש\"ח קנס, חילוט ציוד + 5,000 ש\"ח",
                "Track_A2": "9 חודשי עבודות שירות, 8 תנאי, 8,000 ש\"ח קנס, חילוט ציוד + 0 ש\"ח כספי (+ אזכור פסילה ע\"ת)",
            },
            "case_I": {
                "actual": "משטרה 100% מן החבות (75% בניכוי 25% אשם תורם = 86,294 ש\"ח), דחיית נתבעות 1, 3, 4-5; שכ\"ט 25,000 לתובעת + 10,000 מן התובעת לכל נתבעת שנדחתה + 5,000 מצד ג'",
                "Track_B": "משטרה 45-55%, נתבעת 1 25-35%, קבלן 15-25%; חח\"י 0%; אשם תורם 25%",
                "Track_A1": "משטרה 55-65%, נתבעת 1 25-45% (או 10-15% קבלן); חח\"י 0%; אשם תורם 25-35%",
                "Track_A2": "בקבלה חלקית: משטרה (60%) + נתבעת 1 (40%); דחיית קבלן 4-5 (87%) וחח\"י (81%); אשם תורם 30%; שכ\"ט 15-20% לתובעת + 12-22 אלף ש\"ח מן התובעת לכל נתבעת שנדחתה",
            },
        },
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\nALL INTEGRITY PASSED: {all_ok} (B1+B2+B3)\n")
    for sec in ("whole_case_3way", "whole_case_3way_sensitivity_caseG_full", "whole_case_binary", "ketev_criminal_retention", "granular_sub_items"):
        print(f"=== {sec} (N={report[sec]['B']['n']}) ===")
        for t in ("B", "A1", "A2"):
            m = report[sec][t]
            print(
                f"  Track {t:2s}: Top-1={m['top1_hits']}/{m['n']} ({m['top1_accuracy']*100:.1f}%) | "
                f"mean p(actual)={m['mean_p_actual']:.4f} | Brier(0-2)={m['mean_brier_sum_0_to_2']:.4f} | "
                f"Brier/K(0-1)={m['mean_brier_divK_0_to_1']:.4f} | NLL={m['mean_nll_1pct_floor']:.4f}"
            )
        d = report[sec]["ab_delta_A2_minus_A1"]
        print(
            f"  >> Delta (A2 - A1): Top1={d['delta_top1_hits']:+d} | "
            f"p(actual)={d['delta_mean_p_actual']:+.4f} | "
            f"Brier(0-2)={d['delta_brier_sum_0_to_2']:+.4f} | NLL={d['delta_nll_1pct_floor']:+.4f}"
        )

    print("\n=== GRANULAR BREAKDOWN BY CASE (Delta Brier 0-2: negative = A2 BETTER!) ===")
    for cid in ("case_G", "case_H", "case_I"):
        g = report["granular_by_case"][cid]
        d = g["ab_delta_A2_minus_A1"]
        print(
            f"  {cid} (N={g['A1']['n']}): "
            f"B Top1={g['B']['top1_hits']} Brier={g['B']['mean_brier_sum_0_to_2']:.4f} | "
            f"A1 Top1={g['A1']['top1_hits']} Brier={g['A1']['mean_brier_sum_0_to_2']:.4f} | "
            f"A2 Top1={g['A2']['top1_hits']} Brier={g['A2']['mean_brier_sum_0_to_2']:.4f} | "
            f"Delta(A2-A1) Top1={d['delta_top1_hits']:+d} Brier={d['delta_brier_sum_0_to_2']:+.4f}"
        )


if __name__ == "__main__":
    main()
