from functools import lru_cache

from google.cloud import bigquery
from app.config import settings

 
@lru_cache(maxsize=1) # evite l'auth a chaque requete
def get_bigquery_client() -> bigquery.Client:
    return bigquery.Client(
        project=settings.gcp_project,
        location=settings.bq_location
    )