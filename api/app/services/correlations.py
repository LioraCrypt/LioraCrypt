from google.cloud import bigquery

from app.config import settings
from app.database import get_bigquery_client


def fetch_correlations(
    quote_asset: str | None,
    window_days: int | None
):
    client = get_bigquery_client()

    query = f"""
        SELECT
            quote_asset,
            symbol_a,
            symbol_b,
            window_days,
            start_date,
            end_date,
            correlation,
            nb_jours
        FROM `{settings.liora_gcp_project}.{settings.bq_dataset}.fct_return_correlations`
        WHERE (@quote_asset IS NULL OR quote_asset = @quote_asset)
        AND (@window_days IS NULL OR window_days = @window_days)
        ORDER BY quote_asset, window_days, symbol_a, symbol_b
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("quote_asset", "STRING", quote_asset),
            bigquery.ScalarQueryParameter("window_days", "INT64", window_days)
        ]
    )

    results = client.query(query, job_config=job_config).result()

    return [dict(row) for row in results]