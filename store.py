"""Local JSON persistence for the user's wardrobe, laundry state, wear history and settings.

Files live in data/user/ (git-ignored) or in REWEAR_DATA_DIR. On first run the
wardrobe is seeded from the synthetic data/wardrobe.json.
"""
import copy, json, os
from collections import Counter
from pathlib import Path
from schema import check_item, CATEGORIES

ROOT=Path(__file__).parent
SEED=ROOT/'data'/'wardrobe.json'
PREFIX={'top':'top','bottom':'pants','shoes':'shoes','jacket':'jacket'}
DEFAULT_SETTINGS={'city':'Paris','wear_limits':{'top':2,'bottom':4,'shoes':0,'jacket':0}}  # 0 = unlimited


class Store:
    def __init__(self, data_dir=None):
        self.dir=Path(data_dir or os.getenv('REWEAR_DATA_DIR') or ROOT/'data'/'user')
        self.dir.mkdir(parents=True,exist_ok=True)

    # ---------- low level ----------
    def _read(self, name, default):
        path=self.dir/name
        if not path.exists(): return copy.deepcopy(default)
        return json.loads(path.read_text(encoding='utf8'))

    def _write(self, name, data):
        path=self.dir/name; tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
        tmp.replace(path)

    # ---------- wardrobe ----------
    def wardrobe(self):
        if not (self.dir/'wardrobe.json').exists():
            self._write('wardrobe.json',json.loads(SEED.read_text(encoding='utf8')))
        return self._read('wardrobe.json',[])

    def _save_wardrobe(self, items):
        ids=[x['id'] for x in items]
        if len(ids)!=len(set(ids)): raise ValueError('Duplicate garment IDs')
        for x in items: check_item(x)
        self._write('wardrobe.json',items)

    def _new_id(self, category, items):
        prefix=PREFIX[category]; used=set()
        for x in items:
            head,_,num=x['id'].rpartition('_')
            if head==prefix and num.isdigit(): used.add(int(num))
        return f'{prefix}_{max(used,default=0)+1:02}'

    def add_item(self, name, category, color, formality, warmth, available=True):
        if category not in CATEGORIES: raise ValueError('Invalid category')
        items=self.wardrobe()
        item=dict(id=self._new_id(category,items),name=name.strip(),category=category,color=color,formality=formality,warmth=warmth,available=available)
        check_item(item); items.append(item); self._save_wardrobe(items)
        return item

    def update_item(self, item_id, **fields):
        items=self.wardrobe()
        for x in items:
            if x['id']==item_id:
                if 'id' in fields or 'category' in fields and fields['category']!=x['category']:
                    raise ValueError('ID and category cannot be changed; delete and re-add the garment instead')
                x.update({k:(v.strip() if isinstance(v,str) else v) for k,v in fields.items()})
                self._save_wardrobe(items); return x
        raise ValueError('Unknown garment')

    def delete_item(self, item_id):
        items=self.wardrobe(); kept=[x for x in items if x['id']!=item_id]
        if len(kept)==len(items): raise ValueError('Unknown garment')
        self._save_wardrobe(kept)
        laundry=self.laundry(); laundry.pop(item_id,None); self._write('laundry.json',laundry)

    # ---------- settings ----------
    def settings(self):
        s=self._read('settings.json',DEFAULT_SETTINGS)
        s['wear_limits']={**DEFAULT_SETTINGS['wear_limits'],**s.get('wear_limits',{})}
        return {**DEFAULT_SETTINGS,**s}

    def save_settings(self, **fields):
        s=self.settings(); s.update(fields)
        for c,v in s['wear_limits'].items():
            if c not in CATEGORIES or type(v) is not int or v<0: raise ValueError('Invalid wear limit')
        self._write('settings.json',s); return s

    # ---------- laundry & history ----------
    def laundry(self):
        """Wears since the last wash, per garment ID."""
        return self._read('laundry.json',{})

    def history(self):
        return self._read('history.json',[])

    def record_worn(self, date, outfit):
        """Record what was worn on an ISO date. Re-recording a date replaces the earlier entry."""
        ids={x['id'] for x in self.wardrobe()}
        pieces=[outfit.get(c) for c in ('top','bottom','shoes','jacket') if outfit.get(c)]
        if any(i not in ids for i in pieces): raise ValueError('Outfit contains unknown garments')
        history=self.history(); laundry=Counter(self.laundry())
        for entry in [h for h in history if h['date']==date]:
            for i in entry['items']:
                if laundry[i]>0: laundry[i]-=1
        history=[h for h in history if h['date']!=date]+[dict(date=date,items=pieces)]
        history.sort(key=lambda h:h['date'])
        laundry.update(pieces)
        self._write('history.json',history); self._write('laundry.json',{k:v for k,v in laundry.items() if v>0})

    def wash(self, item_ids=None):
        """Reset the wear counter of the given garments (all if None)."""
        laundry=self.laundry() if item_ids is not None else {}
        for i in item_ids or []: laundry.pop(i,None)
        self._write('laundry.json',laundry)

    # ---------- learned preferences (soft) and confirmed exclusions (hard) ----------
    def preferences(self):
        from preferences import Preferences
        return Preferences(self._read('preferences.json',{}))

    def save_preferences(self, prefs):
        self._write('preferences.json',prefs.to_dict())

    # ---------- planning view ----------
    def effective_wardrobe(self, respect_laundry=True):
        """Wardrobe annotated with remaining_wears (laundry capacity) and wear_count (lifetime)."""
        limits=self.settings()['wear_limits']; laundry=self.laundry()
        worn=Counter(i for h in self.history() for i in h['items'])
        items=self.wardrobe()
        for x in items:
            limit=limits.get(x['category'],0)
            x['remaining_wears']=max(limit-laundry.get(x['id'],0),0) if respect_laundry and limit else None
            x['wear_count']=worn.get(x['id'],0)
        return items
