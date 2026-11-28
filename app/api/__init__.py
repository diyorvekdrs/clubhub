"""JSON REST API. Event, registration and check-in endpoints are added here next."""
from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from ..db import query_one

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    """Liveness check used by Render and by you to confirm the deploy works."""
    try:
        row = query_one("SELECT 1 AS ok")
        db_ok = row["ok"] == 1
    except Exception:
        db_ok = False
    status = 200 if db_ok else 503
    return jsonify(status="ok" if db_ok else "degraded", database=db_ok), status


@bp.get("/me")
@login_required
def me():
    return jsonify(user=current_user.to_dict())
