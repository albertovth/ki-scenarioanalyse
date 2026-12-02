"""Pure cost model. All token volumes are millions per user per month."""
from itertools import combinations

GROUPS = ('Tekst', 'Analyse', 'Utvikling')
PLATFORMS = ('Copilot Basic', 'Copilot Premium', 'Claude Enterprise', 'ChatGPT Enterprise')
DEFAULT = {
    'counts': {'Tekst': 900, 'Analyse': 80, 'Utvikling': 20},
    'fx': 10.0,
    'seats': {'Copilot Basic': 0., 'Copilot Premium': 305., 'Claude Enterprise': 20., 'ChatGPT Enterprise': 200.},
    'seat_currency': {'Copilot Basic': 'NOK', 'Copilot Premium': 'NOK', 'Claude Enterprise': 'USD', 'ChatGPT Enterprise': 'NOK'},
    'credit_usd': .01,
    'tokens': {'Tekst': [0.2,0.05], 'Analyse': [2.,.4], 'Utvikling': [20.,4.]},
    'rates': {'Claude Enterprise': {'Tekst':[2.,10.], 'Analyse':[2.,10.], 'Utvikling':[4.,20.]}, 'ChatGPT Enterprise': {'Tekst':[2.,10.], 'Analyse':[2.,10.], 'Utvikling':[8.,40.]}},
    'credits': {'Copilot Basic': {'Tekst':[0.,0.,0.], 'Analyse':[0.,0.,0.], 'Utvikling':[0.,0.,0.]}, 'Copilot Premium': {'Tekst':[0.,0.,0.], 'Analyse':[500.,2000.,5000.], 'Utvikling':[2000.,10000.,30000.]}},
    'token_billing': {'Claude Enterprise':True, 'ChatGPT Enterprise':True},
    'annual_overhead': dict.fromkeys(PLATFORMS,0.),
}
NODES = (0.,1.,5.,10.)

def credits_at(x, values):
    """Piecewise linear with extrapolation at last segment; x>=0."""
    ys = [0., *values]
    x = max(0.,float(x))
    i = next((i for i in range(3) if x <= NODES[i+1]),2)
    return ys[i] + (ys[i+1]-ys[i])*(x-NODES[i])/(NODES[i+1]-NODES[i])

def purchased_seats(alloc):
    """Explicit seat entitlement counts; legacy allocation maps imply one seat per active user."""
    return dict(alloc["_purchased_seats"]) if "_purchased_seats" in alloc else {
        p: sum(alloc[g].get(p,0) for g in GROUPS) for p in PLATFORMS}

def with_purchased(alloc, seats, workforce):
    """One main platform per employee, including inactive purchased seats."""
    if set(seats) != set(PLATFORMS) or any(type(n) is not int or n < 0 for n in seats.values()):
        raise ValueError("Kjøpte seter må være ikke-negative heltall per plattform.")
    if sum(seats.values()) != workforce:
        raise ValueError("Hovedlisensene må dekke antall ansatte nøyaktig.")
    if any(sum(alloc[g].get(p,0) for g in GROUPS) > seats[p] for p in PLATFORMS):
        raise ValueError("Aktive brukere på en plattform overstiger kjøpte seter.")
    return {**alloc, "_purchased_seats":dict(seats)}

def allocations(cfg):
    def make(p, target):
        return {g:{q: cfg['counts'][g] if q==(PLATFORMS[0] if target and g=='Tekst' else p) else 0 for q in PLATFORMS} for g in GROUPS}
    out = {'Basic – alle':make(PLATFORMS[0],False)}
    for p, short in zip(PLATFORMS[1:],('Premium','Claude','ChatGPT')):
        out[f'{short} – alle']=make(p,False)
        out[f'Basic + {short} – spesialister']=make(p,True)
    if 'workforce' in cfg:
        workforce=cfg['workforce']
        if workforce < sum(cfg['counts'].values()): raise ValueError("Aktive brukere overstiger antall ansatte.")
        for name,a in list(out.items()):
            seats=purchased_seats(a)
            inactive=workforce-sum(cfg['counts'].values())
            # All-user strategies purchase for the entire workforce; targeted ones
            # reserve advanced seats for active specialists and Basic for everyone else.
            p=next((p for p,short in zip(PLATFORMS[1:],('Premium','Claude','ChatGPT')) if name==f'{short} – alle'),PLATFORMS[0])
            seats[p]+=inactive
            out[name]=with_purchased(a,seats,workforce)
    return out

