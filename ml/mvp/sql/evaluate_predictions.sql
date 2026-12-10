-- Suivi long terme : une prevision par jour et modele, emise avant la cloture cible.
-- Chemins configures pour LioraCrypt. Conserver uniquement les bougies cloturees.
WITH forecasts AS (
 SELECT * FROM `lioracrypt.dbt_dev_marts.ml_predictions`
 WHERE DATE(generated_at, 'UTC') = target_date
 AND generated_at < TIMESTAMP(DATE_ADD(target_date, INTERVAL 1 DAY), 'UTC')
 QUALIFY ROW_NUMBER() OVER (PARTITION BY symbol, target_date, model_version ORDER BY generated_at, prediction_id)=1
), observed AS (
 SELECT symbol, trade_date, close_price FROM `lioracrypt.dbt_dev_marts.fct_daily_klines`
 WHERE close_time <= CURRENT_TIMESTAMP()
), scored AS (
 SELECT f.*, SAFE_DIVIDE(CAST(o.close_price AS FLOAT64), f.close_price)-1 AS actual_return
 FROM forecasts f JOIN observed o ON f.symbol=o.symbol AND f.target_date=o.trade_date
)
SELECT *, CASE WHEN actual_return > threshold THEN 'achat' WHEN actual_return < -threshold THEN 'vente' ELSE 'conserver' END AS actual_signal,
 signal = CASE WHEN actual_return > threshold THEN 'achat' WHEN actual_return < -threshold THEN 'vente' ELSE 'conserver' END AS correct
FROM scored WHERE actual_return IS NOT NULL;
