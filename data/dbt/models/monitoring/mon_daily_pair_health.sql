-- mon_daily_pair_health
-- Historique : un instantané par jour et par paire (fraîcheur + jours manquants).
-- Incrémental : un dbt run le même jour remplace la ligne du jour (merge sur snapshot_date, symbol).
-- L'historique ne se reconstruit pas : ne pas lancer --full-refresh sans raison.
{{ config(
    materialized = 'incremental',
    unique_key = ['snapshot_date', 'symbol'],
    incremental_strategy = 'merge'
) }}

select
    current_date('UTC')            as snapshot_date,
    fresh.symbol,
    fresh.last_close_time,
    fresh.last_loaded_at,
    fresh.hours_since_last_close,
    fresh.is_fresh,
    gaps.missing_days,
    fresh.nb_candles,
    fresh.nb_raw_rows,
    current_timestamp()            as snapshot_at
from {{ ref('mon_freshness_by_pair') }} as fresh
left join {{ ref('mon_gaps_by_pair') }} as gaps using (symbol)
