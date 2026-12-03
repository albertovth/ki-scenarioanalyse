import copy,json
from pathlib import Path
import pytest
from model import GROUPS,PLATFORMS,active_count,cohort_counts,allocations,purchased_seats,active_on_platform,cost
from scenario_io import default_scenario,validate,encode,parse_upload,apply,capture

def example_overlap():
    d=default_scenario("overlap-test")
    c=d["inputs"]["cost"]; cfg=c["config"]
    cfg.update(workforce=400,counts={"Tekst":320,"Analyse":100,"Utvikling":100},overlap=50,tokens={"Tekst":[.2,.05],"Analyse":[.8,.2],"Utvikling":[3.,.75]})
    a=allocations(cfg)["Basic + Premium – spesialister"]
    c["custom"]={k:v for k,v in a.items() if k!="_purchased_seats"}
    c["custom_seats"]=purchased_seats(a)
    c["heat_a"],c["heat_b"]="Premium – alle","ChatGPT – alle"
    return validate(d)

def test_unique_seats_and_task_costs():
    cfg=example_overlap()["inputs"]["cost"]["config"]
    assert active_count(cfg)==320
    assert cohort_counts(cfg)=={"Kun tekst":170,"Tekst + analyse":50,"Tekst + utvikling":50,"Alle tre":50}
    for a in allocations(cfg).values():
        assert sum(active_on_platform(a,p) for p in PLATFORMS)==320
        assert sum(purchased_seats(a).values())==400
        assert [sum(a[g].values()) for g in GROUPS]==[320,100,100]
    a=allocations(cfg)["Basic + Premium – spesialister"]
    assert purchased_seats(a)["Copilot Premium"]==150
    assert a["Tekst"]["Copilot Premium"]==150
    b=allocations(cfg)["ChatGPT – alle"]
    k=cost(cfg,b,dict.fromkeys(GROUPS,1))
    assert k["Fast tilgang"]==400*200*12
    for g in GROUPS:
        assert k[g]==pytest.approx(12*cfg["counts"][g]*cfg["fx"]*sum(v*r for v,r in zip(cfg["tokens"][g],cfg["rates"]["ChatGPT Enterprise"][g])))
    assert sum(cfg["counts"][g]*sum(cfg["tokens"][g]) for g in GROUPS)==555

def test_overlap_roundtrip_and_constraints():
    d=example_overlap(); state={}
    apply(state,parse_upload(encode(d))[1])
    assert capture(state)==d
    for value in (-1,101):
        broken=copy.deepcopy(d); broken["inputs"]["cost"]["config"]["overlap"]=value
        with pytest.raises(ValueError): validate(broken)
    broken=copy.deepcopy(d); broken["inputs"]["cost"]["custom"]["_overlap"]["Copilot Premium"]=0
    with pytest.raises(ValueError): validate(broken)

def test_app_overlapping_counts_and_pdf():
    from streamlit.testing.v1 import AppTest
    from pypdf import PdfReader
    from io import BytesIO
    d=example_overlap(); d["inputs"]["page"]="Kostnadssimulering"
    at=AppTest.from_file(str(Path(__file__).with_name("app.py")),default_timeout=240)
    at.session_state["_pending_import"]=("full",d)
    at.run()
    assert not at.exception, str(at.exception)
    assert not at.error, str(at.error)
    assert json.loads(at.session_state["_last_scenario_json"])["inputs"]["cost"]["config"]["counts"]==d["inputs"]["cost"]["config"]["counts"]
    at.number_input(key="w_countAnalyse").set_value(120).run()
    assert not at.exception, str(at.exception)
    assert not at.error, str(at.error)
    cfg=json.loads(at.session_state["_last_scenario_json"])["inputs"]["cost"]["config"]
    assert cfg["counts"]=={"Tekst":320,"Analyse":120,"Utvikling":100}
    at.button(key="prepare_combined").click().run()
    assert not at.exception, str(at.exception)
    assert not at.error, str(at.error)
    pdf=PdfReader(BytesIO(at.session_state["_combined_pdf"]))
    assert "Månedlig aktive: 320" in pdf.pages[0].extract_text()
    at.radio(key="w_cost_view").set_value("Systemtilpasset forbrukssammenligning").run()
    assert not at.exception, str(at.exception)
    assert not at.error, str(at.error)


