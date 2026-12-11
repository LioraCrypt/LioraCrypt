"""Toutes les interactions BigQuery sont ici."""
import pandas as pd

from features import SYMBOLS

PROJECT = "lioracrypt"
LOCATION = "EU"
PREDICTIONS_TABLE = "lioracrypt.dbt_dev_marts.ml_predictions"


def get_client():
    # ADC : compte Google local ou identité de service Cloud Run, sans clé JSON.
    from google.cloud import bigquery
    return bigquery.Client(project=PROJECT, location=LOCATION)


def get_market_data(symbol="BTCEUR"):
    if symbol not in SYMBOLS:
        raise ValueError(f"Paire non supportee : {symbol}")
    from google.cloud import bigquery

    sql = """
        SELECT symbol, trade_date, open_price, high_price,
               low_price, close_price, base_volume
        FROM `lioracrypt.dbt_dev_marts.fct_daily_klines`
        WHERE symbol = @symbol
          AND close_time <= CURRENT_TIMESTAMP()
          AND trade_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 60 DAY)
          AND trade_date < CURRENT_DATE('UTC')
        ORDER BY trade_date
    """
    # Garde-fou : refuser une requête qui facturerait plus de 1 GB de lecture.
    config = bigquery.QueryJobConfig(
        maximum_bytes_billed=1_000_000_000,
        query_parameters=[bigquery.ScalarQueryParameter("symbol", "STRING", symbol)],
    )
    with get_client() as client:
        rows = client.query(sql, job_config=config).result(timeout=40)
        return pd.DataFrame([dict(row) for row in rows], columns=[field.name for field in rows.schema])


def save_prediction(result):
    # Une ligne par appel enregistré. Le suivi SQL déduplique par jour et modèle.
    row = {
        "prediction_id": result["prediction_id"],
        "symbol": result["symbol"],
        "as_of_date": result["as_of_date"],
        "target_date": result["target_date"],
        "generated_at": result["generated_at"],
        "model_version": result["model_version"],
        "signal": result["signal"],
        "threshold": result["threshold"],
        "close_price": result["close_price"],
        "p_achat": result["probabilities"]["achat"],
        "p_conserver": result["probabilities"]["conserver"],
        "p_vente": result["probabilities"]["vente"],
    }
    with get_client() as client:
        errors = client.insert_rows_json(PREDICTIONS_TABLE, [row], row_ids=[row["prediction_id"]], timeout=20)
    if errors:
        raise RuntimeError(f"Echec de stockage BigQuery : {errors}")
