def test_health_rabbitmq_returns_ok(client):
    assert client.get("/health/rabbitmq").json() == {"rabbitmq": "ok"}
