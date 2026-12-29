from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
from math import isfinite

import requests
from config import Config


SEARCH_FIELDS = ("sensor_id", "zone", "log_type")
TABLE_SEARCH_FIELDS = (*SEARCH_FIELDS, "message", "source_application", "service.name",
                       "service", "equipment_id", "meter_id", "room_id", "source_sensor_id",
                       "alert_type", "sensor_type", "energy_type", "severity", "status", "level", "log.level")
LEVEL_ALIASES = {"normal": "normal", "alerte": "warning", "warning": "warning",
                 "critique": "critical", "critical": "critical"}
DATE_SEARCH = re.compile(r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?:[,T ]+\s*(\d{2}:\d{2}))?")


def text_matches(text, fields):
    queries = [
        {"multi_match": {
            "query": text,
            "fields": fields,
            "operator": "and",
            "fuzziness": "AUTO:4,8",
            "max_expansions": 20,
        }}
    ]
    queries.append({"multi_match": {
        "query": text,
        "fields": fields,
        "type": "bool_prefix",
        "operator": "and",
        "boost": 0.5,
    }})
    return queries


def search_query(q, fields=SEARCH_FIELDS):
    tokens = [token for token in re.split(r"[\s_\-\u2010-\u2015]+", q) if token]
    if not tokens:
        return {"match_none": {}}

    normalized = " ".join(tokens)
    numbers = [token for token in tokens if token.isascii() and token.isdecimal()]
    words = " ".join(token for token in tokens if token not in numbers)
    if numbers:
        field_queries = []
        for field in fields:
            number_filters = []
            for number in numbers:
                unpadded = number.lstrip("0") or "0"
                variants = sorted({number, unpadded, unpadded.zfill(2)})
                number_filters.append({"terms": {field: variants}})
            field_query = {"filter": number_filters}
            if words:
                field_query["should"] = text_matches(words, [field])
                field_query["minimum_should_match"] = 1
            field_queries.append({"bool": field_query})
        candidates = {"dis_max": {"queries": field_queries}}
    else:
        candidates = {"dis_max": {"queries": text_matches(normalized, fields)}}

    exact = [
        {"term": {f"{field}.keyword": {
            "value": q,
            "case_insensitive": True,
            "boost": 8,
        }}}
        for field in fields
    ]
    phrase = {"multi_match": {
        "query": normalized,
        "fields": fields,
        "type": "phrase",
        "boost": 4,
    }}
    return {"bool": {
        "must": [{"bool": {"should": [candidates, *exact], "minimum_should_match": 1}}],
        "should": [phrase],
    }}


def measurement_status(log):
    status = None
    for field, limits in Config.MEASUREMENT_THRESHOLDS.items():
        raw = log.get(field)
        if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
            continue
        try:
            value = float(raw)
        except (ValueError, OverflowError):
            continue
        if not isfinite(value):
            continue

        if status is None:
            status = "normal"
        for level in ("critical", "warning"):
            low, high = limits[level]
            if (low is not None and value < low) or (high is not None and value > high):
                if level == "critical":
                    return level
                status = level
                break
    return status


@contextmanager
def log_snapshot():
    base = Config.ELASTICSEARCH_URL
    response = requests.post(f"{base}/iot-logs-test/_pit", params={"keep_alive": "1m"}, timeout=10)
    response.raise_for_status()
    pit_id = response.json()["id"]

    def search(body):
        nonlocal pit_id
        response = requests.post(f"{base}/_search",
                                 json={**body, "pit": {"id": pit_id, "keep_alive": "1m"}},
                                 timeout=30)
        response.raise_for_status()
        data = response.json()
        pit_id = data.get("pit_id", pit_id)
        return data["hits"]

    try:
        yield search
    finally:
        try:
            requests.delete(f"{base}/_pit", json={"id": pit_id}, timeout=4)
        except requests.RequestException:
            pass


def search_logs(query):
    base = Config.ELASTICSEARCH_URL
    if query["from"] + query["size"] <= 10_000:
        response = requests.get(f"{base}/iot-logs-test/_search", json=query, timeout=30)
        response.raise_for_status()
        return response.json()

    remaining = query["from"]
    body = {key: value for key, value in query.items() if key != "from"}
    total = None
    with log_snapshot() as search:
        while True:
            body["size"] = min(remaining, 2000) if remaining else query["size"]
            body["_source"] = remaining == 0
            body["track_total_hits"] = total is None
            batch = search(body)
            if total is None:
                total = batch["total"]
            hits = batch["hits"]
            if remaining == 0:
                return {"hits": {**batch, "total": total}}
            if len(hits) < body["size"] or query["from"] >= total["value"]:
                return {"hits": {"hits": [], "total": total}}
            remaining -= len(hits)
            body["search_after"] = hits[-1]["sort"]


