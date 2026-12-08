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

L'API accepte les fichiers UTF-8 CSV, JSON et TXT via `POST /api/upload`
(champ multipart `file`). Chaque log doit contenir `sensor_id`, `zone` et
`log_type`. Un relevé complet contient `temperature`, `humidity` et `co2` et
est enregistré avec `log_type: environment`.
Le CO₂ s'exprime en ppm (nombre fini entre 0 et 1 000 000, avec un point
pour les décimales). Un ancien CSV ou JSON avec température et humidité
mais sans CO₂ reste accepté et garde son type. Le TXT et les relevés déclarés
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
