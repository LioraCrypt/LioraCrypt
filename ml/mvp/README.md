# LioraCrypt — ML MVP simplifié

Service expérimental BTCEUR uniquement. À partir de la dernière bougie journalière UTC clôturée, le modèle estime la classe du rendement à la clôture du lendemain : `achat` (> +1 %), `vente` (< −1 %), `conserver` (entre les deux, bornes incluses). Les scores de classe ne sont pas calibrés et ne représentent pas des probabilités fiables de réussite d'une transaction. Pas d'ordre de trading.

## 0. Comprendre le code avant de le lancer

| Fichier | Fonction |
|---|---|
| `features.py` | Nettoyer, vérifier les dates, calculer les sept indicateurs et, pour l'entraînement, la cible |
| `train.py` | Entraîner la configuration choisie et sauvegarder le modèle (manuel) |
| `predict.py` | Charger le joblib une fois au démarrage ; calculer le signal sur la dernière bougie |
| `bigquery_client.py` | Lire 60 jours de BTCEUR dans BigQuery ; éventuellement écrire une prévision |
| `main.py` | Trois endpoints FastAPI, appelle les fonctions précédentes |
| `artifacts/model.joblib` | Modèle déjà entraîné et métadonnées intégrées |
| `Dockerfile` | Emballe uniquement les fichiers nécessaires au service Cloud Run |

Le modèle ne connaît pas BigQuery. La fonction `predict(raw)` reçoit un DataFrame, calcule `X`, appelle `MODEL.predict(X)` et retourne un dictionnaire. FastAPI transforme ce dictionnaire en JSON. Le pipeline d'ingestion de l'équipe ne connaît pas le modèle non plus.

Architecture : Binance → pipeline existant (`fetch/load/dbt`) → BigQuery `fct_daily_klines` → service Cloud Run ML, appelé à la demande par le backend principal → application. Le stockage des prévisions est facultatif. Aucun ordonnanceur ML, aucun réentraînement automatique, aucun déclenchement du pipeline par le ML.

### Les sept variables

- `daily_return` : rendement de la clôture par rapport à la veille.
- `ecart_ma_7j`, `ecart_ma_30j` : clôture / moyenne mobile − 1.
- `amplitude_jour` : (plus haut − plus bas) / ouverture.
- `volume_relatif_7j` : volume / moyenne sur sept jours.
- `volatility_30d_annualized` : écart-type des 30 log-rendements × racine de 365.
- `jour_semaine` : lundi=0, dimanche=6.

31 bougies consécutives sont nécessaires pour 30 rendements. On demande 60 jours à BigQuery pour garder une marge. Les données doivent être à jour (bougie d'hier UTC), valides et continues. La date de prévision est la journée UTC qui suit la bougie, pas une période glissante de 24 heures après l'appel.

## 1. Installer et tester en local (Windows / Git Bash)

Décompresser l'archive et placer `mvp/` dans `ml/` de votre dépôt (sans remplacer les dossiers d'expérimentation). Si tu avais déjà installé un ancien `ml/mvp`, sauvegarde-le et remplace ce seul dossier. Ne pas modifier le reste du repo.