def test_import_b_replaces_population_widgets_in_existing_session():
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(Path(__file__).with_name("app.py")),default_timeout=240)
    at.session_state["app_page"]="Kostnadssimulering"
    at.run()
    assert not at.exception, str(at.exception)
    assert at.number_input(key="w_countAnalyse").value==100
    assert at.number_input(key="w_countUtvikling").value==100
    assert at.number_input(key="w_overlap").value==0
    d=example_overlap()
    d["inputs"]["page"]="Kostnadssimulering"
    c=d["inputs"]["cost"]; cfg=c["config"]
    cfg.update(counts={"Tekst":320,"Analyse":50,"Utvikling":50},overlap=50)
    a=allocations(cfg)["Basic + Premium – spesialister"]
    c["custom"]={k:v for k,v in a.items() if k!="_purchased_seats"}
    c["custom_seats"]=purchased_seats(a)
    d=validate(d)
    state={"w_countAnalyse":100,"w_countUtvikling":100,"w_overlap":0}
    apply(state,d)
    assert state["w_countAnalyse"]==50
    assert state["w_countUtvikling"]==50
    assert state["w_overlap"]==50
    at.session_state["_pending_import"]=parse_upload(encode(d))
    at.run()
    for _ in range(2):
        assert not at.exception, str(at.exception)
        assert not at.error, str(at.error)
        assert at.radio(key="w_usage_mode").value=="Overlappende oppgaver"
        assert at.number_input(key="w_workforce").value==400
        assert {g:at.number_input(key="w_count"+g).value for g in GROUPS}==cfg["counts"]
        assert at.number_input(key="w_overlap").value==50
        saved=json.loads(at.session_state["_last_scenario_json"])["inputs"]["cost"]["config"]
        assert saved["counts"]==cfg["counts"]
        assert saved["overlap"]==50
        at.run()
    at.number_input(key="w_countAnalyse").set_value(60).run()
    assert not at.exception, str(at.exception)
    assert not at.error, str(at.error)
    assert at.number_input(key="w_countAnalyse").value==60
    assert at.number_input(key="w_overlap").value==50


def test_import_a_b_c_replaces_custom_allocations_in_same_session():
    from streamlit.testing.v1 import AppTest
    from model import allocation_cohorts
    at=AppTest.from_file(str(Path(__file__).with_name("app.py")),default_timeout=240)
    for name,analyse,development,overlap in (
        ("A",40,0,0),("B",150,150,150),("C",320,320,320),("B",150,150,150)
    ):
        d=example_overlap()
        d["scenario_id"]="Scenario "+name
        d["inputs"]["page"]="Kostnadssimulering"
        c=d["inputs"]["cost"]; cfg=c["config"]
        cfg.update(counts={"Tekst":320,"Analyse":analyse,"Utvikling":development},overlap=overlap)
        a=allocations(cfg)["Basic + Premium – spesialister"]
        c["custom"]={k:v for k,v in a.items() if k!="_purchased_seats"}
        c["custom_seats"]=purchased_seats(a)
        d=validate(d)
        # Simulate import into an existing widget state, not just a fresh session.
        state={}
        apply(state,d)
        for g,row in allocation_cohorts(c["custom"]).items():
            for p in PLATFORMS[1:]:
                assert state["w_custom"+g+p]==row[p]
        for p in PLATFORMS[1:]:
            assert state["w_purchased_"+p]==c["custom_seats"][p]
        at.session_state["_pending_import"]=parse_upload(encode(d))
        for _ in range(2):
            at.run()
            assert not at.exception, str(at.exception)
            assert not at.error, str(at.error)
            assert not any("Scenario kan ikke eksporteres" in w.value for w in at.warning)
            saved=json.loads(at.session_state["_last_scenario_json"])
            assert saved["scenario_id"]==d["scenario_id"]
            assert saved["inputs"]["cost"]["config"]==cfg
            assert saved["inputs"]["cost"]["custom"]==c["custom"]
            assert saved["inputs"]["cost"]["custom_seats"]==c["custom_seats"]
        if name=="B" and "C" not in at.session_state.get("_tested_scenarios",[]):
            at.button(key="prepare_combined").click().run()
            assert not at.exception, str(at.exception)
            assert not at.error, str(at.error)
            assert not any("Scenario kan ikke eksporteres" in w.value for w in at.warning)
            assert at.session_state["_combined_pdf"].startswith(b"%PDF")
        at.session_state["_tested_scenarios"]=at.session_state.get("_tested_scenarios",[])+[name]
