import copy, json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from quality import evaluate_scenario, score_for, BENCHMARK, MODEL_OPTIONS, ACCESS_OPTIONS, TEST_OPTIONS
from model import (GROUPS, PLATFORMS, DEFAULT, allocations, cost, total, factors_at, knots, crossings, usage, seat_nok, purchased_seats, with_purchased, active_count, active_on_platform, cohort_counts, task_allocation, allocation_cohorts)
from scenario_io import (capture, apply, apply_cost, parse_upload, preview, encode, default_cost, default_scenario)
from reports import report_download, report_chart, combined_pdf
from report_view import ReportView, ReportStop
import hashlib
import uuid

COLORS={'Fast tilgang':'#8499B2','Fast plattformdrift':'#BFC5CE','Tekst':'#A7C9DF','Analyse':'#69AFA1','Utvikling':'#DAA65D'}
# Fixed by strategy name, independent of selection, filter or display order.
STRATEGY_COLORS = {
    'Basic – alle':'#858585',
    'Premium – alle':'#315F91',
    'Basic + Premium – spesialister':'#426F9E',
    'Claude – alle':'#B46F32',
    'Basic + Claude – spesialister':'#CE945A',
    'ChatGPT – alle':'#237D69',
    'Basic + ChatGPT – spesialister':'#55A28D',
    'Egen kombinasjon':'#7359A4',
    'ChatGPT + Claude (dobbeltlisens)':'#7359A4',
}
STRATEGY_DASH = {name: ('dash' if 'spesialister' in name else 'dot' if name == 'Egen kombinasjon' else 'dashdot' if 'dobbeltlisens' in name else 'solid') for name in STRATEGY_COLORS}


def coincident_curves(series):
    """Group entire identical curves (not single crossings); values in NOK."""
    groups = []
    for name, values in series.items():
        values = list(values)
        for group in groups:
            ref = series[group[0]]
            if len(values) == len(ref) and all((a is None and b is None) or (a is not None and b is not None and abs(a-b) <= 1e-6) for a,b in zip(values,ref)):
                group.append(name)
                break
        else:
            groups.append([name])
    return groups


def strategy_curve_chart(xs, series, *, width=3, hover=None):
    """Use wider underlying strokes for coincident traces, without moving data."""
    fig = go.Figure()
    groups = coincident_curves(series)
    order = {name:i for i,name in enumerate(series)}
    for group in groups:
        # Layer widest first; the outer bands remain visible at the true y value.
        for i,name in enumerate(group):
            fig.add_scatter(x=xs,y=series[name],mode='lines',name=name,
                legendrank=order[name],line=dict(color=STRATEGY_COLORS[name],
                    width=width+4*(len(group)-i-1),dash=STRATEGY_DASH[name]),
                hovertemplate=hover or 'x=%{x:.3f}<br>%{y:,.0f} kr/år<extra>%{fullData.name}</extra>')
    fig.update_layout(hovermode='x unified')
    return fig,groups


def explain_curve_overlap(st,groups):
    n = sum(map(len,groups))
    st.caption(f'{n} valgte lisensstrategier – {len(groups)} forskjellige kurver i hele det viste intervallet. Farger er faste; stiplede linjer viser spesialiststrategier, prikket linje egen kombinasjon. Klikk i tegnforklaringen for å skjule eller vise en strategi.')
    shared = [g for g in groups if len(g)>1]
    if shared:
        st.info('Sammenfallende kurver har nøyaktig samme beregnede verdi (innen 0,000001 NOK) i hele intervallet. De tegnes med ulik linjetykkelse på samme koordinater; ingen kostnader er forskjøvet. ' + ' | '.join(' = '.join(g) for g in shared))
    st.caption('Kurver kan også sammenfalle i deler av intervallet eller krysse hverandre.')

fmt=lambda v: f'{v:,.0f}'.replace(',',' ')
num=lambda st,label,v,key,step=1.,max_value=None: st.number_input(label,min_value=0.,max_value=max_value,value=float(v),step=float(step),key=key)


def marginal_series(config, active, levels, selected, ks):
    """Exact slopes on open affine intervals; no artificial vertical jumps."""
    xx=[]
    for l,r in zip(ks,ks[1:]):
        xx.extend([l,r,None])
    rows=[]; series={}
    for name,a in active.items():
        vals=[total(config,a,factors_at(levels,selected,x)) for x in ks]
        ys=[]
        for l,r,vl,vr in zip(ks,ks[1:],vals,vals[1:]):
            slope=(vr-vl)/(r-l)
            rows.append({'Alternativ':name,'Fra x':l,'Til x':r,'dK/dx (kr/år per x-enhet)':slope})
            ys.extend([slope,slope,None])
        series[name]=ys
    return xx,series,pd.DataFrame(rows)


def show_marginal_costs(st,config, active, levels, selected, ks):
    st.subheader('Marginalkostnad – dK/dx')
    st.caption('Stigningen i total årskostnad per ekstra x-enhet, ikke pris per token. '
               'Faste setekostnader, fast drift og konstant forbruk faller bort ved derivasjon.')
    fixed=[g for g in GROUPS if g not in selected]
    st.write('Varierer med x: **'+', '.join(selected)+'**. Holdes konstant: **'+(', '.join(fixed) if fixed else 'ingen brukergrupper')+'**.')
    st.write('Eksempel: hvis årskostnaden er 2 mill. ved x=1 og 2,4 mill. ved x=2, er gjennomsnittlig stigning 400 000 kr/år per x-enhet i intervallet. En horisontal marginalkostnadskurve betyr konstant stigning i totalkostnaden, ikke konstant totalkostnad. Tabellen Fra x/Til x angir intervallet der stigningen gjelder.')
    xx,series,slopes=marginal_series(config,active,levels,selected,ks)
    fig,groups=strategy_curve_chart(xx,series,width=2.5,hover='x=%{x:.3f}<br>%{y:,.0f} kr/år per x-enhet<extra>%{fullData.name}</extra>')
    fig.update_layout(xaxis_title='x – forbruksindeks',yaxis_title='NOK/år per ekstra x-enhet',height=420,legend=dict(orientation='h',y=-.25),margin=dict(t=10,b=115))
    report_chart(st, "Marginalkostnad – dK/dx", fig,use_container_width=True)
    explain_curve_overlap(st,groups)
    if any(len(g)>1 for g in groups):
        st.caption('Like marginalkostnader betyr ikke nødvendigvis lik total kostnad. Når bare spesialistforbruket varierer, '
                   'kan en strategi med tilleggslisens til alle og en strategi med tilleggslisens kun til spesialister '
                   'ha lik stigning. Like tokenpriser og forbruksantakelser kan også gi lik stigning mellom leverandører.')
    if any(all(v is None or abs(v)<=1e-6 for v in ys) for ys in series.values()):
        st.caption('En nullkurve betyr at valgt scenario ikke har økende fakturert forbruk. Det er ikke dokumentasjon på ubegrenset eller kostnadsfri kapasitet.')
    st.dataframe(slopes.style.format({'Fra x':'{:.4f}','Til x':'{:.4f}','dK/dx (kr/år per x-enhet)':lambda x:fmt(x)}),hide_index=True,use_container_width=True)
    st.caption('Ved endring i stigning er den deriverte ikke entydig i knekkpunktet. Horisontale segmenter viser stigning i de åpne intervallene.')
    return slopes

def per_user_marginal_series(config, group):
    """Marginal billed cost for one active user in one task, independent of allocation.

    x is that task's own reference consumption index, not the scenario's
    shared x or its baseline levels. Use the same cost engine as the total.
    """
    ks=knots(dict.fromkeys(GROUPS,1.),[group],10.)
    xx=[]
    for l,r in zip(ks,ks[1:]):
        xx.extend([l,r,None])
    series={}
    for p in PLATFORMS:
        alloc={g:dict.fromkeys(PLATFORMS,0) for g in GROUPS}
        alloc[group][p]=1
        vals=[cost(config,alloc,{g:x if g==group else 0. for g in GROUPS})[group] for x in ks]
        ys=[]
        for l,r,vl,vr in zip(ks,ks[1:],vals,vals[1:]):
            slope=(vr-vl)/(r-l)
            ys.extend([slope,slope,None])
        series[p]=ys
    return xx,series


def show_per_user_marginal_costs(st,config):
    st.subheader('Marginalkostnad per bruker og oppgavetype')
    st.caption('Årlig endring i fakturert forbrukskostnad for én aktiv bruker per ekstra enhet av oppgavens egen forbruksindeks. '
               'Her er x=1 det månedlige referanseforbruket for oppgaven, uavhengig av scenarioets brukerantall, overlapp, valgte kurvegrupper og nivåfaktorer. '
               'Alle fire plattformer og alle tre oppgavetyper vises, også når en oppgave ikke har aktive brukere i scenarioet. '
               'Faste kostnader inngår ikke. I systemvisningen inngår de valgte plattformspesifikke forbruksfaktorene.')
    names=dict(zip(PLATFORMS,('Basic – alle','Premium – alle','Claude – alle','ChatGPT – alle')))
    for g in GROUPS:
        xx,series=per_user_marginal_series(config,g)
        fig,groups=strategy_curve_chart(xx,{names[p]:ys for p,ys in series.items()},width=2.5,
            hover='x=%{x:.3f}<br>%{y:,.2f} kr/år per bruker per x-enhet<extra>%{fullData.name}</extra>')
        labels={v:k for k,v in names.items()}
        for trace in fig.data:
            trace.name=labels[trace.name]
        fig.update_layout(xaxis_title='x – oppgavens egen forbruksindeks',
            yaxis_title='NOK/år per bruker per x-enhet',height=420,
            legend=dict(orientation='h',y=-.25),margin=dict(t=10,b=115))
        fig.update_xaxes(range=[0,10],tickvals=[0,1,5,10])
        fig.update_yaxes(rangemode='tozero')
        report_chart(st, "Marginalkostnad per bruker – "+g, fig,use_container_width=True)
        shared=[group for group in groups if len(group)>1]
        if shared:
            st.caption('Sammenfallende kurver: '+' | '.join(' = '.join(labels[n] for n in group) for group in shared))
    st.caption('Null betyr ingen økning i modellert fakturert forbruk, ikke ubegrenset gratis kapasitet. '
               'Token- og Credit-priser sammenlignes gjennom antatt referansearbeidsmengde, ikke ved direkte omregning av enhetene.')


from pages_extra import show_platforms
from weighting import ranking

# Preserve ordinary widgets across analysis pages. Data editor widget keys are
# read-only in Streamlit: preserve their returned DataFrames separately instead.
EDITOR_KEYS = {'w_bscores', 'w_qmatrix'}



def session_data_editor(st,frame, *, key, **kwargs):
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

# Portfolio analysis uses the same active suite and weights as module 1.
from weighting import SUITE, PRESETS, normalise

# Harness categories describe the published evaluation setup, not the model's internal architecture.
HARNESS_GROUPS = ['Modellnær', 'Verktøystøttet', 'Interaktiv / brukerpreferanse', 'Agentbasert']
HARNESS = {
    'arc2': (HARNESS_GROUPS[0], 'Direkte oppgave → svar; ingen klientverktøy i ARC Prize-verifisert test. Intern inferens kan være ukjent.', 'https://arcprize.org/policy'),
    'gpqa': (HARNESS_GROUPS[0], 'Standardisert vitenskapelig flervalg; kontroller konkret kjøring ved behov.', 'https://epoch.ai/benchmarks/gpqa-diamond'),
    'aime': (HARNESS_GROUPS[0], 'Standardisert matematikkoppgave og svaruttrekk; ikke en agenttest.', 'https://epoch.ai/benchmarks/otis-mock-aime-2024-2025'),
    'fact': (HARNESS_GROUPS[0], 'Faktaspørsmål uten eksterne verktøy i standardmetoden.', 'https://epoch.ai/benchmarks/simple-qa-verified/review'),
    'math': (HARNESS_GROUPS[1], 'FrontierMath bruker Python-verktøy og programmatisk svar; verifiser konkret testversjon.', 'https://epoch.ai/benchmarks/frontiermath-tiers-1-3-v2'),
    'text': (HARNESS_GROUPS[2], 'Blind sammenligning av svar etter brukerpreferanser; ikke en isolert måling av rå modellvekter.', 'https://arena.ai/faq'),
    'webdev': (HARNESS_GROUPS[2], 'Brukerpreferanser for webapper; testvarianter kan inkludere kodeharness. Full konfigurasjon mangler i utdraget.', 'https://arena.ai/blog/webdev-arena'),
    'agent': (HARNESS_GROUPS[3], 'Orkestratormodell i agentmiljø med verktøy og andre komponenter; kausal metode forsøker å isolere bidraget.', 'https://arena.ai/blog/agent-arena-methodology'),
    'chat': (HARNESS_GROUPS[3], 'Samtalekategori innen Agent Arena; ikke Text Arena. Overlapper delvis overall.', 'https://arena.ai/resources/agent-arena-signals'),
}

def harness_group(b):
    return HARNESS.get(b['id'], ('Uavklart', 'Testmiljø ikke klassifisert.', b.get('source','')))[0]

def effective_harness_weights(suite, base, factors):
    """Multiply benchmark priorities by evaluation-environment factors; normalize downstream."""
    return {b['id']: float(base.get(b['id'],0)) * float(factors.get(harness_group(b),1.)) for b in suite['benchmarks']}

def harness_method(st,suite):
    st.markdown('**Hva måles egentlig?**')
    st.write('Modellnære tester, verktøystøttede tester, interaktive preferansetester og agenttester måler ulike kombinasjoner av modell, inferens og evalueringsmiljø. Ingen av dem måler nødvendigvis den ferdige Enterprise- eller Copilot-løsningen. Harness omfatter blant annet systemprompt, kontekst, RAG, verktøy, orkestrering og verifikasjon.')
    st.latex(r's_j=f_j(m,h,r)')
    st.caption('m = modell/versjon, h = harness og testoppsett, r = resonneringsinnsats, j = benchmark. Interne leverandørmekanismer kan være ukjente selv i modellnære tester.')
    st.dataframe(pd.DataFrame([{'Benchmark':b['name'],'Evalueringsmiljø':harness_group(b),'Tolkning':HARNESS.get(b['id'],('', 'Uavklart', ''))[1],'Metodekilde':HARNESS.get(b['id'],('', '',b.get('source','')))[2]} for b in suite['benchmarks']]),hide_index=True,use_container_width=True)
    st.caption('Klassifiseringen er en analytisk inndeling basert på publisert metodikk, ikke en kildesertifisering av hver måling. Datasettet mangler full kjøringskonfigurasjon. WebDev kan ha ulike harness; Text Arena og WebDev grupperes etter primært evalueringssignal. Agent Arena chat og overall overlapper.')

