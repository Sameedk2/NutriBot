"""Chat and AI-related Pydantic schemas."""
from datetime import datetime
from typing import Optional, Dict, Any, List

from pydantic import BaseModel, Field


class IntentDataSchema(BaseModel):
    """Structured data extracted from user message."""
    food_name: Optional[str] = None
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    amount_ml: Optional[int] = None
    duration_minutes: Optional[int] = None
    exercise_type: Optional[str] = None
    meal_type: Optional[str] = None


class IntentSchema(BaseModel):
    """AI intent classification schema."""
    intent: str = Field(pattern="^(log_food|log_water|log_exercise|query_stats|general|unknown)$")
    confidence: float = Field(ge=0, le=1)
    data: IntentDataSchema = Field(default_factory=IntentDataSchema)
    reply: str
    requires_confirmation: bool = False


class ChatMessageSchema(BaseModel):
    """Schema for chat message request."""
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[str] = Field(default=None, max_length=100)
    context: Optional[List[Dict[str, str]]] = Field(default=None)


class ChatResponseSchema(BaseModel):
    """Schema for chat message response."""
    id: int
    role: str
    content: str
    intent: Optional[str]
    structured_data: Optional[str]
    session_id: Optional[str]
    created_at: datetime
    ai_reply: str
    action_taken: Optional[str] = None
    action_success: Optional[bool] = None
    
    class Config:
        from_attributes = True


class ChatHistoryResponseSchema(BaseModel):
    """Schema for chat history list."""
    messages: List[ChatResponseSchema]
    session_id: Optional[str]
    total: int


class AIHealthStatusSchema(BaseModel):
    """AI service health status."""
    status: str
    model: str
    available: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None
