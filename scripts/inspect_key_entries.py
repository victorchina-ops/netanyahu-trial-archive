import json

with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    data = json.load(f)

ugc = data['ugc']
print('=== Key named UGC items ===')
for x in ugc:
    t = x.get('title', '')
    if any(k in t for k in ['אישום', 'מענה', 'תשובה', 'פרוטוקול', 'החלטה', 'עליון', 'חשדות', 'ביטול']):
        print(f"id={x['ugcdocid']} | avail={x['available']} | cens={x['censored']} | p={x['pages']} | up={x['uploaded']} | title={t}")

print('\n=== 2026 UGC items (last 30) ===')
ugc_2026 = [x for x in ugc if (x.get('uploaded') or '').endswith('2026')]
for x in ugc_2026[-30:]:
    print(f"id={x['ugcdocid']} | avail={x['available']} | p={x['pages']} | up={x['uploaded']} | title={x['title']}")

print('\n=== Largest Decisions (>=4 pages) ===')
for x in data['documents']['decisions']:
    if (x.get('pages') or 0) >= 4:
        print(f"num={x['number']} | avail={x['available']} | p={x['pages']} | date={x['date']} | title={x['title']}")

print('\n=== Censored / Unavailable UGC count & sample ===')
unavail_ugc = [x for x in ugc if not x.get('available')]
print('Total unavailable UGC:', len(unavail_ugc))
for x in unavail_ugc[:15]:
    print(f"id={x['ugcdocid']} | cens={x['censored']} | p={x['pages']} | up={x['uploaded']} | title={x['title']}")

print('\n=== Unavailable Decisions ===')
unavail_dec = [x for x in data['documents']['decisions'] if not x.get('available')]
print('Total unavailable decisions:', len(unavail_dec))
for x in unavail_dec:
    print(f"num={x['number']} | date={x['date']} | title={x['title']}")
