"""
Nutrition log routes for food, water, and exercise tracking.
Includes daily and weekly statistics endpoints.
"""
from datetime import date, timedelta

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from pydantic import ValidationError

from app.extensions import db, logger
from app.models.nutrition_log import FoodLog, WaterLog, ExerciseLog, NutritionLog
from app.api.schemas.nutrition import (
    FoodLogCreateSchema,
    WaterLogCreateSchema,
    ExerciseLogCreateSchema,
    NutritionLogResponseSchema,
    DailyStatsSchema,
    WeeklyStatsSchema,
    LogQueryParams,
    MacroStatsSchema,
    WeeklyDaySchema
)

nutrition_bp = Blueprint("nutrition", __name__, url_prefix="/nutrition")


@nutrition_bp.route("/logs", methods=["GET"])
@jwt_required()
def get_logs():
    """Get nutrition logs with filtering and pagination."""
    try:
        user_id = get_jwt_identity()
        
        # Parse query parameters
        try:
            params = LogQueryParams(
                start_date=request.args.get("start_date"),
                end_date=request.args.get("end_date"),
                log_type=request.args.get("type"),
                limit=int(request.args.get("limit", 50)),
                offset=int(request.args.get("offset", 0))
            )
        except (ValueError, TypeError) as e:
            return jsonify({
                "error": "Invalid query parameters",
                "code": "VALIDATION_ERROR"
            }), 400
        
        # Build query
        query = NutritionLog.query.filter_by(user_id=user_id)
        
        if params.start_date:
            query = query.filter(NutritionLog.log_date >= params.start_date)
        if params.end_date:
            query = query.filter(NutritionLog.log_date <= params.end_date)
        if params.log_type:
            query = query.filter(NutritionLog.type == params.log_type)
        
        # Order by date descending, then by creation time
        query = query.order_by(NutritionLog.log_date.desc(), NutritionLog.created_at.desc())
        
        # Get total count for pagination
        total = query.count()
        
        # Apply pagination
        logs = query.offset(params.offset).limit(params.limit).all()
        
        return jsonify({
            "logs": [log.to_dict() for log in logs],
            "pagination": {
                "total": total,
                "limit": params.limit,
                "offset": params.offset,
                "has_more": total > params.offset + params.limit
            }
        }), 200
        
    except Exception as e:
        logger.error("nutrition.logs.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch logs",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/food", methods=["POST"])
@jwt_required()
def log_food():
    """Log a food entry."""
    try:
        user_id = get_jwt_identity()
        
        try:
            data = FoodLogCreateSchema.model_validate(request.get_json())
        except ValidationError as e:
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        food_log = FoodLog(
            user_id=user_id,
            name=data.name,
            calories=data.calories,
            protein_g=data.protein_g or 0,
            carbs_g=data.carbs_g or 0,
            fat_g=data.fat_g or 0,
            serving_size=data.serving_size,
            serving_unit=data.serving_unit,
            meal_type=data.meal_type,
            log_date=data.log_date
        )
        
        db.session.add(food_log)
        db.session.commit()
        
        logger.info("nutrition.food.logged", user_id=user_id, food=data.name)
        
        return jsonify({
            "message": "Food logged successfully",
            "log": food_log.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error("nutrition.food.error", error=str(e))
        return jsonify({
            "error": "Failed to log food",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/water", methods=["POST"])
@jwt_required()
def log_water():
    """Log water intake."""
    try:
        user_id = get_jwt_identity()
        
        try:
            data = WaterLogCreateSchema.model_validate(request.get_json())
        except ValidationError as e:
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        water_log = WaterLog(
            user_id=user_id,
            amount_ml=data.amount_ml,
            log_date=data.log_date
        )
        
        db.session.add(water_log)
        db.session.commit()
        
        logger.info("nutrition.water.logged", user_id=user_id, amount_ml=data.amount_ml)
        
        return jsonify({
            "message": "Water intake logged successfully",
            "log": water_log.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error("nutrition.water.error", error=str(e))
        return jsonify({
            "error": "Failed to log water",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/exercise", methods=["POST"])
@jwt_required()
def log_exercise():
    """Log an exercise entry."""
    try:
        user_id = get_jwt_identity()
        
        try:
            data = ExerciseLogCreateSchema.model_validate(request.get_json())
        except ValidationError as e:
            return jsonify({
                "error": "Validation failed",
                "code": "VALIDATION_ERROR",
                "details": e.errors()
            }), 400
        
        exercise_log = ExerciseLog(
            user_id=user_id,
            name=data.name,
            calories=data.calories,
            duration_minutes=data.duration_minutes,
            exercise_type=data.exercise_type,
            intensity=data.intensity,
            log_date=data.log_date
        )
        
        db.session.add(exercise_log)
        db.session.commit()
        
        logger.info("nutrition.exercise.logged", user_id=user_id, exercise=data.name)
        
        return jsonify({
            "message": "Exercise logged successfully",
            "log": exercise_log.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error("nutrition.exercise.error", error=str(e))
        return jsonify({
            "error": "Failed to log exercise",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/logs/<int:log_id>", methods=["DELETE"])
@jwt_required()
def delete_log(log_id: int):
    """Delete a nutrition log entry."""
    try:
        user_id = get_jwt_identity()
        
        log = NutritionLog.query.filter_by(id=log_id, user_id=user_id).first()
        
        if not log:
            return jsonify({
                "error": "Log not found",
                "code": "NOT_FOUND"
            }), 404
        
        db.session.delete(log)
        db.session.commit()
        
        logger.info("nutrition.log.deleted", user_id=user_id, log_id=log_id)
        
        return jsonify({
            "message": "Log deleted successfully"
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error("nutrition.delete.error", error=str(e))
        return jsonify({
            "error": "Failed to delete log",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/stats/today", methods=["GET"])
@jwt_required()
def get_today_stats():
    """Get today's nutrition statistics."""
    try:
        user_id = get_jwt_identity()
        from app.models.user import User
        
        user = User.query.get(user_id)
        if not user:
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        today = date.today()
        goals = user.get_goals()
        
        # Get today's logs
        food_logs = FoodLog.query.filter_by(user_id=user_id, log_date=today).all()
        water_logs = WaterLog.query.filter_by(user_id=user_id, log_date=today).all()
        exercise_logs = ExerciseLog.query.filter_by(user_id=user_id, log_date=today).all()
        
        # Calculate totals
        calories_consumed = sum(log.calories or 0 for log in food_logs)
        calories_burned = abs(sum(log.calories or 0 for log in exercise_logs))
        
        protein_g = sum(log.protein_g or 0 for log in food_logs)
        carbs_g = sum(log.carbs_g or 0 for log in food_logs)
        fat_g = sum(log.fat_g or 0 for log in food_logs)
        
        water_ml = sum(log.amount_ml for log in water_logs)
        
        calories_goal = goals.get("calories", 2000)
        protein_goal = goals.get("protein", 150)
        carbs_goal = goals.get("carbs", 250)
        fat_goal = goals.get("fat", 65)
        water_goal = goals.get("water_ml", 2500)
        
        # Calculate percentages
        total_macros = protein_g + carbs_g + fat_g
        
        stats = {
            "date": today.isoformat(),
            "calories_consumed": round(calories_consumed, 1),
            "calories_burned": round(calories_burned, 1),
            "calories_goal": calories_goal,
            "calories_remaining": round(calories_goal - calories_consumed + calories_burned, 1),
            "water_ml": water_ml,
            "water_goal_ml": water_goal,
            "water_percentage": round((water_ml / water_goal) * 100, 1) if water_goal > 0 else 0,
            "macros": {
                "protein_g": round(protein_g, 1),
                "carbs_g": round(carbs_g, 1),
                "fat_g": round(fat_g, 1),
                "protein_goal": protein_goal,
                "carbs_goal": carbs_goal,
                "fat_goal": fat_goal,
                "protein_percentage": round((protein_g / protein_goal) * 100, 1) if protein_goal > 0 else 0,
                "carbs_percentage": round((carbs_g / carbs_goal) * 100, 1) if carbs_goal > 0 else 0,
                "fat_percentage": round((fat_g / fat_goal) * 100, 1) if fat_goal > 0 else 0,
            },
            "food_entries": len(food_logs),
            "exercise_entries": len(exercise_logs)
        }
        
        return jsonify(stats), 200
        
    except Exception as e:
        logger.error("nutrition.stats.today.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch today's stats",
            "code": "INTERNAL_ERROR"
        }), 500


@nutrition_bp.route("/stats/weekly", methods=["GET"])
@jwt_required()
def get_weekly_stats():
    """Get weekly nutrition statistics."""
    try:
        user_id = get_jwt_identity()
        from app.models.user import User
        
        user = User.query.get(user_id)
        if not user:
            return jsonify({
                "error": "User not found",
                "code": "USER_NOT_FOUND"
            }), 404
        
        # Get date range (last 7 days including today)
        end_date = date.today()
        start_date = end_date - timedelta(days=6)
        
        goals = user.get_goals()
        calories_goal = goals.get("calories", 2000)
        
        # Get all logs for the week
        logs = NutritionLog.query.filter(
            NutritionLog.user_id == user_id,
            NutritionLog.log_date >= start_date,
            NutritionLog.log_date <= end_date
        ).all()
        
        # Group by day
        days_data = {}
        for i in range(7):
            day = start_date + timedelta(days=i)
            days_data[day] = {
                "calories_consumed": 0,
                "calories_burned": 0,
                "water_ml": 0
            }
        
        for log in logs:
            day = log.log_date
            if day in days_data:
                if log.type == "food":
                    days_data[day]["calories_consumed"] += log.calories or 0
                elif log.type == "exercise":
                    days_data[day]["calories_burned"] += abs(log.calories or 0)
                elif log.type == "water":
                    days_data[day]["water_ml"] += log.amount_ml or 0
        
        # Build response
        days = []
        goal_met_days = 0
        total_calories_consumed = 0
        total_calories_burned = 0
        total_water = 0
        
        for day in sorted(days_data.keys()):
            day_data = days_data[day]
            is_goal_met = day_data["calories_consumed"] <= calories_goal + 200  # Allow 200 cal buffer
            if is_goal_met and day_data["calories_consumed"] > 0:
                goal_met_days += 1
            
            total_calories_consumed += day_data["calories_consumed"]
            total_calories_burned += day_data["calories_burned"]
            total_water += day_data["water_ml"]
            
            days.append({
                "date": day.isoformat(),
                "calories_consumed": round(day_data["calories_consumed"], 1),
                "calories_burned": round(day_data["calories_burned"], 1),
                "water_ml": day_data["water_ml"],
                "is_goal_met": is_goal_met
            })
        
        days_count = len(days)
        
        return jsonify({
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "days": days,
            "avg_calories_consumed": round(total_calories_consumed / days_count, 1),
            "avg_calories_burned": round(total_calories_burned / days_count, 1),
            "total_water_ml": total_water,
            "goal_met_days": goal_met_days,
            "goal_percentage": round((goal_met_days / days_count) * 100, 1)
        }), 200
        
    except Exception as e:
        logger.error("nutrition.stats.weekly.error", error=str(e))
        return jsonify({
            "error": "Failed to fetch weekly stats",
            "code": "INTERNAL_ERROR"
        }), 500
