"""
Flask Application Factory Pattern

This module creates and configures the Flask application instance.
All extensions are initialized here but defined in extensions.py to avoid circular imports.
"""
import os
import sys
import uuid
from datetime import datetime

from flask import Flask, jsonify, request
from werkzeug.exceptions import NotFound, MethodNotAllowed, BadRequest

from app.config import settings
from app.extensions import db, jwt, migrate, cors, limiter, logger
from app.api.routes import api_v1


def create_app(config_name: str = None) -> Flask:
    """
    Application factory pattern - creates and configures Flask app.
    
    Args:
        config_name: Configuration environment (development, production, testing)
    
    Returns:
        Configured Flask application instance
    """
    app = Flask(__name__)
    
    # Configure app
    _configure_app(app, config_name)
    
    # Initialize extensions
    _init_extensions(app)
    
    # Register blueprints
    _register_blueprints(app)
    
    # Register error handlers
    _register_error_handlers(app)
    
    # Register middleware
    _register_middleware(app)
    
    # Create database tables (development only)
    if settings.is_development:
        with app.app_context():
            db.create_all()
    
    logger.info(
        "app.created",
        environment=settings.flask_env,
        debug=settings.debug
    )
    
    return app


def _configure_app(app: Flask, config_name: str = None) -> None:
    """Configure Flask application settings."""
    
    # Core settings
    app.config["SECRET_KEY"] = settings.secret_key
    app.config["DEBUG"] = settings.debug
    
    # Database
    app.config["SQLALCHEMY_DATABASE_URI"] = settings.sqlalchemy_database_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_size": settings.database_pool_size,
        "max_overflow": settings.database_max_overflow,
        "pool_pre_ping": True,  # Verify connections before using
    }
    
    # JWT
    app.config["JWT_SECRET_KEY"] = settings.jwt_secret
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = settings.jwt_access_token_expires
    app.config["JWT_REFRESH_TOKEN_EXPIRES"] = settings.jwt_refresh_token_expires
    app.config["JWT_TOKEN_LOCATION"] = settings.jwt_token_location
    app.config["JWT_COOKIE_SECURE"] = settings.jwt_cookie_secure
    app.config["JWT_COOKIE_SAMESITE"] = settings.jwt_cookie_samesite
    app.config["JWT_COOKIE_CSRF_PROTECT"] = False  # Disable for SPA, enable in production with proper CSRF
    
    # Rate Limiting
    app.config["RATELIMIT_ENABLED"] = settings.rate_limit_enabled
    app.config["RATELIMIT_STORAGE_URI"] = settings.rate_limit_storage_url
    app.config["RATELIMIT_STRATEGY"] = "fixed-window"
    app.config["RATELIMIT_DEFAULT"] = settings.rate_limit_default
    
    # CORS
    app.config["CORS_ORIGINS"] = settings.cors_origins
    app.config["CORS_SUPPORTS_CREDENTIALS"] = settings.cors_supports_credentials


def _init_extensions(app: Flask) -> None:
    """Initialize Flask extensions."""
    # Database
    db.init_app(app)
    
    # Migrations
    migrate.init_app(app, db)
    
    # JWT
    jwt.init_app(app)
    
    # CORS
    cors.init_app(app, origins=settings.cors_origins, supports_credentials=True)
    
    # Rate Limiting
    limiter.init_app(app)
    
    # Configure JWT callbacks
    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({
            "error": "Token has expired",
            "code": "TOKEN_EXPIRED"
        }), 401
    
    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        return jsonify({
            "error": "Invalid token",
            "code": "INVALID_TOKEN"
        }), 401
    
    @jwt.unauthorized_loader
    def missing_token_callback(error):
        return jsonify({
            "error": "Authorization required",
            "code": "AUTH_REQUIRED"
        }), 401
    
    @jwt.revoked_token_loader
    def revoked_token_callback(jwt_header, jwt_payload):
        return jsonify({
            "error": "Token has been revoked",
            "code": "TOKEN_REVOKED"
        }), 401


def _register_blueprints(app: Flask) -> None:
    """Register Flask blueprints."""
    app.register_blueprint(api_v1, url_prefix="/api/v1")
    
    # Root endpoint
    @app.route("/", methods=["GET"])
    def index():
        return jsonify({
            "name": "NutriBot Pro API",
            "version": "1.0.0",
            "environment": settings.flask_env,
            "documentation": "/api/v1/docs" if settings.is_development else None,
            "health": "/api/v1/health"
        }), 200


def _register_error_handlers(app: Flask) -> None:
    """Register global error handlers."""
    
    @app.errorhandler(404)
    def not_found_error(error):
        logger.warning("error.404", path=request.path, method=request.method)
        return jsonify({
            "error": "Resource not found",
            "code": "NOT_FOUND",
            "path": request.path
        }), 404
    
    @app.errorhandler(405)
    def method_not_allowed_error(error):
        logger.warning("error.405", path=request.path, method=request.method)
        return jsonify({
            "error": "Method not allowed",
            "code": "METHOD_NOT_ALLOWED",
            "allowed_methods": error.valid_methods if hasattr(error, 'valid_methods') else None
        }), 405
    
    @app.errorhandler(400)
    def bad_request_error(error):
        logger.warning("error.400", path=request.path, error=str(error))
        return jsonify({
            "error": "Bad request",
            "code": "BAD_REQUEST"
        }), 400
    
    @app.errorhandler(429)
    def rate_limit_error(error):
        logger.warning("error.429", path=request.path, user_ip=request.remote_addr)
        return jsonify({
            "error": "Rate limit exceeded",
            "code": "RATE_LIMIT_EXCEEDED",
            "retry_after": error.description if hasattr(error, 'description') else None
        }), 429
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error("error.500", path=request.path, error=str(error))
        db.session.rollback()  # Rollback any failed transactions
        return jsonify({
            "error": "Internal server error",
            "code": "INTERNAL_ERROR"
        }), 500
    
    @app.errorhandler(Exception)
    def unhandled_exception(error):
        logger.exception("error.unhandled", path=request.path, error=str(error))
        db.session.rollback()
        return jsonify({
            "error": "An unexpected error occurred",
            "code": "UNEXPECTED_ERROR"
        }), 500


def _register_middleware(app: Flask) -> None:
    """Register request/response middleware."""
    
    @app.before_request
    def before_request():
        """Add request ID and start time for tracing."""
        request.request_id = str(uuid.uuid4())[:8]
        request.start_time = datetime.utcnow()
    
    @app.after_request
    def after_request(response):
        """Log request completion with timing."""
        if hasattr(request, 'start_time'):
            duration = (datetime.utcnow() - request.start_time).total_seconds() * 1000
            
            logger.info(
                "request.completed",
                request_id=getattr(request, 'request_id', 'unknown'),
                method=request.method,
                path=request.path,
                status=response.status_code,
                duration_ms=round(duration, 2),
                user_agent=request.user_agent.string if request.user_agent else None
            )
        
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        
        return response
