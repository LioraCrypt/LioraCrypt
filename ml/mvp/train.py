"""Réentraîner manuellement la configuration déjà retenue (pas de recherche d'hyperparamètres)."""
import argparse
import platform
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier

from features import FEATURES, THRESHOLD, build_features, make_target, prepare


def train(csv_path, output_path):
    df = prepare(pd.read_csv(csv_path))
    X = build_features(df)
    y = make_target(df)
    data = X.join(y).dropna()

    # Historique de cinq ans, comme la configuration retenue.
    start = df.index.max() - pd.DateOffset(years=5)
    if df.index.min() > start - pd.Timedelta(days=30):
        raise ValueError("Il faut cinq ans d\'historique plus 30 jours de chauffe")
    data = data.loc[start:]
    if data.empty or data["signal"].nunique() != 3:
        raise ValueError("Historique insuffisant ou classes manquantes")

    model = HistGradientBoostingClassifier(
        max_leaf_nodes=7,
        max_iter=60,
        min_samples_leaf=40,
        l2_regularization=2,
        learning_rate=0.05,
        class_weight="balanced",
        early_stopping=False,
        random_state=42,
    )
    model.fit(data[FEATURES], data["signal"])

    # Une nouvelle version ne reprend pas les scores de l'ancien modèle.
    metadata = {
        "model_version": "btceur-" + uuid4().hex[:12],
        "feature_version": "1",
        "symbol": "BTCEUR",
        "threshold": THRESHOLD,
        "features": FEATURES,
        "model_params": model.get_params(),
        "train_start": str(data.index.min().date()),
        "train_end": str(data.index.max().date()),
        "last_label_date": str((data.index.max() + pd.Timedelta(days=1)).date()),
        "train_rows": len(data),
        "versions": {
            "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "joblib": joblib.__version__,
        },
    }
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "metadata": metadata}, output, compress=3)
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    # Ne pas écraser le modèle validé par défaut.
    parser.add_argument("--output", default="artifacts/retrained.joblib")
    args = parser.parse_args()
    print(train(args.csv, args.output))
