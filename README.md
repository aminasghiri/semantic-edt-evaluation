# Semantic EDT Evaluation

Implementation and experimental material accompanying the manuscript **Building the Semantic Layer of an Energy Digital Twin: A Knowledge-Graph Framework for Heterogeneous Building Data Integration** (SOIC, revised manuscript).

## Scope

The workflow combines selective IFC extraction, Brick operational semantics, SOSA observations, RDF, provenance documentation, SHACL validation and SPARQL retrieval. The controlled case supports functional verification; the external TalTech case covers seven operational devices, 21 measurement series and 79,386 observations from March 2025. The extended RDF graph contains 635,286 triples.

## Repository structure

The original notebooks, five competency queries and SHACL shapes are retained for historical traceability. The revised evaluation is organized as follows:

| Directory | Contents |
|---|---|
| `notebooks/revision/` | Revised experimental notebooks |
| `scripts/revision/` | Python experiment runners |
| `shapes/` | Original shapes and revised v2, v3 and optimized v3 profiles |
| `queries/revision/` | Eight SPARQL variants addressing seven competency questions |
| `outputs/revision/` | Selected archived results, manifests and checksums |

## Experimental evaluation

| Experiment | Purpose |
|---|---|
| E3B/E3C | Structural and semantic validation development |
| E6 | Extended seven-device graph construction |
| E7/E7B | SHACL validation and semantic audit |
| E8 | Controlled fault injection |
| E9 | SPARQL competency questions and traceability |
| E10/E10B | Temporal quality, sensitivity analysis and IQR screening |
| E11 | Matched RDF and tabular retrieval |
| E12 | Matched SHACL and Pandas validation |
| E13 | Computational performance evaluation |
| E14R | Optimized v3 validation and decision agreement |
| E15 | Rule-based analytical screening and measurement parity |
| E16 | UUID-to-IFC correspondence audit |

## External data

The external BIM and operational measurements are not redistributed as a complete source dataset. Obtain them from the original SmartLivingEPC/TalTech dataset cited in the manuscript as Veliskaki et al. (2025), Zenodo DOI: [10.5281/zenodo.15782433](https://doi.org/10.5281/zenodo.15782433). Restore the required extracted CSV files, graphs and metadata in the experimental workspace before running the notebooks. See `notebooks/revision/README.md`.

## Environment

The local E10 reproduction check used Python 3.10.12 on Ubuntu, with the principal package versions listed in `requirements.txt`. These versions describe the checked environment, not a complete transitive dependency lockfile.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Reproduction example: E10

From the repository root, configure an independently prepared experimental workspace. The `taltech_extracted` directory in that workspace must contain the required source CSV series, not previously interpolated data.

```bash
export EDT_WORKSPACE=/path/to/prepared/workspace
export EDT_DATA_DIR="$EDT_WORKSPACE/taltech_extracted"
export E10_TEST_OUTPUT="$HOME/EDT_reproduction_tests/E10"
mkdir -p "$E10_TEST_OUTPUT"
python scripts/revision/SOIC_E10_runner.py "$EDT_WORKSPACE" --output "$E10_TEST_OUTPUT"
```

The runner also creates a results archive in the workspace; use a separate workspace to protect historical files. Seven newly generated CSV files (checks, series quality, interpolation log, jitter, missingness, burst and clock drift) were compared byte-for-byte against the archived outputs and all matched in the local reproduction test. The principal results were 79,386 observations, 60,417 occupied cells out of 60,480 expected, and 63 internally interpolated missing values. Other revised experiments have archived code and results but have not yet been retested in the updated workspace. A clean-machine end-to-end reproduction has not been demonstrated.

## Interpretation and limitations

Three operational devices have experimental Room 207 spatial mappings; four remain unmapped. No native machine-readable UUID-to-IFC correspondence was identified for the seven selected devices in the examined public data. Experimental mappings are not verified physical sensor locations. Their provenance and status are explicitly recorded.

The 16 individual fault scenarios, three valid modifications and combined scenario assess implemented constraints, not independent physical correctness. The v2 profile detected 12 of 16 individual faults; v3 and optimized v3 detected all 16. Agreement across the evaluated scenarios is not formal equivalence. The synthetic scaling extension does not represent additional real-world measurements. SHACL performance was assessed on real graph configurations only. Matched tabular comparisons use shared metadata and rules; they do not establish an independent end-to-end advantage for RDF. Analytical screening flags are not confirmed faults, and interpolation completeness is not measurement accuracy.

## Citation and archival status

The existing implementation archive is identified in the manuscript by Zenodo DOI [10.5281/zenodo.22903525](https://doi.org/10.5281/zenodo.22903525). The revised repository content should be archived as a new version before the final manuscript and response letter assert its availability. The revised release DOI will be recorded here after archiving.
