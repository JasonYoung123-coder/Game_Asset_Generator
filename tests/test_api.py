from fastapi.testclient import TestClient

from aifde.api import app

client = TestClient(app)


def test_health_ok():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert "runtime_root" in payload


def test_freeze_requires_review():
    compiled = client.post(
        "/api/v1/datasets/icons_style_v1/annotate",
        json={
            "attributes": {
                "category": "chest",
                "subject": "heavy iron chest",
                "view": "three_quarter_top",
                "state": "closed",
                "background": "isolated",
                "has_text_or_ui": False,
            }
        },
    )
    assert compiled.status_code == 200
    blocked = client.post(
        "/api/v1/datasets/icons_style_v1/freeze",
        json={"dataset_version": "icons_style_v1", "reviewer": "qa", "critical_error_rate": 0.2, "sampled": True},
    )
    assert blocked.status_code == 400
    frozen = client.post(
        "/api/v1/datasets/icons_style_v1/freeze",
        json={"dataset_version": "icons_style_v1", "reviewer": "qa", "critical_error_rate": 0.01, "sampled": True},
    )
    assert frozen.status_code == 200
    assert frozen.json()["status"] == "train_ready"
