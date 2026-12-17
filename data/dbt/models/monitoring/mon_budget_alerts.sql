-- mon_budget_alerts
-- Historique des notifications du budget Cloud Billing (Pub/Sub -> BigQuery), dépliées en colonnes.
-- Vue : la table source est alimentée par l'abonnement Pub/Sub, dbt ne fait que la lire.
-- cost_amount = coût cumulé du mois d'après le budget : il peut différer de l'export Cloud Billing
-- (écart constaté, non expliqué) et le budget notifie avec du retard. Pour le détail des coûts, voir mon_billing_by_sku.
-- alert_threshold_exceeded est NULL sauf quand un seuil du budget est franchi.
-- La colonne attributes (contient l'identifiant du compte de facturation) n'est volontairement pas reprise.
-- Les messages de test manuels (budgetDisplayName commençant par TEST) sont exclus.

select
    publish_time,
    message_id,
    json_value(data, '$.budgetDisplayName')                           as budget_name,
    safe_cast(json_value(data, '$.budgetAmount') as float64)          as budget_amount,
    safe_cast(json_value(data, '$.costAmount') as float64)            as cost_amount,
    safe_cast(json_value(data, '$.alertThresholdExceeded') as float64) as alert_threshold_exceeded,
    json_value(data, '$.currencyCode')                                as currency,
    safe_cast(json_value(data, '$.costIntervalStart') as timestamp)   as cost_interval_start
from {{ source('billing_alerts', 'billing_alerts') }}
where not starts_with(upper(coalesce(json_value(data, '$.budgetDisplayName'), '')), 'TEST')
