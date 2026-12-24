# Ojhal: rural sight-occlusion and stopping-margin auditor

IIT Madras PanIIT Road Safety Hackathon 2027, Theme 1 (Rural Road Safety).

Category: Computational Geometry, Traffic Engineering, and Road Safety Analytics. Roadside computer vision is implemented as an offline field-survey pathway and remains pending physical rural calibration.

## 1. Theme and Problem

A vehicle can travel inside a posted speed limit and still lack enough stopping distance when a pedestrian steps out from behind a stopped bus. Ojhal screens straight, two-lane rural highway approaches to a village crossing. It separates posted-limit compliance from whether a driver can stop once sustained visibility begins.

## 2. Solution Overview

Ojhal runs offline on Indian public datasets and user-supplied field surveys. No synthetic dataset ships in this repository. All benchmarks use Indian road data:

- [Chennai trajectories (DOI 10.5281/zenodo.18341896)](https://doi.org/10.5281/zenodo.18341896): 3,004 observed vehicle tracks on a six-lane urban arterial.
- [DEL2 NCR trajectories (DOI 10.5281/zenodo.17745348)](https://doi.org/10.5281/zenodo.17745348): non-lane-based congested urban traffic ingestion stress test.
- [NH-65 Sangareddy work zone (DOI 10.5281/zenodo.20398272)](https://doi.org/10.5281/zenodo.20398272): external UAV-vs-V-Box telemetry validation and commercial-vehicle proxy passes.
- [NHAI four-corridor records (DOI 10.5281/zenodo.16946653)](https://doi.org/10.5281/zenodo.16946653): deduplicated retrospective highway crash context.
- OpenStreetMap Tamil Nadu rural stops (`SH95`, `NH381B`): mapped two-lane village bus stops with parametric speed sweeps across a 200 m upstream approach corridor.

Open the [master evidence report](outputs/ojhal_master_report.html), the [offline interactive workbench](outputs/ojhal_interactive_workbench.html), or the [Indian trajectory replay](outputs/ojhal_real_indian_demo.mp4) after extracting the archive. All three run locally without a server.

**Field workflow.** One fixed roadside camera, surveyed ground control points, timed vehicle passes, and physical sightline checks produce a local audit. Ojhal compares a baseline against farside signs and markings, speed calming, a recessed bus bay with calming, and a recessed bus bay with calming plus a 20 m pedestrian guardrail. The tool prints unit-rate cost estimates, uncertainty bounds, and residual deficits for engineering review. No face extraction, plate reading, or remote video upload is used.

## 3. How It Works

```text
Roadside video and surveyed controls -> fit homography -> independent validation
         |                                                       |
Verified CSV or local ByteTrack -> filtered ground tracks
         |                               |               |
Timed references -> speed error      three zones     crossing path
         |                               |               |
         +-------------------------------+-> sustained reveal and margin
                                                 |
Bus footprint, target, and layout -> 24 scenario checks
                                                 |
Editable rates times quantities -> HTML, CSV, JSON, PNG, and MP4
```

X increases along the road. The near shoulder is `Y = 0` and the far shoulder is `Y = road_width_m`. Near-lane traffic moves in `+X`. Grade is signed along `+X` and flips for opposite travel. Positions use metres and timestamps use seconds. At least four points fit the homography and at least four separate points validate it. Acceptance gates are held-out RMSE `<= 0.5 m`, maximum error `<= 1.0 m`, and longitudinal scale error `<= 5%`.

**Mode A** fixes the pedestrian at the curb crossing. **Mode B** places the pedestrian `1 m` beyond the bus front in its facing direction. Translating a bus and a Mode B target together preserves the obstruction.

Candidate 3 combines a farside stop, a `3 m` bay recess, and a speed-calming hypothesis capped at `30 km/h`. Candidate 4 adds a fixed `20 m` open guardrail anchored at the design bus nose. A Mode B pedestrian whose path falls along the barrier moves to the barrier's downstream end. An early stop leaves an upstream gap exposed. A late overshoot moves the bus nose close to the barrier end and re-occludes the sightline. Check pedestrian routing and calming treatments against IRC:103-2012 and IRC:99-2018 with the road authority.

The raycaster scans backwards along the front-bumper path in `0.25 m` coarse steps from the conflict point. Once it brackets an occluded-to-clear transition `[d_clear, d_occluded]`, it runs 6 bisection iterations to refine `d_reveal_m` to under `0.004 m` (`0.25 / 64 m`). The driver eye defaults to `2 m` behind the bumper along the local tangent. A target blocked through the conflict has zero available distance. An unobstructed approach returns the entry distance as a lower bound. If that bound cannot cover stopping distance plus uncertainty, the event is `INDETERMINATE_FOV_LIMITED`.

```text
T = 2.5 s    f = 0.35    g = 9.81 m/s^2    G = signed grade in percent
a = g (f + G / 100) > 0
SSD(v) = v T + v^2 / (2 a)
V_ref(D) = 3.6 (sqrt((a T)^2 + 2 a D) - a T) km/h    for D > 0, else 0
margin = D_reveal - SSD(v_reveal)
epsilon = eps_D + (T + v_reveal / a) eps_v
```

Speed error `eps_v` is in m/s. A margin below `-epsilon` is `DEFICIT`. A margin above `epsilon` is `NO_DEFICIT`. Values in between are `INDETERMINATE`. `V_ref` is Sight-Distance-Limited Reference Speed.

IRC:73-2023 Table 5.2 values are kept as a separate design comparison. Interpolation runs inside `20 to 100 km/h` with no extrapolation. The `1.20 m` eye height and `0.15 m` object height reference values do not turn this planar test into a vertical crest survey. Verify applicable editions and posted speed limits locally before acting on any output.

## 4. Setup and Run

Run commands from the directory containing `run_pipeline.py` using Python 3.11 or newer. Tested environment uses `uv`, NumPy, OpenCV, pandas, Matplotlib, PyYAML, openpyxl, imageio-ffmpeg, pytest, and Node.js.

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe run_all_benchmarks.py --fetch
.venv\Scripts\python.exe -m pytest -v
```

For cached offline reruns after the first fetch:

```powershell
.venv\Scripts\python.exe run_all_benchmarks.py
.venv\Scripts\python.exe scripts/package_submission.py
```

The [manifest](data/public_indian_benchmark/dataset_manifest.json) records sources, creators, licences, byte sizes, timestamps, and SHA-256 digests. Zenodo sources are CC BY 4.0. DEL2 reads a 40 MB prefix in ID order. Older NH-65 ZIP files are read by byte range for workbook members only. Overpass geometry comes from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL 1.0. Raw downloads are excluded from the ZIP archive, so `test_pinned_workbooks_end_to_end` skips when raw Excel files are absent.

**Offline workbench ([ojhal_interactive_workbench.html](outputs/ojhal_interactive_workbench.html))**

1. Choose one of the six Indian site presets and a layout. Compare Baseline against **4 · Bay + calming + rail**. Drag the bus or type offsets. Select **Reset** to restore the site baseline.
2. Scrub or play the modelled approach. **At reveal** moves the car to the bisection-refined reveal point, or to the coverage boundary for a lower bound. **Replay** opens the reconstructed Indian traffic video.
3. Open **Check 24 scenarios**, select any cell to inspect its geometry, and click **Export CSV** to save all 24 cases.
4. Open **Source & method** for provenance and model equations. Unverified posted limits display as `Posted limit unverified` unless entered manually.

**Field capture**

1. Record a straight, nearly planar village bus-stop approach from a fixed tripod. Capture stopped-bus and unobstructed periods. Survey road width, grade, timing lines, and at least eight control points across both axes (keep at least four independent for validation).
2. Place the video at `data/field_site/road.mp4` and run `scripts/annotate_site.py`.
3. Complete `site_config.json`, `bus_footprints.json`, `manual_event_counts.json`, and `sightline_validation.csv`.
4. Run `.venv\Scripts\python.exe run_pipeline.py --mode field` (add `--privacy-blur` to blur the full camera frame before adding overlays).

Optional automatic tracking uses `pip install -r requirements-vision.txt` with local YOLOv8n weights (`--backend auto_yolo --weights yolov8n.pt`). Real-world detector accuracy, FPS, and privacy-blur effectiveness have not yet been validated on rural roadside video.

## 5. Data, Components, and Cost

Survey equipment (tripod, tape or wheel, power bank, existing phone and laptop) is budgeted separately at INR 3,000 to 7,000. Edit [data/pwd_sor_rates.yaml](data/pwd_sor_rates.yaml) for local state rates and quantities. Two rounded rates come from the [Puducherry PWD 2024 to 2025 regional schedule](https://pwd.py.gov.in/sites/default/files/psr-2024-25-puducherry-region.pdf). The remaining five items are planning estimates that represent INR 381,000 of INR 404,272 (94.2%) for Candidate 4.

| Item | Unit | INR | Basis |
|---|---|---:|---|
| 90 cm triangular retroreflective sign installed | each | 7,166 | Puducherry PWD |
| Hot-applied thermoplastic | m^2 | 745 | Puducherry PWD |
| Transverse rumble strips | set | 12,000 | Planning estimate |
| Raised trapezoidal speed table | each | 85,000 | Planning estimate |
| Recessed lay-by paving | m^2 | 1,900 | Planning estimate |
| Waiting pad | m^2 | 1,500 | Planning estimate |
| Pedestrian guardrail | m | 2,500 | Planning estimate |

Estimates exclude land acquisition, drainage, utility shifting, pavement design, maintenance, and full IRC:80-2022 bay taper lengths.

## 6. Results and Known Failure Modes

### Chennai benchmark

The [benchmark summary](outputs/public_indian_benchmark/benchmark_summary.json) processes 3,004 trajectories and 112,650 samples from one direction of a six-lane divided urban arterial. Two recordings contain 1,514 and 1,490 tracks with independent IDs and clocks. One slow-bus episode yielded four unflagged passes, all with modelled stopping deficits under both Mode A and Mode B. Including flagged adjusted records gives 11 passes. Four passes at one bus cannot produce a stable passing V85 or prove rural intervention effectiveness.

<!-- public-results -->

**Public Indian benchmarks**

The following counts describe modelled visibility at hypothetical pedestrian positions. Each mode lists deficit / no deficit / indeterminate / limited field of view. A passing vehicle can appear in multiple episodes.

| Urban site | Tracks | Episodes | Passes | Mode A | Mode B | Passing V85 (km/h) |
|---|---:|---:|---:|---|---|---:|
| Chennai | 3,004 | 1 | 4 | 4 / 0 / 0 / 0 | 4 / 0 / 0 / 0 | 44.67 |
| DEL2 main band | 378 | 40 | 185 | 173 / 8 / 1 / 3 | 169 / 9 / 0 / 7 | 10.47 |

[Chennai](https://doi.org/10.5281/zenodo.18341896) is a six-lane urban arterial. The [detailed report](outputs/public_indian_benchmark/public_indian_benchmark_report.html) compares unflagged and adjusted records. [DEL2](https://doi.org/10.5281/zenodo.17745348) is a non-lane-based congested traffic ingestion stress test from an urban three-lane UAV midblock in the National Capital Region. Of 185 passing events, 185 (100.0%) occur below the 20 km/h IRC speed regime. At passing V85 10.47 km/h, IRC T = 2.5 s requires 8.50 m stopping distance. Under a non-IRC urban congestion sensitivity (T = 1.0 s), Mode A deficits change to 173/185 and Mode B deficits change to 139/185. Its sampled vehicle envelope is a proxy for width. The replay shows reconstructed vehicle motion with hypothetical pedestrian targets.

[NH-65, Sangareddy](https://doi.org/10.5281/zenodo.20398272) links [v2 laps](https://doi.org/10.5281/zenodo.21343860) and a [v1 work-zone sample](https://doi.org/10.5281/zenodo.20398273). This is external UAV-vs-V-Box telemetry validation, not Ojhal roadside camera tracker validation. Fitting one constant 0.1 s clock offset strictly on the first half of each lap (H1) and evaluating strictly on the held-out second half (H2) across 370 samples gives MAE 2.241, bias -0.144, RMSE 3.087, and maximum absolute error 8.470 km/h. Reverse validation (H2 fit to H1 eval) gives MAE 4.524 km/h across 439 samples, with maximum offset drift 3.0 s. Secondary full-lap in-sample alignment gives MAE 1.437 km/h across 833 samples (equal-start MAE 11.19 km/h). The 277 work-zone vehicles average 26.77 km/h with V85 34.16 km/h. Commercial vehicles stand in for large occluders. No eligible clip. Latest record lists two lap archives. Earlier archive videos are 1,363,174,181 to 3,760,708,550 bytes, above the 350 MB limit. No real-video FPS or privacy test.

[Four national highway projects](https://doi.org/10.5281/zenodo.16946653) contain 4,053 deduplicated distinct rows (8,116 raw rows with 4,063 exact duplicates removed). Of 1,802 distinct fatal or grievous rows, overspeed code 2 accounts for 907 (50.33%), pedestrian code 9 accounts for 136 (7.55%), bus / heavy union accounts for 530 (29.41%), night or mist/fog accounts for 1,052 (58.38%). Categories overlap. There are no unique crash IDs or corridor, crossing, overtaking, or junction fields. The [evidence summary](outputs/public_indian_benchmark/nhai_evidence_summary.json) records coding references, missing values, and raw-row audit counts.

REAL OSM RURAL VILLAGE GEOMETRY + PARAMETRIC OPERATING-SPEED SWEEP (LOCAL CAMERA SPEED SURVEY REQUIRED BEFORE CONSTRUCTION) | Tamil Nadu, India | two-lane SH95 and NH381B | © OpenStreetMap contributors, ODbL 1.0

Road width is assumed to be 7 m with a 200 m upstream approach corridor so unobstructed 80 km/h approaches (127.47 m SSD) do not hit artificial FOV truncation. Each sheet covers 40, 50, 60, and 80 km/h plus a 40 km/h partial-compliance calming sensitivity. Table below compares 40 km/h vs 80 km/h margins for Baseline and Candidate 1, plus Candidate 4 Mode B offset-stratified deficits at 50 km/h.

| Site | To junction (m) | Baseline worst 40 / 80 km/h (m) | C1 worst 40 / 80 km/h (m) | C4 Mode B -15 / 0 / +15 m | Status |
|---|---:|---|---|---|---|

| [Neikkaranpatti · SH95](outputs/public_indian_benchmark/site_3120621130.html) | 6.86 | -45.76 / -127.47 | -45.76 / -127.47 | 4/4 / 0/4 / 4/4 | RESIDUAL_DEFICIT |
| [Thoppur · SH95](outputs/public_indian_benchmark/site_3120674422.html) | 9.75 | -45.76 / -127.47 | -45.76 / -127.47 | 4/4 / 0/4 / 4/4 | RESIDUAL_DEFICIT |
| [Manamedu · NH381B](outputs/public_indian_benchmark/site_5338398529.html) | 1.90 | -45.76 / -127.47 | -45.76 / -127.47 | 4/4 / 0/4 / 4/4 | RESIDUAL_DEFICIT |

<!-- end-public-results -->

### Known failure modes and limitations

- Single-plane geometry does not model vertical crests, horizontal curves, vehicle heights, or driver-eye height variation.
- Mode B places pedestrians 1 m ahead of the bus front while eye setback is 2 m, so the driver eye stays behind the bus nose at conflict distance `0 m` unless the bus is recessed laterally or the pedestrian is redirected by a barrier.
- Candidate 4's fixed 20 m guardrail clears on-target (`0 m`) Mode B stops, yet leaves early stops (`-15 m`) exposed upstream and lets late stops (`+15 m`) overshoot close to the barrier end.
- Calming target speed (`30 km/h`) is hypothetical. No post-construction speed reduction is measured.
- No rural Indian roadside camera survey or automatic detector validation has been completed.
- DEL2 is congested urban traffic dominated by speeds below `20 km/h`. IRC `T = 2.5 s` inflates stopping deficits in crawl conditions.
- NH-65 validation measures the source dataset's UAV pipeline against V-Box telemetry. It does not validate Ojhal's roadside camera tracker.
- NHAI crash records lack unique crash IDs, corridor tags, and occlusion flags. Deduplicated counts establish wider context only.
- No output certifies a layout or predicts crash reductions.

## 7. Demo Video and Pitch Deck

[INSERT PUBLIC GOOGLE DRIVE DEMO VIDEO LINK BEFORE ZIPPING]

[INSERT PUBLIC GOOGLE DRIVE PITCH DECK LINK BEFORE ZIPPING]

## 8. Team

| Role | Name |
|---|---|
| Field survey and site coordination | |
| Geometry and tracking | |
| Validation and engineering review | |
| Visualisation and presentation | |
