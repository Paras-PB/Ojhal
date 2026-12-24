"""Shared offline navigation, typography and folds for generated HTML pages."""

from base64 import b64encode
from html import escape
from pathlib import Path

FONTS = Path(__file__).parent / "fonts"
FONT = b64encode((FONTS / "plex.woff2").read_bytes()).decode("ascii")
LICENSE = (FONTS / "OFL.txt").read_text(encoding="utf8")
STYLE = (
    "/* "
    + LICENSE
    + " */\n"
    + "@font-face{font-family:Plex;src:url(data:font/woff2;base64,"
    + FONT
    + ") format('woff2');font-weight:400 700;font-display:swap}\n"
    + Path(__file__).with_suffix(".css").read_text(encoding="utf8")
)
MARK = """<svg aria-hidden="true" viewBox="0 0 36 32" width="35" height="32">
<path fill="#ff713d" d="M1 27 15 4h7L8 27zM15 27 29 4h6L21 27z"/>
<path d="M12 26 25 5" stroke="white" stroke-width="1.8" stroke-dasharray="4 4"/></svg>"""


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
            if label == "Workbench" and title == "Chennai trajectory benchmark":
                url += "#chennai"
            if label == "Workbench" and title == "Sight-distance audit":
                url += "#synthetic"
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
