"""Staging evidence is not silently promoted into model rankings."""
import json
from pathlib import Path
from weighting import SUITE, PRESETS, ranking, normalise

ROOT = Path(__file__).parent

def test_staged_observations_have_unique_provenance_and_valid_scale():
    data = json.loads((ROOT / "benchmark_expansion_evidence.json").read_text(encoding="utf8"))
    benchmarks = {b["id"]: b for b in SUITE["benchmarks"]}
    seen = set()
    for row in data["observations"]:
        key = (row["model"], row["benchmark"])
        assert key not in seen
        seen.add(key)
        assert row["source"].startswith("https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset")
        assert row["license"] == "CC BY 4.0"
        assert row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        assert row["source_model"]
        assert row["validation"] in {"verified_original_dataset", "pending_repeat_verification"}
        assert normalise(row["raw_value"], benchmarks[row["benchmark"]]) is not None
        if row["validation"] == "verified_original_dataset":
            assert row["publish_date"]

def test_staging_does_not_change_existing_rankings():
    data = json.loads((ROOT / "benchmark_expansion_evidence.json").read_text(encoding="utf8"))
    candidates = {r["model"] for r in data["observations"]}
    current = {m for b in SUITE["benchmarks"] for m in b["values"]}
    assert current.intersection(candidates) == {'Gemini 4 Neon', 'Gemini 4 Carbon', 'Grok 4.7'}
    assert "GPT-6.2 Astra" in current
    balanced = ranking(SUITE, PRESETS["Balansert"])
    assert len(balanced) == 13
    assert sum(r["Vektet score"] is not None for r in balanced) == 10
