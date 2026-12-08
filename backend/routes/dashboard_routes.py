from flask import Blueprint, current_app, jsonify
from requests import RequestException

from services.statistics_service import get_dashboard


dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/api/dashboard")
def dashboard():
    try:
        return jsonify(get_dashboard())
    except RequestException:
        current_app.logger.exception("Impossible de charger le Dashboard Elasticsearch")
        return jsonify({"error": "Les données du Dashboard sont indisponibles."}), 503
