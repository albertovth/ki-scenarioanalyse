# KI-plattformer – scenarioanalyse

Et uavhengig, generelt analyse- og simuleringsverktøy utviklet på privat initiativ. Applikasjonen representerer ingen virksomhets offisielle vurderinger. Den sammenligner modellkapasitet, modellporteføljer, funksjonstilgang og økonomiske scenarioer. Markedsdekningen varierer mellom modulene: 13 benchmarkmodeller, 12 lisensalternativer i tilgangstabellene og fire plattformalternativer i kostnadsmotoren. Prisgrunnlaget er datert 29.11.2026; forbruk og brukerfordeling er illustrative scenarioforutsetninger, ikke virksomhetsdata.

**Ikke legg inn fortrolige virksomhetsopplysninger, personopplysninger, ikke-offentlige avtalepriser eller interne forbruksdata i en offentlig skyinstans.** Ingen API-nøkkel, modellendepunkt eller database kreves. Bruk Python 3.10 eller nyere. Appen har ferdig utfylte pris-, forbruks- og benchmarkdata og kan brukes uten egne undersøkelser.

## Start

Pakk ut ZIP-filen. Åpne terminal eller PowerShell i mappen der `app.py` ligger. Kjør:

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Appen åpnes normalt på `http://localhost:8501`. For å stoppe: Ctrl+C. Bruk gjerne en eksisterende Conda- eller venv-installasjon. Installasjon av pakker krever tilgang til en pakkeindeks, men selve appen kan kjøres lokalt uten nett.

## Selektiv markedsutvidelse (01.12.2026)

- Modellkapasitet: Gemini 4 Neon, Gemini 4 Carbon og Grok 4.7 er lagt til; alle har full dekning under Balansert. De ti opprinnelige modellene er fortsatt standardvalg. Ikke alle ni tester har målinger for alle modeller.
- Modellporteføljer: valgfri Gemini Enterprise-portefølje (illustrativ modelltilgang). Grok kan velges manuelt; egen lisensportefølje er ikke bekreftet.
- Funksjonstilgang og arkitektur: 11 tabeller, 141 kriterier, 12 lisensalternativer fra åtte leverandører. De fire opprinnelige alternativene er standardvalg. Nye vurderinger er dokumentbaserte og foreløpige, ikke avtalebekreftelser; grått betyr uavklart tilgang.
- Økonomi: de opprinnelige fire alternativene og beregningsmetoden er beholdt. Ekstra leverandører er ikke automatisk inkludert når priser eller faktureringsregimer ikke kan sammenlignes på eksisterende forutsetninger.

Se [DATA_SOURCES.md](DATA_SOURCES.md) for kildegrunnlag, attribusjon, utvalg og avgrensninger.

## Bruk av kostnadsmodulen

Velg «Kostnadssimulering» i navigasjonen.

1. Angi antall tekstbrukere, analytikere og utviklere i sidepanelet. Standard: 900/80/20.
2. Juster de tre forbruksfaktorene uavhengig. 1× er rapportens referanse.
3. Under priser og forbruk kan du endre setekostnader, valutakurs, tokenpriser, input/output-volum og Credits-forbruk. For Enterprise kan tokenbasert tillegg slås av dersom en konkret tilgangsavtale faktisk dekker hele det modellerte forbruket.
4. Sammenlign Basic, alle tre tilleggslisenser til alle, eller Basic til tekstbrukere og tilleggslisenser til spesialister. En egen lisensfordeling kan blande alle fire plattformer. Hver person har én hovedplattform.
5. Kurvediagrammet varierer valgte gruppers forbruk fra x=0 til valgt maksimum. x=1 svarer til de faktorene du har valgt i sidepanelet. Andre grupper holdes konstante. Krysningspunktene beregnes eksakt for stykkevis lineære kurver.
6. Se også marginalkostnad, K(0), stablede kostnadsstolper og et todimensjonalt sensitivitetskart. Kartets akser er direkte multipler av grunnreferansen for analyse og utvikling.
7. Eksporter/last inn forutsetninger som JSON og eksporter tabeller og kurvedata som CSV. Plotly har også innebygd PNG-eksport via diagrammets verktøylinje.

