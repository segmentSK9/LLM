"""60 additional, deliberately unusual garment pairs for the human rating (ids P061-P120).

  python -m benchmark.original_pairs                 writes benchmark/results/human_ratings_nouvelles.csv (empty human_rating)
  python -m benchmark.original_pairs --build-llm     also rates these pairs with the local 7B LLM (Ollama must be running)
                                                      and rewrites the CSV with the llm_score column filled

The garments use colours, cuts and styles that are absent from the first 60 pairs (mustard, teal, lavender, rust,
plum, emerald, coral, lime ...; streetwear, vintage, bohemian, avant-garde ...). The sample is balanced over the five
pair types (top/bottom, top/shoes, bottom/shoes, jacket/top, jacket/bottom) and no garment appears more than 4 times.
Nothing is simulated: human_rating stays empty until people fill it with rate_pairs.py.
"""
import argparse, csv, json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cpsat_planner import PAIR_TYPES
from compatibility import rule_score, describe, signature

RES = Path(__file__).parent / 'results'
OUT = RES / 'human_ratings_nouvelles.csv'
COMPAT_CACHE = Path(__file__).parent / 'data' / 'compat_cache.json'
FIELDS = ['pair_id', 'wardrobe_id', 'garment_a', 'garment_b', 'human_rating', 'llm_score', 'rule_score']

# (category, colour, name, formality, style)
RAW = [
    # ---- casual
    ('top', 'mustard', 'Mustard knit polo', 'casual', 'vintage'),
    ('top', 'teal', 'Teal oversized hoodie', 'casual', 'streetwear'),
    ('top', 'lavender', 'Lavender boxy sweatshirt', 'casual', 'streetwear'),
    ('top', 'rust', 'Rust corduroy shirt', 'casual', 'vintage'),
    ('top', 'mint', 'Mint striped tee', 'casual', 'retro'),
    ('top', 'coral', 'Coral graphic tee', 'casual', 'streetwear'),
    ('top', 'turquoise', 'Turquoise hawaiian shirt', 'casual', 'bohemian'),
    ('top', 'black', 'Black mesh long-sleeve top', 'casual', 'avant-garde'),
    ('bottom', 'purple', 'Purple wide-leg trousers', 'casual', 'streetwear'),
    ('bottom', 'mustard', 'Mustard corduroy trousers', 'casual', 'vintage'),
    ('bottom', 'lilac', 'Lilac parachute pants', 'casual', 'streetwear'),
    ('bottom', 'rust', 'Rust tiered maxi skirt', 'casual', 'bohemian'),
    ('bottom', 'cream', 'Cream baggy jeans', 'casual', 'streetwear'),
    ('bottom', 'emerald', 'Emerald carpenter pants', 'casual', 'streetwear'),
    ('bottom', 'orange', 'Orange track pants', 'casual', 'sporty'),
    ('bottom', 'silver', 'Silver metallic mini skirt', 'casual', 'avant-garde'),
    ('shoes', 'lime', 'Lime chunky sneakers', 'casual', 'streetwear'),
    ('shoes', 'purple', 'Purple high-top sneakers', 'casual', 'streetwear'),
    ('shoes', 'mustard', 'Mustard suede boots', 'casual', 'vintage'),
    ('shoes', 'teal', 'Teal retro trainers', 'casual', 'retro'),
    ('shoes', 'pink', 'Pink platform sneakers', 'casual', 'streetwear'),
    ('shoes', 'rust', 'Rust leather work boots', 'casual', 'vintage'),
    ('shoes', 'white', 'White chunky platform sneakers', 'casual', 'streetwear'),
    ('jacket', 'orange', 'Orange windbreaker', 'casual', 'sporty'),
    ('jacket', 'lavender', 'Lavender satin bomber', 'casual', 'streetwear'),
    ('jacket', 'teal', 'Teal quilted liner jacket', 'casual', 'vintage'),
    ('jacket', 'mustard', 'Mustard corduroy jacket', 'casual', 'vintage'),
    ('jacket', 'emerald', 'Emerald varsity jacket', 'casual', 'retro'),
    ('jacket', 'coral', 'Coral kimono jacket', 'casual', 'bohemian'),
    ('jacket', 'black', 'Black leather biker jacket', 'casual', 'avant-garde'),
    ('jacket', 'lilac', 'Lilac cropped puffer', 'casual', 'streetwear'),
    # ---- formal
    ('top', 'lavender', 'Lavender silk shirt', 'formal', 'minimal'),
    ('top', 'mustard', 'Mustard silk blouse', 'formal', 'classic'),
    ('top', 'teal', 'Teal satin blouse', 'formal', 'classic'),
    ('top', 'plum', 'Plum fine-knit turtleneck', 'formal', 'minimal'),
    ('top', 'coral', 'Coral poplin shirt', 'formal', 'classic'),
    ('top', 'mint', 'Mint oxford shirt', 'formal', 'classic'),
    ('top', 'rust', 'Rust silk shirt', 'formal', 'minimal'),
    ('bottom', 'emerald', 'Emerald silk midi skirt', 'formal', 'minimal'),
    ('bottom', 'plum', 'Plum tailored trousers', 'formal', 'classic'),
    ('bottom', 'mustard', 'Mustard pleated trousers', 'formal', 'classic'),
    ('bottom', 'teal', 'Teal wool trousers', 'formal', 'classic'),
    ('bottom', 'rust', 'Rust pencil skirt', 'formal', 'classic'),
    ('bottom', 'lilac', 'Lilac wide-leg trousers', 'formal', 'minimal'),
    ('bottom', 'orange', 'Orange tailored trousers', 'formal', 'classic'),
    ('shoes', 'plum', 'Plum suede loafers', 'formal', 'classic'),
    ('shoes', 'teal', 'Teal leather oxford shoes', 'formal', 'classic'),
    ('shoes', 'mustard', 'Mustard derby shoes', 'formal', 'classic'),
    ('shoes', 'emerald', 'Emerald velvet loafers', 'formal', 'classic'),
    ('shoes', 'rust', 'Rust leather brogues', 'formal', 'classic'),
    ('shoes', 'coral', 'Coral leather loafers', 'formal', 'minimal'),
    ('jacket', 'plum', 'Plum velvet blazer', 'formal', 'classic'),
    ('jacket', 'emerald', 'Emerald tailored blazer', 'formal', 'classic'),
    ('jacket', 'mustard', 'Mustard wool blazer', 'formal', 'classic'),
    ('jacket', 'teal', 'Teal tuxedo jacket', 'formal', 'classic'),
    ('jacket', 'lilac', 'Lilac linen blazer', 'formal', 'minimal'),
    ('jacket', 'rust', 'Rust suede jacket', 'formal', 'classic'),
    ('jacket', 'orange', 'Orange tailored blazer', 'formal', 'classic'),
]
GARMENTS = [dict(id=f'orig_{i + 1:02}', name=n, category=c, color=col, formality=f, warmth=2, available=True,
                 style=s, wear_count=0) for i, (c, col, n, f, s) in enumerate(RAW)]


