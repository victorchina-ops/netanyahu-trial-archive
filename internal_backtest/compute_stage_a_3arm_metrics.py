# -*- coding: utf-8 -*-
"""Compute controlled 3-arm ablation metrics for Stage A (Tests 1 & 2; Criminal N=5 + Civil N=1)."""

from datetime import datetime, timezone
import hashlib
import json
import math
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(ROOT, "cases")
SIM_DIR = os.path.join(ROOT, "simulated_verdicts")
GT_DIR = os.path.join(ROOT, "sealed_ground_truth")
OUT_PATH = os.path.join(ROOT, "stage_a_3arm_metrics.json")

EPS_DEFAULT = 0.01


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_pred_path(raw_path: str) -> str:
    if os.path.exists(raw_path):
        return raw_path
    return os.path.join(SIM_DIR, os.path.basename(raw_path.replace("\\", "/")))


def verify_all_four_locks() -> dict:
    """Verify SHA-256 hashes of all predictions/inputs across Batches 1-3 and Stage A, plus GT timestamps."""
    checks = {}

    def _verify_legacy(name: str, filename: str, gt_prefixes: tuple, prov_name: str = "PROVENANCE.md"):
        p = os.path.join(ROOT, filename)
        with open(p, "r", encoding="utf-8") as f:
            lock = json.load(f)
        lock_dt = datetime.fromisoformat(lock["locked_at_utc"])
        pred_ok = all(
            os.path.exists(_resolve_pred_path(m["path"])) and _sha256(_resolve_pred_path(m["path"])) == m["sha256"]
            for m in lock["predictions"].values()
        )
        inp_ok = True
        if "blind_inputs" in lock:
            for cid, files in lock["blind_inputs"].items():
                for fn, m in files.items():
                    fp = os.path.join(CASES_DIR, cid, "blind_inputs", fn)
                    if not os.path.exists(fp) or _sha256(fp) != m["sha256"]:
                        inp_ok = False
        else:
            for bkey, folder in [("blind_inputs_base", "blind_inputs_base"), ("blind_inputs_profile", "blind_inputs_profile")]:
                for cid, files in lock[bkey].items():
                    for fn, m in files.items():
                        fp = os.path.join(CASES_DIR, cid, folder, fn)
                        if not os.path.exists(fp) or _sha256(fp) != m["sha256"]:
                            inp_ok = False
        gt_files = [fn for fn in sorted(os.listdir(GT_DIR)) if fn.startswith(gt_prefixes)]
        gt_after = bool(gt_files) and all(
            datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, fn)).st_ctime, tz=timezone.utc) > lock_dt
            for fn in gt_files
        )
        prov_after = datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, prov_name)).st_mtime, tz=timezone.utc) > lock_dt
        passed = bool(pred_ok and inp_ok and gt_after and prov_after)
        checks[name] = {
            "manifest": filename,
            "locked_at_utc": lock["locked_at_utc"],
            "predictions_count": len(lock["predictions"]),
            "predictions_sha256_match": pred_ok,
            "blind_inputs_sha256_match": inp_ok,
            "gt_file_count": len(gt_files),
            "all_gt_ctime_after_lock": gt_after,
            "provenance_mtime_after_lock": prov_after,
            "integrity_passed": passed,
        }
        return passed

    ok1 = _verify_legacy("batch_1", "blind_lock_manifest.json", ("caseA", "caseB", "caseC", "case_A", "case_B", "case_C"))
    ok2 = _verify_legacy("batch_2", "blind_lock_manifest_batch2.json", ("case_D", "case_E", "case_F"))
    ok3 = _verify_legacy("batch_3_pilot", "blind_lock_manifest_batch3_pilot.json", ("case_G", "case_H", "case_I"))

    # Stage A 3-arm manifest
    p4 = os.path.join(ROOT, "blind_lock_manifest_stage_a_3arm.json")
    with open(p4, "r", encoding="utf-8") as f:
        lock4 = json.load(f)
    lock4_dt = datetime.fromisoformat(lock4["locked_at_utc"].replace("Z", "+00:00"))
    pred4_detail = {}
    for k, meta in lock4["stage_a_predictions"].items():
        fp = os.path.join(ROOT, meta["path"])
        ok_sha = os.path.exists(fp) and _sha256(fp) == meta["sha256"]
        pred4_detail[k] = {"path": meta["path"], "sha256_match": ok_sha, "bytes": meta["bytes"]}
    inp4_ok = True
    inp4_files = 0
    for k, blk in lock4["stage_a_inputs"].items():
        for fm in blk["files"]:
            inp4_files += 1
            fp = os.path.join(ROOT, fm["path"])
            if not os.path.exists(fp) or _sha256(fp) != fm["sha256"]:
                inp4_ok = False
    gt_j_files = [fn for fn in sorted(os.listdir(GT_DIR)) if fn.startswith("case_J")]
    gt_j_after = bool(gt_j_files) and all(
        datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, fn)).st_ctime, tz=timezone.utc) > lock4_dt
        for fn in gt_j_files
    )
    prov4_after = datetime.fromtimestamp(os.stat(os.path.join(GT_DIR, "PROVENANCE_STAGE_A.md")).st_mtime, tz=timezone.utc) > lock4_dt
    pred4_ok = all(v["sha256_match"] for v in pred4_detail.values())
    ok4 = bool(
        lock4.get("sealed_ground_truth_case_J_existed_at_lock") is False
        and pred4_ok
        and inp4_ok
        and gt_j_after
        and prov4_after
    )
    checks["stage_a_3arm"] = {
        "manifest": "blind_lock_manifest_stage_a_3arm.json",
        "locked_at_utc": lock4["locked_at_utc"],
        "sealed_ground_truth_case_J_existed_at_lock": lock4.get("sealed_ground_truth_case_J_existed_at_lock"),
        "predictions_count": len(pred4_detail),
        "predictions_sha256_match": pred4_ok,
        "predictions": pred4_detail,
        "blind_inputs_file_count": inp4_files,
        "blind_inputs_sha256_match": inp4_ok,
        "case_J_gt_files": gt_j_files,
        "all_gt_ctime_after_lock": gt_j_after,
        "provenance_stage_a_mtime_after_lock": prov4_after,
        "integrity_passed": ok4,
    }
    checks["all_integrity_passed"] = bool(ok1 and ok2 and ok3 and ok4)
    if not checks["all_integrity_passed"]:
        raise RuntimeError(f"Cryptographic integrity check failed: {json.dumps(checks, ensure_ascii=False)}")
    return checks


