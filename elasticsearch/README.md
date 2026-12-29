# Elasticsearch — Smart Building Monitoring

Les pipelines CSV et JSON écrivent par défaut dans `iot-logs-test`. Leurs
rejets sont dirigés vers `iot-logs-ingest-errors`. Flask, le dashboard et Kibana
continuent d’interroger `iot-logs-test`.

## Installation

Depuis la racine, avec Elasticsearch 8.19.23 démarré via Docker Compose.

```bash
sh elasticsearch/install.sh
```

Le script enregistre le template et la politique via l’API. Il est relançable
et accepte `ELASTICSEARCH_URL` si Elasticsearch est servi ailleurs que sur
`http://localhost:9200`. Sur une nouvelle installation, l’exécuter avant le
premier import pour que l’index créé par Logstash reçoive le mapping.

## Template et mapping

`smart-building-logs-template` cible `iot-logs-test` et `iot-logs-telemetry-*`
avec une priorité de 200. Il définit un shard primaire et zéro réplica pour
le cluster de démonstration à un seul nœud. L’index de rejet est hors du périmètre.

| Champs | Type pour les nouveaux index | Usage |
| --- | --- | --- |
| `@timestamp` | `date` | Filtrage temporel et tri |
| `sensor_id`, `zone`, `log_type` | `text` et sous-champ `.keyword` | Recherche analysée et tolérante aux fautes, filtres exacts et agrégations |
| `meter_id`, `tags`, `source_application` | `keyword` | Regroupements, filtres et provenance |
| `temperature`, `humidity`, `co2` | `float` | Mesures environnementales décimales |
| `power_w` | `double` | Puissance en watts, type déjà prévu par `kibana/power-mapping.json` |
| `message` | `text` | Contenu textuel facultatif |
| `host.ip` | `ip` | Adresse réseau ajoutée par l’entrée HTTP Logstash |

Le statut environnemental est calculé par Flask. Les documents examinés
ne justifient pas de déclaration pour `sensor_type`, `status` ou `location`.
Les champs supplémentaires restent pris en charge par le mapping dynamique.

Le template agit à la création d’un index. L’index applicatif existant conserve
son mapping initial, notamment `humidity` en `long`, qui tronque les fractions
pour les recherches et agrégations même si `_source` garde la valeur envoyée.
Une migration ultérieure vers un nouvel index nécessiterait un contrôle des
lectures Flask et Kibana avant la bascule.

## Rétention à activation explicite

`smart-building-telemetry-90d` garde l’index en phase hot, puis le supprime à
partir de 90 jours d’âge. L’âge est calculé pour l’index, indépendamment de
la date de chaque relevé. La politique convient aux index datés qui cessent
de recevoir des écritures. Elle est associée explicitement à un nouvel index
de test ou à une série d’index dédiée. `iot-logs-test` et le journal de rejet
restent hors de cette rétention.

```bash
ES=http://localhost:9200
INDEX="iot-logs-telemetry-demo-$(date +%s)"
curl -fsS "$ES/_index_template/smart-building-logs-template"
curl -fsS -X POST "$ES/_index_template/_simulate_index/$INDEX"
curl -fsS -X PUT "$ES/$INDEX"
curl -fsS "$ES/$INDEX/_mapping"
curl -fsS -X PUT "$ES/$INDEX/_settings" -H 'Content-Type: application/json' \
  -d '{"index.lifecycle.name":"smart-building-telemetry-90d"}'
curl -fsS "$ES/_ilm/policy/smart-building-telemetry-90d"
curl -fsS "$ES/$INDEX/_ilm/explain"
curl -fsS "$ES/iot-logs-test/_ilm/explain"
```

Pour tester Logstash, utiliser un conteneur d’essai avec les deux configurations
du projet et définir `LOGSTASH_INDEX` sur un nouvel index `iot-logs-telemetry-*`
ainsi que `LOGSTASH_ERROR_INDEX` sur un nom de test distinct. Vérifier ensuite
les types via `_mapping` ou `_field_caps`, et les recherches et agrégations via
`_search`. La DLQ Logstash reste destinée aux rejets de documents par
Elasticsearch, tels que les conflits de mapping.
