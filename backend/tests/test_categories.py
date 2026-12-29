import csv
import io
import json
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import app

RECORDS = [
    {"log_type": "sensor", "sensor_id": "qa-temp", "zone": "qa-salle", "sensor_type": "temperature", "temperature": 23.5},
    {"log_type": "sensor", "sensor_id": "qa-humidity", "zone": "qa-salle", "sensor_type": "humidity", "humidity": 52.75},
    {"log_type": "sensor", "sensor_id": "qa-light", "zone": "qa-salle", "sensor_type": "light", "light_lux": 720},
    {"log_type": "sensor", "sensor_id": "qa-co2", "zone": "qa-salle", "sensor_type": "co2", "co2_ppm": 630},
    {"log_type": "alert", "severity": "warning", "alert_type": "temperature", "source_sensor_id": "qa-temp", "message": "Seuil dépassé", "zone": "qa-salle"},
    {"log_type": "alert", "severity": "critical", "alert_type": "co2", "source_sensor_id": "qa-co2", "message": "Anomalie critique", "zone": "qa-salle"},
    {"log_type": "maintenance", "equipment_id": "qa-new", "equipment_type": "fan", "wear_percentage": 0, "predicted_failure": False},
    {"log_type": "maintenance", "equipment_id": "qa-worn", "equipment_type": "fan", "wear_percentage": 79, "predicted_failure": False, "message": "Planifier une maintenance"},
    {"log_type": "maintenance", "equipment_id": "qa-risk", "equipment_type": "fan", "wear_percentage": 94, "predicted_failure": True},
    {"log_type": "energy", "meter_id": "qa-electric", "energy_type": "electricity", "power_w": 0},
    {"log_type": "energy", "meter_id": "qa-water", "energy_type": "water", "water_consumption_l": 15.25},
    {"log_type": "energy", "meter_id": "qa-heating", "energy_type": "heating", "heating_kwh": 4.5},
    {"log_type": "occupancy", "room_id": "qa-empty", "occupancy_count": 0, "capacity": 20},
    {"log_type": "occupancy", "room_id": "qa-part", "occupancy_count": 11, "capacity": 20, "occupancy_rate": 55},
    {"log_type": "occupancy", "room_id": "qa-near", "occupancy_count": 19, "capacity": 20, "occupancy_rate": 95},
]


def mixed_csv(rows):
    buffer = io.StringIO()
    fields = sorted(set().union(*(row.keys() for row in rows)))
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


class CategoryImportTests(TestCase):
    def setUp(self):
        self.api = app.test_client()
        self.token = self.api.get("/api/csrf-token").json["csrf_token"]
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("routes.upload_routes.UPLOAD_FOLDER", folder))
        self.enterContext(patch("routes.upload_routes.save_upload_history", return_value="test"))
        self.send = self.enterContext(patch("routes.upload_routes.send_log", return_value=True))

    def upload(self, filename, data):
        return self.api.post("/api/upload", headers={"X-CSRFToken": self.token},
                             data={"file": (io.BytesIO(data), filename)})

    def test_mixed_formats_keep_five_categories_and_native_values(self):
        for filename, content in (("mixed.json", json.dumps(RECORDS).encode()), ("mixed.csv", mixed_csv(RECORDS))):
            with self.subTest(filename=filename):
                self.send.reset_mock()
                response = self.upload(filename, content)
                self.assertEqual(response.status_code, 200, response.json)
                self.assertEqual(response.json["logs_count"], len(RECORDS))
                rows = [call.args[0] for call in self.send.call_args_list]
                self.assertEqual([row["log_type"] for row in rows], [row["log_type"] for row in RECORDS])
                self.assertNotIn("humidity", rows[0])
                self.assertNotIn("temperature", rows[1])
                self.assertEqual(rows[2]["light_lux"], 720)
                self.assertEqual(rows[3]["co2_ppm"], rows[3]["co2"])
                self.assertIs(rows[8]["predicted_failure"], True)
                self.assertEqual(rows[9]["power_w"], 0)
                self.assertEqual(rows[12]["occupancy_rate"], 0)
                self.assertIsInstance(rows[13]["occupancy_count"], int)

    def test_invalid_row_rejects_entire_batch_with_precise_error(self):
        for record, field in (
            (dict(RECORDS[0], sensor_type="humidity"), "humidity"),
            (dict(RECORDS[0], temperature=None), "temperature"),
            (dict(RECORDS[0], humidity=110), "humidity"),
            (dict(RECORDS[4], source_sensor_id=""), "source_sensor_id"),
            (dict(RECORDS[4], severity="normal"), "severity"),
            (dict(RECORDS[6], wear_percentage=-1), "wear_percentage"),
            (dict(RECORDS[6], predicted_failure=1), "predicted_failure"),
            (dict(RECORDS[9], energy_type="water"), "water_consumption_l"),
            (dict(RECORDS[10], water_consumption_l=-1), "water_consumption_l"),
            (dict(RECORDS[13], occupancy_rate=10), "occupancy_rate"),
            (dict(RECORDS[13], occupancy_count=25), "occupancy_count"),
            (dict(RECORDS[13], occupancy_count=1.2), "occupancy_count"),
            (dict(RECORDS[0], timestamp="2026-12-29T08:00:00"), "timestamp"),
        ):
            with self.subTest(category=record["log_type"], field=field):
                response = self.upload("invalid.json", json.dumps([RECORDS[0], record]).encode())
                self.assertEqual(response.status_code, 400, response.json)
                self.assertIn(f"Log 2 ({record['log_type']})", response.json["error"])
                self.assertIn(field, response.json["error"])
                self.send.assert_not_called()

    def test_txt_and_timestamp_alias_preserve_new_sensor(self):
        payload = ("log_type|sensor_id|zone|sensor_type|temperature|timestamp\n"
                   "sensor|qa-txt|qa-salle|temperature|25.4|2026-12-29T08:00:00+01:00")
        response = self.upload("sensor.txt", payload.encode())
        self.assertEqual(response.status_code, 200, response.json)
        record = self.send.call_args.args[0]
        self.assertEqual(record["@timestamp"], "2026-12-29T08:00:00+01:00")
        self.assertEqual(record["temperature"], 25.4)
