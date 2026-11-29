"""Attaques d'évasion sur le modèle de contrats (membre 2).

Le contrat attaqué est représenté par ses comptes d'opcodes. L'attaquant ajoute du
code inatteignable : les comptes ne peuvent qu'augmenter, puis les fréquences sont
renormalisées (somme = 1), exactement comme le ferait opcode_features en production.
"""
import numpy as np
import pandas as pd

# Attaquant A1 (restreint) : opcodes « neutres » du guide. A2 (réaliste) : allowed=None.
NEUTRAL = ["op_JUMPDEST", "op_POP", "op_PUSH", "op_DUP", "op_SWAP", "op_ADD", "op_MLOAD"]


def evasion_path(x, model, features, op_cols, n_instr, max_budget=0.5,
                 step_frac=0.01, allowed=None):
    """Attaque gloutonne en boîte noire.

    À chaque pas, ajoute `step` instructions de l'opcode autorisé qui fait le plus
    baisser le score, jusqu'à max_budget * n_instr instructions ajoutées.
    Renvoie (budgets, scores, comptes finaux) : le score après chaque pas.
    """
    allowed = op_cols if allowed is None else allowed
    cand_idx = np.array([op_cols.index(c) for c in allowed])
    pos = np.array([features.index(c) for c in op_cols])      # place des op_* dans le modèle
    base = x[features].to_numpy(float)
    counts = np.round(x[op_cols].to_numpy(float) * n_instr)
    step = max(1, int(round(step_frac * n_instr)))

    def score(batch):                                          # batch : (m, 76) comptes
        X = np.tile(base, (len(batch), 1))
        X[:, pos] = batch / batch.sum(axis=1, keepdims=True)   # renormalisation
        return model.predict_proba(pd.DataFrame(X, columns=features))[:, 1]

    budgets, scores, added = [0.0], [score(counts[None])[0]], 0
    while added + step <= max_budget * n_instr:
        cand = np.repeat(counts[None], len(cand_idx), axis=0)
        cand[np.arange(len(cand_idx)), cand_idx] += step
        s = score(cand)
        k = int(np.argmin(s))
        counts, added = cand[k], added + step
        budgets.append(added / n_instr)
        scores.append(s[k])
    return np.array(budgets), np.array(scores), counts


def evasion_budget(budgets, scores, threshold=0.5):
    """Plus petit budget qui fait passer le score sous le seuil (inf si jamais)."""
    below = np.where(scores < threshold)[0]
    return budgets[below[0]] if len(below) else np.inf 

    

def evasion_path_counts(counts, model, features, max_budget=0.5, step_frac=0.01, allowed_idx=None):
    """Même attaque gloutonne, pour un modèle qui reçoit les COMPTES d'opcodes
    (pas de renormalisation). `counts` : vecteur des 76 comptes, dans l'ordre de `features`."""
    counts = np.asarray(counts, dtype=float).copy()
    n_instr = counts.sum()
    idx = np.arange(len(counts)) if allowed_idx is None else np.asarray(allowed_idx)
    step = max(1, int(round(step_frac * n_instr)))

    def score(batch):
        return model.predict_proba(pd.DataFrame(batch, columns=features))[:, 1]

    budgets, scores, added = [0.0], [score(counts[None])[0]], 0
    while added + step <= max_budget * n_instr:
        cand = np.repeat(counts[None], len(idx), axis=0)
        cand[np.arange(len(idx)), idx] += step
        s = score(cand)
        k = int(np.argmin(s))
        counts, added = cand[k], added + step
        budgets.append(added / n_instr)
        scores.append(s[k])
    return np.array(budgets), np.array(scores), counts