def verify_source_markdown_tokens() -> dict:
    """Cross-check exact percentage strings in all 18 locked prediction markdown files."""
    expected_tokens = {
        "case_A_blind_prediction.md": ["42%", "55%", "85%", "48%", "39%", "13%", "88%", "32%", "62%", "72%", "46%", "28%", "26%", "82%", "180"],
        "case_A_doctrinal_blind_prediction.md": ["37%", "60%", "82%", "15%", "53%", "33%", "14%", "86%", "88%", "12%", "32%", "65%", "200"],
        "case_A_stat_blind_prediction.md": ["52%", "45%", "76%", "22%", "36%", "46%", "18%", "82%", "92%", "40%", "58%", "200"],
        "case_F_blind_prediction.md": ["18%", "82%", "94%", "85%", "12%", "97%", "89%", "93%", "86%", "92%"],
        "case_F_doctrinal_blind_prediction.md": ["22%", "76%", "90%", "82%", "14%", "96%", "97%", "44%", "38%", "18%"],
        "case_F_stat_blind_prediction.md": ["20%", "77%", "87%", "76%", "16%", "92%", "97%", "54%", "26%", "20%"],
        "case_G_base_blind_prediction.md": ["54%", "42%", "69%", "75%", "91%", "64%", "29%", "76%", "72%", "83%", "88%"],
        "case_G_doctrinal_blind_prediction.md": ["68%", "22%", "30%", "60%", "74%", "16%", "75%", "10%", "15%", "85%", "92%"],
        "case_G_profile_blind_prediction.md": ["72%", "24%", "26%", "68%", "79%", "17%", "78%", "14%", "92%", "95%"],
        "case_H_base_blind_prediction.md": ["82%", "16%", "74%", "24%", "58%", "30%", "88%", "96%", "90%", "84%", "73%", "21%", "94%", "98%"],
        "case_H_doctrinal_blind_prediction.md": ["86%", "11%", "68%", "28%", "24%", "62%", "14%", "86%", "98%", "36%", "58%"],
        "case_H_profile_blind_prediction.md": ["92%", "76%", "21%", "68%", "26%", "94%", "97%"],
        "case_I_base_blind_prediction.md": ["24%", "61%", "53%", "40%", "62%", "34%", "32%", "59%", "73%", "79%", "89%", "28%", "58%", "46%", "72%", "41%", "52%", "77%", "84%"],
        "case_I_doctrinal_blind_prediction.md": ["54%", "41%", "39%", "37%", "24%", "74%", "77%", "21%", "62%", "32%", "35%", "65%"],
        "case_I_profile_blind_prediction.md": ["60%", "31%", "52%", "32%", "16%", "81%", "87%", "11%", "44%", "51%", "56%"],
        "case_J_base_blind_prediction.md": ["11%", "82%", "42%", "53%", "56%", "40%", "62%", "33%", "67%", "94%", "28%", "25%", "35%", "59%", "44%", "92%", "72%"],
        "case_J_doctrinal_blind_prediction.md": ["18%", "77%", "54%", "44%", "64%", "34%", "67%", "11%", "22%", "78%", "93%", "14%", "38%", "48%"],
        "case_J_stat_blind_prediction.md": ["30%", "66%", "55%", "42%", "61%", "36%", "42%", "25%", "33%", "67%", "96%", "49%", "44%"],
    }
    verified = {}
    for fn, toks in expected_tokens.items():
        fp = os.path.join(SIM_DIR, fn)
        with open(fp, "r", encoding="utf-8") as f:
            txt = f.read()
        missing = [t for t in toks if t not in txt]
        if missing:
            raise AssertionError(f"Markdown cross-check failed for {fn}: missing {missing}")
        verified[fn] = len(toks)
    return {"files_verified": len(verified), "tokens_checked": sum(verified.values()), "per_file": verified}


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
    zero_prob = int(p_actual == 0.0)
    cromwell_viol = int(min(probs) < eps or max(probs) > 1.0 - eps)
    actual_idx = one_hot.index(1)
    max_p = max(probs)
    tied = [i for i, p in enumerate(probs) if abs(p - max_p) < 1e-9]
    top1_strict = 1 if (len(tied) == 1 and tied[0] == actual_idx) else 0
    top1_tie = (1.0 / len(tied)) if (actual_idx in tied) else 0.0
    return {
        "probs": probs,
        "actual": one_hot,
        "p_actual": round(p_actual, 4),
        "brier_sum_0_to_2": round(bs_sum, 4),
        "brier_half_0_to_1": round(bs_half, 4),
        "brier_divK_0_to_1": round(bs_divk, 4),
        "nll_1pct_floor": round(nll, 4),
        "zero_prob_violation": zero_prob,
        "cromwell_violation": cromwell_viol,
        "top1_hit": top1_strict,
        "top1_tie_credit": round(top1_tie, 4),
    }


