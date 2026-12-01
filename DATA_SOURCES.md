# Datakilder og lisens for benchmarkdata

**Arena (lmarena-ai), Arena Leaderboard Dataset**
- Datasett: https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset
- Utvalg: https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/agent_capability/latest
- Subset: `agent_capability`, split: `latest`, category: `overall`, leaderboard_publish_date: `2026-11-22`.
- Felt: `model_name`, `index_score`. Lisens: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
- Endringer: filtrert utvalg av 9 modellfamilier og 15 målte modell/innsats-kombinasjoner, avrundet til én desimal, modellnavn og innsats skilt, xHigh vist som Extra high. Ingen estimerte eller interpolerte poeng. Datasettet medfølger som et lokalt utdrag, ikke en live feed.
- Indeksen måler agentytelse i Arena, ikke universell intelligens, kvalitet i et bestemt produkt eller abonnementsrettigheter. Usikkerhet i kildens estimater er ikke gjengitt i appens stolpediagram. Se originalkilden for konfidensintervaller og metode. Ingen støtte eller godkjenning fra Arena antydes.

MIT-lisensen for egen kode gjelder ikke Arena-dataene. Ved viderebruk av dataene behold attribusjon, lisenslenke og endringsbeskrivelse.

## Prisgrunnlag

Prisene er videreført fra tidligere analyse (29.11.2026), ikke verifisert på nytt i denne publiseringspakken. Endre dem ved behov. ChatGPTs faste setepris og alle forbruksvolumer er illustrasjoner. Kildeoversikten finnes i appen: Microsoft, Anthropic og OpenAI sine offentlige pris-/produktsider.

## Flerdimensjonalt benchmarkgrunnlag

`benchmark_suite.json` inneholder avleste, utvalgte modellresultater fra Arena (CC BY 4.0) og Epoch AI (CC BY 4.0), inkludert ARC Prize-resultater gjengitt gjennom Epoch AI. Opphav, avlest URL, dato, enhet og avgrensninger er oppgitt for hver test. Se [Epoch AI Benchmarking Hub](https://epoch.ai/benchmarks), [Epoch AI ECI data license](https://epoch.ai/eci), [Arena dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) og [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sekundærvisninger (OpenCharts og aiqbench) brukes for utvalgte publiserte resultatverdier; ingen av deres egne tekster, visualiseringer eller sammensatte indekser er inkludert. Data er et statisk, begrenset utdrag, ikke en komplett leaderboard. Endringer: modellfamilienavn harmonisert, utvalgte tall avrundet og testresultater organisert i egen JSON-struktur. Datoene varierer mellom testene. Normalisering og brukerdefinerte vekter er appens egne, ikke kildenes. Behold attribusjon ved videreformidling. Kontroller aktualitet og opprinnelig testkonfigurasjon før beslutning. Ingen støtte eller godkjenning fra kildene antydes.

`platform_access.json` viderefører generelle tabeller fra tidligere sammenligning datert 29.11.2026. De er ikke oppdatert på nytt i denne utgaven. Bruk produktdokumentasjon og konkrete avtaler for å verifisere rettigheter.


## Utvidet markedsgrunnlag – dokumentgjennomgang 01.12.2026

`platform_access_audit.json` samler de første dokumentvurderingene for Gemini Enterprise Standard/Plus, Mistral Enterprise, Grok Enterprise, AWS Quick Essentials/Professional/Enterprise og Cohere North. Samtlige 141 kriterier i de opprinnelige 11 tabellene er videreført, med vurdering, tilgangsstatus, kilde-URL, dato og evidensmerknad for hver leverandør. Dette er ikke bekreftede avtalerettigheter; faktisk arbeidsflate, tenant, region, avtale og policy må kontrolleres. Delvis dokumenterte vurderinger vises konservativt i grått, ikke gult, inntil konkrete begrensninger er dokumentert. De fire opprinnelige kolonnene og deres farger er uendret og vises som standard.

`market_pricing_audit.json` samler de separate førsteprisvurderingene for de fem leverandørene samt Amazon Ergo. Ukjente priser er null i JSON (manglende verdi), ikke numerisk null. Datagrunnlaget brukes foreløpig ikke i kostnadssimuleringen. Modell-API-priser, lisenspriser og fakturerbare kapasitetsenheter må holdes atskilt.

Utvidelsen av tilgangstabellene endrer ikke benchmark-, portefølje- eller kostnadsalgoritmene. Nye benchmarkresultater skal ikke importeres før kilde, modellvariant, testkonfigurasjon og gjenbruksrettigheter er tilstrekkelig avklart. Regressionstester i `test_access_expansion.py` og `test_access_ui.py` kontrollerer henholdsvis datagrunnlag og interaksjon i Streamlit. GitHub Actions kjører kompilering og pytest på utviklingsgrenen.
