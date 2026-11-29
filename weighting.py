"""Deterministic multi-criteria scoring. No network access or dependencies."""
import json, math
from pathlib import Path
SUITE=json.loads(Path(__file__).with_name('benchmark_suite.json').read_text(encoding='utf-8'))
PRESETS={
 'Balansert':{'chat':15,'arc2':20,'gpqa':20,'aime':10,'webdev':15,'agent':20},
 'Tekst og utredning':{'chat':45,'arc2':25,'gpqa':20,'aime':5,'agent':5},
 'Analyse':{'chat':10,'arc2':30,'gpqa':30,'aime':20,'agent':10},
 'Utvikling':{'chat':5,'arc2':20,'gpqa':10,'aime':5,'webdev':35,'agent':25},
 'Abstrakt resonnering':{'arc2':100},
 'Agentoppgaver':{'agent':100},
}
def normalise(value, benchmark):
    if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value): return None
    if benchmark['unit']=='prosent': return value if 0<=value<=100 else None
    low,high=benchmark['anchor']
    if not low<high: raise ValueError('Ugyldig skala')
    return max(0.,min(100.,100*(value-low)/(high-low)))
def ranking(suite,weights,models=None):
    bs=suite['benchmarks']; weights={b['id']:float(weights.get(b['id'],0)) for b in bs}
    if any(not math.isfinite(v) or v<0 for v in weights.values()): raise ValueError('Ugyldige vekter')
    total=sum(weights.values())
    if total<=0: raise ValueError('Minst én positiv vekt kreves')
    if models is None: models=sorted({m for b in bs for m in b['values']})
    result=[]
    for m in models:
        contributions={}; missing=[]; coverage=0.; partial=0.
        for b in bs:
            w=weights[b['id']]/total
            if not w: continue
            s=normalise(b['values'].get(m),b)
            if s is None: missing.append(b['name']); continue
            coverage+=w; partial+=w*s; contributions[b['id']]=w*s
        # Rank only complete cases. Bounds are explicit, not imputations.
        score=partial if not missing else None
        result.append({'Modell':m,'Vektet score':score,'Dekning (%)':100*coverage,'Nedre grense':partial,'Øvre grense':min(100.,partial+100*max(0.,1-coverage)),'Mangler':', '.join(missing),'Bidrag':contributions})
    return sorted(result,key=lambda r:(r['Vektet score'] is None,-(r['Vektet score'] or 0),r['Modell']))