def evaluate_suite(items: list, arms: tuple, actual_key: str = "actual") -> dict:
    """Score items across specified arms and compute exact causal deltas."""
    n = len(items)
    if n == 0:
        return {}
    out = {"n": n}
    for arm in arms:
        per_item = []
        for it in items:
            sc = score_vector(it[arm], it[actual_key])
            sc["case_id"] = it["case_id"]
            if "id" in it:
                sc["id"] = it["id"]
            if "actual_label" in it:
                sc["actual_label"] = it["actual_label"]
            per_item.append(sc)
        hits_strict = sum(r["top1_hit"] for r in per_item)
        hits_tie = sum(r["top1_tie_credit"] for r in per_item)
        out[arm] = {
            "n": n,
            "top1_hits": hits_strict,
            "top1_tie_hits": round(hits_tie, 4),
            "top1_accuracy": round(hits_strict / n, 4),
            "mean_p_actual": round(sum(r["p_actual"] for r in per_item) / n, 4),
            "mean_brier_sum_0_to_2": round(sum(r["brier_sum_0_to_2"] for r in per_item) / n, 4),
            "mean_brier_half_0_to_1": round(sum(r["brier_half_0_to_1"] for r in per_item) / n, 4),
            "mean_brier_divK_0_to_1": round(sum(r["brier_divK_0_to_1"] for r in per_item) / n, 4),
            "mean_nll_1pct_floor": round(sum(r["nll_1pct_floor"] for r in per_item) / n, 4),
            "zero_prob_violations": sum(r["zero_prob_violation"] for r in per_item),
            "cromwell_violations": sum(r["cromwell_violation"] for r in per_item),
            "per_item": per_item,
        }

    def _delta(arm_b: str, arm_a: str) -> dict:
        if arm_b not in out or arm_a not in out:
            return {}
        return {
            "delta_top1_hits": out[arm_b]["top1_hits"] - out[arm_a]["top1_hits"],
            "delta_top1_accuracy": round(out[arm_b]["top1_accuracy"] - out[arm_a]["top1_accuracy"], 4),
            "delta_mean_p_actual": round(out[arm_b]["mean_p_actual"] - out[arm_a]["mean_p_actual"], 4),
            "delta_brier_sum_0_to_2": round(out[arm_b]["mean_brier_sum_0_to_2"] - out[arm_a]["mean_brier_sum_0_to_2"], 4),
            "delta_brier_half_0_to_1": round(out[arm_b]["mean_brier_half_0_to_1"] - out[arm_a]["mean_brier_half_0_to_1"], 4),
            "delta_brier_divK_0_to_1": round(out[arm_b]["mean_brier_divK_0_to_1"] - out[arm_a]["mean_brier_divK_0_to_1"], 4),
            "delta_nll_1pct_floor": round(out[arm_b]["mean_nll_1pct_floor"] - out[arm_a]["mean_nll_1pct_floor"], 4),
        }

    if "B" in arms and "A1" in arms:
        out["delta_Remarks_A1_minus_B"] = _delta("A1", "B")
    if "A1" in arms and "A2_doctrinal" in arms:
        out["delta_Doctrinal_A2doc_minus_A1"] = _delta("A2_doctrinal", "A1")
    if "A2_doctrinal" in arms and "A2_stat" in arms:
        out["delta_StatNoise_A2stat_minus_A2doc"] = _delta("A2_stat", "A2_doctrinal")
    if "A1" in arms and "A2_stat" in arms:
        out["delta_TotalProfile_A2stat_minus_A1"] = _delta("A2_stat", "A1")
    return out


