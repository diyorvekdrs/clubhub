"""Request middleware.

Flask has no "middleware" keyword like Express. The equivalents are:
  - before_request / after_request hooks (run around every request)
  - decorators such as @login_required and @role_required (run around one route)
  - error handlers (turn exceptions into responses)
All three are used in this app.
"""
import time
import uuid

from flask import g, request
from flask_login import current_user


def register_middleware(app):

    @app.before_request
    def start_timer_and_tag_request():
        # A short id ties together the log line and the response header,
        # which makes a request easy to trace in DevTools and in Render's logs.
        g.request_id = uuid.uuid4().hex[:12]
        g.start_time = time.perf_counter()

    @app.after_request
    def log_and_tag_response(response):
        duration_ms = (time.perf_counter() - g.get("start_time", time.perf_counter())) * 1000
        response.headers["X-Request-ID"] = g.get("request_id", "-")

        # API responses contain user data, so browsers and proxies must not cache them
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"

        user = current_user.get_id() if current_user and current_user.is_authenticated else "anon"
        app.logger.info(
            "%s %s %s %s %.1fms user=%s",
            g.get("request_id", "-"), request.method, request.path,
            response.status_code, duration_ms, user,
        )
        return response
