"""Versioned scenario inputs. No results, network requests, or Streamlit dependency."""
import copy, hashlib, json, math, uuid
from pathlib import Path
from jsonschema import Draft202012Validator
from model import DEFAULT, GROUPS, PLATFORMS, allocations, purchased_seats, with_purchased, active_count, cohort_counts, allocation_cohorts
from quality import BENCHMARK, MODEL_OPTIONS
from weighting import SUITE, PRESETS, normalise

ROOT = Path(__file__).parent
APP_VERSION = "2.0.0"
DATA_VERSION = hashlib.sha256(b"".join((ROOT / f).read_bytes() for f in
    ("benchmark_suite.json","benchmark.json","platform_access.json","platform_access_audit.json","market_pricing_audit.json"))).hexdigest()
SCHEMA = json.loads((ROOT/"scenario.schema.json").read_text(encoding="utf8"))
VALIDATOR = Draft202012Validator(SCHEMA)
HARNESS_GROUPS = ["Modellnær","Verktøystøttet","Interaktiv / brukerpreferanse","Agentbasert"]
HARNESS_BY_ID = dict(zip(["arc2","gpqa","aime","fact","math","text","webdev","agent","chat"],
    [HARNESS_GROUPS[0]]*4+[HARNESS_GROUPS[1]]+[HARNESS_GROUPS[2]]*2+[HARNESS_GROUPS[3]]*2))
PAGES = ["Modellkapasitet og vekter","Modellporteføljer","Funksjonstilgang og arkitektur","Kostnadssimulering"]
LICENSES = ["ChatGPT Enterprise","Claude Enterprise","Copilot Basic","Copilot Premium","Gemini Enterprise Standard","Gemini Enterprise Plus","Mistral Enterprise","Grok Enterprise","AWS Quick Essentials","AWS Quick Professional","AWS Quick Enterprise","Cohere North"]
AREAS = ["Modelltilgang og resonnering","Grunnleggende KI og kunnskapsarbeid","Agenter og utvikling","Konnektorer, MCP og virksomhetsdata","Spesialverktøy og Copilot-porteføljen","Microsoft 365 – arbeidsflater","Copilot Studio og agentutvikling","Microsoft-arkitektur og integrasjon","Power Platform, Azure og separate produkter","Informasjonssikkerhet og styring","Prismodeller og avtaleforhold"]
PORTFOLIOS = {"Copilot Basic":[], "Copilot Premium":["GPT-6.2 Astra","GPT-6.2 Sol","Claude Sonnet 5.5","Claude Opus 5.5","Claude Fable 5.2"],
    "ChatGPT Enterprise":["GPT-6.2 Astra","GPT-6.2 Sol"], "Claude Enterprise":["Claude Sonnet 5.5","Claude Opus 5.5","Claude Fable 5.2"],
    "Gemini Enterprise (Standard / Plus)":["Gemini 4 Neon","Gemini 4 Carbon","Claude Sonnet 5.5","Claude Opus 5.5"]}
STRATEGIES = ["Basic – alle","Premium – alle","Claude – alle","ChatGPT – alle","Basic + Premium – spesialister","Basic + Claude – spesialister","Basic + ChatGPT – spesialister","Egen kombinasjon"]
COST_MODES = ["Rå token- og Credit-sammenligning","Systemtilpasset forbrukssammenligning"]

def effective_weights(base, factors):
    return {b["id"]:base[b["id"]]*factors[HARNESS_BY_ID[b["id"]]] for b in SUITE["benchmarks"]}

