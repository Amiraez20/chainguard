import altair as alt
import pandas as pd
import streamlit as st

from src.m4.elliptic import dataset_available
from ui.common import GOLD, GREEN, GREY, RED
from ui.console_theme import header

header("Santé des modèles",
       "Suivez la dérive des caractéristiques et des scores au fil des périodes Elliptic.",
       context="Suivi du modèle Bitcoin", scene="monitoring")
st.markdown("""

- **taux d'alertes** : le modèle lève-t-il soudain beaucoup moins (ou plus) d'alertes qu'à la fin de l'entraînement ?
- **PSI des données** : les transactions qui arrivent ressemblent-elles encore à celles de l'entraînement ?
- **PSI des scores** : le modèle répond-il encore comme avant ?

Le **F1**, qui exige les labels, n'est affiché que pour vérifier après coup si ces signaux avaient raison.
""")

if not dataset_available():
    st.error("Dataset Elliptic absent de data/raw/elliptic : voir README_M4.md.")
    st.stop()


@st.cache_data(show_spinner="Calcul des signaux de dérive période par période…")
def compute():
    from src.engine.bitcoin import data
    from src.engine.health import monitor
    E, clf, scores, _ = data()
    return monitor(E.df, E.feat_cols, scores.loc[E.df.txId].to_numpy(), clf.feature_importances_)


h = compute()
st.markdown("### Modèle surveillé : btc-xgb-v1, Bitcoin, entraîné sur les périodes 1 à 34")

strong = h[h.etat == "dérive forte"]
broken = h[(h.f1 < 0.5) & (h.n_illicites >= 6)]
c1, c2, c3 = st.columns(3)
c1.metric("Périodes en alarme forte", f"{len(strong)} / {len(h)}")
c2.metric("Première alarme forte", "aucune" if strong.empty else str(strong.periode.iat[0]))
c3.metric("Premier F1 < 0,5 avec ≥ 6 illicites",
          "aucun" if broken.empty else str(broken.periode.iat[0]))
st.caption("Une alarme signale un changement de distribution. Le F1 mesure séparément la qualité de détection.")

etat_color = alt.Color("etat:N", scale=alt.Scale(domain=["stable", "dérive modérée", "dérive forte"],
                                                 range=[GREEN, GOLD, RED]),
                        legend=alt.Legend(orient="top", title=None))
X = alt.X("periode:O", title="période", axis=alt.Axis(labelAngle=0))
lines_ref = pd.DataFrame({"y": [1.0, 0.5, 2.0], "repère": ["référence", "seuil de chute", "seuil de pic"]})
bars = alt.Chart(h).mark_bar(opacity=.9).encode(
    x=X, y=alt.Y("ratio_alertes:Q", title="alertes ÷ référence"), color=etat_color,
    tooltip=["periode", "etat", "raison", alt.Tooltip("ratio_alertes:Q", format=".2f")])
rules = alt.Chart(lines_ref).mark_rule(strokeDash=[4, 4]).encode(
    y=alt.Y("y:Q", title="alertes ÷ référence"),
    color=alt.value(GREY), size=alt.value(1.2))
st.markdown("**Signal 1 : taux d'alertes, sans label.** 1 = comme à la fin de l'entraînement ; "
            "sous 0,5 = chute (le modèle ne voit presque plus rien). Triangle rouge : alarme de dérive forte.")
alarm = alt.Chart(h[h.etat == "dérive forte"]).mark_point(shape="triangle-down", filled=True, size=140,
                                                            color=RED, opacity=1).encode(
    x=X, y=alt.value(12), tooltip=["periode", "raison"])
st.altair_chart(alt.layer(bars, rules, alarm).properties(height=240), use_container_width=True, theme=None)

psi = h.melt("periode", ["psi_features", "psi_scores"], var_name="signal", value_name="PSI")
psi["signal"] = psi.signal.map({"psi_features": "données d'entrée", "psi_scores": "scores du modèle"})
lines = alt.Chart(psi).mark_line(point=True).encode(
    x=X, y=alt.Y("PSI:Q", title="PSI"),
    color=alt.Color("signal:N", scale=alt.Scale(range=[GREEN, "#c7b38a"]),
                    legend=alt.Legend(orient="top", title=None)))
th = alt.Chart(pd.DataFrame({"PSI": [h.seuil_features.iat[0], h.seuil_scores.iat[0]]})).mark_rule(color=GOLD, strokeDash=[4, 4]).encode(
    y=alt.Y("PSI:Q", title="PSI"))
st.markdown("**Signaux 2 et 3 : PSI calculés sans labels.** Les lignes pointillées "
            "indiquent les seuils forts calibrés avant la période 35.")
st.altair_chart(alt.layer(lines, th).properties(height=240), use_container_width=True, theme=None)

st.markdown("**Vérification après coup : F1 réel.** Il exige les labels, donc il n'est connu que des "
            "semaines plus tard en production.")
f1 = alt.Chart(h).mark_line(point=alt.OverlayMarkDef(color=RED), color=RED).encode(
    x=X, y=alt.Y("f1:Q", title="F1 classe illicite", scale=alt.Scale(domain=[0, 1])),
    tooltip=["periode", "n_illicites", alt.Tooltip("f1:Q", format=".2f")])
st.altair_chart(f1.properties(height=200), use_container_width=True, theme=None)

with st.expander("Tableau des signaux"):
    st.dataframe(h.round(3), hide_index=True, use_container_width=True)
st.caption("Référence PSI : périodes 1–26. Calibration : périodes 27–34. "
           "Le PSI des scores couvre toutes les transactions. "
           "Le taux d’alertes de référence est la médiane des périodes 31–34.")

if st.button("Publier ces signaux dans Kibana (index chainguard-monitoring)"):
    try:
        from src.engine.health import publish
        st.success(f"{publish(h)} périodes publiées.")
    except Exception as e:
        st.warning(f"Non publié : {type(e).__name__}. Elasticsearch tourne-t-il ?")
