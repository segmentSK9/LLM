"""Blind rating of outfits by one rater:  streamlit run benchmark/human/rate.py

Each rater enters a name; ratings go to benchmark/human/ratings/<name>.csv, saved after every click (resumable).
Raters see the garments only: never the system, the request or the automatic scores.
"""
import csv
import re
from pathlib import Path
import streamlit as st

HERE = Path(__file__).parent
LABELS = {1: '1 · bad', 2: '2 · poor', 3: '3 · acceptable', 4: '4 · good', 5: '5 · excellent'}

st.set_page_config(page_title='Rate outfits', layout='centered')
st.title('How good is this outfit?')
st.caption('Judge how well the garments go together as one outfit (colours, style, dress code). Do not think too long.')
name = re.sub(r'[^a-z0-9_-]', '', st.text_input('Your rater name (letters/digits)').strip().lower())
if not name: st.stop()
outfits = list(csv.DictReader((HERE / 'outfits.csv').open(encoding='utf8')))
path = HERE / 'ratings' / f'{name}.csv'; path.parent.mkdir(exist_ok=True)
done = {r['outfit_id']: r['rating'] for r in csv.DictReader(path.open(encoding='utf8'))} if path.exists() else {}
todo = [o for o in outfits if o['outfit_id'] not in done]
st.progress(len(done) / len(outfits), text=f'{len(done)} / {len(outfits)} outfits rated')
if not todo: st.success('All outfits rated, thank you.'); st.stop()
o = todo[0]
for c in ('top', 'bottom', 'shoes', 'jacket'):
    if o[c]: st.write(f'**{c.title()}**: {o[c]}')
for k, col in zip(range(1, 6), st.columns(5)):
    if col.button(LABELS[k], key=f"{o['outfit_id']}-{k}", use_container_width=True):
        new = not path.exists()
        with path.open('a', newline='', encoding='utf8') as f:
            w = csv.writer(f)
            if new: w.writerow(['outfit_id', 'rating'])
            w.writerow([o['outfit_id'], k])
        st.rerun()
