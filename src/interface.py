"""Shared offline navigation, typography and folds for generated HTML pages."""

from html import escape
from pathlib import Path

STYLE = Path(__file__).with_suffix(".css").read_text(encoding="utf8")
MARK = """<svg aria-hidden="true" viewBox="0 0 32 32" width="30" height="30">
<path fill="#214fda" d="M0 0h32v32H0z"/>
<path d="M4 25 16 6M16 26 28 7" stroke="white" stroke-width="4"/>
<path d="M10 26 23 5" stroke="white" stroke-width="1.5" stroke-dasharray="4 4"/></svg>"""


def head(title, prefix="", active="Evidence", replay=True):
    links = [
        ("Workbench", "ojhal_interactive_workbench.html"),
        ("Evidence", "ojhal_master_report.html"),
    ]
    if replay:
        links.append(("Replay", "ojhal_real_indian_demo.mp4"))
    nav = ""
    if prefix is not None:
        for label, url in links:
            state = ' aria-current="page"' if active == label else ""
            nav += f'<a href="{prefix}{url}"{state}>{label}</a>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Ojhal</title><style>{STYLE}</style></head><body>
<header class="mast"><div class="wrap"><b class="logo">{MARK}Ojhal</b>
<nav aria-label="Project">{nav}</nav></div></header>"""


def fold(label, body, opened=False):
    state = " open" if opened else ""
    return f"<details{state}><summary>{escape(label)}</summary>{body}</details>"


def facts(items):
    return (
        '<dl class="facts">'
        + "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(str(v))}</dd></div>" for k, v in items)
        + "</dl>"
    )
