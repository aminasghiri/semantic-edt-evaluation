# Revised experimental outputs

Archived outputs, not newly executed experiments. E6–E16 and E10B are grouped by experiment. E14_summary.json describes the sample-stage run; E14_full_validation.json records the subsequent full-graph run (635286 triples, conformant, zero violations, 188.79428 s). Original paths in manifests describe the historical execution environment. Raw source data, large RDF graphs, logs, duplicate query/shape files and the E10B row-level flagged dataset are excluded from this package. E15 diagnostic filenames are retained for traceability; results are illustrative screening, not confirmed faults.

## Reproduction check

The archived outputs are retained unchanged. A subsequent local E10 rerun reproduced seven CSV files byte-for-byte: E10_checks.csv, E10_series_quality.csv, E10_interpolation_log.csv, E10_jitter.csv, E10_missingness.csv, E10_burst.csv and E10_clock_drift.csv. Other outputs have not yet been retested in the updated workspace.

## Historical execution paths

Some archived CSV and JSON files contain absolute paths
recorded during the original experimental executions.
These paths are retained as historical provenance metadata
and are not intended to serve as portable execution paths.

The archived experimental results are preserved without
modification to maintain their integrity and traceability.

For reproduction, users should configure their own
experimental workspace using the environment variables
and execution instructions described in the main README.
