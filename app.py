import copy, json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from quality import evaluate_scenario, score_for, BENCHMARK, MODEL_OPTIONS, ACCESS_OPTIONS, TEST_OPTIONS
from model import (GROUPS, PLATFORMS, DEFAULT, allocations, cost, total, factors_at, knots, crossings, usage, seat_nok)

st.set_page_config(page_title='KI-plattformer | Scenarioanalyse', layout='wide')
COLORS={'Fast tilgang':'#8499B2','Fast plattformdrift':'#BFC5CE','Tekst':'#A7C9DF','Analyse':'#69AFA1','Utvikling':'#DAA65D'}
PALETTE=['#858585','#315F91','#426F9E','#B46F32','#CE945A','#237D69','#55A28D','#7359A4']
fmt=lambda v: f'{v:,.0f}'.replace(',',' ')
num=lambda label,v,key,step=1.,max_value=None: st.number_input(label,min_value=0.,max_value=max_value,value=float(v),step=float(step),key=key)

from pages_extra import show_benchmarks, show_platforms

# Preserve ordinary widgets across analysis pages. Data editor widget keys are
# read-only in Streamlit: preserve their returned DataFrames separately instead.
EDITOR_KEYS = {'w_bscores', 'w_qmatrix'}
for _key in list(st.session_state):
    if _key not in EDITOR_KEYS and not _key.startswith('w_editor_') and (
        _key.startswith(('w_', 'multi_w_')) or _key in ('multi_preset', 'multi_models')
    ):
        st.session_state[_key] = st.session_state[_key]


def session_data_editor(frame, *, key, **kwargs):
    """Keep edited values across page switches without writing widget state."""
    base_key = 'w_editor_base_' + key
    saved_key = 'w_editor_saved_' + key
    # Once the widget is removed, its pending edits are cleaned up by Streamlit.
    # Restore the last completed table as the base for its next appearance.
    if key not in st.session_state or base_key not in st.session_state:
        st.session_state[base_key] = st.session_state.get(saved_key, frame).copy(deep=True)
    edited = st.data_editor(st.session_state[base_key].copy(deep=True), key=key, **kwargs)
    st.session_state[saved_key] = edited.copy(deep=True)
    return edited

page=st.sidebar.radio('Velg analyseområde',['Modellkapasitet og vekter','Funksjonstilgang og arkitektur','Kostnadssimulering'],key='app_page')
st.sidebar.caption('Privat initiativ. Ikke registrer fortrolige opplysninger i en offentlig skyinstans.')
st.sidebar.caption('Ingen kontinuerlig oppdatering eller ekstern datainnhenting. Data er forhåndsutfylt; endringer skjer på forespørsel i den aktive økten.')
if page!='Kostnadssimulering':
    if page=='Modellkapasitet og vekter': show_benchmarks()
    else: show_platforms()
    st.stop()

if 'preset' not in st.session_state: st.session_state.preset=copy.deepcopy(DEFAULT)
with st.sidebar:
    st.header('Scenario')
    uploaded=st.file_uploader('Last inn scenario (.json)',type='json')
    if st.button('Bruk importert scenario',disabled=uploaded is None):
        try:
            obj=json.load(uploaded); candidate=obj['config']; custom=obj.get('custom',{})
            # Validate schema via required model calculations and nonnegative inputs.
            def valid_tree(v):
                if isinstance(v,dict): return all(valid_tree(x) for x in v.values())
                if isinstance(v,list): return all(valid_tree(x) for x in v)
                return not isinstance(v,(int,float)) or (v>=0 and v<float('inf'))
            def shape(a,b):
                if isinstance(b,dict): return isinstance(a,dict) and all(k in a and shape(a[k],v) for k,v in b.items())
                if isinstance(b,list): return isinstance(a,list) and len(a)==len(b) and all(shape(x,y) for x,y in zip(a,b))
                if isinstance(b,bool): return isinstance(a,bool)
                if isinstance(b,(int,float)): return isinstance(a,(int,float)) and not isinstance(a,bool)
                return isinstance(a,str)
            assert shape(candidate,DEFAULT) and valid_tree(candidate) and candidate['fx']>0
            assert all(isinstance(candidate['counts'][g],int) for g in GROUPS)
            assert all(candidate['seat_currency'][p] in ('NOK','USD') for p in PLATFORMS)
            total(candidate,next(iter(allocations(candidate).values())),dict.fromkeys(GROUPS,1.))
            for k in list(st.session_state):
                if k.startswith('w_'): del st.session_state[k]
            st.session_state.preset=candidate; st.session_state.import_options=obj; st.rerun()
        except Exception as e: st.error(f'Ugyldig scenariofil: {e}')
    if st.button('Tilbakestill standardforutsetningene'):
        for k in list(st.session_state):
            if k.startswith('w_') or k in ('preset','import_options'): del st.session_state[k]
        st.rerun()
    cfg=copy.deepcopy(st.session_state.preset)
    opts=st.session_state.get('import_options',{})
    st.subheader('Brukergrupper')
    for g in GROUPS:
        cfg['counts'][g]=st.number_input(g+' – antall ansatte',min_value=0,value=int(cfg['counts'][g]),step=1,key='w_count'+g)
    N=sum(cfg['counts'].values())
    st.metric('Ansatte totalt',fmt(N))
    if N==0: st.warning('Legg inn minst én ansatt.'); st.stop()
    st.subheader('Forbruk i valgt scenario')
    levels={g:num(g+' – faktor',opts.get('levels',{}).get(g,1.),'w_factor'+g,.25) for g in GROUPS}
    st.caption('1× = referansevolum per bruker. Gruppene kan endres uavhengig.')
    st.subheader('Kostnadskurver')
    selected=st.multiselect('Grupper som varierer med x',GROUPS,default=opts.get('selected',['Analyse','Utvikling']),key='w_selected')
    xmax=num('Maksimum x',opts.get('xmax',10.),'w_xmax',1.,100.)
    st.caption('Øvrige grupper holdes på valgt faktor. For grupper som varierer, multipliseres valgt faktor med x.')

