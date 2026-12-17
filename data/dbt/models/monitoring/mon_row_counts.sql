-- mon_row_counts
-- Nombre de lignes de chaque table/vue des trois jeux de données, au total et par paire.
-- COUNT(*) volontaire (et non __TABLES__) : exact aussi pour les vues, et les volumes sont de quelques Mo.
-- symbol = 'ALL' pour le total d'une table (jamais NULL : sert de clé au snapshot quotidien).

with comptes as (

    select 'raw' as dataset, 'klines_raw' as table_name, symbol, count(*) as row_count
    from {{ source('binance', 'klines_raw') }}
    group by symbol

    union all

    select 'staging', 'stg_binance__klines', symbol, count(*)
    from {{ ref('stg_binance__klines') }}
    group by symbol

    union all

    select 'marts', 'fct_daily_klines', symbol, count(*)
    from {{ ref('fct_daily_klines') }}
    group by symbol

    union all

    select 'marts', 'mart_pair_overview', symbol, count(*)
    from {{ ref('mart_pair_overview') }}
    group by symbol

    union all

    select 'marts', 'dim_pairs', symbol, count(*)
    from {{ ref('dim_pairs') }}
    group by symbol

    union all

    select 'marts', 'fct_return_correlations', 'ALL', count(*)
    from {{ ref('fct_return_correlations') }}

)

select dataset, table_name, symbol, row_count, current_timestamp() as computed_at
from comptes

union all

select dataset, table_name, 'ALL', sum(row_count), current_timestamp()
from comptes
where symbol != 'ALL'
group by dataset, table_name