def seat_nok(cfg,p):
    return cfg['seats'][p]*(cfg['fx'] if cfg['seat_currency'][p]=='USD' else 1)

def cost(cfg, alloc, factors):
    result = {'Fast tilgang':0., 'Fast plattformdrift':0., **{g:0. for g in GROUPS}}
    explicit="_purchased_seats" in alloc
    seats=purchased_seats(alloc)
    platform_used={p for p,n in seats.items() if n>0} if explicit else set()
    if explicit:
        result['Fast tilgang']=sum(12*n*seat_nok(cfg,p) for p,n in seats.items())
    for g in GROUPS:
        x=factors[g]
        for p,n in alloc[g].items():
            if not n: continue
            platform_used.add(p)
            if not explicit: result['Fast tilgang'] += 12*n*seat_nok(cfg,p)
            if p in cfg['credits']:
                monthly=credits_at(x,cfg['credits'][p][g])*cfg['credit_usd']*cfg['fx']
            elif cfg['token_billing'][p]:
                monthly=x*sum(v*r for v,r in zip(cfg['tokens'][g],cfg['rates'][p][g]))*cfg['fx']
            else: monthly=0.
            result[g]+=12*n*monthly
    result['Fast plattformdrift']=sum(cfg['annual_overhead'][p] for p in platform_used)
    return result

def total(cfg,alloc,factors): return sum(cost(cfg,alloc,factors).values())

def factors_at(base, selected, x):
    return {g: (base[g]*x if g in selected else base[g]) for g in GROUPS}

def knots(base,selected,xmax):
    return sorted({0.,float(xmax)} | {node/base[g] for g in selected if base[g]>0 for node in NODES[1:] if 0<node/base[g]<xmax})

def crossings(cfg, scenarios, base, selected, xmax):
    """Exact for piecewise affine curves, with equal intervals reported separately."""
    ks=knots(base,selected,xmax); out=[]
    for (a,aa),(b,bb) in combinations(scenarios.items(),2):
        def f(t): return total(cfg,aa,factors_at(base,selected,t))-total(cfg,bb,factors_at(base,selected,t))
        found=set(); coincident=[]
        for l,r in zip(ks,ks[1:]):
            fl,fr=f(l),f(r); zl,zr=abs(fl)<1e-6,abs(fr)<1e-6
            if zl and zr: coincident.append((l,r)); continue
            if zl: found.add(l)
            if zr: found.add(r)
            if fl*fr<0: found.add(l+(r-l)*(-fl)/(fr-fl))
        for x in sorted(found):
            if not any(l-1e-9<=x<=r+1e-9 for l,r in coincident):
                out.append({'Alternativ A':a,'Alternativ B':b,'Type':'Lik kostnad','x':x,'Til x':x,'Kostnad (kr/år)':total(cfg,aa,factors_at(base,selected,x))})
        for l,r in coincident:
            out.append({'Alternativ A':a,'Alternativ B':b,'Type':'Sammenfallende intervall','x':l,'Til x':r,'Kostnad (kr/år)':None})
    return out

def usage(cfg,alloc,factors):
    rows=[]
    for g in GROUPS:
        for p,n in alloc[g].items():
            if n<=0: continue
            x=factors[g]
            rows.append({'Profil':g,'Plattform':p,'Brukere':n,'Input (mill./mnd.)':n*x*cfg['tokens'][g][0] if p in cfg['rates'] else None,'Output (mill./mnd.)':n*x*cfg['tokens'][g][1] if p in cfg['rates'] else None,'Credits/mnd.':n*credits_at(x,cfg['credits'][p][g]) if p in cfg['credits'] else None})
    return rows