Depuis `ml/mvp`, avec Python 3.13 (modèle créé sous 3.13.5) :

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m pip install httpx
python -m unittest discover -s tests -v
```

Linux/macOS : `source .venv/bin/activate` à la place. Les versions ML sont verrouillées pour pouvoir charger le joblib. Le SDK BigQuery est dans les dépendances, mais les tests utilisent des simulations pour éviter une connexion au cloud. `httpx` est nécessaire uniquement pour les tests.

Lancer en mode démonstration :

```bash
export LOCAL_CSV=demo/btceur_400j.csv
python -m uvicorn main:app --reload --port 8000
```

Ouvrir http://localhost:8000/docs (Swagger). Déplier POST `/predict` → Try it out → Execute. Corps JSON :

```json
{"symbol":"BTCEUR","store":false}
```

Le CSV fourni s'arrête au 02/12/2026, donc la prévision concerne le 03/12/2026. Signal attendu : `vente` ; scores achat 0.324212, conserver 0.276829, vente 0.398959 (arrondis). En démo `is_stale=true` après cette date et `data_mode=csv`. Aucun stockage autorisé. Ce n'est pas une prédiction actuelle. Arrêter Uvicorn avec Ctrl+C.

## 2. Tester sur le vrai BigQuery

Projet `lioracrypt`, localisation du dataset `EU`, table `lioracrypt.dbt_dev_marts.fct_daily_klines`. Ces valeurs sont directement dans `bigquery_client.py` : pas de configuration supplémentaire. Vérifier la localisation réelle si nécessaire : `bq show --format=prettyjson lioracrypt:dbt_dev_marts`.

Prérequis : Google Cloud CLI installé et compte Google autorisé à lire le dataset et lancer des requêtes. Lancer dans le même terminal :

```bash
unset LOCAL_CSV
unset ENABLE_STORAGE
gcloud auth application-default login
gcloud auth application-default set-quota-project lioracrypt
python -m uvicorn main:app --port 8000
```

Ne pas créer de clé JSON ; ADC (Application Default Credentials) permet à la bibliothèque Python d'utiliser ton compte local. Si un quota-project est refusé, demander le droit `serviceusage.services.use` ou la procédure d'authentification de l'équipe.

Ouvrir Swagger, exécuter POST `/predict` avec `store:false`.

- HTTP 200 : prédiction, avec `data_mode=bigquery` et `is_stale=false`.
- HTTP 409 : données anciennes, incomplètes, discontinues ou incompatibles avec la période d'entraînement ; lire `detail`.
- HTTP 503 : source ou modèle indisponible ; lire le log Uvicorn pour identifier la cause (IAM, réseau, budget de scan…).
- HTTP 400 : stockage demandé alors que non activé ; 422 : paire non prise en charge / JSON invalide.

**Situation observée le 10/12/2026 :** dernière bougie 07/12 au lieu du 09/12. HTTP 409 est attendu tant que le pipeline n'a pas actualisé la table. Le script `sql/check_source.sql` est en lecture seule et permet de vérifier les 60 derniers jours. `sql/check_pipeline_freshness.sql` compare RAW, staging et mart. Le code n'actualise jamais la table et ne contourne pas le contrôle de fraîcheur.

Le client BigQuery limite le volume facturable de chaque requête de lecture à 1 GB. C'est un garde-fou par requête, pas un budget global. La fenêtre de 60 jours ne garantit pas une réduction proportionnelle du scan (partitionnement, clustering, type de table/vue).

## 3. Déployer Cloud Run — après accord de l'équipe

Région confirmée du pipeline : `europe-west9` (Paris). On choisit aussi `europe-west9` pour le ML, tandis que BigQuery reste en `EU`. Le service ML est indépendant du job `lioracrypt-pipeline` et de l'API principale. Aucune modification du Scheduler, de dbt ou de l'API principale.

Prérequis IAM, à faire avec la personne qui gère GCP :

1. Créer un compte de service dédié `lioracrypt-ml@lioracrypt.iam.gserviceaccount.com` (ou utiliser le compte dédié convenu avec l'équipe).
2. Lui donner BigQuery Job User (`roles/bigquery.jobUser`) au niveau projet, et BigQuery Data Viewer (`roles/bigquery.dataViewer`) sur le dataset source ou sur les tables nécessaires. Si la source est une vue, vérifier également les permissions sur les sources sous-jacentes ou les vues autorisées.
3. Le déployeur doit avoir les droits Cloud Run, Cloud Build, Artifact Registry et le droit d'utiliser le compte de service (`iam.serviceAccounts.actAs`). Vérifier que les API correspondantes sont activées et que le build dispose des droits requis.
4. Ne donner le droit d'invoquer le ML qu'aux utilisateurs/services autorisés (`roles/run.invoker` sur le service ML).

Depuis `ml/mvp` (ou téléverser ce dossier dans Cloud Shell), authentification CLI avec `gcloud auth login` si nécessaire :

```bash
gcloud run deploy lioracrypt-ml \
  --source . \
  --project lioracrypt \
  --region europe-west9 \
  --service-account lioracrypt-ml@lioracrypt.iam.gserviceaccount.com \
  --no-allow-unauthenticated \
  --min-instances 0 --max-instances 1 \
  --cpu 1 --memory 1Gi --timeout 120
```

Le compte de service ci-dessus est proposé, pas vérifié comme existant. Adapter si nécessaire. Cloud Build construit l'image via le Dockerfile, puis Cloud Run héberge l'API. `--source` peut utiliser/créer un dépôt Artifact Registry de build distinct du dépôt existant `lioracrypt` ; il ne remplace pas l'image du pipeline. Aucune clé JSON. L'instance minimale à zéro évite une instance permanente au repos (avec facturation à la requête par défaut) ; stockage d'image, builds, requêtes et autres consommations peuvent rester facturables. Le maximum d'une instance est un choix MVP pour limiter le parallélisme, pas un plafond de dépenses. Aucune ressource n'a été créée par l'assistant.

Test distant avec un compte qui possède le rôle Invoker :

```bash
URL=$(gcloud run services describe lioracrypt-ml \
  --project lioracrypt --region europe-west9 --format='value(status.url)')
curl "$URL/health" -H "Authorization: Bearer $(gcloud auth print-identity-token)"
curl -X POST "$URL/predict" \
  -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCEUR","store":false}'
