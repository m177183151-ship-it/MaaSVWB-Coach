from pathlib import Path
import json
import sqlite3
import os
import time
import tempfile
import hashlib

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / 'config' / 'coach'
HOME.mkdir(parents=True, exist_ok=True)
INDEX = json.loads((ROOT / 'assets/cards/index.json').read_text('utf8'))
CARDS = {c['id']: c for c in INDEX['cards']}
BATTLE = {c['id']: c for c in json.loads((ROOT / 'assets/battle/card_catalog.json').read_text('utf8'))['cards']}
PARTIAL = ('10753310','10854110','10954120','10951110','10552310','10153310')
LIB = json.loads((ROOT / 'assets/decks/library.json').read_text('utf8'))
SAMPLE = HOME / 'calibration.json'

def save(path, obj):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf8', delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False)
    for retry in range(10):
        try:
            os.replace(f.name, path)
            return
        except PermissionError:
            time.sleep(.03)
    os.replace(f.name, path)

def read(path, default=None):
    return json.loads(path.read_text('utf8')) if path.exists() else default

def import_coach(path):
    # Only parse the local constants. Never execute HTML or JavaScript.
    html = Path(path).read_text('utf-8-sig')
    def data(key):
        return json.JSONDecoder().raw_decode(html.split('const '+key+'=',1)[1].lstrip())[0]
    deck = data('midCards')
    if len(deck)!=15 or sum(c[3] for c in deck)!=40 or any(
        CARDS[str(c[1])]['base_cost']!=c[0] for c in deck):
        raise ValueError('卡组版本与当前索引不一致')
    result = {key:data(key) for key in ('ref','fanDB','hudRef','midCards')}
    result['ids']=[str(c[1]) for c in deck]+['90054120','90051120']
    save(SAMPLE,result)
    return [len(result[k]['cards']) for k in ('ref','fanDB')]

def db():
    con=sqlite3.connect(HOME/'coach.sqlite',timeout=8)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS cards(version TEXT,id TEXT,name TEXT,aliases TEXT,kind TEXT,cost INTEGER,
      image TEXT,support TEXT,effects TEXT,source TEXT,PRIMARY KEY(version,id));
    CREATE TABLE IF NOT EXISTS decks(version INTEGER,id TEXT,source TEXT,data TEXT,PRIMARY KEY(version,id));
    CREATE TABLE IF NOT EXISTS log(t INTEGER PRIMARY KEY,version TEXT,kind TEXT,data TEXT);
    """)
    return con

def sync():
    samples={str(row[1]):row[4:] for row in read(SAMPLE,{}).get('midCards',[])}
    with db() as con:
        for cid,c in CARDS.items():
            effects={'upstream':BATTLE.get(cid,{}).get('effects'),'MuMu2.2':samples.get(cid)}
            con.execute('INSERT OR REPLACE INTO cards VALUES(?,?,?,?,?,?,?,?,?,?)',(
                INDEX['snapshot'],cid,c['name'],json.dumps(c['aliases'],ensure_ascii=False),
                c['type'],c['base_cost'],c['image_id'],'partial' if cid in PARTIAL else 'unsupported',
                json.dumps(effects,ensure_ascii=False),INDEX['source']))
        con.executemany('INSERT OR REPLACE INTO decks VALUES(?,?,?,?)',
            [(LIB['version'],d['id'],d.get('source_tag'),json.dumps(d,ensure_ascii=False)) for d in LIB['decks']])
        print('SQLite',con.execute('PRAGMA integrity_check').fetchone(),len(CARDS),len(LIB['decks']))

def record(kind,data):
    with db() as con:
        con.execute('INSERT INTO log VALUES (?,?,?,?)',
            (time.time_ns(), INDEX['snapshot'], kind, json.dumps(data,ensure_ascii=False)))

def tips(public):
    from collections import Counter
    known=Counter(CARDS[c]['deck_code_id'] for c in public)
    matches=[d for d in LIB['decks'] if known<=Counter(d['code'].split('.')[2:])]
    return [d['name'] for d in matches]
