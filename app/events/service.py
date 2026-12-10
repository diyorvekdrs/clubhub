"""Event and registration logic, shared by the HTML pages and the JSON API.

Errors are raised with abort(status, message); the error handlers turn them
into JSON for /api/* and an HTML page everywhere else.
"""
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import abort, current_app

from ..db import execute, query_all, query_one, transaction

EVENT_COLUMNS = """
    e.id, e.club_id, e.category_id, e.venue_id, e.title, e.description,
    e.starts_at, e.ends_at, e.capacity, e.image_url, e.status,
    c.name AS club_name, cat.name AS category_name, v.name AS venue_name,
    COUNT(r.id) FILTER (WHERE r.status = 'registered') AS seats_taken
"""
EVENT_JOINS = """
    FROM events e
    JOIN clubs c        ON c.id = e.club_id
    JOIN categories cat ON cat.id = e.category_id
    LEFT JOIN venues v  ON v.id = e.venue_id
    LEFT JOIN registrations r ON r.event_id = e.id
"""
EVENT_GROUP = " GROUP BY e.id, c.name, cat.name, v.name "


def app_tz():
    return ZoneInfo(current_app.config["APP_TIMEZONE"])


def to_aware(naive):
    """Form inputs have no timezone; they mean local time at the university."""
    return naive.replace(tzinfo=app_tz()) if naive and naive.tzinfo is None else naive


def to_json(e):
    data = dict(e)
    data["seats_left"] = e["capacity"] - e["seats_taken"]
    for key in ("starts_at", "ends_at"):
        data[key] = e[key].isoformat()
    return data


# ---------- permissions ------------------------------------------------------

def managed_club_ids(user):
    """Clubs this user may manage. Admins manage every club."""
    if not user.is_authenticated:
        return []
    if user.role == "admin":
        return [r["id"] for r in query_all("SELECT id FROM clubs")]
    if user.role != "organiser":
        return []
    rows = query_all("SELECT club_id FROM club_organisers WHERE user_id = %s", (user.id,))
    return [r["club_id"] for r in rows]


def can_manage(user, event):
    return event["club_id"] in managed_club_ids(user)


def require_manage(user, event):
    if not user.is_authenticated:
        abort(401)
    if not can_manage(user, event):
        # Ownership check: organisers can only change their own clubs' events
        abort(403, "You can only manage events of clubs you organise.")


# ---------- reads ------------------------------------------------------------

