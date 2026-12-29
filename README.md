# LioraCrypt

Projet de fin de formation Data Engineer chez Liora.

## Description

Projet réalisé en équipe dans le cadre de notre formation Data Engineer.

## Organisation

Le projet est organisé avec GitHub Projects (Kanban) pour suivre l'avancement des tâches.

## Test webhook

Test de notification Discord avec Captain Hook.

## Déploiement et automatisation

Le pipeline LioraCrypt est conteneurisé avec Docker et déployé sur Google Cloud Platform (GCP).

### Pipeline

Le script `run.sh` orchestre les différentes étapes :

- Extraction des données depuis l'API Binance.
- Chargement des données brutes dans BigQuery.
- Transformation et validation des données avec dbt.

En cas d'erreur, le pipeline s'arrête automatiquement.

### Docker

Construction de l'image Docker :

```bash
docker build -t lioracrypt .
```

L'exécution locale nécessite une authentification Google Cloud ainsi qu'une configuration dbt adaptée.

### Infrastructure cloud

- **Artifact Registry** : stockage de l'image Docker.
- **Cloud Run Jobs** : exécution du pipeline.
- **Cloud Scheduler** : déclenchement automatique quotidien (00:00 UTC).
- **Cloud Logging** : consultation des logs et suivi des erreurs.
- **BigQuery** : stockage et traitement des données.

## Monitoring du pipeline

Le monitoring répond à trois questions : les données sont-elles à jour, complètes, et que coûtent-elles ?
Il est construit avec dbt, dans le jeu de données BigQuery `dbt_dev_monitoring`
(modèles dans `data/dbt/models/monitoring/`). Il informe, il ne bloque rien.

| Modèle | Type | Rôle |
|---|---|---|
| `mon_freshness_by_pair` | vue | dernière bougie clôturée et dernier chargement par paire, `is_fresh` (seuil 48 h) |
| `mon_gaps_by_pair` | vue | jours manquants par paire |
| `mon_row_counts` | vue | nombre de lignes par table et par paire (`symbol = 'ALL'` = total de la table) |
| `mon_billing_by_sku` | vue | coût Google Cloud par jour, service et SKU (export de facturation) |
| `mon_budget_alerts` | vue | notifications du budget Google Cloud |
| `mon_daily_pair_health` | table incrémentale | historique quotidien de la fraîcheur et des jours manquants |
| `mon_daily_row_counts` | table incrémentale | historique quotidien du nombre de lignes par table |

Les deux tables d'historique reçoivent un relevé par jour : elles ne se remplissent que si le
pipeline tourne **tous les jours** (Cloud Scheduler, 00:00 UTC).

### Prérequis hors dépôt

Deux modèles lisent des ressources créées à la main dans Google Cloud (projet `lioracrypt`) :

- **Export Cloud Billing vers BigQuery** (jeu `billing_export`, EU) : source de `mon_billing_by_sku`.
  Google l'alimente avec du retard : les derniers jours sont incomplets.
- **Table `billing_alerts.billing_alerts`** : alimentée par un abonnement Pub/Sub BigQuery sur le
  sujet des alertes de budget. Source de `mon_budget_alerts`.

Sans ces deux ressources, ces deux modèles risquent d'échouer. Les autres modèles n'en dépendent pas.

### Lancer le monitoring

```bash
cd data/dbt
dbt build --select monitoring
```

`dbt build` sans sélection, tel que lancé par `run.sh`, construit aussi le monitoring.
Après une modification des modèles, l'image Docker du job Cloud Run doit être reconstruite.

### Garde-fou de coût

`maximum_bytes_billed` est fixé à 1 Go par requête dans `data/dbt/profiles.yml`.

### Rapport de visualisation

Un rapport Data Studio (gratuit) lit le jeu `dbt_dev_monitoring` : fraîcheur, volumes, coûts.
Il n'est pas versionné dans ce dépôt.

## Exécution du pipeline avec Docker

### 1. Prérequis

- Docker Desktop
- Google Cloud CLI
- Accès au projet GCP `lioracrypt`

### 2. Authentification Google Cloud

```cmd
gcloud auth application-default login
```

### 3. Construction de l'image Docker

Depuis la racine du projet :

```cmd
docker build -t lioracrypt-test .
```

### 4. Exécution du conteneur (Windows CMD)

```cmd
docker run --rm -v "%APPDATA%\gcloud:/credentials:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/credentials/application_default_credentials.json lioracrypt-test
```

Le conteneur exécute automatiquement le script `run.sh` :

- Récupération des données Binance.
- Chargement des données dans BigQuery.
- Transformation et tests avec dbt.

Les identifiants Google Cloud sont montés en lecture seule et ne sont pas intégrés à l'image Docker.