"""Public pages."""
from flask import Blueprint, render_template

from .db import query_all

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    # JOIN across four tables; seats_taken is counted, not stored (see docs/design-notes.md)
    events = query_all(
        """
        SELECT e.id, e.title, e.starts_at, e.capacity, e.image_url,
               c.name  AS club_name,
               cat.name AS category_name,
               v.name  AS venue_name,
               COUNT(r.id) FILTER (WHERE r.status = 'registered') AS seats_taken
        FROM events e
        JOIN clubs c        ON c.id = e.club_id
        JOIN categories cat ON cat.id = e.category_id
        LEFT JOIN venues v  ON v.id = e.venue_id
        LEFT JOIN registrations r ON r.event_id = e.id
        WHERE e.status = 'published' AND e.starts_at > now()
        GROUP BY e.id, c.name, cat.name, v.name
        ORDER BY e.starts_at
        LIMIT 12
        """
    )
    return render_template("index.html", events=events)
