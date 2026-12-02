# Scenarioformat v1 – feltoversikt

Appversjon 2.0.0. Bruk `scenario.schema.json` for strukturell validering og `scenario_io.validate()` for kryssfeltsvalidering. `scenario.example.json` er en faktisk eksport fra en automatisert Streamlit-økt med syntetiske testdata, ikke et anbefalt innkjøpsscenario. Formatet kan også produseres utenfor appen. Import av en annen app-/dataversjon avvises for å unngå stille endring av beregningsgrunnlag.

| Felt | Betydning / enhet |
|---|---|
| schema_version | 1 (formatversjon) |
| scenario_id | Brukerens identifikator |
| app_version, data_version | Appversjon og SHA-256 av de medfølgende datafilene |
| inputs.page | Aktiv analysemodul |
| inputs.benchmark.preset | Behovsprofil |
| inputs.benchmark.base_weights | Grunnvekter 0–100 per benchmark-ID; normaliseres etter harness-justering |
| inputs.benchmark.harness_factors | Modellnær, Verktøystøttet, Interaktiv / brukerpreferanse, Agentbasert; dimensjonsløs faktor 0–2, trinn 0,1 |
| inputs.benchmark.models, detail | Valgte modeller og enkeltbenchmark |
| inputs.benchmark.values, user_edits | Rå benchmarkverdier (prosent/rating/indekspoeng iht. benchmark_suite.json); kilde/dato ved endring |
| inputs.portfolio | Modellvalg per portefølje, Gemini-valg, visning av øvre grenser og detaljvalg |
| inputs.access | Valgte lisenskolonner, temaområder og søketekst |
| inputs.cost.config.workforce | Antall ansatte, heltall |
| inputs.cost.config.counts | Ved overlapp: Tekst = alle unike aktive; Analyse og Utvikling = delmengder. Uten overlap: eldre, eksklusive profiler. |
| inputs.cost.config.seats | Pris per kjøpt sete per måned i seat_currency |
| inputs.cost.config.seat_currency, fx | NOK eller USD per plattform; NOK per USD |
| inputs.cost.config.annual_overhead | Fast drift i NOK/år per plattform med kjøpte seter |
| inputs.cost.config.overlap | Valgfritt heltall: antall aktive som gjør både analyse og utvikling. Fravær beholder eldre beregningsmåte. |
| inputs.cost.custom | Aktive per oppgavetype og hovedplattform; hver rad summerer til oppgavetypens antall. Ved overlap er _overlap en rad med antall som gjør begge oppgaver per plattform. |
| inputs.cost.custom_seats | Kjøpte hovedseter per plattform, inkludert ubrukte; summerer til ansatte |
| inputs.cost.config.tokens | Millioner input- og outputtokens per aktiv bruker per måned ved 1×; gjelder Claude/ChatGPT |
| inputs.cost.config.rates | USD per million input-/outputtokens, per tokenplattform og profil |
| inputs.cost.config.token_billing | True: modellert tokenbruk faktureres til satsene. False: hele modellert bruk antas dekket av avtalen; ingen automatisk beregning av overforbruk |
| inputs.cost.config.credits | Netto fakturerbare Copilot Credits per aktiv bruker per måned ved 1, 5, 10×; lineær interpolasjon fra null og ekstrapolasjon med siste stigning |
| inputs.cost.config.credit_usd | USD per fakturerbar Credit |
| inputs.cost.levels | Aktivitetsfaktor per profil, dimensjonsløs; 1× = referanseforbruk |
| inputs.cost.consumption_factors | Systemtilpasset dimensjonsløs forbruksmultiplikator per plattform og profil (0–10); token- og Credit-systemene skaleres hver for seg |
| inputs.cost.selected, xmax | Grupper som varierer langs kurven; maksimum x, dimensjonsløs |
| inputs.cost.cost_view, chosen | Rå eller systemtilpasset modus og valgte lisensstrategier |
| inputs.cost.quality | Terskler i Agent Arena-indekspoeng eller importert referanse, kilde, modell/innsats, tilgang, oppgavetest og kvalitetsfilter |
| inputs.cost.claude_dev_price_mode, claude_fable_share | Eksisterende prismiks for utviklingsprofilen (prosent Fable av input/outputtokenstrømmen) eller egne satser |
| inputs.cost.dual_scope, dual_shares | Eksisterende omfang og prosentvis Claude-andel av tokenforbruk ved dobbeltlisens |
| inputs.cost.heat_a, heat_b, crossdetail | Detaljvalg i kostnadssensitivitet og krysningspunkter |

Beregninger lagres ikke i scenarioet. Appen gjenberegner dem fra inndata. Modulrapportene mottar de samme resultatdataene som brukes på skjermen. De genereres på Streamlit-serveren, uten ekstern PDF-tjeneste. CSV- og tidligere modulspesifikke JSON-eksporter er beholdt.

## Aktivitet og lisens

Arbeidsbehov (benchmarkvekter), teknisk aktivitetsprofil (aktive per måned) og innkjøpte seter er separate. Fast tilgang = 12 × kjøpte seter × månedlig setepris; fast plattformdrift påløper også ved ubrukte kjøpte seter. Variabel kostnad følger aktiv tildeling og eksisterende token-/Credit-antakelser. Alle-strategiene kjøper seter til hele arbeidsstokken; spesialiststrategiene reserverer avanserte seter til aktive analyse-/utviklingsprofiler. Egen kombinasjon kan kjøpe f.eks. Copilot Premium til tekstbrukere uten at de bytter profil. Premium erstatter Basic i hovedplattformfordelingen; eventuell underliggende Microsoft 365-lisens er utenfor merkostnaden. Dobbeltlisens er separat og betaler begge Enterprise-seter, men deler én samlet tokenstrøm.

Inkludert kapasitet er avtalespesifikk. Behold eksisterende netto fakturerbare Credit-referanser og token_billing-valget; ingen automatisk beregning av seteavhengige delkvoter, pooler, overforbrukspriser eller konvertering fra Credits/bruksfrekvens til tokens. Ved endret setefordeling må netto fakturerbart forbruk vurderes mot dokumentert avtale. Priser er illustrative, ikke tilbud.

## Import

Last opp, kontroller forhåndsvisningen, og trykk Bruk importert scenario. Hele filen valideres før tilstanden endres, og behovsprofil/last_preset settes før vekter og faktorer. Eldre kostnads-JSON migreres kun til kostnadsmodulen; gamle antall tolkes som både ansatte og aktive hvis workforce mangler. Kun gyldige, anvendte innstillinger eksporteres; usendte skjemautkast er ikke beregningsgrunnlag.

## Tester

`python -m pytest -q` kjører den eksisterende regresjonspakken og nye scenario-/PDF-tester. GitHub Actions genererer også et eksemplar av faktisk appeksport og PDF som artefakt. Ingen betalte modell-API-er brukes.

I overlappende modus er unike aktive lik Tekst. Antall spesialister er Analyse + Utvikling − overlap. Overlap må være mellom maks(0, Analyse + Utvikling − Tekst) og min(Analyse, Utvikling). Alle aktive bruker tekst; analyse og utvikling er additivt oppgaveforbruk. Seteprisen belastes én gang per hovedplattform per person. Eldre filer uten overlap beholder sine opprinnelige beregninger. Ved endring av brukerfordeling i grensesnittet tilbakestilles den egendefinerte lisensfordelingen til en gyldig standardfordeling.
