"""Test setup. Needs a separate, throwaway PostgreSQL database:

    TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/clubhub_test

Every test run recreates the schema and seed data, so never point this at
your real database.
"""
import os

import pytest

from app import create_app
from app import db as appdb
from db.seed import seed

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.exit("Set TEST_DATABASE_URL to a throwaway database before running tests.", returncode=1)


@pytest.fixture(scope="session")
def app():
    app = create_app("testing")
    return app


@pytest.fixture(autouse=True)
def fresh_db(app):
    from app.extensions import limiter
    with app.app_context():
        appdb.run_sql_file("db/schema.sql")
        seed()
        limiter.reset()          # each test starts with a clean rate-limit count
    yield


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email, password="Password123"):
    client.post("/auth/logout")          # switch user cleanly within one test
    return client.post("/auth/login", data={"email": email, "password": password})


@pytest.fixture
def as_attendee(client):
    login(client, "aziz@example.com")
    return client


@pytest.fixture
def as_admin(client):
    login(client, "admin@example.com")
    return client
