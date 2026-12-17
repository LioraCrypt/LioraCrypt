-- Le total raw de mon_row_counts doit égaler le COUNT(*) direct de la source.
select m.row_count, s.n
from {{ ref('mon_row_counts') }} as m
cross join (select count(*) as n from {{ source('binance', 'klines_raw') }}) as s
where m.table_name = 'klines_raw' and m.symbol = 'ALL' and m.row_count != s.n
