"""ChainGuard — plateforme d'analyse de risque blockchain.

    streamlit run ui/app.py          (depuis la racine du dépôt) → http://localhost:8501
"""
import pathlib
import sys
import warnings

import streamlit as st
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
warnings.filterwarnings("ignore")

st.set_page_config(page_title="ChainGuard | Investigation blockchain", page_icon=str(ROOT / "ui/assets/favicon.png"), layout="wide")

from ui import console_theme  # noqa: E402

console_theme.apply()

sections = {
    "": [st.Page("views/accueil.py", title="Vue d’ensemble", icon=":material/space_dashboard:", default=True)],
    "Investigation": [
        st.Page("views/analyse.py", title="Analyse Ethereum", icon=":material/search:"),
        st.Page("views/bitcoin.py", title="Explorateur Bitcoin", icon=":material/currency_bitcoin:"),
        st.Page("views/evasion.py", title="Robustesse", icon=":material/shield:"),
    ],
    "Supervision": [
        st.Page("views/alertes.py", title="Journal des alertes", icon=":material/notifications_active:"),
        st.Page("views/sante.py", title="Dérive des modèles", icon=":material/monitor_heart:"),
    ],
}
current = st.navigation(sections, position="hidden")
with st.sidebar:
    st.html("<div class='cg-identity'><span>CG</span><strong>ChainGuard</strong></div>")
    for heading, pages in sections.items():
        if heading:
            st.html(f"<div class='cg-nav-group'>{heading}</div>")
        for page in pages:
            st.page_link(page)
current.run()
