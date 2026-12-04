import json
from collections import Counter

with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    data = json.load(f)

print('Top keys:', list(data.keys()))
print('Timestamps:', data.get('timestamps'))
docs = data.get('documents', {})
for k, v in docs.items():
    if isinstance(v, list):
        avail = sum(1 for x in v if x.get('available'))
        pages_sum = sum((x.get('pages') or 0) for x in v if x.get('available'))
        print(f'documents.{k}: total={len(v)}, available={avail}, avail_pages={pages_sum}')

ugc = data.get('ugc', [])
avail_ugc = [x for x in ugc if x.get('available')]
censored_ugc = [x for x in ugc if x.get('censored')]
print(f'ugc: total={len(ugc)}, available={len(avail_ugc)}, censored={len(censored_ugc)}, avail_pages={sum((x.get("pages") or 0) for x in avail_ugc)}')

dec_avail = [x for x in docs.get('decisions', []) if x.get('available')]
dec_pages = Counter()
for x in dec_avail:
    p = x.get('pages') or 0
    if p >= 10:
        dec_pages['>=10p'] += 1
    elif p >= 4:
        dec_pages['4-9p'] += 1
    else:
        dec_pages['1-3p'] += 1
print('Decisions page distribution:', dict(dec_pages))
print('Top 15 largest available decisions:', sorted([(x.get('pages') or 0, x.get('date'), x.get('number'), x.get('title')) for x in dec_avail], reverse=True)[:15])

ugc_pages = Counter()
for x in avail_ugc:
    p = x.get('pages') or 0
    if p >= 30:
        ugc_pages['>=30p'] += 1
    elif p >= 10:
        ugc_pages['10-29p'] += 1
    elif p >= 4:
        ugc_pages['4-9p'] += 1
    else:
        ugc_pages['1-3p'] += 1
print('UGC page distribution:', dict(ugc_pages))
print('Top 15 largest available UGC:', sorted([(x.get('pages') or 0, x.get('uploaded'), x.get('ugcdocid'), x.get('title')) for x in avail_ugc], reverse=True)[:15])

ugc_by_year = Counter((x.get('uploaded') or '')[:4] for x in avail_ugc)
print('Available UGC by year:', sorted(ugc_by_year.items()))
ugc_ge10_by_year = Counter((x.get('uploaded') or '')[:4] for x in avail_ugc if (x.get('pages') or 0) >= 10)
print('Available UGC >=10p by year:', sorted(ugc_ge10_by_year.items()))
