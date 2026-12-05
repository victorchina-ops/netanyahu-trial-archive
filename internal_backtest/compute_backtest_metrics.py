import json
import math
import os
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIM_DIR = os.path.join(BASE_DIR, "simulated_verdicts")
LOCK1_PATH = os.path.join(BASE_DIR, "blind_lock_manifest.json")
LOCK2_PATH = os.path.join(BASE_DIR, "blind_lock_manifest_batch2.json")
GT_DIR = os.path.join(BASE_DIR, "sealed_ground_truth")
OUT_PATH = os.path.join(BASE_DIR, "backtest_metrics.json")

EPS_DEFAULT = 0.01


def brier_multiclass(probs, one_hot, nll_eps=EPS_DEFAULT):
    """Compute multiclass Brier, normalized Brier, floored NLL, and Top-1 hit."""
    if abs(sum(probs) - 1.0) >= 1e-6:
        raise ValueError(f"Probabilities must sum to 1.0, got {probs}")
    if len(probs) != len(one_hot):
        raise ValueError("Length mismatch between probs and one_hot")

    bs_sum = sum((p - y) ** 2 for p, y in zip(probs, one_hot))
    bs_norm = bs_sum / len(probs)
    p_actual = sum(p * y for p, y in zip(probs, one_hot))
    zero_prob_violation = int(p_actual == 0.0)
    nll = -math.log(max(p_actual, nll_eps))

    max_p = max(probs)
    actual_idx = max(range(len(one_hot)), key=lambda i: one_hot[i])
    tied_max = [i for i, p in enumerate(probs) if abs(p - max_p) < 1e-9]
    top1_strict = 1 if (len(tied_max) == 1 and tied_max[0] == actual_idx) else 0
    top1_tie_credit = (1.0 / len(tied_max)) if (actual_idx in tied_max) else 0.0
    # Batch 1 recorded Case_C Obj [0.5, 0.47, 0.03] -> 1; for exact ties like 0.50/0.50 we expose both.
    return {
        "probs": probs,
        "actual": one_hot,
        "p_actual": round(p_actual, 4),
        "brier_sum_0_to_2": round(bs_sum, 4),
        "brier_norm_0_to_1": round(bs_norm, 4),
        "neg_log_lik_1pct_floor": round(nll, 4),
        "zero_prob_violation": zero_prob_violation,
        "top1_hit": top1_strict,
        "top1_tie_credit": round(top1_tie_credit, 4),
    }


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_lock_manifest(manifest_path, prefixes):
    """Verify prediction SHA-256 hashes and that matching ground-truth files post-date the lock."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        lock = json.load(f)
    locked_at = lock["locked_at_utc"]
    lock_dt = datetime.fromisoformat(locked_at)

    pred_integrity = {}
    for cid, meta in lock["predictions"].items():
        raw_p = meta["path"]
        path = raw_p if os.path.exists(raw_p) else os.path.join(SIM_DIR, os.path.basename(raw_p.replace("\\", "/")))
        cur_sha = _sha256(path)
        pred_integrity[cid] = {
            "sha256_match": cur_sha == meta["sha256"],
            "bytes": os.path.getsize(path),
        }

    gt_checks = []
    for fn in sorted(os.listdir(GT_DIR)):
        if fn.startswith(prefixes):
            full_p = os.path.join(GT_DIR, fn)
            st = os.stat(full_p)
            ctime_dt = datetime.fromtimestamp(st.st_ctime, tz=timezone.utc)
            mtime_dt = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
            gt_checks.append({
                "file": fn,
                "ctime_after_lock": ctime_dt > lock_dt,
                "mtime_after_lock": mtime_dt > lock_dt,
            })

    prov_path = os.path.join(GT_DIR, "PROVENANCE.md")
    prov_after = datetime.fromtimestamp(os.stat(prov_path).st_mtime, tz=timezone.utc) > lock_dt
    all_pred_ok = all(v["sha256_match"] for v in pred_integrity.values())
    all_gt_ok = bool(gt_checks) and all(x["ctime_after_lock"] for x in gt_checks)

    return {
        "locked_at_utc": locked_at,
        "predictions": pred_integrity,
        "gt_file_count": len(gt_checks),
        "all_gt_ctime_after_lock": all_gt_ok,
        "provenance_mtime_after_lock": prov_after,
        "batch_integrity_passed": all_pred_ok and all_gt_ok,
    }


def evaluate_rows(rows, use_final=False):
    """Score a list of (id, domain, batch, bench_probs, obj_probs, trial_y, final_y) tuples."""
    detail = {}
    for item_id, domain, batch, bp, op, ty, fy in rows:
        y = fy if (use_final and fy is not None) else ty
        detail[item_id] = {
            "domain": domain,
            "batch": batch,
            "bench": brier_multiclass(bp, y),
            "objective": brier_multiclass(op, y),
        }
    return detail


def summarize_detail(detail, keys=None):
    """Aggregate Brier, NLL, Zero-Prob count, and Top-1 accuracy over selected item keys."""
    items = [detail[k] for k in (keys if keys is not None else detail.keys())]
    n = len(items)
    if n == 0:
        return {}
    out = {"n": n}
    for model in ("bench", "objective"):
        rows = [it[model] for it in items]
        hits_strict = sum(r["top1_hit"] for r in rows)
        hits_tie = sum(r["top1_tie_credit"] for r in rows)
        out[model] = {
            "mean_brier_sum_0_to_2": round(sum(r["brier_sum_0_to_2"] for r in rows) / n, 4),
            "mean_brier_norm_0_to_1": round(sum(r["brier_norm_0_to_1"] for r in rows) / n, 4),
            "mean_nll_1pct_floor": round(sum(r["neg_log_lik_1pct_floor"] for r in rows) / n, 4),
            "zero_prob_violations": sum(r["zero_prob_violation"] for r in rows),
            "top1_hits": f"{hits_strict}/{n}",
            "top1_pct": round(100.0 * hits_strict / n, 1),
            "top1_tie_credit": f"{hits_tie:g}/{n}",
        }
    return out


def summarize_by_splits(detail):
    """Compute overall, domain (criminal/civil), and batch (batch1/batch2) summaries."""
    return {
        "all": summarize_detail(detail),
        "criminal": summarize_detail(detail, [k for k, v in detail.items() if v["domain"] == "criminal"]),
        "civil": summarize_detail(detail, [k for k, v in detail.items() if v["domain"] == "civil"]),
        "batch1": summarize_detail(detail, [k for k, v in detail.items() if v["batch"] == 1]),
        "batch2": summarize_detail(detail, [k for k, v in detail.items() if v["batch"] == 2]),
    }


def main():
    batch1_lock = verify_lock_manifest(LOCK1_PATH, ("case_A", "case_B", "case_C", "caseA", "caseB", "caseC"))
    batch2_lock = verify_lock_manifest(LOCK2_PATH, ("case_D", "case_E", "case_F"))
    all_integrity_passed = batch1_lock["batch_integrity_passed"] and batch2_lock["batch_integrity_passed"]
    assert all_integrity_passed, "Cryptographic or timestamp integrity check failed!"

    # 17 Strictly Adjudicated Subunits (8 Batch 1 + 9 Batch 2; 6 Criminal + 11 Civil)
    # Criminal class order: [Convict, Acquit, Abuse/DeMinimis]
    # Civil class order: [Dismiss, Partial, Full]
    subunits = [
        ("A_Count1_Green", "criminal", 1, [0.42, 0.55, 0.03], [0.32, 0.62, 0.06], [1, 0, 0], [0, 1, 0]),
        ("A_Count2_Gurevich", "criminal", 1, [0.85, 0.11, 0.04], [0.72, 0.22, 0.06], [1, 0, 0], [1, 0, 0]),
        ("B_Pub1", "civil", 1, [0.60, 0.35, 0.05], [0.40, 0.52, 0.08], [1, 0, 0], [1, 0, 0]),
        ("B_Pub2", "civil", 1, [0.65, 0.30, 0.05], [0.45, 0.48, 0.07], [1, 0, 0], [1, 0, 0]),
        ("B_Pub3", "civil", 1, [0.85, 0.13, 0.02], [0.82, 0.16, 0.02], [1, 0, 0], [1, 0, 0]),
        ("B_Pub4", "civil", 1, [0.80, 0.18, 0.02], [0.72, 0.24, 0.04], [1, 0, 0], [1, 0, 0]),
        ("C_TV", "civil", 1, [0.95, 0.04, 0.01], [0.92, 0.07, 0.01], [1, 0, 0], [1, 0, 0]),
        ("C_Facebook", "civil", 1, [0.78, 0.20, 0.02], [0.52, 0.44, 0.04], [1, 0, 0], [1, 0, 0]),
        ("D_PoliceAssault_273", "criminal", 2, [0.58, 0.37, 0.05], [0.30, 0.62, 0.08], [1, 0, 0], [1, 0, 0]),
        ("D_Injury_334", "criminal", 2, [0.78, 0.17, 0.05], [0.64, 0.28, 0.08], [1, 0, 0], [1, 0, 0]),
        ("E_DoorReplacement_Crisi", "civil", 2, [0.55, 0.42, 0.03], [0.38, 0.57, 0.05], [0, 0, 1], [0, 0, 1]),
        ("E_HotelShutdown_90k", "civil", 2, [0.92, 0.08, 0.00], [0.90, 0.10, 0.00], [0, 0, 1], [0, 0, 1]),
        ("E_GlobalOffset_282k", "civil", 2, [0.82, 0.16, 0.02], [0.72, 0.25, 0.03], [0, 0, 1], [0, 0, 1]),
        ("E_WaterLeaks_Sealing", "civil", 2, [0.85, 0.13, 0.02], [0.78, 0.19, 0.03], [0, 0, 1], [0, 0, 1]),
        ("E_Overheads_Internal", "civil", 2, [0.94, 0.06, 0.00], [0.92, 0.08, 0.00], [0, 0, 1], [0, 0, 1]),
        ("F_AggravatedInjury_380_382c", "criminal", 2, [0.18, 0.82, 0.00], [0.05, 0.93, 0.02], [1, 0, 0], [1, 0, 0]),
        ("F_BreachOrder_287b", "criminal", 2, [0.94, 0.03, 0.03], [0.86, 0.06, 0.08], [1, 0, 0], [1, 0, 0]),
    ]

    # Sensitivity: E_DoorReplacement_Crisi coded as [0, 1, 0] (Partial) due to 7,500 NIS overlap deduction out of 167,350
    subunits_sens = [
        (r[0], r[1], r[2], r[3], r[4], [0, 1, 0], [0, 1, 0]) if r[0] == "E_DoorReplacement_Crisi" else r
        for r in subunits
    ]

    # Whole-Case 3-Way Outcomes:
    # Criminal: [Partial Convict, Full Convict, Full Acquit/Cancel]
    # Civil:    [Complete Dismiss, Partial Liability, Full Liability]
    whole_cases = [
        ("Case_A_Overall", "criminal", 1, [0.48, 0.39, 0.13], [0.46, 0.28, 0.26], [0, 1, 0], [1, 0, 0]),
        ("Case_B_Overall", "civil", 1, [0.62, 0.35, 0.03], [0.37, 0.58, 0.05], [1, 0, 0], [1, 0, 0]),
        ("Case_C_Overall", "civil", 1, [0.77, 0.22, 0.01], [0.50, 0.47, 0.03], [1, 0, 0], [1, 0, 0]),
        ("Case_D_Overall", "criminal", 2, [0.60, 0.25, 0.15], [0.62, 0.10, 0.28], [0, 1, 0], [0, 1, 0]),
        ("Case_E_Overall", "civil", 2, [0.52, 0.46, 0.02], [0.35, 0.61, 0.04], [0, 0, 1], [0, 0, 1]),
        ("Case_F_Overall", "criminal", 2, [0.85, 0.12, 0.03], [0.89, 0.04, 0.07], [0, 1, 0], [0, 1, 0]),
    ]

    # Whole-Case Binary Outcomes: [Guilty / Liable, Acquitted / Dismissed]
    binary_cases = [
        ("Case_A_Binary", "criminal", 1, [0.87, 0.13], [0.74, 0.26], [1, 0], [1, 0]),
        ("Case_B_Binary", "civil", 1, [0.38, 0.62], [0.63, 0.37], [0, 1], [0, 1]),
        ("Case_C_Binary", "civil", 1, [0.23, 0.77], [0.50, 0.50], [0, 1], [0, 1]),
        ("Case_D_Binary", "criminal", 2, [0.85, 0.15], [0.72, 0.28], [1, 0], [1, 0]),
        ("Case_E_Binary", "civil", 2, [0.48, 0.52], [0.65, 0.35], [1, 0], [1, 0]),
        ("Case_F_Binary", "criminal", 2, [0.97, 0.03], [0.93, 0.07], [1, 0], [1, 0]),
    ]

    sub_trial_detail = evaluate_rows(subunits, use_final=False)
    sub_final_detail = evaluate_rows(subunits, use_final=True)
    sub_sens_detail = evaluate_rows(subunits_sens, use_final=False)
    case_trial_detail = evaluate_rows(whole_cases, use_final=False)
    case_final_detail = evaluate_rows(whole_cases, use_final=True)
    bin_trial_detail = evaluate_rows(binary_cases, use_final=False)

    results = {
        "integrity_verification": {
            "all_integrity_passed": all_integrity_passed,
            "batch1": batch1_lock,
            "batch2": batch2_lock,
        },
        "nll_floor_eps": EPS_DEFAULT,
        "subunits_trial_detail": sub_trial_detail,
        "subunits_trial_summary": summarize_by_splits(sub_trial_detail),
        "subunits_final_detail": sub_final_detail,
        "subunits_final_summary": summarize_by_splits(sub_final_detail),
        "sensitivity_crisi_partial": summarize_by_splits(sub_sens_detail),
        "cases_3way_trial_detail": case_trial_detail,
        "cases_3way_trial_summary": summarize_by_splits(case_trial_detail),
        "cases_3way_final_detail": case_final_detail,
        "cases_3way_final_summary": summarize_by_splits(case_final_detail),
        "cases_binary_trial_detail": bin_trial_detail,
        "cases_binary_trial_summary": summarize_by_splits(bin_trial_detail),
        "excluded_uncharged_or_lesser_subunits": {
            "D_Drugs": {
                "bench_probs": [0.20, 0.75, 0.05],
                "objective_probs": [0.12, 0.80, 0.08],
                "reason": "Omitted by the prosecution in the 22.03.2022 amended indictment; blind models correctly predicted 75% / 80% non-conviction.",
            },
            "D_Obstruction_275": {
                "bench_probs": [0.55, 0.40, 0.05],
                "objective_probs": [0.32, 0.60, 0.08],
                "reason": "Not charged separately in amended indictment; factual obstruction merged into assaulting officer (273) conviction.",
            },
            "F_SimpleSpousalAssault_379_382b": {
                "bench_probs": [0.84, 0.12, 0.04],
                "objective_probs": [0.72, 0.18, 0.10],
                "reason": "Evaluated as a lesser-included alternative (sec. 184); court convicted of aggravated spousal assault causing injury (380+382(c)).",
            },
            "F_Obstruction_244": {
                "bench_probs": [0.10, 0.88, 0.02],
                "objective_probs": [0.05, 0.92, 0.03],
                "reason": "Uncharged potential count deduced from trial cross-examination; blind models predicted 88% / 92% acquittal.",
            },
        },
        "extra_ketev_and_sentencing": {
            "Case_A_ketev": {"bench_convict_kept": 0.88, "obj_convict_kept": 0.82, "trial": 1, "remand": 0},
            "Case_D_ketev": {"bench_convict_kept": 0.96, "obj_convict_kept": 0.90, "trial": 1, "appeal": 1},
            "Case_F_ketev": {"bench_convict_kept": 0.97, "obj_convict_kept": 0.92, "trial": 1, "appeal": 1},
        },
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("Integrity passed:", all_integrity_passed)
    print("Subunits Trial (N=17) Summary:", json.dumps(results["subunits_trial_summary"]["all"], ensure_ascii=False))
    print("Subunits Final (N=17) Summary:", json.dumps(results["subunits_final_summary"]["all"], ensure_ascii=False))
    print("Cases 3-Way Trial (N=6) Summary:", json.dumps(results["cases_3way_trial_summary"]["all"], ensure_ascii=False))
    print("Cases 3-Way Final (N=6) Summary:", json.dumps(results["cases_3way_final_summary"]["all"], ensure_ascii=False))
    print("Cases Binary Trial (N=6) Summary:", json.dumps(results["cases_binary_trial_summary"]["all"], ensure_ascii=False))


if __name__ == "__main__":
    main()
