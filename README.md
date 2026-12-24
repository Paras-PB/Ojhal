# Ojhal · Rural sight-occlusion and stopping-margin auditor

IIT Madras · PanIIT Road Safety Hackathon 2027 · Theme 1

## 1. Theme and Problem

A vehicle can travel within a posted speed limit and still need more stopping distance than a driver has when a pedestrian appears from behind a bus. Ojhal screens straight, two-lane rural highway approaches to a village crossing. It separates the applicable posted-limit comparison from the question of whether a driver could stop after sustained visibility begins.

## 2. Solution Overview

One stationary camera, measured ground controls, timed vehicle passes and physical obstruction checks support a reproducible local audit. The tool compares a baseline with farside signs and markings, a speed transition, and an integrated recessed bay with calming and pedestrian facilities. It reports costs, uncertainty and remaining deficits for engineering review.

**SYNTHETIC VERIFICATION DATA - NOT FIELD EVIDENCE**

The included example exercises the software. There are no surveyed field results in this release. No face extraction, plate reading or remote video service is used.

## 3. How It Works

```text
Video + surveyed controls --> fit homography --> independent validation
         |                                              |
Verified CSV or local ByteTrack --> filtered ground tracks
         |                              |               |
Timed references --> speed error    three zones     crossing path
         |                              |               |
         +------------------------------+--> sustained reveal + margin
                                                 |
Bus footprint + target + candidate layout --> 24 scenario checks
                                                 |
Editable rates x quantities --> audit tables + HTML + PNG + MP4
```

X increases along the road. The near shoulder is Y = 0 and the far shoulder is Y = road width. Near-lane traffic moves in +X. Grade is signed along +X and reverses for opposite travel. Positions use metres and timestamps use seconds. A minimum of four controls fit the ground projection and at least four separate controls test it. The validation gates are RMSE ≤ 0.5 m, maximum error ≤ 1 m and maximum longitudinal scale error ≤ 5% on at least two disjoint pairs.

**Mode A** fixes the emergence point at the curb. **Mode B** places it 1 m beyond the bus front in its facing direction. The default lateral position is 0.5 m from the traffic-facing edge towards the centreline. Set `mode_b_curb` to true for a fixed curb Y. The synthetic fixture uses a signed −1.85 m offset toward the outer side of the bus to test a concealed target. Translating the bus and target together can preserve the obstruction.

The raycaster samples the front-bumper path every 0.25 m backwards from the conflict. The eye is 2 m behind the bumper along the local tangent by default. The last clear sample before the first blocked ray gives sustained reveal. A target blocked through conflict has zero available distance. With no observed occlusion, entry distance is a lower bound. If that bound cannot cover SSD plus uncertainty, the result is `INDETERMINATE_FOV_LIMITED`. A visible interval restarts when bus presence changes.

```text
T = 2.5 s    f = 0.35    g = 9.81 m/s²    G = signed grade in percent
a = g (f + G / 100) > 0
SSD(v) = v T + v² / (2 a)
V_ref(D) = 3.6 (sqrt((a T)² + 2 a D) - a T) km/h     for D > 0, else 0
margin = D_reveal - SSD(v_reveal)
epsilon = RMSE_position + (T + v_reveal / a) MAE_speed
```

The speed error in this equation is in m/s. A margin below −epsilon is a deficit. A margin above epsilon is a non-deficit. The closed interval between them is indeterminate. V_ref means Sight-Distance-Limited Reference Speed. The video plots instantaneous V_ref using remaining distance while visible and zero while blocked. Its shaded area indicates instantaneous exceedance. The event banner uses the whole approach.

The supplied IRC:73-2023 Table 5.2 values are a separate design comparison. Interpolation is labelled and no extrapolation is performed. The 1.20 m eye and 0.15 m object reference heights do not turn the planar ray test into a vertical sight-distance survey. Check IRC:80-2022, IRC:99-2018 and Motor Vehicles (Driving) Regulations 2017 Reg. 16(5) with the road authority. Enter only a verified applicable limit. Otherwise leave it null.

## 4. Setup and Run

