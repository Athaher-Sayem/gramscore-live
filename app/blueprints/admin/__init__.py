from app.blueprints.admin.locations import locations_bp
from app.blueprints.admin.pairs import pairs_bp
from app.blueprints.admin.players import players_bp
from app.blueprints.admin.routes import admin_bp
from app.blueprints.admin.sports import sports_bp
from app.blueprints.admin.teams import teams_bp
from app.blueprints.admin.venues import venues_bp

admin_blueprints = [
    admin_bp,
    locations_bp,
    venues_bp,
    sports_bp,
    teams_bp,
    players_bp,
    pairs_bp,
]

__all__ = [
    "admin_bp",
    "admin_blueprints",
    "locations_bp",
    "pairs_bp",
    "players_bp",
    "sports_bp",
    "teams_bp",
    "venues_bp",
]
