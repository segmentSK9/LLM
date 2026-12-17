
import csv, itertools, random, statistics, sys
from pathlib import Path

RES = Path(__file__).parent / 'results'
RATERS = RES / 'raters'


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]: j += 1
            for k in range(i, j + 1): r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    if len(x) < 3: return None
    rx, ry = ranks(x), ranks(y)
    return statistics.correlation(rx, ry) if len(set(rx)) > 1 and len(set(ry)) > 1 else None


def read(path):
    return {r['pair_id']: r for r in csv.DictReader(path.open(encoding='utf8')) if r.get('human_rating', '').strip()}


def rho_ci(x, y, n=2000, seed=0):
    rho = spearman(x, y)
    if rho is None: return None
    rng = random.Random(seed); idx = range(len(x)); boots = []
    for _ in range(n):
        s = [rng.choice(idx) for _ in idx]; v = spearman([x[i] for i in s], [y[i] for i in s])
        if v is not None: boots.append(v)
    boots.sort()
    return rho, boots[int(.025 * len(boots))], boots[int(.975 * len(boots)) - 1]


def fmt(t): return 'n/a' if t is None else f'{t[0]:.2f} [{t[1]:.2f}, {t[2]:.2f}]'


def main():
    files = sorted(RATERS.glob('*.csv'))
    if not files: raise SystemExit(f'No rater file in {RATERS}')
    data = {}
    for f in files:  # maria.csv + maria__nouvelles.csv are the same rater: their pairs are combined
        data.setdefault(f.stem.split('__')[0], {}).update(read(f))
    ids = sorted(set.intersection(*[set(d) for d in data.values()]))
    if len(ids) < 10: raise SystemExit(f'Only {len(ids)} pairs rated by everybody')
    meta = {}
    for d in data.values(): meta.update(d)
    for name in ('human_ratings_vierge.csv', 'human_ratings_nouvelles.csv'):  # the rater copies of P061-P120 have no llm_score: read it from the pair lists
        if (RES / name).exists():
            for r in csv.DictReader((RES / name).open(encoding='utf8')):
                if r['pair_id'] in meta and not meta[r['pair_id']].get('llm_score', '').strip(): meta[r['pair_id']]['llm_score'] = r.get('llm_score', '')
    mean = [statistics.fmean(float(d[i]['human_rating']) for d in data.values()) for i in ids]
    md = ['# Human ratings vs LLM scores', '', f'Raters: {", ".join(data)} ; pairs rated by all: {len(ids)}.', '']
    if len(data) > 1:
        rhos = []
        for a, b in itertools.combinations(data, 2):
            r = spearman([float(data[a][i]['human_rating']) for i in ids], [float(data[b][i]['human_rating']) for i in ids])
            rhos.append(r); md.append(f'- agreement {a} vs {b}: rho = {r:.2f}' if r is not None else f'- {a} vs {b}: n/a')
        good = [r for r in rhos if r is not None]
        if good: md.append(f'- mean pairwise rho = {statistics.fmean(good):.2f}')
        md.append('')
    md += ['| Compared with the mean human rating | rho [95% CI] |', '|---|---|']
    for key, label in (('llm_score', '7B LLM compatibility score'), ('rule_score', 'colour-harmony rules')):
        ok = [k for k, i in enumerate(ids) if meta[i].get(key, '').strip()]  # pairs without an LLM score are skipped
        md.append(f'| {label} (n={len(ok)}) | {fmt(rho_ci([float(meta[ids[k]][key]) for k in ok], [mean[k] for k in ok]))} |')
    ref = next((p for p in (RES / 'reference_ratings.csv', RES.parent / 'v1' / 'results' / 'reference_ratings.csv') if p.exists()), RES / 'reference_ratings.csv')
    if ref.exists():
        judge = {r['pair_id']: r['judge_rating'] for r in csv.DictReader(ref.open(encoding='utf8')) if r.get('judge_rating', '').strip()}
        both = [k for k, i in enumerate(ids) if i in judge]
        if len(both) >= 10:
            md.append(f'| larger reference LLM (n={len(both)}) | {fmt(rho_ci([float(judge[ids[k]]) for k in both], [mean[k] for k in both]))} |')
    md += ['', 'Human ratings come from the people listed above; nothing here is simulated.']
    (RES / 'human_summary.md').write_text('\n'.join(md) + '\n', encoding='utf8')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
