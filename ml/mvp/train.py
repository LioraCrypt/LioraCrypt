"""Évaluation temporelle, entraînement et sauvegarde des six modèles."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

import joblib
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score

from features import SYMBOLS, FEATURES, THRESHOLD, build_features, make_target, prepare

CLASSES = ["achat", "conserver", "vente"]
HISTORY_YEARS = [1, 2, 3, 5]


def new_model():
    return HistGradientBoostingClassifier(
        max_leaf_nodes=7, max_iter=60, min_samples_leaf=40,
        l2_regularization=2, learning_rate=0.05, class_weight="balanced",
        early_stopping=False, random_state=42,
    )


def metrics(y, predicted):
    f1 = f1_score(y, predicted, labels=CLASSES, average=None, zero_division=0)
    return {
        "accuracy": float(accuracy_score(y, predicted)),
        "f1_macro": float(f1.mean()),
        "f1_signaux": float((f1[0] + f1[2]) / 2),
        "f1_achat": float(f1[0]), "f1_vente": float(f1[2]),
        "f1_conserver": float(f1[1]),
    }


def training_window(data, cutoff, years):
    # Index = date de la bougie ; cible = clôture du lendemain.
    dates = data.index + pd.Timedelta(days=1)
    return data.loc[(dates < cutoff) & (dates >= cutoff - pd.DateOffset(years=years))]


def select_history(data, symbol, test_start):
    # Trois périodes de 90 jours, avant le test, avec entraînement antérieur.
    rows = []
    dates = data.index + pd.Timedelta(days=1)
    for years in HISTORY_YEARS:
        for fold in range(3):
            start = test_start - pd.Timedelta(days=90 * (3 - fold))
            train = training_window(data, start, years)
            valid = data.loc[(dates >= start) & (dates < start + pd.Timedelta(days=90))]
            if len(train) < 300 or len(valid) != 90 or train.signal.nunique() != 3:
                raise ValueError(f"Historique insuffisant : {symbol}")
            model = new_model().fit(train[FEATURES], train.signal)
            rows.append({"symbol": symbol, "history_years": years, "fold": fold + 1,
                         "train_rows": len(train), "train_start": str(train.index.min().date()),
                         "train_end": str(train.index.max().date()),
                         "validation_start": str(start.date()),
                         "validation_end": str((start + pd.Timedelta(days=89)).date()),
                         **metrics(valid.signal, model.predict(valid[FEATURES]))})
    results = pd.DataFrame(rows)
    # En cas d'égalité, idxmax retient la durée la plus courte.
    years = int(results.groupby("history_years").f1_signaux.mean().idxmax())
    return years, results


def train(csv_path, output_path):
    raw = pd.read_csv(csv_path)
    histories = {symbol: prepare(raw, symbol) for symbol in SYMBOLS}
    # Même période de test pour toutes les paires : 180 dates cibles.
    test_end = min(df.index.max() for df in histories.values())
    test_start = test_end - pd.Timedelta(days=179)
    models = {}
    scores = []
    validations = []

    for symbol, df in histories.items():
        data = build_features(df).join(make_target(df)).dropna()
        # La cible de la ligne du jour J est le rendement de J+1.
        target_dates = data.index + pd.Timedelta(days=1)
        years, validation = select_history(data, symbol, test_start)
        validations.append(validation)
        cv_scores = validation.groupby("history_years").f1_signaux.mean().to_dict()
        train_data = training_window(data, test_start, years)
        test_data = data.loc[(target_dates >= test_start) & (target_dates <= test_end)]
        if len(train_data) < 300 or len(test_data) != 180 or train_data.signal.nunique() != 3:
            raise ValueError(f"Historique de test ou d'entrainement insuffisant : {symbol}")

        model = new_model()
        model.fit(train_data[FEATURES], train_data.signal)
        report = metrics(test_data.signal, model.predict(test_data[FEATURES]))
        baseline = metrics(test_data.signal, ["conserver"] * len(test_data))
        majority = train_data.signal.mode().iloc[0]
        majority_scores = metrics(test_data.signal, [majority] * len(test_data))
        fixed_train = training_window(data, test_start, 5)
        fixed = new_model().fit(fixed_train[FEATURES], fixed_train.signal)
        fixed_report = metrics(test_data.signal, fixed.predict(test_data[FEATURES]))
        scores.append({"symbol": symbol, "history_years": years, "cv_f1_signaux": cv_scores[years],
                       "fixed_5y_f1_signaux": fixed_report["f1_signaux"], "fixed_5y_f1_macro": fixed_report["f1_macro"],
                       "train_test_rows": len(train_data),
                       "test_rows": len(test_data), **report,
                       "baseline_hold_accuracy": baseline["accuracy"],
                       "baseline_hold_f1_macro": baseline["f1_macro"],
                       "baseline_majority_class": majority,
                       "baseline_majority_accuracy": majority_scores["accuracy"],
                       "baseline_majority_f1_macro": majority_scores["f1_macro"]})

        # Une fois l'évaluation terminée, réentraîner sur tout l'historique utile.
        final = training_window(data, df.index.max() + pd.Timedelta(days=1), years)
        scores[-1]["train_final_rows"] = len(final)
        model = new_model()
        model.fit(final[FEATURES], final.signal)
        metadata = {
            "symbol": symbol, "model_version": symbol.lower() + "-" + uuid4().hex[:12],
            "features": FEATURES, "threshold": THRESHOLD, "history_years": years,
            "validation_f1_signaux": {str(k): float(v) for k, v in cv_scores.items()},
            "fixed_5y_test": fixed_report,
            "train_start": str(final.index.min().date()),
            "train_end": str(final.index.max().date()),
            "last_label_date": str((final.index.max() + pd.Timedelta(days=1)).date()),
            "train_rows": len(final), "sklearn_version": sklearn.__version__,
            "test_start_target_date": str(test_start.date()),
            "test_end_target_date": str(test_end.date()),
            "historical_test": report, "baseline_hold": baseline,
            "baseline_majority": {"signal": majority, **majority_scores},
            "model_params": model.get_params(),
        }
        models[symbol] = {"model": model, "metadata": metadata}
        print(symbol, years, len(final), report, flush=True)

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(models, output, compress=3)
    output.with_suffix(".json").write_text(json.dumps({s: b["metadata"] for s, b in models.items()}, indent=2), encoding="utf-8")
    pd.DataFrame(scores).to_csv(output.with_suffix(".csv"), index=False)
    pd.concat(validations, ignore_index=True).to_csv(output.with_name(output.stem + "_validation.csv"), index=False)
    return models


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", default="data/history.csv")
    parser.add_argument("--output", default="artifacts/retrained.joblib")
    args = parser.parse_args()
    train(args.csv, args.output)
