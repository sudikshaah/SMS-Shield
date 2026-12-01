"""Flask application entry point for SMS Shield."""

import os

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from src.api.model_service import load_artifacts
from src.api.routes import api_bp


def create_app(load_model: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB uploads
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)
    app.register_blueprint(api_bp)

    @app.after_request
    def _set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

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
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    app.run(host=host, port=port, debug=debug_enabled)
