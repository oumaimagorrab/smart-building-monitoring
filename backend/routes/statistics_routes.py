from flask import Blueprint, current_app, jsonify
from requests import RequestException

from services.statistics_service import get_statistics


statistics_bp = Blueprint("statistics", __name__)


@statistics_bp.get("/api/statistics")
def statistics():
    try:
        return jsonify(get_statistics())
    except RequestException:
        current_app.logger.exception("Impossible de charger les statistiques Elasticsearch")
        return jsonify({"error": "Le service de statistiques est indisponible."}), 503
