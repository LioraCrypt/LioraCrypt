-- mon_billing_by_sku
-- Coût Google Cloud par jour, service et SKU (export de facturation standard), pour le dashboard de monitoring.
-- Vue : rien n'est stocké, la table d'export est lue à chaque consultation (quelques Mo).
-- L'export couvre TOUT le compte de facturation : on filtre sur le projet dbt (target.project)
-- pour ne garder que Liora et exclure d'éventuels autres projets liés au même compte.
-- cout_net = cout_brut + credits (les crédits sont négatifs dans l'export).
-- Les données arrivent avec du retard (pas de délai garanti par Google) : les derniers jours peuvent être incomplets.

select
    date(usage_start_time)                                            as usage_date,
    service.description                                               as service,
    sku.description                                                   as sku,
    usage.pricing_unit                                                as pricing_unit,
    currency,
    sum(usage.amount_in_pricing_units)                                as quantity,
    sum(cost)                                                         as gross_cost,
    sum(coalesce((select sum(c.amount) from unnest(credits) as c), 0)) as credits,
    sum(cost)
        + sum(coalesce((select sum(c.amount) from unnest(credits) as c), 0)) as net_cost
from {{ source('billing_export', 'gcp_billing_export_v1') }}
where project.id = '{{ target.project }}'
group by usage_date, service, sku, pricing_unit, currency
