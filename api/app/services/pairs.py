from app.config import settings
from app.database import get_bigquery_client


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