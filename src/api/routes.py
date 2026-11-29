import csv
import io
import uuid
from flask import Blueprint, current_app, jsonify, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge
from src.api.model_service import model_ready, model_status, predict_text
from src.api.validators import validate_text, find_text_column
from src.utils.csv_utils import parse_csv, build_annotated_csv
from src.utils.file_utils import save_download, get_download
from src.utils.response_utils import error_response

api_bp = Blueprint("api", __name__)

@api_bp.get("/")
def home():
    return render_template("index.html")

@api_bp.get("/api/health")
def health():
    status = model_status()
    payload = {
        "status": "ok" if status["model_loaded"] else "error",
        "service": "SMS Shield API",
        "model_loaded": status["model_loaded"],
        "model_name": status["model_name"],
        "version": "1.0.0",
    }
    if not status["model_loaded"]:
        payload["error"] = {"code": "MODEL_NOT_LOADED", "message": status["error"]}
        return jsonify(payload), 503
    return jsonify(payload), 200

@api_bp.post("/api/predict")
def predict():
    if not request.is_json:
        return error_response("VALIDATION_ERROR", "Request body must be JSON.", 400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("VALIDATION_ERROR", "Request body must be a JSON object.", 400)
    valid, message = validate_text(data.get("text"))
    if not valid:
        code = "PAYLOAD_TOO_LARGE" if isinstance(data.get("text"), str) and len(data["text"]) > 1000 else "VALIDATION_ERROR"
        return error_response(code, message, 400)
    if not model_ready():
        return error_response("MODEL_NOT_LOADED", "Prediction model is not available yet.", 503)
    try:
        return jsonify({"status": "success", **predict_text(data["text"])}), 200
    except Exception:
        current_app.logger.exception("Prediction failed")
        return error_response("PREDICTION_ERROR", "Could not classify this message.", 500)

@api_bp.post("/api/bulk-predict")
def bulk_predict():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return error_response("VALIDATION_ERROR", "Please upload a CSV file using the 'file' field.", 400)
    if not uploaded.filename.lower().endswith(".csv"):
        return error_response("INVALID_FILE_TYPE", "Only .csv files are accepted.", 415)
    if not model_ready():
        return error_response("MODEL_NOT_LOADED", "Prediction model is not available yet.", 503)
    try:
        frame = parse_csv(uploaded)
    except UnicodeDecodeError:
        return error_response("INVALID_CSV", "CSV must be UTF-8 encoded.", 400)
    except Exception:
        return error_response("INVALID_CSV", "Could not read the uploaded CSV file.", 400)

    column = find_text_column(frame.columns)
    if column is None:
        return error_response("VALIDATION_ERROR", "CSV must contain a text column named message, text, sms, or original_text.", 400)
    frame = frame.dropna(subset=[column]).copy()
    frame[column] = frame[column].astype(str)
    frame = frame[frame[column].str.strip().ne("")]
    if frame.empty:
        return error_response("VALIDATION_ERROR", "CSV must contain at least one non-empty message.", 400)

    results = []
    try:
        for message in frame[column].tolist():
            valid, reason = validate_text(message)
            if not valid:
                return error_response("VALIDATION_ERROR", f"Invalid message in CSV: {reason}", 400)
            results.append(predict_text(message))
    except Exception:
        current_app.logger.exception("Bulk prediction failed")
        return error_response("PREDICTION_ERROR", "Could not process the uploaded CSV.", 500)

    spam_count = sum(row["label"] == "SPAM" for row in results)
    ham_count = len(results) - spam_count
    file_id = uuid.uuid4().hex
    csv_bytes = build_annotated_csv(results)
    save_download(file_id, csv_bytes, f"annotated_{uploaded.filename}")
    preview = [{
        "original_text": r["original_text"],
        "cleaned_text": r["cleaned_text"],
        "predicted_label": r["label"],
        "confidence": r["confidence"],
    } for r in results[:10]]
    return jsonify({
        "status": "success",
        "filename": uploaded.filename,
        "total_processed": len(results),
        "ham_count": ham_count,
        "spam_count": spam_count,
        "spam_percentage": round(spam_count / len(results) * 100, 2),
        "preview": preview,
        "download_url": url_for("api.download_file", file_id=file_id, _external=False),
    }), 200

@api_bp.get("/api/download/<file_id>")
def download_file(file_id):
    item = get_download(file_id)
    if item is None:
        return error_response("FILE_NOT_FOUND", "This download is invalid or has expired.", 404)
    content, filename = item
    return send_file(io.BytesIO(content), mimetype="text/csv", as_attachment=True, download_name=filename)

@api_bp.get("/api/analytics")
def analytics():
    # M1 owns src/analytics. Do not fabricate dataset/evaluation metrics.
    try:
        from src.analytics import get_dataset_statistics, get_prediction_summary
    except (ImportError, AttributeError):
        return error_response("ANALYTICS_NOT_AVAILABLE", "M1 analytics functions are not available yet.", 503)
    try:
        return jsonify({
            "status": "success",
            "corpus": get_dataset_statistics(),
            "evaluation": get_prediction_summary(),
        }), 200
    except Exception:
        current_app.logger.exception("Analytics endpoint failed")
        return error_response("ANALYTICS_ERROR", "Could not load analytics.", 500)

@api_bp.app_errorhandler(RequestEntityTooLarge)
def too_large(_error):
    return error_response("PAYLOAD_TOO_LARGE", "Uploaded file exceeds the 5 MB limit.", 413)
