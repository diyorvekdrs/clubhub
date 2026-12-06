from urllib.parse import urlsplit

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import limiter
from ..models import User
from .forms import LoginForm, RegisterForm

bp = Blueprint("auth", __name__, url_prefix="/auth")

# Checked against when the email is unknown, so a wrong email takes as long as a
# wrong password and response times don't reveal who has an account.
DUMMY_HASH = generate_password_hash("not-a-real-password")


def login_email():
    return (request.form.get("email") or "").strip().lower()


def safe_next_url(target):
    """Only allow redirects to paths on this site (stops open-redirect attacks)."""
    if not target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    return target


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = RegisterForm()
    if form.validate_on_submit():
        if User.get_by_email(form.email.data):
            form.email.errors.append("An account with that email already exists.")
        else:
            try:
                # Everyone signs up as an attendee. Only an admin can make
                # someone an organiser, so users cannot give themselves power.
                user = User.create(form.name.data, form.email.data, form.password.data)
            except psycopg.errors.UniqueViolation:
                # Two sign-ups with the same email at the same moment
                form.email.errors.append("An account with that email already exists.")
            else:
                login_user(user)
                flash("Welcome to ClubHub! Your account is ready.", "success")
                return redirect(url_for("main.index"))

    status = 400 if request.method == "POST" else 200
    return render_template("auth/register.html", form=form), status


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])                         # per IP
@limiter.limit("20 per hour", methods=["POST"], key_func=login_email)  # per account, stops guessing from many IPs
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.get_by_email(form.email.data)
        password_ok = user.check_password(form.password.data) if user else check_password_hash(DUMMY_HASH, form.password.data)
        if user and password_ok:
            login_user(user, remember=form.remember.data)
            flash(f"Welcome back, {user.name}.", "success")
            return redirect(safe_next_url(request.args.get("next")) or url_for("main.index"))
        # Same message whether the email or the password was wrong, so an
        # attacker cannot use the login form to find out who has an account.
        flash("Incorrect email or password.", "danger")
        return render_template("auth/login.html", form=form), 401

    status = 400 if request.method == "POST" else 200
    return render_template("auth/login.html", form=form), status


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # POST (not GET) so another site cannot log users out with a link or <img>
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
