-- mon_freshness_by_pair
-- Une ligne par paire : dernière bougie clôturée, dernier chargement RAW et ancienneté.
-- Vue : l'ancienneté est recalculée à chaque lecture (pas figée au dbt build).
-- Seuil PROVISOIRE : variable freshness_max_hours (48 h par défaut), comme le test de fraîcheur.

with bougies as (

    select
        symbol,
        max(close_time) as last_close_time,
        count(*)        as nb_candles
    from {{ ref('stg_binance__klines') }}
    group by symbol

),

chargements as (

    select
        symbol,
        max(loaded_at) as last_loaded_at,
        count(*)       as nb_raw_rows
    from {{ source('binance', 'klines_raw') }}
    group by symbol

)

select
    pairs.symbol,
    bougies.last_close_time,
    chargements.last_loaded_at,
    bougies.nb_candles,
    chargements.nb_raw_rows,
    timestamp_diff(current_timestamp(), bougies.last_close_time, hour) as hours_since_last_close,
    coalesce(
        bougies.last_close_time >= timestamp_sub(
            current_timestamp(), interval {{ var('freshness_max_hours', 48) }} hour
        ),
        false
    )                                                                  as is_fresh,
    current_timestamp()                                                as computed_at
from {{ ref('dim_pairs') }} as pairs
left join bougies      using (symbol)
left join chargements  using (symbol)
