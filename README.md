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

## Pipelines Logstash

Compose charge les deux entrées de [pipelines.yml](logstash/pipelines.yml).
Flask valide le fichier avant tout envoi. Il transmet chaque enregistrement
à une seule entrée HTTP.

| Configuration | Entrée | Traitement |
| --- | --- | --- |
| [CSV](logstash/pipeline/csv-pipeline.conf) | 8082 sur l’hôte et dans le conteneur | Flask sérialise les colonnes validées dans un ordre fixe. Le filtre csv extrait les champs et le filtre json préserve les colonnes supplémentaires. Le filtre date lit l’horodatage ISO 8601 fourni. |
| [JSON](logstash/pipeline/json-pipeline.conf) | 8081 sur l’hôte, 8080 dans le conteneur | Le filtre json décode l’objet envoyé par Flask. Le filtre date normalise son horodatage ISO 8601. Les relevés TXT validés empruntent cette entrée sous forme JSON et reçoivent le tag txt. |

Les deux pipelines convertissent les mesures numériques avec mutate, ajoutent
le format et le tag parsed aux événements traités et renseignent
source_application. Les relevés horodatés conservent l’instant fourni. Les
relevés sans date utilisent l’instant de réception. Les champs structurés ne
nécessitent aucune extraction grok et les zones ne fournissent aucune coordonnée.

Les événements valides vont dans iot-logs-test. Les rejets Logstash vont dans
iot-logs-ingest-errors avec le corps reçu et les tags de diagnostic. Logstash
journalise le pipeline et les tags de rejet. Une réponse HTTP de Logstash
confirme la mise en file. Les erreurs détectées par Flask avant l’envoi sont
renvoyées à l’utilisateur et enregistrées dans l’historique MongoDB.

Chaque pipeline possède une file persistante de 128 Mio et sa DLQ dans le
volume logstash_data. La sortie Elasticsearch réessaie en cas de coupure.
Les erreurs de document non récupérables prises en charge par la DLQ restent
sur disque pour inspection. Une requête HTTP dont l’issue est ambiguë ne fait
pas l’objet d’un nouvel envoi automatique par Flask. Le rejeu après arrêt
brutal de Logstash suit la sémantique au moins une fois de la file persistante.

Les URL d’ingestion Flask peuvent être adaptées avec LOGSTASH_URL et
LOGSTASH_CSV_URL. Pour une instance de test, Logstash accepte LOGSTASH_ES_URL,
LOGSTASH_INDEX et LOGSTASH_ERROR_INDEX. Vérifier les deux pipelines via
GET http://localhost:9600/_node/stats/pipelines.

## Configuration Elasticsearch

Voir [l’installation du template, le mapping et la rétention](elasticsearch/README.md).

## Module MongoDB

Voir [le schéma des collections et la configuration](backend/docs/mongodb.md).
