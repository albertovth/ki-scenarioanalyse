import copy,json,html
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from weighting import SUITE, PRESETS, ranking, normalise
from quality import BENCHMARK
ROOT=Path(__file__).parent

def show_benchmarks():
    st.title('Modellkapasitet – vektet sammenligning')
    st.caption('Forhåndsutfylt øyeblikksbilde, 29.11.2026. Ingen løpende datainnhenting, API-kall eller registrering. Modellmålinger er ikke målinger av abonnementene.')
    st.info('Velg en behovsprofil, eller tilpass vektene selv. En modell kan være sterk på én test og svakere på en annen. Vektet score er et brukerdefinert beslutningsmål, ikke en vitenskapelig generell intelligensindeks.')
    if 'multi_suite' not in st.session_state: st.session_state.multi_suite=copy.deepcopy(SUITE)
    suite=st.session_state.multi_suite; bs=suite['benchmarks']; models=sorted({m for b in bs for m in b['values']})
    preset=st.selectbox('Velg behovsprofil',list(PRESETS),key='multi_preset')
    # Seed draft values once per selected preset; changes in form do not rerun the app.
    if st.session_state.get('multi_last_preset')!=preset:
        st.session_state.multi_last_preset=preset
        st.session_state.multi_weights=copy.deepcopy(PRESETS[preset])
        for b in bs: st.session_state['multi_w_'+b['id']]=int(PRESETS[preset].get(b['id'],0))
    with st.form('multi_weight_form'):
        st.markdown('**Juster vektene** (0 = utelat testen; normaliseres til 100 %)')
        cols=st.columns(2)
        vals={}
        for i,b in enumerate(bs):
            with cols[i%2]: vals[b['id']]=st.slider(b['name'],0,100,step=1,key='multi_w_'+b['id'],help=b['dimension']+' – '+b['note'])
        submitted=st.form_submit_button('Bruk vekter',type='primary')
    if submitted:
        if sum(vals.values())>0: st.session_state.multi_weights=vals
        else: st.warning('Minst én vekt må være positiv. Forrige gyldige vekter beholdes.')
    weights=st.session_state.multi_weights; total=sum(weights.values())
    st.markdown('**Aktive vekter**')
    wf=pd.DataFrame([{'Benchmark':b['name'],'Vekt (%)':100*weights.get(b['id'],0)/total} for b in bs])
    st.plotly_chart(px.bar(wf[wf['Vekt (%)']>0],x='Vekt (%)',y='Benchmark',orientation='h',range_x=[0,100]),use_container_width=True)
    selected=st.multiselect('Modeller i visningen',models,default=models,key='multi_models')
    if not selected: st.warning('Velg minst én modell.'); return
    result=ranking(suite,weights,selected); frame=pd.DataFrame([{k:v for k,v in r.items() if k!='Bidrag'} for r in result]); full=frame[frame['Vektet score'].notna()]
    st.subheader('Vektet score og datadekning')
    if len(full):
        fig=go.Figure()
        for b in bs:
            if weights.get(b['id'],0)>0:
                fig.add_bar(y=full['Modell'],x=[next(r for r in result if r['Modell']==m)['Bidrag'][b['id']] for m in full['Modell']],name=b['name'],orientation='h')
        fig.update_layout(barmode='stack',xaxis=dict(title='Vektet score, 0–100',range=[0,100]),yaxis=dict(autorange='reversed'),height=max(350,55*len(full)),legend=dict(orientation='h',y=-.25),margin=dict(b=110))
        st.plotly_chart(fig,use_container_width=True)
    else: st.warning('Ingen valgte modeller har full datadekning for disse vektene. Slå av tester med manglende data, eller velg andre modeller.')
    st.dataframe(frame.style.format({'Vektet score':'{:.2f}','Dekning (%)':'{:.1f}','Nedre grense':'{:.2f}','Øvre grense':'{:.2f}'},na_rep='—'),hide_index=True,use_container_width=True)
    st.caption('Bare modeller med 100 % vektet datadekning rangeres. Grenseintervallet for øvrige viser matematisk mulig score hvis ukjente normaliserte verdier ligger mellom 0 og 100; det er ikke et statistisk konfidensintervall. Ingen manglende målinger imputeres.')
    st.subheader('Benchmark for benchmark')
    raw=pd.DataFrame([{'Modell':m,**{b['name']:b['values'].get(m) for b in bs}} for m in selected])
    st.dataframe(raw,hide_index=True,use_container_width=True)
    normal=pd.DataFrame([{'Modell':m,**{b['name']:normalise(b['values'].get(m),b) for b in bs}} for m in selected]).set_index('Modell')
    st.plotly_chart(px.imshow(normal.astype(float),zmin=0,zmax=100,color_continuous_scale='Blues',aspect='auto',labels={'color':'Normalisert score'}),use_container_width=True)
    bid=st.selectbox('Velg enkeltbenchmark', [b['id'] for b in bs],format_func=lambda id:next(b['name'] for b in bs if b['id']==id))
    b=next(b for b in bs if b['id']==bid)
    sub=pd.DataFrame([{'Modell':m,'Resultat':b['values'][m]} for m in selected if m in b['values']])
    if not sub.empty: st.plotly_chart(px.bar(sub.sort_values('Resultat',ascending=True),x='Resultat',y='Modell',orientation='h',labels={'Resultat':b['unit']}),use_container_width=True)
    st.caption(b['note']+' | '+b['date']+' | '+b['license'])
    st.markdown(f"[Originalkilde]({b['source']}) · [Avlest utdrag]({b['via']})")
    st.subheader('Resonneringsinnsats – separat, konfigurasjonsspesifikk måling')
    effort=pd.DataFrame([{'Modell':m,'Innsats':e,'Indekspoeng':v} for m,row in BENCHMARK['models'].items() for e,v in row['scores'].items()])
    st.plotly_chart(px.bar(effort,x='Modell',y='Indekspoeng',color='Innsats',barmode='group',category_orders={'Innsats':BENCHMARK['efforts']}),use_container_width=True)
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
    st.download_button('Eksporter vektet resultat (CSV)',frame.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'vektet_benchmark.csv','text/csv')
    st.download_button('Eksporter benchmarkgrunnlag og vekter (JSON)',json.dumps({'suite':suite,'weights':weights},ensure_ascii=False,indent=2),'benchmark_scenario.json','application/json')

