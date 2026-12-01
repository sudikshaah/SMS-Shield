from flask import Flask
from src.api.routes import api_bp
from src.api.model_service import load_artifacts

def create_app(load_model=True):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB uploads
    app.register_blueprint(api_bp)

    if load_model:
        try:
            load_artifacts()
            app.logger.info("SMS model artifacts loaded.")
        except Exception as exc:
            # The API remains available; prediction endpoints return 503 until M3's
            # compatible model and M2's vectorizer/preprocessor are installed.
            app.logger.warning("Model is not ready: %s", exc)
    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