Use a local Python environment with desktop OpenCV. These commands run from the folder containing `run_pipeline.py`. The manual path was tested on Windows with Python 3.15.0, NumPy 2.5.5, OpenCV 5.1.0.95, Matplotlib 3.11.2, pandas 3.1.2, PyYAML 6.0.5 and pytest 9.2.0.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/generate_synthetic_demo.py
pytest -v
python run_pipeline.py --mode synthetic
```

Open [the report](outputs/ojhal_audit_report.html), [demo](outputs/ojhal_demo.mp4) or [summary](outputs/summary.json). Each rerun replaces that mode's generated outputs. Field results use `outputs/field/`. Archive an earlier survey before changing its inputs.

**Field capture**

1. Use a fixed camera with the entire approach, bus ground contact, crossing, timing lines and exit visible. Record a straight, approximately planar section. Include both stopped-bus and unobstructed periods. Measure the road width, grade, timing-line coordinates and at least eight distinct controls distributed across both axes. Keep four or more independent for validation. Keep equipment and personnel outside live traffic. Arrange any physical checks in a controlled setting with appropriate authority supervision.
2. Copy the local video to `data/field_site/road.mp4`. Run the helper from the project folder.

```powershell
python scripts/annotate_site.py --video data/field_site/road.mp4 --out data/field_site/
```

3. Follow the terminal prompts. Click each surveyed point and enter X, Y and fit/val. Check the printed gates. Click four bus ground corners and both ends of the crossing line, starting on the emergence curb. Use **a/d** for single frames, **A/D** for 30 frames, **j** to jump and **Space** to mark frames. Mark the first and last stationary bus frames. Enter surveyed zones and reference line X coordinates.
4. Mark 15–25 independent vehicle timing pairs in travel order, using the same ground feature on both lines. Match their IDs to tracks. Record front ground contacts for each manual track from entry through conflict and exit, at least eight distinct frames per vehicle. Sample densely near braking and reveal. Use `--resume` to append measurements. You may also populate the CSV templates directly. Frame numbers are zero-based and timestamps must agree with video presentation times to within 3 ms.
5. Review `site_config.json`. Narrow the rectangular `bounds` to surveyed coverage. Check lanes, grade, bus-relative offset, target speeds and candidate shifts. Specify `directions` as [1], [-1] or [1, -1] with a measured passing Y for each direction. Each direction needs complete bus-present conflict-zone tracks. Add overtaking IDs as strings to `overtaking_track_ids`. Edit `bus_footprints.json` for additional half-open intervals in seconds with the same footprint. Use separate runs for different stopped footprints.
6. Enter manual totals in `manual_event_counts.json` across all observed crossing events. Categories overlap. Fill `sightline_validation.csv` with 3–4 independent checks. Each row uses obstacle centre, length, width, heading in radians, target X/Y, approach entry X, lane Y, eye setback and measured front-bumper reveal distance. Use zero setback for an eye-position measurement. Set the entry far enough back to observe the obstruction.
7. Run the field audit. For a privacy-protected export use the second command instead. It heavily blurs the entire camera view before adding metric overlays, covering untracked people as well as vehicles. Review any clip before sharing. Source files remain local and unchanged.

```powershell
python run_pipeline.py --mode field
python run_pipeline.py --mode field --privacy-blur
```

For optional automation, install `pip install -r requirements-vision.txt` in an environment compatible with PyTorch. Supply trusted local YOLOv8n weights and run `python run_pipeline.py --mode field --backend auto_yolo --weights yolov8n.pt --privacy-blur`. Missing weights or dependencies select the verified CSV adapter. The automatic path uses bottom-centre ground proxies and ByteTrack IDs. Match validation and overtaking IDs to that run. No model downloads are requested by the pipeline. Network access is unnecessary for the manual audit after setup.

## 5. Data, Components, and Cost

A reusable tripod, tape or wheel, power bank and existing phone/laptop are budgeted separately at INR 3,000–7,000. Edit [unit rates and illustrative quantities](data/pwd_sor_rates.yaml) for the local schedule and actual design. Reference rates are rounded from the [Puducherry PWD 2024–25 regional schedule](https://pwd.py.gov.in/sites/default/files/psr-2024-25-puducherry-region.pdf).

| Item | Unit | INR | Basis |
|---|---|---:|---|
| 90 cm triangular retroreflective sign installed | each | 7,166 | Puducherry PWD |
| Hot-applied thermoplastic | m² | 745 | Puducherry PWD |
| Transverse rumble strips | set | 12,000 | Planning estimate |
| Raised trapezoidal speed table | each | 85,000 | Planning estimate |
| Recessed lay-by paving | m² | 1,900 | Planning estimate |
| Waiting pad | m² | 1,500 | Planning estimate |
| Pedestrian railing | m | 2,500 | Planning estimate |

Planning estimates require local state SOR verification. Quantities exclude land, drainage, utilities and maintenance. The kit is excluded from civil totals.

## 6. Results and Known Failure Modes

**SYNTHETIC VERIFICATION DATA - NOT FIELD EVIDENCE**

| Check | Verification result |
|---|---|
| Held-out RMSE / max / longitudinal scale | 0.146 m / 0.161 m / 0.204% |
| Timed passes / MAE / signed bias / max / RMSE | 15 / 0.00000159 / +0.00000159 / 0.00000182 / 0.00000160 km/h |
| Simulated physical checks / MAE | 4 / 0.153 m |
| Conflict-zone V85, absent / stopped | 62.0 / 50.0 km/h |
| Passing car, stopped bus | 2.75 m reveal, 62.81 m SSD, −60.06 m margin at 50 km/h |
| Longest clear +X approach | ≥85.08 m, insufficient coverage to classify |

| Category | Observed | Accepted | Excluded | Rate |
|---|---:|---:|---:|---:|
| Unobstructed | 5 | 5 | 0 | 0% |
| Bus present | 10 | 10 | 0 | 0% |
| Overtaking | 5 | 5 | 0 | 0% |
| Motorcycles | 4 | 4 | 0 | 0% |

The [full stress matrix](outputs/scenarios.csv) varies bus position by −15, 0 and +15 m, encroachment by 0 and 1 m, modes A/B and single/double buses with a 1.5 m gap. Scenario 9 is nominal. All 24 scenarios per candidate were retained in this fixture. The model uses a 26 m forward shift, 3 m recess for the integrated case and a hypothetical 30 km/h target for calming.

| Candidate | Nominal m | Worst m | Deficits | Indeterminate | INR | Screening |
|---|---:|---:|---:|---:|---:|---|
| Baseline | −60.06 | −62.81 | 22/24 | 0 | 0 | REJECTED |
| Farside and signs | ≥37.19 | −62.81 | 18/24 | 0 | 23,272 | RESIDUAL_DEFICIT |
| Calming only | −28.20 | −30.95 | 20/24 | 0 | 109,000 | REJECTED |
| Integrated | ≥69.05 | −30.20 | 12/24 | 0 | 404,272 | RESIDUAL_DEFICIT |

The fixture uses known projected contacts. Its errors exercise rounding, calibration and sampling. They do not estimate real detector performance. Counts describe a fixed set of geometries and cannot estimate crash probabilities. Single-plane assumptions fail on crests and curves. Night glare, severe occlusion, changing camera pose, sparse tracks and identity switches can distort estimates. A bounding-box contact is only a proxy for the bumper. The stress model uses a point trajectory, static rectangles and a fixed approach speed per candidate. It does not validate vehicle swept paths, pedestrian behaviour or construction feasibility. Actual speed changes and implementation depend on the road authority. No result certifies a road or predicts casualty reduction.

Synthetic reference times now come from the exact constant-speed section of the motion law. The former whole-frame rounding of the two reference timestamps produced +0.869 km/h bias over the 14 m segment. The tracker already interpolated its crossings. Fractional frame indices now use the neighbouring video timestamps. An integer field mark still refers to the exact selected frame. The smaller error tightens the model uncertainty band. All 12 integrated deficits occur in Mode B, divided equally between single and double buses.

**PUBLIC INDIAN MIXED-TRAFFIC TRAJECTORY BENCHMARK (URBAN/UAV DOMAIN TRANSFER TEST - NOT RURAL TWO-LANE FIELD SITE)**

To reproduce the public transfer test, install the current requirements including openpyxl, then run these commands from the project root.

```powershell
python scripts/fetch_public_indian_data.py
python scripts/run_public_benchmark.py
```

The fetcher lists both Zenodo records and verifies the [Chennai release by Md Shafiul Azam](https://doi.org/10.5281/zenodo.18341896) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its two Excel workbooks and dictionary total 12.55 MB. The [manifest](data/public_indian_benchmark/dataset_manifest.json) pins filenames and SHA-256 checksums. Exclude `data/public_indian_benchmark/raw/` from submission archives. A Git archive omits the ignored files. The benchmark can then run offline after fetching. It keeps the two recording clocks separate, converts reconstructed velocities to km/h and evaluates hypothetical pedestrian locations on observed vehicle paths. See the [technical report](outputs/public_indian_benchmark/public_indian_benchmark_report.html) and [scenario table](outputs/public_indian_benchmark/benchmark_scenarios.csv) for the unflagged analysis and the sensitivity check with adjusted positions.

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
