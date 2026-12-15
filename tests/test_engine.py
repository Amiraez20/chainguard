"""Tests hors ligne du moteur ChainGuard (aucun réseau, aucun dataset requis).

    python -m pytest tests -q
"""
import numpy as np
import pandas as pd
import pytest
from pyevmasm import assemble_hex

from src.common.alert import Alert
from src.engine.contracts import analyse_bytecode, features, scores
from src.engine.evasion import attack
from src.engine.health import monitor, psi

OPS = ["PUSH1 0x01", "PUSH1 0x02", "ADD", "MSTORE", "SLOAD", "SSTORE", "CALLER", "CALLVALUE",
       "JUMPDEST", "POP", "DUP1", "SWAP1", "CALL", "BALANCE", "MUL", "DIV", "GT", "LT", "EQ", "JUMPI"]


@pytest.fixture(scope="module")
def bytecode():
    rng = np.random.default_rng(0)
    return assemble_hex("\n".join(rng.choice(OPS, 800)))


def test_analyse_contract_returns_valid_alert(bytecode):
    r = analyse_bytecode(bytecode, "0xtest")
    assert isinstance(r["alert"], Alert)
    assert all(0 <= v <= 1 for v in r["scores"].values())
    assert r["alert"].score == pytest.approx(r["scores"]["robust"], abs=1e-4)
    assert len(r["alert"].top_features) == 5


def test_features_match_vocabulary(bytecode):
    freq, cnt, n = features(bytecode)
    assert freq.shape == (1, 76) and cnt.shape == (1, 76)
    assert freq.iloc[0].sum() == pytest.approx(1.0, abs=1e-6)
    assert cnt.iloc[0].sum() == pytest.approx(n, abs=76)


@pytest.mark.parametrize("target", ["base", "robust", "mono"])
def test_attack_only_appends_dead_code(bytecode, target):
    a = attack(bytecode, target, max_budget=0.05)
    assert a["bytecode_after"].startswith(bytecode)          # le code d'origine est intact
    assert a["bytes_added"] > 0


@pytest.mark.parametrize("target", ["base", "robust"])
def test_attack_lowers_unprotected_models(bytecode, target):
    a = attack(bytecode, target, max_budget=0.05)
    assert a["after"][target] <= a["before"][target] + 1e-9


@pytest.mark.parametrize("target", ["base", "robust", "mono"])
def test_monotone_model_cannot_be_lowered_by_dead_code(bytecode, target):
    """Propriété de la défense de Sara : ajouter du code ne baisse jamais le score monotone."""
    a = attack(bytecode, target, max_budget=0.10)
    assert a["after"]["mono"] >= a["before"]["mono"] - 1e-9


def test_psi_is_small_for_same_distribution_and_large_for_shift():
    rng = np.random.default_rng(1)
    ref = rng.normal(size=5000)
    assert psi(ref, rng.normal(size=5000)) < 0.05
    assert psi(ref, rng.normal(1.0, 1.0, size=5000)) > 0.25


def test_monitor_detects_alert_collapse_without_labels():
    """Le moniteur doit lever une dérive forte quand le modèle n'alerte plus, sans regarder y."""
    rng = np.random.default_rng(2)
    t = np.repeat(np.arange(25, 41), 400)
    df = pd.DataFrame({"time_step": t, "y": -1, "f0": rng.normal(size=len(t))})
    p = rng.uniform(0, 1, len(t)) * 0.3
    p[rng.random(len(t)) < 0.05] = 0.9                        # ~5 % d'alertes partout…
    p[t >= 38] = 0.1                                          # …puis plus aucune à partir de 38
    h = monitor(df, ["f0"], p, np.array([1.0]), ref_last=34)
    assert (h.loc[h.periode < 38, "etat"] != "dérive forte").all()
    assert (h.loc[h.periode >= 38, "etat"] == "dérive forte").all()

def test_monitor_alarms_are_independent_of_label_availability():
    rng = np.random.default_rng(23)
    periods = np.repeat(np.arange(1, 41), 50)
    frame = pd.DataFrame({"time_step": periods, "signal": rng.normal(size=len(periods))})
    scores = rng.random(len(periods))
    no_labels = monitor(frame, ["signal"], scores, np.array([1.0]))
    with_labels = monitor(frame.assign(y=(scores >= .5).astype(int)),
                          ["signal"], scores, np.array([1.0]))
    evaluation = ["f1", "n_illicites"]
    pd.testing.assert_frame_equal(no_labels.drop(columns=evaluation),
                                  with_labels.drop(columns=evaluation))


def test_psi_detects_change_from_constant_reference():
    assert psi(np.ones(100), np.ones(100)) == 0
    assert psi(np.ones(100), np.zeros(100)) > 0.25
