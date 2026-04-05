"""API route blueprints."""
from flask import Blueprint

from app.api.routes.auth import auth_bp
from app.api.routes.nutrition import nutrition_bp
from app.api.routes.chat import chat_bp
from app.api.routes.health import health_bp

# API version prefix
api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")

# Register blueprints
api_v1.register_blueprint(auth_bp)
api_v1.register_blueprint(nutrition_bp)
api_v1.register_blueprint(chat_bp)
api_v1.register_blueprint(health_bp)

__all__ = ["api_v1"]
