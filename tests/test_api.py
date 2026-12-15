"""Tests hors ligne de l'API et des explications (aucun réseau, aucun dataset requis).

    python -m pytest tests -q
"""
import pytest
from fastapi.testclient import TestClient

import api.main as api
from src.common.alert import Alert, FeatureContribution
from src.xai.text import to_text


@pytest.fixture
def client():
    return TestClient(api.app)


def fake_alert(**kw):
    return Alert(chain="ethereum", entity_type="contract", address="0xabc", score=0.95,
                 label="suspicious", fraud_type="ponzi", model_version="test", **kw)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("body, status", [
    ({"address": "0x0", "entity_type": "banane"}, 400),
    ({"address": "abc", "entity_type": "btc_tx"}, 422),
    ({"address": "-12", "entity_type": "btc_tx"}, 422),
    ({"address": "0x1234", "entity_type": "wallet"}, 422),
    ({"address": "pas-une-adresse", "entity_type": "contract"}, 422),
])
def test_score_rejects_bad_input(client, body, status):
    assert client.post("/score", json=body).status_code == status


def test_score_does_not_publish_by_default(client, monkeypatch):
    sent = []
    monkeypatch.setattr(api, "_score", lambda req: fake_alert())
    monkeypatch.setattr(api, "publish_alert", sent.append)
    r = client.post("/score", json={"address": "0xabc", "entity_type": "contract"})
    assert r.status_code == 200 and Alert(**r.json()).score == 0.95
    assert sent == []


def test_score_publishes_when_asked(client, monkeypatch):
    sent = []
    monkeypatch.setattr(api, "_score", lambda req: fake_alert())
    monkeypatch.setattr(api, "publish_alert", sent.append)
    r = client.post("/score", json={"address": "0xabc", "entity_type": "contract", "publish": True})
    assert r.status_code == 200 and len(sent) == 1


def test_elasticsearch_down_does_not_break_scoring(client, monkeypatch):
    import src.common.elastic as es

    def down(*a, **k):
        raise ConnectionError("ES arrêté")
    monkeypatch.setattr(api, "_score", lambda req: fake_alert())
    monkeypatch.setattr(es, "setup_index", down)
    r = client.post("/score", json={"address": "0xabc", "entity_type": "contract", "publish": True})
    assert r.status_code == 200


def test_listener_alert_is_explained():
    from pyevmasm import assemble_hex
    from src.live.listener import alert_from_bytecode
    code = assemble_hex("\n".join(["PUSH1 0x01", "CALLVALUE", "SSTORE", "CALLER", "BALANCE", "CALL"] * 50))
    a = alert_from_bytecode(code, "0xabc")
    assert len(a.top_features) == 5
    assert (a.explanation_text != "") == (a.label == "suspicious")


def test_to_text_reads_elliptic_and_opcode_names():
    txt = to_text([FeatureContribution(name="agg_3", value=1.5, shap=0.4),
                   FeatureContribution(name="local_0", value=2.0, shap=0.2),
                   FeatureContribution(name="op_CALL", value=0.031, shap=-0.1)])
    assert "voisinage n° 3" in txt and "propre n° 0" in txt
    assert "CALL" in txt and "Facteurs atténuants" in txt
