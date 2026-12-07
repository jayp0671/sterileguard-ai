# Changelog

## v1.0.0 (2026-12-07)

### SG-25
- two languages, Spanish not reviewed (#130)
- Nightly purge matches the data-retention page (migration 0020) (#122)
- pages match the app, per Jay's review (#123)

### SG-26
- local auth config matches hosted, per ADR-0022 (#119)

### SG-27
- Offer only English and Spanish for the demo (#129)

### SG-28
- keep the page title after a full load (#127)
- page titles and step focus for screen readers (#126)

### SG-34
- presentation moved to Dec 10, freeze Dec 9-11 (#125)
- handoff after Jay's review (#124)
- Jay accepts ADRs 0003-0022 via the review sheet (#118)
- Hardening docs: regression rows, keyboard pass, ADR-0022, ADR review sheet, handoff (#113)

### Other
- drop local vexp hooks committed by mistake in #129 (#131)

### Known limitations
- Academic prototype with HIPAA-style safeguards; not HIPAA compliant.
- Trained and evaluated on calibrated simulated data; real days were not ingested (team decision, SG-29).
- Every staffing recommendation is a model estimate, not a guarantee.
- Only English and Spanish are offered; Spanish is a machine-translated draft that no Spanish speaker has reviewed.
- Free hosting: the API sleeps after 15 idle minutes and takes about a minute to wake.