## Avgrensninger

- Standardprisene er videreført fra rapporten, ikke hentet i sanntid. ChatGPT Enterprise 200 NOK/mnd. er en antatt setekostnad, ikke en offentlig listepris. USD/NOK=10 er en regnekurs.
- Microsoft Credits er modellert separat per profil og interpolert mellom x=0,1,5,10. Ved høyere x ekstrapoleres siste stigning. Tokens og Credits er ikke en felles måleenhet; kryssing betyr lik modellert kostnad, ikke påvist likeverdig arbeid eller funksjonalitet.
- Basic med null merkostnad er et referansealternativ, ikke et funksjonelt substitutt for alle spesialistbehov.
- Årlige merkostnader er ekskl. mva. og eksisterende Microsoft 365-grunnlisenser. Caching, volumrabatter, minimumsforpliktelser og separat API-forbruk er ikke automatisk med. Ekstra fast plattformdrift kan angis. Ingen dobbelttelling av brukere mellom hovedplattformer.
- K(0) inkluderer faste setekostnader, eventuell fast plattformdrift og forbruket til grupper som holdes konstante. dK/dx måles i NOK/år per ekstra indeks-enhet. Derivert er ikke entydig ved knekkpunkter.

## Filer

- `app.py`: brukergrensesnitt
- `model.py`: ren beregningsmotor
- `test_model.py`: regresjonstester mot Word-rapporten, krysningspunkter og andre modellfunksjoner
- `requirements.txt`: nødvendige pakker

Kjør testene med `python -m unittest -v test_model.py`. Disse krever bare standardbiblioteket. Streamlit-interaksjoner testes med AppTest; visuell kontroll i produksjonsmiljø må fortsatt gjennomføres.

## Modellkapasitet og krav

Det valgfrie, konfigurasjonsspesifikke modellkravet i kostnadsmodulen bruker forhåndsutfylte **Agent Arena Index (overall)**-resultater fra 22.11.2026. Dataene er et utvalg av faktiske testede modell/innsats-kombinasjoner, ikke syntetiske estimater. Arena måler agentytelse i sitt testoppsett, ikke nødvendigvis ren tekstkvalitet, generell intelligens eller ytelsen i et bestemt abonnement. Manglende kombinasjoner vises tomme. Poengene er ikke prosenter og skal ikke sammenlignes direkte med tidligere Artificial Analysis-poeng.

Brukeren kan starte umiddelbart med de ferdige diagrammene og kostnadsscenarioene. Eksempelmodeller er valgt på forhånd for tilleggslisensene, men tilgangen er ikke forhåndsgodkjent. For en konkret anskaffelse kan man valgfritt angi minimum indekspoeng, bekrefte modelltilgang og registrere bestått oppgavetest per profil/plattform. Filteret er av som standard. Når det aktiveres, godkjennes ikke uavklart tilgang eller uavklart oppgavetest. Modellvalg endrer ikke automatisk tokenpris eller forbruk; disse justeres separat. Import av eldre scenarioer med annen benchmark beholdes adskilt fra Arena-dataene.

## Publisering på Streamlit Community Cloud

1. Pakk ut ZIP-filen og last opp innholdet (ikke selve ZIP-filen) i roten av et nytt GitHub-repository. Bruk `main`. README, LICENSE og `.gitignore` er allerede med; ikke opprett dem på nytt. Hvis iOS skjuler `.gitignore`, kan du opprette filen i GitHub med innholdet fra avsnittet nedenfor eller laste den opp senere.
2. Gå til https://share.streamlit.io/, logg inn, velg Create app, velg repository, `main` og `app.py`.
3. Velg Deploy. Ingen Secrets eller eksterne API-nøkler er nødvendig. Kontroller at alle fire analyseområdene åpnes, og at vektendringer, tabeller og økonomidiagrammer vises.
4. Bruk bare fiktive/offentlige opplysninger i skyversjonen. Lokal kjøring anbefales for ikke-offentlige scenarioer, innenfor virksomhetens godkjente miljø.

## Lisens og kildehenvisning

