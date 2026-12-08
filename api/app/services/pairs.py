from app.config import settings
from app.database import get_bigquery_client
from datetime import date
from google.cloud import bigquery


def fetch_pairs():
    client = get_bigquery_client()

    query = f"""
        SELECT
            symbol,
            base_asset,
            quote_asset,
            base_name
        FROM `{settings.liora_gcp_project}.{settings.bq_dataset}.dim_pairs`
        ORDER BY symbol
    """

    results = client.query(query).result()

    return [dict(row) for row in results]

# for route with date

def fetch_pair_history(
    symbol: str,
    start_date: date | None,
    end_date: date | None,
    limit: int
):
    client = get_bigquery_client()

    query = f"""
        SELECT
            symbol,
            trade_date,
            open_time,
            close_time,
            open_price,
            high_price,
            low_price,
            close_price,
            base_volume,
            quote_volume,
            number_of_trades,
            daily_return,
            log_return,
            ma_7d,
            ma_30d,
            nb_jours_ma_7d,
            nb_jours_ma_30d,
            volatility_30d_annualized,
            nb_rendements_30d
        FROM `{settings.liora_gcp_project}.{settings.bq_dataset}.fct_daily_klines`
        WHERE symbol = @symbol
        AND (@start_date IS NULL OR trade_date >= @start_date)
        AND (@end_date IS NULL OR trade_date <= @end_date)
        ORDER BY trade_date DESC
        LIMIT @limit
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("symbol", "STRING", symbol),
            bigquery.ScalarQueryParameter("start_date", "DATE", start_date),
            bigquery.ScalarQueryParameter("end_date", "DATE", end_date),
            bigquery.ScalarQueryParameter("limit", "INT64", limit)
        ]
    )

    results = client.query(query, job_config=job_config).result()

    return [dict(row) for row in results]