"""Charger les modèles une fois et utiliser celui de la paire demandée."""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import pandas as pd
import sklearn

from features import SYMBOLS, FEATURES, build_features, prepare

MODELS = joblib.load(Path(__file__).parent / "artifacts/model.joblib")
if set(MODELS) != set(SYMBOLS):
    raise RuntimeError("Paires incompatibles avec les modeles")
for symbol, bundle in MODELS.items():
    metadata = bundle["metadata"]
    if (metadata["sklearn_version"] != sklearn.__version__
            or metadata["features"] != FEATURES
            or list(bundle["model"].feature_names_in_) != FEATURES
            or metadata["symbol"] != symbol):
        raise RuntimeError(f"Modele incompatible : {symbol}")


def predict(raw, symbol="BTCEUR", now=None, demo=False):
    if symbol not in MODELS:
        raise ValueError(f"Paire non supportee : {symbol}")
    model = MODELS[symbol]["model"]
    metadata = MODELS[symbol]["metadata"]
    now = now or datetime.now(timezone.utc)
    today = pd.Timestamp(now).tz_convert("UTC").tz_localize(None).normalize()
    df = prepare(raw, symbol)
    df = df.loc[df.index < today]
    if len(df) < 31:
        raise ValueError("31 bougies cloturees consecutives minimum")
    latest = df.index[-1]
    target = latest + pd.Timedelta(days=1)
    stale = target != today
    if stale and not demo:
        raise ValueError(f"Donnees non a jour : derniere bougie {latest.date()}")
    if latest < pd.Timestamp(metadata["last_label_date"]):
        raise ValueError("Date anterieure aux donnees d'entrainement du modele")

    X = build_features(df).iloc[[-1]]
    if X.isna().any().any():
        raise ValueError("Features indisponibles sur la derniere bougie")
    signal = model.predict(X)[0]
    probabilities = dict(zip(model.classes_, model.predict_proba(X)[0]))
    return {
        "prediction_id": str(uuid4()), "symbol": symbol,
        "as_of_date": str(latest.date()), "target_date": str(target.date()),
        "generated_at": now.isoformat(), "model_version": metadata["model_version"],
        "signal": str(signal), "threshold": metadata["threshold"],
        "close_price": float(df["close_price"].iloc[-1]),
        "probabilities": {str(k): float(v) for k, v in probabilities.items()},
        "data_mode": "csv" if demo else "bigquery", "is_stale": bool(stale), "stored": False,
    }
