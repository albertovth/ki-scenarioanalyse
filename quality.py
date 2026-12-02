"""Separate evidence-based eligibility from cost calculations."""
import json
from pathlib import Path
BENCHMARK=json.loads(Path(__file__).with_name('benchmark.json').read_text(encoding='utf8'))
MODEL_OPTIONS=['Uavklart / annen']+list(BENCHMARK['models'])
ACCESS_OPTIONS=['Uavklart','Bekreftet tilgang','Bekreftet begrensning','Krever separat avtale','Ikke tilgjengelig']
TEST_OPTIONS=['Ikke vurdert','Bestått','Ikke bestått']
def score_for(e, benchmark=None):
    return (BENCHMARK if benchmark is None else benchmark)['models'].get(e.get('model'),{}).get('scores',{}).get(e.get('effort'))
def evaluate_scenario(alloc,evidence,requirements,benchmark=None):
    failed=[]; unknown=[]
    for g,ps in alloc.items():
        if g in ('_purchased_seats','_overlap'): continue
        for p,n in ps.items():
            if n<=0: continue
            e=evidence.get(g,{}).get(p,{})
            label=f'{g}/{p} ({n})'
            access=e.get('access','Uavklart'); test=e.get('test','Ikke vurdert'); score=score_for(e,benchmark)
            threshold=requirements.get(g,0)
            if access in ('Krever separat avtale','Ikke tilgjengelig') or test=='Ikke bestått' or (threshold>0 and score is not None and score<threshold):
                failed.append(label)
            elif access not in ('Bekreftet tilgang','Bekreftet begrensning') or test!='Bestått' or (threshold>0 and score is None):
                unknown.append(label)
    return {'Status':'Oppfyller ikke krav' if failed else 'Uavklart' if unknown else 'Oppfyller krav','Ikke oppfylt':'; '.join(failed),'Uavklart':'; '.join(unknown)}
