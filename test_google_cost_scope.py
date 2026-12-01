"""The explanatory Gemini price note must not add unsupported cost strategies."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
from model import DEFAULT, PLATFORMS, allocations

ROOT = Path(__file__).parent

def test_google_price_note_and_existing_cost_views():
    assert len(PLATFORMS) == 4
    assert not any("Gemini" in p for p in DEFAULT["seats"])
    assert not any("Gemini" in name for name in allocations(DEFAULT))
    at = AppTest.from_file(str(ROOT/"app.py"), default_timeout=60).run()
    assert not at.exception
    at.radio(key="app_page").set_value("Kostnadssimulering").run()
    assert not at.exception
    assert any("Gemini Enterprise – prisgrunnlag, ikke kostnadskurve" in m.value
               for m in at.markdown)
    at.radio(key="w_cost_view").set_value("Systemtilpasset forbrukssammenligning").run()
    assert not at.exception
    assert any("Gemini Enterprise – prisgrunnlag, ikke kostnadskurve" in m.value
               for m in at.markdown)
