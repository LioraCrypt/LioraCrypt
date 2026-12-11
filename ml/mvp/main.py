"""FastAPI : coordonne lecture, prédiction et stockage facultatif."""
import logging
import os

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from bigquery_client import get_market_data, save_prediction
from features import Symbol, SYMBOLS
from predict import MODELS, predict

app = FastAPI(title="LioraCrypt ML", version="0.4.0")
logger = logging.getLogger(__name__)


class PredictionRequest(BaseModel):
    symbol: Symbol = "BTCEUR"
    store: bool = False


@app.get("/health")
def health():
    return {"status": "ok", "symbols": list(MODELS)}


@app.get("/pairs")
def pairs():
    return {"symbols": list(SYMBOLS)}


@app.get("/model")
def model_info(symbol: Symbol = "BTCEUR"):
    return MODELS[symbol]["metadata"]


@app.post("/predict")
def forecast(request: PredictionRequest):
    csv_path = os.getenv("LOCAL_CSV")
    if request.store and (csv_path or os.getenv("ENABLE_STORAGE") != "1"):
        raise HTTPException(400, "Stockage non configure ou mode CSV")

    try:
        raw = pd.read_csv(csv_path) if csv_path else get_market_data(request.symbol)
    except Exception:
        logger.exception("Lecture des donnees impossible")
        raise HTTPException(503, "Source de donnees indisponible")

    try:
        result = predict(raw, symbol=request.symbol, demo=bool(csv_path))
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    except Exception:
        logger.exception("Erreur de prediction")
        raise HTTPException(503, "Modele indisponible")

    # Le stockage est un bonus : son échec ne bloque pas la prédiction.
    if request.store:
        try:
            save_prediction(result)
            result["stored"] = True
        except Exception:
            logger.exception("Stockage impossible")
            result["storage_warning"] = "Prediction calculee, stockage non confirme"
    return result
