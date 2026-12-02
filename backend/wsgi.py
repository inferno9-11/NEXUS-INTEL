"""Production WSGI entrypoint for Gunicorn."""

from backend.app import create_app

application = create_app()