def default_cost():
    cfg = copy.deepcopy(DEFAULT)
    cfg["workforce"] = sum(cfg["counts"].values())
    cfg["rates"]["Claude Enterprise"]["Utvikling"] = [8.,40.]
    custom = {g:dict.fromkeys(PLATFORMS,0) for g in GROUPS}
    for g in GROUPS: custom[g][PLATFORMS[0] if g=="Tekst" else PLATFORMS[1]]=cfg["counts"][g]
    evidence = {}
    for g in GROUPS:
        evidence[g]={}
        for p in PLATFORMS:
            m,e="Uavklart / annen","Uavklart"
            if p=="Claude Enterprise": m,e=("Claude Fable 5.2","Max") if g=="Utvikling" else ("Claude Sonnet 5.5","High")
            elif p in ("Copilot Premium","ChatGPT Enterprise"): m,e=("GPT-6.2 Astra","Max") if g=="Utvikling" else ("GPT-6.2 Sol","Max")
            evidence[g][p]={"model":m,"effort":e,"access":"Uavklart","test":"Ikke vurdert"}
    b=copy.deepcopy(BENCHMARK)
    b.pop("efforts",None); b.pop("note",None)
    b["attribution"]+=" Brukeren kan ha endret verdiene i dette scenarioet."
    return dict(config=cfg,custom=custom,custom_seats=purchased_seats(custom),
        levels=dict.fromkeys(GROUPS,1.),selected=["Analyse","Utvikling"],xmax=10.,chosen=STRATEGIES.copy(),
        quality=dict(requirements=dict.fromkeys(GROUPS,0),evidence=evidence,gate=False,benchmark=b),
        cost_view=COST_MODES[0],consumption_factors={p:dict.fromkeys(GROUPS,1.) for p in PLATFORMS},
        claude_dev_price_mode="Opus / Fable (standardpris)",claude_fable_share=100,
        dual_scope="Alle ansatte",dual_shares=dict.fromkeys(GROUPS,50),heat_a=STRATEGIES[0],heat_b=STRATEGIES[1],crossdetail=0)

def default_scenario(scenario_id=None):
    return dict(schema_version=1,scenario_id=scenario_id or str(uuid.uuid4()),app_version=APP_VERSION,data_version=DATA_VERSION,
        inputs=dict(page=PAGES[0],benchmark=dict(preset="Balansert",base_weights={b["id"]:PRESETS["Balansert"].get(b["id"],0) for b in SUITE["benchmarks"]},
            harness_factors=dict.fromkeys(HARNESS_GROUPS,1.),models=sorted(SUITE["original_models"]),detail=SUITE["benchmarks"][0]["id"],
            values={b["id"]:copy.deepcopy(b["values"]) for b in SUITE["benchmarks"]},user_edits=""),
            portfolio=dict(include_gemini=False,choices=copy.deepcopy(PORTFOLIOS),show_bounds=False,detail="Copilot Premium"),
            access=dict(licenses=LICENSES[:4],areas=AREAS.copy(),query=""),cost=default_cost()))

def _finite(v):
    if isinstance(v,dict): return all(_finite(x) for x in v.values())
    if isinstance(v,list): return all(_finite(x) for x in v)
    return not isinstance(v,float) or math.isfinite(v)

