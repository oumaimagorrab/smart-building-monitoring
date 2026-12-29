
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

class Config:

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")

    MONGO_URI = os.getenv(
        "MONGO_URI",
        "mongodb://localhost:27017/"
    )
    MONGO_DATABASE = os.getenv("MONGO_DATABASE", "smart_building_db")
    MONGO_TIMEOUT_MS = int(os.getenv("MONGO_TIMEOUT_MS", "3000"))

    ELASTICSEARCH_URL = "http://localhost:9200"

    LOGSTASH_URL = os.getenv("LOGSTASH_URL", "http://localhost:8081")
    LOGSTASH_CSV_URL = os.getenv("LOGSTASH_CSV_URL", "http://localhost:8082")
    LOGSTASH_TXT_URL = os.getenv("LOGSTASH_TXT_URL", "http://localhost:8083")
    KIBANA_URL = os.getenv("KIBANA_URL", "http://localhost:5601")

    # Seuils de demonstration pour des locaux de type bureau.
    # Chaque niveau indique (borne basse, borne haute), bornes incluses.
    # Temperature : reperes INRS de confort et de chaleur en bureau.
    # Humidite : plage de confort resserree, alerte renforcee hors 30-70 %.
    # CO2 : paliers de ventilation du Umweltbundesamt.
    MEASUREMENT_THRESHOLDS = {
        "temperature": {"warning": (20, 26), "critical": (None, 30)},
        "humidity": {"warning": (40, 60), "critical": (30, 70)},
        "co2": {"warning": (None, 1000), "critical": (None, 2000)},
    }
