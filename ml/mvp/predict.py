"""Inférence : charger un modèle entraîné et lui soumettre la dernière bougie."""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import pandas as pd
import sklearn

from features import FEATURES, build_features, prepare

# Chargé une seule fois au démarrage du service, jamais à chaque requête.
# Ne charger que notre propre fichier joblib de confiance.
BUNDLE = joblib.load(Path(__file__).parent / "artifacts/model.joblib")
MODEL = BUNDLE["model"]
METADATA = BUNDLE["metadata"]
if METADATA["versions"]["sklearn"] != sklearn.__version__:
    raise RuntimeError("Version scikit-learn incompatible avec le modele")
if list(MODEL.feature_names_in_) != FEATURES or METADATA["features"] != FEATURES:
    raise RuntimeError("Features incompatibles avec le modele")


def predict(raw, now=None, demo=False):
    now = now or datetime.now(timezone.utc)
    today = pd.Timestamp(now).tz_convert("UTC").tz_localize(None).normalize()
    df = prepare(raw)
    df = df.loc[df.index < today]

    # 30 rendements demandent 31 prix de clôture.
    if len(df) < 31:
        raise ValueError("31 bougies cloturees consecutives minimum")
    latest = df.index[-1]
    target = latest + pd.Timedelta(days=1)
    stale = target != today
    if stale and not demo:
        raise ValueError(f"Donnees non a jour : derniere bougie {latest.date()}")
    if latest < pd.Timestamp(METADATA["last_label_date"]):
        raise ValueError("Date anterieure aux donnees d'entrainement du modele")

    # On garde un DataFrame d'une ligne, avec les sept colonnes dans le bon ordre.
    X = build_features(df).iloc[[-1]]
    if X.isna().any().any():
        raise ValueError("Features indisponibles sur la derniere bougie")

    signal = MODEL.predict(X)[0]
    probabilities = dict(zip(MODEL.classes_, MODEL.predict_proba(X)[0]))
    return {
        "prediction_id": str(uuid4()),
        "symbol": "BTCEUR",
        "as_of_date": str(latest.date()),
        "target_date": str(target.date()),
        "generated_at": now.isoformat(),
        "model_version": METADATA["model_version"],
        "signal": str(signal),
        "threshold": METADATA["threshold"],
        "close_price": float(df["close_price"].iloc[-1]),
        "probabilities": {str(key): float(value) for key, value in probabilities.items()},
        "data_mode": "csv" if demo else "bigquery",
        "is_stale": bool(stale),
        "stored": False,
    }
