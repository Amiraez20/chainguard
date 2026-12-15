import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from web3 import Web3

from src.common.alert import Alert
from src.live.listener import score_contract

from src.models.wallet import score_wallet

logger = logging.getLogger(__name__)

app = FastAPI(title="ChainGuard API", version="1.1")


class ScoreRequest(BaseModel):
    address: str
    entity_type: str  # wallet, contract ou btc_tx
    publish: bool = False  # True : envoie aussi l'alerte dans Elasticsearch (Kibana)


def publish_alert(alert: Alert) -> None:
    """Indexe l'alerte dans chainguard-alerts ; une panne d'Elasticsearch ne bloque pas le scoring."""
    try:
        from src.common.elastic import index_alert, setup_index
        setup_index()
        index_alert(alert)
    except Exception as exc:
        logger.warning("Alerte non indexée dans Elasticsearch (%s)", type(exc).__name__)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/score", response_model=Alert)
def score(req: ScoreRequest):
    alert = _score(req)
    if req.publish:
        publish_alert(alert)
    return alert


def _score(req: ScoreRequest) -> Alert:
    if req.entity_type not in {"wallet", "contract", "btc_tx"}:
        raise HTTPException(400, "entity_type doit valoir wallet, contract ou btc_tx")
    if req.entity_type == "btc_tx":
        if not req.address.isascii() or not req.address.isdecimal() or len(req.address) > 19:
            raise HTTPException(422, "identifiant numerique Elliptic invalide")
        try:
            from src.engine.bitcoin import TransactionNotFound, analyse_tx

            return analyse_tx(int(req.address))["alert"]
        except FileNotFoundError as exc:
            raise HTTPException(503, "donnees ou modele Elliptic indisponibles") from exc
        except TransactionNotFound as exc:
            raise HTTPException(404, "transaction Elliptic introuvable") from exc

    if not Web3.is_address(req.address):
        raise HTTPException(422, "adresse Ethereum invalide")
    addr = Web3.to_checksum_address(req.address)
    try:
        scorer = score_contract if req.entity_type == "contract" else score_wallet
        return scorer(addr)
    except ValueError as exc:
        raise HTTPException(404, "aucune donnee exploitable pour cette adresse") from exc
    except KeyError as exc:
        raise HTTPException(503, "configuration de scoring indisponible") from exc
    except Exception as exc:
        logger.warning("Scoring %s failed (%s)", req.entity_type, type(exc).__name__)
        raise HTTPException(502, "service de scoring indisponible") from exc
