"""Full scenario and PDF integration; run against the actual Streamlit script."""
import copy, io, json, os
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from pypdf import PdfReader
from model import GROUPS, PLATFORMS, cost, total, with_purchased, purchased_seats, allocations
from scenario_io import (default_scenario, validate, encode, parse_upload, apply, apply_cost,
                         capture, effective_weights, HARNESS_GROUPS, PAGES, COST_MODES)
from weighting import ranking, SUITE
from reports import make_pdf

ROOT=Path(__file__).parent

def example():
    d=default_scenario("rundtur-test")
    i=d["inputs"]; b=i["benchmark"]; c=i["cost"]
    b["preset"]="Analyse"
    b["base_weights"].update(agent=17,chat=11,text=5,arc2=33,gpqa=19,math=4,aime=8,webdev=13,fact=2)
    b["harness_factors"]=dict(zip(HARNESS_GROUPS,[.7,1.2,1.5,1.8]))
    b["models"]=["GPT-6.2 Astra","Gemini 4 Neon","Grok 4.7"]
    i["portfolio"]["include_gemini"]=True
    i["portfolio"]["show_bounds"]=True
    i["portfolio"]["choices"]["Copilot Premium"]=["GPT-6.2 Astra","Claude Fable 5.2"]
    i["portfolio"]["detail"]="Gemini Enterprise (Standard / Plus)"
    i["access"].update(licenses=["Copilot Premium","Gemini Enterprise Standard"],areas=[i["access"]["areas"][0]],query="modell")
    c["config"].update(workforce=400,counts=dict(zip(GROUPS,[88,10,2])),fx=11.25)
    c["custom"]={g:{p:0 for p in PLATFORMS} for g in GROUPS}
    c["custom"]["Tekst"]["Copilot Basic"]=88
    c["custom"]["Analyse"].update({"Copilot Premium":6,"Copilot Basic":4})
    c["custom"]["Utvikling"]["Copilot Premium"]=2
    c["custom_seats"]={p:0 for p in PLATFORMS}
    c["custom_seats"].update({"Copilot Basic":392,"Copilot Premium":8})
    c["levels"]=dict(zip(GROUPS,[.75,2.,3.5]))
    c["selected"]=["Tekst","Utvikling"]; c["xmax"]=12.
    c["chosen"]=["Premium – alle","Egen kombinasjon"]
    c["heat_a"],c["heat_b"]=c["chosen"]
    c["consumption_factors"]["Copilot Premium"]["Analyse"]=1.7
    c["dual_shares"]["Analyse"]=35
    c["quality"]["requirements"]["Analyse"]=1100
    return validate(d)


def test_per_user_marginal_cost_independent_of_workforce_and_counts():
    from app import per_user_marginal_series, consumption_adjusted_config
    cfg=default_scenario()["inputs"]["cost"]["config"]
    cfg["fx"]=10.
    cfg["tokens"]["Analyse"]=[.8,.2]
    cfg["tokens"]["Utvikling"]=[3.,.75]
    for p in ("Claude Enterprise","ChatGPT Enterprise"):
        cfg["token_billing"][p]=True
        cfg["rates"][p]["Analyse"]=[2.,10.]
        cfg["rates"][p]["Utvikling"]=[8.,40.]
    cfg["credit_usd"]=.01
    cfg["credits"]["Copilot Premium"]["Analyse"]=[500.,2000.,5000.]
    xx,analysis=per_user_marginal_series(cfg,"Analyse")
    assert xx==[0.,1.,None,1.,5.,None,5.,10.,None]
    for p in ("Claude Enterprise","ChatGPT Enterprise"):
        assert analysis[p][::3]==pytest.approx([432.,432.,432.])
    assert analysis["Copilot Premium"][::3]==pytest.approx([600.,450.,720.])
    assert per_user_marginal_series(cfg,"Utvikling")[1]["Claude Enterprise"][::3]==pytest.approx([6480.]*3)
    changed=copy.deepcopy(cfg)
    changed.update(workforce=400,counts={"Tekst":320,"Analyse":0,"Utvikling":0},overlap=0)
    changed["seats"]={p:10000. for p in PLATFORMS}
    changed["annual_overhead"]={p:100000. for p in PLATFORMS}
    for g in GROUPS:
        assert per_user_marginal_series(changed,g)==per_user_marginal_series(cfg,g)
    mult={p:dict.fromkeys(GROUPS,1.) for p in PLATFORMS}
    mult["Copilot Premium"]["Analyse"]=2.
    mult["Claude Enterprise"]["Analyse"]=.5
    adjusted=consumption_adjusted_config(cfg,mult)
    aa=per_user_marginal_series(adjusted,"Analyse")[1]
    assert aa["Copilot Premium"][::3]==pytest.approx([1200.,900.,1440.])
    assert aa["Claude Enterprise"][::3]==pytest.approx([216.]*3)
    assert aa["ChatGPT Enterprise"]==analysis["ChatGPT Enterprise"]
    changed["token_billing"]["Claude Enterprise"]=False
    assert per_user_marginal_series(changed,"Analyse")[1]["Claude Enterprise"][::3]==[0.,0.,0.]