def explain_agent_index(st):
    st.markdown('**Agent Arena Index (overall): hva er et indekspoeng?**')
    st.write('Arena vurderer modeller som styrer agenter i reelle brukerøkter. Indeksen sammenfatter fire signaler: bekreftet oppgaveløsning, positive mot negative tilbakemeldinger, evne til å følge korrigeringer og gjenoppretting etter feil i terminalkommandoer (Bash). Høyere score er bedre.')
    st.write('Arena standardiserer signalene og forankrer skalaen til etablerte modeller. Gjennomsnittet i juli 2026 ble opprinnelig satt til omtrent 1 000 poeng. Ett indekspoeng tilsvarer 1/1 000 av et standardavvik på den standardiserte signalskalaen. 1 300 betyr derfor ikke 130 %, antall riktige svar eller summen av benchmarkene i denne appen. Indeksen har ingen fast øvre grense; 1 000 er en historisk referanse, ikke et beståttkrav.')
    st.markdown('[Arena – beregning og skala](https://arena.ai/blog/introducing-the-agent-arena-index) · [Definisjon av signalene](https://arena.ai/resources/agent-arena-signals)')
    st.caption('Agent Arena beskriver ytelse i Arenas agentmiljø. Det er ikke en direkte måling av en lisensiert plattform, av ren tekstkvalitet eller av oppgaveløsning i din virksomhet.')


def platform_reading_help(st):
    with st.expander('Slik leser du tilgangstabellene – begreper og avgrensninger'):
        st.write('En rad er en bestemt funksjon eller rettighet; en kolonne er en av de sammenlignede lisensene. Bruk tabellene til å finne hva en ansatt eller virksomhet kan få tilgang til, ikke til å rangere kvalitet. Grønt betyr tilgang, ikke gratis bruk, ubegrenset kapasitet eller at funksjonen er like god hos alle. Gult betyr en konkret begrensning; oransje at en egen rettighet eller avtale kreves; rødt utilgjengelig; grått utilstrekkelig dokumentert. Kontroller cellemerknader og kilder.')
        st.markdown("""**Modeller og arbeidsflater:** En modell er KI-motoren; en plattform er tjenesten rundt den. Resonneringsinnsats er hvor mye beregning modellen bruker på å løse en oppgave. En arbeidsflate er f.eks. chat, en kodeagent eller Word. Tilgang i én arbeidsflate betyr ikke tilgang i alle.

**Agenter og integrasjon:** En agent kan planlegge og gjennomføre flere trinn med verktøy. Harness er programvaren som gir modellen instrukser, kontekst, verktøy og arbeidsflyt. En konnektor kobler til en datakilde eller tjeneste. API er et programmert grensesnitt; REST er en vanlig API-stil. MCP (Model Context Protocol) standardiserer kobling av modeller/agentmiljøer til verktøy og data. RAG (retrieval-augmented generation) henter relevant kildemateriale til modellens kontekst før svar. OAuth gir avgrenset autorisert tilgang; indeksering bygger en søkbar representasjon av data. Synkroniserte konnektorer indekserer data; fødererte konnektorer henter informasjon gjennom en kobling ved behov.

**Utvikling:** Low-code betyr visuell eller deklarativ utvikling med lite kode; IDE er et utviklingsmiljø; CLI er kommandolinje; SDK er utviklerverktøy og biblioteker; Git er versjonskontroll; hosting/runtime er miljøet der en app eller agent kjører. Computer Use automatiserer et grafisk brukergrensesnitt.

**Microsoft:** Graph er et grensesnitt for Microsoft 365-data og relasjoner. Work IQ er Microsofts kontekst- og verktøylag for arbeid. Copilot Studio brukes til agentutvikling; Power Platform til apper, automatisering og data; Foundry til KI-modeller, agenter og evaluering i Azure. Agent 365 gjelder styring av agenter. De er ikke nødvendigvis inkludert i samme lisens.

**Sikkerhet:** Tenant er virksomhetens logiske miljø. Entra ID styrer identiteter; SSO er felles pålogging; MFA er flerfaktorautentisering. DLP er forebygging av datalekkasje; SIEM samler og analyserer sikkerhetshendelser; eDiscovery er søk og bevaring av elektronisk materiale. Purview gjelder bl.a. datastyring og etterlevelse. SAM er SharePoint Advanced Management; ALM gjelder forvaltning av applikasjoners livsløp. Lagringssted og inferenssted er forskjellige: data kan lagres ett sted og behandles i et annet. Ingen av dem er alene bevis for at virksomhetens sikkerhetskrav er oppfylt.""")
        st.caption('Søk filtrerer rader etter tekst, og temaområder velger hvilke tabeller som vises. Filtrering endrer ikke tilgangsvurderingene. Produktopplysninger er daterte og må kontrolleres mot faktisk lisens, tenant, policy og avtale.')


def show_benchmarks(st):
    st.title('Modellkapasitet – vektet sammenligning')
    st.caption('Opprinnelig øyeblikksbilde 29.11.2026; Gemini- og Grok-tillegg kontrollert 01.12.2026. Ingen løpende datainnhenting, API-kall eller registrering. Modellmålinger er ikke målinger av abonnementene.')
    st.info('Velg en behovsprofil, eller tilpass vektene selv. En modell kan være sterk på én test og svakere på en annen. Vektet score er et brukerdefinert beslutningsmål, ikke en vitenskapelig generell intelligensindeks.')
    st.write('Start gjerne med Balansert, uten å endre noe. En benchmark er en standardisert test eller evalueringsmetode som gir et sammenlignbart resultat innen et bestemt område. En behovsprofil er en forhåndsvalgt kombinasjon av testvekter, ikke en faktisk måling av de ansattes behov.')
    with st.expander('Hva måler de ni benchmarkene?'):
        st.markdown("""| Benchmark | Hva måles? | Rå måleenhet |
|---|---|---|
| Agent Arena – overall | Samlet agentytelse i Arenas brukerøkter, på tvers av oppgavetyper. | Indekspoeng |
| Agent Arena – chat | Agentytelse i samtaleoppgaver; inngår i samme evalueringsfamilie som overall. | Indekspoeng |
| Text Arena – overall | Menneskers preferanser mellom tekstresponser. | Rating (relativ vurderingsskala) |
| ARC-AGI-2 | Evne til å utlede ukjente regler fra eksempler og løse abstrakte mønsteroppgaver. | Prosent |
| GPQA Diamond | Vanskelige vitenskapelige flervalgsspørsmål. | Prosent riktige svar |
| FrontierMath nivå 1–3 | Avanserte matematikkoppgaver, med beregningsverktøy i testoppsettet. | Prosent |
| OTIS Mock AIME | Konkurransematematikk med korte svar. | Prosent |
| Code Arena (WebDev) | Brukerpreferanser mellom genererte webapplikasjoner. | Rating |
| SimpleQA Verified | Korte faktaspørsmål uten eksternt søk i standardoppsettet. | Prosent |

Høyere resultat er bedre i alle disse testene, men råpoeng kan ikke legges sammen direkte. Tekstpreferanse er ikke det samme som faktakorrekthet. Agent Arena overall og chat overlapper delvis; vektlegging av begge kan gi agentytelse ekstra betydning.""")
        explain_agent_index(st)
    st.caption('Tips: Velg en behovsprofil og les testbeskrivelsene før du endrer vekter. Å velge en modell i visningen endrer ikke normaliseringsskalaen eller de andres score.')
    if 'multi_suite' not in st.session_state: st.session_state.multi_suite=copy.deepcopy(SUITE)
    suite=st.session_state.multi_suite; bs=suite['benchmarks']; models=sorted({m for b in bs for m in b['values']})
    preset=st.selectbox('Velg behovsprofil',list(PRESETS),key='multi_preset')
    # Seed draft values once per selected preset; changes in form do not rerun the app.
    if st.session_state.get('multi_last_preset')!=preset or 'multi_base_weights' not in st.session_state:
        st.session_state.multi_last_preset=preset
        st.session_state.multi_base_weights=copy.deepcopy(PRESETS[preset])
        st.session_state.multi_weights=copy.deepcopy(PRESETS[preset])
        st.session_state.multi_harness_factors={g:1. for g in HARNESS_GROUPS}
        for i,g in enumerate(HARNESS_GROUPS): st.session_state['multi_w_harness_'+str(i)]=100
        for b in bs: st.session_state['multi_w_'+b['id']]=int(PRESETS[preset].get(b['id'],0))
    with st.expander('Benchmarkmiljø og harness engineering'):
        harness_method(st,suite)
    st.caption('Grunnvektene angir relativ betydning. Eksempel: 20 og 10 gir den første testen dobbelt så stor betydning som den andre. Summen trenger ikke være 100. Klikk Bruk vekter for å beregne resultatene på nytt. Profilbytte erstatter tidligere manuelle vekter.')
    with st.form('multi_weight_form'):
        st.markdown('**Juster vektene** (0 = utelat testen; normaliseres til 100 %)')
        cols=st.columns(2)
        vals={}
        for i,b in enumerate(bs):
            with cols[i%2]: vals[b['id']]=st.slider(b['name'],0,100,step=1,key='multi_w_'+b['id'],help=harness_group(b)+' | '+b['dimension']+' – '+b['note'])
        st.caption('En test med grunnvekt 0 påvirker ikke rangeringen. Text Arena, FrontierMath og SimpleQA Verified er utelatt i de brede standardprofilene fordi utdraget har begrenset datadekning. I spesialprofilene er også andre tester satt til null for å isolere én kapasitet.')
        st.markdown('**Valgfritt: vektlegg evalueringsmiljø (harness)**')
        st.caption('100 % = nøytral faktor (1×); 200 % = dobbel relativ vekt; 0 % = utelat miljøet. Faktorene multipliserer benchmarkvektene, ikke modellscoren. De er prioriteringer, ikke estimater av harness-effekt. Ved profilbytte nullstilles faktorene til 1×.')
        hcols=st.columns(2)
        factors={}
        for i,g in enumerate(HARNESS_GROUPS):
            with hcols[i%2]: factors[g]=st.slider(g+' – relativ faktor',0,200,step=10,key='multi_w_harness_'+str(i),format='%d%%')/100
        submitted=st.form_submit_button('Bruk vekter',type='primary')
    if submitted:
        candidate=effective_harness_weights(suite,vals,factors)
        if sum(candidate.values())>0:
            st.session_state.multi_base_weights=vals
            st.session_state.multi_harness_factors=factors
            st.session_state.multi_weights=candidate
        else: st.warning('Minst én effektiv vekt må være positiv. Forrige gyldige vekter beholdes.')
    weights=st.session_state.multi_weights; total=sum(weights.values())
    base=st.session_state.multi_base_weights; factors=st.session_state.multi_harness_factors
    st.markdown('**Aktive vekter etter justering av evalueringsmiljø**')
    st.latex(r'\widetilde w_j=\frac{w_j a_{g(j)}}{\sum_k w_k a_{g(k)}}')
    st.caption('w er grunnvekt, a er miljøfaktor, g(j) er benchmarkens miljø. Summen av effektive vekter er 100 %. Null i grunnvekt forblir null. Standard nullvekter skyldes manglende datadekning, ikke faglig irrelevans.')
    st.write('Eksempel: to tester med grunnvekt 50 hver og miljøfaktor 2 og 1 får effektive vekter 66,7 % og 33,3 %. Hvis bare én test har positiv vekt, får den fortsatt 100 % uansett positiv miljøfaktor. Diagrammet over miljøfordeling viser andel av benchmarkvekten, ikke hvor mye av modellens ytelse som skyldes harness.')
    wf=pd.DataFrame([{'Benchmark':b['name'],'Evalueringsmiljø':harness_group(b),'Grunnvekt':base.get(b['id'],0),'Miljøfaktor (×)':factors.get(harness_group(b),1.),'Vekt (%)':100*weights.get(b['id'],0)/total} for b in bs])
    st.dataframe(wf,hide_index=True,use_container_width=True)
    group_frame=wf.groupby('Evalueringsmiljø',sort=False)['Vekt (%)'].sum().reindex(HARNESS_GROUPS,fill_value=0).reset_index()
    report_chart(st, "Vektfordeling etter evalueringsmiljø", px.bar(group_frame,x='Vekt (%)',y='Evalueringsmiljø',orientation='h',range_x=[0,100]),use_container_width=True)
    report_chart(st, "Aktive benchmarkvekter", px.bar(wf[wf['Vekt (%)']>0],x='Vekt (%)',y='Benchmark',orientation='h',range_x=[0,100]),use_container_width=True)
    selected=st.multiselect('Modeller i visningen',models,default=[m for m in models if m in suite.get('original_models',models)] if not suite.get('user_edits') else models,key='multi_models')
    if not selected: st.warning('Velg minst én modell.'); return
    result=ranking(suite,weights,selected); frame=pd.DataFrame([{k:v for k,v in r.items() if k!='Bidrag'} for r in result]); full=frame[frame['Vektet score'].notna()]
    st.subheader('Vektet score og datadekning')
    st.write('Alle testresultater omregnes først til en felles skala fra 0 til 100. Prosentresultater beholdes; rating og indekspoeng omregnes med faste, valgte ankre. Eksempel: Agent Arena har ankre 800 og 1 500; 1 150 rå indekspoeng blir 50 normaliserte poeng. Verdier utenfor ankrene avgrenses til 0 eller 100. Dette er vår verdiskala, ikke Arenas prosentresultat.')
    st.caption('Hver farget del av stolpen er testens bidrag: normalisert score ganger effektiv vekt. Eksempel: score 90 og vekt 20 % gir 18 poeng. Summen er vektet score, ikke prosent av arbeidsoppgaver som blir løst. Dekning er andelen av aktiv vekt med kjent resultat.')
    if len(full):
        fig=go.Figure()
        for b in bs:
            if weights.get(b['id'],0)>0:
                fig.add_bar(y=full['Modell'],x=[next(r for r in result if r['Modell']==m)['Bidrag'][b['id']] for m in full['Modell']],name=b['name'],orientation='h')
        fig.update_layout(barmode='stack',xaxis=dict(title='Vektet score, 0–100',range=[0,100]),yaxis=dict(autorange='reversed'),height=max(350,55*len(full)),legend=dict(orientation='h',y=-.25),margin=dict(b=110))
        report_chart(st, "Vektet modellscore", fig,use_container_width=True)
    else: st.warning('Ingen valgte modeller har full datadekning for disse vektene. Slå av tester med manglende data, eller velg andre modeller.')
    st.dataframe(frame.style.format({'Vektet score':'{:.2f}','Dekning (%)':'{:.1f}','Nedre grense':'{:.2f}','Øvre grense':'{:.2f}'},na_rep='—'),hide_index=True,use_container_width=True)
    st.caption('Bare modeller med 100 % vektet datadekning rangeres. Grenseintervallet for øvrige viser matematisk mulig score hvis ukjente normaliserte verdier ligger mellom 0 og 100; det er ikke et statistisk konfidensintervall. Ingen manglende målinger imputeres.')
    st.subheader('Sensitivitet for evalueringsmiljø')
    st.write('Sammenlign rangeringen med og uten de ekstra miljøfaktorene. Like søyler betyr at faktorene ikke endrer den vektede scoren. Forskjell betyr endret vekting av testene, ikke målt endring av en modell.')
    original=ranking(suite,base,selected)
    before={r['Modell']:r['Vektet score'] for r in original}
    comp=pd.DataFrame([{'Modell':r['Modell'],'Uten miljøjustering':before[r['Modell']],'Med miljøjustering':r['Vektet score']} for r in result])
    comp['Endring (poeng)']=pd.to_numeric(comp['Med miljøjustering'],errors='coerce')-pd.to_numeric(comp['Uten miljøjustering'],errors='coerce')
    paired=comp.dropna(subset=['Uten miljøjustering','Med miljøjustering'])
    if not paired.empty:
        report_chart(st, "Sensitivitet for evalueringsmiljø", px.bar(paired.melt(id_vars='Modell',value_vars=['Uten miljøjustering','Med miljøjustering'],var_name='Vekting',value_name='Poeng'),x='Poeng',y='Modell',color='Vekting',barmode='group',orientation='h',range_x=[0,100]),use_container_width=True)
    else: st.caption('Ingen modeller har full dekning under begge vektinger.')
    st.dataframe(comp,hide_index=True,use_container_width=True)
    st.caption('Endring i score skyldes endrede prioriteringer, ikke at modellen eller harness faktisk er blitt endret. Bare modeller med komplett datadekning under begge vektinger vises i diagrammet.')
    st.subheader('Benchmark for benchmark')
    st.write('Tabellen viser opprinnelige måleenheter, mens fargekartet viser normalisert score 0–100. Mørkere blå betyr høyere normalisert score. Tomt felt betyr at resultatet ikke finnes i datasettet. Velg én benchmark nedenfor for å se de opprinnelige verdiene i dens egen enhet.')
    raw=pd.DataFrame([{'Modell':m,**{b['name']:b['values'].get(m) for b in bs}} for m in selected])
    st.dataframe(raw,hide_index=True,use_container_width=True)
    normal=pd.DataFrame([{'Modell':m,**{b['name']:normalise(b['values'].get(m),b) for b in bs}} for m in selected]).set_index('Modell')
    report_chart(st, "Normalisert benchmarkscore (0–100)", px.imshow(normal.astype(float),zmin=0,zmax=100,color_continuous_scale='Blues',aspect='auto',labels={'color':'Normalisert score'}),use_container_width=True)
    bid=st.selectbox('Velg enkeltbenchmark', [b['id'] for b in bs],format_func=lambda id:next(b['name'] for b in bs if b['id']==id),key='multi_benchmark')
    b=next(b for b in bs if b['id']==bid)
    sub=pd.DataFrame([{'Modell':m,'Resultat':b['values'][m]} for m in selected if m in b['values']])
    if not sub.empty: report_chart(st, "Valgt benchmark – "+b["name"], px.bar(sub.sort_values('Resultat',ascending=True),x='Resultat',y='Modell',orientation='h',labels={'Resultat':b['unit']}),use_container_width=True)
    st.caption(b['note']+' | '+b['date']+' | '+b['license'])
    st.markdown(f"[Originalkilde]({b['source']}) · [Avlest utdrag]({b['via']})")
    for obs in suite.get('expansion_observations', []):
        if obs['benchmark'] == bid and obs['model'] in selected:
            st.markdown(f"{obs['model']}: [{obs['attribution']}]({obs['source']}) · {obs['effort']} · {obs['publish_date'] if obs.get('publish_date') else obs['checked']} · {obs['license']}")
    st.subheader('Resonneringsinnsats – separat, konfigurasjonsspesifikk måling')
    explain_agent_index(st)
    st.caption('Low, Medium, High, Extra high og Max er leverandør-/testkonfigurasjoner for resonneringsinnsats. De er ikke like store beregningsmengder hos alle modeller. Manglende søyler betyr manglende observasjon; diagrammet anslår ikke resultat ved en ukjent innsats.')
    effort=pd.DataFrame([{'Modell':m,'Innsats':e,'Indekspoeng':v} for m,row in BENCHMARK['models'].items() for e,v in row['scores'].items()])
    report_chart(st, "Resonneringsinnsats – Agent Arena", px.bar(effort,x='Modell',y='Indekspoeng',color='Innsats',barmode='group',category_orders={'Innsats':BENCHMARK['efforts']}),use_container_width=True)
    st.caption('Agent Arena 22.11.2026. Ikke koblet til familiepoengene over som om alle benchmarkene var kjørt på samme innsatsnivå.')
    with st.expander('Normalisering, kilder og avgrensninger'):
        st.write('Prosenttester beholdes på sin opprinnelige 0–100-skala. Arena-ratings og indekser transformeres lineært med faste illustrative ankre, avgrenset til 0–100. Dette er en eksplisitt verdiskala, ikke sannsynlighet eller prosent riktige svar. Valg av ankre påvirker samlet rangering. Modeller filtreres uten å endre ankrene.')
        st.dataframe(pd.DataFrame([{'Benchmark':b['name'],'Enhet':b['unit'],'Ankre':str(b['anchor'] or [0,100]),'Dato':b['date'],'Kilde':b['source'],'Avlest via':b['via'],'Lisens':b['license'],'Merknad':b['note']} for b in bs]),hide_index=True,use_container_width=True)
        st.write('Modellfamilieutdragene bruker publiserte modellvarianter, ofte beste målte kjøring, men innsats, harness og evalueringsdato kan variere. Overlappende tester kan dobbelttelle en kapasitet. Vektene er illustrative, ikke empirisk estimert. Ingen praktisk kvalitet eller abonnementstilgang kan utledes fra en slik score alene.')
    with st.expander('Oppdater benchmarkverdier ved behov (valgfritt)'):
        st.caption('Lokal, manuell endring for denne økten. Ingen automatisk nettinnhenting. Bruk kun sammenlignbare verdier og data du har rett til å bruke. Oppgi kilde og dato i eksporten.')
        with st.form('multi_edit'):
            eframe=pd.DataFrame([{'Modell':m,**{b['id']:b['values'].get(m) for b in bs}} for m in models])
            edit=st.data_editor(eframe,hide_index=True,num_rows='dynamic',use_container_width=True,key='multi_editor')
            source=st.text_input('Kilde / dato for egne endringer')
            save=st.form_submit_button('Lagre endringer for denne økten')
        if save:
            try:
                if not source.strip(): raise ValueError('Oppgi kilde og dato.')
                names=edit['Modell'].fillna('').astype(str).str.strip()
                if names.eq('').any() or names.duplicated().any(): raise ValueError('Modellnavn må være unike og utfylt.')
                new=copy.deepcopy(suite)
                for b in new['benchmarks']:
                    d={}
                    for name,value in zip(names,edit[b['id']]):
                        if pd.isna(value): continue
                        v=float(value)
                        if v<0 or normalise(v,b) is None: raise ValueError('Ugyldig verdi for '+b['name'])
                        d[name]=v
                    b['values']=d
                new['user_edits']=source; st.session_state.multi_suite=new
                if 'multi_models' in st.session_state: del st.session_state.multi_models
                st.rerun()
            except (ValueError,TypeError) as e: st.error(str(e))
        if st.button('Gjenopprett publisert datagrunnlag'):
            st.session_state.multi_suite=copy.deepcopy(SUITE)
            for k in ['multi_models','multi_editor']: st.session_state.pop(k,None)
            st.rerun()
    if suite.get('user_edits'): st.warning('Egendefinerte benchmarkverdier: '+suite['user_edits'])
    report_download(st,"Modellkapasitet og vekter",{"Behovsprofil":preset,"Modeller":", ".join(selected),"Skala":"Normalisert score 0–100; dekning i prosent","Egne benchmarkdata":suite.get("user_edits","Nei")},
        [("Vekter og harness-faktorer",wf),("Vektet score og datadekning",frame),("Sensitivitet",comp),("Benchmarkresultater – rå enheter",raw),("Valgt benchmark – "+b["unit"],sub)],
        ["Rangering krever full datadekning. Matematiske grenser er ikke estimater.","Benchmarkene har ulike testmiljøer og innsatsnivåer; ikke mål på praktisk plattformytelse."])
    st.download_button('Eksporter vektet resultat (CSV)',frame.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'vektet_benchmark.csv','text/csv')
    st.download_button('Eksporter benchmarkgrunnlag og vekter (JSON)',json.dumps({'suite':suite,'weights':weights,'base_weights':base,'harness_factors':factors,'harness_classification':{b['id']:harness_group(b) for b in bs}},ensure_ascii=False,indent=2),'benchmark_scenario.json','application/json')


