"""JSON REST API.

Auth is the same session cookie as the pages. State-changing requests need
the CSRF token in an X-CSRFToken header (static/js/app.js adds it).
"""
from flask import Blueprint, abort, current_app, jsonify, request
from flask_login import current_user, login_required
from werkzeug.datastructures import MultiDict

from ..auth.decorators import role_required
from ..db import query_one
from ..extensions import talisman
from ..events import service
from ..events.forms import EventForm

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/health")
@talisman(force_https=False)  # Render's health checker calls over plain HTTP inside its network
def health():
    """Liveness check used by Render and by you to confirm the deploy works."""
    try:
        row = query_one("SELECT 1 AS ok")
        db_ok = row["ok"] == 1
    except Exception as e:
        current_app.logger.warning("Health check: database unavailable: %s: %s", type(e).__name__, e)
        db_ok = False
    status = 200 if db_ok else 503
    return jsonify(status="ok" if db_ok else "degraded", database=db_ok), status


@bp.get("/me")
@login_required
def me():
    return jsonify(user=current_user.to_dict())


# ---------- events -----------------------------------------------------------

def _json_form(**kwargs):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400, "Send a JSON object with Content-Type: application/json.")
    # Drop nulls so optional fields behave like empty form fields
    formdata = MultiDict({k: v for k, v in body.items() if v is not None})
    form = EventForm(formdata=formdata, **kwargs)
    if not form.validate():
        return form, (jsonify(error={"status": 400, "message": "Validation failed.",
                                     "fields": form.errors}), 400)
    return form, None


@bp.get("/events")
def list_events():
    events = service.list_events(
        q=request.args.get("q", "").strip()[:100] or None,
        category_id=request.args.get("category", type=int),
        club_id=request.args.get("club", type=int),
    )
    return jsonify(events=[service.to_json(e) for e in events])


@bp.get("/events/<int:event_id>")
def get_event(event_id):
    return jsonify(event=service.to_json(service.get_event(event_id, current_user)))


@bp.post("/events")
@role_required("organiser", "admin")
def create_event():
    form, error = _json_form(club_ids=service.managed_club_ids(current_user))
    if error:
        return error
    event_id = service.create_event(form, current_user)
    event = service.to_json(service.get_event(event_id, current_user))
    return jsonify(event=event), 201, {"Location": f"/api/events/{event_id}"}


@bp.put("/events/<int:event_id>")
@login_required
def update_event(event_id):
    e = service.get_event(event_id, current_user)
    service.require_manage(current_user, e)
    form, error = _json_form(club_ids=service.managed_club_ids(current_user),
                             seats_taken=e["seats_taken"], editing=True)
    if error:
        return error
    service.update_event(event_id, form)
    return jsonify(event=service.to_json(service.get_event(event_id, current_user)))


@bp.delete("/events/<int:event_id>")
@login_required
def delete_event(event_id):
    e = service.get_event(event_id, current_user)
    service.require_manage(current_user, e)
    service.delete_event(event_id)
    return "", 204


# ---------- registrations ----------------------------------------------------

@bp.post("/events/<int:event_id>/registration")
@login_required
def register(event_id):
    seats_left = service.register(current_user, event_id)
    return jsonify(registered=True, seats_left=seats_left), 201


@bp.delete("/events/<int:event_id>/registration")
@login_required
def cancel(event_id):
    seats_left = service.cancel(current_user, event_id)
    return jsonify(registered=False, seats_left=seats_left)


@bp.get("/me/registrations")
@login_required
def my_registrations():
    rows = service.my_registrations(current_user)
    return jsonify(registrations=[
        {**r, "ticket_code": str(r["ticket_code"]), "starts_at": r["starts_at"].isoformat(),
         "registered_at": r["registered_at"].isoformat(),
         "checked_in_at": r["checked_in_at"].isoformat() if r["checked_in_at"] else None}
        for r in rows
    ])
