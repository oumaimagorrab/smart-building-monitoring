"""Exercise Flask and the Logstash pipeline against a dedicated Elasticsearch index."""
from datetime import datetime
from io import BytesIO
import json
from math import isclose
from pathlib import Path
from subprocess import CalledProcessError, run
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import app
from config import Config


FIXTURE = ROOT / "backend/test_files/power-multiple.json"
PRODUCTION_INDEX = "iot-logs-test"
POWER_FILTER = {"term": {"log_type.keyword": "power"}}


def docker(*args):
    return run(["docker", *args], check=True, capture_output=True, encoding="utf-8").stdout


def network_and_pipeline(index):
    services = json.loads(docker("inspect", "elasticsearch", "logstash"))
    shared = set(services[0]["NetworkSettings"]["Networks"]) & set(services[1]["NetworkSettings"]["Networks"])
    if len(shared) != 1:
        raise RuntimeError("Expected exactly one network shared by Elasticsearch and Logstash.")
    if not index.startswith("sbm-power-integration-"):
        raise RuntimeError("The integration test requires its own index.")
    source = (ROOT / "logstash/pipeline/json-pipeline.conf").read_text(encoding="utf-8")
    return shared.pop(), services[1]["Config"]["Image"], source


def wait_for(label, condition, timeout):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        result = condition()
        if result:
            return result
        sleep(2)
    raise TimeoutError(label)


def es(method, path, payload=None):
    response = requests.request(method, Config.ELASTICSEARCH_URL + path, json=payload, timeout=12)
    response.raise_for_status()
    return response.json()


def pipeline_ready(address, container):
    try:
        result = requests.get("http://" + address + "/_node/stats/pipelines", timeout=4)
        result.raise_for_status()
        pipeline = result.json().get("pipelines", {}).get("main", {})
        if not any(plugin.get("name") == "http" for plugin in pipeline.get("plugins", {}).get("inputs", [])):
            return False
        # The monitoring API can report the input before its HTTP socket is bound.
        probe = run(
            ["docker", "exec", container, "bash", "-c", ": </dev/tcp/127.0.0.1/8080"],
            capture_output=True, timeout=5,
        )
        return probe.returncode == 0
    except requests.RequestException:
        return False


def upload(url):
    with TemporaryDirectory() as tmp, patch("routes.upload_routes.UPLOAD_FOLDER", tmp), \
            patch.object(Config, "LOGSTASH_URL", url), \
            patch("routes.upload_routes.save_upload_history", return_value="integration-test"):
        client = app.test_client()
        token = client.get("/api/csrf-token").json["csrf_token"]
        response = client.post(
            "/api/upload", headers={"X-CSRFToken": token},
            data={"file": (BytesIO(FIXTURE.read_bytes()), FIXTURE.name)},
        )
        if response.status_code != 200:
            raise RuntimeError(f"Upload failed: {response.status_code} {response.json}")
        return response.json["logs_count"]


def latest_per_meter(path):
    group = {"size": 2, "sources": [{"meter": {"terms": {"field": "meter_id"}}}]}
    latest = {}
    while True:
        result = es("POST", path + "/_search", {
            "size": 0, "query": POWER_FILTER,
            "aggs": {"meters": {"composite": group, "aggs": {
                "latest": {"top_metrics": {
                    "size": 1, "metrics": {"field": "power_w"}, "sort": {"@timestamp": "desc"},
                }}
            }}},
        })["aggregations"]["meters"]
        for bucket in result["buckets"]:
            latest[bucket["key"]["meter"]] = bucket["latest"]["top"][0]["metrics"]["power_w"]
        if not result["buckets"] or "after_key" not in result:
            return latest
        group["after"] = result["after_key"]


def signature(log):
    # Logstash serializes timestamps in UTC. Compare instants, including input offsets.
    return (log["meter_id"], log["zone"], log["power_w"], datetime.fromisoformat(log["@timestamp"]))


def main():
    index = "sbm-power-integration-" + uuid4().hex[:12]
    path = "/" + index
    network, image, pipeline = network_and_pipeline(index)
    before = es("GET", "/" + PRODUCTION_INDEX + "/_count")["count"]
    mapping = json.loads((ROOT / "kibana/power-mapping.json").read_bytes())
    es("PUT", path, {"settings": {"number_of_replicas": 0}, "mappings": mapping})
    print(f"Test index: {index}. Production count before: {before}.", flush=True)
    name = docker(
        "run", "-d", "--rm", "--pull", "never", "--hostname", "sbm-power-test",
        "--network", network, "-p", "127.0.0.1::8080", "-p", "127.0.0.1::9600",
        "--memory", "900m", "-e", "XPACK_MONITORING_ENABLED=false",
        "-e", f"LOGSTASH_INDEX={index}", "-e", f"LOGSTASH_ERROR_INDEX={index}-errors",
        "-e", "LS_JAVA_OPTS=-Xms128m -Xmx300m", image,
        "--pipeline.workers", "1", "-e", pipeline,
    ).strip()
    try:
        address = docker("port", name, "8080/tcp").strip()
        metrics_address = docker("port", name, "9600/tcp").strip()
        wait_for("Temporary Logstash HTTP input did not start",
                 lambda: pipeline_ready(metrics_address, name), timeout=240)
        records = json.loads(FIXTURE.read_bytes())
        assert upload("http://" + address) == len(records)
        print(f"Flask sent {len(records)} records to temporary Logstash.", flush=True)

        def indexed_docs():
            hits = es("POST", path + "/_search", {
                "size": len(records) + 1, "track_total_hits": True, "query": POWER_FILTER,
            })["hits"]
            return [hit["_source"] for hit in hits["hits"]] if hits["total"]["value"] == len(records) else None

        docs = wait_for("Power documents not found in Elasticsearch", indexed_docs, timeout=50)
        assert all(doc["log_type"] == "power" and doc["source_application"] == "iot-log-monitoring" for doc in docs)
        assert sorted(map(signature, docs)) == sorted(map(signature, records))
        fields = es("GET", path + "/_field_caps?fields=meter_id,power_w")["fields"]
        assert fields["meter_id"]["keyword"]["aggregatable"] and fields["power_w"]["double"]["aggregatable"]
        expected = {}
        for row in sorted(records, key=lambda row: datetime.fromisoformat(row["@timestamp"])):
            expected[row["meter_id"]] = row["power_w"]
        latest = latest_per_meter(path)
        assert set(latest) == set(expected)
        assert all(isclose(value, expected[meter]) for meter, value in latest.items())
        after = es("GET", "/" + PRODUCTION_INDEX + "/_count")["count"]
        assert before == after
        print(f"Elasticsearch search: {len(docs)} power records; power_w double; meter_id keyword.")
        print(f"Latest by meter: {latest}; sum: {sum(latest.values()):g} W.")
        print(f"Production count after: {after}. Test index retained: {index}.")
    except Exception:
        logs = run(["docker", "logs", "--tail", "35", name], capture_output=True, encoding="utf-8")
        print(logs.stdout + logs.stderr, file=sys.stderr)
        raise
    finally:
        try:
            docker("stop", name)
        except CalledProcessError:
            # Docker may already have removed the temporary container on exit.
            if docker("ps", "-aq", "--filter", "id=" + name).strip():
                raise


if __name__ == "__main__":
    main()