def validate(doc):
    """Validate all fields and semantic invariants before any widget is written."""
    if not _finite(doc): raise ValueError("Tall må være endelige.")
    err=next(iter(VALIDATOR.iter_errors(doc)),None)
    if err: raise ValueError(" / ".join(map(str,err.absolute_path))+": "+err.message)
    if doc["app_version"]!=APP_VERSION: raise ValueError("Appversjonen avviker; migrer scenarioet eksplisitt.")
    if doc["data_version"]!=DATA_VERSION: raise ValueError("Dataversjonen avviker. Bruk samme datagrunnlag eller migrer scenarioet eksplisitt.")
    i=doc["inputs"]; b=i["benchmark"]; c=i["cost"]; cfg=c["config"]
    models=set()
    for test in SUITE["benchmarks"]:
        vals=b["values"][test["id"]]; models.update(vals)
        if any(not m.strip() or normalise(v,test) is None for m,v in vals.items()): raise ValueError("Ugyldig benchmarkverdi eller modellnavn: "+test["id"])
        if not b["user_edits"].strip() and vals!=test["values"]: raise ValueError("Endrede benchmarkdata krever kilde/dato i user_edits.")
    if not models: raise ValueError("Benchmarkgrunnlaget må ha minst én modell.")
    port=i["portfolio"]
    allowed=set(PORTFOLIOS)-({"Gemini Enterprise (Standard / Plus)"} if not port["include_gemini"] else set())
    if port["detail"] not in allowed|{"ChatGPT + Claude Enterprise"}: raise ValueError("Ugyldig porteføljevalg for detaljvisning.")
    if c["heat_a"] not in STRATEGIES or c["heat_b"] not in STRATEGIES: raise ValueError("Ukjent sensitivitetsalternativ.")
    if not set(b["models"])<=models or any(not set(ms)<=models for ms in i["portfolio"]["choices"].values()):
        raise ValueError("Modellvalg finnes ikke i benchmarkgrunnlaget.")
    if sum(effective_weights(b["base_weights"],b["harness_factors"]).values())<=0: raise ValueError("Minst én effektiv benchmarkvekt må være positiv.")
    if active_count(cfg)>cfg["workforce"] or cfg["workforce"]<=0: raise ValueError("Antall aktive kan ikke overstige ansatte; minst én ansatt kreves.")
    if any(sum(c["custom"][g].values())!=cfg["counts"][g] for g in GROUPS): raise ValueError("Egen aktiv fordeling må summere til antall aktive i hver profil.")
    if "overlap" in cfg:
        cohort_counts(cfg)
        if "_overlap" not in c["custom"] or sum(c["custom"]["_overlap"].values())!=cfg["overlap"]:
            raise ValueError("Egen lisensfordeling må inkludere korrekt overlapp.")
    elif "_overlap" in c["custom"]:
        raise ValueError("Overlappende lisensfordeling krever overlappende brukermodell.")
    with_purchased(c["custom"],c["custom_seats"],cfg["workforce"])
    if any(v!=sorted(v) for profiles in cfg["credits"].values() for v in profiles.values()): raise ValueError("Credits ved 1, 5 og 10 må være ikke-avtakende.")
    if c["claude_dev_price_mode"]=="Opus / Fable (standardpris)":
        s=c["claude_fable_share"]/100
        if any(abs(a-b)>1e-8 for a,b in zip(cfg["rates"]["Claude Enterprise"]["Utvikling"],[4+4*s,20+20*s])): raise ValueError("Claude-prismiks og tokenpriser stemmer ikke overens.")
    q=c["quality"]
    if set(q["benchmark"]["models"])!=set(BENCHMARK["models"]): raise ValueError("Kvalitetsbenchmark må ha de eksisterende modellradene.")
    if any(e["model"] not in MODEL_OPTIONS for row in q["evidence"].values() for e in row.values()): raise ValueError("Ukjent modell i kvalitetsmatrisen.")
    return copy.deepcopy(doc)

