"""Flask HTTP routes for the SMS Shield web interface and JSON APIs."""

from __future__ import annotations

import io
import re
import uuid

import pandas as pd
from flask import Blueprint, current_app, jsonify, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from src.api.model_service import (
    model_info,
    model_ready,
    model_status,
    predict_text,
    predict_texts_batch,
)
from src.api.validators import (
    MAX_TEXT_LENGTH,
    extract_single_message,
    find_text_column,
    validate_text,
)
from src.utils.csv_utils import build_annotated_csv, parse_csv
from src.utils.file_utils import get_download, save_download
from src.utils.response_utils import error_response

api_bp = Blueprint("api", __name__)

_FILE_ID_RE = re.compile(r"^[a-f0-9]{32}$")


@api_bp.get("/")
def home():
    return render_template("index.html")


@api_bp.get("/favicon.ico")
def favicon():
    return ("", 204)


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

    raw_message = extract_single_message(data)
    valid, error_message = validate_text(raw_message)
    if not valid:
        code = (
            "PAYLOAD_TOO_LARGE"
            if isinstance(raw_message, str) and len(raw_message) > MAX_TEXT_LENGTH
            else "VALIDATION_ERROR"
        )
        return error_response(code, error_message or "Invalid message input.", 400)

    if not model_ready():
        return error_response("MODEL_NOT_LOADED", "Prediction model is not available yet.", 503)

    try:
        result = predict_text(raw_message)
        try:
            from src.analytics import record_predictions

            record_predictions([result["prediction"]])
        except Exception:
            current_app.logger.debug("Runtime prediction analytics skipped.", exc_info=True)
        return jsonify({"status": "success", **result}), 200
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

    if frame.empty:
        return error_response("VALIDATION_ERROR", "Uploaded CSV file contains no data rows.", 400)

    requested_column = request.form.get("message_column")
    column = find_text_column(frame.columns, requested_column=requested_column)
    if column is None:
        if requested_column and requested_column.strip():
            return error_response(
                "VALIDATION_ERROR",
                f"Column '{requested_column.strip()}' was not found in the uploaded CSV.",
                400,
            )
        return error_response(
            "VALIDATION_ERROR",
            "CSV must contain a text column named message, text, sms, or original_text.",
            400,
        )

    # Preserve every row index instead of silently dropping empty/invalid rows.
    raw_rows: list[object] = []
    for val in frame[column].tolist():
        if pd.isna(val):
            raw_rows.append("")
        elif isinstance(val, str):
            raw_rows.append(val[:MAX_TEXT_LENGTH] if len(val) > MAX_TEXT_LENGTH else val)
        else:
            raw_rows.append(str(val))

    try:
        batch_results = predict_texts_batch(raw_rows)
    except Exception:
        current_app.logger.exception("Bulk prediction failed")
        return error_response("PREDICTION_ERROR", "Could not process the uploaded CSV.", 500)

    # Mark rows that exceeded MAX_TEXT_LENGTH as truncated in status note if desired,
    # while ensuring every row has consistent frontend + export fields.
    formatted_results = []
    for idx, res in enumerate(batch_results):
        orig_val = frame[column].iloc[idx]
        was_truncated = isinstance(orig_val, str) and len(orig_val) > MAX_TEXT_LENGTH
        item = {
            "row_index": idx + 1,
            "message": res["original_text"],
            "original_text": res["original_text"],
            "cleaned_text": res["cleaned_text"],
            "prediction": res["prediction"],
            "label": res["label"],
            "confidence": res["confidence"],
            "probabilities": res["probabilities"],
            "model": res["model"],
        }
        if res.get("error"):
            item["error"] = res["error"]
        elif was_truncated:
            item["error"] = f"Truncated to {MAX_TEXT_LENGTH} characters for inference."
        formatted_results.append(item)

    spam_count = sum(1 for row in formatted_results if row["prediction"] == "spam")
    ham_count = sum(1 for row in formatted_results if row["prediction"] == "ham")
    invalid_count = len(formatted_results) - spam_count - ham_count
    valid_count = spam_count + ham_count

    try:
        from src.analytics import record_predictions

        record_predictions([r["prediction"] for r in formatted_results if r["prediction"] in ("spam", "ham")])
    except Exception:
        current_app.logger.debug("Runtime prediction analytics skipped.", exc_info=True)

    file_id = uuid.uuid4().hex
    csv_bytes = build_annotated_csv(formatted_results)
    save_download(file_id, csv_bytes, f"annotated_{uploaded.filename}")

    preview = [
        {
            "original_text": r["original_text"],
            "cleaned_text": r["cleaned_text"],
            "predicted_label": r["label"],
            "prediction": r["prediction"],
            "confidence": r["confidence"],
        }
        for r in formatted_results[:10]
    ]

    return jsonify(
        {
            "status": "success",
            "filename": uploaded.filename,
            "message_column": str(column),
            "total_rows": len(formatted_results),
            "total_processed": valid_count,
            "invalid_rows": invalid_count,
            "ham_count": ham_count,
            "spam_count": spam_count,
            "spam_percentage": round((spam_count / valid_count) * 100, 2) if valid_count else 0.0,
            "results": formatted_results,
            "preview": preview,
            "download_url": url_for("api.download_file", file_id=file_id, _external=False),
        }
    ), 200


@api_bp.get("/api/download/<file_id>")
def download_file(file_id: str):
    if not _FILE_ID_RE.match(file_id):
        return error_response("INVALID_FILE_ID", "Invalid download token format.", 400)
    item = get_download(file_id)
    if item is None:
        return error_response("FILE_NOT_FOUND", "This download is invalid or has expired.", 404)
    content, filename = item
    return send_file(io.BytesIO(content), mimetype="text/csv", as_attachment=True, download_name=filename)


@api_bp.get("/api/analytics")
def analytics():
    try:
        from src.analytics import get_dataset_statistics, get_prediction_summary
    except (ImportError, AttributeError):
        return error_response("ANALYTICS_NOT_AVAILABLE", "Analytics module is not available yet.", 503)
    try:
        dataset_stats = get_dataset_statistics()
        prediction_stats = get_prediction_summary()
        evaluation_stats = model_info().get("metrics") if model_ready() else None
        return jsonify(
            {
                "status": "success",
                "source": dataset_stats["source"],
                "class_distribution": dataset_stats["class_distribution"],
                "frequent_terms": dataset_stats["frequent_terms"],
                "message_lengths": dataset_stats["message_lengths"],
                "corpus": dataset_stats,
                "prediction_stats": prediction_stats,
                "evaluation": evaluation_stats,
            }
        ), 200
    except FileNotFoundError:
        return error_response("DATASET_NOT_FOUND", "Training dataset is not present in data/raw/.", 503)
    except Exception:
        current_app.logger.exception("Analytics endpoint failed")
        return error_response("ANALYTICS_ERROR", "Could not load analytics.", 500)


@api_bp.get("/api/model-info")
def get_model_info():
    if not model_ready():
        return error_response("MODEL_NOT_LOADED", "Model pipeline is not loaded yet.", 503)
    try:
        return jsonify({"status": "success", **model_info()}), 200
    except Exception:
        current_app.logger.exception("Model info endpoint failed")
        return error_response("MODEL_INFO_ERROR", "Could not retrieve model details.", 500)


@api_bp.app_errorhandler(RequestEntityTooLarge)
def too_large(_error):
    return error_response("PAYLOAD_TOO_LARGE", "Uploaded file exceeds the 5 MB limit.", 413)
