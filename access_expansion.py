"""Projection of additional, first-pass access evidence onto the unchanged tables."""
from copy import deepcopy

# Partial documentation alone is not proof of a concrete limitation.
FILLS = {
    "Dokumentert tilgang": "D8EAD6",
    "Dokumentert konkret begrensning": "FFF1BF",
    "Begrenset / delvis dokumentert": "E5E5E5",
    "Uavklart": "E5E5E5",
    "Separat rettighet / produkt": "FAD9BB",
    "Separat rettighet eller produkt": "FAD9BB",
    "Dokumentert utilgjengelig": "F2CDCD",
}


def expand_tables(base, audit):
    """Validate the complete audit and append cells without modifying the baseline."""
    data = deepcopy(base)
    editions = [e for s in audit["suppliers"] for e in s["editions"]]
    originals = [c["text"] for c in data["tables"][0]["rows"][0][1:]]
    if len(set(originals + editions)) != len(originals + editions):
        raise ValueError("Duplisert lisensnavn")
    expected = {
        f"{i+1}.{j+1:02d}": (t["title"], row[0]["text"])
        for i, t in enumerate(data["tables"])
        for j, row in enumerate(t["rows"][1:])
    }
    maps = []
    for s in audit["suppliers"]:
        records = s["records"]
        lookup = {r["id"]: r for r in records}
        if len(records) != len(expected) or set(lookup) != set(expected):
            raise ValueError("Manglende eller dupliserte kriterier i " + s["file"])
        for k, (area, criterion) in expected.items():
            r = lookup[k]
            if (r["area"], r["criterion"]) != (area, criterion):
                raise ValueError("Avvikende kriterium " + k)
            if set(r["status"]) != set(s["editions"]) or not r["sources"]:
                raise ValueError("Ufullstendig dokumentasjon " + k)
            if any(v not in FILLS for v in r["status"].values()):
                raise ValueError("Ukjent tilgangsstatus " + k)
        maps.append((s, lookup))
    for i, t in enumerate(data["tables"]):
        header = t["rows"][0]
        if [c["text"] for c in header[1:]] != originals:
            raise ValueError("Avvikende opprinnelige kolonner")
        header.extend({"text": e, "fill": header[0].get("fill")} for e in editions)
        for j, row in enumerate(t["rows"][1:]):
            key = f"{i+1}.{j+1:02d}"
            for s, lookup in maps:
                r = lookup[key]
                for e in s["editions"]:
                    status = r["status"][e]
                    row.append({
                        "text": r["assessment"],
                        "fill": FILLS[status],
                        "status": status,
                        "sources": r["sources"],
                        "evidence": r["evidence"],
                        "date": r["date"],
                    })
    return data, originals, editions


def select_columns(table, selected):
    """Preserve criterion and canonical column ordering; no recalculation."""
    header = table["rows"][0]
    indices = [0] + [i for i, c in enumerate(header[1:], 1) if c["text"] in selected]
    return [[r[i] for i in indices] for r in table["rows"]]
