import glob
import json
import os
import re

tg_out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
by_id = {}
unid = {}

for fp in sorted(glob.glob(os.path.join(tg_out_dir, 'step_*.json'))):
    with open(fp, encoding='utf-8') as f:
        try:
            d = json.load(f)
        except Exception:
            continue
    val = d.get('value')
    if not isinstance(val, dict):
        continue
    for key in ['items', 'z_items']:
        if isinstance(val.get(key), list):
            for it in val[key]:
                if not isinstance(it, dict):
                    continue
                mid = it.get('id')
                if mid:
                    by_id[str(mid)] = it
                else:
                    unid[(it.get('name', ''), it.get('meta', ''))] = it
    for tkey in ['currentText', 'rightText']:
        txt = val.get(tkey)
        if isinstance(txt, str) and txt.strip():
            lines = [l.strip() for l in txt.splitlines() if l.strip()]
            i = 0
            while i < len(lines):
                if '•' in lines[i] and i > 0:
                    name = lines[i-1]
                    meta = lines[i]
                    ext = lines[i-2] if (i >= 2 and lines[i-2] in ('pdf', 'docx', 'doc', 'zip')) else ''
                    if name not in ('Media', 'Files', 'Links', 'Music', 'GIF', 'Voice', 'Polls', 'Similar Channels'):
                        unid[(name, meta)] = {'id': None, 'ext': ext, 'name': name, 'meta': meta}
                i += 1

# Merge unid only if (name, meta) not already in by_id
id_keys = {(v.get('name', ''), v.get('meta', '')) for v in by_id.values()}
all_items = list(by_id.values())
for k, v in unid.items():
    if k not in id_keys:
        all_items.append(v)

all_items.sort(key=lambda x: int(x['id']) if x.get('id') and str(x['id']).isdigit() else -1, reverse=True)
with open(r'd:\netanyahu_trails\catalog\telegram_files.json', 'w', encoding='utf-8') as f:
    json.dump(all_items, f, ensure_ascii=False, indent=2)

# Parse dates from Telegram trial files
trial_items = []
for x in all_items:
    nm = x.get('name', '')
    if not nm.lower().endswith('.pdf'):
        continue
    if any(k in nm for k in ['מולים', 'מו"לים', 'נתניהו', 'פרוטוקול', 'החלטה', 'אישום', 'מנדלבליט', '21016820', '1682-21', 'מכתב']) or re.match(r'^[0-9a-f_]{12,}\.pdf$', nm, re.I) or re.match(r'^\d{1,2}\.\d{1,2}\.\d{2,4}\.pdf$', nm):
        trial_items.append(x)

print(f'Total Telegram unique items: {len(all_items)} (with id: {len(by_id)}, unid extra: {len(all_items)-len(by_id)})')
print(f'Candidate trial PDFs in Telegram: {len(trial_items)}')
print('Items without numeric id:', len([x for x in trial_items if not x.get('id')]))
print('Oldest 15 by id:', [(x.get('id'), x.get('name'), x.get('meta')) for x in sorted([i for i in trial_items if i.get('id')], key=lambda z: int(z['id']))[:15]])

# Check which dates in late 2026 are in Telegram vs Site B
with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    sb = json.load(f)

print('\nTelegram Nov-Dec 2026 files:')
for x in trial_items[:25]:
    print(' ', x.get('id'), x.get('name'), x.get('meta'))
