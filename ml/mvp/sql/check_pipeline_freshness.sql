-- Lecture seule, diagnostic sur les couches existantes.
WITH staging AS (
  SELECT MAX(DATE(open_time)) AS derniere_bougie,
         MAX(loaded_at) AS dernier_chargement
  FROM `lioracrypt.dbt_dev_staging.stg_binance__klines`
  WHERE symbol = 'BTCEUR' AND close_time <= CURRENT_TIMESTAMP()
    AND DATE(open_time) < CURRENT_DATE('UTC')
), mart AS (
  SELECT MAX(trade_date) AS derniere_bougie,
         MAX(loaded_at) AS dernier_chargement
  FROM `lioracrypt.dbt_dev_marts.fct_daily_klines`
  WHERE symbol = 'BTCEUR' AND close_time <= CURRENT_TIMESTAMP()
    AND trade_date < CURRENT_DATE('UTC')
), raw AS (
  SELECT MAX(loaded_at) AS dernier_chargement
  FROM `lioracrypt.raw.klines_raw`
  WHERE symbol = 'BTCEUR'
)
SELECT DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 1 DAY) AS date_attendue,
       raw.dernier_chargement AS raw_dernier_chargement,
       staging.derniere_bougie AS staging_derniere_bougie,
       staging.dernier_chargement AS staging_dernier_chargement,
       mart.derniere_bougie AS mart_derniere_bougie,
       mart.dernier_chargement AS mart_dernier_chargement
FROM raw CROSS JOIN staging CROSS JOIN mart;
