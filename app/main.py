"""Public pages."""
from flask import Blueprint, render_template, request

from .events import service

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", type=int)
    events = service.list_events(q=q or None, category_id=category)
    return render_template("index.html", events=events, q=q, category=category,
                           categories=service.lookups()["categories"])
