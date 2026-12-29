"""Build Smart Building saved objects for the Kibana 8.19 import API."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from config import Config
from energy_panels import gauge, gauge_settings, history, latest, latest_meter_gauge

INDEX = "iot-logs-test"
TIMESTAMP = "@timestamp"
DASHBOARD_ID = "smart-building-environment"
DATA_VIEW_ID = "sbm-environment-data-view"
HOUR = {"field": TIMESTAMP, "fixed_interval": "1h", "min_doc_count": 1}


def vega(encoding, mark, aggregations, path, query=None, transform=None):
    source = {"index": INDEX, "body": {"size": 0, "aggs": aggregations}}
    if query is None:
        source.update({"%context%": True, "%timefield%": TIMESTAMP})
    else:
        source["body"]["query"] = query
    spec = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "data": {"url": source, "format": {"property": path}},
        "mark": mark,
        "encoding": encoding,
    }
    if transform:
        spec["transform"] = transform
    return {"spec": json.dumps(spec, ensure_ascii=False, indent=2)}


def temperature():
    return vega(
        {
            "x": {"field": "key", "type": "temporal", "title": "Heure"},
            "y": {"field": "average.value", "type": "quantitative",
                  "title": "Température moyenne (°C)", "scale": {"zero": False}},
            "tooltip": [
                {"field": "key", "type": "temporal", "title": "Heure"},
                {"field": "average.value", "type": "quantitative", "format": ".1f", "title": "Moyenne (°C)"},
            ],
        },
        {"type": "line", "point": True, "color": "#2853c7"},
        {"hours": {"date_histogram": HOUR,
                   "aggs": {"average": {"avg": {"field": "temperature"}}}}},
        "aggregations.hours.buckets",
    )


def alert_thresholds():
    ranges = [{"bool": {"filter": [
        {"term": {"log_type.keyword": "alert"}},
        {"terms": {"severity": ["warning", "critical"]}},
    ]}}]
    for field, levels in Config.MEASUREMENT_THRESHOLDS.items():
        for low, high in levels.values():
            if low is not None:
                ranges.append({"range": {field: {"lt": low}}})
            if high is not None:
                ranges.append({"range": {field: {"gt": high}}})
    return {"bool": {"should": ranges, "minimum_should_match": 1}}


def alerts():
    query = {"bool": {
        "must": ["%dashboard_context-must_clause%"],
        "must_not": ["%dashboard_context-must_not_clause%"],
        "filter": [
            "%dashboard_context-filter_clause%",
            {"range": {TIMESTAMP: {"%timefilter%": True}}},
            alert_thresholds(),
        ],
    }}
    return vega(
        {
            "x": {"field": "hour.key", "type": "temporal", "title": "Heure"},
            "x2": {"field": "end"},
            "y": {"field": "key", "type": "nominal", "title": "Zone"},
            "color": {"field": "hour.doc_count", "type": "quantitative", "title": "Alertes",
                      "scale": {"scheme": "oranges", "zero": True}},
            "tooltip": [
                {"field": "key", "type": "nominal", "title": "Zone"},
                {"field": "hour.key", "type": "temporal", "title": "Début d’heure"},
                {"field": "hour.doc_count", "type": "quantitative", "title": "Nombre d’alertes"},
            ],
        },
        {"type": "rect", "tooltip": True},
        {"zones": {"terms": {"field": "zone.keyword", "size": 30},
                   "aggs": {"hours": {"date_histogram": HOUR}}}},
        "aggregations.zones.buckets",
        query=query,
        transform=[
            {"flatten": ["hours.buckets"], "as": ["hour"]},
            {"calculate": "datum.hour.key + 3600000", "as": "end"},
        ],
    )


def heating_latest():
    query = {"bool": {
        "must": ["%dashboard_context-must_clause%"],
        "must_not": ["%dashboard_context-must_not_clause%"],
        "filter": [
            "%dashboard_context-filter_clause%",
            {"range": {TIMESTAMP: {"%timefilter%": True}}},
            {"term": {"log_type.keyword": "energy"}},
            {"term": {"energy_type": "heating"}},
            {"exists": {"field": "heating_kwh"}},
        ],
    }}
    aggs = {"reading": {"filters": {"filters": [{"match_all": {}}]}, "aggs": {
        "latest": {"top_hits": {
            "size": 1, "sort": [{TIMESTAMP: "desc"}, {"meter_id": "asc"}],
            "_source": ["heating_kwh", "meter_id", "zone", TIMESTAMP],
        }},
    }}}
    return vega(
        {
            "text": {"field": "label", "type": "nominal"},
            "tooltip": [
                {"field": "reading.meter_id", "title": "Compteur"},
                {"field": "reading.zone", "title": "Zone"},
                {"field": "reading.@timestamp", "type": "temporal", "title": "Date du relevé"},
            ],
        },
        {"type": "text", "fontSize": 16, "fontWeight": "bold"},
        aggs,
        "aggregations.reading.buckets",
        query=query,
        transform=[
            {"calculate": "datum.doc_count ? datum.latest.hits.hits[0]._source : null", "as": "reading"},
            {"calculate": (
                "datum.reading ? format(datum.reading.heating_kwh, '.2f') + ' kWh · '"
                " + datum.reading.meter_id + ' · ' + timeFormat(toDate(datum.reading['@timestamp']), '%d/%m/%Y %H:%M')"
                " : 'Aucun relevé de chauffage sur cette période'"
            ), "as": "label"},
        ],
    )


def visualization(object_id, title, kind, params, description):
    state = {"title": title, "type": kind, "params": params, "aggs": []}
    search_source = {"query": {"query": "", "language": "kuery"}, "filter": []}
    references = []
    if kind == "vega":
        search_source["indexRefName"] = "kibanaSavedObjectMeta.searchSourceJSON.index"
        references.append({
            "name": search_source["indexRefName"], "type": "index-pattern", "id": DATA_VIEW_ID,
        })
    return {
        "type": "visualization",
        "id": object_id,
        "attributes": {
            "title": title, "description": description, "visState": json.dumps(state),
            "uiStateJSON": "{}",
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(search_source)},
        },
        "references": references,
    }


def saved_objects():
    meters, max_age, capacity = gauge_settings()
    power_gauge = (gauge(INDEX, meters, max_age, capacity) if meters
                   else latest_meter_gauge(INDEX, max_age, capacity))
    panels = [
        visualization("sbm-hourly-temperature", "Température moyenne par heure", "vega", temperature(),
                      "Moyenne horaire des valeurs disponibles, en °C."),
        visualization("sbm-hourly-alerts", "Alertes par zone et par heure", "vega", alerts(),
                      "Alertes déclarées et mesures hors seuil. Chaque document est compté une fois."),
        visualization("sbm-power-gauge", "Jauge · Puissance électrique (W)", "vega",
                      power_gauge, "Dernier relevé de la période, avec horodatage et fraîcheur. "
                      "Un périmètre de compteurs indépendants peut être configuré pour afficher un total."),
        visualization("sbm-power-by-zone", "Évolution de la puissance par zone", "vega",
                      history(INDEX, "zone.keyword", "Zone"),
                      "Moyennes des relevés par intervalle et par zone, sans somme des compteurs."),
        visualization("sbm-power-by-meter", "Évolution de la puissance par compteur", "vega",
                      history(INDEX, "meter_id", "Compteur"), "Moyennes par intervalle et par compteur."),
        visualization("sbm-power-latest", "Dernières mesures de puissance", "vega", latest(INDEX),
                      "Dernière mesure sur la période sélectionnée, jusqu’à 30 compteurs."),
        visualization("sbm-energy-pending", "Énergie consommée · Chauffage (kWh)", "vega", heating_latest(),
                      "Dernier relevé de chauffage sur la période sélectionnée, par compteur. "
                      "Cette valeur représente un relevé individuel."),
    ]
    locations = [(0, 0, 48, 15), (0, 15, 28, 17), (28, 15, 20, 17),
                 (0, 42, 24, 16), (24, 42, 24, 16), (0, 58, 48, 19), (0, 32, 48, 10)]
    layout = []
    references = []
    for i, (panel, (x, y, width, height)) in enumerate(zip(panels, locations)):
        key = f"panel_{i}"
        references.append({"name": key, "type": panel["type"], "id": panel["id"]})
        layout.append({
            "version": "8.19.23", "type": "visualization", "panelIndex": key,
            "panelRefName": key,
            "gridData": {"x": x, "y": y, "w": width, "h": height, "i": key},
            "embeddableConfig": {"savedObjectId": panel["id"]},
        })
    dashboard = {
        "type": "dashboard", "id": DASHBOARD_ID, "references": references,
        "attributes": {
            "title": "Smart Building Monitoring",
            "description": "Relevés IoT : environnement et supervision électrique.",
            "panelsJSON": json.dumps(layout), "version": 1,
            "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
            "timeRestore": True, "timeFrom": "now-30d", "timeTo": "now",
            "refreshInterval": {"pause": False, "value": 60000},
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({
                "query": {"query": "", "language": "kuery"}, "filter": [],
            })},
        },
    }
    data_view = {
        "type": "index-pattern", "id": DATA_VIEW_ID, "references": [],
        "attributes": {"title": INDEX, "name": "Smart Building IoT", "timeFieldName": TIMESTAMP},
    }
    return [data_view, *panels, dashboard]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for obj in saved_objects():
        print(json.dumps(obj, ensure_ascii=False))
