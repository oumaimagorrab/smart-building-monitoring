import csv
from io import StringIO
import json

import requests

from config import Config


CSV_FIELDS = ("sensor_id", "zone", "temperature", "humidity", "co2", "log_type",
              "meter_id", "power_w", "@timestamp")
NUMERIC_FIELDS = {"temperature", "humidity", "co2", "power_w"}


def send_log(log_data, *, source_format="json"):
    try:
        if source_format == "csv":
            line = StringIO(newline="")
            extras = {key: value for key, value in log_data.items() if key not in CSV_FIELDS}
            values = [log_data.get(key) for key in CSV_FIELDS]
            # CSV numeric cells may contain whitespace accepted by Flask validation.
            for index, field in enumerate(CSV_FIELDS):
                if field in NUMERIC_FIELDS and isinstance(values[index], str):
                    values[index] = values[index].strip()
            csv.writer(line).writerow([*values, json.dumps(extras, ensure_ascii=False)])
            response = requests.post(Config.LOGSTASH_CSV_URL, data=line.getvalue().encode("utf-8"),
                                     headers={"Content-Type": "text/csv; charset=utf-8"}, timeout=5)
        else:
            url = Config.LOGSTASH_TXT_URL if source_format == "txt" else Config.LOGSTASH_URL
            response = requests.post(url, json=log_data,
                                     headers={"X-SBM-Format": source_format}, timeout=5)
        response.raise_for_status()
        return True
    except requests.exceptions.RequestException as error:
        print(f"Erreur lors de l’envoi à Logstash : {error}")
        return False
