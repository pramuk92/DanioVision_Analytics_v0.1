# DanioVision Analytics v0.2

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

Duration weighting assumes native summaries represent their full interval: this export does not identify valid tracking time for every measure. Tracking failures can bias movement measures even when a numeric value exists. Means cannot be reconstructed exactly if valid observation durations differ from nominal durations. A nonnumeric value is missing. A zero is retained as zero. Metric/window coverage must be complete by default. Optional v0.2 artifact review can permit incomplete observed coverage for means or sum-derived rates; no partial total is presented as a complete endpoint. QC lists missing metric values, zero values and gaps within the observed recording; endpoint completeness also detects missing leading/trailing intervals. A well can be missing from the export entirely; the plate map shows it as not recorded. Native timestamps may be different than the experimental lighting protocol: confirm the schedule. The sample export contains no explicit tracking confidence or subject-not-found metric.

### Statistical scope
- Animal-level whole-window, phase-specific and within-animal Dark-minus-Light summary. For additive metrics, the latter and paired phase plot use units per minute to account for unequal phase lengths. Phase-specific group tests use phase totals, over identical phase durations for every animal. The individual animal (not each minute) is the observational unit.
- Single-recording exploratory mode: Welch t or Mann–Whitney U pairwise contrasts; Welch ANOVA, ordinary ANOVA or Kruskal–Wallis omnibus comparisons. This does not automatically establish independence among siblings. Select methods based on the planned hypothesis and assumptions, not just normality p-values.
- Replicate mode: average animals within each group and independent batch, then paired t tests of group mean differences across batches containing both groups. Each independent batch has equal weight. Tests need at least two complete batches per pair; three or more recommended, many more may be necessary for meaningful inference. Omnibus Friedman uses only complete batches and requires at least three batches and three groups; report with caution for few batches. Incomplete/confounded groups cannot justify an inference.
- Pairs report B minus A, unadjusted 95% t confidence intervals where applicable, Hedges g for Welch t, rank-biserial for Mann–Whitney, standardized paired difference for batch t. Degenerate variance or insufficient observations yields missing rather than invented statistics. Mann–Whitney compares distributions, not necessarily medians; its displayed mean difference is descriptive and no CI is computed for it.
- Holm adjusted p values across all pairwise contrasts and displayed endpoints for the selected metric; separate Holm adjustment for omnibus tests. No across-metric correction: predefine primary outcomes or adjust across separate metric runs externally. Descriptive tables are larva-level even when batch-mode plots/inference weight batches equally. SEM is not a prediction interval, and uncertainty based on a single batch cannot generalize to independent clutches.
- No pointwise significance testing or full genotype × time mixed-effects model is provided in v0.2. Time series is descriptive; use pre-specified windows/phase changes or a separately validated model for longitudinal inference. No automatic drug-rescue rankings, dose-response fitting, formal power analysis or control normalization yet.

### GraphPad Prism export
`Prism_columns`: values per group, blank-padded unequal sample sizes. Import as Column table.
`Prism_XY_replicates`: elapsed minute (bin start) + columns per group/animal; use an XY table with replicate subcolumns and map columns by group prefix. `Plotted_time_summary`: group/bin mean, SD, SEM, count, with equal-batch weighting in batch mode. `Phase_paired`: light/dark values paired by larva (rate/minute for sums). Long tables retain animal IDs, group, batch, well, coverage and values. Import batch means or recompute from the long tables for replicated inference; don't run unpaired tests on pooled individual values. No proprietary .pzfx file is generated. Prism-specific import was not tested in the actual Prism application.

### Validation
See VALIDATION.md. Unit/integration tests use synthetic values generated in memory, and a full run on the provided user workbook is recorded only as aggregate diagnostics. None of the raw data or actual experimental outcomes is included. 

## v0.2: update an existing private deployment

Unzip this release and upload its complete contents to the existing private GitHub repository, preserving paths. Commit to the connected branch; Streamlit should reload it. No new repository or app is necessary. Existing v0.1 saved configurations can be restored; new settings have safe defaults. Do not upload recordings, genotype assignments or exported results to GitHub.

### Square and round plate layout

In Experimental setup choose the physical plate format and **Well shape**. Square is the default, reflecting the lab's plate. The shape is used in the well editor, assignment map, and endpoint heatmap. It has no effect on well IDs, the imported statistics, or numerical analysis. The configuration saves the preference.

### Tracking artifact review

