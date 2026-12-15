import json
from math import cos, sin, tau

import altair as alt
import streamlit as st

from src.m4.elliptic import dataset_available

from ui.common import contributions_chart, publish, verdict
from ui.console_theme import header

header("Explorateur Bitcoin",
       "Inspectez le score de risque, les contributions SHAP et le voisinage d’une transaction Elliptic.",
       context="Bitcoin · Elliptic", scene="bitcoin")

if not dataset_available():
    st.error("Dataset Elliptic absent de data/raw/elliptic : voir README_M4.md pour le télécharger.")
    st.stop()


@st.cache_resource(show_spinner="Chargement d'Elliptic et du modèle, une seule fois (environ 30 s)")
def load():
    from src.engine import bitcoin
    bitcoin.data()
    return bitcoin


bitcoin = load()
ex = bitcoin.examples()

def select_transaction(txid: int):
    st.session_state.tx = str(txid)
    st.session_state.active_tx = str(txid)


def open_neighbour(previous: int, neighbour: int):
    st.session_state.setdefault("btc_history", []).append(previous)
    select_transaction(neighbour)


def go_back():
    select_transaction(st.session_state.btc_history.pop())


def start_case(txid: int):
    st.session_state.btc_history = []
    select_transaction(txid)


def neighbourhood_chart(neighbours):
    count = len(neighbours)
    points = neighbours.assign(
        x=[cos(tau * i / count) for i in range(count)],
        y=[sin(tau * i / count) for i in range(count)],
        center_x=0,
        center_y=0,
        txId=neighbours.txId.astype(str),
    )
    x = alt.X("x:Q", axis=None, scale=alt.Scale(domain=[-1.22, 1.22]))
    y = alt.Y("y:Q", axis=None, scale=alt.Scale(domain=[-1.22, 1.22]))
    base = alt.Chart(points).encode(x=x, y=y)
    edges = base.mark_rule(color="#786444", opacity=.7).encode(
        x2="center_x:Q", y2="center_y:Q",
    )
    nodes = base.mark_circle(size=122, opacity=1, stroke="#191511", strokeWidth=1).encode(
        color=alt.Color("label:N", title="Label Elliptic", scale=alt.Scale(
            domain=["illicite", "licite", "inconnu"], range=["#f68977", "#83c4a0", "#a69a84"],
        )),
        tooltip=[alt.Tooltip("txId:N", title="Transaction"), "label:N",
                 alt.Tooltip("score:Q", title="Score", format=".3f")],
    )
    center = alt.Chart(alt.Data(values=[{"x": 0, "y": 0}])).mark_point(
        shape="diamond", filled=True, size=210, color="#d7b454",
    ).encode(x=x, y=y)
    return (edges + nodes + center).properties(height=290)


if pending := st.session_state.pop("btc_pending", None):
    open_neighbour(*pending)


with st.form("bitcoin_lookup"):
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    txt = c1.text_input("Identifiant de transaction", placeholder="Ex. 9580797", key="tx")
    submitted = c2.form_submit_button("Analyser", type="primary", use_container_width=True)
if submitted:
    st.session_state.active_tx = txt.strip()
    st.session_state.btc_history = []

st.markdown("### Explorer des cas du jeu de test")
labels = (
    ("Fraude détectée", "#71e9bd"),
    ("Fraude manquée", "#ff877c"),
    ("Fausse alerte", "#ffd082"),
    ("Transaction licite", "#9ab9ff"),
)
with st.container(border=True, key="cg_cases"):
    for (_, ids), (label, tone) in zip(ex.items(), labels):
        title, *examples = st.columns([2.2, 1, 1, 1], vertical_alignment="center")
        title.html(f"<div class='cg-preset' style='--tone:{tone}'>{label}</div>")
        if not ids:
            examples[0].caption("Aucun exemple")
        for col, txid in zip(examples, ids):
            col.button(str(txid), key=f"ex{txid}", use_container_width=True,
                       on_click=start_case, args=(txid,))

active_tx = st.session_state.get("active_tx", "")
if active_tx:
    try:
        txid = int(active_tx)
    except ValueError:
        st.error("Saisissez un identifiant Elliptic numérique.")
        st.stop()
    try:
        r = bitcoin.analyse_tx(txid)
    except bitcoin.TransactionNotFound as exc:
        st.error(str(exc))
        st.stop()
    result, navigation = st.columns([4, 1], vertical_alignment="center")
    result.markdown(f"### Transaction · {txid}")
    if st.session_state.get("btc_history"):
        navigation.button("Précédente", icon=":material/arrow_back:", on_click=go_back)
    a = r["alert"]
    verdict(a.score, "Activité illicite suspectée", "Aucun signe d'activité illicite")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Période ({r['split']})", f"{r['period']} / 49")
    c2.metric("Vérité (label Elliptic)", r["truth"])
    agrees = (a.label == "suspicious") == (r["truth"] == "illicite")
    assessment = "Non étiquetée" if r["truth"] == "inconnu" else "Concordant" if agrees else "Divergent"
    c3.metric("Verdict et label", assessment)
    if r["period"] >= 43 and r["truth"] == "illicite" and a.score < .5:
        st.warning("Le modèle a manqué une transaction illicite après la baisse du F1 "
                   "observée à la période 43. Consultez la page Dérive des modèles.")
    explanation, network, evidence = st.tabs(["Explication SHAP", "Graphe des voisins", "Fiche d’analyse"])
    with explanation:
        if a.explanation_text:
            st.markdown(f"**Pour l'analyste.** {a.explanation_text}")
        contributions_chart(a.top_features)
        st.caption("Elliptic anonymise les caractéristiques local_* et agg_*. "
                   "Les caractéristiques agrégées résument le voisinage.")
        if st.button("Envoyer cette alerte dans Kibana"):
            st.caption(publish(a))

    nb = r["neighbours"].sort_values("score", ascending=False)
    with network:
        st.markdown(f"#### {len(nb)} transaction(s) voisine(s)")
        if nb.empty:
            st.info("Aucun voisin direct dans le graphe Elliptic.")
        else:
            graph, details = st.columns([1, 1], gap="large")
            visible = nb.head(18)
            with graph:
                st.altair_chart(neighbourhood_chart(visible), theme=None)
                st.caption(f"Losange doré : transaction active. {len(visible)} voisins au score le plus élevé sont affichés.")
            with details:
                st.dataframe(nb, hide_index=True, column_config={
                    "score": st.column_config.ProgressColumn("Score de risque", min_value=0, max_value=1, format="%.3f"),
                    "txId": st.column_config.NumberColumn("Transaction", format="%d"),
                    "label": "Label Elliptic",
                })
                with st.form("btc_neighbour"):
                    target = st.selectbox("Ouvrir un voisin", options=nb.txId.tolist(), index=None,
                                          placeholder="Choisir un identifiant")
                    follow = st.form_submit_button("Inspecter", disabled=nb.empty)
                if follow and target is not None:
                    # Widget values can only be changed before the next form is drawn.
                    st.session_state.btc_pending = (txid, int(target))
                    st.rerun()

    with evidence:
        record = {
            "transaction": txid,
            "periode_elliptic": r["period"],
            "partition": r["split"],
            "label_elliptic": r["truth"],
            "alerte": a.model_dump(mode="json"),
            "voisins": nb.to_dict(orient="records"),
        }
        st.download_button("Télécharger la fiche JSON", json.dumps(record, ensure_ascii=False, indent=2),
                           file_name=f"chainguard-elliptic-{txid}.json", mime="application/json",
                           icon=":material/download:")
        st.json(record, expanded=False)
