from google.cloud import bigquery

from app.config import settings
from app.database import get_bigquery_client


def fetch_overview():
    client = get_bigquery_client()

    query = f"""
        SELECT
            symbol,
            base_asset,
            quote_asset,
            base_name,
            last_trade_date,
            last_close_time,
            last_close_price,
            return_1d,
            return_7d,
            return_30d,
            ma_7d,
            ma_30d,
            volatility_30d_annualized,
            nb_rendements_30d,
            last_requested_at,
            last_loaded_at,
            TIMESTAMP_DIFF(
                CURRENT_TIMESTAMP(), last_close_time, HOUR
            ) AS hours_since_last_close,
            TRUE AS is_fresh,
            computed_at
        FROM `{settings.liora_gcp_project}.{settings.bq_dataset}.mart_pair_overview`
        WHERE last_close_time >= TIMESTAMP_SUB(
            CURRENT_TIMESTAMP(),
            INTERVAL @freshness_max_hours HOUR
        )
        ORDER BY symbol
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter(
                "freshness_max_hours",
                "INT64",
                settings.freshness_max_hours
            )
        ]
    )

    results = client.query(query, job_config=job_config).result()

    return [dict(row) for row in results]