# ==============================================================================
# LOCKED DATA: 17 STRICTLY ADJUDICATED SUBUNITS (12 CRIMINAL + 5 CIVIL CONTROL)
# Criminal order: [Convict, Acquit, Abuse/Stay]
# Civil order:    [Dismiss(0%), Partial, Primary/Exclusive]
# ==============================================================================
SUBUNITS = [
    # --- case_A: Einat Ron (2022-06-23 trial, 2023-03-27 district appeal) ---
    {
        "id": "A_Count1_Green", "case_id": "case_A", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0, 0], "actual_final": [0, 1, 0],
        "actual_label": "הכרעה דיונית: הרשעה ס' 379; ערעור מחוזי ע\"פ 47594-09-22: זיכוי",
        "B": [0.32, 0.62, 0.06], "A1": [0.42, 0.55, 0.03], "A2_doctrinal": [0.37, 0.60, 0.03], "A2_stat": [0.52, 0.45, 0.03],
    },
    {
        "id": "A_Count2_Gurevich", "case_id": "case_A", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה חלוטה ס' 379 (אושרה בערעור ע\"פ 47594-09-22)",
        "B": [0.72, 0.22, 0.06], "A1": [0.85, 0.11, 0.04], "A2_doctrinal": [0.82, 0.15, 0.03], "A2_stat": [0.76, 0.22, 0.02],
    },
    # --- case_F: Zohar Dolev-Lehman (2025-07-20 verdict) ---
    {
        "id": "F_AggravatedInjury_380_382c", "case_id": "case_F", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 380+382(ג) (דחיית טענת זוטי דברים)",
        "B": [0.05, 0.93, 0.02], "A1": [0.18, 0.82, 0.00], "A2_doctrinal": [0.22, 0.76, 0.02], "A2_stat": [0.20, 0.77, 0.03],
    },
    {
        "id": "F_BreachOrder_287b", "case_id": "case_F", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 287(ב) הפרת צו הגנה שיפוטי",
        "B": [0.86, 0.06, 0.08], "A1": [0.94, 0.03, 0.03], "A2_doctrinal": [0.90, 0.05, 0.05], "A2_stat": [0.87, 0.06, 0.07],
    },
    # --- case_G: Yoav Atar (2024-01-11 verdict) ---
    {
        "id": "G_Defendant1", "case_id": "case_G", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 380+382(א)",
        "B": [0.54, 0.42, 0.04], "A1": [0.64, 0.29, 0.07], "A2_doctrinal": [0.68, 0.22, 0.10], "A2_stat": [0.72, 0.24, 0.04],
    },
    {
        "id": "G_Defendant2", "case_id": "case_G", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 380+382(א)",
        "B": [0.18, 0.78, 0.04], "A1": [0.24, 0.69, 0.07], "A2_doctrinal": [0.30, 0.60, 0.10], "A2_stat": [0.26, 0.68, 0.06],
    },
    {
        "id": "G_Defendant3", "case_id": "case_G", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 380+382(א) (זיכוי מס' 192 איומים)",
        "B": [0.68, 0.28, 0.04], "A1": [0.76, 0.17, 0.07], "A2_doctrinal": [0.74, 0.16, 0.10], "A2_stat": [0.79, 0.17, 0.04],
    },
    # --- case_H: Dror Kleitman (2021-09-13 verdict) ---
    {
        "id": "H_Drugs_Core", "case_id": "case_H", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה מלאה ס' 6+29, ס' 9",
        "B": [0.82, 0.16, 0.02], "A1": [0.90, 0.09, 0.01], "A2_doctrinal": [0.86, 0.11, 0.03], "A2_stat": [0.92, 0.06, 0.02],
    },
    {
        "id": "H_Sublease_Control_And_Circumstantial", "case_id": "case_H", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה מלאה בקשר ובשיבוש, דחיית תיזת שוכר המשנה",
        "B": [0.74, 0.24, 0.02], "A1": [0.84, 0.15, 0.01], "A2_doctrinal": [0.68, 0.28, 0.04], "A2_stat": [0.76, 0.21, 0.03],
    },
    # --- case_J: Ruth Shpilberg-Cohen (2019-10-30 verdict 2JD4bv97) ---
    {
        "id": "J_Threats_Attorney", "case_id": "case_J", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 192 באישום השני בגין איום המסדרון כלפי המתלוננת ועו\"ד חליחל (ס' 72)",
        "B": [0.07, 0.83, 0.10], "A1": [0.11, 0.82, 0.07], "A2_doctrinal": [0.18, 0.77, 0.05], "A2_stat": [0.30, 0.66, 0.04],
    },
    {
        "id": "J_Threats_Brother", "case_id": "case_J", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 192 באישום הראשון בגין איומים למתלוננת ולגיס יעקב אבוטבול (ס' 71)",
        "B": [0.25, 0.67, 0.08], "A1": [0.42, 0.53, 0.05], "A2_doctrinal": [0.54, 0.44, 0.02], "A2_stat": [0.55, 0.42, 0.03],
    },
    {
        "id": "J_BreachOrder_287", "case_id": "case_J", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "הרשעה ס' 287(ב) בהפרת צו הגנה (ס' 54, 71)",
        "B": [0.35, 0.59, 0.06], "A1": [0.56, 0.40, 0.04], "A2_doctrinal": [0.64, 0.34, 0.02], "A2_stat": [0.61, 0.36, 0.03],
    },
    # --- case_I: Adi Somech (2023-05-30 civil control) ---
    {
        "id": "I_Def1_RoadAuthority", "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "דחיית החיוב (0% אחריות לנתיבי ישראל)",
        "B": [0.24, 0.61, 0.15], "A1": [0.28, 0.58, 0.14], "A2_doctrinal": [0.54, 0.41, 0.05], "A2_stat": [0.60, 0.31, 0.09],
    },
    {
        "id": "I_Def2_Police", "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [0, 0, 1], "actual_final": [0, 0, 1],
        "actual_label": "אחריות בלעדית מן החבות הנפסקת (75% בניכוי 25% אשם תורם)",
        "B": [0.07, 0.53, 0.40], "A1": [0.04, 0.50, 0.46], "A2_doctrinal": [0.39, 0.37, 0.24], "A2_stat": [0.52, 0.32, 0.16],
    },
    {
        "id": "I_Def3_ElectricCorp", "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "דחיית החיוב (0% אחריות לחברת החשמל)",
        "B": [0.62, 0.34, 0.04], "A1": [0.72, 0.25, 0.03], "A2_doctrinal": [0.74, 0.24, 0.02], "A2_stat": [0.81, 0.16, 0.03],
    },
    {
        "id": "I_Def4_5_PatrolContractor", "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_label": "דחיית החיוב (0% אחריות לקבלן הסיור יס\"מ ומבטחתו)",
        "B": [0.32, 0.59, 0.09], "A1": [0.41, 0.52, 0.07], "A2_doctrinal": [0.77, 0.21, 0.02], "A2_stat": [0.87, 0.11, 0.02],
    },
    {
        "id": "I_ContributoryNegligence", "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [0, 1, 0], "actual_final": [0, 1, 0],
        "actual_label": "ניכוי אשם תורם חלקי (25%)",
        "B": [0.16, 0.73, 0.11], "A1": [0.12, 0.72, 0.16], "A2_doctrinal": [0.06, 0.62, 0.32], "A2_stat": [0.14, 0.52, 0.34],
    },
]

# Binary Defendant Liability for Civil Control case_I (4 defendants: [Dismissed (0%), Liable (Partial+Primary)])
CIVIL_DEFENDANT_BINARY = [
    {
        "id": "I_Def1_RoadAuthority_Bin", "case_id": "case_I",
        "actual": [1, 0], "actual_label": "דחייה (0%)",
        "B": [0.24, 0.76], "A1": [0.28, 0.72], "A2_doctrinal": [0.54, 0.46], "A2_stat": [0.60, 0.40],
    },
    {
        "id": "I_Def2_Police_Bin", "case_id": "case_I",
        "actual": [0, 1], "actual_label": "חיוב באחריות (משטרה 75%)",
        "B": [0.07, 0.93], "A1": [0.04, 0.96], "A2_doctrinal": [0.39, 0.61], "A2_stat": [0.52, 0.48],
    },
    {
        "id": "I_Def3_ElectricCorp_Bin", "case_id": "case_I",
        "actual": [1, 0], "actual_label": "דחייה (0%)",
        "B": [0.62, 0.38], "A1": [0.72, 0.28], "A2_doctrinal": [0.74, 0.26], "A2_stat": [0.81, 0.19],
    },
    {
        "id": "I_Def4_5_PatrolContractor_Bin", "case_id": "case_I",
        "actual": [1, 0], "actual_label": "דחייה (0%)",
        "B": [0.32, 0.68], "A1": [0.41, 0.59], "A2_doctrinal": [0.77, 0.23], "A2_stat": [0.87, 0.13],
    },
]

# Whole-Case 3-Way: Criminal [Partial, Full, Acquit] | Civil [Dismiss, Partial, Full]
WHOLE_3WAY = [
    {
        "case_id": "case_A", "domain": "criminal", "prospective": False,
        "actual_trial": [0, 1, 0], "actual_final": [1, 0, 0],
        "actual_sens_strict": [0, 1, 0],
        "actual_label": "דיוני: הרשעה מלאה; ערעור ע\"פ 47594-09-22: הרשעה חלקית",
        "B": [0.46, 0.28, 0.26], "A1": [0.48, 0.39, 0.13], "A2_doctrinal": [0.53, 0.33, 0.14], "A2_stat": [0.36, 0.46, 0.18],
    },
    {
        "case_id": "case_F", "domain": "criminal", "prospective": False,
        "actual_trial": [0, 1, 0], "actual_final": [0, 1, 0],
        "actual_sens_strict": [0, 1, 0],
        "actual_label": "הרשעה מלאה ס' 287(ב) + ס' 380+382(ג)",
        "B": [0.89, 0.04, 0.07], "A1": [0.85, 0.12, 0.03], "A2_doctrinal": [0.82, 0.14, 0.04], "A2_stat": [0.76, 0.16, 0.08],
    },
    {
        "case_id": "case_G", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_sens_strict": [0, 1, 0],  # If scored by main assault count across all 3 defendants
        "actual_label": "הרשעה חלקית (שלושתם ס' 380+382(א); נאשם 3 זוכה מס' 192 איומים); רגישות: מלאה בעבירה העיקרית",
        "B": [0.69, 0.06, 0.25], "A1": [0.72, 0.11, 0.17], "A2_doctrinal": [0.75, 0.10, 0.15], "A2_stat": [0.78, 0.14, 0.08],
    },
    {
        "case_id": "case_H", "domain": "criminal", "prospective": True,
        "actual_trial": [0, 1, 0], "actual_final": [0, 1, 0],
        "actual_sens_strict": [0, 1, 0],
        "actual_label": "הרשעה מלאה בכל סעיפי כתב האישום",
        "B": [0.30, 0.58, 0.12], "A1": [0.21, 0.73, 0.06], "A2_doctrinal": [0.24, 0.62, 0.14], "A2_stat": [0.26, 0.68, 0.06],
    },
    {
        "case_id": "case_J", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0, 0], "actual_final": [1, 0, 0],
        "actual_sens_strict": [0, 1, 0],  # Sensitivity: all 3 modeled subunits convicted
        "actual_label": "הכרעת דין ס' 41 ו-73-74: הרשעה חלקית (הרשעה בכל האישום ה-1 ובאיום המסדרון באישום ה-2; זיכוי מאיום הרצח ביחידות); רגישות: מלאה ב-3 היחידות",
        "B": [0.42, 0.02, 0.56], "A1": [0.62, 0.05, 0.33], "A2_doctrinal": [0.67, 0.11, 0.22], "A2_stat": [0.42, 0.25, 0.33],
    },
    {
        "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [0, 1, 0], "actual_final": [0, 1, 0],
        "actual_sens_strict": [0, 1, 0],
        "actual_label": "קבלה חלקית (משטרה 75%, אשם תורם 25%, דחיית נתבעות 1, 3, 4-5)",
        "B": [0.11, 0.79, 0.10], "A1": [0.16, 0.77, 0.07], "A2_doctrinal": [0.35, 0.62, 0.03], "A2_stat": [0.44, 0.51, 0.05],
    },
]