def portfolio_metrics(suite, weights, models):
    """Max over models vs sum of benchmark-wise maxima, with explicit missing-data bounds."""
    models=list(dict.fromkeys(models))
    active=[(b,float(weights.get(b['id'],0))) for b in suite['benchmarks'] if weights.get(b['id'],0)>0]
    den=sum(w for _,w in active)
    if not models or den<=0: return None
    lo={m:0. for m in models}; hi={m:0. for m in models}; cov={m:0. for m in models}
    pl=ph=coverage=0.; rows=[]
    for b,w0 in active:
        w=w0/den; scores={m:normalise(b['values'].get(m),b) for m in models}
        known={m:s for m,s in scores.items() if s is not None}
        missing=len(known)<len(models)
        for m,s in scores.items():
            if s is None: hi[m]+=100*w
            else: lo[m]+=w*s; hi[m]+=w*s; cov[m]+=w
        best=max(known.values()) if known else 0.
        upper=100. if missing else best
        pl+=w*best; ph+=w*upper; coverage+=w if known else 0.
        rows.append({'Benchmark':b['name'],'Vekt (%)':100*w,'Beste målte modell':', '.join(m for m,s in known.items() if s==best) if known else 'Ukjent','Beste målte score':best if known else None,'Bidrag (poeng)':w*best if known else None,'Mangler':', '.join(m for m,s in scores.items() if s is None)})
    complete=[m for m in models if cov[m]>=1-1e-9]
    single=max(complete,key=lambda m:lo[m]) if complete else None
    sl=max(lo.values()); sh=max(hi.values())
    exact=all(abs(hi[m]-lo[m])<1e-9 for m in models)
    return {'single':lo[single] if single else None,'single_model':single,'single_lo':sl,'single_hi':sh,'port_lo':pl,'port_hi':ph,'coverage':100*coverage,'exact':exact,'gain_lo':max(0.,pl-sh),'gain_hi':max(0.,ph-sl),'rows':rows}


