-- Optionnel : valider le dataset de stockage avant execution.
CREATE TABLE IF NOT EXISTS `lioracrypt.dbt_dev_marts.ml_predictions` (
 prediction_id STRING NOT NULL,
 symbol STRING NOT NULL,
 as_of_date DATE NOT NULL,
 target_date DATE NOT NULL,
 generated_at TIMESTAMP NOT NULL,
 model_version STRING NOT NULL,
 signal STRING NOT NULL,
 threshold FLOAT64 NOT NULL,
 close_price FLOAT64 NOT NULL,
 p_achat FLOAT64,
 p_conserver FLOAT64,
 p_vente FLOAT64
) PARTITION BY target_date CLUSTER BY symbol, model_version;
