import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

d = json.load(open(r"d:\netanyahu_trails\catalog\protocol_continuity_audit.json", encoding="utf-8"))
recs = d["records"]
resets = [
    r
    for r in recs
    if r["is_67104"]
    and r["is_protocol"]
    and r["proto_start"] is not None
    and (r["header_date"] or "") >= "2021-06-01"
    and r["proto_start"] <= 10
]
cont = sorted(
    [
        r
        for r in recs
        if r["is_67104"]
        and r["is_protocol"]
        and r["proto_start"] is not None
        and not ((r["header_date"] or "") >= "2021-06-01" and r["proto_start"] <= 10)
        and r["proto_end"]
        and (r["proto_end"] - r["proto_start"]) <= 2000
    ],
    key=lambda x: x["proto_start"],
)
# Deduplicate cont by (proto_start, proto_end) and compute total covered pages properly
print("57 resets count:", len(resets), "| total pages:", sum(r["pages"] for r in resets))

sb = json.load(open(r"d:\netanyahu_trails\catalog\site_b_docket.json", encoding="utf-8"))
man = json.load(open(r"d:\netanyahu_trails\catalog\staging_sb_manifest.json", encoding="utf-8"))
dl_ids = {k.split("_", 1)[1] for k in man if k.startswith("ugc_")}
for fn in os.listdir(r"d:\netanyahu_trails\staging_site_b"):
    if fn.startswith("ugc_") and fn.endswith(".pdf"):
        dl_ids.add(fn[4:-4])

# Also look for already staged 67104 >=15p PDFs whose proto_start is None (e.g. non-standard headers)
unparsed_large = [
    r for r in recs if r["is_67104"] and r["pages"] >= 5 and r["proto_start"] is None
]
print("67104 >=5p with proto_start=None:", len(unparsed_large))
for r in unparsed_large[:20]:
    print("  unparsed:", r["filename"], r["header_date"], r["pages"])

fill_candidates = set()
total_unexplained = 0
print("\n--- GAPS >= 5 pages vs Resets & Unparsed & Site B ---")
for g in d["gaps_ge_5_pages"]:
    prev = [r["header_date"] for r in cont if r["proto_end"] < g["start"] and r["header_date"]]
    nxt = [r["header_date"] for r in cont if r["proto_start"] > g["end"] and r["header_date"]]
    d0 = prev[-1] if prev else "2020-01-01"
    d1 = nxt[0] if nxt else "2026-12-03"
    res_in = [
        (r["filename"], r["header_date"], r["pages"])
        for r in resets
        if r["header_date"] and d0 <= r["header_date"] <= d1
    ]
    unp_in = [
        (r["filename"], r["header_date"], r["pages"])
        for r in unparsed_large
        if r["header_date"] and d0 <= r["header_date"] <= d1
    ]
    res_p = sum(x[2] for x in res_in) + sum(x[2] for x in unp_in)
    # Site B undownloaded uploaded between d0 and d1 (allow +7 days lag? keep exact d0..d1+5)
    sb_in = []
    for u in sb["ugc"]:
        if not u.get("available") or str(u["ugcdocid"]) in dl_ids:
            continue
        if u.get("title") in ("אישור פקס", "ייפוי כוח"):
            continue
        up = u.get("uploaded", "")
        parts = up.split("/")
        if len(parts) == 3:
            ud = f"{int(parts[2]):04d}-{int(parts[1]):02d}-{int(parts[0]):02d}"
            if d0 <= ud <= d1 and (u.get("pages") or 0) >= 5:
                sb_in.append((str(u["ugcdocid"]), ud, u["pages"], u["title"]))
    unexpl = g["count"] - res_p
    total_unexplained += max(0, unexpl)
    sb_p = sum(x[2] for x in sb_in)
    if unexpl >= 5 or sb_in:
        print(
            f"GAP {g['start']}..{g['end']} ({g['count']}p) [{d0}..{d1}] | resets+unp={res_p}p -> unexpl={unexpl}p | SB_avail({len(sb_in)}, {sb_p}p)={sb_in[:6]}"
        )
        if unexpl >= 5:
            for x in sb_in:
                if x[2] >= 10:
                    fill_candidates.add(x[0])

# Also check if any TG file already covers a gap via filename date or reset
print(f"\nTotal unexplained gap pages across all gaps >=5p: {total_unexplained}")
print(f"Total recommended Site B gap-fill IDs (>=10p inside unexplained gaps): {len(fill_candidates)}")
print("Gap-fill IDs:", sorted(fill_candidates, key=lambda z: int(z)))
