"""Error handlers.

API routes (/api/...) get JSON errors so fetch() calls can read them.
Page routes get an HTML error page. Neither ever shows a stack trace or
database details to the user; those go to the server log only.
"""
from flask import jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

MESSAGES = {
    400: "The request was not valid.",
    401: "You need to log in first.",
    403: "You do not have permission to do that.",
    404: "That page or resource does not exist.",
    405: "That method is not allowed here.",
    409: "That conflicts with the current state of the resource.",
    413: "The request was too large.",
    429: "Too many requests. Please wait and try again.",
    500: "Something went wrong on our side.",
}


def wants_json():
    return request.path.startswith("/api/")


def error_response(status, message=None):
    message = message or MESSAGES.get(status, "Error")
    if wants_json():
        return jsonify(error={"status": status, "message": message}), status
    return render_template("errors/error.html", status=status, message=message), status


def register_error_handlers(app):

    @app.errorhandler(CSRFError)
    def handle_csrf(e):
        return error_response(400, "Your form expired or was not valid. Please try again.")

    @app.errorhandler(HTTPException)
    def handle_http(e):
        # e.description is set when a route calls abort(code, "custom message")
        # (Flask-Limiter's 429 description is just "5 per 1 minute", so it gets the friendly message.)
        custom = e.description if e.code != 429 and e.description and e.description != type(e).description else None
        return error_response(e.code, custom)

    @app.errorhandler(Exception)
    def handle_unexpected(e):
        app.logger.exception("Unhandled error")
        return error_response(500)
