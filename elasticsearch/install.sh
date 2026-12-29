#!/bin/sh
set -eu
config_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
es_url="${ELASTICSEARCH_URL:-http://localhost:9200}"
es_url="${es_url%/}"

curl --fail-with-body --silent --show-error --max-time 30 \
    -X PUT -H 'Content-Type: application/json' \
    --data-binary "@$config_dir/smart-building-telemetry-90d.json" \
    "$es_url/_ilm/policy/smart-building-telemetry-90d"
printf '\n'
curl --fail-with-body --silent --show-error --max-time 30 \
    -X PUT -H 'Content-Type: application/json' \
    --data-binary "@$config_dir/smart-building-logs-template.json" \
    "$es_url/_index_template/smart-building-logs-template"
printf '\n'
