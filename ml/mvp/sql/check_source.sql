-- Diagnostic en lecture seule. Executer dans la console BigQuery.
SELECT column_name, data_type, is_nullable
FROM `lioracrypt.dbt_dev_marts.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name = 'fct_daily_klines'
  AND column_name IN ('symbol','trade_date','close_time','open_price',
                      'high_price','low_price','close_price','base_volume')
ORDER BY ordinal_position;

-- Doit renvoyer six paires ; la derniere date doit etre hier UTC.
SELECT symbol, COUNT(*) AS nb_bougies,
       COUNT(DISTINCT trade_date) AS nb_dates_distinctes,
       MIN(trade_date) AS premiere_date,
       MAX(trade_date) AS derniere_date_cloturee,
       DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 1 DAY) AS date_attendue,
       DATE_DIFF(MAX(trade_date), MIN(trade_date), DAY) + 1
         - COUNT(DISTINCT trade_date) AS nb_jours_manquants,
       COUNT(*) - COUNT(DISTINCT trade_date) AS nb_doublons,
       COUNTIF(open_price IS NULL OR high_price IS NULL OR low_price IS NULL
               OR close_price IS NULL OR base_volume IS NULL) AS nb_lignes_incompletes
FROM `lioracrypt.dbt_dev_marts.fct_daily_klines`
WHERE symbol IN ('BTCEUR','BTCUSDT','ETHEUR','ETHUSDT','SOLEUR','SOLUSDT')
  AND close_time <= CURRENT_TIMESTAMP()
  AND trade_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 60 DAY)
  AND trade_date < CURRENT_DATE('UTC')
GROUP BY symbol
ORDER BY symbol;
