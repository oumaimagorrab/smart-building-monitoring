"""Verify the generated power queries against the six isolated test readings."""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta
import json
import math
import re
from urllib.request import Request, urlopen

from energy_estimate import estimate_kwh
from energy_panels import gauge, history, latest


METERS = ["test-meter-bureaux", "test-meter-cvc", "test-meter-eclairage"]
NOW = "2026-12-08T10:07:00Z"
TIME = {"gte": "2026-12-08T09:55:00Z", "lte": NOW}


def search(elasticsearch, panel):
    url = json.loads(panel["spec"])["data"]["url"]
    body = deepcopy(url["body"])
    query = body["query"]["bool"]
    for clause in ("must", "must_not"):
        query.pop(clause, None)
    query["filter"] = [
        {"range": {"@timestamp": TIME}} if item == {"range": {"@timestamp": {"%timefilter%": True}}} else item
        for item in query["filter"] if isinstance(item, dict)
    ]
    request = Request(f"{elasticsearch}/{url['index']}/_search",
                      data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)["aggregations"]


def verify(index, elasticsearch):
    buckets = search(elasticsearch, gauge(index, METERS, 15, now=NOW))["meters"]["buckets"]
    powers = [bucket["latest"]["top"][0]["metrics"]["power_w"] for bucket in buckets]
    assert powers == [910.5, 1365, 260.25]
    assert sum(powers) == 2535.75
    selected = search(elasticsearch, gauge(index, METERS[:1], 15, now=NOW))["meters"]["buckets"]
    assert [bucket["latest"]["top"][0]["metrics"]["power_w"] for bucket in selected] == [910.5]
    stale = search(elasticsearch, gauge(index, METERS, 2, now=NOW))["meters"]["buckets"]
    assert [bucket["doc_count"] > 0 for bucket in stale] == [True, False, True]
    assert search(elasticsearch, gauge(index, [], 15, now=NOW))["meters"]["buckets"][0]["doc_count"] == 0
    assert search(elasticsearch, gauge(index, METERS + ["unlisted-parent-for-test"], 15, now=NOW))[
        "meters"]["buckets"][-1]["doc_count"] == 0

    rows = search(elasticsearch, latest(index))["meters"]["buckets"]
    assert [row["key"] for row in rows] == METERS
    latest_readings = [row["latest"]["hits"]["hits"][0]["_source"] for row in rows]
    assert [row["power_w"] for row in latest_readings] == powers
    assert all(row["zone"] and datetime.fromisoformat(row["@timestamp"]).utcoffset() == timedelta(0)
               for row in latest_readings)

    for field in ("meter_id", "zone.keyword"):
        series = search(elasticsearch, history(index, field, field))["series"]["buckets"]
        assert len(series) == 3
        assert sum(bucket["doc_count"] for bucket in series) == 6

    request = Request(f"{elasticsearch}/{index}/_search?size=7")
    with urlopen(request, timeout=20) as response:
        readings = [hit["_source"] for hit in json.load(response)["hits"]["hits"]]
    assert len(readings) == 6
    result = estimate_kwh(readings, METERS, timedelta(minutes=10))
    assert [result[meter]["covered_seconds"] for meter in METERS] == [480, 360, 300]
    assert math.isclose(sum(item["kwh"] for item in result.values()), 0.25955625)
    assert all(item["kwh"] is None for item in estimate_kwh(readings, METERS, timedelta(minutes=4)).values())
    assert estimate_kwh(readings, ["unknown"], timedelta(minutes=10))["unknown"]["kwh"] is None
    duplicate = dict(readings[0], power_w=readings[0]["power_w"] + 1)
    assert estimate_kwh(readings + [duplicate], METERS, timedelta(minutes=10))[duplicate["meter_id"]]["kwh"] is None
    restarted = [dict(row, session_id=str(position)) for position, row in enumerate(readings)]
    assert all(item["kwh"] is None for item in estimate_kwh(restarted, METERS, timedelta(minutes=10)).values())
    print("Verified: latest readings, freshness, meter scope, both time series, 2535.75 W and 0.25955625 kWh.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", help="isolated index from the six-reading pipeline test")
    parser.add_argument("--elasticsearch", default="http://localhost:9200")
    args = parser.parse_args()
    if not re.fullmatch(r"sbm-power-integration-[0-9a-f]{12}", args.index):
        parser.error("select an isolated sbm-power-integration index")
    verify(args.index, args.elasticsearch.rstrip("/"))
