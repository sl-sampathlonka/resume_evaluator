"""End-to-end smoke test for batch evaluation (requires configured LLM provider)."""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

FIXTURES = Path(__file__).parent / "fixtures"


def _provider_configured() -> str | None:
    s = get_settings()
    if s.google_api_key or (s.gemini_use_vertexai and s.google_cloud_project):
        return "gemini"
    if s.aws_region and s.bedrock_claude_model_id:
        return "bedrock_claude"
    return None


@pytest.mark.integration
def test_batch_evaluation_smoke():
    provider = _provider_configured()
    if not provider:
        pytest.skip("No LLM provider configured in .env")

    client = TestClient(app)
    cv1 = FIXTURES / "cv_python.txt"
    cv2 = FIXTURES / "cv_junior_ds.txt"
    assert cv1.exists() and cv2.exists()

    with cv1.open("rb") as f1, cv2.open("rb") as f2:
        r = client.post(
            "/api/evaluate/batch",
            data={
                "jd_keys": ["sr_python_developer", "jr_data_scientist"],
                "provider": provider,
                "custom_instructions": "Be concise.",
            },
            files=[
                ("files", ("cv_python.txt", f1, "text/plain")),
                ("files", ("cv_junior_ds.txt", f2, "text/plain")),
            ],
        )
    assert r.status_code == 200, r.text
    batch_id = r.json()["batch_id"]
    assert r.json()["total_items"] == 4

    deadline = time.time() + 300
    detail = None
    while time.time() < deadline:
        resp = client.get(f"/api/evaluations/{batch_id}")
        assert resp.status_code == 200
        detail = resp.json()
        if detail["status"] != "in_progress":
            break
        time.sleep(3)

    assert detail is not None
    assert detail["status"] in ("done", "failed")
    assert len(detail["items"]) == 4

    history = client.get("/api/evaluations")
    assert history.status_code == 200
    assert any(b["id"] == batch_id for b in history.json()["batches"])

    done_items = [i for i in detail["items"] if i["status"] == "done"]
    if done_items:
        assert done_items[0]["scores"]["overall_score"] >= 0