def show_portfolios(st):
    st.title('Modellporteføljer og komplementaritet')
    st.markdown('**Hvor mye kan virksomheten vinne på å velge modell etter oppgave, fremfor å bruke én modell til alt?**')
    st.caption('Samme benchmarkgrunnlag, normalisering og effektive vekter (inkludert miljøfaktorer) som i «Modellkapasitet og vekter». Hvis modul 1 ikke er brukt, benyttes Balansert. Resultatene beskriver modeller, ikke ferdige plattformer.')
    suite=st.session_state.get('multi_suite',SUITE)
    weights=st.session_state.get('multi_weights',PRESETS['Balansert'])
    models=sorted({m for b in suite['benchmarks'] for m in b['values']})
    st.write('En modellportefølje er et sett av modeller som antas tilgjengelige gjennom én eller flere lisenser. Først finner vi den beste enkeltmodellen for hele testsettet. Deretter lar vi hver test få sitt beste kjente modellresultat. For eksempel: to like vektede tester, modell A scorer 90 og 70, modell B scorer 70 og 90. Beste enkeltmodell gir 80, porteføljen gir 90 og tilleggspotensialet er 10 poeng. Dette forutsetter at oppgavene kan fordeles riktig.')
    with st.expander('Matematisk metode',expanded=True):
        st.latex(r's_j=f_j(m,h,r)')
        st.latex(r'\widetilde w_j=\frac{w_j a_{g(j)}}{\sum_k w_k a_{g(k)}}')
        st.latex(r'\sum_j \widetilde w_j=1,\qquad 0\leq s_j(c)\leq100')
        st.latex(r'Q_{\mathrm{port}}(C)=\sum_j \widetilde w_j\max_{c\in C_j}s_j(c)')
        st.write('c = (m,h,r) er en konkret konfigurasjon; C_j er de konfigurasjonene som faktisk er tilgjengelige for oppgave j. Full konfigurasjon er ikke registrert i datasettet, så beregningen nedenfor bruker modellfamilienes målte verdier som en tilnærming. Den verifiserer ikke tilgang eller kvalitet i en ferdig plattform.')
        st.latex(r'Q_{\mathrm{enkelt}}(M)=\max_{m\in M}\sum_j w_j s_{mj}')
        st.latex(r'Q_{\mathrm{port}}(M)=\sum_j w_j\max_{m\in M}s_{mj}')
        st.latex(r'\Delta Q(M)=Q_{\mathrm{port}}(M)-Q_{\mathrm{enkelt}}(M)\geq 0')
        st.write('M er modellene i porteføljen, j er benchmark, w er normalisert vekt og s er normalisert modellscore. Enkeltmodell velger én modell for alle tester; portefølje velger beste modell for hver test. Differansen er potensial i indekspoeng, ikke prosentvis produktivitetsgevinst. Likhet kan oppstå hvis én modell er best på alle aktive tester.')
        st.write('Ved manglende målinger kan matematiske grenser vises separat (ukjent score mellom 0 og 100), ikke estimerte resultater. Porteføljens øvre potensial forutsetter perfekt oppgavevalg. Benchmarkene kan ha ulike innsatsnivåer og testoppsett. Porteføljens gevinst er et teoretisk potensial gitt disse dataene, ikke en måling av faktisk harness- eller rutinggevinst.')
    den=sum(weights.get(b['id'],0) for b in suite['benchmarks'])
    if den<=0: st.warning('Velg minst én positiv vekt i modul 1.'); return
    st.dataframe(pd.DataFrame([{'Benchmark':b['name'],'Aktiv vekt (%)':100*weights.get(b['id'],0)/den} for b in suite['benchmarks'] if weights.get(b['id'],0)>0]),hide_index=True,use_container_width=True)
    example=portfolio_metrics(suite,weights,[m for m in ('GPT-6.2 Astra','Claude Fable 5.2') if m in models])
    if example and example['exact'] and all(m in models for m in ('GPT-6.2 Astra','Claude Fable 5.2')):
        st.markdown('**Regneeksempel med to modeller (aktive vekter)**')
        c1,c2,c3=st.columns(3)
        c1.metric('Beste enkeltmodell',f"{example['single']:.2f}")
        c2.metric('Porteføljepotensial',f"{example['port_lo']:.2f}")
        c3.metric('Komplementaritet (poeng)',f"+{example['port_lo']-example['single']:.2f}")
        st.caption('Eksemplet sammenligner Astra og Fable, og forutsetter tilgang til begge. Ved balanserte standardvekter samsvarer tallene med Word- og PowerPoint-tillegget.')
    st.info('Forhåndsvalg er illustrative modellporteføljer, ikke bekreftede lisensrettigheter. Copilot kan ha flere leverandører, men tilgang avhenger av arbeidsflate, tenant, region, policy og eventuelt forbruk. Basic er uavklart. Velg bare modeller som kan brukes til de relevante oppgavene når du vurderer egen virksomhet.')
    presets={'Copilot Basic':[], 'Copilot Premium':['GPT-6.2 Astra','GPT-6.2 Sol','Claude Sonnet 5.5','Claude Opus 5.5','Claude Fable 5.2'], 'ChatGPT Enterprise':['GPT-6.2 Astra','GPT-6.2 Sol'], 'Claude Enterprise':['Claude Sonnet 5.5','Claude Opus 5.5','Claude Fable 5.2']}
    st.caption('Velg modellene som skal inngå i hver plattform, og trykk Bruk modellporteføljer. Tomt valg betyr uavklart eller ingen modeller i dette scenarioet, ikke at plattformen har null kvalitet. Kombinasjonen ChatGPT + Claude består automatisk av unionen av de to valgte porteføljene.')
    if st.checkbox('Inkluder Gemini Enterprise (Standard / Plus)', value=False, key='portfolio_add_gemini'):
        presets['Gemini Enterprise (Standard / Plus)']=['Gemini 4 Neon','Gemini 4 Carbon','Claude Sonnet 5.5','Claude Opus 5.5']
        st.caption('Modellvelger og modellene må aktiveres av administrator; Claude krever forbruksbetaling. Tilgang i chat er ikke bekreftet for alle arbeidsflater. [Google: modelltilgang](https://docs.cloud.google.com/gemini/enterprise/docs/manage-web-app-features).')
    with st.form('portfolio_form'):
        choices={}
        for p,default in presets.items():
            choices[p]=st.multiselect(p,models,default=[m for m in default if m in models],key='portfolio_choice_'+p)
        st.form_submit_button('Bruk modellporteføljer',type='primary')
    choices['ChatGPT + Claude Enterprise']=list(dict.fromkeys(choices['ChatGPT Enterprise']+choices['Claude Enterprise']))
    results={p:portfolio_metrics(suite,weights,ms) for p,ms in choices.items()}
    table=[]
    fig=go.Figure()
    for p,r in results.items():
        if not r:
            table.append({'Alternativ':p,'Modeller':0,'Beste komplette enkeltmodell':None,'Enkeltmodell – poeng':None,'Enkeltmodell – nedre grense':None,'Enkeltmodell – øvre grense':None,'Portefølje – målt nedre grense':None,'Portefølje – mulig øvre grense':None,'Gevinst – nedre grense':None,'Gevinst – øvre grense':None,'Vektet dekning (%)':None}); continue
        table.append({'Alternativ':p,'Modeller':len(choices[p]),'Beste komplette enkeltmodell':r['single_model'],'Enkeltmodell – poeng':r['single'],'Enkeltmodell – nedre grense':r['single_lo'],'Enkeltmodell – øvre grense':r['single_hi'],'Portefølje – målt nedre grense':r['port_lo'],'Portefølje – mulig øvre grense':r['port_hi'],'Gevinst – nedre grense':r['gain_lo'],'Gevinst – øvre grense':r['gain_hi'],'Vektet dekning (%)':r['coverage']})
    frame=pd.DataFrame(table)
    st.subheader('Beste enkeltmodell og porteføljens tilleggspotensial')
    st.write('Hver stolpe representerer én lisensstrategi og de modellene du har valgt for den. Blått er den beste enkeltmodellen med resultater på alle aktive tester. Grønt er tillegget når vi i stedet velger den beste kjente modellen for hver benchmark. Blått + grønt er porteføljens beregnede score basert på kjente resultater.')
    st.caption('Grønt er en beregnet differanse mot den beste fullt målte enkeltmodellen, ikke en garanti for realisert gevinst. Hvis andre enkeltmodeller har manglende målinger, kan den faktiske komplementaritetsgevinsten være mindre.')
    show_bounds=st.checkbox('Vis også matematisk øvre grense ved manglende benchmarkdata (svart linje)',value=False,key='portfolio_show_bounds')
    # A comparison needs both a complete single model and a known result on every active benchmark.
    sub=frame[frame['Enkeltmodell – poeng'].notna() & (frame['Vektet dekning (%)'].fillna(0)>=100-1e-7)].copy()
    sub['Tillegg basert på kjente resultater']=(sub['Portefølje – målt nedre grense']-sub['Enkeltmodell – poeng']).clip(lower=0)
    if not sub.empty:
        fig.add_bar(y=sub['Alternativ'],x=sub['Enkeltmodell – poeng'],orientation='h',name='Beste fullt målte enkeltmodell',marker_color='#8499B2',customdata=sub[['Beste komplette enkeltmodell','Portefølje – målt nedre grense']].to_numpy(),hovertemplate='%{y}<br>Beste fullt målte modell: %{customdata[0]}<br>Enkeltmodell: %{x:.2f}<br>Portefølje: %{customdata[1]:.2f}<extra></extra>')
        fig.add_bar(y=sub['Alternativ'],x=sub['Tillegg basert på kjente resultater'],orientation='h',name='Tilleggspotensial – kjente resultater',marker_color='#69AFA1',customdata=sub[['Portefølje – målt nedre grense']].to_numpy(),hovertemplate='%{y}<br>Tillegg: %{x:.2f} poeng<br>Portefølje totalt: %{customdata[0]:.2f}<extra></extra>')
        if show_bounds:
            # Plot the upper bound from the end of the stacked bar, not from the gain alone.
            # It is a deterministic bound, not a confidence interval or a measured improvement.
            unknown=sub[sub['Portefølje – mulig øvre grense']-sub['Portefølje – målt nedre grense']>1e-9]
            if not unknown.empty:
                xx=[]; yy=[]
                for _,r in unknown.iterrows():
                    xx.extend([r['Portefølje – målt nedre grense'],r['Portefølje – mulig øvre grense'],None]); yy.extend([r['Alternativ'],r['Alternativ'],None])
                fig.add_scatter(x=xx,y=yy,mode='lines',line=dict(color='#222222',width=2),name='Matematisk øvre grense – manglende data',hoverinfo='skip')
                fig.add_scatter(x=unknown['Portefølje – mulig øvre grense'],y=unknown['Alternativ'],mode='markers',marker=dict(color='#222222',size=9,symbol='line-ns',line=dict(width=2,color='#222222')),showlegend=False,customdata=unknown[['Portefølje – målt nedre grense']].to_numpy(),hovertemplate='%{y}<br>Øvre grense: %{x:.2f}<br>Kjente resultater: %{customdata[0]:.2f}<extra></extra>')
            else: st.caption('Ingen positiv differanse mellom beregnet score og matematisk øvre grense for de viste porteføljene.')
        fig.update_layout(barmode='stack',xaxis=dict(title='Normalisert vektet score (0–100)',range=[0,101],tickvals=list(range(0,101,20))),yaxis=dict(autorange='reversed'),height=max(350,100+len(sub)*75),legend=dict(orientation='h',y=-.22),margin=dict(b=110))
        report_chart(st, "Beste enkeltmodell og porteføljepotensial", fig,use_container_width=True)
        summary=sub[['Alternativ','Beste komplette enkeltmodell','Enkeltmodell – poeng','Tillegg basert på kjente resultater','Portefølje – målt nedre grense']].rename(columns={'Beste komplette enkeltmodell':'Beste fullt målte modell','Enkeltmodell – poeng':'Enkeltmodell','Tillegg basert på kjente resultater':'Tillegg (poeng)','Portefølje – målt nedre grense':'Portefølje (totalt)'})
        st.dataframe(summary.style.format({'Enkeltmodell':'{:.2f}','Tillegg (poeng)':'{:+.2f}','Portefølje (totalt)':'{:.2f}'}),hide_index=True,use_container_width=True)
    else:
        st.warning('Ingen valgte porteføljer har en fullt målt enkeltmodell og kjente resultater på alle aktive benchmarks. Velg andre modeller eller vekter, eller se datadekningen nedenfor.')
    excluded=frame[~frame['Alternativ'].isin(sub['Alternativ'])]
    if not excluded.empty:
        st.caption('Ikke vist i hoveddiagrammet (ingen valgt modell eller utilstrekkelige benchmarkdata): '+', '.join(excluded['Alternativ'])+'. Dette betyr ikke null kapasitet.')
    with st.expander('Hva betyr den svarte linjen og manglende benchmarkdata?',expanded=show_bounds):
        st.write('Den svarte linjen (valgfri) starter ved porteføljens score basert på kjente resultater og slutter ved en matematisk øvre grense. For hver aktiv benchmark med minst ett manglende modellresultat beregnes øvre grense ved å sette en ukjent normalisert score til 100. Det er en yttergrense, ikke en forventet score, et konfidensintervall eller en målt forbedring.')
        st.write('Eksempel: blått 90, grønt 3, portefølje 93. Hvis den matematiske øvre grensen er 95, strekker den svarte linjen seg fra 93 til 95. De siste 2 poengene er ikke dokumentert ytelse. Den samme mangelen på data kan også bety at den beste enkeltmodellen ennå ikke er identifisert.')
        st.latex(r'Q_{\mathrm{port}}^{\mathrm{lo}}=\sum_j w_j \max_{m\,\mathrm{med\,kjent\,score}}s_{mj}')
        st.latex(r'Q_{\mathrm{port}}^{\mathrm{hi}}=\sum_j w_j u_j,\quad u_j=100\;\mathrm{ved\,manglende\,score}')
        st.caption('Hvis alle modeller har kjent score på en test, er u_j lik høyeste kjente score. Hvis ingen har kjent score, brukes 0 bare i den matematiske nedre grensen; dette er ikke et målt nullresultat. Gevinstgrensene tar også hensyn til ukjent score for enkeltmodellene. Vektet dekning angir andel av aktiv benchmarkvekt der minst én valgt modell har et kjent resultat, ikke andel komplette modellmålinger.')
        st.dataframe(frame,hide_index=True,use_container_width=True)
    st.caption('Modellporteføljene er scenarioer for tilgang, ikke en måling eller rangering av plattformene som helhet.')
    st.caption('Detaljtabellen viser hvilken modell som vinner hver test, dens normaliserte score og bidraget til porteføljens total. Vektet dekning for en portefølje kan være 100 % selv om noen enkeltmodeller mangler resultater.')
    p=st.selectbox('Vis beste målte modell per benchmark',list(choices),index=1,key='portfolio_detail')
    if results[p]: st.dataframe(pd.DataFrame(results[p]['rows']),hide_index=True,use_container_width=True)
    report_download(st,"Modellporteføljer",{"Behovsprofil":st.session_state.get("multi_preset","Balansert"),"Effektive vekter":str(weights),"Valgte modeller":str(choices),"Øvre grenser i diagram":show_bounds,"Enhet":"Normaliserte poeng 0–100, dekning i prosent"},
        [("Porteføljer og komplementaritet",frame),("Beste modell per benchmark – "+p,pd.DataFrame(results[p]["rows"]) if results[p] else pd.DataFrame())],
        ["Teoretisk potensial, forutsetter tilgjengelige modeller og riktig ruting. Manglende målinger gir matematiske grenser, ikke estimert ytelse."])
    st.download_button('Porteføljeresultat (.csv)',frame.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'modellportefoljer.csv','text/csv')
    st.subheader('Fra modellkapasitet til beslutning')
    st.write('En flermodellplattform kan gi komplementære styrker gjennom én lisens. Parallelle lisenser kan også gi dette, men har andre faste og variable kostnader. Vurder faktisk tilgang og oppgavetester i funksjonsmodulen; bruk deretter kostnadsmodulen, inkludert dobbeltlisensiering. Ingen automatisk kobling fra porteføljepoeng til kostnad eller godkjent tilgang.')


def dual_cost(cfg, factors, shares, target):
    """Both seats for the same persons; split one total demand across the two services."""
    if 'overlap' in cfg:
        a=allocations(cfg)['Basic + Claude – spesialister' if target else 'Claude – alle']
        seats=purchased_seats(a)
        basic=seats['Copilot Basic']; advanced=seats['Claude Enterprise']
        out={'Fast tilgang':12*(basic*seat_nok(cfg,'Copilot Basic')+advanced*(seat_nok(cfg,'Claude Enterprise')+seat_nok(cfg,'ChatGPT Enterprise'))),
             'Fast plattformdrift':sum(cfg['annual_overhead'][p] for p in PLATFORMS if (p=='Copilot Basic' and basic) or (p in ('Claude Enterprise','ChatGPT Enterprise') and advanced)),
             **{g:0. for g in GROUPS}}
        from model import credits_at
        for g in GROUPS:
            out[g]=12*a[g]['Copilot Basic']*credits_at(factors[g],cfg['credits']['Copilot Basic'][g])*cfg['credit_usd']*cfg['fx']
            for p,share in [('Claude Enterprise',shares[g]),('ChatGPT Enterprise',1-shares[g])]:
                if cfg['token_billing'][p]:
                    out[g]+=12*a[g]['Claude Enterprise']*factors[g]*share*sum(v*r for v,r in zip(cfg['tokens'][g],cfg['rates'][p][g]))*cfg['fx']
        return out
    out={'Fast tilgang':0.,'Fast plattformdrift':0.,**{g:0. for g in GROUPS}}
    used=set()
    for g in GROUPS:
        n=cfg['counts'][g]
        if not n: continue
        if target and g=='Tekst':
            p='Copilot Basic'; used.add(p); a={h:dict.fromkeys(PLATFORMS,0) for h in GROUPS}; a[g][p]=n
            c=cost(cfg,a,factors); out['Fast tilgang']+=c['Fast tilgang'];out[g]+=c[g];continue
        for p,share in [('Claude Enterprise',shares[g]),('ChatGPT Enterprise',1-shares[g])]:
            used.add(p); out['Fast tilgang']+=12*n*seat_nok(cfg,p)
            if cfg['token_billing'][p]: out[g]+=12*n*factors[g]*share*sum(v*r for v,r in zip(cfg['tokens'][g],cfg['rates'][p][g]))*cfg['fx']
    if 'workforce' in cfg:
        inactive=cfg['workforce']-sum(cfg['counts'].values())
        for p in (('Copilot Basic',) if target else ('Claude Enterprise','ChatGPT Enterprise')):
            if inactive: used.add(p); out['Fast tilgang']+=12*inactive*seat_nok(cfg,p)
    out['Fast plattformdrift']=sum(cfg['annual_overhead'][p] for p in used)
    return out


