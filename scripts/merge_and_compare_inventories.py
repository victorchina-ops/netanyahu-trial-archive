import json
import os
import re
import fitz

dl = r'C:\Users\User\.gemini\antigravity\brain\e1382518-8e30-44fa-a5d7-17bba1e5c6c5\browser_sandbox\downloads'
for fn in ['26.11.26.pdf', '20-01-67104-_-_-5418-_.pdf']:
    p = os.path.join(dl, fn)
    doc = fitz.open(p)
    chars = sum(len(pg.get_text().strip()) for pg in doc)
    print(f'{fn}: pages={len(doc)}, size={os.path.getsize(p)}, chars={chars}')
    print('  page1[:300]:', repr(doc[0].get_text()[:300]))

# Merge Telegram step outputs
tg_out_dir = r'C:\Users\User\.gemini\antigravity\brain\f3eda5c4-c02e-4225-9b5e-7deec830f8d5\browser_sandbox\outputs'
step_files = ['step_65.json', 'step_24.json', 'step_28.json', 'step_34.json', 'step_38.json', 'step_43.json', 'step_45.json', 'step_47.json', 'step_16.json', 'step_30.json', 'step_32.json', 'step_36.json']
by_id = {}
no_id = []

for sf in step_files:
    fp = os.path.join(tg_out_dir, sf)
    if not os.path.exists(fp):
        continue
    with open(fp, encoding='utf-8') as f:
        d = json.load(f)
    val = d.get('value') or {}
    # Extract structured lists
    for key in ['items', 'z_items']:
        if isinstance(val.get(key), list):
            for it in val[key]:
                mid = it.get('id')
                if mid:
                    by_id[str(mid)] = it
                else:
                    no_id.append(it)
    # Check currentText / rightText if any
    for tkey in ['currentText', 'rightText']:
        txt = val.get(tkey)
        if isinstance(txt, str) and txt.strip():
            lines = [l.strip() for l in txt.splitlines() if l.strip()]
            i = 0
            while i < len(lines):
                if lines[i] in ('pdf', 'docx', 'doc', 'zip', 'png', 'jpg') and i + 2 < len(lines):
                    ext = lines[i]
                    name = lines[i+1]
                    meta = lines[i+2]
                    no_id.append({'id': None, 'ext': ext, 'name': name, 'meta': meta, 'source_step': sf})
                    i += 3
                elif '•' in lines[i] and i > 0:
                    name = lines[i-1]
                    meta = lines[i]
                    no_id.append({'id': None, 'ext': '', 'name': name, 'meta': meta, 'source_step': sf})
                    i += 1
                else:
                    i += 1

# Also map name+meta -> id from by_id to enrich no_id
by_key = {(v.get('name', ''), v.get('meta', '')): v for v in by_id.values()}
for it in no_id:
    k = (it.get('name', ''), it.get('meta', ''))
    if k not in by_key and it.get('name'):
        # Check if same name appears in by_id
        if not any(v.get('name') == it.get('name') and v.get('meta') == it.get('meta') for v in by_id.values()):
            by_key[k] = it

all_tg = sorted(by_key.values(), key=lambda x: int(x['id']) if x.get('id') and str(x['id']).isdigit() else -1, reverse=True)
with open(r'd:\netanyahu_trails\catalog\telegram_files.json', 'w', encoding='utf-8') as f:
    json.dump(all_tg, f, ensure_ascii=False, indent=2)

print(f'\nMerged Telegram unique items: {len(all_tg)} (with numeric id: {len(by_id)})')
# Classify Telegram files
trial_pdfs = []
noise = []
for x in all_tg:
    nm = x.get('name', '')
    if not nm.lower().endswith('.pdf'):
        noise.append(x)
        continue
    # Check if trial-related or UUID or ambiguous
    if any(k in nm for k in ['מולים', 'מו"לים', 'נתניהו', 'פרוטוקול', 'החלטה', 'אישום', 'מנדלבליט', '21016820', '1682-21', 'מכתב']) or re.match(r'^[0-9a-f_]{12,}\.pdf$', nm, re.I) or re.match(r'^\d{1,2}\.\d{1,2}\.\d{2,4}\.pdf$', nm):
        trial_pdfs.append(x)
    else:
        noise.append(x)

print(f'Telegram likely trial/candidate PDFs: {len(trial_pdfs)}, filtered out non-PDF/other: {len(noise)}')
print('Sample filtered-out items:', [(x.get('id'), x.get('name')) for x in noise[:25]])
print('Top 20 newest Telegram trial PDFs:', [(x.get('id'), x.get('name'), x.get('meta')) for x in trial_pdfs[:20]])
print('Oldest 15 Telegram trial PDFs:', [(x.get('id'), x.get('name'), x.get('meta')) for x in trial_pdfs[-15:]])
