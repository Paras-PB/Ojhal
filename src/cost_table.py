import yaml
from . import ROOT


def cost_table(summaries):
    rates = yaml.safe_load((ROOT / "data/pwd_sor_rates.yaml").read_text(encoding="utf8"))
    # Reject missing bills of quantities instead of reporting a zero-cost intervention.
    for summary in summaries:
        name = summary["candidate"]
        if name not in rates["quantities"]:
            raise ValueError(f"No bill of quantities for {name}")
        if "guardrail_m" in summary and summary["guardrail_m"] != rates["quantities"][name].get(
            "pedestrian_guardrail_per_m", 0
        ):
            raise ValueError(f"Guardrail length differs between geometry and bill for {name}")
    rows = []
    for name, quantities in rates["quantities"].items():
        for item, qty in quantities.items():
            label, unit, rate, source = rates["items"][item]
            rows.append(
                dict(
                    candidate=name,
                    item=label,
                    quantity=qty,
                    unit=unit,
                    rate_inr=rate,
                    cost_inr=qty * rate,
                    source=source,
                )
            )
    for summary in summaries:
        summary["cost_inr"] = sum(
            r["cost_inr"] for r in rows if r["candidate"] == summary["candidate"]
        )
    return rows, rates
