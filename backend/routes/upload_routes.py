
import os
from flask import Blueprint, request, jsonify
from pymongo.errors import PyMongoError
from werkzeug.utils import secure_filename

from services.file_service import read_file
from services.logstash_service import send_log
from services.mongodb_service import save_upload_history, get_upload_history
from utils.validators import validate_logs

upload_bp = Blueprint("upload", __name__)

UPLOAD_FOLDER = "uploads"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"csv", "json", "txt"}


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def failed_upload(filename, size_bytes, error, status_code, logs_count=0):
    save_upload_history(filename=filename, size_bytes=size_bytes, logs_count=logs_count,
                        status="error", error=error)
    return jsonify({"error": error}), status_code


@upload_bp.route("/api/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "Aucun fichier envoyé"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "Aucun fichier sélectionné"}), 400

    file.stream.seek(0, os.SEEK_END)
    size_bytes = file.stream.tell()
    file.stream.seek(0)
    filename = secure_filename(file.filename)
    if size_bytes > MAX_UPLOAD_BYTES:
        return failed_upload(filename, size_bytes, "Fichier trop volumineux. La taille maximale est de 10 Mio.", 413)
    if not allowed_file(filename):
        return failed_upload(filename or file.filename, size_bytes, "Format non accepté. Utilisez CSV, JSON ou TXT", 400)

    sent_count = 0
    try:
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        file_path = os.path.join(UPLOAD_FOLDER, filename)

        file.save(file_path)

        try:
            logs = read_file(file_path)
        except UnicodeDecodeError:
            return failed_upload(filename, size_bytes, "Le fichier doit être encodé en UTF-8.", 400)
        except ValueError as error:
            return failed_upload(filename, size_bytes, str(error), 400)

        extension = os.path.splitext(filename)[1].lower()
        is_valid, error = validate_logs(logs, allow_legacy=extension in {".csv", ".json"})

        if not is_valid:
            return failed_upload(filename, size_bytes, error, 400)

        for log in logs:
            if 'co2' in log:
                log['co2'] = float(log['co2'])
                log['log_type'] = 'environment'
            if not send_log(log):
                return failed_upload(filename, size_bytes, "Erreur lors de l'envoi des logs à Logstash", 502, sent_count)
            sent_count += 1

        # Enregistrer l'import dans MongoDB
        upload_id = save_upload_history(
            filename=filename,
            size_bytes=size_bytes,
            logs_count=len(logs),
            status="success"
        )

        if upload_id is None:
            return jsonify({
                "error": "Les logs ont été envoyés, mais l'historique n'a pas été enregistré"
            }), 500

        return jsonify({
            "message": "Fichier importé avec succès",
            "filename": filename,
            "logs_count": len(logs),
            "upload_id": upload_id
        }), 200

    except Exception as error:
        return failed_upload(filename, size_bytes, str(error), 500, sent_count)
@upload_bp.route("/api/uploads", methods=["GET"])
def get_uploads():
    limit = request.args.get("limit", "50")
    if not limit.isascii() or not limit.isdecimal() or len(limit) > 2 or not 1 <= int(limit) <= 50:
        return jsonify({"error": "Le nombre d’importations doit être compris entre 1 et 50."}), 400
    try:
        history = get_upload_history(limit=int(limit))
    except PyMongoError:
        return jsonify({"error": "L’historique des imports est temporairement indisponible."}), 503

    return jsonify({
        "count": len(history),
        "uploads": history
    }), 200
