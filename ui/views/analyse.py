import pandas as pd
import streamlit as st

from ui.common import contributions_chart, publish, verdict
from ui.console_theme import header

header("Analyser une adresse",
       "Évaluez un wallet ou un smart contract Ethereum, ou soumettez du bytecode pour une analyse hors ligne.",
       context="Ethereum", scene="ethereum")

EXAMPLE = "0x49c2b0b29edfabee21311e7cff3a0c67da9f035e"   # Ponzi du dataset X-SPIDE (démo de Sara)

mode = st.segmented_control("Entrée", ["Adresse Ethereum", "Bytecode collé (hors ligne)"],
                            default="Adresse Ethereum")
if mode == "Bytecode collé (hors ligne)":
    code_in = st.text_area("Bytecode déployé (hex)", placeholder="0x6080604052…", height=120)
    addr = None
else:
    addr = st.text_input("Adresse", value=st.session_state.get("addr", ""), placeholder="0x…")
    st.caption(f"Exemple : un Ponzi connu du dataset X-SPIDE, `{EXAMPLE}`")
    code_in = None
send = st.toggle("Envoyer le résultat dans Kibana", value=True)
go = st.button("Analyser", type="primary") or st.session_state.pop("autorun", False)


def show_contract(r):
    a = r["alert"]
    verdict(a.score, "Ponzi suspecté", "Aucun signe de Ponzi")
    c1, c2, c3 = st.columns(3)
    c1.metric("Taille du code", f"{r['bytes']:,} octets".replace(",", " "))
    c2.metric("Instructions", f"{r['n_instr']:,}".replace(",", " "))
    c3.metric("Modèle de décision", "LightGBM robuste")
    if a.explanation_text:
        st.markdown(f"**Pour l'analyste.** {a.explanation_text}")
    s = r["scores"]
    st.markdown("#### Avis des trois modèles de contrats")
    st.dataframe(pd.DataFrame({
        "Modèle": ["LightGBM robuste (décision)", "Modèle monotone (second avis)",
                   "LightGBM X-SPIDE sans défense (référence)"],
        "Score": [s["robust"], s["mono"], s["base"]],
        "Verdict": ["Ponzi" if v >= .5 else "normal" for v in (s["robust"], s["mono"], s["base"])],
    }), hide_index=True, use_container_width=True,
        column_config={"Score": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})
    if s["robust"] < .5 <= s["mono"]:
        st.warning("Le modèle monotone, que l'ajout de code ne peut pas tromper, voit un Ponzi alors que le "
                   "modèle de décision non. C'est le profil d'un contrat camouflé : à vérifier. Le modèle "
                   "monotone fait aussi plus de fausses alertes (précision 0,38).")
    contributions_chart(a.top_features)


def show_wallet(a):
    verdict(a.score, "Wallet suspect", "Wallet normal")
    if a.explanation_text:
        st.markdown(f"**Pour l'analyste.** {a.explanation_text}")
    st.caption("Modèle des wallets (wallet-xgb-live-v1), calculé sur l'historique Etherscan de l'adresse.")
    contributions_chart(a.top_features)


if go:
    try:
        if code_in:
            from src.engine.contracts import analyse_bytecode
            with st.spinner("Extraction des opcodes et calcul du score"):
                r = analyse_bytecode(code_in.strip())
            st.caption("Source : bytecode collé")
            show_contract(r)
            alert = r["alert"]
        elif addr:
            from web3 import Web3
            if not Web3.is_address(addr.strip()):
                st.error("Adresse invalide : une adresse Ethereum fait 40 caractères hexadécimaux après 0x.")
                st.stop()
            from src.engine.contracts import analyse_bytecode, get_code
            with st.spinner("Lecture de l'adresse sur Ethereum"):
                code, source = get_code(addr.strip())
            if code:
                st.caption(f"Type détecté : smart contract. Source du bytecode : {source}.")
                with st.spinner("Extraction des opcodes et calcul du score"):
                    r = analyse_bytecode(code, addr.strip())
                show_contract(r)
                alert = r["alert"]
            else:
                st.caption("Type détecté : wallet (aucun code à cette adresse).")
                from src.models.wallet import score_wallet
                with st.spinner("Lecture de l'historique Etherscan et calcul du score"):
                    alert = score_wallet(Web3.to_checksum_address(addr.strip()))
                show_wallet(alert)
        else:
            st.info("Saisissez une adresse ou collez un bytecode, puis lancez l'analyse.")
            st.stop()
        if send:
            st.caption(publish(alert))
        with st.expander("Alerte au format commun (JSON)"):
            st.json(alert.model_dump(mode="json"))
    except KeyError as e:
        st.error(f"Variable absente du fichier .env : {e}. L'accueil indique ce qui manque.")
    except (RuntimeError, ValueError) as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"Analyse interrompue ({type(e).__name__}) : {e}")