def show_dual_cost(st,cfg, levels, selected, xmax, gate):
    st.subheader('Flermodellstrategi: Premium mot parallelle Enterprise-lisenser')
    st.caption('Separat økonomisk scenario. Brukerantall, priser, forbruk og faste driftskostnader kommer fra de samme innstillingene som ovenfor. Ingen automatisk kvalifisering av modellporteføljene; sammenlign faktisk tilgang før beslutning.')
    if gate: st.info('Dette tilleggsdiagrammet er ikke omfattet av kvalitetsfilteret ovenfor. Resultatet er kun et kostnadseksempel.')
    st.write('Her sammenligner vi én tilleggslisens (Premium, Claude eller ChatGPT) med to tilleggslisenser (ChatGPT og Claude) til de samme ansatte. Ved 50 % Claude går halvparten av tokenvolumet til Claude og halvparten til ChatGPT; begge lisensprisene betales. Dette er ikke det samme som Egen kombinasjon, hvor hver ansatt bare får én hovedplattform.')
    target=st.radio('Omfang av tilleggslisens',['Alle ansatte','Kun spesialister (Basic til tekst)'],horizontal=True,key='w_dual_scope')!='Alle ansatte'
    st.write('For hver gruppe med dobbeltlisens: fordel det samme samlede tokenforbruket mellom Claude og ChatGPT. Begge seter betales; forbruket telles bare én gang. Delingen gjelder både input og output.')
    with st.form('dual_form'):
        shares={g:st.slider(f'{g} – andel av tokenforbruk til Claude (%)',0,100,50,key='w_dual_share_'+g)/100 for g in GROUPS}
        st.form_submit_button('Bruk forbruksfordeling')
    st.latex(r'K_{C+G}=F_C+F_G+\sum_g\left[\alpha_g V_{Cg}+(1-\alpha_g)V_{Gg}\right]+K_{\mathrm{grunn}}')
    st.caption('α er Claude-andelen. F inkluderer seter og fast drift; V er gruppens årlige variable kostnad dersom hele dens forbruk gikk til den aktuelle leverandøren. Grunnkostnaden gjelder Basic-brukere ved målrettet lisensiering. Eventuelle ekstra API-/integrasjonskostnader må legges inn i forutsetningene.')
    all_scen=allocations(cfg)
    names=[f'Basic + {p} – spesialister' if target else f'{p} – alle' for p in ('Premium','Claude','ChatGPT')]
    funcs={name:(lambda f, a=all_scen[name]:cost(cfg,a,f)) for name in names}
    funcs['ChatGPT + Claude (dobbeltlisens)']=lambda f:dual_cost(cfg,f,shares,target)
    t=pd.DataFrame([{'Alternativ':n,**fn(levels)} for n,fn in funcs.items()]); t['Totalt']=t[list(COLORS)].sum(axis=1)
    fig=go.Figure()
    for k,col in COLORS.items(): fig.add_bar(y=t['Alternativ'],x=t[k],name=k,orientation='h',marker_color=col)
    fig.update_layout(barmode='stack',xaxis_title='Årlig merkostnad (NOK)',height=340,legend=dict(orientation='h',y=-.25),margin=dict(b=85))
    report_chart(st, "Årskostnad – flermodellstrategier", fig,use_container_width=True); st.dataframe(t,hide_index=True,use_container_width=True)
    if selected and xmax>0:
        ks=knots(levels,selected,xmax)
        def value(fn,x): return sum(fn(factors_at(levels,selected,x)).values())
        fig, overlap = strategy_curve_chart(ks,{n:[value(fn,x) for x in ks] for n,fn in funcs.items()})
        premium=funcs[names[0]]; dual=funcs['ChatGPT + Claude (dobbeltlisens)']; roots=[]; equal=[]
        for l,r in zip(ks,ks[1:]):
            fl=value(dual,l)-value(premium,l); fr=value(dual,r)-value(premium,r)
            if abs(fl)<1e-6 and abs(fr)<1e-6: equal.append((l,r));continue
            if abs(fl)<1e-6: roots.append(l)
            if abs(fr)<1e-6: roots.append(r)
            if fl*fr<0: roots.append(l+(r-l)*(-fl)/(fr-fl))
        roots=sorted(set(round(x,10) for x in roots if not any(l-1e-9<=x<=r+1e-9 for l,r in equal)))
        if roots: fig.add_scatter(x=roots,y=[value(premium,x) for x in roots],mode='markers',name='Lik kostnad: Premium/dobbeltlisens',marker=dict(color='black',size=9,symbol='diamond'))
        fig.update_layout(xaxis_title='Forbruksindeks x (valgte grupper i sidepanelet)',yaxis_title='NOK/år',height=440,legend=dict(orientation='h',y=-.25),margin=dict(b=100))
        report_chart(st, "Kostnadskurver – flermodellstrategier", fig,use_container_width=True)
        explain_curve_overlap(st,overlap)
        st.caption('x=1 er valgt scenario, x=0 fjerner forbruk for de valgte gruppene. Samme x-definisjon og Credit-antakelser som i hoveddiagrammet. Samme aktivitet er en antakelse, ikke målt ekvivalens.')
        if roots: st.dataframe(pd.DataFrame([{'Krysning x':x,'Lik årskostnad (NOK)':value(premium,x)} for x in roots]),hide_index=True,use_container_width=True)
        if equal: st.write('Lik kostnad i intervall:',equal)
        if not roots and not equal: st.caption('Ingen kryss mellom Premium og dobbeltlisens i valgt intervall.')
        slopes=[]
        for n,fn in funcs.items():
            for l,r in zip(ks,ks[1:]): slopes.append({'Alternativ':n,'Fra x':l,'Til x':r,'dK/dx (NOK/år per x-enhet)':(value(fn,r)-value(fn,l))/(r-l)})
        with st.expander('Marginalkostnader for flermodellstrategiene'): st.dataframe(pd.DataFrame(slopes),hide_index=True,use_container_width=True)
    st.download_button('Flermodellkostnader (.csv)',t.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'flermodellkostnader.csv','text/csv')
    st.caption('Kostnadsmodellen priser forbruksandeler, ikke modellrutingen som gir høyest benchmarkscore. Sammenlign alternativer bare når krav til faktisk modelltilgang, oppgaver, funksjonalitet og sikkerhet er oppfylt.')



# Standard public rates; actual contract and model access must be verified.
# Local copy only: model.py and legacy scenario files remain compatible.
DEFAULT = copy.deepcopy(DEFAULT)
DEFAULT['rates']['Claude Enterprise']['Utvikling'] = [8., 40.]


def claude_development_rates(fable_share):
    """Share of each input/output token stream assigned to Fable (rest Opus)."""
    return [4. + 4. * fable_share, 20. + 20. * fable_share]


def consumption_adjusted_config(raw, multipliers):
    """Equivalent cost coefficients for a fixed reference workload.

    Rates are multiplied internally for cost calculation only; they are not
    changed supplier prices. Credit nodes are scaled independently of tokens.
    Fixed costs, user counts, reference volumes and original config are retained.
    """
    adjusted = copy.deepcopy(raw)
    for p, profiles in raw['rates'].items():
        for g, rates in profiles.items():
            adjusted['rates'][p][g] = [v * multipliers[p][g] for v in rates]
    for p, profiles in raw['credits'].items():
        for g, nodes in profiles.items():
            adjusted['credits'][p][g] = [v * multipliers[p][g] for v in nodes]
    return adjusted


def show_adjusted_cost(st,cfg, active, levels, selected, xmax, gate, opts, cost_assumptions, seat_rows, qualification, cost_caveats):
    st.header('Systemtilpasset forbrukssammenligning')
    st.markdown('**Samme referansearbeidsmengde – mulig ulikt ressursforbruk.** '
                'Her videreføres lisensfordelingen, prisene og referansevolumene fra råsammenligningen. '
                'For hver plattform og brukergruppe kan du justere hvor mange tokens eller fakturerbare Credits '
                'som antas å være nødvendige for denne arbeidsmengden.')
    st.caption('1,0× = uendret forbruk; 0,5× = halvparten; 2,0× = dobbelt. '
               'For tokenplattformene skaleres både input og output. For Microsoft skaleres fakturerbare Credits '
               'separat; det er ingen token–Credit-omregning. Faktorene er scenarioantakelser, ikke målte effektivitetsforskjeller.')
    with st.form('adjusted_factors'):
        mult = {p:{} for p in PLATFORMS}
        cols = st.columns(4)
        for p,c in zip(PLATFORMS,cols):
            with c:
                st.markdown('**'+p+'**')
                st.caption('Credits' if p in cfg['credits'] else 'Tokens')
                for g in GROUPS:
                    prior=opts.get('consumption_factors',{}).get(p,{}).get(g,1.)
                    try: prior=max(0.,min(10.,float(prior)))
                    except (TypeError,ValueError): prior=1.
                    mult[p][g]=st.number_input(g+' – faktor',min_value=0.,max_value=10.,value=prior,step=.1,key='w_consumption_'+p+g)
        st.form_submit_button('Bruk forbruksfaktorer',type='primary')
    st.write('Eksempel: dersom råforbruket er 2 mill. inputtokens og 0,4 mill. outputtokens per måned, gir faktor 0,5 henholdsvis 1 og 0,2 mill. tokens. Dette forutsetter at arbeidsmengden kan løses med halvparten av ressursene; det er ikke et målt effektivitetsresultat. Faktor 1 på alle felt gjenskaper råmodulen, også for Credits. Endre først når du har en begrunnet antakelse eller vil undersøke følsomheten.')
    adj=consumption_adjusted_config(cfg,mult)
    st.latex(r'V_{pg}=12\,n_{pg}\,x_g\,k_{pg}\,e\,(t_g^{in}p_{pg}^{in}+t_g^{out}p_{pg}^{out})')
    st.caption('n = brukere, x = aktivitetsfaktor, k = relativt forbruk, e = NOK/USD, t = månedlige referansetokens i millioner, p = USD per million. For Credits skaleres den eksisterende Credit-kurven med k. Fast kostnad er uendret.')
    rows=[]
    for name,a in active.items():
        raw=total(cfg,a,levels); new=total(adj,a,levels)
        rows.append({'Alternativ':name,'Rå kostnad (NOK/år)':raw,'Systemtilpasset (NOK/år)':new,'Endring (NOK/år)':new-raw})
    frame=pd.DataFrame(rows)
    fig=go.Figure()
    fig.add_bar(y=frame['Alternativ'],x=frame['Rå kostnad (NOK/år)'],name='Rå forbrukssammenligning',orientation='h',marker_color='#8499B2')
    fig.add_bar(y=frame['Alternativ'],x=frame['Systemtilpasset (NOK/år)'],name='Systemtilpasset forbruk',orientation='h',marker_color='#69AFA1')
    fig.update_layout(barmode='group',xaxis_title='Årlig merkostnad (NOK)',yaxis=dict(autorange='reversed'),height=max(350,65*len(frame)+90),legend=dict(orientation='h',y=-.2),margin=dict(b=80))
    report_chart(st, "Rå og systemtilpasset årskostnad", fig,use_container_width=True)
    st.caption('Blått og grønt i dette stolpediagrammet skiller rå og systemtilpasset beregning, ikke leverandører. Endring = systemtilpasset minus rå kostnad; negativt betyr lavere beregnet kostnad enn i råscenarioet.')
    st.dataframe(frame.style.format({k:lambda x:fmt(x) for k in frame.columns[1:]}),hide_index=True,use_container_width=True)
    if selected and xmax>0:
        st.write('x=1 er valgt referansearbeidsmengde; forbruket følger i tillegg de plattform- og profilspesifikke faktorene over. Krysningspunkter viser lik kostnad ved samme antatte arbeidsmengde. Det er ikke en garanti for at alternativene faktisk løser like mange oppgaver.')
        st.subheader('Systemtilpassede kostnadskurver')
        xs=knots(levels,selected,xmax)
        fig, overlap = strategy_curve_chart(xs,{name:[total(adj,a,factors_at(levels,selected,x)) for x in xs] for name,a in active.items()})
        fig.update_layout(xaxis_title='x – referansearbeidsmengde (valgte grupper)',yaxis_title='NOK/år',height=430,legend=dict(orientation='h',y=-.25),margin=dict(b=100))
        report_chart(st, "Systemtilpassede kostnadskurver", fig,use_container_width=True)
        explain_curve_overlap(st,overlap)
        cross=pd.DataFrame(crossings(adj,active,levels,selected,xmax))
        if not cross.empty: st.dataframe(cross,hide_index=True,use_container_width=True)
        else: st.caption('Ingen økonomiske krysningspunkter i valgt intervall.')
        show_marginal_costs(st,adj,active,levels,selected,xs)
    show_per_user_marginal_costs(st,adj)
    st.caption('Systemmodulen viser de valgte hovedlisensstrategiene. Dobbeltlisens og todimensjonal sensitivitet finnes fortsatt i råmodulen.')
    st.caption('Sammenlign bare alternativer som kan levere samme kvalitetsnivå og oppgaveomfang. '
               'Reell ressursbruk påvirkes blant annet av modell, resonneringsinnsats, harness, caching, iterasjoner og verktøy. '
               'Dette er en følsomhetsanalyse, ikke en måling av kostnad per fullført oppgave. '
               'Null fakturerbart forbruk forblir null uansett faktor. Inkluderte kvoter og ekstra verktøykostnader er ikke automatisk beregnet.')
    st.download_button('Systemtilpassede kostnader (.csv)',frame.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'systemtilpassede_kostnader.csv','text/csv')
    report_download(st,'Kostnadssimulering – systemtilpasset',{**cost_assumptions(),'Systemfaktorer':str(mult)}, [('Kjøpte seter og aktive',seat_rows),('Årlig merkostnad (NOK)',frame),('Kvalifisering',qualification)],cost_caveats)
    return mult


def collect_chapter(doc, page, cost_mode=None):
    """Render the same UI code with an isolated scenario snapshot."""
    view=ReportView()
    snapshot=copy.deepcopy(doc)
    snapshot["inputs"]["page"]=page
    if cost_mode is not None: snapshot["inputs"]["cost"]["cost_view"]=cost_mode
    apply(view.session_state,snapshot)
    try:
        render_app(view,report_mode=True)
    except ReportStop:
        pass
    if view.reports:
        return view.reports[0]
    # Explicitly record an empty/gated module rather than omit it or substitute defaults.
    return (page,{},[],view.warnings or ["Ingen resultater for de valgte innstillingene."],list(view.session_state.get("_report_figures",[])))


def build_scenario_report(doc):
    from scenario_io import PAGES, COST_MODES, validate
    doc=validate(doc)
    chapters=[collect_chapter(doc,p) for p in PAGES[:-1]]
    # Both cost views are part of the same scenario and use its unchanged inputs.
    chapters.extend(collect_chapter(doc,PAGES[-1],mode) for mode in COST_MODES)
    return combined_pdf(doc,chapters)


