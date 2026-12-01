"""Exercise Gemini admission in the existing Streamlit modules."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
from weighting import SUITE, PRESETS, ranking

ROOT = Path(__file__).parent
NEW = ["Gemini 4 Neon", "Gemini 4 Carbon"]

def test_admitted_profiles_and_provenance():
    original = SUITE["original_models"]
    assert len(original) == 10
    rows = ranking(SUITE, PRESETS["Balansert"], NEW)
    assert len(rows) == 2
    assert all(r["Vektet score"] is not None and abs(r["Dekning (%)"]-100)<1e-7 for r in rows)
    evidence = {(r["model"],r["benchmark"]):r for r in SUITE["expansion_observations"]}
    for b in SUITE["benchmarks"]:
        for m in NEW:
            if m not in b["values"]:
                assert (m,b["id"]) not in evidence
                continue
            r = evidence[m,b["id"]]
            assert r["raw_value"] == b["values"][m]
            assert r["attribution"] and r["source"].startswith("https://")
            assert r["license"] and r["effort"]

def test_gemini_benchmark_and_portfolio_interaction():
    at = AppTest.from_file(str(ROOT/"app.py"), default_timeout=60).run()
    assert not at.exception
    selector = at.multiselect(key="multi_models")
    assert sorted(selector.value) == sorted(SUITE["original_models"])
    assert set(NEW).issubset(selector.options)
    selector.set_value(["GPT-6.2 Astra"]+NEW).run()
    assert not at.exception
    assert any(set(NEW).issubset(set(d.value["Modell"])) for d in at.dataframe
               if hasattr(d.value,"columns") and "Modell" in d.value.columns)
    at.radio(key="app_page").set_value("Modellporteføljer").run()
    assert not at.exception
    toggle = at.checkbox(key="portfolio_add_gemini")
    assert not toggle.value
    toggle.set_value(True).run()
    assert not at.exception
    selector = at.multiselect(key="portfolio_choice_Gemini Enterprise (Standard / Plus)")
    assert set(NEW).issubset(selector.value)
    assert any("Gemini Enterprise (Standard / Plus)" in list(d.value["Alternativ"])
               for d in at.dataframe if hasattr(d.value,"columns") and "Alternativ" in d.value.columns)
