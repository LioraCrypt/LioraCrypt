# LioraCrypt — Machine Learning

Service de classification à J+1 des paires `BTCEUR`, `BTCUSDT`, `ETHEUR`, `ETHUSDT`, `SOLEUR` et `SOLUSDT`. Les prédictions sont calculées à la demande ; aucun entraînement ni traitement ML planifié n'est nécessaire.

## 1. Modèle

Un `HistGradientBoostingClassifier` par paire, avec les mêmes hyperparamètres et sept variables : `daily_return`, `ecart_ma_7j`, `ecart_ma_30j`, `amplitude_jour`, `volume_relatif_7j`, `volatility_30d_annualized`, `jour_semaine`.

À partir de la dernière bougie journalière clôturée (UTC), le modèle classe le rendement de clôture à clôture du jour suivant :

- `achat` : rendement strictement supérieur à +1 % ;
- `vente` : rendement strictement inférieur à −1 % ;
- `conserver` : rendement compris entre −1 % et +1 % inclus.

Ces signaux sont des classes expérimentales ; les scores du modèle ne sont pas calibrés et ne constituent pas une preuve de performance financière.

Les six modèles et leurs métadonnées sont regroupés dans `artifacts/model.joblib` et chargés au démarrage de l'API. `artifacts/model.json` contient les métadonnées lisibles, et `artifacts/model.csv` les résultats de l'évaluation temporelle.

