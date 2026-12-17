-- mon_daily_row_counts
-- Historique : un instantané par jour du nombre de lignes de chaque table (total et par paire).
-- Incrémental : un dbt run le même jour remplace les lignes du jour.
-- L'historique ne se reconstruit pas : ne pas lancer --full-refresh sans raison.
{{ config(
    materialized = 'incremental',
    unique_key = ['snapshot_date', 'dataset', 'table_name', 'symbol'],
    incremental_strategy = 'merge'
) }}

select
    current_date('UTC')   as snapshot_date,
    dataset,
    table_name,
    symbol,
    row_count,
    current_timestamp()   as snapshot_at
from {{ ref('mon_row_counts') }}
