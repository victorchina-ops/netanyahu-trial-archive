import json
import os
import re
import shutil

dl_dir = r'C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\browser_sandbox\downloads'
dst_dir = r'd:\netanyahu_trails\staging_telegram'
manifest_path = r'd:\netanyahu_trails\catalog\staging_tg_manifest.json'

with open(manifest_path, encoding='utf-8') as f:
    manifest = json.load(f)

with open(r'd:\netanyahu_trails\catalog\telegram_candidates.json', encoding='utf-8') as f:
    cands = json.load(f)

# Map short date-filename -> (id, originalName) from telegram_candidates & step_152..166
name_to_id = {}
for c in cands:
    nm = c.get('name', '')
    cid = c.get('id')
    if cid:
        # Derive sanitized suffix
        short = re.sub(r'^פרוטוקול[_ ]משפט[_ ]המו["\']?לים[,_ ]*', '', nm).strip()
        name_to_id[short] = (str(cid), nm)
        name_to_id[nm] = (str(cid), nm)

# Also add exact mappings from step 162/164/166 (no_id items now got real IDs!)
out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
for sn in [152, 158, 160, 162, 164, 166]:
    fp = os.path.join(out_dir, f'step_{sn}.json')
    if os.path.exists(fp):
        with open(fp, encoding='utf-8') as f:
            d = json.load(f)
        for r in (d.get('value') or {}).get('results') or []:
            sp = r.get('savedPath') or ''
            base = os.path.basename(sp)
            if base and r.get('id'):
                name_to_id[base] = (str(r['id']), r.get('originalName') or r.get('suggestedFilename') or base)

# Specifically handle the 9 items from 8436..8347 (in step_154/156)
part_a_154_156 = {
    '8.10.2026.pdf': ('8436', 'פרוטוקול משפט המולים, 8.10.2026.pdf'),
    '4.10.2026.pdf': ('8435', 'פרוטוקול משפט המולים, 4.10.2026.pdf'),
    '5.10.2026.pdf': ('8434', 'פרוטוקול משפט המולים, 5.10.2026.pdf'),
    '16.9.26.pdf': ('8416', 'פרוטוקול משפט המולים, 16.9.26.pdf'),
    '22.9.26.pdf': ('8415', 'פרוטוקול משפט המולים, 22.9.26.pdf'),
    '15.9.26.pdf': ('8414', 'פרוטוקול משפט המולים, 15.9.26.pdf'),
    '7.6.2016.pdf': ('8349', 'פרוטוקול משפט המולים, 7.6.2016.pdf'),
    '8.6.2016.pdf': ('8348', 'פרוטוקול משפט המולים, 8.6.2016.pdf'),
    '14.6.2016.pdf': ('8347', 'פרוטוקול משפט המולים, 14.6.2016.pdf'),
}
name_to_id.update(part_a_154_156)

# Also check all 42 target items from steps 152..166
expected_bases = [
    '26.10.26.pdf','28.10.26.pdf','22.10.26.pdf','25.10.26.pdf','21.10.26.pdf','20.10.26.pdf','11.10.26.pdf','12.10.26.pdf',
    '8.10.2026.pdf','4.10.2026.pdf','5.10.2026.pdf','16.9.26.pdf','22.9.26.pdf','15.9.26.pdf','7.6.2016.pdf','8.6.2016.pdf','14.6.2016.pdf',
    '20.7.2026.pdf','14.7.2026.pdf','15.7.2026.pdf','19.7.2026.pdf','7.7.2026.pdf','8.7.2026.pdf','13.7.2026.pdf','6.7.2026.pdf',
    '28.6.26.pdf','29.6.26.pdf','30.6.26.pdf','22.6.2026.pdf','23.6.2026.pdf','24.6.2026.pdf',
    '16.6.26.pdf','17.6.26.pdf','21.6.26.pdf','9.6.26.pdf','2.6.2026.pdf','1.6.2026.pdf',
    '31.5.2026.pdf','26.5.2026.pdf','19.5.2026.pdf','24.5.2026.pdf','25.5.2026.pdf'
]

moved = 0
missing = []
for b in expected_bases:
    src = os.path.join(dl_dir, b)
    if not os.path.exists(src):
        missing.append(b)
        continue
    mid, orig = name_to_id[b]
    dst = os.path.join(dst_dir, f'tg_{mid}_{b}')
    shutil.move(src, dst)
    manifest[mid] = {
        'id': mid,
        'originalName': orig,
        'suggestedFilename': orig,
        'stagedPath': dst,
        'size': os.path.getsize(dst)
    }
    moved += 1

# Remove the 5 _1 duplicate retries in downloads/ if matching original was moved
for dup_b in ['8.10.2026_1.pdf','4.10.2026_1.pdf','5.10.2026_1.pdf','16.9.26_1.pdf','22.9.26_1.pdf']:
    dp = os.path.join(dl_dir, dup_b)
    if os.path.exists(dp):
        os.remove(dp)

with open(manifest_path, 'w', encoding='utf-8') as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
print(f'Moved {moved}/42 TG files, missing={missing}, total_in_manifest={len(manifest)}')