st.title('KI-plattformer – kostnadssimulator')
st.caption('Virksomhetsscenarioer | NOK per år, ekskl. mva. | Ingen modell-API-kall eller database kreves.')
st.info('Uavhengig prosjekt utviklet på privat initiativ. Representerer ingen virksomhets offisielle vurdering. Ikke oppgi fortrolige opplysninger, personopplysninger, interne avtalepriser eller faktiske interne forbruksdata i en offentlig skyinstans.')
st.info('Standardverdiene er illustrative og bygger på et prisgrunnlag datert 29.11.2026. De er ikke live-priser eller bindende pristilbud. ChatGPTs 200 kr per sete er en antakelse; token- og Credit-volum er separate scenarioforutsetninger. Basic er ikke funksjonelt likeverdig med spesialistløsningene.')

with st.container():
    st.subheader('0. Modellkapasitet, tilgang og kvalitetskrav')
    st.markdown("**Fem separate dimensjoner:** modelltilgang og kapasitet; funksjonell tilgang; arkitektur og integrasjon; sikkerhet og styring; økonomi. Fargekoding gjelder tilgang, ikke produktorganisering eller pris.")
    st.caption('Grønt: dokumentert tilgang (også med forbruksbetaling). Gult: konkret vesentlig begrensning. Oransje: separat rettighet. Rødt: dokumentert utilgjengelig. Grått: ikke tilstrekkelig dokumentert.')
    st.markdown('**Modellkapasitet ved ulik resonneringsinnsats**')
    st.caption('Forhåndsutfylt: Agent Arena Index (overall), 22.11.2026. Måler agentytelse i Arenas oppsett, ikke generell intelligens, ren tekstkvalitet eller ytelse i de fire abonnementene. Bare observerte kombinasjoner er vist. Tomt betyr manglende data, ikke null.')
    st.markdown('[Datakilde: Arena / lmarena-ai](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/agent_capability/latest) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · Utvalg avrundet til én desimal; xHigh vises som Extra high. Ingen tilknytning til eller godkjenning fra Arena.')
    qopts=opts.get('quality',{})
    imported=qopts.get('benchmark')
    # A legacy imported benchmark remains separate from the bundled Arena dataset.
    if not isinstance(imported,dict) or not imported.get('models'):
        imported=BENCHMARK
    legacy=imported.get('name')!='Agent Arena Index (overall)'
    if legacy: st.info('Importert benchmark bruker en annen metode. Tallene holdes adskilt fra Arena; tilbakestill standardforutsetningene i sidepanelet for å gå tilbake til Arena.')
    with st.expander('Rediger benchmarkdata og kilde (valgfritt)'):
        c1,c2,c3=st.columns(3)
        with c1: bname=st.text_input('Benchmark / metode',value=str(imported.get('name','')),key='w_bname')
        with c2: bversion=st.text_input('Versjon',value=str(imported.get('version','')),key='w_bversion')
        with c3: bdate=st.text_input('Måledato / referansedato',value=str(imported.get('date','')),key='w_bdate')
        bsource=st.text_input('Kilde (lenke eller referanse)',value=str(imported.get('source','')),key='w_bsource')
        st.caption('Bruk bare sammenlignbare resultater fra samme metode og versjon. Ikke bland Arena-poeng med f.eks. prosent eller Artificial Analysis. Standardverdiene kan brukes uten redigering.')
        def prior_score(m,e):
            try:
                v=imported.get('models',{}).get(m,{}).get('scores',{}).get(e)
                return float(v) if isinstance(v,(int,float)) and not isinstance(v,bool) and 0<=v<float('inf') else None
            except (AttributeError,TypeError,ValueError): return None
        bframe=pd.DataFrame([{'Modell':m,**{e:prior_score(m,e) for e in BENCHMARK['efforts']}} for m in BENCHMARK['models']])
        for e in BENCHMARK['efforts']: bframe[e]=pd.to_numeric(bframe[e],errors='coerce').astype(float)
        bedited=session_data_editor(bframe,hide_index=True,use_container_width=True,disabled=['Modell'],num_rows='fixed',key='w_bscores',column_config={e:st.column_config.NumberColumn(min_value=0,step=.1,format='%.1f') for e in BENCHMARK['efforts']})
    benchmark={'name':bname,'version':bversion,'date':bdate,'source':bsource,'models':{m:{'scores':{}} for m in BENCHMARK['models']}}
    if bsource==BENCHMARK['source']:
        benchmark.update({k:BENCHMARK[k] for k in ('dataset','license','license_url','attribution')})
        benchmark['attribution']+=' Brukeren kan ha endret verdiene i dette scenarioet.'
    bdata=[]
    for _,r in bedited.iterrows():
        for e in BENCHMARK['efforts']:
            v=r[e]
            if pd.notna(v) and 0<=v<float('inf'):
                benchmark['models'][r['Modell']]['scores'][e]=float(v)
                bdata.append({'Modell':r['Modell'],'Innsats':e,'Indekspoeng':float(v)})
    benchmark_ready=bool(bname.strip() and bversion.strip() and bdate.strip() and bsource.strip())
    if bdata:
        fig=px.bar(pd.DataFrame(bdata),x='Modell',y='Indekspoeng',color='Innsats',barmode='group',category_orders={'Innsats':BENCHMARK['efforts']},color_discrete_sequence=['#C9D7E0','#A9BFCE','#7E9BB0','#52758E','#274B65'])
        fig.update_layout(yaxis_rangemode='tozero',height=400,margin=dict(t=5,b=5),legend=dict(orientation='h',y=1.1),yaxis_title=bname or 'Benchmarkpoeng')
        st.plotly_chart(fig,use_container_width=True)
        st.caption(f'Viser {bname or "uidentifisert benchmark"}, {bdate or "udatert"}. Ingen automatisk omregning eller interpolering mellom nivåene.')
        if not benchmark_ready: st.warning('Fyll ut benchmark, versjon, dato og kilde før poengene kan brukes i kvalitetsfilteret.')
    else: st.caption('Diagrammet vises når minst ett resultat er registrert.')
    # Never substitute the bundled scores for unproven custom entries.
    active_benchmark=benchmark if benchmark_ready else {'models':{}}
    st.markdown('**Eksempler på modelltilgang – utgangspunkt 29.11.2026, må verifiseres**')
    st.table(pd.DataFrame([
        ['Copilot Basic','Automatisk ruting; standardtilgang. Eksakt modell og innsats ikke dokumentert for alle brukere.','Bekreft i tenant; Studio-katalogen er ikke Basic-chat.'],
        ['Copilot Premium','GPT-6.2 Sol/Astra under utrulling, avhengig av arbeidsflate; Claude der tillatt.','Prioritet, regional policy, admin og verktøy.'],
        ['Claude Enterprise','Sonnet 5.5, Opus 5.5; Fable 5.2 med særvilkår.','Modell, innsats, avtale, region og policy.'],
        ['ChatGPT Enterprise','GPT-6.2 Sol/Astra i kvalifiserte Work/Codex-miljøer (preview); GPT-6 Pro i kvalifisert chat.','Setetype, modellrettighet, admin og utrulling.'],
    ],columns=['Plattform','Modellutvalg','Avklar']))
    st.caption('Kilder: [Microsoft Copilot](https://learn.microsoft.com/copilot/overview), [OpenAI Enterprise](https://help.openai.com/en/articles/11165333-chatgpt-enterprise-and-edu-models-and-limits), [Claude modeller](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model). Sjekk avtale og faktiske rettigheter.')
    st.markdown('**Kvalitetskrav per brukerprofil**')
    st.caption('Velg et eventuelt minimum på samme benchmarkversjon (0 = ingen terskel). Kravet er en scenarioforutsetning, ikke en anbefalt grense. Et benchmarkresultat er ikke bevis på praktisk egnethet. Angi faktisk modell/innsats, tilgang og oppgavetest per plattform og profil. Ukjent skal ikke tolkes som godkjent.')
    qopts=opts.get('quality',{})
    requirements={}
    for g,c in zip(GROUPS,st.columns(3)):
        with c: requirements[g]=st.number_input(g+' – minimum indekspoeng',min_value=0,value=int(qopts.get('requirements',{}).get(g,0)),step=10,key='w_qreq'+g)
    st.caption('Eksempelmodellene er forhåndsvalgt for å demonstrere sammenligningen, ikke som bekreftede lisensrettigheter. Basic står uavklart. Kvalitetsfilteret er av som standard, slik at økonomien kan utforskes umiddelbart.')
    rows=[]
    for g in GROUPS:
        for p in PLATFORMS:
            candidate=('Uavklart / annen','Uavklart')
            if p=='Claude Enterprise': candidate=('Claude Opus 5.5','Max') if g=='Utvikling' else ('Claude Sonnet 5.5','High')
            elif p in ('Copilot Premium','ChatGPT Enterprise'): candidate=('GPT-6.2 Astra','Max') if g=='Utvikling' else ('GPT-6.2 Sol','Max')
            prior=qopts.get('evidence',{}).get(g,{}).get(p,{})
            rows.append({'Profil':g,'Plattform':p,'Modell':prior.get('model',candidate[0]),'Innsats':prior.get('effort',candidate[1]),'Tilgang':prior.get('access','Uavklart'),'Oppgavetest':prior.get('test','Ikke vurdert')})
    edited=session_data_editor(pd.DataFrame(rows),hide_index=True,use_container_width=True,disabled=['Profil','Plattform'],num_rows='fixed',key='w_qmatrix',column_config={
        'Modell':st.column_config.SelectboxColumn(options=MODEL_OPTIONS,required=True),
        'Innsats':st.column_config.SelectboxColumn(options=['Uavklart']+BENCHMARK['efforts'],required=True),
        'Tilgang':st.column_config.SelectboxColumn(options=ACCESS_OPTIONS,required=True),
        'Oppgavetest':st.column_config.SelectboxColumn(options=TEST_OPTIONS,required=True)})
    evidence={g:{} for g in GROUPS}
    for _,r in edited.iterrows(): evidence[r['Profil']][r['Plattform']]={'model':r['Modell'],'effort':r['Innsats'],'access':r['Tilgang'],'test':r['Oppgavetest']}
    result=edited.copy();result['Indekspoeng']=[score_for(evidence[g][p],active_benchmark) for g,p in zip(result['Profil'],result['Plattform'])]
    st.dataframe(result,hide_index=True,use_container_width=True)
    gate=st.checkbox('Avgrens kostnadsdiagrammer til alternativer som oppfyller alle angitte modell- og oppgavekrav',value=bool(qopts.get('gate',False)),key='w_qgate')
    st.caption('Når filteret er aktivt, kreves bekreftet tilgang og bestått oppgavetest for alle tildelte plattform/profil-par. Valgt benchmarkterskel må også nås. Oppgavetest omfatter relevante funksjoner og øvrige virksomhetskrav. Uten filter vises alle økonomiske scenarioer, uansett egnethet. Modellvalget her endrer ikke automatisk tokenpriser eller forbruk; juster dem nedenfor ut fra avtalen og valgt modell/innsats.')

