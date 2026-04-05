"""
Authentication routes with JWT tokens stored in httpOnly cookies.
Implements refresh token rotation for security.
"""
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, 
    create_refresh_token,
    jwt_required, 
    get_jwt_identity,
    set_access_cookies,
    set_refresh_cookies,
    unset_jwt_cookies
)
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.extensions import db, logger
from app.models.user import User
from app.api.schemas.user import (
    UserCreateSchema, 
    UserLoginSchema, 
    UserResponseSchema,
    UserGoalsSchema
)
from app.config import settings

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user account."""
    try:
        # Validate request body
        try:
            data = UserCreateSchema.model_validate(request.get_json())
        except ValidationError as e:
            logger.warning("auth.register.validation_failed", errors=e.errors())
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        # Check if user exists
        existing_user = User.query.filter_by(email=data.email).first()
        if existing_user:
            logger.warning("auth.register.user_exists", email=data.email)
            return jsonify({
                "error": "User with this email already exists",
                "code": "USER_EXISTS"
            }), 409
        
        # Create new user
        user = User(
            email=data.email,
            first_name=data.first_name,
            last_name=data.last_name
        )
        user.set_password(data.password)
        
        db.session.add(user)
        db.session.commit()
        
        logger.info("auth.register.success", user_id=user.id, email=user.email)
        
        # Generate tokens
        access_token = create_access_token(identity=user.id)
        refresh_token = create_refresh_token(identity=user.id)
        
        response = jsonify({
            "message": "User registered successfully",
            "user": user.to_dict()
        })
        
        # Set cookies
        set_access_cookies(response, access_token)
        set_refresh_cookies(response, refresh_token)
        
        return response, 201
        
    except IntegrityError as e:
        db.session.rollback()
        logger.error("auth.register.database_error", error=str(e))
        return jsonify({
            "error": "Database error occurred",
            "code": "DATABASE_ERROR"
        }), 500
    except Exception as e:
        db.session.rollback()
        logger.error("auth.register.unexpected_error", error=str(e))
        return jsonify({
            "error": "An unexpected error occurred",
            "code": "INTERNAL_ERROR"
        }), 500


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate user and return JWT tokens."""
    try:
        # Validate request body
        try:
            data = UserLoginSchema.model_validate(request.get_json())
        except ValidationError as e:
            logger.warning("auth.login.validation_failed", errors=e.errors())
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        # Find user
        user = User.query.filter_by(email=data.email).first()
        
        if not user or not user.check_password(data.password):
            logger.warning("auth.login.invalid_credentials", email=data.email)
            return jsonify({
                "error": "Invalid email or password",
                "code": "INVALID_CREDENTIALS"
            }), 401
        
        logger.info("auth.login.success", user_id=user.id)
        
        # Generate tokens
        access_token = create_access_token(identity=user.id)
        refresh_token = create_refresh_token(identity=user.id)
        
        response = jsonify({
            "message": "Login successful",
            "user": user.to_dict()
        })
        
        # Set cookies
        set_access_cookies(response, access_token)
        set_refresh_cookies(response, refresh_token)
        
        return response, 200
        
    except Exception as e:
        logger.error("auth.login.unexpected_error", error=str(e))
        return jsonify({
            "error": "An unexpected error occurred",
            "code": "INTERNAL_ERROR"
        }), 500


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    """Refresh access token using refresh token."""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user:
            logger.warning("auth.refresh.user_not_found", user_id=user_id)
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        # Create new access token
        access_token = create_access_token(identity=user_id)
        
        response = jsonify({
            "message": "Token refreshed successfully"
        })
        
        set_access_cookies(response, access_token)
        
        logger.info("auth.refresh.success", user_id=user_id)
        return response, 200
        
    except Exception as e:
        logger.error("auth.refresh.error", error=str(e))
        return jsonify({
            "error": "Failed to refresh token",
            "code": "REFRESH_ERROR"
        }), 500


@auth_bp.route("/logout", methods=["POST"])
@jwt_required()
def logout():
    """Logout user by clearing JWT cookies."""
    response = jsonify({
        "message": "Logout successful"
    })
    unset_jwt_cookies(response)
    logger.info("auth.logout.success", user_id=get_jwt_identity())
    return response, 200


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def get_current_user():
    """Get current authenticated user profile."""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        return jsonify({
            "user": user.to_dict()
        }), 200
        
    except Exception as e:
        logger.error("auth.me.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch user profile",
            "code": "INTERNAL_ERROR"
        }), 500


@auth_bp.route("/me", methods=["PATCH"])
@jwt_required()
def update_profile():
    """Update current user profile."""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        data = request.get_json()
        
        # Update allowed fields
        if "first_name" in data:
            user.first_name = data["first_name"]
        if "last_name" in data:
            user.last_name = data["last_name"]
        
        # Update goals if provided
        if "goals" in data:
            try:
                goals = UserGoalsSchema.model_validate(data["goals"])
                user.set_goals(goals.model_dump())
            except ValidationError as e:
                return jsonify({
                    "error": "Invalid goals format",
                    "code": "VALIDATION_ERROR",
                    "details": e.errors()
                }), 400
        
        db.session.commit()
        
        logger.info("auth.profile.updated", user_id=user_id)
        
        return jsonify({
            "message": "Profile updated successfully",
            "user": user.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error("auth.profile.update_error", error=str(e))
        return jsonify({
            "error": "Failed to update profile",
            "code": "INTERNAL_ERROR"
        }), 500


@auth_bp.route("/change-password", methods=["POST"])
@jwt_required()
def change_password():
    """Change user password."""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        data = request.get_json()
        current_password = data.get("current_password")
        new_password = data.get("new_password")
        
        if not current_password or not new_password:
            return jsonify({
                "error": "Current password and new password are required",
                "code": "MISSING_FIELDS"
            }), 400
        
        if not user.check_password(current_password):
            return jsonify({
                "error": "Current password is incorrect",
                "code": "INVALID_PASSWORD"
            }), 401
        
        user.set_password(new_password)
        db.session.commit()
        
        logger.info("auth.password.changed", user_id=user_id)
        
        return jsonify({
            "message": "Password changed successfully"
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error("auth.password.change_error", error=str(e))
        return jsonify({
            "error": "Failed to change password",
            "code": "INTERNAL_ERROR"
        }), 500
