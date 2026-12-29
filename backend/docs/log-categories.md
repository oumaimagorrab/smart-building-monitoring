# Formats des relevés IoT

`POST /api/upload` accepte un fichier UTF-8 en CSV, JSON ou TXT. En JSON,
utiliser un objet pour un relevé ou un tableau d’objets pour plusieurs
relevés, y compris de catégories différentes. Le format JSON Lines n’est pas
pris en charge. En CSV, utiliser un en-tête et une virgule comme séparateur.
En TXT, utiliser un en-tête et le séparateur `|`. Une cellule vide en CSV ou
TXT représente un champ absent, et un champ obligatoire vide est rejeté.

| `log_type` | Champs obligatoires et règles |
| --- | --- |
| `sensor` | `sensor_id`, `zone`, `sensor_type` et la mesure correspondante. `temperature` exige `temperature`, `humidity` exige `humidity`, `light` exige `light_lux` et `co2` exige `co2_ppm`. Les autres mesures présentes sont aussi validées. |
| `alert` | `severity` (`warning` ou `critical`), `alert_type`, `source_sensor_id`, `message` et `zone`. `alert_type` identifie le phénomène signalé. |
| `maintenance` | `equipment_id`, `equipment_type`, `wear_percentage` (0 à 100) et `predicted_failure` (booléen). Un `message` peut détailler l’état ou l’action recommandée. |
| `energy` | `meter_id`, `energy_type` et sa mesure. `electricity` utilise `power_w`, `water` utilise `water_consumption_l` et `heating` utilise `heating_kwh`. Une valeur nulle au sens numérique, `0`, est autorisée. |
| `occupancy` | `room_id`, `occupancy_count` (entier positif ou nul) et `capacity` (entier strictement positif). Le nombre de personnes ne peut pas dépasser la capacité. `occupancy_rate` est un pourcentage de 0 à 100. Il est calculé s’il manque, ou validé avec une tolérance de 0,5 point pour l’arrondi. |

Les nouvelles catégories valident les nombres finis, les plages, et les
champs texte obligatoires non vides. L’humidité est exprimée en pourcentage,
le CO₂ en ppm et la température en degrés Celsius. `co2_ppm` est aussi
recopié vers `co2` pour les filtres et seuils existants. Un horodatage fourni
dans `@timestamp` (ou `timestamp`) doit être en ISO 8601 avec fuseau. Sans
horodatage, Logstash utilise l’instant de réception. Flask valide tout le lot
avant d’envoyer le premier relevé.

```json
[
  {"log_type":"sensor","sensor_id":"qa-temp","sensor_type":"temperature","zone":"salle-5","temperature":23.5},
  {"log_type":"occupancy","room_id":"salle-5","occupancy_count":11,"capacity":20}
]
```

Les relevés historiques `environment` et `power` gardent leurs règles.
L’ancien CSV ou JSON environnemental avec température et humidité sans CO₂
reste compatible. Les relevés `power` gardent leurs champs et leur horodatage
obligatoires, ainsi que la puissance strictement positive.

Les nouveaux champs ont des types explicites dans le template Elasticsearch
et dans `elasticsearch/iot-categories-mapping.json`. Pour les ajouter à
une installation qui possède déjà `iot-logs-test`, depuis la racine.

```bash
sh elasticsearch/install.sh
curl -fsS -X PUT http://localhost:9200/iot-logs-test/_mapping \
  -H 'Content-Type: application/json' \
  --data-binary @elasticsearch/iot-categories-mapping.json
docker compose restart logstash
```

Les champs historiques conservent leurs types. Dans l’ancien index,
`humidity` est un `long` et ne conserve pas les fractions dans les
agrégations. Les nouveaux index couverts par le template utilisent `float`.
Dans Kibana Discover, filtrer sur `log_type.keyword` pour distinguer les
catégories. Les panneaux spécialisés conservent leur périmètre actuel.
