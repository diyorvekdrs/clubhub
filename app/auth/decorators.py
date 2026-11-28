"""Authorisation decorators: being logged in is not the same as being allowed."""
from functools import wraps

from flask import abort
from flask_login import current_user


def role_required(*roles):
    """Allow the route only for users whose role is in `roles`.

    Not logged in  -> 401
    Wrong role     -> 403
    """
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if not current_user.has_role(*roles):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
