# Smart Building Monitoring

Application de monitoring et d'analyse de logs
pour un environnement IoT / Smart Building.

## Objectif

Centraliser, traiter, rechercher et analyser les logs
provenant des capteurs d'un bâtiment intelligent.

## Technologies

- Docker et Docker Compose
- Elasticsearch
- Logstash
- Kibana
- MongoDB
- Redis
- Python / Flask (backend prévu)

## Organisation

- logstash/ : configuration des pipelines Logstash
- data/ : données de test locales
- docs/ : documentation et diagrammes

## Avancement

Sprint 2 : Configuration de l'infrastructure Docker et ELK.# smart-building-monitoring

## Importer des logs

Voir [les cinq catégories, les champs et les exemples](backend/docs/log-categories.md).

L'API accepte les fichiers UTF-8 CSV, JSON et TXT via `POST /api/upload`
(champ multipart `file`). Chaque relevé environnemental doit contenir
`sensor_id`, `zone` et
`log_type`. Un relevé complet contient `temperature`, `humidity` et `co2` et
est enregistré avec `log_type: environment`.
Le CO₂ s'exprime en ppm (nombre fini entre 0 et 1 000 000, avec un point
pour les décimales). Un ancien CSV ou JSON avec température et humidité
mais sans CO₂ reste accepté et garde son type. Le TXT historique et les relevés déclarés
`environment` nécessitent les trois mesures.

Un fichier TXT commence par un en-tête et contient un log par ligne.
Le séparateur est `|`. Chaque ligne a autant de colonnes que l'en-tête.
Les espaces autour des champs et les lignes blanches sont ignorés.
Le caractère `|` est réservé au séparateur.

```text
sensor_id|zone|log_type|temperature|humidity|co2
sensor-txt-01|salle-1|environment|25.4|48|900
sensor-txt-02|salle-2|environment|25.5|52|1250.5
```

Depuis la racine du projet, avec Flask et les services Docker démarrés :

```bash
cookies=$(mktemp)
token=$(curl -fsS -c "$cookies" http://localhost:5000/api/csrf-token |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["csrf_token"])')
for format in csv json txt; do
  curl -fsS -b "$cookies" -H "X-CSRFToken: $token" \
    -F "file=@backend/test_files/logs.$format" http://localhost:5000/api/upload
done
rm -f "$cookies"
```

Le fichier `backend/test_files/invalid.txt` contient des cas à rejeter.
Pour lancer les tests automatisés sans écrire dans Elasticsearch ni MongoDB :

```bash
cd backend
venv/bin/python -m unittest discover -s tests
```

## Dashboard Kibana

Dans le menu de l'application, ouvrez **Dashboard Kibana**. Il affiche
l'objet **Smart Building Monitoring** depuis Kibana sur le port Compose
`5601`. La période par défaut est de 30 jours et le rafraîchissement
est réglé à 60 secondes. Le filtre temporel de Kibana s'applique aux
graphiques, au tableau et à la jauge par compteur. La température horaire
ouvre le dashboard, puis la carte thermique et la jauge sont côte à côte.
La carte thermique compte les alertes déclarées et les relevés hors seuil.

Le bouton **Exporter en JSON** télécharge l’état enregistré avec les
visualisations et la vue de données. Une copie se trouve dans
`kibana/exports/smart-building-monitoring.json`. Pour restaurer la
sauvegarde, utilisez l’export natif NDJSON ci-dessous, ou convertissez un
JSON téléchargé avec cette commande.

```bash
python3 -c 'import json,sys; [print(json.dumps(obj)) for obj in json.load(sys.stdin)]' \
  < smart-building-monitoring.json > smart-building-monitoring.ndjson
```

Pour restaurer le dashboard et ses panneaux, importez
`kibana/exports/smart-building-monitoring.ndjson` dans **Stack Management →
Saved Objects → Import** sous Kibana 8.19.23. Le fichier est un export natif
avec les références. Les graphiques interrogent l'index existant
`iot-logs-test`. L'alternative en ligne de commande est :

