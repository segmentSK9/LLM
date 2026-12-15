import csv
import pytest
from benchmark.human.analysis import krippendorff_interval, summary


def test_alpha_perfect_and_random():
    assert krippendorff_interval({'a': [1, 1], 'b': [5, 5], 'c': [3, 3]}) == pytest.approx(1.0)
    assert krippendorff_interval({'a': [1, 5], 'b': [5, 1], 'c': [3, 3]}) < 0.2


def test_summary_without_ratings_is_unavailable(tmp_path):
    assert summary(tmp_path)['available'] is False


def test_summary_with_ratings(tmp_path):
    key = [dict(outfit_id=f'O{i}', run='S4' if i % 2 else 'S1', request_id='R', wardrobe_id='W1', day='Monday',
                compat_llm=i / 10, compat_rules=(10 - i) / 10) for i in range(10)]
    with (tmp_path / 'key.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(key[0])); w.writeheader(); w.writerows(key)
    (tmp_path / 'ratings').mkdir()
    for rater, noise in (('a', 0), ('b', 1)):
        with (tmp_path / 'ratings' / f'{rater}.csv').open('w', newline='') as f:
            w = csv.writer(f); w.writerow(['outfit_id', 'rating'])
            for i in range(10): w.writerow([f'O{i}', min(5, 1 + i // 2 + (noise if i == 3 else 0))])
    s = summary(tmp_path)
    assert s['available'] and s['raters'] == 2 and s['krippendorff_alpha_interval'] > 0.8
    assert s['rho_compat_llm']['rho'] > 0.9 and s['rho_compat_rules']['rho'] < -0.9
    assert s['rho_difference_llm_minus_rules']['lo'] > 0