```

Ne pas mettre de jeton ou de clé dans un frontend public. L'API principale de l'équipe pourra appeler cette URL privée avec un ID token dont l'audience est l'URL du service et un compte de service ayant le rôle Invoker. Ce branchement sera fait après validation avec les collègues.

## 4. Stockage des prévisions — facultatif, plus tard

Après accord pour créer la table, exécuter `sql/create_predictions.sql` dans BigQuery. Le compte du ML doit avoir les droits d'écriture sur cette table (par exemple BigQuery Data Editor limité à `ml_predictions`, et non sur les marts entiers).

En local : `export ENABLE_STORAGE=1`, redémarrer Uvicorn en mode BigQuery. Dans Cloud Run :

```bash
gcloud run services update lioracrypt-ml \
  --project lioracrypt --region europe-west9 \
  --update-env-vars ENABLE_STORAGE=1
```

Puis envoyer `{"symbol":"BTCEUR","store":true}`. Le JSON contient `stored:true` seulement si l'insertion ne renvoie pas d'erreur ; en cas d'échec, `stored:false` avec `storage_warning`. Chaque appel enregistré est un événement ; le script `sql/evaluate_predictions.sql` ne retient que la première prévision valide par date et version, et compare au signal réel après clôture. Les jours sans appel ne produisent pas de prévision. Il n'y a pas de cache ni de déduplication des requêtes ML côté service : pour un MVP, les requêtes répétées sont recalculées.

## 5. Réentraîner le modèle — pas nécessaire maintenant

Le modèle d'origine `btceur-852987a6a531` est livré avec ses résultats (`artifacts/metadata.json`, `cv_results.csv`, `test_results.txt`). F1 validation achat/vente 0,380 ; accuracy test historique 44,0 %, F1 macro 0,413. La baseline majoritaire atteint 50 % d'accuracy ; le modèle n'a pas démontré de rentabilité. Ce test a déjà été observé lors des expérimentations. Les scores concernent le modèle avant le refit final, pas une mesure prospective du fichier livré.

`train.py` n'effectue plus la recherche d'hyperparamètres : il utilise la configuration retenue. Il demande cinq ans d'historique plus 30 jours de chauffe, calcule les sept features et le signal du lendemain, exclut la dernière cible inconnue, entraîne puis sauvegarde un nouvel artefact sans écraser l'ancien par défaut :

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python train.py \
  --csv ../large_evaluation/btceur_fct_daily_klines.csv
```

Résultat : `artifacts/retrained.joblib`. Avant de remplacer `artifacts/model.joblib`, évaluer le nouveau modèle sur des données temporelles mises de côté, puis versionner les nouveaux résultats et redéployer. Le nouveau modèle ne reprend pas les scores historiques de l'ancien. `metadata.json` et les CSV d'audit fournis documentent exclusivement le modèle d'origine. Le protocole complet de sélection est conservé dans l'archive précédente `LioraCrypt_ML_MVP_Integration.zip` et les notebooks du projet.

## 6. Contrôles effectués et limites

- Modèle joblib original strictement identique (SHA-256 : `63f7343854df134172b49ba200d86e3f993734fa9bb19efe3f7c9dd70a84fd4c`).
- Sept features et cibles strictement identiques à l'ancien code sur 2 526 bougies du CSV long.
- Signaux et probabilités identiques sur les 2 467 fenêtres de 60 jours comparées à l'historique entier (écarts numériques mineurs des rolling calculations tolérés pour les features).
- Reconstruction de contrôle sur 1 826 lignes : probabilités strictement identiques sur 2 496 dates utilisables de l'historique. Le modèle livré n'a pas été remplacé par cette reconstruction.
- Dix tests automatisés locaux réussis (y compris les cas d'erreur et stockage simulés). Ils ne sont pas un test de la connexion GCP.
- Le SDK BigQuery, les identifiants réels, le build Docker, le SQL de stockage et les permissions n'ont pas été testés sur le cloud. Aucun déploiement ni changement de scheduler effectué.

## 7. Organisation avec l'équipe

Le Scheduler actuel `0 0,12 * * FRI,SAT,SUN` (UTC) programme six exécutions par semaine. Proposer `15 0 * * *` (UTC), soit sept exécutions par semaine à 00h15 UTC, après la clôture Binance, sans changer le pipeline lui-même. Vérifier le rattrapage des journées manquées et les coûts BigQuery avec l'équipe. Ne pas modifier le Scheduler sans accord.

Documentation officielle :
- ADC : https://cloud.google.com/docs/authentication/provide-credentials-adc
- IAM BigQuery : https://cloud.google.com/bigquery/docs/access-control
- Cloud Run depuis le code source : https://cloud.google.com/run/docs/deploying-source-code
- Authentification service à service : https://cloud.google.com/run/docs/authenticating/service-to-service
