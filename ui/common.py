"""Éléments partagés par les pages de la plateforme ChainGuard."""
import os
import pathlib

import altair as alt
import pandas as pd
import requests
import streamlit as st

ROOT = pathlib.Path(__file__).resolve().parents[1]

from src.common.elastic import severity
from src.m4.elliptic import dataset_available
from ui.console_theme import RISK, SAFE, TEXT

INK = TEXT
RED, ORANGE, GOLD, GREY, GREEN = RISK, "#e08a3a", "#d9b44a", "#6f7f78", SAFE
SEVERITY = {"critical": RED, "high": ORANGE, "medium": GOLD, "low": GREY}


def verdict(score: float, label_bad: str = "Suspect", label_ok: str = "Normal"):
    """Verdict : le score est l'élément le plus visible de la page."""
    bad = score >= 0.5
    color = SEVERITY[severity(score)] if bad else GREEN
    st.markdown(
        f"<div class='cg-verdict' style='--c:{color}'>"
        f"<div class='score'>{score:.2f}</div>"
        f"<div><div class='word'>{label_bad if bad else label_ok}</div>"
        f"<div class='sub'>score de risque sur 1, sévérité {severity(score)}</div></div></div>",
        unsafe_allow_html=True)


def contributions_chart(contribs, title="Ce qui a fait monter ou baisser le score (SHAP)"):
    """Barres horizontales : rouge = pousse vers la fraude, vert = pousse vers normal."""
    df = pd.DataFrame([{"feature": c.name, "shap": c.shap, "valeur": c.value} for c in contribs])
    if df.empty:
        return
    df = df.reindex(df.shap.abs().sort_values(ascending=False).index)
    df["sens"] = df.shap.map(lambda v: "augmente le risque" if v > 0 else "diminue le risque")
    ch = alt.Chart(df).mark_bar().encode(
        x=alt.X("shap:Q", title="contribution au score"),
        y=alt.Y("feature:N", sort=list(df.feature), title=None, axis=alt.Axis(labelLimit=260)),
        color=alt.Color("sens:N", scale=alt.Scale(domain=["augmente le risque", "diminue le risque"],
                                                  range=[RED, GREEN]), legend=alt.Legend(title=None, orient="top")),
        tooltip=["feature", alt.Tooltip("valeur:Q", format=".4f"), alt.Tooltip("shap:Q", format=".3f")],
    ).properties(height=40 * len(df) + 20)
    st.markdown(f"#### {title}")
    st.altair_chart(ch, use_container_width=True, theme=None)


def publish(alert) -> str:
    """Envoie l'alerte dans Kibana ; renvoie un message d'état (ne lève jamais)."""
    try:
        from src.common.elastic import index_alert, setup_index
        setup_index()
        index_alert(alert)
        return "Alerte envoyée dans Kibana (index chainguard-alerts)."
    except Exception as e:  # ES arrêté, etc.
        return f"Alerte non envoyée : Elasticsearch ne répond pas ({type(e).__name__}). Lancer la stack Docker."


def _env_ok(name: str) -> bool:
    v = os.environ.get(name, "")
    return bool(v) and "xxx" not in v and "<" not in v


@st.cache_data(ttl=20, show_spinner=False)
def status() -> pd.DataFrame:
    """État de l'environnement, affiché sur la page d'accueil."""
    def ping(url):
        try:
            return requests.get(url, timeout=2).ok
        except requests.RequestException:
            return False
    es_url = os.environ.get("ES_URL", "http://localhost:9200")
    models = ["contract-lgbm-robust-v1", "contract-lgbm-mono-v1", "contract-lgbm-code-v1", "wallet-xgb-live-v1"]
    rows = [
        ("Clé Etherscan (.env)", _env_ok("ETHERSCAN_API_KEY"), "analyse des wallets"),
        ("Accès Ethereum Infura (.env)", _env_ok("ETH_RPC_URL"), "analyse d'une adresse en direct"),
        ("Elasticsearch", ping(es_url), "alertes, envoi vers Kibana"),
        ("Kibana", ping("http://localhost:5601/api/status"), "dashboard SOC"),
        ("Modèles contrats et wallets", all((ROOT / "models" / f"{m}.joblib").exists() for m in models),
         "toutes les analyses"),
        ("Dataset Elliptic (data/raw)", dataset_available(),
         "pages Bitcoin et Santé des modèles"),
        ("Dataset X-SPIDE (data/raw, facultatif)", (ROOT / "data/raw/xspide/dataset/depl_bytecode_list.zip").exists(),
         "contrats d'exemple sans Internet"),
    ]
    return pd.DataFrame(rows, columns=["élément", "ok", "sert à"])
