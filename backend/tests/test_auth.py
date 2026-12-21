from fastapi.testclient import TestClient

CREDS = {"email": "bob@example.com", "name": "Bob", "password": "test-password-123"}


def test_register_login_logout(make_client):
    client = make_client()
    registered = client.post("/auth/register", json=CREDS)
    assert registered.status_code == 201
    assert "httponly" in registered.headers["set-cookie"].lower()
    assert "password" not in registered.text
    assert client.get("/auth/me").json()["email"] == CREDS["email"]

    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401

    login = {"email": "BOB@example.com", "password": CREDS["password"]}
    assert client.post("/auth/login", json=login).status_code == 200


def test_duplicate_email_and_bad_password(make_client):
    client = make_client()
    client.post("/auth/register", json=CREDS)
    assert client.post("/auth/register", json=CREDS).status_code == 409
    wrong = {"email": CREDS["email"], "password": "nope-nope"}
    assert client.post("/auth/login", json=wrong).status_code == 401
    unknown = {"email": "nobody@example.com", "password": "nope-nope"}
    assert client.post("/auth/login", json=unknown).status_code == 401


def test_login_is_throttled(make_client):
    client = make_client()
    wrong = {"email": CREDS["email"], "password": "nope-nope"}
    for _ in range(10):
        assert client.post("/auth/login", json=wrong).status_code == 401
    assert client.post("/auth/login", json=wrong).status_code == 429


def test_forged_cookie_is_rejected(make_client):
    client = make_client()
    client.cookies.set("examprep_session", "not.a.token")
    assert client.get("/documents").status_code == 401


def test_state_changes_need_csrf_header(app):
    assert TestClient(app).post("/auth/register", json=CREDS).status_code == 403
