"""
AI Chat routes with natural language processing.
Integrates with Ollama for intent classification and structured data extraction.
"""
import uuid
from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from pydantic import ValidationError

from app.extensions import db, logger
from app.models.chat_history import ChatHistory
from app.models.nutrition_log import FoodLog, WaterLog, ExerciseLog
from app.models.user import User
from app.api.schemas.chat import ChatMessageSchema, ChatResponseSchema
from app.services.ai_client import ai_client

chat_bp = Blueprint("chat", __name__, url_prefix="/chat")


def get_recent_context(user_id: int, session_id: str, limit: int = 5) -> list:
    """Get recent chat messages for context."""
    messages = ChatHistory.query.filter_by(
        user_id=user_id,
        session_id=session_id
    ).order_by(ChatHistory.created_at.desc()).limit(limit).all()
    
    return [
        {"role": msg.role, "content": msg.content}
        for msg in reversed(messages)
    ]


@chat_bp.route("/message", methods=["POST"])
@jwt_required()
def send_message():
    """Send a message to the AI and get a response."""
    try:
        user_id = get_jwt_identity()
        
        # Validate request
        try:
            data = ChatMessageSchema.model_validate(request.get_json())
        except ValidationError as e:
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        # Get or create session
        session_id = data.session_id or str(uuid.uuid4())
        
        # Get context from recent messages
        context = get_recent_context(user_id, session_id) if data.context is None else data.context
        
        # Save user message
        user_message = ChatHistory(
            user_id=user_id,
            role="user",
            content=data.message,
            session_id=session_id
        )
        db.session.add(user_message)
        db.session.commit()
        
        # Parse intent with AI
        intent = ai_client.parse_intent(data.message, context)
        
        # Process the intent
        action_taken = None
        action_success = None
        
        if intent.intent == "log_food" and intent.data.food_name:
            try:
                food_log = FoodLog(
                    user_id=user_id,
                    name=intent.data.food_name,
                    calories=intent.data.calories or 200,  # Default estimate
                    protein_g=intent.data.protein_g or 0,
                    carbs_g=intent.data.carbs_g or 0,
                    fat_g=intent.data.fat_g or 0,
                    meal_type=intent.data.meal_type or "snack"
                )
                db.session.add(food_log)
                db.session.commit()
                action_taken = "log_food"
                action_success = True
                logger.info("chat.action.food_logged", user_id=user_id, food=intent.data.food_name)
            except Exception as e:
                logger.error("chat.action.food_failed", error=str(e))
                action_taken = "log_food"
                action_success = False
        
        elif intent.intent == "log_water" and intent.data.amount_ml:
            try:
                water_log = WaterLog(
                    user_id=user_id,
                    amount_ml=intent.data.amount_ml
                )
                db.session.add(water_log)
                db.session.commit()
                action_taken = "log_water"
                action_success = True
                logger.info("chat.action.water_logged", user_id=user_id, amount=intent.data.amount_ml)
            except Exception as e:
                logger.error("chat.action.water_failed", error=str(e))
                action_taken = "log_water"
                action_success = False
        
        elif intent.intent == "log_exercise":
            try:
                exercise_log = ExerciseLog(
                    user_id=user_id,
                    name=data.message[:50],  # Use message as exercise name
                    calories=intent.data.calories or 200,
                    duration_minutes=intent.data.duration_minutes,
                    exercise_type=intent.data.exercise_type or "cardio"
                )
                db.session.add(exercise_log)
                db.session.commit()
                action_taken = "log_exercise"
                action_success = True
                logger.info("chat.action.exercise_logged", user_id=user_id)
            except Exception as e:
                logger.error("chat.action.exercise_failed", error=str(e))
                action_taken = "log_exercise"
                action_success = False
        
        elif intent.intent == "query_stats":
            action_taken = "query_stats"
            action_success = True
        
        # Save AI response
        ai_message = ChatHistory(
            user_id=user_id,
            role="assistant",
            content=intent.reply,
            intent=intent.intent,
            structured_data=intent.data.model_dump_json() if intent.data else None,
            session_id=session_id
        )
        db.session.add(ai_message)
        db.session.commit()
        
        return jsonify({
            "message": {
                "id": ai_message.id,
                "role": "assistant",
                "content": intent.reply,
                "intent": intent.intent,
                "structured_data": ai_message.structured_data,
                "session_id": session_id,
                "created_at": ai_message.created_at.isoformat(),
            },
            "ai_reply": intent.reply,
            "action_taken": action_taken,
            "action_success": action_success,
            "intent": intent.intent,
            "confidence": intent.confidence,
            "requires_confirmation": intent.requires_confirmation
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error("chat.message.error", error=str(e))
        return jsonify({
            "error": "Failed to process message",
            "code": "INTERNAL_ERROR"
        }), 500


@chat_bp.route("/history", methods=["GET"])
@jwt_required()
def get_chat_history():
    """Get chat history for the current user."""
    try:
        user_id = get_jwt_identity()
        
        session_id = request.args.get("session_id")
        limit = min(int(request.args.get("limit", 50)), 200)
        offset = int(request.args.get("offset", 0))
        
        query = ChatHistory.query.filter_by(user_id=user_id)
        
        if session_id:
            query = query.filter_by(session_id=session_id)
        
        total = query.count()
        
        messages = query.order_by(
            ChatHistory.created_at.desc()
        ).offset(offset).limit(limit).all()
        
        return jsonify({
            "messages": [msg.to_dict() for msg in reversed(messages)],
            "session_id": session_id,
            "total": total,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "has_more": total > offset + limit
            }
        }), 200
        
    except Exception as e:
        logger.error("chat.history.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch chat history",
            "code": "INTERNAL_ERROR"
        }), 500


@chat_bp.route("/sessions", methods=["GET"])
@jwt_required()
def get_chat_sessions():
    """Get list of chat sessions for the current user."""
    try:
        user_id = get_jwt_identity()
        
        # Get unique session IDs with last message time
        from sqlalchemy import func, distinct
        
        sessions = db.session.query(
            ChatHistory.session_id,
            func.max(ChatHistory.created_at).label("last_message_at"),
            func.count(ChatHistory.id).label("message_count")
        ).filter(
            ChatHistory.user_id == user_id,
            ChatHistory.session_id.isnot(None)
        ).group_by(
            ChatHistory.session_id
        ).order_by(
            func.max(ChatHistory.created_at).desc()
        ).all()
        
        return jsonify({
            "sessions": [
                {
                    "session_id": s.session_id,
                    "last_message_at": s.last_message_at.isoformat() if s.last_message_at else None,
                    "message_count": s.message_count
                }
                for s in sessions
            ]
        }), 200
        
    except Exception as e:
        logger.error("chat.sessions.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch chat sessions",
            "code": "INTERNAL_ERROR"
        }), 500


@chat_bp.route("/sessions/<session_id>", methods=["DELETE"])
@jwt_required()
def delete_session(session_id: str):
    """Delete a chat session and all its messages."""
    try:
        user_id = get_jwt_identity()
        
        # Delete all messages in the session
        ChatHistory.query.filter_by(
            user_id=user_id,
            session_id=session_id
        ).delete()
        
        db.session.commit()
        
        logger.info("chat.session.deleted", user_id=user_id, session_id=session_id)
        
        return jsonify({
            "message": "Session deleted successfully"
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error("chat.session.delete_error", error=str(e))
        return jsonify({
            "error": "Failed to delete session",
            "code": "INTERNAL_ERROR"
        }), 500
