# ADR review sheet (Dec 2026)

An ADR (architecture decision record, this folder) records one design decision: the problem,
the options, what we chose and why. Hard rule 7 says a person accepts them. Tick a box to accept
as written, or write a note; the coding agent then sets each status line to match your call.
Jay accepted all 19 on 2026-12-06 (he took over Leo's and Carlos's reviews), and 0023 on
2026-12-07.
Recommendation was: accept (each matches what is merged, tested and green on staging).

| | ADR | Decision in one line | Who should look |
| --- | --- | --- | --- |
| [x] | 0003 simulator modeling | One SimPy process per person, so shifts, the 15:00 stay-or-leave and overtime are exact | Leo |
| [x] | 0004 design direction | Instrument-panel look: IBM Plex, numbers first, same density in light and dark | Jay |
| [x] | 0005 forecast range | p10/p90 quantile models with tiny tie-breaking jitter; central estimate is the median model | Leo |
| [x] | 0006 SHAP drivers | TreeExplainer on ordinal-encoded features; a direction check gates activation | Leo, Carlos |
| [x] | 0008 scenario rules | Scenario levers limited to the range seen in training, stored on the model card | Leo |
| [x] | 0009 imports and PHI guard | Import pipeline with spaCy NER plus patterns blocking identifiers before anything is stored | Leo, Carlos |
| [x] | 0010 steward commit | One database function commits an import, only for stewards/admins of that department with MFA | Leo or Carlos |
| [x] | 0011 NIM agents | Agent calls logged as hashes only; every answer passes a number/identifier guardrail or the template is used | Leo, Carlos |
| [x] | 0012 admin and Trust Center | MFA reset and audit export are audited admin actions; policy acceptance and consent stored | Jay |
| [x] | 0013 CSP | Report-only first, now enforced since Dec 5 (nonce policy, 0 violations on staging) | Jay |
| [x] | 0014 i18n | Language from the profile/cookie, no `/es/` in URLs | Jay |
| [x] | 0015 nightly automation | GitHub Actions run nightly forecasts, alerts, encrypted backups and cleanup | Jay |
| [x] | 0016 burden thresholds | Light/moderate/heavy at overtime terciles (fallback when they collapse); simulated data only | Leo |
| [x] | 0017 Spanish PHI guard | Spanish notes use the same guard now; add the Spanish spaCy model once approved | Jay (dependency OK) |
| [x] | 0018 drift monitoring | Weekly PSI plus chi-square (p < 0.01): about 5% false alarms, 81-100% detection (validated Dec 5) | Leo |
| [x] | 0019 partial locales | 12 extra languages machine-translated with English fallback, marked as such | Jay |
| [x] | 0020 demo freeze | Freeze Dec 12-17; demo runs on staging (decided Dec 5) | Jay |
| [x] | 0021 demo data source | The demo department's own entries are labelled simulated, never real | Jay |
| [x] | 0022 local auth config | Local Supabase gets the hosted auth behaviour with the CLI 3 keys (diff in the ADR) | Jay (then apply) |
| [x] | 0023 briefing model | Nemotron writes the briefing with prompt v2 (one language, one ending); minimax becomes the fallback | Jay |