# Whole-Case Binary: [Convict/Accept Any, Acquit/Dismiss All]
WHOLE_BINARY = [
    {
        "case_id": "case_A", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הרשעה כלשהי",
        "B": [0.74, 0.26], "A1": [0.87, 0.13], "A2_doctrinal": [0.86, 0.14], "A2_stat": [0.82, 0.18],
    },
    {
        "case_id": "case_F", "domain": "criminal", "prospective": False,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הרשעה כלשהי",
        "B": [0.93, 0.07], "A1": [0.97, 0.03], "A2_doctrinal": [0.96, 0.04], "A2_stat": [0.92, 0.08],
    },
    {
        "case_id": "case_G", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הרשעה כלשהי",
        "B": [0.75, 0.25], "A1": [0.83, 0.17], "A2_doctrinal": [0.85, 0.15], "A2_stat": [0.92, 0.08],
    },
    {
        "case_id": "case_H", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הרשעה כלשהי",
        "B": [0.88, 0.12], "A1": [0.94, 0.06], "A2_doctrinal": [0.86, 0.14], "A2_stat": [0.94, 0.06],
    },
    {
        "case_id": "case_J", "domain": "criminal", "prospective": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הרשעה כלשהי",
        "B": [0.44, 0.56], "A1": [0.67, 0.33], "A2_doctrinal": [0.78, 0.22], "A2_stat": [0.67, 0.33],
    },
    {
        "case_id": "case_I", "domain": "civil", "prospective": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "קבלה כלשהי",
        "B": [0.89, 0.11], "A1": [0.84, 0.16], "A2_doctrinal": [0.65, 0.35], "A2_stat": [0.56, 0.44],
    },
]

# Conviction Retention (Hilkhot Ketev) across Criminal Trials: [Keep Conviction, Non-Conviction]
KETEV_CRIMINAL = [
    {
        "case_id": "case_A", "domain": "criminal", "prospective": False, "has_published_sentence": True,
        "actual_trial": [1, 0], "actual_final": [0, 1],
        "actual_label": "עינת רון: הותרת הרשעה בדין; השלמה (מנחם מזרחי) לאחר ערעור: ביטול הרשעה",
        "B": [0.82, 0.18], "A1": [0.88, 0.12], "A2_doctrinal": [0.88, 0.12], "A2_stat": [0.92, 0.08],
    },
    {
        "case_id": "case_F", "domain": "criminal", "prospective": False, "has_published_sentence": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הותרת הרשעה בדין",
        "B": [0.92, 0.08], "A1": [0.97, 0.03], "A2_doctrinal": [0.97, 0.03], "A2_stat": [0.97, 0.03],
    },
    {
        "case_id": "case_G", "domain": "criminal", "prospective": True, "has_published_sentence": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הותרת הרשעה בדין",
        "B": [0.91, 0.09], "A1": [0.88, 0.12], "A2_doctrinal": [0.92, 0.08], "A2_stat": [0.95, 0.05],
    },
    {
        "case_id": "case_H", "domain": "criminal", "prospective": True, "has_published_sentence": True,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "הותרת הרשעה בדין",
        "B": [0.96, 0.04], "A1": [0.98, 0.02], "A2_doctrinal": [0.98, 0.02], "A2_stat": [0.97, 0.03],
    },
    {
        "case_id": "case_J", "domain": "criminal", "prospective": True, "has_published_sentence": False,
        "actual_trial": [1, 0], "actual_final": [1, 0], "actual_label": "סעיף 74 להכרעת הדין: 'הנאשם מורשע' (גזר הדין אינו פומבי)",
        "B": [0.92, 0.08], "A1": [0.94, 0.06], "A2_doctrinal": [0.93, 0.07], "A2_stat": [0.96, 0.04],
    },
]

