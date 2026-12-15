import streamlit as st

st.html("""
<section class="cg-landing">
  <div class="cg-landing-copy">
    <p class="cg-context">Console d’investigation blockchain</p>
    <h1>Enquêter sur les<br><em>transactions suspectes.</em></h1>
    <p>Analysez des wallets et contrats Ethereum, explorez les transactions Bitcoin
    d’Elliptic et suivez les alertes des modèles.</p>
  </div>
  <div class="cg-orbital" aria-hidden="true">
    <div class="cg-orbit-a"></div><div class="cg-orbit-b"></div>
    <div class="cg-orbit-c"></div><div class="cg-core"><i></i></div>
  </div>
</section>
""")

with st.container(key="cg_launch"):
    with st.form("quick_ethereum", border=False):
        field, action = st.columns([3, 2], vertical_alignment="bottom")
        address = field.text_input("Adresse Ethereum", placeholder="0x…")
        inspect = action.form_submit_button("Analyser", type="primary", icon=":material/arrow_forward:",
                                            use_container_width=True)
    if inspect:
        if address.strip():
            st.session_state.addr = address.strip()
            st.session_state.autorun = True
            st.switch_page("views/analyse.py")
        st.warning("Saisissez une adresse Ethereum.")
    st.page_link("views/bitcoin.py", label="Explorer une transaction Bitcoin", icon=":material/currency_bitcoin:")

st.markdown("### Accès à la console")
with st.container(key="cg_workspaces"):
    for icon, title, description, page in (
        ("notifications_active", "Journal des alertes", "Contrats surveillés, analyses manuelles et rejeu Bitcoin.", "alertes"),
        ("monitor_heart", "Dérive des modèles", "Évolution des scores et des caractéristiques sur Elliptic.", "sante"),
    ):
        with st.container(border=True):
            info, action = st.columns([3, 1], vertical_alignment="center")
            info.markdown(f"**{title}**")
            info.caption(description)
            action.page_link(f"views/{page}.py", label="Ouvrir", icon=f":material/{icon}:")
