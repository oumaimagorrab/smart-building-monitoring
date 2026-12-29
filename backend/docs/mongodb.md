# Module 4 · MongoDB

La base est sélectionnée par MONGO_DATABASE. Elle contient deux collections
indépendantes. Aucun identifiant utilisateur n’est conservé dans cette version
car l’application ne possède pas de comptes authentifiés.

## Collection uploads

| Champ | Type BSON | Présence |
| --- | --- | --- |
| _id | ObjectId | Généré par MongoDB |
| filename | string | Obligatoire |
| date | Date UTC | Obligatoire |
| status | string | Obligatoire, success ou error |
| logs_count | entier | Obligatoire, nombre transmis à Logstash |
| size_bytes | entier ou null | Taille en octets, peut manquer dans les anciens documents |
| error | string ou null | Renseigné pour les erreurs connues |

L’extension est déduite du nom du fichier. Les requêtes rejetées avant que
Flask puisse lire les métadonnées du fichier (par exemple par la limite du
corps HTTP ou le contrôle CSRF) ne créent pas d’entrée. En cas de panne MongoDB
après transmission à Logstash, l’API signale que l’écriture de l’historique
a échoué.

## Collection search_history

| Champ | Type BSON | Présence |
| --- | --- | --- |
| _id | ObjectId | Généré par MongoDB |
| q | string | Obligatoire, chaîne vide pour les filtres seuls |
| filters | document | Obligatoire, contient uniquement sensor_id, zone, log_type et status lorsqu’ils sont renseignés |
| date | Date UTC | Obligatoire |
| total | entier ou null | Total des correspondances d’Elasticsearch si disponible |

Les deux collections utilisent l’index unique natif sur _id et un index
composé date décroissante, _id décroissant pour les lectures récentes.
Le schéma est documenté au niveau applicatif et accepte les anciens imports
sans migration.

GET /api/logs enregistre les recherches filtrées réussies sur la première
page. Le frontend exclut les chargements initiaux et la pagination avec
record_history=0. Les agrégations du dashboard et des statistiques ainsi que
les requêtes Kibana ne sont pas des actions du formulaire de recherche.
L’historique partagé est borné à 25 entrées par défaut et 50 au maximum
via GET /api/search-history. Les cookies, en-têtes et paramètres non prévus
sont exclus. Les valeurs contenant des signatures courantes de secrets,
jetons ou adresses e-mail sont ignorées. Saisir des termes de recherche
fonctionnels et garder les informations confidentielles hors du formulaire.

## Configuration

Copier .env.example vers .env à la racine du projet. Les variables exportées
par l’environnement ont priorité sur le fichier.

| Variable | Rôle |
| --- | --- |
| MONGO_URI | URI MongoDB. Pour une instance authentifiée, renseigner les credentials et authSource dans l’URI privée. |
| MONGO_DATABASE | Base applicative, smart_building_db par défaut. |
| MONGO_TIMEOUT_MS | Délai des opérations MongoDB, 3000 ms par défaut. |

Compose lance MongoDB et publie son port 27017. Flask est lancé sur l’hôte
depuis backend et charge le fichier .env du projet. Si Flask est ensuite
conteneurisé sur le même réseau Compose, utiliser mongodb comme hôte de l’URI.
Au démarrage de Flask, un ping est journalisé et les index sont préparés.
Une panne, un refus d’authentification ou un délai dépassé est journalisé
sans exposer l’URI ni le message brut de PyMongo. Une panne MongoDB ne rend
pas indisponibles les résultats de recherche Elasticsearch.