LEVEL_SCRIPT = """\
String status = null;
for (def entry : params.thresholds.entrySet()) {
    def raw = params._source[entry.getKey()];
    if (!(raw instanceof Number) && !(raw instanceof String)) {
        continue;
    }
    double value;
    try {
        value = raw instanceof Number
            ? ((Number) raw).doubleValue()
            : Double.parseDouble((String) raw);
    } catch (NumberFormatException ignored) {
        continue;
    }
    if (!Double.isFinite(value)) continue;
    def critical = entry.getValue()['critical'];
    def warning = entry.getValue()['warning'];
    if ((critical[0] != null && value < critical[0]) ||
        (critical[1] != null && value > critical[1])) {
        emit('critical');
        return;
    }
    if ((warning[0] != null && value < warning[0]) ||
        (warning[1] != null && value > warning[1])) {
        status = 'warning';
    } else if (status == null) {
        status = 'normal';
    }
}
if (status != null) emit(status);
"""
SORT_SOURCE = {
    "level": """
        if (doc.containsKey('level') || doc.containsKey('log.level')) {
            def log = params._source['log'];
            def nested = log instanceof Map ? log['level'] : null;
            for (def value : [params._source['level'], nested]) {
                if (value instanceof String && !value.trim().isEmpty()) {
                    emit(value.trim().toLowerCase(Locale.ROOT));
                    return;
                }
            }
        }
        for (def field : ['severity', 'status.keyword']) {
            if (doc.containsKey(field) && doc[field].size() != 0) {
                def value = doc[field].value.trim();
                if (!value.isEmpty()) {
                    emit(value.toLowerCase(Locale.ROOT));
                    return;
                }
            }
        }
        def stored = params._source['status'];
        if (stored instanceof String && !stored.trim().isEmpty()) {
            emit(stored.trim().toLowerCase(Locale.ROOT));
            return;
        }
    """ + LEVEL_SCRIPT,
    "service": """
        if (doc.containsKey('service') || doc.containsKey('service.name')) {
            def service = params._source['service'];
            if (service instanceof Map) service = service['name'];
            if (service instanceof String && !service.trim().isEmpty()) {
                emit(service.trim().toLowerCase(Locale.ROOT));
                return;
            }
        }
        def application = doc.containsKey('source_application.keyword') && doc['source_application.keyword'].size() != 0
            ? doc['source_application.keyword'].value : params._source['source_application'];
        if (application instanceof String && !application.trim().isEmpty()) {
            emit(application.trim().toLowerCase(Locale.ROOT));
        }
    """,
}


def search_table(text, time_zone):
    if match := DATE_SEARCH.fullmatch(text):
        day, minute = match.groups()
        date_format = "%d/%m/%Y" if "/" in day else "%Y-%m-%d"
        try:
            start = datetime.strptime(day + (f" {minute}" if minute else ""),
                                      date_format + (" %H:%M" if minute else ""))
        except ValueError:
            return {"match_none": {}}
        start = start.replace(tzinfo=ZoneInfo(time_zone))
        end = start + (timedelta(minutes=1) if minute else timedelta(days=1))
        return {"range": {"@timestamp": {"gte": start.isoformat(), "lt": end.isoformat()}}}
    if level := LEVEL_ALIASES.get(text.casefold()):
        return {"term": {"table_level": level}}

    # Preserve underscore-separated identifiers as a single search value.
    if re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)+", text, re.IGNORECASE):
        identifier_fields = ("sensor_id", "source_sensor_id", "equipment_id", "meter_id", "room_id", "zone")
        return {"bool": {"should": [
            *({"prefix": {(field + ".keyword" if field in ("sensor_id", "zone") else field):
                {"value": text, "case_insensitive": True}}}
              for field in identifier_fields),
            {"match_phrase": {"message": text}},
        ], "minimum_should_match": 1}}

    return {"bool": {
        "should": [
            search_query(text, TABLE_SEARCH_FIELDS),
            *text_matches(text, TABLE_SEARCH_FIELDS),
        ],
        "minimum_should_match": 1,
    }}