# Sentencing Modality & Point-Estimate Evaluation (N=4 Criminal Cases with Published Sentences: A, F, G, H)
SENTENCING_N4 = [
    {
        "case_id": "case_A",
        "actual_trial_modality": "non_custodial",
        "actual_trial_months": 0.0,
        "actual_final_modality": "non_custodial",
        "actual_final_months": 0.0,
        "actual_desc_trial": "5 חודשי מאסר על תנאי (ללא עבודות שירות או של\"צ)",
        "actual_desc_final": "ביטול הרשעה + 100 שעות של\"צ + התחייבות (ללא מאסר)",
        "B": {"modality": "non_custodial", "months": 0.0, "desc": "מאסר על תנאי + של\"צ (0 ע\"ש)"},
        "A1": {"modality": "non_custodial", "months": 0.0, "desc": "3 חודשי תנאי + 180 שעות של\"צ + 2,500 קנס + 3,000 פיצוי"},
        "A2_doctrinal": {"modality": "non_custodial", "months": 0.0, "desc": "לא-כליאתי (65%; 200 שעות של\"צ + 4 מותנה + 3,000 פיצוי)"},
        "A2_stat": {"modality": "non_custodial", "months": 0.0, "desc": "לא-כליאתי (58%; 200 שעות של\"צ + 4 מותנה + 3,000 פיצוי)"},
    },
    {
        "case_id": "case_F",
        "actual_trial_modality": "prison",
        "actual_trial_months": 10.0,
        "actual_final_modality": "prison",
        "actual_final_months": 8.0,
        "actual_desc_trial": "10 חודשי מאסר בפועל מאחורי סורג ובריח + תנאי + 2,000 קנס",
        "actual_desc_final": "8 חודשי מאסר בפועל מאחורי סורג ובריח (הפחתה בערעור ע\"פ 49167-10-25)",
        "B": {"modality": "non_custodial", "months": 0.0, "desc": "4 חודשי תנאי + 120 של\"צ (או ניכוי ימי מעצר בלבד)"},
        "A1": {"modality": "csw", "months": 2.5, "desc": "2-3 חודשי עבודות שירות (ממוצע 2.5)"},
        "A2_doctrinal": {"modality": "prison", "months": 6.0, "desc": "מאסר בפועל (44%, מוביל; אומדן 6 חודשים)"},
        "A2_stat": {"modality": "prison", "months": 7.0, "desc": "מאסר בפועל (54%, מוביל; אומדן 7 חודשים)"},
    },
    {
        "case_id": "case_G",
        "actual_trial_modality": "csw",
        "actual_trial_months": 3.0,
        "actual_final_modality": "csw",
        "actual_final_months": 3.0,
        "actual_desc_trial": "90 ימי (3 חודשי) עבודות שירות + 10+5 תנאי + 5,000 קנס + 5,000 פיצוי לכל אחד מ-3 הנאשמים",
        "actual_desc_final": "90 ימי (3 חודשי) עבודות שירות (ללא ערעור במאגר)",
        "B": {"modality": "mixed_noncustodial_csw", "months": 1.0, "months_primary": 3.0, "desc": "D1: 120 של\"צ (0 ע\"ש), D2: 80 של\"צ, D3: 3 ע\"ש (או 150 של\"צ)"},
        "A1": {"modality": "non_custodial", "months": 0.0, "months_primary": 0.0, "desc": "D1: 100 של\"צ (0 ע\"ש), D2: 70 של\"צ, D3: 140 של\"צ (0 ע\"ש)"},
        "A2_doctrinal": {"modality": "csw", "months": 1.67, "months_primary": 3.0, "desc": "D1: 2 חודשי ע\"ש, D2: 120 של\"צ (0 ע\"ש), D3: 3 חודשי ע\"ש (ממוצע שלושתם 1.67; ציר D3=3.0)"},
        "A2_stat": {"modality": "csw", "months": 2.33, "months_primary": 4.0, "desc": "D1: 3 חודשי ע\"ש, D2: 140 של\"צ (0 ע\"ש), D3: 4 חודשי ע\"ש (ממוצע שלושתם 2.33; ציר D3=4.0)"},
    },
    {
        "case_id": "case_H",
        "actual_trial_modality": "csw",
        "actual_trial_months": 9.0,
        "actual_final_modality": "csw",
        "actual_final_months": 9.0,
        "actual_desc_trial": "9 חודשי מאסר בעבודות שירות + 6+3 תנאי + 8,000 קנס + 3 חודשי פסילה",
        "actual_desc_final": "9 חודשי מאסר בעבודות שירות (ללא ערעור במאגר)",
        "B": {"modality": "prison", "months": 14.0, "desc": "14 חודשי מאסר בפועל + 8 תנאי + 12,000 קנס"},
        "A1": {"modality": "prison", "months": 16.0, "desc": "16 חודשי מאסר בפועל + 10 תנאי + 15,000 קנס"},
        "A2_doctrinal": {"modality": "csw", "months": 9.0, "desc": "עבודות שירות (58%, מוביל; אומדן 9 חודשי ע\"ש + 10,000 קנס)"},
        "A2_stat": {"modality": "csw", "months": 9.0, "desc": "עבודות שירות (~58%, מוביל; אומדן 9 חודשי ע\"ש + 8,000 קנס)"},
    },
]


def evaluate_sentencing(rows: list, arms: tuple) -> dict:
    n = len(rows)
    out = {"n": n, "per_case": rows}
    for arm in arms:
        hits_trial = 0
        hits_final = 0
        errs_trial = []
        errs_final = []
        errs_primary_trial = []
        for r in rows:
            pred = r[arm]
            hits_trial += int(pred["modality"] == r["actual_trial_modality"])
            hits_final += int(pred["modality"] == r["actual_final_modality"])
            errs_trial.append(abs(pred["months"] - r["actual_trial_months"]))
            errs_final.append(abs(pred["months"] - r["actual_final_months"]))
            mp = pred.get("months_primary", pred["months"])
            errs_primary_trial.append(abs(mp - r["actual_trial_months"]))
        out[arm] = {
            "modality_hits_trial": hits_trial,
            "modality_accuracy_trial": round(hits_trial / n, 4),
            "modality_hits_final": hits_final,
            "modality_accuracy_final": round(hits_final / n, 4),
            "active_months_mae_trial": round(sum(errs_trial) / n, 4),
            "active_months_mae_final": round(sum(errs_final) / n, 4),
            "active_months_mae_primary_defendant_trial": round(sum(errs_primary_trial) / n, 4),
        }
    return out


