"""Compare original calculations with the current implementation on identical inputs.

The pinned baseline is the pre-expansion main commit, not a moving branch.
"""
import ast
import json
import subprocess
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).parent
BASE = "df05d528efe6ea3ff78b68bcf4c3a081c24605e9"

# Run in separate Python processes to prevent module and dataset cache contamination.
RUNNER = r"""
import ast, copy, json, sys
from pathlib import Path
import model, weighting, quality

payload = json.load(sys.stdin)
cfg = payload["config"]
suite = payload["suite"]
presets = payload["presets"]
benchmark = payload["benchmark"]
scenarios = payload["scenarios"]
models = payload["models"]
# Load the pure portfolio calculation without executing the Streamlit UI.
tree = ast.parse(Path("app.py").read_text(encoding="utf8"))
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name == "portfolio_metrics")
namespace = {"normalise": weighting.normalise}
exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
portfolio = namespace["portfolio_metrics"]
out = {"rankings": {}, "portfolios": {}, "costs": [], "crossings": [], "quality": []}
for name, weights in presets.items():
    out["rankings"][name] = weighting.ranking(suite, weights, models)
    out["portfolios"][name] = [
        portfolio(suite, weights, ms) for ms in
        [["GPT-6.2 Astra"], ["GPT-6.2 Astra", "Claude Fable 5.2"],
         ["GPT-6.2 Sol", "GPT-6.1 Terra"], models, []]
    ]
for counts, fx in [(cfg["counts"], cfg["fx"]),
                   ({"Tekst":100, "Analyse":20, "Utvikling":3}, 11.5),
                   ({"Tekst":0, "Analyse":0, "Utvikling":10}, 9.0)]:
    c = copy.deepcopy(cfg)
    c["counts"] = counts
    c["fx"] = fx
    a = model.allocations(c)
    # Existing allocation strategies, on the same original platforms.
    a = {name: {g: {p:a[name][g].get(p,0) for p in cfg["seats"]}
                for g in model.GROUPS} for name in scenarios}
    for factors in [{"Tekst":0., "Analyse":0., "Utvikling":0.},
                    {"Tekst":1., "Analyse":1., "Utvikling":1.},
                    {"Tekst":.25, "Analyse":2.5, "Utvikling":8.}]:
        out["costs"].append({name:model.cost(c, alloc, factors)
                             for name, alloc in a.items()})
    for selected in [list(model.GROUPS), ["Analyse","Utvikling"], ["Utvikling"]]:
        out["crossings"].append(model.crossings(
            c,a,{"Tekst":1.,"Analyse":2.,"Utvikling":.5},selected,12.))
    for name, alloc in a.items():
        out["quality"].append(quality.evaluate_scenario(
            alloc, {}, {"Tekst":0,"Analyse":1000,"Utvikling":1200}, benchmark))
print(json.dumps(out, sort_keys=True, allow_nan=False))
"""

def run_python(path, program, payload=None):
    p = subprocess.run([sys.executable, "-c", program], cwd=path,
                       input=json.dumps(payload), text=True,
                       capture_output=True, check=True)
    return json.loads(p.stdout)

def test_pre_expansion_calculations_against_pinned_commit(tmp_path):
    probe = subprocess.run(["git", "cat-file", "-e", BASE+"^{commit}"],
                           cwd=ROOT, capture_output=True)
    if probe.returncode != 0:
        # A shallow local checkout may not contain the baseline. CI fetches it.
        if __import__("os").environ.get("CI"):
            pytest.fail("Pinned baseline is missing from CI checkout")
        pytest.skip("Fetch the pinned baseline commit to run cross-version regression")
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    for name in ["model.py", "weighting.py", "quality.py", "app.py",
                 "benchmark_suite.json", "benchmark.json"]:
        content = subprocess.check_output(["git","show",BASE+":"+name], cwd=ROOT)
        (baseline/name).write_bytes(content)
    payload = run_python(baseline, """
import json, model, weighting, quality
print(json.dumps(dict(config=model.DEFAULT, suite=weighting.SUITE,
  presets=weighting.PRESETS, benchmark=quality.BENCHMARK,
  scenarios=list(model.allocations(model.DEFAULT)),
  models=sorted({m for b in weighting.SUITE['benchmarks'] for m in b['values']}))))
""")
    expected = run_python(baseline, RUNNER, payload)
    actual = run_python(ROOT, RUNNER, payload)
    assert actual == expected
