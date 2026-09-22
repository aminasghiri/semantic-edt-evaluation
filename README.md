# Semantic EDT Evaluation

This repository contains the implementation material used for the semantic integration and experimental evaluation described in the manuscript:

**Building the Semantic Layer of an Energy Digital Twin: A Knowledge-Graph Framework for Heterogeneous Building Data Integration**

## Repository contents

- `notebooks/01_semantic_integration_and_data_preparation.ipynb`  
  Semantic integration, IFC inspection, identifier reconciliation, RDF graph construction, validation, extraction, data-quality assessment, temporal synchronization, and analytical dataset preparation.

- `notebooks/02_taltech_external_evaluation.ipynb`  
  Extended SHACL fault-injection evaluation, SPARQL competency questions, and controlled computational scaling evaluation.

- `shapes/taltech_shacl_shapes_extended.ttl`  
  SHACL shapes extracted from the implementation used in the external-case evaluation.

- `queries/CQ1.rq` to `queries/CQ5.rq`  
  Exact SPARQL competency queries extracted from the evaluation notebook.

- `requirements.txt`  
  Main Python dependencies used by the notebooks.

## External data

The external BIM and operational measurements are not redistributed in this repository. They should be obtained from the original SmartLivingEPC/TalTech dataset described in the manuscript and cited there as Veliskaki et al. (2025), Zenodo DOI: 10.5281/zenodo.15782433.

The notebooks expect the original TalTech files to be available locally. File paths may need to be adapted to the local working directory before execution.

## Important interpretation of the TalTech spatial enrichment

The public operational data examined in the study did not provide a machine-readable correspondence between the selected operational UUIDs and IFC spatial entities. The device-to-space correspondence introduced in the implementation is therefore an **experimental semantic enrichment for workflow instantiation**. It must not be interpreted as a verified physical sensor location.

The implementation preserves this distinction through explicit provenance/status information and a non-factual spatial-location claim.

## Reproducibility scope

The repository exposes the semantic construction logic, SHACL constraints, SPARQL competency questions, fault-injection evaluation, computational scaling procedure, and temporal data-preparation workflow used in the study.

The controlled scale variants are generated from the original observation structure and do not represent additional real-world measurements.

## Citation

A permanent Zenodo DOI can be added here after creating a release and archiving the repository on Zenodo.
