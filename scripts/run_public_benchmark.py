"""Run only from verified local data. No automatic replacement or sample fallback."""

from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import PUBLIC, write_json
from src.public_indian_benchmark import OUT, load_data, benchmark
from src.public_report import plot, publish


def main():
    manifest, data = load_data()
    summary, rows, cars = benchmark(data, manifest)
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(OUT / "benchmark_summary.json", summary)
    pd.DataFrame(rows).assign(
        watermark=PUBLIC, doi=manifest["doi"], location=summary["location"]
    ).to_csv(OUT / "benchmark_scenarios.csv", index=False)
    plot(OUT, summary, rows, cars)
    publish(OUT, summary)
    print(PUBLIC)
    print(summary["parts"])
    print(pd.DataFrame(summary["profiles"]).to_string(index=False))
    for key in ("clean", "including_flagged"):
        print(key, summary[key]["counts"])
    print(
        pd.DataFrame(summary["candidates"])[
            ["candidate", "overall", "mode_A", "mode_B", "cost_inr", "status"]
        ].to_string(index=False)
    )
    print(OUT)
    return summary


if __name__ == "__main__":
    main()
