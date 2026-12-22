JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


def test_create_and_get_job(client):
    created = client.post("/jobs", json=JOB)

    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "queued"
    assert body["printer_id"] is None
    assert body["assigned_at"] is None
    assert client.get(f"/jobs/{body['id']}").json() == body


def test_bad_data_returns_422(client):
    assert client.post("/jobs", json=JOB | {"estimated_minutes": 0}).status_code == 422


def test_missing_job_returns_404(client):
    assert client.get("/jobs/1").status_code == 404
    assert client.post("/jobs/1/cancel").status_code == 404


def test_cancel_works_only_once(client):
    client.post("/jobs", json=JOB)

    first = client.post("/jobs/1/cancel")

    assert first.status_code == 200
    assert first.json()["status"] == "cancelled"
    assert client.post("/jobs/1/cancel").status_code == 409


def test_filter_by_status(client):
    client.post("/jobs", json=JOB)
    client.post("/jobs", json=JOB)
    client.post("/jobs/1/cancel")

    queued = client.get("/jobs", params={"status": "queued"}).json()

    assert [job["id"] for job in queued] == [2]
