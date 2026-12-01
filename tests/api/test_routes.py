"""Integration tests for the SMS Shield Flask API endpoints."""

import io

from app import create_app


def test_home_renders_html():
    client = create_app(load_model=False).test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert b"SMS Shield" in response.data
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert client.get("/favicon.ico").status_code == 204


def test_download_cache_eviction():
    from src.utils import file_utils

    file_utils._DOWNLOADS.clear()
    for i in range(file_utils._MAX_ENTRIES + 5):
        file_utils.save_download(f"id_{i:02d}", b"col\nval\n", f"f{i}.csv")
    assert len(file_utils._DOWNLOADS) == file_utils._MAX_ENTRIES
    assert file_utils.get_download("id_00") is None
    assert file_utils.get_download(f"id_{file_utils._MAX_ENTRIES + 4:02d}") is not None


def test_health_without_model_is_503(monkeypatch):
    import src.api.routes as routes

    monkeypatch.setattr(
        routes,
        "model_status",
        lambda: {"model_loaded": False, "model_name": None, "error": "not installed"},
    )
    client = create_app(load_model=False).test_client()
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "MODEL_NOT_LOADED"


def test_health_with_loaded_model_is_200():
    client = create_app(load_model=True).test_client()
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["model_loaded"] is True


def test_predict_rejects_missing_text():
    client = create_app(load_model=False).test_client()
    response = client.post("/api/predict", json={})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


def test_predict_accepts_message_and_legacy_text():
    client = create_app(load_model=True).test_client()

    res_msg = client.post(
        "/api/predict",
        json={"message": "Hey, are we still meeting at the library at 4 pm?"},
    )
    assert res_msg.status_code == 200
    data_msg = res_msg.get_json()
    assert data_msg["prediction"] in {"ham", "spam"}
    assert data_msg["label"] == data_msg["prediction"].upper()
    assert "cleaned_text" in data_msg
    assert "model" in data_msg

    res_txt = client.post(
        "/api/predict",
        json={"text": "WIN £1000 cash now! Call 08712345678!"},
    )
    assert res_txt.status_code == 200
    assert res_txt.get_json()["prediction"] == "spam"


def test_bulk_predict_and_safe_csv_download():
    client = create_app(load_model=True).test_client()
    csv_payload = (
        "custom_sms\n"
        "\"Hey see you at 5pm\"\n"
        "\"=CMD('calc') free cash prize win £1000 call 08712345678\"\n"
        "\"\"\n"
    ).encode("utf-8")

    response = client.post(
        "/api/bulk-predict",
        data={
            "file": (io.BytesIO(csv_payload), "sample.csv"),
            "message_column": "custom_sms",
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["total_rows"] == 3
    assert data["total_processed"] == 2
    assert data["invalid_rows"] == 1
    assert len(data["results"]) == 3
    assert data["download_url"].startswith("/api/download/")

    dl_response = client.get(data["download_url"])
    assert dl_response.status_code == 200
    downloaded_text = dl_response.data.decode("utf-8-sig")
    # Formula injection prefix neutralized with leading single quote
    assert "'=CMD('calc')" in downloaded_text


def test_bulk_predict_rejects_non_csv():
    client = create_app(load_model=True).test_client()
    response = client.post(
        "/api/bulk-predict",
        data={"file": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 415


def test_analytics_and_model_info_endpoints():
    client = create_app(load_model=True).test_client()

    analytics_res = client.get("/api/analytics")
    assert analytics_res.status_code == 200
    analytics_data = analytics_res.get_json()
    assert analytics_data["class_distribution"]["labels"] == ["Ham", "Spam"]
    assert sum(analytics_data["class_distribution"]["values"]) == 5574
    assert len(analytics_data["frequent_terms"]) > 0
    assert "prediction_stats" in analytics_data
    assert "corpus" in analytics_data

    model_res = client.get("/api/model-info")
    assert model_res.status_code == 200
    model_data = model_res.get_json()
    assert model_data["model"]
    assert "accuracy" in model_data["metrics"]
    assert "f1_score" in model_data["metrics"]
