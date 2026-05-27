from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_jds():
    r = client.get("/api/jds")
    assert r.status_code == 200
    jds = r.json()["jds"]
    keys = {j["key"] for j in jds}
    assert "ai_architect" in keys
    assert all("updated_at" in j for j in jds)
    assert all("is_system" in j for j in jds)
    assert all("evaluation_rubric" in j for j in jds)


def test_create_update_delete_jd():
    created = client.post(
        "/api/jds",
        json={
            "name": "For DevOps Engineer",
            "text": "# DevOps\n\nKubernetes required.",
            "evaluation_rubric": "Weight CI/CD and SRE experience.",
        },
    )
    assert created.status_code == 201
    body = created.json()
    key = body["key"]
    assert body["name"] == "For DevOps Engineer"
    assert body["is_system"] is False
    assert "Kubernetes" in body["text"]

    updated = client.put(
        f"/api/jds/{key}",
        json={"evaluation_rubric": "Must know Terraform."},
    )
    assert updated.status_code == 200
    assert updated.json()["evaluation_rubric"] == "Must know Terraform."

    deleted = client.delete(f"/api/jds/{key}")
    assert deleted.status_code == 204
    assert client.get(f"/api/jds").json()["jds"]
    assert key not in {j["key"] for j in client.get("/api/jds").json()["jds"]}


def test_cannot_delete_system_jd():
    r = client.delete("/api/jds/ai_architect")
    assert r.status_code == 403


def test_update_jd():
    r = client.put(
        "/api/jds/sr_python_developer",
        json={"text": "# Updated Python JD\n\nTest requirements."},
    )
    assert r.status_code == 200
    body = r.json()
    assert "Updated Python JD" in body["text"]
    assert body["updated_at"] is not None
    assert body["is_system"] is True


def test_providers():
    r = client.get("/api/providers")
    assert r.status_code == 200
    providers = r.json()["providers"]
    assert len(providers) == 3
    by_id = {p["id"]: p for p in providers}
    assert by_id["gemini"]["enabled"] is True
    assert by_id["bedrock_claude"]["enabled"] is False
    assert by_id["vllm"]["enabled"] is False


def test_vllm_status():
    r = client.get("/api/vllm/status")
    assert r.status_code == 200
    body = r.json()
    assert "state" in body
    assert "container_name" in body
    assert "api_reachable" in body
