# Validation record — v0.1

## Environment

Python 3.12; streamlit 1.69.0, pandas 2.2.3, numpy 2.3.5, scipy 1.17.0, matplotlib 3.10.8, lxml 6.1.1, openpyxl 3.1.5, xlsxwriter 3.3.5.

## Real workbook integration

A complete user-provided DanioVision XLSX workbook was read locally, without uploading it externally or including it in the repository.
- File size: 49,180,528 bytes (~47 MiB).
- Analysis worksheet: 525,408 data rows; 13 recordings; 1,248 recorded well identities (96 per recording).
- Native time bins: 60 seconds; 421 intervals per well; end time 25,260 seconds (421 minutes).
- Nine recognized metric columns; no missing numeric values in these columns in the initial full-load validation.
- Optimized streaming loader: about 90.6 seconds, ~50.1 MB final DataFrame (deep memory estimate), ~493 MiB process peak RSS in this environment. Initial implementation had ~256 MB frame and ~884 MiB peak RSS; optimization prioritized lower memory, not speed. Hardware and hosted concurrency will change resource requirements.
- Parsed data were checked for duplicate animal/time intervals and overlapping intervals (none detected).
- Integration check on the first recording only: 40,416 one-minute bins; 96 complete animal endpoints and 96 QC rows. Sum of per-animal total distances matched the raw metric sum to within 1e-6. Temporary validation group labels were not biological assignments.

No biological inference was made from this file, no data values or identifiers are included in this repository, and the workbook has not been committed, shared or externally deployed.

## Automated checks

Tests generate small in-memory synthetic recordings. They cover import, assignment CSV semantics, config round-trip, sum and time-weighted aggregation, rejection of nonaligned windows, missing values and exclusion handling, batch inference and Holm adjustment, PDF/Excel/ZIP/vector export and a Streamlit session smoke test (including full synthetic run). Run `python -m unittest discover -s tests -v` to reproduce.

## Limitations and next steps

- Validate additional export variations, the intended 72-larva recording and manual Excel/Prism reference calculations before drawing biological conclusions.
- Streamlit Community Cloud deployment was not performed. Real upload through a hosted browser, authentication, multi-user memory, hosted resource limits, and Prism import have not been verified. Headless Streamlit smoke test injects a synthetic parsed workbook; XML import is tested separately.
- Multiple recordings are assumed to represent distinct larvae. Repeated recordings of the *same* fish need a persistent animal ID and a longitudinal model; this is not supported.
- Only endpoint and paired phase-change inference, not full longitudinal mixed effects or nested clutch/plate random effects, in v0.1.
- For publication, independently review the statistical plan, validate all metric definitions against DanioVision configuration (especially nominal versus valid tracking duration), confirm phase boundaries, and predefine primary endpoints and multiplicity handling.

Final automated run: **9 tests passed** (22.5 seconds), including the headless Streamlit run and the report/figure exports. No failing tests remained at packaging time.