def all_pairs():
    out = []
    for ca, cb in PAIR_TYPES:
        out += [(ca + cb, a, b) for a in GARMENTS if a['category'] == ca
                for b in GARMENTS if b['category'] == cb and b['formality'] == a['formality']]
    return out


def sample(n=60, seed=0, max_use=4):
    rng = random.Random(seed); pool = all_pairs(); rng.shuffle(pool)
    kinds = [ca + cb for ca, cb in PAIR_TYPES]; per = n // len(kinds); chosen = []; use = {}
    for kind in kinds:
        # spread the rule score within each type (low / mid / high) so the sample is not all "0.5"
        cand = sorted((p for p in pool if p[0] == kind), key=lambda p: rule_score(p[1], p[2]))
        third = [cand[i * len(cand) // 3:(i + 1) * len(cand) // 3] for i in range(3)]
        for r in range(per):
            for t in (third[r % 3], third[(r + 1) % 3], third[(r + 2) % 3]):
                p = next((p for p in t if p not in chosen and use.get(p[1]['id'], 0) < max_use and use.get(p[2]['id'], 0) < max_use), None)
                if p: chosen.append(p); use[p[1]['id']] = use.get(p[1]['id'], 0) + 1; use[p[2]['id']] = use.get(p[2]['id'], 0) + 1; break
    rng.shuffle(chosen)
    return [(a, b) for _, a, b in chosen[:n]]


def llm_scores(pairs):
    """Rate the chosen pairs with the 7B model (both orderings, like the rest of the benchmark). Needs Ollama."""
    from compatibility import CompatibilityMatrix
    m = CompatibilityMatrix(COMPAT_CACHE)
    groups = {}
    for a, b in pairs:
        for anchor, cand in ((a, b), (b, a)):
            if m._key(anchor, cand) not in m.ratings:
                groups.setdefault((signature(anchor), cand['category']), (anchor, {}))[1][signature(cand)] = cand
    rng = random.Random(0); jobs = []
    for _, (anchor, cands) in sorted(groups.items()):
        cands = sorted(cands.values(), key=signature); rng.shuffle(cands)
        jobs += [(anchor, cands[i:i + m.chunk]) for i in range(0, len(cands), m.chunk)]
    for k, (anchor, cands) in enumerate(jobs, 1):
        m._rate(anchor, cands); print(f'LLM call {k}/{len(jobs)}', flush=True)
    return m


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=60); ap.add_argument('--build-llm', action='store_true')
    ap.add_argument('--start', type=int, default=61, help='first pair number (P061 ...)')
    a = ap.parse_args()
    if OUT.exists() and not a.build_llm:
        raise SystemExit(f'{OUT} exists; delete it first (or use --build-llm to fill its llm_score).')
    pairs = sample(a.n)
    m = llm_scores(pairs) if a.build_llm else None
    if m is None and COMPAT_CACHE.exists():
        ratings = json.loads(COMPAT_CACHE.read_text(encoding='utf8'))
        class _M:  # read-only lookup, no Ollama needed
            def score(self, x, y):
                import compatibility as C
                r = [ratings[k]['r'] for k in (f'{C.PROMPT_VERSION}|qwen2.5:7b|{signature(x)}||{signature(y)}', f'{C.PROMPT_VERSION}|qwen2.5:7b|{signature(y)}||{signature(x)}') if k in ratings]
                return (sum(r) / len(r) - 1) / 4 if r else None
        m = _M()
    RES.mkdir(parents=True, exist_ok=True)
    with OUT.open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f); w.writerow(FIELDS)
        for k, (x, y) in enumerate(pairs):
            s = m.score(x, y) if m else None
            w.writerow([f'P{a.start + k:03}', 'ORIG', describe(x), describe(y), '', '' if s is None else round(s, 3), round(rule_score(x, y), 3)])
    print(f'{len(pairs)} pairs written to {OUT}' + ('' if a.build_llm else ' (llm_score empty: run with --build-llm on the PC with Ollama)'))


if __name__ == '__main__':
    main()
