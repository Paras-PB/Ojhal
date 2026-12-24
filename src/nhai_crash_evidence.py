"""Count source rows, never infer missing corridor or manoeuvre fields."""

import pandas as pd
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from .datasets import verified, CRASH, OUT
from . import write_json

CORRIDORS = {
    "Pune–Solapur NH-9": 2804,
    "Barwa Adda–Panagarh NH-2": 3710,
    "Chengapally–Walayar": 422,
    "Nagpur region": 1180,
}
SEVERITY = {1: "Fatal", 2: "Grievous", 3: "Minor", 4: "No injury"}


def stats(d):
    sev = d.Accident_Severity_C
    serious = d[sev.isin([1, 2])]
    both = serious[["Vehicle_Type_Involved_J_V1", "Vehicle_Type_Involved_J_V2"]]
    clock = pd.to_datetime(serious.Time_of_Accident, format="%H:%M", errors="coerce")
    night = (clock.dt.hour >= 18) | (clock.dt.hour < 6)
    fog = serious.Weather_Conditions_H.eq(2)
    indicators = {
        "Overspeed code 2": serious.Causes_D.eq(2),
        "Pedestrian code 9": both.eq(9).any(axis=1),
        "Bus or minibus": both.isin([3, 4]).any(axis=1),
        "Truck or multi-axle": both.isin([5, 15]).any(axis=1),
        "Bus / heavy union": both.isin([3, 4, 5, 15]).any(axis=1),
        "18:00–05:59": night,
        "Mist or fog": fog,
        "Night or mist/fog": night | fog,
    }
    return dict(
        rows=len(d),
        severity={k: int((sev == i).sum()) for i, k in SEVERITY.items()},
        severe=len(serious),
        invalid_serious_times=int(clock.isna().sum()),
        missing_v2_serious=int(both.iloc[:, 1].isna().sum()),
        shares={
            k: dict(rows=int(v.sum()), percent=100 * int(v.sum()) / len(serious))
            for k, v in indicators.items()
        },
    )


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(verified("ETP_4_New_Data_Accidents.csv"))
    if not d.Accident_Severity_C.isin(SEVERITY).all():
        raise ValueError("Unexpected severity code")
    first = d.iloc[: len(d) // 2].reset_index(drop=True)
    last = d.iloc[len(d) // 2 :].reset_index(drop=True)
    matched = (first.fillna(-1) == last.fillna(-1)).all(axis=1)
    notes = (
        "Corridor counts are record metadata only. Accident_Location_A encodes urban/rural. "
        "No corridor or crash ID, crossing, intersection or overtaking column. No per-corridor severity assignment. "
        "Shares use all fatal + grievous rows as denominator. Missing second vehicles are unknown. "
        "Either vehicle field counts once per row. Bus codes 3/4, truck/MAV 5/15. "
        "18:00–05:59 is a clock proxy, weather 2 is mist/fog. No visibility measurement. "
        "Overspeed uses Causes_D=2 from the authors' earlier Indian highway coding scheme. "
        "Categories overlap. Repeated records prevent treating row counts as unique crashes."
    )
    r = dict(
        stamp=CRASH,
        doi="10.5281/zenodo.16946653",
        license="CC BY 4.0",
        codebooks=[
            "https://doi.org/10.1016/j.mex.2025.103728",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC10787871/",
        ],
        reported_corridors=CORRIDORS,
        notes=notes,
        missing={k: int(v) for k, v in d.isna().sum().items()},
        duplicate_rows=int(d.duplicated().sum()),
        matching_half_pairs=int(matched.sum()),
        source_rows=stats(d),
        distinct_rows=stats(d.drop_duplicates()),
        unavailable=[
            "corridor-specific severity",
            "overtaking",
            "junction manoeuvre",
            "crossing action",
            "measured visibility",
        ],
    )
    write_json(OUT / "nhai_evidence_summary.json", r)
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.5), gridspec_kw={"width_ratios": [0.85, 1.15]})
    fig.subplots_adjust(left=0.095, right=0.97, bottom=0.23, top=0.76, wspace=0.47)
    fig.text(
        0.045,
        0.915,
        "Four highway projects    /    What the released records show",
        weight="bold",
        fontsize=19,
        color="#153746",
    )
    fig.text(
        0.045,
        0.855,
        f"{len(d):,} source rows   •   {r['duplicate_rows']:,} exact repeats beyond the first   •   {r['source_rows']['severe']:,} fatal or grievous rows",
        fontsize=12,
    )
    for ax, values, title in zip(
        axes,
        [
            r["source_rows"]["severity"],
            {k: v["percent"] for k, v in r["source_rows"]["shares"].items()},
        ],
        ["Severity · source rows", "Recorded factors · % of serious rows"],
    ):
        bars = ax.barh(list(values), list(values.values()), color="#0b827a", height=0.6)
        ax.bar_label(bars, fmt="%.1f%%" if ax is axes[1] else "%.0f", padding=6)
        ax.invert_yaxis()
        ax.set_xlim(0, max(values.values()) * 1.22)
        ax.set_xticks([])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_title(title, loc="left", weight="bold", pad=12)
    fig.text(
        0.045,
        0.135,
        "No unique crash ID or corridor field. Factors overlap. The clock window is a proxy for night. Source counts cannot establish causal effects.",
        fontsize=10,
    )
    fig.text(0.045, 0.06, CRASH, fontsize=8.4, color="#9d412c", weight="bold")
    fig.savefig(OUT / "fig_nhai_crash_evidence.png", dpi=300)
    plt.close(fig)
    return r
