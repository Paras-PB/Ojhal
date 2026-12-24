"""Build the lightweight release only after both working and extracted copies pass."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ROOT, read_json
from src.geometry import A, B
from src.master_report import results

HEADINGS = (
    "Theme and Problem",
    "Solution Overview",
    "How It Works",
    "Setup and Run",
    "Data, Components, and Cost",
    "Results and Known Failure Modes",
    "Demo Video and Pitch Deck",
    "Team",
)
START, END = "<!-- public-results -->", "<!-- end-public-results -->"
EXCLUDE = {
    ".git",
    ".venv",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "dist",
    "raw",
    "node_modules",
}
STATUS = {"IMPROVED", "RESIDUAL_DEFICIT", "INDETERMINATE", "REJECTED"}


def tests(folder):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    subprocess.run([sys.executable, "-m", "pytest", "-v"], cwd=folder, env=env, check=True)


def public_results(reports):
    lines = [
        "**Public Indian benchmarks**",
        "",
        "The following counts describe modelled visibility at hypothetical pedestrian positions. Each mode lists deficit / no deficit / indeterminate / limited field of view. A passing vehicle can appear in multiple episodes.",
        "",
        "| Urban site | Tracks | Episodes | Passes | Mode A | Mode B | Passing V85 (km/h) |",
        "|---|---:|---:|---:|---|---|---:|",
    ]
    for key, name in [("chennai", "Chennai"), ("del2", "DEL2 main band")]:
        r = reports[key]
        e = r["clean"] if key == "chennai" else r["events"]
        v = r["passing_v85_kmh"] if key == "chennai" else r["scenario"]["speed_kmh"]

        def counts(mode):
            return " / ".join(
                str(e["counts"][mode][s])
                for s in ("DEFICIT", "NO_DEFICIT", "INDETERMINATE", "INDETERMINATE_FOV_LIMITED")
            )

        lines.append(
            f"| {name} | {r['trajectories']:,} | {len(e['episodes'])} | {len(e['passes'])} | {counts(A)} | {counts(B)} | {v:.2f} |"
        )
    h = reports["nh65"]
    a = h["validation"]["aligned"]
    p = h["profiles"][0]
    c = reports["crashes"]
    d = c["source_rows"]
    lines.extend(
        [
            "",
            "[Chennai](https://doi.org/10.5281/zenodo.18341896) is a six-lane urban arterial. The [detailed report](outputs/public_indian_benchmark/public_indian_benchmark_report.html) compares unflagged and adjusted records. [DEL2](https://doi.org/10.5281/zenodo.17745348) is an urban three-lane UAV midblock in the National Capital Region. Its sampled vehicle envelope is a proxy for width. The prefix can bias speed and fleet composition. The replay shows reconstructed vehicle motion with hypothetical pedestrian targets.",
            "",
            f"[NH-65, Sangareddy](https://doi.org/10.5281/zenodo.20398272) links [v2 laps](https://doi.org/10.5281/zenodo.21343860) and a [v1 work-zone sample](https://doi.org/10.5281/zenodo.20398273). After fitting a single clock lag per pair on the same speed data, {a['n']} UAV minus V-Box comparisons give MAE {a['mae_kmh']:.3f}, bias {a['bias_kmh']:+.3f}, RMSE {a['rmse_kmh']:.3f} and maximum absolute error {a['max_error_kmh']:.3f} km/h. Equal-start MAE was {h['validation']['equal_start']['mae_kmh']:.2f} km/h. The {p['count']} work-zone vehicles average {p['mean_kmh']:.2f} km/h with V85 {p['v85_kmh']:.2f} km/h. Commercial vehicles stand in for large occluders. {h['video']}",
            "",
            f"[Four national highway projects](https://doi.org/10.5281/zenodo.16946653) contain {d['rows']:,} rows, including {c['duplicate_rows']:,} exact repeats beyond the first. Of {d['severe']:,} fatal or grievous rows, "
            + ", ".join(
                f"{k.lower()} accounts for {d['shares'][k]['rows']:,} ({d['shares'][k]['percent']:.2f}%)"
                for k in [
                    "Overspeed code 2",
                    "Pedestrian code 9",
                    "Bus / heavy union",
                    "Night or mist/fog",
                ]
            )
            + ". Categories overlap. There are no unique crash IDs or corridor, crossing, overtaking or junction fields. The [evidence summary](outputs/public_indian_benchmark/nhai_evidence_summary.json) gives coding references, missing values and a distinct-row comparison.",
            "",
            reports["osm"]["stamp"],
            "",
            "Road width is assumed to be 7 m. Distances follow the mapped road to the nearest connected junction. Each sheet covers 40, 50, 60 and 80 km/h. Deficits are shown below for the 50 km/h approach with the proposed calming ceiling.",
            "",
        ]
    )
    for site in reports["osm"]["sites"]:
        sweep = next(x for x in site["sweeps"] if x["speed_kmh"] == 50)
        v = sweep["candidates"][4]
        lines.append(
            f"- [{site['name']} · {site['ref']}](outputs/public_indian_benchmark/site_{site['stop_id']}.html) · {site['l_m']:.2f} m · Candidate 4 A {v['mode_A']}, B {v['mode_B']} · INR {v['cost_inr']:,} · {v['status']}"
        )
    return "\n".join(lines)


def update_readme():
    path = ROOT / "README.md"
    body = path.read_text(encoding="utf8")
    headings = re.findall(r"^## (.+)$", body, re.M)
    if headings != [f"{i}. {h}" for i, h in enumerate(HEADINGS, 1)]:
        raise ValueError("Missing or misordered Card 02 headings")
    if (
        body.count(START) != 1
        or body.count(END) != 1
        or not (body.index("## 6.") < body.index(START) < body.index(END) < body.index("## 7."))
    ):
        raise ValueError("Expected one results block in Section 6")
    updated = (
        body.split(START)[0]
        + START
        + "\n\n"
        + public_results(results())
        + "\n\n"
        + END
        + body.split(END)[1]
    )
    if updated != body:
        path.write_text(updated, encoding="utf8")


def audit(folder):
    def inspect(v):
        if isinstance(v, dict):
            if "candidate" in v and "status" in v and v["status"] not in STATUS:
                raise ValueError(f"Invalid layout status in {path}")
            for child in v.values():
                inspect(child)
        elif isinstance(v, list):
            for child in v:
                inspect(child)

    for path in folder.rglob("*"):
        if path.suffix.lower() not in {".json", ".html", ".md"}:
            continue
        if re.search(r"(?i)(?<![a-z0-9])safe(?![a-z0-9])", path.read_text(encoding="utf8")):
            raise ValueError(f"Forbidden certification in {path}")
        if path.suffix.lower() == ".json":
            inspect(read_json(path))
    page = (folder / "ojhal_master_report.html").read_text(encoding="utf8")
    for key in ("chennai", "del2", "nh65", "crashes", "osm"):
        if f'id="{key}"' not in page:
            raise ValueError(f"Missing latest report for {key}")
    for target in re.findall(r'(?:href|src)="([^"#]+)"', page):
        if not (folder / target).is_file():
            raise ValueError(f"Missing report attachment {target}")


def files():
    for base, dirs, names in os.walk(ROOT):
        parent = Path(base)
        dirs[:] = sorted(
            d for d in dirs if d not in EXCLUDE and parent / d != ROOT / "outputs/field"
        )
        for name in sorted(names):
            file = parent / name
            rel = file.relative_to(ROOT)
            if (
                file.is_symlink()
                or name.startswith(".")
                or file.suffix.lower() in {".pt", ".pyc", ".log"}
            ):
                continue
            if rel.parts[0] not in {"src", "tests", "scripts", "outputs", "data"} and name not in {
                "README.md",
                "requirements.txt",
                "requirements-vision.txt",
                "run_pipeline.py",
                "run_all_benchmarks.py",
                "pytest.ini",
            }:
                continue
            if rel.parts[:2] == ("data", "field_site") and file.suffix not in {".csv", ".json"}:
                continue
            if file.stat().st_size > 15_000_000:
                raise ValueError(f"Oversize file {rel}")
            yield file, rel


def main():
    if not shutil.which("node"):
        raise RuntimeError("Install Node.js to verify the workbench before packaging")
    tests(ROOT)
    update_readme()
    audit(ROOT / "outputs")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    final = dist / "ojhal_poc_submission.zip"
    with tempfile.TemporaryDirectory(dir=dist) as stage:
        folder = Path(stage)
        archive = folder / final.name
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for file, rel in files():
                z.write(file, Path("ojhal") / rel)
        size = archive.stat().st_size
        if size >= 35_000_000:
            raise ValueError(f"ZIP exceeds budget at {size} bytes")
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
        audit(folder / "ojhal/outputs")
        tests(folder / "ojhal")
        archive.replace(final)
        print(f"ZIP verified from clean extraction: {final} ({size:,} bytes)")


if __name__ == "__main__":
    main()
