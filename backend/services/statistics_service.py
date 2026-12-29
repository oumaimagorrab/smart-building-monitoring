import requests

from config import Config
from services.elasticsearch_service import LOG_MEASURES, table_log


TIMESTAMP_FIELD = "@timestamp"
MEASURES = ("temperature", "humidity", "co2")
GROUP_FIELDS = {
    "sensors": "sensor_id.keyword",
    "zones": "zone.keyword",
    "types": "log_type.keyword",
}
GROUP_PAGE_SIZE = 250


def composite_group(field, after=None):
    options = {
        "size": GROUP_PAGE_SIZE,
        "sources": [{"name": {"terms": {"field": field}}}],
    }
    if after:
        options["after"] = after
    return {"composite": options}


def abnormal_filter(field):
    conditions = []
    for low, high in Config.MEASUREMENT_THRESHOLDS[field].values():
        if low is not None:
            conditions.append({"range": {field: {"lt": low}}})
        if high is not None:
            conditions.append({"range": {field: {"gt": high}}})
    return {"filter": {"bool": {"should": conditions, "minimum_should_match": 1}}}


def search_aggregations(session, aggregations, *, count=False, **search_options):
    response = session.post(
        f"{Config.ELASTICSEARCH_URL}/iot-logs-test/_search",
        params={"allow_partial_search_results": "false", "ignore_unavailable": "true"},
        json={"size": 0, "track_total_hits": count, "aggs": aggregations, **search_options},
        timeout=12,
    )
    response.raise_for_status()
    result = response.json()
    if result.get("timed_out"):
        raise requests.Timeout("Elasticsearch statistics timed out")
    return result


def group_buckets(session, groups):
    results = {name: [] for name in GROUP_FIELDS}
    while groups:
        next_page = {}
        for name, result in groups.items():
            buckets = result["buckets"]
            if name == "sensors":
                results[name].append(len(buckets))
            else:
                results[name].extend(
                    {"name": bucket["key"]["name"], "count": bucket["doc_count"]}
                    for bucket in buckets
                )
            if len(buckets) == GROUP_PAGE_SIZE and result.get("after_key"):
                next_page[name] = composite_group(GROUP_FIELDS[name], result["after_key"])
        groups = search_aggregations(session, next_page)["aggregations"] if next_page else {}
    return results


def get_statistics():
    aggregations = {
        "timeline": {
            "auto_date_histogram": {"field": TIMESTAMP_FIELD, "buckets": 24},
            "aggs": {field: {"avg": {"field": field}} for field in MEASURES},
        },
        **{name: composite_group(field) for name, field in GROUP_FIELDS.items()},
        **{field: {"stats": {"field": field}} for field in MEASURES},
        **{f"abnormal_{field}": abnormal_filter(field) for field in MEASURES},
    }
    with requests.Session() as session:
        result = search_aggregations(session, aggregations, count=True)
        # Elasticsearch may omit aggregations when the index has never existed.
        data = result.get("aggregations", {})
        groups = group_buckets(session, {name: data[name] for name in GROUP_FIELDS if name in data})

    measures = {}
    for field in MEASURES:
        stats = data.get(field, {})
        measures[field] = {
            "count": stats.get("count", 0),
            "average": stats.get("avg"),
            "min": stats.get("min"),
            "max": stats.get("max"),
            "abnormal": data.get(f"abnormal_{field}", {}).get("doc_count", 0),
        }

    return {
        "total_logs": result["hits"]["total"]["value"],
        "sensor_count": sum(groups["sensors"]),
        "zone_count": len(groups["zones"]),
        "abnormal_measure_count": sum(item["abnormal"] for item in measures.values()),
        "measures": measures,
        "timeline": [
            {"timestamp": bucket["key"], **{field: bucket[field]["value"] for field in MEASURES}}
            for bucket in data.get("timeline", {}).get("buckets", [])
        ],
        "by_zone": sorted(groups["zones"], key=lambda row: (-row["count"], row["name"])),
        "by_type": sorted(groups["types"], key=lambda row: (-row["count"], row["name"])),
    }

def get_dashboard():
    groups = {name: composite_group(GROUP_FIELDS[name]) for name in ("sensors", "zones")}
    aggregations = {
        **groups,
        "timeline": {"auto_date_histogram": {"field": TIMESTAMP_FIELD, "buckets": 24}},
        "abnormal_logs": {"filter": {"bool": {
            "should": [abnormal_filter(field)["filter"] for field in MEASURES],
            "minimum_should_match": 1,
        }}},
    }
    with requests.Session() as session:
        result = search_aggregations(
            session, aggregations, count=True, size=10,
            sort=[{"_seq_no": "desc"}],
            _source=[
                TIMESTAMP_FIELD, "sensor_id", "zone", "log_type", "message", "level", "log.level",
                "severity", "status", "service", "source_application", "source_sensor_id",
                "meter_id", "equipment_id", "room_id", "co2_ppm", "predicted_failure",
                "sensor_type", "energy_type", "alert_type", "equipment_type", *LOG_MEASURES,
            ],
        )
        data = result.get("aggregations", {})
        counts = group_buckets(session, {name: data[name] for name in groups if name in data})

    return {
        "total_logs": result["hits"]["total"]["value"],
        "sensor_count": sum(counts["sensors"]),
        "zone_count": len(counts["zones"]),
        "abnormal_log_count": data.get("abnormal_logs", {}).get("doc_count", 0),
        "timeline": [
            {"timestamp": bucket["key"], "count": bucket["doc_count"]}
            for bucket in data.get("timeline", {}).get("buckets", [])
        ],
        "recent_logs": [table_log(hit) for hit in result["hits"]["hits"]],
    }
