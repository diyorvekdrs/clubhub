"""Functional, validation and security tests for the foundation.

Run:  pytest -v
"""
import psycopg
import pytest

from app.db import query_one, transaction

from .conftest import login


# ---------- functional ------------------------------------------------------

def test_health_reports_database_ok(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok", "database": True}


def test_home_lists_only_upcoming_published_events(client):
    html = client.get("/").get_data(as_text=True)
    assert "Intro to Flask Workshop" in html
    assert "Python Study Group" not in html      # draft
    assert "Five-a-side Friday" not in html      # cancelled
    assert "Welcome Week Meetup" not in html     # in the past


def test_register_logs_in_and_hashes_password(client):
    res = client.post("/auth/register", data={
        "name": "New Student", "email": "New@Example.com",
        "password": "secret123", "confirm": "secret123",
    })
    assert res.status_code == 302
    row = query_one("SELECT email, role, password_hash FROM users WHERE email = %s", ("new@example.com",))
    assert row["role"] == "attendee"                 # cannot self-assign a higher role
    assert row["password_hash"] != "secret123"
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))
    assert client.get("/api/me").get_json()["user"]["email"] == "new@example.com"


def test_login_and_logout(client):
    assert login(client, "aziz@example.com").status_code == 302
    assert client.get("/api/me").status_code == 200
    assert client.post("/auth/logout").status_code == 302
    assert client.get("/api/me").status_code == 401


# ---------- validation ------------------------------------------------------

@pytest.mark.parametrize("data, message", [
    ({"name": "", "email": "a@b.com", "password": "abc12345", "confirm": "abc12345"}, "This field is required"),
    ({"name": "Ann", "email": "not-an-email", "password": "abc12345", "confirm": "abc12345"}, "Invalid email"),
    ({"name": "Ann", "email": "a@b.com", "password": "short1", "confirm": "short1"}, "8 to 128"),
    ({"name": "Ann", "email": "a@b.com", "password": "nonumbers", "confirm": "nonumbers"}, "at least one number"),
    ({"name": "Ann", "email": "a@b.com", "password": "abc12345", "confirm": "different1"}, "must match"),
])
def test_register_rejects_bad_input(client, data, message):
    res = client.post("/auth/register", data=data)
    assert res.status_code == 400
    assert message in res.get_data(as_text=True)


def test_register_rejects_duplicate_email(client):
    res = client.post("/auth/register", data={
        "name": "Copy", "email": "aziz@example.com", "password": "abc12345", "confirm": "abc12345",
    })
    assert res.status_code == 400
    assert "already exists" in res.get_data(as_text=True)


def test_oversized_request_rejected(client):
    res = client.post("/auth/login", data={"email": "a@b.com", "password": "x" * (2 * 1024 * 1024)})
    assert res.status_code == 413


# ---------- security --------------------------------------------------------

def test_login_error_does_not_reveal_which_field_was_wrong(client):
    wrong_password = login(client, "aziz@example.com", "WrongPass1")
    unknown_email = login(client, "nobody@example.com", "WrongPass1")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert "Incorrect email or password" in wrong_password.get_data(as_text=True)
    assert "Incorrect email or password" in unknown_email.get_data(as_text=True)


def test_sql_injection_in_login_is_harmless(client):
    res = login(client, "x@x.com' OR '1'='1", "' OR '1'='1")
    assert res.status_code in (400, 401)
    assert client.get("/api/me").status_code == 401
    assert query_one("SELECT count(*) AS n FROM users")["n"] == 12   # table untouched


def test_api_requires_login_with_json_401(client):
    res = client.get("/api/me")
    assert res.status_code == 401
    assert res.get_json()["error"]["status"] == 401


def test_pages_redirect_to_login(client):
    # logout is POST + login_required
    res = client.post("/auth/logout")
    assert res.status_code == 302 and "/auth/login" in res.headers["Location"]


def test_open_redirect_blocked(client):
    res = client.post("/auth/login?next=https://evil.example.com",
                      data={"email": "aziz@example.com", "password": "Password123"})
    assert res.headers["Location"] == "/"


def test_unknown_api_route_returns_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.get_json()["error"]["message"]


def test_security_headers_present(client):
    res = client.get("/")
    assert "default-src 'self'" in res.headers["Content-Security-Policy"]
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["X-Request-ID"]


