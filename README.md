# DanioVision Analytics v0.1

A private Streamlit prototype for high-throughput zebrafish larval behavioral analysis. It imports DanioVision/EthoVision statistics exports, combines them with retrospective well assignments, performs exploratory statistical analysis, and exports reproducible figures and tables.

This is research software under development, not a validated clinical or production system. No real experimental data are distributed.

## Quick start

Python 3.12 recommended (the validation environment used 3.12). From the extracted repository directory:

```sh
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

To run tests:
```sh
python -m unittest discover -s tests -v
```

### Private GitHub + Streamlit Community Cloud

1. Unzip the release. Create a **private** GitHub repository (e.g. `daniovision-analytics`). Upload the files and folders inside the extracted directory, including hidden `.streamlit/` and `.gitignore`. Do not upload recording workbooks, genotype tables, configuration exports, reports or secrets. The included ignore rules protect common data extensions, but review the staged files before committing anyway.
2. At https://share.streamlit.io/ connect GitHub and grant access to the intended private repository. You need admin permissions on the repository.
3. Create an app from the repository, choose branch `main` and entrypoint `app.py`. Choose Python 3.12 in the deployment options when possible. Keep the app private. 
4. In the app's sharing settings, verify viewer access is limited to invited people. Invite named lab colleagues only. Test the URL in a signed-out browser; confirm anonymous viewers cannot see the dashboard. The code does not implement its own authentication; use platform or institutional access control.
5. Confirm with institutional IT/research data governance that this particular hosting provider is authorized for the unpublished data. PI approval is important but not necessarily sufficient for institutional data handling policies. Use synthetic data until confirmed.
6. Monitor RAM and CPU usage. A 47 MB workbook may expand to hundreds of MB during parsing. Community Cloud hosting limits and session concurrency may be restrictive; an institution-hosted Streamlit service with authentication, TLS, adequate RAM and policies for data retention may be needed. Do not make the app public to work around private deployment constraints.

Official guides (checked December 28, 2026):
- https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app

### Privacy

No telemetry is intentionally sent by the app (Streamlit usage reporting disabled); no upload is written to disk by application code and no cloud database or global data cache is used. Files/results reside in per-session memory until a session is cleared/terminated or the host reclaims it. This is not a guarantee of immediate deletion, encryption at rest, avoidance of host logging or compliance. Hosting service policies and access controls still apply. Do not upload sensitive or patient data. Export files and the configuration include identifiers and must be handled as research data.

## Experimental workflow

1. Upload original XLSX statistics files and click **Load recordings**. Select a recording/plate from the dropdown. File + result + trial + well is the animal identity. This prevents accidentally blending wells from different recordings. Use exports with unique filenames and matching metric definitions.
2. Choose 96/48/24/12 well format. Type comma-separated group names (e.g. WT, Het, Hom); pick colors. Click a well or bulk-select wells and assign it to a group, exclude it, or unassign it. Correct occupancy manually; an export can include empty wells with apparently valid zeros. Sample sizes are computed from assigned nonexcluded wells, not typed by hand.
3. Assign independent biological batch IDs. The same clutch in several plates must share a batch ID; don't label technical replicates as independent batches. For your planned 72/96 experiment, leave the 24 unused wells unassigned or explicitly excluded. No genotypes are inferred from behavior.
4. Genotyping can be imported as CSV or XLSX. Required columns: `well`, `group` (or `genotype`); optional: `recording`, `batch`, `excluded`, `reason`. Use the app's downloadable assignment template to preserve exact recording IDs. If recording is omitted, the file applies only to the selected recording. Unassigned and excluded wells are omitted from the analysis. Failed genotyping should be marked excluded with a reason; do not classify it as WT.
5. Choose the metric, recording(s), start after acclimatization, end, bin duration, and light/dark intervals. Example schedule (minutes):
   ```
   0, 60, Light
   60, 120, Dark
   120, 180, Light
   ```
   Or generate a repeating schedule. Unspecified time is not assumed to be light. Native interval boundaries must align with all analysis windows/phase boundaries; no artificial splitting of already-aggregated data.
6. Inspect QC. Run the analysis. Check the count of valid complete endpoints versus assigned larvae. Review figures, assumptions, raw well values, missing data and statistics.
7. Download the PDF report or full ZIP (report, Excel and CSV tables, SVG/PDF/PNG figures, reusable JSON). When reanalyzing, load the original same files then restore the JSON. SHA-256 fingerprints prevent accidentally applying a configuration to a different recording.

## Data format and analysis methods

The loader reads the workbook's actual Analysis sheet from compressed XML using streaming XML iteration, rather than constructing the full OpenPyXL workbook. Four rows describe metric, subcategory, statistic and unit; records start on row five. Columns A:E are result, trial, well, interval and treatment. Metric column definitions are detected from the header. Unsupported statistics are not analyzed. Time labels such as `Start-0:01:00` or `0:01:00-0:02:00` are interpreted as elapsed seconds. It rejects invalid intervals, duplicate/overlapping animal intervals and duplicate workbook content. If the export contains multiple calculations for an animal, export a single analysis result to avoid duplication.

| Metric type | Rebinning |
|---|---|
| Total distance, cumulative durations, count/frequency without rate unit | Sum |
| Mean velocity, mean activity, mean mobility | Duration-weighted mean |
| Minimum and maximum | Minimum / maximum |

Duration weighting assumes native summaries represent their full interval: this export does not identify valid tracking time for every measure. Tracking failures can bias movement measures even when a numeric value exists. Means cannot be reconstructed exactly if valid observation durations differ from nominal durations. A nonnumeric value is missing. A zero is retained as zero. Metric/window coverage must be complete for a summary to be valid; no imputation or partial total presented as a complete endpoint. QC lists missing metric values, zero values and gaps within the observed recording; endpoint completeness also detects missing leading/trailing intervals. A well can be missing from the export entirely; the plate map shows it as not recorded. Native timestamps may be different than the experimental lighting protocol: confirm the schedule. The sample export contains no explicit tracking confidence or subject-not-found metric.

### Statistical scope
- Animal-level whole-window, phase-specific and within-animal Dark-minus-Light summary. For additive metrics, the latter and paired phase plot use units per minute to account for unequal phase lengths. Phase-specific group tests use phase totals, over identical phase durations for every animal. The individual animal (not each minute) is the observational unit.
- Single-recording exploratory mode: Welch t or Mann–Whitney U pairwise contrasts; Welch ANOVA, ordinary ANOVA or Kruskal–Wallis omnibus comparisons. This does not automatically establish independence among siblings. Select methods based on the planned hypothesis and assumptions, not just normality p-values.
- Replicate mode: average animals within each group and independent batch, then paired t tests of group mean differences across batches containing both groups. Each independent batch has equal weight. Tests need at least two complete batches per pair; three or more recommended, many more may be necessary for meaningful inference. Omnibus Friedman uses only complete batches and requires at least three batches and three groups; report with caution for few batches. Incomplete/confounded groups cannot justify an inference.
- Pairs report B minus A, unadjusted 95% t confidence intervals where applicable, Hedges g for Welch t, rank-biserial for Mann–Whitney, standardized paired difference for batch t. Degenerate variance or insufficient observations yields missing rather than invented statistics. Mann–Whitney compares distributions, not necessarily medians; its displayed mean difference is descriptive and no CI is computed for it.
- Holm adjusted p values across all pairwise contrasts and displayed endpoints for the selected metric; separate Holm adjustment for omnibus tests. No across-metric correction: predefine primary outcomes or adjust across separate metric runs externally. Descriptive tables are larva-level even when batch-mode plots/inference weight batches equally. SEM is not a prediction interval, and uncertainty based on a single batch cannot generalize to independent clutches.
- No pointwise significance testing or full genotype × time mixed-effects model is provided in v0.1. Time series is descriptive; use pre-specified windows/phase changes or a separately validated model for longitudinal inference. No automatic drug-rescue rankings, dose-response fitting, formal power analysis or control normalization yet.

### GraphPad Prism export
`Prism_columns`: values per group, blank-padded unequal sample sizes. Import as Column table.
`Prism_XY_replicates`: elapsed minute (bin start) + columns per group/animal; use an XY table with replicate subcolumns and map columns by group prefix. `Plotted_time_summary`: group/bin mean, SD, SEM, count, with equal-batch weighting in batch mode. `Phase_paired`: light/dark values paired by larva (rate/minute for sums). Long tables retain animal IDs, group, batch, well, coverage and values. Import batch means or recompute from the long tables for replicated inference; don't run unpaired tests on pooled individual values. No proprietary .pzfx file is generated. Prism-specific import was not tested in the actual Prism application.

### Validation
See VALIDATION.md. Unit/integration tests use synthetic values generated in memory, and a full run on the provided user workbook is recorded only as aggregate diagnostics. None of the raw data or actual experimental outcomes is included. 
