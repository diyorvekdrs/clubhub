"""Event pages (server-rendered). The JSON equivalents live in app/api."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..auth.decorators import role_required
from . import service
from .forms import EventForm

bp = Blueprint("events", __name__, url_prefix="/events")


@bp.get("/<int:event_id>")
def detail(event_id):
    e = service.get_event(event_id, current_user)
    return render_template(
        "events/detail.html",
        e=e,
        reg=service.user_registration(current_user, event_id),
        can_manage=service.can_manage(current_user, e),
    )


@bp.route("/new", methods=["GET", "POST"])
@role_required("organiser", "admin")
def create():
    form = EventForm(club_ids=service.managed_club_ids(current_user))
    if form.validate_on_submit():
        event_id = service.create_event(form, current_user)
        flash("Event created.", "success")
        return redirect(url_for("events.detail", event_id=event_id))
    status = 400 if request.method == "POST" else 200
    return render_template("events/form.html", form=form, e=None), status


@bp.route("/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
def edit(event_id):
    e = service.get_event(event_id, current_user)
    service.require_manage(current_user, e)
    form = EventForm(
        data=None if request.method == "POST" else {
            **e, "starts_at": e["starts_at"].astimezone(service.app_tz()).replace(tzinfo=None),
            "ends_at": e["ends_at"].astimezone(service.app_tz()).replace(tzinfo=None),
            "venue_id": e["venue_id"] or 0,
        },
        club_ids=service.managed_club_ids(current_user),
        seats_taken=e["seats_taken"],
        editing=True,
    )
    if form.validate_on_submit():
        service.update_event(event_id, form)
        flash("Event updated.", "success")
        return redirect(url_for("events.detail", event_id=event_id))
    status = 400 if request.method == "POST" else 200
    return render_template("events/form.html", form=form, e=e), status


@bp.post("/<int:event_id>/delete")
@login_required
def delete(event_id):
    e = service.get_event(event_id, current_user)
    service.require_manage(current_user, e)
    service.delete_event(event_id)
    flash(f"Deleted “{e['title']}”.", "info")
    return redirect(url_for("events.manage"))


@bp.get("/manage")
@role_required("organiser", "admin")
def manage():
    events = service.list_events(
        club_ids=service.managed_club_ids(current_user), upcoming_only=False, published_only=False
    )
    return render_template("events/manage.html", events=events)


@bp.get("/mine")
@login_required
def mine():
    return render_template("events/mine.html", regs=service.my_registrations(current_user))


@bp.route("/<int:event_id>/checkin", methods=["GET", "POST"])
@login_required
def checkin(event_id):
    """Door check-in: the organiser types (or pastes) the code from a student's QR ticket."""
    e = service.get_event(event_id, current_user)
    service.require_manage(current_user, e)
    result = None
    if request.method == "POST":
        result = service.check_in(event_id, request.form.get("code", ""))
    return render_template("events/checkin.html", e=e, result=result,
                           counts=service.check_in_counts(event_id))
