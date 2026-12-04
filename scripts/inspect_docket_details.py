import json
from collections import Counter

with open(r'd:\netanyahu_trails\catalog\site_b_docket.json', encoding='utf-8') as f:
    data = json.load(f)

print('case:', data.get('case'))
print('title:', data.get('title'))
print('seifei_ishum:', data.get('seifei_ishum'))
print('pleas count:', len(data.get('pleas') or []), 'sample:', (data.get('pleas') or [])[:3])
print('sittings count:', len(data.get('sittings') or []))
if data.get('sittings'):
    print('sittings sample:', data['sittings'][:3], '...', data['sittings'][-3:])
print('censored_documents count:', len(data.get('censored_documents') or []))
if data.get('censored_documents'):
    print('censored sample:', data['censored_documents'][:5])
print('linked_cases count:', len(data.get('linked_cases') or []))
for lc in (data.get('linked_cases') or []):
    print('  linked:', lc)

ugc = data.get('ugc', [])
avail_ugc = [x for x in ugc if x.get('available')]
yr_counts = Counter()
yr_ge10_counts = Counter()
title_counts = Counter()
for x in avail_ugc:
    up = x.get('uploaded') or ''
    yr = up.split('/')[-1] if '/' in up else up[:4]
    yr_counts[yr] += 1
    if (x.get('pages') or 0) >= 10:
        yr_ge10_counts[yr] += 1
    title_counts[x.get('title', '')] += 1

print('Available UGC by year:', sorted(yr_counts.items()))
print('Available UGC >=10p by year:', sorted(yr_ge10_counts.items()))
print('Available UGC titles top 20:', title_counts.most_common(20))

# Check sample url and api_url
print('Sample available decision:', next(x for x in data['documents']['decisions'] if x.get('available')))
print('Sample unavailable decision:', next(x for x in data['documents']['decisions'] if not x.get('available')))
print('Sample available ugc:', avail_ugc[0], avail_ugc[-1])