def build_log_query(sensor_id=None, zone=None, log_type=None, page=1, per_page=10,
                    q=None, status=None, sort_by=None, sort_order="desc", time_zone="UTC"):
    filters = [
        search_query(value, (field,))
        for field, value in zip(SEARCH_FIELDS, (sensor_id, zone, log_type))
        if value
    ]
    criteria = {"filter": filters}
    sort = [{"@timestamp": {"order": sort_order if sort_by == "date" else "desc",
                           "unmapped_type": "date"}}]
    if sort_by == "ingest":
        # The application's single-shard index is append-only.
        sort = [{"_seq_no": sort_order}]
    if q:
        criteria["must"] = [search_table(q, time_zone)]
        if sort_by is None:
            sort.insert(0, {"_score": "desc"})

    query = {
        "query": {"bool": criteria}, "sort": sort,
        "from": (page - 1) * per_page, "size": per_page, "track_total_hits": True,
    }
    runtime = {}
    if status:
        filters.append({"term": {"table_level": status}})
    runtime_fields = {sort_by} & SORT_SOURCE.keys()
    if status or (q and q.casefold() in LEVEL_ALIASES):
        runtime_fields.add("level")
    for column in runtime_fields:
        runtime["table_" + column] = {"type": "keyword", "script": {
            "params": {"thresholds": Config.MEASUREMENT_THRESHOLDS}, "source": SORT_SOURCE[column],
        }}
    if sort_by in SORT_SOURCE:
        sort.insert(0, {"table_" + sort_by: {"order": sort_order, "missing": "_last"}})
    if runtime:
        query["runtime_mappings"] = runtime
    return query


def first_text(*values):
    return next((value.strip() for value in values if isinstance(value, str) and value.strip()), "")


LOG_MEASURES = {
    "temperature": "°C", "humidity": "% HR", "co2": "ppm CO₂", "light_lux": "lx",
    "power_w": "W", "water_consumption_l": "L", "heating_kwh": "kWh",
    "wear_percentage": "% d’usure", "occupancy_count": "pers.",
    "capacity": "places", "occupancy_rate": "% d’occupation",
}


def log_message(log):
    if message := first_text(log.get("message")):
        return message
    measures = [f"{log[field]} {unit}" for field, unit in LOG_MEASURES.items() if log.get(field) is not None]
    if log.get("co2") is None and log.get("co2_ppm") is not None:
        measures.append(f"{log['co2_ppm']} ppm CO₂")
    if log.get("predicted_failure") is True:
        measures.append("Panne prédite")
    identity = first_text(log.get("sensor_id"), log.get("source_sensor_id"), log.get("meter_id"),
                          log.get("equipment_id"), log.get("room_id"))
    return " · ".join(filter(None, [identity, *measures]))


def table_log(hit, include_score=False):
    log = {**hit["_source"], "id": hit["_id"]}
    status = measurement_status(log)
    nested_log = log.get("log")
    service = log.get("service")
    if isinstance(service, dict):
        service = service.get("name")
    log["measurement_status"] = status
    log["display_level"] = first_text(log.get("level"),
                                     nested_log.get("level") if isinstance(nested_log, dict) else None,
                                     log.get("severity"), log.get("status"), status).lower()
    log["display_service"] = first_text(service, log.get("source_application"))
    log["display_message"] = log_message(log)
    if include_score:
        log["_score"] = hit.get("_score")
    return log


def get_logs(sensor_id=None, zone=None, log_type=None, page=1, per_page=10,
             q=None, status=None, sort_by=None, sort_order="desc", time_zone="UTC"):
    query = build_log_query(sensor_id, zone, log_type, page, per_page, q, status, sort_by, sort_order, time_zone)
    data = search_logs(query)["hits"]
    total = data["total"]["value"]
    return {
        "total": total, "page": page, "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
        "logs": [table_log(hit, bool(q)) for hit in data["hits"]],
    }


def export_logs(**criteria):
    body = build_log_query(**criteria)
    body.pop("from")
    body.update(size=2000, track_total_hits=False)
    with log_snapshot() as search:
        while batch := search(body)["hits"]:
            yield from (table_log(hit) for hit in batch)
            body["search_after"] = batch[-1]["sort"]
