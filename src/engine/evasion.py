"""Démonstration d'évasion (travail de Sara) sur un vrai bytecode.

L'attaquant ajoute du code mort (jamais exécuté) choisi par l'attaque gloutonne de Sara
(src/attacks/contracts.py), on reconstruit le VRAI bytecode modifié
(src/attacks/bytecode.py), puis on le repasse dans l'extraction de production.
"""
import numpy as np
import pandas as pd

from src.attacks.bytecode import append_dead_code
from src.attacks.contracts import evasion_path, evasion_path_counts
from src.engine.contracts import bundle, cnt_cols, features, op_cols, scores

GAS_PER_BYTE = 200        # coût de stockage du code au déploiement
GWEI = 20                 # prix du gas supposé (comme dans le notebook de Sara)


def attack(bytecode: str, target: str = "base", max_budget: float = 0.05) -> dict:
    """Attaque gloutonne boîte noire contre `target` (base | robust | mono)."""
    freq, cnt, n = features(bytecode)
    if target in ("base", "robust"):
        cols = op_cols()
        x = pd.Series(freq.iloc[0].to_numpy(), index=cols)
        budgets, path, counts = evasion_path(x, bundle(target)["model"], cols, cols, n,
                                             max_budget=max_budget)
        orig = np.round(x.to_numpy() * n)
        names = [c.removeprefix("op_") for c in cols]
    elif target == "mono":
        orig = cnt.iloc[0].to_numpy()
        budgets, path, counts = evasion_path_counts(orig, bundle("mono")["model"], cnt_cols(),
                                                    max_budget=max_budget)
        names = [c.removeprefix("cnt_") for c in cnt_cols()]
    else:
        raise ValueError("target doit valoir base, robust ou mono")

    added = {op: int(v) for op, v in zip(names, counts - orig) if v > 0}
    code1 = append_dead_code(bytecode, added) if added else bytecode
    f1, c1, n1 = features(code1)
    extra = (len(code1) - len(bytecode)) // 2
    return {"target": target, "added": added, "bytecode_after": code1,
            "bytes_added": extra, "bytes_before": len(bytecode.removeprefix("0x")) // 2,
            "instr_added": int(sum(added.values())), "n_instr": n,
            "cost_eth": extra * GAS_PER_BYTE * GWEI * 1e-9,
            "before": scores(freq, cnt), "after": scores(f1, c1),
            "path": pd.DataFrame({"budget": budgets, "score": path})}
