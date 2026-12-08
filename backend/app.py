
from flask import Flask, jsonify, redirect, send_from_directory, url_for
from flask_cors import CORS
import os

from routes.upload_routes import upload_bp
from routes.log_routes import log_bp
from routes.dashboard_routes import dashboard_bp
from routes.statistics_routes import statistics_bp

app = Flask(__name__, static_folder="../frontend", static_url_path="/frontend")

CORS(app)

app.register_blueprint(upload_bp)
app.register_blueprint(log_bp)
app.register_blueprint(dashboard_bp)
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

