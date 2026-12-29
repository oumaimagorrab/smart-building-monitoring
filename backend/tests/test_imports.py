import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import app
from services.elasticsearch_service import measurement_status


FIXTURES = Path(__file__).resolve().parents[1] / "test_files"


class ImportTests(TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = self.client.get("/api/csrf-token").json["csrf_token"]
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("routes.upload_routes.UPLOAD_FOLDER", directory))
        self.send_log = self.enterContext(patch("routes.upload_routes.send_log", return_value=True))
        self.save_history = self.enterContext(patch(
            "routes.upload_routes.save_upload_history", return_value="history-id"
        ))

    def upload(self, filename, content):
        return self.client.post(
            "/api/upload", headers={"X-CSRFToken": self.token},
            data={"file": (BytesIO(content), filename)},
        )

    def test_upload_requires_a_token(self):
        for headers in ({}, {"X-CSRFToken": "invalid"}):
            response = self.client.post("/api/upload", headers=headers)
            self.assertEqual(response.status_code, 400)
        self.send_log.assert_not_called()
        self.save_history.assert_not_called()

    def test_external_origin_cannot_read_token_or_submit_upload(self):
        external = {"Origin": "https://untrusted.example"}
        self.assertEqual(self.client.get("/api/csrf-token", headers=external).status_code, 403)
        external["X-CSRFToken"] = self.token
        self.assertEqual(self.client.post("/api/upload", headers=external).status_code, 403)
        self.send_log.assert_not_called()

    def test_local_frontend_can_receive_token_and_submit(self):
        origin = "http://localhost:5500"
        response = self.client.get("/api/csrf-token", headers={"Origin": origin})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Access-Control-Allow-Origin"), origin)
        self.assertEqual(response.headers.get("Access-Control-Allow-Credentials"), "true")
        response = self.client.post(
            "/api/upload",
            headers={"Origin": origin, "X-CSRFToken": response.json["csrf_token"]},
        )
        self.assertEqual(response.json["error"], "Aucun fichier envoyé")


    def test_imports_with_numeric_co2(self):
        expectations = {
            "logs.csv": [850.0, 1150.0, 2100.0],
            "logs.json": [950.0, 2050.5],
            "logs.txt": [900.0, 1250.5, 2200.0],
        }
        for name, values in expectations.items():
            with self.subTest(filename=name):
                self.send_log.reset_mock()
                self.save_history.reset_mock()
                response = self.upload(name, (FIXTURES / name).read_bytes())
                self.assertEqual(response.status_code, 200, response.json)
                self.assertEqual(response.json["logs_count"], len(values))
                self.assertTrue(all(call.kwargs["source_format"] == name.rsplit(".", 1)[1]
                                    for call in self.send_log.call_args_list))
                documents = [call.args[0] for call in self.send_log.call_args_list]
                self.assertEqual([doc["co2"] for doc in documents], values)
                self.assertTrue(all(isinstance(doc["co2"], float) for doc in documents))
                self.assertEqual({doc["log_type"] for doc in documents}, {"environment"})
                self.save_history.assert_called_once_with(
                    filename=name, size_bytes=(FIXTURES / name).stat().st_size, logs_count=len(values), status="success"
                )

    def test_legacy_files_and_blank_optional_cells(self):
        for name, contents in [
            ("old.csv", b"sensor_id,zone,log_type,temperature,humidity\ncapteur,salle,temperature,24,50\n"),
            ("blank.csv", b"sensor_id,zone,log_type,temperature,humidity,co2\ncapteur,salle,temperature,24,50,\n"),
            ("old.json", b'{"sensor_id":"capteur","zone":"salle","log_type":"temperature","temperature":24,"humidity":50}'),
        ]:
            with self.subTest(filename=name):
                response = self.upload(name, contents)
                self.assertEqual(response.status_code, 200, response.json)
                self.assertNotIn("co2", self.send_log.call_args.args[0])
                self.assertEqual(self.send_log.call_args.args[0]["log_type"], "temperature")

    def test_invalid_co2_is_rejected_before_sending_any_row(self):
        template = b'[{"sensor_id":"a","zone":"z","log_type":"environment","temperature":24,"humidity":50,"co2":900},' \
                   b'{"sensor_id":"b","zone":"z","log_type":"environment","temperature":24,"humidity":50,"co2":%s}]'
        for value in (b'"abc"', b'null', b'true', b'-1', b'NaN', b'1e309', b'1000001'):
            with self.subTest(value=value):
                response = self.upload("bad.json", template % value)
                self.assertEqual(response.status_code, 400, response.json)
                self.send_log.assert_not_called()
                self.save_history.assert_called_with(filename="bad.json", size_bytes=len(template % value), logs_count=0, status="error", error=response.json["error"])

    def test_empty_and_malformed_txt(self):
        header = b"sensor_id|zone|log_type|co2\n"
        for name, contents, message in [
            ("empty.txt", b"\n ", "aucun log"),
            ("header.txt", header, "aucun log"),
            ("bad-header.txt", b"sensor_id|zone|zone\n", "invalide"),
            ("invalid.txt", (FIXTURES / "invalid.txt").read_bytes(), "ligne 3"),
            ("missing.txt", header + b"capteur||co2|800", "zone"),
            ("bad-value.txt", b"sensor_id|zone|log_type|co2|temperature|humidity\ncapteur|salle|environment|abc|24|50", "co2"),
            ("bad-encoding.txt", b"\xff", "UTF-8"),
        ]:
            with self.subTest(filename=name):
                response = self.upload(name, contents)
                self.assertEqual(response.status_code, 400, response.json)
                self.assertIn(message, response.json["error"])
                self.send_log.assert_not_called()
                self.save_history.assert_called_with(filename=name, size_bytes=len(contents), logs_count=0, status="error", error=response.json["error"])


    def test_incomplete_readings_are_rejected(self):
        for name, content in [
            ("one.csv", b"sensor_id,zone,log_type,temperature\ns,z,temperature,24"),
            ("none.json", b'{"sensor_id":"s","zone":"z","log_type":"temperature"}'),
            ("new.json", b'{"sensor_id":"s","zone":"z","log_type":"environment","temperature":24,"humidity":50}'),
            ("old.txt", b"sensor_id|zone|log_type|temperature|humidity\ns|z|temperature|24|50"),
        ]:
            with self.subTest(filename=name):
                response = self.upload(name, content)
                self.assertEqual(response.status_code, 400, response.json)
                self.assertIn("Mesures obligatoires manquantes", response.json["error"])
        self.send_log.assert_not_called()

    def test_status_uses_all_available_measurements(self):
        self.assertEqual(measurement_status({"temperature": 24, "humidity": 50, "co2": 650}), "normal")
        self.assertEqual(measurement_status({"temperature": 28, "humidity": 50, "co2": 650}), "warning")
        self.assertEqual(measurement_status({"temperature": 24, "humidity": 65, "co2": 650}), "warning")
        self.assertEqual(measurement_status({"temperature": 28, "humidity": 50, "co2": 2100}), "critical")
        self.assertEqual(measurement_status({"temperature": 24, "humidity": 50}), "normal")

    def test_partial_delivery_is_recorded_as_failed(self):
        self.send_log.side_effect = [True, False]
        response = self.upload("logs.csv", (FIXTURES / "logs.csv").read_bytes())
        self.assertEqual(response.status_code, 502)
        self.save_history.assert_called_once_with(
            filename="logs.csv", size_bytes=(FIXTURES / "logs.csv").stat().st_size, logs_count=1, status="error", error=response.json["error"]
        )

    def test_imports_power_reading_with_original_timestamp(self):
        raw = (FIXTURES / "power-example.json").read_bytes()
        response = self.upload("power-example.json", raw)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["logs_count"], 1)
        expected = json.loads(raw)
        expected["power_w"] = 850.0
        expected["log_type"] = "power"
        self.send_log.assert_called_once_with(expected, source_format='json')
        self.assertIsInstance(self.send_log.call_args.args[0]["power_w"], float)

    def test_imports_multiple_independent_power_meters(self):
        raw = (FIXTURES / "power-multiple.json").read_bytes()
        records = json.loads(raw)
        response = self.upload("power-multiple.json", raw)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["logs_count"], 6)
        expected = [{**row, "power_w": float(row["power_w"]), "log_type": "power"} for row in records]
        self.assertEqual([call.args[0] for call in self.send_log.call_args_list], expected)
        self.assertEqual(len({row["meter_id"] for row in records}), 3)
        self.save_history.assert_called_once_with(
            filename="power-multiple.json", size_bytes=len(raw), logs_count=6, status="success"
        )

    def test_rejects_invalid_power_readings_before_sending(self):
        raw = (FIXTURES / "power-invalid.json").read_bytes()
        cases = json.loads(raw)
        fields = (
            "power_w", "power_w", "power_w", "power_w", "power_w", "power_w", "power_w",
            "meter_id", "zone", "@timestamp", "@timestamp", "@timestamp",
            "meter_id", "zone", "power_w", "@timestamp",
        )
        for position, (record, field) in enumerate(zip(cases, fields, strict=True), 1):
            with self.subTest(case=position, field=field):
                response = self.upload("power-invalid.json", json.dumps(record).encode())
                self.assertEqual(response.status_code, 400, response.json)
                self.assertIn(field, response.json["error"])
        response = self.upload("power-invalid.json", raw)
        self.assertEqual(response.status_code, 400, response.json)
        self.assertIn("Log 1", response.json["error"])
        self.send_log.assert_not_called()

    def test_upload_size_and_unsupported_extension(self):
        from routes.upload_routes import MAX_UPLOAD_BYTES

        for name, content, expected in [
            ("logs.csv", b"x" * (MAX_UPLOAD_BYTES + 1), 413),
            ("logs.csv", b"x" * (MAX_UPLOAD_BYTES + 100_000), 413),
            ("logs.exe", b"abc", 400),
        ]:
            with self.subTest(name=name, size=len(content)):
                response = self.upload(name, content)
                self.assertEqual(response.status_code, expected)
                self.assertIn("error", response.json)
                self.send_log.assert_not_called()

    def test_recent_uploads_with_legacy_history(self):
        from pymongo.errors import ConnectionFailure

        uploads = [
            {"filename": "logs.txt", "status": "error", "size_bytes": 98},
            {"filename": "legacy.csv", "status": "success"},
        ]
        with patch("routes.upload_routes.get_upload_history", return_value=uploads) as history:
            response = self.client.get("/api/uploads?limit=5")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"count": 2, "uploads": uploads})
            history.assert_called_once_with(limit=5)
            self.assertEqual(self.client.get("/api/uploads?limit=0").status_code, 400)
        with patch("routes.upload_routes.get_upload_history", side_effect=ConnectionFailure):
            self.assertEqual(self.client.get("/api/uploads").status_code, 503)

    def test_invalid_csv_quoting_is_rejected_before_logstash(self):
        bad_csv = b'sensor_id,zone,temperature,humidity,log_type\ns,"unclosed,24,50,temperature'
        response = self.upload("invalid.csv", bad_csv)
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSV invalide", response.json["error"])
        self.send_log.assert_not_called()

    def test_txt_is_forwarded_to_its_dedicated_listener(self):
        from config import Config
        from services.logstash_service import send_log

        log = {"log_type": "sensor", "sensor_type": "temperature", "temperature": 23}
        with patch("services.logstash_service.requests.post") as post:
            self.assertTrue(send_log(log, source_format="txt"))
            post.assert_called_once_with(
                Config.LOGSTASH_TXT_URL, json=log,
                headers={"X-SBM-Format": "txt"}, timeout=5,
            )