with st.expander('1. Priser, avtaler og fast kostnad',expanded=False):
    cfg['fx']=st.number_input('Regnekurs NOK per USD',min_value=.01,value=float(cfg['fx']),step=.1,key='w_fx')
    cfg['credit_usd']=num('USD per Copilot Credit',cfg['credit_usd'],'w_creditprice',.001)
    cols=st.columns(4)
    for p,c in zip(PLATFORMS,cols):
        with c:
            st.markdown('**'+p+'**')
            cfg['seat_currency'][p]=st.selectbox('Valuta for setekostnad',['NOK','USD'],index=['NOK','USD'].index(cfg['seat_currency'][p]),key='w_currency'+p)
            cfg['seats'][p]=num('Pris per bruker/mnd.',cfg['seats'][p],'w_seat'+p,5.)
            cfg['annual_overhead'][p]=num('Ekstra fast plattformkostnad/år (NOK)',cfg['annual_overhead'][p],'w_overhead'+p,1000.)
            if p in cfg['token_billing']:
                cfg['token_billing'][p]=st.checkbox('Tokenbasert tillegg',value=cfg['token_billing'][p],key='w_billing'+p)
            st.caption(f'{seat_nok(cfg,p):,.2f} NOK per sete/mnd.')
    st.caption('Årlig plattformkostnad påløper én gang dersom minst én bruker er allokert. Slå av tokenbasert tillegg bare hvis avtalen dekker det modellerte forbruket; overforbruk er ikke automatisk beregnet.')
