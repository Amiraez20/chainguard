"""Analyse d'une transaction Bitcoin d'Elliptic (module M4)."""
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
import shap

from src.common.alert import Alert, FeatureContribution
from src.m4.elliptic import load_elliptic
from src.m4.seed import MODEL_PATH, MODEL_VERSION, train_btc_model
from src.xai.text import to_text

THRESHOLD = 0.5


class TransactionNotFound(ValueError):
    """Identifiant absent du jeu de donnees Elliptic."""


@lru_cache(maxsize=1)
def data():
    """Elliptic + modèle btc-xgb-v1 + scores de toutes les transactions (calculés une fois)."""
    E = load_elliptic(compact=True)
    if MODEL_PATH.exists():
        b = joblib.load(MODEL_PATH)
        clf = b["model"]
    else:                                   # premier lancement : même XGBoost que xgb_none
        clf = train_btc_model(E)
    scores = pd.Series(clf.predict_proba(E.df[E.feat_cols])[:, 1], index=E.df.txId.values)
    deg = pd.concat([E.edges.txId1, E.edges.txId2]).value_counts()
    return E, clf, scores, deg


@lru_cache(maxsize=1)
def _explainer():
    return shap.TreeExplainer(data()[1])


def neighbours(txid: int) -> pd.DataFrame:
    E, _, scores, _ = data()
    e = E.edges
    ids = pd.concat([e.loc[e.txId1 == txid, "txId2"], e.loc[e.txId2 == txid, "txId1"]]).unique()
    lab = E.df.set_index("txId").loc[ids, "y"] if len(ids) else pd.Series(dtype=int)
    return pd.DataFrame({"txId": ids, "score": scores.loc[ids].values if len(ids) else [],
                         "label": lab.map({1: "illicite", 0: "licite", -1: "inconnu"}).values})


def analyse_tx(txid: int, k: int = 5) -> dict:
    E, _, scores, _ = data()
    row = E.df.loc[E.df.txId == txid]
    if row.empty:
        raise TransactionNotFound(f"transaction {txid} absente d'Elliptic")
    x = row[E.feat_cols]
    p = float(scores.loc[txid])
    sv = np.asarray(_explainer().shap_values(x)).reshape(-1, len(E.feat_cols))[0]
    order = np.argsort(-np.abs(sv))[:k]
    contribs = [FeatureContribution(name=E.feat_cols[j], value=float(x.iat[0, j]), shap=float(sv[j]))
                for j in order]
    y = int(row.y.iat[0])
    suspicious = p >= THRESHOLD
    alert = Alert(chain="bitcoin", entity_type="btc_tx", address=str(txid), score=round(p, 4),
                  label="suspicious" if suspicious else "normal",
                  fraud_type="illicit" if suspicious else "unknown", top_features=contribs,
                  explanation_text=to_text(contribs) if suspicious else "",
                  model_version=MODEL_VERSION)
    return {"alert": alert, "period": int(row.time_step.iat[0]),
            "truth": {1: "illicite", 0: "licite", -1: "inconnu"}[y],
            "split": "entraînement" if row.time_step.iat[0] <= 34 else "test",
            "neighbours": neighbours(txid)}


def examples(n: int = 3) -> dict:
    """Transactions de test intéressantes pour la démo (tirage fixe)."""
    E, _, scores, _ = data()
    t = E.test.assign(p=scores.loc[E.test.txId].to_numpy())
    pick = lambda d: d.txId.sample(min(n, len(d)), random_state=42).tolist() if len(d) else []
    return {"Fraude détectée (avant la période 43)": pick(t[(t.y == 1) & (t.p >= .5) & (t.time_step < 43)]),
            "Fraude manquée (après la période 43)": pick(t[(t.y == 1) & (t.p < .5) & (t.time_step >= 43)]),
            "Fausse alerte (licite signalée)": pick(t[(t.y == 0) & (t.p >= .5)]),
            "Licite, bien classée": pick(t[(t.y == 0) & (t.p < .5)])}
