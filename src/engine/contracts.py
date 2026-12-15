"""Analyse d'un contrat Ethereum avec les modèles de l'équipe.

- Extraction des opcodes : fonction de production d'Amira (src/features/opcodes.py).
- Modèles de Sara : `robust` (entraînement adversarial, recommandé en production),
  `mono` (comptes + monotonie : impossible à faire baisser en ajoutant du code), `base`
  (LightGBM X-SPIDE avant défense, gardé pour la démonstration d'évasion).
- Texte de l'alerte : gabarit d'Aya (src/xai/text.py).
"""
import os
import pathlib
import zipfile
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
import shap

from src.common.alert import Alert, FeatureContribution
from src.features.opcodes import opcode_features
from src.xai.text import LABELS, to_text

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODELS = {"base": "contract-lgbm-code-v1", "robust": "contract-lgbm-robust-v1",
          "mono": "contract-lgbm-mono-v1"}
NAMES = {"base": "LightGBM X-SPIDE (sans défense)", "robust": "LightGBM robuste (production)",
         "mono": "Modèle monotone (second avis)"}
THRESHOLD = 0.5
XSPIDE_ZIP = ROOT / "data/raw/xspide/dataset/depl_bytecode_list.zip"


@lru_cache(maxsize=None)
def bundle(key: str) -> dict:
    return joblib.load(ROOT / "models" / f"{MODELS[key]}.joblib")


def op_cols() -> list[str]:
    return bundle("base")["features"]


def cnt_cols() -> list[str]:
    return bundle("mono")["features"]


def vocab() -> list[str]:
    return [c.removeprefix("op_") for c in op_cols()]


# Libellés lisibles pour la phrase d'Aya (les clés op_* n'existent pas pour les wallets)
def _part(v: float) -> str:
    return "absente" if v == 0 else f"{v:.2%}".replace(".", ",")


for _op in vocab():
    LABELS.setdefault(f"op_{_op}", (f"part d'instructions {_op}", _part))


def features(bytecode):
    """(fréquences op_*, comptes cnt_*, n_instr) : même extraction que le listener."""
    f = opcode_features(bytecode, vocab())
    freq = pd.DataFrame([f])[op_cols()]
    cnt = pd.DataFrame(np.round(freq.to_numpy() * f["n_instr"]), columns=cnt_cols())
    return freq, cnt, int(f["n_instr"])


def scores(freq: pd.DataFrame, cnt: pd.DataFrame) -> dict:
    return {"base": float(bundle("base")["model"].predict_proba(freq)[0, 1]),
            "robust": float(bundle("robust")["model"].predict_proba(freq[bundle("robust")["features"]])[0, 1]),
            "mono": float(bundle("mono")["model"].predict_proba(cnt)[0, 1])}


@lru_cache(maxsize=1)
def _explainer():
    return shap.TreeExplainer(bundle("robust")["model"])


def explain(freq: pd.DataFrame, k: int = 5) -> list[FeatureContribution]:
    cols = bundle("robust")["features"]
    sv = np.asarray(_explainer().shap_values(freq[cols]))
    if sv.ndim == 3:                       # certaines versions : (n, features, classes)
        sv = sv[..., 1]
    sv = sv.reshape(-1, len(cols))[0]
    order = np.argsort(-np.abs(sv))[:k]
    return [FeatureContribution(name=cols[j], value=float(freq.iat[0, j]), shap=float(sv[j]))
            for j in order]


# --- Récupération du bytecode -------------------------------------------------------

@lru_cache(maxsize=1)
def _xspide() -> dict:
    """Bytecodes du dataset X-SPIDE s'il est présent en local (pratique hors ligne)."""
    if not XSPIDE_ZIP.exists():
        return {}
    z = zipfile.ZipFile(XSPIDE_ZIP)
    df = pd.read_csv(z.open("depl_bytecode_list.csv"))
    return dict(zip(df["address"].str.lower(), df["depl_bytecode"]))


@lru_cache(maxsize=1)
def _w3():
    from web3 import Web3
    url = os.environ.get("ETH_RPC_URL", "")
    if not url or "<" in url:
        return None
    return Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 20}))


def get_code(address: str):
    """Renvoie (bytecode_hex ou '', source). '' = pas de code = wallet (EOA)."""
    addr = address.lower()
    if addr in _xspide():
        return _xspide()[addr], "dataset X-SPIDE (local)"
    w3 = _w3()
    if w3 is None:
        raise RuntimeError("ETH_RPC_URL absent du fichier .env : impossible d'interroger Ethereum.")
    from web3 import Web3
    code = w3.eth.get_code(Web3.to_checksum_address(address))
    return ("0x" + bytes(code).hex()) if len(code) else "", "Ethereum mainnet (Infura)"


# --- Analyse complète -----------------------------------------------------------------

def analyse_bytecode(bytecode: str, address: str = "bytecode collé") -> dict:
    freq, cnt, n = features(bytecode)
    s = scores(freq, cnt)
    contribs = explain(freq)
    p = s["robust"]
    suspicious = p >= THRESHOLD
    alert = Alert(chain="ethereum", entity_type="contract", address=address, score=round(p, 4),
                  label="suspicious" if suspicious else "normal",
                  fraud_type="ponzi" if suspicious else "unknown",
                  top_features=contribs,
                  explanation_text=to_text(contribs) if suspicious else "",
                  model_version=MODELS["robust"])
    return {"alert": alert, "scores": s, "n_instr": n, "bytes": len(bytecode.removeprefix("0x")) // 2,
            "second_opinion": s["mono"] >= THRESHOLD}
