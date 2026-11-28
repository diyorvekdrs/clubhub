"""Entry point.

Production (Render):  gunicorn wsgi:app
Local development:    flask --app wsgi run --debug   (with FLASK_CONFIG=development in .env)
"""
from app import create_app

app = create_app()
