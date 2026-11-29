from app import create_app

def test_health_without_model_is_503(monkeypatch):
    import src.api.routes as routes
    monkeypatch.setattr(routes, "model_status", lambda: {
        "model_loaded": False, "model_name": None, "error": "not installed"
    })
    client = create_app(load_model=False).test_client()
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "MODEL_NOT_LOADED"

def test_predict_rejects_missing_text():
    client = create_app(load_model=False).test_client()
    response = client.post("/api/predict", json={})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
