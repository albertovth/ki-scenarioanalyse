"""Exercise the existing app page without deploying a second application."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent

def test_licensing_page_preserves_defaults_and_expands():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception
    at.radio(key="app_page").set_value("Funksjonstilgang og arkitektur").run()
    assert not at.exception
    selector = at.multiselect(key="access_selected_licenses")
    assert list(selector.value) == ["ChatGPT Enterprise", "Claude Enterprise",
                                    "Copilot Basic", "Copilot Premium"]
    assert len(selector.options) == 12
    tables = [m.value for m in at.markdown if '<table style=' in m.value]
    assert len(tables) == 11
    assert all("Gemini Enterprise Standard" not in t for t in tables)
    selector.set_value(["ChatGPT Enterprise", "Gemini Enterprise Standard", "Cohere North"]).run()
    assert not at.exception
    tables = [m.value for m in at.markdown if '<table style=' in m.value]
    assert len(tables) == 11
    assert all("Gemini Enterprise Standard" in t and "Cohere North" in t for t in tables)
    assert all("Copilot Premium</th>" not in t for t in tables)
    assert any("Kilder:" in t and 'href="https://' in t for t in tables)
    at.multiselect(key="access_selected_licenses").set_value([]).run()
    assert not at.exception
    assert any("Velg minst én lisens." in w.value for w in at.warning)
