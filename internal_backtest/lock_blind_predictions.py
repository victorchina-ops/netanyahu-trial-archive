import datetime
import glob
import hashlib
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GROUND_TRUTH_DIR = os.path.join(BASE_DIR, "sealed_ground_truth")
SIM_DIR = os.path.join(BASE_DIR, "simulated_verdicts")
CASES_DIR = os.path.join(BASE_DIR, "cases")
LOCK_PATH = os.path.join(BASE_DIR, "blind_lock_manifest.json")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main():
    if os.path.exists(GROUND_TRUTH_DIR):
        raise RuntimeError("LOCK VIOLATION: sealed_ground_truth already exists before cryptographic seal!")

    locked_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
    predictions = {}
    for ck in ("case_A", "case_B", "case_C"):
        p = os.path.join(SIM_DIR, f"{ck}_blind_prediction.md")
        if not os.path.exists(p):
            raise FileNotFoundError(f"Missing blind prediction: {p}")
        with open(p, "r", encoding="utf-8") as f:
            txt = f.read()
        if "\u2014" in txt:
            raise RuntimeError(f"Em-dash found in {p}")
        predictions[ck] = {
            "path": p,
            "bytes": os.path.getsize(p),
            "sha256": sha256_file(p),
        }

    blind_inputs = {}
    for ck in ("case_A", "case_B", "case_C"):
        bdir = os.path.join(CASES_DIR, ck, "blind_inputs")
        files_info = {}
        for fpath in sorted(glob.glob(os.path.join(bdir, "*"))):
            if os.path.isfile(fpath):
                files_info[os.path.basename(fpath)] = {
                    "bytes": os.path.getsize(fpath),
                    "sha256": sha256_file(fpath),
                }
        blind_inputs[ck] = files_info

    manifest = {
        "locked_at_utc": locked_at_utc,
        "sealed_ground_truth_existed_at_lock": False,
        "predictions": predictions,
        "blind_inputs": blind_inputs,
    }
    with open(LOCK_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("CRYPTOGRAPHIC LOCK SEALED AT:", locked_at_utc)
    for ck, info in predictions.items():
        print(f"  {ck}: {info['bytes']} bytes | sha256={info['sha256']}")
    print("Manifest written:", LOCK_PATH)


if __name__ == "__main__":
    main()
