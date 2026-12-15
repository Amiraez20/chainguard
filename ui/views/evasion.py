import altair as alt
import pandas as pd
import streamlit as st

from ui.common import GREEN, GREY, INK, RED
from ui.console_theme import header

header("Test d’évasion",
       "Comparez les scores des trois modèles de contrats lors d’un test de robustesse.",
       context="Robustesse des modèles", scene="robustesse")

EXAMPLE = "0x49c2b0b29edfabee21311e7cff3a0c67da9f035e"
TARGETS = {"base": "LightGBM X-SPIDE sans défense", "robust": "LightGBM robuste (production)",
           "mono": "Modèle monotone"}

c1, c2 = st.columns([2, 1])
src = c1.text_input("Contrat (adresse) ou bytecode", value=EXAMPLE,
                    help="Par défaut : un Ponzi du dataset X-SPIDE, celui de la démo de Sara.")
target = c2.selectbox("Le fraudeur attaque…", list(TARGETS), format_func=TARGETS.get)
budget = st.slider("Code mort ajouté au maximum (% d'instructions)", 1, 30, 5) / 100
go = st.button("Lancer l'attaque", type="primary")

if go:
    try:
        from src.engine.contracts import get_code
        from src.engine.evasion import attack
        code = src.strip()
        if len(code) <= 42:
            with st.spinner("Lecture du bytecode…"):
                code, where = get_code(code)
            if not code:
                st.error("Cette adresse n'a pas de code : ce n'est pas un contrat.")
                st.stop()
            st.caption(f"Bytecode lu depuis : {where}")
        with st.spinner("Attaque gloutonne boîte noire en cours…"):
            r = attack(code, target, budget)
    except Exception as e:
        st.error(f"{type(e).__name__} : {e}")
        st.stop()

    rows = []
    for k, name in TARGETS.items():
        b, a = r["before"][k], r["after"][k]
        rows.append({"modèle": name, "avant": b, "après": a,
                     "résultat": ("contourné" if b >= .5 > a else
                                  "détecte toujours" if a >= .5 else "ne détectait pas au départ")})
    st.markdown(f"### Résultat : {r['bytes_added']} octets de code mort ajoutés "
                f"({r['bytes_added'] / max(r['bytes_before'], 1):.1%} du contrat), "
                f"coût ≈ {r['cost_eth']:.4f} ETH")
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True, column_config={
        "avant": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
        "après": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})

    hit = r["before"][target] >= .5 > r["after"][target]
    if hit:
        st.error(f"Évasion réussie contre « {TARGETS[target]} ».")
    elif r["before"][target] < .5:
        st.info("Ce contrat n'était pas détecté par ce modèle au départ : rien à contourner.")
    else:
        st.success(f"« {TARGETS[target]} » résiste à ce budget d'attaque.")

    left, right = st.columns([3, 2])
    path = r["path"].assign(budget=lambda d: d.budget * 100)
    line = alt.Chart(path).mark_line(point=alt.OverlayMarkDef(color=RED), color=RED).encode(
        x=alt.X("budget:Q", title="code mort ajouté (% d'instructions)"),
        y=alt.Y("score:Q", title="score du modèle visé", scale=alt.Scale(domain=[0, 1])))
    rule = alt.Chart(pd.DataFrame({"y": [0.5]})).mark_rule(strokeDash=[4, 4], color=GREY).encode(y="y:Q")
    left.altair_chart((line + rule).properties(height=280, title="Score du modèle visé pendant l'attaque"),
                      use_container_width=True, theme=None)
    right.markdown("#### Instructions ajoutées")
    right.dataframe(pd.Series(r["added"], name="nombre").sort_values(ascending=False),
                    use_container_width=True)
    st.download_button("Télécharger le bytecode modifié", r["bytecode_after"], "contrat_modifie.txt")
    st.caption("L'attaque est gloutonne et en boîte noire : à chaque pas, le fraudeur essaie chaque opcode "
               "et garde celui qui fait le plus baisser le score du modèle visé. Le code est ajouté après "
               "un STOP : il n'est jamais exécuté. Coût estimé à 200 gas par octet et 20 gwei.")
