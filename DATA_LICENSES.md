# Data licenses and attribution

Code in this repository is released under the MIT License (`LICENSE`). External public datasets and fonts used by the benchmarks remain under their original licenses.

## 1. Reconstructed Chennai vehicle trajectories
- Identifier: [DOI 10.5281/zenodo.18341896](https://doi.org/10.5281/zenodo.18341896)
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Scope: Two 15-minute recordings on a six-lane divided urban arterial in Chennai, India (3,004 trajectories, 112,650 samples). Used as an urban domain-transfer benchmark.
- Bundled excerpt note: `data/public_indian_benchmark/chennai_episode_excerpt.csv` (`157,574` bytes) is a filtered subset of Part 2 (`45.0` to `60.0` seconds, `1,199` rows, `63` tracks) extracted with normalized column names and derived `track_id`, `part`, `vehicle_class`, and `speed_kmh` fields for offline test reproducibility.

## 2. IIT Delhi DEL2 urban UAV trajectories
- Identifier: [DOI 10.5281/zenodo.17745348](https://doi.org/10.5281/zenodo.17745348)
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Scope: First 40 MB HTTP byte-range prefix (`del2_prefix.csv`, ID-ordered) of an urban three-lane UAV midblock recording in the National Capital Region, India. Used as a non-lane-based congested traffic ingestion stress test. Full 495 MB CSV is excluded from this repository.

## 3. IIT Hyderabad NH-65 Sangareddy work-zone dataset
- Concept identifier: [DOI 10.5281/zenodo.20398272](https://doi.org/10.5281/zenodo.20398272)
- Releases: [v2 laps 10.5281/zenodo.21343860](https://doi.org/10.5281/zenodo.21343860) and [v1 work-zone sample 10.5281/zenodo.20398273](https://doi.org/10.5281/zenodo.20398273)
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Scope: Four provider-matched UAV and V-Box lap pairs for external telemetry validation (split-half out-of-sample), plus selected spreadsheet members extracted from `sample_data.zip` and `validation_data.zip`. Multi-gigabyte video archives are skipped.

## 4. NHAI four-corridor highway accident records
- Identifier: [DOI 10.5281/zenodo.16946653](https://doi.org/10.5281/zenodo.16946653)
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Scope: `ETP_4_New_Data_Accidents.csv` covering four published Indian national highway projects. Primary summaries use `4,053` deduplicated distinct rows; `4,063` exact duplicate rows are disclosed separately.
- Coding references cited by the adapter: `https://doi.org/10.1016/j.mex.2025.103728` and `https://pmc.ncbi.nlm.nih.gov/articles/PMC10787871/`.

## 5. OpenStreetMap Tamil Nadu rural village bus stops
- Attribution: © OpenStreetMap contributors
- License: Open Database License 1.0 (ODbL 1.0), [openstreetmap.org/copyright](https://www.openstreetmap.org/copyright)
- Scope: Mapped geometry for village stops Neikkaranpatti (`SH95`, node `3120621130`), Thoppur (`SH95`, node `3120674422`), and Manamedu (`NH381B`, node `5338398529`). Used with assumed 7 m carriageway widths and parametric operating-speed sweeps (`40` to `80 km/h`).

## 6. Embedded font
- `src/fonts/plex.woff2`: IBM Plex Sans, licensed under the SIL Open Font License 1.1 (`src/fonts/OFL.txt`).

## 7. Checksums and provenance
Full SHA-256 digests, file sizes, download timestamps, and source URLs are recorded in `data/public_indian_benchmark/dataset_manifest.json`. Raw downloads reside in gitignored `data/public_indian_benchmark/raw/`.
