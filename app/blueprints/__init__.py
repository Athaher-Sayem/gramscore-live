from app.blueprints.admin import admin_blueprints
from app.blueprints.api import api_bp, badminton_api_bp, cricket_api_bp, football_api_bp
from app.blueprints.authentication import auth_bp
from app.blueprints.public import public_bp
from app.blueprints.scorer import scorer_bp

__all__ = [
    "admin_blueprints",
    "api_bp",
    "auth_bp",
    "badminton_api_bp",
    "cricket_api_bp",
    "football_api_bp",
    "public_bp",
    "scorer_bp",
]
