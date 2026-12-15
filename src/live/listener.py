import os
import time

from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from web3 import Web3

from src.common.alert import Alert, FeatureContribution
from src.common.elastic import index_alert, setup_index
from src.features.opcodes import opcode_features
from src.xai.text import to_text

load_dotenv()

w3 = Web3(Web3.HTTPProvider(os.environ.get("ETH_RPC_URL", "http://localhost:8545"), request_kwargs={"timeout": 30}))
MODEL_PATH = "models/contract-rf-code-v1.joblib"  # remplacé par le modèle de Sara
MODEL_VERSION = "contract-rf-code-v1"
BUNDLE = joblib.load(MODEL_PATH)
MODEL, FEATURES = BUNDLE["model"], BUNDLE["features"]
VOCAB = [f.removeprefix("op_") for f in FEATURES if f.startswith("op_")]
THRESHOLD = 0.5


def _features(code) -> pd.DataFrame:
    return pd.DataFrame([opcode_features(code, VOCAB)]).reindex(columns=FEATURES, fill_value=0)


def score_bytecode(code) -> float:
    """Probabilité Ponzi à partir du bytecode (sans accès réseau : testable hors ligne)."""
    return float(MODEL.predict_proba(_features(code))[0, 1])


@lru_cache(maxsize=1)
def _explainer():
    import shap
    return shap.TreeExplainer(MODEL)


def explain_bytecode(code, k: int = 5) -> list[FeatureContribution]:
    """Top-k contributions SHAP (classe Ponzi) pour un bytecode."""
    x = _features(code)
    sv = _explainer().shap_values(x)
    sv = np.asarray(sv[1] if isinstance(sv, list) else sv)
    if sv.ndim == 3:                       # (n, features, classes)
        sv = sv[..., 1]
    sv = sv.reshape(-1, len(FEATURES))[0]
    order = np.argsort(-np.abs(sv))[:k]
    return [FeatureContribution(name=FEATURES[j], value=float(x.iat[0, j]), shap=float(sv[j]))
            for j in order]


def alert_from_bytecode(code, address: str) -> Alert:
    """Score + explication SHAP + phrase pour l'analyste, au format commun."""
    p = score_bytecode(code)
    contribs = explain_bytecode(code)
    suspicious = p >= THRESHOLD
    return Alert(chain="ethereum", entity_type="contract", address=address, score=p,
                 label="suspicious" if suspicious else "normal",
                 fraud_type="ponzi" if suspicious else "unknown",
                 top_features=contribs,
                 explanation_text=to_text(contribs) if suspicious else "",
                 model_version=MODEL_VERSION)


def score_contract(address: str) -> Alert:
    code = w3.eth.get_code(Web3.to_checksum_address(address))
    if len(code) == 0:
        raise ValueError("pas de bytecode : adresse non contrat ou contrat détruit")
    return alert_from_bytecode(code, address)


_INDEX_READY = False


def publish(alert: Alert) -> bool:
    """Envoie l'alerte dans Elasticsearch. Ne fait jamais planter l'écouteur."""
    global _INDEX_READY
    try:
        if not _INDEX_READY:
            setup_index()
            _INDEX_READY = True
        index_alert(alert)
        return True
    except Exception as e:
        print(f"[elastic] alerte non indexée : {e}")
        return False


def watch(poll_seconds: int = 12):
    """Parcourt chaque nouveau bloc et score les contrats créés (tx.to == None)."""
    last = w3.eth.block_number
    while True:
        head = w3.eth.block_number
        for n in range(last + 1, head + 1):
            block = w3.eth.get_block(n, full_transactions=True)
            for tx in block.transactions:
                if tx["to"] is None:
                    rcpt = w3.eth.get_transaction_receipt(tx["hash"])
                    try:
                        alert = score_contract(rcpt["contractAddress"])
                    except ValueError:
                        continue  # contrat déjà détruit ou création échouée
                    latency = time.time() - block.timestamp
                    print(f"[bloc {n}] {alert.address} score={alert.score:.2f} "
                          f"latence={latency:.1f}s")
                    yield alert
        last = head
        time.sleep(poll_seconds)


if __name__ == "__main__":
    for alert in watch():
        publish(alert)
        if alert.label == "suspicious":
            print("ALERTE", alert.model_dump_json())