```bash
curl -fsS -H 'kbn-xsrf: import' \
  -F 'file=@kibana/exports/smart-building-monitoring.ndjson' \
  http://localhost:5601/api/saved_objects/_import?overwrite=true
```

### Relevés de puissance

Un compteur peut envoyer à `POST /api/upload` un fichier JSON contenant un
objet ou un tableau d'objets. Le même parcours accepte des colonnes équivalentes
en CSV ou TXT. Chaque relevé de puissance contient :

- `meter_id` : identifiant stable du compteur.
- `zone` : zone du bâtiment.
- `power_w` : nombre fini strictement positif, en watts.
- `@timestamp` : instant mesuré au format ISO 8601 avec fuseau, par exemple
  `2026-12-08T10:00:00Z`.

Flask transmet le relevé à Logstash avec `log_type: power`. L'exemple
`backend/test_files/power-example.json` contient une valeur fictive pour les
tests automatisés. Gardez-le hors de l'index de mesures réelles. Avant la
première ingestion dans un nouvel environnement, appliquez le mapping à
l'index existant :

```bash
curl -fsS -X PUT http://localhost:9200/iot-logs-test/_mapping \
  -H 'Content-Type: application/json' \
  --data-binary @kibana/power-mapping.json
```

La jauge utilise les anciens relevés power et les relevés électriques energy.
Elle affiche en W le dernier relevé d’un compteur dans la période choisie.
La mesure est signalée comme historique si elle dépasse la fenêtre de fraîcheur.

Un périmètre de compteurs indépendants peut être configuré pour afficher
le total actuel. Le total est affiché si chacun a un relevé valide dans la
fenêtre de fraîcheur. Choisissez le compteur principal seul s’il couvre les
sous-compteurs, ou des compteurs aux périmètres disjoints.

| Variable de génération | Valeur |
| --- | --- |
| SBM_ENERGY_METERS | Identifiants réels disjoints, séparés par des virgules |
| SBM_POWER_MAX_AGE_MINUTES | Fraîcheur en minutes, 15 par défaut |
| SBM_POWER_GAUGE_MAX_W | Échelle visuelle de la barre, 5 000 W par défaut |

Configurez ces variables avant de lancer `python3 kibana/build_dashboard.py` et
importez le résultat avec écrasement. Les graphiques présentent les moyennes
d'échantillons par intervalle (30 zones ou compteurs au plus). Le tableau
présente la dernière mesure dans la période sélectionnée pour les 30 premiers
compteurs par identifiant.

Le panneau **Énergie consommée · Chauffage (kWh)** affiche le dernier relevé
de chauffage dans la période sélectionnée. Il ne somme pas les relevés du lot.
Le calcul de référence dans `kibana/energy_estimate.py` trie les mesures, intègre
par trapèzes et retourne les kWh estimés et la durée couverte par compteur.
Il ignore les longues coupures, les changements de session lorsque le champ
`session_id` est fourni, et les intervalles adjacents aux horodatages
contradictoires. Avant l'automatisation, fixer la cadence, synchroniser les
horloges et découper les séries par session ou événement de redémarrage.
Un compteur à cumul kWh permet aussi un calcul par différence, avec traitement
de ses remises à zéro. Publier les estimations et leur couverture dans un
index dérivé préservera les relevés d'origine.

### Tester les relevés de puissance

Les fichiers `power-example.json`, `power-multiple.json` et
`power-invalid.json` dans `backend/test_files/` contiennent uniquement des
données fictives. Le fichier multi-compteurs contient deux mesures pour chacun
de trois compteurs indépendants, dans un ordre différent de la chronologie.
Le fichier invalide est testé une ligne à la fois pour vérifier toutes les
erreurs, puis en une fois pour vérifier le rejet du lot.

Depuis `backend/` :

```bash
venv/bin/python -m unittest discover -s tests -v
venv/bin/python tests/check_power_pipeline.py
```

