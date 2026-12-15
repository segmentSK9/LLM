"""Blind rating of garment pairs by a human, to fill benchmark/results/human_ratings.csv.

    streamlit run benchmark/rate_pairs.py

Shows one pair at a time WITHOUT the LLM and rule scores; every click is saved to the CSV at once,
so the session can be stopped and resumed. Then run `python -m benchmark.evaluate` for the correlation.
"""
import csv
from pathlib import Path
import streamlit as st

CSV = Path(__file__).parent / 'v1' / 'results' / 'human_ratings.csv'  # v1 pair study
LABELS = {1: '1 · ne vont pas ensemble', 2: '2 · plutôt non', 3: '3 · neutre', 4: '4 · plutôt oui', 5: '5 · vont très bien ensemble'}


def load():
    with CSV.open(encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f))
    return rows


def save(rows):
    tmp = CSV.with_suffix('.tmp')
    with tmp.open('w', encoding='utf8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    tmp.replace(CSV)


st.set_page_config(page_title='Notation des paires', layout='centered')
st.title('Ces deux vêtements vont-ils ensemble ?')
rows = load()
todo = [r for r in rows if not r['human_rating'].strip()]
done = len(rows) - len(todo)
st.progress(done / len(rows), text=f'{done} / {len(rows)} paires notées')

if not todo:
    st.success('Toutes les paires sont notées. Lance `python -m benchmark.evaluate` pour la corrélation.')
    if st.button('Recommencer la dernière note'):
        rows[-1]['human_rating'] = ''; save(rows); st.rerun()
    st.stop()

r = todo[0]
c1, c2 = st.columns(2)
c1.subheader('Vêtement A'); c1.write(r['garment_a'])
c2.subheader('Vêtement B'); c2.write(r['garment_b'])
st.caption(f"{r['pair_id']} · garde-robe {r['wardrobe_id']} — note ton propre avis, sans réfléchir trop longtemps.")

cols = st.columns(5)
for k, col in zip(range(1, 6), cols):
    if col.button(LABELS[k], key=f"{r['pair_id']}-{k}", use_container_width=True):
        r['human_rating'] = str(k); save(rows); st.rerun()

rated = [x for x in rows if x['human_rating'].strip()]
if rated and st.button('↩ Annuler la note précédente'):
    rated[-1]['human_rating'] = ''; save(rows); st.rerun()