def full_export(st, report_mode=False):
    if report_mode: return
    try:
        doc=capture(st.session_state)
        data=encode(doc)
        st.session_state["_last_scenario_json"]=data
        st.sidebar.download_button("Last ned scenario",data,"ki_scenario_v1.json","application/json",key="full_export")
        # Navigation alone does not invalidate a report, but every analytical input does.
        fingerprint=copy.deepcopy(doc)
        fingerprint["inputs"].pop("page",None)
        key=hashlib.sha256(json.dumps(fingerprint,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if st.session_state.get("_combined_key")!=key:
            st.session_state.pop("_combined_pdf",None)
            st.session_state.pop("_combined_key",None)
        if st.sidebar.button("Klargjør samlet scenariorapport (PDF)",key="prepare_combined"):
            try:
                with st.spinner("Genererer diagrammer og samlet rapport …"):
                    pdf=build_scenario_report(doc)
                st.session_state["_combined_pdf"]=pdf
                st.session_state["_combined_key"]=key
            except Exception as e:
                st.sidebar.error("Kunne ikke generere samlet rapport: "+str(e))
        if st.session_state.get("_combined_key")==key:
            st.sidebar.download_button("Last ned samlet scenariorapport (PDF)",st.session_state["_combined_pdf"],
                "ki_scenariorapport.pdf","application/pdf",key="combined_export")
    except ValueError as e: st.sidebar.warning("Scenario kan ikke eksporteres før inndata er korrigert: "+str(e))


def render_app(st, report_mode=False):
    if not report_mode: st.set_page_config(page_title='KI-plattformer | Scenarioanalyse', layout='wide')
    st.session_state["_report_figures"]=[]
    for _key in list(st.session_state):
        if _key not in EDITOR_KEYS and not _key.startswith('w_editor_') and (
            _key.startswith(('w_', 'multi_w_', 'portfolio_choice_', 'access_')) or _key in ('multi_preset', 'multi_models', 'portfolio_detail', 'portfolio_show_bounds', 'portfolio_add_gemini', 'multi_benchmark')
        ):
            st.session_state[_key] = st.session_state[_key]
    # Import before any affected widget is instantiated.
    if "_pending_import" in st.session_state:
        kind,incoming=st.session_state.pop("_pending_import")
        if kind=="full": apply(st.session_state,incoming)
        else: apply_cost(st.session_state,incoming)
    if "scenario_id" not in st.session_state: st.session_state.scenario_id=str(uuid.uuid4())
    with st.sidebar.expander("Hele scenarioet",expanded=True):
        st.text_input("Scenario-ID",key="scenario_id")
        uploaded_all=st.file_uploader("Last inn scenario (.json)",type="json",key="scenario_upload")
        if uploaded_all is not None:
            try:
                kind, incoming=parse_upload(uploaded_all.getvalue())
                st.caption("Forhåndsvisning: "+("alle moduler" if kind=="full" else "kun eldre kostnadsscenario"))
                st.write(preview(incoming,kind))
                if st.button("Bruk importert scenario",key="scenario_apply"):
                    st.session_state["_pending_import"]=(kind,incoming)
                    st.rerun()
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
                st.error("Ugyldig scenariofil: "+str(e))
    page=st.sidebar.radio('Velg analyseområde',['Modellkapasitet og vekter','Modellporteføljer','Funksjonstilgang og arkitektur','Kostnadssimulering'],key='app_page')
    with st.sidebar.expander('Start her – hva skal jeg velge?'):
        st.markdown("""**1. Modellkapasitet og vekter:** Undersøk modellstyrker; standardvektene er et ferdig eksempel.

    **2. Modellporteføljer:** Se mulig tilleggspotensial fra flere modeller med samme vekter som i punkt 1.

    **3. Funksjonstilgang og arkitektur:** Undersøk hva lisensene faktisk gir rett til. Kapasitet og tilgang er forskjellige ting.

    **4. Kostnadssimulering:** Angi ansatte, pris og forbruk; sammenlign økonomiske scenarioer. Bruk standardverdiene først. Rå sammenligning holder referansetokens like, systemtilpasset sammenligning lar forbruk variere.

    Du trenger ikke fylle ut alle felt. Forhåndsinnstillingene er illustrative, ikke anbefalinger. Analysene gir støtte til en beslutning, ikke en automatisk anbefaling. Kvalitetsfilteret i kostnadsdelen er valgfritt og bruker en separat Agent Arena-indeks.""")
    st.sidebar.caption('Privat initiativ. Ikke registrer fortrolige opplysninger i en offentlig skyinstans.')
    st.sidebar.caption('Ingen kontinuerlig oppdatering eller ekstern datainnhenting. Data er forhåndsutfylt; endringer skjer på forespørsel i den aktive økten.')
    if page!='Kostnadssimulering':
        if page=='Modellkapasitet og vekter': show_benchmarks(st)
        elif page=='Modellporteføljer': show_portfolios(st)
        else:
            platform_reading_help(st)
            show_platforms(st)
        full_export(st,report_mode)
        st.stop()

    if 'preset' not in st.session_state:
        st.session_state.preset=copy.deepcopy(DEFAULT)
        st.session_state.preset['counts']={'Tekst':320,'Analyse':100,'Utvikling':100}
        st.session_state.preset['workforce']=400
        st.session_state.preset['overlap']=0
        st.session_state.preset['tokens']={'Tekst':[.2,.05],'Analyse':[.8,.2],'Utvikling':[3.,.75]}
    with st.sidebar:
        st.header('Scenario')
        cost_view=st.radio('Kostnadsmodul',['Rå token- og Credit-sammenligning','Systemtilpasset forbrukssammenligning'],index=int(st.session_state.get('import_options',{}).get('cost_view')=='Systemtilpasset forbrukssammenligning'),key='w_cost_view')
        st.caption('Velg rå sammenligning for like tokenvolumer, eller systemtilpasset for å justere ressursforbruket per plattform. Begge bruker de samme prisene og brukergruppene. Du kan begynne med standardscenarioet.')
        if st.button('Tilbakestill standardforutsetningene'):
            for k in list(st.session_state):
                if k.startswith('w_') or k in ('preset','import_options','_cost_input'): del st.session_state[k]
            st.rerun()
        cfg=copy.deepcopy(st.session_state.preset)
        opts=st.session_state.get('import_options',{})
        st.subheader('Ansatte og aktive brukere')
        cfg['workforce']=st.number_input('Ansatte totalt',min_value=1,value=int(cfg.get('workforce',active_count(cfg))),step=1,key='w_workforce')
        st.caption('Alle aktive bruker tekst. Analyse og utvikling er tillegg som kan overlappe. Antall aktive personer og seter telles én gang, oppgaveforbruk summeres separat.')
        legacy='overlap' not in cfg
        if legacy:
            st.info('Eldre scenario: eksklusive profiler og opprinnelige kostnader beholdes. Velg overlappende oppgaver for å endre modellen.')
        def reset_population_widgets():
            # Preserve the user's explicit custom split unless population changes.
            for k in list(st.session_state):
                if k.startswith(('w_custom','w_purchased_')):
                    del st.session_state[k]
            if 'import_options' in st.session_state:
                for k in ('custom','custom_seats'):
                    st.session_state['import_options'].pop(k,None)
        def reset_mode_widgets():
            reset_population_widgets()
            for g in GROUPS:
                st.session_state.pop('w_count'+g,None)
            st.session_state.pop('w_overlap',None)
        mode=st.radio('Brukermodell',['Overlappende oppgaver','Eksklusive profiler (eldre scenario)'],index=int(legacy),key='w_usage_mode',on_change=reset_mode_widgets)
        if mode=='Overlappende oppgaver' and legacy:
            cfg['counts']['Tekst']=active_count(cfg)
            cfg['overlap']=0
        elif mode!='Overlappende oppgaver' and not legacy:
            cfg['counts']['Tekst']=max(0,cfg['counts']['Tekst']-cfg['counts']['Analyse']-cfg['counts']['Utvikling']+cfg['overlap'])
            cfg['counts']['Analyse']-=cfg['overlap']
            cfg.pop('overlap')
        for g in GROUPS:
            label=g+' – aktive per måned'
            cfg['counts'][g]=st.number_input(label,min_value=0,value=int(cfg['counts'][g]),step=1,key='w_count'+g,on_change=reset_population_widgets)
        N=active_count(cfg)
        if 'overlap' in cfg:
            a,d=cfg['counts']['Analyse'],cfg['counts']['Utvikling']
            lo,hi=max(0,a+d-N),min(a,d)
            if lo>hi: st.error('Analyse og utvikling kan hver for seg ikke overstige tekstbrukere.'); st.stop()
            prior=int(st.session_state.get('w_overlap',cfg['overlap']))
            if not lo<=prior<=hi:
                st.session_state['w_overlap']=max(lo,min(hi,prior))
                reset_population_widgets()
            cfg['overlap']=st.number_input('Brukere som gjør både analyse og utvikling',min_value=lo,max_value=hi,value=max(lo,min(hi,prior)),step=1,key='w_overlap',on_change=reset_population_widgets)
            st.write('Unike spesialister: '+str(a+d-cfg['overlap']))
        st.metric('Aktive per måned',fmt(N))
        if N>cfg['workforce']: st.error('Aktive kan ikke overstige antall ansatte.'); st.stop()
        st.subheader('Forbruk i valgt scenario')
        levels={g:num(st,g+' – faktor',opts.get('levels',{}).get(g,1.),'w_factor'+g,.25) for g in GROUPS}
        st.caption('1× = referansevolum per bruker. Gruppene kan endres uavhengig.')
        st.subheader('Kostnadskurver')
        st.caption('x er en dimensjonsløs multiplikator, ikke tokenantall. Ved valgt faktor 2 for Analyse er x=1 lik 2 ganger grunnreferansen, x=3 lik 6 ganger grunnreferansen. Maksimum x bestemmer hvor langt diagrammet går, ikke valgt forbruk. Velg hvilke grupper som varierer langs kurven.')
        selected=st.multiselect('Grupper som varierer med x',GROUPS,default=opts.get('selected',['Analyse','Utvikling']),key='w_selected')
        xmax=num(st,'Maksimum x',opts.get('xmax',10.),'w_xmax',1.,100.)
        st.caption('Øvrige grupper holdes på valgt faktor. For grupper som varierer, multipliseres valgt faktor med x.')

    st.title('KI-plattformer – '+cost_view)
    st.caption('Råmodulen sammenligner samme tokenvolum for tokenplattformene og separate Credit-antakelser for Microsoft. Systemmodulen justerer forbruket ved samme antatte arbeidsmengde. Begge er scenarioer.')
    st.caption('Virksomhetsscenarioer | NOK per år, ekskl. mva. | Ingen modell-API-kall eller database kreves.')
    st.info('Uavhengig prosjekt utviklet på privat initiativ. Representerer ingen virksomhets offisielle vurdering. Ikke oppgi fortrolige opplysninger, personopplysninger, interne avtalepriser eller faktiske interne forbruksdata i en offentlig skyinstans.')
    st.info('Standardverdiene er illustrative og bygger på et prisgrunnlag datert 29.–30.11.2026. De er ikke live-priser eller bindende pristilbud. ChatGPTs 200 kr per sete er en antakelse; token- og Credit-volum er separate scenarioforutsetninger. Basic er ikke funksjonelt likeverdig med spesialistløsningene.')

    with st.container():
        st.subheader('0. Modellkapasitet, tilgang og kvalitetskrav')
        st.markdown("**Fem separate dimensjoner:** modelltilgang og kapasitet; funksjonell tilgang; arkitektur og integrasjon; sikkerhet og styring; økonomi. Fargekoding gjelder tilgang, ikke produktorganisering eller pris.")
        st.caption('Grønt: dokumentert tilgang (også med forbruksbetaling). Gult: konkret vesentlig begrensning. Oransje: separat rettighet. Rødt: dokumentert utilgjengelig. Grått: ikke tilstrekkelig dokumentert.')
        st.markdown('**Modellkapasitet ved ulik resonneringsinnsats**')
        st.caption('Forhåndsutfylt: Agent Arena Index (overall), 22.11.2026. Måler agentytelse i Arenas oppsett, ikke generell intelligens, ren tekstkvalitet eller ytelse i de fire abonnementene. Bare observerte kombinasjoner er vist. Tomt betyr manglende data, ikke null.')
        st.markdown('[Datakilde: Arena / lmarena-ai](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/agent_capability/latest) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · Utvalg avrundet til én desimal; xHigh vises som Extra high. Ingen tilknytning til eller godkjenning fra Arena.')
        explain_agent_index(st)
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
            bedited=session_data_editor(st,bframe,hide_index=True,use_container_width=True,disabled=['Modell'],num_rows='fixed',key='w_bscores',column_config={e:st.column_config.NumberColumn(min_value=0,step=.1,format='%.1f') for e in BENCHMARK['efforts']})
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
            report_chart(st, "Modellkapasitet ved ulik resonneringsinnsats", fig,use_container_width=True)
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
        st.write('Her angis et minimum i den opprinnelige benchmarkens poeng, ikke en sum av tester og ikke den normaliserte 0–100-scoren fra modellmodulen. Standard 0 betyr at det ikke stilles noe numerisk benchmarkkrav. Et positivt tall er bare relevant dersom du vil undersøke virkningen av en bestemt terskel.')
        st.caption(f'Aktiv referanse: {bname or "uidentifisert benchmark"} · {bversion or "ukjent versjon"} · {bdate or "udatert"}.')
        if bname==BENCHMARK['name'] and bversion==BENCHMARK['version'] and bdate==BENCHMARK['date']:
            st.write('For det medfølgende Agent Arena-utdraget er 1 000 et historisk referansenivå. Ved terskel 1 300 vil for eksempel en score på 1 274,5 ikke nå kravet, mens 1 342,1 når det. 1 300 er et regneeksempel, ikke en anbefaling. Se de faktiske, aktive modellverdiene nedenfor; disse kan være endret i økten.')
        else:
            st.info('Du bruker et annet eller endret benchmarkgrunnlag. Bruk poengskalaen til denne kilden; Arena-referansen på 1 000 og terskeleksemplet gjelder ikke automatisk.')
        if bdata:
            ref_scores=pd.DataFrame(bdata).sort_values('Indekspoeng',ascending=False)
            st.caption(f'Observerte resultater i aktiv tabell: {ref_scores["Indekspoeng"].min():.1f}–{ref_scores["Indekspoeng"].max():.1f} poeng. Dette er utvalgets spenn, ikke skalaens grenser.')
            with st.expander('Referanseverdier for å velge et minimumskrav',expanded=True):
                st.dataframe(ref_scores.style.format({'Indekspoeng':'{:.1f}'}),hide_index=True,use_container_width=True)
                st.write('Velg eventuelt en terskel med utgangspunkt i en modell og innsats som faktisk har vist tilstrekkelig kvalitet på virksomhetens oppgaver. Uten en slik begrunnelse kan du beholde 0. Bruk ikke en høyere terskel bare fordi en profil har flere ansatte eller fordi flere benchmarks er lagt til i en annen modul.')
        st.caption('Med filteret avslått vises også uavklarte alternativer i økonomien. Med filteret på må hver tildelt plattform/profil oppfylle både eventuelt benchmarkkrav, tilgang og praktisk oppgavetest.')
        requirements={}
        for g,c in zip(GROUPS,st.columns(3)):
            with c: requirements[g]=st.number_input(g+' – minimum indekspoeng',min_value=0,value=int(qopts.get('requirements',{}).get(g,0)),step=10,key='w_qreq'+g)
        st.caption('Eksempelmodellene er forhåndsvalgt for å demonstrere sammenligningen, ikke som bekreftede lisensrettigheter. Basic står uavklart. Kvalitetsfilteret er av som standard, slik at økonomien kan utforskes umiddelbart.')
        st.markdown('**Registrer dokumentasjon per plattform og brukerprofil (valgfritt)**')
        st.write('Modell og Innsats velger hvilken målt konfigurasjon som vurderes; en tom poengverdi betyr ingen måling. Tilgang beskriver om modellen er tilgjengelig i din lisens og arbeidsflate. Velg Bekreftet begrensning bare dersom begrensningen er kjent; koden regner den som dokumentert tilgang, så oppgavetesten må avdekke om begrensningen hindrer oppgaven. Krever separat avtale eller Ikke tilgjengelig gir avslag. Oppgavetest er din egen praktiske vurdering: Bestått, Ikke bestått eller Ikke vurdert.')
        st.caption('Ikke vurdert eller Uavklart er ikke godkjent. Eksempel: en modell kan ha nok benchmarkpoeng, men strategien er fortsatt uavklart hvis oppgavetesten ikke er gjennomført. Modell- og innsatsvalg her justerer ikke prisene automatisk.')
        rows=[]
        for g in GROUPS:
            for p in PLATFORMS:
                candidate=('Uavklart / annen','Uavklart')
                if p=='Claude Enterprise': candidate=('Claude Fable 5.2','Max') if g=='Utvikling' else ('Claude Sonnet 5.5','High')
                elif p in ('Copilot Premium','ChatGPT Enterprise'): candidate=('GPT-6.2 Astra','Max') if g=='Utvikling' else ('GPT-6.2 Sol','Max')
                prior=qopts.get('evidence',{}).get(g,{}).get(p,{})
                rows.append({'Profil':g,'Plattform':p,'Modell':prior.get('model',candidate[0]),'Innsats':prior.get('effort',candidate[1]),'Tilgang':prior.get('access','Uavklart'),'Oppgavetest':prior.get('test','Ikke vurdert')})
        edited=session_data_editor(st,pd.DataFrame(rows),hide_index=True,use_container_width=True,disabled=['Profil','Plattform'],num_rows='fixed',key='w_qmatrix',column_config={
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
        st.write('Setepris er månedlig lisenskostnad per ansatt. Fast plattformkostnad er årlig tillegg per brukt plattform, f.eks. drift eller administrasjon. Regnekursen omregner USD til NOK: 10 betyr at 1 USD regnes som 10 NOK. Credit-prisen er USD per fakturerbar Credit. Eksisterende grunnlisenser og inkludert forbruk må vurderes mot avtalen.')
        cfg['fx']=st.number_input('Regnekurs NOK per USD',min_value=.01,value=float(cfg['fx']),step=.1,key='w_fx')
        cfg['credit_usd']=num(st,'USD per Copilot Credit',cfg['credit_usd'],'w_creditprice',.001)
        cols=st.columns(4)
        for p,c in zip(PLATFORMS,cols):
            with c:
                st.markdown('**'+p+'**')
                cfg['seat_currency'][p]=st.selectbox('Valuta for setekostnad',['NOK','USD'],index=['NOK','USD'].index(cfg['seat_currency'][p]),key='w_currency'+p)
                cfg['seats'][p]=num(st,'Pris per bruker/mnd.',cfg['seats'][p],'w_seat'+p,5.)
                cfg['annual_overhead'][p]=num(st,'Ekstra fast plattformkostnad/år (NOK)',cfg['annual_overhead'][p],'w_overhead'+p,1000.)
                if p in cfg['token_billing']:
                    cfg['token_billing'][p]=st.checkbox('Tokenbasert tillegg',value=cfg['token_billing'][p],key='w_billing'+p)
                st.caption(f'{seat_nok(cfg,p):,.2f} NOK per sete/mnd.')
        st.caption('Årlig plattformkostnad påløper én gang dersom minst ett sete er kjøpt. Slå av tokenbasert tillegg bare hvis avtalen dekker det modellerte forbruket; overforbruk er ikke automatisk beregnet.')
        st.markdown("**Gemini Enterprise – prisgrunnlag, ikke kostnadskurve:** Google oppgir en startpris på 30 USD per sete per måned for Standard/Plus samlet som tilbudskategori, ikke en bekreftet pris for hver utgave. I dokumentert kvoteregime gir Standard og Plus henholdsvis 160 og 200 assistentforespørsler per sete per dag til en felles kvotepool. Overforbruk og tredjepartsmodeller kan faktureres separat. Antall forespørsler kan ikke omregnes til fakturerbare tokens uten antakelser om oppgavemiks, daglig forbruk og avtale. Derfor inngår ikke Gemini i kostnadskurvene; ukjent kostnad behandles ikke som null. Se [prisoversikt](https://gemini.google/us/subscriptions/?Fdc=gemini_lp&Gdc=owned&hl=en), [kvoter og fakturering](https://docs.cloud.google.com/gemini/enterprise/docs/quotas-and-pay-as-you-go-usage) og [avtaleinformasjon](https://cloud.google.com/gemini-enterprise/faq). Kontrollert 01.12.2026.")
    with st.expander('2. Differensiert token- og Credit-forbruk',expanded=False):
        st.write('Tokens er biter av tekst/kode som modellen behandler; de er ikke det samme som ord eller antall spørsmål. Input er det som sendes til modellen (inkludert eventuell kontekst); output er det modellen genererer, og kan omfatte fakturerbare resonneringstokens etter leverandørens vilkår. 0,2 i feltet betyr 200 000 tokens per ansatt per måned. Verdiene er illustrative referanser ved faktor 1, ikke observert forbruk.')
        st.markdown('**Referansetokens per bruker per måned (millioner)**')
        for g,c in zip(GROUPS,st.columns(3)):
            with c:
                st.write(g)
                cfg['tokens'][g][0]=num(st,'Input',cfg['tokens'][g][0],'w_in'+g,.1)
                cfg['tokens'][g][1]=num(st,'Output',cfg['tokens'][g][1],'w_out'+g,.05)
        st.caption('Eksempel: 2 mill. inputtokens til 2 USD/mill. og 0,4 mill. outputtokens til 10 USD/mill. gir 8 USD per ansatt per måned før valutakurs. Årskostnaden multipliseres med 12 og antall ansatte. Caching, rabatter og inkluderte kvoter beregnes ikke automatisk.')
        st.markdown('**Tokenpriser per million tokens (USD)**')
        for p in cfg['rates']:
            st.write(p)
            for g,c in zip(GROUPS,st.columns(3)):
                with c:
                    st.caption(g)
                    if p=='Claude Enterprise' and g=='Utvikling':
                        rates=cfg['rates'][p][g]
                        share=(rates[0]-4.)/4.
                        standard=0<=share<=1 and abs(share*100-round(share*100))<1e-8 and abs(rates[1]-(20.+20.*share))<1e-8
                        st.caption('Velg hvilken andel av utviklernes tokens som prises som Fable. 0 % = bare Opus; 100 % = bare Fable (standard, samme pristrinn som Astra). 50 % gir gjennomsnitt av de to inputprisene og de to outputprisene. Dette er en tokenandel, ikke andel ansatte eller målt oppgavefordeling.')
                        mode=st.selectbox('Utviklingsmodell / prismiks',['Opus / Fable (standardpris)','Egne avtalte priser'],index=0 if standard else 1,key='w_claude_dev_price_mode')
                        if mode=='Opus / Fable (standardpris)':
                            share=st.slider('Fable-andel av input og output (%)',0,100,round(100*share) if standard else 100,key='w_claude_fable_share')/100
                            cfg['rates'][p][g]=claude_development_rates(share)
                            st.caption(f'Opus {100*(1-share):.0f} % / Fable {100*share:.0f} %: USD {cfg["rates"][p][g][0]:.2f} input / {cfg["rates"][p][g][1]:.2f} output per million.')
                        else:
                            cfg['rates'][p][g][0]=num(st,'Inputpris',rates[0],'w_ratein'+p+g,.5)
                            cfg['rates'][p][g][1]=num(st,'Outputpris',rates[1],'w_rateout'+p+g,.5)
                    else:
                        cfg['rates'][p][g][0]=num(st,'Inputpris',cfg['rates'][p][g][0],'w_ratein'+p+g,.5)
                        cfg['rates'][p][g][1]=num(st,'Outputpris',cfg['rates'][p][g][1],'w_rateout'+p+g,.5)
        st.write('Copilot Credits er Microsofts faktureringsenhet for visse agent- og kapasitetsaktiviteter; den kan ikke omregnes direkte fra tokens. Angi anslått fakturerbart forbruk per person ved aktivitetsnivå 1, 5 og 10. Appen regner mellom punktene med rette linjer og viderefører siste stigning over 10. 0 betyr ingen ekstra Credit-kostnad i scenarioet, ikke ubegrenset gratis KI eller at alle funksjoner er tilgjengelige.')
        st.markdown('**Credits per bruker per måned ved 1×, 5× og 10×**')
        for p in cfg['credits']:
            st.write(p)
            for g,c in zip(GROUPS,st.columns(3)):
                with c:
                    st.caption(g)
                    for i,x in enumerate((1,5,10)):
                        cfg['credits'][p][g][i]=num(st,f'{x}×',cfg['credits'][p][g][i],f'w_cred{p}{g}{i}',100.)
                    if sorted(cfg['credits'][p][g])!=cfg['credits'][p][g]: st.error('Credits må være ikke-avtakende mellom 1×, 5× og 10×.')
        st.caption('Credits interpoleres lineært fra 0, 1, 5 og 10×, og ekstrapoleres med siste stigning over 10×. Dette er ikke en omregning fra tokens. Standardmodellpriser tilsvarer Sonnet/Sol for tekst og analyse og Fable/Astra for utvikling. Sett Fable-andelen til 0 % for å gjenskape tidligere Opus/Astra-scenario. Priser avlest 30.11.2026; Fable og Astra krever relevant modelltilgang og avtale. Ingen automatisk kobling til kvalitetsvalget.')

    if any(v != sorted(v) for profiles in cfg['credits'].values() for v in profiles.values()):
        st.error('Korriger Credit-forutsetningene før beregning.')
        st.stop()

    scenarios=allocations(cfg)
    with st.expander('3. Egen lisensfordeling – kombiner alle fire plattformer',expanded=False):
        st.caption('Fordel aktive brukere på hovedplattform, uavhengig av kjøpte seter. Avanserte seter erstatter Basic som hovedplattform; underliggende M365-grunnlisens er ikke medregnet.')
        overlapping='overlap' in cfg
        groups=cohort_counts(cfg) if overlapping else cfg['counts']
        previous=opts.get('custom',{})
        if overlapping:
            previous=allocation_cohorts(previous) if '_overlap' in previous else {}
        elif '_overlap' in previous:
            previous={}
        cohort_rows={}
        for g,c in zip(groups,st.columns(len(groups))):
            with c:
                st.write('**'+g+'**')
                row={}; remaining=groups[g]
                for p in PLATFORMS[1:]:
                    default=min(remaining,int(previous.get(g,{}).get(p,remaining if p==PLATFORMS[1] and g not in ('Tekst','Kun tekst') else 0)))
                    n=st.number_input(p+' – aktive',min_value=0,value=default,step=1,key='w_custom'+g+p)
                    row[p]=n; remaining=max(0,remaining-n)
                row[PLATFORMS[0]]=groups[g]-sum(row.values())
                cohort_rows[g]=row
                st.write(f'Basic – aktive: {row[PLATFORMS[0]]}')
        custom=task_allocation(cohort_rows) if overlapping else cohort_rows
        st.markdown('**Kjøpte seter – også ubrukte**')
        custom_seats={}
        for p,c in zip(PLATFORMS[1:],st.columns(3)):
            with c:
                default=max(0,active_on_platform(custom,p))
                custom_seats[p]=st.number_input(p+' – kjøpte seter',min_value=0,value=int(opts.get('custom_seats',{}).get(p,default)),step=1,key='w_purchased_'+p)
        custom_seats[PLATFORMS[0]]=cfg['workforce']-sum(custom_seats.values())
        st.write(f"Basic – seter: {custom_seats[PLATFORMS[0]]}")
        try:
            if any(n<0 for row in cohort_rows.values() for n in row.values()): raise ValueError("Aktiv fordeling overstiger antall aktive i en profil.")
            scenarios['Egen kombinasjon']=with_purchased(custom,custom_seats,cfg['workforce'])
        except ValueError as e:
            st.error(str(e))

    st.write('**Lisensstrategier:** Alle-strategier kjøper seter til hele arbeidsstokken. Spesialiststrategier kjøper avanserte seter til aktive i Analyse og Utvikling, Basic til øvrige. Egen kombinasjon skiller aktiv tildeling fra kjøpte seter. Dobbeltlisens behandles separat.')
    st.caption('Valgene under bestemmer hvilke strategier som vises og sammenlignes, ikke antall ansatte eller kostnad per bruker.')
    chosen=st.multiselect('Alternativer som skal sammenlignes',list(scenarios),default=[s for s in opts.get('chosen',['Basic – alle','Premium – alle','Claude – alle','ChatGPT – alle','Basic + Premium – spesialister','Basic + Claude – spesialister','Basic + ChatGPT – spesialister','Egen kombinasjon']) if s in scenarios],key='w_chosen')
    chosen=[s for s in chosen if s in scenarios]
    if not chosen: st.warning('Velg minst ett alternativ.'); st.stop()
    qualification=pd.DataFrame([{'Alternativ':name,**evaluate_scenario(scenarios[name],evidence,requirements,active_benchmark)} for name in chosen])
    st.subheader('Kvalifisering før økonomisk sammenligning')
    st.write('Oppfyller krav = alle aktive plattform/profil-par er kvalifisert. Oppfyller ikke krav = minst ett par har dokumentert avslag, ikke bestått oppgavetest eller score under positiv terskel. Uavklart = dokumentasjon mangler for minst ett par, uten påvist avslag. Tallet i parentes i tabellen er antall berørte ansatte.')
    st.dataframe(qualification,hide_index=True,use_container_width=True)
    if gate:
        chosen=[name for name in chosen if evaluate_scenario(scenarios[name],evidence,requirements,active_benchmark)['Status']=='Oppfyller krav']
        if not chosen:
            st.warning('Ingen valgte alternativer oppfyller alle krav med registrert dokumentasjon. Oppdater tilgang, oppgavetest eller terskel, eller slå av filteret for å vise rent økonomiske scenarioer.')
            st.stop()
    else:
        st.caption('Kvalitetsfilter er av. Økonomiske resultater gjelder også alternativer med uavklarte eller ikke oppfylte krav.')
    active={s:scenarios[s] for s in chosen}
    seat_rows=pd.DataFrame([{"Alternativ":name,"Plattform":p,"Kjøpte seter":n,"Aktive per måned":active_on_platform(a,p),"Fast setepris (NOK/mnd.)":seat_nok(cfg,p)} for name,a in active.items() for p,n in purchased_seats(a).items()])
    st.dataframe(seat_rows,hide_index=True,use_container_width=True)
    def cost_snapshot(mult=None):
        state=default_cost()
        state.update(config=cfg,custom=custom,custom_seats=custom_seats,levels=levels,selected=selected,xmax=xmax,chosen=list(qualification['Alternativ']),
            quality=dict(requirements=requirements,evidence=evidence,gate=gate,benchmark=benchmark),cost_view=cost_view,
            consumption_factors=mult or {p:{g:st.session_state.get('w_consumption_'+p+g,opts.get('consumption_factors',{}).get(p,{}).get(g,1.)) for g in GROUPS} for p in PLATFORMS},
            claude_dev_price_mode=st.session_state.get('w_claude_dev_price_mode',state['claude_dev_price_mode']),
            claude_fable_share=st.session_state.get('w_claude_fable_share',opts.get('claude_fable_share',100)),
            dual_scope=st.session_state.get('w_dual_scope',opts.get('dual_scope',state['dual_scope'])),
            dual_shares={g:st.session_state.get('w_dual_share_'+g,opts.get('dual_shares',{}).get(g,50)) for g in GROUPS},
            heat_a=st.session_state.get('w_heat_a',opts.get('heat_a',chosen[0])),
            heat_b=st.session_state.get('w_heat_b',opts.get('heat_b',chosen[min(1,len(chosen)-1)])),
            crossdetail=st.session_state.get('w_crossdetail',opts.get('crossdetail',0)))
        st.session_state['_cost_input']=copy.deepcopy(state)
        return state
    def cost_assumptions():
        return {"Ansatte":cfg['workforce'],"Aktive per måned":active_count(cfg),"Aktive profiler":str(cfg['counts']),"Brukermodell":"Overlappende oppgaver" if 'overlap' in cfg else "Eksklusive profiler (eldre scenario)","Analyse og utvikling – overlapp":cfg.get("overlap","Ikke aktuelt"),
            "Valuta og periode":"NOK per år, ekskl. mva.","Regnekurs NOK/USD":cfg['fx'],"Forbruksfaktorer":str(levels),
            "Kurvegrupper":", ".join(selected),"Maksimum x":xmax,"Priser per sete/mnd.":str(cfg['seats']),"Setevaluta":str(cfg['seat_currency']),
            "Tokenreferanser (mill. per aktiv/mnd., input/output)":str(cfg['tokens']),
            "Fakturerbare Credits (per aktiv/mnd. ved 1, 5, 10×)":str(cfg['credits']),
            "USD per million tokens":str(cfg['rates']),"USD per Credit":cfg['credit_usd'],"Tokenbasert tillegg":str(cfg['token_billing']),
            "Fast drift NOK/år":str(cfg['annual_overhead']),"Kvalitetsfilter":gate}
    cost_caveats=["Årlig merkostnad, ikke TCO; underliggende M365, mva., rabatter og ekstra infrastruktur er ikke automatisk medregnet.",
        "Kjøpte seter belastes også når de er ubrukte. Variable kostnader følger aktive brukere. Credits er netto fakturerbare antakelser; inkludert tokenforbruk håndteres med eksisterende avtalevalg. Ingen token–Credit-omregning.",
        "Marginalkostnad per bruker: årlig endring i fakturert forbruk for én aktiv bruker per enhet av oppgavens egen forbruksindeks (0–10). Uavhengig av brukerantall, overlapp, kurvevalg og nivåfaktorer; systemvisningen inkluderer plattformspesifikke forbruksfaktorer. Null betyr ikke ubegrenset gratis kapasitet."]
    if cost_view=='Systemtilpasset forbrukssammenligning':
        mult=show_adjusted_cost(st,cfg,active,levels,selected,xmax,gate,opts,cost_assumptions,seat_rows,qualification,cost_caveats)
        cost_snapshot(mult)
        full_export(st,report_mode)
        state={'config':cfg,'custom':custom,'custom_seats':custom_seats,'levels':levels,'selected':selected,'xmax':xmax,'chosen':list(qualification['Alternativ']),'quality':{'requirements':requirements,'evidence':evidence,'gate':gate,'benchmark':benchmark},'consumption_factors':mult,'cost_view':cost_view}
        st.download_button('Systemtilpasset scenario (.json)',json.dumps(state,ensure_ascii=False,indent=2),file_name='ki_systemtilpasset_scenario.json',mime='application/json')
        st.markdown('Prisgrunnlag: [OpenAI Enterprise rate card](https://help.openai.com/en/articles/20001415-chatgpt-rate-card-enterprise-token-based-pricing) · [Anthropic modellpriser](https://platform.claude.com/docs/en/about-claude/pricing). Standardpriser, ikke bekreftede avtalevilkår.')
        st.stop()
    parts=pd.DataFrame([{'Alternativ':s,**cost(cfg,a,levels)} for s,a in active.items()]); parts['Totalt']=parts[list(COLORS)].sum(axis=1)

    st.caption('Kostnadene vises som årlig merkostnad i NOK ekskl. mva., ikke fullstendig total eierkostnad (TCO).')
    st.subheader('Brukerprofiler og kostnadsbilde')
    st.write('Diagrammet viser fordelingen av unike aktive personer i prosent. De stablede stolpene viser årskostnaden ved valgt forbruk: fast tilgang (seter), fast plattformdrift og variabel kostnad for hver brukergruppe. Lengden av hele stolpen er totalen; fargene i dette diagrammet er kostnadskomponenter, ikke leverandørfarger.')
    col1,col2=st.columns([1,2])
    with col1:
        groups=cohort_counts(cfg) if 'overlap' in cfg else cfg['counts']
        group_df=pd.DataFrame({'Profil':list(groups),'Antall':list(groups.values())})
        fig=px.pie(group_df,names='Profil',values='Antall',hole=.55,color='Profil',color_discrete_map={**COLORS,'Kun tekst':COLORS['Tekst'],'Tekst + analyse':COLORS['Analyse'],'Tekst + utvikling':COLORS['Utvikling'],'Alle tre':'#7359A4'})
        fig.update_traces(textinfo='percent+label'); fig.update_layout(showlegend=False,margin=dict(l=5,r=5,t=10,b=10),height=300)
        report_chart(st, "Fordeling av aktive brukerprofiler", fig,use_container_width=True)
    with col2:
        fig=go.Figure()
        for k,c in COLORS.items(): fig.add_bar(y=parts['Alternativ'],x=parts[k],name=k,orientation='h',marker_color=c,hovertemplate='%{x:,.0f} kr/år<extra>%{fullData.name}</extra>')
        fig.update_layout(barmode='stack',xaxis_title='Årlig merkostnad (NOK)',yaxis={'autorange':'reversed'},height=max(350,54*len(chosen)+100),legend=dict(orientation='h',y=1.12),margin=dict(l=5,r=10,t=30,b=20))
        report_chart(st, "Årlig merkostnad fordelt på kostnadskomponenter", fig,use_container_width=True)
    st.dataframe(parts.style.format({k:lambda x:fmt(x) for k in [*COLORS,'Totalt']}),hide_index=True,use_container_width=True)

    st.caption('Neste diagram varierer forbruket mens antall ansatte, priser og lisensfordeling holdes faste.')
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
        fig, overlap = strategy_curve_chart(curve_df.x,{s:curve_df[s].tolist() for s in chosen})
        point=[r for r in cross if r['Type']=='Lik kostnad']
        if point: fig.add_scatter(x=[r['x'] for r in point],y=[r['Kostnad (kr/år)'] for r in point],mode='markers',name='Krysningspunkter',marker=dict(color='#444444',size=7,symbol='diamond'),text=[r['Alternativ A']+' / '+r['Alternativ B'] for r in point],hovertemplate='%{text}<br>x=%{x:.4f}<br>%{y:,.0f} kr/år<extra></extra>')
        if xmax>=1: fig.add_vline(x=1,line_dash='dot',line_color='gray',annotation_text='Valgt scenario (x=1)')
        fig.update_layout(xaxis_title='x – dimensjonsløs multiplikator for valgte grupper',yaxis_title='Total årlig merkostnad (NOK)',height=490,legend=dict(orientation='h',y=-.23),margin=dict(l=5,r=5,t=15,b=100))
        report_chart(st, "Kostnadskurver og økonomiske krysningspunkter", fig,use_container_width=True)
        explain_curve_overlap(st,overlap)
        ref=sum(cfg['counts'][g]*levels[g]*sum(cfg['tokens'][g]) for g in selected)
        st.caption(f'x = 1 betyr valgt referanse for {", ".join(selected)}. For de valgte gruppene tilsvarer dette {fmt(ref)} mill. tokens/mnd. dersom alle bruker en tokenmodell. x = 0 slår av disse gruppenes variable forbruk, ikke setekostnadene. Øvrige grupper: konstant forbruk. Credits har egne antakelser.')
        if any(levels[g]*xmax>10 for g in selected): st.warning('Kurven går utover 10× for minst én gruppe. Credits er da lineært ekstrapolert, ikke målt.')
        st.write('En kurve viser årskostnaden ved hvert nivå av x. Den loddrette markøren ved 1 viser valgt scenario. Et krysningspunkt (diamant) betyr at to strategier har lik beregnet årskostnad ved akkurat dette nivået. Under eller over punktet kan en av dem være billigere; se kurvene. Sammenfallende intervall betyr samme kostnad i hele det angitte området. Kolonnen Til x er slutten av intervallet. Felles tokenreferanse er ikke faktisk Copilot-forbruk.')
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
        slopes=show_marginal_costs(st,cfg,active,levels,selected,ks)
        intercept=pd.DataFrame([{'Alternativ':s,'Fast tilgang':cost(cfg,a,factors_at(levels,selected,0))['Fast tilgang'],'Fast plattformdrift':cost(cfg,a,factors_at(levels,selected,0))['Fast plattformdrift'],'Konstant forbruk':sum(cost(cfg,a,factors_at(levels,selected,0))[g] for g in GROUPS),'K(0)':total(cfg,a,factors_at(levels,selected,0))} for s,a in active.items()])
        st.write('K(0) er kostnaden når forbruket til gruppene som varierer med x, settes til null. Setepris, fast drift og forbruk i grupper som ikke varierer, består. Derfor er skjæringen med y-aksen ikke nødvendigvis bare lisenskostnaden.')
        st.markdown('**Skjæring med y-aksen – K(0)**')
        st.dataframe(intercept.style.format({k:lambda x:fmt(x) for k in intercept.columns[1:]}),hide_index=True,use_container_width=True)

    show_per_user_marginal_costs(st,cfg)
    st.caption('I en sensitivitetsanalyse endrer vi forutsetninger for å se om kostnadskonklusjonen holder. Dette er ikke en prognose eller sannsynlighetsfordeling.')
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
    report_chart(st, "Sensitivitet – analyse og utvikling", fig,use_container_width=True)
    st.caption(f'Fargene viser årlig kostnadsforskjell A − B: negative (blå) verdier betyr at {a} er billigere; positive (røde) verdier betyr at {b} er billigere. Svart grensekurve viser omtrent lik kostnad når forskjellen skifter fortegn. Diamanten markerer valgt scenario, dersom det ligger innenfor diagrammet. Aksene varierer grunnreferansene direkte, ikke de valgte faktorene i sidepanelet.')
    ca,cb=total(cfg,active[a],levels),total(cfg,active[b],levels)
    st.markdown(f'**Valgt scenario:** Analyse {fmt_factor(levels["Analyse"])}×, utvikling {fmt_factor(levels["Utvikling"])}×.')
    ma,mb,md=st.columns(3)
    ma.metric('A – kr/år',fmt(ca)); mb.metric('B – kr/år',fmt(cb)); md.metric('A − B – kr/år',fmt(ca-cb))

    with st.expander('4. Detaljert lisensfordeling og forbruk'):
        detail=pd.DataFrame([{'Alternativ':s,**r} for s,a in active.items() for r in usage(cfg,a,levels)])
        st.dataframe(detail,hide_index=True,use_container_width=True)
        st.write('Tabellen viser brukere per oppgavetype og samlet månedlig forbruk. Ved overlapp kan samme person inngå i flere rader; unike personer og kjøpte seter vises i lisensfordelingen ovenfor.')
        st.caption('Tokens oppgis for tokenplattformene, Credits for Microsoft. Tomme celler betyr ikke relevant måleenhet. Tokenmengdene er scenarioestimater, også når tokenbasert tillegg er slått av.')

    show_dual_cost(st,cfg, levels, selected, xmax, gate)

    with st.expander('Samlet vurdering og konklusjon',expanded=True):
        st.markdown('**1. Komplementære modeller.** Modellene har ulike styrker; rangeringen avhenger av benchmarkvektene. Copilot Premium kan gi tilgang til flere modellfamilier gjennom én plattform. Parallelle Enterprise-lisenser kan gi tilsvarende porteføljebredde, men faktisk tilgang, innsats og arbeidsflate må kontrolleres. Bruk modulen Modellporteføljer.')
        st.markdown('**2. Differensiert tilgang.** En felles grunnløsning kan suppleres med målrettede tilleggslisenser og forbruksbaserte spesialisttjenester. Også avanserte tekstbrukere kan trenge større modellkapasitet.')
        st.markdown('**3. Kostnadsstruktur.** Når kvalitets-, funksjons- og sikkerhetskrav er oppfylt, er faste kostnader, marginalkostnader og økonomiske krysningspunkter sentrale. En løsning med høyere fast kostnad kan bli billigere ved høyt forbruk dersom marginalkostnaden er lavere. Dette avhenger av avtaler og faktisk token-/Credit-forbruk, ikke av produktnavnet.')

    st.caption('JSON kan brukes til å gjenoppta kostnadsscenarioet ved import. CSV-filene er resultat-/datatabeller for videre analyse i f.eks. Excel; de er ikke scenariofiler.')
    st.subheader('Eksporter scenario')
    st.caption('Scenario-JSON inneholder også benchmarkverdiene og kildeopplysningene. Del bare data du har rett til å videreformidle. Ikke del filer med fortrolige opplysninger.')
    def csv(df): return df.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig')
    state={'config':cfg,'custom':custom,'custom_seats':custom_seats,'levels':levels,'selected':selected,'xmax':xmax,'chosen':list(qualification['Alternativ']),'quality':{'requirements':requirements,'evidence':evidence,'gate':gate,'benchmark':benchmark},'cost_view':cost_view,'consumption_factors':{p:{g:st.session_state.get('w_consumption_'+p+g,opts.get('consumption_factors',{}).get(p,{}).get(g,1.)) for g in GROUPS} for p in PLATFORMS}}
    cost_snapshot()
    full_export(st,report_mode)
    report_download(st,'Kostnadssimulering – rå',cost_assumptions(), [('Kjøpte seter og aktive',seat_rows),('Årlig merkostnad (NOK)',parts),('Krysningspunkter',crossing_df),('Kvalifisering',qualification),('Månedlig forbruk',detail)],cost_caveats)
    c=st.columns(4)
    with c[0]: st.download_button('Scenario (.json)',json.dumps(state,ensure_ascii=False,indent=2),file_name='ki_scenario.json',mime='application/json')
    with c[1]: st.download_button('Kostnader (.csv)',csv(parts),'kostnader.csv','text/csv')
    with c[2]: st.download_button('Krysningspunkter (.csv)',csv(crossing_df),'krysningspunkter.csv','text/csv')
    with c[3]: st.download_button('Kurvedata (.csv)',csv(curve_df),'kostnadskurver.csv','text/csv')
    st.download_button('Modell- og kravvurdering (.csv)',csv(qualification),'modellkrav.csv','text/csv')
    st.download_button('Marginalkostnader (.csv)',csv(slopes),'marginalkostnader.csv','text/csv')
    with st.expander('Kilder og metodiske avgrensninger'):
        st.markdown('''Illustrativt prisgrunnlag datert 29.–30.11.2026. Sjekk aktuelle priser og avtaler før beslutning.
    - [Microsoft – norske organisasjonspriser](https://www.microsoft.com/nb-no/copilot/pricing/enterprise) og [Copilot Credits](https://learn.microsoft.com/en-us/microsoft-365/copilot/usage-based-billing-copilot-credits-cost)
    - [Claude – abonnement](https://claude.com/pricing) og [modellpriser](https://platform.claude.com/docs/en/about-claude/pricing)
    - [OpenAI – Enterprise](https://openai.com/business/pricing/) og [tokenbasert prisoversikt](https://help.openai.com/en/articles/20001415-chatgpt-rate-card-enterprise-token-based-pricing)

    Modellen beregner årlig merkostnad, ikke samlet TCO. Eksisterende M365, mva., caching, rabatter, minimumsforpliktelser, trinnpriser og API-/infrastrukturkostnader er ikke automatisk medregnet. Ekstra fast plattformkostnad kan legges inn manuelt. Forbruksmodellen antar konstante brukerprofiler, priser og input/output-forhold. En ansatt tilordnes én hovedplattform. Oppgaver kan overlappe; brukere og seter telles unikt. Ingen kostnadskurve avgjør om funksjonalitet, sikkerhet eller kvalitet er tilstrekkelig.''')


if __name__ == '__main__':
    render_app(st)