Le premier test simule Logstash et MongoDB. Le second nécessite que les
services Compose Elasticsearch et Logstash soient démarrés et que
`docker` soit accessible. Il utilise la route Flask avec le jeton CSRF,
un conteneur Logstash temporaire et un index unique `sbm-power-integration-*`.
Le script arrête le conteneur temporaire et conserve l'index d'essai pour
inspection. Il lit le nombre de documents de `iot-logs-test` avant et après.
Le fichier invalide ne part jamais vers Logstash. Les exemples ne doivent pas
être importés via le frontend relié au pipeline habituel.

Depuis la racine, vérifiez les requêtes des panneaux et le calcul par
trapèzes sur l'index isolé à six relevés affiché par le test précédent.

```bash
python3 kibana/check_energy_dashboard.py <index-sbm-power-integration>
```

La carte thermique compte chaque relevé hors seuil une seule fois par zone et
heure. Elle affiche les 30 zones les plus touchées au maximum. Si les seuils
changent dans `backend/config.py`, régénérez les objets avec
`python3 kibana/build_dashboard.py`, réimportez les objets de ce dashboard
avec écrasement et exportez à nouveau le dashboard avec ses références.

## Module MongoDB

Voir [le schéma des collections et la configuration](backend/docs/mongodb.md).

## Pipelines Logstash

Compose charge les trois entrées de [pipelines.yml](logstash/pipelines.yml).
Flask valide le fichier avant tout envoi. Il transmet chaque enregistrement
à une seule entrée HTTP.

| Configuration | Entrée | Traitement |
| --- | --- | --- |
| [CSV](logstash/pipeline/csv-pipeline.conf) | 8082 sur l’hôte et dans le conteneur | Flask sérialise les colonnes validées dans un ordre fixe. Le filtre csv extrait les champs et le filtre json préserve les colonnes supplémentaires. Le filtre date lit l’horodatage ISO 8601 fourni. |
| [JSON](logstash/pipeline/json-pipeline.conf) | 8081 sur l’hôte, 8080 dans le conteneur | Le filtre json décode l’objet envoyé par Flask. Le filtre date normalise son horodatage ISO 8601. |
| [TXT](logstash/pipeline/txt-pipeline.conf) | 8083 sur l’hôte et dans le conteneur | Flask lit l’en-tête et les colonnes séparées par une barre verticale. Il transmet les relevés validés à l’entrée TXT. Le pipeline ajoute leur provenance et transmet le relevé à la normalisation commune avant indexation. |

Les étapes de normalisation convertissent les mesures numériques avec mutate, ajoutent
le format et le tag parsed aux événements traités et renseignent
source_application. Les relevés horodatés conservent l’instant fourni. Les
relevés sans date utilisent l’instant de réception. Les champs structurés ne
nécessitent aucune extraction grok et les zones ne fournissent aucune coordonnée.

Les événements valides vont dans iot-logs-test. Les rejets Logstash vont dans
iot-logs-ingest-errors avec le corps reçu et les tags de diagnostic. Logstash
journalise le pipeline et les tags de rejet. Une réponse HTTP de Logstash
confirme la mise en file. Les erreurs détectées par Flask avant l’envoi sont
renvoyées à l’utilisateur et enregistrées dans l’historique MongoDB.

Chaque pipeline possède une file persistante de 128 Mio dans le volume
logstash_data. Les sorties Elasticsearch disposent d’une DLQ et réessaient
en cas de coupure.
Les erreurs de document non récupérables prises en charge par la DLQ restent
sur disque pour inspection. Une requête HTTP dont l’issue est ambiguë ne fait
pas l’objet d’un nouvel envoi automatique par Flask. Le rejeu après arrêt
brutal de Logstash suit la sémantique au moins une fois de la file persistante.

Les URL d’ingestion Flask peuvent être adaptées avec LOGSTASH_URL et
LOGSTASH_CSV_URL et LOGSTASH_TXT_URL. Pour une instance de test, Logstash accepte LOGSTASH_ES_URL,
LOGSTASH_INDEX et LOGSTASH_ERROR_INDEX. Vérifier les trois pipelines via
GET http://localhost:9600/_node/stats/pipelines.

## Configuration Elasticsearch

Voir [l’installation du template, le mapping et la rétention](elasticsearch/README.md).
