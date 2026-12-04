import json
import re

with open(r'd:\netanyahu_trails\catalog\telegram_files.json', encoding='utf-8') as f:
    tg = json.load(f)

keep = []
drop = []
for x in tg:
    nm = x.get('name', '')
    low = nm.lower()
    if not low.endswith('.pdf'):
        drop.append(('not_pdf', x))
        continue
    # Explicit known non-trial noise from The7Eye general channel
    if any(bad in nm for bad in [
        'Tibi Ahmad', 'Seder_Gov', 'Gaza', 'מעקב-שבכ', 'TEHOM_', 'Kan_NKvilot',
        'ועדת_דותן', 'לובי_99', 'הארץ', 'Report-presentation', 'טיוטת קוד אתי',
        'קוד אתי', 'דוח ', 'מכון', 'חוק_', 'הסדר_ניגוד', 'עתירה_בגץ'
    ]):
        # wait: keep anything mentioning מולים/נתניהו/67104/מנדלבליט even if it looks unusual
        if not any(good in nm for good in ['מולים', 'מו"לים', 'נתניהו', '67104', 'מנדלבליט']):
            drop.append(('noise_keyword', x))
            continue
    # Keep protocols, trial docs, letters, 2020-2023 hex UUIDs (we will verify PDF text header via PyMuPDF!)
    if (
        any(good in nm for good in ['מולים', 'מו"לים', 'נתניהו', 'פרוטוקול', 'החלטה', 'אישום', 'מנדלבליט', '21016820', '1682-21', 'מכתב'])
        or re.match(r'^[0-9a-f_]{12,}\.pdf$', low)
        or re.match(r'^\d{1,2}\.\d{1,2}\.\d{2,4}\.pdf$', low)
        or re.match(r'^\d{1,2}_\d{1,2}_\d{2,4}', low)
        or re.match(r'^\d+_\d+\.pdf$', low)
    ):
        keep.append(x)
    else:
        drop.append(('other_pdf', x))

print(f'Total TG items: {len(tg)}')
print(f'Keep candidate official PDFs: {len(keep)}')
print(f'Dropped: {len(drop)}')
print('\n--- ALL DROPPED ITEMS (verify no false drops!) ---')
for reason, x in drop:
    print(f"  [{reason}] id={x.get('id')} | name={x.get('name')} | meta={x.get('meta')}")

print('\n--- KEEP ITEMS WITHOUT NUMERIC ID (need lookup by name) ---')
no_id_keep = [x for x in keep if not x.get('id')]
print('Count:', len(no_id_keep))
for x in no_id_keep:
    print(' ', x.get('name'), '|', x.get('meta'))

with open(r'd:\netanyahu_trails\catalog\telegram_candidates.json', 'w', encoding='utf-8') as f:
    json.dump(keep, f, ensure_ascii=False, indent=2)
