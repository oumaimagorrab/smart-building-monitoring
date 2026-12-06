
from flask import Blueprint, request, jsonify
from services.elasticsearch_service import get_logs

log_bp = Blueprint("logs", __name__)


@log_bp.route("/api/logs", methods=["GET"])
def get_all_logs():
    try:
        sensor_id = request.args.get("sensor_id", "").strip()
        zone = request.args.get("zone", "").strip()
        log_type = request.args.get("log_type", "").strip()

        status = request.args.get("status", "").strip()
        if status and status not in ("normal", "warning"):
            return jsonify({"error": "Le statut doit valoir normal ou warning"}), 400

        q = request.args.get("q", "").strip()
        if any(len(value) > 200 for value in (q, sensor_id, zone, log_type)):
            return jsonify({"error": "La recherche est limit\u00e9e \u00e0 200 caract\u00e8res"}), 400

        page = request.args.get("page", default=1, type=int)
        per_page = request.args.get("per_page", default=10, type=int)

        if page is None or page < 1:
            return jsonify({"error": "La page doit être supérieure ou égale à 1"}), 400

        if per_page is None or per_page < 1 or per_page > 100:
            return jsonify({"error": "per_page doit être compris entre 1 et 100"}), 400

        result = get_logs(
            sensor_id=sensor_id,
            zone=zone,
            log_type=log_type,
            page=page,
            per_page=per_page,
            q=q,
            status=status
        )

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
