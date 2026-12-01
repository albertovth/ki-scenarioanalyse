import json
from pathlib import Path
import pytest
from access_expansion import expand_tables, select_columns, FILLS

ROOT = Path(__file__).parent

def load():
    return (json.loads((ROOT/"platform_access.json").read_text(encoding="utf8")),
            json.loads((ROOT/"platform_access_audit.json").read_text(encoding="utf8")))

def test_original_tables_are_exactly_preserved():
    base, audit = load()
    snapshot = json.loads(json.dumps(base))
    expanded, original, additional = expand_tables(base, audit)
    assert base == snapshot
    assert len(original) == 4 and len(additional) == 8
    assert len(expanded["tables"]) == 11
    assert sum(len(t["rows"])-1 for t in expanded["tables"]) == 141
    for old, new in zip(base["tables"], expanded["tables"]):
        assert new["title"] == old["title"]
        assert select_columns(new, original) == old["rows"]
        assert all(len(r) == 13 for r in new["rows"])

def test_new_columns_match_audit_and_have_sources():
    base, audit = load()
    data, original, additional = expand_tables(base, audit)
    for i, t in enumerate(data["tables"]):
        for j, row in enumerate(t["rows"][1:]):
            offset = 5
            for s in audit["suppliers"]:
                rec = next(r for r in s["records"] if r["id"] == f"{i+1}.{j+1:02d}")
                for e in s["editions"]:
                    cell = row[offset]
                    assert cell["text"] == rec["assessment"]
                    assert cell["fill"] == FILLS[rec["status"][e]]
                    assert cell["status"] == rec["status"][e]
                    assert cell["sources"] == rec["sources"]
                    assert cell["date"] == rec["date"]
                    offset += 1

def test_selection_retains_criteria_and_canonical_order():
    base, audit = load()
    data, original, additional = expand_tables(base, audit)
    t = data["tables"][0]
    selected = [additional[-1], original[0]]
    rows = select_columns(t, selected)
    assert [r[0] for r in rows] == [r[0] for r in t["rows"]]
    assert [c["text"] for c in rows[0][1:]] == [original[0], additional[-1]]

def test_reject_missing_criterion_and_unknown_status():
    base, audit = load()
    audit["suppliers"][0]["records"].pop()
    with pytest.raises(ValueError):
        expand_tables(base, audit)
    base, audit = load()
    audit["suppliers"][0]["records"][0]["status"][audit["suppliers"][0]["editions"][0]] = "unknown"
    with pytest.raises(ValueError):
        expand_tables(base, audit)

def test_review_distinguishes_limits_from_uncertainty():
    base, audit = load()
    expanded, originals, additions = expand_tables(base, audit)
    assert FILLS["Dokumentert konkret begrensning"] == "FFF1BF"
    assert FILLS["Begrenset / delvis dokumentert"] == "E5E5E5"
    assert FILLS["Uavklart"] == "E5E5E5"
    assert audit["review"]["date"] == "2026-12-01"
    review = json.loads((ROOT/"licensing_review_2026-12-01.json").read_text(encoding="utf8"))
    lookup = {(s["editions"][0], r["id"]):r for s in audit["suppliers"] for r in s["records"]}
    assert len(review["changes"]) == audit["review"]["changes"]
    assert len({(r["supplier"],r["id"]) for r in review["changes"]}) == len(review["changes"])
    for entry in review["changes"]:
        record = lookup[entry["supplier"],entry["id"]]
        assert record["status"] == entry["after"]["status"]
        assert record["assessment"] == entry["after"]["assessment"]
        assert record["review"]["reason"]
        assert all(u.startswith("https://") for u in record["sources"])
    google = next(s for s in audit["suppliers"] if s["editions"][0].startswith("Gemini"))
    assert all(v == "Dokumentert tilgang" for r in google["records"] if r["id"] in {"3.08","3.09"} for v in r["status"].values())
    aws = next(s for s in audit["suppliers"] if s["editions"][0].startswith("AWS"))
    row = next(r for r in aws["records"] if r["id"] == "5.02")
    assert [row["status"][e] for e in aws["editions"]] == ["Dokumentert konkret begrensning", "Dokumentert konkret begrensning", "Dokumentert tilgang"]
