
import logging
import os
from secrets import token_hex
from urllib.parse import urlsplit

from flask import Flask, jsonify, redirect, request, send_from_directory, url_for
from flask_cors import CORS
from flask_wtf.csrf import CSRFError, CSRFProtect, generate_csrf

from routes.upload_routes import MAX_UPLOAD_BYTES, upload_bp
from routes.log_routes import log_bp
from routes.dashboard_routes import dashboard_bp
from routes.kibana_routes import kibana_bp
from routes.statistics_routes import statistics_bp
from services.mongodb_service import check_connection

app = Flask(__name__, static_folder="../frontend", static_url_path="/frontend")

app.logger.setLevel(logging.INFO)
check_connection(app.logger)

app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or token_hex(32), SESSION_COOKIE_SAMESITE="Lax")
CORS(app, resources={
    r"/api/(?:upload|csrf-token)$": {"supports_credentials": True},
    r"/*": {},
})


@app.before_request
def restrict_history_and_import_origins():
    if request.endpoint not in {"csrf_token", "upload.upload_file", "logs.search_history"}:
        return None
    if request.endpoint == "upload.upload_file":
        request.max_content_length = MAX_UPLOAD_BYTES + 64 * 1024
    origin = request.headers.get("Origin")
    if not origin or origin == request.host_url.rstrip("/"):
        return None
    try:
        source = urlsplit(origin)
        target = urlsplit(request.host_url)
        if (
            source.scheme == target.scheme
            and source.hostname == target.hostname
            and source.port in {5500, 5502}
            and not (source.username or source.password or source.path or source.query or source.fragment)
        ):
            return None
    except ValueError:
        pass
    if request.endpoint == "logs.search_history":
        return jsonify({"error": "Origine non autorisée pour cet historique."}), 403
    return jsonify({"error": "Origine non autorisée pour l'importation."}), 403


CSRFProtect(app)


@app.get("/api/csrf-token")
def csrf_token():
    return jsonify({"csrf_token": generate_csrf()}), 200, {"Cache-Control": "no-store"}


@app.errorhandler(413)
def handle_upload_too_large(error):
    return jsonify({"error": "Fichier trop volumineux. La taille maximale est de 10 Mio."}), 413


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    return jsonify({"error": "Jeton de sécurité absent ou invalide. Relancez l'importation."}), 400

app.register_blueprint(upload_bp)
app.register_blueprint(log_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(kibana_bp)
app.register_blueprint(statistics_bp)


@app.route("/", methods=["GET"])
def home():
    return redirect(url_for("frontend_home"))


@app.get("/frontend/")
def frontend_home():
    return app.send_static_file("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "OK",
        "service": "backend"
    })


@app.route("/docs", methods=["GET"])
def swagger_ui():
    return send_from_directory(
        os.path.join(app.root_path, "docs"),
        "index.html"
    )


@app.route("/openapi.yaml", methods=["GET"])
def openapi_spec():
    return send_from_directory(
        os.path.join(app.root_path, "docs"),
        "openapi.yaml"
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