def legacy_cost(obj):
    """Migrate old cost exports only. Missing settings have documented defaults."""
    if not isinstance(obj,dict) or "config" not in obj: raise ValueError("Ukjent scenarioformat.")
    c=default_cost(); old=copy.deepcopy(obj)
    cfg=old["config"]
    if not isinstance(cfg,dict): raise ValueError("config må være et objekt.")
    cfg.setdefault("workforce",active_count(cfg))
    c.update({k:v for k,v in old.items() if k in c})
    c["config"]=cfg
    if "custom" not in old:
        if "overlap" in cfg:
            a=allocations(cfg)["Basic + Premium – spesialister"]
            c["custom"]={k:v for k,v in a.items() if k!="_purchased_seats"}
        else:
            c["custom"]={g:{p:cfg["counts"][g] if p==(PLATFORMS[0] if g=="Tekst" else PLATFORMS[1]) else 0 for p in PLATFORMS} for g in GROUPS}
    if "custom_seats" not in old:
        c["custom_seats"]=purchased_seats(c["custom"])
        c["custom_seats"][PLATFORMS[0]]+=cfg["workforce"]-active_count(cfg)
    q=default_cost()["quality"]
    q.update(old.get("quality",{}))
    q["requirements"]={g:q["requirements"].get(g,0) for g in GROUPS}
    ev=default_cost()["quality"]["evidence"]
    for g in GROUPS:
        for p in PLATFORMS: ev[g][p].update(q.get("evidence",{}).get(g,{}).get(p,{}))
    q["evidence"]=ev
    # Older benchmark exports may have absent models or additional metadata.
    b=q.get("benchmark") or copy.deepcopy(BENCHMARK)
    b={k:v for k,v in b.items() if k in SCHEMA["properties"]["inputs"]["properties"]["cost"]["properties"]["quality"]["properties"]["benchmark"]["properties"]}
    b["models"]={m:{"scores":b.get("models",{}).get(m,{}).get("scores",{})} for m in BENCHMARK["models"]}
    q["benchmark"]=b
    c["quality"]=q
    rate=cfg["rates"]["Claude Enterprise"]["Utvikling"]; share=round((rate[0]-4)*25)
    if "claude_dev_price_mode" not in old:
        standard=0<=share<=100 and abs(rate[0]-(4+4*share/100))<1e-8 and abs(rate[1]-(20+20*share/100))<1e-8
        c["claude_dev_price_mode"]="Opus / Fable (standardpris)" if standard else "Egne avtalte priser"
        c["claude_fable_share"]=share if standard else 100
    doc=default_scenario(); doc["inputs"]["cost"]=c
    return validate(doc)["inputs"]["cost"]

def parse_upload(raw):
    obj=json.loads(raw,parse_constant=lambda v: (_ for _ in ()).throw(ValueError("Ugyldig tall: "+v)))
    if isinstance(obj,dict) and "schema_version" in obj: return "full",validate(obj)
    return "legacy",legacy_cost(obj)

def capture(state):
    """Export committed inputs; cost snapshot is stored after UI input collection."""
    d=default_scenario(state.get("scenario_id"))
    i=d["inputs"]; i["page"]=state.get("app_page",PAGES[0])
    b=i["benchmark"]; suite=state.get("multi_suite",SUITE)
    b["preset"]=state.get("multi_preset",b["preset"])
    b["base_weights"]={x["id"]:state.get("multi_base_weights",PRESETS[b["preset"]]).get(x["id"],0) for x in SUITE["benchmarks"]}
    b["harness_factors"]=copy.deepcopy(state.get("multi_harness_factors",b["harness_factors"]))
    b["values"]={x["id"]:copy.deepcopy(x["values"]) for x in suite["benchmarks"]}
    b["user_edits"]=suite.get("user_edits","")
    models={m for vals in b["values"].values() for m in vals}
    b["models"]=[m for m in state.get("multi_models",sorted(models) if b["user_edits"] else b["models"]) if m in models]
    b["detail"]=state.get("multi_benchmark",b["detail"])
    p=i["portfolio"]; p["include_gemini"]=state.get("portfolio_add_gemini",False); p["show_bounds"]=state.get("portfolio_show_bounds",False)
    p["detail"]=state.get("portfolio_detail",p["detail"])
    if not p["include_gemini"] and p["detail"]=="Gemini Enterprise (Standard / Plus)": p["detail"]="Copilot Premium"
    p["choices"]={k:[m for m in state.get("portfolio_choice_"+k,v) if m in models] for k,v in PORTFOLIOS.items()}
    a=i["access"]; a["licenses"]=list(state.get("access_selected_licenses",a["licenses"])); a["areas"]=list(state.get("access_areas",a["areas"])); a["query"]=state.get("access_query","")
    i["cost"]=copy.deepcopy(state.get("_cost_input",i["cost"]))
    return validate(d)

