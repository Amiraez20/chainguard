"""Identité visuelle de la plateforme : console d'investigation blockchain."""
from html import escape
from pathlib import Path

import altair as alt
import streamlit as st

CONSOLE_CSS = Path(__file__).with_name("console.css")

BG, SURFACE, LINE = "#090909", "#11100e", "#332b1d"
TEXT, MUTED = "#f4ecd9", "#b3aaa0"
RISK, SAFE, ACTION = "#f68977", "#83c4a0", "#d7b454"


CSS = """
@font-face { font-family: 'IBM Plex Sans'; font-weight: 400; src: url('app/static/fonts/IBMPlexSans-Regular.woff2') format('woff2'); font-display: swap; }
@font-face { font-family: 'IBM Plex Sans'; font-weight: 500; src: url('app/static/fonts/IBMPlexSans-Medium.woff2') format('woff2'); font-display: swap; }
@font-face { font-family: 'IBM Plex Sans'; font-weight: 600; src: url('app/static/fonts/IBMPlexSans-SemiBold.woff2') format('woff2'); font-display: swap; }
@font-face { font-family: 'IBM Plex Sans Condensed'; font-weight: 600; src: url('app/static/fonts/IBMPlexSansCondensed-SemiBold.woff2') format('woff2'); font-display: swap; }
@font-face { font-family: 'IBM Plex Sans Condensed'; font-weight: 700; src: url('app/static/fonts/IBMPlexSansCondensed-Bold.woff2') format('woff2'); font-display: swap; }
@font-face { font-family: 'IBM Plex Mono'; font-weight: 400; src: url('app/static/fonts/IBMPlexMono-Regular.woff2') format('woff2'); font-display: swap; }

"""


def apply():
    st.html(f"<style>{CSS}\n{CONSOLE_CSS.read_text(encoding='utf-8')}</style>")


def header(title: str, intro: str = "", *, context: str = "", scene: str = "ledger"):
    eyebrow = f"<div class='cg-context'>{escape(context)}</div>" if context else ""
    description = f"<p>{escape(intro)}</p>" if intro else ""
    coin = (
        "<div class='cg-scene' aria-hidden='true'><div class='cg-coin'>"
        "<i>&#8383;</i><i></i></div></div>"
        if scene == "bitcoin" else ""
    )
    st.html(
        f"<section class='cg-head cg-{escape(scene)}'>"
        f"<div class='cg-head-copy'>{eyebrow}<h1>{escape(title)}</h1>{description}</div>"
        f"{coin}</section>"
    )


@alt.theme.register("chainguard", enable=True)
def _altair_theme():
    axis = {"labelColor": MUTED, "titleColor": MUTED, "gridColor": LINE, "domainColor": LINE,
            "tickColor": LINE, "labelFont": "IBM Plex Sans", "titleFont": "IBM Plex Sans",
            "titleFontWeight": 500}
    return alt.theme.ThemeConfig({"config": {
        "background": "transparent", "view": {"stroke": None},
        "axis": axis, "legend": {"labelColor": MUTED, "titleColor": MUTED, "labelFont": "IBM Plex Sans"},
        "title": {"color": TEXT, "font": "IBM Plex Sans Condensed", "fontSize": 15, "anchor": "start"},
        "range": {"category": [SAFE, ACTION, RISK, MUTED, "#c7b38a"]},
    }})
