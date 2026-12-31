import yaml
from . import ROOT


def cost_table(summaries):
    rates = yaml.safe_load((ROOT / "data/pwd_sor_rates.yaml").read_text(encoding="utf8"))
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