def test_api_responses_not_cached(client):
    assert client.get("/api/health").headers["Cache-Control"] == "no-store"


def test_csrf_blocks_forms_without_token(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        res = client.post("/auth/login", data={"email": "aziz@example.com", "password": "Password123"})
        assert res.status_code == 400
        assert client.get("/api/me").status_code == 401
    finally:
        app.config["WTF_CSRF_ENABLED"] = False


def test_login_rate_limited(client):
    responses = [login(client, "aziz@example.com", "WrongPass1") for _ in range(6)]
    assert [r.status_code for r in responses] == [401] * 5 + [429]
    assert "Too many requests" in responses[5].get_data(as_text=True)


def test_login_rate_limited_per_account_across_ips(client):
    """An attacker rotating IPs still gets only 20 guesses per account per hour."""
    def guess(i, email="aziz@example.com"):
        return client.post("/auth/login", data={"email": email, "password": "WrongPass1"},
                           environ_base={"REMOTE_ADDR": f"10.0.0.{i}"}).status_code
    assert [guess(i) for i in range(20)] == [401] * 20
    assert guess(20) == 429
    assert guess(21, "AZIZ@example.com ") == 429           # same account, different spelling
    assert guess(22, "kamola@example.com") == 401          # other accounts unaffected


# ---------- database constraints -------------------------------------------

def _event_id(title):
    return query_one("SELECT id FROM events WHERE title = %s", (title,))["id"]


def test_db_rejects_double_registration():
    with pytest.raises(psycopg.errors.UniqueViolation):
        with transaction() as conn:
            aziz = conn.execute("SELECT id FROM users WHERE email='aziz@example.com'").fetchone()["id"]
            conn.execute("INSERT INTO registrations (user_id, event_id) VALUES (%s, %s)",
                         (aziz, _event_id("Intro to Flask Workshop")))


@pytest.mark.parametrize("column, value", [("capacity", 0), ("ends_at", "2000-01-01")])
def test_db_rejects_invalid_event(column, value):
    with pytest.raises(psycopg.errors.CheckViolation):
        with transaction() as conn:
            conn.execute(f"UPDATE events SET {column} = %s WHERE id = %s",
                         (value, _event_id("Hackathon 2026")))


def test_db_rejects_invalid_role():
    with pytest.raises(psycopg.errors.CheckViolation):
        with transaction() as conn:
            conn.execute("UPDATE users SET role = 'superuser' WHERE email = 'aziz@example.com'")


def test_deleting_event_cascades_to_registrations():
    eid = _event_id("Hackathon 2026")
    with transaction() as conn:
        conn.execute("DELETE FROM events WHERE id = %s", (eid,))
    assert query_one("SELECT count(*) AS n FROM registrations WHERE event_id = %s", (eid,))["n"] == 0


def test_production_redirects_to_https_except_health(app, monkeypatch):
    import config
    from app import create_app
    from app.db import init_pool
    monkeypatch.setattr(config.ProductionConfig, "DATABASE_URL", app.config["DATABASE_URL"])
    try:
        c = create_app("production").test_client()
        assert c.get("/").status_code == 302                      # plain HTTP -> HTTPS
        assert c.get("/api/health").status_code == 200            # Render's health check over HTTP
        assert c.get("/", headers={"X-Forwarded-Proto": "https"}).status_code == 200
    finally:
        init_pool(app)                                            # give later tests their pool back


@pytest.mark.skipif(not hasattr(__import__("os"), "fork"), reason="fork() is Unix-only (Render runs Linux)")
def test_db_works_in_forked_worker(app):
    """Gunicorn forks workers; a pool opened before the fork must not be reused."""
    import os
    import select
    from app.db import get_pool, init_pool, query_one
    init_pool(app)
    get_pool()                                              # parent opens a pool, still connecting...
    r, w = os.pipe()
    child = os.fork()
    if child == 0:                                          # in the forked worker
        try:
            os.write(w, b"ok" if query_one("SELECT 1 AS ok")["ok"] == 1 else b"bad")
        finally:
            os._exit(0)
    os.close(w)
    ready, _, _ = select.select([r], [], [], 15)
    result = os.read(r, 10) if ready else b"timeout"
    if result == b"timeout":
        os.kill(child, 9)
    os.waitpid(child, 0)
    assert result == b"ok"
