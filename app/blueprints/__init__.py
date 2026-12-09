from app.blueprints.admin import admin_blueprints
from app.blueprints.api import api_bp
from app.blueprints.authentication import auth_bp
from app.blueprints.public import public_bp

__all__ = ["admin_blueprints", "api_bp", "auth_bp", "public_bp"]
