"""Build the offline RU/EN catalogue. Run with Python 3.12 from any directory."""
from pathlib import Path
from collections import Counter
import json
import re

base = Path(__file__).resolve().parent
repo = base.parent

def load(file):
    return json.loads(file.read_text('utf-8-sig'))

def rows(file):
    return [json.loads(s) for s in file.read_text('utf-8-sig').splitlines() if s]

def styles():
    names = ['Dawn by the lake', 'Track in the understory', 'Autumn crossing', 'First snow',
             'Night encounter', 'After the rain', 'Tyrannosaurus', 'Hunting rifle',
             'Working the bolt', 'Through the scope']
    s = (repo/'Game-24h/Style/PROMPTS.md').read_text('utf-8-sig')
    fragments = re.split(r'^## (\d\d) · (.+)$', s, flags=re.M)
    intro = fragments[0].split('## Общий блок')[-1].split('## Ориентация')[0].strip()
    out = []
    for i, en in enumerate(names):
        num, ru, prompt = fragments[1+i*3:4+i*3]
        out.append(dict(path='Style/'+num+'.png', title=[ru,en], original=intro+'\n\n'+prompt.strip()))
    return out

def edition(hours):
    root = repo/f'Game-{hours}h'
    refs = root/'References'
    ledger = rows(refs/'index.jsonl')
    translations = rows(refs/'translations.jsonl')
    left = Counter(x['file'] for x in ledger)
    version = Counter()
    files, prompts, pairs = {}, [], []
    if hours == 24:
        manifest = load(refs/'manifest.json')
        targets = {v['line']:v for v in manifest['generations']}
    for i, record in enumerate(ledger,1):
        path = record['file']
        if hours == 24 and i in targets:
            path = targets[i]['file']
            inputs = targets[i]['inputs']
        else:
            version[path] += 1
            if version[path] < left[path]:
                path = path[:-4]+f'_v{version[path]}.png'
            inputs = record['refs']
        files[path] = len(prompts)
        item = dict(path=path, n=i, model=record['model'], inputs=inputs, original=record['prompt'])
        if i <= len(translations) and translations[i-1]['file'] == record['file']:
            tr = translations[i-1]
            item['lang'] = tr['machine_translation']
            item['translation'] = tr[item['lang']]
        prompts.append(item)
    if hours == 24:
        entries = [(p['reference'],p['game'],p['source']) for p in manifest['pairs']]
    else:
        entries = [('Pairs/'+p['ref']['file'],'Pairs/'+p['game']['file'],p['ref']['source'])
                   for p in load(root/'Pairs/index.json').values()]
    for ref, shot, source in entries:
        pairs.append(dict(path=ref, game=shot, source=source, prompt=files.get(source)))
    pairs.sort(key=lambda p: (not (root/p['game']).exists(),p['game']))
    return dict(pairs=pairs, prompts=prompts)

if __name__ == '__main__':
    data = dict(style=styles(), e24=edition(24), e48=edition(48))
    js = json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    (base/'catalog.js').write_text('const data = '+js+';\n',encoding='utf8',newline='\n')
    print(len(data['style']),[(len(data[t]['pairs']),len(data[t]['prompts'])) for t in ('e24','e48')])