def test_schema_roundtrip_atomic_and_legacy():
    d=example(); state={}
    apply(state,parse_upload(encode(d))[1])
    assert capture(state)==d
    assert list(state["multi_harness_factors"].values())==[.7,1.2,1.5,1.8]
    before=copy.deepcopy(state)
    broken=copy.deepcopy(d); broken["inputs"]["cost"]["custom_seats"]["Copilot Premium"]=999
    with pytest.raises(ValueError): apply(state,broken)
    assert state==before
    with pytest.raises(ValueError): parse_upload('{"schema_version":1,')
    old=copy.deepcopy(d["inputs"]["cost"])
    old["config"].pop("workforce"); old.pop("custom_seats")
    for k in ("claude_dev_price_mode","claude_fable_share","dual_scope","dual_shares","heat_a","heat_b","crossdetail"):
        old.pop(k)
    kind,c=parse_upload(json.dumps(old)); assert kind=="legacy"
    apply_cost(state,c)
    assert capture(state)["inputs"]["benchmark"]==d["inputs"]["benchmark"]
    assert capture(state)["inputs"]["portfolio"]==d["inputs"]["portfolio"]
    assert c["config"]["workforce"]==100

def test_seats_independent_of_profile_and_activity():
    d=example()["inputs"]["cost"]; cfg=d["config"]; levels=dict.fromkeys(GROUPS,1.)
    a=with_purchased(d["custom"],d["custom_seats"],400)
    b=allocations(cfg)["Premium – alle"]
    assert purchased_seats(a)["Copilot Premium"]==8
    assert purchased_seats(a)["Copilot Basic"]==392
    assert purchased_seats(b)["Copilot Premium"]==400
    assert [sum(a[g].values()) for g in GROUPS]==[88,10,2]
    assert [sum(b[g].values()) for g in GROUPS]==[88,10,2]
    assert cost(cfg,a,levels)["Fast tilgang"]==8*305*12
    assert cost(cfg,b,levels)["Fast tilgang"]==400*305*12
    high=copy.deepcopy(cfg); high["counts"]=dict(zip(GROUPS,[264,30,6]))
    more=allocations(high)["Premium – alle"]
    assert cost(high,more,levels)["Fast tilgang"]==cost(cfg,b,levels)["Fast tilgang"]
    for g in GROUPS: assert cost(high,more,levels)[g]==3*cost(cfg,b,levels)[g]

def pdf_text(at):
    at.button(key="prepare_module").click().run()
    assert not at.exception, str(at.exception)
    assert not any("Kunne ikke generere modulrapport" in e.value for e in at.error), str(at.error)
    data=at.session_state["_last_pdf"]
    reader=PdfReader(io.BytesIO(data))
    assert reader.pages
    if at.radio(key="app_page").value != PAGES[2]:
        assert any(len(p.images)>0 for p in reader.pages), "Mangler diagram i modulrapport"
    return "\n".join(p.extract_text() for p in reader.pages)

def run_page(at,page):
    at.radio(key="app_page").set_value(page).run()
    assert not at.exception, str(at.exception)
    return at

