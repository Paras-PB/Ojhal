"""Rebuild the audit bundle offline. Use --fetch to populate missing source files first."""

import argparse, sys, subprocess
from src import ROOT
from src import del2_benchmark, nh65_benchmark, nhai_crash_evidence, rural_corridor_audit
from src import workbench_generator, real_replay_visualizer, master_report
from src.datasets import OUT
from scripts import run_public_benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    def script(name, *args):
        subprocess.run([sys.executable, str(ROOT / name), *args], cwd=ROOT, check=True)

    if args.fetch:
        for file in ["fetch_public_indian_data.py", "fetch_osm_rural_sites.py"]:
            try:
                script("scripts/" + file)
            except subprocess.CalledProcessError as exc:
                print("Fetch issue", exc)
    script("scripts/generate_synthetic_demo.py")
    script("run_pipeline.py", "--mode", "synthetic")
    checks = {
        "chennai": run_public_benchmark.main,
        "del2": del2_benchmark.run,
        "nh65": nh65_benchmark.run,
        "crashes": nhai_crash_evidence.run,
        "osm": rural_corridor_audit.run,
    }
    reports = {}
    issues = {}
    for name, fn in checks.items():
        try:
            reports[name] = fn()
            print("Processed", name, flush=True)
        except (FileNotFoundError, OSError, ValueError, KeyError) as exc:
            issues[name] = str(exc)
            print("Unavailable", name, exc)
    workbench_generator.generate(reports)
    if "chennai" in reports or "del2" in reports:
        real_replay_visualizer.generate(reports)
    master_report.generate(reports, issues)
    print("Completed", ROOT / "outputs/ojhal_master_report.html", issues)


if __name__ == "__main__":
    main()
