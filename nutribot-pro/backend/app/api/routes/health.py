"""
Health check endpoints for monitoring and Docker health checks.
"""
from datetime import datetime

from flask import Blueprint, jsonify

from app.extensions import db, logger
from app.services.ai_client import ai_client
from app.config import settings

health_bp = Blueprint("health", __name__, url_prefix="/health")


@health_bp.route("", methods=["GET"])
def health_check():
    """Basic health check endpoint."""
    return jsonify({
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0"
    }), 200


@health_bp.route("/detailed", methods=["GET"])
def detailed_health_check():
    """Detailed health check with dependency status."""
    checks = {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "environment": settings.flask_env
    }
    
    # Database check
    try:
        db.session.execute("SELECT 1")
        checks["database"] = {
            "status": "healthy",
            "connected": True
        }
    except Exception as e:
        logger.error("health.database.failed", error=str(e))
        checks["database"] = {
            "status": "unhealthy",
            "connected": False,
            "error": str(e)
        }
        checks["status"] = "degraded"
    
    # AI Service check
    ai_health = ai_client.health_check()
    checks["ollama"] = ai_health
    
    if not ai_health["available"]:
        checks["status"] = "degraded"
    
    # Overall status
    status_code = 200 if checks["status"] == "ok" else 503
    
    return jsonify(checks), status_code


@health_bp.route("/ready", methods=["GET"])
def readiness_check():
    """Kubernetes-style readiness probe."""
    try:
        # Check database
        db.session.execute("SELECT 1")
        
        return jsonify({
            "ready": True,
            "timestamp": datetime.utcnow().isoformat()
        }), 200
    except Exception as e:
        logger.error("health.readiness.failed", error=str(e))
        return jsonify({
            "ready": False,
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }), 503


@health_bp.route("/live", methods=["GET"])
def liveness_check():
    """Kubernetes-style liveness probe."""
    return jsonify({
        "alive": True,
        "timestamp": datetime.utcnow().isoformat()
    }), 200
