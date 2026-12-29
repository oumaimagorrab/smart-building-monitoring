import csv
from io import StringIO
from itertools import chain
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, Response, current_app, jsonify, request
from pymongo.errors import PyMongoError
from services.elasticsearch_service import export_logs, get_logs
from services.mongodb_service import get_search_history, save_search_history

log_bp = Blueprint("logs", __name__)
SENSITIVE_SEARCH = re.compile(
    r"password|mot\s+de\s+passe|passwd|authorization|secret|token|api[ _-]?key|bearer|"
    r"[\w+.-]+://[^\s/]+:[^\s/]+@|eyJ[\w-]+\.[\w-]+\.[\w-]+|"
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|[a-z0-9_+/=-]{32,}",
    re.IGNORECASE,
)


def search_options():
    fields = ("sensor_id", "zone", "log_type", "status", "q")
    options = {field: request.args.get(field, "").strip() for field in fields}
    if options["status"] and options["status"] not in ("normal", "warning", "critical"):
        raise ValueError("Le statut doit valoir normal, warning ou critical")
    if any(len(value) > 200 for value in options.values()):
        raise ValueError("La recherche est limitée à 200 caractères")
    sort_by = request.args.get("sort") or None
    sort_order = request.args.get("order", "desc")
    if sort_by not in (None, "date", "level", "service", "ingest") or sort_order not in ("asc", "desc"):
        raise ValueError("Tri invalide. Utilisez date, level, service ou ingest et l’ordre asc ou desc.")
    time_zone = request.args.get("time_zone", "UTC")
    try:
        ZoneInfo(time_zone)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError("Fuseau horaire de recherche invalide.") from error
    return {**options, "sort_by": sort_by, "sort_order": sort_order, "time_zone": time_zone}


@log_bp.get("/api/logs")
def get_all_logs():
    try:
        options = search_options()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    page = request.args.get("page", default=1, type=int)
    per_page = request.args.get("per_page", default=10, type=int)
    if page < 1:
        return jsonify({"error": "La page doit être supérieure ou égale à 1"}), 400
    if not 1 <= per_page <= 100:
        return jsonify({"error": "per_page doit être compris entre 1 et 100"}), 400

    try:
        result = get_logs(page=page, per_page=per_page, **options)
        q = options["q"]
        filters = {key: options[key] for key in ("sensor_id", "zone", "log_type", "status") if options[key]}
        if (page == 1 and request.args.get("record_history") != "0" and (q or filters)
                and not any(SENSITIVE_SEARCH.search(value) for value in (q, *filters.values()))):
            try:
                save_search_history(q, filters, result.get("total"))
            except PyMongoError as error:
                current_app.logger.warning("Historique des recherches indisponible (%s).", type(error).__name__)

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


def safe_csv_cell(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


@log_bp.get("/api/logs/export")
def export_search():
    try:
        options = search_options()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    rows = export_logs(**options)
    try:
        first = next(rows, None)
    except Exception:
        current_app.logger.exception("Impossible d’ouvrir l’export des logs.")
        return jsonify({"error": "Impossible de préparer l’export CSV."}), 502

    def stream():
        buffer = StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["Date/Heure", "Niveau", "Service", "Message"])
        yield "\ufeff" + buffer.getvalue()
        for row in chain((first,) if first is not None else (), rows):
            buffer.seek(0)
            buffer.truncate()
            writer.writerow(safe_csv_cell(row.get(field, "")) for field in (
                "@timestamp", "display_level", "display_service", "display_message",
            ))
            yield buffer.getvalue()

    response = Response(stream(), mimetype="text/csv", headers={
        "Content-Disposition": 'attachment; filename="logs.csv"',
        "Cache-Control": "no-store",
    })
    response.call_on_close(rows.close)
    return response


@log_bp.get("/api/search-history")
def search_history():
    limit = request.args.get("limit", "25")
    if not limit.isascii() or not limit.isdecimal() or len(limit) > 2 or not 1 <= int(limit) <= 50:
        return jsonify({"error": "La limite doit être comprise entre 1 et 50."}), 400
    try:
        searches = get_search_history(int(limit))
    except PyMongoError:
        return jsonify({"error": "L’historique des recherches est temporairement indisponible."}), 503
    return jsonify({"count": len(searches), "searches": searches}), 200, {"Cache-Control": "no-store"}
