"""Surveillance de la derive par fenetres temporelles sur Elliptic."""
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

PSI_MODERATE, PSI_STRONG = 0.10, 0.25
RATE_DROP, RATE_SPIKE = 0.5, 2.0


def psi(ref, cur, bins: int = 10, eps: float = 1e-4) -> float:
    """Population Stability Index, classes définies par les quantiles de la référence."""
    ref, cur = np.asarray(ref, float), np.asarray(cur, float)
    ref, cur = ref[np.isfinite(ref)], cur[np.isfinite(cur)]
    if not len(ref) or not len(cur):
        return np.nan
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        lower, upper = edges[0], edges[-1]
        edges = np.array([-np.inf, lower, np.nextafter(upper, np.inf), np.inf])
    edges[0], edges[-1] = -np.inf, np.inf
    r = np.histogram(ref, edges)[0] / len(ref) + eps
    c = np.histogram(cur, edges)[0] / max(len(cur), 1) + eps
    return float(np.sum((c - r) * np.log(c / r)))


def monitor(df: pd.DataFrame, feat_cols: list, scores: np.ndarray, importances: np.ndarray,
            ref_last: int = 34, top_k: int = 10) -> pd.DataFrame:
    """Signaux de dérive par période, référence = périodes 1..ref_last.

    `df` : toutes les transactions (étiquetées ou non) avec time_step et y.
    `scores` : score du modèle pour chaque ligne de df.
    Le taux d'alertes et le PSI n'utilisent AUCUN label ; le F1 n'est là que pour vérifier.
    """
    top = [feat_cols[i] for i in np.argsort(-np.asarray(importances))[:top_k]]
    df = df.reindex(columns=["time_step", "y", *top]).copy()
    df["y"] = df["y"].fillna(-1)
    df["_p"] = np.asarray(scores, dtype=float)
    historical = df[df.time_step <= ref_last]
    test = df[df.time_step > ref_last]
    periods = sorted(historical.time_step.unique())
    if not len(periods) or test.empty:
        raise ValueError("Periodes de reference et de suivi requises.")
    calibration_periods = periods[-min(8, len(periods) // 2):] if len(periods) > 1 else []
    calibration = historical[historical.time_step.isin(calibration_periods)]
    ref = historical[~historical.time_step.isin(calibration_periods)]

    def input_psi(window):
        return pd.Series([psi(ref[c], window[c]) for c in top]).mean()

    def score_psi(window):
        return psi(ref._p, window._p)

    def threshold(signal):
        values = [signal(window) for _, window in calibration.groupby("time_step")]
        valid = pd.Series(values, dtype=float).dropna()
        return max(PSI_STRONG, float(valid.quantile(.95))) if not valid.empty else PSI_STRONG

    feature_limit = threshold(input_psi)
    score_limit = threshold(score_psi)
    last = historical[historical.time_step.isin(periods[-4:])]
    ref_rate = float((last._p >= 0.5).groupby(last.time_step).mean().median())
    rows = []
    for t in sorted(df.time_step[df.time_step > ref_last].unique()):
        cur = df[df.time_step == t]
        lab = cur[cur.y != -1]
        rows.append({
            "periode": int(t),
            "psi_features": float(input_psi(cur)),
            "psi_scores": score_psi(cur),
            "taux_alertes": float((cur._p >= 0.5).mean()),
            "n_illicites": int((lab.y == 1).sum()),
            "f1": float(f1_score(lab.y, lab._p >= 0.5, zero_division=0)) if len(lab) else np.nan,
        })
    out = pd.DataFrame(rows)
    out["taux_ref"] = ref_rate
    out["ratio_alertes"] = out.taux_alertes / ref_rate if ref_rate > 0 else np.nan
    out["seuil_features"] = feature_limit
    out["seuil_scores"] = score_limit
    out["alarme_features"] = out.psi_features > feature_limit
    out["alarme_scores"] = out.psi_scores > score_limit
    drop = out.ratio_alertes < RATE_DROP
    spike = out.ratio_alertes > RATE_SPIKE
    out["alarme_taux"] = drop | spike
    strong = out[["alarme_features", "alarme_scores", "alarme_taux"]].any(axis=1)
    moderate = out[["psi_features", "psi_scores"]].max(axis=1) > PSI_MODERATE
    out["etat"] = np.select([strong, moderate], ["dérive forte", "dérive modérée"], "stable")
    reasons = pd.DataFrame({
        "chute des alertes": drop,
        "pic d'alertes": spike,
        "données d'entrée différentes": out.alarme_features,
        "scores différents": out.alarme_scores,
    })
    out["raison"] = reasons.apply(lambda row: ", ".join(row.index[row]), axis=1)
    return out


def publish(out: pd.DataFrame, days: int = 7) -> int:
    """Indexe les signaux de santé dans `chainguard-monitoring` (mêmes dates que le seed M4)."""
    from datetime import datetime, timedelta, timezone
    from elasticsearch import helpers
    from src.common.elastic import es
    index = "chainguard-monitoring"
    if not es.indices.exists(index=index):
        es.indices.create(index=index, mappings={"properties": {
            "timestamp": {"type": "date"}, "periode": {"type": "integer"},
            "model_version": {"type": "keyword"}, "etat": {"type": "keyword"},
            "raison": {"type": "keyword"}, "psi_features": {"type": "float"},
            "psi_scores": {"type": "float"},
            "seuil_features": {"type": "float"}, "seuil_scores": {"type": "float"},
            "alarme_features": {"type": "boolean"}, "alarme_scores": {"type": "boolean"},
            "alarme_taux": {"type": "boolean"}, "taux_alertes": {"type": "float"},
            "ratio_alertes": {"type": "float"}, "f1": {"type": "float"}}})
    t0 = datetime.now(timezone.utc) - timedelta(days=days)
    span = timedelta(days=days) / 15
    docs = [{"_index": index, "_id": f"btc-xgb-v1-{int(r.periode)}", "_source": {
        "timestamp": (t0 + span * (r.periode - 35 + 0.5)).isoformat(), "periode": int(r.periode),
        "model_version": "btc-xgb-v1", "etat": r.etat, "raison": r.raison,
        "psi_features": None if pd.isna(r.psi_features) else r.psi_features,
        "psi_scores": None if pd.isna(r.psi_scores) else r.psi_scores,
        "seuil_features": r.seuil_features, "seuil_scores": r.seuil_scores,
        "alarme_features": r.alarme_features, "alarme_scores": r.alarme_scores,
        "alarme_taux": r.alarme_taux, "taux_alertes": r.taux_alertes,
        "ratio_alertes": None if pd.isna(r.ratio_alertes) else r.ratio_alertes, "f1": None if pd.isna(r.f1) else r.f1}}
        for r in out.itertuples()]
    ok, _ = helpers.bulk(es, docs, refresh=True)
    return ok
