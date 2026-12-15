import altair as alt
import pandas as pd
import streamlit as st

from ui.common import GREEN, RED, SEVERITY
from ui.console_theme import header

header("Alertes",
       "Filtrez les alertes issues du listener, des analyses manuelles et du rejeu Bitcoin.",
       context="Centre de supervision", scene="alertes")

ORDER = list(SEVERITY)


@st.cache_data(ttl=15, show_spinner=False)
def load(size=3000):
    from src.common.elastic import INDEX, es
    res = es.search(index=INDEX, size=size, sort=[{"timestamp": "desc"}])
    df = pd.DataFrame([h["_source"] for h in res["hits"]["hits"]])
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, format="mixed")
    return df


try:
    df = load()
except Exception as e:
    st.warning(f"Impossible de lire Elasticsearch ({type(e).__name__}). Lancer la stack Docker "
               "puis le seed M4 (voir README_M4.md).")
    st.stop()
if df.empty:
    st.info("Aucune alerte pour l'instant.")
    st.stop()

c1, c2, c3 = st.columns(3)
chains = c1.multiselect("Blockchain", sorted(df.chain.unique()), default=sorted(df.chain.unique()))
ents = c2.multiselect("Type d'entité", sorted(df.entity_type.unique()), default=sorted(df.entity_type.unique()))
sevs = c3.multiselect("Sévérité", ORDER, default=ORDER)
f = df[df.chain.isin(chains) & df.entity_type.isin(ents) & df.severity.isin(sevs)]

m = st.columns(5)
m[0].metric("Alertes", len(f))
for col, s in zip(m[1:], ORDER):
    col.metric(s, int((f.severity == s).sum()))

color = alt.Color("severity:N", scale=alt.Scale(domain=ORDER, range=list(SEVERITY.values())),
                  legend=alt.Legend(orient="top", title=None))
a, b = st.columns(2)
a.altair_chart(alt.Chart(f).mark_bar().encode(
    x=alt.X("fraud_type:N", title=None, sort="-y"), y=alt.Y("count():Q", title="alertes"), color=color
).properties(height=260, title="Par type de fraude"), use_container_width=True, theme=None)
b.altair_chart(alt.Chart(f).mark_bar().encode(
    x=alt.X("timestamp:T", timeUnit=alt.TimeUnitParams(unit="yearmonthdatehours", step=6), title=None),
    y=alt.Y("count():Q", title="alertes"), color=color
).properties(height=260, title="Dans le temps"), use_container_width=True, theme=None)

top = f.dropna(subset=["top_feature"]).top_feature.value_counts().head(10).rename_axis("feature").reset_index(name="n")
a.altair_chart(alt.Chart(top).mark_bar(color=GREEN).encode(
    x=alt.X("n:Q", title="alertes"), y=alt.Y("feature:N", sort="-x", title=None)
).properties(height=260, title="Feature qui explique le plus souvent l'alerte"), use_container_width=True, theme=None)
b.altair_chart(alt.Chart(f).mark_bar(color=RED).encode(
    x=alt.X("score:Q", bin=alt.Bin(step=0.1), title="score"), y=alt.Y("count():Q", title="alertes")
).properties(height=260, title="Distribution des scores"), use_container_width=True, theme=None)

st.markdown("### Dernières alertes")
st.dataframe(f[["timestamp", "chain", "entity_type", "address", "score", "severity", "fraud_type",
                "explanation_text"]].head(300), hide_index=True, use_container_width=True,
             column_config={"score": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})
if st.button("Rafraîchir"):
    load.clear()
    st.rerun()