def apply_cost(state,c):
    # Caller supplies a fully validated cost block; no widget has been instantiated yet.
    for k in list(state):
        if k.startswith("w_") or k in ("preset","import_options","_cost_input","_heat_key","_heat_z"): del state[k]
    state["preset"]=copy.deepcopy(c["config"]); state["import_options"]=copy.deepcopy(c); state["_cost_input"]=copy.deepcopy(c)
    # Explicitly write population widgets before registration. Deleting a key
    # and supplying a default alone can leave a previously mounted browser
    # widget showing its old value even though the server uses the import.
    cfg=c["config"]
    state["w_workforce"]=cfg["workforce"]
    state["w_usage_mode"]="Overlappende oppgaver" if "overlap" in cfg else "Eksklusive profiler (eldre scenario)"
    for g in GROUPS:
        state["w_count"+g]=cfg["counts"][g]
    if "overlap" in cfg:
        state["w_overlap"]=cfg["overlap"]
    # Seed custom allocation widgets as well as population widgets. Existing
    # browser widgets may otherwise retain values from the previous scenario.
    custom_rows=allocation_cohorts(c["custom"]) if "overlap" in cfg else c["custom"]
    for g,row in custom_rows.items():
        for p in PLATFORMS[1:]:
            state["w_custom"+g+p]=row[p]
    for p in PLATFORMS[1:]:
        state["w_purchased_"+p]=c["custom_seats"][p]
    state["w_claude_dev_price_mode"]=c["claude_dev_price_mode"]; state["w_claude_fable_share"]=c["claude_fable_share"]
    state["w_dual_scope"]=c["dual_scope"]
    for g,v in c["dual_shares"].items(): state["w_dual_share_"+g]=v
    for k in ("heat_a","heat_b","crossdetail"):
        if k=="crossdetail" or c[k] in c["chosen"]: state["w_"+k]=c[k]

def apply(state,doc):
    d=validate(doc); i=d["inputs"]; b=i["benchmark"]; p=i["portfolio"]; a=i["access"]
    suite=copy.deepcopy(SUITE)
    for x in suite["benchmarks"]: x["values"]=b["values"][x["id"]]
    if b["user_edits"]: suite["user_edits"]=b["user_edits"]
    # All values have been validated; only now mutate session state.
    for k in list(state):
        if k.startswith(("multi_","portfolio_","access_")): del state[k]
    state["scenario_id"]=d["scenario_id"]; state["app_page"]=i["page"]
    state["multi_suite"]=suite
    state["multi_preset"]=b["preset"]; state["multi_last_preset"]=b["preset"]
    state["multi_base_weights"]=b["base_weights"]; state["multi_harness_factors"]=b["harness_factors"]
    state["multi_weights"]=effective_weights(b["base_weights"],b["harness_factors"])
    for k,v in b["base_weights"].items(): state["multi_w_"+k]=v
    for n,g in enumerate(HARNESS_GROUPS): state["multi_w_harness_"+str(n)]=round(100*b["harness_factors"][g])
    state["multi_models"]=b["models"]; state["multi_benchmark"]=b["detail"]
    state["portfolio_add_gemini"]=p["include_gemini"]; state["portfolio_show_bounds"]=p["show_bounds"]
    state["portfolio_detail"]=p["detail"] if p["include_gemini"] or p["detail"]!="Gemini Enterprise (Standard / Plus)" else "Copilot Premium"
    for k,v in p["choices"].items(): state["portfolio_choice_"+k]=v
    state["access_selected_licenses"]=a["licenses"]; state["access_areas"]=a["areas"]; state["access_query"]=a["query"]
    apply_cost(state,i["cost"])

def encode(d):
    return json.dumps(validate(d),ensure_ascii=False,indent=2,allow_nan=False)

def preview(doc,kind):
    c=doc["inputs"]["cost"] if kind=="full" else doc
    rows={"Ansatte":c["config"]["workforce"],"Aktive per måned":active_count(c["config"]),"Kostnadsmodus":c["cost_view"]}
    if kind=="full":
        rows.update({"Scenario-ID":doc["scenario_id"],"Behovsprofil":doc["inputs"]["benchmark"]["preset"],"Modeller":len(doc["inputs"]["benchmark"]["models"]),"Lisenskolonner":len(doc["inputs"]["access"]["licenses"])})
    return rows