Données d'entraînement : `data/history.csv` contient 14 476 bougies clôturées, jusqu'au 10/12/2026. Sources : historique local BTCEUR (depuis le 03/01/2020), API publique Binance pour les cinq autres paires (jusqu'au 29/02/2024), export BigQuery pour les six paires (du 16/02/2024 au 10/12/2026). Les 70 bougies communes Binance/BigQuery et les 1 021 bougies communes BTCEUR local/BigQuery sont identiques sur les cinq valeurs OHLCV. Les historiques fusionnés sont continus, sans doublons ni valeurs manquantes. La source BigQuery est prioritaire sur les dates communes.

La durée d'entraînement est choisie par paire parmi 1, 2, 3 ou jusqu'à 5 ans, selon le F1 moyen des classes achat et vente sur trois fenêtres temporelles de 90 jours (17/09/2025–13/06/2026). La fenêtre de 5 ans est tronquée au début de l'historique disponible si nécessaire. Les 180 dates cibles du 14/06/2026 au 10/12/2026 servent au test, sans sélection sur ses résultats. Les hyperparamètres fixes avaient déjà été sélectionnés lors d'expérimentations antérieures sur BTCEUR, dont les périodes recoupent ce test. Il ne s'agit pas d'une validation prospective indépendante.

| Paire | Durée retenue | F1 macro test | F1 achat/vente test |
|---|---:|---:|---:|
| BTCEUR | 2 ans | 0,361 | 0,277 |
| BTCUSDT | 3 ans | 0,339 | 0,278 |
| ETHEUR | 3 ans | 0,423 | 0,429 |
| ETHUSDT | 5 ans | 0,373 | 0,308 |
| SOLEUR | 3 ans | 0,372 | 0,334 |
| SOLUSDT | 2 ans | 0,334 | 0,269 |

Le modèle final de chaque paire est réentraîné sur la durée retenue, avec toutes les cibles connues jusqu'au 10/12/2026. Les résultats de validation détaillés sont dans `artifacts/model_validation.csv`. `artifacts/model.csv` contient également les comparateurs naïfs et les scores avec un historique fixe plafonné à cinq ans. Les performances restent modestes : en moyenne, le F1 macro dépasse la référence toujours conserver, mais l'accuracy est inférieure. Les six modèles ne constituent pas une stratégie de trading validée.

## 2. Fichiers

| Fichier | Rôle |
|---|---|
| `features.py` | Préparation des données, indicateurs, cible d'entraînement et liste des paires |
| `train.py` | Sélection de la durée, évaluation temporelle, entraînement et sérialisation |
| `predict.py` | Chargement des modèles, contrôle de fraîcheur et prédiction |
| `bigquery_client.py` | Lecture BigQuery et stockage facultatif |
| `main.py` | API FastAPI |
| `artifacts/` | Modèles entraînés, métadonnées et scores |
| `data/history.csv` | Historique reproductible d'entraînement |
| `demo/pairs.csv` | 60 dernières bougies historiques par paire pour les tests locaux |
| `sql/` | Diagnostic des données, stockage facultatif et évaluation des prévisions |
| `tests/` | Tests automatisés |
| `Dockerfile` | Conteneur du service Cloud Run |

## 3. Installation et tests locaux

Depuis `ml/mvp`, avec Python 3.13 (commandes Git Bash sous Windows) :

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m pip install httpx
python -m unittest discover -s tests -v
```

Démarrage sans GCP, à partir du CSV de démonstration :

```bash
export LOCAL_CSV=demo/pairs.csv
python -m uvicorn main:app --port 8000
```

Swagger : http://localhost:8000/docs. Le mode CSV accepte les données historiques et indique `is_stale: true` si elles ne sont pas à jour. Il ne permet pas le stockage des prévisions.

## 4. API

| Méthode | Route | Fonction |
|---|---|---|
| GET | `/health` | État du service et modèles disponibles |
| GET | `/pairs` | Liste des six symboles |
| GET | `/model?symbol=ETHUSDT` | Métadonnées du modèle choisi (BTCEUR par défaut) |
| POST | `/predict` | Prédiction pour la paire choisie |

Corps JSON de `POST /predict` :

```json
{"symbol": "ETHUSDT", "store": false}
```

`symbol` vaut `BTCEUR` par défaut. `store` est facultatif et vaut `false` par défaut. La réponse contient notamment `symbol`, `signal`, `probabilities`, `as_of_date`, `target_date`, `model_version`, `data_mode`, `is_stale` et `stored`.

Codes HTTP : `200` succès ; `400` stockage non activé ; `409` données obsolètes, manquantes ou invalides ; `422` requête invalide ou paire non supportée ; `503` source ou modèle indisponible.

## 5. BigQuery

Source : `lioracrypt.dbt_dev_marts.fct_daily_klines` (localisation EU). Colonnes : `symbol`, `trade_date`, `close_time`, `open_price`, `high_price`, `low_price`, `close_price`, `base_volume`.

Le service lit uniquement les bougies clôturées de la paire demandée sur une fenêtre de 60 jours. Il calcule ensuite les features en Python. Il exige au moins 31 bougies consécutives et, hors mode démo, une dernière bougie datée d'hier UTC. La source doit donc être actualisée quotidiennement. Le service ML ne déclenche pas le pipeline d'ingestion. Le SQL utilise un paramètre `@symbol` et une limite de lecture facturable de 1 Go par requête.

Connexion locale (ADC, compte Google autorisé sur le projet) :

```bash
unset LOCAL_CSV
gcloud auth application-default login
gcloud auth application-default set-quota-project lioracrypt
python -m uvicorn main:app --port 8000
```

`sql/check_source.sql` vérifie la disponibilité et la fraîcheur des six paires. Aucun changement de schéma dbt n'est requis.

## 6. Réentraînement manuel (facultatif)

```bash
python train.py --csv data/history.csv --output artifacts/retrained.joblib
```

Le CSV doit contenir les six symboles, des bougies clôturées et les sept colonnes présentes dans `data/history.csv`, avec suffisamment d’historique continu pour les fenêtres de validation. Le script compare à nouveau les quatre durées, puis entraîne les six modèles. Les fichiers d’audit des premières expérimentations ne participent pas à l’inférence. Aucun téléchargement BigQuery automatique n'est réalisé par `train.py`. Les nouveaux artefacts sont écrits sans écraser le modèle actif. Après validation, remplacer `artifacts/model.joblib` et les fichiers associés `.json`, `.csv` et `_validation.csv` par les nouveaux artefacts, puis redémarrer ou redéployer le service. Conserver les versions de bibliothèques de `requirements.txt` pour charger les fichiers joblib.

## 7. Déploiement Cloud Run

Le Dockerfile embarque les six modèles, les dépendances et l'API. Le compte de service d'exécution doit pouvoir exécuter des requêtes BigQuery et lire la table source. L'authentification est automatique via ADC sur Cloud Run, sans clé JSON. Les répertoires `data/`, `demo/`, `audit/`, `tests/` et `sql/` sont exclus du contexte de déploiement.

Exemple de déploiement privé, à partir du dossier `ml/mvp` (remplacer `SERVICE_ACCOUNT_EMAIL` par une identité autorisée) :

```bash
gcloud run deploy lioracrypt-ml \
  --source . --project lioracrypt --region europe-west9 \
  --service-account SERVICE_ACCOUNT_EMAIL \
  --no-allow-unauthenticated --min-instances 0 --max-instances 1 \
  --cpu 1 --memory 1Gi --timeout 120
```

Test authentifié :

```bash
gcloud run services proxy lioracrypt-ml --project lioracrypt --region europe-west9 --port 8080
```

Swagger : http://localhost:8080/docs. Avec zéro instance minimale et la facturation à la requête, le service peut descendre à zéro au repos. Les builds, le stockage et les requêtes peuvent générer des frais.

## 8. Stockage des prévisions (facultatif)

Exécuter `sql/create_predictions.sql`, autoriser l'identité d'exécution à écrire dans `lioracrypt.dbt_dev_marts.ml_predictions`, puis définir `ENABLE_STORAGE=1` dans l'environnement du service. Utiliser `"store": true` dans la requête de prédiction. La table contient le symbole, la date cible, le signal, les scores et la version du modèle. `sql/evaluate_predictions.sql` compare les prévisions enregistrées aux rendements effectivement observés, par paire et version. L'échec du stockage ne bloque pas la prédiction ; la réponse indique `stored: false` et un avertissement.