with st.expander('2. Differensiert token- og Credit-forbruk',expanded=False):
    st.markdown('**Referansetokens per bruker per måned (millioner)**')
    for g,c in zip(GROUPS,st.columns(3)):
        with c:
            st.write(g)
            cfg['tokens'][g][0]=num('Input',cfg['tokens'][g][0],'w_in'+g,.1)
            cfg['tokens'][g][1]=num('Output',cfg['tokens'][g][1],'w_out'+g,.05)
    st.markdown('**Tokenpriser per million tokens (USD)**')
    for p in cfg['rates']:
        st.write(p)
        for g,c in zip(GROUPS,st.columns(3)):
            with c:
                st.caption(g)
                cfg['rates'][p][g][0]=num('Inputpris',cfg['rates'][p][g][0],'w_ratein'+p+g,.5)
                cfg['rates'][p][g][1]=num('Outputpris',cfg['rates'][p][g][1],'w_rateout'+p+g,.5)
    st.markdown('**Credits per bruker per måned ved 1×, 5× og 10×**')
    for p in cfg['credits']:
        st.write(p)
        for g,c in zip(GROUPS,st.columns(3)):
            with c:
                st.caption(g)
                for i,x in enumerate((1,5,10)):
                    cfg['credits'][p][g][i]=num(f'{x}×',cfg['credits'][p][g][i],f'w_cred{p}{g}{i}',100.)
                if sorted(cfg['credits'][p][g])!=cfg['credits'][p][g]: st.error('Credits må være ikke-avtakende mellom 1×, 5× og 10×.')
    st.caption('Credits interpoleres lineært fra 0, 1, 5 og 10×, og ekstrapoleres med siste stigning over 10×. Dette er ikke en omregning fra tokens. Standardmodellpriser tilsvarer Sonnet/Sol for tekst og analyse, Opus/Astra for utvikling, som illustrative standardverdier.')

