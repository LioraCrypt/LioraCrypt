from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    api_name: str = "LioraCrypt API"
    api_version: str = "1.0.0"

    # BigQuery
    liora_gcp_project: str
    bq_dataset: str = "dbt_dev_marts"
    bq_location: str = "EU"

    # Data freshness
    freshness_max_hours: int = 48

settings = Settings()