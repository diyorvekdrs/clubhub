"""User model for Flask-Login, backed by plain SQL."""
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .db import execute, query_one

ROLES = ("admin", "organiser", "attendee")


class User(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.name = row["name"]
        self.email = row["email"]
        self.role = row["role"]
        self.password_hash = row.get("password_hash")

    def has_role(self, *roles):
        return self.role in roles

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        # Never include password_hash in anything sent to the client
        return {"id": self.id, "name": self.name, "email": self.email, "role": self.role}

    # ---- queries -------------------------------------------------------

    @staticmethod
    def get(user_id):
        row = query_one(
            "SELECT id, name, email, role, password_hash FROM users WHERE id = %s",
            (user_id,),
        )
        return User(row) if row else None

    @staticmethod
    def get_by_email(email):
        row = query_one(
            "SELECT id, name, email, role, password_hash FROM users WHERE email = %s",
            (email.strip().lower(),),
        )
        return User(row) if row else None

    @staticmethod
    def create(name, email, password, role="attendee"):
        if role not in ROLES:
            raise ValueError(f"Unknown role {role!r}")
        row = execute(
            """INSERT INTO users (name, email, password_hash, role)
               VALUES (%s, %s, %s, %s)
               RETURNING id, name, email, role, password_hash""",
            (name.strip(), email.strip().lower(), generate_password_hash(password), role),
        )
        return User(row)
