
import re
from math import isfinite

import requests
from config import Config


SEARCH_FIELDS = ("sensor_id", "zone", "log_type")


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
    if len(text.split()[-1]) >= 3:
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
        "must": [candidates],
        "should": [*exact, phrase],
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


def get_logs(sensor_id=None, zone=None, log_type=None, page=1, per_page=10, q=None, status=None):
    try:
        filters = [
            search_query(value, (field,))
            for field, value in zip(SEARCH_FIELDS, (sensor_id, zone, log_type))
            if value
        ]
        criteria = {"filter": filters}
        sort = [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}]
        if q:
            criteria["must"] = [search_query(q)]
            sort.insert(0, {"_score": "desc"})

        query = {
            "query": {"bool": criteria},
            "sort": sort,
            "from": (page - 1) * per_page,
            "size": per_page,
            "track_total_hits": True,
        }

        if status:
            filters.append({"term": {"calculated_measurement_status": status}})
            # Read original values because older documents can store numeric strings.
            query["runtime_mappings"] = {
                "calculated_measurement_status": {
                    "type": "keyword",
                    "script": {
                        "params": {"thresholds": Config.MEASUREMENT_THRESHOLDS},
                        "source": """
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
                        """,
                    },
                },
            }

        response = requests.get(
            f"{Config.ELASTICSEARCH_URL}/iot-logs-test/_search",
            json=query,
            timeout=10
        )

        response.raise_for_status()

        data = response.json()
        hits = data["hits"]["hits"]

        logs = []

        for hit in hits:
            log = hit["_source"]
            log["id"] = hit["_id"]
            log["measurement_status"] = measurement_status(log)
            if q:
                log["_score"] = hit["_score"]
            logs.append(log)

        total = data["hits"]["total"]["value"]

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": (total + per_page - 1) // per_page,
            "logs": logs
        }

    except requests.exceptions.RequestException as e:
        raise Exception(f"Erreur Elasticsearch : {e}")
