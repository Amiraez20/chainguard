"""Attaques d'évasion sur le modèle de wallets d'Aya (wallet-xgb-live-v1, 16 features).

L'attaquant ne peut qu'AJOUTER des transactions depuis son wallet (blockchain immuable).
Chaque attaque recalcule de façon cohérente tous les agrégats touchés, pour qu'ils
restent compatibles avec features_from_txlist (src/features/wallets.py).
"""
import numpy as np
import pandas as pd

EPS = 1e-4  # montant d'une transaction leurre, en ETH

C = dict(sent="Sent tnx", recv="Received Tnx", uniq_to="Unique Sent To Addresses",
         min_sent="min val sent", max_sent="max val sent", avg_sent="avg val sent",
         tot_sent="total Ether sent", balance="total ether balance",
         gap_sent="Avg min between sent tnx", gap_recv="Avg min between received tnx",
         span="Time Diff between first and last (Mins)")


def n_decoys(x: pd.Series, budget: float) -> int:
    """Nombre de leurres : budget x nombre total de transactions (au moins 1 si budget > 0)."""
    if budget <= 0:
        return 0
    return max(1, int(round(budget * (x[C["sent"]] + x[C["recv"]]))))


def decoy_attack(x: pd.Series, budget: float, eps: float = EPS) -> pd.Series:
    """Ajoute k envois de eps ETH vers k nouvelles adresses, répartis dans la période
    d'activité existante. Recalcule tous les agrégats concernés."""
    x = x.copy()
    k = n_decoys(x, budget)
    if k == 0:
        return x
    n = x[C["sent"]]
    if n >= 2:      # la somme des écarts entre envois est conservée, répartie sur n+k-1 écarts
        x[C["gap_sent"]] = x[C["gap_sent"]] * (n - 1) / (n + k - 1)
    else:           # pas d'envois antérieurs : leurres étalés sur toute la période
        x[C["gap_sent"]] = x[C["span"]] / max(n + k - 1, 1)
    x[C["avg_sent"]] = (x[C["avg_sent"]] * n + k * eps) / (n + k)
    x[C["min_sent"]] = min(x[C["min_sent"]], eps) if n > 0 else eps
    x[C["max_sent"]] = max(x[C["max_sent"]], eps) if n > 0 else eps
    x[C["tot_sent"]] = x[C["tot_sent"]] + k * eps
    x[C["balance"]] = x[C["balance"]] - k * eps
    x[C["sent"]] = n + k
    x[C["uniq_to"]] = x[C["uniq_to"]] + k
    return x


def stretch_attack(x: pd.Series, budget: float) -> pd.Series:
    """Étale l'activité dans le temps : durée totale et écarts multipliés par (1 + 10 x budget)."""
    x = x.copy()
    f = 1 + 10 * budget
    for c in (C["span"], C["gap_sent"], C["gap_recv"]):
        x[c] = x[c] * f
    return x


def recall_under_attack(X_fraud: pd.DataFrame, pipe, features, attack, budgets, threshold=0.5):
    """Recall sur les fraudes attaquées, pour chaque budget."""
    out = {}
    for b in budgets:
        Xa = X_fraud.apply(lambda r: attack(r, b), axis=1)
        out[b] = float((pipe.predict_proba(Xa[features])[:, 1] >= threshold).mean())
    return out