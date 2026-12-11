"""Les sept variables utilisées par le modèle, à l'entraînement et en production."""
from typing import Literal, get_args

import numpy as np
import pandas as pd

Symbol = Literal["BTCEUR", "BTCUSDT", "ETHEUR", "ETHUSDT", "SOLEUR", "SOLUSDT"]
SYMBOLS = get_args(Symbol)

FEATURES = [
    "daily_return",
    "ecart_ma_7j",
    "ecart_ma_30j",
    "amplitude_jour",
    "volume_relatif_7j",
    "volatility_30d_annualized",
    "jour_semaine",
]
PRICES = ["open_price", "high_price", "low_price", "close_price"]
RAW_COLUMNS = [*PRICES, "base_volume"]
THRESHOLD = 0.01


def prepare(raw, symbol="BTCEUR"):
    # Chaque paire est traitée séparément, sans mélanger les séries temporelles.
    if symbol not in SYMBOLS:
        raise ValueError(f"Paire non supportee : {symbol}")
    df = raw.loc[raw["symbol"] == symbol, ["trade_date", *RAW_COLUMNS]].copy()
    if df.empty:
        raise ValueError(f"Aucune bougie {symbol}")

    df["trade_date"] = pd.to_datetime(df["trade_date"], utc=True).dt.tz_localize(None).dt.normalize()
    df = df.set_index("trade_date").sort_index()

    # Une moyenne sur 30 lignes doit correspondre à 30 jours consécutifs.
    expected_dates = pd.date_range(df.index.min(), df.index.max())
    if not df.index.equals(expected_dates):
        raise ValueError("Historique discontinu ou dates dupliquees")

    df[RAW_COLUMNS] = df[RAW_COLUMNS].apply(pd.to_numeric, errors="raise").astype(float)
    if not np.isfinite(df[RAW_COLUMNS]).all().all():
        raise ValueError("Prix ou volumes manquants ou invalides")
    if (df[PRICES] <= 0).any().any() or (df["base_volume"] < 0).any():
        raise ValueError("Prix ou volumes invalides")
    return df


def build_features(df):
    close = df["close_price"]
    volume = df["base_volume"]
    X = pd.DataFrame(index=df.index)

    X["daily_return"] = close.pct_change(fill_method=None)
    X["ecart_ma_7j"] = close / close.rolling(7).mean() - 1
    X["ecart_ma_30j"] = close / close.rolling(30).mean() - 1
    X["amplitude_jour"] = (df["high_price"] - df["low_price"]) / df["open_price"]
    X["volume_relatif_7j"] = volume / volume.rolling(7).mean()
    X["volatility_30d_annualized"] = np.log(close / close.shift(1)).rolling(30).std() * np.sqrt(365)
    X["jour_semaine"] = df.index.dayofweek

    return X[FEATURES].replace([np.inf, -np.inf], np.nan)


def make_target(df):
    # Uniquement pour l'entraînement : on connaît le prix du lendemain.
    close = df["close_price"]
    next_return = close.shift(-1) / close - 1
    y = pd.Series("conserver", index=df.index, name="signal")
    y.loc[next_return > THRESHOLD] = "achat"
    y.loc[next_return < -THRESHOLD] = "vente"
    # La dernière ligne n'a pas encore de cible connue.
    return y.where(next_return.notna())
