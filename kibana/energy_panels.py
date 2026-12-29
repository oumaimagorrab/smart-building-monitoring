"""Elasticsearch queries and Vega-Lite specifications for electrical power."""
import json
import os


TIMESTAMP = "@timestamp"
POWER = "power_w"
METER = "meter_id"
LATEST_FIELDS = [METER, "zone", POWER, TIMESTAMP]


def source(index, aggregations, path, *, time=None, dashboard=False):
    filters = [
        {"bool": {"minimum_should_match": 1, "should": [
            {"term": {"log_type.keyword": "power"}},
            {"bool": {"filter": [
                {"term": {"log_type.keyword": "energy"}},
                {"term": {"energy_type": "electricity"}},
            ]}},
        ]}},
        {"range": {POWER: {"gte": 0}}},
        *({"exists": {"field": field}} for field in LATEST_FIELDS if field != POWER),
    ]
    if time is not None:
        filters.append({"range": {TIMESTAMP: time}})
    body = {"filter": filters}
    if dashboard:
        body["must"] = ["%dashboard_context-must_clause%"]
        body["must_not"] = ["%dashboard_context-must_not_clause%"]
        filters.append("%dashboard_context-filter_clause%")
    return {
        "url": {"index": index, "body": {"size": 0, "query": {"bool": body}, "aggs": aggregations}},
        "format": {"property": path},
    }


def spec(data, **options):
    return {"spec": json.dumps({
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json", "data": data, **options,
    }, ensure_ascii=False)}


def gauge(index, meters, max_age, capacity=None, *, now="now"):
    # Use one explicit bucket per independent meter, including meters that have gone silent.
    filters = [{"term": {METER: meter}} for meter in meters] or [{"match_none": {}}]
    aggs = {"meters": {"filters": {"filters": filters}, "aggs": {
        "latest": {"top_metrics": {"metrics": {"field": POWER}, "sort": {TIMESTAMP: "desc"}}},
    }}}
    data = source(index, aggs, "aggregations.meters.buckets",
                  time={"gte": f"{now}-{max_age}m" if now == "now" else f"{now}||-{max_age}m", "lte": now})
    transform = [
        {"calculate": "datum.doc_count > 0 ? datum.latest.top[0].metrics.power_w : 0", "as": "watts"},
        {"calculate": "datum.doc_count > 0 ? 1 : 0", "as": "available"},
        {"aggregate": [{"op": "sum", "field": "watts", "as": "total"},
                       {"op": "sum", "field": "available", "as": "count"}]},
        {"calculate": f"{len(meters)} > 0 && datum.count === {len(meters)}", "as": "complete"},
        {"calculate": (
            f"datum.complete ? format(datum.total, ',.2f') + ' W' : "
            f"datum.count + ' / {len(meters)} compteurs récents'"
            if meters else "'Périmètre des compteurs à configurer'"
        ), "as": "label"},
    ]
    layers = []
    if capacity:
        layers.extend([
            {"mark": {"type": "bar", "size": 20, "color": "#e4eaf4"},
             "encoding": {"x": {"datum": capacity, "type": "quantitative", "axis": None,
                                "scale": {"domain": [0, capacity], "clamp": True}}}},
            {"transform": [{"filter": "datum.complete"}],
             "mark": {"type": "bar", "size": 20, "color": "#2853c7"},
             "encoding": {"x": {"field": "total", "type": "quantitative", "axis": None,
                                "scale": {"domain": [0, capacity], "clamp": True}}}},
        ])
    layers.append({"mark": {"type": "text", "fontSize": 19, "fontWeight": "bold", "dy": -27},
                   "encoding": {"text": {"field": "label"}}})
    return spec(data, transform=transform, layer=layers)


