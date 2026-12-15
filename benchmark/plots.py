"""Comparison figures from benchmark/results/summary.json (and personas/rounds.csv, models/models.csv when present).

    python -m benchmark.plots        -> benchmark/results/figures/*.png

Colour follows the system (fixed slot per system, palette: dataviz reference categorical theme), never the rank.
Error bars are the 95% intervals stored in summary.json. Every figure is also available as a table in comparison.md.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
RES = Path(__file__).parent / 'results'
FIG = RES / 'figures'
SLOTS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#8f5bd6', '#9c9c9c']
SYSTEM_SLOT = {'S4': 0, 'S1': 1, 'S2': 2, 'S3': 3, 'S3o': 4, 'S0': 7}
TEXT, GRID = '#2b2b2b', '#e4e4e4'


def colour(run: str) -> str:
    return SLOTS[SYSTEM_SLOT.get(run.split('@')[0].split('~')[0], 6)]


def _style(ax, ylabel):
    ax.set_ylabel(ylabel, color=TEXT); ax.tick_params(colors=TEXT, labelsize=8)
    ax.grid(axis='y', color=GRID, linewidth=0.8); ax.set_axisbelow(True)
    for s in ('top', 'right'): ax.spines[s].set_visible(False)
    for s in ('left', 'bottom'): ax.spines[s].set_color(GRID)


def _bars(ax, runs, vals, los, his, pct=True):
    xs = range(len(runs))
    for x, r, v, lo, hi in zip(xs, runs, vals, los, his):
        if v is None: continue
        para = r.endswith('~para')
        ax.bar(x, v, width=0.6, color='white' if para else colour(r), edgecolor=colour(r) if para else 'white', linewidth=2, hatch='///' if para else None)
        if lo is not None: ax.errorbar(x, v, yerr=[[v - lo], [hi - v]], color=TEXT, linewidth=1, capsize=3)
        ax.text(x, (hi if hi is not None else v) + (0.02 if pct else 0), f'{v:.0%}' if pct else f'{v:.2f}', ha='center', va='bottom', fontsize=8, color=TEXT)
    ax.set_xticks(list(xs)); ax.set_xticklabels([r.replace('@', '\n@') for r in runs], fontsize=7)


def bar_figure(summary, metric, title, ylabel, name, view='all', pct=True, key='rate'):
    s = summary[view]; runs = [r for r in s if s[r].get(metric) and s[r][metric].get(key) is not None]
    if not runs: return
    fig, ax = plt.subplots(figsize=(max(4, 1.1 * len(runs)), 3.2))
    _bars(ax, runs, [s[r][metric][key] for r in runs], [s[r][metric]['lo'] for r in runs], [s[r][metric]['hi'] for r in runs], pct)
    if pct: ax.set_ylim(0, 1.12)
    _style(ax, ylabel); ax.set_title(title, fontsize=10, color=TEXT, loc='left')
    fig.tight_layout(); fig.savefig(FIG / name, dpi=160); plt.close(fig)


def line_by(summary, view, xlabel, name, title):
    data = summary.get(view, {})
    runs = [r for r in data if len(data[r]) > 1]
    if not runs: return
    fig, ax = plt.subplots(figsize=(6, 3.4))
    markers = 'osD^vP*X'
    for k, r in enumerate(runs):
        gs = sorted(data[r], key=lambda g: int(g)); xs = [int(g) + (k - len(runs) / 2) * 0.04 for g in gs]; ys = [data[r][g]['correct']['rate'] for g in gs]
        ax.plot(xs, ys, color=colour(r), linewidth=2, linestyle='--' if r.endswith('~para') else '-', marker=markers[k % 8], markersize=6,
                markeredgecolor='white', markeredgewidth=1.2, label=r)
    ax.set_ylim(0, 1.05); ax.set_xlabel(xlabel, color=TEXT); _style(ax, 'Correct outcome')
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.legend(fontsize=7, frameon=False, loc='upper left', bbox_to_anchor=(1.01, 1.0)); ax.set_title(title, fontsize=10, color=TEXT, loc='left')
    fig.tight_layout(); fig.savefig(FIG / name, dpi=160); plt.close(fig)


def cost_figure(summary):
    s = summary['all']; runs = [r for r in s if s[r]['seconds']['mean'] is not None]
    fig, axes = plt.subplots(1, 2, figsize=(max(7, 1.6 * len(runs)), 3.2))
    for ax, metric, label in ((axes[0], 'llm_calls', 'LLM calls per request'), (axes[1], 'seconds', 'Seconds per request')):
        _bars(ax, runs, [s[r][metric]['mean'] for r in runs], [s[r][metric]['lo'] for r in runs], [s[r][metric]['hi'] for r in runs], pct=False)
        _style(ax, label)
    axes[0].set_title('Cost per request (mean, 95% CI)', fontsize=10, color=TEXT, loc='left')
    fig.tight_layout(); fig.savefig(FIG / 'cost.png', dpi=160); plt.close(fig)


def personas_figure():
    path = RES / 'personas' / 'rounds.csv'
    if not path.exists(): return
    rows = list(csv.DictReader(path.open(encoding='utf8')))
    fig, ax = plt.subplots(figsize=(6, 3.4))
    for cond, col, style in (('control', '#9c9c9c', '--'), ('learning', SLOTS[0], '-')):
        rounds = sorted({int(r['round']) for r in rows})
        ys = []
        for k in rounds:
            sel = [r for r in rows if r['condition'] == cond and int(r['round']) == k]
            ys.append(sum(int(r['rejected']) for r in sel) / max(1, sum(int(r['outfits']) for r in sel)))
        ax.plot(rounds, ys, color=col, linestyle=style, linewidth=2, marker='o', markersize=5, markeredgecolor='white', label=cond)
        ax.text(rounds[-1] + 0.15, ys[-1], cond, fontsize=8, color=TEXT, va='center')
    ax.set_xlabel('Feedback round (3-day plan per round)', color=TEXT); _style(ax, 'Outfits rejected by persona')
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0)); ax.set_ylim(0, None)
    ax.legend(fontsize=7, frameon=False); ax.set_title('Preference adaptation: 4 personas x 5 wardrobes', fontsize=10, color=TEXT, loc='left')
    fig.tight_layout(); fig.savefig(FIG / 'personas.png', dpi=160); plt.close(fig)


def models_figure():
    path = RES / 'models' / 'models.csv'
    if not path.exists(): return
    rows = list(csv.DictReader(path.open(encoding='utf8')))
    fig, ax = plt.subplots(figsize=(6, 3.4))
    rows = [r for r in rows if r['median_seconds']]
    if not rows: plt.close(fig); return
    for k, r in enumerate(rows):
        x, y = float(r['median_seconds']), float(r['f1'])
        ax.errorbar(x, y, yerr=[[y - float(r['f1_lo'])], [float(r['f1_hi']) - y]], fmt='o', color=SLOTS[k % 7], markersize=7, markeredgecolor='white', capsize=3)
        ax.annotate(r['run'], (x, y), textcoords='offset points', xytext=(6, 4), fontsize=8, color=TEXT)
    ax.set_xlabel('Median seconds per compile call', color=TEXT); _style(ax, 'Compilation F1')
    ax.set_title('Constraint compilation: accuracy vs latency per model', fontsize=10, color=TEXT, loc='left')
    fig.tight_layout(); fig.savefig(FIG / 'models.png', dpi=160); plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    summary = json.loads((RES / 'summary.json').read_text(encoding='utf8'))
    bar_figure(summary, 'correct', 'Correct outcome per run (95% CI)', 'Correct outcome', 'correct.png')
    bar_figure(summary, 'hard_satisfaction', 'Strict hard-constraint satisfaction, feasible requests', 'Plans meeting every constraint', 'hard_satisfaction.png')
    bar_figure(summary, 'compile_f1', 'Constraint compilation F1 (S2/S4: LLM, S3: rules)', 'F1', 'compile_f1.png', pct=False, key='mean')
    bar_figure(summary, 'coverage_7d', 'Wardrobe coverage in 7-day plans', 'Share of wardrobe worn', 'coverage_7d.png', pct=True, key='mean')
    bar_figure(summary, 'gini_7d', 'Gini of wear in 7-day plans (lower = more even)', 'Gini', 'gini_7d.png', pct=False, key='mean')
    line_by(summary, 'by_n_constraints', 'Number of stated hard constraints', 'by_constraints.png', 'Correct outcome vs number of constraints (H1)')
    line_by(summary, 'by_horizon', 'Planning horizon (days)', 'by_horizon.png', 'Correct outcome vs horizon (H1)')
    cost_figure(summary); personas_figure(); models_figure()
    print('figures in', FIG)


if __name__ == '__main__':
    main()