def list_events(q=None, category_id=None, club_id=None, club_ids=None, upcoming_only=True,
                published_only=True):
    where, params = [], []
    if published_only:
        where.append("e.status = 'published'")
    if upcoming_only:
        where.append("e.starts_at > now()")
    if q:
        where.append("(e.title ILIKE %s OR e.description ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    if category_id:
        where.append("e.category_id = %s")
        params.append(category_id)
    if club_id:
        where.append("e.club_id = %s")
        params.append(club_id)
    if club_ids is not None:
        where.append("e.club_id = ANY(%s)")
        params.append(club_ids)
    sql = f"SELECT {EVENT_COLUMNS} {EVENT_JOINS}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += EVENT_GROUP + " ORDER BY e.starts_at"
    return query_all(sql, params)


def get_event(event_id, user):
    """Published events are public; drafts and cancelled ones only for managers."""
    e = query_one(f"SELECT {EVENT_COLUMNS} {EVENT_JOINS} WHERE e.id = %s {EVENT_GROUP}", (event_id,))
    if not e or (e["status"] != "published" and not can_manage(user, e)):
        abort(404)
    return e


def user_registration(user, event_id):
    if not user.is_authenticated:
        return None
    return query_one(
        "SELECT status, ticket_code, checked_in_at FROM registrations WHERE user_id = %s AND event_id = %s",
        (user.id, event_id),
    )


def my_registrations(user):
    return query_all(
        """SELECT r.status, r.ticket_code, r.checked_in_at, r.registered_at,
                  e.id AS event_id, e.title, e.starts_at, e.status AS event_status,
                  c.name AS club_name, v.name AS venue_name,
                  e.starts_at > now() AS upcoming
           FROM registrations r
           JOIN events e ON e.id = r.event_id
           JOIN clubs c ON c.id = e.club_id
           LEFT JOIN venues v ON v.id = e.venue_id
           WHERE r.user_id = %s AND r.status = 'registered'
           ORDER BY e.starts_at DESC""",
        (user.id,),
    )


def lookups():
    return {
        "clubs": query_all("SELECT id, name FROM clubs ORDER BY name"),
        "categories": query_all("SELECT id, name FROM categories ORDER BY name"),
        "venues": query_all("SELECT id, name, capacity FROM venues ORDER BY name"),
    }


# ---------- writes -----------------------------------------------------------

def _values(form):
    return (
        form.club_id.data, form.category_id.data, form.venue_id.data or None,
        form.title.data.strip(), (form.description.data or "").strip(),
        to_aware(form.starts_at.data), to_aware(form.ends_at.data),
        form.capacity.data, form.image_url.data or None, form.status.data,
    )


def create_event(form, user):
    row = execute(
        """INSERT INTO events (club_id, category_id, venue_id, title, description,
                               starts_at, ends_at, capacity, image_url, status, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        _values(form) + (user.id,),
    )
    return row["id"]


def update_event(event_id, form):
    execute(
        """UPDATE events SET club_id=%s, category_id=%s, venue_id=%s, title=%s, description=%s,
                             starts_at=%s, ends_at=%s, capacity=%s, image_url=%s, status=%s
           WHERE id = %s""",
        _values(form) + (event_id,),
    )


def delete_event(event_id):
    # Registrations are removed by ON DELETE CASCADE
    execute("DELETE FROM events WHERE id = %s", (event_id,))


def register(user, event_id):
    """Book a seat. Safe when two people try to take the last seat at once.

    SELECT ... FOR UPDATE locks the event row until the transaction ends, so
    concurrent registrations for the same event run one after another: the
    second one sees the first one's seat and gets "full".
    """
    with transaction() as conn:
        ev = conn.execute(
            """SELECT id, capacity, status, starts_at > now() AS upcoming
               FROM events WHERE id = %s FOR UPDATE""",
            (event_id,),
        ).fetchone()
        if not ev or ev["status"] == "draft":
            abort(404)
        if ev["status"] != "published" or not ev["upcoming"]:
            abort(409, "Registration for this event is closed.")

        existing = conn.execute(
            "SELECT id, status FROM registrations WHERE user_id = %s AND event_id = %s",
            (user.id, event_id),
        ).fetchone()
        if existing and existing["status"] == "registered":
            abort(409, "You are already registered for this event.")

        taken = conn.execute(
            "SELECT count(*) AS n FROM registrations WHERE event_id = %s AND status = 'registered'",
            (event_id,),
        ).fetchone()["n"]
        if taken >= ev["capacity"]:
            abort(409, "Sorry, this event is full.")

        if existing:  # re-registering after cancelling
            conn.execute(
                "UPDATE registrations SET status = 'registered', registered_at = now() WHERE id = %s",
                (existing["id"],),
            )
        else:
            conn.execute(
                "INSERT INTO registrations (user_id, event_id) VALUES (%s, %s)", (user.id, event_id)
            )
        return ev["capacity"] - taken - 1


def cancel(user, event_id):
    with transaction() as conn:
        row = conn.execute(
            """UPDATE registrations r SET status = 'cancelled'
               FROM events e
               WHERE r.event_id = e.id AND r.user_id = %s AND r.event_id = %s
                 AND r.status = 'registered' AND r.checked_in_at IS NULL AND e.starts_at > now()
               RETURNING r.id""",
            (user.id, event_id),
        ).fetchone()
        if not row:
            abort(404, "You have no active registration for this upcoming event.")
        left = conn.execute(
            """SELECT e.capacity - count(r.id) FILTER (WHERE r.status = 'registered') AS left
               FROM events e LEFT JOIN registrations r ON r.event_id = e.id
               WHERE e.id = %s GROUP BY e.id""",
            (event_id,),
        ).fetchone()["left"]
        return left


# ---------- check-in at the door ---------------------------------------------

def check_in(event_id, code):
    """Mark a ticket as used. Returns (ok, message) for the organiser to see.

    One UPDATE with "checked_in_at IS NULL" in the WHERE, so the same ticket
    cannot be checked in twice even if two people scan it at the same moment.
    """
    try:
        code = str(uuid.UUID(code.strip()))
    except ValueError:
        return False, "That is not a valid ticket code."

    row = execute(
        """UPDATE registrations r SET checked_in_at = now()
           FROM users u
           WHERE u.id = r.user_id AND r.event_id = %s AND r.ticket_code = %s
             AND r.status = 'registered' AND r.checked_in_at IS NULL
           RETURNING u.name""",
        (event_id, code),
    )
    if row:
        return True, f"Checked in: {row['name']}."

    # Nothing updated: find out why, to give a useful message
    t = query_one(
        """SELECT r.event_id, r.status, r.checked_in_at, u.name
           FROM registrations r JOIN users u ON u.id = r.user_id WHERE r.ticket_code = %s""",
        (code,),
    )
    if not t:
        return False, "Ticket not found."
    if t["event_id"] != event_id:
        return False, "This ticket is for a different event."
    if t["status"] != "registered":
        return False, f"{t['name']} cancelled their place."
    return False, f"Already checked in: {t['name']}."


def check_in_counts(event_id):
    return query_one(
        """SELECT count(*) FILTER (WHERE status = 'registered') AS registered,
                  count(checked_in_at) FILTER (WHERE status = 'registered') AS checked_in
           FROM registrations WHERE event_id = %s""",
        (event_id,),
    )
