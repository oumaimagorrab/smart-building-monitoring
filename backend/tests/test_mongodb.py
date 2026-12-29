import os
import subprocess
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

from pymongo.errors import ConnectionFailure

from app import app
from services import mongodb_service


class MongoModuleTests(TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_upload_metadata(self):
        with patch.object(mongodb_service, "uploads_collection") as collection:
            mongodb_service.save_upload_history("logs.csv", 4, size_bytes=410)
            document = collection.insert_one.call_args.args[0]
            self.assertEqual(set(document), {"filename", "date", "size_bytes", "status", "logs_count", "error"})
            self.assertEqual((document["filename"], document["size_bytes"], document["logs_count"], document["status"]),
                             ("logs.csv", 410, 4, "success"))
            self.assertIsNotNone(document["date"].utcoffset())

    def test_records_search_once_across_pagination_and_ignores_sensitive_terms(self):
        with patch("routes.log_routes.get_logs", return_value={"total": 12}), patch(
            "routes.log_routes.save_search_history"
        ) as save:
            for args in [
                "q=salle&zone=salle-5", "q=salle&zone=salle-5&page=2",
                "q=salle&zone=salle-5&page=1&record_history=0", "q=password%3Dexample",
                "q=prenom%40example.com", "",
            ]:
                self.assertEqual(self.client.get("/api/logs?" + args).status_code, 200)
            save.assert_called_once_with("salle", {"zone": "salle-5"}, 12)

    def test_search_history_and_unavailability(self):
        with patch("routes.log_routes.get_search_history", return_value=[{"q": "salle"}]) as find:
            response = self.client.get("/api/search-history?limit=5")
            self.assertEqual(response.json, {"count": 1, "searches": [{"q": "salle"}]})
            find.assert_called_once_with(5)
            self.assertEqual(self.client.get("/api/search-history?limit=51").status_code, 400)
            self.assertEqual(self.client.get("/api/search-history", headers={"Origin": "https://outside.example"}).status_code, 403)
        with patch("routes.log_routes.get_search_history", side_effect=ConnectionFailure):
            self.assertEqual(self.client.get("/api/search-history").status_code, 503)
        with patch("routes.log_routes.get_logs", return_value={"total": 0}), patch(
            "routes.log_routes.save_search_history", side_effect=ConnectionFailure
        ):
            self.assertEqual(self.client.get("/api/logs?q=salle").status_code, 200)

    def test_mongo_startup_ping_and_indexes(self):
        log = Mock()
        with patch.object(mongodb_service, "client") as mongo, patch.object(
            mongodb_service, "uploads_collection"
        ) as uploads, patch.object(mongodb_service, "searches_collection") as searches:
            self.assertTrue(mongodb_service.check_connection(log))
            mongo.admin.command.assert_called_once_with("ping")
            uploads.create_index.assert_called_once_with(mongodb_service.RECENT_FIRST)
            searches.create_index.assert_called_once_with(mongodb_service.RECENT_FIRST)
            mongo.admin.command.side_effect = ConnectionFailure
            self.assertFalse(mongodb_service.check_connection(log))
            log.warning.assert_called_once()
        with patch.object(mongodb_service, "check_connection") as check:
            import runpy
            runpy.run_module("app", run_name="startup_check")
            check.assert_called_once()

    def test_environment_configuration_in_new_process(self):
        result = subprocess.run(
            [sys.executable, "-c", "from config import Config; "
             "assert Config.MONGO_DATABASE == 'module4_test'; "
             "assert Config.MONGO_TIMEOUT_MS == 1250; "
             "assert Config.MONGO_URI == 'mongodb://127.0.0.1:27018/'"],
            env=dict(os.environ, MONGO_DATABASE="module4_test", MONGO_TIMEOUT_MS="1250",
                     MONGO_URI="mongodb://127.0.0.1:27018/"),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