def show_platforms(st):
    st.title('Plattformsammenligning – modell- og funksjonstilgang')
    data=json.loads((ROOT/'platform_access.json').read_text(encoding='utf8'))
    st.caption('Opprinnelige fire lisenser: 29.11.2026. Nye lisenser: dokumentgjennomgang og konsistenskontroll 01.12.2026, ikke bekreftede avtalerettigheter.')
    from access_expansion import expand_tables, select_columns
    audit = json.loads((ROOT/'platform_access_audit.json').read_text(encoding='utf8'))
    data, originals, additions = expand_tables(data, audit)
    selected = st.multiselect('Lisenser i sammenligningen', originals + additions, default=originals, key='access_selected_licenses')
    if not selected:
        st.warning('Velg minst én lisens.')
        return
    if any(e in selected for e in additions):
        st.caption('Nye kolonner: foreløpige produktvurderinger med kildehenvisninger. Gult betyr dokumentert konkret begrensning; ufullstendig dokumentasjon vises grått. Funksjonelle paralleller teller når raden gjelder en generell funksjon; native Microsoft-rettigheter og integrasjoner må skilles. Avtale, region og administratorinnstillinger må kontrolleres.')
    st.markdown('Grønt = tilgang (også ved forbruksbetaling); gult = konkret begrensning; oransje = separat rettighet; rødt = ikke tilgjengelig; grått = utilstrekkelig dokumentert. Produktorganisering og pris påvirker ikke tilgangsfargen.')
    query=st.text_input('Søk på funksjon eller produkt (valgfritt)',key='access_query').strip().lower()
    chosen=st.multiselect('Temaområder', [t['title'] for t in data['tables']],default=[t['title'] for t in data['tables']],key='access_areas')
    report_sections=[]
    for t in data['tables']:
        if t['title'] not in chosen: continue
        rows=select_columns(t, selected); found=[r for r in rows[1:] if not query or any(query in c['text'].lower() for c in r)]
        if not found: continue
        report_sections.append((t['title'],[rows[0],*found]))
        st.subheader(t['title'])
        # HTML values are escaped, colors restricted to fixed hex strings.
        def cell(c,tag):
            fill=c.get('fill'); fill=fill if fill in ('D8EAD6','FFF1BF','FAD9BB','F2CDCD','E5E5E5','E8E8E8','EFEFEF','FFFFFF') else 'FFFFFF'
            content = html.escape(c["text"])
            if c.get("sources"):
                links = ' · '.join(
                    f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{i}</a>'
                    for i, url in enumerate(c["sources"], 1) if url.startswith("https://")
                )
                content += '<br><small>' + html.escape(c["status"]) + ' · Kilder: ' + links + '</small>'
            return f'<{tag} style="background:#{fill};color:#111;border:1px solid #bbb;padding:8px;min-width:140px;vertical-align:top;white-space:pre-wrap">{content}</{tag}>'
        table='<div style="overflow-x:auto"><table style="border-collapse:collapse;width:100%;font-size:14px"><thead><tr>'+''.join(cell(c,'th') for c in rows[0])+'</tr></thead><tbody>'+''.join('<tr>'+''.join(cell(c,'td') for c in r)+'</tr>' for r in found)+'</tbody></table></div>'
        st.markdown(table,unsafe_allow_html=True)
    st.markdown('**Kilder for videre kontroll:** [Microsoft Copilot](https://learn.microsoft.com/en-us/microsoft-365/copilot/copilot-overview) · [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/) · [OpenAI Enterprise](https://openai.com/business/pricing/) · [Claude Enterprise](https://claude.com/pricing)')

    from reports import report_download
    report_download(st,"Funksjonstilgang og arkitektur",
        {"Lisenser":", ".join(selected),"Temaområder":", ".join(chosen),"Søk":query or "Alle"},
        report_sections,["Grønt = tilgang; gult = dokumentert begrensning; oransje = separat rettighet; rødt = dokumentert utilgjengelig; grått = utilstrekkelig dokumentert.","Dokumentgjennomgang 29.11–01.12.2026. Avtale, region og administratorinnstillinger må kontrolleres."])