def test_app_import_export_and_pdf_results(tmp_path):
    d=example()
    at=AppTest.from_file(str(ROOT/"app.py"),default_timeout=240)
    at.session_state["_pending_import"]=("full",d)
    at.run(); assert not at.exception, str(at.exception)
    export=json.loads(at.session_state["_last_scenario_json"])
    assert export==d
    assert [at.slider(key="multi_w_harness_"+str(i)).value for i in range(4)]==[70,120,150,180]
    text=pdf_text(at); assert "rundtur-test" in text and "Vektet score" in text
    b=d["inputs"]["benchmark"]
    expected=ranking(SUITE,effective_weights(b["base_weights"],b["harness_factors"]),b["models"])
    for row in expected:
        if row["Vektet score"] is not None: assert f'{row["Vektet score"]:.2f}' in text
    # An independent fresh Streamlit session receives exactly the exported bytes.
    restored=AppTest.from_file(str(ROOT/"app.py"),default_timeout=120)
    restored.session_state["_pending_import"]=parse_upload(at.session_state["_last_scenario_json"])
    restored.run(); assert not restored.exception
    assert json.loads(restored.session_state["_last_scenario_json"])==export
    assert pdf_text(restored)==text
    out=os.environ.get("SCENARIO_EXAMPLE_DIR")
    if out:
        path=Path(out); path.mkdir(parents=True,exist_ok=True)
        (path/"benchmark.pdf").write_bytes(at.session_state["_last_pdf"])
    run_page(at,PAGES[1]); t=pdf_text(at)
    assert "Porteføljer og komplementaritet" in t and "Gemini Enterprise" in t
    for frame in [x.value for x in at.dataframe if hasattr(x.value,"columns") and "Portefølje – målt nedre grense" in x.value.columns]:
        for v in frame["Portefølje – målt nedre grense"].dropna(): assert f"{v:.2f}" in t
    if out: (path/"portefolje.pdf").write_bytes(at.session_state["_last_pdf"])
    run_page(at,PAGES[2]); t=pdf_text(at)
    assert "Gemini Enterprise Standard" in t and "Modelltilgang" in t
    if out: (path/"tilgang.pdf").write_bytes(at.session_state["_last_pdf"])
    run_page(at,PAGES[3]); t=pdf_text(at)
    assert "Kjøpte seter" in t and "392" in t and "400" in t
    for g in GROUPS: assert "Marginalkostnad per bruker – "+g in t
    c=d["inputs"]["cost"]; a=with_purchased(c["custom"],c["custom_seats"],400)
    assert f'{total(c["config"],a,c["levels"]):.2f}' in t
    if out: (path/"okonomi-ra.pdf").write_bytes(at.session_state["_last_pdf"])
    at.radio(key="w_cost_view").set_value(COST_MODES[1]).run()
    assert not at.exception, str(at.exception)
    t=pdf_text(at)
    assert "Systemtilpasset" in t
    for g in GROUPS: assert "Marginalkostnad per bruker – "+g in t
    for frame in [x.value for x in at.dataframe if hasattr(x.value,"columns") and "Systemtilpasset (NOK/år)" in x.value.columns]:
        for v in frame["Systemtilpasset (NOK/år)"]: assert f"{v:.2f}" in pdf_text(at)
    assert json.loads(at.session_state["_last_scenario_json"])["inputs"]["cost"]["consumption_factors"]["Copilot Premium"]["Analyse"]==1.7
    out=os.environ.get("SCENARIO_EXAMPLE_DIR")
    if out:
        path=Path(out); path.mkdir(parents=True,exist_ok=True)
        (path/"scenario.example.json").write_text(at.session_state["_last_scenario_json"],encoding="utf8")
        (path/"okonomi.pdf").write_bytes(at.session_state["_last_pdf"])

def test_pdf_wide_norwegian_table():
    row=[{"text":"Kriterium – æøå"}]+[{"text":"Lisens "+str(i),"fill":"D8EAD6"} for i in range(12)]
    data=make_pdf("test-ø","Funksjonstilgang",{"Enhet":"Tilgang"},[("Bred tabell",[row]+[row]*35)],["Forbehold"])
    reader=PdfReader(io.BytesIO(data))
    assert len(reader.pages)>4
    t="\n".join(p.extract_text() for p in reader.pages)
    assert "æøå" in t and "Lisens 11" in t
    out=os.environ.get("SCENARIO_EXAMPLE_DIR")
    if out: (Path(out)/"bred-tabell.pdf").write_bytes(data)


def test_checked_in_example_is_valid():
    assert validate(json.loads((ROOT/"scenario.example.json").read_text(encoding="utf8")))

def test_combined_report_unvisited_modules():
    d=example()
    at=AppTest.from_file(str(ROOT/"app.py"),default_timeout=240)
    at.session_state["_pending_import"]=("full",d)
    at.run()
    assert not at.exception, str(at.exception)
    before=json.loads(at.session_state["_last_scenario_json"])
    at.button(key="prepare_combined").click().run()
    assert not at.exception, str(at.exception)
    assert not any("Kunne ikke generere samlet rapport" in e.value for e in at.error), str(at.error)
    data=at.session_state["_combined_pdf"]
    reader=PdfReader(io.BytesIO(data))
    assert "Samlet scenariorapport" in reader.pages[0].extract_text()
    assert len(reader.outline)==5
    pages=[p.extract_text() for p in reader.pages]
    for title in ["Vektet score og datadekning","Porteføljer og komplementaritet","Modelltilgang og resonnering","Kostnadskurver og økonomiske krysningspunkter","Rå og systemtilpasset årskostnad"]:
        assert any(title in t for t in pages), title
    for g in GROUPS:
        assert sum(("Marginalkostnad per bruker – "+g) in t for t in pages)>=2
    assert sum(len(p.images) for p in reader.pages)>=16
    assert json.loads(at.session_state["_last_scenario_json"])==before
    assert at.radio(key="app_page").value==PAGES[0]
    out=os.environ.get("SCENARIO_EXAMPLE_DIR")
    if out: (Path(out)/"samlet.pdf").write_bytes(data)
    at.multiselect(key="multi_models").set_value(["GPT-6.2 Astra"]).run()
    assert "_combined_pdf" not in at.session_state

def test_table_heading_repeated_with_data():
    rows=[["Kriterium","Lisenskolonne"]]+[[f"Rad {i:03d}","Lang tekst "*12] for i in range(100)]
    reader=PdfReader(io.BytesIO(make_pdf("test","Modul",{},[("Sammenligningstabell",rows)],["Forbehold"])))
    count=0
    for p in reader.pages:
        t=p.extract_text()
        if "Sammenligningstabell" in t or "Lisenskolonne" in t:
            assert "Sammenligningstabell" in t and "Lisenskolonne" in t and "Rad " in t
            count+=1
    assert count>1
