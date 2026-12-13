"""Flask entrypoint. `flask run` loads this module."""

from app import create_app

app = create_app()
