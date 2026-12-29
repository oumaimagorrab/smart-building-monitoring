import json

import requests
from flask import Blueprint, jsonify

from config import Config


kibana_bp = Blueprint("kibana", __name__)
DASHBOARD_ID = "smart-building-environment"


@kibana_bp.get("/api/kibana/dashboard")
def kibana_dashboard():
    url = f"{Config.KIBANA_URL.rstrip('/')}/api/saved_objects/dashboard/{DASHBOARD_ID}"
    try:
        response = requests.get(url, timeout=8, allow_redirects=False)
        if response.status_code == 404:
            return jsonify({"error": "Le Dashboard Smart Building Monitoring n’est pas importé dans Kibana."}), 503
        response.raise_for_status()
        if response.status_code == 200 and response.json().get("id") == DASHBOARD_ID:
            return jsonify({"dashboard_id": DASHBOARD_ID})
    except (requests.RequestException, ValueError):
        pass
    return jsonify({"error": "Kibana ne répond pas ou demande une authentification."}), 503


@kibana_bp.get("/api/kibana/dashboard/export")
def export_kibana_dashboard():
    url = f"{Config.KIBANA_URL.rstrip('/')}/api/saved_objects/_export"
    try:
        response = requests.post(url, headers={"kbn-xsrf": "dashboard-export"}, json={
            "objects": [{"type": "dashboard", "id": DASHBOARD_ID}],
            "includeReferencesDeep": True,
            "excludeExportDetails": True,
        }, timeout=15, allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Réponse Kibana inattendue")
        objects = [json.loads(line) for line in response.text.splitlines() if line.strip()]
        if not any(item.get("type") == "dashboard" and item.get("id") == DASHBOARD_ID for item in objects):
            raise ValueError("Dashboard absent de l’export Kibana")
    except (requests.RequestException, ValueError):
        return jsonify({"error": "Impossible d’exporter le dashboard Kibana."}), 503

    return jsonify(objects), 200, {
        "Content-Disposition": 'attachment; filename="smart-building-monitoring.json"',
        "Cache-Control": "no-store",
    }