if any(v != sorted(v) for profiles in cfg['credits'].values() for v in profiles.values()):
    st.error('Korriger Credit-forutsetningene før beregning.')
    st.stop()

scenarios=allocations(cfg)
with st.expander('3. Egen lisensfordeling – kombiner alle fire plattformer',expanded=False):
    st.caption('Angi antall ansatte på hver tilleggslisens. Resterende ansatte i hver gruppe får Basic. Ingen dobbeltlisenser i denne modellen.')
    custom={}
    for g,c in zip(GROUPS,st.columns(3)):
        with c:
            st.write('**'+g+'**')
            row={}
            remaining=cfg['counts'][g]
            for p in PLATFORMS[1:]:
                default=min(remaining,int(opts.get('custom',{}).get(g,{}).get(p,remaining if p==PLATFORMS[1] and g!='Tekst' else 0)))
                # Dynamic bounds are handled by validation instead of changing widget identity.
                n=st.number_input(p,min_value=0,value=default,step=1,key='w_custom'+g+p)
                row[p]=n; remaining-=n
                remaining=max(0,remaining)
            row[PLATFORMS[0]]=cfg['counts'][g]-sum(row.values())
            custom[g]=row
            st.write(f'Basic: {row[PLATFORMS[0]]}')
    if all(custom[g][PLATFORMS[0]]>=0 for g in GROUPS): scenarios['Egen kombinasjon']=custom
    else: st.error('Antall tilleggslisenser overstiger antall ansatte i minst én gruppe. Egen kombinasjon utelates.')

chosen=st.multiselect('Alternativer som skal sammenlignes',list(scenarios),default=[s for s in opts.get('chosen',['Basic – alle','Premium – alle','Claude – alle','ChatGPT – alle','Basic + Premium – spesialister','Basic + Claude – spesialister','Basic + ChatGPT – spesialister']) if s in scenarios],key='w_chosen')
chosen=[s for s in chosen if s in scenarios]
if not chosen: st.warning('Velg minst ett alternativ.'); st.stop()
qualification=pd.DataFrame([{'Alternativ':name,**evaluate_scenario(scenarios[name],evidence,requirements,active_benchmark)} for name in chosen])
st.subheader('Kvalifisering før økonomisk sammenligning')
st.dataframe(qualification,hide_index=True,use_container_width=True)
if gate:
    chosen=[name for name in chosen if evaluate_scenario(scenarios[name],evidence,requirements,active_benchmark)['Status']=='Oppfyller krav']
    if not chosen:
        st.warning('Ingen valgte alternativer oppfyller alle krav med registrert dokumentasjon. Oppdater tilgang, oppgavetest eller terskel, eller slå av filteret for å vise rent økonomiske scenarioer.')
        st.stop()
else:
    st.caption('Kvalitetsfilter er av. Økonomiske resultater gjelder også alternativer med uavklarte eller ikke oppfylte krav.')
active={s:scenarios[s] for s in chosen}
color_map={s:PALETTE[list(scenarios).index(s)%len(PALETTE)] for s in chosen}
parts=pd.DataFrame([{'Alternativ':s,**cost(cfg,a,levels)} for s,a in active.items()]); parts['Totalt']=parts[list(COLORS)].sum(axis=1)

st.subheader('Brukerprofiler og kostnadsbilde')
col1,col2=st.columns([1,2])
with col1:
    group_df=pd.DataFrame({'Profil':GROUPS,'Antall':[cfg['counts'][g] for g in GROUPS]})
    fig=px.pie(group_df,names='Profil',values='Antall',hole=.55,color='Profil',color_discrete_map=COLORS)
    fig.update_traces(textinfo='percent+label'); fig.update_layout(showlegend=False,margin=dict(l=5,r=5,t=10,b=10),height=300)
    st.plotly_chart(fig,use_container_width=True)
with col2:
    fig=go.Figure()
    for k,c in COLORS.items(): fig.add_bar(y=parts['Alternativ'],x=parts[k],name=k,orientation='h',marker_color=c,hovertemplate='%{x:,.0f} kr/år<extra>%{fullData.name}</extra>')
    fig.update_layout(barmode='stack',xaxis_title='Årlig merkostnad (NOK)',yaxis={'autorange':'reversed'},height=max(350,54*len(chosen)+100),legend=dict(orientation='h',y=1.12),margin=dict(l=5,r=10,t=30,b=20))
    st.plotly_chart(fig,use_container_width=True)
st.dataframe(parts.style.format({k:lambda x:fmt(x) for k in [*COLORS,'Totalt']}),hide_index=True,use_container_width=True)

st.subheader('Kostnadskurver og økonomiske krysningspunkter')
if not selected or xmax<=0:
    st.warning('Velg minst én gruppe og en positiv maksimumsverdi for x for å beregne kurvene.')
    crossing_df=pd.DataFrame(); slopes=pd.DataFrame(); curve_df=pd.DataFrame()
