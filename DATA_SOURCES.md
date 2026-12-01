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


### Gemini-modellene (tillegg 01.12.2026)

Gemini 4 Neon og Carbon er lagt til i `benchmark_suite.json` med kilde, konfigurasjon, dato og attribusjon per observasjon (`expansion_observations`). Arena: [lmarena-ai / Arena Leaderboard Dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); utvalgte råverdier, ingen imputering. Epoch AI: [GPQA Diamond](https://epoch.ai/benchmarks/gpqa-diamond) og [OTIS Mock AIME](https://epoch.ai/benchmarks/otis-mock-aime-2024-2025), CC BY 4.0; utvalgte publiserte resultater. ARC Prize Foundation: [Neon](https://arcprize.org/results/google-gemini-4-neon) og [Carbon](https://arcprize.org/results/google-gemini-4-carbon), enkelte offentlig rapporterte poengtall, ikke kopiering av oppgaver eller underliggende datasett. Neon-kjøringen ved medium har én ufullført semiprivat oppgave ifølge ARC Prize; høyere innsats kunne ikke testes komplett. Resultatene gjelder ulike evalueringsoppsett og innsatsnivåer, ikke én felles modellkonfigurasjon. De seks aktive testene i Balansert har målinger; FrontierMath og SimpleQA mangler fortsatt i dette tillegget. Originale verdier, vekter og normalisering er uendret. Gemini-porteføljen er et valgfritt, illustrativt scenario med modelltilgang som må bekreftes i tenant. Separate innsatsmålinger og kostnadsmodulens kvalitetsfilter er ikke utvidet i denne etappen. Google-priser i `market_pricing_audit.json` er foreløpig kun dokumentasjon: daglige forespørselskvoter og tokenbasert overforbruk kan ikke konverteres uten eksplisitte antakelser; ingen ukjent pris er satt til null i beregningene.


### Avgrensning av økonomimodulen – 01.12.2026

Gemini Enterprise Standard/Plus beholdes i tilgangs- og porteføljeanalysene, men utelates foreløpig fra både rå og systemtilpasset kostnadssimulering. [Google prisoversikt](https://gemini.google/us/subscriptions/?Fdc=gemini_lp&Gdc=owned&hl=en) oppgir en startpris på 30 USD/sete/mnd., ikke to bekreftede utgavepriser. [Kvoter og fakturering](https://docs.cloud.google.com/gemini/enterprise/docs/quotas-and-pay-as-you-go-usage) dokumenterer i ordinært kvoteregime daglige, delte assistentkvoter (160/200 forespørsler per sete) og forbruksbetaling; eldre avtale-/faktureringsregimer kan avvike. [Modelltilgang](https://docs.cloud.google.com/gemini/enterprise/docs/manage-web-app-features) dokumenterer separat tokenbetaling for tredjepartsmodeller. Pris på separat modell-API er ikke en fullstendig pris på arbeidsplattformen. Innføring i kostnadsmotoren krever en bekreftet setepris og en dokumentert eller eksplisitt scenarioantakelse om fakturerbart forbruk, inkludert fordeling på modell og daglige kvotepooler. Ingen slik konvertering er innført. Eksisterende kostnadsberegninger og standardverdier er uendret.


### Selektiv modellutvidelse: Grok og Mistral – 01.12.2026

Grok 4.7 er inkludert med full dekning av de seks aktive testene i Balansert. Kilder: [Arena Leaderboard Dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) (CC BY 4.0, utvalgte råverdier), [ARC Prize Foundation](https://arcprize.org/results/xai-grok-4-7) (enkelte offentlig rapporterte poengtall), [Epoch AI modellprofil](https://epoch.ai/models/grok-4-7) (CC BY 4.0, heltallsprosent som vist på primærkilden; konfigurasjonsreferanse [modelbenchmark.io](https://modelbenchmark.io/models/grok-4-7)). SimpleQA er inkludert på samme grunnlag; FrontierMath v2 er ikke blandet med tidligere FrontierMath-versjon. Text Arena mangler fortsatt i verifisert utdrag. Mistral Large 4 er ikke tatt inn i benchmarkgrunnlaget: manglende verifisert ARC-AGI-2, selv om enkelte andre resultater finnes. Grok 4.7 API-tilgang er dokumentert, men rettighet til akkurat denne modellen på alle Enterprise-arbeidsflater er ikke bekreftet; ingen egen forhåndsvalgt Grok-portefølje introduseres. Modellen kan velges manuelt i eksisterende porteføljefelt. Kostnadsmotor og standardvalg forblir uendret.


### Konsistenskontroll av tilgangsvurderinger – 01.12.2026

Alle 705 leverandør-/kriterieposter (1 128 nye lisensceller) er kontrollert strukturelt. Tverrgående vurdering av fargeregler, overlappende kriterier og utvalgte sentrale primærkilder førte til 63 reviderte poster, som omfatter 101 lisensceller. Se `licensing_review_2026-12-01.json` for før/etter-klassifisering og begrunnelse. Kildehenvisninger per celle finnes i det oppdaterte `platform_access_audit.json`. Funksjonelle paralleller vurderes etter funksjonell tilgang; spesifikke native Microsoft-rettigheter er ikke det samme som integrasjoner eller alternative verktøy. Gult brukes for dokumentert konkret begrensning, grått for ufullstendig eller uavklart dokumentasjon. Identiske farger i ulike utgaver betyr ikke identiske kvoter eller pris. Dette er en konsistenskontroll med målrettet kildeverifikasjon, ikke en uavhengig avtaleverifikasjon av hver celle; de fire opprinnelige kolonnene er beholdt som datert referanse. Ingen sikkerhetsgodkjenning, fullstendig regional behandling eller kontraktsrettighet kan utledes av fargen alene.