Applikasjonens egen kode og dokumentasjon er lisensiert under **MIT**, se `LICENSE`. MIT-lisensen omfatter ikke tredjepartsdata. Modellbenchmarkene i `benchmark.json` kommer fra **Arena (lmarena-ai), Arena Leaderboard Dataset**, lisensiert under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Kilde: [dataset card](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) og [agent_capability/latest](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/agent_capability/latest), kategori `overall`, publiseringsdato 2026-11-22. Utvalg av modeller og resonneringsnivåer, avrundet til én desimal, xHigh omdøpt til Extra high; øvrige verdier ikke interpolert. Ingen godkjenning eller tilknytning til Arena eller de øvrige leverandørene antydes. Se `DATA_SOURCES.md`. Behold kilde- og lisensinformasjonen ved redistribusjon.

## Tester

Kjør `python -m pip install pytest` og `python -m pytest -q` for hele testpakken. GitHub Actions kjører kompilering, beregnings- og grensesnittstester. Regresjon mot den opprinnelige versjonen krever Git-historikken (full checkout i CI). Grensesnittet bør i tillegg kontrolleres visuelt etter utrulling på Community Cloud.

## Hvis iPhone skjuler .gitignore

Opprett filen `.gitignore` i GitHub og lim inn følgende innhold (den fullstendige versjonen ligger også i ZIP-filen):

```gitignore
# Python bytecode, test and tool caches
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/

# Virtual environments and build files
.venv/
venv/
env/
*.egg-info/
build/
dist/

# Local credentials and configuration
.env
.env.*
!.env.example
.streamlit/secrets.toml
*.pem
*.key

# Local scenario data and exports (may contain non-public inputs)
ki_scenario.json
scenario*.json
benchmarks_local*.json
*.csv
exports/
local_data/

# OS/editor files
.DS_Store
Thumbs.db
.vscode/
.idea/
```

## Utvidet versjon: flere benchmarks og plattformsammenligning

Appen åpner på **Modellkapasitet og vekter**, med forhåndsutfylte, delbare benchmarkutdrag og ferdige, redigerbare behovsprofiler. Bruk «Bruk vekter» for å oppdatere vektet score. Bare modeller med full dekning for de aktive vektene rangeres. Rådata, normalisering, delbidrag, manglende data og kilder er synlige. Modellfamiliepoeng er ikke nødvendigvis målt med samme resonneringsinnsats; separat Agent Arena-visning viser de målte innsatsnivåene.

Velg **Funksjonstilgang og arkitektur** for de fargekodede tabellene (inkludert Microsoft 365, Studio, MCP, Power Platform, sikkerhet og prisvilkår). Velg **Kostnadssimulering** for eksisterende scenarioer, lisensfordeling, kurver, marginalkostnader, krysningspunkter og sensitivitetskart. Det opprinnelige konfigurasjonsspesifikke Agent Arena-kravet i kostnadsmodulen er separat fra den nye vektede familieanalysen; vektede familiepoeng er ikke automatisk brukt som bekreftet tilgang til en bestemt modell/innsats.

Ingen kontinuerlig polling, automatiske oppdateringer, registrering, database, modell-API eller bakgrunnsjobber. Bare aktiv analysemodul kjøres. Streamlit kjører ved åpning og brukerinteraksjon; vektendringer sendes samlet med en knapp. Data og scenarioer kan endres i økten og eksporteres lokalt. De lagres ikke i en sentral database. Se DATA_SOURCES.md for attribusjon. MIT gjelder egen kode; benchmarkdata beholder CC BY 4.0. Ved publisering i Streamlit Cloud skal fortrolige data ikke registreres.


## Scenarioformat og modulrapporter (v2.0.0)

Bruk **Hele scenarioet** i sidepanelet for å importere og eksportere alle moduler med én JSON-fil. Forhåndsvisningen vises før import. Last ned modulrapport (PDF) fra den aktuelle modulen. Kostnadsmodulen skiller antall ansatte, aktive per måned og kjøpte seter. Se [feltoversikten](SCENARIO_FORMAT.md), [JSON Schema](scenario.schema.json) og [eksempelfil eksportert fra appen](scenario.example.json). Pris- og kapasitetsforutsetninger må fortsatt verifiseres mot avtalen.