else:
    ks=knots(levels,selected,xmax)
    xs=sorted(set(ks+[xmax*i/200 for i in range(201)]+([1.] if xmax>=1 else [])))
    cross=crossings(cfg,active,levels,selected,xmax)
    crossing_df=pd.DataFrame(cross)
    curve_df=pd.DataFrame([{'x':x,**{s:total(cfg,a,factors_at(levels,selected,x)) for s,a in active.items()}} for x in xs])
    fig=go.Figure()
    for s in chosen: fig.add_scatter(x=curve_df.x,y=curve_df[s],mode='lines',name=s,line=dict(color=color_map[s],width=3),hovertemplate='x=%{x:.3f}<br>%{y:,.0f} kr/år<extra>%{fullData.name}</extra>')
    point=[r for r in cross if r['Type']=='Lik kostnad']
    if point: fig.add_scatter(x=[r['x'] for r in point],y=[r['Kostnad (kr/år)'] for r in point],mode='markers',name='Krysningspunkter',marker=dict(color='#444444',size=7,symbol='diamond'),text=[r['Alternativ A']+' / '+r['Alternativ B'] for r in point],hovertemplate='%{text}<br>x=%{x:.4f}<br>%{y:,.0f} kr/år<extra></extra>')
    if xmax>=1: fig.add_vline(x=1,line_dash='dot',line_color='gray',annotation_text='Valgt scenario (x=1)')
    fig.update_layout(xaxis_title='x – dimensjonsløs multiplikator for valgte grupper',yaxis_title='Total årlig merkostnad (NOK)',height=490,legend=dict(orientation='h',y=-.23),margin=dict(l=5,r=5,t=15,b=100))
    st.plotly_chart(fig,use_container_width=True)
    ref=sum(cfg['counts'][g]*levels[g]*sum(cfg['tokens'][g]) for g in selected)
    st.caption(f'x = 1 betyr valgt referanse for {", ".join(selected)}. For de valgte gruppene tilsvarer dette {fmt(ref)} mill. tokens/mnd. dersom alle bruker en tokenmodell. x = 0 slår av disse gruppenes variable forbruk, ikke setekostnadene. Øvrige grupper: konstant forbruk. Credits har egne antakelser.')
    if any(levels[g]*xmax>10 for g in selected): st.warning('Kurven går utover 10× for minst én gruppe. Credits er da lineært ekstrapolert, ikke målt.')
    if not crossing_df.empty:
        crossing_df['Mill. tokens/mnd. (felles referanse)']=crossing_df['x']*ref
        st.dataframe(crossing_df.style.format({'x':'{:.4f}','Til x':'{:.4f}','Kostnad (kr/år)':lambda x:fmt(x) if pd.notna(x) else '–','Mill. tokens/mnd. (felles referanse)':'{:,.2f}'}),hide_index=True,use_container_width=True)
        exact=[r for r in cross if r['Type']=='Lik kostnad']
        if exact:
            with st.expander('Faktiske scenarioenheter ved et valgt krysningspunkt'):
                ix=st.selectbox('Krysningspunkt',list(range(len(exact))),format_func=lambda i: f"{exact[i]['Alternativ A']} / {exact[i]['Alternativ B']} – x={exact[i]['x']:.4f}",key='w_crossdetail')
                r=exact[ix]; f=factors_at(levels,selected,r['x'])
                cross_usage=pd.DataFrame([{'Alternativ':s,**u} for s in [r['Alternativ A'],r['Alternativ B']] for u in usage(cfg,active[s],f)])
                st.dataframe(cross_usage,hide_index=True,use_container_width=True)
                st.caption('Månedlige scenarioenheter for de to alternativene ved samme aktivitetsindeks. Ikke observerte forbrukstall.')
    else: st.caption('Ingen krysningspunkter i valgt intervall.')
    st.caption('Krysningspunkter er lik kostnad gitt antakelsene, ikke lik funksjonalitet eller empirisk bekreftede terskler. Sammenfallende intervaller angis separat.')
    st.subheader('Marginalkostnad – dK/dx')
    slope_rows=[]
    fig=go.Figure()
    for s,a in active.items():
        ys=[]; xx=[]
        for l,r in zip(ks,ks[1:]):
            m=(total(cfg,a,factors_at(levels,selected,r))-total(cfg,a,factors_at(levels,selected,l)))/(r-l)
            slope_rows.append({'Alternativ':s,'Fra x':l,'Til x':r,'dK/dx (kr/år per x-enhet)':m})
            xx.extend([l,r]); ys.extend([m,m])
        fig.add_scatter(x=xx,y=ys,mode='lines',name=s,line=dict(color=color_map[s],width=2))
    slopes=pd.DataFrame(slope_rows)
    fig.update_layout(xaxis_title='x – forbruksindeks',yaxis_title='NOK/år per ekstra x-enhet',height=340,legend=dict(orientation='h',y=-.28),margin=dict(t=10,b=90))
    st.plotly_chart(fig,use_container_width=True)
    st.dataframe(slopes.style.format({'Fra x':'{:.4f}','Til x':'{:.4f}','dK/dx (kr/år per x-enhet)':lambda x:fmt(x)}),hide_index=True,use_container_width=True)
    st.caption('Derivert er ikke entydig i knekkpunkter. Tabellen viser stigning i åpne intervaller.')
    intercept=pd.DataFrame([{'Alternativ':s,'Fast tilgang':cost(cfg,a,factors_at(levels,selected,0))['Fast tilgang'],'Fast plattformdrift':cost(cfg,a,factors_at(levels,selected,0))['Fast plattformdrift'],'Konstant forbruk':sum(cost(cfg,a,factors_at(levels,selected,0))[g] for g in GROUPS),'K(0)':total(cfg,a,factors_at(levels,selected,0))} for s,a in active.items()])
    st.markdown('**Skjæring med y-aksen – K(0)**')
    st.dataframe(intercept.style.format({k:lambda x:fmt(x) for k in intercept.columns[1:]}),hide_index=True,use_container_width=True)

