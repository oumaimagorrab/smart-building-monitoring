
import os
from flask import Blueprint, request, jsonify
from werkzeug.utils import secure_filename

from services.file_service import read_file
from services.logstash_service import send_log
from services.mongodb_service import save_upload_history, get_upload_history
from utils.validators import validate_logs

upload_bp = Blueprint("upload", __name__)

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"csv", "json", "txt"}


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def failed_upload(filename, error, status_code, logs_count=0):
    save_upload_history(filename=filename, logs_count=logs_count, status="error", error=error)
    return jsonify({"error": error}), status_code


@upload_bp.route("/api/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "Aucun fichier envoyé"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "Aucun fichier sélectionné"}), 400

    filename = secure_filename(file.filename)
    if not allowed_file(file.filename):
        return failed_upload(filename or file.filename, "Format non accepté. Utilisez CSV, JSON ou TXT", 400)

    sent_count = 0
    try:
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        file_path = os.path.join(UPLOAD_FOLDER, filename)

        file.save(file_path)

        try:
            logs = read_file(file_path)
        except UnicodeDecodeError:
            return failed_upload(filename, "Le fichier doit être encodé en UTF-8.", 400)
        except ValueError as error:
            return failed_upload(filename, str(error), 400)

        extension = os.path.splitext(filename)[1].lower()
        is_valid, error = validate_logs(logs, allow_legacy=extension in {".csv", ".json"})

        if not is_valid:
            return failed_upload(filename, error, 400)

        for log in logs:
            if "co2" in log:
                log["co2"] = float(log["co2"])
                log["log_type"] = "environment"
            if not send_log(log):
                return failed_upload(filename, "Erreur lors de l'envoi des logs à Logstash", 502, sent_count)
            sent_count += 1

        # Enregistrer l'import dans MongoDB
        upload_id = save_upload_history(
            filename=filename,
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
        return failed_upload(filename, str(error), 500, sent_count)
@upload_bp.route("/api/uploads", methods=["GET"])
def get_uploads():
    history = get_upload_history()

    return jsonify({
        "count": len(history),
        "uploads": history
    }), 200
