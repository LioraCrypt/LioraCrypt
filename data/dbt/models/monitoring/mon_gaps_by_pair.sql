-- mon_gaps_by_pair
-- Jours manquants par paire dans fct_daily_klines (1 ligne par paire et par jour de bougie clôturée).
-- expected_days = nombre de jours calendaires entre la première et la dernière bougie ; missing_days = écart.
-- Ne voit pas les jours manquants APRÈS la dernière bougie : c'est le rôle de mon_freshness_by_pair.

select
    symbol,
    min(trade_date)                                              as first_date,
    max(trade_date)                                              as last_date,
    date_diff(max(trade_date), min(trade_date), day) + 1         as expected_days,
    count(distinct trade_date)                                   as present_days,
    date_diff(max(trade_date), min(trade_date), day) + 1
        - count(distinct trade_date)                             as missing_days,
    current_timestamp()                                          as computed_at
from {{ ref('fct_daily_klines') }}
group by symbol