st.subheader('Sensitivitet: analyse og utvikling hver for seg')
a=st.selectbox('Lisensstrategi A',chosen,key='w_heat_a')
b=st.selectbox('Lisensstrategi B',chosen,index=min(1,len(chosen)-1),key='w_heat_b')
def fmt_factor(v):
    return f'{v:,.3f}'.rstrip('0').rstrip('.').replace(',', ' ').replace('.', ',')
analysis_ref=sum(cfg['tokens']['Analyse'])
dev_ref=sum(cfg['tokens']['Utvikling'])
st.markdown('**Slik leses diagrammet**')
st.markdown(f'''Aksene viser månedlig forbruk **per bruker**, relativt til grunnreferansen (1×).

- **X-akse – analyse:** 1× = {fmt_factor(analysis_ref)} mill. tokens per analytiker per måned ({fmt_factor(cfg['tokens']['Analyse'][0])} mill. input + {fmt_factor(cfg['tokens']['Analyse'][1])} mill. output).
- **Y-akse – utvikling:** 1× = {fmt_factor(dev_ref)} mill. tokens per utvikler per måned ({fmt_factor(cfg['tokens']['Utvikling'][0])} mill. input + {fmt_factor(cfg['tokens']['Utvikling'][1])} mill. output).
- Eksempel: Punktet (2, 5) betyr {fmt_factor(2*analysis_ref)} mill. tokens per analytiker og {fmt_factor(5*dev_ref)} mill. tokens per utvikler per måned i tokenmodellen.
- 0× betyr intet variabelt forbruk for gruppen, ikke at lisenskostnaden bortfaller. Antall ansatte og lisensfordeling holdes konstant. Tekstforbruket holdes på valgt faktor ({fmt_factor(levels['Tekst'])}×).

For Copilot brukes separate Credit-forutsetninger ved de samme aktivitetsfaktorene, ikke en omregning fra tokens.''')
with st.expander('Referanseforbruk ved 1× – tokens og Credits'):
    ref_rows=[]
    for g in ('Analyse','Utvikling'):
        ref_rows.append({'Brukergruppe':g,'Inputtokens (mill./mnd.)':cfg['tokens'][g][0],'Outputtokens (mill./mnd.)':cfg['tokens'][g][1],'Totale tokens (mill./mnd.)':sum(cfg['tokens'][g]),'Basic (Credits/mnd.)':cfg['credits']['Copilot Basic'][g][0],'Premium (Credits/mnd.)':cfg['credits']['Copilot Premium'][g][0]})
    st.dataframe(pd.DataFrame(ref_rows),hide_index=True,use_container_width=True)
    st.caption('Alle referanser er per bruker per måned og oppdateres når forutsetningene endres. Credits er illustrative og kan vokse ikke-proporsjonalt med faktoren.')
limit=max(1.,xmax)
grid=[limit*i/30 for i in range(31)]
def sensitivity_grid(config, alloc_a, alloc_b, text_factor, grid_values):
    return [[total(config,alloc_a,{'Tekst':text_factor,'Analyse':x,'Utvikling':y})-total(config,alloc_b,{'Tekst':text_factor,'Analyse':x,'Utvikling':y}) for x in grid_values] for y in grid_values]
heat_key=json.dumps([cfg,active[a],active[b],levels['Tekst'],grid],sort_keys=True)
if st.session_state.get('_heat_key')!=heat_key:
    st.session_state['_heat_z']=sensitivity_grid(cfg,active[a],active[b],levels['Tekst'],grid)
    st.session_state['_heat_key']=heat_key
z=st.session_state['_heat_z']
fig=go.Figure(go.Heatmap(x=grid,y=grid,z=z,zmid=0,colorscale='RdBu_r',colorbar=dict(title='A − B (NOK)'),hovertemplate='Analyse %{x:.2f}×<br>Utvikling %{y:.2f}×<br>A − B: %{z:,.0f} kr<extra></extra>'))
if min(map(min,z))<0<max(map(max,z)):
    fig.add_contour(x=grid,y=grid,z=z,contours=dict(start=0,end=0,size=1,coloring='none'),line=dict(color='black',width=2),showscale=False,hoverinfo='skip')