Use Analysis & export > Tracking artifact review (optional). This is performed on the chosen behavioral metric and selected recordings, before or after group assignment; detection never uses group names. Ideally finalize the review **before genotypes are decoded**.

1. Set the light/dark schedule before reviewing artifacts.
2. Start with flag-only. A hard upper threshold of zero disables that filter. For sum endpoints (distance, count, duration), the detector compares values normalized to one minute; other metrics use their native units. There is no universal distance threshold; inspect video or raw tracks and establish a physically defensible criterion in advance. Treat the rolling median/MAD options as exploratory review, not as a biological cutoff. The default MAD checkbox is off. If enabled, it compares a point with nearby observations, excluding the point itself, with a configurable absolute excess and robust z threshold. Only positive spikes are flagged. Neighbor windows never cross a gap or defined lighting boundary; at least four valid observations including both sides are required. Hard-flagged neighbors are excluded from the local reference.
3. Choose **Scan selected recordings**. Flagged-well counts, candidate CSV, and a selected well's raw/edited trace are shown without genotype labels. Flagging does not alter values. In the table choose Default, Keep, Exclude or Interpolate and press Save reviewed decisions. Uncheck the candidate-only filter to review any native interval, even if not flagged. Keep overrides automatic hard-limit exclusion. Default uses the configured rule. Only the explicitly enabled hard-limit option can automatically mark flagged measurements missing; MAD candidates never disappear automatically. Saved overrides persist for the metric across reruns, and are included in the selected metric's configuration. Clearing overrides restores the configured defaults.
4. Exclusion marks an interval missing, not zero. Interpolation is optional and only fills a short requested internal run of native intervals if adjacent observations are finite, unflagged and observed, interval durations match, and no recorded gaps or defined phase boundaries are crossed. A failed interpolation request becomes missing and is recorded in the audit. If the schedule is omitted, the software cannot know where transitions occurred. Never interpret interpolation as recovered movement.
5. Keep 100% observed coverage for complete totals. To retain larvae with a small fraction of invalid intervals, choose a prespecified coverage threshold (e.g. 95% for exploration, not a validated universal recommendation). Each bin, phase and whole-window endpoint must independently meet this threshold. For sums, partial coverage forces units per usable minute (not full-window totals); the rate can also be selected at 100%. Means are duration-weighted over usable intervals. Min/max still require full observed coverage. 'Observed' excludes interpolated intervals; 'usable' includes successful interpolations. A rate including estimated intervals is an estimate. In 1-minute time bins an excluded entire minute produces a gap even if the whole-recording endpoint remains eligible. Review missingness by group and phase because missing activity can be informative.
6. Run analysis. Exports include candidate flags, time-point audit (raw value, requested decision, actual action, corrected value), per-larva affected percent, observed and usable coverage, raw versus corrected whole endpoints, raw time/phase tables and raw sensitivity statistics when edits were applied. A raw time plot also accompanies the corrected time plot. The original workbook is not modified. This is a sensitivity analysis, not a way to select whichever result has the lowest p-value.

The supported input is interval summaries, not frame-by-frame tracking coordinates. Reprocess the source track with EthoVision's maximum displacement smoothing if feasible, then export anew. The app cannot reliably distinguish genuine high activity from tracking failure based on one-minute data alone. Apply a correction only with evidence of a technical error, keep an audit trail and report methods. Review related measures such as velocity separately; modifying distance does not automatically alter other metric columns.

### Batch usage: example

- First recording of 72 larvae from a single intercross: choose the recording, enter **Batch_1**, click 'Set batch for all wells in this recording', assign actual WT/Het/Hom calls and exclude empty/failed wells. Under Analysis & export, leave Independent-batch analysis off. The displayed group tests are exploratory within that clutch.
- Repeat with independent crosses/clutches on later days: assign Batch_2, Batch_3 and so on; use the same genotype labels in every recording. Select the recordings and enable Independent-batch analysis. It calculates a group average per batch then compares matched batch differences, giving equal weight to independent batches rather than pooled larvae. A contrast uses only batches containing both genotypes and at least two complete batch pairs (prefer more than three; plan sample size based on between-batch variability and effect size). The dashboard lists counts per batch/group.
- Plates split from the same clutch, PCR runs, different gels, light/dark intervals and time bins are **not** independent biological batches. The current single-batch mode requires one recording with included larvae; for multi-plate one-clutch exploratory analysis, use one recording at a time or seek a separately validated analysis. Do not split a clutch into artificial batch IDs just to enable inference.
