"""Flask application entry point for SMS Shield."""

import os

from flask import Flask

from src.api.model_service import load_artifacts
from src.api.routes import api_bp


def create_app(load_model: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB uploads
    app.register_blueprint(api_bp)

    if load_model:
        try:
            load_artifacts()
            app.logger.info("SMS model pipeline loaded.")
        except Exception as exc:
            # Keep server reachable so /api/health reports 503 MODEL_NOT_LOADED cleanly.
            app.logger.warning("Model is not ready: %s", exc)
    return app


app = create_app()

if __name__ == "__main__":
    debug_enabled = os.getenv("FLASK_DEBUG", "0").lower() in {"1", "true", "yes"}
    app.run(host="127.0.0.1", port=5000, debug=debug_enabled)