if 0<=levels['Analyse']<=limit and 0<=levels['Utvikling']<=limit:
    fig.add_scatter(x=[levels['Analyse']],y=[levels['Utvikling']],mode='markers',name='Valgt scenario',marker=dict(color='black',size=11,symbol='diamond',line=dict(color='white',width=2)),hovertemplate='Valgt scenario<br>Analyse %{x:.2f}×<br>Utvikling %{y:.2f}×<extra></extra>')
fig.update_layout(xaxis_title=f'Analyse (×) – 1× = {fmt_factor(analysis_ref)} mill. tokens/bruker/mnd.',yaxis_title=f'Utvikling (×) – 1× = {fmt_factor(dev_ref)} mill. tokens/bruker/mnd.',height=440,margin=dict(t=15,b=65),legend=dict(orientation='h',y=-.25))
st.plotly_chart(fig,use_container_width=True)
st.caption(f'Fargene viser årlig kostnadsforskjell A − B: negative (blå) verdier betyr at {a} er billigere; positive (røde) verdier betyr at {b} er billigere. Svart grensekurve viser omtrent lik kostnad når forskjellen skifter fortegn. Diamanten markerer valgt scenario, dersom det ligger innenfor diagrammet. Aksene varierer grunnreferansene direkte, ikke de valgte faktorene i sidepanelet.')
ca,cb=total(cfg,active[a],levels),total(cfg,active[b],levels)
st.markdown(f'**Valgt scenario:** Analyse {fmt_factor(levels["Analyse"])}×, utvikling {fmt_factor(levels["Utvikling"])}×.')
ma,mb,md=st.columns(3)
ma.metric('A – kr/år',fmt(ca)); mb.metric('B – kr/år',fmt(cb)); md.metric('A − B – kr/år',fmt(ca-cb))

with st.expander('4. Detaljert lisensfordeling og forbruk'):
    detail=pd.DataFrame([{'Alternativ':s,**r} for s,a in active.items() for r in usage(cfg,a,levels)])
    st.dataframe(detail,hide_index=True,use_container_width=True)
    st.caption('Tokens oppgis for tokenplattformene, Credits for Microsoft. Tomme celler betyr ikke relevant måleenhet. Tokenmengdene er scenarioestimater, også når tokenbasert tillegg er slått av.')

st.subheader('Eksporter scenario')
st.caption('Scenario-JSON inneholder også benchmarkverdiene og kildeopplysningene. Del bare data du har rett til å videreformidle. Ikke del filer med fortrolige opplysninger.')
def csv(df): return df.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig')
state={'config':cfg,'custom':custom,'levels':levels,'selected':selected,'xmax':xmax,'chosen':list(qualification['Alternativ']),'quality':{'requirements':requirements,'evidence':evidence,'gate':gate,'benchmark':benchmark}}
c=st.columns(4)
with c[0]: st.download_button('Scenario (.json)',json.dumps(state,ensure_ascii=False,indent=2),file_name='ki_scenario.json',mime='application/json')
with c[1]: st.download_button('Kostnader (.csv)',csv(parts),'kostnader.csv','text/csv')
with c[2]: st.download_button('Krysningspunkter (.csv)',csv(crossing_df),'krysningspunkter.csv','text/csv')
with c[3]: st.download_button('Kurvedata (.csv)',csv(curve_df),'kostnadskurver.csv','text/csv')
st.download_button('Modell- og kravvurdering (.csv)',csv(qualification),'modellkrav.csv','text/csv')
st.download_button('Marginalkostnader (.csv)',csv(slopes),'marginalkostnader.csv','text/csv')
with st.expander('Kilder og metodiske avgrensninger'):
    st.markdown('''Illustrativt prisgrunnlag datert 29.11.2026. Sjekk aktuelle priser og avtaler før beslutning.
- [Microsoft – norske organisasjonspriser](https://www.microsoft.com/nb-no/copilot/pricing/enterprise) og [Copilot Credits](https://learn.microsoft.com/en-us/microsoft-365/copilot/usage-based-billing-copilot-credits-cost)
- [Claude – abonnement](https://claude.com/pricing) og [modellpriser](https://platform.claude.com/docs/en/about-claude/pricing)
- [OpenAI – Enterprise](https://openai.com/business/pricing/) og [tokenbasert prisoversikt](https://help.openai.com/en/articles/20001415-chatgpt-rate-card-enterprise-token-based-pricing)

Modellen beregner årlig merkostnad, ikke samlet TCO. Eksisterende M365, mva., caching, rabatter, minimumsforpliktelser, trinnpriser og API-/infrastrukturkostnader er ikke automatisk medregnet. Ekstra fast plattformkostnad kan legges inn manuelt. Forbruksmodellen antar konstante brukerprofiler, priser og input/output-forhold. En ansatt tilordnes én hovedplattform; faktisk overlappende bruk krever en utvidet modell. Ingen kostnadskurve avgjør om funksjonalitet, sikkerhet eller kvalitet er tilstrekkelig.''')