def latest_meter_gauge(index, max_age, capacity):
    # Without a configured topology, show one reading rather than sum unknown meters.
    aggs = {"reading": {"filters": {"filters": [{"match_all": {}}]}, "aggs": {
        "latest": {"top_hits": {
            "size": 1, "sort": [{TIMESTAMP: "desc"}, {METER: "asc"}], "_source": LATEST_FIELDS,
        }},
    }}}
    data = source(index, aggs, "aggregations.reading.buckets",
                  time={"%timefilter%": True}, dashboard=True)
    transform = [
        {"calculate": "datum.doc_count ? datum.latest.hits.hits[0]._source : null", "as": "meter"},
        {"calculate": f"datum.meter && now() - toNumber(toDate(datum.meter['@timestamp'])) <= {max_age * 60000}",
         "as": "fresh"},
        {"calculate": "datum.meter ? format(datum.meter.power_w, ',.2f') + ' W' : 'Aucun relevé électrique'",
         "as": "label"},
        {"calculate": (
            "datum.meter ? datum.meter.meter_id + ' · ' + timeFormat(toDate(datum.meter['@timestamp']), '%d/%m/%Y %H:%M')"
            " + (datum.fresh ? ' · Récent' : ' · Historique') : 'Vérifiez la période du dashboard'"
        ), "as": "caption"},
    ]
    scale = {"domain": [0, capacity], "clamp": True}
    return spec(data, transform=transform, layer=[
        {"mark": {"type": "bar", "size": 18, "color": "#e4eaf4"},
         "encoding": {"x": {"datum": capacity, "type": "quantitative", "axis": None, "scale": scale}}},
        {"transform": [{"filter": "datum.meter"}],
         "mark": {"type": "bar", "size": 18},
         "encoding": {
             "x": {"field": "meter.power_w", "type": "quantitative", "axis": None, "scale": scale},
             "color": {"condition": {"test": "datum.fresh", "value": "#2853c7"}, "value": "#71849f"},
             "tooltip": [{"field": "meter.meter_id", "title": "Compteur"},
                         {"field": "meter.zone", "title": "Zone"},
                         {"field": "meter.power_w", "type": "quantitative", "title": "Puissance (W)"}],
         }},
        {"mark": {"type": "text", "fontSize": 20, "fontWeight": "bold", "dy": -27},
         "encoding": {"text": {"field": "label"}}},
        {"mark": {"type": "text", "fontSize": 12, "dy": 27},
         "encoding": {"text": {"field": "caption"}}},
    ])


def history(index, field, title):
    aggs = {"series": {"terms": {"field": field, "size": 30}, "aggs": {
        "periods": {"auto_date_histogram": {"field": TIMESTAMP, "buckets": 60}, "aggs": {
            "average": {"avg": {"field": POWER}},
        }},
    }}}
    return spec(
        source(index, aggs, "aggregations.series.buckets", time={"%timefilter%": True}, dashboard=True),
        transform=[{"flatten": ["periods.buckets"], "as": ["period"]},
                   {"filter": "isValid(datum.period.average.value)"}],
        mark={"type": "point", "filled": True},
        encoding={
            "x": {"field": "period.key", "type": "temporal", "title": "Heure"},
            "y": {"field": "period.average.value", "type": "quantitative", "title": "Puissance moyenne (W)"},
            "color": {"field": "key", "type": "nominal", "title": title},
            "tooltip": [{"field": "key", "title": title},
                        {"field": "period.key", "type": "temporal", "title": "Début de l’intervalle"},
                        {"field": "period.average.value", "format": ".2f", "title": "Moyenne (W)"}],
        },
    )


def latest(index):
    aggs = {"meters": {"terms": {"field": METER, "size": 30, "order": {"_key": "asc"}}, "aggs": {
        "latest": {"top_hits": {"size": 1, "sort": [{TIMESTAMP: "desc"}], "_source": LATEST_FIELDS}},
    }}}
    columns = [
        (METER, "Compteur", 145), ("zone", "Zone", 190),
        (POWER, "Puissance (W)", 110), (TIMESTAMP, "Horodatage (UTC)", 175),
    ]
    return spec(
        source(index, aggs, "aggregations.meters.buckets", time={"%timefilter%": True}, dashboard=True),
        transform=[{"calculate": "datum.latest.hits.hits[0]._source", "as": "reading"}],
        hconcat=[{
            "title": {"text": label, "anchor": "start"}, "width": width,
            "height": {"step": 22},
            "mark": {"type": "text", "align": "left", "limit": width - 6},
            "encoding": {
                "x": {"value": 3},
                "y": {"field": "key", "type": "nominal", "sort": "ascending", "axis": None},
                "text": {"field": f"reading.{field}", "type": "quantitative", "format": ".2f"}
                if field == POWER else {"field": f"reading.{field}", "type": "nominal"},
                "tooltip": [{"field": f"reading.{col}", "title": heading} for col, heading, _ in columns],
            },
        } for field, label, width in columns],
        config={"view": {"stroke": None}},
    )


def gauge_settings():
    meters = sorted({meter.strip() for meter in os.getenv("SBM_ENERGY_METERS", "").split(",") if meter.strip()})
    max_age = int(os.getenv("SBM_POWER_MAX_AGE_MINUTES", "15"))
    capacity = int(os.getenv("SBM_POWER_GAUGE_MAX_W", "5000"))
    if max_age <= 0 or capacity <= 0:
        raise ValueError("La durée de fraîcheur doit être positive et l’échelle doit être strictement positive.")
    return meters, max_age, capacity