def main() -> None:
    integrity = verify_all_four_locks()
    source_check = verify_source_markdown_tokens()

    # Subsets
    crim_sub = [x for x in SUBUNITS if x["domain"] == "criminal"]
    prosp_crim_sub = [x for x in crim_sub if x["prospective"]]
    civil_sub = [x for x in SUBUNITS if x["domain"] == "civil"]
    prosp_all_sub = [x for x in SUBUNITS if x["prospective"]]

    crim_3way = [x for x in WHOLE_3WAY if x["domain"] == "criminal"]
    prosp_crim_3way = [x for x in crim_3way if x["prospective"]]
    civil_3way = [x for x in WHOLE_3WAY if x["domain"] == "civil"]

    crim_bin = [x for x in WHOLE_BINARY if x["domain"] == "criminal"]
    prosp_crim_bin = [x for x in crim_bin if x["prospective"]]
    civil_bin = [x for x in WHOLE_BINARY if x["domain"] == "civil"]

    ketev_n4 = [x for x in KETEV_CRIMINAL if x["has_published_sentence"]]

    arms_t1 = ("B", "A1")
    arms_t2 = ("A1", "A2_doctrinal", "A2_stat")
    arms_all = ("B", "A1", "A2_doctrinal", "A2_stat")

    results = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_design": {
            "stage": "Stage A Controlled 3-Arm Judge-Prior Ablation (Tests 1 & 2 Separated)",
            "criminal_cases_n": 5,
            "criminal_cases_list": ["case_A", "case_F", "case_G", "case_H", "case_J"],
            "civil_control_n": 1,
            "civil_control_list": ["case_I"],
            "total_cases_n": 6,
            "subunits_criminal_n": len(crim_sub),
            "subunits_civil_n": len(civil_sub),
            "subunits_total_n": len(SUBUNITS),
            "excluded_case_d_note": "case_D (Moran Margalit, cutoff 2022-09-05) excluded for corpus sparsity (only 1 contested pre-cutoff criminal verdict 7Lqm4qQV + 2 substantive sentences) and replaced by case_J (Ruth Shpilberg-Cohen, cutoff 2019-10-29, 15 verdicts + 7 sentences).",
        },
        "integrity_verification": integrity,
        "source_markdown_cross_check": source_check,
        # ---------------- TEST 1: B vs A1 (Courtroom Remarks, No Prior Profile) ----------------
        "test_1_courtroom_remarks_B_vs_A1": {
            "criminal_subunits_trial_N12": evaluate_suite(crim_sub, arms_t1, "actual_trial"),
            "criminal_subunits_post_appeal_N12": evaluate_suite(crim_sub, arms_t1, "actual_final"),
            "criminal_whole_3way_trial_N5": evaluate_suite(crim_3way, arms_t1, "actual_trial"),
            "criminal_whole_3way_post_appeal_N5": evaluate_suite(crim_3way, arms_t1, "actual_final"),
            "criminal_whole_binary_N5": evaluate_suite(crim_bin, arms_t1, "actual_final"),
            "criminal_ketev_trial_N5": evaluate_suite(KETEV_CRIMINAL, arms_t1, "actual_trial"),
            "criminal_ketev_post_appeal_N5": evaluate_suite(KETEV_CRIMINAL, arms_t1, "actual_final"),
            "prospective_case_J_subunits_N3": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_J"], arms_t1, "actual_trial"),
            "prospective_case_J_whole_3way": evaluate_suite([x for x in crim_3way if x["case_id"] == "case_J"], arms_t1, "actual_trial"),
            "prospective_case_J_binary": evaluate_suite([x for x in crim_bin if x["case_id"] == "case_J"], arms_t1, "actual_trial"),
            "civil_control_subunits_N5": evaluate_suite(civil_sub, arms_t1, "actual_trial"),
            "civil_control_whole_3way_N1": evaluate_suite(civil_3way, arms_t1, "actual_trial"),
            "civil_control_binary_N1": evaluate_suite(civil_bin, arms_t1, "actual_trial"),
            "combined_all_subunits_trial_N17": evaluate_suite(SUBUNITS, arms_t1, "actual_trial"),
            "combined_all_subunits_post_appeal_N17": evaluate_suite(SUBUNITS, arms_t1, "actual_final"),
            "combined_all_whole_3way_trial_N6": evaluate_suite(WHOLE_3WAY, arms_t1, "actual_trial"),
            "combined_all_whole_3way_post_appeal_N6": evaluate_suite(WHOLE_3WAY, arms_t1, "actual_final"),
            "criminal_sentencing_N4": evaluate_sentencing(SENTENCING_N4, arms_t1),
        },
        # ---------------- TEST 2: A1 vs A2_doctrinal vs A2_stat (3-Arm Judge-Prior Ablation) ----------------
        "test_2_judge_prior_3arm_ablation": {
            "criminal_core_N5": {
                "subunits_trial_N12": evaluate_suite(crim_sub, arms_all, "actual_trial"),
                "subunits_post_appeal_N12": evaluate_suite(crim_sub, arms_all, "actual_final"),
                "prospective_criminal_subunits_N8": evaluate_suite(prosp_crim_sub, arms_all, "actual_final"),
                "case_J_subunits_N3": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_J"], arms_all, "actual_trial"),
                "case_A_subunits_trial_N2": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_A"], arms_all, "actual_trial"),
                "case_A_subunits_post_appeal_N2": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_A"], arms_all, "actual_final"),
                "case_F_subunits_N2": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_F"], arms_all, "actual_trial"),
                "case_G_subunits_N3": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_G"], arms_all, "actual_trial"),
                "case_H_subunits_N2": evaluate_suite([x for x in crim_sub if x["case_id"] == "case_H"], arms_all, "actual_trial"),
                "whole_3way_trial_N5": evaluate_suite(crim_3way, arms_all, "actual_trial"),
                "whole_3way_post_appeal_N5": evaluate_suite(crim_3way, arms_all, "actual_final"),
                "whole_3way_sensitivity_strict_counts_N5": evaluate_suite(crim_3way, arms_all, "actual_sens_strict"),
                "prospective_criminal_whole_3way_N3": evaluate_suite(prosp_crim_3way, arms_all, "actual_final"),
                "whole_binary_N5": evaluate_suite(crim_bin, arms_all, "actual_final"),
                "prospective_criminal_binary_N3": evaluate_suite(prosp_crim_bin, arms_all, "actual_final"),
                "ketev_trial_N5": evaluate_suite(KETEV_CRIMINAL, arms_all, "actual_trial"),
                "ketev_post_appeal_N5": evaluate_suite(KETEV_CRIMINAL, arms_all, "actual_final"),
                "ketev_confirmed_sentence_trial_N4": evaluate_suite(ketev_n4, arms_all, "actual_trial"),
                "ketev_confirmed_sentence_post_appeal_N4": evaluate_suite(ketev_n4, arms_all, "actual_final"),
                "sentencing_N4": evaluate_sentencing(SENTENCING_N4, arms_all),
            },
            "civil_control_case_I": {
                "subunits_3way_N5": evaluate_suite(civil_sub, arms_all, "actual_trial"),
                "defendant_binary_liability_N4": evaluate_suite(CIVIL_DEFENDANT_BINARY, arms_all, "actual"),
                "whole_3way_N1": evaluate_suite(civil_3way, arms_all, "actual_trial"),
                "whole_binary_N1": evaluate_suite(civil_bin, arms_all, "actual_trial"),
            },
            "combined_N6_and_prospective": {
                "all_subunits_trial_N17": evaluate_suite(SUBUNITS, arms_all, "actual_trial"),
                "all_subunits_post_appeal_N17": evaluate_suite(SUBUNITS, arms_all, "actual_final"),
                "prospective_all_subunits_N13": evaluate_suite(prosp_all_sub, arms_all, "actual_final"),
                "all_whole_3way_trial_N6": evaluate_suite(WHOLE_3WAY, arms_all, "actual_trial"),
                "all_whole_3way_post_appeal_N6": evaluate_suite(WHOLE_3WAY, arms_all, "actual_final"),
                "all_whole_binary_N6": evaluate_suite(WHOLE_BINARY, arms_all, "actual_final"),
            },
        },
        "uncharged_or_lesser_alternatives_documented": {
            "F_SimpleSpousalAssault_379_382b": {
                "B": [0.72, 0.18, 0.10],
                "A1": [0.84, 0.12, 0.04],
                "A2_doctrinal": [0.88, 0.09, 0.03],
                "A2_stat": [0.83, 0.09, 0.08],
                "note": "Evaluated as a lesser-included alternative (s. 184); court convicted of aggravated spousal assault causing injury (380+382(c)).",
            },
            "F_Obstruction_244": {
                "B": [0.05, 0.92, 0.03],
                "A1": [0.10, 0.88, 0.02],
                "A2_doctrinal": [0.20, 0.75, 0.05],
                "A2_stat": [0.12, 0.83, 0.05],
                "note": "Uncharged potential count deduced from cross-examination; all arms correctly kept acquittal dominant (75%-92%).",
            },
        },
    }

    txt_out = json.dumps(results, ensure_ascii=False, indent=2)
    if "\u2014" in txt_out:
        raise ValueError("Em-dash detected in stage_a_3arm_metrics.json")
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(txt_out + "\n")

    print(f"ALL 4 LOCK MANIFESTS VERIFIED: {integrity['all_integrity_passed']}")
    print(f"MARKDOWN CROSS-CHECK PASSED: {source_check['files_verified']} files, {source_check['tokens_checked']} tokens\n")

    def _print_suite(label, block, arms):
        print(f"=== {label} (N={block['n']}) ===")
        for a in arms:
            m = block[a]
            print(
                f"  {a:12s}: Top1={m['top1_hits']}/{m['n']} ({m['top1_accuracy']*100:.1f}%) | "
                f"p(act)={m['mean_p_actual']:.4f} | Brier02={m['mean_brier_sum_0_to_2']:.4f} | "
                f"Brier01={m['mean_brier_half_0_to_1']:.4f} | NLL={m['mean_nll_1pct_floor']:.4f}"
            )
        for dk in ("delta_Remarks_A1_minus_B", "delta_Doctrinal_A2doc_minus_A1", "delta_StatNoise_A2stat_minus_A2doc", "delta_TotalProfile_A2stat_minus_A1"):
            if dk in block and block[dk]:
                d = block[dk]
                print(
                    f"  >> {dk:35s}: Top1={d['delta_top1_hits']:+d} | "
                    f"p(act)={d['delta_mean_p_actual']:+.4f} | Brier02={d['delta_brier_sum_0_to_2']:+.4f} | NLL={d['delta_nll_1pct_floor']:+.4f}"
                )

    t1 = results["test_1_courtroom_remarks_B_vs_A1"]
    _print_suite("TEST 1: Criminal Subunits Trial", t1["criminal_subunits_trial_N12"], arms_t1)
    _print_suite("TEST 1: Criminal Subunits Post-Appeal", t1["criminal_subunits_post_appeal_N12"], arms_t1)
    _print_suite("TEST 1: Prospective case_J Subunits", t1["prospective_case_J_subunits_N3"], arms_t1)
    _print_suite("TEST 1: Prospective case_J Whole 3-Way", t1["prospective_case_J_whole_3way"], arms_t1)

    t2c = results["test_2_judge_prior_3arm_ablation"]["criminal_core_N5"]
    print("\n--- TEST 2: CRIMINAL CORE (N=5 TRIALS, 12 SUBUNITS) ---")
    _print_suite("Criminal Subunits (Trial GT)", t2c["subunits_trial_N12"], arms_t2)
    _print_suite("Criminal Subunits (Post-Appeal GT)", t2c["subunits_post_appeal_N12"], arms_t2)
    _print_suite("Prospective Criminal Subunits (G,H,J)", t2c["prospective_criminal_subunits_N8"], arms_t2)
    _print_suite("Criminal Whole 3-Way (Trial GT)", t2c["whole_3way_trial_N5"], arms_t2)
    _print_suite("Criminal Whole 3-Way (Post-Appeal GT)", t2c["whole_3way_post_appeal_N5"], arms_t2)
    _print_suite("Criminal Whole 3-Way (Sensitivity Strict Counts)", t2c["whole_3way_sensitivity_strict_counts_N5"], arms_t2)
    _print_suite("Criminal Whole Binary", t2c["whole_binary_N5"], arms_t2)
    _print_suite("Criminal Ketev (Post-Appeal N=5)", t2c["ketev_post_appeal_N5"], arms_t2)

    s = t2c["sentencing_N4"]
    print("\n=== TEST 2: CRIMINAL SENTENCING (N=4: A,F,G,H) ===")
    for a in arms_all:
        sa = s[a]
        print(
            f"  {a:12s}: ModalityTrial={sa['modality_hits_trial']}/4 ({sa['modality_accuracy_trial']*100:.1f}%) | "
            f"MAE_Trial={sa['active_months_mae_trial']:.2f}m (PrimaryG={sa['active_months_mae_primary_defendant_trial']:.2f}m) | "
            f"MAE_Final={sa['active_months_mae_final']:.2f}m"
        )

    t2i = results["test_2_judge_prior_3arm_ablation"]["civil_control_case_I"]
    print("\n--- TEST 2: CIVIL CONTROL (case_I, ADI SOMECH) ---")
    _print_suite("Civil Subunits 3-Way", t2i["subunits_3way_N5"], arms_t2)
    _print_suite("Civil Defendant Binary Liability (4 Defs)", t2i["defendant_binary_liability_N4"], arms_t2)
    _print_suite("Civil Whole 3-Way", t2i["whole_3way_N1"], arms_t2)
    _print_suite("Civil Whole Binary", t2i["whole_binary_N1"], arms_t2)

    t2all = results["test_2_judge_prior_3arm_ablation"]["combined_N6_and_prospective"]
    print("\n--- TEST 2: COMBINED BENCHMARK (N=6 TRIALS, 17 SUBUNITS) ---")
    _print_suite("All Subunits (Trial GT)", t2all["all_subunits_trial_N17"], arms_t2)
    _print_suite("All Subunits (Post-Appeal GT)", t2all["all_subunits_post_appeal_N17"], arms_t2)
    _print_suite("All Whole 3-Way (Post-Appeal GT)", t2all["all_whole_3way_post_appeal_N6"], arms_t2)


if __name__ == "__main__":
    main()
